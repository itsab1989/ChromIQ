# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""THE FRAME FOR CAMERA PHOTOS (a Beta, `workflow.camera_frame.support`, #223).

Measured edge patches, laid out by ChromIQ's own engine, white and black or
with greys:

MEASURED EDGE PATCHES (``"measured"``)
    The outer ring of every page's patch grid (the first and the last strip,
    and the first and the last patch of every strip between them) holds white
    and black patches, alternating all round, in fixed places, like the
    perimeter of a ColorChecker SG and the requester's own camera chart
    (#223, Rouli16, comment 7627240734: paper white and maximum black
    alternating round the edge; greys are not needed there). They are
    ordinary patches of the chart: in the ``.ti2``, printed, measured, and in
    the ``.ti3``. Their colours come FROM THE PATCH SET (:func:`frame_colours`):
    white is its paper patch (`media_patch`, RGB 100 on an RGB chart), black
    its device black when it has one (RGB 0) and otherwise its darkest patch,
    so the ink limit and the inks of the set are respected and nothing is
    invented. They are added to the
    chart as copies (the patch set itself, the ``.ti1``, is never changed, so
    drawing a chart again never adds a second frame).

    The person's colours keep their number: the frame comes on top
    (:func:`fit`), and the pages grow if they must. The inner patches are
    shuffled with the seed over the INNER places only
    (:func:`measured_slots`), so the same seed with the same settings always
    gives the same chart, and the frame takes no random number.

    A page with fewer than three strips or fewer than three patches per strip
    has no inside: every place on it is a frame place (:func:`ring`). The
    panel greys the choice when even the first page cannot hold a frame and
    one patch of the person's own (:func:`too_small`).

