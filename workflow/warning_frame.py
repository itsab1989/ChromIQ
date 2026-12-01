"""THE WARNINGS' FRAME: every text-position and overlap check of the standard layout, for
"Strip label position" Top and Left (the i1iO redesign, step 6; Knut's answer 3 of
2026-12-01, KNUT_ANSWERS_1748.txt).

Knut's transfer rule:

    "when strip label position is set to Left, then all the formulas for checking of text
    overlapping warnings etc must be transferred to work for the left page edge, with the
    left margin, and left edge of the patch area and the strip text on the left side
    (instead of top page edge, with the top margin, and top edge of the patch area and the
    strip text on the top side). This same transfer of text warning and overlapping
    functions that work for the left and right side of the page when strip label position
    is set to Top, must be transferred to work on the top and bottom side of the page when
    strip label position is set to Left (and in this case the T and B parameters are used
    in those formulas instead of the Sides, previously Clip)."

and answer 2: with Left, "Sides" limits the strip letters on the left AND the text on the
right side of the page.

THE FORMULA FRAME. Every check in `workflow/text_edge_fit.py` (and the off-sheet checks of
`geometry`) is written for the strip labels at the TOP: its "top" is the strip labels'
edge, its "left" / "right" the side edges, its "bottom" the sheet text's edge. With Top the
formula frame IS the page. With Left it is the page turned a quarter turn CLOCKWISE, so the
page's LEFT edge (the strip letters) is the formula's top:

    page left   -> formula top      (left margin, left patch edge, strip text; "Sides")
    page top    -> formula right    (a side formula, with "T")
    page bottom -> formula left     (a side formula, with "B")
    page right  -> formula bottom   (text on the right, limited by "Sides", answer 2)

That is the strip frame of `workflow.layout_engine.strip_frame` (the engine's frame for a
Left chart, where the 4.3.83 i1iO renderer puts the letters at the strips' BOTTOM end)
turned half a turn: built from its edge map, not written again.

THE ROLES. Knut's answer 6 keeps the Sheet text at the bottom with B ("as before"), and
answer 2 lets "Sides" limit text on the right. So not every check turns with the page; each
check has a ROLE, and the role says in which frame it is asked on a Left chart (`ROLES`):

    strip labels  Top: page top, T              Left: page left, Sides     (turned)
    side text     Top: page left/right, Sides   Left: page top/bottom, T/B (turned)
    sheet text    Top: page bottom, B           Left: page bottom, B       (the page)
    right text    Top: (a side text)            Left: page right, Sides    (the page)

So no formula is written twice: a Left chart's page values are put into the formula frame
here (`formula_margins`, `formula_distances`, `formula_point`, `formula_rect`,
`formula_size`, `formula_report`), the one formula answers, and its edge names are put back
into the page's words for the person (`page_edge_of_formula`). With Top every function here
gives back what it was given, so every warning of every instrument is the warning it was.

`INVENTORY` lists every check, where it lives, the edge and the control it uses with Top,
and where they go with Left.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Mapping

from workflow.layout_engine import strip_frame as sf

TOP = sf.TOP
LEFT = sf.LEFT
_EDGES = ("top", "right", "bottom", "left")
_OPPOSITE = {"top": "bottom", "bottom": "top", "left": "right", "right": "left"}

#: The three text distances by their names in the panel (stored keys unchanged:
#: `text_edge_top`, `text_edge`, `text_edge_clip`).
T, B, SIDES = "T", "B", "Sides"


def _side(side) -> str:
    return sf.side_of(side)


# ---- edges ------------------------------------------------------------------------------

def formula_edge(side, page_edge: str) -> str:
    """The formula frame's edge a page edge is judged as (Top: the same edge)."""
    if page_edge not in _EDGES:
        raise ValueError(f"unknown edge {page_edge!r}")
    if _side(side) == TOP:
        return page_edge
    # the strip frame's edge of the page edge, half a turn: the strip frame puts the
    # strip letters at its BOTTOM, the formulas at their TOP
    return _OPPOSITE[sf.strip_edge(sf.LEFT, page_edge)]


def page_edge_of_formula(side, formula_edge_name: str) -> str:
    """The page edge a formula's edge name stands for (to word a warning for a person)."""
    if formula_edge_name not in _EDGES:
        raise ValueError(f"unknown edge {formula_edge_name!r}")
    if _side(side) == TOP:
        return formula_edge_name
    return sf.page_edge(sf.LEFT, _OPPOSITE[formula_edge_name])


