"""Behind a question about an ACCEPTED strip the reader reads nothing.

A tester's i1Pro 2 (4.3.131): "Strip Read Quickly" asked about strip C, and
the engine was already armed at D. A press and a slide over C again were read
as D and refused, and a second window opened over the first. The reader now
holds while such a window is open (measurement_exit_strategy.md, note 15).

The engine tests drive the real chromiq-chartread through its replay
instrument; the others drive the real TabMeasure and MeasureManager with the
engine's events.
"""
from __future__ import annotations

import inspect
import re
import time
from types import SimpleNamespace

import pytest

from test_a_finishing_window_holds_the_reader import (  # noqa: F401
    _chart, _events, _feed, _quit, _settle, needs_helper, qapp, spot_tab, tab)
from replay_tools import ReplaySession

HOLD, RESUME = {"cmd": "hold"}, {"cmd": "resume"}


# --- the engine -------------------------------------------------------------

@needs_helper
@pytest.mark.parametrize("answer", ["reread", "continue"])
def test_a_hold_sent_right_after_a_read_covers_the_next_strip(tmp_path, answer):
    base, replay = _chart(tmp_path)
    with ReplaySession(base, replay) as s:
        labels = [x["strip"] for x in s.wait_event("session_start")["strips"]]
        s.wait_event("strip_ready")
        i = s.event_index()
        s.send(cmd="switch")
        s.wait_event("scan_started", after=i)
        s.send(cmd="swipe")
        s.wait_event("strip_read", after=i)
        s.send(cmd="hold")                    # before strip_ready is waited for
        assert s.wait_event("held", after=i)["strip"] == labels[1]
        j = s.event_index()
        s.send(cmd="switch")                  # the press behind the window
        s.wait_event("switch", after=j)
        time.sleep(0.4)
        assert not _events(s, j, "scan_started")
        want = labels[0] if answer == "reread" else labels[1]
        if answer == "reread":
            s.send(cmd="goto", strip=want)
        else:
            s.send(cmd="resume")
        assert s.wait_event("strip_ready", after=j)["strip"] == want
        k = s.event_index()
        s.send(cmd="switch")
        s.wait_event("scan_started", after=k)
        s.send(cmd="swipe")
        assert s.wait_event("strip_read", after=k)["strip"] == want
        _quit(s)


# --- the manager ------------------------------------------------------------

@pytest.fixture
def mid(tab):
    """Strip C was just read; D and E are still to come."""
    mgr = tab._manager
    mgr._unread_locs = {"D1", "D2", "E1", "E2"}
    _feed(mgr, {"event": "strip_ready", "strip": "C"})
    _feed(mgr, {"event": "scan_started"})
    _feed(mgr, {"event": "strip_read", "strip": "C", "patches": []})
    tab._written.clear()
    return tab


def test_the_hold_goes_out_before_the_next_menu_is_handled(mid):
    """In the tester's log strip_ready D came in one block with strip_read C
    and was handled only after the window had closed."""
    mgr = mid._manager
    mgr.hold_for_window()
    assert mid._written == [HOLD]
    mgr.release_window_hold()
    assert mid._written == [HOLD, RESUME]
    # both offers of D arrive now; the second is no news
    done = []
    mgr.all_stripes_done.connect(lambda: done.append(1))
    _feed(mgr, {"event": "strip_ready", "strip": "D"})
    steps = []
    mgr._guided_state = "active"
    mgr._guided_step = lambda *a: steps.append(a)
    _feed(mgr, {"event": "held", "strip": "D", "button": True, "here": True})
    _feed(mgr, {"event": "strip_ready", "strip": "D", "all_done": True})
    assert not steps and not done
    assert mgr._engine_held is None and mgr._window_hold is None
    assert mid._written == [HOLD, RESUME]


