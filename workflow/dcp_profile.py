# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
#
# This product includes DNG technology under license by Adobe.
"""DCP camera profiles (Adobe's DNG camera profile format), a Beta (2026-12-11).

Asked for by Rouli16 on #223; built as its own Beta on Basti's word ("do the dcp
thing as a seperate beta"). Preferences > Beta > "DCP camera profiles" (key
``dcp_profiles_beta``, off by default); since 4.3.108 part of the one camera
switch, Preferences > Beta > "Camera profiles" (``camera_profiles_beta``,
`workflow.camera_beta`). With it off the scanner window builds none of its
rows and nothing here is called.

WHAT THIS MAKES. A *matrix* DCP with one calibration illuminant, from the same
``.ti3`` the scanner / camera window hands to colprof:

* ``ForwardMatrix1``: white-balanced camera RGB -> XYZ D50, with the DNG rule
  ``FM . (1, 1, 1) = D50 white``. Fitted by least squares in XYZ and then
  refined on the CIELAB difference to the chart's measured colours (see `fit`).
* ``ColorMatrix1``: XYZ under the light the photo was taken in -> camera
  native RGB. It is the inverse of ``Bradford(D50 -> light) . FM . diag(1/n)``,
  where ``n`` is the camera's neutral (the camera colour of D50 white), scaled the
  way the DNG SDK scales it (``CM . D50`` has 1.0 as its largest entry).
* ``CalibrationIlluminant1``, ``UniqueCameraModel``, ``ProfileName``,
  ``ProfileCopyright``, ``ProfileEmbedPolicy``.

Since round 2 (same day, Basti: "build both"):

* a SECOND LIGHT, from an earlier ChromIQ build of the same chart under another
  light: ``ColorMatrix2``, ``ForwardMatrix2``, ``CalibrationIlluminant2``, the
  lower colour temperature as light 1 (Adobe's own profiles: A, then D65);
* the COLOUR TABLE: a smoothed ``ProfileHueSatMap`` per light (`fit_table`).
  No LookTable: that is a creative "look" applied after the HueSatMap and the
  same for every light; a chart says what colours ARE, which is the HueSatMap's
  job, and fitting both to the same patches would only split one correction in
  two.

Not made: a tone curve.

WHAT IT NEEDS. The photo must be in the camera's own colours, linear and NOT
white balanced (``dcraw -v -r 1 1 1 1 -o 0 -H 0 -T -6 -W -g 1 1``; DCamProf's
tutorial: "here we're making a DNG profile and it requires unbalanced input").
A white-balanced TIFF still gives the right ForwardMatrix (the neutral is
divided out) but a wrong ColorMatrix. A photo with a tone curve gives neither,
so the grey patches are checked for linearity and such a photo is refused.

FILE FORMAT. A TIFF-shaped file with the magic ``IIRC`` (little endian) and
one IFD of the DNG camera-profile tags, sorted by tag number, as DCamProf's
``profio_dcp_toraw`` and the DNG SDK write it. No Adobe code is used.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path

import numpy as np

# ---------------------------------------------------------------- constants

TAG_UNIQUE_CAMERA_MODEL = 50708
TAG_COLOR_MATRIX_1 = 50721
TAG_CALIBRATION_ILLUMINANT_1 = 50778
TAG_PROFILE_NAME = 50936
TAG_PROFILE_EMBED_POLICY = 50941
TAG_PROFILE_COPYRIGHT = 50942
TAG_FORWARD_MATRIX_1 = 50964
TAG_COLOR_MATRIX_2 = 50722
TAG_CALIBRATION_ILLUMINANT_2 = 50779
TAG_FORWARD_MATRIX_2 = 50965
TAG_HUE_SAT_MAP_DIMS = 50937
TAG_HUE_SAT_MAP_DATA_1 = 50938
TAG_HUE_SAT_MAP_DATA_2 = 50939
# DNG 1.6.0.0 (December 2021): the third light. Written ONLY when a third light
# is given, so a one- or two-light DCP stays exactly what readers before DNG 1.6
# know. The specification's rules for three ("Requirements for three
# calibrations", chapter 6): lights 1 and 2 present, ColorMatrix3 present, all
# three ForwardMatrix and all three HueSatMap tags or none, three distinct
# white points; it recommends standard lights for 1 and 2 ("DNG readers older
# than version 1.6 will be able to read ... the first two illuminants").
TAG_CALIBRATION_ILLUMINANT_3 = 52529
TAG_COLOR_MATRIX_3 = 52531
TAG_FORWARD_MATRIX_3 = 52532
TAG_HUE_SAT_MAP_DATA_3 = 52537

_BYTE, _ASCII, _SHORT, _LONG, _SRATIONAL, _FLOAT = 1, 2, 3, 4, 10, 11
_TYPE_SIZE = {_BYTE: 1, _ASCII: 1, _SHORT: 2, _LONG: 4, _SRATIONAL: 8, _FLOAT: 4}

#: "No restrictions": the profile is the user's own.
EMBED_NO_RESTRICTIONS = 3

#: The lights a user can pick: key -> (EXIF LightSource code, white point xy).
#: The codes are the ones the DNG specification lists for CalibrationIlluminant.
LIGHTS: "dict[str, tuple[int, tuple[float, float]]]" = {
    "D50": (23, (0.34567, 0.35850)),
    "D55": (20, (0.33242, 0.34743)),
    "D65": (21, (0.31271, 0.32902)),
    "A": (17, (0.44757, 0.40745)),      # 2856 K
}
LIGHT_DEFAULT = "D55"
#: Correlated colour temperature, to put the warmer light first.
LIGHT_CCT = {"A": 2856, "D50": 5003, "D55": 5503, "D65": 6504}
#: Two lights closer than this (in mired, 1e6 / kelvin) are "close together":
#: D50 and D55 (18 mired) are, D55 and D65 (28) are not. The DNG SDK blends
#: three lights by distance in a 1/temperature plane
#: (dng_xy_coord.cpp, CalculateTripleIlluminantWeights), so two close lights
#: share almost every white balance between them and add little.
CLOSE_LIGHTS_MIRED = 25.0
#: EXIF LightSource code -> key, to read an earlier DCP's light back.
LIGHT_BY_CODE = {code: key for key, (code, _xy) in LIGHTS.items()}

TABLE_NONE = "matrix"
TABLE_HSM = "hsm"
TABLE_DEFAULT = TABLE_NONE

#: The colour table's grid: hue x saturation x value divisions (2.5-D).
HSM_HUES, HSM_SATS = 36, 10
#: Smoothing: Gaussian widths (hue in degrees, saturation 0..1), the weight of
#: "no change" (one close patch's worth), and the passes over the residual.
#: HSM_PRIOR 3 (2026-12-11, measured on simulated cameras with 1 % patch noise,
#: four noise draws each): a node needs about three patches' weight before it
#: follows them halfway. Against 1.0 it keeps about 80 % of the gain on a camera
#: whose error depends on hue and cuts how far noise alone moves the node next
#: to a lone patch from 5.1 to 3.3 degrees.
HSM_SIGMA_HUE, HSM_SIGMA_SAT, HSM_PRIOR, HSM_PASSES = 30.0, 0.2, 3.0, 3
#: A patch counts fully from this much saturation above HSM_MIN_SAT on, less
#: below it (nearly grey patches carry little hue information).
HSM_FULL_TRUST_SAT = 0.15
#: The factors the fitted corrections are tried at, largest first (see the
#: guard at the end of `fit_table`).
HSM_SCALE_STEPS = (1.0, 0.8, 0.6, 0.4, 0.2)
#: How much larger (ΔE*ab) the chart's largest error may get with the table.
HSM_MAX_WORSE = 0.05
#: A patch below this saturation does not steer the table.
HSM_MIN_SAT = 0.08
#: Limits of a node: hue shift (degrees), saturation scale, value scale.
HSM_HUE_LIMIT = 12.0
HSM_SAT_RANGE = (0.75, 1.33)
HSM_VAL_RANGE = (0.85, 1.18)

#: XYZ (D50) -> linear ProPhoto RGB, the space the DNG pipeline applies the table in.
XYZ_TO_PROPHOTO = np.array([[1.3459433, -0.2556075, -0.0511118],
                            [-0.5445989, 1.5081673, 0.0205351],
                            [0.0, 0.0, 1.2118128]])

FORMAT_ICC = "icc"
FORMAT_ICC_DCP = "icc+dcp"
FORMAT_DEFAULT = FORMAT_ICC

D50 = np.array([0.96422, 1.0, 0.82521])
_BRADFORD = np.array([[0.8951, 0.2664, -0.1614],
                      [-0.7502, 1.7135, 0.0367],
                      [0.0389, -0.0685, 1.0296]])

#: A grey patch: measured chroma below this (CIELAB C*ab) ...
GREY_MAX_CHROMA = 8.0
#: ... and lightness inside this range.
GREY_L_RANGE = (15.0, 97.0)
#: A channel at or above this share of full scale counts as clipped.
CLIP_LEVEL = 0.985
#: The log-log slope of the grey patches a linear photo has (1.0 ideal; a
#: gamma 2.2 encoding gives about 0.45, gamma 1.8 about 0.55).
LINEAR_SLOPE_RANGE = (0.8, 1.25)
#: The slope is only judged when the greys span at least this brightness ratio.
LINEAR_MIN_SPAN = 3.0


class DcpError(Exception):
    """Why no DCP could be made. ``code`` is for the caller, never shown."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