The frame is recorded in the chart's ``strips.json`` (and so in its
``channels.json``) under ``edge_frame``, and its ``.ti2`` carries
:data:`KEYWORD`. A chart without a frame carries neither.
"""
from __future__ import annotations

from typing import Callable

OFF = "off"
MEASURED = "measured"
#: MEASURED EDGE PATCHES WITH GREYS (Basti, 2026-12-11: "you could allow
#: frames with and without greys like the colorchecker sg"). The same ring,
#: with a mid grey as the third colour: white, black and grey in turn round
#: the page. Modelled on the border of the X-Rite/Calibrite ColorChecker
#: Digital SG, whose 46 border patches (14 by 10, rows 1 and 10, columns A
#: and N) repeat white, black and one mid grey (Y about 18, L* about 50),
#: with white in the four corners: read from ArgyllCMS 3.5.0's own
#: ``ref/ColorCheckerSG.ti2`` (its XYZ_Y per SAMPLE_LOC: A01 88.2 white, A02
#: 0.79 black, A03 18.1 grey, ...). Not a copy of that target: ChromIQ's
#: ring follows its own page, starts white at the first corner and cycles
#: white, black, grey all the way round, and uses no reference values.
GREYS = "greys"
MODES = (OFF, MEASURED, GREYS)
#: A thin frame of black bars outside the patches was a value of this Beta
#: on its work branch only, never released, and dropped (Basti, 2026-12-11:
#: it cost about as many patches as measured edge patches and gave the
#: light check nothing). A save that holds it loads as Off.
DROPPED_AS_OFF = ("thin",)

#: The ``.ti2`` keyword of a chart with measured edge patches (its value:
#: the number of frame patches).
KEYWORD = "CHROMIQ_EDGE_FRAME"
#: The key in ``strips.json`` / ``channels.json`` ``layout``.
RECORD_KEY = "edge_frame"

WHITE = "white"
GREY = "grey"
BLACK = "black"
#: The centre cross's own colours in a list of places (`places`): the same
#: two patches as the frame's (`frame_colours`), told apart so the records
#: keep the frame and the cross apart.
CROSS_WHITE = "cross white"
CROSS_BLACK = "cross black"

#: THE CENTRE CROSS (the same Beta, #223; Basti, 2026-12-11: "add the center
#: cross as additional option in the beta independent of the other"). The
#: ``.ti2`` keyword of a chart with one (its value: the number of cross
#: patches), and its key in ``strips.json`` / ``channels.json`` ``layout``.
CROSS_KEYWORD = "CHROMIQ_CENTRE_CROSS"
CROSS_RECORD_KEY = "centre_cross"
#: Along each arm of the cross, a white patch at the centre and every this
#: many places from it; black in between (the requester's chart has a white
#: about every sixth place on a larger page).
CROSS_WHITE_EVERY = 4
#: The cross needs this many places across and along inside the frame (or
#: the page, without a measured frame), so patches of the person's own fit
#: beside it.
MIN_CROSS = 3

#: A page needs this many strips, and this many patches per strip, for a
#: frame with at least one place inside it.
MIN_STRIPS = 3


def clean(value) -> str:
    """A stored value as one of :data:`MODES` (anything else, a dropped
    value of :data:`DROPPED_AS_OFF` too, is off)."""
    v = str(value or "").strip().lower()
    return v if v in MODES else OFF


def is_measured(value) -> bool:
    """Measured edge patches, with or without greys."""
    return clean(value) in (MEASURED, GREYS)


# ---- the frame places ---------------------------------------------------------

def page_spans(layout) -> "list[tuple[int, int, int]]":
    """``(page, first_slot, strips)`` for every page of *layout*, counted as
    the ``.ti2`` writer counts them (``PASSES_IN_STRIPS2``)."""
    steps = max(1, int(layout.steps_in_pass or 1))
    per = int(layout.patches_per_page or 0)
    total = int(layout.total_patches)
    out = []
    first = 0
    remaining = total
    for pg in range(max(1, int(layout.pages or 1))):
        on = min(per, remaining) if per else remaining
        if on <= 0:
            break
        out.append((pg, first, (on + steps - 1) // steps))
        first += on
        remaining -= on
    return out


def ring(strips: int, steps: int, greys: bool = False
         ) -> "list[tuple[int, int, str]]":
    """The frame places of one page of *strips* strips of *steps* patches,
    as ``(strip, position, colour)``, round the ring: black at the first
    corner, then white and black alternating all the way round. The ring
    always has an even number of places (2 S + 2 P - 4), so the alternation
    closes and no two neighbours share a colour. A page
    without an inside (fewer than :data:`MIN_STRIPS` strips or patches per
    strip) has no frame: a ring there would leave no place for the person's
    own patches (`too_small`, and the note `page_without_frame_messages`).

    With *greys* (:data:`GREYS`): white at the first corner, then black,
    grey, white and so on round the ring, as the ColorChecker SG's border
    repeats them (two places of one colour can meet where the ring closes)."""
    S, P = int(strips), int(steps)
    if S < MIN_STRIPS or P < MIN_STRIPS:
        return []
    sides = (
        [(s, 0) for s in range(S)],                     # first patch of every strip
        [(S - 1, p) for p in range(P)],                 # the last strip
        [(s, P - 1) for s in range(S - 1, -1, -1)],     # last patch of every strip
        [(0, p) for p in range(P - 1, -1, -1)],         # the first strip
    )
    out: "list[tuple[int, int, str]]" = []
    seen = set()
    for side in sides:
        for cell in side:
            if cell not in seen:
                seen.add(cell)
                out.append((cell[0], cell[1],
                            (WHITE, BLACK, GREY)[len(out) % 3] if greys
                            else BLACK if len(out) % 2 == 0 else WHITE))
    return out


def cross(strips: int, steps: int, inset: int = 0
          ) -> "list[tuple[int, int, str]]":
    """The centre cross of one page of *strips* strips of *steps* patches,
    as ``(strip, position, colour)``: the middle strip and the middle place
    of every strip, *inset* places in from the page's grid on every side
    (1 inside a measured frame, so the two never share a place). White at
    the centre and every :data:`CROSS_WHITE_EVERY` places from it, black in
    between. Empty when the space inside is under :data:`MIN_CROSS` either
    way (`too_small`)."""
    S, P, k = int(strips), int(steps), int(inset or 0)
    if S - 2 * k < MIN_CROSS or P - 2 * k < MIN_CROSS:
        return []
    cs, cp = S // 2, P // 2
    cells = [(s, cp) for s in range(k, S - k)]
    cells += [(cs, p) for p in range(k, P - k) if p != cp]

    def colour(s, p):
        far = abs(s - cs) + abs(p - cp)
        return CROSS_WHITE if far % CROSS_WHITE_EVERY == 0 else CROSS_BLACK
    return [(s, p, colour(s, p)) for s, p in cells]


def places(strips: int, steps: int, frame: bool = True,
           with_cross: bool = False, greys: bool = False
           ) -> "list[tuple[int, int, str]]":
    """Every fixed place of one page: the frame's ring (*frame*, with greys
    when *greys*) and then the centre cross (*with_cross*), inside the ring
    when there is one."""
    r = ring(strips, steps, greys) if frame else []
    c = cross(strips, steps, 1 if r else 0) if with_cross else []
    return r + c


def is_cross(colour: str) -> bool:
    return colour in (CROSS_WHITE, CROSS_BLACK)


def plain_colour(colour: str) -> str:
    """``white`` or ``black``, for a frame or a cross place."""
    return {CROSS_WHITE: WHITE, CROSS_BLACK: BLACK}.get(colour, colour)


def frame_cells(layout, frame: bool = True, with_cross: bool = False,
                greys: bool = False) -> "list[tuple[int, str]]":
    """Every fixed place of *layout* (`places`), page by page, as
    ``(slot, colour)``."""
    steps = max(1, int(layout.steps_in_pass or 1))
    out = []
    for _pg, first, strips in page_spans(layout):
        for s, p, colour in places(strips, steps, frame, with_cross, greys):
            slot = first + s * steps + p
            if slot < layout.total_patches:
                out.append((slot, colour))
    return out


def frame_count(layout, frame: bool = True, with_cross: bool = False) -> int:
    return len(frame_cells(layout, frame, with_cross))


def full_slots(layout) -> int:
    """The places of *layout* counted in whole strips (a patch-by-patch
    reader's last strip may be part filled: it has no paper patches)."""
    steps = max(1, int(layout.steps_in_pass or 1))
    return sum(strips * steps for _pg, _first, strips in page_spans(layout))


def fit(colours: int, layout_for: "Callable[[int], object]",
        frame: bool = True, with_cross: bool = False
        ) -> "tuple[object, int, int]":
    """The layout that holds *colours* patches of the person's own plus the
    frame it makes itself: ``(layout, frame, fill)``.

    *layout_for(n)* lays *n* patches out. The frame is a ring, so every strip
    must be whole: on an instrument that leaves its last strip part filled,
    *fill* paper patches (the paper white, as every strip reader's last strip
    gets) complete it and are shuffled with the person's own. A larger chart
    has at least as large a frame and the count only grows, so this
    settles; the guard below is for a layout that does not behave so."""
    n = int(colours)
    for _ in range(64):
        layout = layout_for(n)
        f = frame_count(layout, frame, with_cross)
        if colours + f > n:
            n = colours + f
            continue
        cap = full_slots(layout)
        if int(layout.total_patches) < cap:
            n = cap - int(layout.padding or 0)
            continue
        return layout, f, n - colours - f
    raise ValueError("the frame for camera photos does not settle on this "
                     "layout")


def too_small(layout, frame: bool = True, with_cross: bool = False) -> bool:
    """True when the first page cannot hold what is asked for (a frame, a
    centre cross, or both) and patches of the person's own beside it."""
    spans = page_spans(layout)
    if not spans:
        return True
    _pg, _first, strips = spans[0]
    return not _page_holds(strips, int(layout.steps_in_pass or 0), frame,
                           with_cross)


def _page_holds(strips: int, steps: int, frame: bool, with_cross: bool
                ) -> bool:
    if frame and not ring(strips, steps):
        return False
    if with_cross and not cross(strips, steps, 1 if frame else 0):
        return False
    return True


def frame_per_full_page(layout, frame: bool = True,
                        with_cross: bool = False) -> int:
    """The fixed places of one full page of *layout* (Auto: the person's
    colours on a full page are its places minus this)."""
    steps = max(1, int(layout.steps_in_pass or 1))
    per = int(layout.patches_per_page or 0) or int(layout.total_patches)
    strips = (per + steps - 1) // steps
    return len(places(strips, steps, frame, with_cross))


# ---- the frame colours ---------------------------------------------------------

def _lab(xyz, white) -> "tuple[float, float, float]":
    def f(t):
        return t ** (1.0 / 3.0) if t > 0.008856 else 7.787 * t + 16.0 / 116.0
    fx, fy, fz = (f(max(0.0, float(v)) / max(1e-9, float(wv)))
                  for v, wv in zip(xyz, white))
    return (116.0 * fy - 16.0, 500.0 * (fx - fy), 200.0 * (fy - fz))


def _lab_of_rgb(rgb) -> "tuple[float, float, float]":
    def lin(c):
        c = c / 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(float(v)) for v in rgb[:3])
    xyz = (100 * (0.4124 * r + 0.3576 * g + 0.1805 * b),
           100 * (0.2126 * r + 0.7152 * g + 0.0722 * b),
           100 * (0.0193 * r + 0.1192 * g + 0.9505 * b))
    return _lab(xyz, (95.047, 100.0, 108.883))


