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
BUTTON, KEYS = "Press the button on the instrument", "Press the button on the instrument, the space bar or Return"
DIAL = "First turn the dial back to the measuring position"
#: two steps, one on each line
DIAL_SLIDE = DIAL + "\nThen hold the button, wait for the beep and slide"
DIAL_KEYS = DIAL + "\nThen press the button, the space bar or Return"
BOTH = "Press the button, the space bar or Return, and keep still until both readings are done"
HEAD = "Move the measuring head over the patch, then press the space bar or Return"

#: (family, what, further facts) -> the line that says what to do
TABLE = [
    ("i1pro", "strip", {}, SLIDE), ("i1pro", "patch", {}, KEYS), ("i1pro", "patch", {"two_readings": True}, BOTH),
    ("i1pro", "strip", {"dial_back": True}, SLIDE),                       # it has no dial
    ("colormunki", "strip", {}, SLIDE), ("colormunki", "patch", {}, KEYS),
    ("colormunki", "strip", {"dial_back": True}, DIAL_SLIDE), ("colormunki", "patch", {"dial_back": True}, DIAL_KEYS),
    ("cr30", "patch", {}, KEYS), ("cr30", "patch", {"space": False}, BUTTON),
    ("spectroscan", "patch", {}, HEAD), ("spectroscan", "strip", {}, ""),
    (None, "strip", {}, ""), (None, "patch", {}, ""),                     # unknown: no words, and no beep promised
]


@pytest.mark.parametrize("family,kind,facts,line", TABLE)
def test_what_to_do(family, kind, facts, line):
    start = R.starts_it(family, kind == "patch", **facts)
    assert start == line
    now = R.say_want(R.Want(kind, "F"), start)
    assert now.lines == (line.split("\n") if line else []) and now.kicker == f"Read {kind}"
    assert now.brief == ("Hold the button and slide along the strip" if line == SLIDE else
                         "Turn the dial back first" if line.startswith(DIAL) else "")


def test_every_family_is_in_the_table():
    from tests.test_every_instrument_says_what_is_wanted_now import _instruments
    from ui.ti2_loader import instrument_family
    assert {instrument_family(x) for x in _instruments()} <= {f for f, *_rest in TABLE}


MOMENTS = [
    (R.Want("strip", "F", passes=1), ["pass 1 of 2", "lamp · " + SLIDE]),
    (R.Want("strip", "F", passes=2), ["pass 2 of 2", "UV light · Do not lift the instrument. Read the strip once more"]),
    (R.gave_up("A7"), ["Check that the magnetic cap is off. Then click the patch in the chart to try again, or press “Stop”."]),
    (R.line_up("A1"), ["Move the sight over this patch with the table's own controls, then press the space bar or Return"]),
    (R.calibrate_first("Strip F: calibrate again first to keep M1 and M2"), ["Press K or Calibrate"]),
    (R.calibrate_first("Strip F: calibrate again first to keep M1 and M2", False), ["Press K"]),
    (R.not_calibrated(), ["Press K or Calibrate to try again, or Stop to end."]),
    (R.not_calibrated(False), ["Press K to try again, or Stop to end."]),
    (R.Want("all_read", how="strips"), ["To read a strip again, click it in the chart.", "To finish, press “Stop”."]),
    (R.Want("all_read", how="patches"), ["To read a patch again, click it in the chart.", "To finish, press “Stop”."]),
    (R.Want("all_read"), ["To finish, press “Stop”."]),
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
    assert now.title == "Patch A7 could not be read" and "click the patch" in now.lines[0] and "button" not in now.lines[0]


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
    assert card.now.lines == ((DIAL_KEYS if patch else DIAL_SLIDE).split("\n") if back else [usual])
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
    assert now.title == "Strip F: calibrate again first to keep M1 and M2" and now.lines == ["Press K"]
    running._calibrate_btn.setVisible(True)
    running._dual_pass_one("F")
    qtbot.wait(20)
    assert running._reading_box.card.now.lines == ["Press K or Calibrate"]


# ---- every way that is named works (the owner, 2027-01-01) --------------------------------------
def _key(tab, key, text):  # noqa: F811
    from PyQt6.QtCore import QEvent, Qt
    from PyQt6.QtGui import QKeyEvent
    return tab.eventFilter(tab, QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier, text))


