"""Issue 226 (Windows tester, X-Rite i1Pro 2), the Measure tab faults of 4.3.116.

From the tester's log of 19 Dec 2026 (ChromIQ 4.3.116):

1. The first measurement's calibration failed. Its failure flag,
   `_measure_failed`, was only ever put back at the END of a normal ending,
   and the failure window returned before that line, so the flag lived on:
   the next measurement, 504 patches kept with Save and stop, ended with
   "[ERROR] Measurement failed - see output above." Every failure flag is
   now cleared when a measurement starts.
2. The calibration that failed four times ("Measurement misread") was shown
   as "Nothing was measured" AND "Instrument Failed to Initialize" (unplug
   and replug): the instrument had opened; its calibration failed. It is now
   ONE window, M-CAL-START-FAILED, with the instrument's reason.
3. The question log named the Strip Read Failed window after a USB timeout
   M-STRIP-FAILED-COMS-DETAIL (its footnote) while it showed
   M-STRIP-FAILED-COMS-TIMEOUT.
4. A strip that failed four times with a communication failure and then read
   was logged once, as attempt=1; the failures were not logged at all.
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication              # noqa: E402

from tests.test_4416_226_comm import TIMEOUT_EVENT    # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    yield QApplication.instance() or QApplication([])


class _Settings:
    def __init__(self, **over):
        self._d = {"appearance": "dark", "measure_progress_bar": True}
        self._d.update(over)

    def get(self, key, default=None):
        return self._d.get(key, default)

    def set(self, key, value):
        self._d[key] = value


_TI2 = """CTI2

DESCRIPTOR "Argyll Calibration Target chart information 2"
COLOR_REP "iRGB"

NUMBER_OF_FIELDS 5
BEGIN_DATA_FORMAT
SAMPLE_ID SAMPLE_LOC RGB_R RGB_G RGB_B
END_DATA_FORMAT

NUMBER_OF_SETS {n}
BEGIN_DATA
{rows}END_DATA
"""

_TI3 = """CTI3

DESCRIPTOR "Argyll Calibration Target chart information 3"
DEVICE_CLASS "OUTPUT"
COLOR_REP "iRGB_XYZ"

NUMBER_OF_FIELDS 8
BEGIN_DATA_FORMAT
SAMPLE_ID SAMPLE_LOC RGB_R RGB_G RGB_B XYZ_X XYZ_Y XYZ_Z
END_DATA_FORMAT

