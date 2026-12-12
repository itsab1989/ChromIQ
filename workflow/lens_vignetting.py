# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""LIGHT FALL-OFF FROM THE LENS DATABASE (the two extra fall-off modes).

Basti, 2026-12-12, agreed: the light fall-off correction of the scanner and
camera window (``workflow/fall_off.py``: Off / frame and centre cross / white
sheet) gets two more ways:

* ``"lens"``, **From the lens database**: the lens's own vignetting, Lensfun's
  ``pa`` model (``C_d = C_s (1 + k1 r^2 + k2 r^4 + k3 r^6)``) interpolated to
  the photo's focal length, aperture and distance, divided out of every
  patch. Offered ONLY for a raw photo whose lens is found in the database
  WITH vignetting data: a camera JPEG or a developed TIFF may already be
  corrected, and correcting it again would brighten the corners twice.
* ``"lens+frame"``, **Lens database, then frame and centre cross**: the
  lens's vignetting first, then what is left (the light: a lamp to one side,
  a window) fitted to the white frame and cross patches as the frame way
  does, and divided out too. When what is left is large, the lens and the
  light disagree (the lens was taken for another one, or the light is very
  uneven), and :attr:`Combined.disagree` asks the window to say so in the
  log.

Everything works as ``fall_off`` does: on the patch values of the read
``.ti3`` in linear light, never on the user's photo, and every gain is
normalised to the middle of the chart (the brightness there stays as it
was). The gains are ``{patch id: (r, g, b)}``, the form
``fall_off.write_corrected_ti3`` takes.

The lens model needs each patch's position in the ORIGINAL photo, in pixels
of the picture the lens database is scaled to (the whole raw as LibRaw
develops it). When the patches were read from the straightened picture
(``lens_distortion``), carry them back with ``RadialModel.forward`` first.

Nothing here touches Qt; :class:`LensFallOffError` carries a code the window
turns into its message.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Mapping, Sequence

import numpy as np

#: The two modes this adds to ``fall_off.MODES`` (setting values).
LENS, LENS_FRAME = "lens", "lens+frame"

#: A correction larger than this (the light halved) is not made: as
#: ``fall_off.MAX_GAIN``.
MAX_GAIN = 2.0
#: The frame and cross need this many white patches read (``fall_off``).
MIN_WHITES = 6
#: With the lens taken out, a RING left over (the light left differs between
#: the chart's middle and its corners in the same way on every side) of more
#: than this, in percent, means the lens and the white patches disagree: the
#: lens was most likely taken for another one. A lamp to one side leaves a
#: slope, not a ring, and is not counted here.
RING_DISAGREE_PCT = 5.0
#: Light left more uneven than this over the chart (largest departure from
#: its middle, percent), whatever its shape, is "very uneven light".
UNEVEN_PCT = 25.0
#: The distance assumed when the camera did not write one: a chart is shot
#: from about a metre.
DEFAULT_DISTANCE_M = 1.0
#: A gamma-encoded photo is taken as gamma 2.2 (``fall_off.GAMMA``).
GAMMA = 2.2


class LensFallOffError(ValueError):
    """The correction was not made. ``code``: ``too-much``,
    ``too-few-whites``, ``positions-missing``."""

    def __init__(self, code: str, **values):
        super().__init__(code)
        self.code = code
        self.values = values


def _lin(v100: float, linear: bool) -> float:
    v = max(0.0, float(v100)) / 100.0
    return v if linear else v ** GAMMA


# ---------------------------------------------------------------------------
# is the mode offered for this photo?
# ---------------------------------------------------------------------------
@dataclass
class LensVignetting:
    """The lens's light fall-off on one photo."""

    lens_name: str
    focal: float
    aperture: float
    distance: float
    distance_assumed: bool
    width: int
    height: int
    params: "tuple[float, float, float]"
    illumination: Callable = field(repr=False)     # (x, y) px -> C_d / C_s

    def corner_loss_pct(self) -> float:
        """How much less light the photo's corner gets than its centre."""
        return 100.0 * (1.0 - float(self.illumination(0.0, 0.0)))

    def log_line(self) -> str:
        dist = (f"{self.distance:g} m (assumed)" if self.distance_assumed
                else f"{self.distance:g} m")
        k1, k2, k3 = self.params
        return (f"light fall-off from the lens database: {self.lens_name} at "
                f"{self.focal:g} mm, f/{self.aperture:g}, {dist}; "
                f"{self.corner_loss_pct():.0f} % less light in the photo's corners "
                f"(pa k1 {k1:+.4f}, k2 {k2:+.4f}, k3 {k3:+.4f})")