@dataclass(frozen=True)
class DcpFit:
    color_matrix: np.ndarray      # 3x3, XYZ (light) -> camera native
    forward_matrix: np.ndarray    # 3x3, white-balanced camera -> XYZ D50
    neutral: np.ndarray           # camera native RGB of a neutral, max 1
    light: str                    # key of LIGHTS
    mean_de: float                # CIELAB dE76 over the patches used
    max_de: float
    patches_used: int
    greys_used: int
    slope: "float | None"         # linearity of the greys, None if not judged
    cam_to_xyz: "np.ndarray | None" = None    # the fitted camera -> XYZ D50 matrix
    hue_sat_map: "np.ndarray | None" = None   # (HSM_HUES, HSM_SATS, 3) or None
    matrix_mean_de: "float | None" = None     # the matrix alone, when a table is on
    matrix_max_de: "float | None" = None
    table_scale: "float | None" = None        # 1.0 = as fitted, 0.0 = left out


# ---------------------------------------------------------------- colour maths

def xy_to_xyz(xy: "tuple[float, float]") -> np.ndarray:
    x, y = xy
    return np.array([x / y, 1.0, (1.0 - x - y) / y])


def bradford(src_white: np.ndarray, dst_white: np.ndarray) -> np.ndarray:
    s = _BRADFORD @ src_white
    d = _BRADFORD @ dst_white
    return np.linalg.inv(_BRADFORD) @ np.diag(d / s) @ _BRADFORD


