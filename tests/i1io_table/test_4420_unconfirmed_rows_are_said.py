"""4.3.120: rows read before a refused row that no check has confirmed never go without a word. The
page before they can be lost names them, the question at the ending names them, "Next step" and
"Keep measuring" still keep them, and the last page says what was not kept. The same after ChromIQ
was ended by force in between. (Every way a row can be refused: test_4420_every_way_a_row_is_
refused.py; here: what the person reads, on the simulated table.)"""
from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from tests.i1io_table.test_4420_every_way_a_row_is_refused import Fault
from tests.i1io_table.test_job_reading import small_sheet
from tests.i1io_table.test_only_strips_job import _partial, _read_and_save, _session
from tests.i1io_table.test_window import open_window, project, settings  # noqa: F401
from ui import i1io_table_window as W
from ui.tabs.tab_measure import TabMeasure
from workflow.i1io.table import job as J
from workflow.measurement_state import Ti3State, classify

NOT_KEPT = "The readings of these rows were not kept: 1, 2."
MAY_LOSE = "they are not saved"
THESE = "these rows"
MEASURED_NOTHING = "Nothing was measured"
HAS_OLD = "already has readings of this row"
STILL_THERE = "already had of these rows are still there"


@pytest.fixture
def at_the_failed_row(request, qtbot, monkeypatch, tmp_path, settings):  # noqa: F811
    """The third of four rows was refused for a reason that may say where the sheet lies: at its
    first patch, or (indirectly) at the patch and the row the test names."""
    at, row = getattr(request, "param", (0, 2))
    sheet = small_sheet([4, 4, 4, 4])
    _proj, run = project(tmp_path, sheet)
    # (it is read once more by itself first)
    Fault(monkeypatch, "patch:reading_implausible", row, 2, at)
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
    assert "are not saved: 1, 2." in text(s)
    assert "rows read before it are kept" not in text(s) and HAS_OLD not in text(s)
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
    assert "not confirmed yet: 1, 2." in text(s) and "reads row 3 again" in text(s) and MAY_LOSE in text(s)
    s.p.press("Next step")
    assert s.p.drive_until("end_of_session") == "end_of_session"
    assert THESE not in text(s)
    s.p.press("Save and stop")
    assert THESE not in text(s)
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
    assert "leaves out the readings of these rows: 1, 2." in text(s)
    s.p.press(answer)
    if answer == "Keep measuring":
        assert s.p.drive_until("end_of_session") == "end_of_session"
        assert THESE not in text(s)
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
    assert s.p.page() == "go" and "no longer be confirmed: 1, 2." in text(s)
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
    said = f"not kept: {', '.join(map(str, lost))}."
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


@pytest.mark.parametrize("at_the_failed_row, rows", [((2, 2), "1\u20133"), ((1, 0), "1")],
                         indirect=["at_the_failed_row"], ids=["the third row", "the first row"])
def test_what_was_read_of_the_refused_row_itself(at_the_failed_row, rows, qtbot, monkeypatch,
                                                 tmp_path, settings):  # noqa: F811
    """Read patch by patch up to the refused patch: named, noted and dropped with the rows before."""
    s = at_the_failed_row
    refused = int(rows[-1])
    assert f"are not saved: {rows}." in text(s) and "rows read before it are kept" not in text(s)
    doc = json.loads((s.job.diag.folder / J.UNSURE_ROWS).read_text(encoding="utf-8"))
    assert [r for _p, r in doc["rows"]] == list(range(1, refused + 1))
    stopped(s)
    assert f"not confirmed yet: {rows}." in text(s) and f"reads row {refused} again" in text(s)
    s.win._end_btn.click()
    s.p.idle()
    assert f"leaves out the readings of these rows: {rows}." in text(s)
    assert "Nothing was measured" not in text(s)
    s.p.press("Save and stop")
    assert f"were not kept: {rows}." in text(s)
    assert s.saved == [] and not s.run.measurement_ti3.exists()
    left = [json.loads(f.read_text(encoding="utf-8")) for f in s.job.diag.folder.rglob("*.row.json")]
    assert left and not any(rec.get("accepted") for rec in left)


