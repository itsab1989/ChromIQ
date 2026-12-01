"""THE ONE PLACE FOR PAGE FRAMES: the landscape sheet, the upright page, the table.

The i1iO redesign (2026-12-01, DESIGN.md section 10, decision B3) lays an i1iO chart out
and checks it in its LANDSCAPE frame (the sheet as it lies on the table and as the
preview shows it), but DRAWS the page in the frame the 4.3.83 drawing code uses (the
UPRIGHT portrait page) and turns the finished picture ONCE, a quarter turn clockwise,
at whole pixels. Every conversion between the frames is here, and nowhere else:

* the landscape sheet is the upright page turned a quarter turn CLOCKWISE, the turn
  `workflow.i1io.support.DISPLAY_ROTATION` names and `ui.tiff_preview.TiffPreview._turn`
  makes on screen;
* the table's frame IS the landscape sheet (origin at its top left as it lies there, X
  along the arm to the right, Y down): `workflow.i1io.chart.to_table_mm` and
  `workflow.i1io.table.scan.sheet_table_mm` are `table_of_upright`;
* the picture is turned losslessly (a transpose), so a pixel maps to a pixel. A box of
  pixels is mirrored as a box of pixels (`landscape_px_box_of_upright`), never as mm
  turned and rounded again: on A4 at 300 dpi the page is 3507.874 px long, its picture
  3508, and mm rounded in the other frame would land one pixel off (CHALLENGE N1).

THE OLD-SAVE CONVERSION (decisions B2, B5). A recipe written by 4.3.83 or earlier for
the i1iO holds its controls in the UPRIGHT page's words. `old_recipe_to_landscape` turns
them, once, into the landscape sheet's words and marks the recipe with TWO separate
facts:

* `FIELD_FRAME_KEY` (`i1io_field_frame`): how the stored values are to be read. Absent or
  0 = the upright page's words (a 4.3.83 save); 1 = the landscape sheet's words.
* `RULES_KEY` (`i1io_rules`): which layout rules the chart is built by. Absent or 0 = the
  rules of 4.3.83 (its margin floors, the honeycomb's runs). The conversion never
  touches it and a save never raises it: only a deliberate change by a person may
  (the parked wip's B2 rule), so opening and re-saving an old project cannot change its
  next build.

`landscape_recipe_to_old` is the exact inverse, for what the 4.3.83 frame still draws:
every value the 4.3.83 build reads comes back as it was.

Pure functions; nothing here imports Qt, and nothing here reads a file but
`chart_frame`.
"""
from __future__ import annotations

from typing import Any, Iterable, Mapping

#: Degrees CLOCKWISE from the upright page to the landscape sheet (the i1iO chart as it
#: lies on the table). Equal to `workflow.i1io.support.DISPLAY_ROTATION` (a test holds it).
TURN_DEG = 90

#: The two frames a chart's picture can be in.
UPRIGHT = "upright"
LANDSCAPE = "landscape"

#: The `.ti2` keyword of an i1iO chart whose files are in the landscape frame (the
#: redesign). A chart without it is a 4.3.83 chart: an upright picture. It is written by
#: the build only, never added to an existing chart's `.ti2` (an interrupted table
#: session is tied to the `.ti2`'s sha256, `table/session_end.py`).
FRAME_KEYWORD = "CHROMIQ_I1IO_FRAME"


# ---- points, rects and movements (mm) ----------------------------------------------------

def landscape_of_upright(x: float, y: float, h: float) -> "tuple[float, float]":
    """A point of the upright page (mm from its top left, *h* its height) on the landscape
    sheet: ``(h - y, x)``."""
    return (h - y, x)


def upright_of_landscape(X: float, Y: float, W: float) -> "tuple[float, float]":
    """A point of the landscape sheet (mm from its top left, *W* its width = the upright
    page's height) on the upright page: ``(Y, W - X)``."""
    return (Y, W - X)


def table_of_landscape(X: float, Y: float) -> "tuple[float, float]":
    """A point of the landscape sheet on the table: the same numbers (the landscape sheet
    IS the table's frame)."""
    return (X, Y)


