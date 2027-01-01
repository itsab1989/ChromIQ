"""What the box of the Measure tab says fits what ChromIQ knows (review of 30 Dec 2026, S1 to S3 and L1 to L5; the
texts shown while measuring, 4, 5 and 12)."""
from __future__ import annotations

import os
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QDialog  # noqa: E402

from core.measure_pace import PaceConfig, failed_strip_case, failure_advice  # noqa: E402
from tests.test_every_instrument_says_what_is_wanted_now import _card, tab  # noqa: E402,F401
from workflow import measurement_messages as M  # noqa: E402
from workflow import reading_now as R  # noqa: E402

CFG = PaceConfig(min_samples=20, sample_hz=200.0)      # 100 ms on each patch
UNEVEN = "Strip reading is inconsistent"
SPEED = ("fast", "slowly", "speed")


@pytest.mark.parametrize("why, mean, case", [
    ("Not enough patches", 0.05, "too_fast"), ("Not enough patches", 0.30, "other"),
    ("Too many patches", 0.30, "too_slow"), (UNEVEN, 0.30, "other"), (UNEVEN, 0.05, "unclear"), (UNEVEN, None, "unclear"),
    ("Swipe didn't start and end on the media", None, "other")])
def test_the_speed_is_ruled_out_only_when_it_is(why, mean, case):
    assert failed_strip_case(why, CFG, mean) == case
    said = R.strip_read("F", {"too_fast": "failed_fast", "too_slow": "failed_slow", "other": "failed",
                              "unclear": "failed_unclear"}[case]).detail
    advice = failure_advice(why, CFG, mean)
    if case == "unclear":
        assert not any(w in said + advice for w in SPEED), "neither blamed nor ruled out"
    if case == "other":
        assert "probably not the problem" in said and "probably not the problem" in advice


def test_a_strip_under_the_minimum_with_another_reason_blames_nothing(tab, monkeypatch):    # noqa: F811
    clock = [100.0]
    monkeypatch.setattr("time.monotonic", lambda: clock[0])
    tab._last_strip_patches, tab._current_strip_letter = 15, "F"
    monkeypatch.setattr(type(tab), "_reader_reports_readings", lambda _s: True)
    said = []
    monkeypatch.setattr(type(tab), "_say_last", lambda _s, last: said.append(last))
    tab._on_scan_started()
    clock[0] += 0.3
    tab._report_failed_strip_pace(UNEVEN)
    assert said[-1].detail.startswith("Please read the strip again.")
    assert "speed" not in tab._pace_verdict and "Too fast" not in tab._pace_verdict


def test_a_skipped_strip_is_not_asked_for_again(tab, qtbot):                               # noqa: F811
    tab.measurement_active.emit(True)
    tab._say_now(R.Want("strip", "C", again=True))
    tab._say_last(R.strip_read("C", "failed"))
    assert "again" in _card(tab, qtbot).last.detail
    tab._say_now(R.Want("strip", "D"))                      # Skip Strip
    assert _card(tab, qtbot).last.headline == "Strip C was not read" and _card(tab, qtbot).last.detail == ""


def test_the_press_waits_for_the_two_red_flashes():
    assert "two red flashes" in R.pass_one_refused("F", red=True).how
    assert "red" not in R.pass_one_refused("F").how


def test_the_fd9_measures_only_while_a_sheet_is_in_it(tab, qtbot):                          # noqa: F811
    tab.measurement_active.emit(True)
    tab._fd9_insert_box = None                                   # (as its start sets it)
    tab._fd9_progress("FD9 insertion screen ready")
    now = _card(tab, qtbot).now
    assert now.actor == R.PERSON and now.title == M.M_FD9_INSERT_SHEET.render()[0]
    tab._fd9_progress("Sheet detected")
    assert _card(tab, qtbot).now.title == "Measuring"
    tab._fd9_page_requested(2, 3)
    now = _card(tab, qtbot).now
    assert now.actor == R.PERSON and "2" in now.title
    tab._fd9_progress("FD9 insertion screen ready")
    tab._fd9_progress("Sheet detected")
    assert _card(tab, qtbot).now.title == "Measuring"
    tab._fd9_say_it_waits_to_be_saved()                     # (after a lost connection)
    now = _card(tab, qtbot).now
    assert now.title == "Paused" and tab._stop_btn.text() in now.lines[0] and tab._start_button_name() in now.lines[0]


