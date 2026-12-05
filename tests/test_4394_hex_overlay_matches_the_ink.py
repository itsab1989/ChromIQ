"""4.3.94: the Measure tab's honeycomb overlay is the hexagon that is PRINTED, on every
honeycomb chart (Basti, on the drive of 5 Dec 2026: "why do the patches have weird shapes").

The preview draws each patch's outline, its expected-vs-measured split and the seam with
`TiffPreview._patch_hexagon(box, flat_top=...)`. The orientation came from
`hex_support.chart_is_flat_top`, which answers in the frame the chart was LAID OUT in; an i1iO
honeycomb on the landscape sheet is written onto its page turned a quarter, so the preview drew
flat-top hexagons over pointy-top ink: twelve-pointed stars. `tab_measure.honeycomb_flat_on_page`
answers on the page.

The proof is on the drawn page itself: for every patch, points just inside the corners of the
hexagon the preview draws must lie on that patch's own ink. Run for the i1iO (both turns), the
CR30 and the SpectroScan (both turns each), so a fix for one cannot break another.
"""
from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

pytest.importorskip("PyQt6")


@pytest.fixture(autouse=True)
def i1io_on():
    from workflow.i1io import support
    before = support._latched
    support.set_enabled_for_this_process(True)
    try:
        yield
    finally:
        support._latched = before


_RECIPES: dict = {}


def _kw(instrument, turned, landscape=True):
    from workflow.layout_engine.presets import default_recipe
    if instrument == "IO2":
        from workflow.layout_engine.page_frame import recipe_to_landscape
        r = recipe_to_landscape(default_recipe("IO2", "A4"))
        r = replace(r, i1io_field_frame=1, i1io_rules=1, i1io_hex=True,
                    i1io_hex_turned=turned, patch_w_mm=10.0, patch_h_mm=10.0)
        kw = {**r.build_kwargs(), "instrument": "IO2", "i1io_landscape": landscape}
        return {**kw, "seed": 3, "chart_date": "2026-01-01", "dpi": 150, "project": "Hex"}
    else:
        r = replace(default_recipe(instrument, "A4", mode="hex"), hex_flat_top=turned)
    _RECIPES[(instrument, turned)] = r       # as Manual hands it over (`ChartCreator`)
    kw = {**r.build_kwargs(), "instrument": instrument}
    return {**kw, "seed": 3, "chart_date": "2026-01-01", "dpi": 150, "project": "Hex"}


#: (instrument, Straight strips, flat-top on the page). "IO2-portrait": an i1iO chart of
#: 4.3.83 and earlier (no landscape mark), drawn upright and shown turned as a whole: its page
#: image is the layout frame.
CASES = [("IO2", True, False), ("IO2", False, True),
         ("IO2-portrait", True, True), ("IO2-portrait", False, False),
         ("CR30", False, False), ("CR30", True, True),
         ("SS", False, False), ("SS", True, True)]


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    import _i1io_baseline as base
    from workflow.i1io import support
    from workflow.layout_engine import chart
    before = support._latched
    support.set_enabled_for_this_process(True)
    out = {}
    try:
        for inst, turned, _want in CASES:
            d = tmp_path_factory.mktemp(f"{inst}-{int(turned)}")
            ti1 = base.write_ti1(d / "c.ti1", 160)
            kw = (_kw("IO2", turned, landscape=False) if inst == "IO2-portrait"
                  else _kw(inst, turned))
            result = chart.build_chart(ti1, d / "c", **kw)
            if inst in ("CR30", "SS"):
                # the record the app writes beside the chart (`ChartCreator`): the honeycomb
                # and its turn are read from it
                import json
                from workflow.layout_engine.presets import stored_recipe
                rec = _RECIPES[(inst, turned)]
                (d / "c.channels.json").write_text(json.dumps(
                    {"layout": {"recipe": stored_recipe(rec, result)}}), encoding="utf-8")
            out[(inst, turned)] = d
    finally:
        support._latched = before
    return out


