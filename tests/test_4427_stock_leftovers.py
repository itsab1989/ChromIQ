"""4.3.127: three things the reviews of 4.3.126 left open with the ORIGINAL
ArgyllCMS chartread (ChromIQ's own reading engine switched off).

1. Quitting ChromIQ while "Calibration Required" was open asked "Keep what you
   have measured so far?" twice. The quit closes the open window first
   (`QApplication.closeAllWindows`), and that window took it for its own Cancel.
2. A line of chartread's that arrived in two pieces, more than 0.15 s apart, was
   not recognised: neither piece alone is the prompt.
3. After a calibration that failed the window did not come back; only the log
   said "Hit any key to retry".

The reader is ArgyllCMS's own code with a simulated instrument
(native/chartread_helper/tests/stock_chartread_sim.c).
"""
from __future__ import annotations

import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tests.helpers.stock_reader import (                  # noqa: E402,F401
    chart, reader, rows, sit)

pytestmark = pytest.mark.skipif(sys.platform == "win32",
                                reason="the simulated reader is built on macOS and Linux")

KEEP = "Keep what you have measured so far?"
CAL = "Calibration Required"
HOW = "Calibration Complete: How to Measure"
FAILED = "Strip Read Failed"


# --- 1. quitting while "Calibration Required" is open -----------------------

class Quit:
    """Quits ChromIQ while the window is open, as `Sitting.hold`.

    A quit closes the open window first (`QApplication.closeAllWindows`) and
    then asks the main window; *beside*: the main window is asked alone."""

    def __init__(self, beside=False):
        self.beside, self.begun, self.may_close = beside, False, []

    def __call__(self, title):
        from PyQt6.QtCore import QTimer
        if title != CAL or self.may_close:
            return False
        if not self.begun:
            self.begun = True
            QTimer.singleShot(100, self.go)
        return True

    def go(self):
        from PyQt6.QtWidgets import QApplication
        w = QApplication.activeModalWidget()
        tab = w.parent()
        if not self.beside:
            w.close()
        self.may_close.append(tab.confirm_quit_during_measurement())


def quit_at_the_calibration(sit, answer, patch=False, beside=False):
    """One good read, then the quit while the next one wants a calibration."""
    s = sit(patch_mode=patch, plan="ok,cal", dial=True,
            answers={KEEP: answer, HOW: "", CAL: "Start Calibration"})
    s.read()
    s.sent.clear()
    s.hold = Quit(beside)
    s.push_button()
    return s


@pytest.mark.parametrize("patch", [False, True])
def test_discard_at_a_quit_asks_once(sit, patch):
    s = quit_at_the_calibration(sit, "Discard and stop", patch)
    s.ended()
    s.pause(0.6)
    assert s.hold.may_close == [True]
    assert s.windows == [KEEP] and rows(s.ti3) == 0
    assert set(s.sent) <= {"\x1b", "q"} and s.codes[0] >= 0


def test_keep_measuring_at_a_quit_asks_once_and_the_calibration_is_asked_again(sit):
    s = quit_at_the_calibration(sit, "Keep measuring")
    s.wait_for(s.MENU, 3)
    assert s.hold.may_close == [False] and s.windows == [KEEP, CAL, HOW]
    s.read()
    s.answers[KEEP] = "Save and stop"
    s.press_esc()
    s.ended()
    assert rows(s.ti3) == 42


def test_save_at_a_quit_asks_once_and_then_for_the_calibration(sit):
    s = quit_at_the_calibration(sit, "Save and stop")
    s.ended()
    assert s.hold.may_close == [False]
    assert s.windows == [KEEP, CAL] and rows(s.ti3) == 21 and s.codes == [0]


@pytest.mark.parametrize("beside", [False, True])
def test_after_a_quit_that_was_called_off_cancel_still_asks(sit, beside):
    s = quit_at_the_calibration(sit, "Keep measuring", beside=beside)

    def after(title):
        if title == CAL and quits.may_close:
            s.answers.update({KEEP: "Discard and stop", CAL: "Cancel Measurement"})
        return quits(title)
    quits, s.hold = s.hold, after
    s.ended()
    assert s.windows == [KEEP, CAL, KEEP] and rows(s.ti3) == 0


