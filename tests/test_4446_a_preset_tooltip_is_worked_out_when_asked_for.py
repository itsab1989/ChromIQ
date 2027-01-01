"""Filling the preset list laid out all 185 built-in charts for one line of
their tooltips: 0.8 s of every start. Since 4.3.146 a tooltip is worked out
when it is asked for (and the layouts behind them one by one, later). Every
text must stay what it was: what `_builtin_tooltip` says for that preset.
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QEvent, QPoint, Qt  # noqa: E402
from PyQt6.QtGui import QHelpEvent  # noqa: E402
from PyQt6.QtWidgets import QApplication, QToolTip  # noqa: E402

TIP = Qt.ItemDataRole.ToolTipRole


@pytest.fixture
def tab(qapp, tmp_path, monkeypatch):
    from core.argyll_runner import ArgyllRunner
    from core.file_manager import FileManager
    from core.settings import AppSettings
    from ui.tabs import tab_chart as T
    monkeypatch.setattr(T, "_PRESET_GRID_CACHE", {})
    laid_out = []
    line = T.TabChart._preset_grid_line
    monkeypatch.setattr(T.TabChart, "_preset_grid_line", staticmethod(
        lambda p: laid_out.append(p.key) or line(p)))
    s = AppSettings()
    s.set("custom_output_path", str(tmp_path))
    t = T.TabChart(ArgyllRunner(s), FileManager(s), s)
    t.laid_out = laid_out
    yield t
    t.deleteLater()


def _presets(cb):
    """(row, key) of every built-in, the scanner's and the prebuilt ones too."""
    from ui.tabs.tab_chart import _all_builtin_keys
    keys = set(_all_builtin_keys())
    return [(i, cb.itemData(i)) for i in range(cb.count())
            if cb.itemData(i) in keys]


def _all_right(tab):
    from ui.tabs.tab_chart import DISABLED_BUILTIN_PRESET_KEYS
    cb = tab._preset_combo
    rows = _presets(cb)
    assert len(rows) >= 185
    for row, key in rows:
        if key not in DISABLED_BUILTIN_PRESET_KEYS:
            assert cb.itemData(row, TIP) == tab._builtin_tooltip(key), key
    return len(rows)


def test_filling_the_list_lays_nothing_out(tab):
    assert tab.laid_out == []
    tab._populate_preset_combo({"Mine": {}, "Other": {"auto_run": True}})
    assert tab.laid_out == []
    cb = tab._preset_combo
    assert cb.itemData(cb.findData("Mine"), TIP) is None, "never had one"


@pytest.mark.parametrize("lang", ("en", "de", "ja"))
def test_every_text_is_what_it_was(tab, lang):
    from core import i18n
    i18n.set_language(lang)
    try:
        tab._populate_preset_combo({"Mine": {}})
        n = _all_right(tab)
        _all_right(tab)                          # and a second time
        # the list with the paper filter on, and made again after a rename
        from core.curated_presets import PAPER_FILTER_KEY
        tab._settings.set(PAPER_FILTER_KEY, True)
        tab._populate_preset_combo({"Renamed": {}})
        tab._apply_preset_collapse()
        assert _all_right(tab) == n
    finally:
        i18n.set_language("en")


def test_the_pointer_over_a_row_shows_its_text(tab, qapp):
    """The way a user asks: Qt's own tooltip event on the open list."""
    cb = tab._preset_combo
    tab.resize(1200, 900)
    tab.show()
    qapp.processEvents()
    tab.laid_out.clear()
    cb.showPopup()
    qapp.processEvents()
    try:
        view = cb.view()
        row, key = next((r, k) for r, k in _presets(cb)
                        if not view.isRowHidden(r)
                        and "sheet" in tab._builtin_tooltip(k))
        tab.laid_out.clear()
        view.scrollTo(cb.model().index(row, 0))
        at = view.visualRect(cb.model().index(row, 0)).center()
        QApplication.sendEvent(view.viewport(), QHelpEvent(
            QEvent.Type.ToolTip, at, view.viewport().mapToGlobal(at)))
        assert QToolTip.text() == tab._builtin_tooltip(key)
        assert set(tab.laid_out) == {key}, "only the one asked for"
    finally:
        QToolTip.hideText()
        cb.hidePopup()


def test_asking_changes_nothing_else(tab):
    cb = tab._preset_combo
    row, _key = _presets(cb)[0]
    told = []
    cb.model().dataChanged.connect(lambda *a: told.append(a))
    cb.currentIndexChanged.connect(told.append)
    assert cb.itemData(row, TIP)
    assert told == []


def test_the_rest_is_done_one_by_one_later(tab, monkeypatch):
    """So that the window of all presets does not wait for 185 layouts."""
    from ui.tabs import tab_chart as T
    tab._work_out_grid_lines_soon()
    timer = tab._grid_line_timer
    timer.stop()
    tab._work_out_one_grid_line()
    tab._work_out_one_grid_line()
    assert tab.laid_out == [], "a moment of rest first"
    for i in range(1, 4):
        tab._work_out_one_grid_line()
        assert len(tab.laid_out) == i
    for _ in range(400):
        tab._work_out_one_grid_line()
    assert not timer.isActive()
    assert len(T._PRESET_GRID_CACHE) >= 185
    assert T.I1IO_PRESET_KEYS and not T.I1IO_PRESET_KEYS & set(tab.laid_out), "not in the list: their Beta is off"
    tab._work_out_grid_lines_soon()
    assert tab._grid_line_timer is timer, "once"