@pytest.mark.parametrize("at_the_failed_row", [(2, 0)], indirect=True)
def test_killed_with_only_part_of_the_first_row_read(at_the_failed_row, qtbot, monkeypatch,
                                                     tmp_path, settings):  # noqa: F811
    s = at_the_failed_row
    s.win._finished = True                          # killed: no ending, no close()
    s.win.close()
    win, *_rest = open_window(qtbot, monkeypatch, tmp_path, settings, asking=False, sheet=s.sheet,
                              run=s.run, stamp="20261222-160000")
    assert win.pages_shown[-1] == "earlier_not_kept"
    assert "were not kept: 1." in win._text.text() and "Row 1 could not be read" in win._text.text()


@pytest.mark.parametrize("at_the_failed_row", [(2, 2)], indirect=True)
def test_next_step_keeps_what_the_row_had_read(at_the_failed_row):
    s = at_the_failed_row
    stopped(s)
    s.p.press("Next step")
    assert s.p.drive_until("end_of_session") == "end_of_session" and THESE not in text(s)
    s.p.press("Save and stop")
    assert classify(s.run.measurement_ti3, s.run.chart_ti2).state is Ti3State.COMPLETE


def test_the_refused_row_keeps_its_cross():
    """Its measured colours go, its cross stays: it did fail; a read row that is dropped has none."""
    marks = []
    tab = MagicMock()
    tab._table_highlight_row = lambda page, row, locs, status=None: marks.append((row, status))
    for row, failed in ((1, False), (3, True)):
        TabMeasure._table_row_dropped(tab, {"page": 1, "row": row, "locs": [], "failed": failed,
                                            "why": "not_vouched_for_by_the_page_check"})
    assert marks == [(0, "unread"), (2, "failed")]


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
    assert "not kept: page 1: 1; page 2: 4." in said and "Row 3, 5 " in said


@pytest.mark.parametrize("before, row_1_confirmed, still_there", [
    ("partial", False, True), ("partial", True, False), ("complete", True, True)])
def test_a_list_to_refine_says_what_the_rows_keep(
        qtbot, monkeypatch, tmp_path, settings, before, row_1_confirmed,  # noqa: F811
        still_there):
    """Row 3 of the list is refused. The run's measurement has rows 1 and 3 ("partial": not 2):
    what the refused row, the question at the ending and the last page say of the old readings."""
    sheet = small_sheet([4, 4, 4])
    _proj, run = project(tmp_path, sheet)
    if before == "partial":
        _partial(run, tmp_path, sheet)
    else:
        job, _s, _h, p, r = _session(run, tmp_path / "all", sheet, ["-p"], "20261117-120000")
        assert r.ok and _read_and_save(job, p)[0].ok
        job.close()
    old = run.measurement_ti3.read_bytes()
    every = {q["loc"] for st in sheet["pages"][0]["strips"] for q in st["patches"]}
    Fault(monkeypatch, "patch:reading_implausible", 2, 2, 0)
    settings.set(W.STORED_WHITE_KEY, False)            # as those readings were made
    win, sim, run, p, saved, finished = open_window(
        qtbot, monkeypatch, tmp_path, settings, asking=False, sheet=sheet, run=run,
        args=["-p", "-r"], only_locs=every, stamp="20261222-160000")
    s = SimpleNamespace(win=win, p=p)
    assert p.drive_until("row_failed") == "row_failed"
    assert HAS_OLD in text(s) and "missing" not in text(s)
    if row_1_confirmed:
        sim.jobs[0]._aim_vouched.add((0, 0))
    p.press("End this step")
    # still in the sitting: these rows are read again here, nothing has to be started again
    assert "were not kept" in text(s) and STILL_THERE not in text(s)
    win._end_btn.click()
    p.idle()
    if row_1_confirmed:
        assert p.page() == "end_of_session"
        assert "then reads the whole list" in text(s) and "only the patches" not in text(s)
        p.press("Save and stop")
    else:
        assert run.measurement_ti3.read_bytes() == old
    p.leave_it_there()
    assert p.page() == "done" and "were not kept" in text(s)
    assert (STILL_THERE in text(s)) is still_there
    assert text(s).count("same list") == int(still_there)