def xyz_to_lab(xyz: np.ndarray, white: np.ndarray = D50) -> np.ndarray:
    t = np.asarray(xyz, float) / white
    eps, kappa = 216 / 24389, 24389 / 27
    f = np.where(t > eps, np.cbrt(np.maximum(t, eps)), (kappa * t + 16) / 116)
    return np.stack([116 * f[..., 1] - 16,
                     500 * (f[..., 0] - f[..., 1]),
                     200 * (f[..., 1] - f[..., 2])], axis=-1)


# ---------------------------------------------------------------- the .ti3

def read_ti3(path: Path) -> "tuple[list[str], np.ndarray, np.ndarray]":
    """Sample ids, camera RGB (0..1) and reference XYZ (Y 0..1) of a scanner .ti3."""
    lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    fields: list[str] = []
    rows: list[list[str]] = []
    mode = ""
    for raw in lines:
        s = raw.strip()
        if s == "BEGIN_DATA_FORMAT":
            mode = "fmt"
            continue
        if s == "END_DATA_FORMAT":
            mode = ""
            continue
        if s == "BEGIN_DATA":
            mode = "data"
            continue
        if s == "END_DATA":
            break
        if mode == "fmt":
            fields += s.split()
        elif mode == "data" and s:
            rows.append(s.split())
    need = ("RGB_R", "RGB_G", "RGB_B", "XYZ_X", "XYZ_Y", "XYZ_Z")
    if not all(n in fields for n in need) or not rows:
        raise DcpError("no-camera-data", str(path))
    idx = [fields.index(n) for n in need]
    sid = fields.index("SAMPLE_ID") if "SAMPLE_ID" in fields else None
    ids, vals = [], []
    for r in rows:
        if len(r) < len(fields):
            continue
        try:
            vals.append([float(r[i]) for i in idx])
        except ValueError:
            continue
        ids.append(r[sid] if sid is not None else str(len(ids) + 1))
    if not vals:
        raise DcpError("no-camera-data", str(path))
    v = np.array(vals, float) / 100.0
    return ids, v[:, :3], v[:, 3:]


# ---------------------------------------------------------------- the fit

def _greys(xyz: np.ndarray, ok: np.ndarray) -> np.ndarray:
    lab = xyz_to_lab(xyz)
    chroma = np.hypot(lab[:, 1], lab[:, 2])
    lo, hi = GREY_L_RANGE
    return ok & (chroma < GREY_MAX_CHROMA) & (lab[:, 0] > lo) & (lab[:, 0] < hi)


