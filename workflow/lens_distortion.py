# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""Lens distortion: the model, the fit from the chart itself, the straightened
picture and the way patch boxes are carried back into the photo.

Part of the "Frame for camera photos" Beta (4.3.105). Nothing here runs unless
the user picks a distortion correction; Off never calls this module, so a read
with the correction Off is the same code as before.

THE MODEL. A radial polynomial around the image centre, in the convention of
Lensfun (so a model from the lens database and one fitted from the chart are
the same object)::

    r_d = r_u * P(r_u),   P(r) = c0 + c1 r + c2 r^2 + c3 r^3 + c4 r^4

``r_u`` is the distance from the centre in the STRAIGHT (corrected) picture,
``r_d`` the distance in the PHOTO, both divided by :attr:`RadialModel.unit`
pixels (Lensfun: half the shorter side of the calibration sensor). Lensfun's
models are special cases: ``poly3`` is ``P = 1 - k1 + k1 r^2``, ``poly5`` is
``P = 1 + k1 r^2 + k2 r^4``, ``ptlens`` is ``P = 1 - a - b - c + c r + b r^2 +
a r^3``. A negative ``k1`` is barrel distortion, a positive one pincushion.

WHY ONLY RADIAL, AND THE CENTRE FIXED. Tangential (decentring) terms of a
modern lens are an order of magnitude below the radial ones and are not in
Lensfun's database at all; and on a chart that fills part of the frame the
centre of distortion is almost interchangeable with the perspective the
homography already carries (measured on the simulated photos: freeing it moved
the fitted centre by tens of pixels while the residual changed by under 1 %).
A photo straight from the camera has its optical centre within a few pixels of
the image centre, which is what :func:`estimate_from_chart` assumes; a cropped
photo breaks that assumption and is not the case this Beta serves.

THE FIT FROM THE CHART. The chart is a grid of patches whose borders are
straight lines on paper. :func:`estimate_from_chart` measures, in the photo,
where the border between every pair of neighbouring patches with enough
contrast really is (a colour profile across the border, the half-way crossing
between the two patches' levels), and fits one homography (the camera's
viewpoint) and the radial terms together so that every measured border point
lies on its predicted border line. The residual is in patch pitches. Borders
between two patches of nearly the same colour are skipped, and so are the
outer edge of the patch area and anything around it, so a frame, a centre
cross or a table edge cannot pull the fit: they are patches like any other
(frame and cross patches give strong borders) or they are not used at all.

The fit is refused, with a machine-readable reason, when it cannot be trusted:
too few usable borders, borders only in part of the chart, a residual above
:data:`MAX_RMS_PITCH`, an uncertain bend (:data:`MAX_SIGMA_PITCH`) or a model
that folds back inside the image.

THE PICTURE. :func:`undistort_image` makes the straightened picture for the
preview; the user drags the straight mesh over it. How the patches are then
READ is in ``~/Desktop/ChromIQ-work/2026-12-12_lens/INTEGRATION.md``: the
measurement on simulated photos is there, and both routes are supported here
(:func:`undistort_image` for reading the straightened picture,
:func:`boxes_in_photo` for carrying the boxes back into the original).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Sequence

import numpy as np

from core.logger import get_logger

log = get_logger(__name__)

__all__ = [
    "RadialModel", "ChartFit", "EdgeSample", "estimate_from_chart",
    "undistort_image", "undistort_file", "boxes_in_photo", "load_image",
    "homography", "apply_homography", "grid_bend_pitch",
    "MAX_RMS_PITCH", "MAX_SIGMA_PITCH", "NEGLIGIBLE_PITCH", "MIN_EDGES",
    "MAX_CORNER_MOVE_PITCH", "cht_text",
]

#: A fit whose RMS border residual is above this (patch pitches) is refused:
#: the borders do not lie on any one lens model, so something other than the
#: lens bends them (a bowed or rippled sheet, a chart that is not the one in
#: the .cht). Judged on a last, WIDE look at every border (:data:`CHECK_WINDOW`)
#: after the fit, so the narrowing search windows cannot hide what does not
#: fit. Measured: a good fit is 0.002 to 0.016 (simulated, 900 to 4000 px)
#: and 0.003 (OpenCV's real chessboard photo); a sheet rippled by 0.3 of a
#: patch, or a 15-column .cht on a 16-column chart, is above 0.06.
MAX_RMS_PITCH = 0.05

#: ... and refused when more than this share of the borders found in that
#: last look are further than :data:`OUTLIER_PITCH` from the fitted lines.
MAX_OUTLIER_SHARE = 0.10
OUTLIER_PITCH = 0.10

#: The window of that last look (fraction of a patch either side).
CHECK_WINDOW = 0.40

#: The fit is refused when the standard error of the bend it corrects, at the
#: chart's corners, is above this (patch pitches): the chart covers too little
#: of the frame, or too few borders were found, to pin the lens down.
MAX_SIGMA_PITCH = 0.05

#: A bend below this (patch pitches, at the worst patch) is reported as "no
#: correction needed"; the model is still returned.
NEGLIGIBLE_PITCH = 0.05

#: Fewer usable borders than this and the fit is refused.
MIN_EDGES = 40

#: The fitted grid's corners may end at most this far (patch pitches) from the
#: corners the fit started from. The fit straightens the grid; it must never
#: carry it onto the neighbouring patches (a grid one patch out fits every
#: border just as well, so only the distance can tell, as in photo_fit).
MAX_CORNER_MOVE_PITCH = 0.6

#: A gap between two patches wider than this share of a patch is a spacer:
#: each patch's edge is then measured on its own (see :func:`_pair`); a
#: narrower one is measured as one border, half-way between its two steps
#: (:data:`SPACER_TWO_STEPS_PX`). Simulated (900 px wide, 16 x 11 patches):
#: gaps of 5 % to 30 % fit within 3 % of the true k1. Before the two steps
#: (4.3.105) a gap of 12 to 15 % was refused here, and so was every photo of
#: ChromIQ's own camera chart.
SPACER_MIN_SHARE = 0.15

#: A narrow gap (up to :data:`SPACER_MIN_SHARE` of a patch) that is at least
#: this wide in the photo is measured as the two steps it is (patch to gap,
#: gap to patch) and the border put half-way between them. Without it the
#: half-way crossing between the two patches' levels lands on whichever of
#: the two edges has the bigger step, so each border was half a gap off, one
#: way or the other by its colours: on ChromIQ's own camera chart (rows 1 mm
#: apart, 12 % of a patch, about 12 px in a photo) that put 40 % of the row
#: borders 0.06 of a patch off and every photo, a straight one included, was
#: refused as "not one lens" (the 4.3.105 walkthrough). Below this width the
#: two steps are one blur and the crossing is used as before, so a photo that
#: small (the camera chart under about 550 px across) can still be refused.
SPACER_TWO_STEPS_PX = 3.0