def test_read_it_again_sends_its_goto_and_no_resume(mid):
    mgr = mid._manager
    mgr.hold_for_window()
    _feed(mgr, {"event": "strip_ready", "strip": "D"})
    _feed(mgr, {"event": "held", "strip": "D", "button": True, "here": True})
    mgr.goto_strip("C")
    mgr.release_window_hold()
    assert mid._written == [HOLD, {"cmd": "goto", "strip": "C"}]
    _feed(mgr, {"event": "strip_ready", "strip": "C"})
    assert mgr._cmd_in_flight is None and mgr._engine_held is None


def test_windows_that_nest_hold_together(mid):
    mgr = mid._manager
    mgr.hold_for_window()
    mgr.hold_for_window()
    mgr.release_window_hold()
    assert mid._written == [HOLD]
    mgr.release_window_hold()
    assert mid._written == [HOLD, RESUME]
    mgr.release_window_hold()                 # one too many does nothing
    assert mid._written == [HOLD, RESUME] and mgr._window_hold_depth == 0


def test_a_move_while_a_window_is_open_is_held_where_it_lands(mid):
    mgr = mid._manager
    mgr.hold_for_window()
    _feed(mgr, {"event": "strip_ready", "strip": "D"})
    mgr.goto_strip("E")
    _feed(mgr, {"event": "strip_ready", "strip": "E"})
    assert mid._written == [HOLD, {"cmd": "goto", "strip": "E"}, HOLD]


def test_a_hold_never_replaces_a_command_on_its_way(mid):
    """The engine keeps ONE waiting command."""
    mgr = mid._manager
    mgr.goto_strip("E")
    mgr.hold_for_window()
    assert HOLD not in mid._written
    _feed(mgr, {"event": "strip_ready", "strip": "D"})    # offered before it
    assert HOLD not in mid._written
    _feed(mgr, {"event": "strip_ready", "strip": "E"})
    assert mid._written[-1] == HOLD


@pytest.mark.parametrize("case", ["dual_pass_two", "page_pause", "retry",
                                  "unread", "scanning", "cannot", "ending"])
def test_when_no_hold_may_go_out(mid, monkeypatch, case):
    mgr = mid._manager
    if case == "dual_pass_two":
        mgr._dual_pass_due = "C"
    elif case == "page_pause":
        mgr._hold_after_for = "C"
    elif case == "retry":
        mgr._at_retry_prompt = True
    elif case == "unread":
        mgr._at_unread_prompt = True
    elif case == "scanning":
        mgr._scan_in_progress = True
    elif case == "cannot":
        mgr._engine_holds_here = False
    else:
        monkeypatch.setattr(mgr, "_an_ending_is_under_way", lambda: True)
    mgr.hold_for_window()
    mgr.release_window_hold()
    assert not mid._written


def test_nothing_is_written_once_the_measurement_has_ended(mid, monkeypatch):
    mgr = mid._manager
    mgr.hold_for_window()
    monkeypatch.setattr(type(mgr._runner), "is_running",
                        property(lambda self: False))
    mgr.release_window_hold()
    assert mid._written == [HOLD]


@pytest.mark.parametrize("window", ["closes first", "stays open"])
def test_a_press_that_was_faster_than_the_hold_leaves_no_hold_behind(
        mid, window):
    """The button was pressed a moment before the hold went out. The drivers
    take no command while they scan, so the hold would wait in the engine and
    stop the reader at the NEXT strip, with no window left to let it go."""
    mgr = mid._manager
    _feed(mgr, {"event": "strip_ready", "strip": "D"})
    mgr.hold_for_window()
    _feed(mgr, {"event": "scan_started"})
    assert mid._written == [HOLD, RESUME], "the hold still waits in the engine"
    if window == "closes first":
        mgr.release_window_hold()
    _feed(mgr, {"event": "strip_read", "strip": "D", "patches": []})
    _feed(mgr, {"event": "strip_ready", "strip": "E"})
    want = [HOLD, RESUME] + ([HOLD] if window == "stays open" else [])
    assert mid._written == want


