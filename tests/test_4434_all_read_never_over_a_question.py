"""4.3.134: "All Strips Read" never opens on top of another question, and not
at all once the measurement has ended.

The window comes half a second after the last reading. When the person pressed
Esc in that half second it opened over "Keep what you have measured so far?",
and after "Save and stop" it opened for a measurement that was over and sent
its key to a reader that was gone.

THE ROUTES. Every way to the timer's slot has a running reader and a live
session (`ROUTES`, measured here with the real chartread on a simulated
instrument and with ChromIQ's own reader on its replay instrument). The i1iO
table and the i1iSis, whose reader has let go by then, never take the timer.
"""
from __future__ import annotations

import inspect
import os
import re
import sys
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QThread, QTimer                          # noqa: E402

from tests.helpers.replay_tools import HELPER             # noqa: E402
from tests.helpers.stock_reader import (                  # noqa: E402,F401
    chart, reader, rows, sit)


@pytest.fixture(scope="module", autouse=True)
def _where_the_simulated_reader_is_built():
    if sys.platform == "win32":
        pytest.skip("the simulated reader is built on macOS and Linux")


KEEP = "Keep what you have measured so far?"
STRIPS, PATCHES = "All Strips Read", "All Patches Read"
VERIFIED = "Verification Measurement: All Strips Read"
CAL_DONE, AGAIN = "Calibration Measurement Complete", "Re-measurement Complete"
READERS = ["argyll", "chromiq"]


def watch(s):
    """Note, as the window opens: reader running, session live, no question."""
    s.opened = []
    tab, show = s.tab, s.tab._show_all_stripes_done

    def shown(*a, **k):
        s.opened.append((tab._runner.is_running, tab._session_live,
                         s.app.activeModalWidget() is None))
        return show(*a, **k)
    tab._show_all_stripes_done = shown
    s.freed = []
    free = tab._release_reader_after_window

    def let_go():
        s.freed.append(1)
        free()
    tab._release_reader_after_window = let_go
    return s


class Reads:
    """Reads with either reader, one strip or patch at a time."""

    def __init__(self, sit, which, *, patch=False, more=None, **kw):
        if which == "chromiq":
            if not HELPER.exists():
                pytest.skip("chromiq-chartread helper not built")
            kw["params"] = lambda script: dict(
                engine_helper=HELPER, engine_replay=script, **(more or {}))
            kw["ready"] = " "
        self.which, self.patch, self.events = which, patch, []
        self.menu = "spot_ready" if patch else "strip_ready"
        self.s = watch(self._start(sit, kw))
        tab = self.s.tab                            # as `_on_start` leaves it
        tab._all_done_shown = tab._all_done_due = False
        tab._start_loop_level = QThread.currentThread().loopLevel()

    def _start(self, sit, kw):
        if self.which != "chromiq":
            return sit(patch_mode=self.patch, **kw)
        from workflow.measure_manager import MeasureManager
        real = MeasureManager.start
        events = self.events

        def start(m, *a, **k):
            m.engine_event_seen.connect(lambda kind: events.append(kind))
            return real(m, *a, **k)
        MeasureManager.start = start
        try:
            s = sit(patch_mode=self.patch, **kw)
        finally:
            MeasureManager.start = real
        s.spin(lambda: self.menu in events, what=self.menu)
        return s

    def trigger(self):
        if self.which == "chromiq":
            cmd = "switch" if self.patch else "swipe"
            self.s.m._runner.write_stdin('{"cmd":"%s"}\n' % cmd)
        else:
            self.s.push_button()

    def end(self):
        """The ending question, before the window: Esc, or Stop (Esc on
        ChromIQ's reader is asked back by the reader first)."""
        self.s.press_esc() if self.which == "argyll" else self.s.stop()

    def read(self, n=1):
        if self.which != "chromiq":
            return self.s.read(n)
        for _ in range(n):
            seen = self.events.count(self.menu)
            self.trigger()
            self.s.spin(lambda: self.events.count(self.menu) > seen
                        or bool(self.s.codes), what=self.menu)
            self.s.pause(0.05)


def ordinary(s):
    s.tab._settings.set("averaging_enabled", False)


