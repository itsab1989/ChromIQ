"""ChromIQ chooses a Guided chart's margins itself, so the preview may not mark
them red only because the shipped row of Preferences > Instrument Limits, which
Guided does not use, asks for more than the instrument needs (review of
2026-12-27: every CR30 and SpectroScan sheet, 6 of 9 of the i1Pro 3 Plus and 3 of
9 of the i1Pro were red). What is a real problem stays red, and a number a person
changed in Preferences counts. docs/dev_margin_inspector.md.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core.settings import (AppSettings, default_margin_thresholds,  # noqa: E402
                           minimums_of_a_guided_chart)


def _need(key, **own):
    got = minimums_of_a_guided_chart(
        key, {**default_margin_thresholds()[key], **own})
    return tuple(got[k] for k in "LRTB")


@pytest.mark.parametrize("key, want", [
    ("i1Pro|Letter Portrait", (26, 9, 22, 9)),
    ("i1Pro|A4 Portrait", (26, 9, 22, 19)),       # 19: the ruler's 240 mm
    ("i1Pro|Legal Portrait", (9, 9, 22, 9)),
    ("i1Pro 3+|A4 Portrait", (26, 6, 33, 9)),
    ("i1Pro 3+|Legal Portrait", (6, 6, 33, 9)),
    ("CR30|A4 Portrait", (13, 5, 13, 5)),
    ("SpectroScan|A4 Portrait", (11, 6, 10, 6)),
    ("ColorMunki|A4 Portrait", (6, 6, 33, 10)),   # the knobs (#151)
])
def test_what_the_instrument_needs(key, want):
    assert _need(key) == want


def test_no_minimum_is_ever_raised_and_the_table_is_not_touched():
    table = default_margin_thresholds()
    for key, row in table.items():
        got = minimums_of_a_guided_chart(key, row)
        assert all(got[k] <= row[k] for k in "LRTB"), key
    assert table == default_margin_thresholds()


def test_a_number_a_person_changed_stays_edge_by_edge():
    assert _need("i1Pro|Letter Portrait", T=36.0) == (26, 9, 36, 9)
    assert _need("i1Pro|Letter Portrait", T=12.0) == (26, 9, 12, 9)
    assert _need("CR30|A4 Portrait", L=20) == (20, 5, 13, 5)


# --------------------------------------------------------------- the real tab

_SET_HERE = ("custom_output_path", "margin_thresholds", "margin_violation_notify",
             "margin_inspector_show", "i1pro_default_preset")


@pytest.fixture
def tab(qapp, tmp_path):
    from core.argyll_runner import ArgyllRunner
    from core.file_manager import FileManager
    from ui.tabs.tab_chart import TabChart
    s = AppSettings()
    # the store is shared with the other tests of this worker
    held = {k: s.get(k) for k in _SET_HERE}
    s.set("custom_output_path", str(tmp_path / "out"))
    s.set("margin_thresholds", "")
    s.set("margin_violation_notify", True)
    s.set("margin_inspector_show", True)
    s.set("i1pro_default_preset", "m10_a0.95")
    t = TabChart(ArgyllRunner(s), FileManager(s), s)
    t._guided_btn.click()
    yield t
    t.deleteLater()
    for k, v in held.items():
        s.set(k, v)


def _show(t, d: Path, instrument, paper, *, noclip=False, nolimit=False,
          hexagon=False):
    """Guided's own chart of a full page, shown in the frame."""
    from tests._strip_letter_overlap import write_black_ti1
    from workflow.chart_creator import ChartCreator, engine_build_kwargs
    from workflow.layout_engine import chart, geometry, instruments, papers

    class Rec:
        _engine_build_kwargs = staticmethod(engine_build_kwargs)
        _embed_layout_geometry = ChartCreator._embed_layout_geometry

    for combo, data in ((t._instr_combo, instrument), (t._paper_combo, paper)):
        assert combo.findData(data) >= 0
        combo.setCurrentIndex(combo.findData(data))
    t._lb_check.setChecked(noclip)
    t._nsl_check.setChecked(nolimit)
    t._dd_check.setChecked(hexagon)      # "Hexagon patches" on these two
    cp = t._collect_guided()
    kw = engine_build_kwargs(cp)
    n = geometry.patches_per_sheet(
        instruments.geom_from_build_kwargs(kw), *papers.piece_mm_of(kw))
    d.mkdir(parents=True, exist_ok=True)
    res = chart.build_chart(write_black_ti1(d / "c.ti1", n), d / "c",
                            **dict(kw, seed=5, dpi=200))
    Rec()._embed_layout_geometry(d, "c", res, cp)
    t._set_margin_chart(sorted(d.glob("c*.tif")), d / "c.ti2")
    return _frame(t)


