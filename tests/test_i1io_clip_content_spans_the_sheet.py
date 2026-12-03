"""THE i1iO CLIP BORDER'S CONTENT RUNS THE SHEET'S WIDTH LESS "SIDES" (Basti and
Knut, 2026-12-03, point 14).

On a chart begun on the i1iO now the Notes box, text or logo in the clip border along
the top runs from "Sides" at the left edge to "Sides" at the right edge, as every
chart's side texts keep "Sides" (Knut's answer 3). Until 4.3.88 it stopped 21 mm from
the left edge (clear of an aiming cross that is gone since 1 Dec) and 10 mm from the
right: 266 mm of a 297 mm sheet. An old save keeps those ends.
"""
from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def i1io_on():
    from workflow.i1io import support
    before = support._latched
    support.set_enabled_for_this_process(True)
    try:
        yield
    finally:
        support._latched = before


def _recipe(sides=4.0, rules=1, paper="A4"):
    from dataclasses import replace
    from workflow.layout_engine.page_frame import recipe_to_landscape
    from workflow.layout_engine.presets import default_recipe
    r = recipe_to_landscape(default_recipe("IO2", paper))
    return replace(r, strip_label_side="left", i1io_field_frame=1, i1io_rules=rules,
                   i1io_clip_border=True, clip_content_mode="notes",
                   clip_side="top", clip_border_width_mm=26.0,
                   text_edge_clip_mm=sides)


def _area(r):
    from workflow.i1io.chart import fixed_build_kwargs
    from workflow.layout_engine import geometry, instruments, papers
    kw = fixed_build_kwargs(r.build_kwargs())
    geom = instruments.geom_from_build_kwargs(kw)
    w, h = papers.piece_mm_of(r)
    return geometry.clip_area_mm(geom, h, w), (w, h)


@pytest.mark.parametrize("sides", [0.5, 4.0, 9.0])
def test_a_new_chart_runs_from_sides_to_sides(sides):
    (x, y, aw, ah), (w, h) = _area(_recipe(sides))
    # on the upright page the band runs down its height: y is the landscape
    # right end's distance, the far end the landscape left end's
    long_side = max(w, h)
    assert y == pytest.approx(sides, abs=0.01)
    assert long_side - (y + ah) == pytest.approx(sides, abs=0.01)


def test_a_typed_0_is_4_mm_as_on_every_chart():
    (x, y, aw, ah), (w, h) = _area(_recipe(0.0))
    assert y == pytest.approx(4.0, abs=0.01)


def test_an_old_save_keeps_its_10_and_21_mm():
    from workflow.i1io.chart import CLIP_BOTTOM_MM
    from workflow.i1io import table_facts as F
    (x, y, aw, ah), (w, h) = _area(_recipe(0.5, rules=0))
    assert y == pytest.approx(F.CLIP_EDGE_MM.value, abs=0.01)
    assert max(w, h) - (y + ah) == pytest.approx(CLIP_BOTTOM_MM, abs=0.01)
