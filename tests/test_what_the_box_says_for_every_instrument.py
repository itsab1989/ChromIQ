"""Every instrument family and every moment of a measurement: the words of the box, pinned (2027-01-01).

A fact review of the box found words that were not wrong but not enough ("Hold the button and slide" without the beep,
on which the reading starts) and moments in which an old line stayed. Read in the drivers: which instrument beeps
(`issue_scan_ready`: the i1Pro family and the ColorMunki, for every strip), which one starts from the keyboard, which one
moves by itself. Whoever changes a line here changes what a person beside an instrument does."""
from __future__ import annotations

import pytest

from tests.test_every_instrument_says_what_is_wanted_now import tab  # noqa: F401 - the fixture
from workflow import reading_now as R

SLIDE = "Hold the button, wait for the beep, then slide along the strip"
BUTTON, KEYS = "Press the button on the instrument", "Press the button on the instrument, or the space bar"
DIAL = "First turn the dial back to the measuring position"
BOTH = "Press the button, and keep still until both readings are done"
HEAD = "Move the measuring head over the patch, then press Return"

#: (family, what, further facts) -> the line that says what to do
TABLE = [
    ("i1pro", "strip", {}, SLIDE), ("i1pro", "patch", {}, KEYS), ("i1pro", "patch", {"two_readings": True}, BOTH),
    ("i1pro", "strip", {"dial_back": True}, SLIDE),                       # it has no dial
    ("colormunki", "strip", {}, SLIDE), ("colormunki", "patch", {}, KEYS),
    ("colormunki", "strip", {"dial_back": True}, DIAL), ("colormunki", "patch", {"dial_back": True}, DIAL),
    ("cr30", "patch", {}, KEYS), ("cr30", "patch", {"space": False}, BUTTON),
    ("spectroscan", "patch", {}, HEAD), ("spectroscan", "strip", {}, ""),
    (None, "strip", {}, ""), (None, "patch", {}, ""),                     # unknown: no words, and no beep promised
]


@pytest.mark.parametrize("family,kind,facts,line", TABLE)
def test_what_to_do(family, kind, facts, line):
    start = R.starts_it(family, kind == "patch", **facts)
    assert start == line
    now = R.say_want(R.Want(kind, "F"), start)
    assert now.lines == ([line] if line else []) and now.kicker == f"Read {kind}"
    assert now.brief == ("Hold the button and slide along the strip" if line == SLIDE else "")


def test_every_family_is_in_the_table():
    from tests.test_every_instrument_says_what_is_wanted_now import _instruments
    from ui.ti2_loader import instrument_family
    assert {instrument_family(x) for x in _instruments()} <= {f for f, *_rest in TABLE}


MOMENTS = [
    (R.Want("strip", "F", passes=1), ["pass 1 of 2", "lamp · " + SLIDE]),
    (R.Want("strip", "F", passes=2), ["pass 2 of 2", "UV light · Do not lift the instrument. Read the strip once more"]),
    (R.gave_up("A7"), ["Check that the magnetic cap is off. Then press “Stop”, choose “Save and stop” and start the "
                       "measurement again to continue it."]),
    (R.line_up("A1"), ["Move the sight over this patch with the table's own controls, then press Return"]),
    (R.calibrate_first("Strip F: calibrate again first to keep M1 and M2"), ["Press K or Calibrate"]),
    (R.Want("row", "3", who="table"), []), (R.Want("row", "3", who="isis"), []),
]


@pytest.mark.parametrize("want,lines", MOMENTS)
def test_the_other_moments(want, lines):
    assert R.say_want(want, SLIDE if want.kind == "strip" else "").lines == lines


LAST = [
    (R.strip_read("F", "read"), "ok", "Strip F: read"), (R.strip_read("F", "ok"), "ok", "Strip F: good reading speed"),
    (R.strip_read("F", "close"), "close", "Strip F: almost too fast"),
    (R.strip_read("F", "fast"), "fast", "Strip F: too fast, read more slowly"),
    (R.strip_read("F", "failed_unclear"), "close", "Strip F was not read"),
    (R.patch_read("A7", False), "ok", "Patch A7: read"), (R.patch_read("A7", True), "close", "Patch A7: far from expected"),
    (R.patch_failed("A7"), "close", "Patch A7 was not read"),
    (R.row_read("3", True), "ok", "Row 3: read"), (R.row_read("3", False), "close", "Row 3: could not be read"),
    (R.row_dropped("3"), "close", "Row 3: readings not kept"),
]


@pytest.mark.parametrize("last,kind,words", LAST)
def test_how_it_went(last, kind, words):
    assert (last.kind, last.headline) == (kind, words)


# ---- the moments in which an old line stayed --------------------------------------------------
@pytest.fixture
def running(tab, qtbot, monkeypatch):  # noqa: F811
    monkeypatch.setattr(type(tab), "_reader_reports_readings", lambda _self: True)
    monkeypatch.setattr(type(tab), "_session_reads_strips_by_hand", lambda _self: True)
    tab.measurement_active.emit(True)
    tab._current_strip_letter = "F"
    tab._say_last(R.strip_read("E", "ok"))
    qtbot.wait(20)
    assert tab._reading_box.card.last.headline == "Strip E: good reading speed"
    return tab


def _last(tab, qtbot):  # noqa: F811
    qtbot.wait(20)
    return tab._reading_box.card.last