def fit(rgb: np.ndarray, xyz: np.ndarray, light: str = LIGHT_DEFAULT) -> DcpFit:
    """The DCP matrices for camera RGB ``rgb`` of patches whose D50 colours are ``xyz``.

    One camera -> XYZ D50 matrix ``M`` is fitted to every usable patch (least
    squares in XYZ, then Levenberg-Marquardt on the CIELAB difference). The
    camera's neutral is the camera colour ``M`` takes to D50 white, so no patch
    has to be perfectly grey; ``FM = M . diag(neutral)`` then meets the DNG
    rule ``FM . (1,1,1) = D50`` exactly. The grey patches are used only to
    check that the photo is linear.
    """
    if light not in LIGHTS:
        raise DcpError("unknown-light", light)
    rgb = np.asarray(rgb, float)
    xyz = np.asarray(xyz, float)
    ok = np.all(rgb < CLIP_LEVEL, axis=1) & np.all(rgb > 0, axis=1) & (xyz[:, 1] > 0)
    if int(ok.sum()) < 9:
        raise DcpError("too-few-patches", str(int(ok.sum())))
    grey = _greys(xyz, ok)
    slope = None
    if int(grey.sum()) >= 2:
        gy = xyz[grey, 1]
        if gy.max() / gy.min() >= LINEAR_MIN_SPAN:
            g = rgb[grey].mean(axis=1)
            slope = float(np.polyfit(np.log(gy), np.log(g), 1)[0])
            lo, hi = LINEAR_SLOPE_RANGE
            if not lo <= slope <= hi:
                raise DcpError("not-linear", f"{slope:.2f}")
    cam, ref = rgb[ok], xyz[ok]
    lab_ref = xyz_to_lab(ref)
    m = np.linalg.lstsq(cam, ref, rcond=None)[0].T          # 1. XYZ least squares

    def resid(q: np.ndarray) -> np.ndarray:
        return (xyz_to_lab(cam @ q.reshape(3, 3).T) - lab_ref).ravel()

    p, lam = m.ravel(), 1e-3                                 # 2. on CIELAB
    r = resid(p)
    for _ in range(80):
        jac = np.empty((r.size, 9))
        for k in range(9):
            dq = np.zeros(9)
            dq[k] = 1e-7
            jac[:, k] = (resid(p + dq) - r) / 1e-7
        jtj, jtr = jac.T @ jac, jac.T @ r
        step = np.linalg.solve(jtj + lam * np.diag(np.diag(jtj) + 1e-12), -jtr)
        r_new = resid(p + step)
        if (r_new ** 2).sum() < (r ** 2).sum():
            p, r, lam = p + step, r_new, lam * 0.3
            if np.abs(step).max() < 1e-10:
                break
        else:
            lam *= 10.0
            if lam > 1e8:
                break
    m = p.reshape(3, 3)
    n = np.linalg.solve(m, D50)                              # camera colour of D50 white
    if np.any(n <= 0):
        raise DcpError("no-neutral", str(n))
    fm = m @ np.diag(n)
    de = np.sqrt((r.reshape(-1, 3) ** 2).sum(axis=1))
    neutral = n / n.max()
    light_white = xy_to_xyz(LIGHTS[light][1])
    cam_to_xyz = bradford(D50, light_white) @ fm @ np.diag(1.0 / neutral)
    cm = np.linalg.inv(cam_to_xyz)
    cm = cm / (cm @ D50).max()
    return DcpFit(color_matrix=cm, forward_matrix=fm, neutral=neutral,
                  light=light, mean_de=float(de.mean()), max_de=float(de.max()),
                  patches_used=int(ok.sum()), greys_used=int(grey.sum()),
                  slope=slope, cam_to_xyz=m)


def _usable(rgb: np.ndarray, xyz: np.ndarray) -> np.ndarray:
    return np.all(rgb < CLIP_LEVEL, axis=1) & np.all(rgb > 0, axis=1) & (xyz[:, 1] > 0)


# ---------------------------------------------------------------- the colour table

def rgb_to_hsv(rgb: np.ndarray) -> np.ndarray:
    """The DNG SDK's HSV: hue in sectors 0..6, s = (max-min)/max, v = max."""
    rgb = np.asarray(rgb, float)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    mx, mn = rgb.max(axis=-1), rgb.min(axis=-1)
    gap = mx - mn
    safe = np.where(gap > 0, gap, 1.0)
    h = np.where(mx == r, (g - b) / safe,
                 np.where(mx == g, 2.0 + (b - r) / safe, 4.0 + (r - g) / safe))
    h = np.where(gap > 0, np.mod(h, 6.0), 0.0)
    s = np.where(mx > 0, gap / np.where(mx > 0, mx, 1.0), 0.0)
    return np.stack([h, s, mx], axis=-1)


def hsv_to_rgb(hsv: np.ndarray) -> np.ndarray:
    h, s, v = (np.asarray(hsv, float)[..., k] for k in range(3))
    h = np.mod(h, 6.0)
    i = np.floor(h)
    f = h - i
    p, q, t = v * (1 - s), v * (1 - s * f), v * (1 - s * (1 - f))
    i = i.astype(int) % 6
    r = np.choose(i, [v, q, p, p, t, v])
    g = np.choose(i, [t, v, v, q, p, p])
    b = np.choose(i, [p, p, t, v, v, q])
    return np.stack([r, g, b], axis=-1)