def for_photo(path, db, width: int, height: int, info=None
              ) -> "tuple[LensVignetting | None, str]":
    """``(LensVignetting, "")`` when the database way may be offered for
    *path*, else ``(None, reason)``. *width*, *height*: the photo as
    developed (the whole sensor). *db*: a ``LensDatabase``; *info*: a
    ``PhotoInfo`` already read (else it is read here).

    Reasons: ``not-raw`` (a JPEG or TIFF may be corrected already),
    ``no-lens-name``, ``lens-not-in-database``, ``no-close-match``,
    ``ambiguous``, ``no-vignetting-data``, ``no-focal-length``,
    ``no-aperture``."""
    from workflow.lensfun_db import vignetting_for
    from workflow.photo_exif import read_photo_info
    from workflow.raw_photo import is_raw
    if not is_raw(path):
        return None, "not-raw"
    info = info or read_photo_info(Path(path))
    if not info.has_lens:
        return None, "no-lens-name"
    m = db.match(info.lens_model, lens_make=info.lens_make, make=info.make,
                 model=info.model)
    if not m.ok:
        return None, m.reason or "lens-not-in-database"
    if m.ambiguous:
        return None, "ambiguous"
    lens = m.lens
    if not lens.vignetting:
        return None, "no-vignetting-data"
    if not info.focal_mm:
        return None, "no-focal-length"
    if not info.f_number:
        return None, "no-aperture"
    dist = info.distance_m if info.distance_m and info.distance_m > 0 else None
    crop = info.crop_factor or (m.camera.crop if m.camera else None)
    fn = vignetting_for(lens, info.focal_mm, info.f_number, width, height,
                        camera_crop=crop, distance=dist or DEFAULT_DISTANCE_M)
    if fn is None:
        return None, "no-vignetting-data"
    name = (lens.model if lens.model.lower().startswith(lens.maker.lower())
            else f"{lens.maker} {lens.model}").strip()
    return LensVignetting(name, float(info.focal_mm),
                          float(info.f_number), dist or DEFAULT_DISTANCE_M,
                          dist is None, int(width), int(height),
                          tuple(fn.params), fn), ""          # type: ignore[attr-defined]


