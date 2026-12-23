"""4.3.122, the walkthrough of the first owner of an old i1Pro: four sentences that were not true
where they stood. The calibration ended at "Seated" blamed the number of instruments; "Switch the
table off now" said "could not do this step", and that readings "are kept" also where there were
none, and after they had been discarded; a duplicated chart spoke of "the copied measurement"."""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from PyQt6.QtWidgets import QDialog, QLabel

from core.file_manager import Project
from core.i18n import tr
from tests.i1io_table.test_4422_first_i1pro_window import _rows_window
from tests.i1io_table.test_4422_minus_n_instrument_out import _open
from tests.i1io_table.test_window import open_window, settings  # noqa: F401
from ui import i1io_table_window as W
from workflow import measurement_messages as M
from workflow.i1io.table import measurement as ms

LAMP = {"lamp_starts_nothing": True}
SAFE = M.M_I1IO_DRIVE_READINGS_SAFE.body
NOTHING = "Nothing was measured yet, so there is nothing to save."
EXACTLY_ONE = "exactly one i1Pro"


# ---- 1. the calibration ended by the person ----------------------------------------------------

def test_a_calibration_ended_at_seated_says_so(qtbot, monkeypatch, tmp_path, settings):  # noqa: F811
    win, sim, p = _open(qtbot, monkeypatch, tmp_path, settings, "own tile")
    p.drive_until("calibration_reseated")
    p.press("End this step")
    p.idle()
    assert p.page() == "refused" and "Next step" in p.labels()
    text = win._text.text()
    assert EXACTLY_ONE not in text
    assert "You ended this step" in text and "still needed" in text and "“Next step”" in text
    p.press("Next step")
    p.idle()
    assert p.page() == "calibration_own_tile"         # what the page promises
    win._popup.hide()


@pytest.mark.parametrize("state", ["no_instrument", "several_instruments", "other_instrument",
                                   "cannot_tell"])
def test_what_is_connected_still_asks_for_exactly_one(state):
    assert EXACTLY_ONE in W.reason_text(f"instrument_{state}")


@pytest.mark.parametrize("rid", ["instrument_not_in_the_arm", "instrument_changed",
                                 "instrument_not_reported", "instrument_asks_for_calibration",
                                 "instrument_not_seated_again"])
def test_the_other_reasons_say_their_own_sentence(rid):
    text = W.reason_text(rid)
    assert EXACTLY_ONE not in text and text != W.no_sentence_of_its_own()


# ---- 3 and 4. "Switch the table off now" ---------------------------------------------------------

def _at_the_switch(qtbot, monkeypatch, tmp_path, settings):  # noqa: F811
    win, sim, run, p, saved, _f = _rows_window(qtbot, monkeypatch, tmp_path, settings, scan=LAMP)
    assert p.drive_until("stopped") == "stopped"
    assert win.job.way_back() in ("switch_off_pending", "switch_off_unfinished")
    return SimpleNamespace(win=win, sim=sim, run=run, p=p, saved=saved)


@pytest.mark.parametrize("answer", ["Save and stop", "Discard and stop"])
def test_the_page_is_true_before_and_after_the_ending(qtbot, monkeypatch, tmp_path, settings,  # noqa: F811
                                                      answer):
    s = _at_the_switch(qtbot, monkeypatch, tmp_path, settings)
    text = s.win._text.text()
    assert text.startswith("Switch the table off now with its power switch.")
    assert W.no_sentence_of_its_own() not in text and "it did not start the arm" in text
    assert SAFE in text and "are kept" not in text
    s.p.press("End measurement")
    s.p.idle()
    assert s.p.page() == "end_of_session"              # it does ask
    assert "They are not in your measurement file yet" in s.win._text.text()
    s.p.press(answer)
    s.p.idle()
    assert s.p.page() == "done"
    text = s.win._text.text()
    assert text.startswith("Switch the table off now with its power switch.")
    assert SAFE not in text and "are kept" not in text and NOTHING not in text
    assert ("was saved into the run" if s.saved else "were discarded") in text
    assert bool(s.saved) is (answer == "Save and stop")


def test_quitting_on_this_page_asks_first(qtbot, monkeypatch, tmp_path, settings):  # noqa: F811
    s = _at_the_switch(qtbot, monkeypatch, tmp_path, settings)
    assert s.win.request_quit() is False
    s.p.idle()
    assert s.p.page() == "end_of_session"
    s.p.press("Save and stop")
    s.p.idle()
    assert s.saved


