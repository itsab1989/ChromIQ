"""4.3.126: Esc and q while the ORIGINAL ArgyllCMS chartread reads lead to
"Keep what you have measured so far?", and "Save and stop" there really saves.

Ruling Sebastian (Basti), 24 Dec 2026. The reader here is ArgyllCMS 3.5.0's own
chartread.c, unchanged, with a simulated instrument
(native/chartread_helper/tests/stock_chartread_sim.c), started by the real
Measure tab through the real pty. So what is counted is the .ti3 ArgyllCMS
wrote. Measured on it before the change:

* Esc at the menu, Give Up, "Save and stop": the 'd' was spent as "any other
  key to retry", chartread went on measuring and nothing was saved;
* Esc at a calibration asked for in mid-chart, at "Seem to have read strip pass"
  and at "very unexpected response": chartread ended, no question, no file;
* Stop, "Save and stop" at each of those prompts: never saved, never ended.
"""
from __future__ import annotations

import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt                               # noqa: E402

from tests.helpers.stock_reader import (                  # noqa: E402,F401
    chart, reader, rows, sit)

pytestmark = pytest.mark.skipif(sys.platform == "win32",
                                reason="the simulated reader is built on macOS and Linux")

KEEP = "Keep what you have measured so far?"
CAL = "Calibration Required"
#: (what the second read does, the words of the prompt it leads to, strip only)
PROMPTS = {
    "menu": ("", "", False),
    "calibration": ("ok,cal", "hit any key to continue", False),
    "wrong strip": ("ok,as:C", "Seem to have read", True),
    "unexpected colour": ("ok,white", "very unexpected response", True),
}
WHERE = [(name, patch) for name, (_p, _m, strip_only) in PROMPTS.items()
         for patch in (False, True) if not (patch and strip_only)]


def at(sit, where, patch, answers, **kw):
    """A sitting with one good read, waiting at the prompt *where*."""
    plan, words, _ = PROMPTS[where]
    s = sit(patch_mode=patch, plan=plan, answers=answers, **kw)
    s.read()
    if words:
        s.push_button()
        s.wait_for(words)
    s.sent.clear()
    return s


def one_read(patch):
    return 1 if patch else 21


@pytest.mark.parametrize("way", ["esc", "stop", "quit"])
@pytest.mark.parametrize("where,patch", WHERE)
def test_save_and_stop_writes_the_readings(sit, where, patch, way):
    s = at(sit, where, patch, {KEEP: "Save and stop", CAL: "Start Calibration"})
    if way == "quit":       # closes only once the file is there
        assert s.quit() is (where != "calibration")
    else:
        s.press_esc() if way == "esc" else s.stop()
    s.ended()
    assert s.windows == [KEEP] + ([CAL] if where == "calibration" else [])
    assert rows(s.ti3) == one_read(patch) and s.codes == [0]
    assert s.sent == {"menu": ["d", "y"], "calibration": ["\r", "d", "y"]}.get(
        where, ["r", "d", "y"])


@pytest.mark.parametrize("quits", [False, True])
@pytest.mark.parametrize("where,patch", WHERE)
def test_keep_measuring_sends_nothing_and_the_reading_goes_on(sit, where, patch, quits):
    s = at(sit, where, patch, {KEEP: "Keep measuring",
                               "Calibration Complete: How to Measure": ""})
    if quits:
        assert s.quit() is False
    else:
        s.press_esc()
    s.pause(0.6)
    assert s.sent == [] and s.windows == [KEEP] and not s.codes
    # the keyboard still works, and the next read counts
    menus = s.text.count(s.MENU)
    if where != "menu":
        s.press(Qt.Key.Key_Space, " ")
        s.wait_for(s.MENU, menus + 1)
    s.read()
    s.answers[KEEP] = "Save and stop"
    s.press_esc()
    s.ended()
    assert rows(s.ti3) == 2 * one_read(patch)


@pytest.mark.parametrize("quits", [False, True])
@pytest.mark.parametrize("where,patch", WHERE)
def test_discard_ends_and_writes_nothing(sit, where, patch, quits):
    s = at(sit, where, patch, {KEEP: "Discard and stop"})
    if quits:
        assert s.quit() is True
    else:
        s.press_esc()
    s.ended()
    assert s.windows == [KEEP] and rows(s.ti3) == 0
    # asked to end, not killed (-9): chartread closed the instrument itself
    assert s.sent and set(s.sent) <= {"\x1b", "q"} and s.codes[0] >= 0


@pytest.mark.parametrize("patch", [False, True])
@pytest.mark.parametrize("start_cal", [False, True])
def test_with_nothing_read_there_is_no_question(sit, patch, start_cal):
    s = sit(patch_mode=patch, start_cal=start_cal)
    s.press_esc()
    s.ended()
    assert s.windows == [] and not s.ti3.exists()
    assert s.sent == (["\x1b"] if start_cal else ["\x1b", "q"]) and s.codes[0] >= 0
    assert "Nothing was measured" in s.tab._log.toPlainText()


@pytest.mark.parametrize("text", ["q", "Q"])
def test_q_is_the_same_key(sit, text):
    from PyQt6.QtCore import QTimer
    s = at(sit, "menu", False, {KEEP: "Save and stop"})
    QTimer.singleShot(0, lambda: s.press(Qt.Key.Key_Q, text))
    s.ended()
    assert rows(s.ti3) == 21


