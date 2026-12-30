"""4.3.140: after Esc and an answer that goes on (Resume, Keep measuring, a window closed),
ChromIQ no longer believes that the person is ending the measurement
(docs/design/measurement_exit_strategy.md, note 18).

`MeasureManager.send_key` notes Esc as an ending before anybody was asked, and nothing took that
note back. A calibration that failed later got neither a retry nor a window, and the reader waited
for ever; a refused first pass of a dual scan opened a window that otherwise never comes.

The real Measure tab and ChromIQ's real reader on its replay instrument. No sound is played.
"""
from __future__ import annotations

import json
import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tests.helpers.stock_reader import chart, reader, rows, sit    # noqa: E402,F401
from tests.test_4434_all_read_never_over_a_question import (       # noqa: E402
    KEEP, Reads, averaging, calibration, ordinary, patches, verification)
from tests.test_dual_refused_pass_one_asks_no_second import (      # noqa: E402
    _live_tab, _refused_pass_one)

pytestmark = pytest.mark.skipif(sys.platform == "win32",
                                reason="the simulated reader is built on macOS and Linux")

INTERRUPTED, ABORT = "Strip Read Interrupted", "Stop measuring?"
KINDS = [(ordinary, False), (averaging, False), (verification, False), (calibration, False),
         (patches, True)]
IDS = [k[0].__name__ for k in KINDS]


@pytest.fixture(autouse=True)
def _quiet(monkeypatch):
    monkeypatch.setenv("CHROMIQ_ENGINE_MUTE", "1")


@pytest.fixture(autouse=True)
def _no_pause_before_a_retry(monkeypatch):
    import workflow.measure_manager as MM
    monkeypatch.setattr(MM, "CAL_RETRY_PAUSE_MS", 5)


def _esc(r, *titles):
    """Esc, and every window it raises answered, until the reader offers the unit again."""
    seen, had = r.events.count(r.menu), len(r.s.windows)
    r.s.press_esc()
    r.s.spin(lambda: r.events.count(r.menu) > seen, what="the same strip or patch again")
    r.s.pause(0.1)
    assert r.s.windows[had:] == list(titles)


def _failing_calibration(r):
    """The reader needs a calibration in mid-measurement and it fails each time. The replay
    instrument cannot do that, so its events are played in and the answers recorded."""
    m, sent, told, lines = r.s.m, [], [], []
    m.send_command, real = sent.append, m.send_command
    m.inst_init_failed.connect(told.append)
    try:
        for n in range(1, 5):
            m._handle_engine_line(json.dumps({"event": "error", "kind": "cal_failed",
                                              "detail": "Measurement misread"}), lines.append)
            r.s.spin(lambda n=n: len(sent) >= n, 5, what=f"answer {n} to the reader")
    finally:
        m.send_command = real
        m.inst_init_failed.disconnect(told.append)
    return [c["cmd"] for c in sent], told


@pytest.mark.parametrize("setup, patch", KINDS, ids=IDS)
def test_a_calibration_that_fails_after_resume_is_answered_and_told(sit, setup, patch):  # noqa: F811
    r = Reads(sit, "chromiq", patch=patch, scan_ms=20, answers={INTERRUPTED: "Resume",
                                                                KEEP: "Save and stop"})
    setup(r.s)
    r.read(1)
    _esc(r, INTERRUPTED)
    sent, told = _failing_calibration(r)
    assert sent == ["retry", "retry", "retry", "quit"]
    assert r.s.m.ended_by_the_user is False
    assert told == ["Measurement misread"]        # its window comes when the reader has ended
    r.s.stop()
    r.s.ended()


@pytest.mark.parametrize("patch", [False, True], ids=["strips", "patches"])
@pytest.mark.parametrize("way", ["Give Up, Keep measuring", "closed"])
def test_every_other_way_back_from_the_interruption(sit, way, patch):    # noqa: F811
    answers = {INTERRUPTED: "Give Up", KEEP: "Keep measuring"}
    r = Reads(sit, "chromiq", patch=patch, scan_ms=20, answers=answers)
    r.read(1)
    if way == "closed":
        def close(title):
            if title != INTERRUPTED:
                return False
            r.s.windows.append(title)
            r.s.app.activeModalWidget().reject()             # the X, or Esc
            return True
        r.s.hold = close
        _esc(r, INTERRUPTED)
    else:
        _esc(r, INTERRUPTED, KEEP)
    assert r.s.m.ended_by_the_user is False
    # ...and the measurement does go on, and can still be saved
    r.s.hold = None
    r.read(1)
    r.s.answers[KEEP] = "Save and stop"
    r.s.stop()
    r.s.ended()
    assert rows(r.s.ti3) == (2 if patch else 42)
    assert r.s.m.ended_by_the_user is True and r.s.codes == [0]


