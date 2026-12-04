"""THE i1iO CHART WITH ITS STRIP LABELS ON THE LEFT ("Strip label position: Left").

The i1iO chart is a landscape chart: the sheet as it lies on the table and as the preview
shows it, strips across, strip letters on the LEFT, patch numbers along the TOP, the clip
border (when on) along the TOP, the line with the chart's name at the BOTTOM. A person's
values (margins, chart offset, T, B, Sides, label offsets, letter alignment, helper
markers, clip side, patch area alignment) are in that landscape PAGE's words.

It is DRAWN as 4.3.83 drew it (decision B3 of the redesign): this module puts the page's
values into the words of the 4.3.83 i1iO build (`upright_kwargs`), that build lays the
chart out and draws it upright, and the finished pages are turned ONCE, a quarter turn
clockwise, at whole pixels (`workflow.layout_engine.page_frame.turn_picture`). So a chart
with default values is 4.3.83's, pixel for pixel, turned.

THE WIRING. Which page control sets which distance is Knut's (2026-12-01, answers 1 to 7,
DESIGN.md section 11). Each choice is ONE named value in `WIRING`, per rule version
(`page_frame.RULES_KEY`, the recipe's `i1io_rules`):

* rules 0 (every chart a 4.3.83 recipe describes, old saves above all): what 4.3.83 did,
  so the chart is the one it made. Its letters' edge was its "B" box, which the old-save
  conversion turns into "Sides"; its numbers' edge its own "Clip" box, now "T"; the clip
  content shared the numbers' distance; the numbers' band started at the clip border's
  inner edge; the line with the chart's name hung `chart.LINE_TO_STRIPS_MM` from the
  strips.
* rules 1 (new charts, Knut's rules): Sides LIMITS the strip letters and does not move
  them (answer 2, as T does with Top); the numbers along the top at T; the clip content
  starts at T from the top edge (answer 3, default 4 mm); the row numbers keep at least
  1 mm from the patch area and from the clip content (answer 5); the name line is the
  standard Sheet text at the bottom, placed by B (answer 6); the strip letters stand in
  a column as wide as the widest label, "Line distance" from their underline, and
  "Left", "Centred" and "Right" align them inside it (Knut, 2026-12-03, point 6, which
  replaced 20:32's "Left against Sides"); it never moves a patch.

A value marked not built is refused, with its reason, where it would change the chart
(`WiringNotBuilt`), until the engine separates what 4.3.83 shared; nothing lays out a
rule-1 chart before the panel writes one (step 5).
"""
from __future__ import annotations

from typing import Mapping

TOP = "T"          # the text distance at the top edge (`text_edge_top`)
BOTTOM = "B"       # the text distance at the bottom edge (`text_edge`)
SIDES = "Sides"    # the text distance at the left and right edges (`text_edge_clip`)

#: The build-kwargs key of each page control.
_CONTROL_KEY = {TOP: "text_edge_top", BOTTOM: "text_edge", SIDES: "text_edge_clip"}
#: The shared boxes' default (`LayoutRecipe.text_edge*_mm`).
_BOX_DEFAULT_MM = 4.0

# ---- THE WIRING (one line each) -----------------------------------------------------------
RULES_4383 = 0
RULES_KNUT = 1
#: Knut's check of 4.3.90 (2026-12-04): `workflow.i1io.chart.RULES_V2`
RULES_V2 = 2
#: the strip letters' edge: a control (it MOVES the letters) or LETTERS_FOLLOW_STRIPS
LETTERS_FOLLOW_STRIPS = "follow the strips"