def test_with_nothing_read_a_quit_asks_nothing(sit):
    quits = Quit()
    s = sit(start_cal=True, dial=True, hold=quits)
    s.ended()
    assert quits.may_close == [True] and s.windows == []


@pytest.mark.parametrize("way", ["stop", "quit"])
def test_the_question_goes_when_the_measurement_ends(sit, way):
    """It said "ChromIQ can write them now" about a reader that was gone."""
    from PyQt6.QtCore import QTimer
    s = sit()
    s.read()

    def reader_dies(title):
        if s.tab._runner.is_running:
            QTimer.singleShot(0, s.tab._runner.abort)
        else:
            s.tab._close_measurement_windows()      # the end of every session
        return True
    s.hold = reader_dies
    if way == "stop":
        s.stop()
    else:
        assert s.quit() is True         # nothing is left to keep measuring
    s.ended()
    assert s.windows == []


# --- 2. a line that arrives in two pieces -----------------------------------

def test_a_split_menu_is_still_the_menu(sit):
    named = []
    s = sit(split="Ready to read strip pass", answers={KEEP: "Save and stop"})
    s.m.stripe_changed.connect(named.append)
    s.read(2)
    s.press_esc()
    s.ended()
    assert rows(s.ti3) == 42 and s.sent == ["d", "y"]
    assert named and "".join(named) == "".join(sorted(set(named))), named


def test_a_split_give_up_prompt_is_answered(sit):
    s = sit(plan="ok,misread", split="any other key to retry",
            answers={KEEP: "Save and stop", FAILED: "Save and stop"})
    s.read()
    s.push_button()
    s.ended()
    assert s.windows == [FAILED] and rows(s.ti3) == 21


@pytest.mark.parametrize("words", ["Strip read failed", "due to misread"])
def test_a_split_failure_opens_its_window_once(sit, words):
    s = sit(plan="ok,misread", split=words,
            answers={KEEP: "Save and stop", FAILED: "Retry"})
    s.read()
    s.push_button()
    s.wait_for(s.MENU, 3)
    s.pause(1.5)
    assert s.windows == [FAILED]
    s.press_esc()
    s.ended()
    assert rows(s.ti3) == 21


@pytest.mark.parametrize("words", ["Strip read OK", "Are you sure [y/n]"])
def test_a_split_answer_counts_once(sit, words):
    reads = []
    s = sit(split=words, answers={KEEP: "Save and stop"})
    s.m.stock_strip_read.connect(lambda ev: reads.append(ev["strip"]))
    s.read(2)
    assert reads == ["A", "B"] and s.m.readings_this_session == 42
    s.press_esc()
    s.ended()
    assert rows(s.ti3) == 42 and s.sent == ["d", "y"]


@pytest.mark.parametrize("patch", [False, True])
def test_split_words_change_nothing_patch_by_patch(sit, patch):
    s = sit(patch_mode=patch, split="Ready to read", split_ms=500,
            answers={KEEP: "Save and stop"})
    s.read(2)
    s.press_esc()
    s.ended()
    assert rows(s.ti3) == 2 * (1 if patch else 21)


# Longer than the 1 s ChromIQ first allowed (review of 2026-12-24).
LONG = pytest.mark.parametrize("ms", [1400, 3000])


@LONG
@pytest.mark.parametrize("patch,words", [
    (False, "Strip read OK"), (False, "Ready to read strip pass"),
    (False, "any other key to start"), (True, "Patch read OK"),
    (True, "Ready to read patch"), (True, "<return> or <space> to read")])
def test_a_long_pause_loses_no_reading_and_no_key(sit, patch, words, ms):
    s = sit(patch_mode=patch, split=words, split_ms=ms,
            answers={KEEP: "Save and stop"})
    s.read()
    s.press_esc()
    s.ended(25)
    assert s.windows == [KEEP] and s.sent == ["d", "y"]
    assert rows(s.ti3) == s.m.readings_this_session == (1 if patch else 21)


