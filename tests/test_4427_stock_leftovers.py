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
HOW = "Calibration Complete \u2014 How to Measure"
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
            answers={KEEP: "Save and stop", FAILED: "Save Partial"})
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