def patch_labs(target) -> "list[tuple[float, float, float]]":
    """The expected CIELAB of every patch of *target* (its XYZ where the
    patch set has them, else its display colour)."""
    from . import raster
    media = target.media_patch()
    white = media[1] if any(media[1]) else (96.42, 100.0, 82.49)
    out = []
    for dev, xyz in target.patches:
        if xyz and any(float(v) for v in xyz):
            out.append(_lab(xyz, white))
        else:
            out.append(_lab_of_rgb(raster.to_display_rgb(dev,
                                                         target.color_rep)))
    return out


def frame_colours(target) -> "dict[str, tuple]":
    """``{white, black: (device, xyz)}`` from *target*'s own patches: the
    paper (`media_patch`, the patch the engine pads with) and the device
    black when the set has one (every channel 0 on an additive RGB chart),
    else the darkest patch. The centre cross uses the same two
    (:data:`CROSS_WHITE`, :data:`CROSS_BLACK`)."""
    pats = list(target.patches)
    if not pats:
        raise ValueError("a frame needs at least one patch in the patch set")
    white = target.media_patch()
    rep = str(getattr(target, "color_rep", "") or "").upper()
    black = None
    if rep.lstrip("I").startswith("RGB"):
        black = next((p for p in pats
                      if all(abs(float(v)) < 1e-9 for v in p[0])), None)
    if black is None:
        labs = patch_labs(target)
        black = pats[min(range(len(pats)), key=lambda i: (labs[i][0], i))]
    # THE GREY of measured edge patches with greys: a neutral of the
    # device in the middle of its range. On an RGB chart RGB 50 50 50 (of
    # 0 to 100), whatever patches the set holds, with the sRGB estimate
    # every ChromIQ RGB patch set carries as its XYZ; on a chart for other
    # inks halfway between that white and that black in their own device
    # values, and halfway between their XYZ.
    dev = tuple((float(a) + float(b)) / 2.0
                for a, b in zip(white[0], black[0]))
    if rep.lstrip("I").startswith("RGB") and len(dev) == 3:
        from workflow.i1profiler_import import _patch_xyz
        dev = (50.0, 50.0, 50.0)
        xyz = tuple(_patch_xyz(*dev))
    else:
        xyz = tuple((float(a) + float(b)) / 2.0
                    for a, b in zip(white[1], black[1]))
    return {WHITE: white, BLACK: black, GREY: (dev, xyz),
            CROSS_WHITE: white, CROSS_BLACK: black}


