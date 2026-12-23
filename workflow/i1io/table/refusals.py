"""Why a row could not be read, and what that says about the rows read before it.

ONE TABLE of every reason a row (a strip, a row read patch by patch, a honeycomb row, a dual row)
can be refused for. The reason decides whether the rows read before it on the same aims, which no
check has judged yet, may be doubted:

* PLACE: it may say that the paper does not lie where it was aimed at. Those rows are kept only
  when the refused row is read after all or passes a check.
* OTHER: the arm, the instrument, its reading program or the disk. It says nothing about the
  paper, so nothing is doubted because of it.
* DOUBT: it cannot be told. The rows before it are treated as 4.3.119 treated them: kept after a
  Stop and Save, dropped at "End this step" (:meth:`TableJob._drop_unvouched_rows`).

A new reason is added HERE, with why (tests/i1io_table/test_4420_every_refusal_is_decided.py finds
one that is not). At run time a reason without an entry counts as DOUBT.
"""
from __future__ import annotations

from workflow.i1io.table import identity as idn
from workflow.i1io.table import strip as stp

PLACE, OTHER, DOUBT = "place", "other", "doubt"

REASONS: "dict[str, tuple[str, str]]" = {
    # ---- the readings do not fit the place -------------------------------------------------------
    stp.PLACEMENT_REASON: (PLACE, "the edges of the patches are not where they should be"),
    idn.REASON_STRIP: (PLACE, "the colours are those of a place beside it"),
    idn.REASON_SPOT: (PLACE, "the colours are those of a place beside it"),
    idn.REASON_ENDED: (PLACE, "the colours are not this row's"),
    idn.REASON_PAGE: (PLACE, "the page blend check found the sheet beside its place"),
    "strip_patch_not_on_one_colour": (PLACE, "a reading window lies across two patches"),
    "strip_patch_implausible": (PLACE, "no printed patch: perhaps read beside the sheet"),
    "reading_implausible": (PLACE, "no printed patch: perhaps read beside the sheet"),
    # ---- it cannot be told -----------------------------------------------------------------------
    "lamp_pass_timing_off": (DOUBT, "1.2 mm off: the arm's timing, or the sheet along the row"),
    "uv_pass_timing_off": (DOUBT, "0.7 mm off: the arm's timing, or the sheet moved in between"),
    "uv_pass_wrong_strip": (DOUBT, "the two passes differ: a fading lamp, or the sheet moved "
                                   "in between"),
    "free_arm_moved_between_two_readings": (DOUBT, "a hand was at the arm, perhaps at the sheet"),
    "strip_failed": (DOUBT, "a failure without a name"),
    # ---- the arm and the table -------------------------------------------------------------------
    "arrived_beside_the_target": (OTHER, "the table's own position reading, not the sheet"),
    "arrived_beside_the_target_again": (OTHER, "the table's own position reading, not the sheet"),
    "reading_off_target": (OTHER, "the table's own position reading, not the sheet"),
    "movement_late_but_arrived": (OTHER, "the table took longer than recorded"),
    "first_visit_declined": (OTHER, "the person did not agree to the move"),
    "strip_plan_refused": (OTHER, "the strip was outside the part of the table that is used"),
    "strip_c4_not_recorded": (OTHER, "an answer of the table, before anything moved"),
    "strip_move_refused_here": (OTHER, "ChromIQ's own checks, before anything moved"),
    "strip_move_refused_by_the_table": (OTHER, "the table refused the move"),
    "strip_speed_not_as_sent": (OTHER, "the table ran another speed"),
    # ---- the instrument and its reading program --------------------------------------------------
    "instrument_not_found": (OTHER, "the instrument"),
    "instrument_busy": (OTHER, "the instrument is used by another program"),
    "wrong_instrument": (OTHER, "another instrument"),
    "instrument_asks_for_calibration": (OTHER, "the white"),
    "calibration_failed": (OTHER, "the white"),
    "calibration_not_done": (OTHER, "the white"),
    "reading_failed": (OTHER, "no reading"),
    "reading_timed_out": (OTHER, "no reading"),
    "reading_without_values": (OTHER, "no reading"),
    "reading_of_another_patch": (OTHER, "the reading program answered for another patch"),
    "reader_error": (OTHER, "the reading program"),
    "reader_died": (OTHER, "the reading program"),
    "reader_did_not_get_ready": (OTHER, "the reading program"),
    "reader_did_not_go_to_patch": (OTHER, "the reading program"),
    "reader_chart_refused": (OTHER, "the reading program"),
    "strip_reader_did_not_open": (OTHER, "the reading program"),
    "strip_reader_not_running": (OTHER, "the reading program"),
    "strip_lights_off_failed": (OTHER, "the instrument"),
    "strip_instrument_not_ready": (OTHER, "the instrument, before the strip move"),
    "strip_instrument_delivered_nothing": (OTHER, "no readings"),
    "strip_dark_unsure": (OTHER, "the dark reading before the strip"),
    "strip_readings_unreadable": (OTHER, "the file of the readings"),
    "strip_fewer_readings_than_planned": (OTHER, "the instrument stopped early"),
    "strip_patches_outside_the_readings": (OTHER, "the number of readings, not their colours"),
    "strip_patch_count_differs": (OTHER, "the number of readings, not their colours"),
    "strip_patch_too_few_readings": (OTHER, "the number of readings, not their colours"),
    "row_wavelength_factory": (OTHER, "the instrument's wavelength scale"),
    "row_wavelength_again": (OTHER, "the instrument's wavelength scale"),
    # ---- the dual scan ---------------------------------------------------------------------------
    "dual_calibration_other_wavelength": (OTHER, "the instrument's wavelength scale"),
    "dual_calibration_not_kept": (OTHER, "the white"),
    "dual_tile_not_kept": (OTHER, "the white"),
    "no_dual_calibration": (OTHER, "the white"),
    "dual_not_available": (OTHER, "the instrument cannot do it"),
    "dual_no_uv_tables": (OTHER, "the instrument cannot do it"),
    "dual_high_resolution": (OTHER, "an option"),
    "uv_pass_failed_clean": (OTHER, "the second pass did not start"),
    "uv_pass_missing": (OTHER, "M1 and M2 were not worked out"),
    "uv_pass_count": (OTHER, "M1 and M2 were not worked out"),
    "uv_pass_no_uv_light": (OTHER, "the instrument's UV light"),
    "uv_tile_dark": (OTHER, "the instrument's UV light, seen at its white tile"),
    "uv_spot_failed": (OTHER, "no reading with the UV light"),
    "no_uv_tables": (OTHER, "the instrument cannot do it"),
    "bad_uv_tables": (OTHER, "the instrument's factory values"),
    "bad_scale": (OTHER, "M1 and M2 were not worked out"),
    "bad_values": (OTHER, "M1 and M2 were not worked out"),
    "memory": (OTHER, "the computer"),
    "record": (OTHER, "a file"),
    "write": (OTHER, "the disk"),
    "dual_conditions_missing": (OTHER, "the files of M1 and M2"),
    "dual_conditions_not_written": (OTHER, "the files of M1 and M2"),
}


def kind(why: "str | None") -> str:
    """PLACE, OTHER or DOUBT (also for a reason nobody has decided yet)."""
    return REASONS.get(str(why or ""), (DOUBT, ""))[0]