@pytest.mark.parametrize("patch", [False, True])
def test_a_resumed_measurement_keeps_the_old_and_the_new(sit, patch):
    first = at(sit, "menu", patch, {KEEP: "Save and stop"})
    first.press_esc()
    first.ended()
    s = sit(patch_mode=patch, resume_from=first.ti3, answers={KEEP: "Save and stop"})
    s.read()
    s.press_esc()
    s.ended()
    assert rows(s.ti3) == 2 * one_read(patch)


def test_a_calibration_that_fails_once_still_ends_in_a_saved_file(sit):
    """chartread has no way to its file from there but a calibration that
    works: the window comes back and ChromIQ saves when it has."""
    s = at(sit, "calibration", False, {KEEP: "Save and stop",
                                       CAL: "Start Calibration"}, cal="fail,ok")
    s.press_esc()
    s.ended()
    assert rows(s.ti3) == 21 and s.windows == [KEEP, CAL, CAL]
    assert s.sent == ["\r", "\r", "d", "y"]


@pytest.mark.parametrize("answer,held", [("Save and stop", 21), ("Discard and stop", 0)])
def test_cancel_in_the_calibration_window_asks_first(sit, answer, held):
    s = sit(plan="ok,cal", dial=True, answers={KEEP: answer, CAL: "Cancel Measurement"})
    s.read()
    s.push_button()

    def the_next_one_is_started(title):
        if title == KEEP:
            s.answers[CAL] = "Start Calibration"
    s.hold = the_next_one_is_started
    s.ended()
    # chartread cannot save without it: the window comes back and says why
    assert s.windows == [CAL, KEEP] + ([CAL] if held else [])
    assert rows(s.ti3) == held
    assert not held or "Your measurement is not saved yet." in s.said[-1]


def test_keep_measuring_goes_back_to_the_calibration_window(sit):
    s = sit(plan="ok,cal", dial=True, answers={
        KEEP: "Keep measuring", CAL: "Cancel Measurement"})
    s.read()
    s.push_button()
    s.spin(lambda: KEEP in s.windows, what="the question")
    s.answers[CAL] = "Start Calibration"
    s.answers["Calibration Complete: How to Measure"] = ""
    s.spin(lambda: s.text.count(s.MENU) == 3, what="the menu after the calibration")
    assert s.sent == ["\r"] and s.windows[:3] == [CAL, KEEP, CAL]


def test_discard_after_a_wrong_dial_leaves_no_second_window(sit):
    """chartread is back at its menu by then, where Esc only stops the armed
    read: "Strip Read Interrupted" used to ask about the same ending."""
    s = sit(plan="ok,config", answers={
        "Instrument Error": "Give Up", KEEP: "Discard and stop"})
    s.read()
    s.push_button()
    s.ended()
    assert s.windows == ["Instrument Error", KEEP] and rows(s.ti3) == 0


@pytest.mark.parametrize("patch", [False, True])
@pytest.mark.parametrize("answer", ["Save and stop", "Discard and stop", "Keep measuring"])
def test_done_with_patches_unread_leads_to_the_one_ending(sit, patch, answer):
    s = at(sit, "menu", patch, {KEEP: answer})
    s.press(Qt.Key.Key_D, "d")
    s.spin(lambda: KEEP in s.windows, what="the question")
    if answer == "Keep measuring":
        s.pause(0.6)
        assert s.sent == ["d", "n"] and not s.codes
        s.answers[KEEP] = "Save and stop"
        s.press_esc()
    s.ended()
    assert rows(s.ti3) == (0 if answer.startswith("Discard") else one_read(patch))
    assert s.codes[0] >= 0


@pytest.mark.parametrize("answer,held", [("Save and stop", 1), ("Keep measuring", 0),
                                         ("Discard and stop", 0)])
def test_abort_are_you_sure_leads_to_the_one_ending(sit, answer, held):
    """ArgyllCMS asks "Abort ? - Are you sure" only for values typed in (-x).
    This is the INSTALLED chartread, which opens no instrument under -xx."""
    s = sit(patch_mode=True, extra="-xx", answers={"Stop measuring?": "Yes", KEEP: answer})
    s.m.send_key("50 50 40\r")
    s.wait_for(s.MENU, 2)
    s.m._read_something, s.m._readings_count = True, 1
    s.sent.clear()
    s.m.send_key("q\r")
    s.spin(lambda: KEEP in s.windows, what="the question")
    if held:
        s.ended()
        assert s.sent == ["q\r", "n", "d\r", "y"]
    elif answer.startswith("Discard"):
        s.ended()
    else:
        s.pause(0.6)
        assert s.sent == ["q\r", "n"] and not s.codes
    assert rows(s.ti3) == held and s.windows == ["Stop measuring?", KEEP]


def test_the_reader_is_argylls_own_file():
    """The proof is worth what the reader is worth."""
    import hashlib
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / "native"
    text = (root / "chartread_helper/tests/stock_chartread_sim.c").read_text(encoding="utf-8")
    assert '#include "../../instlib/chartread.c.orig"' in text
    got = hashlib.sha256((root / "instlib/chartread.c.orig").read_bytes()).hexdigest()
    assert got == "564d7efc32ee7f8973cc8fd82e666eed19ee0e559df0a57ccd824f7583e705c7"