def averaging(s):
    s.tab._settings.set("averaging_enabled", True)


def verification(s):
    s.tab._verify_run = True


def calibration(s):
    s.tab._settings.set("calibration_mode", True)
    ti1 = s.tab._ti1_path
    s.tab._ti1_path = ti1.parent / "cal" / ti1.name


def patches(s):
    s.tab._spot_session = True


ROUTES = [
    # what is set up, patch by patch, its window, the button that ends it
    (ordinary, False, STRIPS, "Close"),
    (averaging, False, STRIPS, "Close"),
    (verification, False, VERIFIED, "Finish"),
    (calibration, False, CAL_DONE, "Close"),
    (patches, True, PATCHES, "Close"),
]


def finishes_once(s, title):
    s.spin(lambda: title in s.windows, what=title)
    s.ended()
    s.pause(1.2)                                    # it does not come again
    assert s.windows.count(title) == 1
    assert s.opened == [(True, True, True)], "reader, session, no question"
    assert s.freed == [1], "the reader is let go exactly once"
    assert s.codes == [0]


@pytest.mark.parametrize("which", READERS)
@pytest.mark.parametrize("setup, patch, title, button", ROUTES,
                         ids=[r[0].__name__ for r in ROUTES])
def test_an_ordinary_finish_opens_it_once(sit, which, setup, patch, title,
                                          button):
    r = Reads(sit, which, patch=patch, scan_ms=20, answers={title: button})
    setup(r.s)
    r.read(63 if patch else 3)
    finishes_once(r.s, title)
    assert rows(r.s.ti3) == 63


@pytest.mark.parametrize("which", READERS)
def test_a_resumed_chart_opens_it_once(sit, which, tmp_path):
    first = Reads(sit, which, scan_ms=20, answers={KEEP: "Save and stop"})
    first.read(2)
    first.end()
    first.s.ended()
    assert rows(first.s.ti3) == 42
    s = Reads(sit, which, scan_ms=20, resume_from=first.s.ti3,
              answers={STRIPS: "Close"})
    if which == "argyll":
        s.s.type("n")                               # to the unread strip
        s.s.pause(0.4)
    s.read()
    finishes_once(s.s, STRIPS)


def test_after_the_pause_at_the_end_it_opens_once(sit):
    """"Pause after each page": it comes with the pause's Continue."""
    if not HELPER.exists():
        pytest.skip("chromiq-chartread helper not built")
    r = Reads(sit, "chromiq", more={"page_pause": True},
              answers={STRIPS: "Close"})
    r.read(2)
    r.trigger()
    r.s.spin(r.s.tab._page_pause_active, what="the pause")
    r.s.pause(1.0)
    assert r.s.windows == [] and not r.s.codes
    r.s.tab._page_pause_continue()
    finishes_once(r.s, STRIPS)


@pytest.mark.parametrize("which, patch", [
    ("argyll", False), ("chromiq", False), ("chromiq", True)])
def test_a_refinement_opens_it_once(sit, which, patch, monkeypatch):
    """Check & Refine's list: a strip or a patch read again on a complete
    chart."""
    whole = Reads(sit, which, scan_ms=20, answers={STRIPS: "Close"})
    whole.read(3)
    finishes_once(whole.s, STRIPS)
    from workflow.measure_manager import MeasureManager
    real = MeasureManager.start

    def start(m, *a, **k):
        m.set_guided_patches(["B3"]) if patch else m.set_guided_strips(["B"])
        return real(m, *a, **k)
    monkeypatch.setattr(MeasureManager, "start", start)
    r = Reads(sit, which, patch=patch, scan_ms=20, resume_from=whole.s.ti3,
              answers={AGAIN: "Close"})
    r.s.tab._guided_refinement_active = True
    r.s.tab._spot_session = patch
    r.s.pause(0.8)                                  # it moves there
    r.read()
    r.s.spin(lambda: AGAIN in r.s.windows, what=AGAIN)
    r.s.ended()
    assert r.s.windows == [AGAIN] and r.s.opened == [(True, True, True)]


# -- over a question, and after an ending -------------------------------------

GAP_S = 1.5


