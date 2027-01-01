"""The box on the left of the Measure tab says for EVERY instrument what is wanted now, and never names an old strip.

A new instrument needs no change here: the list comes from `scripts/instrument_parity.py`, and a route of its own is
found by the source check at the end. Guide: docs/adding_an_instrument.md, section 12b.
"""
from __future__ import annotations

import ast
import os
import re
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QDialog  # noqa: E402

from core.i18n import set_language  # noqa: E402
from ui.ti2_loader import instrument_family  # noqa: E402
from workflow import measurement_messages as M  # noqa: E402
from workflow import reading_now as R  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def tab(qtbot):
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from ui.tabs.tab_measure import TabMeasure
    settings = AppSettings()
    settings.set("measure_card_large", False)
    t = TabMeasure(ArgyllRunner(settings), settings)
    qtbot.addWidget(t)
    t.resize(1280, 800)
    t.show()
    qtbot.waitExposed(t)
    yield t
    settings.set("measure_card_large", False)


def _card(tab, qtbot):
    qtbot.wait(20)
    return tab._reading_box.card


def _instruments() -> list:
    from data.patch_db import INSTRUMENT_LABELS
    return sorted({*INSTRUMENT_LABELS, *INSTRUMENT_LABELS.values(), "", "An instrument nobody knows"})


# ---- the words --------------------------------------------------------------------------------
@pytest.mark.parametrize("patch", [False, True])
@pytest.mark.parametrize("name", _instruments())
def test_every_known_instrument_has_a_request_that_is_true_of_it(name, patch):
    how = R.starts_it(instrument_family(name), patch)
    now = R.say_want(R.Want("patch" if patch else "strip", "F", 1, 2), how)
    assert now.actor == R.PERSON and now.label == "F" and now.kicker
    assert "page 1 of 2" in " ".join(now.lines)
    if not patch:
        assert "space" not in how and "Return" not in how, "a strip never starts from the keyboard"
    if instrument_family(name) is None:
        assert how == "", "no words are better than wrong ones"


def test_a_cr30_takes_the_space_bar_only_when_its_white_tile_is_known():
    assert "space bar" in R.starts_it("cr30", True, True)
    assert "space bar" not in R.starts_it("cr30", True, False)


def test_a_dual_scan_names_the_pass_and_its_light():
    one = R.say_want(R.Want("strip", "F", passes=1), R.starts_it("i1pro", False))
    two = R.say_want(R.Want("strip", "F", passes=2), R.starts_it("i1pro", False))
    assert one.lines == ["pass 1 of 2", "lamp · Hold the button, wait for the beep, then slide along the strip"]
    assert two.lines == ["pass 2 of 2", "UV light · Do not lift the instrument. Read the strip once more"] and two.passes == 2


def test_an_instrument_that_says_nothing_is_measuring_with_a_count():
    now = R.say_want(R.Want("measuring"), "", (120, 484))
    assert (now.actor, now.title, now.lines) == (R.MACHINE, "Measuring", ["120 of 484 patches read"])


def test_a_row_read_by_the_instrument_is_no_request():
    for who, word in (("table", "The table"), ("isis", "The i1iSis")):
        now = R.say_want(R.Want("row", "D", 1, 1, at="D7", who=who))
        assert now.actor == R.MACHINE and word in now.kicker and now.lines == ["patch D7"]


def test_before_the_first_reading():
    assert R.nothing_yet("strip").headline == "No strip read yet"
    assert "240 of 484" in R.nothing_yet("strip", (240, 484)).headline
    assert R.nothing_yet("patch", None, 2).headline == "Reading 2 of this chart · No patch read yet"


# ---- in the tab -------------------------------------------------------------------------------
def test_it_comes_with_the_measurement_and_goes_after_it(tab, qtbot):
    box = tab._reading_box
    assert not box.isVisible() and tab._file_grp.isVisible() and tab._mode_row_widget.isVisible()
    tab.measurement_active.emit(True)
    assert box.isVisible() and not tab._file_grp.isVisible() and not tab._mode_row_widget.isVisible()
    assert _card(tab, qtbot).now.title == "Measuring"       # a route that says nothing
    tab.measurement_active.emit(False)
    qtbot.waitUntil(lambda: not box.isVisible(), timeout=2000)
    assert tab._file_grp.isVisible() and tab._mode_row_widget.isVisible() and tab._stack.isVisible()