def apply_table(hsv: np.ndarray, table: np.ndarray) -> np.ndarray:
    """``hsv`` through a (hues, sats, 3) HueSatMap, interpolated as the DNG SDK
    does it with one value division (bilinear in hue, wrapping, and saturation)."""
    hsv = np.atleast_2d(np.asarray(hsv, float))
    nh, ns = table.shape[:2]
    hs = hsv[:, 0] * (nh / 6.0)
    ss = hsv[:, 1] * (ns - 1)
    h0 = np.floor(hs).astype(int)
    s0 = np.minimum(np.floor(ss).astype(int), ns - 2)
    hf, sf = hs - h0, ss - s0
    h0 = np.mod(h0, nh)
    h1 = np.mod(h0 + 1, nh)

    def at(hi, si):
        return table[hi, si]

    e = ((1 - hf)[:, None] * ((1 - sf)[:, None] * at(h0, s0) + sf[:, None] * at(h0, s0 + 1))
         + hf[:, None] * ((1 - sf)[:, None] * at(h1, s0) + sf[:, None] * at(h1, s0 + 1)))
    out = hsv.copy()
    out[:, 0] = np.mod(hsv[:, 0] + e[:, 0] * 6.0 / 360.0, 6.0)
    out[:, 1] = np.minimum(hsv[:, 1] * e[:, 1], 1.0)
    out[:, 2] = hsv[:, 2] * e[:, 2]
    return out


def identity_table() -> np.ndarray:
    t = np.zeros((HSM_HUES, HSM_SATS, 3))
    t[..., 1:] = 1.0
    return t


def _table_xyz(cam_xyz: np.ndarray, table: np.ndarray) -> np.ndarray:
    pp = np.maximum(cam_xyz @ XYZ_TO_PROPHOTO.T, 0.0)
    return hsv_to_rgb(apply_table(rgb_to_hsv(pp), table)) @ np.linalg.inv(XYZ_TO_PROPHOTO).T


def fit_table(f: DcpFit, rgb: np.ndarray, xyz: np.ndarray) -> DcpFit:
    """``f`` with a smoothed HueSatMap fitted to the same patches.

    Each node's correction is a Gaussian-weighted mean of what the patches
    near it still need (hue distance on the circle, saturation distance),
    shrunk towards "no change" by `HSM_PRIOR`, in `HSM_PASSES` passes over the
    remaining error; the saturation-0 column stays the identity and every
    node is held inside the HSM_* limits. A 24-patch chart therefore bends the
    colours near its patches gently and leaves the rest of the table alone.
    """
    rgb, xyz = np.asarray(rgb, float), np.asarray(xyz, float)
    ok = _usable(rgb, xyz)
    cam_xyz = rgb[ok] @ f.cam_to_xyz.T
    ref = xyz[ok]
    ref_hsv = rgb_to_hsv(np.maximum(ref @ XYZ_TO_PROPHOTO.T, 0.0))
    node_h = np.arange(HSM_HUES) * 360.0 / HSM_HUES
    node_s = np.arange(HSM_SATS) / (HSM_SATS - 1)
    # Corrections in additive form: hue degrees, log of the two scales.
    corr = np.zeros((HSM_HUES, HSM_SATS, 3))

    def table_of(c: np.ndarray) -> np.ndarray:
        t = np.empty_like(c)
        t[..., 0] = np.clip(c[..., 0], -HSM_HUE_LIMIT, HSM_HUE_LIMIT)
        t[..., 1] = np.clip(np.exp(c[..., 1]), *HSM_SAT_RANGE)
        t[..., 2] = np.clip(np.exp(c[..., 2]), *HSM_VAL_RANGE)
        t[:, 0, :] = (0.0, 1.0, 1.0)
        return t

    for _ in range(HSM_PASSES):
        pred = rgb_to_hsv(np.maximum(cam_xyz @ XYZ_TO_PROPHOTO.T, 0.0))
        now = apply_table(pred, table_of(corr))
        # Only coloured patches, in the photo AND on the chart: a grey patch
        # the camera tints is a white balance or tone matter, not a hue one.
        use = ((pred[:, 1] >= HSM_MIN_SAT) & (ref_hsv[:, 1] >= HSM_MIN_SAT)
               & (now[:, 1] > 0) & (now[:, 2] > 0))
        if not use.any():
            break
        dh = (ref_hsv[use, 0] - now[use, 0] + 3.0) % 6.0 - 3.0
        need = np.stack([dh * 60.0,
                         np.log(ref_hsv[use, 1] / now[use, 1]),
                         np.log(ref_hsv[use, 2] / now[use, 2])], axis=1)
        ph = pred[use, 0] * 60.0
        ps = pred[use, 1]
        dhue = (node_h[:, None] - ph[None, :] + 180.0) % 360.0 - 180.0      # nodes x patches
        wh = np.exp(-0.5 * (dhue / HSM_SIGMA_HUE) ** 2)
        ws = np.exp(-0.5 * ((node_s[:, None] - ps[None, :]) / HSM_SIGMA_SAT) ** 2)
        # A nearly grey patch has a hue and a saturation ratio that a little
        # noise or a tint swings far: its say grows with its saturation.
        trust = np.clip((np.minimum(ps, ref_hsv[use, 1]) - HSM_MIN_SAT)
                        / HSM_FULL_TRUST_SAT, 0.0, 1.0)
        w = wh[:, None, :] * ws[None, :, :] * trust[None, None, :]           # H x S x P
        corr = corr + (w @ need) / (w.sum(axis=2) + HSM_PRIOR)[..., None]
    ref_lab = xyz_to_lab(ref)

    def errors(t: np.ndarray) -> np.ndarray:
        return np.sqrt(((xyz_to_lab(_table_xyz(cam_xyz, t)) - ref_lab) ** 2).sum(axis=1))

    # THE TABLE NEVER MAKES THE WORST PATCH WORSE. The corrections are scaled
    # back (all of them, by the same factor) until the largest error of the
    # chart is no larger than with the matrix alone (to HSM_MAX_WORSE, the
    # hundredths a near-white patch moves by) and the mean is smaller;
    # a table that cannot do both is left out (factor 0 = the identity).
    base = errors(identity_table())
    table, de, scale = identity_table(), base, 0.0
    for k in HSM_SCALE_STEPS:
        t = table_of(corr * k)
        e = errors(t)
        if e.max() <= base.max() + HSM_MAX_WORSE and e.mean() < base.mean():
            table, de, scale = t, e, k
            break
    from dataclasses import replace
    return replace(f, hue_sat_map=table, matrix_mean_de=f.mean_de,
                   matrix_max_de=f.max_de, table_scale=scale,
                   mean_de=float(de.mean()), max_de=float(de.max()))