@pytest.fixture
def slow_gap(monkeypatch):
    """The window comes 1.5 s after the reading here, not 0.5 s: on a busy
    machine the person's key would otherwise come after it."""
    import ui.tabs.tab_measure as TM
    monkeypatch.setattr(TM, "_ALL_DONE_SOUND_GAP_MS", int(GAP_S * 1000))


def last_read_then_esc(sit, which, answer, hold_s=0.0, **answers):
    """The third strip is in; the person ends it before the window came."""
    r = Reads(sit, which, scan_ms=20,
              answers={KEEP: answer, STRIPS: "Close", **answers})
    r.read(2)
    until = []

    def hold(title):
        if title != KEEP:
            return False
        until.append(time.monotonic() + hold_s) if not until else None
        return time.monotonic() < until[0]
    r.s.hold = hold
    r.trigger()
    r.s.spin(lambda: r.s.tab._all_done_shown, what="the last strip")
    r.end()
    return r.s


@pytest.mark.parametrize("which", READERS)
@pytest.mark.parametrize("hold_s", [0.0, 2.5])
@pytest.mark.parametrize("answer, saved", [("Save and stop", 63),
                                           ("Discard and stop", None)])
def test_it_does_not_come_after_an_ending(
        sit, slow_gap, which, answer, saved, hold_s):
    s = last_read_then_esc(sit, which, answer, hold_s)
    s.ended()
    s.pause(GAP_S + 0.8)
    assert s.windows == [KEEP] and s.opened == []
    assert s.freed == [1], "the reader is let go exactly once"
    if saved:
        assert rows(s.ti3) == saved and s.codes == [0]


@pytest.mark.parametrize("which", READERS)
@pytest.mark.parametrize("hold_s", [0.0, 2.5])
def test_it_follows_keep_measuring(sit, slow_gap, which, hold_s):
    s = last_read_then_esc(sit, which, "Keep measuring", hold_s)
    finishes_once(s, STRIPS)
    assert s.windows == [KEEP, STRIPS] and rows(s.ti3) == 63


@pytest.mark.parametrize("which", READERS)
def test_not_in_the_turn_in_which_the_question_is_answered(sit, slow_gap,
                                                           which):
    """The question is off the screen and its answer not yet known: the timer
    is due in the same turn of the event loop (found on screen)."""
    r = Reads(sit, which, scan_ms=20, answers={KEEP: "Save and stop"})
    r.read(2)
    tab, early = r.s.tab, []
    ask = tab._confirm_end_of_session

    def answered(_result):
        early.append(r.s.app.activeModalWidget())
        tab._show_all_stripes_done_while_held()

    def find():
        w = r.s.app.activeModalWidget()
        w.finished.connect(answered) if w else QTimer.singleShot(0, find)

    def asked(how):
        QTimer.singleShot(0, find)
        return ask(how)
    tab._confirm_end_of_session = asked
    r.trigger()
    r.s.spin(lambda: tab._all_done_shown, what="the last strip")
    r.end()
    r.s.ended()
    r.s.pause(GAP_S + 0.8)
    assert early == [None] and r.s.opened == [] and rows(r.s.ti3) == 63


def test_d_in_the_half_second_is_an_ending_too(sit, tmp_path, monkeypatch):
    """'d' on a complete chart ends the reader without a question. A reader
    that takes 2 s to close its instrument was still running as the window
    came, and its button sent a second 'd' to a reader that was going."""
    if not HELPER.exists():
        pytest.skip("chromiq-chartread helper not built")
    from PyQt6.QtCore import Qt
    slow = tmp_path / "slow-to-go.sh"
    slow.write_text(f'#!/bin/sh\n"{HELPER}" "$@"\nrc=$?\nsleep 2\nexit $rc\n',
                    encoding="utf-8")
    slow.chmod(0o755)
    monkeypatch.setattr(sys.modules[__name__], "HELPER", slow)
    r = Reads(sit, "chromiq", scan_ms=20, answers={STRIPS: "Close"})
    r.read(2)
    r.trigger()
    r.s.spin(lambda: r.s.tab._all_done_shown, what="the last strip")
    r.s.press(Qt.Key.Key_D, "d")
    r.s.ended()
    r.s.pause(0.8)
    assert r.s.windows == [] and r.s.opened == [] and rows(r.s.ti3) == 63