@pytest.mark.parametrize("case", ["hint off", "no start", "connection", "unknown instrument"])
def test_a_failed_strip_never_keeps_the_one_before(running, qtbot, monkeypatch, case):
    import time
    running._scan_started_at = None if case == "no start" else time.monotonic() - 3
    if case == "hint off":
        running._settings.set("pace_hint_enabled", False)
    if case == "unknown instrument":
        running._reported_instrument = "X-Rite DTP41"
    try:
        running._report_failed_strip_pace("communication problem" if case == "connection" else "Not enough patches")
    finally:
        running._settings.set("pace_hint_enabled", True)
    last = _last(running, qtbot)
    assert (last.headline, last.detail) == ("Strip F was not read", "Please read the strip again.")


def test_an_instrument_without_a_known_speed_is_not_judged(running, qtbot):
    import time
    ev = {"strip": "F", "patches": [{"loc": f"F{n}"} for n in range(1, 21)]}
    for name, words in (("X-Rite DTP41", "Strip F: read"), ("X-Rite i1 Pro 2", "Strip F: too fast, read more slowly")):
        running._reported_instrument = name
        running._scan_started_at = time.monotonic() - .05
        running._prompt_too_fast_strip = lambda *_a: None
        running._report_strip_pace(ev)
        assert _last(running, qtbot).headline == words, name


def test_one_that_said_no_name_is_judged_as_before(tab):  # noqa: F811
    tab._reported_instrument = None
    assert tab._speed_is_known()


def test_a_cr30_patch_that_fails_and_one_that_is_given_up(running, qtbot, monkeypatch):
    monkeypatch.setattr(type(running), "_show_cr30_read_failed_window", lambda self, *_a: None)
    running._say_now(R.Want("patch", "A7"))
    running._say_last(R.patch_read("A6", False))
    running._on_cr30_read_failed("A7", "no answer")
    assert _last(running, qtbot).headline == "Patch A7 was not read"
    assert running._reading_box.card.now.label == "A7", "it is armed again"
    running._on_cr30_gave_up("A7", "no answer")
    assert _last(running, qtbot).headline == "Patch A7 was not read"
    now = running._reading_box.card.now
    assert now.title == "Patch A7 could not be read" and "Save and stop" in now.lines[0] and "button" not in now.lines[0]


def test_a_row_whose_readings_were_dropped_is_not_read(running, qtbot):
    running._say_row({"event": "row_start", "row": 6, "page": 1, "locs": ["F1", "F2"]}, "table")
    running._say_row({"event": "row_end", "row": 6, "page": 1, "status": "read"}, "table")
    assert _last(running, qtbot).headline == "Row F: read"
    running._say_row({"event": "row_dropped", "row": 6, "page": 1, "locs": ["F1", "F2"]}, "table")
    last = _last(running, qtbot)
    assert (last.headline, last.detail) == ("Row F: readings not kept", "This row counts as not read.")


def test_the_spectroscan_asks_for_its_sight(running, qtbot):
    running._manager.xy_locate.emit("A1")
    qtbot.wait(20)
    assert running._reading_box.card.now.title == "Line up the sheet: patch A1"


def test_the_engine_says_which_patch_to_line_up(tab, qtbot):  # noqa: F811
    with qtbot.waitSignal(tab._manager.xy_locate, timeout=1000) as got:
        tab._manager._handle_engine_line('{"event":"xy_locate","patch":"A1"}', lambda _line: None)
    assert got.args == ["A1"]


@pytest.mark.parametrize("chart,back", [("X-Rite ColorMunki", True), ("X-Rite i1 Pro 2", False)])
@pytest.mark.parametrize("patch", [False, True])
def test_the_dial_of_a_colormunki_after_a_calibration(running, qtbot, chart, back, patch):
    running._detected_instrument = chart
    running._say_now(R.Want("patch", "A7") if patch else R.Want("strip", "F"))
    usual = KEYS if patch else SLIDE
    qtbot.wait(20)
    card = running._reading_box.card
    assert card.now.lines[0] == usual
    running._dial_was_turned_to_calibration()
    qtbot.wait(20)
    assert card.now.lines[0] == (DIAL if back else usual)
    running._on_patch_measured({"loc": "A7"}) if patch else running._on_scan_started()
    qtbot.wait(20)
    assert card.now.lines[0] == usual


def test_both_ways_to_calibrate_know_the_dial():
    import inspect

    from ui.tabs.tab_measure import TabMeasure
    src = inspect.getsource(TabMeasure)
    assert src.count("TabMeasure._dial_was_turned_to_calibration(self)") == 2


def test_a_dual_scan_patch_by_patch_and_a_calibration_that_is_due(running, qtbot, monkeypatch):
    running._detected_instrument = "X-Rite i1 Pro 2"
    running._dual_live = True
    running._say_now(R.Want("patch", "A7"))
    qtbot.wait(20)
    assert running._reading_box.card.now.lines[0] == BOTH
    import ui.tabs.tab_measure as T
    monkeypatch.setattr(T, "_dual_cal_unusable", lambda _tab: True)
    monkeypatch.setattr(T, "_dual_cal_mendable", lambda _tab: True)
    running._dual_pass_one("F")
    qtbot.wait(20)
    now = running._reading_box.card.now
    assert now.title == "Strip F: calibrate again first to keep M1 and M2" and now.lines == ["Press K or Calibrate"]
