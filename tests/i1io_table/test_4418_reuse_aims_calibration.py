"""4.3.118 (issue 129): "The sheet was not moved" and its check row in a CALIBRATION run.

Basti, 2026-12-21: *"what about calibration runs? i feel those alway are missed"*. The reuse of
the aiming points was built and tested on profiling runs. A calibration chart (``<project>/cal/``)
is measured on the table as well (``ui/i1io_table_window.py::table_place`` gives the job the
project's ``Calibration`` as its place, round A), and a calibration can be continued or refined
on the table (the job's ``-r`` base is ``Calibration.measurement_ti3``). So here, on the
simulated table, with the calibration as the place:

* the offer appears in a calibration START after a clean calibration sitting, and the check row
  is compared with the CALIBRATION's own earlier readings (``cal/<project>-cal.ti3``);
* nothing of the check row reaches the calibration's files: what a Refine on the reused aims
  saves in ``cal/`` is byte for byte what the same Refine aimed by hand saves;
* a profiling run's aims are never offered for the calibration chart, nor the calibration's for
  a profiling run, even when the two charts are the same bytes (the place differs); a
  calibration START in between takes a profiling run's record (no other sheet in between);
* a replaced calibration chart (``Calibration.reset`` and a new chart) is not offered the old
  chart's aims; after a restart nothing is offered;
* a moved calibration sheet fails the check row and leaves ``cal/<project>-cal.ti3`` untouched.

Simulated table and helper only (no USB, no instrument, no window)."""
from __future__ import annotations

import pytest

from core.file_manager import Project
from tests.i1io_table import reader_sim as RS
from tests.i1io_table.test_4418_reuse_aims import (  # noqa: F401 - `table` is a fixture
    C, FIRST, REFINE, REFINE_B, _aim_asks, _both_passed, _check_note, _check_notes,
    _first_sitting, _flagged, _offered,
    _refine, _reuse, _saved_files, _sheet, _why_not_offered, table)
from tests.i1io_table.test_job_ending import job_on
from tests.i1io_table.test_job_reading import read_page, ready_to_read
from workflow.i1io.table import job as J
from workflow.i1io.table import reuse_aims as ra


@pytest.fixture(autouse=True)
def _no_record_before_or_after():
    ra.put(None)
    yield
    ra.put(None)


def calibration(tmp_path, name="Table-Target"):
    """A project and its calibration place (``cal/``), as START gives it to the job."""
    proj = Project.create(tmp_path / name, name)
    cal = proj.calibration
    cal.ensure_dir()
    assert cal.run_type == "calibration" and cal.dir.name == "cal"
    return proj, cal


def _refine_and_save(tmp_path, reuse):
    _proj, cal = calibration(tmp_path)
    sheet = _sheet()
    _first_sitting(cal, tmp_path, sheet)
    job, sim, _h, p = _refine(cal, tmp_path, sheet)
    if reuse:
        _reuse(job, p)
        assert job.aims_reused is not None
    else:
        ready_to_read(job, p)
    assert all(r.ok for r in read_page(job, p))
    s = job.save()
    assert s.ok, (s.reason, s.detail)
    assert p.drive(job.home()).ok
    job.close()
    return cal, job, _saved_files(cal)


def test_a_calibration_sitting_is_offered_to_the_next_calibration_start(tmp_path, table):
    _proj, cal = calibration(tmp_path)
    sheet = _sheet()
    _first_sitting(cal, tmp_path, sheet)
    assert cal.measurement_ti3 == cal.dir / f"{cal.stem}.ti3" and cal.measurement_ti3.is_file()
    rec = ra.peek()
    assert rec is not None and rec["stamp"] == FIRST
    assert rec["place"] == ra.place_id(cal) and rec["place"].startswith(str(cal.dir.resolve()))
    job, sim, _h, p = _refine(cal, tmp_path, sheet)
    # the base the check row is held against is the CALIBRATION's own measurement
    assert job._resume_base == cal.measurement_ti3
    ready_to_read(job, p)
    asks = _aim_asks(p)
    assert asks[0].get("reuse_offer") is True and asks[0]["reuse_from"] == FIRST
    assert not any(a.get("reuse_offer") for a in asks[1:])
    # the table's session folders of a calibration are in cal/
    assert job.diag.log_path.is_relative_to(cal.dir / "i1io-table")


def test_the_check_row_is_held_against_the_calibrations_readings_and_nothing_of_it_is_saved(
        tmp_path, table):
    cal_a, a, saved_a = _refine_and_save(tmp_path / "a", reuse=False)
    ra.put(None)
    cal_b, b, saved_b = _refine_and_save(tmp_path / "b", reuse=True)
    nums = _both_passed(b)
    assert all(n["compared"] == 29 for n in _check_notes(b))
    # compared with the calibration's earlier readings: every patch of the check row has one
    earlier = b._earlier_lab()
    assert earlier and set(earlier) == set(J._xyz_by_loc(cal_b.measurement_ti3))
    # what the calibration keeps is what the same Refine aimed by hand keeps, byte for byte
    assert cal_b.measurement_ti3.relative_to(cal_b.dir).as_posix() in saved_b
    assert sorted(saved_a) == sorted(saved_b)
    for rel in saved_a:
        assert saved_a[rel] == saved_b[rel], rel
    sess = cal_b.i1io_table_session_dir(REFINE)
    assert sorted(p.name for p in sess.rglob(f"{J.AIMS_CHECK_DIR}/*.check.json")) == \
        [f"check_row{k}.check.json" for k in nums]
    rows_a = sorted(p.relative_to(cal_a.i1io_table_session_dir(REFINE)).as_posix()
                    for p in cal_a.i1io_table_session_dir(REFINE).rglob("*.row.json"))
    assert rows_a == sorted(p.relative_to(sess).as_posix() for p in sess.rglob("*.row.json"))


