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
#: renderer `workflow.i1io.chart.strip_letters` reads it; anything else it does not know
#: is "left" too) in the landscape sheet's words: the letters stand on the sheet's left,
#: so "at the strip" is their RIGHT.
_LETTERS_LANDSCAPE = {"left": "right", "center": "center", "right": "left"}
_LETTERS_UPRIGHT = {v: k for k, v in _LETTERS_LANDSCAPE.items()}


def landscape_letter_align_of_upright(word: str) -> str:
    return _LETTERS_LANDSCAPE.get(str(word or ""), "right")


def upright_letter_align_of_landscape(word: str) -> str:
    return _LETTERS_UPRIGHT.get(str(word or ""), "left")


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