def test_a_new_measurement_never_shows_the_last_ones_strip(tab, qtbot):
    tab.measurement_active.emit(True)
    tab._say_now(R.Want("strip", "F"))
    tab._say_last(R.strip_read("E", "ok"))
    assert _card(tab, qtbot).now.label == "F"
    tab.measurement_active.emit(False)
    tab.measurement_active.emit(True)
    card = _card(tab, qtbot)
    assert card.now.label == "" and "E" not in card.last.headline


def test_an_open_window_is_named_and_the_strip_comes_back(tab, qtbot):
    tab.measurement_active.emit(True)
    tab._say_now(R.Want("strip", "F"))
    dlg = QDialog(tab)
    dlg.setWindowTitle("Calibration Required")
    dlg.open()
    qtbot.waitUntil(lambda: tab._reading_box.card.now.title == "Calibration Required", timeout=2000)
    assert tab._reading_box.card.now.lines == ["The window is waiting for you"]
    dlg.setWindowTitle("Calibration Complete")              # the same window goes on
    qtbot.waitUntil(lambda: tab._reading_box.card.now.title == "Calibration Complete", timeout=2000)
    dlg.accept()
    qtbot.waitUntil(lambda: tab._reading_box.card.now.label == "F", timeout=2000)


def test_the_last_window_after_the_end_keeps_the_box(tab, qtbot):
    tab.measurement_active.emit(True)
    dlg = QDialog(tab)
    dlg.setWindowTitle("All Strips Read")
    tab.measurement_active.emit(False)
    dlg.open()
    qtbot.wait(500)
    assert tab._reading_box.isVisible() and tab._reading_box.card.now.title == "All Strips Read"
    dlg.accept()
    qtbot.waitUntil(lambda: not tab._reading_box.isVisible(), timeout=2000)


def test_the_pauses_go_before_the_strip(tab, qtbot):
    tab.measurement_active.emit(True)
    tab._say_now(R.Want("strip", "F"))
    tab._gesture_paused = {"where": "strip", "label": "F"}
    tab._box_again()
    assert _card(tab, qtbot).now.title == "Paused at strip F"
    tab._gesture_paused = None
    tab._page_pause = {"said": R.PagePause("Page 1 of 2 is done")}
    tab._box_again()
    assert _card(tab, qtbot).now.title == "Page 1 of 2 is done"
    tab._page_pause = None
    tab._box_again()
    assert _card(tab, qtbot).now.label == "F"


def test_larger_takes_the_column_and_is_remembered(tab, qtbot, monkeypatch):
    monkeypatch.setattr(type(tab), "_reader_reports_readings", lambda _self: True)      # (else the log stays)
    box = tab._reading_box
    tab.measurement_active.emit(True)
    small = _card(tab, qtbot).height()
    tab._log.setFocus()
    box.card.icon.click()
    assert _card(tab, qtbot).height() > 1.5 * small
    assert not tab._stack.isVisible() and not tab._log.isVisible() and tab._stop_btn.isVisible()
    assert tab.window().focusWidget() in (None, tab._left_panel), "the space bar would press the next button"
    assert tab._settings.get("measure_card_large", False) is True
    tab.measurement_active.emit(False)
    qtbot.waitUntil(lambda: not box.isVisible(), timeout=2000)
    assert tab._stack.isVisible() and tab._log.isVisible()
    tab.measurement_active.emit(True)
    assert _card(tab, qtbot).large
    box.card.icon.click()
    assert _card(tab, qtbot).height() == small and tab._log.isVisible()


def test_nothing_of_it_takes_the_keyboard(tab, qtbot):
    from PyQt6.QtCore import Qt
    tab.measurement_active.emit(True)
    box = tab._reading_box
    assert box.card.focusPolicy() == Qt.FocusPolicy.NoFocus == box.card.icon.focusPolicy()
    assert box.line.focusPolicy() == Qt.FocusPolicy.NoFocus == box.line.arrow.focusPolicy()


def test_a_screen_reader_gets_all_of_it_in_one_text(tab, qtbot):
    tab.measurement_active.emit(True)
    tab._say_now(R.Want("strip", "F", passes=2))
    tab._say_last(R.strip_read("E", "fast", "3.1 s"))
    said = _card(tab, qtbot).accessibleName()
    for words in ("Read strip: F", "pass 2 of 2", "UV light", "Strip E: too fast", "3.1 s"):
        assert words in said