def frame_patches(target, cells) -> list:
    """The frame's patches, in the order of *cells* (``(slot, colour)``)."""
    cols = frame_colours(target)
    return [cols[colour] for _slot, colour in cells]


def measured_slots(colours: int, cells, total: int, seed: int,
                   randomize: bool) -> "list[int]":
    """Patch index -> sheet slot for a chart of *colours* patches of the
    person's own, then the frame's patches (in *cells*' order), then the
    paper patches that fill the last strip; *total* places in all.

    The frame's patches go to their own places; the person's patches and the
    paper patches are shuffled with *seed* over the places left, exactly as
    `permutation.location_permutation` shuffles a chart without a frame."""
    from . import permutation
    frame_slots = [slot for slot, _c in cells]
    taken = set(frame_slots)
    inner = [s for s in range(total) if s not in taken]
    n_frame = len(frame_slots)
    padding = total - colours - n_frame
    if padding < 0 or len(inner) != colours + padding:
        raise ValueError("the frame does not fit this layout")
    perm = permutation.location_permutation(len(inner), seed, randomize)
    out = [0] * total
    for j in range(colours):
        out[j] = inner[perm[j]]
    for k in range(n_frame):
        out[colours + k] = frame_slots[k]
    for q in range(padding):
        out[colours + n_frame + q] = inner[perm[colours + q]]
    return out


def measured_record(cells, layout, patterns, mode: str = MEASURED) -> dict:
    """What ``strips.json`` keeps of a measured frame: every frame patch by
    its sheet name, page and colour."""
    from . import permutation
    sp, pp, rule = patterns
    steps = max(1, int(layout.steps_in_pass or 1))
    pages = {}
    for pg, first, strips in page_spans(layout):
        for s in range(first, first + strips * steps):
            pages[s] = pg
    cells = list(cells)
    return {"mode": mode, "count": len(cells),
            "patches": [{"loc": permutation.location_label(
                            slot, steps, sp, pp, rule),
                         "page": int(pages.get(slot, 0)),
                         "colour": plain_colour(colour)}
                        for slot, colour in cells]}