def table_of_upright(x: float, y: float, h: float) -> "tuple[float, float]":
    """A point of the upright page on the table, rounded as the side file writes it
    (`workflow.i1io.chart.to_table_mm`)."""
    X, Y = table_of_landscape(*landscape_of_upright(x, y, h))
    return (round(X, 4), round(Y, 4))


def landscape_rect_of_upright(rect: "Iterable[float]", h: float
                              ) -> "tuple[float, float, float, float]":
    """A box ``(x0, y0, x1, y1)`` of the upright page (x0 <= x1, y0 <= y1) on the
    landscape sheet, in the same form."""
    x0, y0, x1, y1 = (float(v) for v in rect)
    return (h - y1, x0, h - y0, x1)


def upright_rect_of_landscape(rect: "Iterable[float]", W: float
                              ) -> "tuple[float, float, float, float]":
    """The inverse of `landscape_rect_of_upright` (*W* the landscape sheet's width)."""
    X0, Y0, X1, Y1 = (float(v) for v in rect)
    return (Y0, W - X1, Y1, W - X0)


def _neg(v: float) -> float:
    # 0.0 - v, never -0.0 (a stored "-0.0" would read as a change)
    return 0.0 - float(v)


def landscape_move_of_upright(dx: float, dy: float) -> "tuple[float, float]":
    """A movement on the upright page (x right, y down) as a movement on the landscape
    sheet: ``(-dy, dx)``."""
    return (_neg(dy), float(dx))


def upright_move_of_landscape(dX: float, dY: float) -> "tuple[float, float]":
    """A movement on the landscape sheet as a movement on the upright page:
    ``(dY, -dX)``."""
    return (float(dY), _neg(dX))


# ---- edges, margins, alignments ----------------------------------------------------------

#: Which edge of the landscape sheet each edge of the upright page becomes.
LANDSCAPE_EDGE_OF_UPRIGHT = {"top": "right", "right": "bottom", "bottom": "left",
                             "left": "top"}
#: ...and back.
UPRIGHT_EDGE_OF_LANDSCAPE = {v: k for k, v in LANDSCAPE_EDGE_OF_UPRIGHT.items()}

_EDGES = ("top", "right", "bottom", "left")


def landscape_margins_of_upright(margins: "Iterable[float]"
                                 ) -> "tuple[float, float, float, float]":
    """Margins ``(top, right, bottom, left)`` of the upright page as the landscape sheet's
    ``(top, right, bottom, left)``."""
    by_edge = dict(zip(_EDGES, margins))
    return tuple(by_edge[UPRIGHT_EDGE_OF_LANDSCAPE[e]] for e in _EDGES)  # type: ignore


def upright_margins_of_landscape(margins: "Iterable[float]"
                                 ) -> "tuple[float, float, float, float]":
    """The inverse of `landscape_margins_of_upright`."""
    by_edge = dict(zip(_EDGES, margins))
    return tuple(by_edge[LANDSCAPE_EDGE_OF_UPRIGHT[e]] for e in _EDGES)  # type: ignore


#: Where a place across the upright page (its x: left, center, right) lands DOWN the
#: landscape sheet, and where a place down the upright page lands ACROSS the sheet.
_DOWN_OF_ACROSS = {"left": "top", "center": "center", "right": "bottom"}
_ACROSS_OF_DOWN = {"top": "right", "center": "center", "bottom": "left"}


def _split_align(key: str) -> "tuple[str, str] | None":
    if key == "center":
        return ("center", "center")
    parts = key.split("-")
    if (len(parts) == 2 and parts[0] in ("top", "center", "bottom")
            and parts[1] in ("left", "center", "right")):
        return (parts[0], parts[1])
    return None


def _join_align(down: str, across: str) -> str:
    return "center" if down == across == "center" else f"{down}-{across}"


def landscape_align_of_upright(key: str) -> str:
    """A patch-area alignment key of the upright page (``"top-left"`` ...
    ``"bottom-right"``, ``"center"``; the nine of `workflow.i1io.table_facts.ALIGNMENTS`)
    as the key of the same place on the landscape sheet. Anything else (``""`` = the
    instrument's default) is returned as it is."""
    parts = _split_align(str(key or ""))
    if parts is None:
        return key
    down, across = parts
    return _join_align(_DOWN_OF_ACROSS[across], _ACROSS_OF_DOWN[down])