def test_the_tables_rows_reach_the_box(tab, qtbot):
    tab.measurement_active.emit(True)
    tab._say_row({"event": "row_start", "page": 1, "row": 4, "locs": ["D1", "D2"]}, "table")
    tab._say_row({"event": "patch_next", "loc": "D2"}, "table")
    now = _card(tab, qtbot).now
    assert now.label == "D" and now.lines[0] == "patch D2"
    tab._say_row({"event": "row_end", "status": "failed"}, "table")
    assert _card(tab, qtbot).last.headline == "Row D: could not be read"


@pytest.mark.parametrize("mode", ["guided", "manual"])
def test_the_line_opens_the_locked_settings_and_all_comes_back(tab, qtbot, mode):
    tab._stack.setCurrentIndex(0 if mode == "guided" else 1)
    qtbot.wait(20)
    view = tab._g_view_wrap if mode == "guided" else tab._m_live_view
    scroll = tab._g_scroll if mode == "guided" else tab._m_scroll
    scroll.verticalScrollBar().setValue(25)
    was = scroll.verticalScrollBar().value()
    box = tab._reading_box
    tab.measurement_active.emit(True)
    qtbot.wait(20)
    assert box.line.isVisible() and not tab._stack.isVisible() and view.isVisible()
    box.line.arrow.click()
    qtbot.wait(20)
    assert tab._stack.isVisible() and box.card.line and box.card.height() < 60 and view.isVisibleTo(tab)
    box.line.arrow.click()
    qtbot.wait(20)
    assert not tab._stack.isVisible() and not box.card.line
    box.line.arrow.click()                                  # it ends with the settings open
    tab.measurement_active.emit(False)
    qtbot.waitUntil(lambda: not box.isVisible(), timeout=2000)
    qtbot.wait(50)
    assert tab._stack.isVisible() and tab._mode_row_widget.isVisible() and not box.hold.isVisible()
    assert view.isVisible() and box.hold.layout().indexOf(view) < 0
    assert scroll.verticalScrollBar().value() == was
    tab.measurement_active.emit(True)
    assert not box.settings_open, "a new measurement begins with the settings closed"


@pytest.mark.parametrize("high", range(600, 700, 10))
def test_live_preview_never_moves_to_and_fro_below_the_box(tab, qtbot, high, monkeypatch):
    """The decision asked for the height the log happened to be on the way to, and for the view's height where it stood
    at that moment: at some window heights it changed back and forth, and a line flashed below the log moved it too
    (seen on screen in French, 2026-12-30)."""
    seen, real = [], tab._live_preview_home
    tab.resize(1280, high)
    tab.measurement_active.emit(True)
    qtbot.wait(60)
    monkeypatch.setattr(tab, "_live_preview_home", lambda home: (seen.append(home), real(home)))
    for text in ("", "a line", "", "another"):
        tab._status_bar_lbl.setText(text)
        tab._status_bar_lbl.setVisible(bool(text))
        for _ in range(3):
            tab._share_the_column()
            qtbot.wait(5)
    assert len(set(seen)) == 1, seen


def test_the_pauses_small_line_is_never_cut(qapp):
    from PyQt6.QtWidgets import QWidget
    from ui.reading_card import ReadingCard
    from ui.reading_pause import PausePage
    said = []
    host = QWidget()
    card = ReadingCard(host)
    page = PausePage(card, ("Title", "Help"))
    card.resize(548, 184)
    card._text = lambda p, x, y, text, f, room: said.append(text) or 0.0
    for click, want in (("To read a strip again, click it.", 0), ("a long sentence " * 12, 1)):
        said.clear()
        page.say(R.PagePause("Done", "Look at it.", click, "Nothing", short="short"))
        page.grab()
        assert (click, "short")[want] in said


def test_the_line_names_only_what_this_measurement_was_started_with(tab, qtbot):
    from workflow.measure_manager import MeasureParams
    p = tab._started_with = MeasureParams(ti1_path=Path("x.ti1"), force_bidir=True, engine_helper=Path("h"))
    assert tab._settings_in_words() == "Guided · both directions · wrong strip check on"
    p.engine_dual_args = ["--dual"]
    assert "M0, M1, M2" in tab._settings_in_words()
    p.engine_dual_args, p.patch_by_patch = None, True
    assert tab._settings_in_words() == "Guided · patch by patch"
    tab._started_with = None                                # a table, an i1iSis, a reader nobody knows
    assert tab._settings_in_words() == "Guided · settings of this measurement"