#: The search windows (fractions of a patch, either side of the predicted
#: border) of the successive measuring rounds. The first is wide because the
#: user's corners were placed on a bent grid: half-way along an edge the
#: straight prediction can be off by a third of a patch at 8 % distortion.
WINDOWS = (0.45, 0.30, 0.20, 0.14)


# ---------------------------------------------------------------------------
# the model
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class RadialModel:
    """``r_d = r_u * P(r_u)`` around *centre*, radii in units of *unit* px."""

    coeffs: tuple = (1.0, 0.0, 0.0, 0.0, 0.0)
    centre: tuple = (0.0, 0.0)
    unit: float = 1.0
    source: str = ""             # "chart", "lensfun", ... (for the log)
    note: str = ""               # e.g. the Lensfun model and its parameters

    # ----------------------------------------------------------- constructors
    @classmethod
    def poly5(cls, k1, k2=0.0, *, centre, unit, **kw) -> "RadialModel":
        return cls((1.0, 0.0, float(k1), 0.0, float(k2)), tuple(centre), float(unit), **kw)

    @classmethod
    def poly3(cls, k1, *, centre, unit, **kw) -> "RadialModel":
        return cls((1.0 - k1, 0.0, float(k1), 0.0, 0.0), tuple(centre), float(unit), **kw)

    @classmethod
    def ptlens(cls, a, b, c, *, centre, unit, **kw) -> "RadialModel":
        return cls((1.0 - a - b - c, float(c), float(b), float(a), 0.0),
                   tuple(centre), float(unit), **kw)

    @classmethod
    def identity(cls, width: int, height: int) -> "RadialModel":
        return cls(centre=((width - 1) / 2.0, (height - 1) / 2.0),
                   unit=min(width, height) / 2.0, source="none")

    @staticmethod
    def default_frame(width: int, height: int) -> "tuple[tuple, float]":
        """``(centre, unit)`` of the frame :func:`estimate_from_chart` fits in:
        the image centre and half the shorter side (Lensfun's unit for a photo
        taken on the calibration sensor)."""
        return ((width - 1) / 2.0, (height - 1) / 2.0), min(width, height) / 2.0

    # ----------------------------------------------------------------- maths
    @property
    def is_identity(self) -> bool:
        return (abs(self.coeffs[0] - 1.0) < 1e-12
                and all(abs(c) < 1e-12 for c in self.coeffs[1:]))

    def factor(self, r):
        """``P(r)``: how much a radius is stretched, ``r`` in model units."""
        c = self.coeffs
        r = np.asarray(r, float)
        return c[0] + r * (c[1] + r * (c[2] + r * (c[3] + r * c[4])))

    def _dfactor(self, r):
        c = self.coeffs
        return c[1] + r * (2 * c[2] + r * (3 * c[3] + r * 4 * c[4]))

    def forward(self, x, y):
        """STRAIGHT (corrected) image coordinates -> PHOTO coordinates."""
        cx, cy = self.centre
        dx = (np.asarray(x, float) - cx) / self.unit
        dy = (np.asarray(y, float) - cy) / self.unit
        f = self.factor(np.hypot(dx, dy))
        return cx + dx * f * self.unit, cy + dy * f * self.unit

    def inverse(self, x, y, iterations: int = 12):
        """PHOTO coordinates -> STRAIGHT coordinates (Newton on the radius).
        NaN where the model has no inverse (it folds back)."""
        cx, cy = self.centre
        dx = (np.asarray(x, float) - cx) / self.unit
        dy = (np.asarray(y, float) - cy) / self.unit
        rd = np.hypot(dx, dy)
        ru = rd.copy()
        for _ in range(iterations):
            g = ru * self.factor(ru) - rd
            dg = self.factor(ru) + ru * self._dfactor(ru)
            dg = np.where(np.abs(dg) < 1e-9, np.nan, dg)
            ru = ru - g / dg
        bad = ~np.isfinite(ru) | (np.abs(ru * self.factor(ru) - rd) > 1e-6) | (ru < 0)
        s = np.where(rd > 1e-12, ru / np.where(rd > 1e-12, rd, 1.0), 1.0 / self.coeffs[0])
        s = np.where(bad, np.nan, s)
        return cx + dx * s * self.unit, cy + dy * s * self.unit

    def monotonic_up_to(self, r_max: float, steps: int = 400) -> bool:
        """True when ``r_d`` keeps growing with ``r_u`` up to *r_max* (model
        units): a model that folds back maps two points onto one."""
        r = np.linspace(0.0, max(r_max, 1e-6), steps)
        return bool(np.all(self.factor(r) + r * self._dfactor(r) > 0.05))

    def image_corner_radius(self, width: int, height: int) -> float:
        cx, cy = self.centre
        return max(math.hypot(x - cx, y - cy)
                   for x in (0, width - 1) for y in (0, height - 1)) / self.unit

    def shift_at(self, x, y):
        """How far (px) the lens moves a straight-image point."""
        fx, fy = self.forward(x, y)
        return np.hypot(np.asarray(fx) - x, np.asarray(fy) - y)

    def max_shift_px(self, width: int, height: int) -> float:
        """The largest shift anywhere in the frame (on its border)."""
        xs = np.linspace(0, width - 1, 64)
        ys = np.linspace(0, height - 1, 64)
        pts = np.concatenate([np.stack([xs, np.zeros_like(xs)], 1),
                              np.stack([xs, np.full_like(xs, height - 1)], 1),
                              np.stack([np.zeros_like(ys), ys], 1),
                              np.stack([np.full_like(ys, width - 1), ys], 1)])
        return float(np.max(self.shift_at(pts[:, 0], pts[:, 1])))

    def percent_at_corner(self, width: int, height: int) -> float:
        """The radial stretch at the frame's corner, in percent (negative =
        barrel): the one number a log line can carry."""
        r = self.image_corner_radius(width, height)
        return float((self.factor(r) - 1.0) * 100.0)

    def with_frame(self, centre, unit) -> "RadialModel":
        """The same lens, expressed for another centre/unit (used when a
        database model, normalised for the calibration sensor, is put on a
        photo of another size)."""
        # r_old = r_new * unit / self.unit, and r_d scales the same way, so
        # P_new(r) = P_old(r * unit / self.unit): c_i' = c_i (unit / self.unit)^i
        f = float(unit) / self.unit
        c = self.coeffs
        new = tuple(c[i] * f ** i for i in range(5))
        return RadialModel(new, tuple(centre), float(unit), self.source, self.note)


