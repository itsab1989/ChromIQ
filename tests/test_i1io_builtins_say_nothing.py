"""Knut, 2026-12-05, on the presets he sent: "all attached presets should have
no warnings". The three i1iO built-ins (Basti's ruling Q6) are picked as a
person picks them (the Presets dropdown, the real build) and "Measured from
Preview" must say "Margins: OK": no counted warning, no notice, no
information line, and no warning in the generation log. (Review S4 of
2026-12-05: the build test alone checked only the patch count.)"""
from __future__ import annotations

import os
import re
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QSettings                              # noqa: E402
from PyQt6.QtWidgets import QApplication                        # noqa: E402


@pytest.fixture
def i1io_on():
    from workflow.i1io import support
    before = support._latched
    support.set_enabled_for_this_process(True)
    try:
        yield support
    finally:
        support._latched = before


@pytest.fixture
def tab(qapp, tmp_path, i1io_on):
    from core.argyll_runner import ArgyllRunner
    from core.file_manager import FileManager, Project
    from core.settings import AppSettings
    from ui.measurement_target_bar import MeasurementTargetController
    from ui.tabs.tab_chart import TabChart
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    s.set("custom_output_path", str(tmp_path))
    s.set("margin_inspector_show", True)
    s.set("use_chromiq_layout_engine", True)
    s.set(i1io_on.SETTING, True)
    fm = FileManager(s)
    t = TabChart(ArgyllRunner(s), fm, s)
    t.set_target_controller(MeasurementTargetController(fm))
    Project.create(tmp_path / "P", "P").current_run().ensure_dir()
    t._user_switch_mode("manual")
    t._manual_target_name_edit.setText("P")
    yield t
    t.deleteLater()


def _settle(app, tab, limit=180.0):
    t0 = time.monotonic()
    while time.monotonic() - t0 < limit:
        app.processEvents()
        time.sleep(0.05)
        if (time.monotonic() - t0 > 2.0 and not tab._chart_build_in_flight()
                and not tab._auto_preview_timer.isActive()):
            break
    for _ in range(20):
        app.processEvents()
        time.sleep(0.02)


def _keys():
    from ui.tabs.tab_chart import I1IO_PRESETS
    return [p.key for p in I1IO_PRESETS]


@pytest.mark.parametrize("key", _keys())
def test_each_i1io_built_in_says_margins_ok_and_nothing_else(tab, key):
    from ui.tabs.tab_chart import KNUT_PRESETS_BY_KEY
    app = QApplication.instance()
    p = KNUT_PRESETS_BY_KEY[key]
    i = tab._preset_combo.findData(key)
    assert i >= 0, "the built-in is not in the dropdown with the Beta on"
    tab._preset_combo.setCurrentIndex(i)
    tab._on_preset_activated(i)
    _settle(app, tab)
    # it really was built, with its own patch count
    ti2 = Path(tab._margin_ti2)
    n = int(re.search(r"-(\d+)p-", p.name).group(1))
    assert f"NUMBER_OF_SETS {n}" in ti2.read_text(encoding="utf-8")
    mp = tab._margin_panel
    assert mp.status_message() == "Margins: OK"
    assert getattr(mp, "_warning_count", 0) == 0
    assert mp.text_notes() == ""
    assert mp.info_message() == ""
    log = tab._log.toPlainText()
    assert "[WARNING]" not in log and "⚠" not in log, log[-800:]
