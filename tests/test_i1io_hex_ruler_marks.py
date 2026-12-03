"""THE RULER MARKS OF AN i1iO HONEYCOMB (Knut, 2026-12-03, point 7: "Printer helper
markers for Top/Bottom should work, but do not. They do not show even if checkbox is ON").

His chart had hexagons. On a honeycomb the patches of neighbouring strips are half a
patch apart along the strips, so marks along the top and bottom could not line up with
them, and the engine draws only the comb that does (`geometry.helper_marker_edges`): the
side marks on the landscape sheet. The panel offered "Top/bottom" anyway, ticked and
live, and nothing was printed. Now it is greyed with its reason on an i1iO honeycomb, as
on every other honeycomb, and "Sides (vertical)" stays live and prints. A square i1iO
chart keeps both.
"""
from __future__ import annotations

import tempfile
from dataclasses import replace
from pathlib import Path

import numpy as np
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
    p.show()
    i = p.instr.findData("IO2")
    p.instr.setCurrentIndex(i)
    p.instr.activated.emit(i)
    return p


def _shape(panel, shape):
    panel.i1io_shape.setCurrentIndex(panel.i1io_shape.findData(shape))
    panel.i1io_shape.activated.emit(panel.i1io_shape.currentIndex())


def test_a_honeycomb_greys_top_bottom_and_keeps_sides(panel):
    _shape(panel, "hex")
    assert panel._i1io_hex_chart()
    panel.helper_markers_cb.setChecked(True)
    panel.set_helper_markers_supported(False, one_axis_only=True)   # what the tab says
    panel._update_helper_marker_rows()
    assert not panel.helper_markers_top_bottom.isEnabled()
    assert "top and bottom" in panel.helper_markers_top_bottom.toolTip()
    assert panel.helper_markers_sides.isEnabled()


def test_a_square_chart_keeps_both(panel):
    _shape(panel, "square")
    assert not panel._i1io_hex_chart()
    panel.helper_markers_cb.setChecked(True)
    panel.set_helper_markers_supported(True)
    panel._update_helper_marker_rows()
    assert panel.helper_markers_top_bottom.isEnabled()
    assert panel.helper_markers_sides.isEnabled()


def _build(hexed, top_bottom, sides):
    import _i1io_baseline as base
    from workflow.layout_engine import chart
    from workflow.layout_engine.page_frame import recipe_to_landscape
    from workflow.layout_engine.presets import default_recipe
    from PIL import Image
    r = recipe_to_landscape(default_recipe("IO2", "A4"))
    r = replace(r, strip_label_side="left", i1io_field_frame=1, i1io_rules=1,
                i1io_hex=hexed or None, helper_markers=True,
                helper_markers_top_bottom=top_bottom, helper_markers_sides=sides)
    kw = {**r.build_kwargs(), "instrument": "IO2", "seed": 3,
          "chart_date": "2026-01-01", "dpi": 100}
    t = Path(tempfile.mkdtemp())
    ti1 = base.write_ti1(t / "c.ti1", 300)
    chart.build_chart(ti1, t / "c", **kw)
    a = np.asarray(Image.open(sorted(t.glob("*.tif"))[0]).convert("L"))
    n = int(6 / (25.4 / 100))
    return {"left": int((a[:, :n] < 120).sum()), "right": int((a[:, -n:] < 120).sum())}


def test_the_side_marks_print_on_a_honeycomb():
    got = _build(True, False, True)
    assert got["left"] > 50 and got["right"] > 50, got
