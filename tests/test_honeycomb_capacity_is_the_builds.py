# SPDX-License-Identifier: AGPL-3.0-or-later
"""An i1iO honeycomb in "Prioritise chart area": "Auto" and the last-page hint
count what the build makes (the 4.3.91 showcase chart, 2026-12-04).

The chart: A4, Hexagonal, By patch width with a 5.6 mm minimum, margins
7 / 4 / 4 / 7.5, T / B / Sides 4, strip letters 8 mm. "Auto" filled 513 patches,
and a built 1960-patch page was told "space for about 92 more patches ... the
page holds about 513": without a patch count the honeycomb's size was left
open and the engine's generic area fit measured square patches.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_knut_4390_check as K  # noqa: E402


@pytest.fixture
def io_on():
    from workflow.i1io import support
    before = support._latched
    support.set_enabled_for_this_process(True)
    try:
        yield
    finally:
        support._latched = before


def _showcase(**kw):
    return K._knut_recipe(area_min_patch_mm=5.6, margin_top=7.0,
                          margin_right=4.0, margin_bottom=4.0, margin_left=7.5,
                          text_edge_top_mm=4.0, text_edge_mm=4.0,
                          text_edge_clip_mm=4.0, indicator_size_mm=8.0, **kw)


def _auto(r) -> int:
    """What "Auto" fills: the tab's live-recipe capacity (`_recipe_capacity`),
    which asks the engine as `ChartCreator._engine_total_patches` does."""
    from ui.tabs.tab_chart import TabChart
    me = SimpleNamespace(_manual_layout_panel=SimpleNamespace(get_recipe=lambda: r))
    return TabChart._recipe_capacity(me)


def _build(tmp_path, r, n):
    from workflow.layout_engine.chart import build_from_recipe
    out = tmp_path / f"n{n}"
    out.mkdir(parents=True, exist_ok=True)
    build_from_recipe(K._ti1(out, n), out / "chart", r)
    (out / "chart.channels.json").write_text(json.dumps(
        {"layout": {"engine": "chromiq", "recipe": r.to_dict()}}),
        encoding="utf-8")
    side = json.loads((out / "chart.i1io.json").read_text(encoding="utf-8"))
    return out / "chart.ti2", side


def test_auto_is_what_one_page_of_the_build_holds(io_on, tmp_path):
    r = _showcase()
    n = _auto(r)
    assert n is not None and n > 1900, n           # was 513
    _ti2, side = _build(tmp_path, r, n)
    assert side["page_count"] == 1
    _ti2, side = _build(tmp_path, r, n + 1)
    assert side["page_count"] == 2


@pytest.mark.parametrize("n", [1960, 2000])
def test_a_full_honeycomb_page_is_not_told_it_has_room(io_on, tmp_path, n):
    from ui.tabs.tab_chart import TabChart
    r = _showcase()
    ti2, side = _build(tmp_path, r, n)
    assert side["page_count"] == 1
    me = SimpleNamespace(_PARTIAL_PAGE_MIN_FILL=TabChart._PARTIAL_PAGE_MIN_FILL,
                         _recipe_rebuilds_its_own_sheet=lambda _p: True)
    assert TabChart._partial_last_page_blank(me, ti2) is None
    # the page holds what was built on it, never the 513 of square patches
    assert TabChart._last_page_capacity(me, ti2) == n


def test_the_message_counts_the_built_page_on_two_pages(io_on, tmp_path):
    from ui.tabs.tab_chart import TabChart
    r = _showcase()
    per = _auto(r)
    n = per + per * 3 // 4
    ti2, side = _build(tmp_path, r, n)
    assert side["page_count"] == 2
    me = SimpleNamespace(_PARTIAL_PAGE_MIN_FILL=TabChart._PARTIAL_PAGE_MIN_FILL,
                         _recipe_rebuilds_its_own_sheet=lambda _p: True)
    assert TabChart._last_page_capacity(me, ti2) == per
    blank = TabChart._partial_last_page_blank(me, ti2)
    assert blank == per - (n - per)


def test_a_square_i1io_chart_and_older_rules_are_asked_as_before(io_on):
    from workflow.i1io.chart import honeycomb_fills_area, with_capacity_count
    for r in (_showcase(i1io_hex=False), _showcase(i1io_rules=0),
              _showcase(layout_mode="patch_first")):
        kw = r.build_kwargs()
        assert not honeycomb_fills_area(kw)
        assert with_capacity_count(kw) is kw
    kw = {**_showcase().build_kwargs(), "area_target_count": 7}
    assert with_capacity_count(kw) is kw            # the build's own count
