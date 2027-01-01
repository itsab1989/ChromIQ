"""2027-01-01: a click or a key that the dual scan holds back is answered in the lower half of the box.

It was a small grey line at the very bottom, which pushed Stop and the log up as it came. Now: for 8 seconds after the
last click, and gone at once when it is out of date (docs/design/i1pro2_dual_scan.md section 34)."""
from __future__ import annotations

import pytest
from PyQt6.QtGui import QFontMetrics
from PyQt6.QtWidgets import QDialog

from core.i18n import set_language
from tests.test_every_instrument_says_what_is_wanted_now import LANGS, tab  # noqa: F401 - the fixture
from workflow import reading_now as R

OTHER = "Change strip? Press the button first"
PRESS = "Press the button on the instrument once, without sliding. Then click the strip you want on the screen."
SHORT = "Change strip? Press the button once, then click the strip"


@pytest.fixture
def waiting(tab, qtbot, monkeypatch):  # noqa: F811
    """Strip B after a pass 1 that looks wrong; strip A was read before."""
    monkeypatch.setattr(type(tab), "_reader_reports_readings", lambda _self: True)
    tab.measurement_active.emit(True)
    tab._dual_reset()
    tab._dual_live = True
    tab._say_last(R.strip_read("A", "ok"))
    tab._on_dual_pass({"strip": "B", "pass": "uv", "of": 2, "lamp_ok": True,
                       "doubt": {"kind": "other", "strip": "B", "like": "D"}})
    qtbot.wait(30)
    return tab


def _low(tab, qtbot):  # noqa: F811
    qtbot.wait(30)
    return tab._reading_box.card.last


def test_it_says_why_and_what_first_and_stop_does_not_move(waiting, qtbot):
    stop, log = waiting._stop_btn, waiting._log
    was = stop.mapTo(waiting, stop.rect().topLeft()), log.size(), waiting._status_bar_lbl.isVisible()
    waiting._on_dual_pass_held("B")
    last = _low(waiting, qtbot)
    assert (last.kind, last.headline, last.detail) == ("held", OTHER, PRESS)
    assert (stop.mapTo(waiting, stop.rect().topLeft()), log.size(), waiting._status_bar_lbl.isVisible()) == was
    assert OTHER in waiting._reading_box.card.accessibleName() and PRESS in waiting._reading_box.card.accessibleName()
    # the upper half still says what is wanted
    assert waiting._reading_box.card.now.title == "Strip B: pass 1 looks like strip D"


def test_a_second_pass_that_is_due_is_named(waiting, qtbot):
    waiting._on_dual_pass({"strip": "B", "pass": "uv", "of": 2, "lamp_ok": True})
    waiting._on_dual_pass_held("B")
    last = _low(waiting, qtbot)
    assert (last.headline, last.detail) == (
        "Change strip? Read pass 2 first", "Read pass 2 of strip B. Then click the strip you want on the screen.")
    assert last.short == last.headline


def test_eight_seconds_after_the_last_click(waiting, qtbot):
    from ui import reading_box
    assert reading_box.HELD_MS == 8000
    box = waiting._reading_box
    assert box._held_goes.interval() == 8000
    box._held_goes.setInterval(300)
    gone = []
    box._held_goes.timeout.connect(lambda: gone.append(1))
    waiting._on_dual_pass_held("B")
    qtbot.wait(200)
    waiting._on_dual_pass_held("B")         # every click begins the time anew, and none waits in a queue
    qtbot.wait(200)                         # (400 ms after the first click, 200 ms after the second)
    assert box.card.last.kind == "held" and not gone
    qtbot.waitUntil(lambda: box.card.last.kind == "ok", timeout=2000)
    assert box.card.last.headline == "Strip A: good reading speed"
    qtbot.wait(500)
    assert box.card.last.kind == "ok"
    assert waiting._log.toPlainText().count(f"[{SHORT}]") == 1


