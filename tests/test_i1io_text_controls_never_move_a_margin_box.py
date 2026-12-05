"""THE TEXT CONTROLS NEVER MOVE A MARGIN BOX ON A NEW i1iO CHART (the 4.3.86 on-screen test,
2026-12-02, findings 1, 2 and 8).

Basti and Knut: the margins are what the person types, in both directions; T, B and Sides
are text distances that never change a margin box by themselves; the label size only sizes
the labels (a warning says when they crowd). In 4.3.86 the panel let a margin box that
stood at "the i1iO's own value" follow that value, and the value was worked out WITH the
text controls:

* finding 1: B 7.3 -> 12 rewrote Bottom 15 -> 18.8, and it stayed there when B went back;
* finding 2: label size 8 -> 20 rewrote Top and Left (18, 23.4), and back at 8 pt they
  read 15 and 18.4, below the defaults;
* finding 8: after a label size, markers and a clip border came and went, the boxes no
  longer stood at the i1iO's own values, so Hexagonal -> Letter -> Square kept the
  honeycomb's margins.

What a fresh chart's shape, paper, aiming marks and clip border need still moves a box
nobody typed (`LayoutOptionsPanel._i1io_margin_inputs_only`).
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

DEFAULT = {"t": 16.0, "r": 12.0, "b": 15.0, "l": 21.0}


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
    _pick(p.instr, "IO2")
    return p


def _pick(combo, data):
    i = combo.findData(data)
    assert i >= 0, data
    combo.setCurrentIndex(i)
    combo.activated.emit(i)


def _boxes(p):
    return {k: round(b.value(), 2) for k, b in p.margins.items()}


def test_a_new_i1io_chart_starts_at_its_own_margins(panel):
    assert panel.get_recipe().i1io_rules == 2   # rule 2 since Knut's check of 4.3.90
    assert _boxes(panel) == DEFAULT


@pytest.mark.parametrize("box, values", [
    ("text_edge", (12.0, 20.0, 0.5, 7.3)),          # B (finding 1)
    ("text_edge_top", (2.0, 25.0, 10.0)),           # T
    ("text_edge_clip", (0.0, 15.0, 4.0)),           # Sides
])
def test_t_b_and_sides_never_move_a_margin_box(panel, box, values):
    for v in values:
        getattr(panel, box).setValue(v)
        assert _boxes(panel) == DEFAULT, (box, v)


def test_b_back_and_forth_keeps_the_bottom_margin_and_the_strips(panel):
    """Finding 1 exactly: B 7.3 -> 12 -> 7.3; the Bottom box stays 15 and the recipe asks
    for the margins the person sees."""
    panel.text_edge.setValue(12.0)
    assert panel.margins["b"].value() == pytest.approx(15.0)
    panel.text_edge.setValue(7.3)
    r = panel.get_recipe()
    assert (r.margin_top, r.margin_right, r.margin_bottom, r.margin_left) == (
        16.0, 12.0, 15.0, 21.0)


@pytest.mark.parametrize("size", (20.0, 8.0, 14.0, 0.0))
def test_the_label_size_never_moves_a_margin_box(panel, size):
    """Finding 2: 8 -> 20 -> 8 pt (and auto) leaves the four boxes as they were."""
    for v in (8.0, 20.0, size):
        panel.indicator_size.setValue(v)
        assert _boxes(panel) == DEFAULT, v


def test_the_label_style_and_the_helper_markers_never_move_a_margin_box(panel):
    panel.ind_bold.setChecked(True)
    panel.ind_italic.setChecked(True)
    _pick(panel.underline_mode, panel.underline_mode.itemData(
        panel.underline_mode.count() - 1))
    panel.helper_markers_cb.setChecked(True)
    panel.chart_text_size.setValue(30.0)
    assert _boxes(panel) == DEFAULT


def test_a_typed_margin_is_kept_through_the_text_controls(panel):
    panel.margins["b"].setValue(9.0)
    panel.margins["t"].setValue(30.0)
    panel.text_edge.setValue(14.0)
    panel.indicator_size.setValue(20.0)
    assert _boxes(panel) == {"t": 30.0, "r": 12.0, "b": 9.0, "l": 21.0}


def test_square_after_a_honeycomb_gets_the_fresh_square_margins(panel):
    """Finding 8, the test drive's own steps: honeycomb, clip border + markers + 14 pt
    and back (8 pt), Letter, Square: the square margins of a fresh Letter chart.

    P7 of Knut's test of 4.3.91 (K6b): with "Use instrument margins" off a change
    of shape never moves a margin box, so the honeycomb keeps them too."""
    _pick(panel.i1io_shape, "hex")
    hexed = _boxes(panel)
    assert hexed == DEFAULT
    _pick(panel.clip_enable, "on")
    panel.clip_width.setValue(14.0)
    panel.helper_markers_cb.setChecked(True)
    panel.indicator_size.setValue(14.0)
    _pick(panel.clip_enable, "off")
    panel.helper_markers_cb.setChecked(False)
    panel.indicator_size.setValue(8.0)
    assert _boxes(panel) == hexed
    _pick(panel.paper, "Letter")
    _pick(panel.i1io_shape, "square")
    assert _boxes(panel) == DEFAULT


def test_the_clip_border_moves_no_box_either(panel):
    """Knut, 2026-12-03 (point 9): the clip border, too, never moves a margin box
    on a chart of today's rules (the build reserves the wider of Top and the band)."""
    _pick(panel.clip_enable, "on")
    assert _boxes(panel) == DEFAULT
    _pick(panel.clip_enable, "off")
    assert _boxes(panel) == DEFAULT


def test_an_old_save_keeps_4383s_floor(panel):
    """Rule 0 is untouched: the floor still follows its text controls as in 4.3.83."""
    from workflow.i1io.chart import MARGIN_RULE_KEY
    kw = {**panel.get_recipe().build_kwargs(), MARGIN_RULE_KEY: 0,
          "text_edge": 20.0}
    assert panel._i1io_margin_inputs_only(kw) is kw
