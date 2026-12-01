"""A HONEYCOMB'S STRIP LETTERS AND ITS ROW FRAME (Basti, 2026-11-30, the i1iO Beta).

1. *"Could the strip labels for hexagons go down in a straight line instead of zig zags?"*
   The letters of a turned honeycomb followed the half-patch stagger of their strips. They now
   stand on one line (the page's farthest run-out), in both turns, and nothing else moves: the
   letters' band, the margins, the patches, the brackets and every square chart stay as they were,
   the letters clear of every patch, run, bracket and the paper edge.
2. *"the current strip is highlighted by a rectangle. Could this also follow the outline of the
   honeycombs?"*: the Measure tab's frame round the row the table reads follows the outer outline of
   that row's own hexagons, in both turns (turned: the apexes; not turned: the zigzag), built from
   the recorded patch boxes; a square chart keeps its rectangle.
"""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from workflow.i1io import chart as C

pytestmark = pytest.mark.timeout(600, method="thread")

TURNS = {"straight": True, "zigzag": False}


@pytest.fixture(autouse=True)
def _beta_on():
    from workflow.i1io import support
    before = support._latched
    support.set_enabled_for_this_process(True)
    yield
    support._latched = before


def _sheet(paper="A4", size=5.5, turned=True, hexed=True, extra=0, **kw):
    from workflow.layout_engine import geometry, instruments, papers
    k = {"instrument": "IO2", "paper": paper, "patch_w": size, "patch_h": size,
         C.LIMITS_KEY: 2, **kw}
    if hexed:
        k.update({C.HEX_KEY: True, C.HEX_TURNED_KEY: turned, C.AIM_MARKS_KEY: False})
    k["margins"] = C.least_margins_mm(k)
    f = C.fixed_build_kwargs(k)
    g = instruments.geom_from_build_kwargs(f)
    w, h = papers.piece_mm_of(f)
    per = geometry.patches_per_sheet(g, w, h)
    return g, geometry.compute(g, w, h, per + extra), w, h, C.label_wishes(f), f


def _ov(a, b) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


# ---- 1. the strip letters --------------------------------------------------------------------

@pytest.mark.parametrize("paper", ["A4", "Letter"])
@pytest.mark.parametrize("size", [5.5, 8.0])
@pytest.mark.parametrize("name", list(TURNS))
def test_a_honeycombs_letters_stand_in_one_straight_line(paper, size, name):
    """Every letter of a page ends LABEL_CLEAR_MM past the SAME run-out (alignment "left", the
    default), on a full page and on a part-filled second one, in both turns; and nothing it could
    meet is met."""
    g, lay, w, h, lab, _f = _sheet(paper, size, TURNS[name], extra=40)
    assert lay.pages == 2
    for page in range(lay.pages):
        boxes = C.letter_boxes(g, lay, w, h, page, 300, lab)
        assert len(boxes) >= 1
        assert len({round(b[1], 6) for b in boxes}) == 1, (page, sorted({b[1] for b in boxes}))
        strips = C.scan_strips(C.page_patches(g, lay, w, h, page))
        far = max(st[2] for st in strips)
        assert boxes[0][1] == pytest.approx(far + C.F.LABEL_CLEAR_MM.value)
        cells = [c[3:] for c in C.page_patches(g, lay, w, h, page)]
        runs = [(col[0][3], y0, col[0][5], y1) for _x, y0, y1, col in strips]
        brackets = C.bracket_rects_mm(g, lay, w, h, page)
        for b in boxes:
            assert not any(_ov(b, c) for c in cells + runs + brackets)
            assert b[0] >= 0 and b[2] <= w and b[1] >= 0 and b[3] <= h - lab.edge + 1e-6
    assert C.furniture_warnings(g, lay, w, h, 300, lab, brackets=True) == []


