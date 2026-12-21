"""4.3.118 in a CALIBRATION run (Basti, 2026-12-21: *"what about calibration runs? i feel those
alway are missed"*). The issue 226 changes, checked with the calibration chart
(``<project>/cal/<name>-cal.ti2``) on the Measure tab:

* THE GUIDED RESTART after a missing UV pass belongs to the hand dual scan, and the hand dual
  scan is never planned for a calibration chart (``TabMeasure._dual_plan_now``: a chart in
  ``cal/`` is "not_this_chart"; ``_condition_dir_for`` gives a calibration no conditions
  folder), so a calibration never gets M1 / M2 files by hand, and no restart window. Should the
  restart's start-again run with the calibration chart all the same, it continues the
  calibration's own measurement beside the chart (Continue Measurement ticked), never a run's.
* THE PACE ADVICE judges a "Not enough patches" by the pace really measured, in a calibration
  as in a profiling run (the same sentence).
* M-STRIP-FAILED-OLD-USB-DRIVER (Windows, an old libusb0.sys) ends the "Strip Read Failed"
  window after a USB timeout in a calibration exactly as in a profiling run.

Offscreen tab only (no instrument, no reader process)."""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication, QDialog, QLabel   # noqa: E402

from tests.test_4416_226_comm import TIMEOUT_EVENT   # noqa: E402
from tests.test_4417_226_measure_ui import (_TABS, _TI2, _TI3, _Settings,  # noqa: E402,F401
                                            _no_session_outlives_its_test, _write)
from tests.test_engine_fallback import _drain_timers   # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    yield QApplication.instance() or QApplication([])


DUAL_ON = {"i1pro3_conditions_beta": True, "i1pro2_dual_scan_beta": True,
           "chartread_engine": "chromiq", "pace_hint_enabled": True}


def _tab(**over):
    from core.argyll_runner import ArgyllRunner
    from ui.tabs.tab_measure import TabMeasure
    s = _Settings(**over)
    tab = TabMeasure(ArgyllRunner(s), s)
    _TABS.append(tab)
    return tab


def _charts(tmp_path: Path, measured: int = 46) -> "tuple[Path, Path]":
    """(the calibration chart's .ti1, a profiling run's .ti1): the same chart and the same
    partial measurement beside each, in a project's ``cal/`` and ``runs/run1/``."""
    out = []
    for folder, stem in (("cal", "Proj-cal"), ("runs/run1", "Proj")):
        d = tmp_path / "Proj" / folder
        d.mkdir(parents=True)
        ti1 = d / f"{stem}.ti1"
        ti1.touch()
        _write(d / f"{stem}.ti2", _TI2, 504, "")
        _write(d / f"{stem}.ti3", _TI3, measured, " 1 1 1")
        out.append(ti1)
    return out[0], out[1]


# ---- the guided restart and the dual scan --------------------------------------------------

def test_the_hand_dual_scan_is_never_planned_for_a_calibration_chart(tmp_path):
    cal, run = _charts(tmp_path)
    tab = _tab(**DUAL_ON)
    tab.set_ti1_path(cal)
    plan = tab._dual_plan_now()
    assert plan.dual is False and plan.why_not == "not_this_chart"
    from workflow.measure_manager import MeasureParams
    p = MeasureParams(ti1_path=str(cal))
    p.extra_args = ""
    assert tab._condition_dir_for(p) is None          # no M1 / M2 files for a calibration
    # the same chart in a profiling run is not refused for being where it is
    tab.set_ti1_path(run)
    assert tab._dual_plan_now().why_not != "not_this_chart"


def test_a_calibration_start_passes_no_dual_scan_to_the_engine(tmp_path):
    """The guided restart is offered only from the engine's dual pass events, and those come
    only from a read started with --dual-*: a START on the calibration chart passes none (and
    no conditions folder), so its "Strip Read Failed" window is never the restart's."""
    from workflow.measure_manager import MeasureParams
    cal, _run = _charts(tmp_path)
    tab = _tab(**DUAL_ON)
    tab.set_ti1_path(cal)
    p = MeasureParams(ti1_path=str(cal))
    p.extra_args = ""
    tab._apply_dual_scan(p)
    assert p.engine_dual_args is None and p.engine_condition_dir is None
    assert tab._dual_restart_strip() == ""


def test_the_restarts_start_again_would_continue_the_calibration(tmp_path, monkeypatch):
    """Defence in depth: the start-again after Restart Instrument, with the calibration chart
    loaded, ticks Continue Measurement on the calibration's own measurement beside the chart
    (cal/<name>-cal.ti3), so the saved strips are continued, none measured over."""
    cal, _run = _charts(tmp_path)
    tab = _tab(**DUAL_ON)
    tab.set_ti1_path(cal)
    assert tab._selected_measurement_ti3() == cal.with_suffix(".ti3")
    starts: list = []
    monkeypatch.setattr(type(tab), "_on_start", lambda self: starts.append(
        (self._ti1_path, self._m_resume_cb.isChecked() if self._current_mode() != "guided"
         else self._resume_cb.isChecked())))
    monkeypatch.setattr(type(tab._runner), "is_running", property(lambda self: False))
    tab._dual_restart_pending = "B"
    tab._dual_restart_after_end()
    _drain_timers(100)
    assert starts == [(cal, True)]