WIRING = {
    RULES_4383: {
        "LETTERS_EDGE_FROM": SIDES,                 # 4.3.83's "B", converted
        "NUMBERS_EDGE_FROM": TOP,                   # 4.3.83's "Clip", converted
        "CLIP_CONTENT_START_FROM": "numbers edge",  # shared with the numbers
        "NUMBERS_CLEAR_MM": "4.3.83",               # band from the clip's inner edge
        "SHEET_TEXT_FROM": "strips",                # 2 mm from the strips
        "LETTERS_ALIGNED_AT": "letters edge",       # 4.3.83: the letters' own edge
    },
    RULES_KNUT: {
        "LETTERS_EDGE_FROM": LETTERS_FOLLOW_STRIPS,  # answer 2: Sides is a limit
        "NUMBERS_EDGE_FROM": TOP,
        "CLIP_CONTENT_START_FROM": TOP,              # answer 3: T, default 4.0 mm
        "NUMBERS_CLEAR_MM": 1.0,                     # answer 5
        "SHEET_TEXT_FROM": BOTTOM,                   # answer 6: Sheet text with B
        # Knut 2026-12-03 (point 6, replacing 20:32's "Left against Sides"): a
        # column as wide as the widest label beside the underline
        "LETTERS_ALIGNED_AT": "column",
    },
    # Knut's check of 4.3.90 (2026-12-04): as rule 1, and with a clip border
    # the patch numbers stand next to the patches (point 9: they sat at the
    # band's edge, touching its text and far from the patches); the bottom
    # edge carries the standard Sheet text and layout summary (point 3)
    RULES_V2: {
        "LETTERS_EDGE_FROM": LETTERS_FOLLOW_STRIPS,
        "NUMBERS_EDGE_FROM": TOP,
        "CLIP_CONTENT_START_FROM": TOP,
        "NUMBERS_CLEAR_MM": 1.0,
        "SHEET_TEXT_FROM": BOTTOM,
        "LETTERS_ALIGNED_AT": "column",
        "NUMBERS_NEXT_TO_PATCHES": True,
        "BOTTOM_TEXT": "sheet text",
    },
}
for _old in (RULES_4383, RULES_KNUT):
    WIRING[_old].setdefault("NUMBERS_NEXT_TO_PATCHES", False)
    WIRING[_old].setdefault("BOTTOM_TEXT", "name line")
#: What the build lays out today, per choice: the values it can honour. A choice set to
#: anything else is refused where it applies (`check_wiring`).
BUILT = {
    "LETTERS_EDGE_FROM": (TOP, BOTTOM, SIDES, LETTERS_FOLLOW_STRIPS),
    "NUMBERS_EDGE_FROM": (TOP, BOTTOM, SIDES),
    "CLIP_CONTENT_START_FROM": ("numbers edge", TOP),
    "NUMBERS_CLEAR_MM": ("4.3.83", 1.0),
    "SHEET_TEXT_FROM": ("strips", BOTTOM),
    "LETTERS_ALIGNED_AT": ("letters edge", SIDES, "column"),
    "NUMBERS_NEXT_TO_PATCHES": (False, True),
    "BOTTOM_TEXT": ("name line", "sheet text"),
}
#: the choices that matter only with the clip border on
_CLIP_ONLY = ("CLIP_CONTENT_START_FROM", "NUMBERS_CLEAR_MM")


class WiringNotBuilt(ValueError):
    """A wiring choice the engine does not lay out yet."""


def rules_of(kw: Mapping) -> int:
    try:
        return int(kw.get("i1io_rules") or 0)
    except (TypeError, ValueError):
        return 0


def wiring_of(kw: Mapping) -> dict:
    rules = rules_of(kw)
    if rules not in WIRING:
        raise WiringNotBuilt(f"i1io_rules = {rules}: no such rule version")
    return WIRING[rules]


def check_wiring(kw: Mapping) -> dict:
    """The wiring of the chart *kw*; refuses (`WiringNotBuilt`) a choice the build cannot
    honour where it would change the chart."""
    w = wiring_of(kw)
    clip = bool(kw.get("i1io_clip_border"))
    for name, built in BUILT.items():
        if name in _CLIP_ONLY and not clip:
            continue
        if w[name] not in built:
            raise WiringNotBuilt(
                f"{name} = {w[name]!r} (rules {rules_of(kw)}): 4.3.83 shares this "
                f"distance with another one; the engine lays out only {built!r} so far")
    return w