@pytest.mark.parametrize("align", ["center", "right"])
@pytest.mark.parametrize("name", list(TURNS))
def test_the_other_alignments_stay_in_the_band_and_clear(align, name):
    g, lay, w, h, lab, _f = _sheet("A4", 5.5, TURNS[name], indicator_align=align)
    boxes = C.letter_boxes(g, lay, w, h, 0, 300, lab)
    cells = [c[3:] for c in C.page_patches(g, lay, w, h, 0)]
    brackets = C.bracket_rects_mm(g, lay, w, h, 0)
    assert boxes and not any(_ov(b, c) for b in boxes for c in cells + brackets)
    assert all(b[3] <= h - lab.edge + 1e-6 for b in boxes)


def test_a_cycle_underline_follows_the_letters_onto_their_line():
    g, lay, w, h, lab, _f = _sheet("A4", 8.0, True, underline_mode="cycle")
    rects = C.underline_rects(g, lay, w, h, 0, lab)
    assert rects and len({round(r[1], 6) for r, _rgb in rects}) == 1
    boxes = C.letter_boxes(g, lay, w, h, 0, 300, lab)
    # the underline lies between the run-out and its letters, as on a square chart
    assert all(r[3] <= boxes[0][1] + 1e-6 for r, _rgb in rects)


def test_the_straight_line_costs_no_patch():
    """The letters' band and the margins are measured as before (A4, 5.5 mm, turned, labels on,
    the margins at Manual's floor: 47 a strip, 39 strips, as measured on 4.3.74)."""
    g, lay, w, h, lab, f = _sheet("A4", 5.5, True)
    assert f["margins"][2] == pytest.approx(C.letter_band_for(lab) + C.F.RUN_MM.value)
    assert lay.patches_per_page == 47 * 39


def test_a_square_chart_keeps_each_strips_own_run_out():
    """`letter_line` gives a square chart's strips back unchanged (the same object)."""
    g, lay, w, h, lab, _f = _sheet("A4", 5.5, hexed=False)
    strips = C.scan_strips(C.page_patches(g, lay, w, h, 0))
    assert C.letter_line(g, strips) is strips


# ---- 2. the row frame on the Measure tab -----------------------------------------------------

@pytest.fixture(scope="module")
def app():
    from PyQt6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _row_boxes(turned: bool, dpi: int = 100):
    """The recorded patch boxes (image px) of the second strip of page 1: one table row."""
    from PyQt6.QtCore import QRect
    from workflow.layout_engine import geometry
    g, lay, w, h, _lab, _f = _sheet("A4", 8.0, turned)
    rects = [r for r in geometry.patch_rects_px(g, w, h, lay, dpi) if r["page"] == 0]
    steps = lay.steps_in_pass
    return [QRect(r["x"], r["y"], r["w"], r["h"]) for r in rects
            if r["slot"] // steps == 1]


def _hexagons(boxes, flat):
    from workflow.layout_engine import hexagon
    return [hexagon.vertices(b.left(), b.y(), b.right() + 1 - b.left(), b.height(),
                             flat_top=flat) for b in boxes]


def _area(pts) -> float:
    n = len(pts)
    return abs(sum(pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1]
                   for i in range(n))) / 2.0


@pytest.mark.parametrize("name", list(TURNS))
def test_the_row_outline_is_the_outline_of_its_own_hexagons(app, name):
    """The outline encloses exactly the row's hexagons: every hexagon vertex lies on it or inside
    it, and its area is the sum of theirs (they touch, so nothing more and nothing less)."""
    from PyQt6.QtCore import QPointF, Qt
    from PyQt6.QtGui import QPolygonF
    from ui.tiff_preview import TiffPreview
    flat = TURNS[name]
    boxes = sorted(_row_boxes(flat), key=lambda b: b.y())
    assert len(boxes) > 10
    if not flat:
        # not turned: the row really zigzags (its patches alternate sideways)
        assert len({b.x() for b in boxes}) == 2
    pts = TiffPreview._hex_column_points(boxes, flat)
    hexes = _hexagons(boxes, flat)
    assert _area(pts) == pytest.approx(sum(_area(hx) for hx in hexes), rel=1e-9)
    poly = QPolygonF([QPointF(x, y) for x, y in pts])
    grown = QPolygonF([QPointF(x, y) for x, y in
                       __import__("ui.tiff_preview", fromlist=["grow_polygon"])
                       .grow_polygon(pts, 0.5)])
    for hx in hexes:
        for x, y in hx:
            assert grown.containsPoint(QPointF(x, y), Qt.FillRule.OddEvenFill)
        cx = sum(p[0] for p in hx) / 6.0
        cy = sum(p[1] for p in hx) / 6.0
        assert poly.containsPoint(QPointF(cx, cy), Qt.FillRule.OddEvenFill)