# ---------------------------------------------------------------------------
# the gains
# ---------------------------------------------------------------------------
def _middle(positions: Mapping[str, "tuple[float, float]"]) -> "tuple[float, float]":
    xs = [p[0] for p in positions.values()]
    ys = [p[1] for p in positions.values()]
    return (min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0


def _check(g: float, loss_pct: float) -> None:
    if not (1.0 / MAX_GAIN <= g <= MAX_GAIN):
        raise LensFallOffError("too-much", pct=round(loss_pct))


def lens_gains(lv: LensVignetting, photo_positions: Mapping[str, "tuple[float, float]"],
               photo_middle: "tuple[float, float] | None" = None
               ) -> "dict[str, tuple[float, float, float]]":
    """``{id: (g, g, g)}``: the gain that undoes the lens's fall-off at each
    patch, normalised to the chart's middle (*photo_middle*, default the
    middle of the patches' extent in the photo). The lens model is grey: the
    same gain for each channel."""
    if not photo_positions:
        raise LensFallOffError("positions-missing")
    mx, my = photo_middle or _middle(photo_positions)
    ref = float(lv.illumination(mx, my))
    ids = list(photo_positions)
    xy = np.array([photo_positions[k] for k in ids], float)
    ill = np.asarray(lv.illumination(xy[:, 0], xy[:, 1]), float)
    out = {}
    worst = 100.0 * (1.0 - float(ill.min()) / ref)
    for k, i in zip(ids, ill):
        g = ref / float(i) if i > 0 else float("inf")
        _check(g, worst)
        out[k] = (g, g, g)
    return out


# ---- the light that is left: the frame way's surface ----------------------
def _terms(u, v):
    return np.stack([np.ones_like(u), u, v, u * u, u * v, v * v], -1)


@dataclass(frozen=True)
class LightSurface:
    """A quadratic light surface per channel over the page's patch area (as
    ``fall_off.fit_surface`` for a frame and cross)."""

    coef: np.ndarray        # (3, 6)
    cx: float
    cy: float
    hw: float
    hh: float

    def at(self, x, y) -> np.ndarray:
        u = (np.asarray(x, float) - self.cx) / self.hw
        v = (np.asarray(y, float) - self.cy) / self.hh
        return _terms(u, v) @ self.coef.T           # (..., 3)

    def gain(self, x, y) -> np.ndarray:
        return self.at(self.cx, self.cy) / self.at(x, y)

    def ring_pct(self) -> float:
        """The part of the surface that is the same on every side, at the
        patch area's corners, in percent of the middle (channels averaged):
        the u^2 and v^2 terms. Below 0: the corners darker."""
        c = self.coef.mean(0)
        return 100.0 * float((c[3] + c[5]) / c[0])

    def largest_departure_pct(self, area) -> "tuple[float, float]":
        """``(largest |departure|, its sign)`` of the surface from its middle
        over *area*'s corners, edge middles and middle, channels averaged."""
        x0, y0, x1, y1 = area
        gx, gy = np.meshgrid(np.linspace(x0, x1, 9), np.linspace(y0, y1, 9))
        rel = self.at(gx, gy).mean(-1) / self.at(self.cx, self.cy).mean() - 1.0
        k = np.unravel_index(np.argmax(np.abs(rel)), rel.shape)
        return 100.0 * abs(float(rel[k])), float(np.sign(rel[k]))


def fit_light(points: Sequence["tuple[float, float, Sequence[float]]"], area) -> LightSurface:
    x0, y0, x1, y1 = area
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    hw, hh = max((x1 - x0) / 2.0, 1e-9), max((y1 - y0) / 2.0, 1e-9)
    p = np.array([(x, y) for x, y, _c in points], float)
    a = _terms((p[:, 0] - cx) / hw, (p[:, 1] - cy) / hh)
    b = np.array([c[:3] for _x, _y, c in points], float)
    coef, *_ = np.linalg.lstsq(a, b, rcond=None)
    return LightSurface(coef.T.copy(), cx, cy, hw, hh)


def _area(positions) -> "tuple[float, float, float, float]":
    xs = [p[0] for p in positions.values()]
    ys = [p[1] for p in positions.values()]
    return min(xs), min(ys), max(xs), max(ys)


@dataclass
class Combined:
    """What "lens database, then frame and centre cross" found and did."""

    gains: "dict[str, tuple[float, float, float]]"
    lens_loss_pct: float        # the lens's fall-off over the chart, darkest patch
    light_left_pct: float       # the light left after the lens, largest departure
    light_left_sign: float      # +1: the edges brighter than the middle after the lens
    ring_left_pct: float        # the ring part of what is left (lens mismatch), signed
    frame_only_loss_pct: float  # what the frame way alone saw (largest departure)
    whites: int
    disagree: bool
    #: the frame way's own gains (the same quadratic surface over the same
    #: whites, no lens): what the window uses instead when :attr:`disagree`
    #: says the lens is most likely the wrong one. Measured with the real
    #: database (an RF 35mm photo at f/2.8 given the RF 85mm's data): the
    #: combination was 1.15 % off at worst, the frame way alone 0.23 %
    frame_gains: "dict[str, tuple[float, float, float]]" = field(default_factory=dict)

    def log_line(self) -> str:
        line = (f"light fall-off: lens database then frame and centre cross: the "
                f"lens {self.lens_loss_pct:.1f} %, the light left after it "
                f"{self.light_left_pct:.1f} % of which {self.ring_left_pct:+.1f} % "
                f"the same on every side ({self.whites} white patches; the frame "
                f"and cross alone saw {self.frame_only_loss_pct:.1f} %)")
        if self.disagree:
            line += (". WARNING: the lens database and the white patches disagree "
                     "(more than {ring:g} % left the same on every side, or more than "
                     "{uneven:g} % left at all). Either the lens was taken for "
                     "another one, or the light on the chart is very uneven"
                     ).format(ring=RING_DISAGREE_PCT, uneven=UNEVEN_PCT)
        return line


def combined(lv: LensVignetting, white_ids: Iterable[str],
             cht_positions: Mapping[str, "tuple[float, float]"],
             photo_positions: Mapping[str, "tuple[float, float]"],
             device: Mapping[str, Sequence[float]], linear: bool,
             photo_middle: "tuple[float, float] | None" = None) -> Combined:
    """The lens first, then the light left over from the white frame and
    cross. *cht_positions*: ``{id: (x, y)}`` of every patch on the page in
    .cht units (where the light surface is fitted, as the frame way does);
    *photo_positions*: the same patches in photo pixels (for the lens);
    *device*: ``{id: (R, G, B)}`` 0-100, as read."""
    lg = lens_gains(lv, photo_positions, photo_middle)
    whites = [k for k in white_ids if k in cht_positions and k in device and k in lg]
    if len(whites) < MIN_WHITES:
        raise LensFallOffError("too-few-whites", n=len(whites))
    area = _area(cht_positions)
    raw_pts = [(*cht_positions[k], [_lin(v, linear) for v in device[k][:3]]) for k in whites]
    after = [(x, y, [c * lg[k][i] for i, c in enumerate(cs)])
             for k, (x, y, cs) in zip(whites, raw_pts)]
    light = fit_light(after, area)
    alone = fit_light(raw_pts, area)
    left, sign = light.largest_departure_pct(area)
    frame_loss, _s = alone.largest_departure_pct(area)
    ids = list(cht_positions)
    xy = np.array([cht_positions[k] for k in ids], float)
    lgain = light.gain(xy[:, 0], xy[:, 1])
    out = {}
    lens_loss = 100.0 * (1.0 - 1.0 / max(g[0] for g in lg.values()))
    agains = alone.gain(xy[:, 0], xy[:, 1])
    frame_gains = {k: tuple(float(v) for v in g) for k, g in zip(ids, agains)}
    for k, lgk in zip(ids, lgain):
        if k not in lg:
            continue
        g = tuple(float(lg[k][c] * lgk[c]) for c in range(3))
        for v in g:
            _check(v, max(lens_loss, left))
        out[k] = g
    ring = light.ring_pct()
    return Combined(out, lens_loss, left, sign, ring, frame_loss, len(whites),
                    abs(ring) > RING_DISAGREE_PCT or left > UNEVEN_PCT, frame_gains)


def lens_only(lv: LensVignetting, photo_positions, photo_middle=None
              ) -> "tuple[dict[str, tuple[float, float, float]], float]":
    """``(gains, the lens's loss over the chart in percent)`` for ``"lens"``."""
    lg = lens_gains(lv, photo_positions, photo_middle)
    return lg, 100.0 * (1.0 - 1.0 / max(g[0] for g in lg.values()))


def photo_positions_from_corners(cht_positions, cht_corners, photo_corners
                                 ) -> "dict[str, tuple[float, float]]":
    """The patches' photo pixels from the chart's four corners in .cht units
    and in the photo (the window's alignment), through a homography. Enough
    for the lens's gentle fall-off; a straightened read carries them back
    through ``RadialModel.forward`` instead."""
    from workflow.lens_distortion import apply_homography, homography
    h = homography(np.asarray(cht_corners, float), np.asarray(photo_corners, float))
    ids = list(cht_positions)
    xy = np.array([cht_positions[k] for k in ids], float)
    px, py = apply_homography(h, xy[:, 0], xy[:, 1])
    return {k: (float(a), float(b)) for k, a, b in zip(ids, px, py)}

