"""2026-11-29 (option C of the wavelength study): one wavelength scale on the i1iO table.

The i1Pro 2 corrects its own wavelength scale at a calibration with X-Rite's reference LED
(ArgyllCMS reads it the same way; i1Profiler does it by hand). Every table row is a NEW reading
program that restores ArgyllCMS's calibration file instead of calibrating. Two gaps mixed
scales inside one sitting:

* C1: a restore that failed left the row on the instrument's FACTORY scale (about 1 nm off),
  said only in a log line (4.3.59's "wavelength" event, source "factory");
* C2 (item 49): a kept dual tile did not say which scale it was read with, so a later LED fit
  (Read single patches) paired it with filters of another offset. The helper now keeps the
  offset with the tile and refuses it beyond 0.20 nm (proved on the real driver code in
  test_dual_helper_wire.py); here the job's side.

Planted faults on the simulated table and reader: the restore-failed row, the kept tile of
another offset, both again after a new calibration (no loop), a reader that says nothing, and
the normal flow, which must never trip (every row's reader says "file", the same offset).
"""
from __future__ import annotations

import logging

import pytest

from tests.i1io_table import job_harness as H
from tests.i1io_table import reader_sim as RS
from tests.i1io_table.test_dual_table import SPOT, STRIP, _job, _ready, _until
from tests.i1io_table.test_job_reading import read_page
from workflow.i1io.table import job as J

MOVES = (";m0", ";m2", ";c4", ";d1")


def _strip_job(tmp_path, faults=None, args=STRIP):
    return _job(tmp_path, args=args, faults=faults, dual=False)


def _moved(sim, n0) -> bool:
    return any(ln.startswith(MOVES) for ln in sim.received[n0:])


def _calibrate_again(job, p):
    """What the window does when a calibration is due: the arm home first (it stands where the
    row left it), then the existing calibration at home"""
    if job.out_known() or job.state().arm_free:
        assert p.drive(job.home()).ok
    assert p.drive(job.calibrate()).ok
    if job.alignment is None:            # the homing gave the aims up: aimed again
        r = p.drive(job.align())
        assert r.ok, (r.reason, r.detail)


def _decisions(job):
    return [c["decision"] for c in job.wavelength_checks]


# ---- the normal flow never trips ------------------------------------------------------------

@pytest.mark.parametrize("args, dual", [(STRIP, False), (SPOT, False), (STRIP, True),
                                        (SPOT, True)])
def test_the_normal_flow_never_trips(tmp_path, args, dual):
    """every row's reader restored the calibration the sitting made (source "file", the one
    offset): every row is read, every check says ok, no calibration is asked for"""
    job, sim, helper, run, p = _job(tmp_path, args=args, dual=dual)
    _ready(job, p)
    rows = read_page(job, p)
    assert rows and all(r.ok for r in rows), [(r.reason, r.detail) for r in rows]
    assert _decisions(job) and set(_decisions(job)) == {"ok"}
    assert {c["source"] for c in job.wavelength_checks} == {"file"}
    assert {c["offset_nm"] for c in job.wavelength_checks} == {1.125}
    assert not job.calibration_due and job._wl_refused_at is None
    assert not [a for a in p.asked if a[1] in (J.Confirm.ROW_FAILED, J.Confirm.ROW_FAILED_STRIP)]


def test_a_reader_that_says_nothing_about_its_scale_is_not_refused(tmp_path):
    job, sim, helper, run, p = _strip_job(tmp_path, faults={"scan": {"wl_source": None}})
    _ready(job, p)
    rows = read_page(job, p)
    assert rows and all(r.ok for r in rows)
    assert set(_decisions(job)) == {"not_reported"}


# ---- C1: a row on the factory scale ---------------------------------------------------------

def test_a_strip_row_on_the_factory_scale_is_refused_before_anything_moves(tmp_path):
    # scan reader 1 is the strip white's (it calibrates); 2 is row 1's
    job, sim, helper, run, p = _strip_job(
        tmp_path, faults={"scan": {"wl_source": "factory"}, "scan_at": 2})
    _ready(job, p)
    n0 = len(sim.received)
    res = _until(job, job.read_row(), J.Confirm.ROW_FAILED_STRIP)
    assert res.detail["why"] == J.WL_FACTORY
    assert res.detail["moved"] is False and not _moved(sim, n0)
    assert job.calibration_due and res.detail["calibration_due"]
    assert job.wavelength_checks[-1]["decision"] == "refused_calibrate_again"
    assert job.wavelength_checks[-1]["source"] == "factory"
    assert sim.violations == []