def upright_align_of_landscape(key: str) -> str:
    """The inverse of `landscape_align_of_upright`."""
    parts = _split_align(str(key or ""))
    if parts is None:
        return key
    down, across = parts
    inv_down = {v: k for k, v in _DOWN_OF_ACROSS.items()}
    inv_across = {v: k for k, v in _ACROSS_OF_DOWN.items()}
    return _join_align(inv_across[across], inv_down[down])


#: The strip letters' alignment of a 4.3.83 i1iO chart ("left" = at the strip, as its
#: renderer `workflow.i1io.chart.strip_letters` reads it) in the landscape sheet's words:
#: the letters stand on the sheet's left, so "at the strip" is their RIGHT. A word it does
#: not know is handed on unchanged both ways (both renderers read it as "next to the
#: strips"), so the conversion loses nothing.
_LETTERS_SWAP = {"left": "right", "center": "center", "right": "left"}


def landscape_letter_align_of_upright(word):
    return _LETTERS_SWAP.get(word, word) if isinstance(word, str) else word


def upright_letter_align_of_landscape(word):
    return _LETTERS_SWAP.get(word, word) if isinstance(word, str) else word


# ---- pixels and the picture --------------------------------------------------------------

def landscape_px_of_upright_px(col: int, row: int, hp: int) -> "tuple[int, int]":
    """Pixel (*col*, *row*) of the upright picture (*hp* rows high) in the landscape
    picture (the upright one turned a quarter turn clockwise, losslessly)."""
    return (hp - 1 - row, col)


def upright_px_of_landscape_px(col: int, row: int, wl: int) -> "tuple[int, int]":
    """The inverse (*wl* the landscape picture's width = the upright picture's height)."""
    return (row, wl - 1 - col)


def landscape_px_box_of_upright(box: "Iterable[int]", hp: int
                                ) -> "tuple[int, int, int, int]":
    """A half-open box of pixels ``(c0, r0, c1, r1)`` of the upright picture as the box of
    the same pixels in the landscape picture."""
    c0, r0, c1, r1 = (int(v) for v in box)
    return (hp - r1, c0, hp - r0, c1)


def upright_px_box_of_landscape(box: "Iterable[int]", wl: int
                                ) -> "tuple[int, int, int, int]":
    """The inverse of `landscape_px_box_of_upright`."""
    C0, R0, C1, R1 = (int(v) for v in box)
    return (R0, wl - C1, R1, wl - C0)


def landscape_px_rect_of_upright(rect: "Iterable[float]", hp: int
                                 ) -> "tuple[float, float, float, float]":
    """A box in continuous pixel coordinates ``(x0, y0, x1, y1)`` of the upright picture
    (pixel *c* spans ``[c, c + 1)``) in the landscape picture. Whole-pixel boxes map as
    `landscape_px_box_of_upright` does."""
    x0, y0, x1, y1 = (float(v) for v in rect)
    return (hp - y1, x0, hp - y0, x1)


def turn_picture(img):
    """A PIL image of the upright page as the landscape picture: a quarter turn clockwise,
    lossless (a transpose), for every mode (8 and 16 bit, RGB, CMYK, L)."""
    from PIL import Image
    return img.transpose(Image.Transpose.ROTATE_270)


def unturn_picture(img):
    """The inverse of `turn_picture`: the landscape picture as the upright page (what every
    print route is handed, decision B1)."""
    from PIL import Image
    return img.transpose(Image.Transpose.ROTATE_90)


def turn_array(a):
    """`turn_picture` for a numpy array ``(rows, cols[, channels])``."""
    import numpy as np
    return np.ascontiguousarray(np.rot90(a, k=-1, axes=(0, 1)))


def unturn_array(a):
    import numpy as np
    return np.ascontiguousarray(np.rot90(a, k=1, axes=(0, 1)))


# ---- which frame a chart on disk is in ---------------------------------------------------

