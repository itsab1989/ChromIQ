# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""PATCHES TOO SMALL FOR THE LENS'S COLOUR FRINGES: A HINT (4.3.106).

Part of the "Frame for camera photos" Beta (#223), approved by Basti on
2026-12-13 ("yes" to a hint, NO correction). A lens's lateral chromatic
aberration (TCA) puts the red and the blue picture a little beside the green
one, more towards the corners of the frame. scanin reads each patch from a
sample box inset from the patch's edge (the window's "Patch sample area"); as
long as that inset is at least the shift, every channel's box still lies on
its own patch and the read is the same as without TCA.

THE RULE, from the TCA study of 2026-12-12
(``~/Desktop/ChromIQ-work/2026-12-12_tca_study/RESULTS.md``, 100,800
simulated patch reads with ChromIQ's own scanin read): a patch is flagged when
the shift at its place is MORE than its sample margin (``THRESHOLD`` = 1.0).
Up to s/m = 1.0 no read moved more than 0.75 dE2000 (99 % within 0.16).
Between 1.0 and 1.25 scanin's robust mean still holds most reads, but the
first read above 1 dE2000 at the default 60 % area came at s/m = 1.23 and the
band's worst was 1.08; past 1.5 reads break down (5 % above 1 dE, up to 18).
1.0 is the bound the study proved safe; a hint that fires a little early
costs nothing, one that fires late lets a profile move by up to 1 dE on
average (21 of 525 broken reads moved a whole cLUT profile by 0.95 dE). The
shift is Lensfun's model at the photo's focal length (``lensfun_db.tca_for``),
the larger of red and blue.

Only with the Beta on, only for a raw photo whose lens the database knows
without doubt and has TCA data for. Otherwise nothing runs and nothing is
said; with no patch flagged nothing is said either. Never changes the read.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Sequence

#: a patch is flagged when the TCA shift at its place is MORE than this many
#: times its sample margin (the module's docstring says why 1.0)
THRESHOLD = 1.0

#: the four corners of the photo, in the order the hint names them
TL, TR, BR, BL = "top-left", "top-right", "bottom-right", "bottom-left"
CORNERS = (TL, TR, BR, BL)


@dataclass
class PatchCheck:
    """One patch: where it is on the photo and how it fares."""

    name: str
    x: float                  # its centre on the photo (px)
    y: float
    width_px: float           # the narrower side of the patch on the photo
    margin_px: float          # sample box to patch edge on the photo
    shift_px: float           # the TCA shift there (larger of R and B)

    @property
    def ratio(self) -> float:
        return self.shift_px / self.margin_px if self.margin_px > 0 else float("inf")

    @property
    def flagged(self) -> bool:
        return self.shift_px > THRESHOLD * self.margin_px


@dataclass
class TcaVerdict:
    total: int = 0
    flagged: list = field(default_factory=list)       # PatchCheck
    worst: "PatchCheck | None" = None                  # the highest ratio
    corners: list = field(default_factory=list)       # CORNERS, in order

    @property
    def any(self) -> bool:
        return bool(self.flagged)


def check_patches(boxes: Sequence, frac: float,
                  to_photo: Callable, tca) -> TcaVerdict:
    """Check every patch of one read.

    *boxes*: the SAMPLE boxes scanin reads, ``(name, x1, y1, x2, y2)`` in
    .cht units (the prepared .cht, already shrunk to *frac*); the patch is
    grown back from them with :func:`scanin_runner.sample_margin_inverse`.
    *to_photo*: ``(x, y) -> (px, py)`` on arrays, .cht units to the photo's
    pixels (the raw as read, where the lens's TCA is measured). *tca*: a
    ``lensfun_db.TcaModel``."""
    import numpy as np

    from workflow.scanin_runner import sample_margin_inverse
    out = TcaVerdict()
    if not boxes or tca is None:
        return out
    names = [str(b[0]) for b in boxes]
    a = np.array([[float(v) for v in b[1:5]] for b in boxes], float)
    x1, y1 = np.minimum(a[:, 0], a[:, 2]), np.minimum(a[:, 1], a[:, 3])
    x2, y2 = np.maximum(a[:, 0], a[:, 2]), np.maximum(a[:, 1], a[:, 3])
    sw, sh = x2 - x1, y2 - y1
    m = np.array([sample_margin_inverse(float(u), float(v), frac)
                  if frac < 0.999 else 0.0 for u, v in zip(sw, sh)], float)
    w, h = sw + 2.0 * m, sh + 2.0 * m
    cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0
    px, py = to_photo(cx, cy)
    lx, ly = to_photo(cx - w / 2.0, cy)
    rx, ry = to_photo(cx + w / 2.0, cy)
    tx, ty = to_photo(cx, cy - h / 2.0)
    bx, by = to_photo(cx, cy + h / 2.0)
    wpx = np.hypot(rx - lx, ry - ly)
    hpx = np.hypot(bx - tx, by - ty)
    with np.errstate(divide="ignore", invalid="ignore"):
        scale = np.minimum(np.where(w > 0, wpx / w, 0.0),
                           np.where(h > 0, hpx / h, 0.0))
    margin = m * scale
    shift = np.asarray(tca.shift_px(px, py), float)
    cxp, cyp = tca.centre
    out.total = len(names)
    seen = set()
    for i, name in enumerate(names):
        pc = PatchCheck(name, float(px[i]), float(py[i]),
                        float(min(wpx[i], hpx[i])), float(margin[i]),
                        float(shift[i]))
        if not np.isfinite([pc.x, pc.y, pc.margin_px, pc.shift_px]).all():
            continue
        if not pc.flagged:
            continue
        out.flagged.append(pc)
        if out.worst is None or pc.ratio > out.worst.ratio:
            out.worst = pc
        seen.add((TL if pc.x < cxp else TR) if pc.y < cyp
                 else (BL if pc.x < cxp else BR))
    out.corners = [c for c in CORNERS if c in seen]
    return out


def check_read(cht: Path, frac: float, corners: Sequence, tca,
               lens_model=None) -> TcaVerdict:
    """:func:`check_patches` for one scanin read: *cht* the prepared .cht
    scanin read (sample boxes and the ``F`` line its ``-F`` *corners*
    belong to), *corners* those corners on the picture scanin read;
    *lens_model* the ``RadialModel`` when that picture was the straightened
    photo (carried back to the photo's pixels with its ``forward``)."""
    import numpy as np

    from core.text_io import read_text
    from workflow.cht_parser import parse_cht
    from workflow.lens_distortion import apply_homography, homography
    if tca is None or not corners or len(corners) != 4:
        return TcaVerdict()
    geom = parse_cht(read_text(Path(cht), lenient=True))
    if not geom.patches:
        return TcaVerdict()
    fid = list(getattr(geom, "fiducials", []) or [])
    if len(fid) != 4:
        # the patch area, grown back from the sample boxes (the window
        # always writes an F line; this is only a fallback)
        from workflow.scanin_runner import sample_margin_inverse

        def m(b):
            return (sample_margin_inverse(b.x2 - b.x1, b.y2 - b.y1, frac)
                    if frac < 0.999 else 0.0)
        bx0 = min(b.x1 - m(b) for b in geom.patches)
        by0 = min(b.y1 - m(b) for b in geom.patches)
        bx1 = max(b.x2 + m(b) for b in geom.patches)
        by1 = max(b.y2 + m(b) for b in geom.patches)
        fid = [(bx0, by0), (bx1, by0), (bx1, by1), (bx0, by1)]
    hm = homography(np.asarray(fid, float),
                    np.asarray([tuple(map(float, c)) for c in corners], float))

    def to_photo(x, y):
        qx, qy = apply_homography(hm, x, y)
        if lens_model is not None:
            qx, qy = lens_model.forward(qx, qy)
        return np.asarray(qx, float), np.asarray(qy, float)

    boxes = [(b.name, b.x1, b.y1, b.x2, b.y2) for b in geom.patches]
    return check_patches(boxes, frac, to_photo, tca)


# ---------------------------------------------------------------------------
# the words (§M, M-SCAN-TCA-HINT)
# ---------------------------------------------------------------------------
def where_text(corners: Sequence[str]) -> str:
    """Where on the photo the flagged patches are, as one whole phrase (the
    4.3.103 lesson: a corner word translated alone cannot agree with the
    sentence around it)."""
    from core.i18n import tr
    cs = [c for c in CORNERS if c in corners]
    one = {TL: tr("near the top left corner of the photo"),
           TR: tr("near the top right corner of the photo"),
           BR: tr("near the bottom right corner of the photo"),
           BL: tr("near the bottom left corner of the photo")}
    two = {(TL, TR): tr("near the two top corners of the photo"),
           (BR, BL): tr("near the two bottom corners of the photo"),
           (TL, BL): tr("near the two left corners of the photo"),
           (TR, BR): tr("near the two right corners of the photo")}
    if len(cs) == 1:
        return one[cs[0]]
    if len(cs) == 2 and tuple(cs) in two:
        return two[tuple(cs)]
    return tr("near the corners of the photo")


def hint_text(verdict: TcaVerdict, *, page: int, lens: str, focal: float
              ) -> "tuple[str, str]":
    """``(title, body)`` of the hint, translated; only for a verdict with
    flagged patches."""
    from workflow import measurement_messages as M
    from workflow.lens_window import _shown
    w = verdict.worst
    # "up to": the largest shift of a flagged patch (review: the worst
    # patch by ratio need not have the largest shift); the width and the
    # room are the worst patch's
    top = max(pc.shift_px for pc in verdict.flagged)
    return M.M_SCAN_TCA_HINT.render(
        n=len(verdict.flagged), total=verdict.total, page=page, lens=lens,
        focal=_shown(f"{focal:g}"), where=where_text(verdict.corners),
        shift=_shown(f"{top:.1f}"), margin=_shown(f"{w.margin_px:.1f}"),
        width=_shown(f"{w.width_px:.0f}"))


def log_line(verdict: TcaVerdict, *, page: int, note: str) -> str:
    """The app log's English line."""
    w = verdict.worst
    return (f"colour fringes (TCA) hint, page {page}: {len(verdict.flagged)} of "
            f"{verdict.total} patches have a shift above {THRESHOLD:g} x their "
            f"sample margin, worst {w.name}: shift {w.shift_px:.2f} px, margin "
            f"{w.margin_px:.2f} px, patch {w.width_px:.1f} px, at "
            f"({w.x:.0f}, {w.y:.0f}); corners {', '.join(verdict.corners)}; "
            f"{note}")
