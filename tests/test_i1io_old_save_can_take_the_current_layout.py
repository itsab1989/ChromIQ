"""AN OLD i1iO SAVE CAN TAKE TODAY'S LAYOUT, ONLY WHEN A PERSON ASKS (Knut, 2026-12-03;
the coordinator's ruling Q1).

Knut checked 4.3.88 on a chart of an earlier ChromIQ (rule 0, kept on purpose so it
builds as it was made), and saw its old floors, a locked "Create layout" and no helper
markers. Create Chart now says so above the Layout frame, with a button "Use the current
layout" and an (i):

* loading an old save never converts it (the line shows, the recipe keeps rule 0);
* the button converts it (rule 1: margins from 0, "Prioritise chart area" live);
* a chart of today's rules, and every other instrument, never show the line;
* an old save left alone builds byte for byte as it did
  (`test_i1io_instrument_limits_change_no_chart.py::test_a_recipe_saved_before_the_rule_
  is_the_chart_it_was` and the rule-0 checks of `tests/test_i1io_left_layout.py`).
"""
from __future__ import annotations

from dataclasses import replace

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


@pytest.fixture
def panel(qapp, qtbot):
    from ui.dialogs.layout_options_panel import LayoutOptionsPanel
    p = LayoutOptionsPanel(with_selectors=True)
    qtbot.addWidget(p)
    p.resize(520, 900)
    p.show()
    return p


def _io2(panel):
    i = panel.instr.findData("IO2")
    panel.instr.setCurrentIndex(i)
    panel.instr.activated.emit(i)


def test_a_new_chart_shows_no_line(panel):
    _io2(panel)
    assert panel.get_recipe().i1io_rules == 2   # rule 2 since Knut's check of 4.3.90
    assert panel._i1io_old_row.isHidden()


def test_loading_an_old_save_shows_the_line_and_converts_nothing(panel, qapp):
    _io2(panel)
    old = replace(panel.get_recipe(), i1io_rules=0)
    panel.set_recipe(old)
    qapp.processEvents()
    assert not panel._i1io_old_row.isHidden()
    assert panel.get_recipe().i1io_rules == 0
    assert not panel.layout_mode.isEnabled()


def test_the_button_converts_it(panel, qapp):
    _io2(panel)
    panel.set_recipe(replace(panel.get_recipe(), i1io_rules=0))
    qapp.processEvents()
    margins = [panel.margins[k].value() for k in "trbl"]
    panel._i1io_old_button.click()
    qapp.processEvents()
    r = panel.get_recipe()
    assert r.i1io_rules == 2   # rule 2 since Knut's check of 4.3.90
    assert panel._i1io_old_row.isHidden()
    assert panel.layout_mode.isEnabled()
    assert all(panel.margins[k].minimum() == 0.0 for k in "trbl")
    assert [panel.margins[k].value() for k in "trbl"] == margins   # nothing moved


def test_a_honeycomb_old_save_keeps_its_margins_too(panel, qapp):
    """The boxes keep their numbers on conversion, also where today's rules would
    let an untyped box follow the shape (a honeycomb's runs are gone)."""
    _io2(panel)
    panel.i1io_shape.setCurrentIndex(panel.i1io_shape.findData("hex"))
    panel.i1io_shape.activated.emit(panel.i1io_shape.currentIndex())
    panel.set_recipe(replace(panel.get_recipe(), i1io_rules=0))
    qapp.processEvents()
    margins = [panel.margins[k].value() for k in "trbl"]
    panel._i1io_old_button.click()
    qapp.processEvents()
    assert panel.get_recipe().i1io_rules == 2   # rule 2 since Knut's check of 4.3.90
    assert [panel.margins[k].value() for k in "trbl"] == margins


def test_other_instruments_never_show_it(panel, qapp):
    _io2(panel)
    panel.set_recipe(replace(panel.get_recipe(), i1io_rules=0))
    qapp.processEvents()
    panel.instr.setCurrentIndex(panel.instr.findData("i1"))
    qapp.processEvents()
    assert panel._i1io_old_row.isHidden()


def test_the_texts():
    from ui.dialogs import layout_options_panel as P
    assert P.i1io_old_layout_line() == (
        "This i1iO chart keeps the layout of an earlier ChromIQ.")
    assert P.i1io_old_layout_button() == "Use the current layout"
    assert "Nothing is changed on disk until you press Generate Chart" in (
        P.i1io_old_layout_help())


def test_a_ticked_old_save_shows_the_margins_its_build_uses(qapp, qtbot):
    """Review S4: on an old save (rule 0) "Use instrument margins" shows 4.3.88's
    numbers (the row plus what the chart's options need, the floor its build lays it
    out on), not the row copied, which that build would ignore."""
    from ui.dialogs.layout_options_panel import LayoutOptionsPanel
    from workflow.i1io.chart import follow_margins_mm, MARGIN_RULE_KEY
    from workflow.layout_engine.page_frame import landscape_margins_of_upright
    p = LayoutOptionsPanel(with_selectors=True)
    qtbot.addWidget(p)
    p.set_threshold_lookup(lambda inst, paper: (
        {"T": 16.0, "R": 12.0, "B": 15.0, "L": 21.0} if inst == "IO2" else None))
    p.show()
    _io2(p)
    p.i1io_shape.setCurrentIndex(p.i1io_shape.findData("hex"))
    p.i1io_shape.activated.emit(p.i1io_shape.currentIndex())
    p.set_recipe(replace(p.get_recipe(), i1io_rules=0))
    qapp.processEvents()
    p.use_instr_margins.setChecked(True)
    qapp.processEvents()
    kw = {**p.get_recipe().build_kwargs(), "instrument": "IO2"}
    assert kw.get(MARGIN_RULE_KEY, 0) == 0
    want = landscape_margins_of_upright(follow_margins_mm(
        {**p._i1io_floor_kwargs(), MARGIN_RULE_KEY: 1}))
    got = [p.margins[k].value() for k in "trbl"]
    assert got == pytest.approx(list(want), abs=0.051)
    assert got != [16.0, 12.0, 15.0, 21.0]        # not the row as it is