def frame_of_ti2_text(text: str) -> str:
    """LANDSCAPE when the `.ti2` text carries ``CHROMIQ_I1IO_FRAME "landscape"``, else
    UPRIGHT (every chart of 4.3.83 and earlier)."""
    for line in str(text or "").splitlines():
        parts = line.strip().split(None, 1)
        if len(parts) == 2 and parts[0] == FRAME_KEYWORD:
            return LANDSCAPE if parts[1].strip().strip('"') == LANDSCAPE else UPRIGHT
    return UPRIGHT


def chart_frame(ti2) -> str:
    """The frame of the chart whose `.ti2` is *ti2* (a path); UPRIGHT when it cannot be
    read. Never raises, never writes."""
    try:
        from pathlib import Path
        raw = Path(ti2).read_bytes()
    except (OSError, TypeError, ValueError):
        return UPRIGHT
    head = raw.split(b"BEGIN_DATA_FORMAT", 1)[0]
    return frame_of_ti2_text(head.decode("utf-8", "replace"))


# ---- the old-save conversion (decisions B2, B5) ------------------------------------------

#: How the stored values of an i1iO recipe are to be read (see the module text).
FIELD_FRAME_KEY = "i1io_field_frame"
FIELD_FRAME_UPRIGHT = 0
FIELD_FRAME_LANDSCAPE = 1
#: Which layout rules an i1iO recipe is built by (see the module text).
RULES_KEY = "i1io_rules"
RULES_4383 = 0

#: The i1iO's own text distance for the patch numbers of 4.3.83 (its "Clip" box then)
#: when the recipe holds none
#: (`workflow.i1io.table_facts.NUMBERS_EDGE_MM`): the landscape "T".
NUMBERS_EDGE_DEFAULT_MM = 10.0
#: (Knut, 2026-12-01: the text distance once shown as "Clip" is shown as "Sides", the
#: left and right page edges; its stored key `text_edge_clip_mm` is unchanged.)
#: The landscape "B" (the distance from the bottom edge to the line with the chart's
#: name, Knut's answer 6) of a converted recipe, and so of the i1iO's default recipe
#: as the panel shows it. The 4.3.83 build reads no such value (rule 0 sets the line
#: where 4.3.83 did and ignores it); a chart laid out by Knut's rules (rule 1) puts its
#: line at B, and this B puts it exactly where 4.3.83's was on a square chart
#: (`workflow.i1io.chart.DEFAULT_SHEET_TEXT_B_MM`, the same value; Requirement 2).
CONVERTED_B_MM = 7.3
#: The two values the 4.3.83 i1iO build overwrites whatever the recipe says
#: (`fixed_build_kwargs`: text_edge_top, text_edge_clip); written back by the inverse as
#: the shared boxes' default.
_IGNORED_BY_4383_MM = 4.0

#: Every recipe field the conversion reads or writes (LayoutRecipe names). Frame-free
#: fields (patch sizes along / across a strip, gaps, the clip band's own image offsets,
#: which are band-local, the name line's "start", which is already in the table's words)
#: are not here and pass unchanged.
CONVERTED_FIELDS = (
    "margin_top", "margin_right", "margin_bottom", "margin_left",
    "offset_x_mm", "offset_y_mm", "i1io_align", "i1io_numbers_edge_mm",
    "text_edge_mm", "text_edge_top_mm", "text_edge_clip_mm",
    "strip_label_offset_mm", "strip_label_offset_x_mm", "indicator_align",
    "helper_markers_top_bottom", "helper_markers_sides", "clip_side",
)

#: The Preferences label style's fields whose meaning has a direction
#: (`core.settings.INDICATOR_STYLE_KEYS`).
LABEL_STYLE_ROLE_FIELDS = ("indicator_align", "strip_label_offset_mm",
                           "strip_label_offset_x_mm")


def _f(v: Any, default: float) -> float:
    try:
        return float(default if v is None else v)
    except (TypeError, ValueError):
        return default


def is_i1io(d: Mapping) -> bool:
    return str(d.get("instrument") or "") == "IO2"


def field_frame_of(d: Mapping) -> int:
    try:
        return int(d.get(FIELD_FRAME_KEY) or 0)
    except (TypeError, ValueError):
        return 0


