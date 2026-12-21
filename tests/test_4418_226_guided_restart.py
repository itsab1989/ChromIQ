"""Issue 226 (4.3.118, Basti 2026-12-20): the guided restart, and a bounded wait
for the instrument to open.

From a tester's two logs of 20 Dec 2026 (an i1Pro 2): eight second passes
ended 32.4 s after the press with no UV reading and no UV-LED trigger
(uv_pass_missing). The driver then gives its ruler up for the session, so the
Retry the window offered ended M1 and M2 at the next first pass, 8 times out
of 8. The window now offers Restart Instrument: the readings are saved, the
instrument is opened again with a new calibration, and the reading goes on at
the same strip (M-DUAL-RESTART). And a start after such a pass once did not
open the instrument for 90 s with nothing on screen: the open is now waited
for at most OPEN_WAIT_MS at a time (M-INSTRUMENT-NO-ANSWER).
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication, QDialog, QPushButton   # noqa: E402

from tests.test_4417_226_measure_ui import (_TABS, _engine_session,  # noqa: E402,F401
                                            _make_tab, _no_session_outlives_its_test)
from tests.test_engine_fallback import (_drain_timers, _feed_engine,  # noqa: E402
                                        _start_engine_run)

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    yield QApplication.instance() or QApplication([])


FAILED = {"event": "dual_pass_result", "what": "strip", "strip": "AG", "ok": False,
          "why": "uv_pass_missing", "uv_readings": 0, "fewest_per_patch": -1,
          "uv_triggers": 0, "volts": [-1, -1]}


def _window(tab, monkeypatch, press: str):
    """Show the Strip Read Failed window; record its text and buttons, and
    press the button whose objectName or text is *press*."""
    seen: dict = {}

    def _exec(dlg):
        from PyQt6.QtWidgets import QLabel
        seen["text"] = "\n".join(lab.text() for lab in dlg.findChildren(QLabel))
        btns = dlg.findChildren(QPushButton)
        seen["buttons"] = [b.text() for b in btns]
        for b in btns:
            if b.objectName() == press or b.text() == press:
                b.click()
                break
        return 0
    monkeypatch.setattr(QDialog, "exec", _exec)
    monkeypatch.setattr(type(tab), "_exec_measurement_window",
                        lambda self, dlg: dlg.exec())
    tab._on_strip_error("Not enough patches", button=True)
    return seen


def _restart_case(tab, monkeypatch, *, read_failed=True, triggers=0):
    m, sent = _engine_session(tab, monkeypatch)
    saves: list = []
    monkeypatch.setattr(m, "send_save_partial_and_quit", lambda: saves.append(True))
    m.dual_uv_read_failed_strip = "AG" if read_failed else ""
    tab._on_dual_pass_result(dict(FAILED, uv_triggers=triggers))
    return m, sent, saves


def test_a_second_pass_that_could_not_be_read_offers_the_restart(monkeypatch):
    tab = _make_tab()
    m, sent, saves = _restart_case(tab, monkeypatch)
    seen = _window(tab, monkeypatch, "Restart Instrument")
    text = seen["text"]
    assert "The second pass of strip AG could not be read" in text
    assert "Unplug the instrument" in text and "white tile" in text
    assert "keeps its M0, M1 and M2" in text
    # no Retry and no Skip: both read on with the ruler given up
    assert seen["buttons"][0] == "Restart Instrument"
    assert "Retry" not in seen["buttons"] and "Skip Strip" not in seen["buttons"]
    assert "Save Partial && Quit" in seen["buttons"]
    # the choice saves (as Save Partial & Quit) and remembers the strip
    assert saves == [True] and "\r" not in sent
    assert tab._dual_restart_pending == "AG"
    # the log has the window's text, and not the Retry text of M-DUAL-PASS-FAILED
    log_text = tab._log.toPlainText()
    assert "[The second pass of strip AG could not be read]" in log_text
    assert "The second pass of strip AG failed" not in log_text


def test_an_older_helper_without_the_event_is_known_by_its_triggers(monkeypatch):
    tab = _make_tab()
    _restart_case(tab, monkeypatch, read_failed=False, triggers=0)
    seen = _window(tab, monkeypatch, "Save Partial && Quit")
    assert seen["buttons"][0] == "Restart Instrument"


@pytest.mark.parametrize("why", ["uv_pass_too_fast", "uv_pass_shifted"])
def test_a_pass_that_was_read_and_refused_keeps_retry(monkeypatch, why):
    tab = _make_tab()
    m, sent = _engine_session(tab, monkeypatch)
    m.dual_uv_read_failed_strip = ""
    tab._on_dual_pass_result(dict(FAILED, why=why, uv_triggers=1, uv_readings=200))
    seen = _window(tab, monkeypatch, "Retry")
    assert seen["buttons"][0] == "Retry"
    assert "Restart Instrument" not in seen["buttons"]
    assert sent == ["\r"]


def test_uv_pass_missing_with_a_trigger_and_no_failed_read_keeps_retry(monkeypatch):
    tab = _make_tab()
    _restart_case(tab, monkeypatch, read_failed=False, triggers=1)
    seen = _window(tab, monkeypatch, "Retry")
    assert seen["buttons"][0] == "Retry"


def test_the_restart_continues_when_the_reader_has_ended(monkeypatch):
    """After the save: Continue Measurement starts by itself, once, after the
    windows of the ending; the lights marker is cleared (the replug was asked)."""
    from core import i1pro2_lights_marker as marker
    tab = _make_tab()
    cleared: list = []
    monkeypatch.setattr(marker, "option_on", lambda s: True)
    monkeypatch.setattr(marker, "clear", lambda: cleared.append(True))
    m, sent, saves = _restart_case(tab, monkeypatch)
    _window(tab, monkeypatch, "Restart Instrument")
    assert cleared == [True]
    starts: list = []
    monkeypatch.setattr(type(tab), "_on_start", lambda self: starts.append(True))
    monkeypatch.setattr(type(tab._runner), "is_running", property(lambda self: False))
    tab._dual_restart_after_end()
    assert tab._dual_restart_pending == ""
    _drain_timers(100)
    assert starts == [True]
    _drain_timers(100)
    assert starts == [True], "started once"


def test_the_restart_waits_for_a_window_of_the_ending(monkeypatch):
    tab = _make_tab()
    tab._dual_restart_pending = "AG"
    tab._dual_restart_saved = tab._dual_restart_snapshot()
    starts: list = []
    monkeypatch.setattr(type(tab), "_on_start", lambda self: starts.append(True))
    monkeypatch.setattr(type(tab._runner), "is_running", property(lambda self: False))
    modal = [object()]
    monkeypatch.setattr(QApplication, "activeModalWidget",
                        staticmethod(lambda: modal[0]))
    tab._dual_restart_after_end()
    _drain_timers(400)
    assert starts == []
    modal[0] = None
    _drain_timers(450)
    assert starts == [True]


def test_closing_the_restart_window_restarts_and_never_retries(monkeypatch):
    """Escape or the close box on the restart window must not send the Retry key:
    a retry would end M1 / M2 for the session (the on-screen drive saw it)."""
    tab = _make_tab()
    m, sent, saves = _restart_case(tab, monkeypatch)
    _window(tab, monkeypatch, "<nothing: closed>")
    assert saves == [True]
    assert "\r" not in sent
    assert tab._dual_restart_pending == "AG"


def test_closing_an_ordinary_strip_window_still_retries(monkeypatch):
    tab = _make_tab()
    m, sent, saves = _restart_case(tab, monkeypatch, read_failed=False, triggers=3)
    _window(tab, monkeypatch, "<nothing: closed>")
    assert saves == []
    assert "\r" in sent


def test_no_restart_without_the_choice(monkeypatch):
    tab = _make_tab()
    starts: list = []
    monkeypatch.setattr(type(tab), "_on_start", lambda self: starts.append(True))
    tab._dual_restart_after_end()
    _drain_timers(100)
    assert starts == []


# -------------------------------------------------------------- the manager

def test_the_manager_keeps_the_strip_whose_second_pass_failed(tmp_path):
    mgr, runner, lines, _f = _start_engine_run(tmp_path)
    _feed_engine(mgr, {"event": "dual_uv_read_failed", "strip": "AG", "rv": "0x20",
                       "uv_triggers": 0}, lines)
    assert mgr.dual_uv_read_failed_strip == "AG"
    mgr2, *_ = _start_engine_run(tmp_path)
    assert mgr2.dual_uv_read_failed_strip == ""


def _running(runner, monkeypatch, on=True):
    monkeypatch.setattr(type(runner), "is_running", property(lambda self: on),
                        raising=False)


def test_an_instrument_that_does_not_open_is_reported(tmp_path, monkeypatch):
    from workflow.measure_manager import MeasureManager
    monkeypatch.setattr(MeasureManager, "OPEN_WAIT_MS", 40)
    mgr, runner, lines, _f = _start_engine_run(tmp_path)
    mgr._dual_requested = True          # a dual-scan read: the only one waited for
    _running(runner, monkeypatch)
    told: list = []
    mgr.instrument_no_answer.connect(told.append)
    _feed_engine(mgr, {"event": "session_start", "chart": "x"}, lines)
    assert mgr.instrument_open_pending()
    _drain_timers(150)
    assert told == [0] or len(told) == 1
    mgr.keep_waiting_for_instrument()
    _drain_timers(150)
    assert len(told) == 2
    # it opens: nothing more
    _feed_engine(mgr, {"event": "instrument", "model": "X-Rite i1 Pro 2"}, lines)
    assert not mgr.instrument_open_pending()
    mgr.keep_waiting_for_instrument()
    _drain_timers(150)
    assert len(told) == 2


@pytest.mark.parametrize("end", ["instrument", "error", "finish", "abort"])
def test_an_instrument_that_answers_is_never_reported(tmp_path, monkeypatch, end):
    from workflow.measure_manager import MeasureManager
    monkeypatch.setattr(MeasureManager, "OPEN_WAIT_MS", 40)
    mgr, runner, lines, _f = _start_engine_run(tmp_path)
    mgr._dual_requested = True          # a dual-scan read: the only one waited for
    _running(runner, monkeypatch)
    told: list = []
    mgr.instrument_no_answer.connect(told.append)
    _feed_engine(mgr, {"event": "session_start", "chart": "x"}, lines)
    if end == "instrument":
        _feed_engine(mgr, {"event": "instrument", "model": "X-Rite i1 Pro 2"}, lines)
    elif end == "error":
        _feed_engine(mgr, {"event": "error", "kind": "no_instrument", "detail": "x"}, lines)
    elif end == "finish":
        runner.runs[-1]["on_finish"](1)
    else:
        mgr.abort()
    _drain_timers(150)
    assert told == []


def test_the_replay_instrument_is_not_waited_for(tmp_path, monkeypatch):
    from workflow.measure_manager import MeasureManager, MeasureParams
    from tests.test_engine_fallback import _RecordingRunner
    monkeypatch.setattr(MeasureManager, "OPEN_WAIT_MS", 40)
    runner = _RecordingRunner()
    _running(runner, monkeypatch)
    mgr = MeasureManager(runner)
    mgr._guided_state = "disabled"
    ti1 = tmp_path / "chart.ti1"
    ti1.write_text("", encoding="utf-8")
    mgr.start(MeasureParams(ti1_path=ti1, engine_helper=Path("/fake/chromiq-chartread"),
                            engine_replay=tmp_path / "replay.txt"), [].append, [].append)
    mgr._dual_requested = True
    told: list = []
    mgr.instrument_no_answer.connect(told.append)
    _feed_engine(mgr, {"event": "session_start", "chart": "x"}, [])
    _drain_timers(150)
    assert told == [] and not mgr.instrument_open_pending()


def test_the_no_answer_window_keeps_waiting_or_stops(monkeypatch):
    from PyQt6.QtWidgets import QMessageBox
    tab = _make_tab()
    m = tab._manager
    calls: list = []
    monkeypatch.setattr(m, "instrument_open_pending", lambda: True)
    monkeypatch.setattr(m, "keep_waiting_for_instrument", lambda: calls.append("wait"))
    monkeypatch.setattr(m, "abort", lambda: calls.append("abort"))
    cues: list = []
    monkeypatch.setattr(tab, "_cue_window", cues.append)
    seen: list = []
    choice = ["Keep Waiting"]

    def _exec(box):
        seen.append(box.text() + "\n" + box.informativeText())
        for b in box.buttons():
            if b.text() == choice[0]:
                b.click()
        return 0
    monkeypatch.setattr(QMessageBox, "exec", _exec)
    tab._on_instrument_no_answer(60)
    choice[0] = "Stop"
    tab._on_instrument_no_answer(120)
    assert calls == ["wait", "abort"]
    assert cues == ["INSTRUMENT_ERROR", "INSTRUMENT_ERROR"]
    assert "The instrument does not answer" in seen[0]
    assert "60 seconds ago" in seen[0] and "{" not in seen[0]


def test_the_no_answer_window_does_nothing_once_it_has_answered(monkeypatch):
    from PyQt6.QtWidgets import QMessageBox
    tab = _make_tab()
    m = tab._manager
    calls: list = []
    monkeypatch.setattr(m, "instrument_open_pending", lambda: False)
    monkeypatch.setattr(m, "abort", lambda: calls.append("abort"))
    monkeypatch.setattr(QMessageBox, "exec", lambda box: 0)
    tab._on_instrument_no_answer(60)
    assert calls == []


def test_the_shifted_text_no_longer_blames_lifting_or_tilting():
    from workflow import measurement_messages as M
    from workflow.dual_scan import reasons as R
    for text in (R.REASONS["uv_pass_shifted"], M.M_DUAL_PASS_SHIFTED.body):
        assert "lifted slightly" not in text and "tilted" not in text
    assert M.M_DUAL_PASS_SHIFTED.body == R.REASONS["uv_pass_shifted"]