# ---------------------------------------------------------------------------
# homographies
# ---------------------------------------------------------------------------
def homography(src, dst) -> np.ndarray:
    """The 3x3 homography mapping *src* points onto *dst* (least squares for
    more than four)."""
    src = np.asarray(src, float)
    dst = np.asarray(dst, float)
    # Hartley normalisation, so a fit over a few hundred points is stable.
    def norm(p):
        m = p.mean(0)
        s = math.sqrt(2) / max(np.sqrt(((p - m) ** 2).sum(1)).mean(), 1e-12)
        t = np.array([[s, 0, -s * m[0]], [0, s, -s * m[1]], [0, 0, 1]])
        return t, (p - m) * s
    ts, s = norm(src)
    td, d = norm(dst)
    a = np.zeros((2 * len(s), 9))
    a[0::2, 0:2] = s; a[0::2, 2] = 1
    a[0::2, 6:8] = -d[:, :1] * s; a[0::2, 8] = -d[:, 0]
    a[1::2, 3:5] = s; a[1::2, 5] = 1
    a[1::2, 6:8] = -d[:, 1:] * s; a[1::2, 8] = -d[:, 1]
    _, _, vt = np.linalg.svd(a)
    h = vt[-1].reshape(3, 3)
    h = np.linalg.inv(td) @ h @ ts
    if abs(h[2, 2]) < 1e-15:
        raise ValueError("degenerate homography")
    return h / h[2, 2]


def apply_homography(h, x, y):
    x = np.asarray(x, float); y = np.asarray(y, float)
    d = h[2, 0] * x + h[2, 1] * y + h[2, 2]
    return ((h[0, 0] * x + h[0, 1] * y + h[0, 2]) / d,
            (h[1, 0] * x + h[1, 1] * y + h[1, 2]) / d)


def _bbox(boxes) -> tuple:
    return (min(b.x1 for b in boxes), min(b.y1 for b in boxes),
            max(b.x2 for b in boxes), max(b.y2 for b in boxes))


def _bbox_corners(bb):
    x0, y0, x1, y1 = bb
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def _pitch_cht(boxes) -> float:
    cx = np.array([(b.x1 + b.x2) / 2.0 for b in boxes])
    cy = np.array([(b.y1 + b.y2) / 2.0 for b in boxes])
    if len(cx) < 2:
        return 0.0
    d2 = (cx[:, None] - cx[None, :]) ** 2 + (cy[:, None] - cy[None, :]) ** 2
    np.fill_diagonal(d2, np.inf)
    return float(np.median(np.sqrt(d2.min(1))))


def grid_bend_pitch(points_cht, points_img, pitch_px) -> "tuple[float, float]":
    """How far (patch pitches) the image points are from the best STRAIGHT
    grid through them: (worst, mean). A straight mesh cannot do better than
    this on a photo whose patches sit at *points_img*."""
    h = homography(points_cht, points_img)
    x, y = apply_homography(h, points_cht[:, 0], points_cht[:, 1])
    d = np.hypot(x - points_img[:, 0], y - points_img[:, 1]) / pitch_px
    return float(d.max()), float(d.mean())


# ---------------------------------------------------------------------------
# images
# ---------------------------------------------------------------------------
def _read_native(path) -> "tuple[np.ndarray, bytes | None]":
    """``(array (H, W, C) in the file's own dtype, embedded ICC profile or
    None)``. Planar TIFFs are turned pixel-interleaved; grey + alpha keeps the
    grey; a 16-bit grey PNG stays 16-bit."""
    p = Path(path)
    icc = None
    if p.suffix.lower() in (".tif", ".tiff"):
        import tifffile
        with tifffile.TiffFile(str(p)) as tf:
            series = tf.series[0]
            a = series.asarray()
            axes = series.axes
            tag = tf.pages[0].tags.get(34675)          # InterColorProfile
            if tag is not None:
                icc = bytes(tag.value)
        if a.ndim == 4:                               # several pages/samples: the first
            a = a[0]; axes = axes[1:]
        if a.ndim == 3 and axes.startswith("S"):      # planar: (S, Y, X)
            a = np.moveaxis(a, 0, -1)
    else:
        from PIL import Image
        Image.MAX_IMAGE_PIXELS = None
        with Image.open(p) as im:
            icc = im.info.get("icc_profile")
            if im.mode in ("I;16", "I;16B", "I;16L"):
                a = np.asarray(im).astype(np.uint16)
            elif im.mode in ("L", "LA"):
                a = np.asarray(im.convert("L"))
            else:
                a = np.asarray(im.convert("RGB"))
    if a.ndim == 2:
        a = a[:, :, None]
    if a.shape[2] == 2:                               # grey + alpha
        a = a[:, :, :1]
    elif a.shape[2] > 3:
        a = a[:, :, :3]
    return a, icc


def _full_scale(dtype) -> float:
    return float(np.iinfo(dtype).max) if np.issubdtype(dtype, np.integer) else 1.0


def load_image(path) -> "tuple[np.ndarray, float]":
    """``(float32 array (H, W, C) scaled 0..1, full scale)``. TIFFs keep their
    16 bits (tifffile); everything else goes through Pillow."""
    a, _ = _read_native(path)
    full = _full_scale(a.dtype)
    return a.astype(np.float32) / np.float32(full), full


def _bilinear(img, x, y, fill=0.0):
    """Sample *img* (H, W, C) at float pixel coordinates (pixel centres at
    integers). Outside the image: *fill*."""
    h, w = img.shape[:2]
    x = np.asarray(x, np.float64); y = np.asarray(y, np.float64)
    ok = (x >= 0) & (y >= 0) & (x <= w - 1) & (y <= h - 1) & np.isfinite(x) & np.isfinite(y)
    xc = np.clip(np.nan_to_num(x), 0, w - 1); yc = np.clip(np.nan_to_num(y), 0, h - 1)
    x0 = np.minimum(np.floor(xc).astype(np.int64), w - 2 if w > 1 else 0)
    y0 = np.minimum(np.floor(yc).astype(np.int64), h - 2 if h > 1 else 0)
    fx = (xc - x0)[..., None].astype(np.float32)
    fy = (yc - y0)[..., None].astype(np.float32)
    x1 = np.minimum(x0 + 1, w - 1); y1 = np.minimum(y0 + 1, h - 1)
    out = ((img[y0, x0] * (1 - fx) + img[y0, x1] * fx) * (1 - fy)
           + (img[y1, x0] * (1 - fx) + img[y1, x1] * fx) * fy)
    if not ok.all():
        out = np.where(ok[..., None], out, np.float32(fill))
    return out