def test_the_calibration_puts_it_right_and_the_guard_is_cleared(tmp_path):
    job, sim, helper, run, p = _strip_job(
        tmp_path, faults={"scan": {"wl_source": "factory"}, "scan_at": 2})
    _ready(job, p)
    res = _until(job, job.read_row(), J.Confirm.ROW_FAILED_STRIP)
    assert res.detail["why"] == J.WL_FACTORY
    assert p.drive(job.answer(J.Confirm.ROW_FAILED_STRIP, "skip")).ok
    # the existing calibration at home: a new white (and a new LED fit on a real instrument)
    _calibrate_again(job, p)
    assert not job.calibration_due
    r = p.drive(job.read_row())
    assert r.ok and r.detail["status"] == "read", (r.reason, r.detail)
    assert _decisions(job) == ["refused_calibrate_again", "ok"]
    assert job._wl_refused_at is None


def test_the_factory_scale_again_after_a_new_calibration_does_not_loop(tmp_path):
    """every row reader on the factory scale (a calibration file that never restores): the
    first refusal asks for one new calibration; after it, the row says that calibrating once
    more will not help, and no calibration is asked for again"""
    job, sim, helper, run, p = _strip_job(
        tmp_path, faults={"scan": {"wl_source": "factory"}, "scan_at": (2, 4, 5, 6)})
    _ready(job, p)
    res = _until(job, job.read_row(), J.Confirm.ROW_FAILED_STRIP)
    assert res.detail["why"] == J.WL_FACTORY
    assert p.drive(job.answer(J.Confirm.ROW_FAILED_STRIP, "skip")).ok
    _calibrate_again(job, p)            # scan reader 3: the strip white
    n0 = len(sim.received)
    res = _until(job, job.read_row(), J.Confirm.ROW_FAILED_STRIP)
    assert res.detail["why"] == J.WL_AGAIN
    assert not job.calibration_due and not res.detail["calibration_due"]
    assert not _moved(sim, n0)
    assert _decisions(job) == ["refused_calibrate_again", "refused_again"]


def test_a_patch_by_patch_row_on_the_factory_scale_is_refused_before_the_first_move(tmp_path):
    job, sim, helper, run, p = _job(tmp_path, args=SPOT, dual=False,
                                    faults={"wl_spot_source": "factory"})
    _ready(job, p)
    n0 = len(sim.received)
    res = _until(job, job.read_row(), J.Confirm.ROW_FAILED)
    assert res.detail["why"] == J.WL_FACTORY
    assert not _moved(sim, n0) and job.calibration_due
    assert helper.reads == 0


# ---- C2 (item 49): a kept dual tile of another wavelength offset ----------------------------

DETAIL = "kept at wavelength offset +1.125 nm, now +1.375 nm, 0.250 nm apart (limit 0.20)"


@pytest.mark.parametrize("word", ["other_wavelength", "wavelength_not_recorded"])
def test_a_dual_strip_row_whose_tile_has_another_offset_is_refused_and_calibrates(tmp_path,
                                                                                  word):
    job, sim, helper, run, p = _job(
        tmp_path, faults={"scan": {"dual_restore": word, "dual_restore_detail": DETAIL},
                          "scan_at": 2})
    _ready(job, p)
    n0 = len(sim.received)
    res = _until(job, job.read_row(), J.Confirm.ROW_FAILED_STRIP)
    assert res.detail["why"] == J.DUAL_TILE_WL
    assert not _moved(sim, n0) and job.calibration_due
    last = job.wavelength_checks[-1]
    assert last["decision"] == "refused_calibrate_again" and last["tile"] == word
    assert last["tile_detail"] == DETAIL and last["source"] == "file"
    # the calibration keeps a tile of the scale the rows use: the next row is read
    assert p.drive(job.answer(J.Confirm.ROW_FAILED_STRIP, "skip")).ok
    _calibrate_again(job, p)
    r = p.drive(job.read_row())
    assert r.ok and r.detail["status"] == "read", (r.reason, r.detail)
    assert job._wl_refused_at is None


def test_a_tile_of_another_offset_again_after_a_new_calibration_does_not_loop(tmp_path):
    job, sim, helper, run, p = _job(
        tmp_path, faults={"scan": {"dual_restore": "other_wavelength"}, "scan_at": (2, 4, 5)})
    _ready(job, p)
    res = _until(job, job.read_row(), J.Confirm.ROW_FAILED_STRIP)
    assert res.detail["why"] == J.DUAL_TILE_WL
    assert p.drive(job.answer(J.Confirm.ROW_FAILED_STRIP, "skip")).ok
    _calibrate_again(job, p)
    res = _until(job, job.read_row(), J.Confirm.ROW_FAILED_STRIP)
    assert res.detail["why"] == J.WL_AGAIN and not job.calibration_due


def test_any_other_tile_refusal_keeps_its_old_reason(tmp_path):
    job, sim, helper, run, p = _job(tmp_path, faults={"scan": {"dual_restore": "other_white"},
                                                      "scan_at": 2})
    _ready(job, p)
    res = _until(job, job.read_row(), J.Confirm.ROW_FAILED_STRIP)
    assert res.detail["why"] == "dual_calibration_not_kept" and job.calibration_due
    assert _decisions(job) == ["ok"]          # the scale itself was fine