def test_grow_polygon_moves_every_side_outward_by_the_distance():
    from ui.tiff_preview import grow_polygon
    sq = [(0, 0), (10, 0), (10, 10), (0, 10)]
    assert grow_polygon(sq, 1.0) == [(-1, -1), (11, -1), (11, 11), (-1, 11)]
    assert sorted(grow_polygon(sq[::-1], 1.0)) == sorted([(-1, -1), (11, -1), (11, 11), (-1, 11)])
    # repeated and collinear points are dropped, not turned into spikes
    assert len(grow_polygon([(0, 0), (5, 0), (5, 0), (10, 0), (10, 10), (0, 10)], 1.0)) == 4


def _paint(rows, hexed, flat, size=(260, 900)):
    from PyQt6.QtGui import QColor, QImage, QPainter
    from ui.tiff_preview import TiffPreview
    pv = TiffPreview()
    pv._current = 0
    pv.set_hex_zigzag(hexed, flat_top=flat)
    pv.set_table_rows(0, rows, active=0)
    img = QImage(*size, QImage.Format.Format_RGB32)
    img.fill(QColor("white"))
    p = QPainter(img)
    pv._draw_table_rows(p, 1.0, 1.0, 0.0, 0.0)
    p.end()
    return img


@pytest.mark.parametrize("name", list(TURNS))
def test_the_row_frame_follows_the_hexagons_not_their_bounding_box(app, name):
    """Painted: the frame's pen lies on the hexagon outline grown 3 px, and the corner of the
    row's bounding box, which the old rectangle covered, stays paper."""
    from PyQt6.QtCore import QPointF
    from PyQt6.QtGui import QColor
    from ui.tiff_preview import TiffPreview, grow_polygon
    flat = TURNS[name]
    boxes = sorted(_row_boxes(flat), key=lambda b: b.y())
    x0 = min(b.x() for b in boxes) - 40
    y0 = min(b.y() for b in boxes) - 40
    rows = [[b.translated(-x0, -y0) for b in boxes]]
    img = _paint(rows, True, flat, size=(max(b.right() for b in rows[0]) + 60,
                                         max(b.bottom() for b in rows[0]) + 60))
    pts = TiffPreview._hex_column_points(sorted(rows[0], key=lambda b: b.y()), flat)
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    # the old frame's top-left corner (bounding box, 3 px out): paper now
    bx, by = min(xs) - 3, min(ys) - 3
    white = QColor("white")
    assert img.pixelColor(round(bx), round(by)) == white
    # the pen: on every grown vertex (mitred), accent-coloured, not paper
    for x, y in grow_polygon(pts, 3.0):
        assert img.pixelColor(round(x), round(y)) != white, (x, y)
    # inside a hexagon: the light fill, not the pen and not paper
    b = rows[0][len(rows[0]) // 2]
    c = img.pixelColor(b.center())
    assert c != white and c.red() > 150 and c.green() > 150


def test_a_square_chart_keeps_its_rectangle(app):
    """Not a honeycomb: the same rectangle as before, 3 px outside the row's boxes, its corner
    covered by the pen."""
    from PyQt6.QtCore import QRect
    from PyQt6.QtGui import QColor
    rows = [[QRect(40, 20 + 30 * r, 25, 28) for r in range(8)]]
    img = _paint(rows, False, False, size=(140, 300))
    white = QColor("white")
    assert img.pixelColor(37, 17) != white            # the rectangle's top-left corner
    assert img.pixelColor(68, 17 + 8 * 30) != white   # and its bottom-right
