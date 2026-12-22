"""4.3.120: rows read before a refused row that no check has confirmed never go without a word. The
page before they can be lost names them, the question at the ending names them, "Next step" and
"Keep measuring" still keep them, and the last page says what was not kept. The same after ChromIQ
was ended by force in between. (Every way a row can be refused: test_4420_every_way_a_row_is_
refused.py; here: what the person reads, on the simulated table.)"""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from tests.i1io_table.test_4420_every_way_a_row_is_refused import Fault
from tests.i1io_table.test_job_reading import small_sheet
from tests.i1io_table.test_window import open_window, project, settings  # noqa: F401
from ui import i1io_table_window as W
from ui.tabs.tab_measure import TabMeasure
from workflow.i1io.table import job as J
from workflow.measurement_state import Ti3State, classify

NOT_KEPT = "Some rows were read but not kept (rows: 1, 2)"
MAY_LOSE = "they are not saved"
MEASURED_NOTHING = "Nothing was measured"


@pytest.fixture
def at_the_failed_row(qtbot, monkeypatch, tmp_path, settings):  # noqa: F811
    """The third of four rows was refused for a reason that may say where the sheet lies."""
    sheet = small_sheet([4, 4, 4, 4])
    _proj, run = project(tmp_path, sheet)
    # (at its first patch, so nothing of it stays; it is read once more by itself first)
    Fault(monkeypatch, "patch:reading_implausible", 2, 2).at = 0
    win, sim, run, p, saved, finished = open_window(qtbot, monkeypatch, tmp_path, settings,
                                                    asking=False, sheet=sheet, run=run)
    assert p.drive_until("row_failed") == "row_failed"
    return SimpleNamespace(win=win, sim=sim, run=run, p=p, saved=saved, finished=finished,
                           sheet=sheet, job=sim.jobs[0])


def text(s):
    return s.win._text.text()


def stopped(s):
    s.win._stop_btn.click()
    s.p.press("Read it again")
    if s.p.page() == "go":
        s.p.press("Go")
    assert s.p.page() == "stopped_by_you"


def test_the_page_of_the_failed_row_says_what_end_this_step_costs(at_the_failed_row):
    s = at_the_failed_row
    assert "is not saved (rows: 1, 2)" in text(s)
    assert "the rows read before it are kept" not in text(s)
    s.p.press("End this step")
    assert NOT_KEPT in text(s)
    s.win._end_btn.click()
    s.p.idle()
    assert s.p.page() == "home_at_end"
    assert NOT_KEPT in text(s) and MEASURED_NOTHING not in text(s)
    s.p.leave_it_there()
    assert s.p.page() == "done" and NOT_KEPT in text(s) and MEASURED_NOTHING not in text(s)


def test_next_step_after_a_stop_keeps_the_rows(at_the_failed_row):
    s = at_the_failed_row
    stopped(s)
    assert "(rows: 1, 2)" in text(s) and "reads row 3 again" in text(s) and MAY_LOSE in text(s)
    s.p.press("Next step")
    assert s.p.drive_until("end_of_session") == "end_of_session"
    assert "rows: " not in text(s)
    s.p.press("Save and stop")
    assert "rows: " not in text(s)
    assert classify(s.run.measurement_ti3, s.run.chart_ti2).state is Ti3State.COMPLETE


@pytest.mark.parametrize("how", ["End measurement", "quitting ChromIQ"])
@pytest.mark.parametrize("answer", ["Save and stop", "Keep measuring", "Discard and stop"])
def test_the_ending_names_them_and_does_what_it_says(at_the_failed_row, how, answer):
    s = at_the_failed_row
    stopped(s)
    pages = len(s.win.pages_shown)
    if how == "End measurement":
        s.win._end_btn.click()
    else:
        assert s.win.request_quit() is False
    s.p.idle()
    # (no window of its own: the question that comes anyway)
    assert s.p.page() == "end_of_session"
    assert [x for x in s.win.pages_shown[pages:] if x != "working"] == ["end_of_session"]
    assert "leaves out what was read before it on this page (rows: 1, 2)" in text(s)
    s.p.press(answer)
    if answer == "Keep measuring":
        assert s.p.drive_until("end_of_session") == "end_of_session"
        assert "rows: " not in text(s)
        s.p.press("Save and stop")
        assert classify(s.run.measurement_ti3, s.run.chart_ti2).state is Ti3State.COMPLETE
        return
    assert not s.run.measurement_ti3.exists() and s.saved == []
    assert (NOT_KEPT in text(s)) is (answer == "Save and stop")
    assert MEASURED_NOTHING not in text(s)