@pytest.mark.parametrize("own_reader", [True, False])
def test_the_log_stays_beside_the_large_box_where_only_it_tells(tab, qtbot, monkeypatch, own_reader):   # noqa: F811
    monkeypatch.setattr(type(tab), "_reader_reports_readings", lambda _self: own_reader)
    tab.measurement_active.emit(True)
    tab._say_now(R.Want("strip", "F"))
    tab._reading_box.card.icon.click()
    card = _card(tab, qtbot)
    assert card.large and tab._log.isVisible() == (not own_reader)
    assert ("The log below" in card.last.headline) == (not own_reader)


def test_the_name_stands_after_the_request_in_one_line():
    assert R.say_want(R.Want("strip", "F")).in_one_line() == "Read strip: F"
    assert R.say_want(R.Want("strip", "F", again=True)).in_one_line() == "Read again: strip F"


def test_everything_read_says_how_to_finish(tab):                                           # noqa: F811
    assert f"“{tab._stop_btn.text()}”" in R.say_want(R.Want("all_read", how="strips")).lines[-1]


def test_a_window_that_only_explains_is_no_pause(tab, qtbot):                               # noqa: F811
    tab.measurement_active.emit(True)
    tab._say_now(R.Want("patch", "A5"))
    dlg = QDialog(tab)
    dlg.setWindowTitle("How to measure")
    tab._live_measure_windows.append(dlg)
    dlg.show()
    qtbot.wait(30)
    assert _card(tab, qtbot).now.label == "A5"
    tab._live_measure_windows.remove(dlg)


def test_a_patch_of_the_continued_file_is_read_again(tab, qtbot):                           # noqa: F811
    tab.measurement_active.emit(True)
    tab._progress_file_locs = {"A5"}
    for loc, again in (("A5", True), ("A6", False)):
        tab._say_patch_wanted(loc, 0)
        assert tab._reading_box.want.again is again


@pytest.mark.parametrize("complete_before", [True, False])
def test_reading_patches_again_is_not_ended_early(tab, qtbot, complete_before):             # noqa: F811
    """A complete measurement continued patch by patch (M1 and M2 of one strip): the box names the patch, not Stop."""
    tab.measurement_active.emit(True)
    tab._began_all_read = None
    tab._on_patch_ready({"loc": "C5", "all_done": complete_before})
    tab._on_patch_ready({"loc": "C6", "all_done": True})
    want = tab._reading_box.want
    assert (want.kind, want.again) == (("patch", True) if complete_before else ("all_read", False))


@pytest.mark.parametrize("family, patch, keys", [
    ("i1pro", True, "the space bar or Return"), ("cr30", True, "the space bar or Return"), ("spectroscan", True, "the space bar or Return")])
def test_the_status_line_names_the_keys_that_work(family, patch, keys):
    assert keys in R.ready_for_patch("A5", R.starts_it(family, patch))
    assert "bar" not in R.ready_for_patch("A5", R.starts_it("cr30", True, space=False))
    assert R.ready_for_patch("A5", "") == "Ready to read patch A5."


def test_auto_save_speaks_of_readings_in_both_modes(tab, monkeypatch):                      # noqa: F811
    monkeypatch.setattr(type(tab._manager), "engine_active", property(lambda _s: True))
    monkeypatch.setattr(tab, "_dual_notice_shown", lambda: False)
    said = []
    monkeypatch.setattr(tab._preview, "set_notice", lambda text, **k: said.append(text + k.get("short", "")))
    tab._set_autosave_banner()
    tab._set_autosave_banner(7)
    assert len(said) == 2 and all("strip" not in x and "reading is" in x for x in said)