def formula_margins(side, page_margins: "Iterable[float]"):
    """Page margins (top, right, bottom, left) as the formula frame's (same order). Top:
    the very object."""
    if _side(side) == TOP:
        return page_margins
    m = dict(zip(_EDGES, page_margins))
    return tuple(m[page_edge_of_formula(side, e)] for e in _EDGES)


def formula_distances(side, t: float, b: float, sides: float) -> dict:
    """The text distance each FORMULA edge is held to, from the panel's T, B and Sides:
    ``{"top", "right", "bottom", "left"}``.

    Top: T at the top (strip labels), B at the bottom (sheet text), Sides at both sides.
    Left (Knut, answers 2 and 3): Sides at the left (the strip letters, the formulas' top)
    and at the right (text on the right side, the formulas' bottom); T at the top and B at
    the bottom (the formulas' side edges)."""
    page = {"top": t, "bottom": b, "left": sides, "right": sides}
    if _side(side) == TOP:
        return dict(page)
    return {e: page[page_edge_of_formula(side, e)] for e in _EDGES}


def control_of_formula_edge(side, formula_edge_name: str) -> str:
    """The panel's name of the distance a formula edge is held to: "T", "B" or "Sides"."""
    page = page_edge_of_formula(side, formula_edge_name)
    return {"top": T, "bottom": B, "left": SIDES, "right": SIDES}[page]


# ---- sizes, points, rects -----------------------------------------------------------------

def formula_size(side, page_w: float, page_h: float) -> "tuple[float, float]":
    """The formula frame's (width, height) of a page *page_w* x *page_h*."""
    if _side(side) == TOP:
        return page_w, page_h
    return page_h, page_w


def formula_point(side, X: float, Y: float, page_w: float, page_h: float
                  ) -> "tuple[float, float]":
    """Page point (X, Y) (mm from the page's top left) in the formula frame: a quarter
    turn clockwise, so the page's left edge is the formula frame's top."""
    if _side(side) == TOP:
        return X, Y
    return page_h - Y, X


def page_point_of_formula(side, x: float, y: float, page_w: float, page_h: float
                          ) -> "tuple[float, float]":
    """The inverse of `formula_point`."""
    if _side(side) == TOP:
        return x, y
    return y, page_h - x


def formula_rect(side, rect, page_w: float, page_h: float):
    """Page rect (X0, Y0, X1, Y1) in the formula frame (normalised). Top: the object."""
    if _side(side) == TOP:
        return rect
    X0, Y0, X1, Y1 = (float(v) for v in rect)
    a = formula_point(side, X0, Y0, page_w, page_h)
    b = formula_point(side, X1, Y1, page_w, page_h)
    return (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))


def formula_markers(side, top_bottom: bool, sides: bool) -> "tuple[bool, bool]":
    """The ruler helper markers' two switches (page "Top/bottom", page "Sides") as the
    formula frame's (top/bottom, sides): Left swaps them."""
    if _side(side) == TOP:
        return top_bottom, sides
    return sides, top_bottom


@dataclass(frozen=True)
class FormulaReport:
    """A "Measured from Preview" report's four realised margins in the formula frame."""
    top_mm: "float | None"
    right_mm: "float | None"
    bottom_mm: "float | None"
    left_mm: "float | None"


def formula_report(side, report):
    """The realised margins of *report* (anything with ``top_mm``, ``right_mm``,
    ``bottom_mm``, ``left_mm``, measured on the page as shown) in the formula frame. Top:
    the report itself."""
    if report is None or _side(side) == TOP:
        return report
    page = {e: getattr(report, f"{e}_mm", None) for e in _EDGES}
    return FormulaReport(**{f"{e}_mm": page[page_edge_of_formula(side, e)]
                            for e in _EDGES})


# ---- the roles ------------------------------------------------------------------------------

STRIP_LABELS = "strip labels"
SIDE_TEXT = "side text"
SHEET_TEXT = "sheet text"
RIGHT_TEXT = "right text"
EVERY_EDGE = "every edge"
TURNED, PAGE = "turned", "page"