NUMBER_OF_SETS {n}
BEGIN_DATA
{rows}END_DATA
"""


def _loc(i: int) -> str:
    return f"{chr(ord('A') + (i - 1) // 28)}{(i - 1) % 28 + 1}"


def _write(p: Path, template: str, n: int, extra: str) -> None:
    rows = "".join(f'{i} "{_loc(i)}" 0 0 0{extra}\n' for i in range(1, n + 1))
    p.write_text(template.format(n=n, rows=rows), encoding="utf-8")


def _chart(tmp_path: Path, measured: int = 46) -> Path:
    run = tmp_path / "runs" / "run1"
    run.mkdir(parents=True)
    ti1 = run / "test-chart.ti1"
    ti1.touch()
    _write(run / "test-chart.ti2", _TI2, 504, "")
    _write(run / "test-chart.ti3", _TI3, measured, " 1 1 1")
    return ti1


_TABS: list = []


@pytest.fixture(autouse=True)
def _no_session_outlives_its_test():
    yield
    from PyQt6 import sip
    app = QApplication.instance()
    while _TABS:
        tab = _TABS.pop()
        if sip.isdeleted(tab):
            continue
        tab._session_live = False
        app.removeEventFilter(tab)
        tab.deleteLater()


def _make_tab():
    from core.argyll_runner import ArgyllRunner
    from ui.tabs.tab_measure import TabMeasure
    s = _Settings()
    tab = TabMeasure(ArgyllRunner(s), s)
    _TABS.append(tab)
    return tab


@pytest.fixture
def windows(monkeypatch):
    """Every window raised, by title; none waits for an answer."""
    from PyQt6.QtWidgets import QDialog, QMessageBox
    shown: list = []
    monkeypatch.setattr(QMessageBox, "exec", lambda self: shown.append(
        (self.windowTitle(), self.text() + "\n" + self.informativeText())) or 0)
    monkeypatch.setattr(QDialog, "exec", lambda self: shown.append(
        (self.windowTitle(), "")) or 0)
    return shown


def _start_a_read(tab, monkeypatch):
    """The real `_on_start`, with only its questions and the reader stubbed."""
    from ui.tabs.tab_measure import TabMeasure
    started: list = []
    monkeypatch.setattr(TabMeasure, "_confirm_replacing_measurement",
                        lambda self: True)
    monkeypatch.setattr(TabMeasure, "_confirm_nonrandom_bidir",
                        lambda self, p: True)
    monkeypatch.setattr(TabMeasure, "_snapshot_verification_chart",
                        lambda self: True)
    monkeypatch.setattr(TabMeasure, "_read_builds_on_existing",
                        lambda self: False)
    monkeypatch.setattr(tab._manager, "start",
                        lambda *a, **k: started.append(True))
    tab._on_start()
    assert started, "the reader was never started"


def _a_good_ending(tab, ti1: Path, n: int = 504) -> None:
    """The reader wrote the measurement and exited 0 (Save and stop)."""
    ti3 = ti1.with_suffix(".ti3")
    _write(ti3, _TI3, n, " 1 1 1")
    before = tab._ti3_mtime_before
    if before is not None:
        os.utime(ti3, (before + 5, before + 5))
    tab._on_measure_done(0)


def _log_text(tab) -> str:
    return tab._log.toPlainText()


# --------------------------------------------------------------------------
# 1. every measurement starts clean
# --------------------------------------------------------------------------

@pytest.mark.parametrize("failure", ["init", "calibration", "coms_line"])
def test_a_failed_measurement_does_not_turn_the_next_one_into_an_error(
        tmp_path, monkeypatch, windows, failure):
    """The tester's log, L1530: the measurement after a failed one ended
    "[ERROR] Measurement failed" with 504 patches saved."""
    tab = _make_tab()
    ti1 = _chart(tmp_path)
    tab.set_ti1_path(ti1)

    _start_a_read(tab, monkeypatch)
    if failure == "init":
        tab._manager.inst_init_failed.emit("No response from device")
    elif failure == "calibration":
        tab._on_start_calibration_failed("Measurement misread", 4)
    else:
        tab._on_log_line("Communications failure")
    tab._on_measure_done(0)
    assert windows, "the failure was not shown at all"

    windows.clear()
    tab._log.clear()
    _start_a_read(tab, monkeypatch)
    _a_good_ending(tab, ti1)
    text = _log_text(tab)
    assert "[ERROR] Measurement failed" not in text, text
    assert "Measurement was interrupted" in text, text
    shown = " ".join(t + " " + x for t, x in windows)
    assert "Instrument Failed to Initialize" not in shown
    assert "The instrument could not be calibrated" not in shown


def test_every_failure_flag_is_cleared_at_start(tmp_path, monkeypatch):
    """Each window in `_on_measure_done` returns early, so a flag another
    window stepped over must not wait for the next measurement."""
    tab = _make_tab()
    ti1 = _chart(tmp_path)
    tab.set_ti1_path(ti1)
    tab._measure_failed = True
    tab._usb_claimed_by_vm = True
    tab._no_instrument = True
    tab._device_busy = True
    tab._instrument_disconnected = True
    tab._coms_init_failed_msg = "x"
    tab._inst_init_failed_msg = "x"
    tab._calibration_failed_msg = "x"
    tab._instrument_wrong_type = "x"
    tab._ccmx_load_failed_msg = "x"
    tab._mode_set_failed_msg = "x"
    tab._filter_refused = True
    _start_a_read(tab, monkeypatch)
    assert tab._measure_failed is False
    for name in ("_usb_claimed_by_vm", "_no_instrument", "_device_busy",
                 "_instrument_disconnected", "_filter_refused"):
        assert getattr(tab, name) is False, name
    for name in ("_coms_init_failed_msg", "_inst_init_failed_msg",
                 "_calibration_failed_msg", "_instrument_wrong_type",
                 "_ccmx_load_failed_msg", "_mode_set_failed_msg"):
        assert getattr(tab, name) is None, name


def test_a_genuine_failure_of_this_run_still_says_so(tmp_path, monkeypatch,
                                                     windows):
    tab = _make_tab()
    ti1 = _chart(tmp_path)
    tab.set_ti1_path(ti1)
    _start_a_read(tab, monkeypatch)
    tab._on_log_line("Communications failure")
    tab._on_measure_done(1)
    assert "[ERROR] Measurement failed" in _log_text(tab)


# --------------------------------------------------------------------------
# 2. a failed calibration is a failed calibration, once
# --------------------------------------------------------------------------

def _manager_run(tmp_path):
    from tests.test_engine_fallback import _start_engine_run
    return _start_engine_run(tmp_path)


def test_the_manager_reports_a_failed_calibration_as_one(tmp_path):
    from tests.test_engine_fallback import _drain_timers, _feed_engine
    from workflow.measure_manager import CAL_AUTO_RETRIES
    mgr, runner, lines, _finished = _manager_run(tmp_path)
    cal, init = [], []
    mgr.calibration_failed.connect(lambda *a: cal.append(a))
    mgr.inst_init_failed.connect(init.append)
    for _ in range(CAL_AUTO_RETRIES + 1):
        _feed_engine(mgr, {"event": "error", "kind": "cal_failed",
                           "detail": "Measurement misread"}, lines)
        _drain_timers()
    assert cal == [("Measurement misread", CAL_AUTO_RETRIES + 1)]
    assert init == [], "the instrument opened; it is not an init failure"
    # Argyll's own line after our quit is not a second failure
    mgr._handle_engine_line(
        "Calibration failed with error :'User hit Abort Key' (No device error)",
        lines.append)
    assert init == [] and len(cal) == 1


def test_the_failed_calibration_shows_its_own_window_once(
        tmp_path, monkeypatch, windows):
    """The log, L393-399: "Nothing was measured", then "Instrument Failed
    to Initialize". Now one window that says what failed and what to do."""
    tab = _make_tab()
    cues: list = []
    monkeypatch.setattr(tab, "_cue_window", cues.append)
    ti1 = _chart(tmp_path)
    tab.set_ti1_path(ti1)
    ti3 = ti1.with_suffix(".ti3")
    before = ti3.read_bytes()

    _start_a_read(tab, monkeypatch)
    tab._manager.calibration_failed.emit("Measurement misread", 4)
    tab._on_measure_done(0)

    assert len(windows) == 1, windows
    (_title, text), = windows       # (macOS shows no title on a box)
    assert text.startswith("The instrument could not be calibrated\n\n")
    assert "tried 4 times" in text
    assert "white calibration tile" in text and "still" in text
    assert "What the instrument reported: Measurement misread" in text
    assert f"Press {tab._start_button_name()} again" in text
    assert "unplug" not in text.lower() and "{" not in text
    assert cues == ["INSTRUMENT_ERROR"]
    # the previous measurement is back, exactly, and the log says so
    assert ti3.read_bytes() == before
    log_text = _log_text(tab)
    assert "Your previous measurement of 46 patches is put back" in log_text
    assert "[ERROR] The instrument could not be calibrated" in log_text
    assert "[ERROR] Measurement failed" not in log_text
    # a later ending says nothing more about it
    windows.clear()
    tab._on_measure_done(0)
    assert not any("could not be calibrated" in x for _t, x in windows)


