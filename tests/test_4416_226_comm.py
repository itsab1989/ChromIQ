"""Issue 226 (Windows tester, X-Rite i1Pro 2), the communication bugs of 4.3.116.

The tester's i1Pro 2 ended about one strip in three with a USB timeout: the
measurement data read (endpoint 0x82) gave up after 32.5 s with ICOM 0x004000
(timed out, nothing else), while the instrument's other transfers went on, and
a plain Retry, with nothing unplugged, read the same strip six times. ChromIQ
then:

* B3 told the person the instrument had LOST its connection and to reconnect
  it before retrying;
* B4 treated the 32 s as a swipe that took 32 s: swipe advice in the log and
  the 32 s in the pace list;
* B6 killed the reading helper right after it had opened the instrument and
  started a new one at once, and the instrument could not be opened again for
  about a minute;
* B7 printed the key watchdog's warning in English in every language.

B5 (the chart-reading engine's ⓘ said the engine talks to the instrument
through Argyll's drivers unmodified) is checked here too.

The event below is the tester's, with the fields the helper sends (nothing
personal in it).
"""
from __future__ import annotations

import json
import os
import sys
import time
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QSettings                    # noqa: E402
from PyQt6.QtWidgets import QApplication              # noqa: E402

from core.settings import AppSettings                 # noqa: E402

#: A measurement data read that timed out, the instrument otherwise answering.
TIMEOUT_EVENT = {
    "event": "error", "kind": "coms", "detail": "",
    "inst_code": "0x00070072", "driver": "Communications failure",
    "usb_step": "measurement_read", "usb_failures": 1,
    "usb": [{"step": "measurement_read", "kind": "read", "code": "0x82",
             "icom": "0x004000", "bytes": 0, "asked": 1642036,
             "tout_ms": 32497, "took_ms": 32500, "at_ms": 36984,
             "trigger": 2}],
    "light": "green2", "light_to_trigger_ms": 4203,
}

#: The same read failing with a USB read error: what a pulled cable gives
#: (usbio_w0.c / usbio_ox.c map a vanished device to ICOM_USBR, not ICOM_TO).
DISCONNECT_EVENT = json.loads(json.dumps(TIMEOUT_EVENT))
DISCONNECT_EVENT["usb"][0].update(icom="0x000100", took_ms=3)


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def settings(tmp_path):
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    return s


# ---------------------------------------------------------------------------
# B3: a timeout is not a lost connection
# ---------------------------------------------------------------------------
def test_a_pure_timeout_is_told_apart_from_a_usb_error():
    from workflow.measure_manager import coms_failure_is_timeout
    assert coms_failure_is_timeout(TIMEOUT_EVENT) is True
    assert coms_failure_is_timeout(DISCONNECT_EVENT) is False
    # a timeout AND an error: not a pure timeout
    mixed = json.loads(json.dumps(TIMEOUT_EVENT))
    mixed["usb"][0]["icom"] = "0x004100"
    assert coms_failure_is_timeout(mixed) is False
    # nothing known (an older helper, or no failed transfer seen): not one
    assert coms_failure_is_timeout({"kind": "coms", "detail": ""}) is False
    assert coms_failure_is_timeout({"kind": "coms", "usb": [],
                                    "usb_step": "none"}) is False
    assert coms_failure_is_timeout({"kind": "coms", "usb": [
        {"icom": "rubbish"}]}) is False


def test_the_manager_keeps_the_verdict_for_the_window(qapp):
    from core.argyll_runner import ArgyllRunner
    from workflow.measure_manager import MeasureManager
    m = MeasureManager(ArgyllRunner(AppSettings()))
    errors = []
    m.strip_error.connect(errors.append)
    m._handle_engine_line(json.dumps(TIMEOUT_EVENT), lambda _l: None)
    assert errors == ["communication problem"]
    assert m.last_coms_timeout is True
    m._handle_engine_line(json.dumps(DISCONNECT_EVENT), lambda _l: None)
    assert m.last_coms_timeout is False


@pytest.fixture
def tab(qapp, settings, monkeypatch):
    from core.argyll_runner import ArgyllRunner
    from ui.tabs.tab_measure import TabMeasure
    t = TabMeasure(ArgyllRunner(settings), settings)
    monkeypatch.setattr(type(t._manager), "engine_active",
                        property(lambda self: True))
    t._engine_read = {"A": False, "B": False}
    t._current_strip_letter = "A"
    monkeypatch.setattr(t._manager, "send_key", lambda k: None)
    monkeypatch.setattr(t, "_arm_key_watchdog", lambda: None)
    monkeypatch.setattr(t, "_on_strip_error_sound", lambda *_a: None)
    yield t
    t.close()