@pytest.mark.parametrize("resumes, held, says", [
    (True, 110, "Auto-save on: 110 patches saved"), (True, 1, "Auto-save on: 1 patch saved"),
    (True, 0, "Auto-save on: every reading is saved at once"),
    (False, 110, "Auto-save on: every reading is saved at once")])      # (a new one: the old file is being replaced)
def test_a_continued_measurement_says_at_once_what_is_saved(tab, monkeypatch, resumes, held, says):  # noqa: F811
    monkeypatch.setattr(type(tab._manager), "engine_active", property(lambda _s: True))
    monkeypatch.setattr(tab, "_dual_notice_shown", lambda: False)
    monkeypatch.setattr(tab, "_patches_read_now", lambda: (held, 484))
    monkeypatch.setattr(type(tab), "_patches_read_now", lambda _s: (held, 484))
    tab._session_resumes = resumes
    said = []
    monkeypatch.setattr(tab._preview, "set_notice", lambda text, **k: said.append(k.get("short", "")))
    tab._set_autosave_banner()
    assert said == [says]


@pytest.mark.parametrize("saved, done, says", [
    (False, False, "start the measurement again"), (True, False, "readings so far are saved"), (True, True, "measurement is saved")])
def test_a_lost_instrument_names_what_is_kept(tab, monkeypatch, saved, done, says):         # noqa: F811
    from PyQt6.QtWidgets import QLabel
    seen = []
    monkeypatch.setattr(tab, "_exec_measurement_window", lambda d: seen.append(d.findChild(QLabel).text()))
    tab._all_done_shown = done
    tab._show_instrument_disconnected_window(saved)
    assert says in seen[0] and "new measurement" not in seen[0]
    assert ("Continue Measurement" in seen[0]) == (saved and not done)


def test_a_log_switched_off_in_preferences_stays_away(tab, qtbot, monkeypatch):             # noqa: F811
    """The box makes room for the log, but never brings back the frame of one the person has hidden."""
    monkeypatch.setattr(tab, "_reader_reports_readings", lambda: False)
    tab._log.hide()
    tab._log.parentWidget().hide()
    tab.measurement_active.emit(True)
    box = tab._reading_box
    tab._say_strip_wanted("C")
    assert box.shown and tab._log.parentWidget().isHidden()
    assert "show the log again in Preferences" in box.last_reading().headline
    tab.measurement_active.emit(False)
    assert tab._log.parentWidget().isHidden()


# ---- what has to be done now stands in the box, not under the chart (the owner, 2026-12-31) ----
@pytest.mark.parametrize("instrument, title", [
    ("X-Rite i1 Pro 2", "Keep the instrument on its white tile"),
    ("X-Rite ColorMunki", "Leave the dial in the calibration position"),
    ("X-Rite i1Studio", "Leave the dial in the calibration position"),
    ("ColorChecker Studio", "Leave the dial in the calibration position"),
    ("Something else", "Leave the instrument where it is"), (None, "Leave the instrument where it is")])
def test_while_it_calibrates_the_box_says_what_to_leave_alone(tab, qtbot, instrument, title):       # noqa: F811
    tab.measurement_active.emit(True)
    tab._detected_instrument = instrument
    notice = tab._preview._notice_lbl.text()
    tab._dual_calibrating()
    now = _card(tab, qtbot).now
    assert (now.title, now.actor) == (title, R.PERSON)
    assert now.lines == ["ChromIQ tells you when the calibration is done."]
    assert tab._preview._notice_lbl.text() == notice and not tab._preview.notice_is_warning()


