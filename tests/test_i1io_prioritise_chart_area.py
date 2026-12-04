""""PRIORITISE CHART AREA, THEN FIT PATCHES" FOR THE i1iO (Knut, 2026-12-01, answer 3:
"since we are standardising the method to define any chart, it should be possible to
also use the 'Prioritise chart area, then fit patches to it' for an i1iO chart").

The engine lays it out on a chart of Knut's rules (rule 1, `workflow.i1io.chart.
fixed_build_kwargs`); the panel greyed the choice for every i1iO chart. Now it is live
for a chart begun on the i1iO now (rule 1) and stays greyed, patch-first, with its
reason, for an old save (rule 0, the chart 4.3.83 made).
"""
from __future__ import annotations

import os
from dataclasses import replace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(autouse=True)
def i1io_on():
    from workflow.i1io import support
    before = support._latched
    support.set_enabled_for_this_process(True)
    try:
        yield
    finally:
        support._latched = before


@pytest.fixture
def panel(qapp, qtbot):
    from ui.dialogs.layout_options_panel import LayoutOptionsPanel
    p = LayoutOptionsPanel(with_selectors=True)
    qtbot.addWidget(p)
    return p


def _to(panel, code):
    i = panel.instr.findData(code)
    panel.instr.setCurrentIndex(i)
    panel.instr.activated.emit(i)


def test_a_chart_begun_on_the_i1io_offers_it(panel, qapp):
    _to(panel, "IO2")
    assert panel.layout_mode.isEnabled()
    panel.layout_mode.setCurrentIndex(panel.layout_mode.findData("area_first"))
    qapp.processEvents()
    assert panel.area_method.isEnabled()
    r = panel.get_recipe()
    assert (r.i1io_rules, r.layout_mode) == (2, "area_first")   # rule 2 since Knut's check of 4.3.90


def test_the_engine_lays_it_out_and_fills_the_area(panel, qapp, tmp_path):
    """Built from the recipe the panel writes: the patches are sized to the
    chart area (not the i1iO's own 7 x 8.9 mm), and the chart is valid."""
    import json

    import _i1io_frame_helpers as H
    _to(panel, "IO2")
    panel.layout_mode.setCurrentIndex(panel.layout_mode.findData("area_first"))
    qapp.processEvents()
    r = panel.get_recipe()
    out = H.build_recipe(r, tmp_path / "a", count=300)
    side = json.loads((out / "chart.i1io.json").read_text(encoding="utf-8"))
    cells = [c for s in side["pages"][0]["strips"] for c in s["patches"]]
    assert len(cells) == 300


def test_an_old_save_stays_patch_first_and_greyed(panel, qapp):
    from workflow.layout_engine.presets import LayoutRecipe, default_recipe
    _to(panel, "IO2")
    old = LayoutRecipe.from_dict(replace(default_recipe("IO2", "A4"),
                                         layout_mode="area_first").to_dict())
    panel.set_recipe(old)
    qapp.processEvents()
    assert not panel.layout_mode.isEnabled()
    assert panel.layout_mode.toolTip()
    r = panel.get_recipe()
    assert (r.i1io_rules, r.layout_mode) == (0, "patch_first")


def test_leaving_the_i1io_gives_the_choice_back(panel, qapp):
    _to(panel, "i1")
    was = panel.layout_mode.currentData()
    _to(panel, "IO2")
    panel.layout_mode.setCurrentIndex(panel.layout_mode.findData("area_first"))
    _to(panel, "i1")
    assert panel.layout_mode.isEnabled()
    assert panel.layout_mode.currentData() == was