def _window(tab, monkeypatch, reason):
    from PyQt6.QtWidgets import QDialog, QLabel, QPushButton
    seen = {}

    def run(dlg):
        seen["text"] = " ".join(lbl.text() for lbl in dlg.findChildren(QLabel))
        seen["buttons"] = [b.text() for b in dlg.findChildren(QPushButton)]
        return 0
    monkeypatch.setattr(QDialog, "exec", run)
    tab._on_strip_error(reason, False)
    return seen


def test_a_timeout_asks_for_retry_and_not_for_a_reconnect(tab, monkeypatch):
    from workflow import measurement_messages as M
    from workflow.measure_manager import coms_failure_detail
    lost = _window(tab, monkeypatch, "communication problem")
    tab._manager._handle_engine_line(json.dumps(TIMEOUT_EVENT),
                                     lambda _l: None)
    assert tab._manager.last_coms_timeout is True
    assert tab._manager.last_coms_detail == coms_failure_detail(TIMEOUT_EVENT)
    timed_out = _window(tab, monkeypatch, "communication problem")
    text = timed_out["text"]
    assert "reconnect it before retrying" not in text
    assert "lost communication" not in text
    title, _body = M.M_STRIP_FAILED_COMS_TIMEOUT.render(
        retry="Retry", save="Save", go_on="Continue Measurement")
    assert title in text
    assert "Retry" in text and "plug it back in" in text
    # the engine's "already saved" paragraph and the technical line stay
    assert "already saved on disk" in text
    assert "Technical detail for a report" in text
    # the same buttons, in the same order, as for a lost connection
    assert timed_out["buttons"] == lost["buttons"]
    # a real USB error keeps the lost-connection text
    tab._manager._handle_engine_line(json.dumps(DISCONNECT_EVENT),
                                     lambda _l: None)
    again = _window(tab, monkeypatch, "communication problem")
    assert "The instrument lost communication with the computer" in again["text"]


# ---------------------------------------------------------------------------
# B4: a communication failure is not a swipe
# ---------------------------------------------------------------------------
def test_a_communication_failure_is_its_own_kind_with_no_swipe_advice():
    from core.measure_pace import PaceConfig, failure_advice, failure_kind
    for reason in ("communication problem",
                   "Strip read failed due to communication problem"):
        assert failure_kind(reason) == "coms"
        assert failure_advice(reason, PaceConfig(min_samples=20,
                                                 sample_hz=200.0)) == ""
    # the misreads keep their verdicts
    assert failure_kind("Too many patches") == "too_slow"
    assert failure_kind("Not enough samples per patch - Slow Down!") == "too_fast"


def test_a_communication_failure_enters_no_pace_list_and_no_advice(qapp):
    from ui.tabs.tab_measure import TabMeasure
    logged, panel = [], []
    fake = SimpleNamespace(
        _scan_started_at=time.monotonic() - 32.5, _scan_awaiting_ready=True,
        _spot_session=False,
        _settings=SimpleNamespace(get=lambda k, d=None: True),
        _last_strip_patches=28, _pace_times={}, _current_strip_letter="J",
        _log=SimpleNamespace(appendPlainText=logged.append,
                             ensureCursorVisible=lambda: None),
        _refresh_pace_panel=lambda *a: panel.append(a),
        _dual_lamp_refused=None, _dual_failed_ev=None,
        _manager=SimpleNamespace(engine_active=True))
    fake._pace_tracker = lambda: pytest.fail("no pace is worked out")
    TabMeasure._report_failed_strip_pace(fake, "communication problem")
    assert fake._pace_times == {}, "32 s of USB timeout is not a swipe time"
    assert logged == [] and panel == []
    # the swipe clock is consumed all the same: the next strip is not timed
    # from the failed one
    assert fake._scan_started_at is None and fake._scan_awaiting_ready is False


# ---------------------------------------------------------------------------
# B5: the engine's ⓘ says what the engine really changes
# ---------------------------------------------------------------------------
def test_the_engine_help_names_what_the_engine_changes(qapp, settings):
    from core import instrument_waits as iw
    from ui.dialogs.settings_dialog import SettingsDialog
    from ui.tooltip_button import TooltipButton
    d = SettingsDialog(settings)
    try:
        bodies = [b._body for b in d.findChildren(TooltipButton)
                  if b._title == "ChromIQ Chart-Reading Engine"]
    finally:
        d.reject()
    assert len(bodies) == 1
    body = bodies[0]
    assert "unmodified" not in body
    assert "The one exception" not in body
    assert "down to the numbers" not in body
    # the i1Pro 2's lamp wait, from the one table of waits
    assert f"{iw.I1PRO2_LAMP_OFF.default_s:.1f} s" in body
    assert f"{iw.LAMP_OFF.default_s:.1f} s" in body
    for need in ("i1Pro 2", "lights", "ruler check", "margin tolerance",
                 # (the i1Pro 3's M0, M1 and M2 are no choice of the person's since 4.3.138:
                 # they are worked out from the same readings, by default)
                 "dual scan", "Beta"):
        assert need in body, need