def test_one_attempt_reads_as_one(tmp_path, monkeypatch, windows):
    tab = _make_tab()
    ti1 = _chart(tmp_path)
    tab.set_ti1_path(ti1)
    _start_a_read(tab, monkeypatch)
    tab._manager.calibration_failed.emit("", 1)
    tab._on_measure_done(0)
    (title, text), = windows
    assert "tried" not in text and "1 times" not in text
    assert "no reason given" in text


def test_a_fall_back_to_stock_chartread_forgets_the_engines_calibration(
        tmp_path, monkeypatch, windows):
    """The automatic quit lets stock chartread try (its own calibration):
    a good stock measurement must not end in the engine's window."""
    tab = _make_tab()
    ti1 = _chart(tmp_path)
    tab.set_ti1_path(ti1)
    _start_a_read(tab, monkeypatch)
    tab._manager.calibration_failed.emit("Measurement misread", 4)
    monkeypatch.setattr(type(tab), "_show_engine_fell_back_pending",
                        lambda self: None)
    tab._on_engine_fell_back("Measurement misread")
    _a_good_ending(tab, ti1)
    assert not any("could not be calibrated" in x for _t, x in windows)
    assert "[ERROR] Measurement failed" not in _log_text(tab)


# --------------------------------------------------------------------------
# 3. the question log names the text the window shows
# --------------------------------------------------------------------------