def test_a_calibration_in_between_gives_the_strip_back(tab, qtbot):                                 # noqa: F811
    tab.measurement_active.emit(True)
    tab._detected_instrument = "X-Rite i1 Pro 2"
    tab._say_now(R.Want("strip", "F"))
    tab._dual_calibrating()
    tab._box_calibrated()
    assert _card(tab, qtbot).now.label == "F"
    # it fails: nothing is read, and the box does not ask for strip F
    tab._dual_calibrating()
    tab._box_calibrated(failed=True)
    now = _card(tab, qtbot).now
    assert now.title == "The instrument is not calibrated" and now.lines[0].startswith("Press K to try again")
    # once more, and it works
    tab._dual_calibrating()
    tab._box_calibrated()
    assert _card(tab, qtbot).now.label == "F"
    # the reader asked for the next strip itself: that stays
    tab._dual_calibrating()
    tab._say_now(R.Want("strip", "G"))
    tab._box_calibrated()
    assert _card(tab, qtbot).now.label == "G"


def test_the_ends_of_a_calibration_reach_the_box():
    import inspect

    from ui.tabs.tab_measure import TabMeasure
    assert "_box_calibrated(self)" in inspect.getsource(TabMeasure._on_calibration_done)
    assert "_box_calibrated(self, failed=" in inspect.getsource(TabMeasure._on_calibration_request_result)


def test_a_warning_that_stays_under_the_chart_is_in_the_box_when_it_comes(tab, qtbot):              # noqa: F811
    tab.measurement_active.emit(True)
    tab._say_now(R.Want("strip", "C"))
    tab._say_last(R.strip_read("B", "ok"))
    plain = _card(tab, qtbot).last.detail
    tab._say_also("Dual scan: M1 and M2 stop, M0 goes on")
    last = _card(tab, qtbot).last
    assert last.headline and last.detail.startswith("Dual scan: M1 and M2 stop, M0 goes on") and plain in last.detail
    tab._say_last(R.strip_read("C", "ok"))
    assert "M0 goes on" in _card(tab, qtbot).last.detail, "and with the strip it happened on"
    tab._say_last(R.strip_read("D", "ok"))
    assert "M0 goes on" not in _card(tab, qtbot).last.detail
    tab._say_also("Auto-save failed, ChromIQ tries again")
    tab._say_also("")
    assert "Auto-save" not in _card(tab, qtbot).last.detail


def test_a_warning_before_the_first_reading_has_the_lower_part(tab, qtbot):                         # noqa: F811
    tab.measurement_active.emit(True)
    tab._say_now(R.Want("strip", "A"))
    before = _card(tab, qtbot).last
    tab._say_also("Dual scan: M1 and M2 stop, M0 goes on")
    last = _card(tab, qtbot).last
    assert not before.kind and before.headline
    assert (last.kind, last.headline, last.detail) == ("close", "Dual scan: M1 and M2 stop, M0 goes on", before.headline)


def test_every_instrument_with_the_dial_has_one_name_in_argyllcms():
    """765:2007 (ColorMunki) and 765:6008 (i1Studio, ColorChecker Studio) are both "X-Rite ColorMunki"."""
    import re
    from pathlib import Path

    from ui.ti2_loader import instrument_family
    src = (Path(__file__).resolve().parents[1] / "native/instlib/insttypes.c").read_text(encoding="latin-1")
    for number in ("0x2007", "0x6008"):
        assert re.search(rf"idProduct == {number}\)[^\n]*\n\s*return instColorMunki;", src), number
    said = re.findall(r'case instColorMunki:\s*return "([^"]+)"', src)
    assert said and {instrument_family(x) for x in said} == {"colormunki"}


@pytest.mark.parametrize("a, b, out", [
    ("One", "Two.", "One. Two."), ("One.", "Two.", "One. Two."), ("", "Two.", "Two."), ("One", "", "One"),
    ("\u767d\u677f", "\u6821\u51c6\u3002", "\u767d\u677f\u3002\u6821\u51c6\u3002"),
    ("\u767d\u677f\u3002", "ChromIQ", "\u767d\u677f\u3002ChromIQ")])
def test_two_texts_are_joined_with_the_full_stop_of_their_script(a, b, out):
    assert R.sentences(a, b) == out