@pytest.fixture
def keys(running, monkeypatch):
    """The tab's own key filter with a reader that listens, and what reaches the reader."""
    from PyQt6.QtCore import Qt
    m, sent = running._manager, []
    monkeypatch.setattr(type(running), "_a_reader_takes_keys", lambda _s: True)
    monkeypatch.setattr(type(running), "_another_window_is_in_front", lambda _s, _o: False)
    monkeypatch.setattr(m, "send_command", lambda cmd: sent.append(cmd["cmd"]))
    monkeypatch.setattr(m, "send_key", lambda key: sent.append(key))
    monkeypatch.setattr(m, "_engine_active", True)
    running._session_live = True
    return lambda name: (sent.clear(), _key(running, *{
        "space": (Qt.Key.Key_Space, " "), "return": (Qt.Key.Key_Return, "\r"), "k": (Qt.Key.Key_K, "k")}[name]),
        list(sent))[1:]


def test_a_waiting_patch_takes_both_keys(running, keys):
    running._manager._patch_wait = "waits"
    assert keys("space") == (True, ["read"])
    running._manager._patch_wait = "waits"
    assert keys("return") == (True, ["\r"])


def test_lining_up_the_sheet_takes_both_keys(running, keys):
    """The reader goes on at any key but Esc and q (`cq_prompt_char`)."""
    running._manager._patch_wait = ""
    assert keys("space") == (True, [" "]) and keys("return") == (True, ["\r"])


@pytest.mark.parametrize("name", ["space", "return"])
def test_both_keys_end_either_pause(running, keys, monkeypatch, name):
    gone = []
    running._gesture_paused = {"where": "strip"}
    monkeypatch.setattr(running, "_gesture_continue", lambda: gone.append("button"))
    assert keys(name) == (True, [])
    running._gesture_paused = None
    monkeypatch.setattr(running, "_page_pause_active", lambda: True)
    monkeypatch.setattr(running, "_page_pause_continue", lambda: gone.append("page"))
    assert keys(name) == (True, []) and gone == ["button", "page"]


def test_k_asks_for_a_calibration(running, keys, monkeypatch):
    asked = []
    monkeypatch.setattr(type(running), "_calibrate_requested_by_user", lambda _s: asked.append(1))
    assert keys("k") == (True, []) and asked == [1]


def test_the_pauses_name_every_way():
    from workflow import measurement_messages as M
    for msg, button in ((M.M_PAGE_PAUSE, False), (M.M_PAGE_PAUSE_END, False), (M.M_PAGE_PAUSE_BUTTON, True),
                        (M.M_PAGE_PAUSE_END_BUTTON, True)):
        body = msg.render(**{"page": 1, "pages": 3, "next_page": 2, "continue": "Go on"})[1]
        assert "“Go on”" in body and "the space bar or Return" in body and ("instrument's button once" in body) == button
    assert R.paused_by_button("strip", "F").lines == [
        "To go on, press the button on the instrument once, the space bar or Return"]


def test_after_the_last_patch_a_click_is_named_where_it_works(running, qtbot, monkeypatch):
    running._began_all_read = False
    for engine, first in ((True, "To read a patch again, click it in the chart."), (False, "To finish, press “Stop”.")):
        monkeypatch.setattr(running._manager, "_engine_active", engine)
        running._on_patch_ready({"patch": "A7", "loc": "A7", "all_done": True})
        qtbot.wait(20)
        assert running._reading_box.card.now.lines[0] == first


def test_the_larger_box_says_where_the_other_ways_are(qapp):
    from ui import reading_card as C
    first, again = (R.say_want(R.pass_one_doubt("C", "other", "F", again=a)) for a in (False, True))
    assert first.larger == "Other options are in the log." and not again.larger
    more = first.larger
    told = lambda now, sizes, large: C.title_and_told(now, sizes, 480, 510, False, large)[3]  # noqa: E731
    assert told(first, C.large_sizes(560), True)[-1] == more
    assert more not in told(first, C.NORMAL, False) and more not in told(again, C.large_sizes(560), True)


# ---- the review before the release (2027-01-01) -------------------------------------------------
def _card(tab, qtbot):  # noqa: F811
    qtbot.wait(20)
    return tab._reading_box.card