def undistort_image(img: np.ndarray, model: RadialModel, *, scale: float = 1.0,
                    fill: float = 0.0, rows_per_chunk: int = 256) -> np.ndarray:
    """The STRAIGHT picture: every output pixel looked up in the photo through
    :meth:`RadialModel.forward`, bilinear. Same frame as the photo (same
    centre, same pixel size), so the corners the user places on it are in the
    model's straight coordinates; *scale* < 1 makes a smaller preview of the
    same frame (output pixel ``(i, j)`` is straight pixel ``((j + .5) / scale
    - .5, (i + .5) / scale - .5)``). Float32 out, the input's range."""
    h, w = img.shape[:2]
    if img.ndim == 2:
        img = img[:, :, None]
    oh, ow = max(1, int(round(h * scale))), max(1, int(round(w * scale)))
    out = np.empty((oh, ow, img.shape[2]), np.float32)
    src = img.astype(np.float32, copy=False)
    xs = (np.arange(ow) + 0.5) / scale - 0.5
    for i0 in range(0, oh, rows_per_chunk):
        i1 = min(oh, i0 + rows_per_chunk)
        ys = (np.arange(i0, i1) + 0.5) / scale - 0.5
        gx, gy = np.meshgrid(xs, ys)
        fx, fy = model.forward(gx, gy)
        out[i0:i1] = _bilinear(src, fx, fy, fill)
    return out


def undistort_file(src, dst, model: RadialModel) -> Path:
    """Write the straightened photo as a TIFF in the source's own sample
    format (8-bit stays 8-bit, a 16-bit linear raw TIFF stays 16-bit, float
    stays float; a 32-bit integer file is written as 16-bit), rounded, never
    rescaled, with the source's embedded ICC profile. For the "read the
    straightened picture" route."""
    import tifffile
    a, icc = _read_native(src)
    full = _full_scale(a.dtype)
    out = undistort_image(a.astype(np.float32) / np.float32(full), model)
    if np.issubdtype(a.dtype, np.floating):
        q = out.astype(np.float32)
    else:
        dtype = a.dtype if a.dtype in (np.uint8, np.uint16) else np.uint16
        top = _full_scale(dtype)
        q = np.clip(np.rint(out * top), 0, top).astype(dtype)
    if q.shape[2] == 1:
        q = q[:, :, 0]
    dst = Path(dst)
    kw = {"iccprofile": icc} if icc else {}
    tifffile.imwrite(str(dst), q, photometric="rgb" if q.ndim == 3 else "minisblack", **kw)
    return dst


# ---------------------------------------------------------------------------
# measuring the patch borders
# ---------------------------------------------------------------------------
@dataclass
class EdgeSample:
    """One patch border: where it is on paper and where it was found."""

    m: np.ndarray            # midpoint on paper (.cht units)
    t: np.ndarray            # direction along the border (.cht, unit)
    n: np.ndarray            # direction across it (.cht, unit)
    half: float              # half its usable length (.cht units)
    depth: float             # the thinner patch's size across it (.cht units)
    found: "np.ndarray | None" = None   # measured point (photo px)
    normal: "np.ndarray | None" = None  # photo-space unit normal
    pitch_px: float = 0.0               # the patch size across it, photo px
    gap: float = 0.0                    # a narrow spacer inside it (.cht units)


def _pair(end_a, start_b, along, half, depth, vertical) -> "list[EdgeSample]":
    """The border(s) between a patch ending at *end_a* and the next starting
    at *start_b*. Touching patches share one border. With a spacer between
    them (more than :data:`SPACER_MIN_SHARE` of a patch) each patch's own edge is a border of its
    own, measured against the spacer: one line half-way would sit on neither
    edge, and which one the search found would change from border to border
    (review finding 11)."""
    t = np.array([0.0, 1.0]) if vertical else np.array([1.0, 0.0])
    n = np.array([1.0, 0.0]) if vertical else np.array([0.0, 1.0])

    def at(c, d):
        m = np.array([c, along]) if vertical else np.array([along, c])
        return EdgeSample(m, t, n, half, d)
    gap = start_b - end_a
    # (a hair of tolerance: a chart drawn with spacers of exactly that share
    # must not be split for some borders and not for others by rounding)
    if gap <= SPACER_MIN_SHARE * depth * (1 + 1e-6):
        e = at((end_a + start_b) / 2.0, depth)
        e.gap = max(0.0, float(gap))
        return [e]
    # the plateaus are read 0.12 to 0.38 of "depth" either side: keep the
    # spacer side inside the spacer
    d = min(depth, 2.0 * gap)
    return [at(end_a, d), at(start_b, d)]


def _edges(boxes, gap_frac: float = 0.35) -> "list[EdgeSample]":
    """Every border between two neighbouring patches (right and lower
    neighbour of each box, so each border once). Neighbours may have a gap of
    up to *gap_frac* of a patch between them (charts with spacers)."""
    out = []
    bx = np.array([[b.x1, b.y1, b.x2, b.y2] for b in boxes], float)
    for i, (x1, y1, x2, y2) in enumerate(bx):
        w, h = x2 - x1, y2 - y1
        # right neighbour
        gap = bx[:, 0] - x2
        ov = np.minimum(bx[:, 3], y2) - np.maximum(bx[:, 1], y1)
        cand = np.where((gap > -0.05 * w) & (gap < gap_frac * w) & (ov > 0.5 * h))[0]
        cand = cand[cand != i]
        if len(cand):
            j = cand[np.argmin(gap[cand])]
            ya, yb = max(y1, bx[j, 1]), min(y2, bx[j, 3])
            out += _pair(x2, bx[j, 0], (ya + yb) / 2, (yb - ya) / 2.0,
                         min(w, bx[j, 2] - bx[j, 0]), vertical=True)
        gap = bx[:, 1] - y2
        ov = np.minimum(bx[:, 2], x2) - np.maximum(bx[:, 0], x1)
        cand = np.where((gap > -0.05 * h) & (gap < gap_frac * h) & (ov > 0.5 * w))[0]
        cand = cand[cand != i]
        if len(cand):
            j = cand[np.argmin(gap[cand])]
            xa, xb = max(x1, bx[j, 0]), min(x2, bx[j, 2])
            out += _pair(y2, bx[j, 1], (xa + xb) / 2, (xb - xa) / 2.0,
                         min(h, bx[j, 3] - bx[j, 1]), vertical=False)
    return out


