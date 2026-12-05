"""THE i1iO's DEFAULT "B" PUTS THE NAME LINE WHERE 4.3.83 PUT IT (Requirement 2 with
Knut's answer 6, 2026-12-01).

On a chart laid out by Knut's rules (rule 1) the line with the chart's name is the Sheet
text: B is the distance from the page's bottom edge to its text. 4.3.83 set that line's
middle 11 mm in from the edge (`table_facts.TEXT_LINE_INSET_MM`, `chart.text_line_x`).
The i1iO's default B is the one that gives exactly that place back, and the bottom
margin's floor is the LARGER of the floor the edge has anyway and the line's own, so a
line that fits inside today's floor never raises it (step 5 found a larger B raising
the margin and moving every strip: the floor took the line's metric depth twice).

The chart-level proof (a default square chart begun now is 4.3.83's, pixel for pixel)
is in tests/test_i1io_panel_is_landscape.py.
"""
from __future__ import annotations

import pytest

from workflow.i1io import chart as C
from workflow.i1io import table_facts as F

DEFAULT_STYLE = C.SheetTextStyle(family="JetBrains Mono", bold=True)


@pytest.mark.parametrize("style", [None, DEFAULT_STYLE])
@pytest.mark.parametrize("w", [210.0, 215.9, 297.0])
def test_the_default_b_gives_4383_s_line_to_the_last_bit(style, w):
    # every DPI the app builds at: the line's depth is measured once, for every chart
    for dpi in (150, 300, 600, 1200):
        assert C.sheet_text_line_x(w, dpi, style, C.DEFAULT_SHEET_TEXT_B_MM) \
            == C.text_line_x(w)


def test_the_default_b_is_in_the_b_box_s_own_step():
    # the B box has one decimal; the default must be a value it can hold
    assert round(C.DEFAULT_SHEET_TEXT_B_MM, 1) == C.DEFAULT_SHEET_TEXT_B_MM
    assert C.DEFAULT_SHEET_TEXT_B_MM == pytest.approx(
        F.TEXT_LINE_INSET_MM.value - C.sheet_text_half_depth_mm(DEFAULT_STYLE))


def test_the_converted_and_default_recipes_carry_that_b():
    """The i1iO's default recipe, as the panel shows it (in the landscape sheet's
    words), holds the default B: a chart begun now is not "modified" against it."""
    from workflow.layout_engine import page_frame
    from workflow.layout_engine.presets import default_recipe
    assert page_frame.CONVERTED_B_MM == C.DEFAULT_SHEET_TEXT_B_MM
    for paper in ("A4", "Letter"):
        r = page_frame.recipe_to_landscape(default_recipe("IO2", paper))
        assert r.text_edge_mm == C.DEFAULT_SHEET_TEXT_B_MM


def test_the_text_never_crosses_b():
    # the half depth is the real one rounded UP, so the text stands at B or further in
    s = C._DEPTH_DPI / 25.4
    for style in (None, DEFAULT_STYLE, C.SheetTextStyle(family="Inter", size_mm=6.0)):
        real = max(C._cap_mm(f, s) / 2.0 + f.getmetrics()[1] / s
                   for f in C._line_fonts(C._DEPTH_DPI, style))
        assert real <= C.sheet_text_half_depth_mm(style) < real + 0.1


def test_the_default_line_fits_inside_today_s_floor():
    """At the default B the line, its reach towards the patches and 1 mm of air end
    inside the 15 mm the bottom edge keeps anyway, so the floor stays 15 mm."""
    floor = C.sheet_text_floor_mm({"sheet_text_bottom_mm": C.DEFAULT_SHEET_TEXT_B_MM})
    assert floor <= F.DEFAULT_SIDE_MM.value


def _least(rules, b, hexed=False):
    from workflow.i1io import left_layout
    from workflow.layout_engine.page_frame import recipe_to_landscape
    from workflow.layout_engine.presets import default_recipe
    from dataclasses import replace
    r = recipe_to_landscape(default_recipe("IO2", "A4"))
    r = replace(r, strip_label_side="left", i1io_rules=rules, text_edge_mm=b,
                i1io_hex=hexed)
    kw = r.build_kwargs()
    kw["instrument"] = "IO2"
    return C.least_margins_mm(left_layout.upright_kwargs(kw))


def test_the_floor_is_the_larger_of_the_two_not_their_sum(monkeypatch):
    """B raises the bottom margin's floor only when the line no longer fits inside
    it: the default B leaves a square chart's floor where 4.3.83 had it; a B of
    12 mm needs more room and gets it."""
    from workflow.i1io import support
    # put back after the test: left latched on, the i1iO Beta leaked into
    # later files of the worker (test_k45_presets_are_certified_from_profile_gamut)
    monkeypatch.setattr(support, "_latched", True)
    old = _least(0, 4.0)
    assert _least(1, C.DEFAULT_SHEET_TEXT_B_MM) == old
    far = _least(1, 12.0)
    # upright right = landscape bottom
    assert far[1] == pytest.approx(C.sheet_text_floor_mm({"sheet_text_bottom_mm": 12.0}))
    assert far[1] > old[1]