def test_bringing_the_arm_home_says_it_before_it_moves(at_the_failed_row):
    s = at_the_failed_row
    stopped(s)
    s.p.press("Bring the arm home")
    assert s.p.page() == "go" and "it is not saved" in text(s) and "(rows: 1, 2)" in text(s)
    assert s.job.rows_not_kept() == []              # nothing is lost before the answer
    s.p.answer_page("go")
    assert [r["row"] for r in s.job.rows_not_kept()] == [1, 2]


@pytest.mark.parametrize("confirmed", [False, True], ids=["nothing is left", "row 1 is left"])
@pytest.mark.parametrize("when", ["at the failed row", "at Stopped"])
def test_killed_at_such_a_page_the_next_start_does_not_offer_them(
        at_the_failed_row, qtbot, monkeypatch, tmp_path, settings, when, confirmed):  # noqa: F811
    s = at_the_failed_row
    if confirmed:
        s.job._aim_vouched.add((0, 0))
        s.job._note_unsure_rows()
    if when == "at Stopped":
        stopped(s)
    folder = s.job.diag.folder
    doc = json.loads((folder / J.UNSURE_ROWS).read_text(encoding="utf-8"))
    lost = [2] if confirmed else [1, 2]
    assert doc["rows"] == [[1, r] for r in lost] and doc["refused"] == [[1, 3]]
    s.win._finished = True                          # killed: no ending, no close()
    s.win.close()

    def start(stamp):
        return open_window(qtbot, monkeypatch, tmp_path, settings, asking=False, sheet=s.sheet,
                           run=s.run, stamp=stamp)
    win, sim, _run, p, _saved, _finished = start("20261222-160000")
    said = f"not kept (rows: {', '.join(map(str, lost))})"
    assert p.page() == ("earlier" if confirmed else "earlier_not_kept")
    assert said in win._text.text()
    if confirmed:
        p.press("Complete it")
        read_again = {loc.split("-")[0] for loc in sim.jobs[0].only_locs}
        assert {"1", "2", "3"} <= read_again and "0" not in read_again
        return
    p.press("Continue")
    assert p.page() == "prepare"
    win._finished = True
    sim.jobs[0].close()
    win.close()
    win, *_rest = start("20261222-170000")
    assert "earlier_not_kept" not in win.pages_shown          # said once


def test_the_preview_takes_the_mark_of_a_read_row_off():
    shown = []
    tab = SimpleNamespace(
        _table_row_cells=lambda page: [[1], [1], [1]],
        _preview=SimpleNamespace(current_page=lambda: 0,
                                 set_table_rows=lambda *a: shown.append(
                                     (set(a[2]), set(a[4])))))
    for row, status in ((0, "read"), (1, "read"), (2, "failed"), (0, "unread"), (1, "failed")):
        TabMeasure._table_highlight_row(tab, 0, row, [], status=status)
    assert shown[2] == ({0, 1}, {2}) and shown[-1] == (set(), {1, 2})


def test_rows_in_short():
    assert W.row_ranges([3, 1, 2, 5]) == "1\u20133, 5"
    assert W.row_ranges([2, 1]) == "1, 2" and W.row_ranges([4]) == "4"
    said = W.rows_not_kept_text([{"page": 1, "row": 1, "refused": 3},
                                 {"page": 2, "row": 4, "refused": 5}], pages=2)
    assert "(rows: page 1: 1; page 2: 4)" in said and "Row 3, 5 " in said