def test_the_timeout_window_is_logged_by_its_own_id(monkeypatch):
    from PyQt6.QtWidgets import QDialog

    from core import question_log
    from core.argyll_runner import ArgyllRunner
    from ui.tabs.tab_measure import TabMeasure
    s = _Settings()
    tab = TabMeasure(ArgyllRunner(s), s)
    _TABS.append(tab)
    monkeypatch.setattr(type(tab._manager), "engine_active",
                        property(lambda self: True))
    tab._engine_read = {"A": False, "B": False}
    tab._current_strip_letter = "A"
    monkeypatch.setattr(tab._manager, "send_key", lambda k: None)
    monkeypatch.setattr(tab, "_arm_key_watchdog", lambda: None)
    monkeypatch.setattr(tab, "_on_strip_error_sound", lambda *_a: None)
    seen: list = []

    def run(dlg):
        seen.append(question_log.message_id_of(dlg))
        dlg.done(0)
        return 0
    monkeypatch.setattr(QDialog, "exec", run)
    # the event itself raises the window (strip_error -> _on_strip_error)
    tab._manager._handle_engine_line(json.dumps(TIMEOUT_EVENT),
                                     lambda _l: None)
    assert tab._manager.last_coms_timeout is True
    assert seen == ["M-STRIP-FAILED-COMS-TIMEOUT"]


def test_a_footnote_never_names_a_window():
    from PyQt6.QtWidgets import QDialog, QLabel

    from core import question_log
    from workflow import measurement_messages as M
    dlg = QDialog()
    t, b = M.M_STRIP_FAILED_OTHER.render(reason="misread")
    bt, bb = M.M_STRIP_FAILED_BUTTON.render()
    QLabel(f"{t} {b} {bt} {bb}", dlg)
    assert question_log.message_id_of(dlg) == "M-STRIP-FAILED-OTHER"
    assert M.M_STRIP_FAILED_COMS_DETAIL.id in M.WINDOW_PART_IDS
    dlg.deleteLater()


# --------------------------------------------------------------------------
# 4. every attempt at a strip is a strip line, and the count is true
# --------------------------------------------------------------------------

def test_a_communication_failure_is_an_attempt(caplog):
    from tests.test_the_app_log_tells_each_strip import (_events, _feed,
                                                         _manager, _patches)
    m = _manager()
    with caplog.at_level(logging.INFO, logger="chromiq.events"):
        for _ in range(4):          # E, in the tester's log: four timeouts
            _feed(m, {"event": "strip_ready", "strip": "E"})
            _feed(m, TIMEOUT_EVENT)
        _feed(m, {"event": "strip_ready", "strip": "E"})
        _feed(m, {"event": "strip_read", "strip": "E", "worst_de": 1.0,
                  "patches": _patches("E")})
    lines = _events(caplog, "strip")
    assert len(lines) == 5, lines
    for n, ln in enumerate(lines[:4], 1):
        assert ln.startswith(f"strip: id=E attempt={n} result=refused "
                             "reason=coms"), ln
        assert "timeout=on" in ln and "usb_step=measurement_read" in ln
    assert lines[4].startswith("strip: id=E attempt=5 result=kept"), lines[4]


# --------------------------------------------------------------------------
# review of 4.3.117 (B1, S1, S2, S3, N2)
# --------------------------------------------------------------------------
def _engine_session(tab, monkeypatch):
    """The tab's own manager, after Start, as an engine session (no process):
    every command it sends is recorded instead of written."""
    from workflow.measure_manager import CAL_AUTO_RETRIES
    m = tab._manager
    m._engine_active = True
    m._user_quit = False
    m._cal_auto_retries = CAL_AUTO_RETRIES
    m._cal_retries_left = CAL_AUTO_RETRIES
    sent: list = []
    monkeypatch.setattr(m, "send_command", lambda c: sent.append(c))
    monkeypatch.setattr(m, "send_key", lambda k: sent.append(k))
    return m, sent


def _feed_tab(tab, ev) -> None:
    tab._manager._handle_engine_line(json.dumps(ev), tab._on_log_line)