@pytest.mark.parametrize("inst,turned,want", CASES)
def test_the_orientation_on_the_page(built, inst, turned, want):
    from ui.tabs.tab_measure import honeycomb_flat_on_page
    from workflow.hex_support import chart_is_flat_top, chart_is_hexagonal
    ti2 = built[(inst, turned)] / "c.ti2"
    assert chart_is_hexagonal(ti2)
    assert honeycomb_flat_on_page(ti2) is want
    if inst != "IO2":                      # every other chart: the layout frame IS the page
        assert chart_is_flat_top(ti2) is want
    else:                                  # the readers in the layout frame keep its answer
        assert chart_is_flat_top(ti2) is turned


@pytest.mark.parametrize("inst,turned,want", CASES)
def test_the_drawn_hexagon_lies_on_the_printed_one(built, inst, turned, want):
    from PIL import Image
    from PyQt6.QtCore import QPointF
    from ui.tabs.tab_measure import honeycomb_flat_on_page, patch_boxes_from_sidecar
    from ui.tiff_preview import TiffPreview
    d = built[(inst, turned)]
    ti2 = d / "c.ti2"
    tif = sorted(d.glob("c*.tif"))[0]
    a = np.asarray(Image.open(tif).convert("RGB")).astype(int)
    boxes = patch_boxes_from_sidecar(ti2, 1)[0]
    assert len(boxes) > 50
    flat = honeycomb_flat_on_page(ti2)
    bad = 0
    tried = 0
    for box in boxes.values():
        path = TiffPreview._patch_hexagon(box, 1.0, 0.0, 0.0, flat, 1.0)
        poly = path.toFillPolygon()
        c = path.boundingRect().center()
        cy, cx = int(c.y()), int(c.x())
        if not (0 <= cy < a.shape[0] and 0 <= cx < a.shape[1]):
            continue
        own = a[cy, cx]
        for i in range(poly.count() - 1):
            v = poly.at(i)
            # 80 % of the way from the centre to the corner: inside the drawn hexagon
            q = QPointF(c.x() + 0.8 * (v.x() - c.x()), c.y() + 0.8 * (v.y() - c.y()))
            y, x = int(round(q.y())), int(round(q.x()))
            if not (0 <= y < a.shape[0] and 0 <= x < a.shape[1]):
                continue
            tried += 1
            if np.abs(a[y, x] - own).max() > 12:
                bad += 1
    assert tried > 300
    # the old, turned overlay put about a third of these corners on a neighbour's ink
    assert bad <= tried * 0.01, (inst, turned, bad, tried)


# ---- the row marks (Basti: "the odd row labels are half covered by the green dots") --------

def _rows_of(boxes):
    """The chart's rows (its strips: the letters of a location, A-Z, A-Z by default), each in
    order along it, as the table hands them to the preview."""
    import re
    rows: dict = {}
    for loc, b in boxes.items():
        m = re.fullmatch(r"([A-Z]+)(\d+)", loc)
        rows.setdefault(m.group(1), []).append((int(m.group(2)), b))
    return [[b for _n, b in sorted(r, key=lambda nb: nb[0])]
            for _k, r in sorted(rows.items(), key=lambda kv: (len(kv[0]), kv[0]))]


@pytest.mark.parametrize("turned", [True, False])
def test_every_mark_of_a_honeycomb_stands_in_one_column(built, turned):
    from ui.tabs.tab_measure import patch_boxes_from_sidecar
    from ui.tiff_preview import TiffPreview
    boxes = patch_boxes_from_sidecar(built[("IO2", turned)] / "c.ti2", 1)[0]
    rows = _rows_of(boxes)
    assert len(rows) > 4
    starts = {min(b.x() for b in r) for r in rows}
    s = 0.37                                          # a zoom, with an offset
    outer = TiffPreview._table_rows_outermost_start(rows, s, s, 12.0, 7.0)
    marks = [TiffPreview._table_row_mark_at(r, s, s, 12.0, 7.0, o) for r, o in zip(rows, outer)]
    if turned:                                        # straight rows of a honeycomb: staggered
        assert len(starts) == 2
    xs = [cx for cx, _cy, _m in marks]
    own = [TiffPreview._table_row_mark_at(r, s, s, 12.0, 7.0)[0] for r in rows]
    if turned:
        assert max(xs) - min(xs) < 0.5, (min(xs), max(xs))  # whole-pixel boxes: within 0.5 px
    else:
        # zigzag strips all start at one place: nothing to line up, so a mark moves at most a
        # pixel (each strip's own slant), and only outwards, never onto a patch
        assert all(0.0 <= o - x < 1.0 for x, o in zip(xs, own)), list(zip(xs, own))
    left = min(min(b.x() for b in r) for r in rows) * s + 12.0
    for cx, _cy, m in marks:                          # in the white space before every patch
        assert cx + m / 2.0 <= left - 2.9
    # and before this, from each row's own first patch, the staggered rows' marks stood half a
    # patch further out: on the row labels
    if turned:
        assert max(own) - min(own) > 0.4 * min(b.width() for b in boxes.values()) * s