@pytest.mark.parametrize("which", READERS)
def test_a_d_that_ended_nothing_only_delays_it(sit, which, monkeypatch):
    r = Reads(sit, which, scan_ms=20, answers={STRIPS: "Close"})
    r.read(2)
    monkeypatch.setattr(type(r.s.m), "DONE_KEY_S", 1.5)
    r.trigger()
    r.s.spin(lambda: r.s.tab._all_done_shown, what="the last strip")
    r.s.m._done_key_at = time.monotonic()
    r.s.pause(1.0)
    assert r.s.windows == []
    finishes_once(r.s, STRIPS)


def test_a_slow_machine_opens_nothing_after_the_end(sit, slow_gap):
    """The timer runs out only when the event loop comes back."""
    s = last_read_then_esc(sit, "argyll", "Save and stop")
    s.ended()
    time.sleep(GAP_S + 0.1)
    s.pause(0.1)
    assert s.opened == [] and s.app.activeModalWidget() is None


def test_one_still_due_never_opens_in_the_next_measurement(sit, slow_gap):
    s = last_read_then_esc(sit, "argyll", "Save and stop")
    s.ended()
    s.tab._all_done_due = False             # Start, before the reader runs
    again = Reads(sit, "argyll", scan_ms=20, answers={KEEP: "Discard and stop"})
    s.pause(GAP_S + 0.8)
    assert again.s.opened == [] and s.opened == []


def test_a_save_that_was_called_off_does_not_hold_it_back(sit):
    """ "Save and stop", then "Keep measuring" while the save still waited."""
    r = Reads(sit, "argyll", scan_ms=20, answers={STRIPS: "Close"})
    m = r.s.m
    r.read(2)
    m.mark_ending_answered()
    m._stock_goal = "save"
    assert m.ending_under_way
    m.cancel_save()
    assert not m.ending_under_way
    r.read()
    finishes_once(r.s, STRIPS)


def test_an_ending_of_the_last_measurement_does_not_hold_it_back(sit):
    r = Reads(sit, "argyll", scan_ms=20, answers={KEEP: "Discard and stop"})
    r.read()
    r.s.m.mark_ending_answered()                    # Give Up, then an ending
    r.s.press_esc()
    r.s.ended()
    again = Reads(sit, "argyll", scan_ms=20, answers={STRIPS: "Close"})
    assert not again.s.m.ending_under_way
    again.read(3)
    again.s.spin(lambda: STRIPS in again.s.windows, what=STRIPS)


# -- the reader that has let go -------------------------------------------------

def test_the_table_and_the_isis_do_not_take_the_timer():
    """Their reader has gone when they are done, so the check above would
    keep their window away: they open it themselves."""
    from ui.tabs.tab_measure import TabMeasure
    for name in ("_table_completion", "_isis_file"):
        src = inspect.getsource(getattr(TabMeasure, name))
        assert "self._show_all_stripes_done(table=True)" in src, name
        assert "while_held" not in src, name
    # and the timer has one door only
    src = inspect.getsource(sys.modules[TabMeasure.__module__])
    slot = re.findall(r"self\._show_all_stripes_done_while_held\)", src)
    assert len(slot) == 3                   # the door, and its two waits


@pytest.mark.parametrize("averages", [False, True])
def test_a_finished_table_still_opens_its_window(sit, averages, tmp_path):
    """No reader runs and no session is live: the window comes all the same."""
    r = Reads(sit, "argyll", scan_ms=20, answers={KEEP: "Discard and stop"})
    s, tab = r.s, r.s.tab
    r.read()
    s.press_esc()
    s.ended()
    tab._session_live = False
    tab._settings.set("averaging_enabled", averages)
    done = []
    tab._handle_measure_complete = lambda ti3: done.append(ti3)
    ti3 = tmp_path / "table.ti3"
    ti3.write_text("x", encoding="utf-8")
    s.answers[PATCHES] = "Close"
    s._do(lambda: tab._table_completion(ti3), "the table's ending")
    assert (done == [ti3]) is averages
    assert (PATCHES in s.windows) is not averages
