"""THE CHART OFFSET MOVES A NEW i1iO CHART'S PATCHES BY THE AMOUNT TYPED (the 4.3.86 on-screen
test, 2026-12-02, finding 7).

In 4.3.86 "X -10" did not move the block left (the strips lost a patch at the right
instead), "Y +10" moved it 6.9 mm and "Y -10" 0.9 mm, with no notice. The cause: the build
grew the margin on the side the block moves towards by the whole offset ON TOP OF ChromIQ's
own floor (letters, numbers, runs), so the block was mostly shrunk rather than moved
(`chart.fixed_build_kwargs`, review 5 item 2).

As on every chart (an i1Pro's: the block is laid out in the margins typed and then moved),
the offset of a rule-1 chart now takes its room from the margin typed on that side, down to
what the TABLE needs there (`chart.table_margins_mm`: the blank run and 2 mm before and after
every strip, the corner brackets out of the printer's edge at the sides). Only past that is
the patch area laid out smaller, and the build log says so (`chart.offset_notes`). Old saves
(rule 0) and charts without an offset are laid out as before.
"""
from __future__ import annotations

from dataclasses import replace

import pytest


@pytest.fixture(autouse=True)
def _on():
    from workflow.i1io import support
    was = support.i1io_enabled()
    support.set_enabled_for_this_process(True)
    yield
    support.set_enabled_for_this_process(was)


def _recipe(rules=1, **fields):
    from workflow.layout_engine.page_frame import recipe_to_landscape
    from workflow.layout_engine.presets import default_recipe
    r = recipe_to_landscape(default_recipe("IO2", "A4"))
    r = replace(r, i1io_field_frame=1, strip_label_side="left", clip_side="top",
                i1io_numbers_edge_mm=None, i1io_rules=rules)
    return replace(r, **fields)


def _area(r):
    """(left, top, right, bottom) distances of the patch area from the paper edges, the
    patch count, and the build log's offset notes."""
    from workflow.i1io import chart as C
    from workflow.i1io import left_layout as LL
    from workflow.layout_engine import geometry, instruments, papers
    kw = {**r.build_kwargs(), "instrument": "IO2"}
    up = LL.upright_kwargs(kw)
    geom = instruments.geom_from_build_kwargs(C.fixed_build_kwargs(up))
    w, h = papers.dimensions_mm(kw["paper"])
    per = int(geometry.patches_per_sheet(geom, w, h))
    f = LL.furniture_of(kw, per)
    x0, y0, x1, y1 = f["patch_area"]
    W, H = f["page_mm"]
    return (x0, y0, W - x1, H - y1), per, C.offset_notes(up)


def test_without_an_offset_nothing_moves_and_nothing_is_said():
    (l, t, r_, b), per, notes = _area(_recipe())
    assert (round(l, 2), round(t, 2), per, notes) == (21.5, 17.5, 528, [])


@pytest.mark.parametrize("dx, dy", [(10.0, 0.0), (5.0, 0.0), (0.0, 5.0), (0.0, -5.0),
                                    (5.0, 3.0)])
def test_with_room_in_the_margin_the_block_moves_by_the_amount_typed(dx, dy):
    """Margins with room to give: the whole block moves by the offset, in the preview's
    directions (X right, Y down), and keeps every patch."""
    base = dict(margin_top=30.0, margin_right=30.0, margin_bottom=30.0, margin_left=40.0)
    (l0, t0, r0, b0), per0, _n = _area(_recipe(**base))
    (l, t, r_, b), per, notes = _area(_recipe(offset_x_mm=dx, offset_y_mm=dy, **base))
    assert l - l0 == pytest.approx(dx, abs=0.01)
    assert r0 - r_ == pytest.approx(dx, abs=0.01)
    assert t - t0 == pytest.approx(dy, abs=0.01)
    assert b0 - b == pytest.approx(dy, abs=0.01)
    assert per == per0
    assert notes == []


@pytest.mark.parametrize("dx, dy, edge, stop, moved", [
    (-10.0, 0.0, "left", 12.0, 9.0),     # the run before patch 1 and 2 mm
    (0.0, 10.0, "bottom", 7.6, 7.0),     # the corner brackets out of the printer's edge
    (0.0, -10.0, "top", 7.6, 9.0),
    # the default Right margin IS the run after the last patch and 2 mm: nothing to
    # give, so the block stays (within the half patch the grid's slack takes) and the
    # log says why
    (10.0, 0.0, "right", 12.0, -0.6),
])
def test_the_default_chart_moves_until_the_table_needs_the_paper_and_says_so(
        dx, dy, edge, stop, moved):
    """The 4.3.86 drive's own offsets on the default chart: the block moves towards the
    edge until the table's own need (never stays put, never moves the other way), and the
    build log says the offset was limited there."""
    (l0, t0, r0, b0), _p, _n = _area(_recipe())
    (l, t, r_, b), _per, notes = _area(_recipe(offset_x_mm=dx, offset_y_mm=dy))
    got = {"left": l, "right": r_, "top": t, "bottom": b}
    was = {"left": l0, "right": r0, "top": t0, "bottom": b0}
    assert got[edge] >= stop - 0.01               # the table's need is kept
    assert got[edge] < stop + 11.0                # within one patch pitch of it
    assert was[edge] - got[edge] >= moved        # it moved that way, as far as it can
    assert len(notes) == 1 and edge.capitalize() in notes[0]


def test_an_old_save_keeps_4383s_offset_fit():
    """Rule 0: laid out exactly as before (the margin grows by the offset over the floor)."""
    from workflow.i1io import chart as C
    kw = {**_recipe(rules=0, offset_x_mm=-10.0).build_kwargs(), "instrument": "IO2"}
    from workflow.i1io import left_layout as LL
    up = LL.upright_kwargs(kw)
    assert C.offset_fit_margins_mm(up, up["margins"], C.least_margins_mm(up)) is None
    assert C.offset_notes(up) == []
    fixed = C.fixed_build_kwargs(up)
    assert fixed["margins"][2] == pytest.approx(31.0)     # 21 + 10, as in 4.3.86