@pytest.mark.parametrize("end", ["step", "result", "window", "button", "page", "stop"])
def test_it_goes_at_once_when_it_is_out_of_date(waiting, qtbot, end):
    box = waiting._reading_box
    waiting._on_dual_pass_held("B")
    assert _low(waiting, qtbot).kind == "held"
    dlg = None
    if end == "step":
        waiting._say_now(R.Want("strip", "B", passes=1, again=True))
    elif end == "result":
        waiting._say_last(R.strip_read("B", "close"))
    elif end == "window":
        dlg = QDialog(waiting)
        dlg.setWindowTitle("Calibration Required")
        dlg.open()
    elif end == "button":
        waiting._gesture_paused = {"where": "strip", "label": "B"}
        waiting._box_again()
    elif end == "page":
        waiting._page_pause = {"said": R.PagePause("Page 1 of 2 is done")}
        waiting._box_again()
    else:
        waiting.measurement_active.emit(False)
    qtbot.waitUntil(lambda: box.card.last.kind != "held", timeout=1000)
    assert not box._held_goes.isActive()
    if end == "result":
        assert box.card.last.headline.startswith("Strip B")
    if dlg is not None:                     # and it does not come back behind the window
        dlg.accept()
        assert _low(waiting, qtbot).kind == "ok"


def test_a_warning_that_stands_there_keeps_its_count(waiting, qtbot):
    box = waiting._reading_box
    box.say_also("Battery low")
    left = box._also_for
    waiting._on_dual_pass_held("B")
    assert _low(waiting, qtbot).kind == "held" and box._also_for == left


def test_every_form_of_the_box_says_it(waiting, qtbot):
    box = waiting._reading_box
    box.set_large(True)
    waiting._on_dual_pass_held("B")
    assert _low(waiting, qtbot).kind == "held" and box.card.large
    box.set_large(False)
    box.open_settings(True)
    qtbot.wait(30)
    assert box.card.line and box.card.last.short == SHORT
    with_it = box.card.grab().toImage()
    box._held_over()
    qtbot.wait(30)
    assert box.card.grab().toImage() != with_it


def test_the_status_line_only_where_there_is_no_box(tab, qtbot):  # noqa: F811
    tab._dual_reset()
    tab._dual_live = True
    tab._on_dual_pass({"strip": "B", "pass": "uv", "of": 2, "lamp_ok": True})
    tab._on_dual_pass_held("B")
    assert not tab._reading_box.shown and tab._status_bar_lbl.text() == "Change strip? Read pass 2 first"


@pytest.mark.parametrize("lang", LANGS)
def test_it_fits_in_every_language_and_form(qapp, lang, monkeypatch):
    from ui import reading_card as C
    cut, real = [], C.shown

    def looked_at(text, font, room):
        got = real(text, font, room)
        if "\u2026" in got[1]:
            cut.append((text, got[1]))
        return got
    monkeypatch.setattr(C, "shown", looked_at)
    set_language(lang)
    card = C.ReadingCard()
    try:
        for press in (True, False):
            last = R.held_back("AB", press)
            for low, large, line in ((False, False, False), (True, False, False), (False, True, False), (False, False, True)):
                card.fit(low, large, line)
                card.resize(541, 400 if large else card.height())
                card.say(R.say_want(R.pass_one_doubt("AB", "other", "BD")), last)
                card.grab()
                if not line:
                    s = card.sizes()
                    room = 541 - C.LEFT - C.RIGHT - s.head - 13
                    small, rows = C.detail_rows(last.detail, s, room, 4 if large else 2)
                    fm, fh = QFontMetrics(C._f(small)), QFontMetrics(C._f(s.head, True))
                    high = fh.capHeight() + max(6, round(s.head * .56)) + len(rows) * (fm.height() + 1)
                    assert high <= s.low - 4, (lang, low, large, small, rows)
    finally:
        set_language("en")
        card.deleteLater()
    assert not cut, cut
