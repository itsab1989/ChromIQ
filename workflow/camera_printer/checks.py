# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""The checks of a printer profile measured with a camera (DESIGN §3).

Each check returns a :class:`Finding`: the message's id and the numbers it
needs, never a sentence. The sentences are the M-CAMPRINT-* block of
``workflow/measurement_messages.py``, so every text is in the catalogue and
translated there.

Every check WARNS and never refuses. The one exception, a missing camera
reference in step 2, is not a check here: without a reference there is
nothing to measure through.

Limits marked (P) are the design's proposals, taken from the study; they still
need real photos to confirm.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

#: (P) a corner patch is "there" when every channel is within this many
#: percent of device values of the corner
CORNER_TOLERANCE = 2.0
#: fewer reference patches than this is the strong warning; up to
#: MILD_PATCHES the mild log line
FEW_PATCHES = 100
MILD_PATCHES = 200
#: (P) raw: the paper white's brightest channel at or above this share of the
#: camera's range is clipped, below DARK_SHARE too dark
CLIPPED_SHARE = 0.97
DARK_SHARE = 0.25
#: (P) the paper white's camera R/G or B/G further apart than this share
#: between the reference photo and this one: the light has probably changed
LIGHT_CHANGED_SHARE = 0.03
#: (P) a patch's sample box smaller than this many pixels a side
PATCH_PX = 20
#: (P) the reference paper white's b* below this: optical brighteners
OBA_B = -4.0
#: (P) more than this share of the target's patches outside the reference
OUTSIDE_SHARE = 0.05

#: EXIF LightSource values that mean tungsten or halogen light
EXIF_TUNGSTEN = (3, 17)          # Tungsten, Standard light A


@dataclass(frozen=True)
class Finding:
    """One check that fired: the message id and its numbers."""

    id: str
    values: "Mapping[str, Any]" = field(default_factory=dict)


# ----------------------------------------------------- the reference chart
def _corners(kind: str) -> "dict[str, tuple[float, ...]]":
    """The corners of a device space, on the 0..100 scale (DESIGN §3 item 2):
    paper white, full black, and the six solid primaries and secondaries."""
    if kind == "CMYK":
        return {"white": (0, 0, 0, 0), "black": (0, 0, 0, 100),
                "cyan": (100, 0, 0, 0), "magenta": (0, 100, 0, 0),
                "yellow": (0, 0, 100, 0), "red": (0, 100, 100, 0),
                "green": (100, 0, 100, 0), "blue": (100, 100, 0, 0)}
    return {"white": (100, 100, 100), "black": (0, 0, 0),
            "red": (100, 0, 0), "green": (0, 100, 0), "blue": (0, 0, 100),
            "cyan": (0, 100, 100), "magenta": (100, 0, 100),
            "yellow": (100, 100, 0)}


def read_device_values(ti2: Path) -> "tuple[str, list[str], list[tuple]]":
    """(colour kind "RGB"/"CMYK"/other, sample ids, device rows 0..100) of a
    chart's ``.ti2`` or ``.ti3``."""
    from core.text_io import read_text
    text = read_text(ti2, lenient=True)
    lines = text.splitlines()
    fs = next(i for i, l in enumerate(lines)
              if l.strip().upper() == "BEGIN_DATA_FORMAT")
    fields = lines[fs + 1].split()
    ds = next(i for i, l in enumerate(lines) if l.strip().upper() == "BEGIN_DATA")
    de = next(i for i, l in enumerate(lines[ds:], ds)
              if l.strip().upper() == "END_DATA")
    for kind, cols in (("CMYK", ("CMYK_C", "CMYK_M", "CMYK_Y", "CMYK_K")),
                       ("RGB", ("RGB_R", "RGB_G", "RGB_B"))):
        if all(c in fields for c in cols):
            break
    else:
        return "", [], []
    idx = [fields.index(c) for c in cols]
    sid = fields.index("SAMPLE_ID") if "SAMPLE_ID" in fields else 0
    loc = fields.index("SAMPLE_LOC") if "SAMPLE_LOC" in fields else None
    ids, rows = [], []
    for line in lines[ds + 1:de]:
        t = line.split()
        if len(t) < len(fields):
            continue
        try:
            rows.append(tuple(float(t[i]) for i in idx))
        except ValueError:
            continue
        ids.append((t[loc] if loc is not None else t[sid]).strip('"'))
    return kind, ids, rows


