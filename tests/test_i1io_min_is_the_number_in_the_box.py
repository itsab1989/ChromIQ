"""THE "min" COLUMN QUOTES THE NUMBER IN THE BOX (Basti, 2026-12-02: "use the number in the
box"; open since the 4.3.86 review).

On a new (rule-1) i1iO chart "Measured from Preview" showed a "min" column and a warning such
as "Bottom margin 16.5 mm is below the 18.8 mm an i1iO chart normally uses", while Create
Chart's Bottom box (and Preferences > Instrument Limits > the i1iO row) said 15. The minimum
was `least_margins_mm` of the chart's recipe, which counts B (the name line's distance) and
the label size; since 4.3.87 those never move a margin box. Now a rule-1 chart is judged
against `workflow.i1io.chart.box_margins_mm`: the i1iO row plus what the chart's options
need, with the text controls at a fresh chart's values, exactly what the boxes show.
Display only: nothing here changes a box, a chart or what the table reads.
"""
from __future__ import annotations

import json
import os
from dataclasses import replace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tests.test_i1io_instrument_limits_panel import (  # noqa: E402
    _panel, _store_row, chart_tab, i1io_on)  # noqa: F401


def _write_chart(tmp_path, rec, name="c"):
    """A displayed chart's files as the inspector reads them: its .ti2 path and the
    channels.json recording its recipe."""
    d = tmp_path / name
    d.mkdir()
    ti2 = d / "c.ti2"
    ti2.write_text("", encoding="utf-8")
    (d / "c.channels.json").write_text(json.dumps(
        {"layout": {"engine": "chromiq", "recipe": rec.to_dict()}}), encoding="utf-8")
    return ti2


def _min_landscape(tab, ti2):
    from workflow.layout_engine.page_frame import landscape_margins_of_upright
    tab._margin_ti2 = ti2
    up = tab._i1io_chart_minimums(True, (0.0, 0.0, 0.0, 0.0))
    return tuple(round(v, 2) for v in landscape_margins_of_upright(up))


def _boxes(panel):
    return tuple(round(panel.margins[k].value(), 2) for k in ("t", "r", "b", "l"))


@pytest.mark.parametrize("change", [
    {},                                    # a default chart
    {"text_edge_mm": 12.0},                # B 12: 4.3.87 said Bottom 18.8
    {"indicator_size_mm": 7.0},            # big labels: 4.3.87 said Top 18, Left 23.4
    {"text_edge_mm": 12.0, "indicator_size_mm": 7.0},
])
def test_the_min_is_what_the_boxes_show(chart_tab, tmp_path, change):
    # The min is asked for only with "Use instrument margins" ON since Basti's
    # ruling of 2026-12-05 (Q2): with it off the chart is judged against its own
    # margins. ON, the boxes show the row, Knut's values since Q5.
    tab, _s = chart_tab
    panel = _panel(tab)
    panel.use_instr_margins.setChecked(True)
    rec = panel.get_recipe()
    assert rec.i1io_rules == 2   # rule 2 since Knut's check of 4.3.90
    rec = replace(rec, **change)
    got = _min_landscape(tab, _write_chart(tmp_path, rec))
    assert got == (10.0, 12.0, 7.5, 21.0) == _boxes(panel)


def test_the_min_follows_a_lowered_i1io_row_as_the_ticked_box_does(chart_tab, tmp_path):
    tab, s = chart_tab
    _store_row(s, R=9.0, B=10.0)
    panel = _panel(tab)
    panel.use_instr_margins.setChecked(True)
    rec = replace(panel.get_recipe(), text_edge_mm=12.0)
    got = _min_landscape(tab, _write_chart(tmp_path, rec))
    assert got == _boxes(panel) == (10.0, 9.0, 10.0, 21.0)


def test_an_old_save_keeps_its_4383_minimum(chart_tab, tmp_path):
    """Rule 0 (every save up to 4.3.84) is judged as before: the build's own floor."""
    from workflow.i1io import chart as C
    from workflow.layout_engine.presets import LayoutRecipe
    tab, _s = chart_tab
    rec = LayoutRecipe(instrument="IO2", paper="A4", text_edge_mm=12.0)
    assert C.margin_rule_of(rec.build_kwargs()) == 0
    tab._margin_ti2 = _write_chart(tmp_path, rec)
    want = C.least_margins_mm({**rec.build_kwargs(), "instrument": "IO2",
                               "i1io_crosses": True, C.CLIP_KEY: False})
    assert tab._i1io_chart_minimums(True, (0.0,) * 4) == pytest.approx(want)


def test_the_box_and_the_min_share_one_rule():
    """`LayoutOptionsPanel._i1io_margin_inputs_only` is `chart.margin_inputs_only`: the
    boxes and the min column cannot drift apart again."""
    import inspect
    from ui.dialogs.layout_options_panel import LayoutOptionsPanel
    src = inspect.getsource(LayoutOptionsPanel._i1io_margin_inputs_only)
    assert "margin_inputs_only(kw)" in src
