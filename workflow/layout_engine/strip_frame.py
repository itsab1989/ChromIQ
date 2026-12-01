"""THE STRIP FRAME AND THE PAGE: the one seam of "Strip label position" (Top / Left).

The engine works a chart out in its STRIP FRAME: strips run down, the strip labels stand
above them, the row labels beside them. Everything it lays out, draws and records is in that
frame (`geometry.compute`, `geometry.placement`, `raster`, the side files), unchanged.

The PAGE is the chart as a person sees it: the preview, the margin boxes, the chart offset,
the helper markers' edges, the clip border's side, the pointer and every warning.

* **Top** (every instrument, every saved preset, the default): the strip frame IS the page.
  Every function here gives back what it was given (the same object where it can), so a
  Top chart is the chart it was, byte for byte.
* **Left** (the i1iO table; not reachable yet): the page is the strip frame turned a
  quarter turn clockwise, as 4.3.83 showed an i1iO chart (`TiffPreview._turn(..., 90)`,
  `page_frame.landscape_of_upright`): the strips run across the page, and the strip
  frame's BOTTOM end is the page's LEFT edge, where a Left chart's strip labels stand
  (4.3.83's i1iO chart already puts patch 1 and its letters at that end). A point
  (x, y) of a strip frame w x h lies at (h - y, x) on the page, which is h x w. The
  engine still draws in the strip frame and the finished picture is turned once, at
  whole pixels (decision B3 of the design: the default chart stays pixel-exact).

Names: an EDGE is "top", "right", "bottom" or "left"; MARGINS are (top, right, bottom,
left); a RECT is (x0, y0, x1, y1) with x0 <= x1 and y0 <= y1; a MOVE is (dx, dy) with x to
the right and y down. Pure functions, no Qt.
"""
from __future__ import annotations

from typing import Iterable

# THE ONE PLACE FOR THE QUARTER TURN: with Left the strip frame IS the upright page the
# 4.3.83 i1iO build draws (decision B3), and the page is the landscape sheet, so every
# Left formula below is `page_frame`'s; this module only says which applies (review of
# the i1iO redesign, 2026-12-02: the turn was written out twice, here and there).
from . import page_frame as _pf

TOP = "top"
LEFT = "left"
#: the values of `Geom.strip_label_side` / `LayoutRecipe.strip_label_side`
SIDES = (TOP, LEFT)
DEFAULT = TOP

_EDGES = ("top", "right", "bottom", "left")
#: Left: the page edge a strip-frame edge lands on (a quarter turn clockwise)
_PAGE_EDGE_OF_STRIP_EDGE = _pf.LANDSCAPE_EDGE_OF_UPRIGHT
_STRIP_EDGE_OF_PAGE_EDGE = _pf.UPRIGHT_EDGE_OF_LANDSCAPE


def side_of(value) -> str:
    """A stored or passed side, as one of `SIDES`; anything else (None, "", an unknown
    word) is the default, Top, so nothing stored before the option changes."""
    v = str(value or "").strip().lower()
    return v if v in SIDES else DEFAULT


def is_top(side) -> bool:
    return side_of(side) == TOP


def _check(side) -> str:
    if side not in SIDES:
        raise ValueError(f"unknown strip label position {side!r}")
    return side


# ---- sizes ------------------------------------------------------------------------------

def page_size(side: str, w: float, h: float) -> "tuple[float, float]":
    """The page's (width, height) of a strip frame *w* x *h*."""
    if _check(side) == TOP:
        return w, h
    return h, w


def strip_size(side: str, pw: float, ph: float) -> "tuple[float, float]":
    """The strip frame's (width, height) of a page *pw* x *ph*."""
    return page_size(side, pw, ph)


# ---- points, rects and moves ------------------------------------------------------------

def page_point(side: str, x: float, y: float, w: float, h: float
               ) -> "tuple[float, float]":
    """Point (*x*, *y*) of a strip frame *w* x *h*, on the page."""
    if _check(side) == TOP:
        return x, y
    return _pf.landscape_of_upright(x, y, h)


def strip_point(side: str, X: float, Y: float, w: float, h: float
                ) -> "tuple[float, float]":
    """Page point (*X*, *Y*), in the strip frame *w* x *h* (the inverse of `page_point`)."""
    if _check(side) == TOP:
        return X, Y
    return _pf.upright_of_landscape(X, Y, h)


def page_rect(side: str, rect, w: float, h: float):
    """Rect (x0, y0, x1, y1) of a strip frame *w* x *h*, on the page (normalised)."""
    if _check(side) == TOP:
        return rect
    x0, y0, x1, y1 = rect
    a = page_point(side, x0, y0, w, h)
    b = page_point(side, x1, y1, w, h)
    return (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))


def strip_rect(side: str, rect, w: float, h: float):
    """Page rect (X0, Y0, X1, Y1), in the strip frame *w* x *h* (normalised)."""
    if _check(side) == TOP:
        return rect
    X0, Y0, X1, Y1 = rect
    a = strip_point(side, X0, Y0, w, h)
    b = strip_point(side, X1, Y1, w, h)
    return (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))


