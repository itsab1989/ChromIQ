"""4.3.94: the Measure tab's honeycomb overlay is the hexagon that is PRINTED, on every
honeycomb chart (Basti, on the drive of 5 Dec 2026: "why do the patches have weird shapes").

The preview draws each patch's outline, its expected-vs-measured split and the seam with
`TiffPreview._patch_hexagon(box, flat_top=...)`. The orientation came from
`hex_support.chart_is_flat_top`, which answers in the frame the chart was LAID OUT in; an i1iO
honeycomb on the landscape sheet is written onto its page turned a quarter, so the preview drew
flat-top hexagons over pointy-top ink: twelve-pointed stars. `tab_measure.hex_flat_top_on_page`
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
    from ui.tabs.tab_measure import hex_flat_top_on_page
    from workflow.hex_support import chart_is_flat_top, chart_is_hexagonal
    ti2 = built[(inst, turned)] / "c.ti2"
    assert chart_is_hexagonal(ti2)
    assert hex_flat_top_on_page(ti2) is want
    if inst != "IO2":                      # every other chart: the layout frame IS the page
        assert chart_is_flat_top(ti2) is want
    else:                                  # the readers in the layout frame keep its answer
        assert chart_is_flat_top(ti2) is turned


@pytest.mark.parametrize("inst,turned,want", CASES)
def test_the_drawn_hexagon_lies_on_the_printed_one(built, inst, turned, want):
    from PIL import Image
    from PyQt6.QtCore import QPointF
    from ui.tabs.tab_measure import hex_flat_top_on_page, patch_boxes_from_sidecar
    from ui.tiff_preview import TiffPreview
    d = built[(inst, turned)]
    ti2 = d / "c.ti2"
    tif = sorted(d.glob("c*.tif"))[0]
    a = np.asarray(Image.open(tif).convert("RGB")).astype(int)
    boxes = patch_boxes_from_sidecar(ti2, 1)[0]
    assert len(boxes) > 50
    flat = hex_flat_top_on_page(ti2)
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
