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
    assert panel.get_recipe().i1io_rules == 1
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
    assert r.i1io_rules == 1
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
    assert panel.get_recipe().i1io_rules == 1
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