# ---------------------------------------------------------------------------
# B6: the helper is closed cleanly before it is started again
# ---------------------------------------------------------------------------
@pytest.fixture
def runner(qapp):
    from core.argyll_runner import ArgyllRunner
    r = ArgyllRunner(AppSettings())
    yield r
    r.cleanup()


def _child(runner, tmp_path, *, answers: bool):
    """A stand-in helper that records stdin; *answers*: it ends on quit."""
    log = tmp_path / "got.txt"
    script = tmp_path / "helper_stand_in.py"
    script.write_text(
        "import sys, time\n"
        f"out = open({str(log)!r}, 'w')\n"
        "for line in sys.stdin:\n"
        "    out.write(line); out.flush()\n"
        + ("    if '\"quit\"' in line:\n"
           "        out.write('closed cleanly\\n'); out.flush(); sys.exit(255)\n"
           if answers else "")
        + "time.sleep(60)\n", encoding="utf-8")
    finished = []
    runner.run(sys.executable, [str(script)], tmp_path,
               on_finish=finished.append)
    assert runner._process.waitForStarted(5000)
    t0 = time.monotonic()
    while not log.exists() and time.monotonic() - t0 < 10:
        time.sleep(0.02)
    assert log.exists()
    return log, finished


def _wait(finished, s):
    from PyQt6.QtCore import QCoreApplication
    t0 = time.monotonic()
    while not finished and time.monotonic() - t0 < s:
        QCoreApplication.processEvents()
        time.sleep(0.01)
    return time.monotonic() - t0


def test_ending_cleanly_asks_first_and_does_not_kill(runner, tmp_path):
    log, finished = _child(runner, tmp_path, answers=True)
    runner.end_cleanly('{"cmd":"quit"}\n', timeout_ms=5000)
    _wait(finished, 10)
    assert finished == [255], "the helper's own exit, not a kill"
    assert log.read_text(encoding="utf-8") == \
        '{"cmd":"quit"}\nclosed cleanly\n'


def test_ending_cleanly_still_kills_a_helper_that_does_not_end(
        runner, tmp_path):
    log, finished = _child(runner, tmp_path, answers=False)
    runner.end_cleanly('{"cmd":"quit"}\n', timeout_ms=800)
    took = _wait(finished, 10)
    assert finished, "killed after the bounded wait"
    assert 0.6 < took < 8
    assert log.read_text(encoding="utf-8") == '{"cmd":"quit"}\n'


def test_the_restart_before_the_first_reading_closes_the_helper_cleanly(
        qapp, tmp_path, monkeypatch):
    from workflow.measure_manager import MeasureManager, MeasureParams
    monkeypatch.setattr(MeasureManager, "_refuse_system_port",
                        lambda self, *a, **k: False)

    class _Runner:
        def __init__(self):
            self.calls, self.aborted, self.ended = [], 0, []
            self.is_running = True

        def run(self, tool, args, cwd, on_line=None, on_finish=None,
                use_pty=False):
            self.calls.append((str(tool), list(args), on_finish))

        def abort(self):
            self.aborted += 1

        def end_cleanly(self, line, timeout_ms):
            self.ended.append((line, timeout_ms))

        def set_kill_courtesy(self, line):
            pass

        def write_stdin(self, text):
            pass

    runner = _Runner()
    m = MeasureManager(runner)
    finished = []
    p = MeasureParams(ti1_path=tmp_path / "chart.ti1",
                      engine_helper=tmp_path / "chromiq-chartread",
                      extra_args="-T 0.7")
    m.start(p, lambda _l: None, finished.append)
    q = MeasureParams(ti1_path=tmp_path / "chart.ti1",
                      engine_helper=tmp_path / "chromiq-chartread",
                      extra_args="-F u -T 0.7")
    assert m.relaunch_before_reading(q) is True
    assert runner.aborted == 0, "never a plain kill right after the open"
    assert len(runner.ended) == 1
    line, timeout_ms = runner.ended[0]
    assert json.loads(line) == {"cmd": "quit"} and line.endswith("\n")
    assert 1000 <= timeout_ms <= 15000, "bounded"
    # at the menu the quit asks "Abort? Are you sure?": answered, so the
    # helper closes the instrument (nothing read, nothing written)
    sent = []
    runner.write_stdin = sent.append
    m._handle_engine_line('{"event":"abort_confirm"}', lambda _l: None)
    m._handle_engine_line('{"event":"strip_ready","strip":"A"}',
                          lambda _l: None)
    assert [json.loads(x) for x in sent] == [{"cmd": "yes"}]
    # the new helper starts only once the old one has ended
    assert len(runner.calls) == 1
    runner.calls[-1][2](255)
    assert len(runner.calls) == 2 and finished == []