def _same_chart(proj, sheet):
    """The profiling run of *proj*, its chart the very bytes of the calibration chart's."""
    run = proj.current_run()
    run.ensure_dir()
    run.chart_ti2.write_text(RS.chart_ti2_text(sheet), encoding="ascii")
    return run


def test_a_profiling_runs_aims_are_never_offered_for_the_calibration_chart(tmp_path, table):
    proj, cal = calibration(tmp_path)
    sheet = _sheet()
    run = _same_chart(proj, sheet)
    _first_sitting(cal, tmp_path / "cal0", sheet)        # a calibration measurement to refine
    _first_sitting(run, tmp_path / "run", sheet)         # the LAST sitting: the profiling run's
    assert ra.peek()["place"] == ra.place_id(run)
    assert ra.chart_sha(run.chart_ti2) == ra.chart_sha(cal.chart_ti2)
    job, sim, _h, p = _refine(cal, tmp_path, sheet)
    ready_to_read(job, p)
    assert not _offered(p) and _why_not_offered(job) == "another_run"
    job.close()
    # ... and the calibration START took it: back on the profiling run, nothing is offered
    assert ra.peek() is None
    job2, sim2, _h2, p2 = _refine(run, tmp_path, sheet, stamp=REFINE_B)
    ready_to_read(job2, p2)
    assert not _offered(p2) and job2.reuse_notes == []


def test_a_calibrations_aims_are_never_offered_for_a_profiling_run(tmp_path, table):
    proj, cal = calibration(tmp_path)
    sheet = _sheet()
    run = _same_chart(proj, sheet)
    _first_sitting(run, tmp_path / "run", sheet)
    ra.put(None)
    _first_sitting(cal, tmp_path / "cal", sheet)
    assert ra.peek()["place"] == ra.place_id(cal) != ra.place_id(run)
    job, sim, _h, p = _refine(run, tmp_path, sheet)
    ready_to_read(job, p)
    assert not _offered(p) and _why_not_offered(job) == "another_run"


def test_a_replaced_calibration_chart_is_not_offered_the_old_charts_aims(tmp_path, table):
    _proj, cal = calibration(tmp_path)
    sheet = _sheet()
    _first_sitting(cal, tmp_path, sheet)
    rec = ra.peek()
    old = cal.measurement_ti3.read_bytes()
    cal.reset()                                           # a new calibration chart is made
    new_sheet = _sheet(n=28)
    cal.ensure_dir()
    cal.chart_ti2.write_text(RS.chart_ti2_text(new_sheet), encoding="ascii")
    cal.measurement_ti3.write_bytes(old)                  # even with readings beside it
    ra.put(rec)
    job, sim, _h, p = job_on(cal, tmp_path / "new", sheet=new_sheet, stamp=REFINE)
    assert job.set_options([]).ok
    ready_to_read(job, p)
    assert not _offered(p) and _why_not_offered(job) == "another_chart"


def test_no_offer_in_a_calibration_after_a_restart(tmp_path, table):
    _proj, cal = calibration(tmp_path)
    sheet = _sheet()
    _first_sitting(cal, tmp_path, sheet)
    ra.put(None)                                          # what a restart is for the record
    job, sim, _h, p = _refine(cal, tmp_path, sheet)
    ready_to_read(job, p)
    assert not _offered(p) and job.reuse_notes == []


def test_a_moved_calibration_sheet_fails_the_check_row_and_leaves_the_calibration_as_it_was(
        tmp_path, table):
    _proj, cal = calibration(tmp_path)
    sheet = _sheet()
    _first_sitting(cal, tmp_path, sheet)
    before = cal.measurement_ti3.read_bytes()
    job, sim, _h, p = _refine(cal, tmp_path, sheet, script={C.ROW_FAILED_STRIP: "stop"})
    _reuse(job, p)
    table.shift = [0.0, 20.0]
    rows = read_page(job, p)
    assert rows and rows[-1].kind != J.Kind.OK
    note = _check_note(job)
    assert note["passed"] is False and note["worst"] > ra.MAX_DE00
    assert list(cal.i1io_table_session_dir(REFINE).rglob("*.row.json")) == []
    assert cal.measurement_ti3.read_bytes() == before
    assert job.aims_void is True and job.needs_aims()
    job.close()
    assert ra.peek() is None
    assert _flagged(sheet)                                # (the refine list it ran with)