def _f(v, default: float) -> float:
    try:
        return float(default if v is None else v)
    except (TypeError, ValueError):
        return default


def _control(kw: Mapping, which: str) -> float:
    v = _f(kw.get(_CONTROL_KEY[which]), _BOX_DEFAULT_MM)
    if rules_of(kw) >= RULES_KNUT and v <= 0:
        # A TYPED 0 IS "NOT USED, 4.0 mm", as in every chart's boxes
        # (`LayoutRecipe.effective_text_edge_*`, Knut 2026-12-03: one minimum
        # for T, B and Sides). An old save (rule 0) reads its value as it did.
        return _BOX_DEFAULT_MM
    return v


def upright_kwargs(kw: Mapping) -> dict:
    """The build kwargs *kw* of an i1iO chart with its strip labels on the left, in the
    landscape page's words, as the kwargs the 4.3.83 i1iO build reads (its upright page's
    words). The key ``strip_label_side`` is dropped (the result is laid out once, never
    turned again); every value with no direction passes as it is."""
    from workflow.layout_engine import page_frame
    from workflow.layout_engine import strip_frame as sf
    w = check_wiring(kw)
    out = dict(kw)
    out.pop(sf.KEY, None)
    side = sf.LEFT
    if out.get("margins") is not None:
        out["margins"] = tuple(float(v) for v in sf.strip_margins(side, out["margins"]))
    if "offset_x" in kw or "offset_y" in kw:
        out["offset_x"], out["offset_y"] = sf.strip_move(
            side, _f(kw.get("offset_x"), 0.0), _f(kw.get("offset_y"), 0.0))
    if "i1io_align" in kw:
        out["i1io_align"] = page_frame.upright_align_of_landscape(
            str(kw.get("i1io_align") or ""))
    # the label offsets (Y the build key without "_x"), moved as a move is
    ly, lx = _f(kw.get("strip_label_offset_mm"), 0.0), _f(kw.get("strip_label_offset_x_mm"), 0.0)
    ox, oy = sf.strip_move(side, lx, ly)
    out["strip_label_offset_mm"] = oy
    if ox or "strip_label_offset_x_mm" in kw:
        out["strip_label_offset_x_mm"] = ox
    if "indicator_align" in kw:
        out["indicator_align"] = page_frame.upright_letter_align_of_landscape(
            kw.get("indicator_align"))
        if out["indicator_align"] is None:
            out.pop("indicator_align")
    if "helper_markers_top_bottom" in kw or "helper_markers_sides" in kw:
        out["helper_markers_top_bottom"] = bool(kw.get("helper_markers_sides", True))
        out["helper_markers_sides"] = bool(kw.get("helper_markers_top_bottom", True))
    if str(kw.get("clip_side") or "") == "top":
        out["clip_side"] = "left"
    if kw.get("clip_text_align") in ("left", "right"):
        # the clip text's Alignment in the landscape page's words (point 6):
        # the landscape left is the upright bottom, its right the upright top
        out["clip_text_align"] = {"left": "bottom", "right": "top"}[
            kw["clip_text_align"]]
    _bottom_band = (rules_of(kw) >= RULES_V2 and bool(kw.get("i1io_clip_border"))
                    and str(kw.get("clip_side") or "") == "bottom")
    if _bottom_band:
        # RULE 2: THE CLIP BORDER ALONG THE BOTTOM (Knut's check of 4.3.90,
        # point 3): the upright page's right edge. The engine turns a right
        # band's content half a turn; the quarter turn to the landscape sheet
        # then stands it on its head, so it is turned back here and reads the
        # right way up as the sheet lies on the table
        out["clip_side"] = "right"
        out["clip_flip_180"] = not bool(kw.get("clip_flip_180"))
    if rules_of(kw) >= RULES_V2 and ("clip_image_offset_x" in kw
                                     or "clip_image_offset_y" in kw):
        # "LOGO MOVE" IN THE LANDSCAPE PAGE'S WORDS (Knut, 2026-12-04, point
        # 7): X moves the logo to the right, Y down, as the sheet lies on the
        # table. The upright band (along the upright page's left edge) takes X
        # across it and Y along it, and the quarter turn makes the upright X
        # the landscape Y and the upright Y the landscape -X. A rule-0 or
        # rule-1 save keeps the meaning it was saved with.
        lx = _f(kw.get("clip_image_offset_x"), 0.0)
        ly = _f(kw.get("clip_image_offset_y"), 0.0)
        out["clip_image_offset_x"] = ly
        out["clip_image_offset_y"] = -lx
    # THE WIRING: the 4.3.83 build reads the letters' edge from `text_edge` and the
    # numbers' edge from `i1io_numbers_edge_mm` (None = its 10 mm); it overwrites
    # `text_edge_top` and `text_edge_clip` whatever they say
    numbers = _f(kw.get(_CONTROL_KEY[w["NUMBERS_EDGE_FROM"]]),
                 page_frame.NUMBERS_EDGE_DEFAULT_MM)
    out["i1io_numbers_edge_mm"] = (None if numbers == page_frame.NUMBERS_EDGE_DEFAULT_MM
                                   else numbers)
    if w["LETTERS_EDGE_FROM"] == LETTERS_FOLLOW_STRIPS:
        # the letters stand next to the strips wherever the margins put them; the
        # control is a limit, checked (`workflow.text_edge_fit`), never a place
        from workflow.i1io import table_facts as F
        out["text_edge"] = F.LETTER_EDGE_MM.value
    else:
        out["text_edge"] = _control(kw, w["LETTERS_EDGE_FROM"])
    out["text_edge_top"] = _BOX_DEFAULT_MM
    out["text_edge_clip"] = _BOX_DEFAULT_MM
    if out.get("i1io_numbers_edge_mm") is None:
        out.pop("i1io_numbers_edge_mm", None)
    if w["LETTERS_ALIGNED_AT"] == "column":
        from workflow.i1io import chart as C
        out[C.LETTER_COLUMN_KEY] = True
    elif w["LETTERS_ALIGNED_AT"] != "letters edge":
        # Knut, 2026-12-01 20:32: letter alignment "Left" puts the letters
        # against "Sides" at the left edge ("Right" against the strips). Only
        # their place in the band: the band, and every patch, stays put
        from workflow.i1io import chart as C
        out[C.LETTERS_ALIGN_EDGE_KEY] = _control(kw, w["LETTERS_ALIGNED_AT"])
    if w["SHEET_TEXT_FROM"] != "strips":
        # the line with the chart's name is the Sheet text, "B" from the bottom
        out["sheet_text_bottom_mm"] = _control(kw, w["SHEET_TEXT_FROM"])
        if _bottom_band:
            # …from the band's inner edge when the clip border is at the bottom
            from workflow.i1io import chart as C
            out["sheet_text_bottom_mm"] += C.clip_width_of(
                {**kw, "i1io_rules": rules_of(kw)})
    if kw.get("i1io_clip_border") and _bottom_band:
        # the content from "B" at the paper's bottom edge, and from "Sides"
        # at both ends, as the top band's from "T"
        from workflow.i1io import chart as C
        out[C.CLIP_CONTENT_EDGE_KEY] = _control(kw, BOTTOM)
        out[C.CLIP_ENDS_KEY] = _control(kw, SIDES)
        if w["NUMBERS_NEXT_TO_PATCHES"]:
            # …and the patch numbers stand next to the patches at the top, as
            # beside a top band (Knut's pass of 4.3.91, B1: they stayed where
            # a top band would have put them, about 15 mm above the patches)
            out[C.NUMBERS_HUG_KEY] = True
    if kw.get("i1io_clip_border") and not _bottom_band:
        from workflow.i1io import chart as C
        if w["CLIP_CONTENT_START_FROM"] != "numbers edge":
            out[C.CLIP_CONTENT_EDGE_KEY] = _control(kw, w["CLIP_CONTENT_START_FROM"])
            # …and it runs from "Sides" to "Sides" along the top (point 14)
            out[C.CLIP_ENDS_KEY] = _control(kw, SIDES)
        if w["NUMBERS_CLEAR_MM"] != "4.3.83":
            out[C.NUMBERS_CLEAR_KEY] = float(w["NUMBERS_CLEAR_MM"])
            # the band's width is the floor beside it; the numbers stand in it
            out[C.CLIP_FLOOR_IS_WIDTH_KEY] = True
        if w["NUMBERS_NEXT_TO_PATCHES"]:
            # rule 2: …next to the patches, never further out than that
            out[C.NUMBERS_HUG_KEY] = True
    return out