def test_a_scan_takes_back_no_command_the_window_sent(mid):
    """The engine keeps one command: a resume would replace the goto."""
    mgr = mid._manager
    _feed(mgr, {"event": "strip_ready", "strip": "D"})
    mgr.hold_for_window()
    mgr.goto_strip("C")
    _feed(mgr, {"event": "scan_started"})
    mgr.release_window_hold()
    assert mid._written == [HOLD, {"cmd": "goto", "strip": "C"}]


def test_a_pause_made_with_the_button_outlives_a_window(mid):
    """Double press = pause: the engine holds already. Stop and "Keep
    measuring" must not end that pause."""
    mgr = mid._manager
    _feed(mgr, {"event": "strip_ready", "strip": "D"})
    mgr._gesture_held = {"where": "strip", "label": "D"}
    mgr.hold_for_window()
    mgr.release_window_hold()
    assert not mid._written and mgr._gesture_held


def test_patch_by_patch_the_same(spot_tab):
    mgr = spot_tab._manager
    mgr._unread_locs = {"E1", "E2"}
    _feed(mgr, {"event": "spot_ready", "loc": "D2"})
    _feed(mgr, {"event": "patch_read", "loc": "D2", "xyz": [1, 1, 1],
                "exyz": [1, 1, 1], "de": 0.0})
    spot_tab._written.clear()
    mgr.hold_for_window()
    _feed(mgr, {"event": "spot_ready", "loc": "E1"})
    mgr.release_window_hold()
    assert spot_tab._written == [HOLD, RESUME]


# --- the windows ------------------------------------------------------------

def test_a_press_behind_the_window_is_answered_with_a_line(mid):
    from workflow import measurement_messages as M
    mgr = mid._manager
    body = M.M_PRESS_BEHIND_WINDOW.render()[1]
    before = mid._log.toPlainText().count(body)
    mid._hold_reader_for_window()
    _feed(mgr, {"event": "strip_ready", "strip": "D"})
    _feed(mgr, {"event": "held", "strip": "D", "button": True, "here": True})
    _feed(mgr, {"event": "switch"})
    _feed(mgr, {"event": "switch"})
    assert mid._status_bar_lbl.text() == body
    assert mid._log.toPlainText().count(body) == before + 1
    mid._release_reader_after_window()


@pytest.mark.parametrize("how", ["Re-read Strip", "Continue Anyway", "escape"])
def test_strip_read_quickly_holds_and_lets_go(mid, monkeypatch, how):
    from PyQt6.QtWidgets import QPushButton
    from core.measure_pace import PaceConfig
    at_open = []

    def run(dlg):
        at_open.append(list(mid._written))
        if how == "escape":
            dlg.reject()
        else:
            [b for b in dlg.findChildren(QPushButton) if b.text() == how][0].click()
        return 0
    monkeypatch.setattr(mid, "_exec_measurement_window", run)
    pace = SimpleNamespace(mean_seconds=0.115, patches=27, elapsed=3.1,
                           est_samples=23)
    mid._prompt_too_fast_strip("C", pace, PaceConfig(
        min_samples=24, sample_hz=0.0, min_patch_seconds=0.12))
    assert at_open == [[HOLD]], "the window opened with the reader armed"
    last = ({"cmd": "goto", "strip": "C"} if how == "Re-read Strip" else RESUME)
    assert mid._written == [HOLD, last]


@pytest.mark.parametrize("how", ["Re-read Strip", "Continue Anyway", "escape"])
def test_the_rulers_question_holds_and_lets_go(mid, monkeypatch, how):
    from PyQt6.QtWidgets import QPushButton
    at_open = []

    def run(dlg):
        at_open.append(list(mid._written))
        if how == "escape":
            dlg.reject()
        else:
            [b for b in dlg.findChildren(QPushButton) if b.text() == how][0].click()
        return 0
    monkeypatch.setattr(mid, "_exec_measurement_window", run)
    monkeypatch.setattr(mid._manager, "note_ruler_answer",
                        lambda *a, **k: None, raising=False)
    mid._prompt_ruler_not_covered("C", {
        "ask": True, "ask_direction": False, "travel_steps": 100,
        "coverage_steps": 90, "span_steps": 300, "mm_per_step": None})
    assert at_open == [[HOLD]]
    last = ({"cmd": "goto", "strip": "C"} if how == "Re-read Strip" else RESUME)
    assert mid._written == [HOLD, last]


