"""A NEW i1iO CHART NEVER PRINTS ITS NAME LINE ON PATCHES (safety review 2026-12-02, SHOULD;
coordinator decision, mirroring the parked B1 rule).

Under rule 1 the line with the chart's name stands "B" from the page's bottom edge whatever
the bottom margin. With the bottom margin lowered below it, or "B" far in, its ink would
land on the last strip's patches and the table would read the wrong colour. It is left off
instead (`chart.name_line_over_patches_mm`), the side file records why
(``text_line.left_off``), and the build's log and Create Chart's "Measured from Preview"
say so in one plain line (`_I1IO_LINE_LEFT_OFF_ON_PATCHES`), with how to bring it back.
An old save (rule 0) and every other instrument are untouched.
"""
from __future__ import annotations

import json

import pytest

import test_i1io_landscape_table_safety_sweep as S


@pytest.fixture(autouse=True)
def _on():
    from workflow.i1io import support
    was = support.i1io_enabled()
    support.set_enabled_for_this_process(True)
    yield
    support.set_enabled_for_this_process(was)


LOWERED = {"margin_top": 8.0, "margin_right": 12.0, "margin_bottom": 8.0,
           "margin_left": 12.0}


def _said():
    from core.i18n import tr
    from workflow import measurement_messages as mm
    return tr(mm._I1IO_LINE_LEFT_OFF_ON_PATCHES)


def _line(run) -> dict:
    ti2 = run.chart_ti2
    sheet = json.loads(ti2.with_name(ti2.name[:-4] + ".i1io.json").read_text(
        encoding="utf-8"))
    return sheet["pages"][0].get("text_line") or {}


@pytest.mark.parametrize("fields", [LOWERED, {**LOWERED, "i1io_crosses": False},
                                    {**LOWERED, "i1io_hex": True},
                                    {"text_edge_mm": 20.0}],
                         ids=["square", "no_marks", "hex", "B_far_in"])
def test_a_line_that_would_print_on_patches_is_left_off_and_said(fields, tmp_path):
    run, _c, res = S._build(tmp_path, "lo", S._new_recipe("A4", fields), 1)
    line = _line(run)
    assert line.get("left_off") == "on_patches" and not line.get("text"), line
    assert _said() in res.warnings
    from workflow import measurement_messages as mm
    from core.i18n import tr
    # one notice for it, not the general "no free paper" lines as well
    for other in (mm._I1IO_LINE_LEFT_OFF, mm._I1IO_LINE_LEFT_OFF_BAND,
                  mm._I1IO_LINE_LEFT_OFF_SMALL):
        assert tr(other) not in res.warnings


def test_the_default_new_chart_keeps_its_line(tmp_path):
    run, _c, res = S._build(tmp_path, "keep", S._new_recipe("A4", {}), 1)
    line = _line(run)
    assert line.get("text") and "left_off" not in line
    assert _said() not in res.warnings


def test_the_rule_decides_by_the_ink_against_the_patches():
    """The measure itself: 0 when the line's ink stays short of the last strip, the
    overlap in mm when it reaches it."""
    from workflow.i1io import chart as C
    plan = {"text": "x", "line_x": 200.0, "text_size_px": 0, "parts": [],
            "wordmark": None}
    reach = C.sheet_text_reach_up_mm(None)
    calls = []

    def patches(right):
        def f(*_a, **_k):
            calls.append(right)
            return [(0, 0, 0, 10.0, 10.0, right, 20.0)]
        return f
    real = C.page_patches
    try:
        C.page_patches = patches(200.0 - reach - 0.01)
        assert C.name_line_over_patches_mm(None, None, 210, 297, 0, plan, 300) == 0.0
        C.page_patches = patches(200.0 - reach + 0.5)
        assert C.name_line_over_patches_mm(None, None, 210, 297, 0, plan, 300) == \
            pytest.approx(0.5)
    finally:
        C.page_patches = real
    assert calls


def _full_page(kw) -> int:
    from workflow.layout_engine import geometry, instruments, papers
    geom = instruments.geom_from_build_kwargs(kw)
    w, h = papers.dimensions_mm(kw["paper"])
    return int(geometry.patches_per_sheet(geom, w, h))


def test_create_charts_notice_says_it(tmp_path):
    """Create Chart's "Measured from Preview" (`preview_checks`) carries the same line,
    while the person is still moving the boxes."""
    from dataclasses import replace

    import _i1io_baseline as base
    from workflow.chart_creator import ChartParams
    from workflow.i1io import chart as C
    recipe = replace(S._new_recipe("A4", LOWERED), dpi=S.DPI, seed=3)
    params = ChartParams(instrument="IO2", paper=recipe.paper, is_manual=True,
                         tiff_dpi=S.DPI, layout_recipe=recipe,
                         chart_date="2026-01-01", target_name="lo")
    kw = base._creator()._engine_kwargs(params)
    kw["area_target_count"] = _full_page(kw)      # the last strip reaches the line
    kw["project"] = "lo"
    _shift, warns = C.preview_checks(kw)
    assert _said() in warns
    recipe = replace(S._new_recipe("A4", {}), dpi=S.DPI, seed=3)
    params = replace(params, layout_recipe=recipe)
    kw = base._creator()._engine_kwargs(params)
    kw["area_target_count"] = _full_page(kw)
    _shift, warns = C.preview_checks(kw)
    assert _said() not in warns


def test_an_old_save_is_untouched(tmp_path):
    """Rule 0 (a save from 4.3.83 and before): no line placed by "B", so this rule never
    applies; its line goes where it always went."""
    recipe = S._panel_form(S._new_recipe("A4", {}), rules=0)
    run, _c, res = S._build(tmp_path, "old", recipe, 1)
    line = _line(run)
    assert "left_off" not in line and line.get("text")
    assert _said() not in res.warnings