def test_a_square_chart_keeps_its_marks_where_they_were():
    from PyQt6.QtCore import QRect
    from ui.tiff_preview import TiffPreview
    row = [QRect(100 + 40 * k, 50, 40, 30) for k in range(10)]
    assert TiffPreview._table_row_mark_at(row, 1.0, 1.0, 0.0, 0.0) \
        == TiffPreview._table_row_mark_at(row, 1.0, 1.0, 0.0, 0.0, None)
    cx, cy, m = TiffPreview._table_row_mark_at(row, 1.0, 1.0, 0.0, 0.0)
    assert cy == 65.0 and cx == 120.0 - (20.0 + 3.0 + m / 2.0)


def test_another_piece_on_the_sheet_keeps_its_own_column():
    """Two pieces side by side: the rows of the right piece start far from the left's; their
    marks stay beside their own patches."""
    from PyQt6.QtCore import QRect
    from ui.tiff_preview import TiffPreview
    rows = []
    for x0 in (100, 900):
        for j in range(6):
            sx = x0 + (20 if j % 2 else 0)
            rows.append([QRect(sx + 40 * k, 50 + 35 * j, 40, 35) for k in range(8)])
    outer = TiffPreview._table_rows_outermost_start(rows, 1.0, 1.0, 0.0, 0.0)
    xs = [TiffPreview._table_row_mark_at(r, 1.0, 1.0, 0.0, 0.0, o)[0]
          for r, o in zip(rows, outer)]
    assert len({round(x, 3) for x in xs[:6]}) == 1 and len({round(x, 3) for x in xs[6:]}) == 1
    assert 850 < xs[6] < 900 and xs[0] < 100


def test_every_hexagon_the_preview_draws_or_hit_tests_takes_the_one_orientation():
    """The patch outline, the split and its seam, the red / yellow outlines of a likely misread
    (drawn on the same path, in a second pass), the hover and row frames, the "Only these strips"
    marks and the click test: every call that makes or tests a hexagon in the preview takes
    `self._hex_flat_top`, and the Measure tab sets that only from `honeycomb_flat_on_page`."""
    import inspect
    import re
    import ui.tiff_preview as TP
    import ui.tabs.tab_measure as TM
    src = inspect.getsource(TP)
    calls = re.findall(r"self\._(?:patch_hexagon|in_hexagon|hex_column_points)\((?:[^()]|\([^()]*\))*\)",
                       src, re.S)
    assert len(calls) >= 8
    for c in calls:
        assert "self._hex_flat_top" in c, c
    assert len(re.findall(r"self\._hex_flat_top(?:: bool)? = ", src)) == 2   # default, setter
    tm = inspect.getsource(TM)
    assert tm.count("set_hex_zigzag(") == 1
    i = tm.index("set_hex_zigzag(")
    assert "flat_top=honeycomb_flat_on_page(" in tm[i:i + 400]


# ---- the current row's frame (Basti: "horrible", a saw-tooth into the next row) -------------

@pytest.mark.parametrize("inst,turned", [("IO2", True), ("IO2", False),
                                         ("IO2-portrait", True), ("IO2-portrait", False)])
