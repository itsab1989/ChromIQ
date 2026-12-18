"""4.3.115: "High resolution spectral mode (-H)" with the i1Pro 2 dual scan is refused on the
i1iO table for ROWS read as strips too, not only patch by patch.

Reproduced on screen 18 Dec 2026 (simulated i1iO 2 table + i1Pro 2, ChromIQ 4.3.114): with -p
unticked the table measured every row as a dual row (lamp pass d1 365, UV pass d1 210) although
-H was ticked. The cause: for strip rows ``spot.options_from_chartread_args`` drops -H as having
no meaning for the strip reading (``NO_MEANING_STRIP``) BEFORE ``TableJob._dual_refusal`` looks
at ``high_res``, so the dual check never saw it. docs/design/i1pro2_dual_scan.md section 10:
"`-N` and `-H` are refused before anything is opened", in both modes.
"""
from __future__ import annotations

from tests.i1io_table import job_harness as H
from tests.i1io_table import reader_sim as RS
from tests.i1io_table.test_dual_table import SPOT, STRIP, dual_setup, long_sheet
from workflow.i1io.table import job as J


def _job(tmp_path, dual=True):
    sheet = long_sheet()
    job, sim, helper, run = RS.make_reading_job(tmp_path, sheet=sheet, aims=H.demo_aims(sheet),
                                                ask_after_each_step=False)
    if dual:
        job.dual = dual_setup()
    return job, sim, helper


def test_high_resolution_is_refused_for_dual_strip_rows_as_for_patch_by_patch(tmp_path):
    job, sim, helper = _job(tmp_path)
    rows = job.set_options(["-H"] + STRIP)
    assert rows.kind == J.Kind.REFUSED
    assert rows.reason == "dual_high_resolution"
    # the same refusal, same reason id, as patch by patch (the table window's own sentence)
    assert job.set_options(["-H"] + SPOT).reason == "dual_high_resolution"
    # nothing was sent to the table and no reader was started
    assert not sim.received
    assert not helper.started


def test_a_refused_high_resolution_leaves_the_session_unopened(tmp_path):
    job, sim, helper = _job(tmp_path)
    assert job.set_options(["-H"] + STRIP).reason == "dual_high_resolution"
    # the options stay as before the refusal: the session can still be set up without -H
    ok = job.set_options(STRIP)
    assert ok.ok, (ok.reason, ok.detail)
    assert job.phase == "new"


def test_skip_initial_calibration_stays_refused_for_dual_strip_rows(tmp_path):
    job, sim, helper = _job(tmp_path)
    assert job.set_options(STRIP + ["-N"]).reason == "dual_needs_a_calibration"
    assert job.set_options(SPOT + ["-N"]).reason == "dual_needs_a_calibration"
    assert not sim.received and not helper.started


def test_without_the_dual_scan_high_resolution_on_strip_rows_is_as_released(tmp_path):
    # Beta off: -H has no meaning for the strip reading and is dropped with its reason, the
    # session is accepted (released behaviour, unchanged)
    job, sim, helper = _job(tmp_path, dual=False)
    rep = job.set_options(["-H"] + STRIP)
    assert rep.ok, (rep.reason, rep.detail)
    assert rep.detail["no_meaning"]["-H"] == "the_strip_reading_has_no_high_resolution"
    assert "-H" not in rep.detail["used"]