def test_a_dual_patch_by_patch_row_whose_tile_has_another_offset(tmp_path):
    job, sim, helper, run, p = _job(tmp_path, args=SPOT,
                                    faults={"dual_restore": "other_wavelength",
                                            "dual_restore_detail": DETAIL})
    _ready(job, p)
    n0 = len(sim.received)
    res = _until(job, job.read_row(), J.Confirm.ROW_FAILED)
    assert res.detail["why"] == J.DUAL_TILE_WL
    assert not any(ln.startswith(";m0") for ln in sim.received[n0:]) and job.calibration_due
    assert job.wavelength_checks[-1]["tile_detail"] == DETAIL


# ---- the words and the logs -----------------------------------------------------------------

def test_the_row_pages_say_it_in_plain_words(qapp):
    from ui.i1io_table_window import reason_text
    f = reason_text(J.WL_FACTORY)
    assert "factory wavelength scale" in f and "Nothing was moved" in f
    assert "ChromIQ calibrates again" in f
    t = reason_text(J.DUAL_TILE_WL)
    assert "Read single patches" in t and "ChromIQ calibrates again" in t
    a = reason_text(J.WL_AGAIN)
    assert "will not help" in a and "app log" in a and "calibrates again" not in a
    n = reason_text("wavelength_calibrated_again")
    assert "calibrated again first, with the arm at home" in n
    assert "about to run out" not in n
    for s in (f, t, a, n):
        assert "—" not in s


def test_the_not_again_line_names_the_wavelength_not_the_age(qapp):
    from ui.i1io_table_window import TableMeasureWindow, reason_text

    class _Win:
        _sheet = None
        _reason = TableMeasureWindow._reason
    win = _Win()
    for why in (J.WL_FACTORY, J.DUAL_TILE_WL):
        got = TableMeasureWindow._not_again_why(win, {"why": why, "calibration_due": True})
        assert got == reason_text("wavelength_calibrated_again")
    got = TableMeasureWindow._not_again_why(win, {"why": "x", "calibration_due": True})
    assert got == reason_text("calibration_due")


def test_every_decision_is_one_line_in_the_app_log(caplog):
    from ui.i1io_table_window import _applog_table_row

    class _Job:
        page = 0

    class _Win:
        job = _Job()
    ev = {"event": "wavelength_check", "row": 3, "decision": "refused_calibrate_again",
          "source": "file", "offset_nm": 1.125, "reason": J.DUAL_TILE_WL,
          "tile": "other_wavelength", "tile_detail": DETAIL}
    with caplog.at_level(logging.INFO, logger="chromiq.events"):
        _applog_table_row(_Win(), ev)
    lines = [r.getMessage() for r in caplog.records
             if r.getMessage().startswith("table wavelength:")]
    assert len(lines) == 1
    for part in ("page=1", "row=3", "decision=refused_calibrate_again", "source=file",
                 "offset_nm=1.125", "tile=other_wavelength"):
        assert part in lines[0], lines[0]


def test_the_session_log_has_each_rows_decision(tmp_path):
    job, sim, helper, run, p = _strip_job(tmp_path)
    _ready(job, p)
    read_page(job, p)
    text = "\n".join(job.diag.lines)
    assert text.count("wavelength scale {\"decision\": \"ok\"") == len(job.wavelength_checks)


def test_the_strip_reader_looks_without_taking_events_from_the_queue():
    """the "wavelength" event is looked up in the event list, waiting at most a moment: the
    queue the other waits read (tdual_state of a dual row) is left as it is"""
    import queue
    from workflow.i1io.table.reader import ScanReader, _Proc
    proc = object.__new__(_Proc)
    proc.events = [{"event": "tscan_instrument"}, {"event": "wavelength", "source": "file"}]
    proc.q = queue.Queue()
    proc.q.put({"event": "tdual_state"})
    proc.p = type("P", (), {"poll": staticmethod(lambda: None)})()
    scan = object.__new__(ScanReader)
    scan.proc = proc
    assert scan.wavelength(0.0)["source"] == "file"
    assert proc.q.qsize() == 1
    proc.events = [{"event": "tscan_instrument"}]
    assert scan.wavelength(0.05) is None and proc.q.qsize() == 1


def test_the_checks_come_before_anything_moves_in_every_row_kind():
    from pathlib import Path
    src = (Path(J.__file__)).read_text(encoding="utf-8")
    for name, first_move in (("    def _strip_attempt(", "beyond = self._row_ends_beyond("),
                             ("    def _dual_strip_attempt(", "beyond = self._row_ends_beyond("),
                             ("    def _row_attempt(", "yield from self._move_to(p.target")):
        body = src[src.index(name):]
        body = body[:body.index("\n    def ", 10)]
        assert body.index("self._check_row_wavelength(") < body.index("self._wavelength_settled()") \
            < body.index(first_move), name