def _a_calibration_fails_mid_session(tab, monkeypatch, tmp_path):
    """Two strips read, then a strip asks for a recalibration that fails four
    times; on our quit the helper writes the readings and exits 0."""
    from tests.test_engine_fallback import _drain_timers
    from tests.test_the_app_log_tells_each_strip import _patches
    from workflow.measure_manager import CAL_AUTO_RETRIES
    ti1 = _chart(tmp_path)
    tab.set_ti1_path(ti1)
    _start_a_read(tab, monkeypatch)
    m, sent = _engine_session(tab, monkeypatch)
    log_from = len(_log_text(tab).splitlines())
    for strip in ("A", "B"):
        _feed_tab(tab, {"event": "strip_ready", "strip": strip})
        _feed_tab(tab, {"event": "strip_read", "strip": strip, "worst_de": 1.0,
                        "patches": _patches(strip, 28)})
    _feed_tab(tab, {"event": "strip_ready", "strip": "C"})
    for _ in range(CAL_AUTO_RETRIES + 1):
        _feed_tab(tab, {"event": "error", "kind": "cal_failed",
                        "detail": "Measurement misread"})
        _drain_timers()
    _a_good_ending(tab, ti1, n=56)
    lines = [ln for ln in _log_text(tab).splitlines()[log_from:] if ln.strip()]
    return sent, lines


#: What 4.3.116 (5ffa09b85) showed and wrote for `_a_calibration_fails_mid_
#: session`, recorded by running that helper on the 4.3.116 tree: the
#: "Instrument Failed to Initialize" window, and these panel lines from the
#: first calibration failure on.
MID_SESSION_4316_WINDOWS = ["Instrument Failed to Initialize"]
MID_SESSION_4316_LOG_TAIL = [
    "[Engine] Calibration didn't succeed (Measurement misread). Trying again automatically — attempt 1 of 3. Leave the instrument where it is.",
    "[Engine] Calibration didn't succeed (Measurement misread). Trying again automatically — attempt 2 of 3. Leave the instrument where it is.",
    "[Engine] Calibration didn't succeed (Measurement misread). Trying again automatically — attempt 3 of 3. Leave the instrument where it is.",
    "[Engine] Calibration did not succeed after 4 attempts. Stopping here so you can check the instrument.",
]
MID_SESSION_4316_SENT = [{"cmd": "quit"}]


def test_a_calibration_failing_mid_session_ends_exactly_as_in_4316(
        tmp_path, monkeypatch, windows):
    """Review B1: once something was read, "nothing was measured" would be
    untrue. That ending is what 4.3.116 did, window for window, line for
    line."""
    tab = _make_tab()
    sent, lines = _a_calibration_fails_mid_session(tab, monkeypatch, tmp_path)
    assert [t for t, _x in windows] == MID_SESSION_4316_WINDOWS, windows
    tail = lines[next(i for i, ln in enumerate(lines)
                      if "Calibration didn't succeed" in ln):]
    assert tail == MID_SESSION_4316_LOG_TAIL, tail
    assert sent == MID_SESSION_4316_SENT, sent
    assert not any("could not be calibrated" in x for _t, x in windows)


def test_the_manager_reports_a_mid_session_failure_as_before(tmp_path):
    from tests.test_engine_fallback import _drain_timers, _feed_engine
    from tests.test_the_app_log_tells_each_strip import _patches
    from workflow.measure_manager import CAL_AUTO_RETRIES
    mgr, runner, lines, _finished = _manager_run(tmp_path)
    cal, init = [], []
    mgr.calibration_failed.connect(lambda *a: cal.append(a))
    mgr.inst_init_failed.connect(init.append)
    _feed_engine(mgr, {"event": "strip_ready", "strip": "A"}, lines)
    _feed_engine(mgr, {"event": "strip_read", "strip": "A", "worst_de": 1.0,
                       "patches": _patches("A")}, lines)
    for _ in range(CAL_AUTO_RETRIES + 1):
        _feed_engine(mgr, {"event": "error", "kind": "cal_failed",
                           "detail": "Measurement misread"}, lines)
        _drain_timers()
    assert cal == [] and init == ["Measurement misread"]