@pytest.mark.parametrize("started", [False, True])
def test_with_chartread_a_failed_strip_does_not_stay_for_good(tab, qtbot, monkeypatch, started):  # noqa: F811
    """ArgyllCMS's own reader never says that the strip was read well after it."""
    import time
    monkeypatch.setattr(type(tab), "_session_reads_strips_by_hand", lambda _s: True)
    tab._manager._engine_active = False
    tab.measurement_active.emit(True)
    tab._on_stripe_changed("B")
    tab._scan_started_at = time.monotonic() - 3 if started else None
    tab._report_failed_strip_pace("Not enough patches")
    for strip in "BCD":
        tab._on_stripe_changed(strip)
        assert "not read" not in _card(tab, qtbot).last.headline


def test_with_chartread_the_dial_does_not_stay_for_good(tab, qtbot):  # noqa: F811
    tab._manager._engine_active = False
    tab.measurement_active.emit(True)
    tab._detected_instrument = "X-Rite ColorMunki"
    tab._dial_was_turned_to_calibration()
    for strip in "ABC":
        tab._on_stripe_changed(strip)
        assert _card(tab, qtbot).now.lines[0] == SLIDE


def test_a_patch_clicked_on_a_complete_chart_is_wanted(running, qtbot, monkeypatch):
    m = running._manager
    monkeypatch.setattr(m, "_engine_active", True)
    running._began_all_read = False
    done = lambda loc: running._on_patch_ready({"loc": loc, "all_done": True})      # noqa: E731
    done("A7")
    assert _card(running, qtbot).now.title == "Everything has been read"
    monkeypatch.setattr(m, "goto_patch", lambda loc: False)     # held: nothing was asked for
    running._on_preview_patch_clicked(0, "A7")
    done("A7")
    assert _card(running, qtbot).now.title == "Everything has been read"
    monkeypatch.setattr(m, "goto_patch", lambda loc: True)
    for loc in ("A3", "A7"):                # another one, and the one on which the reader stands
        running._on_preview_patch_clicked(0, loc)
        for _ in range(2):                  # (and again after a reading that failed)
            done(loc)
            assert _card(running, qtbot).now.in_one_line() == f"Read again: patch {loc}"
        running._on_patch_measured({"loc": loc})
        done("A4")
        assert _card(running, qtbot).now.title == "Everything has been read"


def test_a_strip_clicked_on_a_complete_chart_is_wanted(running, qtbot, monkeypatch):
    m = running._manager
    monkeypatch.setattr(m, "_engine_active", True)
    monkeypatch.setattr(m, "_completion_shown", True, raising=False)
    monkeypatch.setattr(m, "user_goto_strip", lambda strip: True)
    running._box_last_strip = "F"
    running._engine_read = {"F": True, "C": True}
    running._say_strip_wanted("F")
    assert _card(running, qtbot).now.title == "Everything has been read"
    for strip in "CF":                      # another one, and the last one, which the reader offers anyway
        monkeypatch.setattr(running, "_letter_for_page_idx", lambda _p, _i, s=strip: s)
        running._on_preview_strip_clicked(0, 0)
        running._say_strip_wanted(strip)
        assert _card(running, qtbot).now.in_one_line() == f"Read again: strip {strip}"
    running._report_strip_pace({"strip": "F", "patches": []})
    running._say_strip_wanted("F")
    assert _card(running, qtbot).now.title == "Everything has been read"


@pytest.mark.parametrize("who", ["hand", "table", "cr30", "chartread"])
def test_a_patch_read_by_hand_that_fails_is_named(running, qtbot, monkeypatch, who):
    monkeypatch.setattr(type(running), "_session_reads_strips_by_hand", lambda _s: False)
    monkeypatch.setattr(type(running), "_reader_reports_readings", lambda _s: who != "chartread")
    monkeypatch.setattr(running, "_spot_session", True, raising=False)
    running._say_now(R.Want("patch", "A7"))
    running._say_last(R.patch_read("A6", False))
    with monkeypatch.context() as m:
        if who in ("table", "cr30"):
            m.setattr(running, {"table": "_table_window", "cr30": "_cr30_bridge"}[who], object(), raising=False)
        running._report_failed_strip_pace("misread")
    assert running._reading_box.last.headline == ("Patch A7 was not read" if who == "hand" else "Patch A6: read")