@LONG
def test_a_long_pause_in_the_question_about_unread_patches(sit, ms):
    s = sit(split="At least one unread patch", split_ms=ms,
            answers={KEEP: "Save and stop"})
    s.read()
    s.press_esc()
    s.ended(25)
    assert s.windows == [KEEP] and s.sent == ["d", "y"] and rows(s.ti3) == 21


@LONG
@pytest.mark.parametrize("words", [
    "Strip read failed", "to give up, any other", "any other key to retry"])
def test_a_long_pause_at_a_failure(sit, words, ms):
    s = sit(plan="ok,misread", split=words, split_ms=ms,
            answers={KEEP: "Save and stop", FAILED: "Retry"})
    s.read()
    s.push_button()
    s.wait_for("Ready to read", 3)
    s.pause(ms / 1000 + 0.3)
    assert s.windows == [FAILED] and s.sent == ["\r"]
    s.press_esc()
    s.ended(25)
    assert rows(s.ti3) == 21 and s.sent == ["\r", "d", "y"]


@LONG
def test_a_long_pause_while_saving_sends_one_r(sit, ms):
    """The read fails after "Save and stop": one answer to one question."""
    s = sit(plan="ok,misread", split="to give up, any other", split_ms=ms,
            scan_ms=1500, answers={KEEP: "Save and stop"})
    s.read()
    s.push_button()
    s.pause(0.6)
    s.press_esc()
    s.ended(30)
    assert s.windows == [KEEP] and rows(s.ti3) == 21
    assert s.sent.count("r") == 1


# 4.3.129: the window opens at "Strip read failed ...", and the prompt itself was
# not here yet. "Retry" went out at once, so the prompt was answered twice: the
# second key started a read at the menu (63 patches in the file instead of 21).

FAULTS = ["misread", "coms", "other"]
PROMPT = "give up, any other"


def fails_while_asked(sit, outcome, window="Retry", keep="Save and stop"):
    """Esc's question is open, the read fails, its window is answered, and then
    the question, all before chartread's prompt has come whole."""
    s = sit(plan="ok," + outcome, scan_ms=500, split=PROMPT, split_ms=1500,
            answers={KEEP: keep, FAILED: window})
    s.read()
    s.sent.clear()
    s.push_button()
    s.pause(0.2)
    s.hold = lambda title: title == KEEP and FAILED not in s.windows
    s.press_esc()
    assert s.windows == [FAILED, KEEP] or s.windows == [KEEP, FAILED]
    assert "to retry" not in s.text and s.sent == []    # nothing goes out yet
    return s


@pytest.mark.parametrize("outcome", FAULTS)
def test_one_prompt_gets_one_key(sit, outcome):
    s = fails_while_asked(sit, outcome)
    s.ended()
    assert s.sent == ["\r", "d", "y"] and rows(s.ti3) == 21 and s.codes == [0]


@pytest.mark.parametrize("outcome", FAULTS)
def test_one_prompt_gets_one_key_when_discarding(sit, outcome):
    s = fails_while_asked(sit, outcome, keep="Discard and stop")
    s.ended()
    assert s.sent == ["q"] and rows(s.ti3) == 0 and s.codes[0] >= 0


def test_skip_waits_for_the_prompt_too(sit):
    s = sit(plan="ok,misread", split=PROMPT, split_ms=1500,
            answers={KEEP: "Save and stop", FAILED: "Skip"})
    s.read()
    s.push_button()
    s.spin(lambda: s.windows == [FAILED], what="the window")
    assert s.sent == []
    s.wait_for("Ready to read strip pass C")
    assert s.sent == ["\r", "f"]
    s.press_esc()
    s.ended()
    assert rows(s.ti3) == 21


def test_use_anyway_is_kept_when_the_save_comes_at_once(sit):
    """The answer in the window counts: the strip is kept, then saved."""
    s = sit(plan="ok,white", split="to use it anyway", split_ms=1500,
            answers={KEEP: "Save and stop"})
    s.read()
    s.push_button()
    s.spin(lambda: s.m._stock_asking == "give_up", what="the warning")
    s.m.send_key("\r")
    s.press_esc()
    s.ended()
    assert s.sent == ["\r", "d", "y"]
    assert rows(s.ti3) == 42


