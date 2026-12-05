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
    left_status: str           # "frame": through this module (in the frame its ROLE names);
    #                            "furniture": asked by `left_findings` from the Left
    #                            chart's own furniture (A's `left_layout.furniture_of`);
    #                            "hook": needs the engine's
    #                            furniture of a Left chart (see HOOKS); "page": already in
    #                            the page's frame (measured off the shown page)


def _c(*a) -> Check:
    return Check(*a)


#: Every check Knut tested on a Top chart (#182 and the i1iO rounds), with its Left route.
INVENTORY: "tuple[Check, ...]" = (
    # the strip labels' edge (Top: the top; Left: the left, with Sides)
    _c("strip_label_overlap", STRIP_LABELS, "text_edge_fit / tab_chart", "top", "T + top margin", "furniture"),
    _c("strip_letters_above_text_edge", STRIP_LABELS, "text_edge_fit / tab_chart", "top", "T", "furniture"),
    _c("strip_label_marker_overlap", STRIP_LABELS, "text_edge_fit", "top", "helper markers", "furniture"),
    _c("strip_label_squeeze", STRIP_LABELS, "text_edge_fit", "top", "T + top margin", "frame"),
    _c("strip_label_top_mm", STRIP_LABELS, "text_edge_fit", "top", "T + helper markers", "frame"),
    _c("underline as part of the label (label_ink_bottom_mm)", STRIP_LABELS, "raster / tab_chart", "top",
       "T + top margin", "furniture"),
    _c("strip letters into their neighbours", STRIP_LABELS, "tab_chart", "top", "label size", "furniture"),
    _c("strip letters held sideways (Label offset X)", SIDE_TEXT, "raster.strip_label_x_plan", "side",
       "Sides", "furniture"),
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
       "left", "Sides + left margin", "furniture"),
    _c("row labels vs clip content (1 mm, answer 5)", SIDE_TEXT, "raster / text_edge_fit", "left",
       "Sides", "furniture"),
    # every edge
    _c("edge_reserve_mm", EVERY_EDGE, "text_edge_fit", "all", "T, B, Sides + helper markers", "frame"),
    _c("helper_marker_ink_reach_mm / helper_marker_reserve_mm", EVERY_EDGE, "text_edge_fit", "all",
       "helper markers", "frame"),
    _c("text_distance_off_sheet", EVERY_EDGE, "geometry (off-sheet)", "all", "T, B, Sides", "frame"),
    _c("ruler_markers_off_sheet", EVERY_EDGE, "geometry (off-sheet)", "all", "helper markers", "frame"),
    _c("furniture_off_sheet (offset, labels)", EVERY_EDGE, "geometry (off-sheet)", "all", "chart offset, "
       "Label offset", "furniture"),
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


# ---- a Left chart's checks, from its furniture --------------------------------------------

#: The messages a Left chart's checks name (their words are in `ui.tabs.tab_chart.
#: TabChart._left_chart_text_notes`, as `tr()` literals, so the catalogues find them).
LEFT_MESSAGES = ("letters_on_patches", "letters_past_sides", "letters_on_markers",
                 "numbers_past_t", "numbers_near_patches", "numbers_near_clip",
                 "clip_on_patches", "clip_on_patches_bottom", "name_past_b", "name_left_off", "clip_no_room", "clip_room_small", "name_on_patches",
                 "letters_held", "letters_near_neighbour", "letters_off_sheet",
                 "numbers_off_sheet")

#: Below this much room (mm across the band) for a clip border's logo and text,
#: the chart says that they print very small (Knut's pass of 4.3.91, S4)
CLIP_ROOM_SMALL_MM = 4.0

#: How far a Left chart's text may come past "Sides", "T" or "B" before it is
#: said: about one printed pixel at 200 dpi (0.127 mm) and the rounding of the
#: number shown. A text placed in whole pixels by a margin typed to the tenth
#: came 0.1 mm past and was said in red (Knut's pass of 4.3.91, S7)
EDGE_DISTANCE_TOL_MM = 0.15