def needs_landscape_conversion(d: Mapping) -> bool:
    """True for an i1iO recipe (a dict of LayoutRecipe fields) still in the upright page's
    words."""
    return is_i1io(d) and field_frame_of(d) != FIELD_FRAME_LANDSCAPE


def landscape_label_style(style: Mapping) -> dict:
    """The Preferences label style *style* (``{recipe field: value}``, as
    `core.settings.AppSettings.indicator_style` gives it) as it acts on an i1iO chart in
    the landscape sheet's words. 4.3.83 laid the shared values over an i1iO recipe and its
    renderer read them in the upright page's words (decision B2), so the overlay is turned
    as a stored recipe is. Fields without a direction pass unchanged."""
    out = dict(style)
    if "indicator_align" in out:
        out["indicator_align"] = landscape_letter_align_of_upright(out["indicator_align"])
    if "strip_label_offset_mm" in out or "strip_label_offset_x_mm" in out:
        oy = _f(style.get("strip_label_offset_mm"), 0.0)
        ox = _f(style.get("strip_label_offset_x_mm"), 0.0)
        new_x, new_y = landscape_move_of_upright(ox, oy)
        out["strip_label_offset_x_mm"] = new_x
        out["strip_label_offset_mm"] = new_y
    return out


def old_recipe_to_landscape(d: Mapping) -> dict:
    """THE ONE CONVERSION of an i1iO recipe saved in the upright page's words (4.3.83 and
    earlier: a project's recipe, a preset, the per-target state, the Preferences
    defaults) into the landscape sheet's words. *d* is a dict of LayoutRecipe fields.

    Anything that is not an i1iO recipe, or is one already in the landscape words, is
    returned unchanged (a copy). The rules marker is never touched.

    | upright (4.3.83) | landscape |
    |---|---|
    | margins top / right / bottom / left | right / bottom / left / top |
    | chart offset X, Y | X = -Y, Y = X |
    | patch area alignment (`i1io_align`) | the key of the same place |
    | patch numbers' edge (`i1io_numbers_edge_mm`, None = 10) | T (`text_edge_top_mm`) |
    | B (`text_edge_mm`: the strip letters' edge, `chart.label_wishes`) | Sides (`text_edge_clip_mm`) |
    | label offset Y, X (`chart.py:537-538`) | X = -Y, Y = X |
    | letter alignment "left" (at the strip) / "center" / "right" | right / center / left |
    | helper markers top/bottom, sides | sides, top/bottom |
    | clip border on | clip side "top" |
    """
    out = dict(d)
    if not needs_landscape_conversion(d):
        return out
    t, r, b, l_ = (_f(d.get(f"margin_{e}"), 0.0) for e in _EDGES)
    nt, nr, nb, nl = landscape_margins_of_upright((t, r, b, l_))
    for e, v in zip(_EDGES, (nt, nr, nb, nl)):
        if f"margin_{e}" in d:
            out[f"margin_{e}"] = v
    if "offset_x_mm" in d or "offset_y_mm" in d:
        out["offset_x_mm"], out["offset_y_mm"] = landscape_move_of_upright(
            _f(d.get("offset_x_mm"), 0.0), _f(d.get("offset_y_mm"), 0.0))
    if "i1io_align" in d:
        out["i1io_align"] = landscape_align_of_upright(str(d.get("i1io_align") or ""))
    numbers = d.get("i1io_numbers_edge_mm")
    out["text_edge_top_mm"] = (NUMBERS_EDGE_DEFAULT_MM if numbers is None
                               else _f(numbers, NUMBERS_EDGE_DEFAULT_MM))
    out["i1io_numbers_edge_mm"] = None
    out["text_edge_clip_mm"] = _f(d.get("text_edge_mm"), 4.0)
    out["text_edge_mm"] = CONVERTED_B_MM
    out.update(landscape_label_style({
        "indicator_align": d.get("indicator_align", "left"),
        "strip_label_offset_mm": d.get("strip_label_offset_mm"),
        "strip_label_offset_x_mm": d.get("strip_label_offset_x_mm")}))
    out["helper_markers_top_bottom"] = bool(d.get("helper_markers_sides", True))
    out["helper_markers_sides"] = bool(d.get("helper_markers_top_bottom", True))
    if d.get("i1io_clip_border"):
        out["clip_side"] = "top"
    out[FIELD_FRAME_KEY] = FIELD_FRAME_LANDSCAPE
    return out


