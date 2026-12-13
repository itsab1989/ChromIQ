# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""LIGHT FALL-OFF CORRECTION FOR CAMERA PHOTOS OF A CHART (4.3.105).

Part of the "Frame for camera photos" Beta (#223), no switch of its own.
Basti, 2026-12-12: *"light fall-off correction, BOTH ways"*, in the scanner
and camera window, one combobox row, Off by default:

* ``"off"``: nothing here runs; every read is what it was in 4.3.104;
* ``"frame"``: a smooth, low-order surface is fitted to the white patches of
  the chart's frame for camera photos and of its centre cross, as they were
  read, and every patch of that page is divided by it (normalised to the
  middle of the chart). DCamProf's ``.ti3`` mode, the "speckled with white
  patches" target (https://torger.se/anders/dcamprof.html);
* ``"sheet"``: flat-field correction. A second photo of a plain white or grey
  card, taken with the same lens, aperture, distance and light, is read at
  the same grid as the chart (the same ``scanin`` values pass the window
  already uses for its own checks), smoothed by the same surface fit, and
  divided out (DCamProf's ``testchart-ff``; LENS_PROPOSAL.md section 6).

The correction is made on the patch values of the read ``.ti3`` (``RGB_*``,
0-100), never on the user's photo. It is made in linear light: a raw photo
ChromIQ read itself is linear already; any other photo is decoded with the
tone curve of its own colour profile, or the sRGB curve when it names none
(the standard reading of an untagged picture), corrected and encoded again.
A pure gamma of 2.2 was used before the walkthrough checks: on sRGB photos
it left the dark patches up to 3 % wrong, place by place.

Nothing here touches Qt; :class:`FallOffError` carries a code the window
turns into its message (M-SCAN-FALL-OFF-PARTS).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Iterable, Mapping, Sequence

#: The window's setting key (Save as Defaults), written only with the Beta on.
SETTING = "scanner_fall_off"
OFF, FRAME, SHEET = "off", "frame", "sheet"
MODES = (OFF, FRAME, SHEET)
DEFAULT = OFF

#: Kept for reference: what Adobe RGB (1998) encodes with (563/256).
GAMMA = 2.2
#: The frame and cross need this many white patches read on a page.
MIN_WHITES = 6
#: The light check says "use the correction" from this much fall-off on
#: (in percent of the middle's light): the check's own limit is 3 %.
HINT_FROM_PCT = 5.0
#: A correction larger than this (a gain of 2, the light halved) is not
#: made: such a photo is better taken again.
MAX_GAIN = 2.0
#: The white-sheet photo: share of its patches allowed at the top of the
#: scale, the darkest level it may have (linear, 0-1), and how far a patch
#: may sit from the smooth surface (percent) before it is no plain sheet.
SHEET_MAX_CLIPPED = 0.02
SHEET_MIN_LEVEL = 0.03
SHEET_MAX_ROUGH_PCT = 8.0
CLIP_AT = 99.5
#: After a white-sheet correction, the chart's own white frame and centre
#: cross patches must say the light is even: a smooth surface through them,
#: corrected, may differ by at most this much (percent of its middle) at the
#: patch area's corners. Measured on the 4.3.105 walkthrough's photos: a
#: sheet taken under the chart's own light leaves 0.0 to 1.0 % (an
#: off-centre hot spot no smooth surface follows: 4.5 %); a sheet with a
#: shadow on it 15 %, a sheet taken under other light 13 to 30 %.
SHEET_MAX_LEFT_PCT = 8.0
# fewest chart whites the sheet check fits its surface through (4 x the six
# terms of a quadratic): below it the check is skipped, never guessed
SHEET_CHECK_MIN_WHITES = 24
#: the frame way's own check (`held_out_pct`): whites needed to leave one
#: out, and the difference from which the log warns that the light had spots
HELD_OUT_MIN_WHITES = 12
FRAME_LEFT_WARN_PCT = 4.0
#: the same for the six-term surface of a frame under 40 whites, which bends
#: less: measured on simulated frames of 27 and 33 whites, a smooth cos^4
#: fall-off of 30 to 45 % with 0.3 % noise leaves 1.2 to 4.4, a 25 % hot
#: spot 9.3 to 15.4
FRAME_LEFT_WARN_PCT_SIX_TERMS = 6.0


def frame_left_warns(left_pct: "float | None", whites: int) -> bool:
    """Whether the frame way's held-out difference (`held_out_pct`) is
    large enough to say the light had spots, for a frame of *whites*."""
    if left_pct is None:
        return False
    limit = (FRAME_LEFT_WARN_PCT if whites >= 40
             else FRAME_LEFT_WARN_PCT_SIX_TERMS)
    return left_pct > limit


class FallOffError(ValueError):
    """The correction was not made. ``code``: ``too-few-whites``,
    ``too-much``, ``sheet-clipped``, ``sheet-dark``, ``sheet-not-plain``,
    ``sheet-size``, ``sheet-turned``, ``sheet-not-same-read``,
    ``sheet-unreadable``, ``sheet-missing``, ``sheet-not-even``. ``values`` holds the numbers
    the message names."""

    def __init__(self, code: str, **values):
        super().__init__(code)
        self.code = code
        self.values = values


def plain_id(sid: str) -> str:
    """``A01`` -> ``A1`` (as :func:`workflow.scan_read_check._plain_id`)."""
    m = re.match(r"([A-Za-z]+)0*(\d+)$", str(sid))
    return (m.group(1) + m.group(2)) if m else str(sid)


class ToneCurve:
    """How a photo's values (0-1) turn into light (0-1), per channel, and
    back. ``name`` is for the log: "" for linear, "sRGB" when the photo
    names no profile, else the profile's own description."""

    def __init__(self, name: str, fwd, inv, named: bool = True):
        self.name, self._fwd, self._inv, self.named = name, fwd, inv, named

    def to_light(self, v: float, ch: int = 0) -> float:
        return self._fwd[ch](min(1.0, max(0.0, v)))

    def to_value(self, light: float, ch: int = 0) -> float:
        return self._inv[ch](max(0.0, light))


def _srgb_fwd(v: float) -> float:
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def _srgb_inv(v: float) -> float:
    return v * 12.92 if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055


def _ident(v: float) -> float:
    return v


LINEAR = ToneCurve("", (_ident,) * 3, (_ident,) * 3)
SRGB = ToneCurve("sRGB", (_srgb_fwd,) * 3, (_srgb_inv,) * 3, named=False)


def _curve(linear) -> ToneCurve:
    """``True`` linear, ``False`` sRGB (an untagged photo), or a curve."""
    if isinstance(linear, ToneCurve):
        return linear
    return LINEAR if linear else SRGB


def to_linear(v100: float, linear, ch: int = 0) -> float:
    c = _curve(linear)
    v = max(0.0, float(v100)) / 100.0
    # above 1 (a value over 100) stays linear in the value: never a cliff
    return c.to_light(v, ch) * (v if v > 1.0 else 1.0)


def from_linear(v: float, linear, ch: int = 0) -> float:
    return 100.0 * _curve(linear).to_value(float(v), ch)


def _table_curve(table: "Sequence[float]"):
    """A sampled ``curv`` (0-1 in, 0-1 out, rising) and its inverse."""
    n = len(table)
    xs = [i / (n - 1) for i in range(n)]
    ys = list(table)
    for i in range(1, n):                 # never falling, so it inverts
        ys[i] = max(ys[i], ys[i - 1])

    def lerp(x, a, b):
        import bisect
        i = min(max(bisect.bisect_right(a, x) - 1, 0), n - 2)
        span = a[i + 1] - a[i]
        t = 0.0 if span <= 0 else (x - a[i]) / span
        return b[i] + t * (b[i + 1] - b[i])
    return (lambda x: lerp(x, xs, ys)), (lambda y: lerp(y, ys, xs))


def _trc(data: bytes, offset: int, size: int):
    """``(forward, inverse)`` of one ICC tone curve tag, or None."""
    import struct
    kind = data[offset:offset + 4]
    if kind == b"curv":
        n = struct.unpack_from(">I", data, offset + 8)[0]
        if n == 0:
            return _ident, _ident
        if n == 1:
            g = struct.unpack_from(">H", data, offset + 12)[0] / 256.0
            if g <= 0:
                return None
            return (lambda x: x ** g), (lambda y: y ** (1.0 / g))
        vals = struct.unpack_from(f">{n}H", data, offset + 12)
        return _table_curve([v / 65535.0 for v in vals])
    if kind == b"para":
        from workflow.icc_convert import _eval_para
        func = struct.unpack_from(">H", data, offset + 8)[0]
        k = {0: 1, 1: 3, 2: 4, 3: 5, 4: 7}.get(func)
        if k is None:
            return None
        p = [struct.unpack_from(">i", data, offset + 12 + 4 * i)[0] / 65536.0
             for i in range(k)]
        return _table_curve([_eval_para(func, p, i / 4095.0)
                             for i in range(4096)])
    return None


def _profile_name(data: bytes, table) -> str:
    import struct
    off_size = table.get(b"desc")
    if not off_size:
        return ""
    off, size = off_size
    kind = data[off:off + 4]
    try:
        if kind == b"desc":
            n = struct.unpack_from(">I", data, off + 8)[0]
            return data[off + 12:off + 12 + n].split(b"\0")[0].decode(
                "latin-1").strip()
        if kind == b"mluc":
            count = struct.unpack_from(">I", data, off + 8)[0]
            ln, at = struct.unpack_from(">II", data, off + 16 + 4)
            if count:
                return data[off + at:off + at + ln].decode(
                    "utf-16-be", "replace").strip("\0 ")
    except (struct.error, UnicodeDecodeError):
        pass
    return ""


def _lut_neutral(data: bytes, offset: int, pcs: bytes):
    """The neutral axis of a ``lut16Type`` / ``lut8Type`` A2B0 table: the
    luminance Y (0-1, the table's own white = 1) of R = G = B = v, sampled
    at 256 values of v; None for any other table or a broken one.

    Capture One embeds its "No color correction" profile in every TIFF it
    exports that way (4.3.106, ~/Desktop/ChromIQ-work/2026-12-13_c1_test):
    a scanner profile with a Lab ``mft2`` A2B0 whose neutral axis is about
    gamma 1.8, while its ``rTRC`` / ``gTRC`` / ``bTRC`` (which the ICC
    specification uses only for matrix profiles, and which a CMM ignores
    when an A2B0 is there) bend the other way. Read through those curves,
    a middle grey of 123 became light 0.66 instead of 0.27."""
    import struct
    kind = data[offset:offset + 4]
    if kind not in (b"mft2", b"mft1"):
        return None
    nin, nout, grid = data[offset + 8], data[offset + 9], data[offset + 10]
    if nin != 3 or nout != 3 or grid < 2:
        return None
    if kind == b"mft2":
        n, m = struct.unpack_from(">HH", data, offset + 48)
        at, fmt, top = offset + 52, ">{}H", 65535.0
    else:
        n, m = 256, 256
        at, fmt, top = offset + 48, ">{}B", 255.0
    if n < 2 or m < 2:
        return None
    size = 2 if kind == b"mft2" else 1
    ins = struct.unpack_from(fmt.format(3 * n), data, at)
    at += 3 * n * size
    clut = struct.unpack_from(fmt.format(grid ** 3 * 3), data, at)
    at += grid ** 3 * 3 * size
    outs = struct.unpack_from(fmt.format(3 * m), data, at)

    def table(vals, k, cnt, x):
        x = min(1.0, max(0.0, x)) * (cnt - 1)
        i = min(int(x), cnt - 2)
        t = x - i
        a, b = vals[k * cnt + i], vals[k * cnt + i + 1]
        return (a + t * (b - a)) / top

    def at_grid(i, j, k, c):
        return clut[((i * grid + j) * grid + k) * 3 + c] / top

    def evaluate(v):
        x = [table(ins, c, n, v) * (grid - 1) for c in range(3)]
        i0 = [min(int(t), grid - 2) for t in x]
        f = [t - i for t, i in zip(x, i0)]
        out = []
        for c in range(3):
            acc = 0.0
            for di in (0, 1):
                for dj in (0, 1):
                    for dk in (0, 1):
                        w = ((f[0] if di else 1 - f[0])
                             * (f[1] if dj else 1 - f[1])
                             * (f[2] if dk else 1 - f[2]))
                        if w:
                            acc += w * at_grid(i0[0] + di, i0[1] + dj,
                                               i0[2] + dk, c)
            out.append(table(outs, c, m, acc))
        if pcs == b"XYZ ":
            # lut16 XYZ: 1.0 is 0x8000 of 0xFFFF
            return out[1] * (65535.0 / 32768.0 if size == 2 else 1.0)
        # Lab, the legacy 16-bit encoding (L* 100 at 0xFF00), or 8-bit
        lstar = out[0] * (65535.0 / 65280.0 if size == 2 else 1.0) * 100.0
        fy = (lstar + 16.0) / 116.0
        return fy ** 3 if fy ** 3 > 216.0 / 24389.0 else lstar * 27.0 / 24389.0

    ys = [evaluate(i / 255.0) for i in range(256)]
    white = ys[-1]
    if not white > 0:
        return None
    ys = [max(0.0, y / white) for y in ys]
    if ys[-1] - ys[0] < 0.5:            # no tone scale worth the name
        return None
    return ys


def curve_from_icc(data: bytes) -> "ToneCurve | None":
    """The tone curve of an RGB profile: the neutral axis of its A2B1 or
    A2B0 table when it has one (lut16 or lut8, as the ICC specification has
    a CMM use it), else its ``rTRC`` / ``gTRC`` / ``bTRC``; None when it has neither
    (an A2B0 of another kind and no curves, a broken profile)."""
    from workflow.icc_convert import _tag_table
    try:
        if len(data) < 132 or data[16:20] != b"RGB ":
            return None
        table = _tag_table(data)
        neutral = None
        # the colorimetric table first (A2B1), else the one every profile
        # with tables has (A2B0, perceptual; Capture One's has only that)
        for sig in (b"A2B1", b"A2B0"):
            if neutral is None and sig in table:
                neutral = _lut_neutral(data, table[sig][0], data[20:24])
        if neutral is not None:
            fwd, inv = _table_curve(neutral)
            parts = [(fwd, inv)] * 3
        else:
            parts = [_trc(data, *table[t]) if t in table else None
                     for t in (b"rTRC", b"gTRC", b"bTRC")]
    except Exception:  # noqa: BLE001 - a profile we cannot read names none
        return None
    if any(p is None for p in parts):
        return None
    name = _profile_name(data, table) or "?"
    return ToneCurve(name, tuple(p[0] for p in parts),
                     tuple(p[1] for p in parts))


#: How far (in 8-bit levels) a photo's own tone curve may put a value from
#: where the sRGB curve puts the same light, over the range the light check
#: judges (whites and middle greys, 40 % of the scale and up), before the
#: check converts the photo's values first (4.3.106). Adobe RGB (gamma 2.2)
#: stays within 1.5 levels there and is judged as it is; gamma 1.8
#: (ProPhoto, a Capture One "No color correction" export) is up to about
#: 18 off.
SRGB_LIKE_WITHIN = 2.0


def differs_from_srgb(curve) -> bool:
    """Does a photo's tone curve encode light clearly otherwise than the
    sRGB curve (:data:`SRGB_LIKE_WITHIN`)? False for linear (``True``), for
    an untagged photo (sRGB) and for a profile with the sRGB curve."""
    if not isinstance(curve, ToneCurve) or curve is SRGB or curve is LINEAR:
        return False
    worst = 0.0
    for i in range(102, 256):
        v = i / 255.0
        for ch in range(3):
            got = SRGB.to_value(curve.to_light(v, ch))
            worst = max(worst, abs(got - v) * 255.0)
    return worst > SRGB_LIKE_WITHIN


def to_srgb_scale(v100: float, curve, ch: int = 0) -> float:
    """A photo's value (0-100) as an sRGB photo of the same light reads it."""
    return from_linear(to_linear(v100, curve, ch), False, ch)


def embedded_profile(photo) -> bytes:
    """The colour profile embedded in a photo (TIFF, JPEG, PNG), or b""."""
    photo = Path(photo)
    try:
        import tifffile
        with tifffile.TiffFile(photo) as tf:
            tag = tf.pages[0].tags.get(34675)
            if tag is not None:
                return bytes(tag.value)
            return b""
    except Exception:  # noqa: BLE001 - not a TIFF: ask PIL
        pass
    try:
        from PIL import Image
        with Image.open(photo) as im:
            return bytes(im.info.get("icc_profile") or b"")
    except Exception:  # noqa: BLE001
        return b""


def tone_curve_of(photo) -> ToneCurve:
    """How to linearise a photo that is not a raw photo ChromIQ read: its
    own profile's tone curve, else sRGB."""
    data = embedded_profile(photo) if photo else b""
    return (curve_from_icc(data) if data else None) or SRGB


# ---- the smooth surface ----------------------------------------------------
def _terms(u: float, v: float, n: int) -> "list[float]":
    t = [1.0, u, v, u * u, u * v, v * v]
    if n > 6:
        t += [u ** 3, u * u * v, u * v * v, v ** 3,
              u ** 4, u * u * v * v, v ** 4]
    return t[:n]


@dataclass(frozen=True)
class Surface:
    """One smooth light surface per channel over a page's patch area."""

    coef: "tuple[tuple[float, ...], ...]"   # per channel
    nterms: int
    cx: float
    cy: float
    hw: float
    hh: float

    def at(self, x: float, y: float) -> "tuple[float, float, float]":
        u = (x - self.cx) / self.hw
        v = (y - self.cy) / self.hh
        t = _terms(u, v, self.nterms)
        return tuple(sum(a * b for a, b in zip(c, t))      # type: ignore
                     for c in self.coef)

    def middle(self) -> "tuple[float, float, float]":
        return self.at(self.cx, self.cy)

    def gain(self, x: float, y: float) -> "tuple[float, float, float]":
        mid, here = self.middle(), self.at(x, y)
        return tuple((m / h) if h > 0 else float("inf")      # type: ignore
                     for m, h in zip(mid, here))

    def corners(self) -> "list[tuple[float, float]]":
        return [(self.cx + sx * self.hw, self.cy + sy * self.hh)
                for sx in (-1, 1) for sy in (-1, 1)]

    def corner_loss_pct(self) -> float:
        """How much less light the darkest corner of the patch area got than
        its middle, in percent (the channels averaged)."""
        mid = sum(self.middle()) / 3.0
        if mid <= 0:
            return 0.0
        worst = min(sum(self.at(x, y)) / 3.0 for x, y in self.corners())
        return 100.0 * (1.0 - worst / mid)


def fit_surface(points: "Sequence[tuple[float, float, Sequence[float]]]",
                area: "tuple[float, float, float, float]",
                nterms: "int | None" = None) -> Surface:
    """Least-squares surface through ``(x, y, (r, g, b))`` points in LINEAR
    light. *area*: ``(x0, y0, x1, y1)`` of the page's patches, whose middle
    is the reference. Quadratic for a frame and cross (few points);
    quartic for a white sheet (a value at every patch)."""
    import numpy as np
    x0, y0, x1, y1 = area
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    hw, hh = max((x1 - x0) / 2.0, 1e-9), max((y1 - y0) / 2.0, 1e-9)
    n = nterms or (13 if len(points) >= 40 else 6)
    a = np.array([_terms((x - cx) / hw, (y - cy) / hh, n)
                  for x, y, _c in points], float)
    coef = []
    for ch in range(3):
        b = np.array([float(c[ch]) for _x, _y, c in points], float)
        sol, *_ = np.linalg.lstsq(a, b, rcond=None)
        coef.append(tuple(float(s) for s in sol))
    return Surface(tuple(coef), n, cx, cy, hw, hh)


def roughness_pct(surface: Surface,
                  points: "Sequence[tuple[float, float, Sequence[float]]]"
                  ) -> float:
    """The largest distance of a point from the surface, in percent of the
    surface there (channels averaged): small for a plain sheet."""
    worst = 0.0
    for x, y, c in points:
        s = sum(surface.at(x, y)) / 3.0
        if s > 0:
            worst = max(worst, 100.0 * abs(sum(c) / 3.0 - s) / s)
    return worst


# ---- the page's geometry ---------------------------------------------------
def cht_positions(cht: Path) -> "dict[str, tuple[float, float]]":
    """``{plain patch id: (x, y)}``, the box centres of a ``.cht``."""
    from core.text_io import read_text
    from workflow.cht_parser import parse_cht
    geom = parse_cht(read_text(Path(cht), lenient=True))
    return {plain_id(b.name): ((b.x1 + b.x2) / 2.0, (b.y1 + b.y2) / 2.0)
            for b in geom.patches}


def sample_sheet(sheet_tif: Path, cht: Path, corners
                 ) -> "dict[str, tuple[float, float, float]] | None":
    """The white sheet read at the chart's grid, ``{plain id: (R, G, B)}``
    on 0-100 like a ``scanin -o`` ``.val``: the mean of every patch box of
    *cht* (the window's sample-area copy), carried into the photo through
    the window's four corners. None when it cannot be done.

    Why not scanin: ``scanin -o -F`` still searches the picture for lines
    to work out its rotation, and a plain white sheet has none, so it ends
    with "Not enough valid lines to compute rotation angle" on every sheet
    that is really plain (measured 2026-12-13 with Argyll 3.5.0: with and
    without -p, -m, -a, and with noise). The corners already say where
    every box is."""
    try:
        import numpy as np
        import tifffile

        from core.text_io import read_text
        from workflow.cht_parser import parse_cht
        from workflow.lens_distortion import apply_homography, homography
        if not corners or len(corners) != 4:
            return None
        geom = parse_cht(read_text(Path(cht), lenient=True))
        boxes = list(geom.patches)
        if not boxes:
            return None
        fid = list(getattr(geom, "fiducials", []) or [])
        if len(fid) != 4:
            x0 = min(b.x1 for b in boxes)
            y0 = min(b.y1 for b in boxes)
            x1 = max(b.x2 for b in boxes)
            y1 = max(b.y2 for b in boxes)
            fid = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        hm = homography(np.asarray(fid, float), np.asarray(corners, float))
        img = tifffile.imread(str(sheet_tif))
        if img.ndim == 3 and img.shape[0] in (3, 4) \
                and img.shape[2] not in (3, 4):
            img = np.moveaxis(img, 0, -1)       # a planar TIFF
        if img.ndim != 3 or img.shape[2] < 3:
            return None
        full = float(np.iinfo(img.dtype).max) \
            if np.issubdtype(img.dtype, np.integer) else 1.0
        h, w = img.shape[:2]
        out: "dict[str, tuple[float, float, float]]" = {}
        for b in boxes:
            # the whole box, as scanin reads the window's sample-area .cht
            px, py = apply_homography(
                hm, np.array([b.x1, b.x2]), np.array([b.y1, b.y2]))
            xa, xb = sorted(int(round(v)) for v in px)
            ya, yb = sorted(int(round(v)) for v in py)
            xa, ya = max(xa, 0), max(ya, 0)
            xb, yb = min(max(xb, xa + 1), w), min(max(yb, ya + 1), h)
            if xa >= w or ya >= h:
                continue
            m = img[ya:yb, xa:xb, :3].reshape(-1, 3).astype(float).mean(0)
            out[plain_id(b.name)] = tuple(float(v) * 100.0 / full for v in m)
        return out or None
    except Exception:  # noqa: BLE001 - "not read", never a crash
        return None


def area_of(positions: "Mapping[str, tuple[float, float]]"
            ) -> "tuple[float, float, float, float]":
    xs = [p[0] for p in positions.values()]
    ys = [p[1] for p in positions.values()]
    return min(xs), min(ys), max(xs), max(ys)


# ---- the .ti3 --------------------------------------------------------------
def _fmt_like(value: float, token: str) -> str:
    """*value* with seven significant digits in plain form, as Argyll writes
    a ``.ti3`` value (``77.66959``, ``9.597483``)."""
    whole = len(str(int(abs(value)))) if abs(value) >= 1 else 1
    return f"{value:.{max(0, 7 - whole)}f}"


def read_ti3_rgb(ti3: Path) -> "dict[str, tuple[float, float, float]]":
    """``{plain SAMPLE_ID: (R, G, B)}`` of a scanner ``.ti3`` (0-100)."""
    out = {}
    lines, fields, ds, de = _ti3_table(ti3)
    isid = fields.index("SAMPLE_ID")
    irgb = [fields.index(c) for c in ("RGB_R", "RGB_G", "RGB_B")]
    for line in lines[ds + 1:de]:
        row = line.split()
        if len(row) <= max(isid, *irgb):
            continue
        out[plain_id(row[isid].strip('"'))] = tuple(float(row[i]) for i in irgb)
    return out


def _ti3_table(ti3: Path):
    from core.text_io import read_text
    lines = read_text(Path(ti3), lenient=True).splitlines()
    fs = next(i for i, ln in enumerate(lines)
              if ln.strip().upper() == "BEGIN_DATA_FORMAT")
    fields = [f.upper() for f in lines[fs + 1].split()]
    ds = next(i for i, ln in enumerate(lines)
              if ln.strip().upper() == "BEGIN_DATA")
    de = next(i for i, ln in enumerate(lines[ds:], ds)
              if ln.strip().upper() == "END_DATA")
    return lines, fields, ds, de


def write_corrected_ti3(ti3: Path,
                        gains: "Mapping[str, tuple[float, float, float]]",
                        linear) -> int:
    """Multiply each patch's ``RGB_*`` by its gain, in linear light, in
    place. Every other line stays as it was, and so do the line endings; a
    changed row is written back with single spaces between its cells.
    Returns the patches changed."""
    from core.text_io import read_text
    nl = "\r\n" if b"\r\n" in Path(ti3).read_bytes() else "\n"
    raw = read_text(Path(ti3), lenient=True)
    lines, fields, ds, de = _ti3_table(ti3)
    isid = fields.index("SAMPLE_ID")
    irgb = [fields.index(c) for c in ("RGB_R", "RGB_G", "RGB_B")]
    changed = 0
    for k in range(ds + 1, de):
        row = lines[k].split(" ")
        cells = [c for c in row if c != ""]
        if len(cells) <= max(isid, *irgb):
            continue
        g = gains.get(plain_id(cells[isid].strip('"')))
        if g is None:
            continue
        for ch, i in enumerate(irgb):
            v = from_linear(to_linear(float(cells[i]), linear, ch) * g[ch],
                            linear, ch)
            cells[i] = _fmt_like(min(v, 100.0), cells[i])
        trail = " " if lines[k].endswith(" ") else ""
        lines[k] = " ".join(cells) + trail
        changed += 1
    Path(ti3).write_text(nl.join(lines) + (nl if raw.endswith(("\n", "\r"))
                                           else ""), encoding="utf-8",
                         newline="")
    return changed


# ---- the two ways ----------------------------------------------------------
@dataclass(frozen=True)
class Correction:
    """What one page's correction found and did."""

    corner_loss_pct: float      # the darkest corner against the middle
    largest_gain_pct: float     # the largest brightening of any patch
    points: int                 # whites or sheet patches it was fitted to
    gains: "dict[str, tuple[float, float, float]]"
    #: the frame way only: how far a white patch, left out of the fit, is
    #: from what the others predict (the largest, percent); None when it is
    #: not told (the sheet way, or too few whites to leave one out)
    left_pct: "float | None" = None


def _gains(surface: Surface, positions) -> "dict[str, tuple[float, float, float]]":
    out = {}
    for sid, (x, y) in positions.items():
        g = surface.gain(x, y)
        if not all(0 < v <= MAX_GAIN and v >= 1.0 / MAX_GAIN for v in g):
            raise FallOffError("too-much",
                               pct=round(surface.corner_loss_pct()))
        out[sid] = g
    return out


def _correction(surface, positions, points) -> Correction:
    gains = _gains(surface, positions)
    largest = max((max(g) for g in gains.values()), default=1.0)
    return Correction(surface.corner_loss_pct(), 100.0 * (largest - 1.0),
                      len(points), gains)


def white_points(white_ids: Iterable[str], positions, device, linear):
    """``(x, y, linear rgb)`` of the white patches that were read."""
    out = []
    for sid in white_ids:
        sid = plain_id(sid)
        if sid in positions and sid in device:
            x, y = positions[sid]
            out.append((x, y, tuple(to_linear(v, linear, ch)
                                    for ch, v in enumerate(device[sid][:3]))))
    return out


def from_frame(white_ids: Iterable[str], positions, device,
               linear) -> Correction:
    """The frame and centre cross way. *white_ids*: the page's white frame
    and cross patches; *positions*: ``{id: (x, y)}`` of every patch of the
    page; *device*: ``{id: (R, G, B)}`` 0-100, as read."""
    pts = white_points(white_ids, positions, device, linear)
    if len(pts) < MIN_WHITES:
        raise FallOffError("too-few-whites", n=len(pts))
    surface = fit_surface(pts, area_of(positions))
    corr = _correction(surface, positions, pts)
    return replace(corr, left_pct=held_out_pct(pts, area_of(positions),
                                               surface.nterms))


def held_out_pct(points, area, nterms: "int | None" = None
                 ) -> "float | None":
    """THE FRAME WAY'S OWN CHECK (4.3.105 review B4). The surface through the
    white patches is smooth; light with a bright or dark spot is not, and
    the patches between the whites keep part of it (a hot spot: 39 % of it
    removed, 10 % left). Each white is left out of the fit once and compared
    with what the surface through the others predicts there: the largest
    difference, in percent. The white nearest each corner of the area is
    not left out: without it the surface would have to reach that corner
    from the inside, and on a strong smooth fall-off that guess alone was
    off by 5 to 10 % on frames under 40 whites (the review of 4.3.105).
    Measured on simulated frames of 47 whites: a smooth 30 % fall-off with
    0.3 to 1 % read noise gives 0.8 to 1.7, the same with a hot spot of 25 %
    gives 8.8 to 9.2; the limits are :func:`frame_left_warns`. None with
    fewer than :data:`HELD_OUT_MIN_WHITES` whites (too few to leave one
    out)."""
    if len(points) < HELD_OUT_MIN_WHITES:
        return None
    x0, y0, x1, y1 = area
    corners = {min(range(len(points)),
                   key=lambda i: (points[i][0] - cx) ** 2
                   + (points[i][1] - cy) ** 2)
               for cx, cy in ((x0, y0), (x1, y0), (x0, y1), (x1, y1))}
    worst = 0.0
    for i, (x, y, c) in enumerate(points):
        if i in corners:
            continue
        s = fit_surface(points[:i] + points[i + 1:], area, nterms)
        p = sum(s.at(x, y)) / 3.0
        if p > 0:
            worst = max(worst, 100.0 * abs(sum(c) / 3.0 - p) / p)
    return worst


def stops(light_ratio: float) -> float:
    """A ratio of light as exposure stops (EV): 0.5 is 1 stop less."""
    import math
    return abs(math.log2(light_ratio)) if light_ratio > 0 else 0.0


def ev_text(light_ratio: float) -> str:
    """:func:`stops` with one decimal, in the language's decimal mark."""
    from core.i18n import decimal_text
    return decimal_text(round(stops(light_ratio), 1), 1)


def estimate_from_frame(white_ids, positions, device, linear
                        ) -> "float | None":
    """The corner loss in percent, or None when it cannot be told (the
    light check's hint)."""
    try:
        pts = white_points(white_ids, positions, device, linear)
        if len(pts) < MIN_WHITES:
            return None
        return fit_surface(pts, area_of(positions)).corner_loss_pct()
    except Exception:  # noqa: BLE001 - only ever a hint
        return None


def from_sheet(sheet_values: "Mapping[str, Sequence[float]]", positions,
               linear) -> Correction:
    """The white-sheet way. *sheet_values*: ``{id: (R, G, B)}`` 0-100, the
    sheet read at this page's grid. Raises :class:`FallOffError` for a sheet
    that cannot be used."""
    vals = {plain_id(k): v for k, v in sheet_values.items()}
    common = [k for k in positions if k in vals]
    if len(common) < max(MIN_WHITES, len(positions) // 2):
        raise FallOffError("sheet-unreadable")
    clipped = sum(1 for k in common if max(vals[k][:3]) >= CLIP_AT)
    if clipped > SHEET_MAX_CLIPPED * len(common):
        raise FallOffError("sheet-clipped",
                           pct=round(100.0 * clipped / len(common)))
    pts = [(positions[k][0], positions[k][1],
            tuple(to_linear(v, linear, ch) for ch, v in enumerate(vals[k][:3])))
           for k in common]
    level = sum(sum(c) / 3.0 for _x, _y, c in pts) / len(pts)
    if level < SHEET_MIN_LEVEL:
        raise FallOffError("sheet-dark",
                           level=round(from_linear(level, linear, 1)))
    surface = fit_surface(pts, area_of(positions))
    rough = roughness_pct(surface, pts)
    if rough > SHEET_MAX_ROUGH_PCT:
        raise FallOffError("sheet-not-plain", pct=round(rough))
    return _correction(surface, positions, pts)


def light_left_pct(corr: Correction, white_ids: Iterable[str], positions,
                   device, linear) -> "float | None":
    """How uneven the chart's own white frame and centre cross patches still
    are once *corr* is applied: a smooth surface through them, its largest
    difference at the patch area's four corners from its middle, in percent
    (either way: too dark or too bright). None when nothing can be told:
    fewer than :data:`SHEET_CHECK_MIN_WHITES` of them were read, they do not
    reach all four quarters of the patch area, or most of them are clipped
    (a clipped white reads flat whatever the light, so it would make a good
    correction look like one that left the fall-off in). Fewer points let
    the fitted surface follow their noise out to the corners: a good sheet
    with 1.5 % noise on 6 to 12 whites read 24 to 1000 % (review, 4.4.05)."""
    pts = []
    clipped = 0
    for sid in white_ids:
        sid = plain_id(sid)
        if sid in positions and sid in device and sid in corr.gains:
            x, y = positions[sid]
            g = corr.gains[sid]
            if max(device[sid][:3]) >= CLIP_AT:
                clipped += 1
            pts.append((x, y, tuple(to_linear(v, linear, ch) * g[ch]
                                    for ch, v in enumerate(device[sid][:3]))))
    if len(pts) < SHEET_CHECK_MIN_WHITES or 2 * clipped > len(pts):
        return None
    x0, y0, x1, y1 = area_of(positions)
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    quarters = {(x < cx, y < cy) for x, y, _ in pts}
    if len(quarters) < 4:
        return None
    # quadratic, whatever the count: a frame alone does not pin a quartic
    # down (on a frame at the patch area's edge, (1 - u^2)(1 - v^2) is zero
    # everywhere, so the middle could be anything)
    surface = fit_surface(pts, area_of(positions), nterms=6)
    mid = sum(surface.middle()) / 3.0
    if mid <= 0:
        return None
    return 100.0 * max(abs(1.0 - (sum(surface.at(x, y)) / 3.0) / mid)
                       for x, y in surface.corners())


def check_sheet_evens_whites(corr: Correction, white_ids: Iterable[str],
                             positions, device, linear) -> None:
    """Refuse a white-sheet correction the chart's own white patches do not
    confirm (the 4.3.105 walkthrough: a sheet with a shadow on it, or one
    taken under other light, passed every check of the sheet alone and made
    the colours worse, or left most of the fall-off in). Nothing to check
    on a chart without a frame and centre cross."""
    left = light_left_pct(corr, white_ids, positions, device, linear)
    if left is not None and left > SHEET_MAX_LEFT_PCT:
        raise FallOffError("sheet-not-even", pct=round(left))


def image_size(path: Path) -> "tuple[int, int] | None":
    """``(width, height)`` in pixels of a TIFF (or any image Pillow opens),
    without decoding it; None when it cannot be told."""
    try:
        import tifffile
        with tifffile.TiffFile(str(path)) as tf:
            shape = tf.pages[0].shape
            return int(shape[1]), int(shape[0])
    except Exception:  # noqa: BLE001
        pass
    try:
        from PIL import Image
        Image.MAX_IMAGE_PIXELS = None
        with Image.open(path) as im:
            return im.size
    except Exception:  # noqa: BLE001
        return None


def check_sheet_matches(sheet: Path, photo: Path) -> None:
    """Refuse a sheet photo whose size is not the chart photo's."""
    a, b = image_size(sheet), image_size(photo)
    if a is None or b is None:
        raise FallOffError("sheet-unreadable")
    if a == b:
        return
    raise FallOffError("sheet-turned" if a == (b[1], b[0]) else "sheet-size",
                       w=a[0], h=a[1], cw=b[0], ch=b[1])


# ---- the window's words ----------------------------------------------------
def label() -> str:
    from core.i18n import tr
    return tr("Light fall-off correction:")


def choices() -> "list[tuple[str, str]]":
    from core.i18n import tr
    return [(OFF, tr("Off")),
            (FRAME, tr("From the frame and centre cross")),
            (SHEET, tr("From a photo of a plain white sheet"))]


def help_text() -> "tuple[str, str]":
    from core.i18n import tr
    return tr("Light fall-off correction"), "\n\n".join((
        tr("Most lenses, and many lights, give the corners of a photo less "
           "light than its middle. A patch in a darker corner then reads "
           "darker than it is, and the profile learns that. This option "
           "evens the light out before the profile is built. It changes only "
           "the values the profile is made from, never your photo."),
        tr("Off: the patches are used as they were read, as before."),
        tr("From the frame and centre cross: ChromIQ fits a smooth surface "
           "through the white patches of the chart's frame for camera photos "
           "and of its centre cross, and evens every patch out to the light "
           "of the middle. Offered only for a chart from Create Chart that "
           "has a frame for camera photos. Nothing extra to photograph, but "
           "it knows the light only where the white patches are: when the "
           "light has a brighter or darker spot between them, the log says "
           "so."),
        tr("From a photo of a plain white sheet: more exact. Right after the "
           "chart photo, without moving the camera, the light or the zoom, "
           "and with the same aperture and exposure, put a plain, matte white "
           "or light grey card where the chart was (it must cover the whole "
           "chart) and take a second photo. Choose that photo under “White "
           "sheet photo”. ChromIQ reads it at the same grid as the chart, the "
           "same way (a raw photo as a raw photo), smooths it and divides it "
           "out. It refuses a sheet photo that is clipped, too dark, not "
           "plain, turned or of another size, or one that does not even out "
           "the white patches of the chart's own frame and centre cross (a "
           "shadow on the sheet, or other light), and says why in the log."),
        tr("The log says how much less light the corners got than the middle "
           "and how much was corrected, in percent and in EV (exposure "
           "stops: 1 EV less is half the light). A photo that is not a raw photo "
           "ChromIQ read itself is decoded with the tone curve of its colour "
           "profile, or as sRGB when it has none. Better light "
           "and a lens closed to about f/8 are still the best cure: the "
           "correction cannot bring back detail that was too dark or "
           "clipped."),
    ))


def sheet_label() -> str:
    from core.i18n import tr
    return tr("White sheet photo:")


def sheet_placeholder() -> str:
    from core.i18n import tr
    return tr("Pick the photo of a plain white sheet…")


def sheet_help() -> "tuple[str, str]":
    from core.i18n import tr
    return tr("White sheet photo"), tr(
        "A photo of a plain, matte white or light grey card, taken right "
        "after the chart photo with the same camera, lens, aperture, "
        "exposure, distance and light, the card lying where the chart was "
        "and covering it all. A raw photo is read like a raw chart photo. "
        "This photo belongs to one build, so it is not saved with the "
        "defaults.")