# ---------------------------------------------------------------------------
# B7: the key watchdog speaks the person's language
# ---------------------------------------------------------------------------
def test_the_key_watchdog_text_is_translated(qapp, monkeypatch):
    import ui.tabs.tab_measure as TM
    marked = []

    def fake_tr(text):
        marked.append(text)
        return "«" + text + "»"
    monkeypatch.setattr(TM, "tr", fake_tr)
    logged, flashed = [], []
    fake = SimpleNamespace(
        _stop_btn=SimpleNamespace(isEnabled=lambda: True),
        _last_chartread_output_ts=time.monotonic() - 60,
        _key_watchdog=SimpleNamespace(interval=lambda: 12000),
        _log=SimpleNamespace(appendPlainText=logged.append,
                             ensureCursorVisible=lambda: None),
        _flash_status=lambda text, **k: flashed.append(text))
    TM.TabMeasure._on_key_watchdog_timeout(fake)
    assert len(logged) == 1 and len(flashed) == 1
    assert "«" in logged[0] and logged[0].rstrip().endswith("»")
    assert flashed[0].startswith("«") and flashed[0].endswith("»")
    # every text of it is in the German catalogue
    from pathlib import Path
    de = json.loads((Path(__file__).resolve().parents[1] / "data" / "i18n"
                     / "de.json").read_text(encoding="utf-8"))
    assert marked
    for text in marked:
        assert text in de, text


# ---------------------------------------------------------------------------
# Review fixes (4.3.116)
# ---------------------------------------------------------------------------
def test_hidden_failures_are_not_called_a_timeout():
    """L1: the helper keeps at most CQ_UW_KEEP (4) failed transfers in the
    list; usb_failures counts them all. Failures nobody can see may be USB
    errors, so the old lost-connection text stays."""
    from workflow.measure_manager import coms_failure_is_timeout
    four = json.loads(json.dumps(TIMEOUT_EVENT))
    four["usb"] = [dict(TIMEOUT_EVENT["usb"][0]) for _ in range(4)]
    four["usb_failures"] = 4
    assert coms_failure_is_timeout(four) is True
    four["usb_failures"] = 6
    assert coms_failure_is_timeout(four) is False
    missing = json.loads(json.dumps(TIMEOUT_EVENT))
    del missing["usb_failures"]
    assert coms_failure_is_timeout(missing) is False


def _relaunching(tmp_path, monkeypatch):
    from workflow.measure_manager import MeasureManager, MeasureParams
    monkeypatch.setattr(MeasureManager, "_refuse_system_port",
                        lambda self, *a, **k: False)

    class _Runner:
        def __init__(self):
            self.calls, self.aborted, self.ended = [], 0, []
            self.is_running = True

        def run(self, tool, args, cwd, on_line=None, on_finish=None,
                use_pty=False):
            self.calls.append((str(tool), list(args), on_finish))

        def abort(self):
            self.aborted += 1

        def end_cleanly(self, line, timeout_ms):
            self.ended.append((line, timeout_ms))

        def set_kill_courtesy(self, line):
            pass

        def write_stdin(self, text):
            pass

    runner = _Runner()
    m = MeasureManager(runner)
    finished = []
    p = MeasureParams(ti1_path=tmp_path / "chart.ti1",
                      engine_helper=tmp_path / "chromiq-chartread",
                      extra_args="-T 0.7")
    m.start(p, lambda _l: None, finished.append)
    q = MeasureParams(ti1_path=tmp_path / "chart.ti1",
                      engine_helper=tmp_path / "chromiq-chartread",
                      extra_args="-F u -T 0.7")
    assert m.relaunch_before_reading(q) is True
    return m, runner, finished


def test_stop_during_the_clean_quit_ends_the_session(
        qapp, tmp_path, monkeypatch):
    """M1: Stop while the helper is being asked to quit: the session ends,
    and no new helper is started for it."""
    m, runner, finished = _relaunching(tmp_path, monkeypatch)
    m.abort()                                   # the user's Stop
    runner.calls[-1][2](62097)
    assert len(runner.calls) == 1, "no helper started for an ended session"
    assert finished == [62097]
    assert getattr(m, "_relaunch", None) is None


def test_quitting_the_app_during_the_clean_quit_starts_nothing(
        qapp, tmp_path, monkeypatch):
    """M1: the app quits during the wait (cleanup -> finished): no orphan
    helper behind the closing app."""
    m, runner, finished = _relaunching(tmp_path, monkeypatch)
    m.note_app_quitting()
    runner.calls[-1][2](9)
    assert len(runner.calls) == 1
    assert finished == [9]