# ---------------------------------------------------------------- the file

def _text(value: str) -> "tuple[int, bytes]":
    raw = value.encode("utf-8") + b"\0"
    return (_ASCII if value.isascii() else _BYTE), raw


def _srational(m: np.ndarray) -> bytes:
    out = b""
    for v in np.asarray(m, float).ravel():
        out += struct.pack("<ii", int(round(float(v) * 10000)), 10000)
    return out


def _fits(fit_or_fits) -> "list[DcpFit]":
    """The fits in file order. One or two: warmer first. Three: the warmest and
    the coolest as lights 1 and 2, so that a reader older than DNG 1.6, which
    sees only those two, still gets the widest span; the middle one third."""
    fits = list(fit_or_fits) if isinstance(fit_or_fits, (list, tuple)) else [fit_or_fits]
    if not 1 <= len(fits) <= 3:
        raise DcpError("fit-failed", f"{len(fits)} lights")
    if len({f.light for f in fits}) != len(fits):
        raise DcpError("fit-failed", "the same light twice")
    fits = sorted(fits, key=lambda f: LIGHT_CCT[f.light])
    if len(fits) == 3:
        fits = [fits[0], fits[2], fits[1]]
    return fits


def close_lights(lights) -> "list[tuple[str, str]]":
    """The pairs of ``lights`` closer than CLOSE_LIGHTS_MIRED, warmer first."""
    keys = sorted(set(lights), key=lambda k: LIGHT_CCT[k])
    return [(a, b) for i, a in enumerate(keys) for b in keys[i + 1:]
            if 1e6 / LIGHT_CCT[a] - 1e6 / LIGHT_CCT[b] < CLOSE_LIGHTS_MIRED]