@pytest.mark.parametrize("mode", ["guided", "manual"])
@pytest.mark.parametrize("kind", ["profiling", "verification", "calibration"])
def test_every_run_type_in_both_modes(mid, monkeypatch, kind, mode):
    """The bar's own controller says the run type, the tab the mode."""
    from core.file_manager import FileManager
    from ui.measurement_target_bar import MeasurementTargetController
    ctl = MeasurementTargetController(FileManager(mid._settings))
    ctl.target.run_type = kind
    monkeypatch.setattr(mid, "_target_ctl", ctl, raising=False)
    assert mid._is_verification_run() is (kind == "verification")
    (mid._guided_btn if mode == "guided" else mid._manual_btn).click()
    test_strip_read_quickly_holds_and_lets_go(mid, monkeypatch, "Re-read Strip")
    mid._written.clear()
    _feed(mid._manager, {"event": "strip_ready", "strip": "C"})
    _feed(mid._manager, {"event": "scan_started"})
    _feed(mid._manager, {"event": "strip_read", "strip": "C", "patches": []})
    mid._written.clear()
    test_strip_read_quickly_holds_and_lets_go(mid, monkeypatch, "escape")


def test_a_window_that_raises_still_lets_the_reader_go(mid):
    from ui.tabs.tab_measure import _reader_held
    with pytest.raises(ValueError):
        with _reader_held(mid):
            raise ValueError
    assert mid._written == [HOLD, RESUME]


#: Every window that runs through `_exec_measurement_window` while the
#: measurement is on, and why it does or does not hold the reader. A new one
#: fails here until it is decided.
HELD = {"_prompt_too_fast_strip", "_prompt_ruler_not_covered",
        "_on_strip_partly_misaligned"}
HELD_BY_CALLER = {
    "_unread_choice_window": "_ask_unread_choice",
    "_too_bright_window": "_ask_too_bright",
    "_strip_read_twice_window": "_ask_read_twice",
    "_show_all_stripes_done": "_show_all_stripes_done_while_held",
    "_show_patches_left": "_show_patches_left_pending",
}


def test_the_question_windows_hold_the_reader():
    from ui.tabs.tab_measure import TabMeasure
    for name in HELD:
        src = inspect.getsource(getattr(TabMeasure, name))
        assert src.index("with _reader_held(self)") < src.index(
            "_exec_measurement_window("), name
    for name, caller in HELD_BY_CALLER.items():
        src = inspect.getsource(getattr(TabMeasure, caller))
        assert re.search(r"with _reader_held\(self\)|_release_reader_after_window", src), caller
    src = inspect.getsource(TabMeasure._confirm_end_of_session)
    assert "with _reader_held(self):\n                box.exec()" in src


# --- B6: the log names the strip that failed --------------------------------

def test_the_refused_strip_is_logged_by_its_own_name_and_before_the_window(mid):
    """Strip D failed while the window about C was open; its line said C."""
    mgr = mid._manager
    lines, order = [], []
    mgr._strip_log = SimpleNamespace(clock=1, ready=lambda: None)
    mgr._strip_decided = lambda strip, *a, **k: (lines.append(strip),
                                                 order.append("line"))
    mgr.strip_error.disconnect()              # the tab's window is not wanted
    mgr.strip_error.connect(lambda *_: order.append("window"))
    mgr._dual_strip_now = "C"
    _feed(mgr, {"event": "ruler_strip", "strip": "D"})
    _feed(mgr, {"event": "error", "kind": "misread",
                "detail": "Not enough patches"})
    assert lines == ["D"]
    assert order == ["line", "window"]