def split_cells(cells) -> "tuple[list, list]":
    """``(frame, cross)`` places of a list from `frame_cells`."""
    cells = list(cells)
    return ([c for c in cells if not is_cross(c[1])],
            [c for c in cells if is_cross(c[1])])


def cross_record(cells, layout, patterns) -> dict:
    """What ``strips.json`` keeps of a centre cross: every cross patch by
    its sheet name, page and colour (``white`` or ``black``)."""
    rec = measured_record(cells, layout, patterns)
    rec.pop("mode", None)
    return rec


# ---- what the build says ---------------------------------------------------------

#: Above this share of a page, the frame's cost is said (DESIGN 3.6: just
#: above the ColorChecker SG's 31 % and the DC's 26 %; a proposal).
SHARE_WARN = 0.40


def side_name(side: str) -> str:
    from core.i18n import tr
    return {"top": tr("Top"), "bottom": tr("Bottom"), "left": tr("Left"),
            "right": tr("Right")}.get(side, side)


def share_messages(layout, colours: int) -> "list[str]":
    """M-EDGE-FRAME-PARTS: a page whose frame takes more than
    :data:`SHARE_WARN` of its patches (the first such page only)."""
    from core.i18n import tr
    from workflow import measurement_messages as _mm
    steps = max(1, int(layout.steps_in_pass or 1))
    for pg, _first, strips in page_spans(layout):
        total = strips * steps
        frame = len(ring(strips, steps))
        if total and frame / total > SHARE_WARN:
            return [tr(_mm._EDGE_FRAME_SHARE).format(
                page=pg + 1, frame=frame, total=total,
                share=int(round(100.0 * frame / total)))]
    return []


def page_without_frame_messages(layout, frame: bool = True,
                                with_cross: bool = False) -> "list[str]":
    """M-EDGE-FRAME-PARTS: the pages too small for a frame, or for a centre
    cross (after the first, which refuses the chart: `too_small`)."""
    from core.i18n import tr
    from workflow import measurement_messages as _mm
    steps = int(layout.steps_in_pass or 0)
    out = []
    for pg, _first, strips in page_spans(layout):
        if frame and (strips < MIN_STRIPS or steps < MIN_STRIPS):
            out.append(tr(_mm._EDGE_FRAME_PAGE_WITHOUT).format(
                page=pg + 1, strips=strips, steps=steps))
        elif with_cross and not cross(strips, steps,
                                      1 if frame and ring(strips, steps)
                                      else 0):
            out.append(tr(_mm._CENTRE_CROSS_PAGE_WITHOUT).format(
                page=pg + 1, strips=strips, steps=steps))
    return out


def too_small_message(layout, frame: bool = True,
                      with_cross: bool = False) -> str:
    """M-EDGE-FRAME-PARTS: why a measured frame, or a centre cross, cannot
    be made here."""
    from core.i18n import tr
    from workflow import measurement_messages as _mm
    spans = page_spans(layout)
    strips = spans[0][2] if spans else 0
    steps = int(layout.steps_in_pass or 0)
    if frame and not ring(strips, steps):
        return tr(_mm._EDGE_FRAME_TOO_SMALL).format(strips=strips, steps=steps)
    return tr(_mm._CENTRE_CROSS_TOO_SMALL).format(strips=strips, steps=steps)


# ---- a chart that has them: its places, from its record ------------------------

class RecordedPlaces:
    """The fixed places of a chart that was laid out with a frame for camera
    photos or a centre cross, found ONLY from the chart's own record (the
    ``edge_frame`` / ``centre_cross`` entries of its ``channels.json`` or
    ``strips.json``), never from the colours of its patches: a white, black
    or grey patch of the person's own is never taken for one of them (the
    patch set editor, 4.3.106, Basti's option 1).

    *frame_locs* and *cross_locs* are the recorded sheet names
    (``SAMPLE_LOC``); *fill_ids* the ``SAMPLE_ID`` of the paper patches the
    build added after them to complete the last strip (the build numbers the
    person's own patches first, then the frame and the cross, then those
    paper patches, `chart.build_chart`), so they are told apart by number,
    never by colour."""

    def __init__(self, mode: str, cross: bool, frame_locs, cross_locs,
                 fill_ids=()) -> None:
        self.mode = clean(mode) if mode else OFF
        self.cross = bool(cross)
        self.frame_locs = frozenset(frame_locs)
        self.cross_locs = frozenset(cross_locs)
        self.fill_ids = frozenset(str(i) for i in fill_ids)

    @property
    def frame_count(self) -> int:
        return len(self.frame_locs)

    @property
    def cross_count(self) -> int:
        return len(self.cross_locs)

    @property
    def fill_count(self) -> int:
        return len(self.fill_ids)

    def holds(self, sample_id, loc) -> bool:
        """True for a patch the layout places by itself."""
        return (loc in self.frame_locs or loc in self.cross_locs
                or str(sample_id) in self.fill_ids)