#: role -> side -> (the frame its formulas are asked in, the page edges it is about, the
#: control(s) holding those edges)
ROLES = {
    STRIP_LABELS: {TOP: (PAGE, ("top",), (T,)), LEFT: (TURNED, ("left",), (SIDES,))},
    SIDE_TEXT: {TOP: (PAGE, ("left", "right"), (SIDES, SIDES)),
                LEFT: (TURNED, ("bottom", "top"), (B, T))},
    SHEET_TEXT: {TOP: (PAGE, ("bottom",), (B,)), LEFT: (PAGE, ("bottom",), (B,))},
    RIGHT_TEXT: {TOP: (PAGE, ("right",), (SIDES,)), LEFT: (PAGE, ("right",), (SIDES,))},
    EVERY_EDGE: {TOP: (PAGE, _EDGES, (T, SIDES, B, SIDES)),
                 LEFT: (TURNED, _EDGES, (T, SIDES, B, SIDES))},
}


def role_frame(side, role: str) -> str:
    """The frame a role's formulas are asked in: PAGE (as on a Top chart) or TURNED (the
    formula frame of this module)."""
    return ROLES[role][_side(side)][0]


def role_side(side, role: str) -> str:
    """The `side` to hand this module's other functions for *role*: Left only where the
    role turns, so a role asked in the page frame gives every value back as it is."""
    return LEFT if role_frame(side, role) == TURNED else TOP


def role_page_edges(side, role: str) -> "tuple[str, ...]":
    return ROLES[role][_side(side)][1]


def role_controls(side, role: str) -> "tuple[str, ...]":
    return ROLES[role][_side(side)][2]


# ---- the inventory --------------------------------------------------------------------------

@dataclass(frozen=True)
class Check:
    """One text-position or overlap check: its name, where it lives, the formula edge and
    the distance it uses with Top, and how it reaches a Left chart."""
    name: str
    role: str
    where: str
    formula_edge: str          # "top", "bottom", "left", "right", "side" (each side), "all"
    uses: str                  # the panel control(s) its distance comes from with Top
    left_status: str           # "frame": through this module (in the frame its ROLE names); "hook": needs the engine's
    #                            furniture of a Left chart (see HOOKS); "page": already in
    #                            the page's frame (measured off the shown page)


def _c(*a) -> Check:
    return Check(*a)