def page_rects(side: str, rects, w: float, h: float):
    """Every rect of *rects* on the page; Top gives *rects* back as it is."""
    if _check(side) == TOP:
        return rects
    return [page_rect(side, r, w, h) for r in rects]


def page_line(side: str, line, w: float, h: float):
    """A line (x0, y0, x1, y1) of the strip frame, on the page (end points kept in order)."""
    if _check(side) == TOP:
        return line
    x0, y0, x1, y1 = line
    return page_point(side, x0, y0, w, h) + page_point(side, x1, y1, w, h)


def page_lines(side: str, lines, w: float, h: float):
    if _check(side) == TOP:
        return lines
    return [page_line(side, ln, w, h) for ln in lines]


def page_move(side: str, dx: float, dy: float) -> "tuple[float, float]":
    """A move in the strip frame, as a move on the page."""
    if _check(side) == TOP:
        return dx, dy
    return _pf.landscape_move_of_upright(dx, dy)


def strip_move(side: str, dX: float, dY: float) -> "tuple[float, float]":
    """A move on the page, as a move in the strip frame."""
    if _check(side) == TOP:
        return dX, dY
    return _pf.upright_move_of_landscape(dX, dY)


# ---- edges and margins ------------------------------------------------------------------

def page_edge(side: str, edge: str) -> str:
    """The page edge a strip-frame *edge* lies on."""
    if edge not in _EDGES:
        raise ValueError(f"unknown edge {edge!r}")
    if _check(side) == TOP:
        return edge
    return _PAGE_EDGE_OF_STRIP_EDGE[edge]


def strip_edge(side: str, edge: str) -> str:
    """The strip-frame edge a page *edge* lies on."""
    if edge not in _EDGES:
        raise ValueError(f"unknown edge {edge!r}")
    if _check(side) == TOP:
        return edge
    return _STRIP_EDGE_OF_PAGE_EDGE[edge]


def page_margins(side: str, margins: "Iterable[float]"):
    """Strip-frame margins (top, right, bottom, left) as page margins (same order)."""
    if _check(side) == TOP:
        return margins
    return _pf.landscape_margins_of_upright(margins)


def strip_margins(side: str, margins: "Iterable[float]"):
    """Page margins (top, right, bottom, left) as strip-frame margins (same order)."""
    if _check(side) == TOP:
        return margins
    return _pf.upright_margins_of_landscape(margins)


# ---- build kwargs -----------------------------------------------------------------------

#: The build-kwargs key (and recipe field) that names the position.
KEY = "strip_label_side"


def strip_kwargs(kw: dict) -> dict:
    """Build kwargs whose PAGE values (margins, chart offset, the helper markers' edges,
    the clip border's side) are put into the strip frame the engine lays out in.

    Top (no key, or "top"): *kw* itself, untouched, so every chart of today is laid out
    from the very same dict. Left: a new dict WITHOUT the key, whose values are all in
    the strip frame: anything that lays out from it again (the area-first patch size asks
    `geom_from_build_kwargs` itself) cannot turn it a second time. The caller keeps the
    side (`geom_from_build_kwargs` puts it on the Geom).
    """
    side = side_of(kw.get(KEY))
    if side == TOP:
        return kw
    out = dict(kw)
    out.pop(KEY, None)
    if out.get("margins") is not None:
        out["margins"] = tuple(strip_margins(side, out["margins"]))
    if "offset_x" in out or "offset_y" in out:
        ox, oy = strip_move(side, float(out.get("offset_x") or 0.0),
                            float(out.get("offset_y") or 0.0))
        out["offset_x"], out["offset_y"] = ox, oy
    if "helper_markers_top_bottom" in out or "helper_markers_sides" in out:
        # the page's top and bottom are the strip frame's left and right
        tb = out.get("helper_markers_top_bottom", True)
        sd = out.get("helper_markers_sides", True)
        out["helper_markers_top_bottom"], out["helper_markers_sides"] = sd, tb
    if out.get("clip_side"):
        edge = strip_edge(side, str(out["clip_side"]))
        if edge not in ("left", "right"):
            raise ValueError(
                f"a clip border on the page's {out['clip_side']} edge cannot be laid out "
                f"with the strip labels on the {side}")
        out["clip_side"] = edge
    return out


# ---- pixel rects of the producers (`geometry.patch_rects_px` and its kin) ------------------

def page_px_rect(side: str, r: dict, strip_h_px: int) -> dict:
    """A producer's pixel rect ``{"x", "y", "w", "h", ...}`` of a strip-frame image
    *strip_h_px* pixels high, on the page image (the other keys kept). Top: *r* itself."""
    if _check(side) == TOP:
        return r
    out = dict(r)
    x, y, w, h = int(r["x"]), int(r["y"]), int(r["w"]), int(r["h"])
    c0, r0, c1, r1 = _pf.landscape_px_box_of_upright((x, y, x + w, y + h),
                                                     int(strip_h_px))
    out["x"], out["y"], out["w"], out["h"] = c0, r0, c1 - c0, r1 - r0
    return out


def page_px_rects(side: str, rects, strip_h_px: int):
    """`page_px_rect` of every rect; Top gives *rects* back as it is."""
    if _check(side) == TOP:
        return rects
    return [page_px_rect(side, r, strip_h_px) for r in rects]
