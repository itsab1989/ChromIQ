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
  standard Sheet text at the bottom, placed by B (answer 6).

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
#: the strip letters' edge: a control (it MOVES the letters) or LETTERS_FOLLOW_STRIPS
LETTERS_FOLLOW_STRIPS = "follow the strips"

WIRING = {
    RULES_4383: {
        "LETTERS_EDGE_FROM": SIDES,                 # 4.3.83's "B", converted
        "NUMBERS_EDGE_FROM": TOP,                   # 4.3.83's "Clip", converted
        "CLIP_CONTENT_START_FROM": "numbers edge",  # shared with the numbers
        "NUMBERS_CLEAR_MM": "4.3.83",               # band from the clip's inner edge
        "SHEET_TEXT_FROM": "strips",                # 2 mm from the strips
    },
    RULES_KNUT: {
        "LETTERS_EDGE_FROM": LETTERS_FOLLOW_STRIPS,  # answer 2: Sides is a limit
        "NUMBERS_EDGE_FROM": TOP,
        "CLIP_CONTENT_START_FROM": TOP,              # answer 3: T, default 4.0 mm
        "NUMBERS_CLEAR_MM": 1.0,                     # answer 5
        "SHEET_TEXT_FROM": BOTTOM,                   # answer 6: Sheet text with B
    },
}
#: What the build lays out today, per choice: the values it can honour. A choice set to
#: anything else is refused where it applies (`check_wiring`).
BUILT = {
    "LETTERS_EDGE_FROM": (TOP, BOTTOM, SIDES, LETTERS_FOLLOW_STRIPS),
    "NUMBERS_EDGE_FROM": (TOP, BOTTOM, SIDES),
    "CLIP_CONTENT_START_FROM": ("numbers edge",),
    "NUMBERS_CLEAR_MM": ("4.3.83",),
    "SHEET_TEXT_FROM": ("strips",),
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
    return _f(kw.get(_CONTROL_KEY[which]), _BOX_DEFAULT_MM)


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
    return out
