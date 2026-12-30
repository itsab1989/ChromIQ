"""Patch by patch with an i1Pro or a ColorMunki on ChromIQ's reader (4.3.140):
the log offers "<return> or <space> to read", but Space went out as "retry",
which a waiting patch has no use for. Now it reads the patch, and only then:
in every other state the key is what it was."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import pytest
from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtGui import QKeyEvent
from PyQt6.QtWidgets import QApplication, QCheckBox, QDialog

from workflow.measure_manager import MeasureManager

sys.path.insert(0, str(Path(__file__).resolve().parent / "helpers"))
from replay_tools import HELPER, ReplaySession, write_replay_script  # noqa: E402

READ, RETRY = {"cmd": "read"}, {"cmd": "retry"}


class _Runner:
    is_running = True

    def __init__(self):
        self.out = []

    def write_stdin(self, d):
        self.out.append(json.loads(d) if d.startswith("{") else d)

    def __getattr__(self, _n):
        return lambda *a, **k: None


def _ev(m, **ev):
    m._handle_engine_line(json.dumps(ev), lambda _t: None)


def _spot(m, loc="A1", **kw):
    _ev(m, event="spot_ready", id="1", loc=loc, read=False, all_done=False,
        exyz=[50, 50, 50], **kw)


@pytest.fixture
def tab(qapp, tmp_path):
    from PyQt6.QtCore import QSettings
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from ui.tabs.tab_measure import TabMeasure
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    s.set("custom_output_path", str(tmp_path / "out"))
    t = TabMeasure(ArgyllRunner(s), s)
    t._runner = _Runner()
    t._manager = MeasureManager(_Runner())
    t._manager._engine_active = True
    t._arm_key_watchdog = lambda: None
    t._session_live = True
    t.out = t._manager._runner.out
    yield t
    t._session_live = False
    t.deleteLater()


def _space(tab, obj=None, repeat=False):
    return tab.eventFilter(obj or tab, QKeyEvent(
        QEvent.Type.KeyPress, Qt.Key.Key_Space,
        Qt.KeyboardModifier.NoModifier, " ", repeat))


def _return(tab, repeat=False):
    return tab.eventFilter(tab, QKeyEvent(
        QEvent.Type.KeyPress, Qt.Key.Key_Return,
        Qt.KeyboardModifier.NoModifier, "\r", repeat))


def test_space_reads_the_patch_that_waits(tab):
    _spot(tab._manager)
    assert _space(tab) is True
    assert tab.out == [READ]


def test_the_lights_do_not_end_the_wait(tab):
    _spot(tab._manager)
    _ev(tab._manager, event="lights", state="ready")
    _space(tab)
    assert tab.out == [READ]


def test_a_key_held_down_reads_one_patch(tab):
    _spot(tab._manager, "A1")
    _space(tab)
    for _ in range(5):
        assert _space(tab, repeat=True) is True
    _ev(tab._manager, event="patch_read", id="1", loc="A1",
        xyz=[50, 50, 50], exyz=[50, 50, 50], de=0.0)
    _spot(tab._manager, "A2")
    for _ in range(5):
        assert _space(tab, repeat=True) is True
    assert tab.out == [READ]


def test_a_second_press_during_the_reading_is_dropped(tab):
    """It would lie waiting for the next question and answer it."""
    _spot(tab._manager)
    _space(tab)
    assert _space(tab) is True
    assert tab.out == [READ]


def test_in_a_failure_question_space_is_still_retry(tab):
    _spot(tab._manager)
    _space(tab)
    _ev(tab._manager, event="error", kind="misread", detail="x")
    tab.out.clear()
    _space(tab)
    assert tab.out == [RETRY]


def test_a_move_ends_the_wait(tab):
    _spot(tab._manager)
    tab._manager.send_command({"cmd": "forward"})
    tab.out.clear()
    _space(tab)
    assert tab.out == [RETRY]


def test_in_a_calibration_it_reads_nothing(tab):
    _spot(tab._manager)
    _ev(tab._manager, event="cal_required", type="white", detail="")
    tab.out.clear()
    _space(tab)
    assert READ not in tab.out


def test_with_a_question_open_the_key_is_the_windows(tab, qapp):
    _spot(tab._manager)
    dlg = QDialog(tab)
    dlg.setModal(True)
    dlg.show()
    qapp.processEvents()
    try:
        assert QApplication.activeModalWidget() is dlg
        assert _space(tab, dlg) is False
        assert tab.out == []
    finally:
        dlg.close()


@pytest.mark.parametrize("key", [Qt.Key.Key_Space, Qt.Key.Key_Return])
def test_another_window_in_front_gets_its_key(tab, qapp, key):
    """A real key first reaches the filter with the window's HANDLE, so it is
    sent there (the Help window, 30 December 2026)."""
    from PyQt6.QtWidgets import QTextBrowser, QVBoxLayout
    _spot(tab._manager)
    tab.show()
    got = []

    class _Page(QTextBrowser):
        def keyPressEvent(self, e):
            got.append(e.key())

    dlg = QDialog(tab)
    page = _Page(dlg)
    QVBoxLayout(dlg).addWidget(page)
    dlg.show()
    page.setFocus()
    qapp.processEvents()
    qapp.installEventFilter(tab)
    try:
        for state in ("waits", "reading"):
            tab._manager._patch_wait = state
            QApplication.sendEvent(dlg.windowHandle(), QKeyEvent(
                QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier,
                " " if key == Qt.Key.Key_Space else "\r"))
        assert tab.out == [], "the reader got it"
        assert got == [key, key], "the window did not get it"
    finally:
        qapp.removeEventFilter(tab)
        dlg.close()
        tab.hide()


def test_a_focused_box_keeps_its_own_space(tab, monkeypatch):
    _spot(tab._manager)
    box = QCheckBox("x", tab)
    monkeypatch.setattr(QApplication, "focusWidget", staticmethod(lambda: box))
    assert _space(tab) is False, "the box did not get it"
    assert tab.out == []


def test_going_on_after_stop_gives_the_focus_back_to_the_log(tab, qapp):
    tab.show()
    qapp.processEvents()
    tab._stop_btn.setEnabled(True)
    tab._stop_btn.setFocus()
    assert tab.window().focusWidget() is tab._stop_btn
    tab._measuring_goes_on()
    assert tab.window().focusWidget() is tab._log
    tab.hide()


@pytest.mark.parametrize("by_key", [True, False])
def test_a_reading_that_takes_time(tab, by_key):
    """A real instrument says scan_started for a key as for its button, and
    then reads for about a second. Nothing pressed meanwhile may be kept: it
    would answer a failure question unseen."""
    _spot(tab._manager)
    if by_key:
        _space(tab)
    _ev(tab._manager, event="scan_started")
    tab.out.clear()
    for repeat in (False, True, True):
        assert _space(tab, repeat=repeat) is True
        assert _return(tab, repeat=repeat) is True
    _ev(tab._manager, event="lights", state="read")
    _space(tab)
    assert tab.out == []
    tab._manager.send_command({"cmd": "forward"})      # a move is still kept
    _space(tab)
    assert tab.out == [{"cmd": "forward"}]
    _ev(tab._manager, event="error", kind="misread", detail="x")
    tab.out.clear()
    _space(tab)
    assert tab.out == [RETRY]
    _spot(tab._manager)
    tab.out.clear()
    _space(tab)
    assert tab.out == [READ]


def test_return_held_down_reads_one_patch(tab):
    _spot(tab._manager)
    _return(tab)
    for loc in ("A2", "A3"):
        assert _return(tab, repeat=True) is True
        _spot(tab._manager, loc)
        assert _return(tab, repeat=True) is True
    assert tab.out == [{"cmd": "ok"}]


def test_return_on_strips_is_what_it_was(tab):
    _ev(tab._manager, event="strip_ready", strip="A", read=False,
        all_done=False)
    tab.out.clear()
    _return(tab)
    _return(tab, repeat=True)
    assert tab.out == [{"cmd": "ok"}, {"cmd": "ok"}]


def test_strips_are_never_read_by_it(tab):
    _ev(tab._manager, event="strip_ready", strip="A", read=False,
        all_done=False)
    tab.out.clear()
    _space(tab)
    assert tab.out == [RETRY]


def test_stock_chartread_gets_a_real_space(tab):
    _spot(tab._manager)
    tab._manager._engine_active = False
    tab.out.clear()
    _space(tab)
    assert READ not in tab.out and " " in tab.out


def test_a_cr30_keeps_its_own_way(tab):
    """Its patches are answered by ChromIQ, so no such command goes out even
    when nothing listens."""
    tab._manager._external_values = True
    _spot(tab._manager)
    tab.out.clear()
    _space(tab)
    assert READ not in tab.out


@pytest.mark.parametrize("name", ["_table_window", "_isis_drive"])
def test_a_table_is_out_of_its_reach(tab, monkeypatch, name):
    """The i1iO table and the i1iSis have a session and a reader of their own."""
    _spot(tab._manager)
    monkeypatch.setattr(tab, name, object(), raising=False)
    _space(tab)
    assert READ not in tab.out
    monkeypatch.setattr(tab, name, None, raising=False)


@pytest.mark.slow
@pytest.mark.skipif(not HELPER.exists(),
                    reason="chromiq-chartread helper not built")
def test_the_real_reader_takes_it(tmp_path):
    """"retry" does nothing at a waiting patch, "read" reads it, and a "retry"
    after a failure starts no reading."""
    import subprocess

    from tests.argyll_env import suite_bin
    from workflow.layout_engine.chart import build_chart
    base = tmp_path / "chart"
    subprocess.run([str(suite_bin() / "targen"), "-v0", "-d2", "-G", "-f40",
                    str(base)], check=True, capture_output=True, cwd=tmp_path,
                   timeout=120)
    build_chart(base.with_suffix(".ti1"), base, instrument="i1", paper="A4",
                randomize=False)
    replay = tmp_path / "replay.txt"
    write_replay_script(base.with_suffix(".ti2"), replay)
    s = ReplaySession(base, replay, extra_args=["-p"])

    def reads(after):
        with s._lock:
            return [e for e in s.events[after:] if e["event"] == "patch_read"]
    try:
        s.wait_event("spot_ready")
        i = s.event_index()
        s.send(cmd="retry")
        time.sleep(1)
        assert reads(i) == []
        s.send(cmd="read")
        s.wait_event("patch_read", after=i)
        i = s.event_index()
        s.send(cmd="swipe", fault="misread")
        s.send(cmd="read")
        s.wait_event("error", after=i)
        i = s.event_index()
        s.send(cmd="retry")
        s.wait_event("spot_ready", after=i)
        time.sleep(1)
        assert reads(i) == []
    finally:
        try:
            s.send(cmd="quit")
            s.proc.wait(timeout=3)
        except Exception:      # noqa: BLE001
            s.proc.kill()


@pytest.mark.parametrize("letter", ["r", "y", "s"])
@pytest.mark.parametrize("start", [_space, _return])
def test_a_letter_right_after_the_key_does_not_replace_it(tab, start, letter):
    """The reader keeps one key: r, y or s sent before it took the "read"
    replaced it, nothing was read and Space and Return stayed dead."""
    _spot(tab._manager)
    start(tab)
    sent = list(tab.out)
    tab._manager.send_key(letter)
    assert len(sent) == 1 and tab.out == sent
    _spot(tab._manager, "A2")
    tab._manager.send_key(letter)
    assert tab.out == sent, "a waiting patch has no use for it either"


@pytest.mark.parametrize("question", [
    dict(event="error", kind="misread", detail="x"),
    dict(event="error", kind="coms", detail="x"),
    dict(event="error", kind="needs_cal", detail=""),
    dict(event="cal_required", type="white", detail=""),
    dict(event="strip_interrupted"),
    dict(event="abort_confirm"),
    dict(event="unread_confirm", id="3", loc="A3"),
    dict(event="held", patch="A1", button=True, here=True)])
@pytest.mark.parametrize("reading", [True, False])
def test_every_question_still_gets_its_answer(tab, question, reading):
    for name in ("retry", "yes", "skip"):
        _spot(tab._manager)
        if reading:
            _return(tab)
            _ev(tab._manager, event="scan_started")
        _ev(tab._manager, **question)
        tab.out.clear()
        tab._manager.send_command({"cmd": name})
        assert tab.out == [{"cmd": name}]
