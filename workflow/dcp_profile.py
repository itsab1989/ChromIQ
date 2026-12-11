# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
#
# This product includes DNG technology under license by Adobe.
"""DCP camera profiles (Adobe's DNG camera profile format), a Beta (2026-12-11).

Asked for by Rouli16 on #223; built as its own Beta on Basti's word ("do the dcp
thing as a seperate beta"). Preferences > Beta > "DCP camera profiles" (key
``dcp_profiles_beta``, off by default). With it off the scanner window builds
none of its rows and nothing here is called.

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

Not made (yet): a HueSatMap / LookTable, a tone curve, a second illuminant.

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

_BYTE, _ASCII, _SHORT, _LONG, _SRATIONAL = 1, 2, 3, 4, 10
_TYPE_SIZE = {_BYTE: 1, _ASCII: 1, _SHORT: 2, _LONG: 4, _SRATIONAL: 8}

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
                  slope=slope)


# ---------------------------------------------------------------- the file

def _text(value: str) -> "tuple[int, bytes]":
    raw = value.encode("utf-8") + b"\0"
    return (_ASCII if value.isascii() else _BYTE), raw


def _srational(m: np.ndarray) -> bytes:
    out = b""
    for v in np.asarray(m, float).ravel():
        out += struct.pack("<ii", int(round(float(v) * 10000)), 10000)
    return out


def dcp_bytes(fit_: DcpFit, camera_model: str, profile_name: str,
              copyright_: str = "") -> bytes:
    """The DCP file for ``fit_``."""
    entries: list[tuple[int, int, int, bytes]] = []
    raw = camera_model.encode("ascii", "replace") + b"\0"
    entries.append((TAG_UNIQUE_CAMERA_MODEL, _ASCII, len(raw), raw))
    entries.append((TAG_COLOR_MATRIX_1, _SRATIONAL, 9, _srational(fit_.color_matrix)))
    entries.append((TAG_CALIBRATION_ILLUMINANT_1, _SHORT, 1,
                    struct.pack("<H", LIGHTS[fit_.light][0])))
    t, raw = _text(profile_name)
    entries.append((TAG_PROFILE_NAME, t, len(raw), raw))
    entries.append((TAG_PROFILE_EMBED_POLICY, _LONG, 1,
                    struct.pack("<I", EMBED_NO_RESTRICTIONS)))
    if copyright_:
        t, raw = _text(copyright_)
        entries.append((TAG_PROFILE_COPYRIGHT, t, len(raw), raw))
    entries.append((TAG_FORWARD_MATRIX_1, _SRATIONAL, 9, _srational(fit_.forward_matrix)))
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


def write_dcp(path: Path, fit_: DcpFit, camera_model: str, profile_name: str,
              copyright_: str = "") -> Path:
    path = Path(path)
    tmp = path.with_name(path.name + ".part")
    try:
        tmp.write_bytes(dcp_bytes(fit_, camera_model, profile_name, copyright_))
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
            out[tag] = struct.unpack_from("<I", raw)[0]
        elif typ == _SRATIONAL:
            nums = struct.unpack_from(f"<{2 * count}i", raw)
            out[tag] = np.array([nums[i] / nums[i + 1] for i in range(0, 2 * count, 2)]
                                ).reshape(3, 3)
    return out


def build_from_ti3(ti3: Path, dcp: Path, camera_model: str, profile_name: str,
                   light: str = LIGHT_DEFAULT,
                   copyright_: str = "Created with ChromIQ") -> DcpFit:
    """Read ``ti3``, fit, write ``dcp``. Raises DcpError or OSError."""
    if not camera_model.strip():
        raise DcpError("no-camera")
    if not camera_model.strip().isascii():
        # UniqueCameraModel is an ASCII tag, and no camera Adobe knows has
        # another letter in its name.
        raise DcpError("camera-not-ascii")
    _ids, rgb, xyz = read_ti3(ti3)
    try:
        f = fit(rgb, xyz, light)
    except (np.linalg.LinAlgError, ValueError) as exc:
        raise DcpError("fit-failed", str(exc)) from exc
    write_dcp(dcp, f, camera_model.strip(), profile_name, copyright_)
    return f


def dcp_beta_on(settings) -> bool:
    """True when the user has opted in (Preferences > Beta). A store that
    cannot be read gives the proven behaviour."""
    try:
        return bool(settings.get("dcp_profiles_beta", False))
    except Exception:      # noqa: BLE001
        return False
