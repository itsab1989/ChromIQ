"""4.3.126: after "Save and stop" on the ORIGINAL chartread there are two
outcomes: the file is written, or the person is told that it is not yet.

The review of 24 Dec 2026 found the way between them: a strip or a calibration
takes time, chartread does not look at the keyboard meanwhile, and it empties
its buffer at most prompts. So the simulated instrument takes time here, and
each ending is chosen WHILE a read runs that then gives each thing it can give.
The table these tests back is in docs/design/measurement_exit_strategy.md.
"""
from __future__ import annotations

import os
import sys
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QTimer, Qt                       # noqa: E402

from tests.helpers.stock_reader import (                  # noqa: E402,F401
    chart, reader, rows, sit)

pytestmark = pytest.mark.skipif(sys.platform == "win32",
                                reason="the simulated reader is built on macOS and Linux")

KEEP = "Keep what you have measured so far?"
CAL = "Calibration Required"
FAILED = "Strip Read Failed"
ERROR = "Instrument Error"
HOW = "Calibration Complete \u2014 How to Measure"
UNSAVED = "Your measurement is not saved yet"
ANSWERS = {CAL: "Start Calibration", HOW: ""}

#: what the running read gives; strip by strip only: as:C and white
OUTCOMES = [(o, patch) for o in ("ok", "misread", "other", "config", "coms",
                                 "cal", "as:C", "white")
            for patch in (False, True) if not (patch and o in ("as:C", "white"))]


def reading(sit, outcome, patch, answers, **kw):
    """One good read, and a second one under way that will give *outcome*."""
    s = sit(patch_mode=patch, plan="ok," + outcome, scan_ms=700,
            answers={**ANSWERS, **answers}, **kw)
    s.read()
    s.sent.clear()
    s.push_button()
    s.pause(0.2)
    return s


def held(outcome, patch):
    return (1 if patch else 21) * (2 if outcome == "ok" else 1)


@pytest.mark.parametrize("outcome,patch", OUTCOMES)
def test_save_during_a_read_always_ends_in_the_file(sit, outcome, patch):
    s = reading(sit, outcome, patch, {KEEP: "Save and stop"})
    s.press_esc()
    s.ended()
    assert rows(s.ti3) == held(outcome, patch) and s.codes == [0]
    assert s.windows == [KEEP] + ([CAL] if outcome == "cal" else [])


@pytest.mark.parametrize("outcome,patch", OUTCOMES)
def test_quit_with_save_closes_only_with_the_file(sit, outcome, patch):
    s = reading(sit, outcome, patch, {KEEP: "Save and stop"})
    closes = s.quit()
    if outcome == "cal":
        assert closes is False and not s.codes      # it stays open and asks
        s.ended()
        assert s.windows == [KEEP, CAL]
    else:
        assert closes is True and s.windows == [KEEP]
    assert rows(s.ti3) == held(outcome, patch) and s.codes == [0]


@pytest.mark.parametrize("quits", [False, True])
@pytest.mark.parametrize("outcome,patch", OUTCOMES)
def test_discard_during_a_read_ends_with_no_file(sit, outcome, patch, quits):
    s = reading(sit, outcome, patch, {KEEP: "Discard and stop"})
    if quits:
        assert s.quit() is True
    else:
        s.press_esc()
    s.ended()
    assert rows(s.ti3) == 0 and s.windows == [KEEP]
    assert s.codes[0] >= 0, "chartread was killed instead of ending itself"


@pytest.mark.parametrize("quits", [False, True])
@pytest.mark.parametrize("outcome,patch", OUTCOMES)
def test_keep_measuring_during_a_read_changes_nothing(sit, outcome, patch, quits):
    s = reading(sit, outcome, patch, {
        KEEP: "Keep measuring", FAILED: "Retry", ERROR: "Retry"})
    if quits:
        assert s.quit() is False
    else:
        s.press_esc()
    assert s.sent == [] and not s.codes
    s.pause(1.2)
    if outcome in ("cal", "as:C", "white"):         # no window without a dial
        s.press(Qt.Key.Key_Space, " ")
        s.pause(1.0)
    s.answers[KEEP] = "Save and stop"
    s.read()
    s.press_esc()
    s.ended()
    # the read during which the question stood was not lost, nor counted twice
    # (after a wrong dial "Retry" at the menu starts one read more by itself)
    more = 1 + (outcome == "config" and not patch)
    assert rows(s.ti3) == held(outcome, patch) + more * (1 if patch else 21)


@pytest.mark.parametrize("outcome,window", [
    ("misread", FAILED), ("coms", FAILED), ("other", FAILED), ("config", ERROR)])