def test_the_last_key_ends_with_its_session(sit):
    """A line of the next session is not taken for the echo of an old key."""
    s = sit(answers={KEEP: "Save and stop"})
    s.read()
    s.press_esc()
    s.ended()
    assert s.m._stock_last_key == "y"
    s.m._prepare_stock_count(False)
    assert s.m._stock_last_key == ""


@LONG
@pytest.mark.parametrize("words", [
    "calibration position", "Q to abort", "Calibration failed",
    "Hit any key to retry", "Calibration complete"])
def test_a_long_pause_in_a_calibration(sit, words, ms):
    s = sit(start_cal=True, dial=True, cal="fail,ok", split=words, split_ms=ms,
            answers={CAL: "Start Calibration", HOW: "", KEEP: "Save and stop"},
            ready="Set instrument")
    s.wait_for(s.MENU)
    assert s.windows == [CAL, CAL, HOW]
    assert "Simulated fault (simulated)" in s.said[1]
    s.read()
    s.press_esc()
    s.ended(25)
    assert rows(s.ti3) == 21


def saving_at_an_i1pros_calibration(sit, split, ms):
    """One strip is read; the next one wants a calibration, whose question
    chartread prints with a pause. No window by itself for an i1Pro."""
    s = sit(plan="ok,cal", split=split, split_ms=ms,
            answers={KEEP: "Save and stop", CAL: "Start Calibration"})
    s.read()
    return s


@LONG
def test_the_key_waits_at_an_i1pros_calibration_too(sit, ms):
    s = saving_at_an_i1pros_calibration(sit, "Q to abort", ms)
    s.push_button()
    s.wait_for("hit any key to continue")
    s.press_esc()
    s.ended(25)
    assert s.windows == [KEEP, CAL] and rows(s.ti3) == 21


@LONG
def test_our_own_key_inside_a_line_is_no_part_of_it(sit, ms):
    """The terminal shows the "d" of the save in the middle of the line."""
    s = saving_at_an_i1pros_calibration(sit, "hit any key to continue", ms)
    s.push_button()
    s.wait_for("and then hit any k")
    s.press_esc()
    s.ended(25)
    assert s.windows == [KEEP, CAL] and rows(s.ti3) == 21


def key_waits(sit, **answers):
    """"Start Calibration" was pressed while the question is being printed."""
    s = sit(plan="ok,cal", dial=True, split="Q to abort", split_ms=3000,
            answers={CAL: "Start Calibration", HOW: "", **answers})
    s.read()
    s.push_button()
    s.spin(lambda: bool(s.m._stock_key), what="the key that waits")
    assert s.sent == []
    return s


def test_discard_drops_a_key_that_waits(sit):
    s = key_waits(sit, **{KEEP: "Discard and stop"})
    s.stop()
    s.ended()
    assert s.windows == [CAL, KEEP] and rows(s.ti3) == 0
    assert s.sent and set(s.sent) <= {"\x1b", "q"}


def test_a_key_that_waits_ends_with_its_session(sit):
    s = key_waits(sit)
    s.tab._runner.abort()
    s.ended()
    assert s.m._stock_key == "" and not s.m._stock_key_timer.isActive()
    s.sent.clear()
    s.m._stock_send_waiting_key()
    assert s.sent == []


# --- "nothing was measured" is not decided by one line ----------------------

@pytest.mark.parametrize("patch", [False, True])
def test_esc_in_the_middle_of_the_line_asks(sit, patch):
    """The only sign of the reading is half a line, and it has not ended."""
    s = sit(patch_mode=patch, split="Patch read OK" if patch else "Strip read OK",
            split_ms=2500, answers={KEEP: "Save and stop"})
    # the half line itself, not any new line: under load the end of the menu
    # still came in here, and Esc was pressed before anything was read
    half = "Patch" if patch else "Strip"
    seen = s.text.count(half)
    s.push_button()
    s.spin(lambda: s.text.count(half) > seen, what="the first half")
    assert s.m.readings_this_session == 0
    s.press_esc()
    s.ended(25)
    assert s.windows == [KEEP] and rows(s.ti3) == (1 if patch else 21)
    assert "could not tell whether the last reading worked" in s.said[0]