def _measure(img, edges, mapping, window: float, *, n_lines: int = 7,
             min_contrast: float = 0.03) -> int:
    """Find every border in the photo near where *mapping* (paper -> photo)
    puts it. Fills ``found``/``normal``/``pitch_px``; returns how many."""
    if not edges:
        return 0
    m = np.array([e.m for e in edges]); t = np.array([e.t for e in edges])
    n = np.array([e.n for e in edges]); half = np.array([e.half for e in edges])
    depth = np.array([e.depth for e in edges])
    eps = 0.25 * depth
    px, py = mapping(m[:, 0], m[:, 1])
    ax, ay = mapping(m[:, 0] + n[:, 0] * eps, m[:, 1] + n[:, 1] * eps)
    bx, by = mapping(m[:, 0] - n[:, 0] * eps, m[:, 1] - n[:, 1] * eps)
    nv = np.stack([ax - bx, ay - by], 1)
    scale = np.hypot(nv[:, 0], nv[:, 1]) / (2 * eps)          # px per .cht unit
    nv = nv / np.maximum(np.hypot(nv[:, 0], nv[:, 1]), 1e-12)[:, None]
    dpx = depth * scale                                        # patch size, px
    # Profile: from -0.9 to +0.9 of a patch across the border, 0.5 px steps
    # (but at most 241 samples), averaged over n_lines lines along it.
    ns = 241
    span = 0.9 * dpx
    s = np.linspace(-1.0, 1.0, ns)[None, :] * span[:, None]    # (E, ns)
    taus = np.linspace(-0.55, 0.55, n_lines)
    prof = 0.0
    for tau in taus:
        qx = m[:, 0] + t[:, 0] * tau * half
        qy = m[:, 1] + t[:, 1] * tau * half
        cx, cy = mapping(qx, qy)
        X = cx[:, None] + s * nv[:, 0:1]
        Y = cy[:, None] + s * nv[:, 1:2]
        prof = prof + _bilinear(img, X, Y, np.nan)
    prof = prof / len(taus)                                    # (E, ns, C)
    ds = (2 * span / (ns - 1))                                 # px per sample
    found = 0
    for k, e in enumerate(edges):
        e.found = None
        pr = prof[k]
        if not np.all(np.isfinite(pr)):
            continue
        g = np.abs(np.gradient(pr, axis=0)).sum(1)
        # a little smoothing so noise does not make peaks
        ker = np.array([1, 2, 3, 2, 1], float); ker /= ker.sum()
        g = np.convolve(g, ker, mode="same")
        win = np.abs(s[k]) <= window * dpx[k]
        gpx = e.gap * scale[k]
        if gpx >= SPACER_TWO_STEPS_PX:
            sp = _two_steps(pr, g, s[k], dpx[k], gpx, window, min_contrast)
            if sp is None:
                continue
            e.found = np.array([px[k] + sp * nv[k, 0], py[k] + sp * nv[k, 1]])
            e.normal = nv[k]
            e.pitch_px = float(dpx[k])
            found += 1
            continue
        idx = np.where(win[1:-1] & (g[1:-1] >= g[:-2]) & (g[1:-1] > g[2:]))[0] + 1
        if not len(idx):
            continue
        strong = idx[g[idx] >= 0.3 * g[idx].max()]
        p = strong[np.argmin(np.abs(s[k][strong]))]
        sp = s[k][p]
        # plateaus either side of the peak: 0.12..0.38 of a patch away
        lo = (s[k] >= sp - 0.38 * dpx[k]) & (s[k] <= sp - 0.12 * dpx[k])
        hi = (s[k] >= sp + 0.12 * dpx[k]) & (s[k] <= sp + 0.38 * dpx[k])
        if lo.sum() < 3 or hi.sum() < 3:
            continue
        A = np.median(pr[lo], 0); B = np.median(pr[hi], 0)
        diff = B - A
        contrast = float(np.abs(diff).max())
        noise = float(max(pr[lo].std(0).max(), pr[hi].std(0).max()))
        if contrast < min_contrast or noise > 0.25 * contrast:
            continue
        tt = (pr - A) @ diff / float(diff @ diff)
        # the 0.5 crossing nearest the peak
        a0 = max(0, p - int(0.12 * dpx[k] / ds[k]) - 1)
        a1 = min(ns - 1, p + int(0.12 * dpx[k] / ds[k]) + 1)
        seg = tt[a0:a1 + 1] - 0.5
        cross = np.where(np.sign(seg[:-1]) != np.sign(seg[1:]))[0]
        if not len(cross):
            continue
        c = cross[np.argmin(np.abs(cross + a0 - p))]
        f = seg[c] / (seg[c] - seg[c + 1])
        sc = s[k][a0 + c] + f * ds[k]
        e.found = np.array([px[k] + sc * nv[k, 0], py[k] + sc * nv[k, 1]])
        e.normal = nv[k]
        e.pitch_px = float(dpx[k])
        found += 1
    return found