def chart_record(ti2_path) -> "tuple[dict, dict]":
    """``(edge_frame, centre_cross)`` as the chart at *ti2_path* records
    them in its ``channels.json`` (or a ``strips.json`` not yet folded into
    it); empty dicts when it records none."""
    import json
    from pathlib import Path
    p = Path(ti2_path)
    for side in (p.with_suffix(".channels.json"), p.with_suffix(".strips.json")):
        try:
            doc = json.loads(side.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        lay = doc.get("layout", doc) if isinstance(doc, dict) else {}
        if not isinstance(lay, dict):
            continue
        frame = lay.get(RECORD_KEY) or {}
        cross = lay.get(CROSS_RECORD_KEY) or {}
        if frame or cross:
            return (frame if isinstance(frame, dict) else {},
                    cross if isinstance(cross, dict) else {})
    return {}, {}


def recorded_places(ti2_path, patches) -> "RecordedPlaces | None":
    """The fixed places of the chart at *ti2_path* (`RecordedPlaces`), or
    None when it records none or its record does not match its patches.

    *patches*: the chart's patches as ``(sample_id, loc)``. Every recorded
    place must be one of them, else nothing is recognised (a chart whose
    record is not its own is treated as having no fixed places)."""
    frame, cross = chart_record(ti2_path)
    frame_locs = [str(e.get("loc")) for e in (frame.get("patches") or [])
                  if isinstance(e, dict) and e.get("loc")]
    cross_locs = [str(e.get("loc")) for e in (cross.get("patches") or [])
                  if isinstance(e, dict) and e.get("loc")]
    mode = clean(frame.get("mode")) if frame_locs else OFF
    if frame_locs and mode == OFF:
        mode = MEASURED
    if not frame_locs and not cross_locs:
        return None
    pats = [(str(sid), str(loc) if loc is not None else None)
            for sid, loc in patches]
    by_loc = {loc: sid for sid, loc in pats if loc}
    fixed = set(frame_locs) | set(cross_locs)
    if not fixed <= set(by_loc):
        return None
    # the paper patches that complete the last strip come after the frame
    # and the cross, by number: only when the numbers say so plainly (the
    # person's own 1..a-1, the fixed a..b, the paper b+1..n)
    fill: list = []
    try:
        ids = sorted(int(sid) for sid, _l in pats)
        fixed_ids = sorted(int(by_loc[loc]) for loc in fixed)
        a, b = fixed_ids[0], fixed_ids[-1]
        if (ids == list(range(1, len(ids) + 1))
                and fixed_ids == list(range(a, b + 1))):
            fill = [str(i) for i in ids if i > b]
    except (TypeError, ValueError):
        fill = []
    return RecordedPlaces(mode, bool(cross_locs), frame_locs, cross_locs,
                          fill)


def fixed_places_note(frame: int, cross: int, fill: int = 0) -> str:
    """M-EDGE-FRAME-PARTS: the patch set editor's line under its patches for
    a chart with a frame for camera photos or a centre cross: what the
    layout adds by itself (only what is there). Empty when nothing is."""
    from core.i18n import tr
    from workflow import measurement_messages as _mm
    frame, cross, fill = int(frame or 0), int(cross or 0), int(fill or 0)
    if frame and cross:
        text = tr(_mm._EDITOR_FIXED_FRAME_AND_CROSS).format(frame=frame,
                                                            cross=cross)
    elif frame:
        text = tr(_mm._EDITOR_FIXED_FRAME).format(frame=frame)
    elif cross:
        text = tr(_mm._EDITOR_FIXED_CROSS).format(cross=cross)
    else:
        return ""
    if fill == 1:
        text += " " + tr(_mm._EDITOR_FIXED_FILL_ONE)
    elif fill > 1:
        text += " " + tr(_mm._EDITOR_FIXED_FILL).format(fill=fill)
    return text