# ---- the look ---------------------------------------------------------------------------------
#: every reason the box can name for a doubtful first pass (2026-12-31)
def _doubts():
    return [R.say_want(R.pass_one_doubt("AB", kind, "BD", again)) for kind in ("other", "twice", "reversed", "slip")
            for again in (False, True)]


LANGS = ["en"] + sorted(p.stem for p in (ROOT / "data" / "i18n").glob("*.json"))


def _dual_calibration():
    return [R.say_want(R.calibrate_first(m.render(strip="AB")[0]))
            for m in (M.M_DUAL_PASS_ONE_NO_CAL, M.M_DUAL_PASS_ONE_NO_CAL_KEPT)]


@pytest.mark.parametrize("lang", LANGS)
def test_no_text_is_cut_in_any_language(qapp, lang):
    from ui import reading_card as C
    set_language(lang)
    try:
        width = 580 - 32                    # the left side is 580 wide, less its margins
        calibrating = [R.say_want(R.calibrating(x)) for x in ("i1pro", "colormunki", None)] + [
            R.say_want(R.calibrating("i1pro", *M.M_DUAL_CAL_TILE.render())), R.say_want(R.not_calibrated())]
        for sizes, high in ((C.NORMAL, 1), (C.SMALL, 1), (C.large_sizes(420), 2)):
            for now in (*calibrating, R.say_want(R.gave_up("AB12")), R.say_want(R.line_up("AB12")), R.say_want(
                    R.not_calibrated(False)), R.say_want(R.Want("all_read", how="patches")), *_dual_calibration(), R.paused_by_button("strip", "AB"), R.window_open("A"), R.say_want(R.press_to_end("AB")),
                        R.say_want(R.pass_one_refused("AB")), R.say_want(R.pass_one_refused("AB", red=True)),
                        *_doubts(), R.say_want(R.paused_unsaved("Continue Measurement", "Stop")), R.say_want(R.Want("all_read", how="strips")),
                        R.say_want(R.Want("measuring"), "", (1234, 2345))):
                f, rows, size, told = C.title_and_told(
                    now, sizes, width - 70, width - 40, sizes is C.SMALL, high == 2)
                assert "…" not in "".join(rows), (now.title, sizes)
                if now in calibrating:
                    assert " ".join(told).replace(" ", "") == "".join(now.lines).replace(" ", ""), "all of it"
                assert told and "…" not in "".join(told), now.lines
                for line in told:
                    font = C.fitted(line, C._f(size), width - 40)
                    assert C.QFontMetrics(font).horizontalAdvance(line) <= width - 40, line
            for last in [R.strip_read("AB", v) for v in ("read", "ok", "close", "fast", "failed", "failed_fast",
                                                         "failed_slow", "failed_unclear")] + [
                    R.patch_read("AB12", True, (1, 2, 3), (1, 2, 3)), R.row_read("AB", False),
                    R.row_dropped("AB"), R.patch_failed("AB12")]:
                room = width - 40 - sizes.head - 13 - (max(40, sizes.swatch) + 14 if last.expected else 0)
                font = C.fitted(last.headline, C._f(sizes.head, True), room)
                assert C.QFontMetrics(font).horizontalAdvance(last.headline) <= room, last.headline
    finally:
        set_language("en")


def _stays_inside(card, now) -> None:
    """The rows beside the letter stay above the line and do not run under the icon."""
    if not now.label or card.line:
        return
    if card.large and card.beside_at and card.beside_from < card.kicker_at[0]:
        y, high, _end = card.beside_at[0]
        assert y - high * .36 >= card.kicker_at[1] + 4, (now.lines, "the first row touches the words above the letter")
    for y, high, end in card.beside_at:
        assert y - high / 2 >= 3 and y + high / 2 <= card.sizes().top - 1, (now.lines, y, high, card.low, card.large)
        assert end <= card.width() - 18 + 1 and (y - high / 2 > 39 or end <= card.width() - 39), (now.lines, y, end)