def test_a_read_that_fails_while_the_question_is_open(sit, outcome, window):
    s = reading(sit, outcome, False, {KEEP: "Save and stop", window: "Retry"})
    s.hold = lambda title: title == KEEP and window not in s.windows
    s.press_esc()
    s.ended()
    # after a wrong dial "Retry" at the menu starts the read again by itself
    assert rows(s.ti3) == (42 if outcome == "config" else 21)
    assert window in s.windows and s.codes == [0]


def test_esc_during_the_saving_is_never_silent(sit):
    s = reading(sit, "misread", False, {KEEP: "Save and stop"})
    s.press_esc()
    said = []
    s.tab._flash_status = lambda text, *a, **k: said.append(text)
    s.press_esc()
    s.stop()
    s.ended()
    assert [t for t in said if "is saving what you have measured" in t][1:]
    assert s.windows == [KEEP] and rows(s.ti3) == 21


def test_an_instrument_that_keeps_failing_is_told_and_can_be_saved_later(sit):
    """Every retry fails: strip by strip chartread then never looks for the
    'd'. Three rounds, and the person is told; the session stays."""
    s = sit(plan="ok", scan_ms=100, answers={
        KEEP: "Save and stop", UNSAVED: "OK", FAILED: "Retry"})
    s.read()
    # chartread at a give-up prompt whose retry gives the same prompt
    say = "Hit Esc or 'q' to give up, any other key to retry:"
    real, s.tab._runner.write_stdin = s.tab._runner.write_stdin, lambda k: (
        s.sent.append(k), QTimer.singleShot(
            0, lambda: s.m._handle_line(say, lambda _l: None)))
    s.m._handle_line(say, lambda _l: None)
    s.sent.clear()
    s.press_esc()
    s.spin(lambda: UNSAVED in s.windows, what="the window")
    assert s.sent == ["r"] * 3 and not s.codes
    assert "not in the measurement file yet" in s.tab._log.toPlainText()
    # it works again: the next menu lets the save go on by itself
    s.tab._runner.write_stdin = real
    s.m._handle_line("Ready to read strip pass B", lambda _l: None)
    s.ended()
    assert rows(s.ti3) == 21 and s.windows == [KEEP, UNSAVED]


def test_a_reader_that_does_not_answer_is_told_and_the_quit_called_off(sit, monkeypatch):
    s = sit(answers={KEEP: "Save and stop", UNSAVED: "OK"})
    s.read()
    monkeypatch.setattr(type(s.m), "SAVE_PATIENCE_MS", 800)
    real, s.tab._runner.write_stdin = s.tab._runner.write_stdin, s.sent.append
    assert s.quit() is False
    s.spin(lambda: UNSAVED in s.windows, what="the window")
    assert not s.codes and rows(s.ti3) == 0
    s.pause(0.2)
    # Esc asks again, and this time it works
    s.tab._runner.write_stdin = real
    s.press_esc()
    s.ended()
    assert rows(s.ti3) == 21 and s.windows == [KEEP, UNSAVED, KEEP]


@pytest.mark.parametrize("dial", [False, True])
def test_no_calibration_starts_before_the_person_says_so(sit, dial):
    """The instrument still lies on the chart."""
    s = reading(sit, "cal", False, {KEEP: "Save and stop"}, dial=dial)
    seen = []

    def look_for_a_while(title):
        if title != CAL:
            return False
        seen.append((time.monotonic(), list(s.sent), "alibration complete" in s.text))
        return seen[-1][0] - seen[0][0] < 1.5
    s.hold = look_for_a_while
    s.press_esc()
    s.ended()
    # the 'd' of the running read only, for as long as the window stood
    assert len(seen) > 5 and all(x[1:] == (["d"], False) for x in seen)
    assert "Your measurement is not saved yet." in s.said[-1]
    assert "how to start measuring" not in s.said[-1]       # it ends here
    assert s.sent == ["d", "\r", "d", "y"] and rows(s.ti3) == 21


@pytest.mark.parametrize("family", ["i1pro", "colormunki", None])
def test_the_place_paragraph_exists_in_every_language(family, monkeypatch):
    import json
    from pathlib import Path
    from ui import ti2_loader as L
    folder = Path(__file__).resolve().parents[1] / "data" / "i18n"
    files = sorted(folder.glob("*.json"))
    assert len(files) >= 13
    for f in files:
        words = json.loads(f.read_text(encoding="utf-8"))
        monkeypatch.setattr(L, "tr", lambda t: words.get(t, t))
        whole = L.calibration_instructions_html(family).split("<br><br>")
        assert len(whole) == 3, (f.name, whole)
        button = words.get("Start Calibration", "Start Calibration")
        assert button in L.calibration_place_html(family), f.name