def missing_corners(kind: str, rows: "Sequence[Sequence[float]]",
                    tol: float = CORNER_TOLERANCE) -> "list[str]":
    """The corners (colour names) no patch of *rows* comes within *tol* of."""
    out = []
    for name, corner in _corners(kind).items():
        if not any(len(r) == len(corner)
                   and all(abs(a - b) <= tol for a, b in zip(r, corner))
                   for r in rows):
            out.append(name)
    return out


def is_verification_chart(ti3_or_ti2: Path) -> bool:
    """A verification chart: the ``-verify`` stem, a ``verifications``
    folder, or the file's own keyword."""
    p = Path(ti3_or_ti2)
    if p.stem.endswith("-verify") or "verifications" in p.parts:
        return True
    try:
        head = p.read_text(encoding="utf-8", errors="replace")[:4000]
    except OSError:
        return False
    return 'CHROMIQ_VERIFICATION "true"' in head


def printed_through_profile(chart: Path) -> bool:
    """The chart's print record (``<stem>.print.json``) says it was printed
    through a profile."""
    p = Path(chart)
    rec = p.with_name(p.stem + ".print.json")
    try:
        data = json.loads(rec.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(data, dict) and data.get("colour") == "through-profile"


def reference_not_device(chart: Path, ti2: "Path | None") -> "Finding | None":
    """M-CAMPRINT-REF-NOT-DEVICE: the reference is not a profiling chart in
    device values (a verification chart, printed through a profile, no
    ``.ti2``, or a ``.ti2`` that misses a corner)."""
    if is_verification_chart(chart):
        return Finding("M-CAMPRINT-REF-NOT-DEVICE", {"why": "verification"})
    if printed_through_profile(chart):
        return Finding("M-CAMPRINT-REF-NOT-DEVICE", {"why": "through-profile"})
    if ti2 is None or not Path(ti2).is_file():
        return Finding("M-CAMPRINT-REF-NOT-DEVICE", {"why": "no-ti2"})
    try:
        kind, _ids, rows = read_device_values(Path(ti2))
    except (OSError, StopIteration, ValueError):
        return Finding("M-CAMPRINT-REF-NOT-DEVICE", {"why": "no-ti2"})
    if not kind:
        return Finding("M-CAMPRINT-REF-NOT-DEVICE", {"why": "no-ti2"})
    miss = missing_corners(kind, rows)
    if miss:
        return Finding("M-CAMPRINT-REF-NOT-DEVICE",
                       {"why": "corner", "colours": tuple(miss)})
    return None


def few_patches(n: int) -> "Finding | None":
    """M-CAMPRINT-FEW-PATCHES below 100, the mild log line below 200."""
    if n < FEW_PATCHES:
        return Finding("M-CAMPRINT-FEW-PATCHES", {"n": n})
    if n < MILD_PATCHES:
        return Finding("M-CAMPRINT-FEW-PATCHES-MILD", {"n": n})
    return None


def other_paper(ref_paper: str, this_paper: str) -> "Finding | None":
    """M-CAMPRINT-OTHER-PAPER: the reference was made on another paper
    (Basti, 2026-12-13: allowed, with a warning). Silent when either run does
    not name its paper."""
    a = " ".join((ref_paper or "").lower().split())
    b = " ".join((this_paper or "").lower().split())
    if a and b and a != b:
        return Finding("M-CAMPRINT-OTHER-PAPER",
                       {"ref_paper": ref_paper.strip(),
                        "this_paper": this_paper.strip()})
    return None


# --------------------------------------------------------------- the photo
def halogen(light: "str | None", exif_light_source: "int | None"
            ) -> "Finding | None":
    from workflow.camera_printer.reference import LIGHT_HALOGEN
    if light == LIGHT_HALOGEN or exif_light_source in EXIF_TUNGSTEN:
        return Finding("M-CAMPRINT-HALOGEN")
    return None


def exposure(white_rgb: "Sequence[float] | None", full_scale: float
             ) -> "Finding | None":
    """Raw (linear) photos: the paper white's brightest channel against the
    camera's range. *white_rgb* and *full_scale* on the same scale."""
    if not white_rgb or full_scale <= 0:
        return None
    top = max(white_rgb) / full_scale
    if top >= CLIPPED_SHARE:
        return Finding("M-CAMPRINT-CLIPPED", {"share": top})
    if top < DARK_SHARE:
        return Finding("M-CAMPRINT-DARK", {"pct": int(round(top * 100))})
    return None


def light_changed(ref_white: "Sequence[float] | None",
                  now_white: "Sequence[float] | None") -> "Finding | None":
    """M-CAMPRINT-LIGHT-CHANGED: the same paper's camera R/G or B/G moved by
    more than 3 % (P) between the reference photo and this one."""
    if not ref_white or not now_white:
        return None
    try:
        ra, rb = ref_white[0] / ref_white[1], ref_white[2] / ref_white[1]
        na, nb = now_white[0] / now_white[1], now_white[2] / now_white[1]
    except (ZeroDivisionError, IndexError, TypeError):
        return None
    worst = max(abs(na / ra - 1.0), abs(nb / rb - 1.0))
    if worst > LIGHT_CHANGED_SHARE:
        return Finding("M-CAMPRINT-LIGHT-CHANGED",
                       {"pct": round(worst * 100, 1)})
    return None


def patch_pixels(boxes_px: "Iterable[tuple[float, float]]"
                 ) -> "Finding | None":
    """M-CAMPRINT-PATCH-PX: the smallest sample box, (width, height) in
    pixels of the photo, below 20 x 20 (P)."""
    sides = [min(w, h) for w, h in boxes_px if w > 0 and h > 0]
    if not sides:
        return None
    small = min(sides)
    if small < PATCH_PX:
        return Finding("M-CAMPRINT-PATCH-PX", {"px": int(math.floor(small))})
    return None


def no_fall_off(mode: str) -> "Finding | None":
    from workflow import fall_off
    if not mode or mode == fall_off.OFF:
        return Finding("M-CAMPRINT-NO-FALLOFF")
    return None


def fall_off_differs(ref_mode: str, this_mode: str) -> "Finding | None":
    if (ref_mode or "off") != (this_mode or "off"):
        return Finding("M-CAMPRINT-FALLOFF-DIFFERS",
                       {"ref_mode": ref_mode or "off",
                        "this_mode": this_mode or "off"})
    return None


def optical_brighteners(paper_lab: "Sequence[float] | None"
                        ) -> "Finding | None":
    if paper_lab is not None and len(paper_lab) == 3 \
            and paper_lab[2] < OBA_B:
        return Finding("M-CAMPRINT-OBA", {"b": round(float(paper_lab[2]), 1)})
    return None


def outside_reference(target_lab, ref_lab) -> "Finding | None":
    """M-CAMPRINT-OUTSIDE: more than 5 % (P) of the target's patches are
    more saturated or darker than anything on the reference. Judged per hue
    sector: a patch is outside when its chroma is above the reference's
    largest chroma near its hue, or its lightness below the reference's
    darkest."""
    import numpy as np
    t = np.atleast_2d(np.asarray(target_lab, float))
    r = np.atleast_2d(np.asarray(ref_lab, float))
    if not len(t) or not len(r):
        return None
    sectors = 24
    def sector(lab):
        return (np.floor((np.degrees(np.arctan2(lab[:, 2], lab[:, 1]))
                          % 360.0) / (360.0 / sectors)).astype(int)) % sectors
    rc, tc = np.hypot(r[:, 1], r[:, 2]), np.hypot(t[:, 1], t[:, 2])
    rs, ts = sector(r), sector(t)
    cmax = np.zeros(sectors)
    for s in range(sectors):
        near = np.isin(rs, [(s - 1) % sectors, s, (s + 1) % sectors])
        cmax[s] = rc[near].max() if near.any() else 0.0
    out = (tc > cmax[ts] + 2.0) | (t[:, 0] < r[:, 0].min() - 2.0)
    n = int(out.sum())
    if n > OUTSIDE_SHARE * len(t):
        return Finding("M-CAMPRINT-OUTSIDE", {"n": n})
    return None


def stale(is_stale: bool, run_label: str) -> "Finding | None":
    if is_stale:
        return Finding("M-CAMPRINT-REF-STALE", {"run": run_label})
    return None


def sample_boxes_px(cht: Path, corners: "Sequence[Sequence[float]]"
                    ) -> "list[tuple[float, float]]":
    """(width, height) in photo pixels of every sample box of a prepared
    ``.cht`` (the boxes scanin reads, after the sample area), carried onto
    the photo through the ``F`` line and the four *corners* scanin was given.
    Empty when either is missing."""
    import numpy as np

    from core.text_io import read_text
    from workflow.cht_parser import parse_cht
    from workflow.lens_distortion import apply_homography, homography
    if not corners or len(corners) != 4:
        return []
    try:
        geom = parse_cht(read_text(Path(cht), lenient=True))
    except (OSError, ValueError):
        return []
    fid = list(getattr(geom, "fiducials", []) or [])
    if len(fid) != 4 or not geom.patches:
        return []
    hm = homography(np.asarray(fid, float),
                    np.asarray([tuple(map(float, c)) for c in corners], float))
    out = []
    for b in geom.patches:
        xs, ys = apply_homography(hm, np.array([b.x1, b.x2, b.x2, b.x1]),
                                  np.array([b.y1, b.y1, b.y2, b.y2]))
        xs, ys = np.asarray(xs, float), np.asarray(ys, float)
        w = 0.5 * (math.hypot(xs[1] - xs[0], ys[1] - ys[0])
                   + math.hypot(xs[2] - xs[3], ys[2] - ys[3]))
        h = 0.5 * (math.hypot(xs[3] - xs[0], ys[3] - ys[0])
                   + math.hypot(xs[2] - xs[1], ys[2] - ys[1]))
        out.append((w, h))
    return out


def white_ids(kind: str, ids: "Sequence[str]",
              rows: "Sequence[Sequence[float]]") -> "list[str]":
    """The patches printed as paper white (no ink), by plain id."""
    from workflow.fall_off import plain_id
    corner = _corners(kind).get("white")
    if corner is None:
        return []
    return [plain_id(i) for i, r in zip(ids, rows)
            if len(r) == len(corner)
            and all(abs(a - b) <= CORNER_TOLERANCE for a, b in zip(r, corner))]


#: (P) below this rank agreement the camera's read is not this chart
#: (another chart's .ti2, or a grid far off its patches). A good read of the
#: simulated charts ranks at 0.95 and above; a read of the wrong chart at
#: about 0.
NOT_THIS_CHART_RHO = 0.6


def not_this_chart(read_rgb: "dict[str, Sequence[float]]", ti2: Path
                   ) -> "Finding | None":
    """M-CAMPRINT-NOT-THIS-CHART: the camera's green against the lightness
    the chart's device values ask for, ranked (Spearman) over the patches
    both name. Only for RGB and CMYK charts with at least 20 such patches."""
    import numpy as np
    from workflow.fall_off import plain_id
    try:
        kind, ids, rows = read_device_values(ti2)
    except (OSError, StopIteration, ValueError):
        return None
    if kind not in ("RGB", "CMYK"):
        return None
    read = {plain_id(k): v for k, v in read_rgb.items()}
    pairs = [(read[plain_id(i)], r) for i, r in zip(ids, rows)
             if plain_id(i) in read]
    if len(pairs) < 20:
        return None
    cam = np.array([float(p[0][1]) for p in pairs])
    dev = np.array([p[1] for p in pairs], float) / 100.0
    if kind == "RGB":
        want = dev @ np.array([0.3, 0.59, 0.11])
    else:
        want = -(dev[:, :3] @ np.array([0.3, 0.59, 0.11]) + dev[:, 3])

    def rank(a):
        r = np.empty(len(a))
        r[np.argsort(a, kind="stable")] = np.arange(len(a))
        return r
    ra, rb = rank(cam), rank(want)
    if ra.std() == 0 or rb.std() == 0:
        return None
    rho = float(np.corrcoef(ra, rb)[0, 1])
    if rho < NOT_THIS_CHART_RHO:
        return Finding("M-CAMPRINT-NOT-THIS-CHART",
                       {"pct": int(round(max(rho, 0.0) * 100))})
    return None