def test_a_reading_said_in_unknown_words_still_asks(sit, monkeypatch):
    import re
    from workflow import measure_manager as M
    monkeypatch.setattr(M, "_STRIP_OK_RE", re.compile("never said"))
    s = sit(answers={KEEP: "Save and stop"})
    s.read()
    assert s.m.readings_this_session == 0
    s.press_esc()
    s.ended()
    assert s.windows == [KEEP] and rows(s.ti3) == 21


def test_with_nothing_read_there_is_still_no_question(sit):
    """Moving in the chart and a failed read are no readings."""
    s = sit(plan="misread", answers={FAILED: "Retry"})
    s.type("f")
    s.wait_for(s.MENU, 2)
    s.type("b")
    s.wait_for(s.MENU, 3)
    s.m._navigate_toward("A", "B")          # ChromIQ moves by itself, too
    s.wait_for(s.MENU, 4)
    assert not s.m.has_unsaved_readings
    s.push_button()
    s.wait_for(s.MENU, 5)
    assert s.windows == [FAILED] and not s.m.has_unsaved_readings
    s.press_esc()
    s.ended()
    assert s.windows == [FAILED] and rows(s.ti3) == 0


@pytest.mark.parametrize("line,want", [
    ("Calibration failed with 'Dark reading is not valid (too light)' (Dark (too light))",
     "Dark reading is not valid (too light) (Dark (too light))"),
    ("Calibration failed with 'User Aborted' (Dark reading is not valid (too light))",
     "User Aborted (Dark reading is not valid (too light))"),
    ("Calibration failed with 'It doesn't answer' (can't open)",
     "It doesn't answer (can't open)"),
    ("Calibration failed with 'Unknown'", "Unknown")])
def test_the_reported_reason_is_whole(line, want):
    from workflow.measure_manager import _CAL_FAILED_RE
    m = _CAL_FAILED_RE.search(line)
    assert " ".join(x for x in m.groups() if x) == want


# --- 3. a calibration that fails --------------------------------------------

def test_the_window_comes_back_after_a_failed_calibration(sit):
    s = sit(start_cal=True, dial=True, cal="fail,fail,ok",
            answers={CAL: "Start Calibration", HOW: "", KEEP: "Save and stop"})
    s.wait_for(s.MENU)
    assert s.windows == [CAL, CAL, CAL, HOW]
    assert "did not succeed" not in s.said[0]
    for said in s.said[1:3]:
        assert "did not succeed" in said and "Simulated fault" in said
    s.read()
    s.press_esc()
    s.ended()
    assert rows(s.ti3) == 21


def test_it_comes_back_in_the_middle_of_a_chart(sit):
    s = sit(plan="ok,cal", dial=True, cal="fail,ok",
            answers={CAL: "Start Calibration", HOW: "", KEEP: "Save and stop"})
    s.read()
    s.push_button()
    s.wait_for(s.MENU, 3)
    s.read()
    s.press_esc()
    s.ended()
    assert s.windows == [CAL, CAL, HOW, KEEP] and rows(s.ti3) == 42


def test_cancel_in_the_window_that_came_back_asks_about_the_readings(sit):
    s = sit(plan="ok,cal", dial=True, cal="fail,ok",
            answers={CAL: "Start Calibration", HOW: "", KEEP: "Discard and stop"})
    s.read()

    def second_time(title):
        if s.windows.count(CAL) == 1:
            s.answers[CAL] = "Cancel Measurement"
        return False
    s.hold = second_time
    s.push_button()
    s.ended()
    assert s.windows == [CAL, CAL, KEEP] and rows(s.ti3) == 0


def test_an_instrument_without_the_window_does_not_get_it(sit):
    """chartread's words for an i1Pro open no window, wanted or failed."""
    from PyQt6.QtCore import Qt
    s = sit(start_cal=True, cal="fail,ok", answers={HOW: ""})
    s.press(Qt.Key.Key_Space, " ")
    s.wait_for("Hit any key to retry")
    s.press(Qt.Key.Key_Space, " ")
    s.wait_for(s.MENU)
    assert s.windows == [HOW]