def test_quit_with_a_calibration_that_fails_stays_open_and_asks_again(sit):
    s = reading(sit, "cal", False, {KEEP: "Save and stop"}, cal="fail,fail,ok")
    assert s.quit() is False and not s.codes
    s.ended()
    assert s.windows == [KEEP, CAL, CAL, CAL] and rows(s.ti3) == 21


def test_keep_measuring_cancels_a_waiting_save(sit):
    s = reading(sit, "cal", False, {KEEP: "Save and stop", CAL: "Cancel Measurement"},
                dial=True)
    def in_turn(title):
        if title == CAL and s.windows == [KEEP]:
            s.answers[KEEP] = "Keep measuring"
        elif title == CAL:
            s.answers[CAL] = "Start Calibration"
    s.hold = in_turn
    s.press_esc()
    s.spin(lambda: s.text.count(s.MENU) == 3, what="the menu")
    s.pause(2.0)
    assert not s.codes and "d" not in s.sent[1:]    # it goes on measuring
    s.read()
    s.answers[KEEP] = "Save and stop"
    s.press_esc()
    s.ended()
    assert rows(s.ti3) == 42


def test_keep_measuring_while_the_save_is_on_its_way(sit):
    """chartread takes the 'd' up only after the strip; its question is then
    answered with no."""
    s = reading(sit, "ok", False, {KEEP: "Save and stop"})
    s.press_esc()
    s.m.cancel_save()
    s.wait_for("Done ?")
    s.pause(0.5)
    assert s.sent == ["d", "n"] and not s.codes and s.windows == [KEEP]


@pytest.mark.parametrize("word", ["Q1", "k1", "d1"])
def test_letters_belong_to_the_patch_name(sit, word):
    s = sit(patch_mode=True, answers={KEEP: "Save and stop"})
    s.read()
    s.press(Qt.Key.Key_G, "g")
    s.wait_for("Enter patch to go to")
    s.type(word + "\r")
    s.wait_for("not found")
    assert s.windows == [] and not s.codes
    assert s.sent[-3:] == [word[0], "1", "\r"]
    s.press_esc()
    s.ended()
    assert rows(s.ti3) == 1


@pytest.mark.parametrize("answer", ["Save and stop", "Discard and stop", "Keep measuring"])
@pytest.mark.parametrize("quits", [False, True])
def test_esc_and_quit_at_enter_patch_to_go_to(sit, answer, quits):
    s = sit(patch_mode=True, answers={KEEP: answer})
    s.read()
    s.press(Qt.Key.Key_G, "g")
    s.wait_for("Enter patch to go to")
    s.sent.clear()
    if quits:
        assert s.quit() is (answer != "Keep measuring")
    else:
        s.press_esc()
    if answer == "Keep measuring":
        s.pause(0.5)
        assert s.sent == [] and not s.codes
        return
    s.ended()
    assert rows(s.ti3) == (1 if answer == "Save and stop" else 0)
    assert s.sent == (["\r", "d", "y"] if answer == "Save and stop"
                      else ["\r", "\x1b", "q"])


SHEET = "Please place sheet 2 of 3 on table, then"
SHEET_KEY = "hit return to continue, Esc or 'q' to give up:"


@pytest.mark.parametrize("quits", [False, True])
def test_whole_sheets_say_that_saving_comes_after_the_last_one(sit, quits):
    """chartread.c 1049-1360: one file, after the last sheet. The simulated
    instrument has no table, so chartread's own lines are played in."""
    from workflow.measurement_messages import M_SAVE_ONLY_AFTER_LAST_SHEET as M
    s = sit(answers={KEEP: "Save and stop", M.title: "OK",
                     "Place Sheet on XY Table": "Continue"})
    s.read()
    QTimer.singleShot(0, lambda: s.m._handle_line(SHEET, lambda _l: None))
    s.spin(lambda: s.sent[-1:] == ["\r"], what="the sheet window")
    s.m._handle_line(SHEET_KEY, lambda _l: None)
    s.sent.clear()
    s.windows.clear()
    if quits:
        assert s.quit() is False
    else:
        s.press_esc()
    s.spin(lambda: M.title in s.windows, what="the window")
    assert s.sent == [] and not s.codes and not s.m.save_partial_in_progress


def test_the_guard_knows_the_simulated_reader_by_its_path(tmp_path, reader):
    from tests._native_build_cache import BUILT
    assert reader.resolve() in BUILT["stock_chartread_sim"]
    assert (tmp_path / "stock_chartread_sim").resolve() not in BUILT["stock_chartread_sim"]