@pytest.mark.parametrize("form", ["normal", "low", "large", "line"])
@pytest.mark.parametrize("lang", LANGS)
def test_the_drawn_box_cuts_nothing(qapp, lang, form, monkeypatch):
    """The box as it is drawn: on screen a Japanese line was cut in the large form (no spaces, so it was never broken)
    and a German one in the middle of a sentence (a part of a pixel too wide, 2026-12-30)."""
    from ui import reading_card as C
    cut, real = [], C.shown

    def looked_at(text, font, room):
        got = real(text, font, room)
        if "…" in got[1]:
            cut.append((text, got[1]))
        return got
    monkeypatch.setattr(C, "shown", looked_at)
    card = C.ReadingCard()
    set_language(lang)
    try:
        slide, press = R.starts_it("i1pro", False), R.starts_it("cr30", True)
        wanted = [R.say_want(R.Want("strip", "AB", page=2, pages=13, passes=n), slide) for n in (0, 1, 2)]
        wanted.append(R.say_want(R.Want("patch", "AB12", page=2, pages=13, colour=(9, 9, 9)), press))
        starts = {(p, R.starts_it(f, p, sp, dial_back=d, two_readings=two)) for f in ("i1pro", "colormunki", "cr30", "spectroscan")
                  for p in (False, True) for sp in (False, True) for d in (False, True) for two in (False, True)}
        for patch, start in sorted(x for x in starts if x[1]):
            wanted += [R.say_want(R.Want(kind, "AB12" if kind == "patch" else "AB", page=page, pages=13, colour=colour), start)
                       for kind, colour in (("strip", ()), ("patch", ()), ("patch", (9, 9, 9))) for page in (0, 12)
                       if patch == (kind == "patch")]
        wanted += [R.say_want(w) for w in (R.gave_up("AB12"), R.line_up("AB12"))] + _dual_calibration()
        wanted += [R.say_want(w) for w in (
            R.Want("all_read", how="strips"), R.pass_one_refused("AB", red=True), R.press_to_end("AB"),
            R.paused_unsaved("Continue Measurement", "Stop"), R.sheet_wanted("Put the sheet into the FD-9"))]
        wanted += _doubts()
        read = (*(R.strip_read("AB", v, "2.1 s (needs 3.4 s)") for v in (
            "failed", "failed_fast", "failed_slow", "failed_unclear")), R.patch_read("AB12", True, (1, 2, 3), (1, 2, 3)),
                R.held_back("AB", True), R.held_back("AB", False))
        for width in (548, 541):
            card.fit(form == "low", form == "large", form == "line", 0)
            card.resize(width, 400 if form == "large" else card.height())
            for n, now in enumerate(wanted):
                for last in read if n < 12 else read[:1]:       # (the lower half does not know the upper one)
                    card.say(now, last)
                    card.grab()
                    _stays_inside(card, now)
    finally:
        set_language("en")
        card.deleteLater()
    if form == "line":          # (one line has its words only as far as there is room; the strip's are made for it)
        cut = [x for x in cut if x[0] in (slide, R.in_short(slide)) or x[0] in {y.short for y in read if y.short}]
    assert not cut, cut


@pytest.mark.parametrize("lang", LANGS)
def test_the_pass_is_never_torn_apart(qapp, lang, monkeypatch):
    """In the larger box "pass 1 of" stood above what to do and the "2" below it (seen on screen, 2027-01-01)."""
    from ui import reading_card as C
    drawn, real = [], C.shown
    monkeypatch.setattr(C, "shown", lambda text, font, room: drawn.append(text) or real(text, font, room))
    card = C.ReadingCard()
    set_language(lang)
    try:
        for form, high in ((False, 0), (True, 560), (True, 400)):
            card.fit(False, form)
            for width in (548, 541, 500):
                card.resize(width, high or card.height())
                for name in ("A", "M", "AB"):
                    for n in (1, 2):
                        now = R.say_want(R.Want("strip", name, passes=n), R.starts_it("i1pro", False))
                        card.say(now, R.strip_read("A", "ok"))
                        drawn.clear()
                        card.grab()
                        assert now.lines[0] in drawn, (width, high, name, drawn)
    finally:
        set_language("en")
        card.deleteLater()


# ---- a route of its own is found --------------------------------------------------------------
def test_who_starts_a_measurement_says_what_it_wants():
    """Whoever emits `measurement_active(True)` says something, or is on this list with its reason."""
    silent = {"fd9_measurement.py": "its driver reads whole pages: the box says Measuring and counts the patches"}
    found = 0
    for path in sorted((ROOT / "ui").rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        if "measurement_active.emit(True)" not in text or path.name in silent:
            continue
        for f in ast.walk(ast.parse(text)):
            if isinstance(f, ast.FunctionDef):
                src = ast.get_source_segment(text, f) or ""
                if "measurement_active.emit(True)" in src:
                    found += 1
                    assert re.search(r"\b_say_now\(", src), (path.name, f.name)
    assert found >= 3