def _two_steps(pr, g, s, dpx, gpx, window, min_contrast):
    """Where a border with a narrow spacer in it is: half-way between its two
    steps (patch to spacer, spacer to patch), *gpx* apart. *pr* is the
    profile across it, *g* its smoothed gradient, *s* the positions (px from
    the predicted border). ``None`` when the two steps are not both there
    with contrast and little noise (a patch the colour of the spacer shows
    one step only, and one step cannot say which side of the gap it is)."""
    ns = len(s)
    reach = window * dpx + gpx / 2.0
    pk = np.where((np.abs(s[1:-1]) <= reach) & (g[1:-1] >= g[:-2])
                  & (g[1:-1] > g[2:]))[0] + 1
    if len(pk) < 2:
        return None
    pk = pk[g[pk] >= 0.3 * g[pk].max()]
    best = None
    for i in range(len(pk)):
        for j in range(i + 1, len(pk)):
            sep = s[pk[j]] - s[pk[i]]
            if not (0.6 * gpx <= sep <= 1.4 * gpx):
                continue
            mid = (s[pk[i]] + s[pk[j]]) / 2.0
            if abs(mid) <= window * dpx and (best is None or abs(mid) < abs(best[0])):
                best = (mid, pk[i], pk[j])
    if best is None:
        return None
    _, a, b = best

    def sub(q):
        # the peak to a fraction of a sample (a parabola through three)
        if q <= 0 or q >= ns - 1:
            return s[q]
        y0, y1, y2 = g[q - 1], g[q], g[q + 1]
        den = y0 - 2 * y1 + y2
        f = 0.5 * (y0 - y2) / den if den < 0 else 0.0
        return s[q] + max(-0.5, min(0.5, f)) * (s[1] - s[0])
    sa, sb = sub(a), sub(b)
    lo = (s >= sa - 0.38 * dpx) & (s <= sa - 0.12 * dpx)
    hi = (s >= sb + 0.12 * dpx) & (s <= sb + 0.38 * dpx)
    inner = (s >= sa + 0.25 * (sb - sa)) & (s <= sb - 0.25 * (sb - sa))
    if lo.sum() < 3 or hi.sum() < 3 or inner.sum() < 1:
        return None
    A = np.median(pr[lo], 0); B = np.median(pr[hi], 0); M = np.median(pr[inner], 0)
    contrast = float(min(np.abs(M - A).max(), np.abs(B - M).max()))
    noise = float(max(pr[lo].std(0).max(), pr[hi].std(0).max()))
    if contrast < min_contrast or noise > 0.25 * contrast:
        return None
    return float((sa + sb) / 2.0)


# ---------------------------------------------------------------------------
# the fit
# ---------------------------------------------------------------------------
@dataclass
class ChartFit:
    """What :func:`estimate_from_chart` found, and whether it may be used."""

    ok: bool = False
    reason: str = ""                       # machine-readable refusal reason
    model: "RadialModel | None" = None
    #: the patch area's four corners (TL, TR, BR, BL, as the .cht) in the
    #: STRAIGHT picture: where the straight mesh belongs
    corners_straight: list = field(default_factory=list)
    #: the same four corners in the PHOTO
    corners_photo: list = field(default_factory=list)
    k1: float = 0.0
    k2: float = 0.0
    n_edges: int = 0                       # borders measured
    n_used: int = 0                        # borders the robust fit kept
    rms_pitch: float = 0.0                 # RMS border residual, last wide look
    #: how far the patches sit from the best straight grid in the photo
    #: (patch pitches, worst patch): what the correction is worth
    bend_pitch: float = 0.0
    #: standard error of that bend from the fit
    sigma_pitch: float = 0.0
    #: the stretch at the chart's farthest patch corner, percent (- = barrel)
    percent_at_chart: float = 0.0
    needed: bool = True                    # False: bend below NEGLIGIBLE_PITCH
    #: how far the fitted grid's corners are from the given ones (pitches)
    corner_move_pitch: float = 0.0
    #: share of the borders further than OUTLIER_PITCH from the fitted lines
    outlier_share: float = 0.0

    def log_line(self) -> str:
        if not self.ok:
            return f"lens distortion from the chart: refused ({self.reason})"
        return (f"lens distortion from the chart: {self.percent_at_chart:+.2f} % at the "
                f"chart's corners (k1 {self.k1:+.5f}, k2 {self.k2:+.5f}), grid bend "
                f"{self.bend_pitch:.3f} of a patch (+/- {self.sigma_pitch:.3f}), "
                f"{self.n_used} of {self.n_edges} borders, residual "
                f"{self.rms_pitch:.3f} of a patch"
                + ("" if self.needed else "; no correction needed"))


def _params_to_maps(p, qc, qs, centre, unit, nk):
    """Unpack: p[:8] the normalised homography, p[8:8+nk] the radial terms."""
    hn = np.append(p[:8], 1.0).reshape(3, 3)
    k1 = p[8] if nk >= 1 else 0.0
    k2 = p[9] if nk >= 2 else 0.0

    def straight(x, y):
        xn = (np.asarray(x, float) - qc[0]) / qs
        yn = (np.asarray(y, float) - qc[1]) / qs
        u, v = apply_homography(hn, xn, yn)
        return centre[0] + u * unit, centre[1] + v * unit

    def photo(x, y):
        u, v = straight(x, y)
        du = (u - centre[0]) / unit; dv = (v - centre[1]) / unit
        r2 = du * du + dv * dv
        f = 1.0 + k1 * r2 + k2 * r2 * r2
        return centre[0] + du * f * unit, centre[1] + dv * f * unit

    return straight, photo, k1, k2


def _lm(resid, p0, iters=60, lam=1e-3):
    """Levenberg-Marquardt with a numeric Jacobian (SciPy is not a
    dependency). *resid* returns weighted residuals."""
    p = np.asarray(p0, float).copy()
    r = resid(p)
    cost = float(r @ r)
    for _ in range(iters):
        J = np.empty((len(r), len(p)))
        for i in range(len(p)):
            h = 1e-6 * max(1.0, abs(p[i]))
            q = p.copy(); q[i] += h
            J[:, i] = (resid(q) - r) / h
        A = J.T @ J; g = J.T @ r
        improved = False
        for _ in range(10):
            try:
                step = np.linalg.solve(A + lam * np.diag(np.diag(A) + 1e-12), -g)
            except np.linalg.LinAlgError:
                lam *= 10; continue
            q = p + step
            rq = resid(q)
            cq = float(rq @ rq)
            if np.isfinite(cq) and cq < cost:
                p, r, cost = q, rq, cq
                lam = max(lam / 5, 1e-9)
                improved = True
                break
            lam *= 10
        if not improved or np.abs(step).max() < 1e-10:
            break
    J = np.empty((len(r), len(p)))
    for i in range(len(p)):
        h = 1e-6 * max(1.0, abs(p[i]))
        q = p.copy(); q[i] += h
        J[:, i] = (resid(q) - r) / h
    return p, r, J


