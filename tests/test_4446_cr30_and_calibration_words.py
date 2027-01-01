"""4.3.146: what the Measure box and the status line say, and a CR30 that gave up on a patch."""
from __future__ import annotations

import pytest

from tests.test_cr30_measure_bridge import Harness
from tests.test_every_instrument_says_what_is_wanted_now import LANGS, tab  # noqa: F401 - the fixture
from workflow import reading_now as R
from workflow.cr30.measure_bridge import Cr30MeasureBridge


# ---- CR30: everything has been read ------------------------------------------------------------
@pytest.fixture
def cr30(tab, monkeypatch):  # noqa: F811
    """The tab with the real bridge; the reader waits for a press that never comes."""
    h = Harness()
    h.gate.clear()
    monkeypatch.setattr(type(tab), "_reader_reports_readings", lambda _self: True)
    monkeypatch.setattr(tab._manager, "_engine_active", True)
    tab.measurement_active.emit(True)
    tab._cr30_bridge = h.bridge
    yield tab, h
    tab._cr30_bridge = None
    h.raise_with = RuntimeError("over")
    h.bridge.stop()
    h.gate.set()
    h.settle()


def _title(tab, qtbot):  # noqa: F811
    qtbot.wait(20)
    return tab._reading_box.card.now.title


@pytest.mark.parametrize("continued", [False, True])
def test_a_finished_cr30_chart_says_so(cr30, qtbot, continued):
    tab, h = cr30  # noqa: F811
    if not continued:
        tab._on_patch_ready({"loc": "A7"})
        assert h.bridge.armed_for("A7") and _title(tab, qtbot) != "Everything has been read"
        h.bridge._reading_loc = None                # (the reading came)
    tab._on_patch_ready({"loc": "A7", "read": True, "all_done": True})
    assert not h.bridge.armed_for("A7")
    assert _title(tab, qtbot) == "Everything has been read"
    assert tab._reading_box.card.now.lines == [
        "To read a patch again, click it in the chart.", "To finish, press “Stop”."]


def test_a_patch_passed_over_or_left_is_not_the_end(cr30, qtbot):
    tab, h = cr30  # noqa: F811
    tab._on_patch_ready({"loc": "A7", "read": True})            # others are still unread: the reader moves on
    assert _title(tab, qtbot) == "Getting ready"
    h.bridge.note_goto("B2")                                    # a click: this prompt is the patch being left
    tab._on_patch_ready({"loc": "A7", "read": True, "all_done": True})
    assert _title(tab, qtbot) == "Getting ready"
    tab._on_patch_ready({"loc": "B2", "read": True, "all_done": True})
    assert h.bridge.armed_for("B2") and _title(tab, qtbot) != "Everything has been read"
    assert "B2" in tab._reading_box.card.now.in_one_line()


# ---- CR30: a click after giving up -------------------------------------------------------------
def test_a_click_after_giving_up_has_every_attempt_again():
    h = Harness()
    h.raise_with = RuntimeError("cap on")
    h.ready("A1")
    full = Cr30MeasureBridge.MAX_READ_RETRIES + 1
    assert (len(h.read_calls), len(h.gave_up)) == (full, 1)
    for n in (2, 3):
        h.bridge.note_goto("A1")
        h.ready("A1")
        assert (len(h.read_calls), len(h.gave_up)) == (n * full, n)


# ---- K and Calibrate ---------------------------------------------------------------------------
@pytest.mark.parametrize("there", [False, True])
def test_only_a_button_that_is_there_is_named(tab, there):  # noqa: F811
    tab._calibrate_btn.setVisible(there)
    assert tab._calibrate_btn.isHidden() is not there
    words = tab._not_calibrated_words()
    assert ("Press K or Calibrate to try again" in words) is there and "Press K" in words
    import inspect
    assert inspect.getsource(type(tab)).count("Press K or Calibrate") == 1      # the one place that has the words


@pytest.fixture
def waiting(tab, qtbot, monkeypatch):  # noqa: F811
    monkeypatch.setattr(type(tab), "_reader_reports_readings", lambda _self: True)
    monkeypatch.setattr(type(tab._manager), "can_calibrate_on_request", lambda _self: True)
    monkeypatch.setattr(tab._manager, "_an_ending_is_under_way", lambda: False)
    tab.measurement_active.emit(True)
    tab._session_live = True
    tab._dual_reset()
    tab._dual_live = True
    tab._say_last(R.strip_read("A", "ok"))
    tab._manager._dual_pass_due = "B"
    yield tab
    tab._manager._dual_pass_due = ""
    tab._manager._cal_request_held = False
    tab._session_live = False


@pytest.mark.parametrize("press", [False, True])
def test_a_calibration_kept_by_a_dual_strip_is_answered_in_the_box(waiting, qtbot, press):
    ev = {"strip": "B", "pass": "uv", "of": 2, "lamp_ok": not press}
    waiting._on_dual_pass(ev)
    box, before = waiting._reading_box, waiting._status_bar_lbl.text()
    title, how = (("Calibration: press the button first",
                   "Press the button on the instrument once, without sliding. The calibration starts after that.")
                  if press else
                  ("Calibration: read pass 2 first",
                   "Read pass 2 of strip B. The calibration starts after that."))
    for _ in range(2):                      # K again: the same answer, not "already under way"
        waiting._calibrate_requested_by_user()
        qtbot.wait(20)
        assert (box.card.last.kind, box.card.last.headline, box.card.last.detail) == ("held", title, how)
        assert waiting._status_bar_lbl.text() == before
        box._held_over()
    assert waiting._log.toPlainText().count("Calibration requested. It starts at the next") == 1


def test_every_other_wait_keeps_the_status_line(waiting, qtbot):
    waiting._manager._dual_pass_due = ""
    waiting._manager._scan_in_progress = True
    waiting._calibrate_requested_by_user()
    qtbot.wait(20)
    assert waiting._reading_box.card.last.kind != "held"
    assert waiting._status_bar_lbl.text().startswith("Calibration requested. It starts at the next")
    waiting._manager._scan_in_progress = False


@pytest.mark.parametrize("lang", LANGS)
def test_the_answer_fits_in_every_language_and_form(qapp, lang, monkeypatch):
    from PyQt6.QtGui import QFontMetrics
    from core.i18n import set_language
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
            last = R.calibration_waits("AB", press)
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