# ---- the Left chart's furniture as STANDARD furniture (B's warning seam, HOOKS) -----------

def furniture_of(kw: Mapping, patches: int, dpi: "int | None" = None, page: int = 0
                 ) -> dict:
    """Where the furniture of the i1iO chart *kw* stands, as the standard checks read
    furniture (`workflow.warning_frame.HOOKS`), measured by the very functions that draw
    it (`workflow.i1io.chart`: the letters, their underline, the patch numbers, the clip
    border, the line with the chart's name).

    *kw*: the chart's build kwargs, in the landscape page's words (``strip_label_side``
    "left") or in the 4.3.83 frame's words; *patches*: how many; *page*: which page (0).

    Returned (mm; every rect ``(x0, y0, x1, y1)`` on the PAGE, the landscape sheet as the
    preview shows it, origin top left):

    * ``page_mm`` (w, h); ``patch_area`` (the patches' ink, page *page*);
    * ``letters``: every strip letter's ink box; ``underline``: the underline's boxes;
      ``letter_band``: the box round both;
    * ``numbers``: every patch number's ink box; ``number_band``: the box round them;
    * ``clip_band`` (the band from the paper edge to its inner line),
      ``clip_content`` (where its content may stand) and ``clip_ink_reach_mm`` (how far
      down its ink reaches), or None without a clip border;
    * ``sheet_text``: the line with the chart's name (``rect``, ``size_mm``, ``text``);
    * ``letter_shift``: "Label offset X" as the build holds it (``asked_mm``,
      ``used_mm``, ``held`` by the paper's edges, ``near_neighbour``, ``pitch_mm``,
      ``page_axis`` the page axis it moves along), None at 0; ``off_sheet``: every
      letter, underline or number box partly or wholly beyond the paper edge
      (``what``, ``rect``, ``where``), the rules of `chart.furniture_warnings`;
    * ``formula``: the standard label fields in the warnings' FORMULA frame (the page
      turned so the strip letters are at its top, `warning_frame.formula_rect`):
      ``margins`` (t, r, b, l); ``label_anchor_mm``, the band's anchor (the formula's top
      margin: with "Prioritise patch size" the margin anchors the letters, Knut's answer
      3); ``anchored_by_margin`` True; and, measured from the FORMULA TOP EDGE (the page's
      left edge), ``label_ink_top_mm`` where the letters' ink begins,
      ``label_ink_bottom_mm`` where it ends, ``label_ink_reach_mm`` where the underline
      ends, and ``label_band_mm`` where the patch area begins. (On a Left chart the band
      lies between the page edge and the patches, so these are given from the edge, not
      down from the anchor as the Top chart's own fields are.)
    """
    from workflow import warning_frame as wf
    from workflow.i1io import chart as C
    from workflow.layout_engine import geometry, instruments, papers
    from workflow.layout_engine import strip_frame as sf
    if not kw.get("area_target_count") and int(patches or 0) > 0:
        # THE CHART THAT IS BUILT, NOT ANOTHER ONE (Knut's check of 4.3.90,
        # point 9): "Prioritise chart area" sizes the patches by the count
        # (`chart.py` gives the build `area_target_count`), and a honeycomb
        # without it was modelled at the patch-first size, 3 mm further in:
        # "the strip letters are printed over the patches" fired with 2 mm of
        # white between them, and letters moved past "Sides" said nothing
        kw = {**kw, "area_target_count": int(patches)}
    up = upright_kwargs(kw) if sf.side_of(kw.get(sf.KEY)) == sf.LEFT else dict(kw)
    up["instrument"] = "IO2"
    dpi = int(dpi or up.get("dpi") or 300)
    fixed = C.fixed_build_kwargs(up)
    geom = instruments.geom_from_build_kwargs(up)
    w, h = papers.piece_mm_of(fixed)
    layout = geometry.compute(geom, w, h, int(patches))
    labels, shift = C.held_letters(geom, layout, w, h, dpi, C.label_wishes(fixed))
    W, H = sf.page_size(sf.LEFT, w, h)

    def pg(r):
        return tuple(round(v, 4) for v in sf.page_rect(sf.LEFT, tuple(r[:4]), w, h))

    def hull(rects):
        rects = list(rects)
        if not rects:
            return None
        return (min(r[0] for r in rects), min(r[1] for r in rects),
                max(r[2] for r in rects), max(r[3] for r in rects))

    letters = [pg(b) for b in C.letter_boxes(geom, layout, w, h, page, dpi, labels)]
    underline = [pg(r) for r, _rgb in C.underline_rects(geom, layout, w, h, page, labels)]
    numbers = [pg(b) for b in C._number_boxes(geom, layout, w, h, page, dpi, labels)]
    cells = C.page_patches(geom, layout, w, h, page)
    patch_area = pg(hull((c[3], c[4], c[5], c[6]) for c in cells)) if cells else None
    # the content's own rectangle (the engine's, `geometry.clip_area_mm`)
    area = geometry.clip_area_mm(geom, h, w)
    clip = ((area[0], area[1], area[0] + area[2], area[1] + area[3])
            if area is not None and C.clip_band_mm(geom, w) else None)
    band = C.clip_band_mm(geom, w)
    clip_band = pg((band[0], 0.0, band[1], h)) if band else None
    plan = C.line_plan(geom, layout, w, h, page, name=str(up.get("project") or ""),
                       sheet_text=str(up.get("chart_text") or ""), dpi=dpi,
                       labels=labels, band=C.in_band(geom, C.marked_of(fixed)),
                       style=C.text_style_of(fixed), align=C.text_align_of(fixed))
    size_mm = float(plan.get("text_size_px") or 0) * 25.4 / dpi
    g0, g1 = plan.get("group") or (0.0, 0.0)
    lx = float(plan.get("line_x") or 0.0)
    sheet_rect = pg((lx - size_mm / 2.0, g0, lx + size_mm / 2.0, g1)) if g1 > g0 else None
    page_margins = sf.page_margins(sf.LEFT, (geom.margin_t, geom.margin_r,
                                             geom.margin_b, geom.margin_l))
    fm = wf.formula_margins(sf.LEFT, page_margins)
    lband = hull(letters + underline)

    def ftop(r):
        x0, y0, x1, y1 = wf.formula_rect(sf.LEFT, r, W, H)
        return y0, y1
    formula = {"margins": tuple(round(v, 4) for v in fm),
               "label_anchor_mm": round(float(fm[0]), 4),
               "anchored_by_margin": True}
    if getattr(geom, "row_labels_hug", False):
        # rule 2 (Knut's check of 4.3.90): the numbers stand next to the
        # patches, so only moving the patches moves them; the "Top" typed is
        # what a person changes (the landscape page's own words)
        formula["numbers_hug"] = True
        try:
            formula["typed_top_mm"] = float((kw.get("margins") or (0.0,))[0])
        except (TypeError, ValueError, IndexError):
            pass
    if letters:
        tops = [ftop(b) for b in letters]
        formula["label_ink_top_mm"] = round(min(t[0] for t in tops), 4)
        formula["label_ink_bottom_mm"] = round(max(t[1] for t in tops), 4)
        reach = [ftop(b) for b in letters + underline]
        formula["label_ink_reach_mm"] = round(max(t[1] for t in reach), 4)
        if patch_area is not None:
            formula["label_band_mm"] = round(ftop(patch_area)[0], 4)
    # THE THREE CHECKS THE i1iO's OWN BUILD MAKES (`chart.held_letters`,
    # `chart.furniture_warnings`), as data, with the same rules: "Label offset X"
    # held sideways by the paper's edges (and whether a letter then stands
    # nearer the next strip than its own), and what stands partly or wholly off
    # the sheet (beyond the paper edge, no tolerance, as `furniture_warnings`)
    letter_shift = None
    if shift is not None:
        mx = sf.page_move(sf.LEFT, 1.0, 0.0)       # the strip frame's X on the page
        letter_shift = {"asked_mm": shift.asked_mm, "used_mm": shift.used_mm,
                        "held": shift.held_by == "edge",
                        "near_neighbour": bool(shift.near_neighbour),
                        "pitch_mm": shift.pitch_mm, "page_axis": "y" if mx[1] else "x"}

    def where(b):
        if b[2] <= 0 or b[3] <= 0 or b[0] >= W or b[1] >= H:
            return "off"
        if b[0] < 0 or b[1] < 0 or b[2] > W or b[3] > H:
            return "partly off"
        return ""
    off_sheet = [{"what": what, "rect": b, "where": where(b)}
                 for what, boxes in (("letter", letters), ("underline", underline),
                                     ("number", numbers))
                 for b in boxes if where(b)]
    return {"page_mm": (W, H), "patch_area": patch_area, "letters": letters,
            "letter_shift": letter_shift, "off_sheet": off_sheet,
            "underline": underline, "letter_band": lband, "numbers": numbers,
            "number_band": hull(numbers),
            "clip_band": clip_band, "clip_content": pg(clip) if clip else None,
            # which page edge the band runs along: "top", or "bottom" (rule 2,
            # the upright page's right edge; Knut's pass of 4.3.91, B1: a bottom
            # band was checked as if it were at the top and named "Top")
            "clip_edge": ("bottom" if band and str(getattr(geom, "clip_side", "left"))
                          == "right" else "top"),
            # whether the band is asked to print anything (a logo, text)
            "clip_prints": bool(band) and str(fixed.get("clip_content_mode")
                                              or "off") != "off",
            # how far down from the page's top edge the content's INK reaches, as
            # the page draws it (centred across the band; the 4.3.86 test, finding
            # 5: the uncentred reach the labels are laid out against said 19.7 mm
            # where the ink ends at 17.1, and "only 0.9 mm" fired at every width)
            "clip_ink_reach_mm": (_drawn_clip_reach(geom, fixed)
                                  if clip and str(getattr(geom, "clip_side", "left"))
                                  != "right" else None),
            "sheet_text": {"rect": sheet_rect, "size_mm": round(size_mm, 4),
                           "text": plan.get("text", ""),
                           # why the build leaves it off (`chart.LEFT_OFF_*`),
                           # "" when it is printed (Knut's pass of 4.3.91, S3)
                           "left_off": str(plan.get("left_off") or "")},
            "formula": formula}


def _drawn_clip_reach(geom, fixed: Mapping) -> "float | None":
    """The clip content's printed ink reach (mm from the page's top edge), or the
    engine's laid-out reach when the drawn one cannot be measured."""
    from workflow.layout_engine import raster
    laid = float(getattr(geom, "clip_content_reach_mm", -1.0) or -1.0)
    try:
        drawn = raster.clip_content_drawn_reach_mm(geom, dict(fixed))
    except Exception:      # noqa: BLE001 - the laid-out reach, as before
        drawn = None
    if drawn is None:
        return round(laid, 4) if laid >= 0 else None
    return round(float(drawn), 4)
