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


def test_with_a_plain_window_in_front_nothing_is_read(tab, qapp):
    _spot(tab._manager)
    dlg = QDialog(tab)
    dlg.show()
    qapp.processEvents()
    try:
        _space(tab, dlg)
        assert READ not in tab.out
    finally:
        dlg.close()


def test_with_the_focus_on_a_box_nothing_is_read(tab, monkeypatch):
    _spot(tab._manager)
    box = QCheckBox("x", tab)
    monkeypatch.setattr(QApplication, "focusWidget", staticmethod(lambda: box))
    _space(tab)
    assert tab.out == [RETRY], "as before this change"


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