@pytest.mark.parametrize("answer, then, goes_on", [
    ("No", None, True), ("Yes", "Keep measuring", True), ("Yes", "Discard and stop", False)])
def test_the_abort_question(sit, answer, then, goes_on):                 # noqa: F811
    """The reader's own "Abort?" (values typed in): its answers, on a running session."""
    r = Reads(sit, "chromiq", scan_ms=20, answers={ABORT: answer, KEEP: then})
    r.read(1)
    r.s.m._user_quit = True                       # the Esc that brought the question
    r.s._do(r.s.tab._on_abort_confirm, "the abort question")
    assert r.s.m.ended_by_the_user is not goes_on
    if goes_on:
        r.s.answers[KEEP] = "Discard and stop"
        r.s.stop()
    r.s.ended()


@pytest.mark.parametrize("which", ["argyll", "chromiq"])
def test_stop_then_keep_measuring(sit, which):                           # noqa: F811
    r = Reads(sit, which, scan_ms=20, answers={KEEP: "Keep measuring"})
    r.read(1)
    r.end()
    assert r.s.m.ended_by_the_user is False
    r.read(1)
    r.s.answers[KEEP] = "Discard and stop"
    r.end()
    r.s.ended()
    assert r.s.m.ended_by_the_user is True


@pytest.mark.parametrize("how", ["discard", "aborted", "app closes", "saving", "answered"])
def test_an_ending_stays_an_ending(sit, how):                            # noqa: F811
    """A window that is closed BY the ending answers "Resume" too: it must take nothing back."""
    r = Reads(sit, "chromiq", scan_ms=20, answers={KEEP: "Discard and stop"})
    r.read(1)
    m = r.s.m
    if how == "discard":
        m.abort()
    elif how == "aborted":
        m._handle_engine_line('{"event":"aborted"}', r.s.lines.append)
    elif how == "app closes":
        m.note_app_quitting()
    else:
        m._user_quit = True
        if how == "saving":
            m._save_partial_state = "wait_give_up_prompt"
        else:
            m.mark_ending_answered()
    m.measuring_goes_on()
    assert m.ended_by_the_user is True
    if how != "discard":
        m.abort()
    r.s.ended()


def test_a_new_measurement_starts_clean(sit):                            # noqa: F811
    first = Reads(sit, "chromiq", scan_ms=20, answers={KEEP: "Discard and stop"})
    first.read(1)
    first.s.stop()
    first.s.ended()
    r = Reads(sit, "chromiq", scan_ms=20, answers={INTERRUPTED: "Resume", KEEP: "Discard and stop"})
    r.read(1)
    _esc(r, INTERRUPTED)
    assert r.s.m.ended_by_the_user is False
    r.s.stop()
    r.s.ended()


@pytest.mark.parametrize("window", ["_on_strip_interrupted", "strip failed"])
def test_a_refused_first_pass_after_going_on_opens_no_window(
        qapp, tmp_path, monkeypatch, window):
    """The dual scan: one failure sound, Retry sent by the tab, pass 1 again. Verification and
    calibration take the same path: nothing in it asks for the run type."""
    import core.sound as snd
    from ui.tabs.tab_measure import TabMeasure
    tab, keys, windows = _live_tab(tmp_path, monkeypatch)
    monkeypatch.setattr(type(tab._runner), "is_running", property(lambda self: True))
    tab._dual_pass_one("A")
    tab._manager._user_quit = True                # Esc
    if window == "_on_strip_interrupted":
        tab._on_strip_interrupted()               # closed: Resume
    else:
        tab._on_strip_error("Misread", button=True)          # closed: Retry
    windows.clear()
    keys.sent.clear()
    tab._sound.played.clear()
    _refused_pass_one(tab)
    tab._on_strip_error("Too many patches", button=True)
    assert windows == [] and keys.sent == ["\r"]
    assert tab._sound.played == [snd.STRIP_FAIL]
    # a good one is heard again, and an Esc while it is read still silences it
    tab._dual_pass_one("A")
    tab._on_dual_pass({"strip": "A", "pass": "uv", "of": 2, "lamp_ok": True})
    assert tab._sound.played[-1] == snd.DUAL_PASS_ONE_OK
    n = len(tab._sound.played)
    tab._manager._user_quit = True
    tab._on_dual_pass({"strip": "B", "pass": "uv", "of": 2, "lamp_ok": True})
    assert len(tab._sound.played) == n
    assert not hasattr(TabMeasure, "_dual_quit_at_prompt")
    tab.close()