#: what the 1 mm rule of Knut's answer 5 keeps between the patch numbers and their
#: neighbours (the patches, the clip border)
NUMBERS_CLEAR_MM = 1.0
#: …read with the rounding of one printed pixel at 300 dpi (0.085 mm, taken as 0.1):
#: the engine places the numbers and the clip content in whole pixels, so a gap laid
#: out at 1 mm prints between 0.92 and 1.08 mm (the 4.3.86 test, finding 5; the pixel
#: proofs of `test_i1io_clip_numbers_keep_their_air` accept the same pixel)
NUMBERS_CLEAR_ROUNDING_MM = 0.1


@dataclass(frozen=True)
class Finding:
    """One check that fired on a Left chart: which, at which page edge, held by which
    control, the message's key in `LEFT_MESSAGES` and its values, and the formula's own
    answer (the object the Top check returns)."""
    check: str
    page_edge: str
    control: str
    message: str
    values: dict
    answer: object


def left_findings(furniture: Mapping, *, t: float, b: float, sides: float,
                  markers: bool = False, marker_edge_mm: float = 0.0,
                  marker_len_mm: float = 0.0, markers_top_bottom: bool = True,
                  markers_sides: bool = True, report=None,
                  rules: int = 0,
                  tol_mm: "float | None" = None) -> "list[Finding]":
    """Every check of a Left chart that fires, asked of the SAME formulas a Top chart's
    are, through this module's frame. *furniture*: `workflow.i1io.left_layout.
    furniture_of` (A's hook); *t*, *b*, *sides*: the panel's text distances; *markers*...:
    the ruler helper markers as the page shows them (Top/bottom, Sides); *report*: the
    measured margins (the patch area as printed), when there is one.

    The strip letters (formula top = page left, Sides), the patch numbers and the clip
    border (page top, T: a side text of the formula frame), the line with the chart's name
    (the Sheet text at the page bottom, B, asked on the page)."""
    from workflow import text_edge_fit as tef
    out: "list[Finding]" = []
    W, H = (float(v) for v in furniture["page_mm"])
    fw, fh = formula_size(LEFT, W, H)
    f = furniture.get("formula") or {}
    f_tb, f_sd = formula_markers(LEFT, markers_top_bottom, markers_sides)
    dist = formula_distances(LEFT, t, b, sides)
    area = furniture.get("patch_area")
    measured = formula_report(LEFT, report)
    edge_tol = max(float(tol_mm or 0.0), EDGE_DISTANCE_TOL_MM)

    def add(check, edge, message, answer, **values):
        out.append(Finding(check, edge, control_of_formula_edge(
            LEFT, formula_edge(LEFT, edge)), message, values, answer))

    # --- the strip letters: the formulas' top (STRIP_LABELS) ------------------------------
    if "label_ink_reach_mm" in f:
        patch_top = f.get("label_band_mm")
        if measured is not None and measured.top_mm is not None:
            patch_top = measured.top_mm
        if patch_top is not None:
            ov = tef.strip_label_overlap(
                patch_top, dist["top"], float(f["label_ink_reach_mm"]), 0.0,
                markers, marker_edge_mm, marker_len_mm, f_tb, anchor_mm=0.0,
                margin_anchored=bool(f.get("anchored_by_margin", True)),
                ink_reach_mm=float(f["label_ink_reach_mm"]), tol_mm=tol_mm)
            if ov is not None:
                add("strip_label_overlap", "left", "letters_on_patches", ov,
                    over=ov.overlap_mm)
        cross = tef.strip_letters_above_text_edge(float(f["label_ink_top_mm"]),
                                                  dist["top"], tol_mm=edge_tol)
        if cross is not None:
            add("strip_letters_above_text_edge", "left", "letters_past_sides", cross,
                ink=cross.ink_top_mm, limit=cross.text_edge_mm)
        mk = tef.strip_label_marker_overlap(0.0, float(f["label_ink_top_mm"]), markers,
                                            marker_edge_mm, marker_len_mm, f_tb,
                                            margin_anchored=True, tol_mm=tol_mm)
        if mk is not None:
            add("strip_label_marker_overlap", "left", "letters_on_markers", mk,
                over=mk.overlap_mm)

    # --- the patch numbers and the clip border: the page top, T (SIDE_TEXT) -------------------
    nb = furniture.get("number_band")
    clip = furniture.get("clip_band")
    # A BAND ALONG THE BOTTOM (rule 2; Knut's pass of 4.3.91, B1) is checked at
    # the bottom, against "Bottom" and "B"; the patch numbers stay at the top,
    # beside no band, so only T holds them there
    clip_at_bottom = clip is not None and furniture.get("clip_edge") == "bottom"
    top_clip = None if clip_at_bottom else clip
    if nb is not None:
        # the numbers' ink against T, as a strip letter against its edge
        cross = tef.strip_letters_above_text_edge(float(nb[1]), float(t), tol_mm=edge_tol)
        if cross is not None:
            add("side_text_edge_mm", "top", "numbers_past_t", cross,
                ink=cross.ink_top_mm, limit=cross.text_edge_mm)
        # 1 mm from the patches and from the clip border (answer 5): the band reaching
        # past a start, the strip letters' own law
        if area is not None and rules >= 1:
            ov = tef.strip_label_overlap(float(area[1]), 0.0,
                                         float(nb[3]) + NUMBERS_CLEAR_MM, anchor_mm=0.0,
                                         ink_reach_mm=float(nb[3]) + NUMBERS_CLEAR_MM,
                                         tol_mm=tol_mm)
            if ov is not None:
                add("row labels: margin widened / held (apply_row_label_geometry)",
                    "top", "numbers_near_patches", ov,
                    gap=float(area[1]) - float(nb[3]), need=ov.overlap_mm)
        if top_clip is not None and rules >= 1:
            # against what the clip border PRINTS (its content's ink, answer 5: "the
            # clip-border text content"), not the band it may use: the numbers stand
            # in the band's free part, as beside a side clip border on every chart
            ink = furniture.get("clip_ink_reach_mm")
            ink = float(top_clip[3]) if ink is None else float(ink)
            ov = tef.strip_label_overlap(float(nb[1]), 0.0,
                                         ink + NUMBERS_CLEAR_MM, anchor_mm=0.0,
                                         ink_reach_mm=ink + NUMBERS_CLEAR_MM,
                                         tol_mm=max(float(tol_mm or 0.0),
                                                    NUMBERS_CLEAR_ROUNDING_MM))
            if ov is not None:
                need = float(ov.overlap_mm)
                fml = furniture.get("formula") or {}
                target = None
                if fml.get("numbers_hug") and area is not None and \
                        fml.get("typed_top_mm") is not None:
                    # rule 2: the numbers follow the patches, so "Top" has to
                    # reach where the patches stand now, and then this much more
                    need += max(0.0, float(area[1]) - float(fml["typed_top_mm"]))
                    # ...said as the number to type (review M3 of 2026-12-05:
                    # "larger by about 15 mm" from 10 meant 25)
                    # rounded UP to the box's 0.1 mm (re-review S-b): 24.94
                    # said as 24.9 would still warn once typed
                    import math as _m
                    target = _m.ceil(round((float(fml["typed_top_mm"]) + need)
                                           * 10.0, 6)) / 10.0
                add("row labels vs clip content (1 mm, answer 5)", "top",
                    "numbers_near_clip", ov, gap=float(nb[1]) - ink,
                    need=need, target=target)
    if top_clip is not None and area is not None:
        # the band against the margin on its own edge (formula right = page top)
        ov = tef.clip_content_overlap(formula_edge(LEFT, "top"), float(area[1]),
                                      float(top_clip[3]), float(t), tol_mm=tol_mm)
        if ov is not None:
            add("clip_content_overlap", "top", "clip_on_patches", ov,
                over=float(getattr(ov, "overlap_mm", 0.0) or 0.0))
    # NO ROOM, OR VERY LITTLE, FOR WHAT THE BAND PRINTS (Knut's pass of 4.3.91,
    # S4): the content keeps "T" (a bottom band: "B") from the paper's edge,
    # so a band not much wider than that has little or nothing left; said,
    # never left to vanish under "Margins: OK"
    if clip is not None and furniture.get("clip_prints"):
        edge_b = furniture.get("clip_edge") == "bottom"
        cw = (float(clip[3]) - float(clip[1]))
        cc = furniture.get("clip_content")
        if cc is not None:
            room = max(0.0, float(cc[3]) - float(cc[1]))
            keep = (H - float(cc[3])) if edge_b else float(cc[1])
        else:
            room, keep = 0.0, float(b if edge_b else t)
        if room < CLIP_ROOM_SMALL_MM - 1e-6:
            add("clip content room (raster._wordmark_geometry)",
                "bottom" if edge_b else "top",
                "clip_no_room" if room <= 0.05 else "clip_room_small", None,
                cw=cw, keep=keep, room=room, ctl="B" if edge_b else "T")
    if clip_at_bottom and area is not None:
        # …and a bottom band against the patches' end, measured up from the
        # bottom edge (formula left = page bottom)
        ov = tef.clip_content_overlap(formula_edge(LEFT, "bottom"),
                                      H - float(area[3]), H - float(clip[1]),
                                      float(b), tol_mm=tol_mm)
        if ov is not None:
            add("clip_content_overlap", "bottom", "clip_on_patches_bottom", ov,
                over=float(getattr(ov, "overlap_mm", 0.0) or 0.0))

    # --- the line with the chart's name: the Sheet text at the page bottom, B (PAGE) ----------
    st = (furniture.get("sheet_text") or {}).get("rect")
    if st is not None:
        below = H - float(st[3])
        cross = tef.strip_letters_above_text_edge(below, float(b), tol_mm=edge_tol)
        if cross is not None:
            add("sheet_text_bottom_mm", "bottom", "name_past_b", cross,
                ink=cross.ink_top_mm, limit=cross.text_edge_mm)
        if area is not None:
            ov = tef.strip_label_overlap(H - float(area[3]), 0.0, H - float(st[1]),
                                         anchor_mm=0.0, ink_reach_mm=H - float(st[1]),
                                         tol_mm=tol_mm)
            if ov is not None:
                add("bottom_text_block_overlap", "bottom", "name_on_patches", ov,
                    over=ov.overlap_mm)
    # …and a line the build leaves off because it would stand on the patches
    # (`chart.line_plan`), said where the other sheet-text notices are (Knut's
    # pass of 4.3.91, S3: only the log said it)
    if (furniture.get("sheet_text") or {}).get("left_off") == "on_patches":
        add("sheet text left off (chart.line_plan)", "bottom", "name_left_off", None)
    # --- the build's own three: Label offset held, a letter near its neighbour, ink off
    # the sheet (A's `furniture_of`: `chart.held_letters`, `chart.furniture_warnings`,
    # the same decisions the Top chart's raster makes) --------------------------------------
    shift = furniture.get("letter_shift")
    if shift:
        edge = "top" if shift.get("page_axis") == "y" else "left"
        if shift.get("held"):
            add("strip letters held sideways (Label offset X)", edge, "letters_held", shift,
                asked=float(shift["asked_mm"]), used=float(shift["used_mm"]))
        if shift.get("near_neighbour"):
            add("strip letters into their neighbours", edge, "letters_near_neighbour",
                shift, used=float(shift["used_mm"]), pitch=float(shift["pitch_mm"]),
                half=int(float(shift["pitch_mm"]) / 2.0 * 10.0) / 10.0)
    gone = furniture.get("off_sheet") or []
    if any(g["what"] in ("letter", "underline") for g in gone):
        add("furniture_off_sheet (offset, labels)", "left", "letters_off_sheet",
            [g for g in gone if g["what"] != "number"])
    if any(g["what"] == "number" for g in gone):
        add("furniture_off_sheet (offset, labels)", "top", "numbers_off_sheet",
            [g for g in gone if g["what"] == "number"])
    return out