def dcp_bytes(fit_or_fits, camera_model: str, profile_name: str,
              copyright_: str = "") -> bytes:
    """The DCP file for one, two or three fits (one per light; see _fits)."""
    fits = _fits(fit_or_fits)
    entries: list[tuple[int, int, int, bytes]] = []
    raw = camera_model.encode("ascii", "replace") + b"\0"
    entries.append((TAG_UNIQUE_CAMERA_MODEL, _ASCII, len(raw), raw))
    tags = ((TAG_COLOR_MATRIX_1, TAG_CALIBRATION_ILLUMINANT_1, TAG_FORWARD_MATRIX_1,
             TAG_HUE_SAT_MAP_DATA_1),
            (TAG_COLOR_MATRIX_2, TAG_CALIBRATION_ILLUMINANT_2, TAG_FORWARD_MATRIX_2,
             TAG_HUE_SAT_MAP_DATA_2),
            (TAG_COLOR_MATRIX_3, TAG_CALIBRATION_ILLUMINANT_3, TAG_FORWARD_MATRIX_3,
             TAG_HUE_SAT_MAP_DATA_3))
    tables = [f.hue_sat_map for f in fits]
    if any(t is not None for t in tables) and any(t is None for t in tables):
        raise DcpError("fit-failed", "a colour table for one light only")
    for f, (cm, ci, fm, hsm) in zip(fits, tags):
        entries.append((cm, _SRATIONAL, 9, _srational(f.color_matrix)))
        entries.append((ci, _SHORT, 1, struct.pack("<H", LIGHTS[f.light][0])))
        entries.append((fm, _SRATIONAL, 9, _srational(f.forward_matrix)))
        if f.hue_sat_map is not None:
            # Value divisions outermost (one), then hue, then saturation
            # innermost; per entry: hue shift (degrees), sat scale, value scale.
            data = np.asarray(f.hue_sat_map, "<f4")
            entries.append((hsm, _FLOAT, data.size, data.tobytes()))
    if tables[0] is not None:
        nh, ns = tables[0].shape[:2]
        entries.append((TAG_HUE_SAT_MAP_DIMS, _LONG, 3, struct.pack("<III", nh, ns, 1)))
    t, raw = _text(profile_name)
    entries.append((TAG_PROFILE_NAME, t, len(raw), raw))
    entries.append((TAG_PROFILE_EMBED_POLICY, _LONG, 1,
                    struct.pack("<I", EMBED_NO_RESTRICTIONS)))
    if copyright_:
        t, raw = _text(copyright_)
        entries.append((TAG_PROFILE_COPYRIGHT, t, len(raw), raw))
    entries.sort(key=lambda e: e[0])
    ifd_size = 2 + 12 * len(entries) + 4
    data_at = 8 + ifd_size
    ifd = struct.pack("<H", len(entries))
    blob = b""
    for tag, typ, count, raw in entries:
        if len(raw) <= 4:
            ifd += struct.pack("<HHI", tag, typ, count) + raw.ljust(4, b"\0")
        else:
            if (data_at + len(blob)) % 2:
                blob += b"\0"
            ifd += struct.pack("<HHII", tag, typ, count, data_at + len(blob))
            blob += raw
    ifd += struct.pack("<I", 0)
    return b"IIRC" + struct.pack("<I", 8) + ifd + blob


def write_dcp(path: Path, fit_or_fits, camera_model: str, profile_name: str,
              copyright_: str = "") -> Path:
    path = Path(path)
    tmp = path.with_name(path.name + ".part")
    try:
        tmp.write_bytes(dcp_bytes(fit_or_fits, camera_model, profile_name, copyright_))
        tmp.replace(path)
    except OSError:
        tmp.unlink(missing_ok=True)
        raise
    return path


def read_dcp(path_or_bytes) -> dict:
    """Parse a DCP into {tag: value} (text, int or 3x3 array). For the tests."""
    b = (path_or_bytes if isinstance(path_or_bytes, (bytes, bytearray))
         else Path(path_or_bytes).read_bytes())
    if b[:4] != b"IIRC":
        raise DcpError("not-a-dcp", repr(b[:4]))
    if len(b) < 14:
        raise DcpError("not-a-dcp", "too short")
    (off,) = struct.unpack_from("<I", b, 4)
    (n,) = struct.unpack_from("<H", b, off)
    out: dict = {}
    for k in range(n):
        tag, typ, count, val = struct.unpack_from("<HHII", b, off + 2 + 12 * k)
        size = _TYPE_SIZE[typ] * count
        at = off + 2 + 12 * k + 8 if size <= 4 else val
        raw = b[at:at + size]
        if typ in (_ASCII, _BYTE):
            out[tag] = raw.rstrip(b"\0").decode("utf-8")
        elif typ == _SHORT:
            out[tag] = struct.unpack_from("<H", raw)[0]
        elif typ == _LONG:
            vals = struct.unpack_from(f"<{count}I", raw)
            out[tag] = vals[0] if count == 1 else vals
        elif typ == _FLOAT:
            out[tag] = np.frombuffer(raw, "<f4").astype(float)
        elif typ == _SRATIONAL:
            nums = struct.unpack_from(f"<{2 * count}i", raw)
            if count != 9:
                raise DcpError("not-a-dcp", f"tag {tag}: {count} values")
            out[tag] = np.array([nums[i] / nums[i + 1] for i in range(0, 2 * count, 2)]
                                ).reshape(3, 3)
    return out


def _check_camera(camera_model: str) -> str:
    if not camera_model.strip():
        raise DcpError("no-camera")
    if not camera_model.strip().isascii():
        # UniqueCameraModel is an ASCII tag, and no camera Adobe knows has
        # another letter in its name.
        raise DcpError("camera-not-ascii")
    return camera_model.strip()