#: Every check Knut tested on a Top chart (#182 and the i1iO rounds), with its Left route.
INVENTORY: "tuple[Check, ...]" = (
    # the strip labels' edge (Top: the top; Left: the left, with Sides)
    _c("strip_label_overlap", STRIP_LABELS, "text_edge_fit / tab_chart", "top", "T + top margin", "hook"),
    _c("strip_letters_above_text_edge", STRIP_LABELS, "text_edge_fit / tab_chart", "top", "T", "hook"),
    _c("strip_label_marker_overlap", STRIP_LABELS, "text_edge_fit", "top", "helper markers", "hook"),
    _c("strip_label_squeeze", STRIP_LABELS, "text_edge_fit", "top", "T + top margin", "frame"),
    _c("strip_label_top_mm", STRIP_LABELS, "text_edge_fit", "top", "T + helper markers", "frame"),
    _c("underline as part of the label (label_ink_bottom_mm)", STRIP_LABELS, "raster / tab_chart", "top",
       "T + top margin", "hook"),
    _c("strip letters into their neighbours", STRIP_LABELS, "tab_chart", "top", "label size", "hook"),
    _c("strip letters held sideways (Label offset X)", SIDE_TEXT, "raster.strip_label_x_plan", "side",
       "Sides", "hook"),
    # the bottom (Top: the sheet text with B; Left: the page's right, with Sides)
    _c("sheet_text_overlap", SHEET_TEXT, "text_edge_fit", "bottom", "B + bottom margin", "frame"),
    _c("bottom_text_block_overlap", SHEET_TEXT, "text_edge_fit / tab_chart", "bottom", "B", "frame"),
    _c("sheet_text_bottom_mm", SHEET_TEXT, "text_edge_fit", "bottom", "B + helper markers", "frame"),
    _c("bottom_text_overflow", SHEET_TEXT, "text_edge_fit / tab_chart", "bottom", "Sides at both ends",
       "frame"),
    _c("bottom_text_bounds_mm", SHEET_TEXT, "text_edge_fit", "bottom", "Sides at both ends", "frame"),
    # the side edges (Top: left and right with Sides; Left: top with T, bottom with B)
    _c("chart_note_overlap", SIDE_TEXT, "text_edge_fit / tab_chart / raster", "side", "Sides", "frame"),
    _c("clip_content_overlap", SIDE_TEXT, "text_edge_fit / tab_chart", "side", "Sides + clip width",
       "frame"),
    _c("clip_text_squeeze", SIDE_TEXT, "text_edge_fit / tab_chart", "side", "Sides", "frame"),
    _c("clip_text_collision", SIDE_TEXT, "text_edge_fit / tab_chart", "side", "Sides", "frame"),
    _c("clip_line_overflow", SIDE_TEXT, "text_edge_fit / tab_chart", "side", "T and B (band length)",
       "frame"),
    _c("side_text_edge_mm", SIDE_TEXT, "text_edge_fit", "side", "Sides + helper markers", "frame"),
    _c("side_text_band_mm", SIDE_TEXT, "text_edge_fit", "side", "T and B", "frame"),
    _c("page_text_height_mm", SIDE_TEXT, "text_edge_fit", "side", "T and B", "frame"),
    _c("row labels: margin widened / held (apply_row_label_geometry)", SIDE_TEXT, "raster / tab_chart",
       "left", "Sides + left margin", "hook"),
    _c("row labels vs clip content (1 mm, answer 5)", SIDE_TEXT, "raster / text_edge_fit", "left",
       "Sides", "hook"),
    # every edge
    _c("edge_reserve_mm", EVERY_EDGE, "text_edge_fit", "all", "T, B, Sides + helper markers", "frame"),
    _c("helper_marker_ink_reach_mm / helper_marker_reserve_mm", EVERY_EDGE, "text_edge_fit", "all",
       "helper markers", "frame"),
    _c("text_distance_off_sheet", EVERY_EDGE, "geometry (off-sheet)", "all", "T, B, Sides", "frame"),
    _c("ruler_markers_off_sheet", EVERY_EDGE, "geometry (off-sheet)", "all", "helper markers", "frame"),
    _c("furniture_off_sheet (offset, labels)", EVERY_EDGE, "geometry (off-sheet)", "all", "chart offset, "
       "Label offset", "hook"),
    _c("margin inspector: Measured from Preview, thresholds", EVERY_EDGE, "margin_inspector", "all",
       "the measured margins", "page"),
    _c("printer edges: what falls into the unprinted edge", EVERY_EDGE, "printer_edges", "all",
       "the printed sheet", "page"),
    # answer 2: text on the right of a Left chart, limited by Sides, as on the page
    _c("chart_note_overlap on the right (Left)", RIGHT_TEXT, "text_edge_fit / tab_chart",
       "right", "Sides", "page"),
)

#: What a Left chart must give the checks marked "hook" (the engine's, A's files): the
#: furniture of a Left chart in the terms the formulas read, measured as it is drawn.
HOOKS = (
    "the strip letters of a Left chart as the standard label furniture of its Geom in the "
    "FORMULA frame (strip letters at the formula top): label_band_mm, label_ink_top_mm, "
    "label_ink_bottom_mm (the underline included), label_ink_reach_mm, the label anchor "
    "(`geometry.strip_label_leader_top_mm`) and whether the margin anchors it; the i1iO's "
    "own letter renderer (workflow/i1io/chart.py) measures them today and keeps them",
    "the patch numbers (the formula frame's right side, page top) and the clip content at "
    "the page top as the standard row-label and clip-band geometry (row label floor, band "
    "zone, content rect), so apply_row_label_geometry and the clip checks can read them",
    "the line with the chart's name as the standard bottom Sheet text (answer 6): its "
    "lines and size, so the sheet-text checks (asked on the page, at the bottom with B, "
    "its ends held by Sides) see it",
)


def checks(status: "str | None" = None) -> "tuple[Check, ...]":
    return tuple(c for c in INVENTORY if status is None or c.left_status == status)


def side_of_recipe(recipe_or_kw) -> str:
    """The strip label position of a recipe or build kwargs (Top when it says nothing)."""
    if isinstance(recipe_or_kw, Mapping):
        return sf.side_of(recipe_or_kw.get(sf.KEY))
    return sf.side_of(getattr(recipe_or_kw, sf.KEY, None))