def test_the_row_frame_is_one_clean_band_around_exactly_its_row(built, inst, turned, qapp):
    from PyQt6.QtCore import QPointF
    from ui.tabs.tab_measure import honeycomb_flat_on_page, patch_boxes_from_sidecar
    from ui.tiff_preview import TiffPreview
    ti2 = built[(inst, turned)] / "c.ti2"
    boxes = patch_boxes_from_sidecar(ti2, 1)[0]
    rows = _rows_of(boxes)
    flat = honeycomb_flat_on_page(ti2)
    s = 0.5
    for k in (0, 3):
        row, other = rows[k], rows[k + 1]
        path = TiffPreview._hex_row_outline(row, s, s, 0.0, 0.0, flat, 3.0)
        polys = path.toFillPolygons()
        assert len(polys) == 1, len(polys)                 # one band, no stray loops
        for b in row:                                     # every hexagon of the row inside
            hp = TiffPreview._patch_hexagon(b, s, 0.0, 0.0, flat, s)
            assert path.contains(hp)
        for b in other:                                   # no centre of the next row inside
            c = QPointF((b.x() + b.width() / 2.0) * s, (b.y() + b.height() / 2.0) * s)
            assert not path.contains(c)
        # and its area is the row's hexagons and a thin border, not a zigzag sheet over the
        # neighbours: at most 1.6 times the hexagons' own
        area_hex = sum(_area(TiffPreview._patch_hexagon(b, s, 0.0, 0.0, flat, s)
                             .toFillPolygon()) for b in row)
        assert _area(polys[0]) < 1.6 * area_hex
    # AND ON THE INK (review of 4.3.94): at the page's own scale the band holds every printed
    # pixel of its row, and what else it holds is only the thin border's share of the
    # neighbours, never a neighbour patch
    import numpy as np
    from PIL import Image
    ink = np.asarray(Image.open(sorted(built[(inst, turned)].glob("c*.tif"))[0])
                     .convert("L")) < 245
    for k in (0, 3):
        row = rows[k]
        band = _mask(TiffPreview._hex_row_outline(row, 1.0, 1.0, 0.0, 0.0, flat, 3.0),
                     ink.shape)
        own = np.zeros(ink.shape, bool)
        for b in row:
            own |= _mask(TiffPreview._patch_hexagon(b, 1.0, 0.0, 0.0, flat, 1.0), ink.shape)
        own_ink = ink & own
        assert (own_ink & band).sum() >= 0.995 * own_ink.sum()
        worst = 0.0
        for b in boxes.values():
            if b in row or not band[int(b.y() + b.height() / 2) - 40:
                                    int(b.y() + b.height() / 2) + 40].any():
                continue
            hx = _mask(TiffPreview._patch_hexagon(b, 1.0, 0.0, 0.0, flat, 1.0), ink.shape)
            if (ink & hx).sum() > 0.5 * hx.sum():          # a printed patch, not paper white
                worst = max(worst, (ink & hx & band).sum() / (ink & hx).sum())
        assert worst < 0.2, worst          # a neighbour is touched by the border, never covered


def _mask(path, shape):
    """`path` filled into a boolean image of `shape` (rows, columns)."""
    import numpy as np
    from PyQt6.QtGui import QImage, QPainter, QColor
    from PyQt6.QtCore import Qt
    img = QImage(shape[1], shape[0], QImage.Format.Format_Grayscale8)
    img.fill(0)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    p.fillPath(path, QColor(255, 255, 255))
    p.end()
    ptr = img.constBits()
    ptr.setsize(img.sizeInBytes())
    a = np.frombuffer(ptr, np.uint8).reshape(shape[0], img.bytesPerLine())[:, :shape[1]]
    return a > 127


def _area(poly):
    pts = [poly.at(i) for i in range(poly.count())]
    return abs(sum(a.x() * b.y() - b.x() * a.y() for a, b in zip(pts, pts[1:] + pts[:1]))) / 2


# ---- the row marks never cover a row label, however long (Basti: AA, AB, "0 22") ----------