# ---- the pace advice -------------------------------------------------------------------------

def _pace_note(tab, monkeypatch, secs, patches):
    """The pace panel's headline and the log's advice after a "Not enough patches" strip."""
    import time
    tab._last_strip_patches = patches
    tab._current_strip_letter = "B"
    tab._scan_started_at = time.monotonic() - secs
    heads: list = []
    monkeypatch.setattr(type(tab), "_refresh_pace_panel",
                        lambda self, headline, colour: heads.append(headline))
    tab._report_failed_strip_pace("Not enough patches")
    note = tab._log.toPlainText().strip().splitlines()[-1]
    return heads, note.split("per patch. ")[-1]


@pytest.mark.parametrize("secs,too_quick", [(28 * 0.6, False), (28 * 0.02, True)])
def test_the_pace_advice_is_the_same_in_a_calibration(tmp_path, monkeypatch, secs, too_quick):
    cal, run = _charts(tmp_path)
    got = []
    for ti1 in (cal, run):
        tab = _tab(**DUAL_ON)
        tab.set_ti1_path(ti1)
        got.append(_pace_note(tab, monkeypatch, secs, 28))
    assert got[0] == got[1], got
    heads, _note = got[0]
    assert len(heads) == 1
    assert heads[0].startswith("Too fast") is too_quick, heads


# ---- M-STRIP-FAILED-OLD-USB-DRIVER -----------------------------------------------------------

def _timeout_window_text(tab, monkeypatch) -> str:
    monkeypatch.setattr(type(tab._manager), "engine_active", property(lambda self: True))
    tab._engine_read = {"A": False, "B": False}
    tab._current_strip_letter = "A"
    monkeypatch.setattr(tab._manager, "send_key", lambda k: None)
    monkeypatch.setattr(tab, "_arm_key_watchdog", lambda: None)
    monkeypatch.setattr(tab, "_on_strip_error_sound", lambda *_a: None)
    seen: list = []

    def run(dlg):
        seen.append("\n".join(lab.text() for lab in dlg.findChildren(QLabel)))
        dlg.done(0)
        return 0
    monkeypatch.setattr(QDialog, "exec", run)
    tab._manager._handle_engine_line(json.dumps(TIMEOUT_EVENT), lambda _l: None)
    assert len(seen) == 1
    return seen[0]


def test_the_old_usb_driver_paragraph_is_shown_the_same_in_a_calibration(tmp_path,
                                                                          monkeypatch):
    from core import usb_driver_report as R
    from ui import windows_driver_hint as WH
    drv = R.DriverFile(r"C:\Windows\System32\drivers\libusb0.sys", "1.4.0.0", "x64")
    real = WH.old_usb_driver_paragraph
    monkeypatch.setattr(WH, "old_usb_driver_paragraph",
                        lambda: real(platform="win32", advised=lambda: (True, drv)))
    para = real(platform="win32", advised=lambda: (True, drv))
    assert "libusb-win32 1.4.0.0" in para
    cal, run = _charts(tmp_path)
    texts = []
    for ti1 in (cal, run):
        tab = _tab(**DUAL_ON)
        tab.set_ti1_path(ti1)
        texts.append(_timeout_window_text(tab, monkeypatch))
    assert "libusb-win32 1.4.0.0" in texts[0]
    assert texts[0] == texts[1]


# ---- the table's dual scan on the calibration chart (the bug this audit found) ---------------

def test_the_table_reads_the_calibration_chart_with_the_lamp_only(tmp_path):
    """Found by this audit (4.3.117 had it too): with the dual scan on, START on a calibration
    chart for the i1iO 2 table planned the dual scan, although the note before START says the
    calibration chart "is read with the lamp only, as always" and the hand path never plans it;
    the table job's Save then raised (``'Calibration' object has no attribute
    'condition_ti3'``) after filing M0, and the window showed an error in place of the
    calibration's ending. The table now measures a calibration chart as always (no dual
    setup); a profiling run's chart keeps it."""
    from types import SimpleNamespace

    from ui.tabs.tab_measure import TabMeasure
    from workflow import i1pro3_conditions as ic
    from workflow.dual_scan import session as D
    cal, run = _charts(tmp_path)
    s = _Settings(**{ic.SETTING: True, D.SETTING: True, D.MODE_SETTING: D.MODE_ALWAYS})
    caps = frozenset({"i1pro2_dual_conditions", "i1pro2_dual_scan", "i1io_table_dual"})
    got = {}
    for name, ti1 in (("cal", cal), ("run", run)):
        shown: list = []
        t = SimpleNamespace(_settings=s, _ti1_path=ti1, _dual_caps=lambda: caps,
                            _measurement_to_continue=lambda: None,
                            _measure_filter_code=lambda: "5",
                            _log=SimpleNamespace(appendPlainText=shown.append),
                            _show_dual_refusal=lambda r: shown.append(("refused", r)))
        got[name] = (TabMeasure._table_dual_setup(t), shown)
    assert got["cal"] == (None, [])
    setup, shown = got["run"]
    assert setup is not None and setup.chosen == "M1" and shown == []
    # the note before START says the same for the calibration chart
    tab = _tab(**{ic.SETTING: True, D.SETTING: True, "chartread_engine": "chromiq"})
    tab.set_ti1_path(cal)
    assert tab._dual_note_now()[0] == "cannot:cal_chart"