def estimate_from_chart(image, boxes: Sequence, corners: Sequence, *,
                        centre=None, unit=None, fit_k2="auto",
                        windows: Sequence[float] = WINDOWS) -> ChartFit:
    """Fit the lens from the chart's own patch borders.

    *image*: a float array (H, W, C) on 0..1, or a path. *boxes*: the .cht
    patch boxes (``x1, y1, x2, y2``, y down). *corners*: the patch area's four
    corners in the photo (TL, TR, BR, BL of the boxes' bounding box), as the
    user or Auto align placed them on the uncorrected photo. *fit_k2*: True,
    False or "auto" (kept when it is significant, see below).
    """
    if not isinstance(image, np.ndarray):
        image, _ = load_image(image)
    if image.ndim == 2:
        image = image[:, :, None]
    h_img, w_img = image.shape[:2]
    if len(list(corners)) != 4 or len(boxes) < 4:
        return ChartFit(reason="nothing-to-fit")
    dc, du = RadialModel.default_frame(w_img, h_img)
    centre = tuple(centre) if centre is not None else dc
    unit = float(unit) if unit is not None else du
    bb = _bbox(boxes)
    qc = ((bb[0] + bb[2]) / 2.0, (bb[1] + bb[3]) / 2.0)
    qs = max(bb[2] - bb[0], bb[3] - bb[1]) / 2.0
    pitch = _pitch_cht(boxes)
    edges = _edges(boxes)
    if len(edges) < MIN_EDGES:
        return ChartFit(reason="too-few-borders", n_edges=len(edges))

    # start: the homography through the user's corners, no lens
    src = [((x - qc[0]) / qs, (y - qc[1]) / qs) for x, y in _bbox_corners(bb)]
    dst = [((x - centre[0]) / unit, (y - centre[1]) / unit) for x, y in corners]
    try:
        h0 = homography(src, dst)
    except (ValueError, np.linalg.LinAlgError):
        return ChartFit(reason="bad-corners")
    p = np.concatenate([h0.flatten()[:8], [0.0, 0.0]])
    nk = 2 if fit_k2 is True else 1

    def fit(p, nk, used):
        ms = np.array([e.m for e in used]); fs = np.array([e.found for e in used])
        nn = np.array([e.normal for e in used]); pp = np.array([e.pitch_px for e in used])
        w = np.ones(len(used))

        def resid_raw(q):
            _, photo, _, _ = _params_to_maps(q, qc, qs, centre, unit, nk)
            x, y = photo(ms[:, 0], ms[:, 1])
            return ((x - fs[:, 0]) * nn[:, 0] + (y - fs[:, 1]) * nn[:, 1]) / pp

        def resid(q):
            return resid_raw(q) * w
        q = p[:8 + nk]
        for _ in range(4):                       # IRLS, Tukey biweight
            q, r, J = _lm(resid, q)
            # the weights come from the UNWEIGHTED residuals: dividing the
            # weighted ones by w would make a rejected border (w = 0) look
            # like a perfect fit and bring it back (review finding 4)
            raw = resid_raw(q)
            sig = max(1.4826 * float(np.median(np.abs(raw[w > 0]))), 0.01)
            u = raw / (4.685 * sig)
            w = np.sqrt(np.where(np.abs(u) < 1, (1 - u * u) ** 2, 0.0))
        q, r, J = _lm(resid, q)
        raw = resid_raw(q)
        return q, raw, w > 0, J, w

    used = []
    for wnd in windows:
        _, photo, _, _ = _params_to_maps(np.concatenate([p[:8 + nk], [0.0] * (2 - nk)]),
                                         qc, qs, centre, unit, 2)
        n_found = _measure(image, edges, photo, wnd)
        used = [e for e in edges if e.found is not None]
        if len(used) < MIN_EDGES:
            return ChartFit(reason="too-few-borders", n_edges=n_found)
        q, raw, keep, J, w = fit(p, nk, used)
        p = np.concatenate([q, [0.0] * (2 - nk)])

    # the second radial term: kept only when it is clearly needed
    if fit_k2 == "auto":
        q2, raw2, keep2, J2, w2 = fit(np.concatenate([p[:9], [0.0]]), 2, used)
        dof = max(1, int(keep2.sum()) - 10)
        s2 = float((raw2[keep2] ** 2).sum()) / dof
        try:
            cov2 = np.linalg.inv(J2.T @ J2) * s2
            t_k2 = abs(q2[9]) / math.sqrt(max(cov2[9, 9], 1e-30))
        except np.linalg.LinAlgError:
            t_k2 = 0.0
        if t_k2 > 4.0:
            nk, q, raw, keep, J, w = 2, q2, raw2, keep2, J2, w2
            p = q2
    n_used = int(keep.sum())
    dof = max(1, n_used - (8 + nk))
    straight, photo, k1, k2 = _params_to_maps(np.concatenate([p[:8 + nk], [0.0] * (2 - nk)]),
                                              qc, qs, centre, unit, 2)
    # THE CHECK: one wide look at every border around the fitted lines, and
    # every border found there counts (no robust weights, no narrow window)
    _measure(image, edges, photo, CHECK_WINDOW)
    seen = [e for e in edges if e.found is not None]
    if seen:
        ms = np.array([e.m for e in seen]); fs = np.array([e.found for e in seen])
        nn = np.array([e.normal for e in seen]); pp = np.array([e.pitch_px for e in seen])
        x, y = photo(ms[:, 0], ms[:, 1])
        r_all = np.abs((x - fs[:, 0]) * nn[:, 0] + (y - fs[:, 1]) * nn[:, 1]) / pp
        # the RMS of the borders on the lines, and separately the share off
        # them: a few marked patches must not make a good fit look bad
        inl = r_all[r_all <= OUTLIER_PITCH]
        rms = float(np.sqrt(np.mean(inl ** 2))) if len(inl) else float("inf")
        outliers = float(np.mean(r_all > OUTLIER_PITCH))
    else:
        rms, outliers = float("inf"), 1.0
    model = RadialModel.poly5(k1, k2, centre=centre, unit=unit, source="chart")
    corners_straight = [tuple(map(float, straight(x, y))) for x, y in _bbox_corners(bb)]
    corners_photo = [tuple(map(float, photo(x, y))) for x, y in _bbox_corners(bb)]

    # what the correction is worth: the patch centres' distance from the best
    # straight grid through them, in the photo
    mc = np.array([((b.x1 + b.x2) / 2, (b.y1 + b.y2) / 2) for b in boxes])
    pxy = np.stack(photo(mc[:, 0], mc[:, 1]), 1)
    sxy = np.stack(straight(mc[:, 0], mc[:, 1]), 1)
    # the patch pitch in straight-picture pixels, measured where the patches
    # are (median nearest-neighbour distance), not at the .cht's origin
    d2 = ((sxy[:, None, :] - sxy[None, :, :]) ** 2).sum(-1)
    np.fill_diagonal(d2, np.inf)
    pitch_px = float(np.median(np.sqrt(d2.min(1))))
    bend, _ = grid_bend_pitch(mc, pxy, pitch_px)

    # its uncertainty: the radial terms' covariance carried to the bend
    sigma = 0.0
    try:
        cov = np.linalg.inv(J.T @ J) * (float((raw[keep] ** 2).sum()) / dof)
        ck = cov[8:8 + nk, 8:8 + nk]
        grads = []
        for i in range(nk):
            dk = [0.0, 0.0]; dk[i] = 1e-4
            m2 = RadialModel.poly5(k1 + dk[0], k2 + dk[1], centre=centre, unit=unit)
            px2 = np.stack(m2.forward(sxy[:, 0], sxy[:, 1]), 1)
            b2, _ = grid_bend_pitch(mc, px2, pitch_px)
            grads.append((b2 - bend) / 1e-4)
        g = np.array(grads)
        sigma = math.sqrt(max(float(g @ ck @ g), 0.0))
    except np.linalg.LinAlgError:
        sigma = float("inf")

    # coverage: borders kept in at least 7 of the 9 thirds-by-thirds cells
    um = np.array([e.m for e, k in zip(used, keep) if k])
    cells = set()
    if len(um):
        cx = np.clip(((um[:, 0] - bb[0]) / (bb[2] - bb[0]) * 3).astype(int), 0, 2)
        cy = np.clip(((um[:, 1] - bb[1]) / (bb[3] - bb[1]) * 3).astype(int), 0, 2)
        cells = set(zip(cx.tolist(), cy.tolist()))
    cr = max(math.hypot(x - centre[0], y - centre[1]) for x, y in corners_straight) / unit
    pct = float((model.factor(cr) - 1.0) * 100.0)
    res = ChartFit(model=model, corners_straight=corners_straight,
                   corners_photo=corners_photo, k1=float(k1), k2=float(k2),
                   n_edges=len(used), n_used=n_used, rms_pitch=rms,
                   bend_pitch=bend, sigma_pitch=sigma, percent_at_chart=pct,
                   needed=bend >= NEGLIGIBLE_PITCH, outlier_share=outliers)
    # the fit may straighten the grid, not move it onto other patches: the
    # corners it ends at (in the photo) stay within MAX_CORNER_MOVE_PITCH of
    # the ones it was given
    moved = max(math.dist(a, b) for a, b in zip(corners_photo, corners)) / max(pitch_px, 1e-9)
    res.corner_move_pitch = float(moved)
    if n_used < MIN_EDGES:
        res.reason = "too-few-borders"
    elif moved > MAX_CORNER_MOVE_PITCH:
        res.reason = "grid-moved"
    elif len(cells) < 7:
        res.reason = "borders-in-part-of-the-chart"
    elif rms > MAX_RMS_PITCH or outliers > MAX_OUTLIER_SHARE:
        res.reason = "borders-not-on-one-lens"
    elif not (sigma <= MAX_SIGMA_PITCH):
        res.reason = "uncertain"
    elif not model.monotonic_up_to(model.image_corner_radius(w_img, h_img)):
        res.reason = "model-folds-back"
    else:
        res.ok = True
    log.info(res.log_line())
    return res