def _frame(t):
    p = t._margin_panel
    return (p._status.text(), {e: p._thr_labels[e].text() for e in "LRTB"},
            {e: p._thr_labels[e].toolTip() for e in "LRTB"})


@pytest.mark.parametrize("instrument, paper, edges", [
    ("i1", "Letter", "T"), ("i1", "A4R", "T"), ("p3", "A4", "LRT"),
    ("p3", "594x420", "LR"), ("CR30", "A4", "LRB"), ("CR30", "Legal", "LRB"),
    ("SS", "A4", "L")])
def test_a_fresh_guided_chart_is_not_red(tab, tmp_path, instrument, paper,
                                         edges):
    said, _mins, tips = _show(tab, tmp_path / "c", instrument, paper)
    assert "below the" not in said, said
    # the number says why it is not the one in Preferences, and only there
    assert {e for e in "LRTB" if tips[e]} == set(edges)


@pytest.mark.parametrize("instrument", ["CR30", "SS"])
def test_nor_one_of_hexagons(tab, tmp_path, instrument):
    said, _mins, _tips = _show(tab, tmp_path / "c", instrument, "A4",
                               hexagon=True)
    assert "below the" not in said, said


@pytest.mark.parametrize("instrument, paper, kw, preset, edge", [
    ("i1", "A4", {"noclip": True}, "m10_a0.95", "Left"),   # the board's clip
    ("p3", "A4", {"noclip": True}, "m10_a0.95", "Left"),
    ("i1", "A4", {"nolimit": True}, "m10_a0.95", "Bottom"),   # over the ruler
    ("i1", "A4R", {}, "m6_a1.0", "Right"),   # the optics at 6 mm of the edge
])
def test_a_real_problem_stays_red(tab, tmp_path, instrument, paper, kw, preset,
                                  edge):
    tab._settings.set("i1pro_default_preset", preset)
    said, _mins, _tips = _show(tab, tmp_path / "c", instrument, paper, **kw)
    assert f"{edge} margin" in said and "below the" in said, said


def test_a_persons_own_limit_still_warns(tab, tmp_path):
    table = default_margin_thresholds()
    table["i1Pro|Letter Portrait"]["T"] = 36
    tab._settings.set_margin_thresholds(table)
    said, mins, tips = _show(tab, tmp_path / "c", "i1", "Letter")
    assert "Top margin" in said and mins["T"].startswith("36")
    assert not tips["T"]


@pytest.mark.parametrize("record", [
    {"margins_chosen_by_user": None, "use_instrument_margins": True},
    {"margins_chosen_by_user": True, "use_instrument_margins": True}])
def test_a_chart_that_is_not_guideds_keeps_the_table(tab, tmp_path, record):
    """MANUAL with "Use instrument margins", presets and older charts."""
    _show(tab, tmp_path / "c", "i1", "Letter")
    side = tmp_path / "c" / "c.channels.json"
    doc = json.loads(side.read_text(encoding="utf-8"))
    doc["layout"].pop("margins_chosen_by_user")
    if record["margins_chosen_by_user"] is not None:
        doc["layout"]["margins_chosen_by_user"] = True
    doc["layout"]["recipe"]["use_instrument_margins"] = True
    side.write_text(json.dumps(doc), encoding="utf-8")
    tab._update_margin_inspector()
    said, mins, tips = _frame(tab)
    assert "Top margin" in said and mins["T"].startswith("38")
    assert not any(tips.values())


def test_going_to_manual_and_back_does_not_change_the_verdict(tab, tmp_path):
    before = _show(tab, tmp_path / "c", "i1", "Letter")
    tab._manual_btn.click()
    tab._update_margin_inspector()
    assert _frame(tab) == before
    tab._guided_btn.click()
    tab._update_margin_inspector()
    assert _frame(tab) == before


def test_both_help_texts_say_it(tab):
    import inspect

    from ui.dialogs.settings_dialog import SettingsDialog
    from ui.margin_inspector_panel import guided_minimums_note
    assert guided_minimums_note() in tab._margin_panel._panel_tip._body
    assert "guided_minimums_note()" in inspect.getsource(
        SettingsDialog._build_margin_thresholds_tab)