def test_a_stop_during_the_calibration_shows_no_failure_window(tmp_path):
    """Review S2: the user pressed Stop while the instrument calibrated. The
    ending is theirs (Stop's window); no failure window follows it, and the
    log names the true attempt."""
    from tests.test_engine_fallback import _drain_timers, _feed_engine
    mgr, runner, lines, _finished = _manager_run(tmp_path)
    cal, init = [], []
    mgr.calibration_failed.connect(lambda *a: cal.append(a))
    mgr.inst_init_failed.connect(init.append)
    _feed_engine(mgr, {"event": "error", "kind": "cal_failed",
                       "detail": "Measurement misread"}, lines)
    _drain_timers()
    mgr._user_quit = True                     # Stop, during the retry
    with _caplog_records() as recs:
        _feed_engine(mgr, {"event": "error", "kind": "cal_failed",
                           "detail": "Measurement misread"}, lines)
    assert cal == [] and init == []
    said = [r.getMessage() for r in recs]
    assert any("after the measurement was stopped (attempt 2)" in s
               for s in said), said


class _caplog_records:
    """The manager's log records while the block runs."""
    def __enter__(self):
        self.records: list = []
        self._h = logging.Handler()
        self._h.emit = self.records.append
        self._lg = logging.getLogger("workflow.measure_manager")
        self._old = self._lg.level
        self._lg.setLevel(logging.INFO)
        self._lg.addHandler(self._h)
        return self.records

    def __exit__(self, *_exc):
        self._lg.removeHandler(self._h)
        self._lg.setLevel(self._old)


@pytest.mark.parametrize("how", ["missing_copy", "empty_file"])
def test_a_measurement_that_could_not_be_put_back_is_explained(
        tmp_path, monkeypatch, windows, how):
    """Review S3: when the earlier measurement could not be put back,
    "kept exactly as it was" would be untrue, so the ending is 4.3.116's:
    the window about the "old" folder (when there is an empty file) and
    Instrument Failed to Initialize."""
    tab = _make_tab()
    ti1 = _chart(tmp_path)
    tab.set_ti1_path(ti1)
    _start_a_read(tab, monkeypatch)
    displaced = tab._displaced_measurement
    assert displaced is not None
    for f in list(displaced.iterdir()):      # the copy is gone
        f.unlink()
    ti3 = ti1.with_suffix(".ti3")
    if how == "empty_file":
        _write(ti3, _TI3, 0, " 1 1 1")
    elif ti3.exists():
        ti3.unlink()
    tab._manager.calibration_failed.emit("Measurement misread", 4)
    tab._on_measure_done(0)
    titles = [t for t, _x in windows]
    texts = " ".join(x for _t, x in windows)
    assert "kept exactly as it was" not in texts
    assert titles[-1] == "Instrument Failed to Initialize", windows
    if how == "empty_file":          # (macOS shows no title on a box)
        assert len(windows) == 2, windows
        assert windows[0][1].startswith(
            "That session ended before any patch was read"), windows
        assert "\u201cold\u201d folder" in windows[0][1]


def test_the_coms_line_comes_before_the_answer_to_its_window(caplog):
    """Review S1: the Strip Read Failed window runs inside strip_error's slot;
    Skip Strip pressed there is the NEXT decision, logged after the refusal."""
    from tests.test_the_app_log_tells_each_strip import _events, _feed, _manager
    m = _manager()
    m.strip_error.connect(lambda _msg: m.skip_current_strip())
    with caplog.at_level(logging.INFO, logger="chromiq.events"):
        _feed(m, {"event": "strip_ready", "strip": "E"})
        _feed(m, TIMEOUT_EVENT)
    lines = _events(caplog, "strip")
    assert len(lines) == 2, lines
    assert lines[0].startswith("strip: id=E attempt=1 result=refused reason=coms"), lines
    assert lines[1].startswith("strip: id=E attempt=2 result=skipped"), lines


def test_a_coms_failure_patch_by_patch_names_the_patch(caplog):
    """Review N2: in patch mode the line names the patch the reader is on."""
    from tests.test_the_app_log_tells_each_strip import _events, _feed, _manager
    m = _manager()
    m._spot_mode = True
    with caplog.at_level(logging.INFO, logger="chromiq.events"):
        _feed(m, {"event": "spot_ready", "id": "17", "loc": "A17"})
        _feed(m, TIMEOUT_EVENT)
    lines = _events(caplog, "strip")
    assert lines and lines[0].startswith("strip: id=A17 attempt=1 result=refused"), lines
