"""4.3.124: three small faults of the i1iO table's pages. After a lost connection the last page named
the diagnostics file twice; after "Discard" the log said "Readings taken in this measurement: 0"
while the progress bar kept its percentage; with nothing read, "Report a problem" still said "your
readings so far are kept"."""
from __future__ import annotations

import pytest

from tests.i1io_table.test_4423_lost_connection import _lost
from tests.i1io_table.test_job_reading import small_sheet
from tests.i1io_table.test_window import open_window, project, settings  # noqa: F401
from tests.i1io_table.test_window_in_the_measure_tab import (  # noqa: F401
    beta, start, tab, table_run)
from workflow import measurement_messages as M

NOTHING = "Nothing was measured yet, so there is nothing to save."
KEPT = "your readings so far are kept"


# ---- a) the diagnostics file, once ------------------------------------------------------------

@pytest.mark.parametrize("answer", ["Save and stop", "Discard and stop"])
def test_the_last_page_names_the_diagnostics_file_once(qtbot, monkeypatch, tmp_path,
                                                       settings, answer):  # noqa: F811
    win, p, _s, _n = _lost(qtbot, monkeypatch, tmp_path, settings, 2)
    win._end_btn.click()
    p.idle()
    p.press(answer)
    p.idle()
    text = win._text.text()
    assert p.page() == "done" and win._log_name
    assert text.count(win._log_name) == 1
    assert "send us the diagnostics file named above" in text      # it is still asked for


def test_after_a_clean_ending_the_page_is_as_before(qtbot, monkeypatch, tmp_path,
                                                    settings):  # noqa: F811
    win, _sim, _run, p, _s, _f = open_window(qtbot, monkeypatch, tmp_path, settings, asking=False)
    p.drive_until("end_of_session")
    p.press("Save and stop")
    p.drive_until("done")
    text = win._text.text()
    assert M.M_I1IO_DRIVE_DONE.render(what=win._ended_what(), log=win._log_name)[1] in text
    assert text.count(win._log_name) == 1


# ---- b) after Discard -------------------------------------------------------------------------

def test_after_discard_no_line_says_that_nothing_was_read(qtbot, monkeypatch, tmp_path,
                                                          settings):  # noqa: F811
    win, _sim, _run, p, _s, _f = open_window(qtbot, monkeypatch, tmp_path, settings, asking=False)
    said = []
    win.log_line.connect(said.append)
    events = []
    win.progress.connect(events.append)
    p.drive_until("end_of_session")
    assert not [e for e in events if e.get("event") == "discarded"]
    assert "Readings taken in this measurement: " in win.state_text()
    said.clear()                     # (before the first row "0 readings" is true, and said)
    p.press("Discard and stop")
    p.idle()
    assert win.job.ended == "discarded"
    assert "Readings taken in this measurement" not in win.state_text()
    assert "were discarded" in win.state_text()
    assert not any("Readings taken in this measurement: 0" in s for s in said)
    assert len([e for e in events if e.get("event") == "discarded"]) == 1


def test_after_discard_the_progress_bar_goes_back(tab, beta, tmp_path, monkeypatch,
                                                  qtbot):  # noqa: F811
    run, sheet = table_run(tmp_path)
    start(tab, run, monkeypatch)
    win, seen = tab._table_window, []
    monkeypatch.setattr(tab._preview, "set_measurement_progress",
                        lambda pct, tracking=True: seen.append(pct))
    for q in sheet["pages"][0]["strips"][0]["patches"]:
        win.progress.emit({"event": "patch_read", "loc": q["loc"], "xyz": [], "page": 1, "row": 1})
    qtbot.waitUntil(lambda: bool(seen) and bool(seen[-1]), timeout=5000)
    win.progress.emit({"event": "discarded"})
    qtbot.waitUntil(lambda: not seen[-1], timeout=5000)


# ---- c) Report a problem with nothing read ----------------------------------------------------

def _problem(win, p):
    win._on_problem()
    p.idle()
    assert p.page() == "problem"
    return win._text.text()


def test_the_problem_page_promises_nothing_when_nothing_was_read(qtbot, monkeypatch, tmp_path,
                                                                 settings):  # noqa: F811
    win, _sim, _run, p, _s, _f = open_window(qtbot, monkeypatch, tmp_path, settings, asking=False)
    p.drive_until("aimed")
    text = _problem(win, p)
    assert KEPT not in text and NOTHING in text
    assert "tell us in your own words" in text and "at its power switch" in text


def test_with_readings_it_says_what_it_said(qtbot, monkeypatch, tmp_path, settings):  # noqa: F811
    sheet = small_sheet([4, 4, 4, 4])
    _proj, run = project(tmp_path, sheet)
    win, _sim, _run, p, _s, _f = open_window(qtbot, monkeypatch, tmp_path, settings, asking=False,
                                             sheet=sheet, run=run)
    p.drive_until("end_of_session")
    assert win.job.readings_to_save()
    win._dismiss_end()
    p.idle()
    assert _problem(win, p) == M.M_I1IO_DRIVE_PROBLEM.render()[1]


def test_after_discard_the_problem_page_promises_nothing(qtbot, monkeypatch, tmp_path,
                                                         settings):  # noqa: F811
    win, _sim, _run, p, _s, _f = open_window(qtbot, monkeypatch, tmp_path, settings, asking=False)
    p.drive_until("end_of_session")
    p.press("Discard and stop")
    p.idle()
    text = _problem(win, p)
    assert KEPT not in text and NOTHING not in text
