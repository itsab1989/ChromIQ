"""What the panel says about an i1iO chart's clip border (4.3.131, facts review 3, B1).

An i1iO sheet lies landscape, but its clip border is worked out on an upright page.
Two texts named the upright page's edges:

* the live note of "Text distance from edge" spoke of "the row indicator labels down the
  left" and "Sides"; on the sheet these are the patch numbers along the TOP edge;
* "Clip area" showed the border along the BOTTOM as 16 × 289 mm, standing on end.
"""
from __future__ import annotations

import re

import pytest

from tests.test_i1io_clip_area_is_shown import (  # noqa: F401  (fixtures)
    _band_on, _to, i1io_on, panel)


def _side(panel, side):
    panel.clip_side.setCurrentIndex(panel.clip_side.findData(side))


def _numbers_top_mm(panel):
    from workflow.i1io import left_layout
    kw = panel.get_recipe().build_kwargs()
    return left_layout.furniture_of(kw, 300)["number_band"][1]


@pytest.mark.parametrize("side", ["top", "bottom"])
def test_the_clip_area_lies_as_the_sheet_does(panel, qapp, side):  # noqa: F811
    _to(panel, "IO2")
    _band_on(panel)
    _side(panel, side)
    qapp.processEvents()
    panel._refresh_clip_preview()
    w, h, wp, hp = (int(n) for n in
                    re.findall(r"\d+", panel.clip_dims_label.text())[:4])
    assert w > h and wp > hp, panel.clip_dims_label.text()


def test_the_note_names_the_top_edge_and_T(panel, qapp):  # noqa: F811
    _to(panel, "IO2")
    _band_on(panel)
    _side(panel, "top")
    panel.text_edge_top.setValue(4.0)
    qapp.processEvents()
    note = panel._text_edge_clip_note_text()
    assert "“T” is set to 4.0 mm" in note and "along the top" in note
    assert "down the left" not in note and "“Sides”" not in note
    said = float(re.search(r"at least ([\d.]+) mm", note).group(1))
    assert _numbers_top_mm(panel) >= said - 0.05


def test_what_the_note_says_about_T_and_the_top_margin_is_true(panel, qapp):  # noqa: F811
    from workflow.i1io import left_layout
    _to(panel, "IO2")
    _band_on(panel)
    _side(panel, "top")
    panel.text_edge_top.setValue(9.0)
    before = _numbers_top_mm(panel)
    panel.text_edge_top.setValue(14.0)
    assert _numbers_top_mm(panel) == pytest.approx(before)
    f = left_layout.furniture_of(panel.get_recipe().build_kwargs(), 300)
    assert f["clip_content"][1] == pytest.approx(14.0)
    panel.margins["t"].setValue(panel.margins["t"].value() + 12.0)
    assert _numbers_top_mm(panel) > before + 2.0


def test_a_border_along_the_bottom_says_nothing_about_the_top(panel, qapp):  # noqa: F811
    _to(panel, "IO2")
    _band_on(panel)
    _side(panel, "bottom")
    qapp.processEvents()
    assert panel._text_edge_clip_note_text() == ""