def landscape_recipe_to_old(d: Mapping) -> dict:
    """The exact inverse of `old_recipe_to_landscape`, for the frame the 4.3.83 drawing
    code works in (decision B3): every value the 4.3.83 i1iO build reads is given back as
    it was saved. A recipe in the upright words, or not an i1iO's, is returned unchanged
    (a copy). The rules marker is handed on as it is."""
    out = dict(d)
    if not (is_i1io(d) and field_frame_of(d) == FIELD_FRAME_LANDSCAPE):
        return out
    nt, nr, nb, nl = (_f(d.get(f"margin_{e}"), 0.0) for e in _EDGES)
    t, r, b, l_ = upright_margins_of_landscape((nt, nr, nb, nl))
    for e, v in zip(_EDGES, (t, r, b, l_)):
        if f"margin_{e}" in d:
            out[f"margin_{e}"] = v
    if "offset_x_mm" in d or "offset_y_mm" in d:
        out["offset_x_mm"], out["offset_y_mm"] = upright_move_of_landscape(
            _f(d.get("offset_x_mm"), 0.0), _f(d.get("offset_y_mm"), 0.0))
    if "i1io_align" in d:
        out["i1io_align"] = upright_align_of_landscape(str(d.get("i1io_align") or ""))
    top = _f(d.get("text_edge_top_mm"), NUMBERS_EDGE_DEFAULT_MM)
    out["i1io_numbers_edge_mm"] = None if top == NUMBERS_EDGE_DEFAULT_MM else top
    out["text_edge_mm"] = _f(d.get("text_edge_clip_mm"), 4.0)
    out["text_edge_top_mm"] = _IGNORED_BY_4383_MM
    out["text_edge_clip_mm"] = _IGNORED_BY_4383_MM
    out["indicator_align"] = upright_letter_align_of_landscape(
        d.get("indicator_align", "right"))
    if out["indicator_align"] is None:
        out.pop("indicator_align")
    ox, oy = upright_move_of_landscape(_f(d.get("strip_label_offset_x_mm"), 0.0),
                                       _f(d.get("strip_label_offset_mm"), 0.0))
    out["strip_label_offset_x_mm"] = ox
    out["strip_label_offset_mm"] = oy
    out["helper_markers_top_bottom"] = bool(d.get("helper_markers_sides", True))
    out["helper_markers_sides"] = bool(d.get("helper_markers_top_bottom", True))
    if str(d.get("clip_side") or "") == "top":
        out["clip_side"] = "left"
    if "strip_label_side" in d:
        # the 4.3.83 frame draws its strip letters along the upright page's top
        out["strip_label_side"] = "top"
    out.pop(FIELD_FRAME_KEY, None)
    return out


def recipe_to_landscape(recipe):
    """`old_recipe_to_landscape` for a `LayoutRecipe` (a new one; *recipe* unchanged)."""
    return _convert_recipe(recipe, old_recipe_to_landscape)


def recipe_to_upright(recipe):
    """`landscape_recipe_to_old` for a `LayoutRecipe` (a new one; *recipe* unchanged)."""
    return _convert_recipe(recipe, landscape_recipe_to_old)


def _convert_recipe(recipe, how):
    from dataclasses import replace
    names = ("instrument", "i1io_clip_border", FIELD_FRAME_KEY,
             "strip_label_side") + CONVERTED_FIELDS
    d = {n: getattr(recipe, n) for n in names if hasattr(recipe, n)}
    new = how(d)
    if hasattr(recipe, FIELD_FRAME_KEY):
        new.setdefault(FIELD_FRAME_KEY, FIELD_FRAME_UPRIGHT)
    return replace(recipe, **{k: v for k, v in new.items()
                              if k != "instrument" and hasattr(recipe, k)})