def _label_chart(tmp_path, strip_pattern, n, size_mm, paper="A4", turned=True):
    import _i1io_baseline as base
    from workflow.layout_engine import chart
    from workflow.layout_engine.page_frame import recipe_to_landscape
    from workflow.layout_engine.presets import default_recipe
    r = recipe_to_landscape(default_recipe("IO2", paper))
    r = replace(r, i1io_field_frame=1, i1io_rules=1, i1io_hex=True, i1io_hex_turned=turned,
                patch_w_mm=size_mm, patch_h_mm=size_mm, strip_pattern=strip_pattern)
    kw = {**r.build_kwargs(), "instrument": "IO2", "i1io_landscape": True, "seed": 3,
          "chart_date": "2026-01-01", "dpi": 150, "project": "Labels"}
    ti1 = base.write_ti1(tmp_path / "c.ti1", n)
    chart.build_chart(ti1, tmp_path / "c", **kw)
    return tmp_path / "c.ti2", sorted(tmp_path.glob("c*.tif"))[0]


def _rows_in_order(ti2, boxes):
    """The rows as the chart orders them (by their first patch's line, top to bottom)."""
    rows: dict = {}
    for b in boxes.values():
        rows.setdefault(round((b.y() + b.height() / 2.0) / 4.0), []).append(b)
    return [sorted(r, key=lambda b: b.x()) for _k, r in sorted(rows.items())]


@pytest.mark.parametrize("pattern,n,size,paper,turned", [
    ("A-Z, A-Z", 2000, 6.0, "A4", True),      # more than 26 rows: AA, AB ...
    (" ,0-9,@-9", 1200, 7.0, "A4", True),     # the tester's spaced names: "0 1" ... "19 22"
    ("A-Z,A-Z,A-Z", 2000, 6.0, "A4", True),   # three letters where there are more
    # ZIGZAG strips (Straight strips off), review of 4.3.94 MUST-1: the hexagon's own tip
    # stands past its box, and the label walk began on it
    ("A-Z, A-Z", 1500, 6.0, "Letter", False),
    ("A-Z, A-Z", 2000, 6.0, "A4", False),
    ("A-Z, A-Z", 2000, 6.0, "A3", False),     # pieces on one sheet
    ("A-Z, A-Z", 2000, 6.0, "A3", True),
])
def test_no_mark_covers_any_row_label(tmp_path, qapp, pattern, n, size, paper, turned):
    from PIL import Image
    from ui.tabs.tab_measure import patch_boxes_from_sidecar
    from ui.tiff_preview import TiffPreview
    ti2, tif = _label_chart(tmp_path, pattern, n, size, paper, turned)
    tifs = sorted(tmp_path.glob("c*.tif"))
    boxes = patch_boxes_from_sidecar(ti2, len(tifs))[0]
    rows = _rows_of(boxes) if pattern == "A-Z, A-Z" else _rows_in_order(ti2, boxes)
    assert len(rows) >= 20
    if pattern == "A-Z, A-Z":
        assert len(rows) > 26
    pv = TiffPreview()
    pv.load_tiff([tif])
    pv._update_display()
    assert pv._pixmap is not None
    from ui.tabs.tab_measure import honeycomb_flat_on_page
    pv.set_hex_zigzag(True, flat_top=honeycomb_flat_on_page(ti2))   # as the Measure tab does
    extra = pv._table_rows_mark_extra(rows, 1.0, 1.0)
    a = np.asarray(Image.open(tif).convert("L")).astype(int)
    marks = [TiffPreview._table_row_mark_at(r, 1.0, 1.0, 0.0, 0.0, e) for r, e in zip(rows, extra)]
    xs = [cx for cx, _cy, _m in marks]
    if paper != "A3":                                    # one column (A3: one per piece)
        assert max(xs) - min(xs) < 1.0
    for cx, cy, m in marks:                              # and no ink under any mark
        r = m / 2.0 + 1.0
        y0, y1 = int(cy - r), int(cy + r) + 1
        x0, x1 = int(cx - r), int(cx + r) + 1
        yy, xx = np.mgrid[y0:y1, x0:x1]
        inside = (yy - cy) ** 2 + (xx - cx) ** 2 <= r * r
        patch = a[y0:y1, x0:x1]
        assert (patch[inside] >= 200).all(), (cx, cy)
    pv.deleteLater()