def _fit_one(ti3: Path, light: str, table: str) -> "tuple[DcpFit, list[str], np.ndarray]":
    ids, rgb, xyz = read_ti3(ti3)
    try:
        f = fit(rgb, xyz, light)
        if table == TABLE_HSM:
            f = fit_table(f, rgb, xyz)
    except (np.linalg.LinAlgError, ValueError, FloatingPointError) as exc:
        raise DcpError("fit-failed", str(exc)) from exc
    return f, ids, xyz


def second_light(dcp: Path, slot: str = "second") -> "tuple[Path, str, str]":
    """``(its .ti3, its light, its camera)`` of an earlier one-light ChromIQ DCP.

    ``slot`` ("second" or "third") is the field it came from, and the first
    word of the error code. Raises DcpError: "<slot>-unreadable",
    "<slot>-not-one-light", "<slot>-no-reading"."""
    dcp = Path(dcp)
    try:
        tags = read_dcp(dcp)
    except (OSError, DcpError, struct.error, KeyError, UnicodeDecodeError) as exc:
        raise DcpError(f"{slot}-unreadable", str(exc)) from exc
    code = tags.get(TAG_CALIBRATION_ILLUMINANT_1)
    if (TAG_CALIBRATION_ILLUMINANT_2 in tags or TAG_CALIBRATION_ILLUMINANT_3 in tags
            or code not in LIGHT_BY_CODE or TAG_UNIQUE_CAMERA_MODEL not in tags):
        raise DcpError(f"{slot}-not-one-light", str(dcp))
    ti3 = dcp.with_suffix(".ti3")
    if not ti3.is_file():
        raise DcpError(f"{slot}-no-reading", str(ti3))
    return ti3, LIGHT_BY_CODE[code], str(tags[TAG_UNIQUE_CAMERA_MODEL])


#: Two reads are of the same chart when their patch names agree and their
#: reference colours do (Y on a 0..1 scale).
SAME_CHART_XYZ_TOLERANCE = 0.01


def build(ti3: Path, dcp: Path, camera_model: str, profile_name: str,
          light: str = LIGHT_DEFAULT, *, table: str = TABLE_DEFAULT,
          second: "Path | None" = None, third: "Path | None" = None,
          copyright_: str = "Created with ChromIQ") -> "list[DcpFit]":
    """Read, fit and write ``dcp``; the fit of THIS read first, then the second
    light's and the third light's, if any. A third light needs a second.
    Raises DcpError or OSError."""
    camera = _check_camera(camera_model)
    if third is not None and second is None:
        raise DcpError("third-without-second")
    f, ids, xyz = _fit_one(ti3, light, table)
    fits = [f]
    for slot, other in (("second", second), ("third", third)):
        if other is None:
            continue
        ti3b, light_b, camera_b = second_light(other, slot)
        if camera_b != camera:
            raise DcpError(f"{slot}-other-camera", camera_b)
        if light_b in {g.light for g in fits}:
            raise DcpError(f"{slot}-same-light", light_b)
        fb, ids_b, xyz_b = _fit_one(ti3b, light_b, table)
        if (ids_b != ids or xyz_b.shape != xyz.shape
                or np.abs(xyz_b - xyz).max() > SAME_CHART_XYZ_TOLERANCE):
            raise DcpError(f"{slot}-other-chart", str(ti3b))
        fits.append(fb)
    write_dcp(dcp, fits, camera, profile_name, copyright_)
    return fits


def build_from_ti3(ti3: Path, dcp: Path, camera_model: str, profile_name: str,
                   light: str = LIGHT_DEFAULT,
                   copyright_: str = "Created with ChromIQ") -> DcpFit:
    """One light, matrix only (round 1's call). Raises DcpError or OSError."""
    return build(ti3, dcp, camera_model, profile_name, light,
                 copyright_=copyright_)[0]


def dcp_beta_on(settings) -> bool:
    """True when the user has opted in (Preferences > Beta > "Camera
    profiles", the one camera switch since 4.3.108, `workflow.camera_beta`).
    A store that cannot be read gives the proven behaviour.

    Restart to apply, like the rest of the switch: once ``main()`` has fixed
    this session's value, that value answers, so the DCP part can never be
    on while the frame and printer parts are off (review of 4.3.108). Only
    before that (tests, a bare driver) does *settings* answer."""
    from workflow.camera_beta import fixed_value, stored_value
    running = fixed_value()
    return running if running is not None else stored_value(settings)


def profile_name_of(path: Path) -> str:
    """The ProfileName a DCP carries (what Lightroom and Camera Raw list it
    as), or "" when it cannot be read."""
    try:
        return str(read_dcp(path).get(TAG_PROFILE_NAME, "") or "")
    except Exception:  # noqa: BLE001
        return ""