def test_after_chromiq_was_ended_by_force_the_readings_are_offered(qtbot, monkeypatch, tmp_path,
                                                                   settings):  # noqa: F811
    s = _at_the_switch(qtbot, monkeypatch, tmp_path, settings)
    n = s.win.job.readings_to_save()
    assert n > 0
    sheet, run = s.win._sheet, s.run
    s.win._finished = True                                      # nothing was asked, nothing saved
    s.win.close()
    assert not run.measurement_ti3.is_file()
    win, _sim, _run, p, *_rest = open_window(qtbot, monkeypatch, tmp_path, settings, asking=False,
                                             sheet=sheet, run=run, stamp="20261223-180000")
    p.drive_until("earlier")
    assert p.page() == "earlier" and f"Its {n} readings are still kept" in win._text.text()
    win._finished = True
    win.close()


def test_a_reported_problem_says_the_same(qtbot, monkeypatch, tmp_path, settings):  # noqa: F811
    s = _at_the_switch(qtbot, monkeypatch, tmp_path, settings)
    s.win._on_problem()
    s.p.press("Something looks or sounds wrong")
    s.p.idle()
    assert s.p.page() == "after_problem"
    assert SAFE in s.win._text.text() and "are kept" not in s.win._text.text()


def test_readings_the_reader_never_saved_are_not_promised(qtbot, monkeypatch, tmp_path, settings):  # noqa: F811
    s = _at_the_switch(qtbot, monkeypatch, tmp_path, settings)
    for f, rec in ms.row_records([s.run.i1io_table_session_dir(s.win.job.stamp)]):
        rec.pop("_session")
        f.write_text(json.dumps(dict(rec, reader_ti3=None)), encoding="utf-8")
    assert s.win.job.accepted_in_this_session() and not s.win.job.readings_to_save()
    assert s.win._readings_now() == ""


@pytest.mark.parametrize("ended,phase,saves,want", [
    (None, "open", 5, SAFE), (None, "open", 0, NOTHING), ("saved", "open", 5, ""),
    ("discarded", "open", 5, ""), ("nothing_read", "open", 0, ""), (None, "closed", 5, "")])
def test_what_is_said_of_the_readings(ended, phase, saves, want):
    job = SimpleNamespace(ended=ended, phase=phase, readings_to_save=lambda: saves,
                          accepted_in_this_session=lambda: saves)
    said = W.TableMeasureWindow._readings_now(SimpleNamespace(job=job))
    assert said.strip() == want


def test_the_page_itself_says_nothing_about_readings():
    assert "readings" not in M.M_I1IO_DRIVE_SWITCH_OFF.body
    for twin in (M.M_I1IO_DRIVE_SWITCH_OFF_UNSURE, M.M_I1IO_DRIVE_SWITCH_OFF_NONE_KEPT):
        for body in (twin.body, twin.body_one):
            assert body.count("readings") == 1 and body.count("{rows}") == 1
            assert body.endswith("The diagnostics file of this measurement is {log}.")


# ---- 2. a duplicated run without a measurement ---------------------------------------------------

@pytest.mark.parametrize("measured", [False, True])
def test_a_duplicated_chart_does_not_speak_of_a_copied_measurement(qtbot, monkeypatch, tmp_path,
                                                                   measured):
    from PyQt6.QtWidgets import QWidget

    from ui.tabs.tab_chart import TabChart

    class Tab(QWidget):
        _settings = SimpleNamespace(get=lambda k, d=None: d, set=lambda k, v: None)

    proj = Project.create(tmp_path / "Demo-Dup", target_name="Demo-Dup")
    run = proj.run("run1") if proj.has_run("run1") else proj.new_run()
    run.chart_ti2.parent.mkdir(parents=True, exist_ok=True)
    run.chart_ti2.write_text("CTI2\n", encoding="utf-8")
    if measured:
        run.measurement_ti3.write_text("CTI3\n", encoding="utf-8")
    shown = []
    monkeypatch.setattr(QDialog, "exec", lambda self: shown.append(
        "\n".join(x.text() for x in self.findChildren(QLabel))) or 0)
    tab = Tab()
    qtbot.addWidget(tab)
    TabChart.announce_duplicated_run(tab, run.chart_ti2, "run 2", "run 1")
    assert ("the copied measurement" in shown[0]) is measured
    assert ("There was no measurement to copy" in shown[0]) is not measured
    assert "Nothing has changed in run 1" in shown[0] or measured
    assert run.chart_ti2.name in shown[0] and tr("Your duplicated run is ready")