# ---------------------------------------------------------------------------
# carrying boxes back into the photo (reading without resampling)
# ---------------------------------------------------------------------------
def boxes_in_photo(boxes: Sequence, corners_straight: Sequence,
                   model: RadialModel) -> "tuple[list, list]":
    """``(boxes, corners)`` such that reading the ORIGINAL photo with these
    boxes under these four corners (one homography, as ``scanin -F`` does)
    samples where the straight mesh placed on the corrected picture puts each
    patch.

    Each box keeps its name and is moved (and scaled per axis, by the local
    stretch of the lens) so that its centre lands on the patch's true place
    in the photo. *corners* are the straight corners carried through the lens;
    the boxes are expressed in the .cht's own units under the homography
    those corners define."""
    from workflow.cht_parser import ChtBox
    bb = _bbox(boxes)
    src = _bbox_corners(bb)
    hs = homography(src, corners_straight)
    cs = np.asarray(corners_straight, float)
    cp = np.stack(model.forward(cs[:, 0], cs[:, 1]), 1)
    g = homography(src, cp)
    gi = np.linalg.inv(g)

    def through(x, y):
        u, v = apply_homography(hs, x, y)
        a, b = model.forward(u, v)
        return apply_homography(gi, a, b)

    out = []
    for b in boxes:
        mx, my = (b.x1 + b.x2) / 2.0, (b.y1 + b.y2) / 2.0
        w, h = b.x2 - b.x1, b.y2 - b.y1
        cx, cy = through(mx, my)
        ex = np.subtract(through(mx + w / 2, my), through(mx - w / 2, my))
        ey = np.subtract(through(mx, my + h / 2), through(mx, my - h / 2))
        nw = float(abs(ex[0])); nh = float(abs(ey[1]))
        out.append(ChtBox(b.name, float(cx - nw / 2), float(cy - nh / 2),
                          float(cx + nw / 2), float(cy + nh / 2)))
    return out, [tuple(map(float, c)) for c in cp]


def cht_text(boxes: Sequence, fiducials: Sequence, *, box_shrink: float = 0.0,
             header: str = "ChromIQ: patch boxes carried through the lens") -> str:
    """A ``.cht`` with one ``X`` line per box (the format ChromIQ's own
    scanner targets use) and the ``F`` line on *fiducials* (TL, TR, BR, BL in
    the .cht's units). For :func:`boxes_in_photo`: *fiducials* are the
    ORIGINAL patch area's corners, because the moved boxes are expressed
    under the homography those corners define."""
    lines = [f"# {header}", f"BOXES {len(boxes)}",
             "  F _ _ " + " ".join(f"{x:.4f} {y:.4f}" for x, y in fiducials)]
    for b in boxes:
        lines.append(f"  X {b.name} {b.name} _ _ {b.x2 - b.x1:.4f} {b.y2 - b.y1:.4f} "
                     f"{b.x1:.4f} {b.y1:.4f} 0 0")
    lines += ["", f"BOX_SHRINK {box_shrink:.4f}"]
    # scanin insists on the edge lists even when -F places the chart; they
    # are only used for recognition, so the boxes' own edges serve
    xs = sorted({round(v, 3) for b in boxes for v in (b.x1, b.x2)})
    ys = sorted({round(v, 3) for b in boxes for v in (b.y1, b.y2)})
    lines.append(f"XLIST {len(xs)}")
    lines += [f"  {v:.3f} 1 1.0" for v in xs]
    lines.append(f"YLIST {len(ys)}")
    lines += [f"  {v:.3f} 1 1.0" for v in ys]
    lines.append("")
    return "\n".join(lines)

