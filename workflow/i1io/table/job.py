# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""The table JOB: the steps of one START on an i1iO 2 with an i1Pro 2 (build step 6, no UI).

A state machine a later window drives step by step, and that runs headless against the
simulator. It is the tester program's part C (chromiq-i1io-session 0.6.0, ``i1io_part_c.py``)
rewritten for the app, with every reviewed safety setting carried over:

  open        identity (the chart names an i1iO 2 with an i1Pro 2; USB 0971:2004, exactly one,
              the recorded descriptors; exactly one 0971:2000 instrument and no other), the
              opening, the table's state: warm / cold / other
  start_up    the recorded start-up of a just-switched-on table (``;i02c``, COLD_STEP: its
              three gates and its one-shot are the table module's, unchanged)
  park        the recorded homing at rest (part B's b_home, needs-conditions as part C)
  align       part C's D1: the recorded way out to the alignment start, the arm let go (f3, f1),
              the person's three aims read with p1, ``fit_alignment`` (order, mirror, turn,
              distances, corner, area), which rows fit (``page_fit``), the front-zone decision
  creep       part C's DZ: feel forward into the front zone in steps of at most 5 mm; the
              furthest clean arrival is the confirmed-Y limit for the rest of the sitting
              (4.3.50: part C's D2, the check move to mark 3 and its question, is GONE: nobody
              can see the opening under the instrument, i1Profiler has no such step, and the
              first real page read every patch on centre; the first row's move follows the
              aims, from the free arm, after its own hands-off GO, as i1Profiler's does)
  home        part C's F: the recorded end of a job from where the arm stands
  calibrate   (step 7) part C's C1, spot white only: the arm read at rest before and after, the
              reader consent before the first reader of the session, the place (the instrument's
              own tile or the table's tile), the instrument's own calibration
  read_tile   (step 7) part C's C2: one spot reading of the table's tile at the resting place
  read_row    (step 7) part C's D3/D4 for one row: the arm to every patch (computed targets,
              arrival- and time-checked), one spot reading per patch, the plausibility check; a
              failed reading read again once from a fresh position reading; a failed row offers
              again / skip / stop (at most two rows read again per page)
  close       sends nothing: lets go of the USB connection, writes the results
  measurement / save / discard   (step 7) the readings as the run's measurement (spot.py,
              measurement.py): nothing reaches ``Run.measurement_ti3`` except by save()

Every step answers a :class:`StepResult`: ``ok``, a named refusal (nothing unsafe happened, the
sitting goes on), a named stop (nothing more is ever sent), or ``needs_confirmation`` with what
the person must confirm. A confirmation is NEVER given by the job itself: the caller passes the
person's answer to :meth:`TableJob.answer`, one of the listed choices, for the confirmation the
job is waiting for; nothing has a default. Every result carries the TRUE last-read state (only the
table's answers count), whether a movement may be unfinished, whether a strip move may be
pending, and which way back applies (:class:`WayBack`), so the later window can say the right
thing. NO TEXT FOR A PERSON IS MADE HERE: reasons and ways back are ids.

The wire: every line still goes through ``Table._write`` with part C's gate (lines.py) and the
caps, now DERIVED FROM THE CHART (caps.py). For the stages the tester has, the job sends byte for
byte what tester 0.6.0 sends in the same situation (tests/i1io_table/test_job_wire_identity.py).

Nothing in the app imports this yet (tests/test_i1io_table_not_reached_by_the_app.py).
"""
from __future__ import annotations

import copy
import json
import math
import os
import re
import threading
import time
from dataclasses import dataclass, field, replace
from pathlib import Path

from . import calstd as cs
from . import caps as cp
from . import dual_rows as dl
from . import geometry as geo
from . import identity as idn
from . import instrument as ins
from . import lines as cl
from . import measurement as ms
from . import hex_place as hp
from . import page_blend as pb
from . import placement as pl
from . import reach as rc
from . import reader as rd
from . import refusals as rf
from . import reuse_aims as ra
from . import row_report as rr
from . import row_start as rs
from . import scan as sc
from . import session_table as tbl
from . import session_end as se
from . import spot as sp
from . import strip as stp
from . import usb_system as us
from .diagnostics import Diagnostics
from .session_table import Doubt, Stopped

JOB_VERSION = "step8-1"


class Kind:
    OK = "ok"
    REFUSED = "refused"
    STOPPED = "stopped"
    NEEDS = "needs_confirmation"


class Confirm:
    """What a person must confirm; each with its own choices (never a default)."""
    START_UP = "start_up"            # tester ASK_COLD: send the recorded start-up now?
    GO = "go"                        # the stage offer: run this step now (hands off the arm)?
    SHEET_LAID = "sheet_laid"        # ASK_SHEET_LAID: the sheet lies as described, nothing else
    ARM_FELT = "arm_felt"            # ASK_OUT_TOUCH: the free arm at the alignment start
    AIMED = "aimed"                  # the sight sits on mark n (one per mark)
    #: back (lay it further back) or go on (go forward carefully, my hands are away). 4.3.50:
    #: ONE question (front_yes, its second question, is gone); "go on" is the hands-off
    #: confirmation for the careful steps that follow
    FRONT_CHOICE = "front_choice"
    FIRST_VISIT = "first_visit"      # a move into a part no recording drove the arm to
    MARKER = "pending_marker"        # a strip move may still wait: the table was switched off?
    READY_TO_OPEN = "ready_to_open"  # tester PRE_QUESTIONS: the arm at rest, the bed clear
    REPORT_AFTER_STEP = "report_after_step"   # asking mode: did it do what was described?
    # step 7, reading
    READER_CONSENT = "reader_consent"         # tester ASK_READER_CONSENT, once per session
    CAL_PLACE = "calibration_place"           # tester CAL_WHERE: which white tile (D-4 open)
    CAL_OWN_TILE = "calibration_own_tile"     # tester CAL_OWN: the i1Pro 2 on its own tile
    CAL_RESEAT = "calibration_reseated"       # tester CAL_RESEAT: seated back in the arm
    ROW_FAILED = "row_failed"                 # APP_DESIGN 9: read it again / skip / stop
    #: round B: a STRIP row failed: read it again as a strip / patch by patch / skip / stop
    ROW_FAILED_STRIP = "row_failed_strip"
    #: the row identity check (identity.py): the colours just read are not this row's; is the
    #: right piece on the table? "right": the row is kept as read, the question is not asked
    #: again for this page; "stop" (End the measurement): the row is dropped, the step stops
    ROW_IDENTITY = "row_identity"
    # step 8: the end of a session (M-END's three buttons; M-END-EMPTY asks nothing)
    END = "end_of_session"                    # save (and stop) / keep measuring / discard


CHOICES = {
    # 4.3.52: "arm out" only on the unguided page (M-I1IO-DRIVE-START-UP-ARM, the one arm
    # question after power-on): the start-up is never sent, as the 4.3.48 refusal
    Confirm.START_UP: ("yes", "i1profiler", "arm out"),
    Confirm.GO: ("yes", "back"),
    Confirm.SHEET_LAID: ("yes", "stop"),
    Confirm.ARM_FELT: ("free", "holds", "not sure", "skip"),
    #: 4.3.118: "same place" (reuse_aims.CHOICE) only on the first aiming page of a START whose
    #: question offers it (detail "reuse_offer"); refused everywhere else
    Confirm.AIMED: ("aimed", "same place", "stop"),
    Confirm.FRONT_CHOICE: ("back", "go on"),
    Confirm.FIRST_VISIT: ("yes", "no"),
    Confirm.MARKER: ("switched off and on", "stop"),
    # 4.3.48: "arm out": the person says the arm is NOT at its resting place (an earlier stop
    # left it out); ChromIQ connects, reads where it is and moves nothing before it asks
    Confirm.READY_TO_OPEN: ("yes", "arm out", "stop"),
    Confirm.REPORT_AFTER_STEP: ("as described", "something wrong", "not sure"),
    Confirm.READER_CONSENT: ("yes", "no"),
    Confirm.CAL_PLACE: ("own tile", "table tile", "stop"),
    Confirm.CAL_OWN_TILE: ("ready", "stop"),
    Confirm.CAL_RESEAT: ("seated", "stop"),
    Confirm.ROW_FAILED: ("again", "skip", "stop"),
    #: 4.3.54 (the row placement check's fix round): "rest patch by patch", offered once per page
    #: after its second row the check refused (the window shows it only then)
    Confirm.ROW_FAILED_STRIP: ("again", "patch by patch", "rest patch by patch", "skip", "stop"),
    Confirm.ROW_IDENTITY: ("right", "stop"),
    Confirm.END: ("save", "keep measuring", "discard"),
}
#: what the reader consent stands for (tester 0.5.1's READER_CONSENT, as facts; the window words
#: them). The Mac-only facts are listed only on a Mac.
READER_CONSENT_FACTS = ("the_reader_opens_the_i1pro2_with_the_argyllcms_library",
                        "as_when_measuring_by_hand")
READER_CONSENT_FACTS_MAC = ("on_a_mac_it_closes_xrites_i1prodeviceservice_if_the_instrument_is_"
                            "in_use_for_up_to_two_seconds",
                            "macos_normally_starts_that_service_again_by_itself",
                            "xrites_xrdd_is_not_touched",
                            "i1profiler_worked_normally_afterwards_on_one_mac",
                            "the_calibration_is_kept_where_a_later_hand_reading_finds_it")
#: D-4 (where to calibrate), answered by the volunteer's table on 17 Nov 2026: a white made on
#: the table's tile with the instrument in the arm and one made on the instrument's own tile gave
#: patch values 0.13 dE00 apart on average (at most 0.22) from the same raw readings, and
#: i1Profiler itself calibrates on the table's tile. So the table's tile is the recommended (and
#: the window's default) place; the own tile stays a choice. What is still open is D-4b: which
#: white REFERENCE the table's tile is given (the instrument's own, as by hand, or the values
#: stored in the table, as i1Profiler does). The job never answers the question itself.
CAL_PLACE_RECOMMENDED = "table tile"
#: what the calibration question's data says about it (the log and the analysis read it)
CAL_PLACE_MEASURED = "own_tile_and_table_tile_0.13_dE00_apart_on_one_real_table_2026-11-17"
#: final fix round, S-1 (review 13: a white taken partly off the tile spoils every patch): the
#: level of the white, checked on a reading of the TABLE's tile taken with it (Y, the reading's
#: own scale, 100 = the instrument's perfect white). Derived from the volunteer's table on
#: 17 Nov 2026 (test data, nothing private): the table's tile read with a white made on the
#: instrument's own tile gave Y 89.78; the values stored in the table give about 87.6; the
#: i1Pro 2's own reference lies within 0.3-1.0 % of that reading. About 7 % either side: a
#: white made partly off its tile (darker) makes the tile read brighter than 97, a white made
#: on something brighter than a white tile, or a tile not under the opening, below 82.
WHITE_TILE_Y = (82.0, 97.0)

#: NEXT_STEPS 4d: until 4.3.52 at most this many rows of a page were read again. 4.3.53 fix
#: round (inventory D7): NOT A LIMIT ANY MORE (the person decides how often to try again); kept
#: as the number the caps' own allowance counts with (caps.ALLOWANCE_ROWS)
ROWS_READ_AGAIN_PER_PAGE = 2
#: round B (the owner, 2026-11-17: "can you confirm the device being on each crosshair point by
#: pressing the button on the device instead of the button in the app?"): while an aiming
#: question waits, ONE press of the i1Pro 2's own button is the same answer as Aimed. The helper
#: (--i1io-press-wait) reports a press only while the job armed it, and never one sooner than
#: BUTTON_MIN_MS after the arm (a press meant for the question before is not an answer); after
#: BUTTON_WAIT_MS without a press it stops waiting (the panel's Aimed still works). Review 14,
#: S-1: the same minimum as the window's hands-off answers (``HANDS_OFF_READY_MS``, 0.6 s).
BUTTON_MIN_MS = 600
BUTTON_WAIT_MS = 600000
#: how long the job waits, before it opens a reader, for the button wait to have let go of the
#: i1Pro 2 (the helper's own close plus the kill that follows a close that blocks)
BUTTON_CLOSE_WAIT_S = 12.0
#: 4.3.57 (item 32): how long the job waits, after arming the button wait for a mark, for the
#: helper's own "press_armed" answer before the button is offered on the page. The helper opens
#: the i1Pro 2 before it listens (chromiq_presswait.c: press_armed only from its loop, after
#: press_wait_ready): measured 1.02 s on the table owner's machine (22 Nov 2026); four times
#: that. Without the answer the page asks for the panel's Aimed (the button is not listening);
#: the next mark arms and checks again.
BUTTON_ARMED_WAIT_S = 4.0
#: why the button is not offered although a button wait was started for these aims: the page
#: then says plainly to press Aimed (M-I1IO-DRIVE-AIM-BUTTON-NOT-NOW)
BUTTON_NOT_LISTENING = "button_not_listening"
BUTTON_IGNORED = "button_press_ignored"
#: final fix round, S-2: the button wait has not let go of the i1Pro 2 within
#: BUTTON_CLOSE_WAIT_S: no reader is opened (refused truthfully, nothing moves)
BUTTON_WAIT_HOLDS = "button_wait_still_holds_the_instrument"
#: review 8, S-1: the steps that move the arm (the homing is the way back and never refused
#: for a stop); a stop pressed between steps or at a question ends them before their next move
MOVING_STEPS = ("park", "align", "creep", "read_row", "start_up")
STOPPED_BEFORE_THE_NEXT_MOVE = "stopped_before_the_next_move"

#: second review of 4.3.119, S2-A: answers nothing moves for, but which decide something: they reach
#: the step also when Stop was pressed while the question was open (the Stop is used up as the step
#: ends). Until 4.3.118 the Stop took their place: after "End this step" at a failed row the aims
#: were not given up, and the rows on them that no check had judged were kept
ANSWERS_A_STOP_LEAVES = frozenset({
    (Confirm.ROW_FAILED, "stop"), (Confirm.ROW_FAILED_STRIP, "stop"),
    (Confirm.ROW_FAILED, "skip"), (Confirm.ROW_FAILED_STRIP, "skip"),
    (Confirm.ROW_IDENTITY, "stop"), (Confirm.ARM_FELT, "holds"), (Confirm.ARM_FELT, "not sure"),
    (Confirm.START_UP, "i1profiler")})
#: review 8, B-1: the refusal of every step but the homing once the session has ended (saved,
#: discarded, or "nothing read"); the detail names how it ended
SESSION_ENDED = "session_ended"
#: the facts READY_TO_OPEN stands for (the later window may ask them as separate ticks; the
#: answer "yes" means every one of them is confirmed)
READY_TO_OPEN_ITEMS = ("arm_at_its_resting_place", "nothing_on_the_bed_but_the_sheet")

#: B' (the owner's ruling on the review of step 6): no question after every step; the person
#: can report a problem AT ANY TIME instead (the window's always-visible Stop / "Something is
#: wrong" control): report_problem(kind) with one of these
PROBLEM_STOP_NOW = "stop now"
PROBLEM_SOMETHING_WRONG = "something looked or sounded wrong"
PROBLEM_KINDS = (PROBLEM_STOP_NOW, PROBLEM_SOMETHING_WRONG)
#: the person's own words (the owner: "the window could offer to enter what went wrong"):
#: at most this many characters; longer is cut with NOTE_CUT_MARK
NOTE_MAX_CHARS = 2000
NOTE_CUT_MARK = " [cut: the note was longer]"


#: a strip row refused because it does not lie in its place: by its edges (placement.py) or by
#: its colours (identity.py). Both count for "the rest of the page patch by patch", both are read
#: again at ChromIQ's own speed, neither leaves a lamp pass behind
PLACE_REASONS = (stp.PLACEMENT_REASON, idn.REASON_STRIP)
#: while a row's values stand on the disk and are nobody's yet (it is being judged, or the person
#: is asked about it) this file stands beside them; its end is the row's record. A START that
#: finds one without a record removes the values (`remove_unjudged_leftovers`): a killed app
#: leaves nothing of such a row
JUDGING_SUFFIX = ".judging"
#: 4.3.120: while a refused row leaves rows of the sitting unconfirmed (:meth:`TableJob.rows_unsure`)
#: this file names them. A START that finds one of a sitting nobody ended (a killed app) treats them
#: as that sitting's ending would have: emptied, and the page that offers the sitting names them
UNSURE_ROWS = "rows_not_confirmed.json"
#: 4.3.69 (item 77): the helper's pairing refusals. The two passes of the row do not fit each other,
#: and nothing tells which of them is wrong: a lamp that fades during its pass is refused here as
#: often as a UV pass that fails (on the owner's 52 recorded dual rows: a lamp at half its light
#: from the middle of the row, refused 50 times, its pass kept as M0 50 times, up to 15.9 dE00).
#: So a row refused by the pairing keeps NOTHING, its lamp pass included; the person reads it again
#: as after any failed row. No right row on record was ever refused by the pairing (44 of 44).
PAIRING_REASONS = ("uv_pass_wrong_strip", "uv_pass_no_uv_light")
#: item 80b (2026-11-29, Preferences > Beta, "If a row cannot be read as a strip, read it patch by
#: patch by itself", off by default): the reasons a STRIP row may be read patch by patch BY ITSELF,
#: once. Every one is a refusal of the row's READINGS, given only after the scan move ran and both
#: its arrivals were confirmed, so the table and the instrument stand exactly as after a strip row
#: that was read (the arm held at the row end, the done answer in, the strip reader closed): the
#: state from which a row planned patch by patch follows today without any question. Never one
#: that hints at a hand, the sheet or the hardware (the row identity and page checks, anything
#: before or during the move, an instrument that delivered nothing), and never a dual row that
#: kept its lamp pass as M0 (the coordinator's decision 3: asked as today)
AUTO_PATCH_REASONS = frozenset((
    stp.PLACEMENT_REASON, "strip_fewer_readings_than_planned", "strip_patch_not_on_one_colour",
    "strip_patch_too_few_readings", "strip_patch_implausible",
    "strip_patches_outside_the_readings", "strip_patch_count_differs",
    "strip_readings_unreadable", "uv_pass_wrong_strip"))
# Not "uv_pass_failed_clean", which the design listed: that UV pass did not end with its arrivals
# confirmed, and the row keeps its lamp pass as M0, which decision 3 leaves to the question. Not
# "uv_pass_no_uv_light" either (the coordinator, 29 Nov, after the safety review L-1): it can
# point at the instrument's UV LED, so it asks as in 4.3.73. A dual row whose readings FILE is
# missing (also "strip_readings_unreadable") asks too: see ``_strip_readings_missing``
#: 4.3.122: why a row is read patch by patch with an instrument whose whole rows are on trial
#: (TableJob._row_on_trial): the first row of a sitting; two whole rows in a row that could not be
#: used; its lamp did not start the scan move once; no whole rows prepared for its clock
ROWS_FIRST_ROW = "rows_trial_first_row"
ROWS_NOT_CONFIRMED = "rows_trial_not_confirmed"
ROWS_LAMP = "rows_trial_lamp"
ROWS_NOT_PREPARED = "rows_trial_not_prepared"
ROWS_ODD = "rows_trial_odd"             # a whole row did not end as recorded, not for the lamp
#: more than one scan move since the last confirmed row did not come to its end as recorded, for
#: whatever reason: remembered like the lamp, with the same way back
ROWS_TWICE = "rows_trial_twice"
ROW_TRIAL_MISSES = 2
ROW_TRIAL_ENDS = 2
#: raised when a build tries whole rows in another way: what an older build remembered then no
#: longer counts
ROW_TRIAL_WAY = 1
#: the mark of a row read patch by patch by itself in ``strip_fallbacks`` (then its reason)
AUTO_PATCH_MARK = "strip_refused:"
#: safety review 81c, F2: the reason a row read on the present aims is emptied when the step ends
#: after a failed row before any passing page check judged it (it is read again after new aims)
UNVOUCHED = "not_vouched_for_by_the_page_check"
#: 4.3.95 (option A, Basti 2026-12-05): why a row is KEPT at that End although no page check
#: vouched for it: the page blend check cannot judge this chart, and the row passed its own row
#: identity check (said in the detailed table log)
KEPT_UNJUDGED = "kept_the_page_check_cannot_judge_this_chart"
#: 4.3.95 (KEEPROWS95 safety review, B1): the failed-row reasons that say NOTHING about where the
#: sheet lies; only after one of them does option A keep rows at End this step. An ALLOW list on
#: purpose: any other reason, also one added later, empties the rows as before (F2). 4.3.120: every
#: reason is decided in one table, :mod:`refusals`
KEEP_ROWS_AFTER = frozenset(r for r, (kind, _why) in rf.REASONS.items() if kind == rf.OTHER)


def _files_in(folder) -> "set[Path]":
    try:
        return {p for p in Path(folder).iterdir() if p.is_file()}
    except OSError:
        return set()


def _set_aside(files, more, log=None) -> "list[tuple[Path, bytes]]":
    """The files taken into memory and off the disk, while the person is asked whether the right
    sheet lies there: whatever ends the app now leaves nothing of the row. A file that cannot be
    taken off the disk (held by another program, Windows) is emptied, and said (*log*)."""
    out = []
    for f in list(files) + list(more):
        f = Path(f)
        try:
            data = f.read_bytes()
        except OSError:
            continue
        out.append((f, data))
        try:
            f.unlink()
        except OSError as exc:
            try:
                f.write_bytes(b"")
                what = "emptied instead"
            except OSError:
                what = "left where it is until the row is settled"
            if log is not None:
                log("DATA", f"{f.name} could not be taken off the disk "
                            f"({type(exc).__name__}): {what}")
    return out


def _bring_back(files) -> None:
    for f, data in files:
        tmp = f.with_name(f.name + ".part")
        tmp.write_bytes(data)
        os.replace(tmp, f)


def _value_files(folder: Path, name: str, rec: "dict | None" = None) -> "list[Path]":
    """Every file of the attempt *name* in its row folder that holds a patch's values: the row
    file, the M1 / M2 files, the cut's copies of the values and what the second pass is worked
    out from. The raw readings (``.readings.csv``, ``.spec.csv``, ``.raw``) are not among them:
    they stay in the diagnostics, named as refused."""
    folder = Path(folder)
    out = [folder / f"{name}{e}" for e in (".ti3", ".cut.ti3", "_uv.cut.ti3", ".dual_in.txt",
                                           ".dual_out.txt", ".lamp_only_cut.json")]
    out += sorted(folder.glob(f"{name}.strip*.ti3")) + sorted(folder.glob(f"{name}.*.part"))
    if rec:
        if rec.get("reader_ti3"):
            out.append(folder / str(rec["reader_ti3"]))
        cond = rec.get("conditions")
        out += [folder / str(v) for v in (cond.values() if isinstance(cond, dict) else ())]
    return list(dict.fromkeys(out))


def _unlink(files) -> int:
    n = 0
    for f in files:
        try:
            Path(f).unlink()
            n += 1
        except OSError:
            pass
    return n


def _readings_refused(folder: Path, name: str, reason: str) -> None:
    """The raw readings of an attempt stay, named as refused."""
    import csv
    import io
    f = Path(folder) / f"{name}.readings.csv"
    try:
        rows = list(csv.reader(io.StringIO(f.read_text(encoding="utf-8"))))
        p, w = rows[0].index("plausible"), rows[0].index("why")
        for r in rows[1:]:
            r[p], r[w] = "False", reason
        buf = io.StringIO()
        csv.writer(buf).writerows(rows)
        f.write_text(buf.getvalue(), encoding="utf-8")
    except (OSError, ValueError, IndexError):
        pass


def empty_row_records(folder, page: int, row: int, reason: str, log=None) -> "list[str]":
    """What the recorded attempts of row *row* of page *page* (1-based) in the sitting *folder*
    kept: the records emptied, their files of values and M1 / M2 removed, their raw readings
    named as refused. Returns the locations that were kept; never raises."""
    kept: "list[str]" = []
    for f, old in ms.row_records([folder]):
        if (old.get("page"), old.get("row")) != (page, row):
            continue
        old.pop("_session", None)
        name = str(old.get("name") or f.name[:-len(ms.ROW_RECORD_SUFFIX)])
        locs = [str(a.get("loc", "")) for a in old.get("accepted") or []]
        kept += [q for q in locs if q not in kept]
        _unlink(_value_files(f.parent, name, old))
        # (the row folder is this row's alone: one step reads one row)
        _unlink(_files_in(f.parent / "conditions"))
        for r in old.get("failed") or []:
            r.pop("xyz", None)
        old.update(accepted=[], reader_ti3=None, conditions=None, dropped_later=reason)
        if locs:
            old["refused_readings"] = len(locs)
        old.pop("m0_only", None)
        try:
            f.write_text(json.dumps(old, indent=1, default=str), encoding="utf-8")
        except OSError:
            if log is not None:
                log("DATA", f"{name}: its record could not be rewritten; its files of values "
                            "are gone")
        _readings_refused(f.parent, name, reason)
        if locs and log is not None:
            log("DATA", f"{name}: {len(locs)} readings of an earlier attempt of row {row} are "
                        f"dropped with it ({reason})")
    return kept


def read_unsure_rows(sdir) -> dict:
    """What UNSURE_ROWS of the sitting *sdir* says ({} without one): ``rows`` and ``refused``
    ([[page, row], ...], 1-based), ``not_kept`` once a START emptied them, ``told`` once said. A
    row the sitting never had is left out. ``{"damaged": True}``: there is one, and it cannot be
    read."""
    f = Path(sdir) / UNSURE_ROWS
    try:
        doc = json.loads(f.read_text(encoding="utf-8"))
        doc["rows"] = [[int(p), int(r)] for p, r in doc["rows"]]
        doc["refused"] = [[int(p), int(r)] for p, r in doc["refused"]]
        if not doc["rows"] or not doc["refused"]:
            raise ValueError("it names no row")
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {"damaged": True}
    known = {(rec.get("page"), rec.get("row")) for _f, rec in ms.row_records([sdir])}
    doc["rows"] = [r for r in doc["rows"] if tuple(r) in known]
    return doc


def drop_unsure_leftovers(session_dirs) -> "list[str]":
    """The rows a killed app left unconfirmed (UNSURE_ROWS): emptied as at the ending, once.
    Returns them as ``<sitting>/page P row R``; never raises."""
    gone = []
    for sdir in map(Path, session_dirs):
        doc = read_unsure_rows(sdir)
        if not doc or doc.get("damaged") or doc.get("not_kept") or (sdir / ms.SESSION_RESULT).is_file() \
                or (sdir / ms.DISCARDED).is_file():
            continue
        for page, row in doc["rows"]:
            empty_row_records(sdir, page, row, UNVOUCHED)
            gone.append(f"{sdir.name}/page {page} row {row}")
        try:
            se.write_json_now(sdir / UNSURE_ROWS, dict(doc, not_kept=True))
        except OSError:
            pass
    return gone


def remove_unjudged_leftovers(session_dirs) -> "list[str]":
    """The values a killed app left of rows nobody had judged or answered about (a JUDGING file
    without the row's record): removed, the raw readings kept. Returns what was removed, as
    ``<sitting>/<row folder>/<name>``; never raises."""
    gone = []
    for sdir in session_dirs:
        try:
            found = sorted(Path(sdir).glob("*/*" + JUDGING_SUFFIX))
        except OSError:
            continue
        for m in found:
            name, folder = m.name[:-len(JUDGING_SUFFIX)], m.parent
            if not (folder / f"{name}{ms.ROW_RECORD_SUFFIX}").is_file():
                try:
                    doc = json.loads(m.read_text(encoding="utf-8"))
                    before, asked = set(doc["conditions_before"]), doc.get("asked")
                except (OSError, ValueError, KeyError, TypeError, AttributeError):
                    before, asked = set(), None
                _unlink(_value_files(folder, name))
                _unlink([f for f in _files_in(folder / "conditions") if f.name not in before])
                if asked:
                    # ended at the question without an answer: as if the person had said no
                    empty_row_records(sdir, int(asked[0]), int(asked[1]), idn.REASON_ENDED)
                gone.append(f"{Path(sdir).name}/{folder.name}/{name}")
            _unlink([m])
    return gone


def _strip_of(loc: str) -> str:
    """The strip's own label in a patch location ("C7" is in strip C; a chart whose patches have
    the letters and its strips the numbers names them the other way round: "7C" is in strip 7)."""
    loc = str(loc)
    if re.fullmatch(r"[0-9]+[A-Za-z]+", loc):
        return loc.rstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz")
    return loc.rstrip("0123456789") or loc


#: 4.3.118: the folder (inside a step's block folder) of the check rows of the aiming points used
#: again: one level deeper than the row records measurement.row_records assembles, so nothing in
#: it can ever reach the measurement
AIMS_CHECK_DIR = "aims_check"


def _xyz_by_loc(path) -> "dict[str, tuple[float, float, float]]":
    """{location: (X, Y, Z)} of a measurement file ({} when it has no XYZ)."""
    fields, rows, _t = ms._rows_by_loc(Path(path))
    if not all(k in fields for k in ("XYZ_X", "XYZ_Y", "XYZ_Z")):
        return {}
    ix = [fields.index(k) for k in ("XYZ_X", "XYZ_Y", "XYZ_Z")]
    return {loc: tuple(float(row[i]) for i in ix) for loc, row in rows.items()}


def clean_note(note) -> str:
    """A person's free text, made safe for the log and the JSON: control characters (newlines,
    tabs, escapes) become spaces, runs of spaces one, at most NOTE_MAX_CHARS kept. The scrub of
    paths, names and hex runs follows in the diagnostics, as for every line."""
    if note is None:
        return ""
    text = "".join(ch if ch.isprintable() else " " for ch in str(note))
    text = " ".join(text.split())
    if len(text) > NOTE_MAX_CHARS:
        text = text[:NOTE_MAX_CHARS] + NOTE_CUT_MARK
    return text


#: final fix round, M-1 (review 13: "a hand can be on the bed or the arm at EVERY question"): after
#: ANY answered question the next motor move waits for the hands-off confirmation. These
#: answers ARE that confirmation, because the page that asks them says "take your hands away
#: from the table and the arm" and names the move that follows (the window's texts); every
#: other answer, the job's and the window's own questions alike, makes the next move ask GO
#: first. The table module refuses a movement line while one is owed (a bug guard).
HANDS_OFF_ANSWERS = frozenset({(Confirm.GO, "yes"), (Confirm.SHEET_LAID, "yes"),
                               (Confirm.FIRST_VISIT, "yes"), (Confirm.START_UP, "yes"),
                               (Confirm.REPORT_AFTER_STEP, "as described"),
                               # 4.3.50: "Go forward carefully, my hands are away" (its page
                               # asks the hands away and names the careful steps that follow)
                               (Confirm.FRONT_CHOICE, "go on")})
#: the window's own questions whose answer is the hands-off confirmation (same rule). 4.3.50:
#: none (the mark-3 check, the only one, is gone)
HANDS_OFF_WINDOW_ANSWERS: "frozenset[tuple[str, str]]" = frozenset()
#: every movement the guard refused (a bug in the job: the tests fail on any entry)
HANDS_OFF_BREACHES: "list[str]" = []


# ---- 4.3.52: "Guided, step by step measurement" OFF (design3 F2/F3; FOR THE SAFETY REVIEW) ----
# The owner, 2026-11-19 (W8): with the guidance off "the measurement shall be automatic ... so
# the first measurement goes through smooth without interruptions". The POLICY lives here, in
# the job: the window has no way to answer a question by itself. With ``guided`` False the job
# does not yield the questions below; it records the answer itself (an ANSWER line that says so,
# and :attr:`TableJob.auto_answers` for the app log) and goes on. Every other question is asked
# exactly as in the guided mode. The wire is the same as a guided measurement answered with the
# same answers (tests/i1io_table/test_4352_guidance_off.py, T7).

#: THE COUNTDOWN. Decided by us, not by the owner (he said "without interruptions"); 0 removes
#: every countdown page; the step still clears the hands-off guard. 4.3.53: it runs only where hands
#: were last on the table or the arm (the START, a sheet laid, the aims: TableJob._countdown),
#: not before the homing at the end of a page. With the guidance off it
#: stands where the hands-off question (GO) stood: the job waits this long on the table's
#: clock, in COUNTDOWN_SLICE_S slices, sending nothing, and Stop ends it before any line.
UNGUIDED_COUNTDOWN_S = 3.0
COUNTDOWN_SLICE_S = 0.1
#: the questions the job answers itself when the guidance is off, and with which answer
BY_SETTING = {Confirm.READY_TO_OPEN: "yes", Confirm.SHEET_LAID: "yes",
              Confirm.FRONT_CHOICE: "go on", Confirm.FIRST_VISIT: "yes",
              # only when consent page v4 (which lists these facts) was given
              Confirm.READER_CONSENT: "yes",
              # only when every patch of the chart was read
              Confirm.END: "save"}
#: the questions a countdown replaces (not the homing offers after a stop or at a START, and
#: not the homing of an ending that is not a complete, saved measurement: those stay)
COUNTDOWN_INSTEAD = frozenset({Confirm.GO, Confirm.START_UP})
#: the questions that are not asked at all (nothing answers them: the code does not ask)
SKIPPED = frozenset({Confirm.ARM_FELT, Confirm.REPORT_AFTER_STEP})
#: by-setting answers whose guided answer was the hands-off confirmation: the countdown takes
#: its place before the next movement (the sheet laid, the front steps)
COUNTDOWN_AFTER = frozenset({Confirm.SHEET_LAID, Confirm.FRONT_CHOICE})
#: 4.3.52 fix round (safety review S-3): the questions that are ASKED in both modes, always
#: (faults, the person's aim, physical handling, the one arm question after power-on, a failed
#: row). Every Confirm kind is in exactly one of BY_SETTING, COUNTDOWN_INSTEAD, SKIPPED and
#: ALWAYS_ASKED (tests/i1io_table/test_4352_fix_round.py): a new kind must be given its fate
#: here before any test passes
ALWAYS_ASKED = frozenset({Confirm.AIMED, Confirm.MARKER, Confirm.CAL_PLACE,
                          Confirm.CAL_OWN_TILE, Confirm.CAL_RESEAT, Confirm.ROW_FAILED,
                          Confirm.ROW_FAILED_STRIP, Confirm.ROW_IDENTITY})
#: 4.3.52 (the owner's ruling of 2026-11-20): a just-switched-on table gets its recorded
#: start-up wherever the arm is, so the question "is the arm at its resting place?" no longer
#: changes what is sent and is not asked. True brings back 4.3.48-4.3.52's gate: the unguided
#: page M-I1IO-DRIVE-START-UP-ARM, and "the arm is out" (at the ready question or on that page)
#: sending nothing.
START_UP_ASKS_ABOUT_THE_ARM = False
#: the consent page version that lists the reader's facts (M-I1IO-DRIVE-CONSENT-GUIDANCE)
CONSENT_WITH_READER_FACTS = 4
#: the message id of each question a person would have seen (the app log names it)
QUESTION_ID = {Confirm.READY_TO_OPEN: "M-I1IO-DRIVE-READY",
               Confirm.SHEET_LAID: "M-I1IO-DRIVE-SHEET-LAID",
               Confirm.FRONT_CHOICE: "M-I1IO-DRIVE-FRONT",
               Confirm.FIRST_VISIT: "M-I1IO-DRIVE-FIRST-VISIT",
               Confirm.READER_CONSENT: "M-I1IO-DRIVE-READER-CONSENT",
               Confirm.END: "M-I1IO-DRIVE-END", Confirm.GO: "M-I1IO-DRIVE-GO",
               Confirm.ARM_FELT: "M-I1IO-DRIVE-ARM-FELT",
               Confirm.REPORT_AFTER_STEP: "M-I1IO-DRIVE-AFTER-STEP"}
#: the stop id of an automatic answer the job refused to give (a bug guard: the sitting ends)
AUTO_ANSWER_REFUSED = "automatic_answer_refused"
#: 4.3.52 fix round (safety review MUST-1): what turns the REST OF A SITTING guided although the
#: guidance is off (TableJob.guided_now): the person's Stop, a problem reported, the person's
#: end of the sitting, "only the homing from now on", a creep that stopped short, and any step
#: that ended on a fault (a refusal, a doubt, a stop: TableJob._from_exception)
TURNS_GUIDED = ("stop_pressed", "problems", "stopped_by_person", "only_home", "creep_stopped",
                "fault")


@dataclass(frozen=True)
class Countdown:
    """A job step with the guidance off: the arm moves after *seconds*; nothing is asked."""
    seconds: float
    detail: dict = field(default_factory=dict)


class AutoAnswerRefused(Exception):
    """The job was about to answer a question that is not on BY_SETTING (a bug guard)."""

#: the tester's names for the answers in a result block (the analysis script reads them)
BLOCK_LABEL = {Confirm.FRONT_CHOICE: "front part",
               Confirm.FIRST_VISIT: "first visit", Confirm.SHEET_LAID: "on the table"}


class WayBack:
    """Which way back applies (the later window words each; part C's where_text order)."""
    NONE = "none"                                   # nothing was moved, or at rest and held
    HOME_OFFERED = "home_offered"                   # out on the table, known: the homing step
    #: where the arm stands is known or not, but this job sends nothing more: End measurement,
    #: then START MEASUREMENT again (2026-11-21: a START now brings the arm home and ends an
    #: aiming mode left on, as i1Profiler does; until then this was "open i1Profiler once")
    END_THEN_START_AGAIN = "end_then_start_again"
    SWITCH_OFF_UNFINISHED = "switch_off_unfinished"     # a movement never reported finished
    SWITCH_OFF_PENDING = "switch_off_pending"       # a strip move may still wait for the lamp
    LINK_LOST_REPLUG = "link_lost_replug"           # lost link, nothing waiting
    LINK_LOST_SWITCH_OFF_FIRST = "link_lost_switch_off_first"   # lost link, something may wait
    #: 4.3.48: this job stopped sending, but at a place check the table answered cleanly, with
    #: the arm held where recorded homings start: ChromIQ may bring it home itself after a
    #: hands-off GO (``home_after_stop``), once; otherwise the old way (open i1Profiler once)
    HOME_AFTER_STOP = "home_after_stop"
    COLD_NOT_STARTED = "cold_not_started"           # a just-switched-on table, start-up not sent
    COLD_WAY_OUT = "cold_way_out"                   # the start-up was sent and did not finish
    #: 2026-11-21: the opening found the aiming mode left on by an earlier ending; ChromIQ may
    #: bring the arm home and end the mode itself (repair_at_start), after the hands-off question
    REPAIR_AT_START = "repair_at_start"


@dataclass(frozen=True)
class TableState:
    """The TRUE state, from what the table last answered."""
    table: "str | None"                     # cold / warm / homed / free_out / b_done / ...
    last_read: "tuple[int, int] | None"
    last_read_t: "float | None"
    position_now: "tuple[int, int] | None"  # read after the last movement (None: not read)
    at_rest: bool
    arm_free: "bool | None"
    mode_on: bool
    movement_may_be_unfinished: bool
    strip_move_may_be_pending: bool
    link_lost: bool
    sending_closed: bool
    lines_sent: int
    moves_sent: int
    front_y: "int | None"
    only_homing: bool
    stopped_by_person: bool = False


@dataclass(frozen=True)
class StepResult:
    step: str
    kind: str
    reason: str = ""
    state: "TableState | None" = None
    way_back: str = WayBack.NONE
    confirm: "str | None" = None
    choices: "tuple[str, ...]" = ()
    detail: dict = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.kind == Kind.OK


@dataclass(frozen=True)
class Ask:
    kind: str
    detail: dict = field(default_factory=dict)


class StageFailed(Exception):
    """A clean failure: nothing pending, the arm read where it stands (or never moved)."""

    def __init__(self, reason: str, **detail):
        super().__init__(reason)
        self.reason, self.detail = reason, detail


class _ArrivedBeside(StageFailed):
    """4.3.47 fix2 (safety review, suspect 4): a finished computed move whose arm read, twice,
    0.3 s apart, beside its target by more than the arrival tolerance (5 units) but within
    ARRIVAL_BESIDE_UNITS (1 mm). Nothing is pending (the move ended with status 0 inside its
    time window) and nothing more is sent in the step: a clean failure the person can answer
    (read the row again), never a reading taken there."""


class _MovedWhileAsked(Exception):
    """4.3.57 (item 21): right before a START homing the held arm read further from where it
    was found than its own creep explains (``tbl.HELD_ARM_MOVED_UNITS``). Only s0 and p0 were
    sent; nothing moved. The caller asks the hands-off question again with the new reading
    (``MOVED_ASK_AGAIN_MAX`` times, then the old doubt)."""

    def __init__(self, found, now):
        super().__init__(f"before the homing the held arm reads {now}, not {found}, where "
                         f"ChromIQ found it")
        self.found, self.now = found, now


class _LeftTheRestPlace(Exception):
    """A homing that a countdown allowed (an arm at its resting place) read it elsewhere right
    before: only s0 and p0 were sent, nothing moved. The caller asks."""

    def __init__(self, now):
        super().__init__(f"the arm left its resting place during the countdown: it reads {now}")
        self.now = now


#: 4.3.57 (item 21): how often the hands-off question before a START homing is asked again
#: after the held arm moved while it waited; an arm that keeps moving between questions is not
#: at rest by itself (a STATE: something holds or pushes it), and the homing is not sent
MOVED_ASK_AGAIN_MAX = 2


class PersonStopped(Exception):
    """The person chose not to go on (a clean stop; the sitting goes on)."""

    def __init__(self, reason: str, **detail):
        super().__init__(reason)
        self.reason, self.detail = reason, detail


#: 4.3.53 fix round (inventory B15): the f4 status checks after the aims: i1Profiler sends
#: two (the speed audit's D9, R12); tester 0.6.0 and ChromIQ until 4.3.52 sent four. The
#: wire-identity tests against tester 0.6.0 hold the old 4.
F4_AFTER_AIMS = 2
#: part C's per-stage runs, per page (the tester's max_runs per sitting, then per sheet laid).
#: 4.3.53 fix round (inventory D8): NOT A LIMIT ANY MORE (nothing refuses a run by this count);
#: each run beyond the first adds its own lines to the caps (TableJob.RUN_GRANT). Kept for the
#: tests' copy of tester 0.6.0 only.
MAX_RUNS = {"park": 8, "d1": 5, "dz": 3, "f": 8, "c1": 3, "c2": 3}
#: the steps and the tester's stage key each writes its result block under (4.3.50: no "d2")
STAGE_KEY = {"park": "park", "align": "d1", "creep": "dz", "home": "f",
             "home_after_stop": "f", "repair_at_start": "f",
             "calibrate": "c1", "read_tile": "c2", "read_row": "row"}
#: the step caps the tester used for its own stages (lines, movements)
DZ_CAPS = cp.CREEP
D1_CAPS = (8, 0)

# The recorded part B steps part C uses, each allowed from the states part C leaves (C_HOME:
# the homing only from "warm", "homed", "b_done": the needs-conditions before homing).
_B = {s.key: s for s in tbl.B_STEPS}
C_HOME = replace(_B["b_home"], needs=("warm", "homed", "b_done"))
C_ALIGN = _B["b_align"]

#: which Doubt reasons (the table module's words) get which stop id; the first match wins
_DOUBT_IDS = (
    (tbl.LINK_FAILED, "link_lost"),
    ("no answer to", "table_did_not_answer"),
    ("the table refused", "table_refused_a_line"),
    ("the program reached its limit of lines", "session_line_cap"),
    ("the program reached its limit of movements", "session_movement_cap"),
    ("the step '", "step_cap"),
    ("not sending: ", "sending_closed"),
    ("the table answered a0 with", "table_state_unknown"),
    # 1 Dec 2026 (the owner's ruling: a table is never refused for not being the recorded one):
    # a1 refuses only an answer that is no i1iO 2 table's, whatever its firmware; k2 only an
    # answer no i1iO 2 has given (session_table.KNOWN_K2)
    ("the table answered a1 with", "not_an_i1io2_table"),
    ("the table answered k2 with", "table_describes_itself_differently"),
    # 1 Dec 2026 (safety review): the opening's other self-description checks, before anything
    # moves, get the same plain sentence instead of "could not do this step" (the memory block
    # is never quoted: it holds the serial field)
    ("answer to a1 has", "not_an_i1io2_table"),
    ("answer to k2 has", "table_describes_itself_differently"),
    # 1 Dec 2026: any well-formed k2 is accepted; a malformed one (not hex) still stops, with
    # the same plain sentence
    ("malformed answer to k2", "table_describes_itself_differently"),
    ("answer to u8 has", "table_describes_itself_differently"),
    ("the table's memory block does not start as recorded", "table_describes_itself_differently"),
    ("f4 answered", "mode_flag_unexpected"),
    ("the table sent something nobody asked for", "table_sent_unasked"),
    ("the table keeps sending", "table_sent_unasked"),
    ("the start-up", "start_up_out_of_order"),
    ("the free arm was not inside", "free_arm_not_in_box"),
    ("after m1", "arm_not_where_m1_puts_it"),
    # 4.3.47: the freed arm shifted further than settling explains (RELEASE_SETTLE_UNITS)
    ("the free arm at the alignment start", "free_arm_moved_at_the_alignment_start"),
    ("a scan move may be pending", "strip_move_may_be_pending"),
    # 4.3.50 (table re-review, MUST-A): the held arm read elsewhere right before a homing
    ("before the homing the held arm reads", "arm_moved_before_homing"),
    # 2026-11-21: a free arm (or one whose state is not known) moved before the way home
    ("before the way home the arm reads", "arm_moved_before_homing"),
)


def doubt_id(reason: str) -> str:
    for prefix, rid in _DOUBT_IDS:
        if reason.startswith(prefix) or (prefix in ("the step '",) and prefix in reason):
            return rid
    if " took " in reason and "outside" in reason:
        return "movement_outside_time_window"
    if "the arm reports" in reason or "the arm reads" in reason:
        return "arm_not_where_expected"
    if "status" in reason:
        return "table_answered_a_status"
    return "table_answer_unexpected"


_MODE_FLAG_RE = re.compile(r"f4 answered (\S*) where the recordings show (.+?) here")


_A0_RE = re.compile(r"the table answered a0 with ([0-9A-Fa-f]+)")
#: 1 Dec 2026: the a1 / k2 answer in a model refusal
_MODEL_ANSWER_RE = re.compile(r"the table answered (?:a1|k2) with ([0-9A-Fa-f]+)")


def mode_flag_detail(reason: str, step: str) -> dict:
    """Safety review 448, SHOULD-2: what the table answered about its hand-alignment mode (f4),
    what the recordings show at that point, and whether it was the opening, so the window can
    say the one sentence that is true for this case (mode on at an opening, mode on where the
    motors should hold the arm, mode off where they should have let it go, an answer no
    recording shows)."""
    m = _MODE_FLAG_RE.search(reason)
    if not m:
        return {}
    return {"mode_answer": m.group(1), "mode_expected": m.group(2),
            "at_opening": step == "open"}


#: AlignmentRefused reasons (geometry's words) -> ids; detail keeps the numbers
_ALIGN_IDS = (
    ("a mark or a position reading is not a finite number", "aims_not_numbers"),
    ("the sheet's three marks lie on one line", "sheet_marks_on_one_line"),
    ("two of the aimed positions are less than 1 cm apart", "aims_not_moved"),
    ("the marks were aimed in another order", "aims_order_or_mirrored"),
    ("the sheet seems to be turned", "sheet_turned"),
    ("marks 1 and 2 are", "aims_distance_1_2"),
    ("marks 2 and 3 are", "aims_distance_2_3"),
    ("the corner at mark 2", "aims_corner_not_square"),
    ("mark 1 must be", "aims_mark_1_not_top_left"),
    ("mark ", "aims_outside_area"),
)


def alignment_id(reason: str) -> str:
    for prefix, rid in _ALIGN_IDS:
        if reason.startswith(prefix):
            return rid
    return "alignment_refused"


def area_id(reason: str) -> str:
    if "lies in front of the area that was aimed at" in reason:
        return "target_beyond_the_aimed_area"
    if "front part of the table further than this sitting has confirmed" in reason:
        return "target_beyond_confirmed_front"
    if "swept" in reason or "rectangle" in reason:
        return "path_leaves_area"
    if "outside the aimed marks" in reason:
        return "target_off_sheet"
    return "target_outside_area"


#: S-7: the wait before an arrival that read outside the tolerance is read once more
ARRIVAL_RECHECK_S = 0.3
#: 4.3.47 fix2 (safety review, suspect 4): i1Profiler's own arrivals on the volunteer's table
#: reach 5 units (dy -5 of 48, 17 Nov), the edge of the tolerance. An arrival read twice beside
#: the target by 6..10 units (at most 1 mm) after a move that ended normally stops the step
#: CLEANLY (the row is read again by the person's choice, from a fresh reading), instead of
#: ending the measurement; beyond 1 mm it stays a doubt (nothing more is sent), as before.
ARRIVAL_BESIDE_UNITS = 10


def _near(p, q, d=5) -> bool:
    return p is not None and abs(p[0] - q[0]) <= d and abs(p[1] - q[1]) <= d


def in_back_strip(p) -> bool:
    """4.3.52: the ONE place a homing of a HELD arm is never sent from, on physical grounds:
    the strip behind the measuring area (Y below AREA_RAW's back edge) away from the home line
    (START_GUARD's X band, about 1.2 mm either side of the resting place). The head stands there
    beside the holder of the table's white tile, and the vendor's software did not home from
    there either: from (1058, 317) i1Profiler first drove the arm out to Y 1202 and then sent its
    homing (12 Nov, R1 84.137-87.448). geometry.check_move_from_reading keeps every computed move
    from starting in the same strip."""
    return geo.in_back_strip(p)


def homing_starts_here(p, arm_free, cap_y=None) -> bool:  # noqa: ARG001 - cap_y: unused
    """Where ChromIQ sends the table's homing from.

    4.3.52 (the project owner, 2026-11-20: "do you really think it matters for i1profiler or the
    table how far out the arm is whether the app brings it to home or not? what else should it
    do if it is not in the place where it is expected?"): a HELD arm (the motors hold it, the
    aiming mode is off or ChromIQ's own) is brought home from WHEREVER it stands, as the vendor's
    software does: i1Profiler sends the same homing at its start with the arm at rest and 76 mm
    out without deciding anything from the place (the owner's start-up capture, 19 Nov 2026), and
    its recorded homings at the end of a job start from many places over the bed. The one
    exception is physical: the back strip beside the white tile's holder (``in_back_strip``).
    Nothing else is refused for WHERE the arm is: not the front zone, not the right-hand side,
    not the alignment start, and no move back first (the "way back" of 4.3.49 to 4.3.51 was our
    own invention; i1Profiler homes directly).

    4.3.53 fix round 2 (the re-review's ruling on next_release item 3; the owner: "if the app only
    tells the table to move the arm to home position then this should always be safe no matter
    in which position it is if the table works out the movement itself"): a FREE arm (the aiming
    mode on, the motors let go) is homed from the same places. The homing is one line (";i12b"),
    no coordinate, no path: the table finds its own way home, from many recorded places, a free
    arm at (-1351, 2637) among them (R2 261.644). The one recorded homing that went wrong (R1
    272.124, status 3 after 0.43 s, the table answering normally at once) started at (-1434,
    2755), INSIDE the old box AREA_RAW, whose right edge was made from that very reading: the box
    never kept it out. The STATE stays handled: a free arm is read afresh before its homing
    (_end_of_job), and a refused or too short homing is a doubt that closes the sending, with
    the power switch first on the page that follows. The back strip stays out for both."""
    if p is None:
        return False
    # 2026-11-21: from the back strip too, by the vendor's own way out first (geometry.homing_detour)
    return geo.homing_detour(p) is not None


#: 4.3.52: the time window of the table's homing from wherever a held arm stands: near the
#: resting place (START_GUARD) the reviewed home_far window; anywhere else 0.3 s (half the
#: shortest prediction, about 0.6 s from Y 251) to 8.0 s (twice the longest recorded homing of
#: a held arm, 3.9-4.0 s from the right-hand end and the front of the measuring area).
HOMING_WINDOW_FAR = (0.3, 8.0)
HOMING_TIMEOUT_FAR_S = 15.0


def homing_window(p) -> "tuple[tuple[float, float], float]":
    """(window, timeout) of the homing's i1 from the reading *p* (held arm)."""
    if p is not None and tbl.START_GUARD.contains(p):
        return tbl.TIME_WINDOW["home_far"], tbl.MOVE_TIMEOUT["home_far"]
    return HOMING_WINDOW_FAR, HOMING_TIMEOUT_FAR_S


def start_place(p) -> "str | None":
    """The START's name for where the arm was found (the session log, the app log, the tests).
    4.3.52: it decides nothing; only ``in_back_strip`` is a place with its own handling."""
    if p is None:
        return None
    if tbl.REST_GUARD.contains(p):
        return "at_rest"
    if in_back_strip(p):
        return "back_strip"
    return "out"


#: 4.3.48: the stops after which ChromIQ may offer its own homing (``home_after_stop``): the
#: first reason the table module closed the sending with must start with one of these. Each is
#: a PLACE check whose answer the table gave in its recorded form (status 0, the position), with
#: nothing moving and nothing pending, where the arm was simply not where the step expected it:
#: the position read right before the homing a step starts with (HOME_FIRST: START_GUARD),
#: i.e. the arm found out on the table (an earlier stop left it there). NOT on this list, on
#: purpose: a move that did not arrive, a slow move, a homing that failed (a mechanical doubt);
#: any answer not understood, a refusal, no answer, a lost link, the caps (the table's state is
#: not known); the person's own "Send nothing more" (their word stands for this measurement);
#: i1Profiler started meanwhile.
HOME_AFTER_STOP_REASONS = ("right before the homing: the arm reports ",)


def _rect_contains(r, p) -> bool:
    (a, b) = r
    return (min(a[0], b[0]) <= p[0] <= max(a[0], b[0])
            and min(a[1], b[1]) <= p[1] <= max(a[1], b[1]))


def _beyond_mm(a, b) -> float:
    worst = 0.0
    for p in ((a[0], a[1]), (b[0], b[1]), (a[0], b[1]), (b[0], a[1])):
        if any(box.contains(p) for box in geo.DRIVEN):
            continue
        dmin = min(max(box.xmin - p[0], 0, p[0] - box.xmax) + max(box.ymin - p[1], 0,
                                                                   p[1] - box.ymax)
                   for box in geo.DRIVEN)
        worst = max(worst, dmin / 10.0)
    return worst


def plan_front_y(sheet: dict, page: int, al: geo.Alignment) -> "int | None":
    """4.3.53: the frontmost table Y of every target the page's plan computes (patch centres
    and row run ends, through the alignment), or None when the side file gives none."""
    ys = []
    try:
        for st in sheet["pages"][page]["strips"]:
            for q in st["patches"]:
                ys.append(al.to_table(sc.sheet_table_mm(sheet, q["centre_mm"]))[1])
            for r in st["run_mm"]:
                ys.append(al.to_table(sc.sheet_table_mm(sheet, (st["x_mm"], r)))[1])
    except (KeyError, IndexError, TypeError, ValueError):
        return None
    return max(ys) if ys else None


def page_fit(sheet: dict, page: int, al: geo.Alignment) -> dict:
    """Part C's page check after the aims (nothing moves): which spot targets and which strip
    rows of the page lie inside the area, and how far the sheet reaches into the front zone.
    Numbers only (the tester's words are the later window's)."""
    area = geo.CAP_AREA
    strips = sheet["pages"][page]["strips"]
    spot_pts, run_pts = [], []
    spot_out_rows, rows_out_list = [], []
    spot_out = rows_out = 0
    for k, st in enumerate(strips, 1):
        for q in st["patches"]:
            u = sc.sheet_table_mm(sheet, q["centre_mm"])
            p = al.to_table(u)
            spot_pts.append(p)
            # 4.3.53: the aimed marks' rectangle no longer refuses a patch (both ways of
            # reading: the owner's ruling of 2026-11-20); only the target area does
            if not area.contains(p):
                spot_out += 1
                if k not in spot_out_rows:
                    spot_out_rows.append(k)
        ends = []
        for r in st["run_mm"]:
            p = al.to_table(sc.sheet_table_mm(sheet, (st["x_mm"], r)))
            ends.append(p)
            run_pts.append(p)
        if not all(area.contains(p) for p in ends):
            rows_out += 1
            rows_out_list.append(k)

    def over(pts):
        return {"left": max(p[0] for p in pts) - area.xmax,
                "right": area.xmin - min(p[0] for p in pts),
                "back": area.ymin - min(p[1] for p in pts),
                "front": max(p[1] for p in pts) - area.ymax}
    # 4.3.50: the front need is what the PLAN reads (patch targets, strip runs): never the mark
    # readings, whose check move is gone (on the first real page the marks made the careful
    # steps go 9.5 mm further forward than the frontmost patch row needed)
    inside = [p for p in spot_pts + run_pts if area.contains(p)]
    front_need = max((p[1] for p in inside), default=geo.MEASURING_AREA.ymax)
    front_need = front_need if front_need > geo.MEASURING_AREA.ymax else None
    front_spot = sum(1 for p in spot_pts if area.contains(p) and geo.in_front_zone(p))
    front_rows = sum(1 for st in strips
                     if any(geo.in_front_zone(al.to_table(sc.sheet_table_mm(sheet, (st["x_mm"],
                                                                                    r))))
                            for r in st["run_mm"]))
    return {"spot_outside": spot_out, "spot_total": len(spot_pts), "rows_outside": rows_out,
            "rows_total": len(strips), "over_spot": over(spot_pts), "over_rows": over(run_pts),
            "front_need": front_need, "front_spot": front_spot, "front_rows": front_rows,
            "spot_outside_rows": spot_out_rows, "rows_outside_list": rows_out_list}


def shape_of_options(opts: "sp.ReadOptions") -> dict:
    """What the reader will save with these options (review 9, S-2): chartread's -l saves
    L*a*b* instead of XYZ, -L both, -n no spectral values, -H more spectral bands."""
    return {"xyz": not opts.save_lab, "lab": bool(opts.save_lab or opts.save_lab_and_xyz),
            "spectral": not opts.no_spectral,
            "high_res": bool(opts.high_res and not opts.no_spectral)}


#: review 9, S-2: the options that decide what a reading file holds
FIELD_OPTIONS = ("-l", "-L", "-n", "-H")


CHART_TABLE = "i1iO 2"
CHART_HEAD = "i1Pro 2"


class TableJob:
    """One START on the table. Steps are methods; each returns a StepResult. A step that needs
    a person's confirmation returns ``needs_confirmation``; :meth:`answer` continues it."""

    #: the step tables, read through the instance (4.3.50: the wire-identity tests run a test
    #: copy of tester 0.6.0's D2 on a subclass; the app's job has no such step)
    STAGE_KEY = STAGE_KEY
    MOVING_STEPS = MOVING_STEPS
    MAX_RUNS = MAX_RUNS

    def __init__(self, sheet: dict, page: int = 0, *, run=None, stamp: "str | None" = None,
                 folder: "Path | None" = None, open_transport=None, preflight=None,
                 other_program=None, guided: bool = True,
                 ask_after_each_step: "bool | None" = None, reader_factory=None,
                 helper_check=None, instrument_check=None, chart_ti2=None,
                 app_marker_place: "tuple[Path, str] | None" = None, press_factory=None,
                 scan_factory=None, latency_guard=None, stored_tile_white: bool = False,
                 reach_store=None, extra_logging: bool = True, consent_version: int = 0,
                 lamp_off_ms: "int | None" = None,
                 lamp_off_i1pro2_ms: "int | None" = None):
        #: True: every question is asked, and the report after each step that moved. False:
        #: the questions on BY_SETTING are answered by the job, a countdown stands where the
        #: hands-off question stood, SKIPPED is not asked (design3 F2/F3). 2026-12-01 (Basti):
        #: the option "Guided, step by step measurement" is gone and the window always builds
        #: False; a sitting still turns guided after trouble (guided_now, TURNS_GUIDED). The
        #: default True stays for the tests and drivers that build a job without the window.
        self.guided = bool(guided)
        #: the tests' own switch for the report after each step with every question still
        #: asked (the quiet mode before 4.3.52, which the app no longer builds): None = the
        #: report follows ``guided``
        self._report_switch = None if ask_after_each_step is None else bool(ask_after_each_step)
        #: 4.3.52: "Keep the table's detailed log" (read once at START)
        self.extra_logging = bool(extra_logging)
        #: 4.3.52: the version of the consent page the person has given (the window passes the
        #: stored value): the reader consent is answered by the setting only from version 4 on
        try:
            self.consent_version = int(consent_version or 0)
        except (TypeError, ValueError):
            self.consent_version = 0
        #: every question the job answered itself in this sitting, for the app log
        #: ({"kind", "answer", "step", "id", "t"}), and every countdown
        self.auto_answers: "list[dict]" = []
        self.countdowns: "list[dict]" = []
        self._end_state_seen: "dict | None" = None
        #: 4.3.52 fix round (safety review MUST-1): why the rest of this sitting is guided
        #: although the guidance is off (a Stop, a problem report, a fault: TURNS_GUIDED), or
        #: None. Set once, never cleared: see :attr:`guided_now`
        self.turned_guided: "str | None" = None
        #: the first step that ended on a fault (an exception: a refusal, a doubt, a stop)
        self._fault_seen: "str | None" = None
        #: D-4b (an option, off until the owner decides): the white of this measurement scaled
        #: per band to the white tile values stored in the table's memory, as i1Profiler does.
        #: Off: the i1Pro 2's own white reference, as in a measurement by hand.
        self.stored_tile_white = bool(stored_tile_white)
        #: 4.3.54 ("Row speed", Preferences > Beta): the person's factor on a strip row's speed,
        #: set by the window before the job opens (1.0 = ChromIQ's own choice, line for line)
        self.row_speed_factor = 1.0
        #: 4.3.54 (review M2): per (page, row) read as a strip, (the factor its speed came from,
        #: whether it was read faster than the safe border): the measurement's header mark
        self.row_speed_marks: "dict[tuple[int, int], tuple[float, bool]]" = {}
        #: THE i1Pro 2 DUAL SCAN ON THE TABLE (2026-11-18, a first try): what START decided
        #: (dual_rows.DualSetup), set by the window before the job opens; None = the released
        #: job, line for line (no dual argument, no dual line, no dual file)
        self.dual: "dl.DualSetup | None" = None
        #: the dual calibrations of this session: {"spot": event, "strip": event}
        self.dual_calibrations: "dict[str, dict]" = {}
        #: why M1 / M2 could not be written for the measurement (None: written, or no dual)
        self.dual_conditions_refused: "str | None" = None
        #: the per-band factors in use (None: off, or refused), and why they were refused
        self.white_scale: "tuple | None" = None
        self.white_scale_refused: "str | None" = None
        #: 4.3.49 ("learn this table's reach once"): where the reaches of the tables this computer
        #: has driven are kept (the window passes the app's settings; None: memory only), this
        #: table's reach once the opening has read its memory block, and what the diagnostics
        #: of this session say about it (reach.json in the session folder)
        self._reach_store = reach_store if reach_store is not None else rc.MemoryReachStore()
        self.reach: "rc.Reach | None" = None
        self.reach_diag: dict = {"guided_step": {"ran": False}, "free_readings": [],
                                 "motor_arrivals": 0, "aims": [], "p0_after_aims": [],
                                 "pairs": [], "statuses": [], "refusals": [], "events": []}
        # the job's OWN copy (review of step 6): the caps are derived from it, and a caller
        # changing its chart afterwards changes nothing here
        self.sheet = copy.deepcopy(sheet)
        self.page = int(page)
        #: review 9, NOTE: where the app-level pending marker lives ((folder, name prefix), see
        #: session_end.app_marker_dir_and_prefix); the window passes it, None = none (tests)
        self.app_marker_place = app_marker_place
        #: step 9 (display only): called with a small dict when a row starts, before the arm
        #: moves to a patch, after a patch is read and when a row ends, so the Measure tab's
        #: preview can follow the job (the current row / patch, what was read). It runs in the
        #: job's thread; it is never asked anything and its errors are swallowed: it can
        #: neither send a line nor stop the job.
        self.on_progress = None
        #: M1 and M2 of the patch read last, patch by patch in two passes (for that event only)
        self._last_cond = None
        self.run, self.stamp = run, stamp
        if run is not None and stamp is not None:
            folder = run.i1io_table_session_dir(stamp)
            self.diag = Diagnostics(folder, run.i1io_table_log(stamp), detail=self.extra_logging)
        else:
            self.diag = Diagnostics(folder, detail=self.extra_logging)
        self._open_transport = open_transport or tbl.open_table
        self._preflight = preflight or us.preflight
        self._other_program = other_program
        #: the table: PRIVATE (review of step 6): a window drives the job's steps, never the
        #: table itself, so GO, stillness, first visit and the arrival checks cannot be skipped
        self._table: "tbl.Table | None" = None
        self.transport = None
        self.caps: "cp.Caps | None" = None
        self.phase = "new"            # new, open, closed
        self.alignment: "geo.Alignment | None" = None
        #: the row identity check (safety review, 25 Nov 2026, B1): a person may have laid or
        #: moved the sheet since the aims (the question whether the right sheet lies there was
        #: not answered "right", or a row refused as beside its place ended the step). No row is
        #: read and no step forward is made on these aims any more: the homing (which still runs
        #: on them, so it runs exactly as ever) drops them, and new ones follow
        self.aims_void = False
        #: 4.3.69 (item 76): {(page, row): {location: Lab}} of the rows judged on the PRESENT aims
        #: (the page blend check's input); emptied whenever the aims change
        self._aim_readings: "dict[tuple[int, int], dict]" = {}
        #: 4.3.120: the rows of which a row read patch by patch on the present aims kept only the
        #: patches before it ended: no check can confirm them; emptied with _aim_readings
        self._aim_partial: "set[tuple[int, int]]" = set()
        #: safety review 81b: the pages whose present aims the page blend check has refused. Every
        #: later row read on them is dropped WITHOUT being judged, until the homing gives the aims
        #: up (a row read again just under the limit, or cut short, is never kept on them)
        self._aims_refused: "set[int]" = set()
        #: safety review 81c, F2: the rows (page, row) a PASSING page check has judged on the
        #: present aims; emptied with _aim_readings
        self._aim_vouched: "set[tuple[int, int]]" = set()
        #: 4.3.121 (honeycombs, ``hex_place.py``): the page check's refusals in this sitting:
        #: {page: the rows it keeps, 0-based: read before the sheet moved and clearly in their place}
        self._place_kept: "dict[int, set[int]]" = {}
        #: the pages it refused once, and those it would have refused again after new aims: a sheet
        #: that slipped is then not the likely reason, so their rows are kept, the check judges the
        #: page no further, and the ending names them (:meth:`rows_kept_in_doubt`)
        self._place_refused: "set[int]" = set()
        self._place_doubt: "dict[int, list[int]]" = {}
        #: 4.3.124 (``arm_place.py``): what is told about the page's readings, for one block in the
        #: app log; set by the window. None: nothing is worked out. Nothing in this job reads it
        self.arm_log = None
        #: 4.3.124: the patches read on the present aims, in this sitting and in those whose aims it
        #: took over ("Sheet not moved")
        self._read_on_aims: "set[str]" = set()
        #: 4.3.121 (``hex_place.py``): {page: (its lattice and terms, or None, and why not)}
        self._hex_pages: dict = {}
        #: 4.3.95 (option A, Basti 2026-12-05): the rows (page, row) read on the present aims whose
        #: row identity check JUDGED them and said "ok" (not a row the person confirmed at the
        #: identity question); emptied with _aim_readings. Read only by _drop_unvouched_rows, and
        #: only on a chart the page blend check cannot judge (:meth:`_page_check_cannot_judge`)
        self._aim_identity_ok: "set[tuple[int, int]]" = set()
        self.front_need: "int | None" = None
        #: 4.3.50: the alignment whose front question was answered "go on" (its creep asks no
        #: GO and no first visit before its first step); None: none
        self._front_agreed_for: "geo.Alignment | None" = None
        self.fit: "dict | None" = None
        self.driven: "list[tuple]" = []
        #: 4.3.49 fix round (safety review 449, MUST-1): the targets computed moves of this
        #: sitting verifiably ARRIVED at (read within the arrival tolerance), in order, since the
        #: last homing: the way back to a recorded homing start goes only through these
        self.arrived: "list[tuple[int, int]]" = []
        #: the ways back sent in this sitting (diagnostics)
        self.way_back_moves: "list[dict]" = []
        self._way_back_cache = None
        self.worked: "set[str]" = set()
        self.runs: "dict[tuple[int, str], int]" = {}
        #: 4.3.53 fix round: every addition to the session's caps for a run asked again
        self.caps_granted: "list[tuple[str, int, int]]" = []
        #: how many answers a PERSON gave in this sitting (the job's questions, the window's
        #: pages, the instrument's button); the setting's own answers are not counted
        self.person_answers = 0
        self._granted_at: "dict[str, int]" = {}
        self.only_home = False
        self.creep_stopped = False
        #: 4.3.50 (safety review 449, SHOULD-2): the creep step on its way (from, to), set
        #: right before its m0 and cleared once its arrival was read; a stop of the table part
        #: inside that step (a status, a refusal, no answer) carries it in its result, so the
        #: page can say where the arm was and where it was sent
        self._creep_step_now: "tuple | None" = None
        #: ...and, once such a stop happened, the creep stop's facts (the window's own page,
        #: and the done page's way home)
        self.creep_doubt: "dict | None" = None
        #: B': every problem the person reported, never lost (kind, the step it came in, the
        #: lines sent by then)
        self.problems: "list[tuple[str, str | None, int]]" = []
        #: the person's notes that belong to no step (before the first one)
        self.session_notes: "list[dict]" = []
        #: asking mode: the step whose report is due (None: none due); every moving step but
        #: the homing is refused until it is answered
        self.report_due: "str | None" = None
        #: asking mode: every report given (step, answer)
        self.reports: "list[tuple[str, str]]" = []
        #: "stop now" was reported: nothing more is ever sent, nothing more is opened
        self.stopped_by_person = False
        #: GO is asked once per page (the owner's ruling: no question after every step)
        self._go_page: "int | None" = None
        #: 4.3.53 fix round: (page, row, why) of every patch row read once more by itself
        #: after a reading failed with the arm on its patch (nobody was asked)
        self.rows_reread_by_itself: "list[tuple[int, int, str]]" = []
        #: item 80b (Preferences > Beta, ON by default since 2026-11-30; the window sets it from
        #: the setting before the job opens): a strip row refused only for its readings after a
        #: confirmed move is read once patch by patch by itself (AUTO_PATCH_REASONS), and the
        #: page's "rest patch by patch" question is not asked (decision 4, revised 2026-11-30).
        #: False (the job's own default, and the setting switched off): 4.3.73, line for line
        self.auto_patch_fallback = False
        #: the (page, row) that had their automatic try in this sitting (once per row)
        self.auto_patch_tried: "set[tuple[int, int]]" = set()
        #: every automatic try and its end, for the app log and the records
        self.auto_patch_tries: "list[dict]" = []
        #: set by a strip attempt: its scan move(s) ran and both arrivals of each were confirmed
        self._strip_move_confirmed = False
        #: set by a dual strip attempt whose pass left no readings file (the instrument, not the
        #: data: never an automatic try, L-1)
        self._strip_readings_missing = False
        #: final fix round, M-1: a question was answered since the last hands-off
        #: confirmation; the next movement asks GO first (True from the start: the first
        #: question, READY_TO_OPEN, is answered before anything can move)
        self._hands_off_due = True
        #: 4.3.47 MUST-1: the table's line count when the person last answered a question (the
        #: job's, a report, or the window's own): a computed move is never sent from a reading
        #: taken before it (``_read_again_if_asked``)
        self._answered_at_line: "int | None" = None
        #: the 0-based line numbers of those extra readings in this sitting
        self.reads_after_question: "list[int]" = []
        self.notes: "list[tuple[str, str]]" = []
        self._gen = None
        self._gen_step: "str | None" = None
        self._pending: "Ask | None" = None
        self._block: "dict | None" = None
        self._pause_stop = False
        #: fix round 10 (NEXT_STEPS 4d, open point e): the person pressed Stop at least once in
        #: this session; the "don't ask after each step" offer is then never made
        self.stop_pressed = False
        #: fix round 10 (B-1): the write-ahead "the table is in use" markers of this session
        #: (the session folder's and the app-level one), written when the USB is opened and
        #: acknowledged by close(); a session the app never closed leaves them, and the next
        #: START asks "switched off and on" first
        self._in_use_markers: "list[Path]" = []
        self.preflight_seen: "us.Preflight | None" = None
        # ---- step 7, reading -------------------------------------------------------------------
        #: starts ChromIQ's helper for spot readings (reader.SpotReader through the app's
        #: helper path, as the tester's Readers.spot did); tests pass a simulated one
        self._reader_factory = reader_factory or _default_reader
        #: 4.3.53 fix round (waits review M1, its "one-line table change"): ArgyllCMS's lamp
        #: wait (Preferences > Beta, "i1Pro and i1Pro 2: lamp wait"), in ms, as the window reads
        #: it from the settings: passed to every patch-by-patch reader of the table (and its
        #: calibration through that reader) as --lamp-off-ms, as a hand measurement gets it.
        #: None: not passed (the helper's own 1500 ms). The table's own SCAN waits (1.07 s
        #: before a row's dark, 0.17 s in a dual row) are not this field's.
        self.lamp_off_ms = None if lamp_off_ms is None else int(lamp_off_ms)
        #: after 4.3.54 (second fix round, V2): the i1Pro 2's own lamp wait ("X-Rite i1Pro 2:
        #: lamp wait", default 1.10 s: i1Profiler's 1.06 s on this very table), passed as
        #: --lamp-off-ms-i1pro2 to a helper that takes it (build token "lamp-off-i1pro2");
        #: the driver gives an i1Pro 2 that value and an original i1Pro the one above. An older
        #: helper gets --lamp-off-ms alone, which it gives both, as before.
        self.lamp_off_i1pro2_ms = None if lamp_off_i1pro2_ms is None else int(lamp_off_i1pro2_ms)
        # ---- round B: the instrument's button as "Aimed" ---------------------------------------
        #: builds the helper's button wait (folder, log) -> reader.PressWaiter-like; False or
        #: None = not offered. By default the real helper's, only with the real readers (the
        #: same helper) and only when its build string carries the button wait
        if press_factory is None and reader_factory is None:
            press_factory = _default_press_factory
        # ---- round B: strip rows (a first try) ----------------------------------------------
        #: builds the helper's table-scan reader (folder, log) -> reader.ScanReader-like; by
        #: default the real helper's, only with the real readers (the same helper)
        if scan_factory is None and reader_factory is None:
            scan_factory = _default_scan_reader
        self._scan_factory = scan_factory
        #: a context manager held around each strip move (the app passes macOS's "latency
        #: critical" activity, so App Nap cannot slow the one path to the fire); None: none
        self._latency_guard = latency_guard
        #: the strip white (tester C1's strip calibration): {"place", "t"} or None
        self.strip_calibration: "dict | None" = None
        #: per page, the rows read patch by patch because the strip could not be used, and why
        self.strip_fallbacks: "dict[int, dict[int, str]]" = {}
        #: 4.3.54: per page, the rows the row placement check refused; the pages where the rest
        #: was offered patch by patch once; the pages whose rest the person chose patch by patch
        self.placement_refused_rows: "dict[int, set]" = {}
        self.rest_offered: "set[int]" = set()
        #: the row identity check (identity.py): the colours the chart expects, {location: Lab}
        #: (D50), given by the window at START (this package reads no chart for it), or why there
        #: are none; and the pages (0-based) whose sheet the person has confirmed: the question
        #: is not asked again there, the veto stays
        self.expected_lab: "dict[str, tuple] | None" = None
        self.expected_why = "no expected colours were given"
        self.identity_confirmed: "set[int]" = set()
        #: the pages (0-based) where the colours refused a row since their last aims: the rest
        #: is not offered patch by patch there (R3)
        self.colours_refused: "set[int]" = set()
        #: the row sequence number at which the person ended at that question (0: never): the
        #: ending names the rows read up to there that nobody could judge (`rows_not_judged`)
        self.identity_ended_at = 0
        self._stop_at_the_question = False
        #: how the check judged this sitting's rows, every judgement counted: "ok", "ask",
        #: "confirmed" (asked before on this page), "shifted", "not judged: <why>"
        self.identity_tally: "dict[str, int]" = {}
        #: c4 answers outside scan.C4_KNOWN already written to the logs in this session
        self._c4_noted: "set[int]" = set()
        self.rest_by_patch: "set[int]" = set()
        self._press_factory = press_factory or None
        self._press = None
        self._press_lock = threading.Lock()
        self._press_closing: "threading.Thread | None" = None
        #: the token of the aiming question the button may answer now (None: none)
        self._press_token: "str | None" = None
        self._press_seq = 0
        self._press_used: "set[str]" = set()
        self._by_button = False
        #: why the button is not offered at this alignment (None: offered or not asked yet)
        self.button_unavailable: "str | None" = None
        #: the marks answered by the instrument's button, (page, mark)
        self.button_aims: "list[tuple[int, int]]" = []
        #: 4.3.49 (the volunteer's run of 19 Nov 2026): refused alignments in a row, so the
        #: page can say more from the second one on (reset by an alignment that fits)
        self.align_refusals_in_a_row = 0
        #: 4.3.118 (issue 129, reuse_aims.py): the aims the LAST clean sitting in this process
        #: left, TAKEN now (every job takes them, so nothing survives a job that does not leave
        #: its own); offered at most once, at this job's first aiming page
        self._reuse_candidate: "dict | None" = ra.take()
        self._check_row: "dict | None" = None      # 4.3.118: the rows read first on reused aims
        self._reuse_considered = False
        self._check_white_failed: "str | None" = None
        #: the reuse in force for the present aims (None: they were aimed in this sitting)
        self.aims_reused: "dict | None" = None
        #: what this sitting did about the reuse (offered / why not / chosen / every check), the
        #: logs read it
        self.reuse_notes: "list[dict]" = []
        #: the last page's aims that fitted in this sitting, and whether anything has since
        #: voided, given up or refused them (only untouched aims are left for a later START)
        self._aims_snapshot: "dict | None" = None
        self._snapshot_tainted = False
        self._helper_check = helper_check or _default_helper_check
        self._instrument_check = instrument_check or us.instrument_now
        self._chart_ti2 = Path(chart_ti2) if chart_ti2 is not None else (
            Path(run.chart_ti2) if run is not None else None)
        if run is not None and stamp is not None:
            # review 12, M-2 / M-3: which chart (and which dated verification) this session
            # reads, recorded before anything is read; never completed into another
            try:
                se.write_identity(run.i1io_table_session_dir(stamp), self._chart_ti2, run)
            except OSError:
                self.diag.log("INFO", "the chart's checksum could not be recorded; this "
                                      "session can never be completed by a later one")
        #: the reader consent, given once in this session (never stored by the job)
        self.reader_consent = False
        self.readers_started = 0
        self._open_readers: list = []
        #: the white: {"place", "t" (the table's clock), "kind": "spot"} or None
        self.calibration: "dict | None" = None
        self.cal_place: "str | None" = None
        #: 4.3.52: the calibration place chosen in Preferences > Beta (the window passes it;
        #: None: the job asks CAL_PLACE, as the tests' callers want)
        self.calibration_place_preference: "str | None" = None
        self.calibration_due = False
        #: 2026-11-29 (option C of the wavelength study): the calibration ("t" of
        #: :attr:`calibration`) that was current when a row was last refused for its wavelength
        #: scale, until a row reads with the calibrated scale again (None: no such refusal open).
        #: A second refusal after a NEW calibration says that calibrating again will not help
        self._wl_refused_at: "tuple | None" = None
        #: every wavelength decision of this sitting, for the logs and the tests
        self.wavelength_checks: "list[dict]" = []
        #: the person lifted the i1Pro 2 out of the arm's holder for its own tile, and has not
        #: said "seated" since: nothing moves (its cable could catch), nothing but a calibration
        #: (which asks for "seated" again) runs
        self.instrument_out = False
        self._cal_refused: "str | None" = None
        self.options_report = sp.OptionsReport(sp.ReadOptions())
        #: resume / refinement: only these patches are read (None: every patch)
        self.only_locs: "set[str] | None" = None
        self._resume_base: "Path | None" = None
        #: review 8, S-3: what set_options asked for, and what the adoptions still lack (each
        #: (locations or None, base)); only_locs and the base are made from both
        self._requested: "tuple[set[str] | None, Path | None]" = (None, None)
        self._adopted: "tuple[set[str], Path | None]" = (set(), None)
        self._refine_list = False      # only_locs is a list of strips to refine (set_options)
        #: ONLY THESE STRIPS (Beta, 2026-11-29, DESIGN.md v2 §1): the patches of the strips the
        #: person named, read whole on the run's measurement (never in its place); None: off
        self.chosen_strips: "set[str] | None" = None
        #: AIM AT (the Measure tab's "Aim at (charts without crosses)", Beta, 2026-11-29):
        #: "centres" (the default, as i1Profiler) or "corners" (the outer corner of each corner
        #: patch). Set by set_options before open() and kept for the whole sitting; pages with
        #: crosses are aimed at their crosses either way. Nothing sent changes with it: only
        #: the sheet points the three readings are fitted to (scan.aims_of)
        self.aim_at: str = sc.AIM_CENTRES
        #: what each page's last aims were put on: "crosses", "centres" or "corners"
        self.aimed_ways: "dict[int, str]" = {}
        #: the rows (page, row), 0-based, a PASSING page blend check judged in this sitting, on
        #: any aims (``_aim_vouched`` is emptied at every alignment): the ending names the strips
        #: read without it (DESIGN.md v2 §4)
        self._blend_vouched_sitting: "set[tuple[int, int]]" = set()
        #: rows per page: {page: {row index: status}} (read, failed, skipped, stopped, ...)
        self.row_status: "dict[int, dict[int, str]]" = {}
        self.rows_by_patch: "set[tuple[int, int]]" = set()    # (page, row) chosen patch by patch
        self._reading_row: "int | None" = None       # the row (1..) the running step reads
        self._row_failed_answer: "str | None" = None     # the last answer to its failed-row page
        #: (beside, why) of the present row's refusal, when it may say something about where the
        #: sheet lies, until the row is read or skipped or the aims are given up for it
        self._row_refused: "tuple | None" = None
        self._refused_plan = None                    # that row's plan
        self._refusal_from_before: "tuple | None" = None     # the one it began with
        #: 4.3.120: such refusals whose row was then left to be read (a Stop, "Read it again" and
        #: an instrument that could not be started, ...): {(page, row): (plan, beside, why)}. The
        #: row read or skipped settles it; so does whatever ends the reading on these aims
        #: (:meth:`_settle_open_refusals`)
        self._open_refusals: "dict[tuple[int, int], tuple]" = {}
        #: 4.3.120: the rows whose readings were dropped because no check had confirmed them:
        #: {(page, row): the refused row}, 0-based; the endings name those not read again since
        #: (:meth:`rows_not_kept`)
        self._not_kept: "dict[tuple[int, int], int]" = {}
        #: per page, how many rows were read again (NEXT_STEPS 4d)
        self.rows_again: "dict[int, int]" = {}
        #: 4.3.48: the automatic second moves after an arrival beside the target (for the
        #: diagnostics), and how many the running row attempt may still send
        self.beside_retries: "list[dict]" = []
        self._beside_retries_left = 0
        self._beside_at_block = 0
        #: 4.3.48: the person answered "arm out" at the ready question
        self.opened_with_arm_out = False
        #: 4.3.48: the homing after a stop was tried in this session (it is offered once)
        self._home_after_stop_tried = False
        #: 4.3.52: the START rule's homing ran and did not end at rest (the window's failure
        #: page), and how many times it brought the arm home (the app log)
        self.start_homing_failed = False
        #: 4.3.57 (item 20): where the arm stood right before the last ending homing (the logs)
        self.homed_from = None
        self.brought_home_at_start = 0
        #: 2026-11-21: the table found in its aiming mode was brought home and the mode ended
        #: (repair_at_start / the start-up's end of the mode), and whether that was tried
        self.repaired_at_start = 0
        self._repair_tried = False
        #: 2026-11-21: the window's name for the way this sitting is ending (window closed, app
        #: quit, Close after Not now, ...); None: the job's own (ended / stopped / fault)
        self.exit_path: "str | None" = None
        #: 2026-11-21: what close() found and left (``_ending_record``), for the app log
        self.ending_record: "dict | None" = None
        #: 2026-11-21: every vendor's way home sent (geometry.homing_detour): from, legs, arrivals
        self.detours: "list[dict]" = []
        #: 4.3.51: what the START found and offered (the session log and the app log read it):
        #: table state, the first reading, the START rule's place, what was offered and why,
        #: the person's answers; start_case_seq counts its changes
        self.start_case: "dict | None" = None
        self.start_case_seq = 0
        self._row_seq = 0
        self.tile_readings: "list[dict]" = []
        #: 4.3.53: with -N, whether this START has asked the instrument already if a
        #: calibration of it is still valid (TableJob.calibrate(if_needed=True))
        #: 4.3.122: which of the two instruments sits in the arm (spot.I1PRO2 / I1PRO) and its
        #: name, from the first reader this sitting opened (None before); and what the reading
        #: program says of a first i1Pro ("first_i1pro": revisions, colour standard)
        self.instrument_key: "str | None" = None
        self.instrument_model: "str | None" = None
        self.first_i1pro_facts: "dict | None" = None
        #: what START asked for and a first i1Pro cannot do ("strips", "dual")
        self.first_i1pro_dropped: "tuple[str, ...]" = ()
        #: whole rows with it are on trial (_row_on_trial): None (not wanted, or an i1Pro 2),
        #: "place" (the first row patch by patch), "first" (the first whole row), "on", "off"
        #: (patch by patch from here on, with the reason's id beside)
        self.row_trial: "str | None" = None
        self.row_trial_why: "str | None" = None
        #: the last START's whole row did not come to its end, for another reason than the lamp:
        #: tried again, and the person is told; and whether one was ever confirmed here
        self.row_trial_again = False
        self.rows_worked = False
        self._rows_before: "dict | None" = None      # what was remembered before the scan move
        self._rows_told = False                      # and "trying" was written for it
        self._rows_offer = False
        #: (the standards of the readings this sitting builds on, the one it reads in) when they
        #: differ, else None
        self.standards_differ: "tuple[tuple[str, ...], str] | None" = None
        self.row_int_ms: "float | None" = None
        self._row_misses = 0
        self._tile_standard: "str | None" = None
        self.minus_n_checked = False
        self._tile_spectrum: "list[float] | None" = None
        self.ended: "str | None" = None          # "saved" / "discarded" / "nothing_read"
        #: step 8: interrupted earlier sessions adopted by this one (their readings count)
        self._earlier_dirs: "list[Path]" = []
        #: review 9, S-1: True only while _end() itself saves or discards
        self._inside_end = False
        #: review 9, S-2: what the adopted readings hold (XYZ, L*a*b*, spectral)
        self._adopted_shape: "dict | None" = None
        #: review 14, M-2: the white reference the adopted readings were made with
        self._adopted_white: "str | None" = None
        #: review 14, M-2: THE SESSION'S WHITE REFERENCE, decided ONCE, at its first calibration
        #: (or its first row, read without one under -N), and kept for every later calibration:
        #: "stored" (the table's stored white tile values) or "own" (the i1Pro 2's own). A later
        #: calibration that cannot give it is refused like a failed white (calibrate again, or
        #: end and save what was read with it); a session never switches reference silently, so
        #: its readings always go into one file
        self.session_white: "str | None" = None
        #: fix round 10, S-2: an adoption made with the replace agreed (the run's measurement
        #: is replaced at Save, by the window's archive, and never built on)
        self._replacing = False
        self.diag.log("INFO", f"ChromIQ table job {JOB_VERSION} (table module "
                              f"{tbl.TOOL_NAME} {tbl.TOOL_VERSION}); page {self.page + 1}")
        # 4.3.54: the row placement check (placement.py), a veto on every row read in one move
        self.diag.log("INFO", "row placement check: "
                      + ("on (a row is accepted only when its readings confirm where every "
                         "patch is)" if pl.ROW_PLACEMENT_CHECK else "OFF (developer switch)"))

    # ---- 4.3.52: the guidance ------------------------------------------------------------------
    @property
    def report_after_each_step(self) -> bool:
        """REPORT_AFTER_STEP is asked after each step that moved: only with the guidance on
        (and unless a test switched the report off), or for the rest of a sitting that turned
        guided (a Stop, a problem, a fault)."""
        return self.guided_now and (True if self._report_switch is None else
                                    self._report_switch)

    def _trouble_why(self) -> "str | None":
        """The first of TURNS_GUIDED this sitting has had, or None."""
        for flag in TURNS_GUIDED:
            if flag == "fault":
                if self._fault_seen is not None:
                    return f"fault: {self._fault_seen}"
            elif getattr(self, flag, None):
                return flag
        return None

    @property
    def guided_now(self) -> bool:
        """4.3.52 fix round (safety review MUST-1): the guidance as it holds NOW. With the
        guidance off, ONCE A SITTING HAS HAD A STOP, A PROBLEM REPORT OR A FAULT
        (TURNS_GUIDED), THE REST OF THAT SITTING IS GUIDED: every question is asked again, the
        hands-off question included, nothing is answered by the setting and no countdown
        stands in for a question. A Stop is the moment the person may have a hand in the
        table, so nothing after it may go on by itself (a homing after a Stop is asked, and
        the sheet laid after it too, so the arm never drives out again on its own). The
        policy lives here, in the job; the window only shows it.

        Review 2, S-4: READING IT CHANGES NOTHING (it is read from both threads). The
        transition is made, recorded and told (:meth:`_turn_guided`) where a TURNS_GUIDED flag
        is set; a flag set any other way still makes the answer True here."""
        if self.guided:
            return True
        return self.turned_guided is not None or self._trouble_why() is not None

    def _turn_guided(self, why: str) -> None:
        """Records once that the rest of this sitting is guided, and why (the session log, the
        window: the app log and the notice area). Never raises."""
        if self.guided or self.turned_guided is not None:
            return
        self.turned_guided = str(why)
        try:
            self.diag.log("INFO", f"the rest of this sitting is guided (every question is asked "
                                  f"again, no countdown, nothing answered by the setting): "
                                  f"{why}")
        except Exception:      # noqa: BLE001 - a record only
            pass
        self._progress(event="turned_guided", why=str(why))

    @property
    def ask_after_each_step(self) -> bool:
        """Read only (the window's app-log lines and older callers): the report after each
        step is asked."""
        return self.report_after_each_step

    def _ended_complete(self) -> bool:
        """The measurement was saved with every patch of the chart read (W10: the homing after
        it runs after a countdown, without its question)."""
        st = self._end_state_seen or {}
        return self.ended == "saved" and st.get("state") == "complete"

    def _without_the_person(self, ask) -> "str | None":
        """With the guidance off: "countdown" (a countdown stands where this question stood),
        "auto" (the job answers it, BY_SETTING), or None (it is asked, as in the guided mode)."""
        if self.guided_now or not isinstance(ask, Ask):
            return None
        kind, d = ask.kind, ask.detail or {}
        if kind == Confirm.START_UP and d.get("a0_unknown"):
            return None                 # last round: an a0 never seen: always the person's choice
        if kind == Confirm.START_UP:
            # 4.3.52: the start-up of a just-switched-on table is sent wherever the arm is, so
            # with the guidance off it comes after the countdown, as every first movement (the
            # constant brings back 4.3.52-before-this's page that asked about the arm)
            return None if START_UP_ASKS_ABOUT_THE_ARM else "countdown"
        if kind in COUNTDOWN_INSTEAD:
            step = d.get("step")
            if step == "repair_at_start" and d.get("f4_mixed"):
                return None               # last round: after answers that differ: always asked
            if step == "repair_at_start":
                # item 74, P3: the arm may be anywhere (a real one travelled 24 cm after a
                # countdown): the countdown only for an arm READ at its resting place right
                # before; out, or not known, the person is asked as in the guided mode
                return "countdown" if d.get("arm_at_rest") is True else None
            if step == "home_at_start":
                # 4.3.52: the START rule's homing inside the step that found the arm away from
                # rest: the countdown, as before every first movement (not a fault)
                return "countdown"
            if step == "home_after_stop" or d.get("at_start"):
                return None               # the homing offered on a page after a stop stays
            if step == "home" and self.ended is not None and not self._ended_complete():
                return None               # the homing of an incomplete ending stays (W10)
            return "countdown"
        if kind not in self.AUTO_KINDS:
            return None
        if kind == Confirm.READER_CONSENT and self.consent_version < CONSENT_WITH_READER_FACTS:
            return None
        if kind == Confirm.END and (d.get("end_state") or {}).get("state") != "complete":
            return None
        return "auto"

    #: the kinds the policy hands to :meth:`_auto_answer` (a test plants another one here to
    #: prove that the auto-answer path refuses it)
    AUTO_KINDS = frozenset(BY_SETTING)

    def _auto_answer(self, step: str, ask: Ask) -> str:
        """The job's own answer to *ask* (guidance off). Refuses any kind not on BY_SETTING
        (AutoAnswerRefused: the sitting ends as a fault, never with an answer). Bookkeeping as
        for a person's answer (the notes, the result block, the line count of the answer, so a
        computed move reads the arm afresh exactly as after a person's answer), except the
        hands-off guard: nobody was at the table for it, so it stays as it was, and after
        COUNTDOWN_AFTER the countdown is owed."""
        kind = ask.kind
        if kind not in BY_SETTING:
            raise AutoAnswerRefused(kind)
        value = BY_SETTING[kind]
        if value not in CHOICES[kind]:
            raise AutoAnswerRefused(kind)
        self.notes.append((f"{step}: {kind}", value))
        self.diag.log("ANSWER", f"{step}: {kind} -> {value} (answered by the setting 'Guided, "
                                f"step by step measurement' (off), not by the person)")
        if self._block is not None:
            self._block["answers"].append((BLOCK_LABEL.get(kind, kind), value))
        self._mark_answered()
        if kind in COUNTDOWN_AFTER:
            self._hands_off_due = True
            if kind == Confirm.SHEET_LAID:
                # 4.3.53: a sheet was laid by hand: the next movement has its countdown
                self._countdown_owed = True
        d = self._table
        self.auto_answers.append({"kind": kind, "answer": value, "step": step,
                                  "id": QUESTION_ID.get(kind, kind),
                                  "line": d.lines_sent if d is not None else 0})
        return value

    def _countdown(self, step: str, ask: Ask) -> None:
        """The countdown in place of the hands-off question (guidance off). Nothing is sent:
        the table is only listened to (``c_wait``), on its own clock. Stop (or a problem
        reported) during it ends the step before any line (PersonStopped); the hard stop ends
        it as every wait does. At its end it is what a GO "yes" is: the hands-off guard is
        cleared, and the line count of the answer is taken (the next computed move reads the
        arm afresh, as after the question it replaces)."""
        d = self._table
        seconds = max(0.0, float(UNGUIDED_COUNTDOWN_S))
        # 4.3.53 (the owner on this option: "the first measurement goes through smooth without
        # interruptions"; one countdown at the first movement was what was told to him): the
        # countdown runs only where a person's hands were last ON the table or the arm, a STATE
        # reason (``_countdown_owed``): the START itself, a sheet laid by hand (its answer is the
        # setting's), the aims (the hand is on the free arm at every press), and (fix round,
        # MUST-1) after EVERY answer a person gave since the last movement. Every other
        # hands-off point (the homing at the end of a page, after rows ran untouched) is
        # cleared at once, as the countdown's end clears it; nothing is sent either way
        if not getattr(self, "_countdown_owed", True):
            seconds = 0.0
        self._countdown_owed = False
        entry = {"step": step, "seconds": seconds, "for": (ask.detail or {}).get("step"),
                 "line": d.lines_sent if d is not None else 0, "result": "running"}
        self.countdowns.append(entry)
        self.diag.log("ANSWER", f"{step}: go -> a countdown of {seconds:g} s instead of the "
                                "hands-off question (guidance off), nothing is sent during it"
                      + (" (the page's first movement had its countdown)" if not seconds
                         else ""))
        if seconds > 0 and d is not None:
            left_shown = math.ceil(seconds)
            self._progress(event="countdown", left=left_shown, seconds=seconds, step=step,
                           for_step=entry["for"])
            end = d.t.now() + seconds
            ended_said = False
            while True:
                if self._pause_stop:
                    self._pause_stop = False
                    entry["result"] = "stopped"
                    self.diag.log("ANSWER", f"{step}: the countdown was stopped: nothing moves")
                    self._progress(event="countdown_end", stopped=True)
                    raise PersonStopped(STOPPED_BEFORE_THE_NEXT_MOVE, during="countdown")
                left = end - d.t.now()
                if left <= 0:
                    break
                if not ended_said and left <= COUNTDOWN_SLICE_S + 1e-9:
                    # fix round, S-1: the end is told one slice BEFORE the arm moves, so the
                    # window closes the countdown's pop-up before the first line (nothing
                    # moves while a pop-up is open); a Stop in this last slice still ends it
                    ended_said = True
                    self._progress(event="countdown_end", stopped=False)
                d.c_wait(min(COUNTDOWN_SLICE_S, left))
                n = math.ceil(max(0.0, end - d.t.now()))
                if n != left_shown and n > 0 and not ended_said:
                    left_shown = n
                    self._progress(event="countdown", left=n, seconds=seconds, step=step,
                                   for_step=entry["for"])
            if not ended_said:
                self._progress(event="countdown_end", stopped=False)
        entry["result"] = "done"
        self._mark_answered()
        self._hands_off_due = False
        self._go_page = self.page

    # ---- the state, from the table's answers only ------------------------------------------
    def at_rest(self) -> bool:
        d = self._table
        if d is None:
            return False
        p = d.position_now
        return (p is not None and not d.motion_unconfirmed and d.arm_free is False
                and tbl.REST_GUARD.contains(p) and not d.mode_on)

    def unread_rest(self) -> bool:
        d = self._table
        return d is not None and d.motions_sent == d.cold_motions and d.state == "warm"

    def parked(self) -> bool:
        """Right after the job's own park (the recorded s0 p0 i1 s0 from rest, finished in its
        window): at rest by the reading before the homing; the next step's own homing reads it
        again before anything moves (HOME_FIRST's p0 in START_GUARD)."""
        d = self._table
        return (d is not None and d.state == "homed" and not d.motion_unconfirmed
                and d.last_move == ("home", True) and d.position_now is None
                and d.before_move is not None and tbl.START_GUARD.contains(d.before_move)
                and d.arm_free is False and not d.mode_on)

    def out_known(self) -> bool:
        d = self._table
        if d is None:
            return False
        p = d.position_now
        return p is not None and not d.motion_unconfirmed and not self.at_rest()

    def front_reached(self) -> int:
        return geo.areas(self._table.front_y if self._table is not None else None,
                         self._cap())[0].ymax

    def _cap(self) -> int:
        """4.3.49 (Basti's ruling): the front of the target area: the area the person aimed at
        on this sheet (geometry.Alignment.aimed_front_y); the proven measuring area without an
        alignment. 4.3.53 (the owner, 2026-11-20: the aimed points are not the edge): or the
        frontmost target the page's plan needs, when that lies further forward (a chart aimed
        on its corner patches); never beyond the absolute backstop (geometry.table_cap)."""
        al = self.alignment
        if al is None:
            return geo.table_cap(None)
        front = al.aimed_front_y()
        if getattr(self, "_plan_front_for", None) is not al:
            self._plan_front_for = al
            self._plan_front = plan_front_y(self.sheet, self.page, al)
        if self._plan_front is not None:
            front = max(front, self._plan_front)
        return geo.table_cap(front)

    def state(self) -> TableState:
        d = self._table
        if d is None:
            return TableState(None, None, None, None, False, False, False, False, False, False,
                              self.phase == "closed", 0, 0, None, self.only_home)
        pending = (d.closed_reason == "a scan move may be pending" or (
            d.motion_unconfirmed and bool(d.last_move) and d.last_move[0] == "scan move"))
        return TableState(d.state, d.last_read, d.last_read_t, d.position_now, self.at_rest(),
                          d.arm_free, d.mode_on, bool(d.motion_unconfirmed), pending,
                          d.link_lost_at is not None, d.closed_reason is not None,
                          d.lines_sent, d.motions_sent, getattr(d, "front_y", None),
                          self.only_home, self.stopped_by_person)

    def way_back(self) -> str:
        """Part C's where_text, as ids, from the table's answers only."""
        d = self._table
        if d is None:
            return WayBack.NONE
        st = self.state()
        lost = st.link_lost
        if d.state == "cold" or (d.start_up_sent and not d.cold_done):
            return WayBack.COLD_NOT_STARTED if not d.start_up_sent else (
                WayBack.LINK_LOST_SWITCH_OFF_FIRST if lost else WayBack.COLD_WAY_OUT)
        if st.strip_move_may_be_pending:
            return WayBack.LINK_LOST_SWITCH_OFF_FIRST if lost else WayBack.SWITCH_OFF_PENDING
        if st.movement_may_be_unfinished:
            return WayBack.LINK_LOST_SWITCH_OFF_FIRST if lost else WayBack.SWITCH_OFF_UNFINISHED
        if lost:
            return WayBack.LINK_LOST_REPLUG
        if getattr(d, "mode_left_on", False):
            # 2026-11-21: the aiming mode found left on at this START, not ended yet
            return (WayBack.REPAIR_AT_START if self._repair_why() is None
                    else WayBack.END_THEN_START_AGAIN)
        p = d.position_now
        if d.motions_sent == 0 and p is None:
            return WayBack.NONE
        if self.parked():
            return WayBack.NONE
        if p is None:
            return WayBack.END_THEN_START_AGAIN
        if tbl.REST_GUARD.contains(p) and d.arm_free is False:
            return WayBack.END_THEN_START_AGAIN if d.mode_on else WayBack.NONE
        if self._nothing_moved_yet():
            # 4.3.51: at a START the arm found out is offered the START rule's homing or
            # nothing, whichever step read it first (never the usual homing's wider region)
            return (WayBack.HOME_AFTER_STOP if self._home_after_stop_why() is None
                    else WayBack.END_THEN_START_AGAIN)
        if d.closed_reason is None and self.phase == "open" and self._ready("home") is None:
            return WayBack.HOME_OFFERED
        if self._home_after_stop_why() is None:
            return WayBack.HOME_AFTER_STOP
        return WayBack.END_THEN_START_AGAIN

    def _progress(self, **event) -> None:
        if event.get("event") == "patch_read":
            # 4.3.124: read again on the aims an earlier reading was made on: it confirms nothing
            loc = event.get("loc")
            if loc in self._read_on_aims:
                event["same_aims"] = True
            self._read_on_aims.add(loc)
        cb = self.on_progress
        if cb is None:
            return
        try:
            cb(dict(event, page=self.page + 1))
        except Exception:      # noqa: BLE001 - display only, never the job's concern
            pass

    # ---- results ---------------------------------------------------------------------------
    #: refusals that are book-keeping of a call, not anything the table did (the detailed log
    #: is not switched on for them)
    _NOT_A_STOP = _NOT_A_STOP_IDS = ("nothing_waits_for_a_confirmation",
                                     "not_the_confirmation_asked_for", "not_one_of_the_choices",
                                     "no_report_due", "another_step_waits_for_a_confirmation")

    def _result(self, step: str, kind: str, reason: str = "", **detail) -> StepResult:
        if reason == SESSION_ENDED:
            detail.setdefault("ended", self.ended)
        if kind in (Kind.REFUSED, Kind.STOPPED) and reason not in self._NOT_A_STOP:
            # 4.3.52: with "Keep the table's detailed log" off, the lines before this and
            # every line after it are written (never raises)
            self.diag.trip(f"{step}: {kind} {reason}")
        if kind in (Kind.REFUSED, Kind.STOPPED):
            # the safety review of step 7 (REQUIRED): a step that ended refused or stopped (the
            # person's stop inside a row, a declined move, a failed row, any named refusal) may
            # have the person's hands on the bed; the next moving step waits for a hands-off GO
            self._go_page = None
        wb = self.way_back()
        self._note_start_case(wb)
        return StepResult(step, kind, reason, self.state(), wb, detail=detail)

    def _needs(self, step: str, ask: Ask) -> StepResult:
        wb = self.way_back()
        self._note_start_case(wb)
        return StepResult(step, Kind.NEEDS, "", self.state(), wb, ask.kind,
                          CHOICES[ask.kind], dict(ask.detail))

    # ---- 4.3.51: the START case, for the logs ------------------------------------------------
    def _nothing_moved_yet(self) -> bool:
        """At a START: the table open, nothing that moves sent in this sitting (no start-up, no
        homing, no move)."""
        d = self._table
        if d is None:
            return False
        if d.start_up_sent:
            # 4.3.52: a just-switched-on table whose start-up found the arm out at its own
            # reading before its homing is a started table at a START (its i0 the only move)
            return bool(getattr(d, "cold_stopped_at_place", False)) and d.cold_done and \
                d.motions_sent == d.cold_motions
        return d.motions_sent == 0

    def _note_start_case(self, wb: str) -> None:
        """Records once what the START found (table state, the first reading, the START rule's
        place) and what it offered; logs it in the session log. Never raises, sends nothing."""
        try:
            d = self._table
            if d is None or self.start_case is not None:
                return
            case = {"answer_at_start": "arm out" if self.opened_with_arm_out else "yes",
                    "a0": getattr(d, "a0_answer", None)}
            if getattr(d, "mode_left_on", False) and d.state == "warm" and \
                    d.closed_reason is None:
                # 2026-11-21: started, the aiming mode left on by an earlier ending
                p = d.last_read
                case.update(f4=getattr(d, "f4_answer", None),
                            a0_f4_disagree=bool(getattr(d, "a0_f4_disagree", False)))
                case.update(table="aiming_mode_left_on", place=None if p is None else
                            [int(p[0]), int(p[1])], where=start_place(p),
                            offered="repair_at_start" if wb == WayBack.REPAIR_AT_START
                            else "nothing", why=self._repair_why())
            elif d.state == "cold" and not d.start_up_sent:
                refused = False         # 2026-11-21 fix round: never refused for the arm
                case.update(table="cold_aiming_mode_left_on" if getattr(d, "mode_left_on", False)
                            else "cold", place=None, where=None,
                            offered="nothing" if refused else "start_up",
                            why="arm_out_start_up_not_recorded" if refused else None)
            elif d.state in (None, "cold") or d.closed_reason is not None and d.last_read is None:
                if d.closed_reason is None:
                    return              # the opening is still running
                reason = d.closed_reason
                m = _A0_RE.search(reason)
                table = (f"a0_{m.group(1)}" if m else "aiming_mode_on" if reason.startswith(
                    "f4 answered 01") else "not_known")
                case.update(table=table, place=None, where=None, offered="nothing",
                            why=doubt_id(reason))
            elif d.last_read is not None and self._nothing_moved_yet():
                p = d.last_read
                where = start_place(p)
                why = self._home_after_stop_why() if where != "at_rest" else None
                offered = ("nothing_needed" if where == "at_rest" else
                           "homing_at_start" if wb == WayBack.HOME_AFTER_STOP else "nothing")
                case.update(table="warm", place=[int(p[0]), int(p[1])], where=where,
                            offered=offered, form="start" if offered ==
                            "homing_at_start" else None,
                            why=None if offered != "nothing" else why)
            elif not self._nothing_moved_yet() and d.state != "cold" and \
                    getattr(d, "first_read", None) is not None and \
                    getattr(d, "first_read_after_motions", 1) == 0:
                # the first reading was the alignment's own homing check (-N): it read the arm
                # where that homing may start, and the homing ran
                p = d.first_read
                case.update(table="warm", place=[int(p[0]), int(p[1])], where=start_place(p),
                            offered="nothing_needed", by="the_alignments_own_homing")
            else:
                return
            self.start_case = case
            self.start_case_seq += 1
            self.diag.log("DATA", "the start: " + json.dumps(case))
        except Exception:      # noqa: BLE001 - a record, never the job's concern
            pass

    def _start_case_answer(self, ans: str) -> None:
        try:
            if self.start_case is not None:
                self.start_case = dict(self.start_case, answer_to_offer=ans)
                self.start_case_seq += 1
                self.diag.log("DATA", "the start: " + json.dumps(self.start_case))
        except Exception:      # noqa: BLE001
            pass

    # ---- driving a step ----------------------------------------------------------------------
    def _begin(self, step: str, gen) -> StepResult:
        if self._gen is not None:
            return self._result(step, Kind.REFUSED, "another_step_waits_for_a_confirmation",
                                waiting_step=self._gen_step,
                                waiting_for=self._pending.kind if self._pending else None)
        self._gen, self._gen_step, self._pending = gen, step, None
        self._moves_at_begin = self._table.motions_sent if self._table is not None else 0
        return self._drive(None)

    def answer(self, kind: str, value: str) -> StepResult:
        """The person's answer to the confirmation the job is waiting for."""
        return self._answer(kind, value)

    def _answer(self, kind: str, value: str, by: str = "") -> StepResult:
        if kind == Confirm.REPORT_AFTER_STEP and self.report_due is not None:
            return self._report(value)
        step = self._gen_step or "none"
        if self._gen is None or self._pending is None:
            return self._result(step, Kind.REFUSED, "nothing_waits_for_a_confirmation")
        if kind != self._pending.kind:
            return self._result(step, Kind.REFUSED, "not_the_confirmation_asked_for",
                                asked=self._pending.kind, given=kind)
        if value not in CHOICES[kind]:
            return self._result(step, Kind.REFUSED, "not_one_of_the_choices",
                                asked=self._pending.kind, choices=list(CHOICES[kind]))
        if kind == Confirm.AIMED and value == ra.CHOICE and not (
                (self._pending.detail or {}).get("reuse_offer")):
            # 4.3.118: the earlier aims only where this very question offers them
            return self._result(step, Kind.REFUSED, "not_one_of_the_choices",
                                asked=self._pending.kind, choices=["aimed", "stop"])
        if kind in (Confirm.ROW_FAILED, Confirm.ROW_FAILED_STRIP) and value != "stop" and (
                (self._pending.detail or {}).get("only_end")):
            # safety review 81b: a row the page blend check refused: its aims are refused, nothing
            # read on them is kept, so the one way on is End this step (new aims)
            return self._result(step, Kind.REFUSED, "not_one_of_the_choices",
                                asked=self._pending.kind, choices=["stop"])
        if kind in (Confirm.ROW_FAILED, Confirm.ROW_FAILED_STRIP) and value in (
                "again", "patch by patch"):
            # NEXT_STEPS 4d, enforced per page: a third row read again on this page is refused
            # (nothing sent); the question stays open for skip or stop
            why = self._again_refused()
            if why:
                self.diag.log("ANSWER", f"{step}: {kind} -> again refused ({why})")
                return self._result(step, Kind.REFUSED, why, asked=kind,
                                    rows_read_again=self.rows_again.get(self.page, 0),
                                    choices=["skip", "stop"])
        if kind in (Confirm.ROW_FAILED, Confirm.ROW_FAILED_STRIP):
            self._row_failed_answer = value
        self.notes.append((f"{step}: {kind}", value))
        self.diag.log("ANSWER", f"{step}: {kind} -> {value}{by}")
        if self._block is not None:
            self._block["answers"].append((BLOCK_LABEL.get(kind, kind), value))
        self._pending = None
        self._mark_answered()
        # final fix round, M-1: the person was at the screen, and maybe at the table, for this
        # question; unless the answer is itself the hands-off confirmation, the next movement
        # asks GO first. 4.3.52: with the guidance off only a GO that is still asked (the
        # homing offers, whose pages ask the hands away) is that confirmation: after every other
        # answer the countdown comes before the next movement
        self._hands_off_due = (kind, value) not in HANDS_OFF_ANSWERS or (
            not self.guided_now and kind != Confirm.GO)
        self.person_answers += 1
        if self._hands_off_due:
            # 4.3.53 fix round (rows review MUST-1): a PERSON answered (at the mouse or the
            # instrument's button, maybe with a hand at the table: after a failed row the
            # sheet is checked), so with the guidance off the next movement has its countdown
            # with Stop again. Only movements that follow each other with nobody asked go on
            # without one (a STATE reason: where a person was last, not where the arm is)
            self._countdown_owed = True
        # review 8, S-1: Stop was pressed while this question was shown: the step ends here,
        # before the move the answer would allow (the reader, if open, is finished by the
        # step's own way out)
        # ...but nothing moves for "It is the right sheet": the row is kept as its page says, and
        # the stop is honoured right after it, at the row's end (read_row)
        # ...nor for an answer that ends the step or skips the row: it is not lost (S2-A)
        stop, handed_on = None, False
        if kind == Confirm.ROW_IDENTITY and value == "right":
            self._stop_at_the_question = self._pause_stop
        elif (kind, value) in ANSWERS_A_STOP_LEAVES:
            handed_on = self._pause_stop and not self.only_home
            self._stop_at_the_question = handed_on and value == "skip"
        elif self._stale_stop(step):
            stop = PersonStopped(STOPPED_BEFORE_THE_NEXT_MOVE)
        res = self._drive(value, throw=stop)
        if handed_on and self._gen is None and self._pause_stop:
            self._pause_stop = False
            self.diag.log("ANSWER", f"{step}: the stop pressed before the answer is honoured with "
                                    "the end of the step; nothing moved")
        return res

    def cancel(self) -> StepResult:
        """The Ctrl-C equivalent: nothing more is ever sent. While a line is on its way, it is
        written to the end and its answers read (the table module never cuts a line in half);
        at a confirmation, the job ends at once."""
        step = self._gen_step or "cancel"
        self.stopped_by_person = True
        self._turn_guided("stopped_by_person")
        self._press_cancel("cancelled")
        if self._table is not None:
            self._table.request_stop()
        if self._gen is not None and self._pending is not None:
            gen, self._gen, self._pending = self._gen, None, None
            try:
                gen.close()
            except BaseException:         # noqa: BLE001
                pass
            if self._table is not None:
                self._table.close_for_sending("stopped by you")
            res = self._result(step, Kind.STOPPED, "cancelled_by_person")
            self._end_block(res)
            self._gen_step = None
            return res
        if self._table is not None and self._gen is None:
            self._table.close_for_sending("stopped by you")
        return self._result(step, Kind.STOPPED, "cancelled_by_person")

    def stop_at_next_pause(self) -> None:
        """Part C's Enter between two creep steps: a clean stop at the next pause. Pressed while
        no line is on its way (between steps, or while a question is shown), it takes effect
        BEFORE the next move (review 8, S-1): the next moving step, or the answer that would
        let a waiting step move on, ends there (``stopped_before_the_next_move``), and the
        hands-off GO is asked again; the homing is never refused for it."""
        self._pause_stop = True
        self.stop_pressed = True
        self._turn_guided("stop_pressed")
        # round B: Stop cancels the wait for the instrument's button (the question on screen
        # may still be answered in the panel; a press is no longer taken)
        self._press_cancel("stop pressed")
        # review 9, M-1: in EVERY case, also while a step runs (a single move has no pause of
        # its own): the next movement after a stop, the homing included, asks the hands-off
        # GO again. A running step has passed its GO already; the rows set or clear it
        # themselves.
        self._go_page = None

    def stop_honoured_between_steps(self) -> None:
        """Final fix round: the window showed the person's Stop at once, because no step was
        running or waiting (the next page's question, say): the stop has taken
        effect there, so it does not stop the next step a second time. The next movement still
        asks the hands-off GO (stop_at_next_pause cleared it)."""
        if self._gen is None and self._pause_stop:
            self._pause_stop = False
            self.diag.log("ANSWER", "the stop pressed between steps is honoured: nothing moved; "
                                    "the next movement asks the hands-off GO first")

    def _stale_stop(self, step: "str | None") -> bool:
        """A stop pressed between steps or at a question, still waiting (consumed here)."""
        if self._pause_stop and step in self.MOVING_STEPS and not self.only_home:
            self._pause_stop = False
            self.diag.log("ANSWER", f"{step}: the stop pressed before it is honoured before "
                                    f"the next move")
            return True
        return False

    def _drive(self, value, throw: "BaseException | None" = None) -> StepResult:
        step = self._gen_step
        moves_before = getattr(self, "_moves_at_begin", 0)
        res = self._drive_inner(value, step, throw)
        t = self._table
        if (self.report_after_each_step and self._gen is None and t is not None
                and t.closed_reason is None
                and step not in ("home", "home_after_stop", "repair_at_start", None)
                and (
                    t.motions_sent > moves_before or (step == "start_up" and t.start_up_sent))):
            # tester 0.6.0 asked after every stage that moved (and after the start-up)
            self.report_due = step
            res = replace(res, state=self.state(), confirm=Confirm.REPORT_AFTER_STEP,
                          choices=CHOICES[Confirm.REPORT_AFTER_STEP])
        return res

    def _drive_inner(self, value, step, throw=None) -> StepResult:
        while True:
            try:
                ask = self._gen.throw(throw) if throw is not None else self._gen.send(value)
            except StopIteration as done:
                self._gen = self._gen_step = None
                res = self._result(step, Kind.OK, "", **(done.value or {}))
                self._end_block(res)
                return res
            except BaseException as exc:      # noqa: BLE001 - every way a step can end
                self._gen = self._gen_step = None
                res = self._from_exception(step, exc)
                self._end_block(res)
                if isinstance(exc, KeyboardInterrupt):
                    raise
                return res
            throw, value = None, None
            # 4.3.52: with the guidance off, a countdown or the job's own answer instead of the
            # question (never anything the person must decide: _without_the_person)
            how = "countdown" if isinstance(ask, Countdown) else self._without_the_person(ask)
            if how is None:
                self._pending = ask
                return self._needs(step, ask)
            try:
                if how == "countdown":
                    self._countdown(step, ask if isinstance(ask, Ask) else
                                    Ask(Confirm.GO, dict(ask.detail)))
                    value = "yes"
                else:
                    if self._stale_stop(step):
                        # a Stop pressed while the step ran is honoured here, before the move
                        # the answer would allow (as at a question the person answers)
                        raise PersonStopped(STOPPED_BEFORE_THE_NEXT_MOVE)
                    value = self._auto_answer(step, ask)
            except AutoAnswerRefused as exc:
                return self._auto_answer_refused(step, str(exc))
            except BaseException as exc:      # noqa: BLE001 - into the step, as at its question
                if isinstance(exc, KeyboardInterrupt):
                    raise
                throw = exc

    def _auto_answer_refused(self, step: str, kind: str) -> StepResult:
        """The bug guard of the auto-answer path: a kind not on BY_SETTING. Nothing is answered:
        the step ends, nothing more is sent in this sitting."""
        gen, self._gen, self._pending = self._gen, None, None
        try:
            gen.close()
        except BaseException:         # noqa: BLE001
            pass
        self.diag.log("STOP", f"{step}: the job was about to answer {kind} by itself, which is "
                              "not allowed (a bug): nothing is answered, nothing more is sent")
        if self._table is not None:
            self._table.close_for_sending(f"an automatic answer that is not allowed ({kind})")
        self._fault_seen = self._fault_seen or f"{step}: {AUTO_ANSWER_REFUSED}"
        self._turn_guided(f"fault: {step}: {AUTO_ANSWER_REFUSED}")
        res = self._result(step, Kind.STOPPED, AUTO_ANSWER_REFUSED, question=kind)
        self._end_block(res)
        self._gen_step = None
        return res

    def _from_exception(self, step: str, exc: BaseException) -> StepResult:
        d = self._table
        if isinstance(exc, (StageFailed, PersonStopped)):
            if step == "read_row" and not exc.detail.get("check_patches"):
                # review of 85d954bd3, S3-3: every text about the row can name it (a check row
                # is not the row that was asked for: its texts name none)
                exc.detail.setdefault("row", self._reading_row)
            elif step == "align":
                # S3-2: how far the step came, for the text about what the arm did
                exc.detail.setdefault("arm_at_rest", bool(self.parked()))
                exc.detail.setdefault("aims_taken", bool(
                    ((self._block or {}).get("data") or {}).get("aims")))
        if isinstance(exc, StageFailed):
            res = self._result(step, Kind.REFUSED, exc.reason, **exc.detail)
        elif isinstance(exc, PersonStopped):
            res = self._result(step, Kind.REFUSED, exc.reason, by_person=True, **exc.detail)
        elif isinstance(exc, geo.AlignmentRefused):
            res = self._result(step, Kind.REFUSED, alignment_id(str(exc)), log_reason=str(exc))
        elif isinstance(exc, (geo.AreaRefused, sc.PlanRefused)):
            res = self._result(step, Kind.REFUSED, area_id(str(exc)), log_reason=str(exc))
        elif isinstance(exc, sp.RowRefused):
            res = self._result(step, Kind.REFUSED, exc.reason, **exc.detail)
        elif isinstance(exc, tbl.MoveOutside):
            d.close_for_sending(str(exc))
            res = self._result(step, Kind.STOPPED, "movement_outside_time_window",
                               took=round(exc.took, 3), window=(exc.lo, exc.hi))
        elif isinstance(exc, Doubt):
            rid = doubt_id(str(exc))
            if d is not None and d.link_lost_at is not None:
                rid = "link_lost"
            extra = mode_flag_detail(str(exc), step) if rid == "mode_flag_unexpected" else {}
            if rid == "table_state_unknown":
                m = _A0_RE.search(str(exc))
                extra = {"a0": m.group(1)} if m else {}
            model = {}
            if rid in ("not_an_i1io2_table", "table_describes_itself_differently"):
                # 1 Dec 2026: what the table answered, for the sentence (a model answer, never
                # the person's: no serial number is in it). Not "extra": nothing about the arm
                m = _MODEL_ANSWER_RE.search(str(exc))
                model = {"answer": m.group(1)} if m else {}
            if extra and d is not None:
                # fix2 (found on screen): the table contradicted what ChromIQ believed about the
                # hand-alignment mode, so whether the motors hold the arm is NOT known; no page
                # may then say "the arm is still free" (or that it is held)
                d.arm_free = None
            if rid in ("table_answered_a_status", "table_refused_a_line"):
                # 4.3.49: every non-zero status and every refusal, with where the arm was read
                # before it (the data a later model-wide reach would be learned from)
                self._reach_note("status" if rid == "table_answered_a_status" else "refused",
                                 step=step, reason=str(exc)[:200],
                                 position_before=list(d.last_read) if d is not None and
                                 d.last_read is not None else None,
                                 arm_free=d.arm_free if d is not None else None)
            if step == "creep" and self._creep_step_now is not None:
                # 4.3.50 (safety review 449, SHOULD-2): the table part ended inside a 5 mm step
                # towards the front (a status, a refusal, no answer): where the arm was before
                # it, where it was sent, and how far back the sheet must lie to need no step
                extra = dict(extra, **self._creep_doubt_detail(rid))
            res = self._result(step, Kind.STOPPED, rid, log_reason=str(exc), **extra, **model)
        elif isinstance(exc, (Stopped, KeyboardInterrupt)):
            if d is not None:
                d.close_for_sending("stopped by you")
            res = self._result(step, Kind.STOPPED, "cancelled_by_person")
        else:
            # 4.3.57 (item 36): the message and the code line too, not only the type: the
            # 22 Nov dual scan stop said "TypeError" and nothing that named the cause
            words = error_words(exc)
            if d is not None:
                d.close_for_sending(f"an unexpected error ({words['text']})")
            else:
                self.diag.log("STOP", f"an unexpected error ({words['text']})")
            res = self._result(step, Kind.STOPPED, "unexpected_error",
                               error=type(exc).__name__, error_message=words["message"],
                               error_at=words["at"])
        if res.kind == Kind.REFUSED and d is not None and (d.motion_unconfirmed
                                                           or d.closed_reason):
            res = replace(res, kind=Kind.STOPPED)
        # 4.3.52 fix round (MUST-1): a step that ended on a fault turns the rest of the sitting
        # guided (with the guidance off). 2026-11-21: not the Save that finds the run's earlier
        # measurement (the replace the person agreed to at START): that is book-keeping, the
        # window archives the earlier file and saves, and the end of the page goes on as after
        # any Save (the table owner's 4.3.54 page ended guided there, with no homing)
        if step in ("end", "save") and res.kind == Kind.REFUSED and \
                res.reason == "run_has_a_measurement_already":
            return res
        if self._fault_seen is None:
            self._fault_seen = f"{step}: {res.reason}"
        self._turn_guided(f"fault: {step}: {res.reason}")
        return res

    # ---- result blocks (the tester's RESULT blocks, same keys) -------------------------------
    def _start_block(self, step: str) -> None:
        key = self.STAGE_KEY.get(step)
        if key is None:
            self._block = None
            return
        n = sum(v for (pg, k), v in self.runs.items() if k == key)   # this run counted already
        d = self._table
        self._block = {"stage": key, "run": n, "page": self.page + 1, "verdict": "", "why": "",
                       "folder": f"{key}-{n}", "lines_before": d.lines_sent,
                       "moves_before": d.motions_sent, "position_before": d.position_now,
                       "t_start": round(d.t.now(), 3), "answers": [], "data": {}}
        self._beside_at_block = len(self.beside_retries)
        self.diag.stage_dir(key, n)
        d.log("STAGE", f"start {key} run {n}")

    def _end_block(self, res: StepResult) -> None:
        b, self._block = self._block, None
        if b is None or self._table is None:
            return
        d = self._table
        verdict = {Kind.OK: "worked", Kind.STOPPED: "stopped"}.get(res.kind, "failed cleanly")
        if res.kind == Kind.REFUSED and res.detail.get("by_person"):
            verdict = "stopped by you (clean)"
        b.update({"verdict": verdict, "why": res.reason, "lines_after": d.lines_sent,
                  "moves_after": d.motions_sent, "position_after": d.position_now,
                  "last_read": d.last_read, "arm_free": d.arm_free, "mode_on": d.mode_on,
                  "movement_unconfirmed": d.motion_unconfirmed, "t_end": round(d.t.now(), 3),
                  "front_zone_reached_y": d.front_y, "way_back": res.way_back,
                  "state": {k: v for k, v in res.state.__dict__.items()}})
        second = self.beside_retries[self._beside_at_block:]
        if second and not self.extra_logging and self.diag.tripped is None:
            # 4.3.52: the detailed log off and nothing stopped: their number only (each one's
            # movement has its MOVE line in the log)
            b["data"]["second_moves_count"] = len(second)
        elif second:
            # safety review 448, SHOULD-3: every automatic second move of this step, with its
            # readings and whether it cured the miss (diagnostics.py, "second_moves")
            b["data"]["second_moves"] = copy.deepcopy(second)
        if res.kind == Kind.OK and b["stage"] in ("d1", "dz", "d2", "f", "park"):
            self.worked.add(b["stage"])
        b.setdefault("notes", [])
        self._last_block = b
        self.diag.block(b)
        if self.reach is not None:
            self._reach_save()
            self._write_reach_diag()

    # ---- the opening -------------------------------------------------------------------------
    def open(self) -> StepResult:
        if self.stopped_by_person:
            return self._result("open", Kind.REFUSED, "stopped_by_person")
        if self.ended is not None:
            return self._result("open", Kind.REFUSED, SESSION_ENDED)
        if self.phase != "new":
            return self._result("open", Kind.REFUSED, "already_opened")
        if self._gen is None and not self.options_report.ok:
            # review 9, NOTE: options cannot change after the opening, so a session opened with
            # a refused option could never read; it is refused here, before anything is asked
            return self._result("open", Kind.REFUSED, "option_refused",
                                refused=dict(self.options_report.refused))
        first = self.pages_to_read()
        if (self._gen is None and first and 0 <= self.page < self.pages_in_chart()
                and not self.page_has_something_to_read() and self.page + 1 > first[0]):
            # review 9, NOTE: next_page() only goes forward; a job built on a page with nothing
            # to read, after a page that has something, would never reach that one (the window
            # builds the job on pages_to_read()[0])
            return self._result("open", Kind.REFUSED, "an_earlier_page_is_to_be_read_first",
                                page=self.page + 1, first_page=first[0])
        return self._begin("open", self._open())

    def _unacknowledged_markers(self) -> "list[Path]":
        """Review 9, NOTE: a strip move that may still wait is a state of the physical table:
        the markers of EVERY run of this project, and the app-level ones (any project, any run,
        a job without a run), not acknowledged yet."""
        found = se.project_markers(self.run) if self.run is not None else []
        if self.app_marker_place is not None:
            found += se.app_markers(*self.app_marker_place)
        return found

    def _open(self):
        sheet = self.sheet
        # 1 Dec 2026 (Basti): A CHART PRINTED WITH AIMING CROSSES (4.3.79 or earlier) IS
        # REFUSED here, before anything is opened, before any question is asked
        # and before any byte is sent: the crosses
        # are gone from i1iO charts and no text describes them any more. Its sheet is made
        # again (M-I1IO-CHART-HAS-CROSSES). `scan.aims_of` refuses it too (the second line).
        for k, pg in enumerate(sheet.get("pages") or []):
            if any(isinstance(a, dict) and a.get("target") == "cross"
                   for a in (pg.get("aim_points") or [])):
                raise StageFailed("chart_has_crosses", page=k + 1)
        # (every page: a 4.3.79 chart without crosses could keep them on a later page only)
        # 0. what a killed app left of a row nobody had judged or answered about (nothing sent)
        self._remove_leftovers()
        # 1. a strip move that may still wait (a marker from an earlier START): the person
        #    says the table was switched off and on since; the marker is kept, acknowledged
        markers = self._unacknowledged_markers()
        if markers:
            ans = yield Ask(Confirm.MARKER, {
                "markers": len(markers),
                # fix round 10 (B-1): markers left by a session the app never closed (a
                # crash, a kill, a power cut) rather than by a strip move
                "app_ended": sum(1 for m in markers if se.is_in_use_marker(m))})
            if ans != "switched off and on":
                raise PersonStopped("pending_marker_not_cleared", markers=len(markers))
            for m in markers:
                try:
                    se.acknowledged_path(m).write_text(
                        json.dumps({"acknowledged_by_person": "switched off and on"}),
                        encoding="utf-8")
                except OSError:
                    raise StageFailed("pending_marker_not_writable") from None
        # 2. the chart: an i1iO 2 with an i1Pro 2 (its own record; nothing is opened yet)
        if sheet.get("table_model") != CHART_TABLE or sheet.get("head_model") != CHART_HEAD:
            raise StageFailed("chart_not_for_i1io2_with_i1pro2",
                              table=sheet.get("table_model"), head=sheet.get("head_model"))
        # final fix round (crosses off): every page must name its three points to aim at
        # (three crosses, or three corner patches); checked here, before anything is opened,
        # never at the aims (the chart module gives a page whose corner patches cannot be
        # aimed at its crosses, so a chart ChromIQ made never fails this)
        for k, pg in enumerate(sheet.get("pages") or []):
            pts = pg.get("aim_points") or []
            if len(pts) != 3 or any(len(a.get("page_mm") or ()) != 2 for a in pts) or \
                    sorted(int(a.get("number", 0)) for a in pts) != [1, 2, 3]:
                raise StageFailed("chart_page_without_three_aim_points", page=k + 1)
        if self.hexagonal():
            # ITEM 80d: hexagonal patches, patch by patch only (the options already refuse
            # strips; this is the backstop, before anything is opened)
            if self.row_kind == "strip":
                raise StageFailed(sp.HEX_ROWS_REFUSED)
            self.diag.log("INFO", "chart: hexagonal patches ("
                                  + ("straight strips" if sheet.get("hex_turned")
                                     else "zigzag strips")
                                  + "), read patch by patch only")
        try:
            dual = self.dual is not None
            self.caps = cp.caps_for_sheet(sheet, dual) if dual else cp.caps_for_sheet(sheet)
            if self.only_locs is not None:
                # step 8, resume: the caps come from what is MISSING, not from the whole chart
                self.caps = (cp.caps_for_missing(sheet, self.only_locs, dual) if dual
                             else cp.caps_for_missing(sheet, self.only_locs))
        except cp.CapsRefused as exc:
            raise StageFailed(exc.reason, **exc.detail) from None
        # review 8, M-3: the CHART's pages (a resume's caps leave out the pages with nothing
        # missing, so their count is not the chart's)
        if not 0 <= self.page < self.pages_in_chart():
            raise StageFailed("page_not_in_chart", page=self.page + 1)
        self.diag.log("INFO", "caps derived from the chart: " + json.dumps(self.caps.as_dict()))
        # 3. the system's own lists (read only): the instrument, who holds the table, i1Profiler
        pf = self._preflight()
        self.preflight_seen = pf
        self.diag.log("INFO", "before opening: " + json.dumps(pf.as_dict(), default=str))
        if pf.system == "windows" and pf.x64_on_arm64:
            # review WIN2, F-S1: an x64 ChromIQ on a Windows for ARM computer can never drive the
            # table (it cannot load the ARM64 libusb0.dll), whatever the drivers' states: the
            # truthful message (use the ARM64 version) here, BEFORE the READY_TO_OPEN question,
            # never after the person has prepared the table for an opening that cannot come
            raise StageFailed("usb_open_refused",
                              message_id="M-I1IO-DRIVE-USB-NOT-ON-THIS-SYSTEM",
                              problem="windows-x64-on-arm64")
        if pf.system == "windows" and pf.table_driver.state == "none" and (
                pf.table_driver.detail.get("seen") is False
                or pf.table_driver.detail.get("present") is False):
            # review WIN2, F-M2: no table attached (never seen, or only remembered by Windows)
            # is "ChromIQ did not find the table", the same words as the opening's; an install
            # offer would lead into a window that lists no table
            raise StageFailed("usb_open_refused", message_id=tbl.NO_TABLE,
                              problem="windows-table-not-connected")
        if pf.system == "windows" and pf.table_driver.state != "libusb0":
            # the owner's ruling: on Windows the table is reached like ArgyllCMS's instruments,
            # through libusb-win32, which only the person's explicit choice installs for it.
            # 4.3.46 (owner, 2026-11-18): the window then offers that install (the ARM64 build
            # like x64; the x64 build on an ARM PC was refused above)
            raise StageFailed("driver_not_installed_for_table",
                              driver_state=pf.table_driver.state, **pf.table_driver.detail)
        if pf.system == "windows" and pf.instrument_driver.state == "none":
            # 4.3.46: the i1Pro 2 in the arm is its own USB device and needs the same driver
            # (ArgyllCMS reads it through libusb-win32); the window offers that install too
            raise StageFailed("driver_not_installed_for_instrument")
        if pf.instrument.state != "ok":
            raise StageFailed(f"instrument_{pf.instrument.state}", **pf.instrument.detail)
        if pf.i1profiler is True:
            raise StageFailed("i1profiler_running")
        if pf.holders.state == "held":
            raise StageFailed("table_held_by_another_program", **pf.holders.detail)
        if pf.holders.state == "kernel_driver_bound":
            raise StageFailed("table_held_by_a_kernel_driver", **pf.holders.detail)
        connected = pf.holders.detail.get("connected_not_blocking") or []
        if connected:
            # 4.3.97 (owner's ruling 2026-12-06): "connected" is not "opened"; logged, not refused
            self.diag.log("INFO", "before opening: connected to the table's USB entry, NOT "
                          "blocking (they have not opened it; START goes on): " + ", ".join(
                              f"{c.get('program')} ({c.get('how')})" for c in connected))
        if self._other_program is None:
            self._other_program = lambda system=pf.system: us.i1profiler_running(system)
        # 4. the tester's PRE_QUESTIONS (review of step 6, REQUIRED A): the person confirms the
        #    arm at its resting place and nothing on the bed but the sheet; else nothing opens
        ready = yield Ask(Confirm.READY_TO_OPEN, {"items": list(READY_TO_OPEN_ITEMS)})
        if ready not in ("yes", "arm out"):
            raise PersonStopped("not_ready_to_open")
        #: 4.3.48: the person said the arm is out over the table: after the opening the window
        #: asks where_is_the_arm() (one reading) before anything else, and nothing moves
        #: without its own hands-off GO
        self.opened_with_arm_out = ready == "arm out"
        # 5. the USB opening: ChromIQ's own library only; nothing sent before the descriptors
        try:
            self.transport = self._open_transport()
        except tbl.NotAvailable as exc:
            mid, problem = getattr(exc, "message_id", ""), getattr(exc, "problem", "")
            if pf.system == "windows" and pf.x64_on_arm64 and mid == tbl.DRIVER_NOT_INSTALLED:
                # review 446, W-M1, as revised 2026-11-18: the opening found the table without its
                # driver (or its libusb0.dll missing) in an x64 ChromIQ on a Windows for ARM
                # computer. An install cannot help that process: the truthful message instead
                raise StageFailed("usb_open_refused",
                                  message_id="M-I1IO-DRIVE-USB-NOT-ON-THIS-SYSTEM",
                                  problem="windows-x64-on-arm64-" + str(problem)) from None
            if pf.system == "windows" and mid == tbl.DRIVER_NOT_INSTALLED \
                    and problem == "no-libusb0-dll":
                # review 446, W-S3: Windows lists the table with libusb-win32 (the check before
                # the opening said so), but the driver's libusb0.dll is missing or gives no
                # backend: not "no driver", and the window says which
                raise StageFailed("driver_file_missing_for_table", problem=problem) from None
            if mid == "M-I1IO-DRIVE-BUSY":
                # 4.3.97: ChromIQ's own opening found the table in use (libusb ACCESS / BUSY at
                # the claim, before the first byte). The in-use message, naming the programs the
                # check before the opening saw (the "connected" ones are the likely holders);
                # its {holder} is filled there, which the usb_open_refused path cannot do
                raise StageFailed("table_held_by_another_program", message_id=mid,
                                  problem=problem, opening_refused_as_busy=True,
                                  programs=list(pf.holders.detail.get("programs") or [])
                                  + list(connected)) from None
            raise StageFailed("usb_open_refused", message_id=mid, problem=problem) from None
        except tbl.TransportError as exc:
            raise StageFailed("usb_open_failed", error=type(exc).__name__) from None
        self.diag.log("INFO", tbl.usb_summary(self.transport))
        self._write_in_use_markers()
        d = tbl.Table(self.transport, log=self.diag.log)
        self._table = d
        self.phase = "open"
        # part C's gate and caps are in place before the first line of the opening
        d.part = "C"
        d.front_y = None
        d.creep = False
        d.c_gate = cl.make_gate(d)
        # 4.3.54 (review S3): unrecorded speeds inside the frame only when "Row speed" is not 1.00
        d.row_speed_frame = abs(float(self.row_speed_factor) - 1.0) > 1e-9
        #: the dual row's phase ("lamp" / "uv") while it reads that pass; None otherwise
        d.dual_phase = None
        d.c_caps = (self.caps.lines, self.caps.moves)
        # final fix round, M-1: no movement line while a hands-off confirmation is owed
        d.motion_guard = self._motion_guard
        if hasattr(self.transport, "gate"):
            # the dual scan: the same classify, with the table's dual phase at the write
            # 2026-11-21 fix round (review m-5): the table-aware wire gate in every session (a
            # detour move only while the way home is sent, at the wire too)
            self.transport.gate = cl.make_wire_gate(d)
        d._touch_out = lambda: "asked after the step"
        state = d.opening()
        self._load_reach(d)
        out = {"table": state, "system": pf.system, "a0": d.a0_answer,
               "firmware": getattr(d, "firmware", None)}
        if d.mode_left_on:
            # 2026-11-21: an earlier ending left the aiming mode on: the window asks the
            # hands-off question and ChromIQ ends it the way i1Profiler does (repair_at_start;
            # for a just-switched-on table inside the start-up)
            out["aiming_mode_left_on"] = True
        if self.opened_with_arm_out:
            out["arm_out"] = True
        if pf.system == "windows":
            out["table_driver"] = "driver_installed"
        return out

    # ---- the start-up of a just-switched-on table ----------------------------------------------
    def start_up(self) -> StepResult:
        why = SESSION_ENDED if self.ended is not None else self._sending_ready()
        if why:
            return self._result("start_up", Kind.REFUSED, why)
        if self._table.state != "cold" or self._table.start_up_sent:
            return self._result("start_up", Kind.REFUSED, "table_not_just_switched_on")
        if self.instrument_out:
            return self._result("start_up", Kind.REFUSED, "instrument_not_in_the_arm")
        if self.stopped_by_person:
            return self._result("start_up", Kind.REFUSED, "stopped_by_person")
        if self._gen is None and self._stale_stop("start_up"):
            return self._result("start_up", Kind.REFUSED, STOPPED_BEFORE_THE_NEXT_MOVE,
                                by_person=True)
        return self._begin("start_up", self._start_up())

    def _start_up(self):
        d = self._table
        ans = yield Ask(Confirm.START_UP, {"guided": self.guided,
                                           "asks_about_the_arm": START_UP_ASKS_ABOUT_THE_ARM,
                                           "aiming_left_on": bool(getattr(d, "mode_left_on",
                                                                          False)),
                                           "a0_unknown": (d.a0_answer if getattr(
                                               d, "a0_unknown", False) else None)})
        if ans == "arm out":
            # 2026-11-21 fix round (review m-1): the start-up of a just-switched-on table with the
            # arm moved off its resting place IS recorded now (the table owner's N4: i0 4.86 /
            # 5.30 s, the arm at rest after it), so "the arm is out" no longer refuses it (the
            # page asked with job.START_UP_ASKS_ABOUT_THE_ARM on)
            self.opened_with_arm_out = True
            ans = "yes"
            self.diag.log("ANSWER", "start_up: the arm is out, said by the person: the start-up "
                                    "is sent as recorded (N4), the arm is read afterwards")
        if ans != "yes":
            d.close_for_sending("the table has just been switched on; you chose i1Profiler for "
                                "the start-up")
            raise PersonStopped("start_up_left_to_i1profiler")
        self._check_other_program()
        yield from self._hands_off("start_up")
        found = None
        try:
            d.run_cold_start()
        except Doubt as exc:
            if getattr(d, "f4_mixed", False) and d.start_up_took is not None and \
                    d.motions_sent == 1 and not d.motion_unconfirmed and d.link_lost_at is None:
                # last round: the start-up ran (i0 done in its window); only its four mode
                # answers differed. The table counts as started; the repair is offered (asked)
                d.cold_done = True
                d.cold_motions = d.motions_sent
                d.state = "warm"
                raise
            found = self._start_up_found_the_arm_out()
            if found is None:
                d.cold_failure = _cold_failure_kind(d, exc)
                raise
        if found is not None:
            # 4.3.52 (the owner's ruling; the tester: i1Profiler always repositions the arm at
            # its start): the start-up ran, its own reading before its homing found the arm
            # away from rest: a started table now, so the START rule applies; 2026-11-21: with
            # the aiming mode left on, i1Profiler's end of a job (it also ends the mode)
            if getattr(d, "mode_left_on", False):
                yield from self._repair_homing(found, "start_up")
            else:
                yield from self._start_homing(found)
            return {"start_up_took_s": round(d.start_up_took or 0.0, 3), "read_before_homing":
                    list(found), "brought_home_at_start": True}
        if getattr(d, "mode_left_on", False):
            # 2026-11-21: recording A (a0 511800): the start-up brought the arm home with the mode
            # still on; it is ended now with i1Profiler's end-of-job tail
            self._end_mode_at_rest()
            return {"start_up_took_s": round(d.start_up_took, 3),
                    "read_before_homing": d.cold_read, "aiming_mode_ended": True}
        return {"start_up_took_s": round(d.start_up_took, 3), "read_before_homing": d.cold_read}

    def _start_up_found_the_arm_out(self) -> "tuple[int, int] | None":
        """After a Doubt inside COLD_STEP: the place where its reading before the homing found
        the arm, when that is ALL that stopped it (i0 sent and reported done in its window, the
        mode flag read 00 four times, the reading outside START_GUARD the last line answered, the
        homing not sent); the table is then marked started (its i0 the only movement). Else
        None (the start-up's own failure pages apply)."""
        d = self._table
        reason = d.closed_reason or ""
        if not (reason.startswith(HOME_AFTER_STOP_REASONS) and d.start_up_sent
                and d.start_up_took is not None and d.motions_sent == 1
                and not d.motion_unconfirmed and d.link_lost_at is None
                and d.position_now is not None and d.arm_free is False
                and (not d.mode_on or getattr(d, "mode_left_on", False))
                and getattr(d, "read_at_line", None) == d.lines_sent):
            return None
        d.cold_done = True
        d.cold_stopped_at_place = True
        d.cold_motions = d.motions_sent
        d.cold_read = d.position_now
        d.state = "warm"
        d.log("DATA", f"the start-up is done: i0 took {d.start_up_took:.3f} s; its reading "
                      f"before the homing found the arm at {d.position_now}, not at rest")
        return d.position_now

    # ---- readiness (part C's ready(), as ids) ------------------------------------------------
    def _sending_ready(self) -> "str | None":
        if self.stopped_by_person:
            return "stopped_by_person"
        if self.phase != "open" or self._table is None:
            return "table_not_open"
        if self._table.closed_reason is not None:
            return "sending_closed"
        if self._table.motion_unconfirmed:
            return "movement_may_be_unfinished"
        return None

    def _ready(self, step: str) -> "str | None":
        if self.ended is not None and step != "home":
            # review 8, B-1: the session has ended (saved, discarded, nothing read): the person
            # believes it is over and may reach for the sheet; only the offered homing is left,
            # and it asks its own hands-off GO
            return SESSION_ENDED
        why = self._sending_ready()
        if why:
            return why
        d = self._table
        if d.state == "cold":
            return "table_not_started"
        if getattr(d, "mode_left_on", False):
            # 2026-11-21: the aiming mode found left on is ended first (repair_at_start)
            return "aiming_mode_left_on"
        key = self.STAGE_KEY[step]
        if self.instrument_out and step != "calibrate":
            return "instrument_not_in_the_arm"
        if self.report_due is not None and step != "home":
            return "report_due"
        if self.only_home and step != "home":
            return "only_the_homing_now"
        if key in ("d1", "dz", "row") and not self.page_has_something_to_read():
            # review 8, M-3: resume / refinement: a page with nothing missing is never aligned
            # or read (the caps from the missing patches hold nothing for it); next_page()
            # goes past it
            return "nothing_missing_on_this_page"
        if key in ("c1", "c2", "row"):
            return self._reading_ready(step)
        # 4.3.53 fix round (inventory D8): no "ran as often as a page allows" any more: the
        # person decides how often a step is tried again (aiming again, homing, ...); each run
        # beyond the first adds its own lines to the session's caps (_grant_for_run), so the
        # runaway protection still holds for every single run
        rest = self.at_rest() or self.unread_rest() or self.parked()
        if step == "park" and not rest:
            return "arm_not_at_rest"
        if step == "align" and not (rest or (d.arm_free is True and d.mode_on)):
            return "arm_not_at_rest_or_free_after_alignment"
        if step == "creep":
            if self.needs_aims():
                return "needs_alignment"
            if not self.out_known() and d.arm_free is not True:
                return "arm_not_out_on_the_sheet"
            if self.front_need is None:
                return "sheet_does_not_reach_the_front_zone"
            if self.front_reached() >= self.front_need:
                return "front_zone_confirmed_already"
        if step == "home" and not (self.out_known() or d.arm_free is True):
            return "arm_not_out_on_the_table"
        if step == "home" and self._nothing_moved_yet():
            # 4.3.51, the START rule: an arm found out at a START is offered only the START's
            # own homing (home_after_stop), never the usual homing's wider region
            return self._home_after_stop_why() or "arm_not_at_rest"
        if step == "home" and d.position_now is not None and \
                not homing_starts_here(d.position_now, d.arm_free):
            # 4.3.52: a HELD arm is offered the homing from everywhere but the back strip beside
            # the white tile's holder (in_back_strip, a physical reason). A free arm may have
            # been moved by hand since its last reading; its homing reads it afresh and decides
            # then, as before.
            return "arm_in_the_back_strip"
        return None

    def _check_other_program(self) -> None:
        if self._other_program is not None and self._other_program() is True:
            self._table.close_for_sending("i1Profiler was started during the session")
            raise Stopped("other_program_started")

    def _stage(self, step: str, body, go: bool = True) -> StepResult:
        """*go*: the step moves the arm, so the page's hands-off GO applies (a calibration and
        the tile reading move nothing, as the tester's C1 and C2)."""
        if self._gen is not None:
            return self._begin(step, None)
        why = self._ready(step)
        if why:
            return self._result(step, Kind.REFUSED, why)
        if self._stale_stop(step):
            return self._result(step, Kind.REFUSED, STOPPED_BEFORE_THE_NEXT_MOVE, by_person=True)

        def gen():
            ask_go = go() if callable(go) else go
            if ask_go and (self._go_page != self.page or self._hands_off_due):
                # once per page (the owner's ruling: no question after every step); the first
                # moving step of a page asks it, with the hands-off reminder the window shows
                ans = yield Ask(Confirm.GO, {"step": step, "page": self.page + 1})
                if ans != "yes":
                    raise PersonStopped("person_chose_back")
                self._go_page = self.page
                if step == "home":
                    # review 8, S-1: the homing is the way back a stop leads to; its fresh GO
                    # is the stop's effect, so a stop pressed before it is used up here
                    self._pause_stop = False
            self._check_other_program()
            key = self.STAGE_KEY[step]
            self.runs[(self.page, key)] = self.runs.get((self.page, key), 0) + 1
            self._grant_for_run(key)
            self._start_block(step)
            try:
                out = yield from body()
            finally:
                self._table.current_step = None
                if step == "home":
                    # review 9, NOTE: a stop pressed while the homing ran is answered by the
                    # homing itself (the way back a stop leads to); it does not outlive it
                    # (the next movement asks GO anyway: the stop cleared it)
                    self._pause_stop = False
            return out
        return self._begin(step, gen())

    # ---- the steps ---------------------------------------------------------------------------
    def park(self) -> StepResult:
        return self._stage("park", self._park)

    def align(self) -> StepResult:
        # final fix round, M-1: when the sheet is to be laid, its question IS the hands-off
        # confirmation (the person lays the sheet, takes the hands away and says so; the arm
        # moves right after it), so no GO is asked before it: a GO first, then "lay the
        # sheet", then a move, was the order review 13 found unsafe
        return self._stage("align", self._align, go=self._align_asks_go)

    def _align_asks_go(self) -> bool:
        d = self._table
        return d is not None and d.arm_free is True and d.mode_on

    def creep(self) -> StepResult:
        return self._stage("creep", self._creep)

    def home(self) -> StepResult:
        return self._stage("home", self._home)

    # ---- 4.3.48: where the arm is at a START, and the homing after a stop ----------------------
    def where_is_the_arm(self) -> StepResult:
        """After an opening the person answered "arm out": ONE position reading (``;p025``, the
        line a calibration's own rest check sends first), nothing moves. At its resting place:
        ok, and the measurement goes on as usual. Elsewhere: refused ``arm_not_at_rest`` with the
        true state; the way back then says whether ChromIQ may bring it home (HOME_OFFERED, the
        usual homing with its own hands-off GO) or not."""
        step = "where_is_the_arm"
        if self._gen is not None:
            return self._begin(step, None)
        why = SESSION_ENDED if self.ended is not None else self._sending_ready()
        if why:
            return self._result(step, Kind.REFUSED, why)
        if self._table.state == "cold":
            return self._result(step, Kind.REFUSED, "table_not_started")
        if getattr(self._table, "mode_left_on", False):
            return self._result(step, Kind.REFUSED, "aiming_mode_left_on")
        return self._begin(step, self._where_is_the_arm())

    def _where_is_the_arm(self):
        d = self._table
        self._step("locate", 1, 0)
        try:
            p = d.position()
        finally:
            d.current_step = None
        d.log("DATA", f"where the arm is at the start: {p}")
        if not (tbl.REST_GUARD.contains(p) and d.arm_free is False and not d.mode_on):
            if self._start_homing_why() is None:
                # 4.3.52: the START rule: brought home from wherever it stands
                yield from self._start_homing(p)
                return {"read": d.position_now, "at_rest": True, "brought_home": True}
            raise StageFailed("arm_not_at_rest", read=p, at_start=True)
        return {"read": p, "at_rest": True}

    # ---- 4.3.52: THE START RULE, BY STATE, NOT BY PLACE ----------------------------------------
    # The project owner, 2026-11-20, after reading the 4.3.51 note to the table owner: "reading
    # your reply to the table owner it seems you are overly cautious again. do you really think
    # it matters for i1profiler or the table how far out the arm is whether the app brings it to
    # home or not? what else should it do if it is not in the place where it is expected?"
    # A STARTED table (a0 130000, or a start-up that ran), the arm HELD (not free), the aiming
    # mode OFF, the arm not at its resting place: ChromIQ brings it home from wherever it stands
    # with i1Profiler's own start homing (s0 p0 i1 s0, the owner's start-up capture of 19 Nov
    # 2026: the same four lines with the arm at rest and 76 mm out), then one reading that must
    # find it at rest. With the guidance on, after the one hands-off question; with it off,
    # after the countdown, and the measurement goes on by itself. Only the back strip beside
    # the white tile's holder (in_back_strip) is a place; everything else that keeps the homing
    # back is a STATE: a free arm or the aiming mode on, an unknown status answer, a table that
    # does not answer, a movement that may be unfinished, a link that was lost.

    def _found_out_not_after_own_move(self) -> bool:
        """The reading that found the arm away from rest is not the arrival of ChromIQ's own
        movement (a homing that reported done and did not arrive is a mechanical doubt, safety
        review 448 MUST-1): nothing moved yet in this sitting, or the table's own start-up was
        the only movement (its recorded reading before its homing found the arm out), or the
        arm was read since ChromIQ's last movement (it was moved by hand since)."""
        d = self._table
        if d.start_up_sent:
            if not d.cold_done:
                return False
            if getattr(d, "cold_stopped_at_place", False) and d.motions_sent == d.cold_motions:
                return True
        elif d.motions_sent == 0:
            return True
        return getattr(d, "read_is_arrival", True) is False

    def _start_homing_why(self) -> "str | None":
        """None when the START rule's homing may be sent now (the job's own check, used for the
        question and again right before the homing); else why not (an id)."""
        return self._home_after_stop_why()

    def _start_homing(self, found):
        """The START rule's homing, from inside the step that found the arm away from rest:
        the hands-off question (with the guidance off: the countdown), then
        :meth:`_home_at_start`. With the sending stopped at the place check (the alignment's own
        homing, the start-up's reading), it is opened for exactly the homing's lines and, when
        the arm is then read at rest, for the rest of the measurement: the table is then a
        started table at rest, as at any START. A homing that does not end at rest is a fault
        (``start_homing_failed``): nothing more is sent, the window shows the failure page."""
        d = self._table
        stage = self._block["stage"] if self._block is not None else "start"
        moved = None
        ans = yield Ask(Confirm.GO, {"step": "home_at_start", "page": self.page + 1,
                                     "at_start": True, "inline": True})
        self._start_case_answer(ans)
        if ans != "yes":
            raise PersonStopped("person_chose_back")
        why = self._start_homing_why()          # nothing may have changed while it was asked
        if why:
            raise StageFailed(why)
        self._check_other_program()
        self._home_after_stop_tried = True
        stopped_because = d.closed_reason
        if stopped_because is not None:
            d.reopen_for_homing(stopped_because, cp.HOME_DETOUR)
        declined = False
        try:
            # 4.3.57 (item 21): the arm moved further than its creep while the question
            # waited: read again (done) and ask again, instead of ending the measurement
            asked_again = 0
            while True:
                try:
                    self._home_at_start(found, stage)
                    break
                except _MovedWhileAsked as mv:
                    try:
                        found, asked_again = (yield from self._ask_again_after_a_move(
                            mv, "home_at_start", asked_again,
                            {"at_start": True, "inline": True}))
                    except PersonStopped:
                        declined = True
                        raise
        except BaseException:
            # fix round (review F2): "Not now" to the question asked AGAIN is the person's
            # choice, the same as a "no" to the first one: nothing was sent that moves, so the
            # homing did not fail and the flag (the window's "did not bring the arm home"
            # page) stays off
            if not declined:
                self.start_homing_failed = True
            if stopped_because is not None:
                d.close_for_sending(
                    "the person chose not to bring the arm home after it moved; nothing more "
                    "is sent in this measurement" if declined else
                    "the homing at the start did not end at the resting place; nothing more "
                    "is sent in this measurement")
            raise
        finally:
            d.current_step = None
        if stopped_because is not None:
            d.reopen_after_homing()
        self.brought_home_at_start += 1
        how = stopped_because or "the sending was open"
        d.log("DATA", f"brought home at the start from {found} ({how}); the measurement goes on")

    def _home_after_stop_why(self) -> "str | None":
        """None when ChromIQ may bring the arm home with the START rule's homing now; else why
        not. From the table's answers only. 4.3.52: STATES only, and the one physical place."""
        d = self._table
        if d is None or self.phase != "open":
            return "table_not_open"
        if self._home_after_stop_tried:
            return "tried_already"
        if d.link_lost_at is not None:
            return "link_lost"
        if d.motion_unconfirmed or d.closed_reason == "a scan move may be pending" or (
                d.last_move and d.last_move[0] == "scan move" and d.last_move[1] is None):
            return "movement_may_be_unfinished"
        if d.state == "cold" or (d.start_up_sent and not d.cold_done):
            return "table_not_started"
        reason = d.closed_reason
        # also with the sending still open (the arm found out by the white's rest check or the
        # "arm out" reading); a stop counts only at a place check
        if reason is not None and not reason.startswith(HOME_AFTER_STOP_REASONS):
            return "stop_not_at_a_place_check"
        if not self._found_out_not_after_own_move():
            # safety review 448, MUST-1, kept (a STATE): the reading that found the arm out is
            # the first one after ChromIQ's own movement (a homing reported done that did not
            # arrive): a mechanical doubt, never an offer
            return "moved_in_this_sitting"
        if self.stopped_by_person:
            return "stopped_by_person"
        if self.instrument_out:
            return "instrument_not_in_the_arm"
        p = d.position_now
        if p is None or getattr(d, "read_at_line", None) != d.lines_sent:
            # the reading the stop came with must be the last line the table answered
            return "no_fresh_position_reading"
        if d.arm_free is not False or d.mode_on:
            return "arm_not_held"
        if tbl.REST_GUARD.contains(p):
            return "at_rest"
        if geo.homing_detour(p) is None:
            # 2026-11-21: the back strip itself has the vendor's way out (R1); only a place in it
            # beyond the left end of the target area has none
            return "arm_in_the_back_strip"
        return None

    def home_after_stop(self) -> StepResult:
        """The START rule's homing as a step of its own: offered on a page after the person
        declined the question inside a step, or after the ending (the way back
        HOME_AFTER_STOP). The same lines as inside a step (:meth:`_home_at_start`), after its
        own hands-off GO (always asked: the person chose to wait), once per sitting. With the
        sending stopped at a place check, the table module lets exactly the homing's lines
        through (``Table.reopen_for_homing``); when the arm is then read at rest and the
        measurement has not ended, the measurement goes on."""
        step = "home_after_stop"
        if self._gen is not None:
            return self._begin(step, None)
        why = self._home_after_stop_why()
        if why:
            return self._result(step, Kind.REFUSED, why)
        return self._begin(step, self._home_after_stop())

    def _home_after_stop(self):
        d = self._table
        found = d.position_now
        ans = yield Ask(Confirm.GO, {"step": "home_after_stop", "page": self.page + 1,
                                     "after_a_stop": d.closed_reason is not None,
                                     "at_start": True, "form": "start"})
        self._start_case_answer(ans)
        if ans != "yes":
            raise PersonStopped("person_chose_back")
        why = self._home_after_stop_why()       # nothing may have changed while it was asked
        if why:
            raise StageFailed(why)
        if self._other_program is not None and self._other_program() is True:
            raise StageFailed("i1profiler_running")
        self._home_after_stop_tried = True
        stopped_because = d.closed_reason
        if stopped_because is not None:
            d.reopen_for_homing(stopped_because, cp.HOME_DETOUR)
        self.runs[(self.page, "f")] = self.runs.get((self.page, "f"), 0) + 1
        self._grant_for_run("f")
        self._start_block("home_after_stop")
        goes_on = False
        declined = False
        try:
            asked_again = 0
            while True:                     # 4.3.57 (item 21), as in _start_homing
                try:
                    self._home_at_start(found, "home_after_stop")
                    break
                except _MovedWhileAsked as mv:
                    try:
                        found, asked_again = (yield from self._ask_again_after_a_move(
                            mv, "home_after_stop", asked_again,
                            {"after_a_stop": stopped_because is not None, "at_start": True,
                             "form": "start"}))
                    except PersonStopped:
                        declined = True     # fix round (review F2), as in _start_homing
                        raise
            goes_on = self.ended is None
        except BaseException:
            if not declined:
                self.start_homing_failed = True
            raise
        finally:
            d.current_step = None
            if stopped_because is not None:
                if goes_on:
                    d.reopen_after_homing()
                else:
                    d.close_for_sending("the homing after the stop has ended; nothing more is "
                                        "sent in this measurement")
        if goes_on:
            self.brought_home_at_start += 1
        d.log("DATA", f"brought home from {found} ({stopped_because or 'the sending was open'})"
                      f"{'; the measurement goes on' if goes_on else ''}")
        return {"read": d.position_now, "after": stopped_because, "form": "start",
                "goes_on": goes_on}

    def _home_at_start(self, found, stage: str) -> None:
        """i1Profiler's own homing right after its opening, s0 p0 i1 s0 (the owner's start-up
        capture of 19 Nov 2026, decode_full L60-71 from (1102, 48) in 0.352 s and L145-156 from
        (1098, 810) in 1.312 s, both status 0; no f0: the aiming mode was off), then one reading
        that must find the arm at rest. The SAME lines from every place (4.3.52): the reading
        right before i1 must lie where the arm was found (within 5 units: a held arm moved while
        the question was shown is a doubt, nothing moves) and not in the back strip."""
        d = self._table
        self._step(f"{stage}_start", *cp.HOME_DETOUR)
        d.exchange("status")
        got = d.position()
        if found is not None and not _near(got, found):
            # 4.3.57 (item 21): a held arm creeps by itself (tbl.HELD_ARM_CREEP_UNITS, measured
            # 1.3 mm); within HELD_ARM_MOVED_UNITS that is its own creep and the homing goes on
            # from the new reading (the homing does not depend on where the arm is); beyond it,
            # nothing is sent and the hands-off question is asked again (the caller)
            if got is None or not _near(got, found, tbl.HELD_ARM_MOVED_UNITS):
                raise _MovedWhileAsked(found, got)
            d.log("DATA", f"the held arm crept from {tuple(found)} to {tuple(got)} while the "
                          f"question waited (within {tbl.HELD_ARM_MOVED_UNITS} units, its own "
                          "creep): the homing starts from there")
        # 2026-11-21: the vendor's way home first where it was recorded (the back strip, the
        # far side): geometry.homing_detour; the back strip is no longer refused
        got = self._way_home(got)
        window, timeout = homing_window(got)
        try:
            d.c_exchange(tbl.WIRE["home"], 0, window=window, timeout=timeout,
                         late_is_doubt=False)
        except tbl.MoveOutside as exc:
            p = d.position()
            if not tbl.REST_GUARD.contains(p):
                d.outside_at = p
                raise d._doubt(f"after a homing that took {exc.took:.2f} s (outside "
                               f"{exc.lo:.2f}-{exc.hi:.2f} s) the arm reads {p}") from None
            # 4.3.52 (re-review 4.3.51, N4): outside its time but read at rest: it is home
            # (logged; the measurement goes on, not the generic "did not do this step" page)
            d.log("DATA", f"the homing at the start took {exc.took:.2f} s (outside "
                          f"{exc.lo:.2f}-{exc.hi:.2f} s); the arm reads {p}, at its resting place")
            d.state = "homed"
            return
        d.exchange("status")
        p = d.position()
        if not tbl.REST_GUARD.contains(p):
            d.outside_at = p
            raise d._doubt(f"after the homing the arm reads {p}, not at its resting place")
        d.state = "homed"

    def _ask_again_after_a_move(self, mv: "_MovedWhileAsked", step: str, asked_again: int,
                                extra: dict):
        """4.3.57 (item 21): the held arm read beyond its own creep right before a homing (only
        s0 p0 were sent). The hands-off question again, saying how far the arm moved, with the
        new reading as where it was found; the rest of the sitting guided (a hand may have been
        on the arm). After MOVED_ASK_AGAIN_MAX such questions: the old doubt (nothing more is
        sent). Returns (the new place, the count). A generator."""
        d = self._table
        if asked_again >= MOVED_ASK_AGAIN_MAX or mv.now is None:
            raise d._doubt(str(mv))
        asked_again += 1
        dx, dy = int(mv.now[0] - mv.found[0]), int(mv.now[1] - mv.found[1])
        d.log("DATA", f"{mv}: it moved ({dx}, {dy}) units while the question waited, more than "
                      f"its own creep ({tbl.HELD_ARM_MOVED_UNITS} units); nothing moved, the "
                      f"question is asked again ({asked_again} of {MOVED_ASK_AGAIN_MAX})")
        self._turn_guided("the held arm moved while a question waited")
        detail = {"step": step, "page": self.page + 1, "moved_while_asked": True,
                  "moved_mm": round(max(abs(dx), abs(dy)) / 10.0, 1),
                  "found": list(mv.found), "now": list(mv.now), **extra}
        ans = yield Ask(Confirm.GO, detail)
        self._start_case_answer(ans)
        if ans != "yes":
            raise PersonStopped("person_chose_back")
        # the same STATE checks as before the first question (this homing is the one already
        # agreed, so "tried already" is not a reason; an arm that crept to rest is homed too)
        tried, self._home_after_stop_tried = self._home_after_stop_tried, False
        try:
            why = self._start_homing_why()
        finally:
            self._home_after_stop_tried = tried
        if why and why != "at_rest":
            raise StageFailed(why)
        self._check_other_program()
        return tuple(mv.now), asked_again

    def _note(self, note, step: "str | None", about: str) -> "dict | None":
        """The person's own words, into the log (a NOTE line) and into the result block of the
        step they belong to (rewritten), with the time and the step id. An empty note changes
        nothing; a note is never required."""
        text = clean_note(note)
        if not text:
            return None
        d = self._table
        entry = {"words": text, "by": "the person, in their own words", "about": about,
                 "step": step, "t": round(d.t.now(), 3) if d is not None else None}
        self.diag.log("NOTE", f"the person's own words ({about}, step {step or '-'}): {text}")
        b = self._block if self._block is not None else getattr(self, "_last_block", None)
        if b is not None:
            b.setdefault("notes", []).append(entry)
            if b is not self._block:
                self.diag.write_json(f"{b['folder']}/result.json", b)
        else:
            self.session_notes.append(entry)
        return entry

    def add_note(self, note) -> StepResult:
        """The person's words at the end of a session that stopped or failed (or any time)."""
        entry = self._note(note, getattr(self, "_last_block", {}) and
                           self._last_block.get("stage"), "added")
        return self._result("note", Kind.OK, "" if entry else "empty_note")

    def report_after_step(self, answer: str, note=None) -> StepResult:
        """The asking mode's report (the same as answer(REPORT_AFTER_STEP, answer)), with an
        optional note in the person's own words."""
        if self.report_due is None:
            return self._result("report", Kind.REFUSED, "no_report_due")
        step = self.report_due
        res = self._report(answer)
        if res.ok:
            self._note(note, step, f"report: {answer}")
        return res

    def _report(self, value: str) -> StepResult:
        step = self.report_due
        if value not in CHOICES[Confirm.REPORT_AFTER_STEP]:
            return self._result("report", Kind.REFUSED, "not_one_of_the_choices",
                                choices=list(CHOICES[Confirm.REPORT_AFTER_STEP]))
        self.report_due = None
        # final fix round, M-1: "As described" is the hands-off confirmation (its page says so
        # and names the move that follows); any other answer makes the next movement ask GO
        self._hands_off_due = (Confirm.REPORT_AFTER_STEP, value) not in HANDS_OFF_ANSWERS
        self.person_answers += 1
        if self._hands_off_due:
            self._countdown_owed = True     # 4.3.53 fix round (MUST-1): a person answered
        self._mark_answered()
        self.reports.append((step, value))
        self.notes.append((f"{step}: report", value))
        self.diag.log("ANSWER", f"{step}: report_after_step -> {value}")
        if value != "as described":
            # review 8, M-1: the person who saw something wrong is the one most likely to reach
            # onto the bed: the homing that is left asks the hands-off GO again
            self._go_page = None
            if step == "start_up":
                self.report_start_up_wrong()
            else:
                self.restrict_to_homing(f"the person's report after {step}: {value}")
        return self._result("report", Kind.OK, "", after=step, answer=value)

    def report_problem(self, kind: str, note=None) -> StepResult:
        res = self._report_problem(kind)
        if kind in PROBLEM_KINDS:
            self._note(note, self.problems[-1][1] if self.problems else None,
                       f"problem: {kind}")
        return res

    def _report_problem(self, kind: str) -> StepResult:
        """B' (the owner's ruling): the person reports a problem, AT ANY TIME and in every state:
        while a step waits for a confirmation, while a line is on its way (from another thread),
        between steps, before the opening and after it. Never lost: it is kept in
        :attr:`problems` and logged, and it acts at once.

        * "stop now": nothing more is ever sent (the line on its way is finished, as the table
          module never cuts one in half); the true state and the way back are returned
          (switch off first when a movement may be waiting). Nothing more is opened either.
        * "something looked or sounded wrong": nothing more moves except the homing (after the
          start-up, with nothing moved since: nothing more is sent at all, as tester 0.6.0);
          a step waiting for a confirmation ends there; a running creep stops at its next
          pause."""
        d = self._table
        step = self._gen_step
        if kind not in PROBLEM_KINDS:
            return self._result("problem", Kind.REFUSED, "not_one_of_the_choices",
                                choices=list(PROBLEM_KINDS))
        self.problems.append((kind, step, d.lines_sent if d is not None else 0))
        self._turn_guided(f"problems: {kind}")
        self.diag.log("ANSWER", f"problem reported{f' during {step}' if step else ''}: {kind}")
        self.diag.trip(f"a problem was reported: {kind}")
        self._press_cancel("a problem was reported")
        waiting = self._gen is not None and self._pending is not None
        start_up_wrong = (d is not None and d.cold_done and d.motions_sent == d.cold_motions)
        if kind == PROBLEM_STOP_NOW or d is None or start_up_wrong:
            self.stopped_by_person = True
            if kind != PROBLEM_STOP_NOW and start_up_wrong:
                self.report_start_up_wrong()
            if d is not None:
                d.request_stop()
            if waiting:
                self._close_waiting(step)
            if d is not None and (self._gen is None or waiting):
                d.close_for_sending("stopped by you")
            return self._result("problem", Kind.STOPPED, "stopped_by_person", problem=kind,
                                during=step)
        self.restrict_to_homing(f"the person reported: {kind}")
        self._pause_stop = True
        if waiting:
            self._close_waiting(step, kind=Kind.REFUSED, reason="problem_reported")
        return self._result("problem", Kind.OK, "only_the_homing_now", problem=kind,
                            during=step)

    def _close_waiting(self, step, kind=Kind.STOPPED, reason="cancelled_by_person") -> None:
        gen, self._gen, self._pending = self._gen, None, None
        try:
            gen.close()
        except BaseException:         # noqa: BLE001
            pass
        if kind == Kind.STOPPED and self._table is not None:
            self._table.close_for_sending("stopped by you")
        self._end_block(self._result(step, kind, reason))
        self._gen_step = None

    def restrict_to_homing(self, why: str) -> None:
        """The person reported that the table or the arm did something wrong (part C's
        ASK_ARM_WRONG): nothing more moves in this sitting except the homing, and that homing
        asks the hands-off GO again (review 8, M-1: also when no step was waiting)."""
        self.only_home = True
        self._go_page = None
        self._turn_guided("only_home")
        if self._table is not None:
            self._table.log("DATA", f"only the homing from now on: {why}")

    def report_start_up_wrong(self) -> None:
        """The person saw or heard something wrong during the start-up: nothing more is sent."""
        if self._table is not None:
            self._table.close_for_sending("you saw or heard something wrong during the start-up")

    def note(self, question_id: str, answer: str) -> None:
        """An answer kept for the diagnostics only (it gates nothing)."""
        self.notes.append((question_id, answer))
        self.diag.log("ANSWER", f"{question_id} -> {answer}")

    def person_answered(self, question_id: str, answer: str = "") -> None:
        """Final fix round, M-1: the person answered one of the WINDOW's own questions (the
        a "Go on", "Next step", the problem page...). As after any of the job's
        questions, the next movement asks the hands-off GO first, unless the answer is itself
        that confirmation (``HANDS_OFF_WINDOW_ANSWERS``). Ignored while a step runs (its GO was
        given before it started; a page answered then is not a question at the table)."""
        self.notes.append((question_id, answer))
        if self._gen is not None and self._pending is None:
            self.diag.log("ANSWER", f"{question_id} -> {answer} (while a step runs)")
            return
        self._hands_off_due = (question_id, answer) not in HANDS_OFF_WINDOW_ANSWERS
        self.person_answers += 1
        if self._hands_off_due:
            # 4.3.53 fix round (MUST-1): a person answered the window's own page: the next
            # movement has its countdown (guidance off) or its GO (guided)
            self._countdown_owed = True
        self._mark_answered()
        self.diag.log("ANSWER", f"{question_id} -> {answer}"
                      + ("" if self._hands_off_due else " (the hands-off confirmation)"))

    def _hands_off(self, step: str, **detail):
        """Final fix round, M-1: before a movement inside a step, the hands-off GO when a
        question was answered since the last one (a generator; asks nothing otherwise)."""
        if not self._hands_off_due:
            return
        ans = yield Ask(Confirm.GO, {"step": step, "page": self.page + 1,
                                     "after_a_question": True, **detail})
        if ans != "yes":
            raise PersonStopped("person_chose_back")
        self._go_page = self.page

    def _motion_guard(self) -> "str | None":
        """The table module's last check before any movement line (a bug guard: the steps ask
        GO themselves)."""
        if self._hands_off_due:
            why = "a movement before the hands-off confirmation that follows a question"
            HANDS_OFF_BREACHES.append(f"{self._gen_step}: {why}")
            del HANDS_OFF_BREACHES[:-50]
            return why
        return None

    def next_page(self) -> StepResult:
        """The next sheet of the chart (only with the arm at rest: every page is aligned on its
        own)."""
        why = SESSION_ENDED if self.ended is not None else self._sending_ready()
        if why:
            return self._result("next_page", Kind.REFUSED, why)
        if self.report_due is not None:
            return self._result("next_page", Kind.REFUSED, "report_due")
        if not (self.at_rest() or self.unread_rest() or self.parked()):
            return self._result("next_page", Kind.REFUSED, "arm_not_at_rest")
        # review 8, M-3: the chart's pages, numbered as the chart numbers them; in a resume or
        # a refinement the pages with nothing missing are passed over (never aligned, so the
        # caps derived from the missing patches stay right)
        later = [pg for pg in range(self.page + 1, self.pages_in_chart())
                 if self.page_has_something_to_read(pg)]
        if not later:
            return self._result("next_page", Kind.REFUSED, "no_more_pages")
        skipped = [pg + 1 for pg in range(self.page + 1, later[0])]
        self._say_where_the_arm_stood()
        self.page = later[0]
        self.alignment = self.fit = None
        # 4.3.118: the next sheet is laid now: the last page's aims are not left for later
        self._aims_snapshot = None
        self.aims_reused = None
        self.aims_void = False
        self.front_need = None
        return self._result("next_page", Kind.OK, page=self.page + 1, passed_over=skipped)

    def _say_where_the_arm_stood(self) -> None:
        """4.3.124 (``arm_place.py``): this page is done and the arm at rest (or the table let go
        of): one block in the app log, from a thread of its own. Changes nothing."""
        if self.arm_log is not None:
            self.arm_log.page_done(self.page, sum(
                v == "read" for v in self.row_status.get(self.page, {}).values()))

    def pages_in_chart(self) -> int:
        return len(self.sheet.get("pages", []))

    def page_has_something_to_read(self, page: "int | None" = None) -> bool:
        """Whether a page (0-based; None: this one) has a patch this session reads: every page
        when the whole chart is read; in a resume or a refinement only a page with a missing
        patch."""
        pg = self.page if page is None else page
        if self.only_locs is None:
            return True
        try:
            strips = self.sheet["pages"][pg]["strips"]
        except (KeyError, IndexError, TypeError):
            return False
        return any(q.get("loc") in self.only_locs for st in strips for q in st["patches"])

    def pages_to_read(self) -> "list[int]":
        """The pages (1-based, the chart's numbers) with something to read in this session."""
        return [pg + 1 for pg in range(self.pages_in_chart())
                if self.page_has_something_to_read(pg)]

    # ---- helpers (part C's, the questions turned into confirmations) --------------------------
    def _step(self, key: str, lines: int, moves: int) -> None:
        st = _CStep(key, lines, moves)
        self._table.current_step = st
        self._table.step_lines = self._table.step_motions = 0

    def _soft_stop(self) -> None:
        """B': a problem reported while a step runs ends it at the next point the job controls
        (between two recorded steps, before a computed move); the recorded step on its way is
        never cut (the table module runs it whole), and the homing stays possible."""
        if self._pause_stop and self.only_home and self._gen_step not in ("home", None):
            self._pause_stop = False
            raise PersonStopped("problem_reported")

    def _run_b(self, step) -> None:
        self._soft_stop()
        d = self._table
        if step.key == "b_home" and d.state not in C_HOME.needs:
            d.state = "homed"
        d.run_step(C_HOME if step.key == "b_home" else step)

    def _check_rest(self, what: str):
        self._step(f"{self._block['stage']}_rest", 1, 0)
        p = self._table.position()
        self._table.log("DATA", f"{what}: the arm reports {p}")
        if not tbl.REST_GUARD.contains(p):
            self._table.outside_at = p
            raise StageFailed("arm_not_at_rest", read=p)
        return p

    def _home_first_or_start_homing(self):
        """4.3.52: the alignment's own first homing (C_HOME, its p0 must read START_GUARD). When
        that reading finds the arm away from rest where the START rule applies, the table module
        has stopped the sending at that place check; the arm is brought home with the START
        rule's homing (the sending opened for its lines only, then again for the measurement),
        and the alignment's own homing runs again, from rest, as recorded."""
        try:
            self._run_b(C_HOME)
            return
        except Doubt:
            d = self._table
            if not (d.closed_reason or "").startswith(HOME_AFTER_STOP_REASONS) or \
                    self._start_homing_why() is not None:
                raise
            found = d.position_now
        yield from self._start_homing(found)
        self._run_b(C_HOME)

    def _rest_or_start_homing(self, what: str):
        """4.3.52: the rest check before a step that needs the arm at rest; an arm found away
        from rest where the START rule applies (``_start_homing_why``) is brought home first,
        inside the step, and the step goes on (not a refusal, not a fault)."""
        try:
            return self._check_rest(what)
        except StageFailed as exc:
            if exc.reason != "arm_not_at_rest" or self._start_homing_why() is not None:
                raise
            found = exc.detail.get("read")
        yield from self._start_homing(found)
        return self._table.position_now

    # ---- 4.3.53: the ground this table is known to reach (FOR THE SAFETY REVIEW) ------------
    def known_ground_x(self) -> "tuple[int, int]":
        """(right, left) X this table is known to reach: the vendor's own motor targets and
        what this table's opening has been read at, free or under motor (the reach record,
        this sitting included). geometry.known_x."""
        r = self.reach
        return geo.known_x(r.right_end_x if r is not None else None,
                           r.left_x if r is not None else None)

    def _row_ends_beyond(self, *pts) -> "list[str]":
        """Which sides of the known ground the points *pts* (a strip row's start and end)
        lie beyond: "right side", "left side", "front" (beyond what this sitting has confirmed
        with the creep or from this table's motors). Empty: the row runs on known ground and
        is read at once, as i1Profiler reads it."""
        right, left = self.known_ground_x()
        d = self._table
        front = max(geo.MEASURING_AREA.ymax, int(d.front_y or 0)) if d is not None else \
            geo.MEASURING_AREA.ymax
        out = []
        if any(p[0] < right for p in pts):
            out.append("right side")
        if any(p[0] > left for p in pts):
            out.append("left side")
        if any(p[1] > front for p in pts):
            out.append("front")
        return out

    def _learn_strip_ends(self, res, scan_plan) -> None:
        """A strip row that ended normally read the arm at its start and its end, each within
        the arrival tolerance: both are places this table's motors reached."""
        for got, target in ((getattr(res, "at_start", None), scan_plan.start),
                            (getattr(res, "end_xy", None), scan_plan.end)):
            if got is not None and _near(got, target):
                self._learn(got, "motor", target)

    def _visited(self, p, driven=None) -> bool:
        """*driven*: the driven rectangles to test (default: all of ``self.driven``)."""
        return (any(box.contains(p) for box in geo.DRIVEN)
                or any(_rect_contains(r, p) for r in (self.driven if driven is None else driven))
                or self._known_ground(p))

    def _known_ground(self, p) -> bool:
        """4.3.53 fix round (inventory A8, the owner: "after the first careful attempt
        everything runs as fast as it is supposed to"): ground THIS table's reach record
        already holds (its known sides, geometry.known_x, and the frontmost place its opening
        was read at, free or under motor) counts as visited, so the guided "first visit"
        question is asked once per table for new ground, not at almost every row of every
        sitting. Never the back strip (its own physical rule)."""
        r = self.reach
        if r is None or p is None:
            return False
        right, left = self.known_ground_x()
        front = max(int(r.front_y), int(r.motor_front_y or 0))
        try:
            x, y = float(p[0]), float(p[1])
        except (TypeError, ValueError, IndexError):
            return False
        return right <= x <= left and geo.AREA_RAW.ymin <= y <= front

    def _seg_visited(self, a, b) -> bool:
        """Whether every point of the 1 mm grid over the swept rectangle of a move from *a* to
        *b* is visited (:meth:`_visited`: a recorded box, a part driven or confirmed in this
        sitting, or this table's known ground).

        4.3.95 (speed, the same answer): before, every grid point was tested against every
        rectangle of ``self.driven``, which grows by one with every move, so a move cost
        points x moves and a sitting grew quadratically. Now, with the same answer for every
        input (tests/i1io_table/test_4395_the_move_check_gives_the_same_answers.py holds the
        old code verbatim and compares):
        * when ONE region (a recorded box, one driven rectangle, or the known ground, each an
          axis-aligned rectangle closed at its edges) holds both corners of the swept
          rectangle, it holds every grid point, which all lie inside that rectangle: True;
        * otherwise every grid point is tested as before, in the same order, but only
          against the driven rectangles that reach the swept rectangle at all (one that does
          not cannot hold any of its points)."""
        x0, x1 = sorted((int(a[0]), int(b[0])))
        y0, y1 = sorted((int(a[1]), int(b[1])))
        lo, hi = (x0, y0), (x1, y1)
        for box in geo.DRIVEN:
            if box.contains(lo) and box.contains(hi):
                return True
        if self._known_ground(lo) and self._known_ground(hi):
            return True
        near = []
        for r in self.driven:
            (p, q) = r
            rx0, rx1 = min(p[0], q[0]), max(p[0], q[0])
            ry0, ry1 = min(p[1], q[1]), max(p[1], q[1])
            if rx0 <= x0 and x1 <= rx1 and ry0 <= y0 and y1 <= ry1:
                return True
            if rx0 <= x1 and x0 <= rx1 and ry0 <= y1 and y0 <= ry1:
                near.append(r)
        xs = sorted(set(list(range(x0, x1 + 1, 10)) + [x1]))
        ys = sorted(set(list(range(y0, y1 + 1, 10)) + [y1]))
        return all(self._visited((x, y), near) for x in xs for y in ys)

    def _arrived_at(self, target) -> None:
        t = (int(target[0]), int(target[1]))
        if not self.arrived or self.arrived[-1] != t:
            self.arrived.append(t)
        if len(self.arrived) > 4000:          # a 990-patch page and its rows read again
            del self.arrived[:-4000]

    def _confirm_new_part(self, a, b, *more, what: str):
        """The first-visit rule (part C): a move whose swept rectangles leave every place the arm
        was driven to (recordings, and this sitting) is confirmed first, ONCE; its rectangles
        (widened by 1 mm) then count as driven. A generator: True when the move may be sent."""
        pts = [tuple(a), tuple(b)] + [tuple(p) for p in more]
        segs = [(pts[k], pts[k + 1]) for k in range(len(pts) - 1)]
        new = [sg for sg in segs if not self._seg_visited(*sg)]
        if not new:
            return True
        region = {"what": what,
                  "x": [min(min(p[0], q[0]) for p, q in new), max(max(p[0], q[0]) for p, q in new)],
                  "y": [min(min(p[1], q[1]) for p, q in new), max(max(p[1], q[1]) for p, q in new)],
                  "beyond_mm": round(max(_beyond_mm(*sg) for sg in new), 1)}
        ans = yield Ask(Confirm.FIRST_VISIT, region)
        if ans == "yes":
            for p, q in segs:
                self.driven.append(((min(p[0], q[0]) - 10, min(p[1], q[1]) - 10),
                                    (max(p[0], q[0]) + 10, max(p[1], q[1]) + 10)))
        return ans == "yes"

    def _free_arm_inside(self, a) -> None:
        """4.3.49 (Basti's ruling of 19 Nov 2026, FOR THE SAFETY REVIEW): a free arm is no
        longer refused for standing outside AREA_RAW (where recordings happened to read it):
        the person's hand put it there, so the mechanism reaches that place, and the move from
        it is judged by its target alone (geo.check_move_from_reading). Only a reading that is
        not a pair of finite numbers is refused."""
        try:
            ok = a is not None and all(math.isfinite(float(v)) for v in a) and len(a) == 2
        except (TypeError, ValueError):
            ok = False
        if not ok:
            raise StageFailed("free_arm_outside_area", read=a)

    def _still(self, a):
        """The stillness check before moving a free arm: two readings within STILL_UNITS."""
        b = self._table.position()
        if abs(a[0] - b[0]) > tbl.STILL_UNITS or abs(a[1] - b[1]) > tbl.STILL_UNITS:
            raise StageFailed("free_arm_moved_between_two_readings", first=a, second=b)
        # 4.3.49: a stable reading of a free arm is a place the opening has been
        due = getattr(self, "_p0_after_aims_due", None)
        if due is not None:
            self._p0_after_aims_due = None
            self.reach_diag["p0_after_aims"].append({
                "p0": list(b), "third_aim_p1": list(due),
                "p0_minus_p1": [b[0] - due[0], b[1] - due[1]],
                "note": "the first free-arm reading after the third aim; the person may have "
                        "moved the arm since"})
        self._learn(b, "free")
        return b

    # ---- 4.3.49: this table's reach (reach.py, FOR THE SAFETY REVIEW) ------------------------
    def _load_reach(self, d) -> None:
        """At the opening, right after the table's memory block was read (before anything can
        move): this table's remembered reach, by its salted key. No key (the block could not be
        hashed): the model's defaults, learned for this sitting only, never stored."""
        key = None
        try:
            key = rc.table_key(getattr(d, "memory_ident", None), self._reach_store.salt())
        except Exception:      # noqa: BLE001 - not remembered, never a guess
            key = None
        try:
            self.reach = self._reach_store.get(key) if key else rc.Reach()
        except Exception:      # noqa: BLE001
            self.reach = rc.Reach()
        self._apply_reach()
        r = self.reach
        if r.ignored:
            # 4.3.49 fix round (SHOULD-4): a stored entry not exactly as this build stores it
            self.diag.log("INFO", f"this table's remembered reach was IGNORED ({r.ignored}): "
                                  "the model's defaults are used, and ChromIQ feels its way "
                                  "forward as on a table it has not driven")
            self._reach_note("record_ignored", why=r.ignored)
        self.reach_diag.update({
            "key": key, "remembered": bool(key),
            "model": {"a1": getattr(d, "a1_answer", None) or tbl.RECORDED_IDENTITY,
                      "k2": getattr(d, "k2_answer", None) or tbl.RECORDED_K2,
                      "firmware": getattr(d, "firmware", None)},
            "at_open": r.as_dict(), "ignored": r.ignored,
            "defaults": {"front_y": rc.DEFAULT_FRONT_Y, "right_end_x": rc.DEFAULT_RIGHT_END_X,
                         "backstop_y": geo.FRONT_CAP_Y}})
        self.diag.log("INFO", f"this table's reach: {'key ' + key if key else 'no key, kept for this sitting only'}; "
                              f"front Y {r.front_y} ({r.front_how}), right X {r.right_end_x} "
                              f"({r.right_how}), motors arrived up to Y {r.motor_front_y}")
        self._seed_front_from_motors()
        self._write_reach_diag()

    def _apply_reach(self) -> None:
        """The table module's gate checks every computed line against the same front as the job
        (the aimed area); nothing of the remembered reach bounds a target."""
        d = self._table
        if d is None:
            return
        d.aimed_cap_y = self._cap() if self.alignment is not None else None

    def _seed_front_from_motors(self) -> None:
        """4.3.49: the creep (the careful approach, 5 mm steps, each arrival checked) is the first
        motor visit beyond where THIS table's motors already arrived. A sitting starts with that
        place as confirmed (reach.Reach.motor_front_y: the frontmost TARGET a computed move of
        this table arrived at, within the arrival tolerance); nothing
        beyond it is spared, and nothing beyond the aimed area is ever a target."""
        d, r = self._table, self.reach
        if d is None or r is None or r.motor_front_y is None:
            return
        # 4.3.49 fix round (SHOULD-4): never beyond the front of the area aimed at in the
        # sitting that learned it (reach.from_dict keeps it only with that); never beyond THIS
        # sitting's aimed area either (geo.areas caps every use of front_y by the job's cap)
        if r.motor_aimed_y is None:
            return
        y = int(min(r.motor_front_y, r.motor_aimed_y))
        if y > geo.MEASURING_AREA.ymax and (d.front_y is None or y > d.front_y):
            d.front_y = y
            d.log("DATA", f"this table's motors have already arrived at Y {r.motor_front_y}: the "
                          f"front zone counts as confirmed up to Y {y}")

    def _learn(self, p, how: str, target=None) -> None:
        """Passive growth: a stable free-arm reading, or the reading after a computed move that
        arrived within the tolerance (*target*: that move's target, which the arrival confirmed),
        extends the remembered extremes (stored at once)."""
        r = self.reach
        if r is None:
            return
        t = round(self._table.t.now(), 3) if self._table is not None else None
        if how == "free":
            if len(self.reach_diag["free_readings"]) < 400:
                self.reach_diag["free_readings"].append({"t": t, "at": list(p)})
        elif how == "motor":
            self.reach_diag["motor_arrivals"] += 1
        try:
            grew = r.learn(p, how)
            if target is not None:
                grew += [g for g in r.learn_motor_target(
                    target, self._cap() if self.alignment is not None else None)
                    if g not in grew]
        except ValueError:
            return
        if grew:
            self.reach_diag["events"].append({"t": t, "learned": how, "at": list(p),
                                              "grew": grew})
            if "front" in grew or "motor_front" in grew:
                self.diag.log("DATA", f"this table's remembered reach grew ({how}, at "
                                      f"{tuple(p)}): " + ", ".join(grew))
            self._reach_save()

    def _reach_save(self) -> None:
        r = self.reach
        if r is None or not r.dirty or not r.key:
            return
        try:
            ok = self._reach_store.put(r)
        except Exception:      # noqa: BLE001 - never in the way of the measurement
            ok = False
        if not ok:
            self.diag.log("INFO", "this table's reach could not be stored this time")

    def _reach_note(self, kind: str, **detail) -> None:
        d = self._table
        entry = dict(detail, kind=kind, t=round(d.t.now(), 3) if d is not None else None)
        bucket = "statuses" if kind == "status" else "refusals"
        if len(self.reach_diag[bucket]) < 200:
            self.reach_diag[bucket].append(entry)

    def _write_reach_diag(self) -> None:
        """reach.json in the session folder (every diagnostics zip): no serial, no unsalted
        hash; the salted key, the extremes and how each was learned, the readings."""
        out = dict(self.reach_diag)
        if not self.extra_logging and self.diag.tripped is None:
            # 4.3.52: the detailed log off and nothing stopped: the long lists by their length
            for k in ("free_readings", "p0_after_aims", "events"):
                out[k + "_count"] = len(out.pop(k, None) or [])
        if self.reach is not None:
            out["now"] = self.reach.as_dict()
        out["aimed_front_y"] = self._cap() if self.alignment is not None else None
        self.diag.write_json("reach.json", out)

    def _mark_answered(self) -> None:
        d = self._table
        self._answered_at_line = d.lines_sent if d is not None else 0

    def _reading_is_stale(self) -> bool:
        """4.3.47 MUST-1: True when ``position_now`` was read before the person's last answer
        or before the motors last let the arm go (f1), so it cannot say where the arm is now."""
        d = self._table
        r = getattr(d, "read_at_line", None)
        if d.position_now is None or r is None:
            return True
        q = self._answered_at_line
        f = getattr(d, "freed_at_line", None)
        return (q is not None and r <= q) or (f is not None and r <= f)

    def _read_again_if_asked(self, a, what: str):
        """4.3.47 MUST-1 (safety review): the reading *a* a computed move is judged from was
        taken before the last question (or the last release of the arm): the arm is read once
        more (the recorded ``;p025``). Moved by more than STILL_UNITS (free arm) or by more than
        the arrival tolerance (held arm) since *a*: the step stops before the move (nothing
        moves; trying the step again reads the arm afresh). Otherwise the move is judged from
        the new reading. Returns the reading to use."""
        if not self._reading_is_stale():
            return a
        d = self._table
        free = bool(d.arm_free)
        b = d.position()
        # the line's number in this sitting (0-based), for the diagnostics and the wire tests
        self.reads_after_question.append(d.lines_sent - 1)
        d.log("DATA", f"{what}: read again after the last question: {b} (before it: {a}; "
                      f"arm {'free' if free else 'held'})")
        tol = tbl.STILL_UNITS if free else 5
        if abs(a[0] - b[0]) > tol or abs(a[1] - b[1]) > tol:
            raise StageFailed("free_arm_moved_while_asked" if free else "arm_moved_while_asked",
                              first=a, second=b)
        if free:
            self._learn(b, "free")
        # a problem reported while this line was on its way is honoured before the move
        self._soft_stop()
        return b

    def _move_to(self, target, what: str, retry_beside: bool = False):
        """One computed m0 from the position just read, checked, timed and arrival-checked (a
        generator: the first-visit confirmation may be asked). 4.3.47 MUST-1: never from a
        reading taken before the last question or the last release of the arm. 4.3.48
        (*retry_beside*, patch rows only): an arrival read twice beside the target by 6..10
        units is moved to once more, see :meth:`_move_again_beside`."""
        self._soft_stop()
        d = self._table
        a = d.position_now
        if a is None:
            raise StageFailed("no_fresh_position_reading")
        self._free_arm_inside(a)
        geo.check_move_from_reading(a, target, what, d.front_y, self._cap())
        ok = yield from self._confirm_new_part(a, target, what=what)
        if not ok:
            raise PersonStopped("first_visit_declined")
        yield from self._hands_off(self._gen_step or "move")
        b = self._read_again_if_asked(a, what)
        if b is not a:
            # judged again, in full, from where the arm stands now (no question can follow:
            # the new reading lies within 5 units of a part just confirmed, widened by 10)
            self._free_arm_inside(b)
            geo.check_move_from_reading(b, target, what, d.front_y, self._cap())
            if not self._seg_visited(b, target):
                raise StageFailed("free_arm_moved_while_asked" if d.arm_free
                                  else "arm_moved_while_asked", first=a, second=b)
            a = b
        win = geo.move_window(a, target)
        try:
            d.c_exchange(geo.m0_line(target[0], target[1]), 0, window=win,
                         timeout=win[1] + 4.0, late_is_doubt=False)
        except tbl.MoveOutside as exc:
            got = d.position()
            if _near(got, target):
                self.driven.append((a, target))
                self._arrived_at(target)
                # 4.3.50: the id says which side of the window the move ended on
                raise StageFailed("movement_early_but_arrived" if exc.took < exc.lo
                                  else "movement_late_but_arrived", took=round(exc.took, 3),
                                  window=(round(exc.lo, 2), round(exc.hi, 2))) from None
            raise d._doubt(f"{what}: after a move outside its time window the arm reads {got}, "
                           f"not {target}")
        got = d.position()
        if not _near(got, target):
            # S-7 (the volunteer's table, 17 Nov 2026: i1Profiler's own arrivals on 48 patches
            # were dx -2..+3, dy -5..+1, one at exactly 5): one reading outside the tolerance is
            # read once more after a short wait, sending nothing in between; the tolerance itself
            # is NOT widened. A second reading outside stops as before.
            first = got
            d.c_wait(ARRIVAL_RECHECK_S)
            got = d.position()
            d.log("DATA", f"{what}: the arm read {first}, {ARRIVAL_RECHECK_S:.1f} s later {got} "
                          f"(target {target}); read again once")
            if not _near(got, target):
                d.outside_at = got
                if _near(got, target, ARRIVAL_BESIDE_UNITS) and _near(first, target,
                                                                       ARRIVAL_BESIDE_UNITS):
                    if retry_beside and self._beside_retry_allowed(got, target):
                        # 4.3.48: once, the same move again from this fresh reading
                        return (yield from self._move_again_beside(a, got, target, what,
                                                                   first=first))
                    d.log("DATA", f"{what}: the arm stands beside the target by "
                                  f"({got[0] - target[0]:+d}, {got[1] - target[1]:+d}) units "
                                  f"(within {ARRIVAL_BESIDE_UNITS}): the step ends cleanly, "
                                  "nothing is read there")
                    raise _ArrivedBeside("arrived_beside_the_target", target=target, read=got)
                raise d._doubt(f"{what}: the arm reads {got}, not {target} (twice)")
        self.driven.append((a, target))
        self._arrived_at(target)
        self._learn(got, "motor", target)
        return got

    def _to_the_row_ends(self, plan, start, end):
        """A generator: the careful moves to a strip row's start and end (ground this table is not
        known to reach). A Stop pressed during either is honoured before the next movement: before
        the other end, and before the strip starts (review of 6501d8e6b, S2-1; from 4.3.53 to
        4.3.118 the strip was still read)."""
        for at, what in ((start, "start"), (end, "end")):
            yield from self._move_to(at, f"row {plan.index + 1}'s {what}")
            self._soft_stop()
            if self._pause_stop:
                self._pause_stop = False
                raise PersonStopped("stopped_before_the_strip")

    # ---- 4.3.48: one automatic retry of an arrival beside its target ---------------------------
    def _beside_retry_allowed(self, got, target) -> bool:
        """The retry is sent only while this row attempt has one left (cp.BESIDE_RETRIES_PER_ROW),
        the arm is held, the new way lies on the part of the table just confirmed for this row,
        and nothing (a stop, a reported problem) waits."""
        d = self._table
        left = self._beside_retries_left > 0
        ok = (left and d.arm_free is False and not d.motion_unconfirmed
              and self._seg_visited(got, target) and not self._pause_stop)
        if not ok:
            d.log("DATA", f"no automatic second move to {target}: "
                          + ("this row's retries are used up" if not left else
                             "the arm is not held, the way is not confirmed, or a stop waits"))
        return ok

    def _move_again_beside(self, a, got, target, what: str, first=None):
        """4.3.48 (release review 4.3.47, SHOULD-1): the arm read twice beside its target by
        6..10 units after a move that ended normally. The SAME m0 line (the same absolute
        target) is sent once more from the fresh reading *got*, as i1Profiler does on this table
        (23 recorded m0 lines to the previous move's own target, from a fresh p0 0..3 units off:
        R1 285.068, R2 480.292, 18 Nov A 161.408, B 49.904 ...). Its arrival is checked exactly as
        the first one's (read again once after 0.3 s); a second arrival beside fails the row as
        before (``_ArrivedBeside``), beyond 1 mm it is a doubt. Lines: m0, p0 (and the p0 read
        again), at most 3, 1 movement (cp.BESIDE_RETRY).

        Safety review 448, SHOULD-3: every such move is written into the session's diagnostics
        (the row's result block, ``data["second_moves"]``, see diagnostics.py): the target, the
        two readings before it, the reading(s) after it, and whether it cured the miss."""
        d = self._table
        self._beside_retries_left -= 1
        entry = {"what": what, "target": list(target), "read": list(got),
                 "readings_before": [list(first) if first is not None else None, list(got)],
                 "readings_after": [], "cured": None, "result": "not sent",
                 "line": d.lines_sent}
        self.beside_retries.append(entry)
        d.log("DATA", f"{what}: the arm stands beside the target by ({got[0] - target[0]:+d}, "
                      f"{got[1] - target[1]:+d}) units; the same move is sent once more from "
                      "this reading")
        # a stop or a problem reported meanwhile is honoured before the move
        self._between_patches()
        entry["result"] = "sent"
        # no lower bound: a move of a few units may finish at once (i1Profiler's recorded moves
        # to the previous target, 0..3 units, took 0.016 s); its arrival is read in any case
        win = (0.0, geo.move_window(got, target)[1])
        try:
            d.c_exchange(geo.m0_line(target[0], target[1]), 0, window=win,
                         timeout=win[1] + 4.0, late_is_doubt=False)
        except tbl.MoveOutside as exc:
            again = d.position()
            entry["readings_after"].append(list(again))
            entry["took_s"] = round(exc.took, 3)
            if _near(again, target):
                self.driven.append((a, target))
                self._arrived_at(target)
                entry.update(cured=True, result="arrived, but slower than recorded")
                raise StageFailed("movement_late_but_arrived", took=round(exc.took, 3),
                                  window=(round(exc.lo, 2), round(exc.hi, 2))) from None
            entry.update(cured=False, result="slower than recorded and not arrived")
            raise d._doubt(f"{what}: after a slow move the arm reads {again}, not {target}")
        again = d.position()
        entry["readings_after"].append(list(again))
        if not _near(again, target):
            first = again
            d.c_wait(ARRIVAL_RECHECK_S)
            again = d.position()
            entry["readings_after"].append(list(again))
            d.log("DATA", f"{what}: after the second move the arm read {first}, "
                          f"{ARRIVAL_RECHECK_S:.1f} s later {again} (target {target})")
            if not _near(again, target):
                d.outside_at = again
                if _near(again, target, ARRIVAL_BESIDE_UNITS) and _near(first, target,
                                                                         ARRIVAL_BESIDE_UNITS):
                    entry.update(cured=False, result="beside the target again")
                    d.log("DATA", f"{what}: beside the target again, by "
                                  f"({again[0] - target[0]:+d}, {again[1] - target[1]:+d}) "
                                  "units: the row ends cleanly, nothing is read there")
                    raise _ArrivedBeside("arrived_beside_the_target_again", target=target,
                                         read=again)
                entry.update(cured=False, result="more than 1 mm off after the second move")
                raise d._doubt(f"{what}: the arm reads {again}, not {target} (twice, after the "
                               "second move)")
        entry.update(cured=True, result="arrived")
        d.log("DATA", f"{what}: the second move arrived at {again}")
        self.driven.append((a, target))
        self._arrived_at(target)
        self._learn(again, "motor", target)
        return again
        yield  # pragma: no cover  (a generator)

    def needs_aims(self) -> bool:
        """Whether this page must be aimed at (again) before anything of it is read."""
        return self.alignment is None or self.aims_void

    def _void_the_aims(self, why: str) -> None:
        """B1: the aims of this page are not used for another row (:attr:`aims_void`)."""
        self.aims_void = True
        self._taint_aims(why)
        self.diag.log("DATA", f"page {self.page + 1}: {why}: the page is aimed at again before "
                              "another row of it is read")

    def _alignment_homed(self) -> None:
        self._settle_open_refusals()        # (before the aims' records are cleared)
        self.arrived = []
        self.alignment = None
        self._aim_readings = {}
        self._aim_partial = set()
        self._aim_vouched = set()
        self._aim_identity_ok = set()
        self._aims_refused = set()
        self._place_kept = {}
        self.aims_void = False
        self.front_need = None
        self.fit = None
        self._apply_reach()
        self.worked.discard("d1")
        self.worked.discard("d2")
        self._front_agreed_for = None
        self.aims_reused = None

    # ---- 4.3.118 (issue 129): the aims of the last clean sitting, used again ------------------
    def _taint_aims(self, why: str) -> None:
        """The present aims were voided, given up or refused: they are never left for a later
        START (the record is written only from untouched aims). Never raises."""
        if not self._snapshot_tainted and self._aims_snapshot is not None:
            self.diag.log("DATA", f"page {self._aims_snapshot['page'] + 1}: these aiming points "
                                  f"are not kept for a later START ({why})")
        self._snapshot_tainted = True

    def _reuse_note(self, note: dict) -> None:
        self.reuse_notes.append(note)
        try:
            self._progress(event="aims_reuse", **note)
        except Exception:      # noqa: BLE001 - a log line never stops the job
            pass

    def _earlier_lab(self) -> "dict | None":
        """{location: Lab} of the measurement this session completes (a refinement's base),
        else None; read once per job. Locations a chart has twice are left out."""
        if getattr(self, "_earlier_lab_cache", False) is not False:
            return self._earlier_lab_cache
        out = None
        try:
            base = self._resume_base
            if base is not None and Path(base).is_file():
                seen: "dict[str, int]" = {}
                for pg in self.sheet.get("pages") or []:
                    for st in pg.get("strips") or []:
                        for q in st.get("patches") or []:
                            seen[q["loc"]] = seen.get(q["loc"], 0) + 1
                xyz = {loc: x for loc, x in _xyz_by_loc(base).items() if seen.get(loc) == 1}
                self._earlier_xyz_cache = xyz
                out = {loc: stp.lab_d50(x) for loc, x in xyz.items()}
        except Exception as exc:      # noqa: BLE001 - not known: no offer, no check passes
            self.diag.log("DATA", "the earlier readings could not be read for the aims check: "
                                  f"{type(exc).__name__}")
            out = None
        self._earlier_lab_cache = out
        return out

    def _trusted_locs(self) -> "set[str]":
        """The patches whose earlier reading is a reference for the aims check
        (reuse_aims.trusted_locations): not re-read by this refinement for a flag, or confirmed
        by a re-read in the measurement's own record (#182 K4), and never slipped (#210). Read
        once per job; nothing in doubt (an empty set: no offer)."""
        if getattr(self, "_trusted_cache", None) is not None:
            return self._trusted_cache
        out: "set[str]" = set()
        try:
            earlier = self._earlier_lab() or {}
            confirmed, slipped = set(), set()
            base = self._resume_base
            if base is not None:
                import workflow.confirmed_patches as cpm
                data = cpm.load(base) or {}
                confirmed = {loc for loc, e in (data.get("patches") or {}).items()
                             if e.get("kind") == cpm.KIND_CONFIRMED}
                slipped = set(data.get("slipped") or ())
            out = ra.trusted_locations(earlier, self.only_locs or (), confirmed, slipped)
            self._trusted_counts = {"confirmed": len(confirmed), "slipped": len(slipped)}
        except Exception as exc:      # noqa: BLE001 - in doubt: nothing is trusted
            self.diag.log("DATA", "the trusted earlier readings could not be worked out: "
                                  f"{type(exc).__name__}")
            out = set()
        self._trusted_cache = out
        return out

    def _to_read_on_page(self, page: int) -> "list[str]":
        locs = [q["loc"] for st in (self.sheet["pages"][page].get("strips") or [])
                for q in st.get("patches") or []]
        if self.only_locs is not None:
            keep = set(self.only_locs)
            locs = [loc for loc in locs if loc in keep]
        return locs

    def _reuse_offer(self, aims, aimed_way: str) -> "dict | None":
        """The recorded aims when they may be offered at this aiming page, else None (and why
        not, in the logs, when there were any). Only once per job: the first aiming page of this
        START; never for a later page, a second alignment of a page or an aiming of a sitting
        whose aims a check gave up (scope of Basti's approval, 2026-12-20). Never raises."""
        if self._reuse_considered:
            return None
        self._reuse_considered = True
        cand = self._reuse_candidate
        self._reuse_candidate = None
        try:
            d = self._table
            why = ra.why_not(
                cand, ident=ra.ident_hash(getattr(d, "memory_ident", None)),
                place=ra.place_id(self.run), chart=ra.chart_sha(self._chart_ti2),
                page=self.page, aimed_way=aimed_way, a0=getattr(d, "a0_answer", None),
                to_read=self._to_read_on_page(self.page), earlier=self._earlier_lab(),
                trusted=self._trusted_locs())
        except Exception as exc:      # noqa: BLE001 - in doubt: no offer
            why = f"not_known ({type(exc).__name__})"
        if why is None and self.instrument_key is not None \
                and cand.get("instrument", sp.I1PRO2) != self.instrument_key:
            # 4.3.122: the opening of another instrument may sit elsewhere in the holder
            why = "another_instrument"
        if why is None and len(cand.get("readings") or ()) != len(aims):
            why = "another_number_of_aims"
        self._check_row = None
        if why is None:
            try:
                why = self._too_much_to_read(self.page, aims, cand) \
                    or self._find_check_row(aims, cand)
            except Exception as exc:      # noqa: BLE001 - in doubt: no offer
                why = f"no_check_row ({type(exc).__name__})"
        if why is not None:
            if cand is not None:
                self.diag.log("DATA", f"page {self.page + 1}: the aiming points of the sitting "
                                      f"{cand.get('stamp')} are not offered again ({why})")
                self._reuse_note({"what": "not_offered", "why": why, "page": self.page + 1,
                                  "from": cand.get("stamp")})
            return None
        c = self._check_row
        if c.get("locs"):
            # hexagons (reuse_aims.py, EIGHT PATCHES INSTEAD OF A ROW)
            self.diag.log("DATA", f"page {self.page + 1}: the aiming points of the sitting "
                                  f"{cand.get('stamp')} ({cand.get('clock')}) are offered again "
                                  "beside Aimed (the same table, run, chart, page and aiming "
                                  "way; the table was not switched off and on; that sitting "
                                  f"ended cleanly); if they are chosen, {c['patches']} single "
                                  f"patches ({', '.join(c['locs'])}; none of them re-read by "
                                  "this START) are read first to check them and are not kept; "
                                  "patches predicted to show a shift 0.25 mm past the opening's "
                                  "margin, in each of the six directions: "
                                  + ", ".join(str(n) for n in c["counts"])
                                  + "; directions each corner patch would show: "
                                  + ", ".join(str(n) for n in c["corners"]))
            self._reuse_note({"what": "offered", "page": self.page + 1,
                              "from": cand.get("stamp"), "row": None, "compared": c["patches"],
                              "limit": ra.MAX_DE00})
            return cand
        self.diag.log("DATA", f"page {self.page + 1}: the aiming points of the sitting "
                              f"{cand.get('stamp')} ({cand.get('clock')}) are offered again "
                              "beside Aimed (the same table, run, chart, page and aiming way; "
                              "the table was not switched off and on; that sitting ended "
                              "cleanly); if they are chosen, rows "
                              + " and ".join(str(r["row"] + 1) for r in c["rows"])
                              + f" ({c['patches']} patches, none of them re-read by this START) "
                              "are read first as strips to check them and are not kept; patches "
                              "predicted to show a shift 0.25 mm past the opening's margin: "
                              + "; ".join(f"row {r['row'] + 1}: "
                                          + ", ".join(f"{k} {v}" for k, v in r["counts"].items())
                                          for r in c["rows"]))
        self._reuse_note({"what": "offered", "page": self.page + 1, "from": cand.get("stamp"),
                          "row": "+".join(str(r["row"] + 1) for r in c["rows"]),
                          "compared": c["patches"],
                          "limit": ra.MAX_DE00})
        return cand

    def _too_much_to_read(self, page: int, aims=None, cand: "dict | None" = None) -> "str | None":
        """After 4.3.118: why the recorded aims are not offered for what this START reads on
        *page*, or None (reuse_aims.too_much_to_read). Only this page counts: the recorded aims
        serve no other one, each further page is aimed at anew. A row is counted as read_row
        would plan it on the alignment the recorded aims give: a whole wanted row the strip
        planner takes is a strip, everything else is read one by one. Without *cand*, or when
        its aims do not fit: every patch counts as read one by one in a sitting read that way,
        and None in a strip sitting. Nothing is sent."""
        wanted = set(self._to_read_on_page(page))
        rows = [[q["loc"] for q in st.get("patches") or [] if q["loc"] in wanted]
                for st in self.sheet["pages"][page].get("strips") or []]
        if self.row_kind != "strip" or self.hexagonal():
            return ra.too_much_to_read(sum(map(len, rows)), 0, hexagons=self.hexagonal())
        if cand is None:
            return None
        try:
            al = geo.fit_alignment(
                [tuple(sc.sheet_table_mm(self.sheet, a["page_mm"])) for a in aims],
                [tuple(p) for p in cand["readings"]], geo.ROTATION_TOL_DEG)
        except geo.AlignmentRefused:
            return None                  # _find_check_row names it
        singly = strips = 0
        for k, locs in enumerate(rows):
            if not locs:
                continue
            try:
                plan = sp.plan_row(self.sheet, page, k, al, self._table.front_y,
                                   cap_y=geo.table_cap(al.aimed_front_y()), kind="strip",
                                   only_locs=self.only_locs, **self._check_row_speed())
                as_strip = plan.kind == "strip"
            except (sp.RowRefused, geo.AreaRefused):
                as_strip = False
            if as_strip:
                strips += 1
            else:
                singly += len(locs)
        return ra.too_much_to_read(singly, strips, self.dual is not None)

    def _check_row_speed(self) -> dict:
        """How the check row is planned, as every row of this sitting: a dual row at the dual
        scan's recorded speed, else at the sitting's row speed."""
        return {"dual": True} if self.dual is not None else {"speed_factor": self.row_speed_factor}

    def _check_row_white_wanted(self) -> bool:
        """4.3.118 (Basti, "Widen first"): whether a patch by patch sitting makes the strip white
        at its calibration as well, for a check row: only before the first aiming page, with a
        kept record that matches this table, run and chart, a table not switched off and on,
        and earlier readings, without the dual scan and on no honeycomb (the page and the aiming
        way are judged at the aiming page; a white made for nothing stays unused). Never
        raises."""
        try:
            cand = self._reuse_candidate
            if self._reuse_considered or not cand or self.dual is not None or self.hexagonal():
                return False
            if self.first_i1pro:
                return False             # 4.3.122: it reads no strips, so no check row either
            d = self._table
            why = ra.why_not(
                cand, ident=ra.ident_hash(getattr(d, "memory_ident", None)),
                place=ra.place_id(self.run), chart=ra.chart_sha(self._chart_ti2),
                page=cand.get("page"), aimed_way=cand.get("aimed_way"),
                a0=getattr(d, "a0_answer", None),
                to_read=self._to_read_on_page(int(cand.get("page", self.page))),
                earlier=self._earlier_lab())
            # more to read than the recorded aims are offered for: no white for nothing
            return why is None and self._too_much_to_read(int(cand.get("page", self.page))) is None
        except Exception:      # noqa: BLE001 - in doubt: no extra white
            return False

    def _find_check_row(self, aims, cand: dict) -> "str | None":
        """4.3.118 (Basti, 2026-12-20, "Extra check row"): the TWO rows of this page that are
        read first as strips when the recorded aims are chosen (:attr:`_check_row`, ``rows``), or
        why there are none (then no offer). Only in a session that holds a strip white, never in
        a dual scan read patch by patch; one row near each end of the page (a turned sheet,
        reuse_aims.py WHICH ROWS): the outermost of reuse_aims.check_row_ends that the strip
        planner takes on the alignment the recorded aims give. Nothing is sent.

        On hexagons (asked FIRST, so that the log names the real reason): eight single patches
        instead of a row (:meth:`_find_check_patches`)."""
        opts = self.options_report.options
        if self.hexagonal():
            return self._find_check_patches(aims, cand)
        if getattr(self, "first_i1pro", False):
            return "rows_on_trial"       # 4.3.122: its whole rows are not proven, so none checks
        if getattr(self, "_check_white_failed", None) and not opts.strip:
            return "check_row_white_failed"
        if self.dual is not None and not opts.strip:
            # a dual sitting read patch by patch has no dual strip white (the strip white's
            # tile read with the UV LED): no check row
            return "dual_scan_patch_by_patch"
        if self.strip_calibration is None and not (opts.strip and opts.skip_initial_calibration):
            # a patch by patch sitting has one only when it was made for the check row
            return "patch_by_patch_mode" if not opts.strip else "no_strip_white"
        rows, xyz, slipped = self._check_sources()
        cands, why = ra.check_row_candidates(rows, xyz, stp.lab_d50,
                                             refined=self.only_locs or (), slipped=slipped)
        if not cands:
            return why
        aims_mm = [tuple(sc.sheet_table_mm(self.sheet, a["page_mm"])) for a in aims]
        try:
            al = geo.fit_alignment(aims_mm, [tuple(p) for p in cand["readings"]],
                                   geo.ROTATION_TOL_DEG)
        except geo.AlignmentRefused:
            return "recorded_aims_do_not_fit"
        first, last, why = ra.check_row_ends(cands, len(rows))
        if why:
            return why
        found = [self._first_that_reads_as_a_strip(end, al) for end in (first, last)]
        if None in found:
            return "no_check_row_reads_as_a_strip"
        self._check_row = {"rows": found, "patches": sum(c["patches"] for c in found)}
        return None

    def _first_that_reads_as_a_strip(self, cands, al) -> "dict | None":
        """The first of *cands* the strip planner takes as a strip on the alignment *al*, with
        its number of patches, or None. Nothing is sent."""
        for c in cands:
            try:
                plan = sp.plan_row(self.sheet, self.page, c["row"], al, self._table.front_y,
                                   cap_y=geo.table_cap(al.aimed_front_y()), kind="strip",
                                   only_locs=None, **self._check_row_speed())
            except (sp.RowRefused, geo.AreaRefused) as exc:
                self.diag.log("DATA", f"check row candidate {c['row'] + 1}: not planned as a "
                                      f"strip ({getattr(exc, 'reason', None) or exc})")
                continue
            if plan.kind != "strip" or not plan.patches:
                continue
            return dict(c, patches=len(plan.patches))
        return None

    def _check_sources(self) -> tuple:
        """What the check row or the check patches are chosen from: this page's rows
        ([[(loc, centre_mm), ...], ...]), the earlier readings ({loc: XYZ}) and the patches from
        a slipped strip."""
        self._earlier_lab()
        xyz = getattr(self, "_earlier_xyz_cache", None) or {}
        rows = [[(q["loc"], tuple(float(v) for v in q["centre_mm"])) for q in st.get("patches") or []]
                for st in self.sheet["pages"][self.page].get("strips") or []]
        slipped = set()
        if self._resume_base is not None:
            import workflow.confirmed_patches as cpm
            slipped = set((cpm.load(self._resume_base) or {}).get("slipped") or ())
        return rows, xyz, slipped

    def _find_check_patches(self, aims, cand: dict) -> "str | None":
        """Hexagonal charts: the eight patches read first, one by one, when the recorded aims
        are chosen (:attr:`_check_row`, with ``locs``), or why there are none (then no offer):
        reuse_aims.hex_check_patches, every one of them planned as a patch-by-patch row plans it
        on the alignment the recorded aims give. Nothing is sent."""
        if self.dual is not None:
            return "hexagons_dual_scan"
        rows, xyz, slipped = self._check_sources()
        c, why = ra.hex_check_patches([r for r in rows if r], xyz, stp.lab_d50,
                                      refined=self.only_locs or (), slipped=slipped)
        if c is None:
            return why
        aims_mm = [tuple(sc.sheet_table_mm(self.sheet, a["page_mm"])) for a in aims]
        try:
            # as _align fits a sheet read patch by patch
            al = geo.fit_alignment(aims_mm, [tuple(p) for p in cand["readings"]],
                                   geo.ROTATION_TOL_SPOT_DEG)
        except geo.AlignmentRefused:
            return "recorded_aims_do_not_fit"
        try:
            plan = self._check_patches_plan(c["way"], al, geo.table_cap(al.aimed_front_y()))
        except (sp.RowRefused, geo.AreaRefused) as exc:
            return ("hexagons_a_check_patch_is_out_of_reach ("
                    f"{getattr(exc, 'reason', None) or area_id(str(exc))})")
        self._check_row = dict(c, row=None, patches=len(plan.patches))
        return None

    def _check_patches_plan(self, locs, alignment, cap_y) -> "sp.RowPlan":
        """*locs* of this page, in this order, as one patch-by-patch plan: every target is the
        one its own row's plan gives it (spot.plan_row, with all its area checks)."""
        rows = [[q["loc"] for q in st.get("patches") or []]
                for st in self.sheet["pages"][self.page].get("strips") or []]
        out = []
        for loc in locs:
            k = next(i for i, r in enumerate(rows) if loc in r)
            out += sp.plan_row(self.sheet, self.page, k, alignment, self._table.front_y,
                               cap_y=cap_y, kind="spot", only_locs=[loc]).patches
        first = next(i for i, r in enumerate(rows) if locs[0] in r)
        return sp.RowPlan(self.page, first, "spot", tuple(out))

    def _reuse_chosen(self, cand: dict, readings) -> None:
        self.diag.log("DATA", f"page {self.page + 1}: the person chose \"Sheet not moved\": "
                              f"the aiming points of the sitting {cand.get('stamp')} are "
                              f"used again, nothing is sent for the aims; p1 {list(readings)}; "
                              "every row read on them is checked against its earlier readings "
                              f"(limit {ra.MAX_DE00:.1f} dE00 a patch)")
        self._reuse_note({"what": "chosen", "page": self.page + 1, "from": cand.get("stamp")})

    def _check_reused_row(self, plan, rec: dict, lab: dict) -> "str | None":
        """A row read on reused aims, against the earlier readings of the same patches. "beside"
        (the page blend check's way: this row and every row on these aims dropped, End this step
        and new aims) when a patch is more than reuse_aims.MAX_DE00 apart, else None. Never
        raises (in doubt: not passed)."""
        info = self.aims_reused
        if info is None or plan.page != info["page"]:
            return None
        try:
            v = ra.compare(lab, self._earlier_lab() or {}, self._trusted_locs())
        except Exception as exc:      # noqa: BLE001
            v = {"compared": 0, "read": len(lab), "passed": False, "worst": None,
                 "worst_patch": None, "median": None, "over": [], "limit": ra.MAX_DE00,
                 "error": type(exc).__name__}
        rec["reused_aims_check"] = dict(v, reused_from=info.get("stamp"))
        info["rows_checked"] += 1
        text = ra.summary(v)
        self.diag.log("DATA", f"row {plan.index + 1} of page {plan.page + 1}: {text}")
        self._reuse_note({"what": "check", "page": plan.page + 1, "row": plan.index + 1,
                          "from": info.get("stamp"), "compared": v.get("compared"),
                          "median": v.get("median"), "worst": v.get("worst"),
                          "worst_patch": v.get("worst_patch"), "limit": ra.MAX_DE00,
                          "passed": bool(v.get("passed")), "over": len(v.get("over") or ()),
                          "not_judged": v.get("not_judged")})
        if v.get("passed"):
            return None
        self._aims_refused.add(plan.page)
        self._taint_aims("a row on the aiming points used again differs from its earlier "
                         "readings")
        return "beside"

    # ---- park: the recorded homing at rest -----------------------------------------------------
    def _park(self):
        # 4.3.52: an arm found away from rest by the park's own reading is brought home by the
        # START rule's homing where it applies (as for the alignment's own homing)
        yield from self._home_first_or_start_homing()
        return {"read": self._table.position_now}

    # ---- align: part C's D1 --------------------------------------------------------------------
    def _align(self):
        d = self._table
        sheet = self.sheet
        # AIM AT (Beta, 2026-11-29): on a page without crosses, the centres or the outer corners
        # of its corner patches; only these three sheet points change (never a target or a byte)
        aims = sc.aims_of(sheet, self.page, self.aim_at)
        aimed_way = self._aimed_way(aims)
        if not (d.arm_free is True and d.mode_on):
            ans = yield Ask(Confirm.SHEET_LAID, {"orientation": sheet.get("orientation", ""),
                                                 "hands_off": True})
            if ans != "yes":
                raise PersonStopped("sheet_not_laid")
            # its "yes" is the page's hands-off GO (the page says so, and that the arm moves)
            self._go_page = self.page
            # S1: a sheet laid now is a new sheet: "It is the right sheet" was said about the
            # one before it
            self.identity_confirmed.discard(self.page)
            self._check_other_program()
            yield from self._hands_off("align")
            # part B's recorded way out to the alignment start, the arm let go there
            yield from self._home_first_or_start_homing()
            if self._pause_stop:
                # a Stop pressed during the homing: the arm stays at rest (review of 6501d8e6b)
                self._soft_stop()
                self._pause_stop = False
                raise PersonStopped(STOPPED_BEFORE_THE_NEXT_MOVE)
            self._run_b(C_ALIGN)
            if self.guided_now:
                felt = yield Ask(Confirm.ARM_FELT)
            else:
                # 4.3.52 (SKIPPED with the guidance off): its only safe answer is "free", which
                # ChromIQ cannot know; the aim page asks the person not to push an arm that
                # resists, and the table's own answers (f4 = 01 after f1, the settle check of
                # the freed arm) stay as they are
                felt = "free"
                self.diag.log("ANSWER", "align: arm_felt not asked (guidance off); the table "
                                        "reported the arm free, the aim page asks not to push "
                                        "it if it resists")
            d.out_touch = felt
            if felt != "free":
                raise StageFailed("arm_did_not_give_way_at_the_alignment_start", felt=felt)
        self._step("d1_aims", *D1_CAPS)
        self.diag.log("DATA", f"page {self.page + 1}: aimed at " + {
            "crosses": "its three crosses",
            # 4.3.88: square-patch charts have brackets too since 4.3.80, so the shape is the chart's
            "brackets": "the corner of each of its three corner brackets ("
                        + ("hexagonal" if self.hexagonal() else "square") + " patches)",
            "corners": "the outer corner of each of its three corner patches",
            "centres": "the centre of each of its three corner patches"}[aimed_way]
            # item 80d (2026-11-30): "Aim at" applies only to aims on corner patches; a bracket
            # chart is aimed at its brackets' corners, whatever the choice says
            + (" (aim at: bracket corners; the Aim at choice does not apply)"
               if aimed_way == "brackets" else f" (aim at: {self.aim_at})"))
        self._block["data"]["aim_at"] = aimed_way
        self.aimed_ways[self.page] = aimed_way
        readings = []
        # 4.3.118 (issue 129, reuse_aims.py): at the FIRST aiming page of this START only, the
        # aims the last clean sitting left may be offered beside Aimed (never asked on their own)
        offer = self._reuse_offer(aims, aimed_way)
        reused = None
        self._soft_stop()
        # round B: the instrument's button may answer each aiming question (never a GO: the
        # hand is on the arm). Started here, ended before anything after the aims runs
        self._press_start()
        try:
            for a in aims:
                token = self._press_arm(a["number"])
                self._by_button = False
                ask = {"mark": a["number"], "corner": a.get("corner_on_table", ""),
                       "target": a.get("target"), "patch": a.get("patch"),
                       "button": token is not None, "button_token": token,
                       "button_unavailable": self.button_unavailable}
                if a.get("aim_at") == sc.AIM_CORNERS:
                    # the page names the corner; the preview rings this point (page mm)
                    ask.update(aim_at=sc.AIM_CORNERS, page_mm=list(a["page_mm"]))
                if offer is not None and not readings:
                    # 4.3.118: the second answer of the first aiming page (the window shows it
                    # only with this key); Aimed stays the first answer and the button's
                    ask.update(reuse_offer=True, reuse_from=offer.get("stamp"),
                               reuse_clock=offer.get("clock"))
                    if self.dual is not None:
                        ask.update(reuse_dual=True)      # the check row is a dual row
                    if (self._check_row or {}).get("locs"):
                        # hexagons: single patches instead of a row (the page's own words)
                        ask.update(reuse_patches=self._check_row["patches"])
                ans = yield Ask(Confirm.AIMED, ask)
                by_button, self._by_button = self._by_button, False
                self._press_disarm()
                if ans == ra.CHOICE and offer is not None and not readings and not by_button:
                    # nothing is sent for the aims: the fit below runs on the recorded readings
                    readings = [tuple(p) for p in offer["readings"]]
                    reused = offer
                    break
                if ans != "aimed":
                    raise PersonStopped("stopped_during_the_aims")
                rep = d.c_exchange(cl.C_FIXED["aim"], cl.C_DATA_LEN["aim"])
                p = rep.xy()
                d.log("DATA", f"aim {a['number']}: p1 reports {p}"
                              + (f" (the outer {a.get('corner_on_table')} corner of corner "
                                 f"patch {a.get('patch')}, sheet mm {a['page_mm']})"
                                 if a.get("aim_at") == sc.AIM_CORNERS
                                 else f" (the centre of corner patch {a.get('patch')})"
                                 if a.get("target") == "patch" else "")
                              + (" (aimed by the instrument's button)" if by_button else ""))
                if by_button:
                    self.button_aims.append((self.page + 1, int(a["number"])))
                    self._block["data"].setdefault("aimed_by_button", []).append(a["number"])
                readings.append(p)
        finally:
            self._press_stop()
        # the safety review's confirmation of step 6 (required): the person's hands were on the
        # free arm for the aims, so the first motor move after them (the creep, the first row
        # or the homing) waits for a hands-off GO again, in both modes (one more question a page;
        # 4.3.50: for the creep, "Go forward carefully, my hands are away" is that GO)
        self._go_page = None
        # 4.3.53: the hand was on the free arm at every aim: the next movement has its countdown
        self._countdown_owed = True
        d.exchange("status")
        for _ in range(F4_AFTER_AIMS):
            d._f4("01")
        self._block["data"]["aims"] = readings
        self.reach_diag["aims"].append(dict({"page": self.page + 1,
                                             "p1": [list(p) for p in readings]},
                                            **({"reused_from": reused.get("stamp")}
                                               if reused is not None else {})))
        # 4.3.118: after reused aims the arm stands where the alignment start let it go, not at
        # a third aim: no p0-after-aims note
        self._p0_after_aims_due = (tuple(readings[-1]) if readings and reused is None
                                   else None)
        aims_mm = [tuple(sc.sheet_table_mm(sheet, a["page_mm"])) for a in aims]
        if reused is not None:
            self._block["data"]["aims_reused_from"] = reused.get("stamp")
            self._reuse_chosen(reused, readings)
        try:
            # 4.3.53 fix round (A11): a sheet read patch by patch may lie turned further
            al = geo.fit_alignment(aims_mm, readings,
                                   geo.ROTATION_TOL_SPOT_DEG if self.row_kind == "spot"
                                   else geo.ROTATION_TOL_DEG)
        except geo.AlignmentRefused as exc:
            self.align_refusals_in_a_row += 1
            raise StageFailed(alignment_id(str(exc)), log_reason=str(exc),
                              **_rows_beyond(sheet, self.page, aims_mm, readings),
                              **_aims_detail(sheet, self.page, aims, aims_mm, readings,
                                             str(exc), self.aim_at),
                              refusals_in_a_row=self.align_refusals_in_a_row) from None
        self.align_refusals_in_a_row = 0
        self._block["data"]["checks"] = al.checks
        self.diag.write_json(f"{self._block['folder']}/alignment.json",
                             {"aims_mm": al.aims_mm, "readings": al.readings, "M": al.M,
                              "checks": al.checks, "aim_at": aimed_way})
        self.alignment = al
        # 4.3.118: the aims that fitted, for a later START (left only by a clean ending, see
        # close()); and whether the rows on them are checked against their earlier readings
        self.aims_reused = (None if reused is None else
                            {"page": self.page, "stamp": reused.get("stamp"),
                             "clock": reused.get("clock"), "rows_checked": 0,
                             "check_rows": [c["row"] for c in
                                            (self._check_row or {}).get("rows") or ()],
                             "checked": False})
        if reused is not None and (self._check_row or {}).get("locs"):
            self.aims_reused["check_patches"] = list(self._check_row["way"])
        self._aims_snapshot = {"page": self.page, "aimed_way": aimed_way,
                               "readings": [tuple(p) for p in readings],
                               "aims_mm": [tuple(p) for p in aims_mm]}
        self._snapshot_tainted = False
        self.aims_void = False
        self._read_on_aims = set((reused or {}).get("read_on") or ())
        self._aim_readings = {}
        self._aim_partial = set()
        self._aim_vouched = set()
        self._aim_identity_ok = set()
        self._aims_refused.discard(self.page)
        self._place_kept.pop(self.page, None)
        self.colours_refused.discard(self.page)
        fit = page_fit(sheet, self.page, al)
        self.fit = fit
        self._block["data"]["fit"] = fit
        self.front_need = None
        need = fit["front_need"]
        out = {"checks": al.checks, "fit": fit}
        # 4.3.49 (Basti's ruling): the target area's front is now the aimed area's
        self._apply_reach()
        self._block["data"]["aimed_front_y"] = self._cap()
        if need is not None and need > self.front_reached():
            # review 9, NOTE: ANY way out of the front questions but "go on" + "yes" (a "back",
            # a "no", a stop thrown at the question) leaves the state "back" leaves: no
            # alignment, never an alignment without its front-zone need
            kept = False
            try:
                choice = yield Ask(Confirm.FRONT_CHOICE, {
                    "front_need_y": int(need), "front_spot": fit["front_spot"],
                    "front_rows": fit["front_rows"],
                    "back_mm": int((need - geo.MEASURING_AREA.ymax) / 10.0) + 1})
                if choice == "go on":
                    # 4.3.50: ONE question. "Go forward carefully, my hands are away" is the
                    # hands-off GO for the careful steps (HANDS_OFF_ANSWERS) and the person's
                    # consent to the part of the table they go to: the creep of THIS alignment
                    # asks neither GO nor first visit before its first move
                    self.front_need = int(need)
                    self._block["data"]["front_need_y"] = self.front_need
                    out["front_need_y"] = self.front_need
                    self._go_page = self.page
                    self._front_agreed_for = al
                    kept = True
                    return out
            finally:
                if not kept:
                    self.alignment = None
                    self.fit = None
                    self._apply_reach()
            raise PersonStopped("sheet_to_be_laid_further_back",
                                back_mm=int((need - geo.MEASURING_AREA.ymax) / 10.0) + 1)
        return out

    def hexagonal(self) -> bool:
        """ITEM 80d: whether this chart has HEXAGONAL patches (read patch by patch only): its side
        file says so (``patch_shape``), or its ``.ti2`` does (``HEXAGON_PATCHES "True"``, as every
        ChromIQ honeycomb records it; a hand-edited side file that lost the field is still a
        honeycomb). Read once; never raises."""
        cached = getattr(self, "_hexagonal_cache", None)
        if cached is not None:
            return cached
        out = sp.sheet_is_hexagonal(self.sheet)
        if not out:
            try:
                ti2 = getattr(self, "_chart_ti2", None)
                if ti2 is not None and Path(ti2).is_file():
                    out = re.search(r'^\s*HEXAGON_PATCHES\s+"?True"?\s*$',
                                    Path(ti2).read_text(encoding="utf-8", errors="replace"),
                                    re.M) is not None
            except (OSError, TypeError, ValueError):
                out = False
        self._hexagonal_cache = bool(out)
        return self._hexagonal_cache

    @staticmethod
    def _aimed_way(aims) -> str:
        """"crosses", "brackets", "corners" or "centres": what this page's three aims are put
        on ("brackets": item 80d, a chart of hexagonal patches; aimed as crosses are)."""
        if aims and all(a.get("target") == "bracket" for a in aims):
            return "brackets"
        if any(a.get("target") != "patch" for a in aims):
            return "crosses"
        return sc.AIM_CORNERS if any(a.get("aim_at") == sc.AIM_CORNERS for a in aims) \
            else sc.AIM_CENTRES

    # ---- creep: part C's DZ ---------------------------------------------------------------------
    def _creep(self):
        d, al = self._table, self.alignment
        need = min(int(self.front_need), self._cap())
        self._block["data"]["front_need_y"] = need
        mark = max(al.readings, key=lambda p: p[1])
        # 4.3.53: the target area's sides (the backstop), no longer the recorded extent
        x = min(max(int(mark[0]), geo.CAP_AREA.xmin), geo.CAP_AREA.xmax)
        # 4.3.53 fix round (SHOULD-4 / A3): the front is no longer capped at 365 mm, so the
        # number of 5 mm steps follows from how far the person aimed (never a refusal by a
        # count): the step's caps and, beyond the caps' own CREEP_STEPS_MAX, the session's
        # caps grow by exactly the steps this front needs (the aims were the person's answers)
        steps = max(cp.CREEP_STEPS_MAX,
                    math.ceil(max(0, need - self.front_reached()) / geo.CREEP_STEP) + 1)
        extra = steps - cp.CREEP_STEPS_MAX
        if extra > 0:
            self._grant(f"{extra} more 5 mm steps to the aimed front Y {need}", 2 * extra, extra)
        self._creep_steps_max = steps
        self._step("dz", DZ_CAPS[0] + 2 * extra, DZ_CAPS[1] + extra)
        a = d.position()
        if d.arm_free:
            a = self._still(a)
        y0 = self.front_reached()
        start = (x, min(y0, need))
        # 4.3.50 fix round (review SHOULD-4): the frontmost Y the arm is known to have reached
        # before these steps (the recordings, this table's remembered reach, this sitting): a
        # step that ends inside it cannot have met the end of the arm's travel
        self._creep_known_front = max(geo.FRONTMOST_Y_REACHED, int(d.front_y or 0))
        if self._front_agreed_for is al:
            # 4.3.50: the front question named this move (forward, carefully, to the sheet's
            # front) and its answer was the hands-off confirmation: its part of the table counts
            # as confirmed, exactly as a first-visit "yes" would make it (widened by 1 mm)
            for p, q in ((tuple(a), start), (start, (x, need))):
                self.driven.append(((min(p[0], q[0]) - 10, min(p[1], q[1]) - 10),
                                    (max(p[0], q[0]) + 10, max(p[1], q[1]) + 10)))
            self._block["data"]["first_visit_by_the_front_answer"] = True
        else:
            # (review SHOULD-6: not reached today, since only the front answer "go on" sets the
            # front need and it also sets _front_agreed_for; kept as the safe default for any
            # later path into the creep, which then asks the first-visit question as before)
            ok = yield from self._confirm_new_part(a, start, (x, need), what="creep")
            if not ok:
                raise PersonStopped("first_visit_declined")
        yield from self._move_to(start, "the move to the front edge of the confirmed part")
        if self._pause_stop and self.front_reached() < need:
            # as at every pause between two steps (review of 6501d8e6b)
            self._pause_stop = False
            raise PersonStopped("stopped_at_a_creep_pause", front_y=d.front_y)
        n = 0
        while self.front_reached() < need:
            n += 1
            if n > self._creep_steps_max:
                # a bug guard: more steps than this front can need
                raise StageFailed("more_creep_steps_than_allowed")
            yield from self._hands_off("creep")
            here = self._read_again_if_asked(d.position_now, "creep")
            target = (x, min(here[1] + geo.CREEP_STEP, self.front_reached() + geo.CREEP_STEP,
                             need))
            win = geo.move_window(here, target)
            d.creep = True
            self._creep_step_now = (tuple(here), tuple(target))
            try:
                d.c_exchange(geo.m0_line(*target), 0, window=win, timeout=win[1] + 4.0,
                             late_is_doubt=False)
            except tbl.MoveOutside as exc:
                d.creep = False
                self._creep_step_now = None
                got = d.position()
                self._creep_failed(target, got, "step_outside_time_window",
                                   took=round(exc.took, 3))
            finally:
                d.creep = False
            got = d.position()
            self._creep_step_now = None
            if not _near(got, target):
                self._creep_failed(target, got, "step_did_not_arrive")
            d.front_y = max(d.front_y or 0, target[1])
            self.driven.append((here, target))
            self._arrived_at(target)
            self._learn(got, "motor", target)
            d.log("DATA", f"front zone reached: Y {d.front_y}")
            self._block["data"]["front_zone_reached_y"] = d.front_y
            d.c_wait(cp.CREEP_PAUSE_S)
            if self._pause_stop:
                self._pause_stop = False
                raise PersonStopped("stopped_at_a_creep_pause", front_y=d.front_y)
        return {"front_y": d.front_y}

    def _creep_doubt_detail(self, rid: str) -> dict:
        """4.3.50: the facts of a creep step the table part ended in (nothing more is sent):
        the reading before the step, its target, the confirmed front, and the whole mm by which
        the sheet must lie further back so that no step beyond the confirmed front is needed.
        Kept in :attr:`creep_doubt` for the pages that follow (the done page's way home)."""
        before, target = self._creep_step_now
        self._creep_step_now = None
        need = self.front_need
        reached = self.front_reached()
        back = (geo.reach_advice_mm(min(int(need), self._cap()), reached)
                if need is not None and reached is not None else None)
        known = getattr(self, "_creep_known_front", None)
        out = {"creep_from": list(before), "creep_to": list(target), "front_y": reached,
               "need_y": need, "back_mm": back, "creep_stop": rid,
               # 4.3.50 fix round (review SHOULD-4): only a step beyond the ground the arm is
               # known to have reached may be put down to the end of its travel
               "beyond_known_front": bool(known is None or target[1] > known)}
        self.creep_doubt = dict(out)
        self._block_note("creep_stopped_at", {"target": list(target), "read": None, "why": rid})
        self._reach_note("creep_stopped", target=list(target), read=None, why=rid, need_y=need)
        return out

    def _block_note(self, key: str, value) -> None:
        if self._block is not None:
            self._block["data"][key] = value

    def _creep_failed(self, target, got, why: str, **more) -> None:
        self._table.outside_at = got
        self.only_home = True
        self._turn_guided("creep_stopped")
        #: 4.3.49 fix round: why only the homing is left (the window's page after the homing
        #: says what is true: no problem was reported)
        self.creep_stopped = True
        self._block["data"]["creep_stopped_at"] = {"target": target, "read": got, "why": why}
        # 4.3.49 (Basti's ruling): the creep is where a sheet aimed further than the arm can take
        # the opening is found out; the page says how far short the arm stopped
        need = self.front_need
        short = (geo.reach_advice_mm(need, got[1]) if need is not None and got is not None
                 else None)
        self._reach_note("creep_stopped", target=list(target),
                         read=list(got) if got is not None else None, why=why, need_y=need)
        raise StageFailed(f"creep_{why}", target=target, read=got,
                          front_y=self.front_reached(), need_y=need, short_mm=short, **more)

    # ---- home: part C's F ----------------------------------------------------------------------
    def _home(self):
        self._end_of_job()
        return {"read": self._table.position_now}
        yield  # pragma: no cover

    def _end_of_job(self, stage: "str | None" = None, only_from_rest: bool = False) -> None:
        """i1Profiler's end of a job from where the arm stands: s0 p0 i1 s0 f0 f4 f4 p0 (f0 ends
        the aiming mode ChromIQ's alignment switched on), the last reading at rest. 4.3.52: a
        HELD arm from everywhere but the back strip, DIRECTLY, as i1Profiler homes (the move
        back along the way the arm came, 4.3.49-4.3.51, was our own invention and is gone); a
        FREE arm keeps its own region (``homing_starts_here``). 2026-11-21: from the back strip
        and the far side the vendor's own detour to the home line first (:meth:`_way_home`);
        *stage*: the name for the step cap when no result block is open."""
        d = self._table
        self._step(f"{stage or self._block['stage']}_end", *cp.HOME_DETOUR)
        d.exchange("status")
        last = d.position_now
        got = d.position()
        #: 4.3.57 (item 20): where the arm stood right before this homing (the logs)
        self.homed_from = got
        if only_from_rest and start_place(got) != "at_rest":
            raise _LeftTheRestPlace(got)
        if last is not None and not _near(got, last) and d.arm_free is False:
            if got is None or not _near(got, last, tbl.HELD_ARM_MOVED_UNITS):
                # 4.3.50 (table re-review, MUST-A): its own id, so the page says what is true
                # (the held arm was moved while it waited; nothing that moves was sent)
                raise d._doubt(f"before the homing the held arm reads {got}, not {last}, where "
                               f"ChromIQ left it")
            # 4.3.57 (item 21): within the held arm's own creep (tbl.HELD_ARM_MOVED_UNITS)
            d.log("DATA", f"the held arm crept from {tuple(last)} to {tuple(got)} while it "
                          f"waited (within {tbl.HELD_ARM_MOVED_UNITS} units, its own creep): "
                          "the homing starts from there")
        # 2026-11-21: the vendor's way home (a detour to the home line first, from the back strip
        # and from the far side; geometry.homing_detour); the back strip is no longer refused
        got = self._way_home(got)
        # 4.3.47's window (0.8-8.0 s); 4.3.52: a held arm may now start close to the resting
        # place, so from there the lower edge is the START homing's (homing_window); 2026-11-21:
        # so may a free arm, or one whose state is not known (a table found in its aiming mode:
        # i1Profiler homed such an arm from (1104, 43) in 0.336 s, the owner's recording N1)
        window = (0.8, 8.0) if d.arm_free is not False and not tbl.START_GUARD.contains(got) \
            else (min(homing_window(got)[0][0], 0.8), 8.0)
        try:
            d.c_exchange(tbl.WIRE["home"], 0, window=window, timeout=15.0,
                         late_is_doubt=False)
        except tbl.MoveOutside as exc:
            p = d.position()
            if not tbl.REST_GUARD.contains(p):
                raise d._doubt(f"after a slow homing the arm reads {p}")
            raise StageFailed("homing_late_but_at_rest", took=round(exc.took, 3)) from None
        d.exchange("status")
        d.exchange("f0")
        d.mode_on = False
        for _ in range(2):
            d._f4("00")
        p = d.position()
        self._alignment_homed()
        if not tbl.REST_GUARD.contains(p):
            d.outside_at = p
            raise d._doubt(f"after the homing the arm reads {p}, not at its resting place")
        d.state = "b_done"

    def _way_home(self, got):
        """2026-11-21, THE VENDOR'S WAY HOME (geometry.homing_detour): from the reading *got*
        (taken right before), the detour moves i1Profiler was recorded sending before its homing
        from there, each an m0 at speed 200 to the home line (R1 from the back strip, N3 from
        the far side), each arrival read (and once more after 0.3 s when it reads beside, as
        every computed move). Returns the reading the homing starts from: *got* itself where
        the vendor homes straight. A free arm (or one whose state is not known) is read once
        more first and must stand still (a hand on it shows as a difference). Raises
        StageFailed (nothing sent) only where no way home can be sent (a place in the back
        strip beyond the left end of the target area)."""
        d = self._table
        legs = geo.homing_detour(got)
        if legs is None:
            self._no_way_home(got)
        if not legs:
            return got
        d.log("DATA", f"the way home from {tuple(got)}: first to "
                      + " then ".join(str(tuple(t)) for t in legs)
                      + f" at speed {geo.DETOUR_SPEED}, as i1Profiler does from there, then the "
                        "homing")
        entry = {"from": list(got), "legs": [list(t) for t in legs], "arrivals": []}
        self.detours.append(entry)
        a = got
        if d.arm_free is not False:
            b = d.position()
            if not _near(b, a, tbl.STILL_UNITS):
                raise d._doubt(f"before the way home the arm reads {b}, not {a}: it moved "
                               "while nothing was sent")
            a = b
            # the way out of the back strip goes straight ahead from where the arm reads NOW
            legs = geo.homing_detour(a)
            if not legs:
                return a if legs == () else self._no_way_home(a)
            entry["legs"] = [list(t) for t in legs]
        phase = "back_strip" if geo.in_back_strip(a) else "out"
        for t in legs:
            win = geo.move_window(a, t, geo.DETOUR_SPEED)
            d.detour_phase = phase
            try:
                d.c_exchange(geo.detour_line(*t), 0, window=win, timeout=win[1] + 4.0,
                             late_is_doubt=False)
                late = None
            except tbl.MoveOutside as exc:
                late = exc
            finally:
                d.detour_phase = None
            p = d.position()
            if not _near(p, t):
                d.c_wait(ARRIVAL_RECHECK_S)
                p = d.position()
                if not _near(p, t):
                    d.outside_at = p
                    raise d._doubt(f"on the way home the arm reads {p}, not {t} (twice)")
            if late is not None:
                d.log("DATA", f"on the way home the move to {t} took {late.took:.2f} s (outside "
                              f"{late.lo:.2f}-{late.hi:.2f} s); the arm reads {p}, where it was "
                              "sent")
            entry["arrivals"].append(list(p))
            a = p
            phase = "out"
        return a

    def _no_way_home(self, p):
        raise StageFailed("arm_in_the_back_strip", read=p,
                          arm_free=bool(self._table.arm_free))

    # ---- 2026-11-21: THE TABLE WITHOUT i1PROFILER: a table found in its aiming mode ----------
    # The owner, 2026-11-21: "remember that driving the table should work without involving
    # i1profiler". An ending without the homing (Stop with "Leave it there", "Not now" and Close,
    # the window closed, the app quit or killed, an error, a lost link) leaves the table in its
    # aiming mode, and a0 then answers with bit 0x40 (511800 / 530000 / 540000), also after a
    # power cycle. Until 4.3.54 every later START refused such a table and the pages sent the
    # person to i1Profiler. i1Profiler itself, recorded meeting such a table (the table owner's
    # N1, 21 Nov 2026: a0 530000, f4 01 x4; the owner's start-up capture of 19 Nov 2026,
    # recording A: a0 511800, i0, f4 01 x4), does nothing special: its usual opening, then its
    # usual homing s0 p0 i1 s0, and the mode ends with f0 (at the end of a job: i1 s0 f0 f4 f4,
    # R19 513.6-517.6). So does ChromIQ now: the hands-off question (with the guidance off: the
    # countdown), then i1Profiler's end of a job s0 p0 [way home] i1 s0 f0 f4 f4 p0 (the same
    # lines ChromIQ ends every measurement with), the arm read at rest, and the measurement goes
    # on. A just-switched-on table in that mode gets its recorded start-up first (recording A),
    # and then f0 f4 f4 p0.

    def _repair_why(self) -> "str | None":
        """None when ChromIQ may end the aiming mode it found left on (with the homing); else
        why not. STATES only, from the table's answers."""
        d = self._table
        if d is None or self.phase != "open":
            return "table_not_open"
        if not getattr(d, "mode_left_on", False):
            return "aiming_mode_not_left_on"
        if self._repair_tried:
            return "tried_already"
        if d.link_lost_at is not None:
            return "link_lost"
        if d.motion_unconfirmed or d.closed_reason == "a scan move may be pending":
            return "movement_may_be_unfinished"
        if d.state == "cold" or (d.start_up_sent and not d.cold_done):
            return "table_not_started"
        reason = d.closed_reason
        mixed = bool(getattr(d, "f4_mixed", False)) and reason is not None and \
            reason.startswith("f4 answered")
        if reason is not None and not reason.startswith(HOME_AFTER_STOP_REASONS) and not mixed:
            return "stop_not_at_a_place_check"
        if self.stopped_by_person:
            return "stopped_by_person"
        if self.instrument_out:
            return "instrument_not_in_the_arm"
        return None

    def repair_at_start(self) -> StepResult:
        """At a START on a table whose opening found the aiming mode left on (a0 with bit 0x40,
        f4 01 x4): the hands-off question, then i1Profiler's end of a job from wherever the arm
        stands (the vendor's way home where it was recorded), the arm read at rest with the mode
        off; then the measurement goes on as at any START. Once per sitting."""
        step = "repair_at_start"
        if self._gen is not None:
            return self._begin(step, None)
        why = SESSION_ENDED if self.ended is not None else self._repair_why()
        if why:
            return self._result(step, Kind.REFUSED, why)
        return self._begin(step, self._repair_at_start())

    def _repair_at_start(self):
        d = self._table
        self.runs[(self.page, "f")] = self.runs.get((self.page, "f"), 0) + 1
        self._start_block("repair_at_start")
        yield from self._repair_homing(d.position_now, "repair_at_start")
        return {"read": d.position_now, "repaired": True, "a0": d.a0_answer}

    def _repair_homing(self, found, stage: str):
        """The repair itself (a generator): its hands-off question, then the lines. With the
        sending stopped at a place check (the start-up's own reading before its homing), it is
        opened for exactly these lines and, with the arm read at rest, for the measurement."""
        d = self._table
        mixed = bool(getattr(d, "f4_mixed", False))
        if mixed:
            d.log("DATA", f"the repair offered after mode answers that differ (a0 = "
                          f"{d.a0_answer}); the same lines as always, asked first")
        place = found
        if place is None and not self.guided_now and not mixed and d.closed_reason is None:
            # item 74, P3: where the arm stands decides whether the countdown may stand in for
            # the question: one plain position query, nothing moves. In the guided mode the
            # question is asked anyway, and nothing is added
            self._grant("where the arm stands, before the aiming mode found at the start is "
                        "ended", 1, 0)
            self._step("repair_where", 1, 0)
            try:
                place = d.position()
            finally:
                d.current_step = None
        detail = {"step": "repair_at_start", "page": self.page + 1,
                  "at_start": True, "aiming_left_on": True, "f4_mixed": mixed,
                  "arm_at_rest": place is not None and start_place(place) == "at_rest",
                  "a0": d.a0_answer, "inline": stage != "repair_at_start"}
        countdowns = len(self.countdowns)
        ans = yield Ask(Confirm.GO, detail)
        by_countdown = len(self.countdowns) > countdowns
        self._start_case_answer(ans)
        if ans != "yes":
            raise PersonStopped("person_chose_back")
        why = self._repair_why()            # nothing may have changed while it was asked
        if why:
            raise StageFailed(why)
        self._check_other_program()
        self._repair_tried = True
        stopped_because = d.closed_reason
        if stopped_because is not None:
            d.reopen_for_homing(stopped_because, cp.HOME_DETOUR)
        else:
            self._grant("the homing that ends the aiming mode found at the start", *cp.HOME_DETOUR)
        d.log("DATA", f"the table was found in its aiming mode (a0 {d.a0_answer}): ChromIQ sends "
                      "i1Profiler's end of a job (s0 p0 i1 s0 f0 f4 f4 p0) to bring the arm home "
                      "and end the mode, as i1Profiler does with such a table")
        # fix round (review N1): this homing's own place, never an earlier homing's
        self.homed_from = None
        declined = False
        try:
            try:
                self._end_of_job(stage, only_from_rest=by_countdown)
            except _LeftTheRestPlace as left:
                # safety review 2, S1: only s0 and p0 were sent; nothing moved. Nobody was asked
                # (the countdown stood in for an arm at its resting place), and the arm is not
                # there any more: now the person is, and the rest of the sitting with them
                d.current_step = None
                d.log("DATA", f"the arm was read at its resting place, and at {left.now} right "
                              "before the homing: the question is asked, nothing moved")
                self._turn_guided("the arm left its resting place during the countdown")
                self._repair_tried = False          # "Not now": the same offer stays
                ans = yield Ask(Confirm.GO, dict(detail, arm_at_rest=False))
                self._start_case_answer(ans)
                if ans != "yes":
                    declined = True
                    raise PersonStopped("person_chose_back") from None
                why = self._repair_why()
                if why:
                    raise StageFailed(why) from None
                self._check_other_program()
                self._repair_tried = True
                self._grant("the homing that ends the aiming mode, asked for after the arm left "
                            "its resting place", *cp.HOME_DETOUR)
                self._end_of_job(stage)
        except BaseException:
            if not declined:
                self.start_homing_failed = True
            if stopped_because is not None:
                d.close_for_sending("the homing that ends the aiming mode did not end at the "
                                    "resting place; nothing more is sent in this measurement")
            raise
        finally:
            d.current_step = None
        d.mode_left_on = False
        if stopped_because is not None and mixed:
            # last round: after mode answers that differed, the arm is home and the mode ended,
            # but this sitting began in a state ChromIQ does not know: it ends here; the next
            # START opens the table afresh (its answers are read again)
            d.close_for_sending("the arm is home after mode answers that differed; START again")
            d.f4_mixed = False
        elif stopped_because is not None:
            d.reopen_after_homing()
        self.repaired_at_start += 1
        self.brought_home_at_start += 1
        # 4.3.57 (item 20): where the arm stood, as read right before the homing (*found* is
        # None when nothing had read it before the question)
        d.log("DATA", f"the aiming mode is ended and the arm is at its resting place "
                      f"{d.position_now} (found {self.homed_from or found}); "
                      "the measurement goes on")

    def _end_mode_at_rest(self) -> None:
        """A just-switched-on table found in its aiming mode: after its recorded start-up (which
        ends with the homing, i1 s0) the mode is ended with i1Profiler's end-of-job tail f0 f4 f4
        and the arm read at rest (R19 513.6-517.6). Nothing that moves is sent."""
        d = self._table
        self._grant("the end of the aiming mode found at the start", *cp.END_MODE)
        self._step("start_up_end_mode", *cp.END_MODE)
        try:
            d.exchange("f0")
            d.mode_on = False
            for _ in range(2):
                d._f4("00")
            p = d.position()
        finally:
            d.current_step = None
        if not tbl.REST_GUARD.contains(p):
            d.outside_at = p
            raise d._doubt(f"after the end of the aiming mode the arm reads {p}, not at its "
                           "resting place")
        d.mode_left_on = False
        self.repaired_at_start += 1
        d.log("DATA", f"the aiming mode found at the start is ended (f0); the arm is at its "
                      f"resting place {p}")

    # ==== step 7: READING ========================================================================
    # ---- options, resume ---------------------------------------------------------------------
    def set_options(self, chartread_args=None, options: "sp.ReadOptions | None" = None,
                    only_locs=None, fields_as_built_on: bool = False,
                    chosen_strips=None, aim_at: "str | None" = None) -> StepResult:
        """The Measure tab's options for this session (its chartread arguments, or a ReadOptions),
        and optionally the patches to read (a refinement strips file's patches). Sends nothing.
        An option the table cannot honour without changing what is measured is REFUSED (the
        reading steps refuse "option_refused" until it is taken out); one with no meaning on
        the table is dropped with its reason. Resume (-r) reads only what the run's partial
        measurement lacks; with *only_locs* every one of those patches, also the ones it has a
        reading of (Basti, 2026-12-22): that reading stays until the new one is saved.

        Fix round 10 (review 10, M-4): *fields_as_built_on* is the person's "Measure the rest
        that way" after ``options_change_the_fields``: the field options (-l -L -n -H) are
        taken from the readings this session builds on instead of the tab's, and everything
        else stays as asked (the resume, its base, the patches to read, -S, -N, -A ...).

        Fix round 10 (open point a): with -r and *only_locs* on a COMPLETE run measurement this
        is a REFINEMENT: only those patches are read again, and the Save replaces exactly their
        readings in the run's measurement (the hand path's guided re-measurement).

        ONLY THESE STRIPS (Beta, 2026-11-29, DESIGN.md v2 §1, §2): *chosen_strips* is the set of
        patch locations of the strips the person named. The session then ALWAYS builds on the
        run's measurement when it holds readings (``Run.measurement_ti3``; for a verification the
        staged file), whatever -r says, and never replaces it: without -r the named strips are
        read whole; with -r on a partial measurement only their missing patches, on a complete
        one the whole strips (the refinement rule). The refine list, when given too, narrows the
        set, and what is left of it is read whole; the dual top-up is cut to it. With no readings
        to build on, the named strips become a partial measurement. Refused before anything opens: ``chosen_strips_without_base``
        (the run holds readings and nothing is built on them: a caller's bug, never a replace),
        ``chosen_strips_read_already`` (-r, and every named patch has a reading),
        ``chosen_strips_outside_the_refine_list``. Any session that would build on an AVERAGE of
        two or more reads is refused ``averaged_base`` (-r, the refine list and the strips).

        AIM AT (Beta, 2026-11-29): *aim_at* "centres" or "corners" (None: unchanged), kept for
        the sitting; anything else is refused ``aim_at_unknown``."""
        if self._gen is not None:
            return self._result("options", Kind.REFUSED, "another_step_waits_for_a_confirmation")
        if self.ended is not None:
            return self._result("options", Kind.REFUSED, SESSION_ENDED)
        if any(self.row_status.values()):
            return self._result("options", Kind.REFUSED, "rows_read_already")
        if self.phase != "new":
            # review 8, S-3: the caps are derived at open() from what is to be read; what is to
            # be read cannot change after it
            return self._result("options", Kind.REFUSED, "already_opened")
        if aim_at is not None:
            if aim_at not in sc.AIM_WAYS:
                return self._result("options", Kind.REFUSED, "aim_at_unknown", aim_at=str(aim_at))
            if aim_at != self.aim_at:
                self.diag.log("INFO", f"aim at: {aim_at} (charts without crosses: "
                                      + ("the outer corner of each corner patch)"
                                         if aim_at == sc.AIM_CORNERS
                                         else "the centre of each corner patch)"))
            self.aim_at = aim_at
        before = (self.options_report, self._requested)
        if chartread_args is not None:
            rep = sp.options_from_chartread_args(chartread_args)
        else:
            rep = sp.OptionsReport(options or sp.ReadOptions())
        if fields_as_built_on:
            rep = self._report_with_fields_built_on(rep)
            if rep is None:
                self.options_report, self._requested = before
                self._apply_locs()
                return self._result("options", Kind.REFUSED, "options_change_the_fields",
                                    field_options=list(FIELD_OPTIONS), as_built_on=False)
        chosen = set(chosen_strips) if chosen_strips is not None else None
        before_chosen = self.chosen_strips
        self.options_report = rep
        self.chosen_strips = chosen
        asked0 = set(only_locs) if only_locs is not None else None
        if chosen is not None:
            # the refine list, when it is also ticked, narrows the named strips further
            asked0 = set(chosen) if asked0 is None else (asked0 & chosen)
        self._refine_list = only_locs is not None and rep.options.resume
        self._requested = (asked0, None)
        self._apply_locs()
        detail = {"used": list(rep.used), "no_meaning": dict(rep.no_meaning),
                  "refused": dict(rep.refused)}
        if chosen is not None:
            detail["chosen_strips"] = len(chosen)
        self.diag.log("INFO", "reading options: " + json.dumps(detail))

        def refuse(reason, **more):
            self.options_report, self._requested = before
            self.chosen_strips = before_chosen
            self._apply_locs()
            return self._result("options", Kind.REFUSED, reason, **{**detail, **more})
        if rep.options.strip and self.hexagonal():
            # ITEM 80d: a chart of hexagonal patches is read patch by patch only; strips (and
            # with the dual scan, dual rows) are refused here, before anything opens
            return refuse(sp.HEX_ROWS_REFUSED)
        if chosen is not None and not asked0:
            return refuse("chosen_strips_outside_the_refine_list")
        if rep.options.resume and self._earlier_dirs:
            # review 8, S-3: an adoption already reads only what the run's partial measurement
            # and the adopted readings lack (and keeps the partial as its base)
            detail["resume_by_adoption"] = True
        elif rep.options.resume and not (chosen is not None
                                         and self._chosen_base_state() is None):
            from workflow.measurement_state import Ti3State, classify, unread_locations
            base = Path(self.run.measurement_ti3) if self.run is not None else None
            if base is None or self._chart_ti2 is None or not base.is_file():
                return self._result("options", Kind.REFUSED, "nothing_to_resume", **detail)
            facts = classify(base, self._chart_ti2)
            unread = unread_locations(base, self._chart_ti2)
            asked = self._requested[0]
            fill = self._m0_only_to_fill(base)
            if chosen is not None:
                # the dual top-up is cut to the named strips (DESIGN.md v2 §1)
                fill &= chosen
            if fill:
                # 4.3.50 (Basti's rule of 19 Nov 2026, as by hand): Continue Measurement with the
                # dual scan also reads again the patches of the run's dual measurement that are
                # M0 only (their rows' second pass failed or was not made), so that they get
                # M1 and M2; the measurement stays the base, their new readings replace theirs
                detail["fill_m0_only"] = len(fill)
            if facts.state is Ti3State.COMPLETE and (asked or fill):
                # open point a: a refinement re-reads the patches asked for (the strips the
                # quality check named) on the complete measurement, which stays the base
                self._requested = (set(asked or ()) | fill, base)
                self._apply_locs()
                detail["refine"] = len(self.only_locs)
            elif facts.state is not Ti3State.PARTIAL or not unread:
                return self._result("options", Kind.REFUSED, "nothing_to_resume",
                                    state=facts.state.value, **detail)
            else:
                # a list of strips to refine is read whole in one go (Basti, 2026-12-22)
                want = (set(unread) if asked is None else asked if self._refine_list
                        else asked & set(unread)) | fill
                if chosen is not None and not want:
                    return refuse("chosen_strips_read_already")
                self._requested = (want, base)
                self._apply_locs()
                detail["resume_unread"] = len(self.only_locs)
                if self._refine_list:
                    detail["read_again"] = len(self.only_locs - set(unread))
        elif chosen is not None and not self._earlier_dirs:
            # ONLY THESE STRIPS without -r: the named strips read whole, on the run's
            # measurement when it holds readings (partial or complete), else a partial of them
            state = self._chosen_base_state()
            base = Path(self.run.measurement_ti3) if state is not None else None
            self._requested = (self._requested[0], base)
            self._apply_locs()
            detail["chosen_base"] = state or "none"
        if chosen is not None and self._resume_base is None and self._run_holds_readings():
            # DESIGN.md v2 §1 (B-1), the job's own net: the named strips are never saved in the
            # place of a measurement that holds readings, whatever the caller did
            return refuse("chosen_strips_without_base")
        averaged = self._averaged_reads(self._resume_base)
        if averaged >= 2:
            # DESIGN.md v2 §5 (S-4): re-reading patches of an average would put one read into it
            return refuse("averaged_base", reads=averaged)
        clash = self._fields_clash(rep.options)
        if clash is not None:
            # review 9, S-2: the readings this session builds on (adopted ones, or the run's
            # partial measurement for a resume) define the fields; an option that would make
            # the new readings unlike them is refused, nothing else changes, so the session can
            # never become impossible to save
            self.options_report, self._requested = before
            self._apply_locs()
            return self._result("options", Kind.REFUSED, "options_change_the_fields",
                                builds_on=clash, asked=shape_of_options(rep.options),
                                field_options=list(FIELD_OPTIONS), **detail)
        built_on = self.built_on_white()
        if built_on is not None and built_on != self.white_asked():
            # review 14, M-2: the readings this session completes (a resume's or refinement's
            # base, or adopted readings) were made with the other white reference; readings of
            # both kinds cannot go into one file, so this is refused BEFORE anything is opened,
            # with what the person can do (the option, or a new measurement)
            self.options_report, self._requested = before
            self._apply_locs()
            return self._result("options", Kind.REFUSED, "built_on_another_white_reference",
                                built_on=built_on, asked=self.white_asked(), **detail)
        if self._earlier_dirs:
            # review 8, S-3: options set after an adoption keep it (never silently undone)
            detail["adopted_still_missing"] = len(self.only_locs or ())
        # 4.3.115: -H as ASKED. For strip rows options_from_chartread_args drops -H as having no
        # meaning (NO_MEANING_STRIP), so rep.options.high_res is False there and the dual scan's
        # -H refusal never fired: the rows were read as dual rows with -H ticked (reproduced
        # 18 Dec 2026). Patch by patch keeps -H in the options and was refused already.
        why = self._dual_refusal(rep.options, high_res_asked="-H" in rep.no_meaning)
        if why:
            self.options_report, self._requested = before
            self._apply_locs()
            return self._result("options", Kind.REFUSED, why, **detail)
        if not rep.ok:
            return self._result("options", Kind.REFUSED, "option_refused", **detail)
        return self._result("options", Kind.OK, "", **detail)

    def _m0_only_to_fill(self, base: Path) -> "set[str]":
        """4.3.50: with the dual scan on, the read patches of the run's DUAL measurement *base*
        that are M0 only (``i1pro3_conditions.m0_only_locs``: not in its partial pair, or every
        read patch when it has no pair); empty otherwise (the dual scan off, a single-scan base,
        an average: never completed by Continue, as by hand)."""
        if self.dual is None:
            return set()
        try:
            import workflow.i1pro3_conditions as ic
            import workflow.dual_scan.storage as S
            if not S.read_dual_record(base).dual:
                return set()
            return set(ic.m0_only_locs(base))
        except Exception:      # noqa: BLE001 - unreadable: nothing promised, nothing added
            return set()

    def _chosen_base_state(self) -> "str | None":
        """"partial" or "complete" when the run's measurement (for a verification: the staged
        file) holds readings a session can build on, else None (no file, a header only, an
        empty or unreadable file: counted as none, DESIGN.md v2 §1.5)."""
        from workflow.measurement_state import Ti3State, classify
        if self.run is None or self._chart_ti2 is None:
            return None
        base = Path(self.run.measurement_ti3)
        if not base.is_file():
            return None
        try:
            st = classify(base, self._chart_ti2).state
        except Exception:      # noqa: BLE001 - unreadable: nothing to build on
            return None
        return st.value if st in (Ti3State.PARTIAL, Ti3State.COMPLETE) else None

    def _run_holds_readings(self) -> bool:
        """Whether the run's measurement file holds any reading at all (a file whose header and
        body disagree included): what Only these strips may never take the place of."""
        from workflow.measurement_state import classify
        if self.run is None or self._chart_ti2 is None:
            return False
        base = Path(self.run.measurement_ti3)
        if not base.is_file():
            return False
        try:
            return bool(classify(base, self._chart_ti2).has_readings)
        except Exception:      # noqa: BLE001 - a file nobody can read holds nothing usable
            return False

    def _averaged_reads(self, base: "Path | None") -> int:
        """How many reads the measurement *base* is the average of; 0 when it is not an average.

        Judged from the FILE ITSELF (safety review S-1, 2026-11-29), never from the count of
        ``reads/`` alone: "Use last read only" keeps the reads and puts a copy of one of them in
        place, and in the middle of an averaging set the run's file is a new single read (often
        a partial one) beside two or more earlier reads. Argyll's ``average`` writes no mark of
        its own, so an average is recognised as what it is: a file that holds exactly the
        patches of every read, is byte for byte none of them, and whose XYZ is their mean."""
        if base is None or self.run is None:
            return 0
        try:
            base = Path(base)
            if base.resolve() != Path(self.run.measurement_ti3).resolve():
                return 0
            reads_of = getattr(self.run, "reads", None)
            reads = list(reads_of()) if callable(reads_of) else []
            if len(reads) < 2:
                return 0
            data = base.read_bytes()
            if any(Path(r).read_bytes() == data for r in reads):
                return 0                              # "Use last read only": one read
            mine = _xyz_by_loc(base)
            theirs = [_xyz_by_loc(r) for r in reads]
            if not mine or any(set(t) != set(mine) for t in theirs):
                return 0                              # not the same patches: a single read
            for loc, xyz in mine.items():
                for i in range(3):
                    mean = sum(t[loc][i] for t in theirs) / len(theirs)
                    if abs(xyz[i] - mean) > 1e-3 + 1e-4 * abs(mean):
                        return 0
            return len(reads)
        except Exception:      # noqa: BLE001 - not known: not refused for it
            return 0

    def _dual_refusal(self, opts: "sp.ReadOptions",
                      high_res_asked: bool = False) -> "str | None":
        """The dual scan on the table (2026-11-18): an option or a measurement it cannot go on
        with, as the hand dual scan refuses them (reason ids of workflow/dual_scan/reasons.py).
        Never anything without the dual scan. *high_res_asked*: the tab asked for -H although
        the options dropped it (strip rows, NO_MEANING_STRIP); refused as -H is (4.3.115)."""
        import workflow.dual_scan.storage as S
        base = self._resume_base
        if self.dual is None:
            # a single-scan session never writes into a dual measurement (and the other way)
            if base is not None and S.read_dual_record(base).dual:
                return "mixed_scan_kind"
            return None
        if opts.skip_initial_calibration:
            return "dual_needs_a_calibration"
        if opts.high_res or high_res_asked:
            return "dual_high_resolution"
        if base is not None:
            rec = S.read_dual_record(base)
            if not rec.dual and S._has_readings(Path(base)):
                return "mixed_scan_kind"
            if rec.dual and rec.scale is not None and round(rec.scale, 4) != round(
                    self.dual.scale, 4):
                return "mixed_factor"
        return None

    def _report_with_fields_built_on(self, rep: "sp.OptionsReport") -> "sp.OptionsReport | None":
        """*rep* with its field options replaced by those that save what the readings this
        session builds on hold (M-4). Needs the resume's base (or the adoption) to be known:
        it is worked out from the run's measurement as set_options would. None when no
        option set gives that shape."""
        shape = self._adopted_shape if self._earlier_dirs else None
        if shape is None and rep.options.resume and self.run is not None:
            base = Path(self.run.measurement_ti3)
            shape = ms.fields_shape(base) if base.is_file() else None
        if shape is None:
            return rep
        o = replace(rep.options, save_lab=bool(shape.get("lab") and not shape.get("xyz")),
                    save_lab_and_xyz=bool(shape.get("lab") and shape.get("xyz")),
                    no_spectral=not shape.get("spectral"),
                    high_res=bool(shape.get("high_res")))
        if shape_of_options(o) != shape:
            return None
        used = tuple(u for u in rep.used if u not in FIELD_OPTIONS) + o.reader_args_fields()
        return replace(rep, options=o, used=used)

    def _fields_clash(self, opts: "sp.ReadOptions") -> "dict | None":
        """The fields of the readings this session builds on (the adopted sessions' readings,
        else the run's partial measurement a resume completes) when *opts* would save other
        ones; None when they agree or nothing is built on."""
        shape = self._adopted_shape if self._earlier_dirs else None
        if shape is None and self._resume_base is not None:
            shape = ms.fields_shape(self._resume_base)
        if shape is None or shape == shape_of_options(opts):
            return None
        return shape

    def white_asked(self) -> str:
        """The white reference the option asks for: "stored" or "own" (review 14, M-2)."""
        return "stored" if self.stored_tile_white else "own"

    def built_on_white(self) -> "str | None":
        """Review 14, M-2: the white reference of the readings this session builds on (adopted
        readings, else the run's measurement a resume or refinement completes); None when it
        builds on nothing."""
        if self._earlier_dirs and self._adopted_white is not None:
            return self._adopted_white
        if self._resume_base is not None:
            return ms.white_of(self._resume_base)
        return None

    def white_needed(self) -> str:
        """The white reference this session's next calibration must give: the one decided at
        its first calibration, else the one of the readings it builds on, else the option's."""
        return self.session_white or self.built_on_white() or self.white_asked()

    # ---- readiness -----------------------------------------------------------------------------
    def _apply_locs(self) -> None:
        """What this session reads: the patches the options asked for (a refinement's, or a
        resume's), cut to what an adoption still lacks; the base is the run's partial
        measurement either way (review 8, S-3: neither undoes the other)."""
        locs, base = self._requested
        if self._earlier_dirs:
            alocs, abase = self._adopted
            if self._refine_list and locs is not None:
                # a refine list is read whole: only what the adopted sessions read of it is done
                src = ms.m0_sources(self._earlier_dirs, abase)
                # (with the dual scan: not a row of which they have the lamp's reading only)
                locs = {q for q in locs if (s := src.get(q, ("",)))[0] != "row"
                        or (self.dual is not None and not s[2].get("conditions"))}
            elif self.chosen_strips is None or self.options_report.options.resume:
                locs = set(alocs) if locs is None else locs & set(alocs)
            # ONLY THESE STRIPS without -r: the named strips are read whole on top of the
            # adopted readings (this sitting's readings are the newest, so they win)
            base = abase
        self.only_locs, self._resume_base = locs, base

    def _reading_ready(self, step: str) -> "str | None":
        d = self._table
        key = STAGE_KEY[step]
        if self.diag.folder is None:
            return "no_session_folder"
        if not self.options_report.ok:
            return "option_refused"
        rest = self.at_rest() or self.unread_rest() or self.parked()
        if key in ("c1", "c2"):
            # 4.3.53 fix round (D8): no limit per page (see _ready)
            if not rest:
                return "arm_not_at_rest"
            if key == "c2" and not self._has_white():
                return "needs_calibration"
            return None
        # a row
        if self.needs_aims():
            return "needs_alignment"
        if not self.out_known() and d.arm_free is not True:
            return "arm_not_out_on_the_sheet"
        if not self._has_white():
            return "needs_calibration"
        return None

    def _has_white(self) -> bool:
        return self.calibration is not None or self.options_report.options.skip_initial_calibration

    def calibration_left_s(self) -> "float | None":
        """Seconds the job's own white has left (None: no timed white, e.g. -N)."""
        if self.calibration is None or self.calibration.get("t") is None or self._table is None:
            return None
        return sp.CAL_VALID_S - (self._table.t.now() - self.calibration["t"])

    def _calibration_due_for(self, n: int) -> bool:
        if self.calibration_due:
            return True
        left = self.calibration_left_s()
        if left is None:
            return False
        if self.instrument.patch_s is not None:
            # 4.3.122: its lamp wait is longer; a longer one set in Preferences comes on top
            each = self.instrument.patch_s + max(0.0, (self.lamp_off_ms or 0) / 1000.0
                                                 - self.instrument.lamp_wait_s)
            return left < sp.row_seconds(n, each) + sp.CAL_MARGIN_S
        return left < sp.row_seconds(n) + sp.CAL_MARGIN_S

    def _again_refused(self) -> "str | None":
        """4.3.53 fix round (inventory D7): None. Until 4.3.52 a third row read again on one
        page was refused ("rows_read_again_limit"); that limit only bounded the caps' allowance,
        never anything physical, and the person decides how often to try again. Each row read
        again now adds its own lines to the session's caps (:meth:`_grant_for_row`)."""
        return None

    #: 4.3.53 fix round (D7 / D8): what one more run of a stage may send (lines, movements),
    #: added to the session's caps when it starts (the caps keep their own allowance as well)
    RUN_GRANT = {"park": cp.PARK, "d1": cp.ALIGN_CYCLE, "dz": cp.CREEP,
                 "f": (cp.HOME[0] + cp.WAY_BACK[0] + 2, cp.HOME[1] + cp.WAY_BACK[1]),
                 "c1": cp.CALIBRATION, "c2": cp.TILE_READING}

    def _grant(self, why: str, lines: int, moves: int) -> None:
        """Adds (lines, moves) to the session's caps for a run a person asked for or the job
        repeats once by itself (never raises; nothing is sent)."""
        d = self._table
        if d is None or getattr(d, "c_caps", None) is None or (lines <= 0 and moves <= 0):
            return
        d.c_caps = (d.c_caps[0] + int(lines), d.c_caps[1] + int(moves))
        self.caps_granted.append((why, int(lines), int(moves)))
        try:
            d.log("DATA", f"caps +{lines} lines / +{moves} movements for {why}: now "
                          f"{d.c_caps[0]} / {d.c_caps[1]}")
        except Exception:      # noqa: BLE001 - a record only
            pass

    def _take_back(self, why: str, lines: int, moves: int) -> None:
        """What a grant for ONE reading (the check of the aiming points used again) left
        unused leaves the session's caps again, so that nothing else can send on it."""
        d = self._table
        if d is None or getattr(d, "c_caps", None) is None or (lines <= 0 and moves <= 0):
            return
        d.c_caps = (d.c_caps[0] - int(lines), d.c_caps[1] - int(moves))
        self.caps_granted.append((f"{why}: unused", -int(lines), -int(moves)))
        try:
            d.log("DATA", f"caps -{lines} lines / -{moves} movements, not used for {why}: now "
                          f"{d.c_caps[0]} / {d.c_caps[1]}")
        except Exception:      # noqa: BLE001 - a record only
            pass

    def _grant_for_run(self, key: str) -> None:
        """A stage run beyond the first of its kind on this page brings its own allowance, but
        only when a PERSON answered something since the last run of that kind was granted (the
        person decides how often to try again; a program that repeats a step with nobody
        answering still meets the caps: the runaway protection)."""
        if self.runs.get((self.page, key), 0) <= 1 or key not in self.RUN_GRANT:
            return
        if self.person_answers <= self._granted_at.get(key, -1):
            return
        self._granted_at[key] = self.person_answers
        ln, mv = self.RUN_GRANT[key]
        self._grant(f"run {self.runs[(self.page, key)]} of {key} on page {self.page + 1}",
                    ln, mv)

    def _grant_for_row(self, plan) -> None:
        """A row read again (by the person's answer, or once by itself) brings its own
        allowance: the row's cost and its automatic second moves."""
        n = len(plan.patches)
        ln, mv = cp.row_cost(n, self.dual is not None)
        ln += cp.BESIDE_RETRIES_PER_ROW * cp.BESIDE_RETRY[0]
        mv += cp.BESIDE_RETRIES_PER_ROW * cp.BESIDE_RETRY[1]
        if plan.kind == "spot":
            sl, sm = cp.spot_row_step(n)
            ln, mv = max(ln, sl), max(mv, sm)
        self._grant(f"row {plan.index + 1} of page {self.page + 1} read again", ln, mv)

    # ---- the reader ------------------------------------------------------------------------
    def _consent_facts(self) -> "list[str]":
        system = self.preflight_seen.system if self.preflight_seen is not None else ""
        return list(READER_CONSENT_FACTS) + (list(READER_CONSENT_FACTS_MAC)
                                             if system == "macos" else [])

    def _start_reader(self, folder: Path, name: str, patches, calibrate: bool,
                      moves_next: bool = False, dual_args=()):
        """Part C's instrument_ready() and spot_reader(): the helper can run, exactly one
        i1Pro 2 and no other instrument, the consent (once in the session, before the FIRST
        reader starts), then the reader. A generator (the consent is a confirmation).
        *moves_next*: the arm moves once the reader is open (a row): a consent answered here
        is followed by the hands-off GO before the reader starts (final fix round, M-1)."""
        if not self._press_join():
            raise StageFailed(BUTTON_WAIT_HOLDS)
        why = self._helper_check()
        if why:
            raise StageFailed(why)
        chk = self._instrument_check()
        self.diag.log("INST", f"instrument check before the reader: {chk.state} "
                              + json.dumps(chk.detail))
        if chk.state != "ok":
            raise StageFailed(f"instrument_{chk.state}", **chk.detail)
        if not self.reader_consent:
            ans = yield Ask(Confirm.READER_CONSENT, {"facts": self._consent_facts()})
            if ans != "yes":
                raise PersonStopped("reader_not_started")
            self.reader_consent = True
        if moves_next:
            yield from self._hands_off(self._gen_step or "read_row")
        self._check_other_program()
        try:
            args = self.options_report.options.reader_args()
            if dual_args:
                args = tuple(args) + tuple(dual_args)
            if self.lamp_off_ms is not None:
                # 4.3.53 fix round (waits review M1): the field reaches the table's readings
                args = tuple(args) + ("--lamp-off-ms", str(self.lamp_off_ms))
            if self.lamp_off_i1pro2_ms is not None and rd.lamp_off_i1pro2_supported():
                # after 4.3.54 (V2): the i1Pro 2's own field, for the i1Pro 2 in the arm
                args = tuple(args) + ("--lamp-off-ms-i1pro2", str(self.lamp_off_i1pro2_ms))
            r = self._reader_factory(folder, name, list(patches), calibrate, args, self.diag.log)
        except (OSError, ValueError, rd.ReaderFailed) as exc:
            raise StageFailed("reader_could_not_start", error=type(exc).__name__) from None
        self.readers_started += 1
        self._open_readers.append(r)
        return r

    @staticmethod
    def _events(r) -> "list[dict]":
        proc = getattr(r, "proc", None)
        return list(getattr(proc, "events", []) or [])

    @staticmethod
    def _alive(r) -> bool:
        proc = getattr(r, "proc", None)
        try:
            return bool(proc.alive()) if proc is not None else True
        except Exception:      # noqa: BLE001
            return False

    def _open_reader(self, r, place) -> None:
        """Until the reader sits on its first patch; then the model it reports must be an
        i1Pro 2 (NEXT_STEPS 3: the helper's own report before the first move)."""
        try:
            r.open(place, timeout=sp.OPEN_TIMEOUT_S)
        except rd.ReaderFailed as exc:
            rid, det = sp.failure_id(str(exc), self._events(r), self._alive(r))
            if self._cal_refused:
                rid, det = self._cal_refused, {}
            self._close_reader(r)
            if rid == "instrument_asks_for_calibration":
                self.calibration_due = True
            raise StageFailed(rid, **det) from None
        model = sp.reported_model(self._events(r))
        key = sp.instrument_key(model)
        if key is None:
            self._close_reader(r)
            raise StageFailed("wrong_instrument" if model else "instrument_not_reported",
                              model=model)
        try:
            self._instrument_seen(key, model, self._events(r))
        except StageFailed:
            self._close_reader(r)
            raise

    # ---- the first i1Pro (Rev A to D) in the arm, 4.3.122 ----------------------------------
    @property
    def instrument(self) -> "ins.Instrument":
        """What the instrument in the arm is and can do (an i1Pro 2 until a reader said more)."""
        return ins.of_key(self.instrument_key) or ins.I1PRO2

    @property
    def first_i1pro(self) -> bool:
        return self.instrument_key == sp.I1PRO

    @property
    def _arm_name(self) -> str:
        """The instrument in the arm, for the session's log."""
        return self.instrument.label

    def _right_instrument(self, model) -> bool:
        """A row reader's instrument is the one of this sitting."""
        if self.instrument_key is None or self.instrument_key == sp.I1PRO2:
            return _is_i1pro2(model)
        return sp.instrument_key(model) == self.instrument_key

    def _instrument_seen(self, key: str, model: str, events) -> None:
        """The instrument the reader just opened reported. The first one decides for the whole
        sitting (it is opened for the calibration, with the arm at rest and nothing aimed);
        another one later is refused, and so are readings to build on that another instrument
        made. With a first i1Pro the sitting is M0 only, and whole rows are on trial."""
        if self.instrument_key is not None:
            if key != self.instrument_key:
                raise StageFailed("instrument_changed", model=model, was=self.instrument_model)
            return
        built_on = ms.instruments_read(self._earlier_dirs, self._resume_base)
        if built_on and ms.instruments_do_not_mix([model, *built_on]):
            raise StageFailed("built_on_another_instrument", model=model,
                              built_on=[str(m or "not named") for m in built_on])
        self.instrument_key, self.instrument_model = key, model
        self._look_at_the_standards()
        if not self.first_i1pro:
            return
        facts = next((dict(e) for e in events if e.get("event") == "first_i1pro"), {})
        facts.pop("event", None)
        self.first_i1pro_facts = facts
        dropped = []
        opts = self.options_report.options
        if opts.strip:
            self._start_the_row_trial(facts)
            if self.row_trial == "off":
                self.options_report = replace(self.options_report,
                                              options=replace(opts, strip=False))
                dropped.append("strips")
        if self.dual is not None and not self.instrument.dual_scan:
            self.dual = None
            dropped.append("dual")
        self.first_i1pro_dropped = tuple(dropped)
        how = ("whole rows are tried, one step at a time" if self.row_trial == "place"
               else "every row is read patch by patch"
                    + (f" ({self.row_trial_why})" if self.row_trial_why else ""))
        self.diag.log("STEP", f"the instrument in the arm is a first i1Pro ({model}): {how}, and "
                              "M0 only"
                              + (f"; not used with it: {', '.join(dropped)}" if dropped else "")
                              + "; what the reading program says of it: "
                              + (json.dumps(facts) if facts else "nothing (an older program)"))
        self._progress(event="first_i1pro", model=model, dropped=list(dropped), facts=facts,
                       rows=self.row_trial, rows_why=self.row_trial_why)

    def _look_at_the_standards(self) -> None:
        """4.3.122: the readings this sitting builds on declare another colour standard than its
        own will have (-A given one time and not the other). Nothing is converted and the file
        then names none (measurement._with_calstd); the person is told. Never raises."""
        try:
            opts = self.options_report.options
            now = {"A": "XRGA", "X": "XRDI", "G": "GMDI"}.get(opts.xrga, self.instrument.standard)
            had = tuple(sorted(ms.standards_read(self._earlier_dirs, self._resume_base) - {now}))
        except Exception:      # noqa: BLE001 - a notice only
            return
        if had:
            self.standards_differ = (had, now)
            self.diag.log("STEP", "the colour standard differs: the readings this measurement "
                                  f"builds on are in {' and '.join(had)}, the new ones will be in "
                                  f"{now}; nothing is converted, and the file names no standard")

    # ---- 4.3.122: whole rows on trial ------------------------------------------------------
    # Nobody has recorded a whole row with this instrument on the table. The scan move waits for
    # the instrument's lamp; whether this one's lamp starts it, and when the arm then sets off,
    # is not known. So: the first row patch by patch (it shows that the aims are right), then ONE
    # whole row near the middle of the page, and the others only when that one was confirmed.
    # Two whole rows in a row that are not: the rest patch by patch. A lamp that does not start
    # the move ends the sitting (as with every instrument), and whole rows are not tried again by
    # themselves: the page after the calibration offers it (try_whole_rows_again). A scan move
    # that did not come to its end for another reason (a lost connection, ChromIQ closed) says
    # nothing about the lamp: the next START tries again, and says so.

    def _start_the_row_trial(self, facts: dict) -> None:
        self.row_int_ms = ins.row_int_ms(self.instrument, facts.get("shortest_ms"))
        kept = self._reach_store.rows_state(self.instrument.key)
        if self.row_int_ms is None:
            self._no_more_rows(ROWS_NOT_PREPARED, f"it reports {facts.get('shortest_ms')} ms as "
                               "its shortest reading; whole rows are prepared for "
                               f"{' and '.join(str(v) for v in self.instrument.row_int_ms)} ms")
        elif kept is not None and kept.get("way") == ROW_TRIAL_WAY:
            self.rows_worked = kept["worked"]
            if kept["state"] is not None and kept["ended"] >= ROW_TRIAL_ENDS:
                self._rows_offer = True
                if kept["state"] != "off":       # ChromIQ was closed in the middle once more
                    self._reach_store.set_rows_state(self.instrument.key, "off", ROW_TRIAL_WAY,
                                                     ended=kept["ended"])
                self._no_more_rows(ROWS_TWICE, "remembered on this computer: "
                                   f"{kept['ended']} whole rows since the last confirmed one did "
                                   "not come to their end as recorded; the page after the "
                                   "calibration offers to try again")
                return
            if kept["state"] == "off":
                self._rows_offer = True
                self._no_more_rows(ROWS_LAMP, "remembered on this computer: the lamp did not "
                                   "start the arm; the page after the calibration offers to try "
                                   "again")
                return
            self.row_trial, self.row_trial_again = "place", kept["state"] is not None
            if self.row_trial_again:
                self.diag.log("STEP", "the last whole row did not come to its end ("
                                      + ("ChromIQ was closed while the arm was to read it"
                                         if kept["state"] == "trying" else
                                         "not for its lamp") + "): whole rows are tried again")
        else:
            self.row_trial = "place"

    @property
    def rows_can_be_tried_again(self) -> bool:
        """Whether the page after the calibration may offer whole rows again."""
        return self._rows_offer and self.row_trial_why in (ROWS_LAMP, ROWS_TWICE)

    def try_whole_rows_again(self) -> bool:
        """The person's answer on the page after the calibration: although the lamp did not start
        the arm at an earlier START, or whole rows did not come to their end twice, try them once
        more, one step at a time. What is remembered stays until the scan move is about to be sent.
        Only then, with nothing running; False otherwise."""
        if not self.rows_can_be_tried_again or self._gen is not None:
            return False
        self._rows_offer = False
        self.row_trial, self.row_trial_why = "place", None
        self.options_report = replace(
            self.options_report, options=replace(self.options_report.options, strip=True))
        self.first_i1pro_dropped = tuple(d for d in self.first_i1pro_dropped if d != "strips")
        self.diag.log("STEP", "whole rows are tried again with this instrument, as the person chose")
        return True

    def _no_more_rows(self, why: str, log: str) -> None:
        self.row_trial, self.row_trial_why = "off", why
        self.diag.log("STEP", f"whole rows are not tried with this {self._arm_name}: {log}")

    def _row_on_trial(self) -> "str | None":
        """Why the next row is read patch by patch although whole rows were chosen, or None."""
        if self.row_trial == "place":
            return ROWS_FIRST_ROW
        return self.row_trial_why if self.row_trial == "off" else None

    def _trial_order(self, left: "list[int]") -> "list[int]":
        """The first whole row on trial: the one nearest the middle of the page that is wanted
        whole; the others in their order."""
        if self.row_trial != "first":
            return left
        strips = self.sheet["pages"][self.page]["strips"]
        whole = [r for r in left if self.only_locs is None
                 or all(q.get("loc") in self.only_locs for q in strips[r - 1]["patches"])]
        if not whole:
            return left
        mid = min(whole, key=lambda r: (abs(r - (len(strips) + 1) / 2.0), r))
        return [mid] + [r for r in left if r != mid]

    def _trial_row_ended(self, plan, rec: dict) -> None:
        """What a row that was read, or could not be, means for the rows after it."""
        if self.row_trial in (None, "off"):
            return
        if plan.kind != "strip":
            if self.row_trial == "place" and rec["status"] == "read":
                self.row_trial = "first"
                self.diag.log("STEP", f"row {plan.index + 1} was read patch by patch; the next "
                                      "row is the first whole one")
            return
        if rec["status"] == "read":
            if self.row_trial != "on":
                self.diag.log("STEP", f"row {plan.index + 1} was read as a whole row and is "
                                      "confirmed; the others are read the same way")
            self.row_trial, self._row_misses = "on", 0
            if not self.rows_worked or self._rows_ended():
                self.rows_worked = True
                try:
                    self._reach_store.set_rows_state(self.instrument.key, None, ROW_TRIAL_WAY,
                                                     worked=True)
                except Exception:      # noqa: BLE001 - a record only
                    pass
            return
        self._row_misses += 1
        self.diag.log("STEP", f"row {plan.index + 1} was not usable as a whole row "
                              f"({rec['why']}); {self._row_misses} in a row")
        if self._row_misses >= ROW_TRIAL_MISSES:
            self._no_more_rows(ROWS_NOT_CONFIRMED, f"{self._row_misses} in a row could not be used")

    def _before_the_trial_move(self) -> None:
        """Right before a scan move that waits for this instrument's lamp: written on the disk
        first, so that the next START knows of it when this computer stops now. It counts as one
        that did not come to its end until it has."""
        try:
            self._rows_told = True
            self._reach_store.set_rows_state(self.instrument.key, "trying", ROW_TRIAL_WAY,
                                             ended=self._rows_ended() + 1)
        except Exception:      # noqa: BLE001 - a record; the move goes on
            pass

    def _rows_ended(self) -> int:
        """How many scan moves since the last confirmed row did not come to their end."""
        kept = self._reach_store.rows_state(self.instrument.key)
        return kept["ended"] if kept is not None and kept["way"] == ROW_TRIAL_WAY else 0

    def _after_the_trial_move(self, res) -> None:
        """*res*: how the scan move ended, None when it was never sent (then what was remembered
        before stands). The lamp did not start it: remembered. It did not end as recorded for
        another reason: this sitting is over for whole rows (and for everything else); the next
        START tries again and says so, the first time. The second time since the last confirmed row
        it is remembered too: a fault that lasts is not tried again at every START."""
        odd = res is not None and res.kind in ("pending", "after_doubt")
        lamp = odd and res.lamp_started_nothing()
        before, never = self._rows_before or {}, res is None or not self._rows_told
        ended = before.get("ended", 0) if before.get("way") == ROW_TRIAL_WAY else 0
        twice = odd and not lamp and ended + 1 >= ROW_TRIAL_ENDS
        state = ("off" if lamp or twice else "odd" if odd else
                 before.get("state") if never and before.get("way") == ROW_TRIAL_WAY else None)
        try:
            self._reach_store.set_rows_state(
                self.instrument.key, state, ROW_TRIAL_WAY,
                ended=0 if lamp else ended + 1 if odd else ended)
        except Exception:      # noqa: BLE001
            pass
        if lamp:
            self._no_more_rows(ROWS_LAMP, "the instrument's lamp was lit and the arm did not set "
                               "off; remembered, also for the next START")
        elif twice:
            self._no_more_rows(ROWS_TWICE, "the scan move did not end as recorded, and not for the "
                               f"lamp, {ended + 1} times since the last confirmed row; remembered, "
                               "also for the next START")
        elif odd:
            self._no_more_rows(ROWS_ODD, "the scan move did not end as recorded, and not for the "
                               "lamp; the next START tries again")

    @staticmethod
    def _dark_unsure(fired: "dict | None") -> str:
        """"" when the dark readings right before the pass are good, else what is wrong with
        them: every reading of the row has them taken off."""
        f = fired or {}
        if f.get("dark_sent") != 1:
            return "the dark reading was not started"
        if f.get("dark_ev") != 0:
            return f"the dark reading failed ({f.get('dark_ev')})"
        if f.get("dark_check") != 0:
            return f"the dark readings differ among themselves or are too bright ({f.get('dark_check')})"
        return ""

    def _place_the_trial_row(self, scan_plan, res, folder: Path) -> "tuple[stp.Cut, dict]":
        """The readings of a whole row with an instrument whose rows are on trial, and what says
        where they lie (row_start.py). The place by timing is taken when the row placement check
        confirms it, the table's own answer agrees and the colours do not say otherwise (a chart
        without known colours, as a calibration chart, has only the first two); else the place
        the row's own colours show, when the table's answer agrees with it and the check
        confirms it there. Nothing else."""
        assumed = scan_plan.motion_start_s
        said: dict = {"assumed_s": assumed, "used_s": None, "by": None}
        first = rs.first_reading_s(res.fired, scan_plan.N, scan_plan.reading_s)
        said["first_reading_s"] = first
        if first is not None:
            scan_plan.first_reading_s = first
        said["from_done_s"] = done = rs.start_from_done(res)
        seen: dict = {"found": False, "why": "no readings"}
        try:
            wl, rows = sc.read_spec_csv(str(folder / f"{scan_plan.name}.spec.csv"))
            seen = rs.from_colours(scan_plan, pl._lab(rows, wl), self.expected_lab)
        except (OSError, ValueError, IndexError):
            pass
        except Exception as exc:      # noqa: BLE001 - then nothing is claimed from the colours
            seen = {"found": False, "why": f"could not be worked out ({type(exc).__name__})"}
        said["from_colours"] = seen
        uniform = self._uniform_row(scan_plan)

        def cut():
            return stp.cut_row(scan_plan, str(folder), res.fired, uniform_row=uniform)
        got = cut()
        said["timing"] = rs.timing_holds(scan_plan, assumed, done, seen)
        if got.ok and not said["timing"]:
            said.update(used_s=assumed, by="timing")
        elif seen["found"] and done is not None \
                and abs(done - seen["start_s"]) <= rs.DONE_TOL_S:
            scan_plan.own_motion_start_s = seen["start_s"]
            got = cut()
            if got.ok:
                said.update(used_s=seen["start_s"], by="colours")
        elif got.ok:
            got = stp.not_confirmed(got)
        said["why_not"] = None if got.ok else got.reason
        return got, said

    def _report_the_trial_row(self, plan, scan_plan, res, folder: Path, attempt: int, was,
                              said: "dict | None", check) -> None:
        """This row in the table's log and the app log, complete enough to cut it again from the
        log alone (row_report.py). Never raises."""
        try:
            f = res.fired or {}
            facts = self.first_i1pro_facts or {}

            def ms_after(t):
                return None if t is None or res.t_m2 is None else round(1000.0 * (t - res.t_m2), 1)
            near = {}
            speeds = sorted(self.instrument.row_speeds or ())
            k = speeds.index(scan_plan.speed) if scan_plan.speed in speeds else 0
            for v in speeds[max(0, k - 1):k + 2]:
                near[str(v)] = sp.strip_windows_ok(sc.plan_row(
                    "x", scan_plan.start, scan_plan.end, v, scan_plan.patches,
                    reading_s=scan_plan.reading_s, extra_s=self.instrument.row_extra_s))
            lab = self.expected_lab or {}
            out = {"v": 1, "page": plan.page + 1, "row": plan.index + 1, "try": attempt,
                   "instrument": self.instrument_model, "firmware": facts.get("firmware"),
                   "cpld": facts.get("cpld"), "filter": facts.get("filter"),
                   "standard": facts.get("standard"),
                   "result": res.kind, "why": res.why, "trial": self.row_trial,
                   "reading_ms": round(1000.0 * scan_plan.reading_s, 4),
                   "said_ms": (res.armed or {}).get("int_ms"),
                   "lamp_before_ms": (res.armed or {}).get("lamp_ms"),
                   "asked": scan_plan.N, "got": f.get("got"),
                   "speed": scan_plan.speed, "T": scan_plan.T, "A": scan_plan.A,
                   "dist": round(scan_plan.dist, 1),
                   "speed_why": "the slowest recorded speed that leaves every patch enough "
                                "readings", "fewest_per_patch_at": near,
                   "table_said": list(res.a3) if res.a3 else None,
                   # ms after the scan move was sent; the instrument's own ms after its fire
                   "fire_sent": ms_after(res.t_fire_sent), "table_done": ms_after(res.t_done),
                   "after_fire": {n: f.get(n) for n in (
                       "since_lamp_off_ms", "ms_dark_trig", "ms_dark_data", "ms_lit_trig",
                       "ms_lit_data", "ms_misc", "dark_sent", "lit_sent", "dark_ev", "dark_check",
                       "lit_ev",
                       "saturated", "maxraw") if n in f},
                   "arm": {"before": was, "start": res.at_start, "end": res.end_xy,
                           "planned": [list(scan_plan.start), list(scan_plan.end)]},
                   "done_after_lamp_s": rs.done_after_lamp_s(res),
                   "place": said, "check": {n: check.get(n) for n in (
                       "confirmed", "reason", "patch", "off_mm", "fit")} if check else None,
                   "notes": [str(n)[:160] for n in res.notes][:8],
                   "patches": [[q.loc, round(q.along_mm, 2), round(q.half_mm, 2)]
                               for q in scan_plan.patches],
                   "chart_lab": [[round(float(v), 1) for v in lab[q.loc]] if q.loc in lab
                                 else None for q in scan_plan.patches]}
            try:
                wl, rows = sc.read_spec_csv(str(folder / f"{scan_plan.name}.spec.csv"))
                out["lab"] = rr.pack_lab(pl._lab(rows, wl))
            except (OSError, ValueError, IndexError):
                out["lab"] = None
            text = rr.lines(plan.page + 1, plan.index + 1, attempt, out)
            for ln in text:
                self.diag.log("DATA", ln)
            self._progress(event="row_report", row=plan.index + 1, lines=text)
        except Exception as exc:      # noqa: BLE001 - a record only
            self.diag.log("DATA", f"row {plan.index + 1}: its report could not be written "
                                  f"({type(exc).__name__}: {exc})")

    def _close_reader(self, r) -> None:
        try:
            r.close()
        except Exception:      # noqa: BLE001 - closing never raises
            pass
        if r in self._open_readers:
            self._open_readers.remove(r)

    def _finish_reader(self, r) -> "Path | None":
        try:
            ti3 = r.finish()
        except Exception:      # noqa: BLE001 - what it saved is kept, the rest is said
            ti3 = None
        if r in self._open_readers:
            self._open_readers.remove(r)
        return Path(ti3) if ti3 is not None else None

    def _close_readers(self) -> None:
        for r in list(self._open_readers):
            self._close_reader(r)

    # ---- round B: the instrument's button as "Aimed" ----------------------------------------
    def _press_start(self) -> None:
        """Start the helper's button wait for this alignment, when it is offered. Never fails
        the step: when it cannot start, the panel's Aimed is the only way (said in the log)."""
        self.button_unavailable = None
        if self._press_factory is None:
            self.button_unavailable = "not_offered"
            return
        if not self.reader_consent:
            # the button wait opens the i1Pro 2 with the ArgyllCMS library, which is what the
            # reader consent is about; before it, the instrument is not opened for a button
            self.button_unavailable = "no_reader_consent"
            self.diag.log("BUTTON", "the instrument's button is not offered for these aims: "
                                    "the reading program has not been agreed to yet")
            return
        if not self._press_join():
            self.button_unavailable = BUTTON_WAIT_HOLDS
            self.diag.log("BUTTON", "the instrument's button is not offered: the last wait "
                                    "still holds the instrument")
            return
        why = self._helper_check()
        if why:
            self.button_unavailable = why
            self.diag.log("BUTTON", f"the instrument's button is not offered: {why}")
            return
        chk = self._instrument_check()
        self.diag.log("INST", f"instrument check before the button wait: {chk.state} "
                              + json.dumps(chk.detail))
        if chk.state != "ok":
            self.button_unavailable = f"instrument_{chk.state}"
            return
        if self.diag.folder is None:
            self.button_unavailable = "no_session_folder"
            return
        try:
            waiter = self._press_factory(self.diag.folder / "button", self.diag.log)
        except HelperWithoutButtonWait:
            self.button_unavailable = "helper_without_button_wait"
            self.diag.log("BUTTON", "the instrument's button is not offered: this helper has no "
                                    "button wait (an older build); the panel's Aimed is the way")
            return
        except Exception as exc:       # noqa: BLE001 - not offered, nothing breaks
            self.button_unavailable = "button_wait_could_not_start"
            self.diag.log("BUTTON", f"the button wait could not start ({type(exc).__name__})")
            return
        with self._press_lock:
            self._press = waiter
        self.diag.log("BUTTON", "the instrument's button may answer the aiming questions "
                                "(a press received is "
                                "logged as 'button press received')")

    def _press_arm(self, mark) -> "str | None":
        with self._press_lock:
            w = self._press
            if w is None:
                self._press_token = None
                return None
            self._press_seq += 1
            token = f"p{self.page + 1}-m{int(mark)}-{self._press_seq}"
            ok = w.arm(token, BUTTON_WAIT_MS, BUTTON_MIN_MS)
            self._press_token = token if ok else None
        if not ok:
            self.button_unavailable = "button_wait_stopped"
            self.diag.log("BUTTON", "the button wait has stopped; the panel's Aimed is the way")
            return None
        # 4.3.57 (item 32): arm() only WROTE the command; the button is offered only once the
        # helper answered that it listens for this mark (after a refused aim the new wait could
        # be dead or not yet open, and the button then looked dead while the page offered it)
        waiting = getattr(w, "wait_armed", None)
        if waiting is not None and not waiting(token, BUTTON_ARMED_WAIT_S):
            with self._press_lock:
                if self._press_token == token:
                    self._press_token = None
            self.button_unavailable = BUTTON_NOT_LISTENING
            self.diag.log("BUTTON", f"the button wait did not answer that it listens for mark "
                                    f"{mark} within {BUTTON_ARMED_WAIT_S:.0f} s (alive: "
                                    f"{_alive(w)}); the page asks for the panel's Aimed")
            return None
        self.button_unavailable = None
        return token

    def _press_disarm(self) -> None:
        with self._press_lock:
            self._press_token = None
            w = self._press
        if w is not None:
            w.disarm()

    def _press_cancel(self, why: str) -> None:
        """Stop, Report a problem, a cancel: the press is no longer taken (from any thread)."""
        with self._press_lock:
            had = self._press_token is not None
            self._press_token = None
            w = self._press
        if w is not None:
            w.disarm()
        if had:
            self.diag.log("BUTTON", f"the wait for the instrument's button was cancelled ({why})")

    def _press_stop(self) -> None:
        """Let go of the button wait. The helper's close runs in the background; a reader (or a
        new wait) first waits for it (``_press_join``)."""
        with self._press_lock:
            w, self._press, self._press_token = self._press, None, None
        if w is None:
            return
        t = threading.Thread(target=_close_quietly, args=(w,), daemon=True)
        self._press_closing = t
        t.start()

    def _press_join(self) -> bool:
        """Final fix round, S-2: wait (at most BUTTON_CLOSE_WAIT_S) until the button wait has
        let go of the i1Pro 2. False: it still holds it; the caller opens nothing (the wait is
        asked again next time, never forgotten)."""
        t = self._press_closing
        if t is None:
            return True
        t.join(BUTTON_CLOSE_WAIT_S)
        if t.is_alive():
            self.diag.log("BUTTON", "the button wait did not let go of the instrument in "
                                    f"{BUTTON_CLOSE_WAIT_S:.0f} s; no reader is opened")
            return False
        self._press_closing = None
        return True

    def press_events(self) -> "list[dict]":
        """What the button wait has reported so far (display only; never acted on here)."""
        with self._press_lock:
            w = self._press
        try:
            return w.events() if w is not None else []
        except Exception:      # noqa: BLE001
            return []

    def button_token(self) -> "str | None":
        """The token a press must carry to answer the aiming question now (None: none)."""
        return self._press_token

    def _press_seen(self, token: str) -> bool:
        return any(ev.get("event") == "press" and ev.get("id") == token
                   for ev in self.press_events())

    def answer_by_button(self, token: str) -> StepResult:
        """A press of the instrument's button, reported by the helper for *token*: the same
        answer as the panel's Aimed, and only that. Ignored (logged, nothing sent, the question
        stays) unless an aiming question waits whose token it is, the helper itself reported a
        press for it, and it was not used before."""
        step = self._gen_step or "none"
        pending = self._pending
        why = None
        if self._gen is None or pending is None or pending.kind != Confirm.AIMED:
            why = "no_aiming_question"
        elif token in self._press_used:
            why = "used_already"
        elif not token or pending.detail.get("button_token") != token \
                or self._press_token != token:
            why = "not_this_question"
        elif not self._press_seen(token):
            why = "not_reported_by_the_helper"
        if why:
            self.diag.log("BUTTON", f"a press of the instrument's button was ignored ({why})")
            return StepResult(step, Kind.REFUSED, BUTTON_IGNORED, self.state(), self.way_back(),
                              detail={"why": why})
        self._press_used.add(token)
        self._by_button = True
        self.diag.log("BUTTON", f"button press received: mark {pending.detail.get('mark')} "
                                f"aimed by the instrument's button")
        return self._answer(Confirm.AIMED, "aimed", by=" (by the instrument's button)")

    def note_button_ignored(self, why: str) -> None:
        """The window saw a press it did not pass on (nothing waits for it): logged only."""
        self.diag.log("BUTTON", f"a press of the instrument's button was ignored ({why})")

    # ---- calibration (part C's C1, spot white) ----------------------------------------------
    def calibrate(self, if_needed: bool = False) -> StepResult:
        """With the arm at its resting place: the reader consent (once), the place, the
        instrument's own calibration. Nothing moves; the arm is read before and after.

        4.3.53, *if_needed* ("Skip initial calibration (-N)" ticked in the Measure tab): as a
        hand measurement with -N, the instrument is opened at rest WITHOUT a calibration
        first; only when it asks for one (no calibration of it is still valid, ArgyllCMS's own
        rule) is the calibration made, right there, before the aims. Until 4.3.52 the table
        found that out only at the first row, after the aims, and then had to bring the arm
        home, calibrate and have the sheet aimed at again."""
        if if_needed:
            return self._stage("calibrate", lambda: self._calibrate(if_needed=True), go=False)
        return self._stage("calibrate", self._calibrate, go=False)

    def _cal_needed_at_start(self, ev) -> bool:
        """-N at a START: the instrument asks for a calibration when it is opened at rest.
        Not answered here: the reader ends, and the calibration is made as without -N."""
        self._cal_was_needed = True
        self._cal_refused = "calibration_needed_at_start"
        self.diag.log("INST", "-N: the instrument asks for a calibration when it is opened "
                              f"({ev.get('cond', '')}): no calibration of it is valid any more, "
                              "so ChromIQ calibrates now, at rest, before the aims")
        return False

    def _cal_place_now(self, reader):
        """Where this calibration is made (a generator): the own tile again while the instrument
        is still out of the arm, the place from Preferences > Beta, the person's answer (asked
        once in the session), or the place of the last calibration. *reader*: the calibration
        reader already started (closed on "stop"), or None."""
        if self.instrument_out:
            # S-1 (the volunteer's table, 17 Nov 2026: an own-tile calibration failed and the
            # session went on): the instrument may still lie on its own tile, out of the arm.
            # A calibration now is made on the own tile again, never "in the arm" with the
            # instrument outside it; the place is not asked (an answer "table tile" would
            # calibrate on whatever the instrument lies on and leave it out of the arm). The
            # person is asked for "ready" on the own tile and "seated" afterwards, as always.
            self.diag.log("STEP", "the instrument is still out of the arm after a calibration "
                                  "on its own tile that did not finish: calibrating on its own "
                                  "tile again")
            return "own tile"
        if self.cal_place is None and self.calibration_place_preference in (
                "table tile", "own tile"):
            # 4.3.52: the place chosen in Preferences > Beta (the window passes it): not a
            # question at the table, so not asked (before 4.3.52 the window answered this
            # question itself from the same setting; the window has no answer of its own now)
            place = self.calibration_place_preference
            self.diag.log("ANSWER", f"calibrate: calibration_place {place} (Preferences > "
                                    "Beta; not asked)")
            return place
        if self.cal_place is None:
            ans = yield Ask(Confirm.CAL_PLACE, {"recommended": CAL_PLACE_RECOMMENDED,
                                                "measured": CAL_PLACE_MEASURED,
                                                "decision_open": "D-4b"})
            if ans == "stop":
                if reader is not None:
                    self._close_reader(reader)
                raise PersonStopped("calibration_not_started")
            return ans
        return self.cal_place

    def _cal_place_ok(self, ev) -> bool:
        """The reader's calibration request (its own prompt, an event): only a reflective white
        is a calibration this job does; the person placed the instrument before the reader
        started (the place confirmation)."""
        cond = str(ev.get("cond", ""))
        if cond and "ref_white" not in cond:
            self._cal_refused = "calibration_kind_unknown"
            self.diag.log("INST", f"the reader asks for a calibration of another kind ({cond})")
            return False
        return True

    def _cal_in_a_row(self, ev) -> bool:
        """The instrument asks for a calibration while a row starts: never done there (the arm
        stands over the sheet); the row ends cleanly and a new white is due."""
        self.calibration_due = True
        self.diag.log("INST", "the instrument asks for a calibration: a new white is due "
                              f"({ev.get('cond', '')}); the row is not read")
        return False

    def _calibrate(self, if_needed: bool = False):
        d = self._table
        p = yield from self._rest_or_start_homing("before opening the instrument")
        if not tbl.REST_RECORDED.contains(p):
            # final fix round, S-1: the white is made only with the arm in the recorded resting
            # box over the tile (Y up to 48, where every recorded calibration was made); from
            # the wider guard (Y 49..80) the recorded homing at rest comes first, after the
            # hands-off GO as before any move
            if self._go_page != self.page or self._hands_off_due:
                ans = yield Ask(Confirm.GO, {"step": "calibrate", "page": self.page + 1,
                                             "homing_before_the_white": True})
                if ans != "yes":
                    raise PersonStopped("person_chose_back")
                self._go_page = self.page
            self._check_other_program()
            self._run_b(C_HOME)
            p = self._check_rest("after the homing before the white")
            if not tbl.REST_RECORDED.contains(p):
                self._table.outside_at = p
                raise StageFailed("arm_not_over_the_tile", read=p)
        folder = self.diag.folder / self._block["folder"]
        if if_needed:
            # 4.3.53: -N, as a hand measurement: open the instrument without calibrating
            self._cal_was_needed = False
            check = yield from self._start_reader(folder, "c1_check", sp.CAL_PATCHES, False)
            self._cal_refused = None
            try:
                self._open_reader(check, self._cal_needed_at_start)
            except StageFailed:
                if not self._cal_was_needed:
                    raise
            else:
                self._close_reader(check)
                self.minus_n_checked = True
                self._check_rest("after opening the instrument")
                self.diag.log("STEP", "-N: the instrument's calibration is still valid "
                                      "(it did not ask for one): no calibration is made, as "
                                      "in a hand measurement with -N")
                self._block["data"]["calibration"] = {"skipped": "still_valid"}
                if self.strip_calibration is None and self._rows_offer:
                    self._rows_offer = False         # no white for whole rows: nothing to offer
                    self.diag.log("STEP", "the calibration was skipped, so there is no white for "
                                          "whole rows: they are not offered again in this sitting")
                return {"place": None, "skipped": "still_valid"}
            self.minus_n_checked = True
        # tester C1: the reader first (its checks and the consent), then the place, asked once
        # in the session (the tester asked it at the reader's calibration request).
        # 4.3.57 (item 34, the owner's 22:17 dual try): WITH THE DUAL SCAN the place comes
        # FIRST, because the reader's --dual-white names the tile the dual calibration is made
        # on: a reader started before the place was known got "table" (white_for_place(None))
        # while the instrument lay on its own tile, and every row then asked for the dual tile
        # of the "instrument" white and found none (dual_calibration_not_kept)
        place = None
        if self.dual is not None:
            place = yield from self._cal_place_now(None)
        reader = yield from self._start_reader(
            folder, "c1_spot", sp.CAL_PATCHES, True,
            dual_args=self._dual_spot_args(folder, place) if self.dual else ())
        if place is None:
            place = yield from self._cal_place_now(reader)
        if place == "own tile":
            ok = yield Ask(Confirm.CAL_OWN_TILE)
            if ok != "ready":
                self._close_reader(reader)
                raise PersonStopped("calibration_not_started")
            # the instrument is out of the arm from here: no white counts (and so no row is
            # read) until a calibration ends with the person's "seated", and nothing moves
            self.calibration = None
            self.instrument_out = True
            # review 8, M-2: the person's hands lift the i1Pro 2 out and seat it back on the
            # arm, as for the aims: the next movement waits for a hands-off GO again
            self._go_page = None
        self._cal_refused = None
        self._open_reader(reader, self._cal_place_ok)
        cal_ok = bool(getattr(reader, "calibrated", False))
        dual_ev = self._dual_event(reader, "dual_calibration") if self.dual is not None else None
        self._pre_tile = None
        if cal_ok and place == "table tile" and self.dual is None and (
                self.stored_tile_white or self.white_needed() == "stored"):
            # 4.3.53 (group I, D4): the table's tile is read with the SAME reader right after
            # its calibration (it already sits on its one patch, at rest over the tile), not by
            # a second reader started for it: about 6 s less at every calibration. The reading,
            # its checks and what is sent to the table are those of _read_tile
            yield from self._read_tile(reader=reader)
        else:
            self._close_reader(reader)
        if not cal_ok:
            raise StageFailed("calibration_not_confirmed")
        if self.dual is not None:
            # the dual scan (2026-11-18): the helper read the tile with the UV LED right after
            # the white (10 dark + 5 UV-LED readings, the volts) and kept it for the rows'
            # readers; without it no row could have M1 / M2
            self.dual_calibrations.pop("spot", None)
            if not dual_ev or not dual_ev.get("ok"):
                self.calibration = None
                raise StageFailed("dual_calibration_failed",
                                  why=str((dual_ev or {}).get("why") or "no_dual_calibration"))
            self.dual_calibrations["spot"] = dual_ev
            self.diag.log("STEP", "the dual calibration (the tile with the UV LED) is made and "
                                  "kept for the rows: " + json.dumps(dual_ev))
        strip_white = False
        # review of daf5bf2d9, S2: a later white of the same sitting while the check row is
        # still due (a white run out before the first row) is made for it too
        for_check = not self.options_report.options.strip and not self.first_i1pro and (
            self._check_row_white_wanted()
            or (self._aims_check_due() and not self.hexagonal()))
        if self._rows_offer and self.calibration is None and not self.options_report.options.strip:
            # 4.3.122: the page after this calibration offers whole rows again: their white is
            # made now, with the arm at rest; the sitting does not need it, so it may never fail
            self.diag.log("STEP", "the strip white is made as well: the next page offers to try "
                                  "whole rows again (nothing is sent to the table)")
            try:
                self._strip_white(folder)
                strip_white = True
            except StageFailed as exc:
                self._rows_offer = False
                self.diag.log("STEP", f"the strip white could not be made ({exc.reason}): whole "
                                      "rows are not offered again in this sitting")
        elif self.options_report.options.strip or for_check:
            # round B (tester C1): the strip white as well, on the same tile, while the
            # instrument is where it is; the helper's table-scan mode needs its own.
            # 4.3.118 (Basti, "Widen first"): in a patch by patch sitting too when the aims of
            # the last sitting may be offered, for the check row (nothing is sent to the table;
            # unused when the person aims)
            if for_check:
                self.diag.log("STEP", "the strip white is made as well, for the check rows of "
                                      "the aiming points that may be offered again (nothing is "
                                      "sent to the table; unused if the marks are aimed at)")
                # review of daf5bf2d9, S1: the sitting never needed it, so it may never fail
                # the calibration: refused, it is logged and the aims are not offered
                try:
                    self._strip_white(folder)
                    strip_white = True
                    self._check_white_failed = None
                except StageFailed as exc:
                    self._check_white_failed = exc.reason
                    self.diag.log("STEP", "the strip white for the check rows could not be made "
                                          f"({exc.reason}); the calibration counts as before, "
                                          "and the aiming points of the last sitting are not "
                                          "offered")
            else:
                self._strip_white(folder)
                strip_white = True
        self.cal_place = place
        made = d.t.now()
        if place == "own tile":
            # the white counts only once the instrument is back in the arm: no row is read
            # with an instrument the person has not seated again
            self.calibration = None
            ans = yield Ask(Confirm.CAL_RESEAT)
            if ans != "seated":
                raise StageFailed("instrument_not_seated_again")
            self.instrument_out = False
        self._check_rest("after the calibration")
        self._block["data"]["calibration"] = {"place": place}
        out = {"place": place, "valid_s": sp.CAL_VALID_S}
        self._tile_spectrum = None
        tile_read = False
        if place == "own tile" or self.stored_tile_white:
            # final fix round, S-1: the white's LEVEL, on a reading of the table's tile made with
            # it (ArgyllCMS checks only the white's spectral shape). Nothing is read with a white
            # that fails it; the calibration can be made again. After a white on the
            # instrument's own tile this reading is independent of the white; after a white on
            # the table's tile it is taken at the same place, so it can only catch a white far
            # off (there the recorded resting box above is what keeps the opening on the tile),
            # and it is made only when the stored-white option reads the tile anyway.
            out["white_level_y"] = yield from self._white_level_check()
            tile_read = True
        self.calibration = {"place": place, "t": made, "kind": "spot"}
        if strip_white:
            self.strip_calibration = {"place": place, "t": made}
        elif not self.options_report.options.strip:
            # review of daf5bf2d9, S2: a patch by patch sitting holds a strip white only while it
            # is the one made at this calibration for the check row (None before 4.3.118)
            self.strip_calibration = None
        self.calibration_due = False
        need = self.white_needed()
        decided = self.session_white is not None or self.built_on_white() is not None
        if need == "stored":
            sw = yield from self._stored_white(tile_read=tile_read)
            if not sw.get("used") and decided:
                # review 14, M-2: this session's readings (or the readings it completes) were
                # made with the table's stored values; a white without them would make the
                # session unsaveable. No row is read with this white; calibrate again, or end
                # and save what was read with the first reference
                self.calibration = None
                self.strip_calibration = None
                self.diag.log("STEP", "this calibration is not used: the session's white "
                                      "reference is the table's stored white tile values, and "
                                      f"they could not be used this time ({sw.get('why')}); "
                                      "no row is read with it")
                raise StageFailed("stored_white_refused_later", why=str(sw.get("why", "")),
                                  rows_read=bool(self.session_white is not None))
            out["stored_white"] = sw
        else:
            # D-4b: the log always says which white reference this session uses
            self.white_scale = None
            if self.stored_tile_white:
                self.diag.log("STEP", f"white reference: the {self._arm_name}'s own, kept for the whole "
                                      "session (decided at its first calibration, or by the "
                                      "readings it completes)")
            else:
                self.diag.log("STEP", f"white reference: the {self._arm_name}'s own (the table's stored "
                                      "white tile values are switched off in Preferences > Beta)")
        if self.session_white is None:
            self.session_white = "stored" if self.white_scale else "own"
            self.diag.log("STEP", f"the session's white reference is decided: {self.session_white} "
                                  "(kept for every later calibration of this session)")
        self._pre_tile = None
        return out

    def _decide_white_by_a_row(self) -> None:
        """Review 14, M-2: a row read before any calibration (-N) decides the session's white
        reference as a first calibration would: the one its readings are made with."""
        if self.session_white is None:
            self.session_white = "stored" if self.white_scale else "own"
            self.diag.log("STEP", f"the session's white reference is decided by its first row: "
                                  f"{self.session_white}")

    def _white_level_check(self):
        """Final fix round, S-1: one reading of the table's white tile at rest with the white
        just made (nothing moves); its Y must be a white tile's (``WHITE_TILE_Y``). Refused:
        no white counts (no row is read), the reason is said, the calibration can be made
        again."""
        try:
            yield from self._read_tile()
        except StageFailed as exc:
            self.calibration = None
            self.strip_calibration = None
            raise StageFailed("white_level_not_checked", why=exc.reason) from None
        y = float(self.tile_readings[-1]["xyz"][1])
        lo, hi = WHITE_TILE_Y
        self.diag.log("STEP", f"the white's level: the table's tile reads Y {y:.2f} with it "
                              f"(a white tile reads {lo:.0f} to {hi:.0f})")
        self._block["data"]["white_level_y"] = round(y, 2)
        if not lo <= y <= hi:
            self.calibration = None
            self.strip_calibration = None
            raise StageFailed("white_level_implausible", tile_y=round(y, 2),
                              lowest=lo, highest=hi)
        return round(y, 2)

    def _stored_white(self, tile_read: bool = False):
        """D-4b: read the table's tile once (at rest, nothing moves) and scale this session's
        white per band to the tile values stored in the table. Any doubt: said, and the session
        measures with the i1Pro 2's own reference (the option's off behaviour). *tile_read*:
        the white's level check has read the tile already (that reading is used)."""
        d = self._table
        self.white_scale = None
        why, converted = "", False
        if self.options_report.options.no_spectral:
            why = "stored_white_needs_spectral_values"
        elif d.stored_tile is None:
            why = "stored_white_not_readable"
        else:
            if not tile_read:
                self._tile_spectrum = None
                try:
                    yield from self._read_tile()
                except StageFailed as exc:
                    self.diag.log("STEP", f"the tile reading for the stored white failed "
                                          f"({exc.reason})")
                    why = "stored_white_no_tile_reading"
            stored = d.stored_tile
            if not why and self.first_i1pro:
                # 4.3.122 (calstd.py, THE RULE): the stored values are XRGA; the factor is
                # formed in the standard this instrument's readings are in
                stored, why = self._stored_tile_in(self._tile_standard)
            elif not why and self._tile_standard in (cs.XRDI, cs.GMDI):
                # 4.3.124: an i1Pro 2 with -A reads in that standard, its tile reading too: the
                # same rule. In XRGA (without -A) the stored values are taken as they are
                stored, why = self._stored_tile_in(self._tile_standard)
                converted = True
            if not why:
                factors, why = sp.stored_white_factors(stored, self._tile_spectrum)
                if factors is not None:
                    self.white_scale = tuple(round(f, 6) for f in factors)
        if self.white_scale is None:
            self.white_scale_refused = why
            self.diag.log("STEP", f"white reference: the {self._arm_name}'s own (the table's stored "
                                  f"white tile values not used: {why})")
            self.diag.write_json("white_scale.json", {"used": False, "why": why})
            return {"used": False, "why": why}
        self.white_scale_refused = None
        lo, hi = min(self.white_scale), max(self.white_scale)
        self.diag.log("STEP", f"white reference: the table's stored white tile values (as "
                              f"i1Profiler does); per-band factors from {lo:.3f} to {hi:.3f}")
        more = {"standard": self._tile_standard} if self.first_i1pro or converted else {}
        self.diag.write_json("white_scale.json", {"used": True, "wavelengths":
                                                  list(sp.STORED_TILE_WL),
                                                  "factors": list(self.white_scale), **more})
        return {"used": True, "factor_range": [round(lo, 4), round(hi, 4)]}

    def _stored_tile_in(self, standard: "str | None"):
        """(the table's stored tile values in *standard*, "") or (None, why): a first i1Pro, and an
        i1Pro 2 read with -A in another standard than XRGA."""
        stored = self._table.stored_tile
        if standard not in cs.STANDARDS:
            return None, "stored_white_standard_not_known"
        try:
            out = cs.convert(stored, cs.STORED_TILE_STANDARD, standard)
        except (TypeError, ValueError):
            return None, "stored_white_not_readable"
        self.diag.log("STEP", f"the stored white tile values brought from "
                              f"{cs.STORED_TILE_STANDARD} to {standard}, the standard of this "
                              "instrument's readings (the readings are not changed)")
        return out, ""

    # ---- the table's white tile (part C's C2) -------------------------------------------------
    def read_tile(self) -> StepResult:
        return self._stage("read_tile", self._read_tile, go=False)

    def _read_tile(self, reader=None):
        """One reading of the table's white tile at rest (part C's C2). 4.3.53: *reader*, the
        calibration's own reader, open on its one patch right after the white: the reading is
        made with it (kept for the white-level check and the stored white that follow, which
        then start no reader of their own); without it a reader is started as before."""
        pre = getattr(self, "_pre_tile", None)
        if reader is None and pre is not None:
            # the calibration's reader read the tile a moment ago (nothing moved since: the
            # arm is checked at rest after it)
            self._pre_tile = None
            self._check_rest("before using the tile reading made with the calibration")
            self._tile_spectrum = pre.get("spectrum")
            self.tile_readings.append({"xyz": pre["xyz"]})
            return {"xyz": pre["xyz"]}
        d = self._table
        folder = self.diag.folder / self._block["folder"]
        if reader is None:
            self._check_rest("before the reading")
            reader = yield from self._start_reader(folder, "c2_tile", sp.CAL_PATCHES, False)
            name, own = "c2_tile", True
        else:
            name, own = "c1_tile", False
        rows = []
        self._tile_standard = None
        try:
            if own:
                self._cal_refused = None
                self._open_reader(reader, self._cal_in_a_row)
            self._check_rest("right before the reading")
            p = sp.PatchTarget("1", "A1", d.position_now)
            try:
                rec = self._read_patch(reader, p, at=d.position_now)
            except _PatchFailed as f:
                rows.append({"sample_id": "1", "loc": "A1", "why": f.reason})
                raise StageFailed(f.reason, **f.detail) from None
            rows.append(rec)
        finally:
            tile_ti3 = self._finish_reader(reader)
            self._write_readings(folder, name, rows)
            self._tile_standard = ms.standard_of_file(tile_ti3)
        try:
            got = reader.readings.get("A1")
            self._tile_spectrum = list(got.spectrum) if got and got.spectrum else None
        except Exception:      # noqa: BLE001 - no spectrum: the stored white is refused
            self._tile_spectrum = None
        self._check_rest("after the reading")
        if not own:
            # kept for the white-level check / the stored white of this calibration
            self._pre_tile = {"xyz": rows[0]["xyz"], "spectrum": self._tile_spectrum}
            return {"xyz": rows[0]["xyz"]}
        self.tile_readings.append({"xyz": rows[0]["xyz"]})
        return {"xyz": rows[0]["xyz"]}

    # ---- a spot row ----------------------------------------------------------------------------
    def rows_left(self) -> "list[int]":
        """The rows of this page not tried yet (1-based), in reading order; also those the way home
        takes that comes next (:meth:`rows_unsure`, new aims or a new white first)."""
        done = self.row_status.get(self.page, {})
        lost = (self._unsure_of(self._open_refusals.values())[0] if self._open_refusals and (
            self.aims_void or self.calibration_due or self.problems) else ())
        return self._trial_order([k + 1 for k in range(sp.rows_on_page(self.sheet, self.page))
                                  if k not in done or k in lost and done[k] == "read"])

    def rows_to_read(self) -> "list[int]":
        """The rows of :meth:`rows_left` with a patch this session reads: in a Refine, a Continue
        or "Only these strips" the others are passed over with nothing sent, so they are never
        the next movement (walkthrough of 4.3.119, fault 3)."""
        left = self.rows_left()
        if self.only_locs is None:
            return left
        strips = self.sheet["pages"][self.page]["strips"]
        return [r for r in left
                if any(q.get("loc") in self.only_locs for q in strips[r - 1]["patches"])]

    def asks_go_first(self) -> bool:
        """The next moving step asks its own hands-off GO before anything moves (the first one of
        a page, or after a stop or a failed row)."""
        return self._go_page != self.page

    def before_the_row(self, row: int) -> "str | None":
        """What moves before row *row* (1..) is gone to, as :meth:`read_row` decides it: "white"
        (the white would run out during it: a new one first), "check" (the check of the
        aiming points used again comes first), None (the row itself)."""
        strip = self.sheet["pages"][self.page]["strips"][row - 1]
        n = sum(1 for q in strip["patches"]
                if self.only_locs is None or q.get("loc") in self.only_locs)
        if self._calibration_due_for(n + self._aims_check_patches()):
            return "white"
        return "check" if self._aims_check_due() else None

    @property
    def row_kind(self) -> str:
        """How this session reads its rows: "spot" (patch by patch, the default), or "strip"
        (round B: "Patch-by-patch mode (-p)" off, a first try)."""
        return "strip" if self.options_report.options.strip else "spot"

    def _row_clock(self) -> dict:
        """How spot.plan_row plans a whole row with this instrument: nothing said for an i1Pro
        2."""
        return ({"instrument": self.instrument, "int_ms": self.row_int_ms}
                if self.row_int_ms is not None else {})

    def read_row(self, row: "int | None" = None, kind: "str | None" = None) -> StepResult:
        """One row of this page (1-based *row*; None: the next row not tried yet). A row tried
        before on this page counts as a row read again (at most two per page). *kind*: the
        session's (:attr:`row_kind`) unless given. A strip row that cannot be read in one strip
        move (too long, or only part of it wanted) is read patch by patch, and said so."""
        kind = kind or self.row_kind
        step = "read_row"
        if self._gen is not None:
            return self._begin(step, None)
        why = self._ready(step)
        if why:
            return self._result(step, Kind.REFUSED, why)
        done = self.row_status.get(self.page, {})
        if row is None:
            left = self.rows_left()
            if not left:
                return self._result(step, Kind.REFUSED, "page_read")
            row = left[0]
        k = int(row) - 1
        if not 0 <= k < sp.rows_on_page(self.sheet, self.page):
            return self._result(step, Kind.REFUSED, "row_not_in_chart", row=row)
        again = k in done
        if again:
            why = self._again_refused()
            if why:
                return self._result(step, Kind.REFUSED, why, row=row,
                                    rows_read_again=self.rows_again.get(self.page, 0))
        fallback = None
        if kind == "strip" and (self.page, k) in self.rows_by_patch:
            # the person chose "Read it patch by patch" for this row, and Stop ended it before
            # it was read: the choice stands
            kind, fallback = "spot", "chosen_by_you"
            self._fallback_detail = {}
        if kind == "strip" and self.page in self.rest_by_patch:
            # 4.3.54: the person chose to read the rest of this page patch by patch, after its
            # second row the row placement check refused
            kind, fallback = "spot", "chosen_by_you"
            self._fallback_detail = {}
        if kind == "strip" and self._row_on_trial() is not None:
            kind, fallback = "spot", self._row_on_trial()
            self._fallback_detail = {}
        try:
            try:
                plan = (sp.plan_row(self.sheet, self.page, k, self.alignment,
                                    self._table.front_y, cap_y=self._cap(), kind=kind, only_locs=self.only_locs,
                                    dual=True) if self.dual is not None else
                        sp.plan_row(self.sheet, self.page, k, self.alignment,
                                    self._table.front_y, cap_y=self._cap(), kind=kind, only_locs=self.only_locs,
                                    speed_factor=self.row_speed_factor, **self._row_clock()))
            except sp.RowRefused as exc:
                if kind != "strip" or exc.reason not in sp.STRIP_FALLBACK_REASONS:
                    raise
                fallback = exc.reason
                # 4.3.53: the TRUE reason, in the log and in the event the window shows
                self.diag.log("DATA", f"row {row} is read patch by patch: {exc.reason} "
                                      + json.dumps(exc.detail, default=str))
                self._fallback_detail = dict(exc.detail)
                plan = sp.plan_row(self.sheet, self.page, k, self.alignment,
                                   self._table.front_y, cap_y=self._cap(), kind="spot", only_locs=self.only_locs)
        except sp.RowRefused as exc:
            return self._result(step, Kind.REFUSED, exc.reason, row=row, **exc.detail)
        except geo.AreaRefused as exc:
            return self._result(step, Kind.REFUSED, area_id(str(exc)), row=row,
                                log_reason=str(exc))
        if not plan.patches:
            self.row_status.setdefault(self.page, {})[k] = "nothing_to_read"
            return self._result(step, Kind.OK, "", row=row, status="nothing_to_read")
        if self._calibration_due_for(len(plan.patches) + self._aims_check_patches()):
            # 4.3.95: the white would run out during this row, so a new one is DUE: the flag is
            # what the window's next step reads (home, a new white, the aims, then this row).
            # Until 4.3.94 it was not set here, and the window asked for the same row again
            # every 10 ms (crismi2's sitting of 5 Dec: about row 39 of a honeycomb)
            if not self.calibration_due:
                self.diag.log("INST", f"row {row}: the white has {self.calibration_left_s():.0f} s "
                                      f"left, less than the row needs; a new white is due "
                                      "before it (nothing moved)")
            self.calibration_due = True
            return self._result(step, Kind.REFUSED, "calibration_due", row=row,
                                left_s=self.calibration_left_s())
        if plan.kind == "strip" and self.strip_calibration is None and \
                not self.options_report.options.skip_initial_calibration:
            return self._result(step, Kind.REFUSED, "needs_strip_calibration", row=row)
        self._reading_row = k + 1
        return self._stage(step, lambda: self._read_row(plan, again, fallback))

    def _read_row(self, plan: "sp.RowPlan", again: bool = False, fallback: "str | None" = None):
        """A generator: one row (:meth:`_read_row_attempts`). Whatever ends it early leaves the row
        to be read, also after an attempt that failed: a Stop, a problem report, "Back", a white
        that fell due, an instrument that could not be started, a link that was lost. Until
        4.3.118 the row kept the "failed" of the attempt before and was never offered again
        (review of 85d954bd3, S2-1; second review, S3-A; third review, S3-D). Only the person's
        own "Skip it" or "End this step" sets a row aside. The end of the question about the sheet
        does not (S3-E): its page says that the right sheet is laid and the row is read then.

        The rows on these aims that no check has judged, when the row was refused for a reason
        that may say where the sheet lies (:mod:`refusals`, PLACE): the refusal stays open, whatever
        the row's later tries end with, until it is read or passes a check (:meth:`_passed_a_check`).
        "Next step" reads the row again and keeps them, as "Read it again" does; ending the
        measurement or going home (also for new aims) drops them, as "End this step" does
        (:meth:`_settle_open_refusals`). They never go before the person was told
        (:meth:`rows_unsure`, on the page in between)."""
        self._row_failed_answer = self._row_refused = None
        key = (self.page, plan.index)
        before = self._open_refusals.get(key)
        if before is not None:
            self._refused_plan, self._row_refused = before[0], tuple(before[1:])
        self._refusal_from_before = self._row_refused
        try:
            out = yield from self._read_row_attempts(plan, again, fallback)
        except BaseException as exc:
            set_aside = self._row_failed_answer in ("skip", "stop")
            if self._row_refused is not None:
                self._leave_the_refusal_open(plan, *self._row_refused,
                                             new=self._row_refused is not
                                             self._refusal_from_before)
            page = self.row_status.get(self.page, {})
            if not set_aside and page.get(plan.index) == "failed":
                page.pop(plan.index)
                # how it is read next is decided then, not by the attempt that was ended;
                # the person's own choice of the way is kept
                self.strip_fallbacks.get(self.page, {}).pop(plan.index, None)
                if self._row_failed_answer == "patch by patch":
                    self.rows_by_patch.add(key)
                self.diag.log("DATA", f"row {plan.index + 1} of page {self.page + 1}: ended "
                                      f"({getattr(exc, 'reason', type(exc).__name__)}) before it "
                                      "was read; it is still to be read")
            self._note_unsure_rows()
            raise
        self._row_refused = None
        self._open_refusals.pop(key, None)              # read, or skipped by the person
        self._note_unsure_rows()
        return out

    def _standing_refusal(self, beside: bool, why: "str | None") -> tuple:
        """(beside, why) of the present row's refusal that says something about its place, also an
        earlier try's; without one what is given (this try's own)."""
        return self._row_refused if self._row_refused is not None else (beside, why)

    def _passed_a_check(self, plan) -> None:
        """The row *plan* was judged in this try and lies in its place: an earlier refusal of it
        counts no longer (this try's own is noted after it)."""
        if self._refused_plan is not None and (plan.page, plan.index) == (
                self._refused_plan.page, self._refused_plan.index):
            self._row_refused = None
            self._open_refusals.pop((plan.page, plan.index), None)

    def _leave_the_refusal_open(self, plan, beside: bool, why: "str | None",
                                new: bool = True) -> None:
        """A refused row is left to be read (:meth:`_read_row`). One dropped beside its place needs
        new aims, and is read first after them (granted once, when it is *new*). Aims the way home
        takes next (those, a problem
        reported, a new white due) are never kept for a later START."""
        self._row_refused = None
        self._open_refusals[(self.page, plan.index)] = (plan, beside, why)
        if beside or self.problems or self.calibration_due:
            self._taint_aims("the aims were given up")
        if beside and new:
            self.row_status.setdefault(self.page, {}).pop(plan.index, None)
            self.rows_again[self.page] = self.rows_again.get(self.page, 0) + 1
            self._grant_for_row(plan)

    def _settle_open_refusals(self) -> None:
        """4.3.120 (third review, S3): the reading on the present aims ends (the ending, Save, the
        way home, the job let go) while a refused row was left to be read: the rows no check has
        judged go as "End this step" at that row's page takes them. Sends nothing."""
        while self._open_refusals:
            _key, (plan, beside, why) = self._open_refusals.popitem()
            self._taint_aims("a row refused on them was not read again")
            self._drop_unvouched_rows(plan, why=why, beside=beside)
        self._note_unsure_rows()

    def _refusals_now(self) -> list:
        """The refusals nobody has settled: those left open, and the present row's."""
        out = dict(self._open_refusals)
        if self._row_refused is not None and self._refused_plan is not None:
            out[(self.page, self._refused_plan.index)] = (self._refused_plan, *self._row_refused)
        return list(out.values())

    def _unsure_of(self, refusals) -> "tuple[list[int], list[int]]":
        """(the rows these refusals leave unconfirmed, the refused rows), 0-based."""
        rows: "set[int]" = set()
        refused: "set[int]" = set()
        for plan, beside, why in refusals:
            found = self._unvouched_rows(plan, why, beside)[0]
            if found:
                rows.update(found)
                refused.add(plan.index)
        return sorted(rows), sorted(refused)

    def rows_unsure(self, asked: bool = False) -> "dict | None":
        """4.3.120: the rows whose readings are kept only while a refused row can still be read (that
        row among them when it was read patch by patch up to the refused patch):
        ``{page, rows, refused, readings, others, can_keep}`` (1-based; None without any).
        *readings*: the patches read of them, *others*: those of the other rows of this sitting.
        *can_keep*: the next step reads the refused row on the present aims; else the way home comes
        first, and drops them. *asked*: while a question is open (a row's page, the hands-away
        question before the way home), as if it had been answered with its way back; the present
        row's refusal counts too. Sends nothing."""
        rows, refused = self._unsure_of(self._refusals_now() if asked
                                        else self._open_refusals.values())
        if not rows:
            return None
        first, unsure = refused[0] + 1, {(self.page + 1, r + 1) for r in rows}
        can = ((asked or self._ready("read_row") is None)
               and not self.needs_aims() and not self.problems
               and not self.calibration_due and self.before_the_row(first) != "white")
        return {"page": self.page + 1, "rows": [r + 1 for r in rows],
                "refused": [r + 1 for r in refused], "can_keep": bool(can),
                "readings": len(self._kept_locs(lambda q: q in unsure)),
                "others": len(self._kept_locs(lambda q: q not in unsure))}

    def _kept_locs(self, wanted) -> "set[str]":
        """The patches this sitting holds readings of in the rows ((page, row), 1-based) that
        *wanted* says yes to."""
        folder = getattr(self.diag, "folder", None)
        return {str(a.get("loc", "")) for _f, rec in
                (ms.row_records([folder]) if folder is not None else ())
                if wanted((rec.get("page"), rec.get("row"))) for a in rec.get("accepted") or []}

    def rows_not_kept(self) -> "list[dict]":
        """The rows read in this sitting whose readings were dropped with a refused row (no check
        had confirmed them, or the page check refused them), and that were not read again since:
        ``[{page, row, refused}]``, 1-based."""
        return [{"page": pg + 1, "row": r + 1, "refused": why + 1}
                for (pg, r), why in sorted(self._not_kept.items())
                if self.row_status.get(pg, {}).get(r) != "read"]

    def _note_unsure_rows(self) -> None:
        """UNSURE_ROWS as it is now (removed without any). Never raises."""
        folder = getattr(self.diag, "folder", None)
        if folder is None or self.run is None:
            return
        try:
            rows, refused = self._unsure_of(self._refusals_now())
            if rows:
                se.write_json_now(Path(folder) / UNSURE_ROWS, {
                    "rows": [[self.page + 1, r + 1] for r in rows],
                    "refused": [[self.page + 1, r + 1] for r in refused]})
            else:
                _unlink([Path(folder) / UNSURE_ROWS])
        except Exception:      # noqa: BLE001 - a record for a START after a kill only
            self.diag.log("DATA", "the rows not confirmed yet could not be noted on the disk")

    def _read_row_attempts(self, plan: "sp.RowPlan", again: bool = False,
                           fallback: "str | None" = None):
        if again:
            # counted when the row really starts (after GO), never for a refused request
            self.rows_again[self.page] = self.rows_again.get(self.page, 0) + 1
            self._grant_for_row(plan)
        if fallback:
            self.strip_fallbacks.setdefault(self.page, {})[plan.index] = fallback
            det = getattr(self, "_fallback_detail", None) or {}
            self._progress(event="strip_fallback", row=plan.index + 1, why=fallback,
                           where=det.get("where"))
        if self._aims_check_due():
            # 4.3.118: the check rows of the aiming points used again, before the first patch
            # of this START (its readings are never kept; a failure ends here)
            yield from self._aims_check(plan)
        attempt = 1
        reread_by_itself = False
        # 2026-11-30: the "read again at ChromIQ's own speed" line of a re-planned strip row,
        # written only when the row really is read again that way (the person's "Read it
        # again" and its GO), never before the automatic patch try takes the row
        own_speed_line: "str | None" = None
        auto_try: "dict | None" = None        # item 80b: this row's automatic patch try
        auto_said = False                     # its "tried both ways" said once (review item 4)
        while True:
            moves_before = self._table.motions_sent
            try:
                if plan.kind == "strip" and self.dual is not None:
                    rec = yield from self._dual_strip_attempt(plan, attempt)
                elif plan.kind == "strip":
                    rec = yield from self._strip_attempt(plan, attempt)
                elif auto_try is not None and not auto_try.get("result"):
                    rec = yield from self._row_attempt(plan, attempt, after_auto=True)
                else:
                    rec = yield from self._row_attempt(plan, attempt)
            except BaseException as exc:
                if auto_try is not None and not auto_try.get("result"):
                    self._auto_patch_ended(auto_try, plan, "ended",
                                           str(getattr(exc, "reason", type(exc).__name__)))
                raise
            self._trial_row_ended(plan, rec)
            if rec["status"] == "read":
                self.row_status.setdefault(self.page, {})[plan.index] = "read"
                self._aim_partial.discard((self.page, plan.index))
                self._note_row_speed(plan)
                if auto_try is not None and not auto_try.get("result"):
                    self._auto_patch_ended(auto_try, plan, "read", "")
                break
            self.row_status.setdefault(self.page, {})[plan.index] = "failed"
            if rec.get("m0_only") and rec.get("accepted"):
                # a dual row that kept its lamp pass only: as a row read in part
                self._aim_partial.add((self.page, plan.index))
            if rec.get("identity_dropped") or rf.kind(rec["why"]) == rf.PLACE:
                # (any other reason leaves an earlier try's refusal as it is)
                self._row_refused = (bool(rec.get("identity_dropped")), rec["why"])
                self._refused_plan = plan
            self._note_unsure_rows()
            # 4.3.52: a row that could not be read keeps the detailed lines before it
            self.diag.trip(f"row {plan.index + 1} of page {self.page + 1} failed: {rec['why']}")
            plan, own_speed_line = self._own_speed_plan(plan, rec)
            if (plan.kind == "spot" and not reread_by_itself
                    and rec["why"] in sp.READ_AGAIN_BY_ITSELF
                    and not self._calibration_due_for(len(plan.patches))):
                # 4.3.53 fix round (inventory D5 / D6, the owner's yardstick: do what the
                # vendor's software does, which repeats a failed row without asking anybody):
                # a READING failed while the arm stood where it should (nothing about the table
                # changed, nobody was asked, so no hand came near it), so the row is read once
                # more BY ITSELF, the same plan, the same recorded lines, no question and no
                # countdown; only if that fails too is the person asked. The sitting does not
                # turn guided for it.
                reread_by_itself = True
                self.rows_reread_by_itself.append((self.page + 1, plan.index + 1, rec["why"]))
                self.diag.log("DATA", f"row {plan.index + 1} of page {self.page + 1}: the "
                                      f"reading failed ({rec['why']}) with the arm on its "
                                      "patch; the row is read once more by itself, nobody "
                                      "is asked")
                self._progress(event="row_again_by_itself", row=plan.index + 1,
                               why=rec["why"])
                self._grant_for_row(plan)
                attempt += 1
                continue
            if self._pause_stop:
                # Stop (or a problem report) while the row was read, and the row could not be
                # read: it ends as any stopped row, and stays to be read. Until 4.3.118 its page
                # did not mention the Stop, its answers only led to it, and the row was dropped
                # (walkthrough of 4.3.119, fault 2)
                if auto_try is not None and not auto_try.get("result"):
                    self._auto_patch_ended(auto_try, plan, "failed", rec["why"])
                self.diag.log("DATA", f"row {plan.index + 1} of page {self.page + 1}: Stop was "
                                      f"pressed while it was read, and it could not be read "
                                      f"({rec['why']}): nothing is asked about it now")
                if rec.get("identity_dropped"):
                    # what the row's question would have led to: new aims, then this row
                    # (:meth:`_read_row` gives them up, as after every way out of a refused row)
                    self.colours_refused.add(self.page)
                self._between_patches()
            # 4.3.54: after the SECOND row of this page the row placement check refused, the
            # rest of the page is offered patch by patch, once. Not while the auto patch
            # fallback is on (Basti, 2026-11-30, decision 4 revised: the owner's real-table run
            # of 4.3.76 was interrupted only by this question): every such row is then tried
            # patch by patch by itself, once, under all the guards of _auto_patch_due
            offer_rest = False
            # dropped by the row identity check, whatever the row's own reason says (R1)
            beside = bool(rec.get("identity_dropped"))
            if beside:
                self.colours_refused.add(self.page)
            if plan.kind == "strip" and rec["why"] in PLACE_REASONS and not beside:
                refused = self.placement_refused_rows.setdefault(self.page, set())
                refused.add(plan.index)
                # (R3: a page where the COLOURS refused a row lies beside its place patch by patch
                # too: the rest is never offered there, the page says to aim again)
                # fix round 2026-11-30: the offer is suppressed only when the automatic try is
                # really DUE for this row; a second refusal that does not qualify (after a Stop,
                # a sitting turned guided, calibration due, ...) keeps the 4.3.54 offer
                offer_rest = (len(refused) >= 2 and self.page not in self.rest_offered
                              and self.page not in self.colours_refused
                              and not self._auto_patch_due(plan, rec, False, beside))
                if offer_rest:
                    self.rest_offered.add(self.page)
                    self.diag.log("DATA", f"page {self.page + 1}: the row placement check "
                                          f"refused its rows {sorted(r + 1 for r in refused)}; "
                                          "the rest of the page is offered patch by patch")
            if self._auto_patch_due(plan, rec, offer_rest, beside):
                # item 80b (Preferences > Beta, on by default): the strip was refused only for
                # its readings, after its move ended with both arrivals confirmed; nobody was
                # asked, so no hand came near the table (the 4.3.53 rule for a reading read
                # again by itself). The row is read patch by patch once, by itself: exactly what
                # the person's "Read it patch by patch" answer does after its GO, the same plan
                # and the same lines (tests/i1io_table/test_4374_auto_patch_fallback.py proves
                # it byte for byte); no question, no countdown, the sitting does not turn guided
                why = rec["why"]
                self.auto_patch_tried.add((self.page, plan.index))
                self.diag.log("DATA", f"row {plan.index + 1} of page {self.page + 1}: the strip "
                                      f"was refused ({why}) after the scan move reached the row "
                                      "end; the row is read patch by patch by itself (auto "
                                      "patch fallback on)")
                self.rows_again[self.page] = self.rows_again.get(self.page, 0) + 1
                plan = sp.plan_row(self.sheet, self.page, plan.index, self.alignment,
                                   self._table.front_y, cap_y=self._cap(), kind="spot",
                                   only_locs=self.only_locs)
                self.strip_fallbacks.setdefault(self.page, {})[plan.index] = \
                    AUTO_PATCH_MARK + why
                self._grant_for_row(plan)
                auto_try = {"page": self.page + 1, "row": plan.index + 1, "strip_why": why,
                            "patches": len(plan.patches), "t0": time.monotonic()}
                self._progress(event="strip_fallback", row=plan.index + 1,
                               why=AUTO_PATCH_MARK + why, strip_why=why, auto=True,
                               patches=len(plan.patches))
                attempt += 1
                continue
            if auto_try is not None and not auto_try.get("result"):
                self._auto_patch_ended(auto_try, plan, "failed", rec["why"])
            self._go_page = None          # a failed row: hands may reach in; GO before any move
            ask = Confirm.ROW_FAILED_STRIP if plan.kind == "strip" else Confirm.ROW_FAILED
            # B1: the aims of a dropped row are given up (:meth:`_drop_row`) until the person chose
            # a way on that keeps them: skip, or again and then GO
            # 4.3.120: the rows "End this step" would drop, named on the page before it is chosen
            standing = self._standing_refusal(beside, rec["why"])
            unsure = self._unvouched_rows(plan, standing[1], standing[0])[0]
            ans = yield Ask(ask, {
                "row": plan.index + 1, "page": self.page + 1, "why": rec["why"],
                **({"unsure_rows": [r + 1 for r in unsure],
                    "about_the_sheet": standing[0] or rf.kind(standing[1]) == rf.PLACE}
                   if unsure else {}),
                # 4.3.50: the row's M0 readings are kept (its M1 / M2 are not): a dual row
                # whose second pass failed, or a dual row read patch by patch whose reader
                # wrote no M1 / M2
                "m0_kept": bool(self.dual is not None and rec["accepted"]
                                and not rec.get("conditions")
                                and (rec.get("m0_only") or rec["why"]
                                     == "dual_conditions_missing")),
                "loc": rec.get("failed_loc"), "read": len(rec["accepted"]),
                "patches": len(plan.patches), "kind": plan.kind,
                "again_allowed": self._again_refused() is None
                and not self._calibration_due_for(len(plan.patches)),
                "rows_read_again": self.rows_again.get(self.page, 0),
                "calibration_due": self._calibration_due_for(len(plan.patches)),
                "offer_rest": offer_rest, "aim_again": beside,
                # safety review 81b: the page blend check refused the aims: End this step only
                "only_end": rec["why"] == idn.REASON_PAGE,
                # 4.3.118: the refusal came from the check of the aiming points used again (the
                # page names that reason, the way on is the same)
                **({"reused_aims_failed": True}
                   if rec["why"] == idn.REASON_PAGE and rec.get("reused_aims_check")
                   and not rec["reused_aims_check"].get("passed") else {}),
                # what really happened, not the reason's name: did this attempt send any move,
                # and do the motors hold the arm (the page says so first)
                "moved": self._table.motions_sent > moves_before
                and self._table.arm_free is not True,
                # item 80b: the row was tried as a strip and then patch by patch by itself (the
                # page says so first); only then, so the released page's detail is unchanged
                **({"after_auto": True, "strip_why": auto_try["strip_why"]}
                   if auto_try is not None and not auto_said else {})})
            auto_said = auto_try is not None
            if ans == "rest patch by patch":
                self.rest_by_patch.add(self.page)
                self.diag.log("DATA", f"page {self.page + 1}: the person chose to read the rest "
                                      f"of this page patch by patch (from row {plan.index + 1})")
                ans = "patch by patch"
            if ans == "patch by patch":
                if self._calibration_due_for(len(plan.patches)):
                    self._white_due_at_the_question(plan, beside, why=rec.get("why"))
                    raise StageFailed("calibration_due", row=plan.index + 1)
                go = yield Ask(Confirm.GO, {"step": "read_row", "page": self.page + 1,
                                            "row": plan.index + 1, "again": True})
                if go != "yes":
                    raise PersonStopped("person_chose_back", row=plan.index + 1)
                self._go_page = self.page
                self.aims_void = False
                self.rows_again[self.page] = self.rows_again.get(self.page, 0) + 1
                plan = sp.plan_row(self.sheet, self.page, plan.index, self.alignment,
                                   self._table.front_y, cap_y=self._cap(), kind="spot", only_locs=self.only_locs)
                self.strip_fallbacks.setdefault(self.page, {})[plan.index] = "chosen_by_you"
                self._grant_for_row(plan)
                attempt += 1
                continue
            if ans == "again":
                if self._calibration_due_for(len(plan.patches)):
                    self._white_due_at_the_question(plan, beside, why=rec.get("why"))
                    raise StageFailed("calibration_due", row=plan.index + 1)
                # the reviewer's recommended variant: the arm moves right after "again", so
                # the hands-off GO is asked first, in both modes
                go = yield Ask(Confirm.GO, {"step": "read_row", "page": self.page + 1,
                                            "row": plan.index + 1, "again": True})
                if go != "yes":
                    raise PersonStopped("person_chose_back", row=plan.index + 1)
                self._go_page = self.page
                self.aims_void = False
                self.rows_again[self.page] = self.rows_again.get(self.page, 0) + 1
                if own_speed_line:
                    self.diag.log("DATA", own_speed_line)
                    own_speed_line = None
                self._grant_for_row(plan)
                attempt += 1
                continue
            if ans == "skip" and self._stop_at_the_question and self.aims_void:
                # whoever presses Stop at the page of a row beside its place may reach for the
                # sheet: new aims before anything more is read, whatever is answered. "Skip it" is
                # still the person's own choice: the refusal is settled, and the rows read before
                # it stay, as the page said (4.3.120, review of 8df8620f9, N1)
                self._stop_at_the_question = False
                self._row_refused = None
                self._open_refusals.pop((self.page, plan.index), None)
                self._taint_aims("the aims were given up")
                self.row_status[self.page][plan.index] = "skipped"
                rec["status"] = "skipped"
                raise PersonStopped(STOPPED_BEFORE_THE_NEXT_MOVE, row=plan.index + 1)
            if ans == "skip":
                self.aims_void = False
                self.row_status[self.page][plan.index] = "skipped"
                rec["status"] = "skipped"
                break
            self.row_status[self.page][plan.index] = "failed"
            # (4.3.95, KEEPROWS95 B1: the failure's reason decides whether option A may keep rows)
            self._give_up_these_aims(plan, beside, why=rec.get("why"))
            raise PersonStopped("stopped_after_a_failed_row", row=plan.index + 1)
        out = {"row": plan.index + 1, "page": self.page + 1, "status": rec["status"],
               "read": len(rec["accepted"]), "patches": len(plan.patches),
               "attempts": attempt, "row_kind": plan.kind}
        if self.strip_fallbacks.get(self.page, {}).get(plan.index):
            out["read_patch_by_patch_because"] = self.strip_fallbacks[self.page][plan.index]
        if self._pause_stop:
            # a stop asked for during the row's last patch: the row has ended, so it is
            # honoured (nothing follows without a new step) and does not reach the next row
            self._pause_stop = False
            out["stop_asked_during_the_last_patch"] = True
            if self._stop_at_the_question:
                # Stop was pressed while the person was asked about this row, which is kept as
                # answered: the stop's own page follows
                out["stop_asked_at_the_question"] = True
                self._stop_at_the_question = False
            self._go_page = None          # the person pressed stop: GO before the next move
        n_next = len(plan.patches)
        if self._calibration_due_for(n_next):
            out["calibration_due_before_next_row"] = True
        return out

    def _give_up_these_aims(self, plan, beside: bool, why: "str | None" = None) -> None:
        """A failed row's question ends with the present aims given up (the homing that follows
        clears them): a row dropped beside its place (B1 / S4) is read first after the new aims,
        and the rows on these aims that no passing page check has judged go too (safety review
        81c, F2). The stop path and the white-due path (4.3.95) both come here."""
        was_beside, why = self._standing_refusal(beside, why)
        self._row_refused = None
        self._open_refusals.pop((self.page, plan.index), None)
        self._taint_aims("the aims were given up")
        if beside:
            # B1 / S4: new aims, then this row first
            self.row_status.setdefault(self.page, {}).pop(plan.index, None)
            self.rows_again[self.page] = self.rows_again.get(self.page, 0) + 1
            self._grant_for_row(plan)
        # safety review 81c, F2: the rows on these aims that no passing page check has
        # judged go too; they are read again after the new aims (on a honeycomb, option A keeps
        # the rows that passed their identity check only when *why* says nothing about the
        # sheet's place: KEEP_ROWS_AFTER; an earlier try's refusal still counts)
        self._drop_unvouched_rows(plan, why=why, beside=was_beside)

    # ---- 4.3.118: the check rows of the aiming points used again --------------------------------
    def _aims_check_due(self) -> bool:
        info = self.aims_reused
        return bool(info is not None and info.get("page") == self.page
                    and (info.get("check_rows") or info.get("check_patches"))
                    and not info.get("checked")
                    and not self.aims_void)

    def _aims_check_patches(self) -> int:
        """The patches the check rows (or, on hexagons, the check patches) add to the next row
        (0 when none is due)."""
        if not self._aims_check_due():
            return 0
        return int((self._check_row or {}).get("patches") or 0)

    def _aims_check(self, plan):
        """A generator: the two check rows (Basti, 2026-12-20, "Extra check row"; 2026-12-22, a
        turned sheet), each read as an ordinary strip on the recorded aims, compared with the
        earlier readings of the same patches and never kept. BOTH passed: the START goes on with
        *plan*. One not passed, or any refusal of one: no further row is read, the aims are given
        up and the failed-row page (it names that row) offers End this step only (new aims).

        On hexagons: the eight check patches instead of the rows (:meth:`_check_patches_read`),
        with the same consequences on every way out."""
        info = self.aims_reused
        hexed = bool(info.get("check_patches"))
        k = None
        try:
            if hexed:
                v = yield from self._check_patches_read()
            else:
                v = {"passed": False}
                for k in info["check_rows"]:
                    v = yield from self._aims_check_read(k)
                    if not v.get("passed"):
                        break
                    self._between_patches()       # a Stop during this row: no further row
            if v.get("passed"):
                # review of 6501d8e6b, S2-1: a Stop (or a problem) during the last check patch
                # or row is honoured here, before the first patch of the START: the aims are
                # given up as after every other check that was not completed
                self._between_patches()
        except BaseException as exc:
            if isinstance(getattr(exc, "detail", None), dict):
                exc.detail.setdefault("check_patches", True)     # the step's report names no row
            # review of daf5bf2d9, B1: a stop (the first-visit question answered No, Stop before
            # the strip), a StageFailed or a doubt inside the check row: it did not pass, so
            # these aims are given up as after a failed check (never read on, never kept)
            if not self.aims_void:
                self._aims_refused.add(self.page)
                self._void_the_aims(f"the check {'patches' if hexed else 'row'} of the aiming "
                                    f"points used again {'were' if hexed else 'was'} not "
                                    "completed")
            raise
        if v.get("passed"):
            info["checked"] = True
            return
        self._aims_refused.add(self.page)
        self.colours_refused.add(self.page)
        # given up as after a dropped row (B1): the page is aimed at again before anything of it
        # is read (needs_aims)
        self._void_the_aims(f"the check {'patches' if hexed else 'row'} of the aiming points "
                            f"used again {'do' if hexed else 'does'} not match the earlier "
                            "readings")
        self._go_page = None
        if hexed:
            n = int((self._check_row or {}).get("patches") or 0)
            yield Ask(Confirm.ROW_FAILED_STRIP, {
                "row": None, "page": self.page + 1, "why": idn.REASON_PAGE, "loc": None,
                "read": 0, "patches": n, "kind": "spot", "again_allowed": False,
                "rows_read_again": self.rows_again.get(self.page, 0), "calibration_due": False,
                "offer_rest": False, "aim_again": True, "only_end": True,
                "reused_aims_failed": True, "aims_check_row": True, "check_patches": n,
                "check_refused": v.get("refused"), "moved": True, "m0_kept": False})
            raise PersonStopped("stopped_after_failed_check_patches")
        yield Ask(Confirm.ROW_FAILED_STRIP, {
            "row": k + 1, "page": self.page + 1, "why": idn.REASON_PAGE, "loc": None,
            "read": 0, "patches": next((c["patches"] for c in self._check_row["rows"]
                                        if c["row"] == k), 0),
            "kind": "strip", "again_allowed": False, "rows_read_again":
            self.rows_again.get(self.page, 0), "calibration_due": False, "offer_rest": False,
            "aim_again": True, "only_end": True, "reused_aims_failed": True,
            "aims_check_row": True, "check_refused": v.get("refused"), "moved": True,
            "m0_kept": False})
        raise PersonStopped("stopped_after_a_failed_row", row=k + 1)

    def _check_patches_read(self):
        """A generator: the eight check patches of a hexagonal page (reuse_aims.py, EIGHT
        PATCHES INSTEAD OF A ROW): planned again on the alignment in force, read, the verdict
        logged and noted; returns it ({"passed": ...}). The caps get one row attempt of eight
        patches (caps.spot_row_step) for this reading only: what it did not use is taken back
        whatever ends it, so nothing else can send on it. Any exception goes to
        :meth:`_aims_check`, which gives the aims up."""
        info = self.aims_reused
        locs = list(info["check_patches"])
        v = None
        try:
            plan = self._check_patches_plan(locs, self.alignment, self._cap())
        except sp.RowRefused as exc:
            v = {"refused": exc.reason, "passed": False}
        except geo.AreaRefused as exc:
            v = {"refused": area_id(str(exc)), "passed": False}
        if v is None:
            d = self._table
            ln, mv = cp.spot_row_step(len(plan.patches))
            sent, moved = d.lines_sent, d.motions_sent
            what = f"the check patches (page {self.page + 1}) of the aiming points used again"
            self._grant(what, ln, mv)
            try:
                v = yield from self._check_patches_attempt(plan)
            finally:
                self._take_back(what, max(0, ln - (d.lines_sent - sent)),
                                max(0, mv - (d.motions_sent - moved)))
        info["check"] = dict(v)
        self.diag.log("DATA", ra.patches_summary(v, locs, self.page + 1))
        each = ra.patches_each(v, locs) if v.get("each") or v.get("arrivals") else None
        if each:
            self.diag.log("DATA", f"the check patches one by one (in brackets how far the "
                                  f"arm arrived beside the target, table x / y): {each}")
        self._reuse_note({"what": "check_patches", "page": self.page + 1, "row": None,
                          "from": info.get("stamp"), "compared": v.get("compared"),
                          "median": v.get("median"), "worst": v.get("worst"),
                          "worst_patch": v.get("worst_patch"), "limit": ra.MAX_DE00,
                          "passed": bool(v.get("passed")), "over": len(v.get("over") or ()),
                          "why": v.get("refused"), "reason": v.get("reason"), "each": each})
        return v

    def _check_patches_attempt(self, plan: "sp.RowPlan"):
        """The check patches, moved to and read as :meth:`_row_attempt` moves to and reads the
        patches of a row (where the arm is, the first-visit rule for the whole way, one reader,
        then per patch the pace, the move with its checks and the reading), but NOTHING of them
        is kept: no row record, no row event, no row status. The reader's files stay in the
        block's AIMS_CHECK_DIR (diagnostics only, never assembled). Compared as the measurement
        holds readings: from the reader's own file, with the table's stored white where it is in
        use. Returns the comparison, or {"refused": why, "passed": False}; a patch that could
        not be read is a refusal."""
        d = self._table
        n = len(plan.patches)
        name = "check_patches"
        folder = self.diag.folder / self._block["folder"] / AIMS_CHECK_DIR
        folder.mkdir(parents=True, exist_ok=True)
        # mm beside the target, table x and y (for the logs only)
        arrivals: "dict[str, tuple[float, float]]" = {}
        rec = {"page": plan.page + 1, "row": None, "kind": "check_patches", "patches": n,
               "locs": [p.loc for p in plan.patches], "failed": [], "status": "started",
               "arrivals": arrivals}
        readings: "list[dict]" = []
        reader = None
        opened = False
        out: dict = {"refused": "not_read", "passed": False}
        try:
            self._step("row", *cp.spot_row_step(n))
            self._beside_retries_left = cp.BESIDE_RETRIES_PER_ROW
            here = d.position()
            self._free_arm_inside(here)
            first = plan.patches[0]
            geo.check_move_from_reading(here, first.target, f"the way to patch {first.loc}",
                                        d.front_y, self._cap())
            ok = yield from self._confirm_new_part(here, *[p.target for p in plan.patches],
                                                   what="the check patches")
            if not ok:
                raise PersonStopped("first_visit_declined")
            reader = yield from self._start_reader(
                folder, name, [(p.sample_id, p.loc) for p in plan.patches], False,
                moves_next=True)
            self._cal_refused = None
            self._open_reader(reader, self._cal_in_a_row)
            opened = True
            self._check_row_wavelength(reader, plan, rec)
            self._wavelength_settled()
            last_t = 0.0
            for i, p in enumerate(plan.patches):
                # a stop or a problem asked for meanwhile is honoured before every move
                self._between_patches()
                if i:
                    d.c_wait(max(0.0, sp.PACE_FLOOR_S - last_t))
                elif d.arm_free:
                    self._still(here)
                self._progress(event="aims_check_patch", loc=p.loc, number=i + 1, count=n)
                try:
                    yield from self._move_to(p.target, f"the move to patch {p.loc}",
                                             retry_beside=True)
                except _ArrivedBeside as exc:
                    raise _RowFailed(exc.reason, p.loc) from None
                self._arrival = (d.lines_sent, d.position_now)
                last_t = self._patch(reader, p, rec, readings)["t"]
                arrivals[p.loc] = tuple(round((self._arrival[1][k] - p.target[k]) / 10.0, 1)
                                        for k in (0, 1))
            ti3 = self._finish_reader(reader)
            reader = None
            out = self._check_patches_compared(plan, ti3)
            rec["status"] = "read"
        except _RowFailed as f:
            out = {"refused": f.reason, "passed": False}
            rec.update(status="failed", why=f.reason, failed_loc=f.loc)
        except BaseException as exc:      # noqa: BLE001 - recorded, then the step ends
            rec.update(status="stopped", why=getattr(exc, "reason", type(exc).__name__))
            raise
        finally:
            if reader is not None:
                if opened:
                    self._finish_reader(reader)
                else:
                    self._close_reader(reader)
            rec["check"] = out
            self.diag.write_json(f"{self._block['folder']}/{AIMS_CHECK_DIR}/{name}.check.json",
                                 rec)
            self._write_readings(folder, name, readings + rec["failed"])
        return dict(out, arrivals=arrivals)

    def _check_patches_compared(self, plan, ti3) -> dict:
        """The check patches' readings, from the reader's own file *ti3*, against the earlier
        ones. Every patch must be there and have an earlier reading, else it is a refusal."""
        locs = [p.loc for p in plan.patches]
        try:
            wl, data = rd.read_ti3_spectra(Path(ti3))
        except (OSError, TypeError, ValueError):
            return {"refused": "check_patches_not_read", "passed": False}
        got = {loc: data[loc] for loc in locs if loc in data}
        if len(got) < len(locs) or any(
                len(x) != 3 or not all(math.isfinite(v) for v in x) for _s, x, _v in got.values()):
            return {"refused": "check_patches_not_read", "passed": False}
        if self.white_scale and not wl:
            return {"refused": "stored_white_needs_spectral_values", "passed": False}
        lab = self._check_row_lab([(loc, [v / 100.0 for v in spec])
                                   for loc, (_s, _x, spec) in got.items()], wl,
                                  {loc: stp.lab_d50(x) for loc, (_s, x, _v) in got.items()})
        earlier = self._earlier_lab() or {}
        out = ra.compare(lab, earlier, set(locs))
        if out["compared"] < len(locs):
            out = dict(out, passed=False, refused="patches_not_read")
        # for the logs only
        return dict(out, reason=ra.patches_reason(out),
                    each={loc: round(ra.de00(earlier[loc], lab[loc]), 2) for loc in locs
                          if loc in lab and earlier.get(loc) is not None})

    def _check_row_lab(self, spectra, wl, raw_lab: dict) -> dict:
        """Review of daf5bf2d9, S3: the check row's {location: Lab} as its patches would be
        written into the measurement, so it is compared like with like: with the table's stored
        white tile values in use (Preferences > Beta), every reading of the session is scaled
        per band at assembly (``measurement._scaled``), and so is the check row here. Without
        them: *raw_lab* as read. *spectra*: [(loc, spectrum 0..1)] on *wl*."""
        scale = self.white_scale
        if not scale:
            return raw_lab
        wl = [float(w) for w in wl]
        out = {}
        for loc, v in spectra:
            vals = [float(x) * sp.factor_at(scale, w) for x, w in zip(v, wl)]
            out[loc] = stp.lab_d50(stp._xyz([vals], wl)[0])
        return out

    def _aims_check_read(self, k: int):
        """A generator: plan and read the check row *k*, log and note the verdict; returns it
        ({"passed": ...}). Any exception goes to :meth:`_aims_check`, which gives the aims up."""
        info = self.aims_reused
        v = None
        try:
            cplan = sp.plan_row(self.sheet, self.page, k, self.alignment, self._table.front_y,
                                cap_y=self._cap(), kind="strip", only_locs=None,
                                **self._check_row_speed())
        except sp.RowRefused as exc:
            v = {"refused": exc.reason, "passed": False}
        except geo.AreaRefused as exc:
            v = {"refused": area_id(str(exc)), "passed": False}
        if v is None and cplan.kind != "strip":
            v = {"refused": "not_a_strip", "passed": False}
        if v is None:
            d = self._table
            ln, mv = cp.row_cost(len(cplan.patches), self.dual is not None)
            sent, moved = d.lines_sent, d.motions_sent
            what = (f"the check row (row {k + 1} of page {self.page + 1}) of the aiming "
                    "points used again")
            self._grant(what, ln, mv)
            try:
                v = yield from self._check_row_attempt(cplan)
            finally:
                # for this row only: what it did not use is taken back, whatever ended it
                self._take_back(what, max(0, ln - (d.lines_sent - sent)),
                                max(0, mv - (d.motions_sent - moved)))
        info["check"] = dict(v)
        self.diag.log("DATA", ra.check_summary(v, k + 1, self.page + 1))
        self._reuse_note({"what": "check_row", "page": self.page + 1, "row": k + 1,
                          "from": info.get("stamp"), "compared": v.get("compared"),
                          "median": v.get("median"), "worst": v.get("worst"),
                          "worst_patch": v.get("worst_patch"), "limit": ra.MAX_DE00,
                          "passed": bool(v.get("passed")), "over": len(v.get("over") or ()),
                          "why": v.get("refused")})
        return v

    def _check_row_attempt(self, plan: "sp.RowPlan"):
        """The check row's strip, as :meth:`_strip_attempt` moves and reads one (the first-visit
        rule, the reader, the front rows' ends, scan.run_row, the cut by position, the row
        placement check, the row identity check), but NOTHING of it is kept: no row file, no row
        record, no patch_read / row_start / row_end event, no row status. Its files stay in the
        block's AIMS_CHECK_DIR (diagnostics only, never assembled). Returns the comparison
        (reuse_aims.compare over every patch of the row), or {"refused": why, "passed": False}."""
        if self.dual is not None:
            out = yield from self._dual_check_row_attempt(plan)
            return out
        d = self._table
        scan_plan = plan.scan
        name = f"check_row{plan.index + 1}"
        scan_plan.name = name
        folder = self.diag.folder / self._block["folder"] / AIMS_CHECK_DIR
        folder.mkdir(parents=True, exist_ok=True)
        rec = {"page": plan.page + 1, "row": plan.index + 1, "kind": "check_row",
               "patches": len(plan.patches), "speed": scan_plan.speed, "status": "started"}
        _sl = sp.speed_log_line(scan_plan)
        self.diag.log("DATA", f"check row {plan.index + 1}: {_sl}")
        scan = None
        out: dict = {"refused": "not_read", "passed": False}
        try:
            if d.arm_free or d.position_now is None:
                self._step("row_where", 1, 0)
                d.position()
            a0 = d.position_now
            ok = yield from self._confirm_new_part(a0, scan_plan.start, scan_plan.end,
                                                   what=f"row {plan.index + 1}")
            if not ok:
                raise PersonStopped("first_visit_declined")
            scan = yield from self._start_scan(folder)
            try:
                ev = scan.opened(timeout=sp.OPEN_TIMEOUT_S)
            except rd.ReaderFailed as exc:
                raise _RowFailed("strip_reader_did_not_open", "") from exc
            if not _is_i1pro2(ev.get("model")):
                raise _RowFailed("wrong_instrument", "")
            self._check_row_wavelength(scan, plan, rec, WL_EVENT_WAIT_S)
            self._wavelength_settled()
            self._soft_stop()
            if self._pause_stop:
                self._pause_stop = False
                raise PersonStopped("stopped_before_the_strip")
            beyond = self._row_ends_beyond(scan_plan.start, scan_plan.end)
            if beyond:
                self.diag.log("DATA", f"check row {plan.index + 1}: its "
                                      + " and ".join(beyond) + " lie beyond the ground this "
                                      "table is known to reach: both row ends are driven to "
                                      "first, once (then remembered for this table)")
                self._step("row_ends", 9, 2)
                a = d.position()
                if d.arm_free:
                    self._still(a)
                try:
                    yield from self._to_the_row_ends(plan, scan_plan.start, scan_plan.end)
                except _ArrivedBeside as exc:
                    raise _RowFailed(exc.reason, "") from None
            if self._hands_off_due:
                raise _RowFailed("strip_move_refused_here", "")
            self._step("row", 12, 2)
            self._progress(event="strip_move", row=plan.index + 1, speed=scan_plan.speed,
                           speed_line=_sl, factor=round(float(self.row_speed_factor), 2),
                           edge_mm=round(sc.plan_edge_mm(scan_plan), 2), check_row=True)
            guard = self._latency_guard() if self._latency_guard is not None else None
            if guard is not None:
                guard.__enter__()
            try:
                res = sc.run_row(d, scan, scan_plan, d.log, str(folder),
                                 confirm_move=lambda a, b, e=scan_plan.end: (
                                     self._seg_visited(a, b) and self._seg_visited(b, e)),
                                 may_go_on=self._before_the_scan)
            finally:
                if guard is not None:
                    try:
                        guard.__exit__(None, None, None)
                    except Exception:      # noqa: BLE001 - never the job's concern
                        pass
            self._note_c4(name, plan, res.c4)
            sc.save_row(str(folder), res)
            rec["scan"] = {"kind": res.kind, "why": res.why, "notes": res.notes}
            if res.kind == "pending":
                raise Doubt("a scan move may be pending", sc.PENDING_TEXT)
            if res.kind == "after_doubt":
                raise Doubt(res.why)
            if res.kind != "done":
                raise _RowFailed(_strip_clean_id(res.why), "")
            self.driven.append((scan_plan.start, scan_plan.end))
            self._arrived_at(scan_plan.start)
            self._arrived_at(scan_plan.end)
            self._learn_strip_ends(res, scan_plan)
            cut = stp.cut_row(scan_plan, str(folder), res.fired,
                              uniform_row=self._uniform_row(scan_plan))
            stp.save_cut_info(str(folder), name, cut)
            self._placement_record(rec, plan, cut.info.get("placement"))
            if not cut.ok:
                raise _RowFailed(cut.reason, str(cut.info.get("loc") or ""))
            lab = {loc: stp.lab_d50(x) for _sid, loc, _v, x in cut.patches}
            locs = self._row_locs(plan.page, plan.index)
            v = idn.judge(lab, locs, self.expected_lab or {},
                          self._other_rows(plan.page, plan.index))
            rec["identity"] = idn.record(v)
            self.diag.log("DATA", f"check row {plan.index + 1} of page {plan.page + 1}: "
                                  + idn.summary(v))
            if v["judged"] and v["verdict"] in ("shifted", "ask"):
                raise _RowFailed(idn.REASON_STRIP if v["verdict"] == "shifted"
                                 else "row_identity_in_doubt", "")
            out = ra.compare(self._check_row_lab([(loc, v) for _sid, loc, v, _x in cut.patches],
                                                 cut.wavelengths, lab),
                             self._earlier_lab() or {}, set(locs))
            if out["compared"] < len(locs):
                out = dict(out, passed=False, refused="patches_not_read")
            rec["status"] = "read"
        except _RowFailed as f:
            out = {"refused": f.reason, "passed": False}
            rec.update(status="failed", why=f.reason)
        except BaseException as exc:      # noqa: BLE001 - recorded, then the step ends
            rec.update(status="stopped", why=getattr(exc, "reason", type(exc).__name__))
            raise
        finally:
            if scan is not None:
                self._close_reader(scan)
            rec["check"] = out
            self.diag.write_json(f"{self._block['folder']}/{AIMS_CHECK_DIR}/{name}.check.json",
                                 rec)
        return out

    def _dual_check_row_attempt(self, plan: "sp.RowPlan"):
        """The check row of a dual-scan sitting: moved and read as :meth:`_dual_strip_attempt`
        moves and reads a dual row (the lamp pass, then the UV pass back; the same checks, the
        cut of both passes by position, the timing and placement checks, the row identity check
        on the lamp pass), compared on M0 (the lamp pass) only. Nothing of it is kept, M0, M1
        and M2 alike: the helper's M1 / M2 are not worked out, there is no row file, row record,
        row status or patch event; its files stay in the block's AIMS_CHECK_DIR. Returns the
        comparison, or {"refused": why, "passed": False}."""
        d = self._table
        name = f"check_row{plan.index + 1}"
        folder = self.diag.folder / self._block["folder"] / AIMS_CHECK_DIR
        folder.mkdir(parents=True, exist_ok=True)
        lamp = plan.scan
        lamp = sc.plan_row(name, lamp.start, lamp.end, lamp.speed,
                           [sc.Patch(q.sample_id, q.loc, q.xy, q.along_mm, q.half_mm)
                            for q in lamp.patches], lamp.aperture_mm, dual=True)
        uv = sp.uv_pass_of(lamp)
        rec = {"page": plan.page + 1, "row": plan.index + 1, "kind": "check_row", "dual": True,
               "patches": len(plan.patches), "speed": lamp.speed, "status": "started"}
        self.diag.log("DATA", f"check row {plan.index + 1}: a dual row (the lamp pass, then the "
                              "UV pass), compared on M0 only")
        scan = None
        out: dict = {"refused": "not_read", "passed": False}
        try:
            if d.arm_free or d.position_now is None:
                self._step("row_where", 1, 0)
                d.position()
            a0 = d.position_now
            ok = yield from self._confirm_new_part(a0, lamp.start, lamp.end,
                                                   what=f"row {plan.index + 1}")
            if not ok:
                raise PersonStopped("first_visit_declined")
            scan = yield from self._start_scan(folder)
            try:
                ev = scan.opened(timeout=sp.OPEN_TIMEOUT_S)
            except rd.ReaderFailed as exc:
                raise _RowFailed("strip_reader_did_not_open", "") from exc
            if not _is_i1pro2(ev.get("model")):
                raise _RowFailed("wrong_instrument", "")
            state = scan.dual_state()
            self._check_row_wavelength(scan, plan, rec, WL_EVENT_WAIT_S)
            if not state.get("on"):
                raise _RowFailed(str(state.get("why") or "dual_not_available"), "")
            if state.get("tile") != "kept":
                # no dual tile kept for this white: a check row that cannot be read
                raise _RowFailed("dual_tile_not_kept", "")
            self._wavelength_settled()
            self._soft_stop()
            if self._pause_stop:
                self._pause_stop = False
                raise PersonStopped("stopped_before_the_strip")
            beyond = self._row_ends_beyond(lamp.start, lamp.end)
            if beyond:
                self.diag.log("DATA", f"check row {plan.index + 1}: its "
                                      + " and ".join(beyond) + " lie beyond the ground this "
                                      "table is known to reach: both row ends are driven to "
                                      "first, once (then remembered for this table)")
                self._step("row_ends", 9, 2)
                a = d.position()
                if d.arm_free:
                    self._still(a)
                try:
                    yield from self._to_the_row_ends(plan, lamp.start, lamp.end)
                except _ArrivedBeside as exc:
                    raise _RowFailed(exc.reason, "") from None
            if self._hands_off_due:
                raise _RowFailed("strip_move_refused_here", "")
            for which, pplan in (("lamp", lamp), ("uv", uv)):
                if which == "uv":
                    self._soft_stop()
                    if self._pause_stop:
                        self._pause_stop = False
                        raise PersonStopped("stopped_before_the_uv_pass")
                    self._step("row_uv", *cp.DUAL_UV_PASS)
                    if d.position_now is not None:
                        self._read_again_if_asked(d.position_now, f"row {plan.index + 1}'s "
                                                  "UV pass")
                else:
                    self._step("row", 12, 2)
                self._progress(event="strip_move", row=plan.index + 1, speed=pplan.speed,
                               dual_pass=which, check_row=True)
                guard = self._latency_guard() if self._latency_guard is not None else None
                if guard is not None:
                    guard.__enter__()
                d.dual_phase = which
                try:
                    res = sc.run_row(
                        d, dl.DualPass(scan, which), pplan, d.log, str(folder),
                        confirm_move=(lambda a, b, e=lamp.end: (self._seg_visited(a, b)
                                                                and self._seg_visited(b, e))),
                        uv_pass=(which == "uv"),
                        may_go_on=lambda w=which: self._before_the_scan(w))
                finally:
                    d.dual_phase = None
                    if guard is not None:
                        try:
                            guard.__exit__(None, None, None)
                        except Exception:      # noqa: BLE001 - never the job's concern
                            pass
                self._note_c4(pplan.name, plan, res.c4)
                if which == "lamp":
                    sc.save_row(str(folder), res)
                else:
                    _save_pass(str(folder), res)
                if res.kind == "done":
                    self._learn_strip_ends(res, pplan)
                if res.kind == "pending":
                    raise Doubt("a scan move may be pending", sc.PENDING_TEXT)
                if res.kind == "after_doubt":
                    raise Doubt(res.why)
                if res.kind != "done":
                    raise _RowFailed(_strip_clean_id(res.why), "")
                self.driven.append((pplan.start, pplan.end))
                self._arrived_at(pplan.start)
                self._arrived_at(pplan.end)
            try:
                wl, lrows = sc.read_spec_csv(str(folder / f"{lamp.name}.spec.csv"))
                _wl2, urows = sc.read_spec_csv(str(folder / f"{uv.name}.spec.csv"))
            except (OSError, ValueError):
                raise _RowFailed("strip_readings_unreadable", "") from None
            cut = dl.cut_dual(lamp, uv, lrows, urows, wavelengths=wl,
                              uniform_row=self._uniform_row(lamp))
            cut.wavelengths = list(wl)
            timing = dl.uv_timing_fit(lamp, uv, lrows, urows, wl)
            _write_json(folder / f"{name}.dual_cut.json",
                        {"ok": cut.ok, "reason": cut.reason, "info": cut.info,
                         "uv_timing": timing})
            self._placement_record(rec, plan, cut.info.get("placement"))
            if not cut.ok:
                raise _RowFailed(cut.reason, str(cut.info.get("loc") or ""))
            if timing.get("lamp_refuse"):
                raise _RowFailed("lamp_pass_timing_off", "")
            if timing.get("refuse"):
                raise _RowFailed("uv_pass_timing_off", "")
            xyz0 = stp._xyz(cut.lamp, cut.wavelengths)
            for q, xyz in zip(plan.patches, xyz0):
                if sp.plausible(xyz) or not all(math.isfinite(v) for v in xyz):
                    raise _RowFailed("strip_patch_implausible", q.loc)
            lab = {q.loc: stp.lab_d50(x) for q, x in zip(plan.patches, xyz0)}
            locs = self._row_locs(plan.page, plan.index)
            v = idn.judge(lab, locs, self.expected_lab or {},
                          self._other_rows(plan.page, plan.index))
            rec["identity"] = idn.record(v)
            self.diag.log("DATA", f"check row {plan.index + 1} of page {plan.page + 1}: "
                                  + idn.summary(v))
            if v["judged"] and v["verdict"] in ("shifted", "ask"):
                raise _RowFailed(idn.REASON_STRIP if v["verdict"] == "shifted"
                                 else "row_identity_in_doubt", "")
            out = ra.compare(self._check_row_lab([(q.loc, v) for q, v in
                                                  zip(plan.patches, cut.lamp)],
                                                 cut.wavelengths, lab),
                             self._earlier_lab() or {}, set(locs))
            if out["compared"] < len(locs):
                out = dict(out, passed=False, refused="patches_not_read")
            rec["status"] = "read"
        except _RowFailed as f:
            out = {"refused": f.reason, "passed": False}
            rec.update(status="failed", why=f.reason)
        except BaseException as exc:      # noqa: BLE001 - recorded, then the step ends
            rec.update(status="stopped", why=getattr(exc, "reason", type(exc).__name__))
            raise
        finally:
            if scan is not None:
                self._close_reader(scan)
            rec["check"] = out
            self.diag.write_json(f"{self._block['folder']}/{AIMS_CHECK_DIR}/{name}.check.json",
                                 rec)
        return out

    def _white_due_at_the_question(self, plan, beside: bool, why: "str | None" = None) -> None:
        """4.3.95 (CALLOOP95 safety review, MUST-1): the person answered "Read it again" or
        "Read it patch by patch", and the white became due while the question was open. The
        flag sends the window home for a new white and new aims (as read_row's own refusal
        does), and the homing clears the aim records, so the rows on these aims are given up
        with it (:meth:`_settle_open_refusals`), exactly as on the stop path: otherwise rows F2
        drops would be saved. Not before: the page of the homing names them (4.3.120)."""
        self.calibration_due = True
        new = self._row_refused is None or self._row_refused is not self._refusal_from_before
        self._leave_the_refusal_open(plan, *self._standing_refusal(beside, why), new=new)

    def _auto_patch_due(self, plan, rec: dict, offer_rest: bool, beside: bool) -> bool:
        """Item 80b: whether this failed row is read patch by patch by itself now. Only with the
        sub-option on; only a STRIP row (single or dual) whose scan move ran with both arrivals
        confirmed and that was refused for its readings (AUTO_PATCH_REASONS); nothing of it kept
        (a dual row with its M0 kept is asked, decision 3); never together with the "rest patch
        by patch" offer (decision 4, revised 2026-11-30: that offer is made only when this try
        is NOT due, so with the try due *offer_rest* is False here); once per row in a sitting; never
        after a Stop, a problem report, a fault or anything that turned the sitting guided, nor
        while the aims are void, a hands-off GO is due, or the calibration has no time for the
        row patch by patch (then the question says so, as today). Never raises."""
        try:
            return bool(
                self.auto_patch_fallback
                and plan.kind == "strip"
                and rec.get("status") == "failed"
                and rec.get("why") in AUTO_PATCH_REASONS
                and self._strip_move_confirmed
                and not (self.dual is not None and self._strip_readings_missing)
                and not rec.get("accepted")
                and not beside and not rec.get("identity_dropped")
                and not offer_rest
                and (self.page, plan.index) not in self.auto_patch_tried
                # redundant on purpose (defence in depth): "problems" and "stopped_by_person"
                # are in TURNS_GUIDED, so _trouble_why() below refuses them already; no test
                # can isolate this line, a mutation removing it is caught by _trouble_why()
                and not self.problems and not self.stopped_by_person
                and not self._pause_stop and not self.only_home
                and self.turned_guided is None and self._trouble_why() is None
                and not self.aims_void and not self._hands_off_due
                and self._go_page == self.page
                and self._table is not None and self._table.arm_free is not True
                and not self._calibration_due_for(len(plan.patches)))
        except Exception:      # noqa: BLE001 - in doubt: the question, as today
            return False

    def _auto_patch_ended(self, auto_try: dict, plan, result: str, why: str) -> None:
        """Item 80b: the end of a row's automatic patch try, in the session log, the records
        and (through the progress event) the app log. Never raises."""
        try:
            auto_try["result"] = result
            auto_try["why"] = why or None
            secs = round(time.monotonic() - float(auto_try.pop("t0", time.monotonic())), 1)
            auto_try["seconds"] = secs
            self.auto_patch_tries.append(dict(auto_try))
            self.diag.log("DATA", f"auto patch fallback: row {auto_try['row']} of page "
                                  f"{auto_try['page']} read patch by patch: {result}"
                                  + (f" ({why})" if why else "") + f"; {secs} s")
            self._progress(event="auto_patch_result", row=auto_try["row"],
                           strip_why=auto_try["strip_why"], patches=auto_try["patches"],
                           result=result, why=why or None, seconds=secs)
        except Exception:      # noqa: BLE001 - a record only
            pass

    def _row_attempt(self, plan: "sp.RowPlan", attempt: int, after_auto: bool = False):
        """Part C's spot_row, for one row of the page (byte for byte the tester's table lines
        when nothing fails): where the arm is, the first-visit rule for the whole row, the
        reader, then per patch the pace, the move (arrival- and time-checked) and the reading.
        A Stop is honoured before every move, the first one included (nothing is sent for the
        check). *after_auto* (item 80b, safety review S-1): the row is the automatic patch try,
        which no question separates from the refused strip, so a problem report or an End asked
        for meanwhile ends it before its first move as well."""
        d = self._table
        n = len(plan.patches)
        self._step("row", *cp.spot_row_step(n))
        self._beside_retries_left = cp.BESIDE_RETRIES_PER_ROW
        self._row_seq += 1
        name = plan.name if attempt == 1 else f"{plan.name}_again{attempt - 1}"
        folder = self.diag.folder / self._block["folder"]
        rec = {"seq": self._row_seq, "page": plan.page + 1, "row": plan.index + 1,
               "attempt": attempt, "kind": plan.kind, "name": name, "status": "started",
               "why": "", "reader_ti3": None, "accepted": [], "failed": [],
               "patches": len(plan.patches),
               "white_scale": list(self.white_scale) if self.white_scale else None}
        self._decide_white_by_a_row()
        readings: "list[dict]" = []
        reader = None
        opened = False
        finished = False
        cond_before = _files_in(folder / "conditions")
        #: the row identity check: not None while this row's readings are nobody's yet (the
        #: reason they are dropped for, whatever ends the row now)
        drop: "str | None" = None
        judged = False
        judging: "Path | None" = None
        self._progress(event="row_start", row=plan.index + 1, kind=plan.kind,
                       locs=[p.loc for p in plan.patches])

        def end_reader():
            """The row's reader ended (once); its file's name into the record."""
            nonlocal finished
            if finished or reader is None:
                return
            finished = True
            if opened:
                ti3 = self._finish_reader(reader)
                rec["reader_ti3"] = ti3.name if ti3 is not None and ti3.is_file() else None
            else:
                self._close_reader(reader)
        try:
            here = d.position()
            self._free_arm_inside(here)
            first = plan.patches[0]
            geo.check_move_from_reading(here, first.target, f"the way to patch {first.loc}",
                                        d.front_y, self._cap())
            ok = yield from self._confirm_new_part(here, *[p.target for p in plan.patches],
                                                   what=f"row {plan.index + 1}")
            if not ok:
                raise PersonStopped("first_visit_declined")
            dual_args = self._dual_spot_args(folder, self.cal_place) if self.dual else ()
            if self.dual is not None and not (folder / "conditions").is_dir():
                # no M1 / M2 could be written: nothing is read and nothing moves
                raise _RowFailed(NOT_WRITTEN, "")
            reader = yield from self._start_reader(
                folder, name, [(p.sample_id, p.loc) for p in plan.patches], False,
                moves_next=True, dual_args=dual_args)
            self._cal_refused = None
            self._open_reader(reader, self._cal_in_a_row)
            opened = True
            # 2026-11-29: never with the instrument's factory wavelength scale, checked before
            # the arm moves (the reader reported it before it offered its first patch)
            self._check_row_wavelength(reader, plan, rec)
            rec["wl_event"] = self._wavelength_of(reader, 0.0)
            if self.dual is not None:
                # the dual scan, patch by patch: this row's reader must have taken up the dual
                # tile kept for THIS white (else no patch could have M1 / M2): checked before
                # the arm moves
                dev = self._dual_event(reader, "dual_calibration")
                rec["dual_calibration"] = dev
                if not dev or not dev.get("ok"):
                    self._dual_tile_refused(plan, rec, (dev or {}).get("restore"),
                                            str((dev or {}).get("restore_detail") or ""))
            self._wavelength_settled()
            last_t = 0.0
            for i, p in enumerate(plan.patches):
                if i:
                    # held by the motors at the patch just read; a problem or a stop asked for
                    # during that patch is honoured here, before the next move
                    self._between_patches()
                    d.c_wait(max(0.0, sp.PACE_FLOOR_S - last_t))
                else:
                    # a Stop pressed while the reader opened (a row's start, or the row read
                    # again by itself, which no question comes before): before the first move
                    # too, as a strip row does (review of 6501d8e6b, S2-1)
                    self._between_patches()
                    if after_auto:
                        self._before_the_first_auto_move()
                    if d.arm_free:
                        self._still(here)
                # fix round 10 (review 10, S-4): announced when the arm really goes there,
                # after the stop check and the pause, never while it still waits at the last one
                self._progress(event="patch_next", row=plan.index + 1, loc=p.loc, index=i)
                try:
                    yield from self._move_to(p.target, f"the move to patch {p.loc}",
                                             retry_beside=True)
                except _ArrivedBeside as exc:
                    # fix2: the row fails cleanly; the person may read it again (fresh reading)
                    raise _RowFailed(exc.reason, p.loc) from None
                self._arrival = (d.lines_sent, d.position_now)
                got = self._patch(reader, p, rec, readings)
                if got.get("plausible"):
                    self._progress(event="patch_read", row=plan.index + 1, loc=p.loc,
                                   xyz=list(got.get("xyz") or []),
                                   **({"cond": self._last_cond} if self._last_cond else {}))
                last_t = got["t"]
                if self.dual is not None and self._dual_not_written(reader):
                    # said right after the reading, before the next patch: the rest of the row
                    # would be read for M0 only. The readings made keep their M0, as those of
                    # any row that ended early
                    self.diag.log("DATA", f"row {plan.index + 1}: the reading program could not "
                                          "write its M1 and M2; the row ends at patch "
                                          f"{p.loc}, {n - i - 1} patches are not read")
                    raise _RowFailed(NOT_WRITTEN, "")
            # THE ROW IDENTITY CHECK, before anything of the row counts: the reader is ended
            # (its file is complete), the row judged on its own readings
            drop = idn.REASON_SPOT
            judging = self._judging(folder, name, cond_before)
            end_reader()
            verdict = self._judge_row(plan, rec, readings)
            judged = True
            if verdict == "shifted":
                raise _RowFailed(idn.REASON_SPOT, "")
            if verdict == "beside":
                drop = idn.REASON_PAGE
                raise _RowFailed(idn.REASON_PAGE, "")
            if verdict == "ask":
                # the candidate stays unwritten until the answer: the files the reader wrote
                # are taken off the disk, so that whatever ends this sitting leaves nothing
                drop = idn.REASON_ENDED
                aside = _set_aside([folder / rec["reader_ti3"]] if rec["reader_ti3"] else [],
                                   _files_in(folder / "conditions") - cond_before,
                                   self.diag.log)
                self._asked_about(judging, plan)
                yield from self._ask_row_identity(plan, rec)
                _bring_back(aside)
            drop = None
            rec["status"] = "read"
            self._progress(event="row_end", row=plan.index + 1, status="read")
        except _RowFailed as f:
            self._progress(event="row_end", row=plan.index + 1, status="failed", loc=f.loc,
                           why=f.reason)
            rec.update(status="failed", why=f.reason, failed_loc=f.loc)
        except PersonStopped as exc:
            rec.update(status="stopped", why=exc.reason)
            raise
        except BaseException as exc:      # noqa: BLE001 - recorded, then the step ends
            rec.update(status="stopped" if not isinstance(exc, StageFailed) else "failed",
                       why=getattr(exc, "reason", type(exc).__name__))
            raise
        finally:
            if judging is None and opened and readings:
                judging = self._judging(folder, name, cond_before)
            end_reader()
            if not judged and opened and readings:
                # the row ended early (Stop, a doubt, a reading that failed): what was read so
                # far is judged too when it is enough; a bad judgement drops it, nobody is asked
                verdict = self._judge_row(plan, rec, readings)
                drop = {"shifted": idn.REASON_SPOT, "ask": idn.REASON_ENDED,
                        "beside": idn.REASON_PAGE}.get(verdict)
            if drop is not None:
                self._drop_row(plan, rec, drop, folder, readings=readings,
                               conditions=_files_in(folder / "conditions") - cond_before)
            else:
                rec["accepted"] = [
                    {"sample_id": r["sample_id"], "loc": r["loc"], "xyz": r["xyz"]}
                    for r in readings if r.get("plausible")]
                if self.arm_log is not None:
                    self.arm_log.row(plan.page, self.alignment, readings)
                if rec["accepted"] and rec["status"] != "read":
                    self._aim_partial.add((plan.page, plan.index))
            if self.dual is not None and opened and drop is None:
                # the dual scan: the row's M1 / M2 files, in step with its readings
                rec["conditions"] = self._dual_row_conditions(
                    folder, folder / rec["reader_ti3"] if rec["reader_ti3"] else None)
                rec["dual_spot_results"] = [
                    {k: ev.get(k) for k in ("ok", "why", "uv_triggers", "volts")}
                    for ev in self._events(reader) if ev.get("event") == "dual_pass_result"]
                if rec["accepted"] and rec["conditions"] is None and rec["status"] == "read":
                    rec.update(status="failed", why=NOT_WRITTEN if self._dual_not_written(
                        reader) else "dual_conditions_missing")
                    self._aim_partial.add((plan.page, plan.index))
                    self._progress(event="row_end", row=plan.index + 1, status="failed",
                                   loc=None, why=rec["why"])
            self.diag.write_json(f"{self._block['folder']}/{name}{ms.ROW_RECORD_SUFFIX}", rec)
            self._write_readings(folder, name, readings + rec["failed"])
            self._settled(judging)
            self._block["data"].setdefault("rows", []).append(
                {k: rec[k] for k in ("page", "row", "attempt", "status", "why", "reader_ti3")}
                | {"read": len(rec["accepted"]), "failed": len(rec["failed"]),
                   # the analysis script's row keys (analyse_session_050.py)
                   "kind": plan.kind, "notes": []})
            self._block["data"]["spot_readings"] = (
                self._block["data"].get("spot_readings", 0) + len(readings))
        return rec

    # ---- round B: a strip row (tester 0.6.0 part C's E2/E3 row, scan.run_row) --------------
    def _strip_white(self, folder: Path) -> None:
        """The strip white (tester C1's first half): the helper's table-scan mode calibrates on
        the tile the instrument is on; nothing is sent to the table."""
        if self._scan_factory is None:
            raise StageFailed("strip_reading_not_available")
        try:
            scan = self._new_scan(folder / "strip")
        except (OSError, ValueError, rd.ReaderFailed) as exc:
            raise StageFailed("reader_could_not_start", error=type(exc).__name__) from None
        self.readers_started += 1
        self._open_readers.append(scan)
        try:
            ev = scan.opened(timeout=sp.OPEN_TIMEOUT_S)
            if not self._right_instrument(ev.get("model")):
                raise StageFailed("wrong_instrument", model=ev.get("model"))
            scan.calibrate(self._cal_place_ok)
            if self.dual is not None:
                # the dual row: the strip white's tile read with the UV LED as well (recorded:
                # 10 dark + 5 UV-LED readings at the strip integration, the volts), kept
                dev = getattr(scan, "dual_calibration", None)
                self.dual_calibrations.pop("strip", None)
                if not dev or not dev.get("ok"):
                    raise StageFailed("dual_calibration_failed",
                                      why=str((dev or {}).get("why") or "no_dual_calibration"))
                self.dual_calibrations["strip"] = dev
                self.diag.log("STEP", "the strip white's dual calibration is made and kept: "
                                      + json.dumps(dev))
        except rd.ReaderFailed as exc:
            raise StageFailed("strip_calibration_failed", log_reason=str(exc)) from None
        finally:
            self._close_reader(scan)

    def _start_scan(self, folder: Path):
        """The checks of every reader (helper, exactly one i1Pro 2, the consent), then the
        helper's table-scan reader. A generator."""
        if not self._press_join():
            raise StageFailed(BUTTON_WAIT_HOLDS)
        why = self._helper_check()
        if why:
            raise StageFailed(why)
        chk = self._instrument_check()
        self.diag.log("INST", f"instrument check before the strip reader: {chk.state} "
                              + json.dumps(chk.detail))
        if chk.state != "ok":
            raise StageFailed(f"instrument_{chk.state}", **chk.detail)
        if not self.reader_consent:
            ans = yield Ask(Confirm.READER_CONSENT, {"facts": self._consent_facts()})
            if ans != "yes":
                raise PersonStopped("reader_not_started")
            self.reader_consent = True
        # final fix round, M-1: the strip moves once the reader is open
        yield from self._hands_off(self._gen_step or "read_row")
        self._check_other_program()
        if self._scan_factory is None:
            raise StageFailed("strip_reading_not_available")
        try:
            scan = self._new_scan(folder)
        except (OSError, ValueError, rd.ReaderFailed) as exc:
            raise StageFailed("reader_could_not_start", error=type(exc).__name__) from None
        self.readers_started += 1
        self._open_readers.append(scan)
        return scan

    # ---- the i1Pro 2 dual scan on the table (2026-11-18, a first try) ----------------------
    def _new_scan(self, folder: Path):
        """A table-scan reader; with the dual scan its helper is told --i1io-table-dual."""
        if self.dual is None:
            return self._scan_factory(folder, self.diag.log)
        return self._scan_factory(folder, self.diag.log, extra_args=self.dual.scan_args)

    def _dual_spot_args(self, folder: Path, place: "str | None") -> "list[str]":
        """A patch-by-patch reader's dual arguments: the hand dual scan's, the white of the
        tile the calibration is made on, --dual-table, and the row folder's conditions, which
        is made here (as by hand, measure_manager): the helper never makes it, and without it
        its first write of M1 / M2 fails and no patch of the row can have them."""
        cdir = Path(folder) / "conditions"
        try:
            cdir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            self.diag.log("DATA", "dual scan: the folder for M1 and M2 could not be made "
                                  f"({type(exc).__name__})")
        return self.dual.spot_args(cdir, dl.white_for_place(place))

    def _dual_not_written(self, reader) -> bool:
        """The reading program said it could not write its record of M1 / M2 (its event
        "conditions", active false, why "write"): it writes none for the rest of its run."""
        return any(ev.get("event") == "conditions" and ev.get("active") is False
                   and ev.get("why") == "write" for ev in self._events(reader))

    @staticmethod
    def _dual_event(reader, name: str) -> "dict | None":
        """The reader's LAST event of that name (its helper's own words), or None."""
        for ev in reversed(TableJob._events(reader)):
            if ev.get("event") == name:
                return ev
        return None

    def _dual_row_conditions(self, folder: Path, ti3: "Path | None") -> "dict | None":
        """The M1 / M2 files the patch-by-patch reader wrote for its row file (in step with
        its readings), as names relative to the row folder; None when either is missing."""
        if ti3 is None or not Path(ti3).is_file():
            return None
        out = {}
        for cond in dl.CONDITIONS:
            f = _working_condition_file(ti3, cond, in_step=True)
            if f is None:
                return None
            out[cond] = Path(f).relative_to(Path(folder)).as_posix()
        return out

    def _note_c4(self, name: str, plan, value) -> None:
        """A c4 answer outside the ones known until 4.3.123 (scan.C4_KNOWN): said in plain words
        in the session log and (through the progress signal) the app log, once per session and
        value. Nothing depends on it; never raises."""
        if not sc.c4_unusual(value) or value in self._c4_noted:
            return
        self._c4_noted.add(value)
        note = (f"the table answered its question before the strip (c4) with {value:02X}; "
                f"the answers known until 4.3.123 were {sc.C4_KNOWN[0]:02X} to "
                f"{sc.C4_KNOWN[1]:02X}. "
                + ("It could mean that the table has no value, so this pass stops before anything "
                   "moves." if value in sc.C4_NO_VALUE else
                   "What it means is not known and nothing depends on it, so the pass goes on."))
        self.diag.log("DATA", f"{name}: {note} (Said once per session and value.)")
        self._progress(event="c4_answer", row=plan.index + 1, value=f"{value:02X}", note=note)

    def _note_row_speed(self, plan) -> None:
        """4.3.54 (review M2): what this read row contributes to the measurement's mark."""
        if plan.kind != "strip" or self.dual is not None or getattr(plan, "scan", None) is None:
            return
        self.row_speed_marks[(self.page, plan.index)] = _row_speed_of(plan.scan)

    def _taken_over_row_speed_marks(self) -> "list[tuple[float, bool]]":
        """4.3.54 release (the verification's MUST): the marks of the rows of TAKEN-OVER sittings
        (self._earlier_dirs, adopt_earlier) that the saved measurement still uses, from their row
        records ("row_speed", written by _strip_attempt). A record is used when it still owns at
        least one patch after every later record (sessions oldest first, as ms.assemble takes
        them); rows of this sitting are row_speed_marks. A record without "row_speed" (a dual
        row, a row read patch by patch, a sitting of 4.3.53) adds nothing."""
        if not self._earlier_dirs or self.run is None:
            return []
        try:
            records = ms.row_records(self._session_dirs())
        except Exception:      # noqa: BLE001 - no records readable: nothing to add
            return []
        n_earlier = len(self._earlier_dirs)
        owner: "dict[str, int]" = {}
        for i, (_f, rec) in enumerate(records):
            if rec.get("status") != "read":
                continue
            for a in rec.get("accepted") or []:
                if a.get("loc"):
                    owner[a["loc"]] = i
        used = set(owner.values())
        out = []
        for i, (_f, rec) in enumerate(records):
            rs = rec.get("row_speed")
            if i in used and rec.get("_session", n_earlier) < n_earlier and rs:
                out.append((float(rs[0]), bool(rs[1])))
        return out

    def row_speed_mark(self) -> "str | None":
        """The header mark of this sitting, or None when every strip row was read at factor
        1.00 (4.3.53's own speeds): "factor F: N of M rows faster than the safe border".
        Counted over the rows whose readings the measurement USES (the accepted strip rows of
        this sitting, row_speed_marks, written only when a row is read): F = every factor other
        than 1.00 at which an accepted row was read, M = the accepted strip rows, N = those of
        them read with a border narrower than the safe one. A row refused at the factor's speed
        and read again at ChromIQ's own (_own_speed_plan) counts at 1.00, because its values
        come from that reading; so a sitting whose fast rows were all refused and read again at
        1.00 carries no mark, and one with ANY accepted row read at another factor does. The
        rows of a sitting this one took over (adopt_earlier) count the same way, from their row
        records (_taken_over_row_speed_marks)."""
        marks = list(self.row_speed_marks.values()) + (
            self._taken_over_row_speed_marks() if getattr(self, "_earlier_dirs", None) else [])
        factors = sorted({f for f, _fast in marks if abs(f - 1.0) > 1e-9})
        if not factors:
            return None
        fast = sum(1 for _f, is_fast in marks if is_fast)
        return (f"factor {', '.join(f'{f:.2f}' for f in factors)}: {fast} of {len(marks)} "
                "rows faster than the safe border")

    def _stamp_row_speed(self, path) -> None:
        """4.3.54 (review M2): the row-speed mark into a file the job writes, together with the
        marks of the measurement it continues (never dropped). Never raises."""
        try:
            from workflow.ti3_provenance import stamp_row_speed
            base = self._base()
            stamp_row_speed(path, self.row_speed_mark(), [base] if base else [])
        except Exception:      # noqa: BLE001
            pass

    def _own_speed_plan(self, plan, rec) -> "tuple[object, str | None]":
        """``(plan, the detailed log's line or None)``. The line is returned, not written: the
        caller writes it only when the row is really read again at that speed (2026-11-30: a
        row the automatic patch try takes is not "read again at ChromIQ's own speed").
        4.3.54 (review M1, S2, "Row speed"): a strip row the table ran at another speed than
        was sent, or refused at a speed other than ChromIQ's own, is read again (when the person
        reads it again) at ChromIQ's own speed for its patches, factor 1.00, never again at the
        factor's; the detailed table log says so. Anything else: the plan as it was.
        4.3.54 release integration (the two branches together): a row the ROW PLACEMENT CHECK
        (or the row identity check, PLACE_REASONS) refused that was read at a factor other than 1.00 takes the same
        way, so the person's fast setting cannot refuse the same row again and again at the same
        speed; a row read at 1.00 (or already re-planned at 1.00) and refused by the check keeps
        the check's own path unchanged (the same plan, read again as the person answers)."""
        if plan.kind != "strip" or self.dual is not None or rec.get("why") not in (
                "strip_speed_not_as_sent", "strip_move_refused_by_the_table",
                *PLACE_REASONS):
            return plan, None
        note = getattr(getattr(plan, "scan", None), "speed_note", None) or {}
        if rec["why"] == "strip_move_refused_by_the_table" and not note:
            return plan, None               # ChromIQ's own speed was refused: nothing to change
        if rec["why"] in PLACE_REASONS and (
                not note or note.get("refused")
                or abs(float(note.get("factor", 1.0)) - 1.0) <= 1e-9):
            return plan, None               # read at ChromIQ's own speed: the check's own path
        try:
            own = sp.plan_row(self.sheet, self.page, plan.index, self.alignment,
                              self._table.front_y, cap_y=self._cap(), kind="strip",
                              only_locs=self.only_locs, speed_factor=1.0)
        except Exception as exc:      # noqa: BLE001 - the plan as it was; the log says why
            self.diag.log("DATA", f"row {plan.index + 1}: no plan at ChromIQ's own speed: {exc}")
            return plan, None
        line = (f"row {plan.index + 1}: {rec['why']}; it is read again at ChromIQ's own speed "
                f"{own.scan.speed} mm/s (factor 1.00), not at {plan.scan.speed} mm/s")
        own.scan.speed_note = {"factor": 1.0, "base_speed": own.scan.speed,
                               "wanted": own.scan.speed, "speed": own.scan.speed,
                               "rule_edge_mm": None, "edge_mm": None, "lowered": False,
                               "raised": False,
                               "refused": f"{rec['why']} at {plan.scan.speed} mm/s"}
        return own, line

    # ---- 2026-11-29 (option C of the wavelength study): one wavelength scale on the table ----
    def _wavelength_of(self, reader, wait_s: float) -> "dict | None":
        """The reader's newest "wavelength" event (its helper's own report of the scale its
        filters use), waiting at most *wait_s*; None when it has said none."""
        fn = getattr(reader, "wavelength", None)
        if callable(fn):
            try:
                return fn(wait_s)
            except Exception:      # noqa: BLE001 - not reported: not refused for it
                return None
        for ev in reversed(self._events(reader)):
            if ev.get("event") == "wavelength":
                return ev
        return None

    def _wavelength_decided(self, plan, rec: dict, decision: str, ev: "dict | None",
                            **extra) -> None:
        """One decision: the row's record, the session log and (the window's) app log."""
        ev = ev or {}
        d = {"decision": decision, "source": ev.get("source"), "offset_nm": ev.get("offset_nm"),
             "restore": ev.get("restore"), "when": ev.get("when"), **extra}
        rec["wavelength"] = d
        self.wavelength_checks.append({"page": plan.page + 1, "row": plan.index + 1, **d})
        self.diag.log("DATA", f"row {plan.index + 1}: wavelength scale "
                              + json.dumps({k: v for k, v in d.items() if v is not None}))
        self._progress(event="wavelength_check", row=plan.index + 1,
                       **{k: v for k, v in d.items() if v is not None})

    def _refused_for_wavelength(self, plan, rec: dict, reason: str, ev: "dict | None",
                                **extra) -> None:
        """A row refused for its wavelength scale (nothing has moved for it): the first time a
        calibration is due (the existing calibration at home, a new LED fit); after a NEW
        calibration made for it, none (it would end the same way) and the row says so."""
        cal_t = (self.calibration or {}).get("t")
        again = self._wl_refused_at is not None and self._wl_refused_at != (cal_t,)
        if again:
            self._wavelength_decided(plan, rec, "refused_again", ev, reason=reason, **extra)
            raise _RowFailed(WL_AGAIN, "")
        self._wl_refused_at = (cal_t,)
        self.calibration_due = True
        self._wavelength_decided(plan, rec, "refused_calibrate_again", ev, reason=reason,
                                 **extra)
        raise _RowFailed(reason, "")

    def _check_row_wavelength(self, reader, plan, rec: dict, wait_s: float = 0.0) -> None:
        """Before anything of the row moves: a row whose reader reads with the i1Pro 2's
        FACTORY wavelength scale (its calibration could not be restored) is refused. Never
        refused for anything else, and never when the reader said nothing about it."""
        if not self.instrument.wavelength_check:      # (it has no wavelength calibration)
            return
        ev = self._wavelength_of(reader, wait_s)
        if ev is None:
            self._wavelength_decided(plan, rec, "not_reported", None)
            return
        if str(ev.get("source") or "") == "factory":
            self._refused_for_wavelength(plan, rec, WL_FACTORY, ev)
        self._wavelength_decided(plan, rec, "ok", ev)

    def _wavelength_settled(self) -> None:
        """Every wavelength check of this row passed (the reader's scale, and with the dual
        scan the kept tile's): a calibration put it right, so the next refusal is a first one
        again. Called only after the LAST of them, never between (a tile refused after a scale
        that passed must still count as the second refusal)."""
        self._wl_refused_at = None

    def _dual_tile_refused(self, plan, rec: dict, restore: "str | None", detail: str) -> None:
        """A dual row whose reader did not take up the dual tile kept for this white: nothing
        is moved, a new calibration first. For another wavelength scale its own words
        (:data:`DUAL_TILE_WL`), with the loop guard above; any other reason as before."""
        if str(restore or "") in DUAL_TILE_WL_WORDS:
            self._refused_for_wavelength(plan, rec, DUAL_TILE_WL, rec.get("wl_event"),
                                         tile=str(restore), tile_detail=detail or None)
        self.calibration_due = True
        raise _RowFailed("dual_calibration_not_kept", "")

    def _strip_attempt(self, plan: "sp.RowPlan", attempt: int):
        """One strip row: the first-visit rule for the way to its start and the run, the front
        rows' two spot moves to the row's ends (tester fix 2), the table-scan reader, then
        tester 0.6.0's scan.run_row (byte for byte its lines), the stream cut by position.
        A pending scan move or a doubt ends the table part (nothing more is sent); a clean
        failure (before the scan move, or a stream that cannot be cut) fails the row."""
        d = self._table
        scan_plan = plan.scan
        self._row_seq += 1
        name = plan.name if attempt == 1 else f"{plan.name}_again{attempt - 1}"
        folder = self.diag.folder / self._block["folder"]
        folder.mkdir(parents=True, exist_ok=True)
        rec = {"seq": self._row_seq, "page": plan.page + 1, "row": plan.index + 1,
               "attempt": attempt, "kind": "strip", "name": name, "status": "started",
               "why": "", "reader_ti3": None, "accepted": [], "failed": [],
               "patches": len(plan.patches), "speed": scan_plan.speed,
               "readings_planned": scan_plan.N, "first_try": True,
               "white_scale": list(self.white_scale) if self.white_scale else None}
        self._decide_white_by_a_row()
        if attempt > 1:
            _edge, _note = scan_plan.edge_mm, getattr(scan_plan, "speed_note", None)
            scan_plan = sc.plan_row(name, scan_plan.start, scan_plan.end, scan_plan.speed,
                                    [sc.Patch(q.sample_id, q.loc, q.xy, q.along_mm, q.half_mm)
                                     for q in scan_plan.patches], reading_s=scan_plan.reading_s,
                                    extra_s=self.instrument.row_extra_s)
            scan_plan.edge_mm = _edge          # 4.3.54: the same border at a read again
            if _note is not None:
                scan_plan.speed_note = _note
        else:
            scan_plan.name = name
        # 4.3.54 ("Row speed"): the factor, the planned speed and the border of every strip row,
        # in the detailed table log and in the app log
        _sl = sp.speed_log_line(scan_plan)
        rec["speed_line"] = _sl
        # 4.3.54 release (the verification's MUST): the row's share of the measurement's mark,
        # so a later sitting that takes this one over can count it (_taken_over_row_speed_marks)
        rec["row_speed"] = list(_row_speed_of(scan_plan))
        self.diag.log("DATA", f"row {plan.index + 1}: {_sl}")
        # (the app log line is the window's, from the strip_move event: this package uses the
        # standard library only)
        self._speed_fields = {"speed_line": _sl,
                              "factor": round(float(self.row_speed_factor), 2),
                              "edge_mm": round(sc.plan_edge_mm(scan_plan), 2)}
        scan = None
        drop: "str | None" = None          # the row identity check, as in _row_attempt
        judging: "Path | None" = None
        self._progress(event="row_start", row=plan.index + 1, kind="strip",
                       locs=[p.loc for p in plan.patches])
        self._strip_move_confirmed = False
        try:
            if d.arm_free or d.position_now is None:
                # the free arm (right after the aims) has no fresh reading of where it stands:
                # read it first, so the first-visit rule judges the real way to the row start
                # (scan.run_row then reads it again, twice while free: its stillness check)
                self._step("row_where", 1, 0)
                d.position()
            a0 = d.position_now
            ok = yield from self._confirm_new_part(a0, scan_plan.start, scan_plan.end,
                                                   what=f"row {plan.index + 1}")
            if not ok:
                raise PersonStopped("first_visit_declined")
            scan = yield from self._start_scan(folder)
            try:
                ev = scan.opened(timeout=sp.OPEN_TIMEOUT_S)
            except rd.ReaderFailed as exc:
                raise _RowFailed("strip_reader_did_not_open", "") from exc
            if not self._right_instrument(ev.get("model")):
                raise _RowFailed("wrong_instrument", "")
            # 2026-11-29: never with the instrument's factory wavelength scale (nothing moved)
            if self.instrument.wavelength_check:
                self._check_row_wavelength(scan, plan, rec, WL_EVENT_WAIT_S)
                self._wavelength_settled()
            self._soft_stop()
            if self._pause_stop:
                self._pause_stop = False
                raise PersonStopped("stopped_before_the_strip")
            beyond = self._row_ends_beyond(scan_plan.start, scan_plan.end)
            rec["row_ends_beyond_known_ground"] = beyond
            if beyond:
                # 4.3.53 (the owner, 2026-11-20: care for the first time only): until 4.3.52
                # every front-zone row (Y beyond 2723) got these two moves, every sitting. Now
                # only a row whose start or end lies beyond the ground THIS table is known to
                # reach (self._row_ends_beyond: the side reached by the vendor's own targets
                # or this table's readings, the front this sitting confirmed) is first driven
                # to by a spot move to each end, each arrival checked; the arrivals are learned
                # and stored (reach record), so the next row and the next sitting skip it
                self.diag.log("DATA", f"row {plan.index + 1}: its "
                                      + " and ".join(beyond) + " lie beyond the ground this "
                                      "table is known to reach: both row ends are driven to "
                                      "first, once (then remembered for this table)")
                self._step("row_ends", 9, 2)     # +2: S-7, each arrival read again once
                a = d.position()
                if d.arm_free:
                    self._still(a)
                try:
                    yield from self._to_the_row_ends(plan, scan_plan.start, scan_plan.end)
                except _ArrivedBeside as exc:
                    raise _RowFailed(exc.reason, "") from None
                rec["front_row_ends_confirmed"] = True
                rec["row_ends_confirmed"] = True
            if self._hands_off_due:
                # final fix round, M-1 (never expected: every question of this row is asked
                # before the reader opens, and GO follows it there); no GO is asked with the
                # strip reader open, the row fails cleanly before anything moves
                raise _RowFailed("strip_move_refused_here", "")
            self._step("row", 12, 2)
            self._progress(event="strip_move", row=plan.index + 1, speed=scan_plan.speed,
                           **getattr(self, "_speed_fields", {}))
            guard = self._latency_guard() if self._latency_guard is not None else None
            if guard is not None:
                guard.__enter__()
            trial = self.instrument.rows_on_trial
            was = d.position_now
            if trial:
                self._rows_before = self._reach_store.rows_state(self.instrument.key)
                self._rows_told = False
            try:
                res = sc.run_row(d, scan, scan_plan, d.log, str(folder),
                                 confirm_move=lambda a, b, e=scan_plan.end: (
                                     self._seg_visited(a, b) and self._seg_visited(b, e)),
                                 may_go_on=self._before_the_scan,
                                 before_move=self._before_the_trial_move if trial else None)
                if trial:
                    self._after_the_trial_move(res)
            except Stopped:
                if trial:                # (before the scan move was sent: nothing waits)
                    self._after_the_trial_move(None)
                raise
            finally:
                if guard is not None:
                    try:
                        guard.__exit__(None, None, None)
                    except Exception:      # noqa: BLE001 - never the job's concern
                        pass
            self._note_c4(name, plan, res.c4)
            files = sc.save_row(str(folder), res)
            rec["scan"] = {"kind": res.kind, "why": res.why, "notes": res.notes,
                           "files": files, "c4": res.c4, "a3": res.a3}
            # 4.3.57 (item 23): the table's speed answer (a3) and its verdict, in the session
            # log and (through the progress signal) the app log
            for note in res.notes:
                if note.startswith("a3 speed answer"):
                    self.diag.log("DATA", f"{name}: {note}")
                    self._progress(event="speed_answer", row=plan.index + 1,
                                   a3=list(res.a3) if res.a3 else None,
                                   sent=[scan_plan.A, scan_plan.T, scan_plan.speed], note=note)
            if trial and res.kind != "done":
                self._report_the_trial_row(plan, scan_plan, res, folder, attempt, was, None, None)
            if res.kind == "pending":
                raise Doubt("a scan move may be pending", sc.PENDING_TEXT)
            if res.kind == "after_doubt":
                raise Doubt(res.why)
            if res.kind != "done":
                raise _RowFailed(_strip_clean_id(res.why), "")
            self.driven.append((scan_plan.start, scan_plan.end))
            # run_row read the arm at the row start and at the row end, each within the
            # arrival tolerance (a doubt otherwise)
            self._arrived_at(scan_plan.start)
            self._arrived_at(scan_plan.end)
            self._strip_move_confirmed = True      # item 80b: only what follows is the data's
            # 4.3.53: both ends are places this table's motors brought the opening to
            self._learn_strip_ends(res, scan_plan)
            judging = self._judging(folder, name)
            if trial:
                dark = self._dark_unsure(res.fired)
                if dark:
                    self._report_the_trial_row(plan, scan_plan, res, folder, attempt, was,
                                               {"why_not": "strip_dark_unsure", "timing": dark},
                                               None)
                    raise _RowFailed("strip_dark_unsure", "")
                cut, rec["row_place"] = self._place_the_trial_row(scan_plan, res, folder)
                self._report_the_trial_row(plan, scan_plan, res, folder, attempt, was,
                                           rec["row_place"], cut.info.get("placement"))
            else:
                cut = stp.cut_row(scan_plan, str(folder), res.fired,
                                  uniform_row=self._uniform_row(scan_plan))
            stp.save_cut_info(str(folder), name, cut)
            rec["cut"] = {"ok": cut.ok, "reason": cut.reason,
                          "readings_per_patch": cut.info.get("readings_per_patch"),
                          "recogniser": cut.info.get("recogniser")}
            self._placement_record(rec, plan, cut.info.get("placement"))
            if not cut.ok:
                raise _RowFailed(cut.reason, str(cut.info.get("loc") or ""))
            # THE ROW IDENTITY CHECK, before anything of the row is written
            drop = idn.REASON_STRIP
            verdict = self._judge_row(plan, rec, [{"loc": loc, "xyz": x}
                                                  for _sid, loc, _v, x in cut.patches])
            if verdict == "shifted":
                raise _RowFailed(idn.REASON_STRIP, "")
            if verdict == "beside":
                drop = idn.REASON_PAGE
                raise _RowFailed(idn.REASON_PAGE, "")
            if verdict == "ask":
                drop = idn.REASON_ENDED
                self._close_reader(scan)         # no reader waits while the person looks
                scan = None
                aside = _set_aside([folder / f"{name}.cut.ti3"], (), self.diag.log)
                self._asked_about(judging, plan)
                yield from self._ask_row_identity(plan, rec)
                _bring_back(aside)
            drop = None
            row_file = f"{name}.strip{stp.ROW_FILE_SUFFIX}"
            stp.write_row_file(str(folder / row_file), cut, self.options_report.options,
                               **({"instrument": self.instrument_model,
                                   "standard": self.instrument.standard} if trial else {}))
            rec["reader_ti3"] = row_file
            rec["accepted"] = stp.accepted_entries(cut, row_file)
            for a in rec["accepted"]:
                self._progress(event="patch_read", row=plan.index + 1, loc=a["loc"],
                               xyz=list(a["xyz"]))
            rec["status"] = "read"
            self._progress(event="row_end", row=plan.index + 1, status="read")
        except _RowFailed as f:
            self._progress(event="row_end", row=plan.index + 1, status="failed", loc=f.loc,
                           why=f.reason)
            rec.update(status="failed", why=f.reason, failed_loc=f.loc or None)
        except PersonStopped as exc:
            rec.update(status="stopped", why=exc.reason)
            raise
        except BaseException as exc:      # noqa: BLE001 - recorded, then the step ends
            rec.update(status="stopped" if not isinstance(exc, StageFailed) else "failed",
                       why=getattr(exc, "reason", type(exc).__name__))
            raise
        finally:
            if scan is not None:
                self._close_reader(scan)
            if drop is not None:
                self._drop_row(plan, rec, drop, folder)
            self.diag.write_json(f"{self._block['folder']}/{name}{ms.ROW_RECORD_SUFFIX}", rec)
            self._settled(judging)
            self._block["data"].setdefault("rows", []).append(
                {k: rec[k] for k in ("page", "row", "attempt", "status", "why", "reader_ti3")}
                | {"read": len(rec["accepted"]), "failed": 0, "kind": "strip",
                   "notes": (rec.get("scan") or {}).get("notes", [])})
        return rec

    def _dual_strip_attempt(self, plan: "sp.RowPlan", attempt: int):
        """One DUAL row (the i1Pro 2 dual scan on the table, 2026-11-18, a first try): the
        strip row's own checks and lamp pass at 132 (scan.run_row, byte for byte its lines but
        the speed), then straight back with the UV LED (scan.run_row(uv_pass=True): the zero
        m0, c4, d1 210, p0, the same one path to the fire), both passes cut by position, M1 / M2
        worked out by the helper (which proves the UV pass belongs to this row). A pending move
        or a doubt in either pass ends the table part as for a strip row; a clean failure, a cut
        that cannot be made or a UV pass that does not belong fails the row (offered again as
        a row or patch by patch). Every reading of both passes stays in the session folder."""
        d = self._table
        lamp = plan.scan
        self._row_seq += 1
        name = plan.name if attempt == 1 else f"{plan.name}_again{attempt - 1}"
        folder = self.diag.folder / self._block["folder"]
        folder.mkdir(parents=True, exist_ok=True)
        rec = {"seq": self._row_seq, "page": plan.page + 1, "row": plan.index + 1,
               "attempt": attempt, "kind": "strip", "dual": True, "name": name,
               "status": "started", "why": "", "reader_ti3": None, "accepted": [],
               "failed": [], "patches": len(plan.patches), "speed": lamp.speed,
               "readings_planned": lamp.N, "first_try": True, "not_tried_on_a_real_table": True,
               "white_scale": list(self.white_scale) if self.white_scale else None}
        self._decide_white_by_a_row()
        lamp = sc.plan_row(name, lamp.start, lamp.end, lamp.speed,
                           [sc.Patch(q.sample_id, q.loc, q.xy, q.along_mm, q.half_mm)
                            for q in lamp.patches], lamp.aperture_mm, dual=True)
        uv = sp.uv_pass_of(lamp)
        scan = None
        drop: "str | None" = None          # the row identity check, as in _row_attempt
        judging: "Path | None" = None
        results: dict = {}
        self._progress(event="row_start", row=plan.index + 1, kind="strip",
                       locs=[p.loc for p in plan.patches], dual=True)
        self._strip_move_confirmed = False
        self._strip_readings_missing = False
        try:
            if d.arm_free or d.position_now is None:
                self._step("row_where", 1, 0)
                d.position()
            a0 = d.position_now
            ok = yield from self._confirm_new_part(a0, lamp.start, lamp.end,
                                                   what=f"row {plan.index + 1}")
            if not ok:
                raise PersonStopped("first_visit_declined")
            scan = yield from self._start_scan(folder)
            try:
                ev = scan.opened(timeout=sp.OPEN_TIMEOUT_S)
            except rd.ReaderFailed as exc:
                raise _RowFailed("strip_reader_did_not_open", "") from exc
            if not _is_i1pro2(ev.get("model")):
                raise _RowFailed("wrong_instrument", "")
            state = scan.dual_state()
            rec["dual_state"] = state
            # 2026-11-29: never with the instrument's factory wavelength scale (nothing moved;
            # the helper reports the scale before tdual_state, so nothing is waited for here)
            self._check_row_wavelength(scan, plan, rec, WL_EVENT_WAIT_S)
            rec["wl_event"] = self._wavelength_of(scan, 0.0)
            if not state.get("on"):
                # this instrument cannot do the dual scan (no UV LED, no factory tables)
                raise _RowFailed(str(state.get("why") or "dual_not_available"), "")
            if state.get("tile") != "kept":
                # no dual tile kept for this white: nothing is moved; a new calibration first
                # (2026-11-29, item 49: a tile of another wavelength scale has its own words)
                self._dual_tile_refused(plan, rec, state.get("restore"),
                                        str(state.get("restore_detail") or ""))
            self._wavelength_settled()
            self._soft_stop()
            if self._pause_stop:
                self._pause_stop = False
                raise PersonStopped("stopped_before_the_strip")
            beyond = self._row_ends_beyond(lamp.start, lamp.end)
            rec["row_ends_beyond_known_ground"] = beyond
            if beyond:
                # 4.3.53: as for a strip row, only beyond the ground this table is known to
                # reach, once (then learned and stored)
                self.diag.log("DATA", f"row {plan.index + 1}: its "
                                      + " and ".join(beyond) + " lie beyond the ground this "
                                      "table is known to reach: both row ends are driven to "
                                      "first, once (then remembered for this table)")
                self._step("row_ends", 9, 2)
                a = d.position()
                if d.arm_free:
                    self._still(a)
                try:
                    yield from self._to_the_row_ends(plan, lamp.start, lamp.end)
                except _ArrivedBeside as exc:
                    # 4.3.47 fix2, as for a strip row: beside the target by at most 1 mm, read
                    # twice: the row fails cleanly and may be read again
                    raise _RowFailed(exc.reason, "") from None
                rec["front_row_ends_confirmed"] = True
                rec["row_ends_confirmed"] = True
            if self._hands_off_due:
                raise _RowFailed("strip_move_refused_here", "")
            for which, pplan in (("lamp", lamp), ("uv", uv)):
                if which == "uv":
                    # between the two passes: a stop or a problem reported during the lamp
                    # pass is honoured here, before the UV pass's first line
                    self._soft_stop()
                    if self._pause_stop:
                        self._pause_stop = False
                        raise PersonStopped("stopped_before_the_uv_pass")
                    self._step("row_uv", *cp.DUAL_UV_PASS)
                    # 4.3.47 MUST-1: the UV pass's zero-length m0 and its scan move are judged
                    # from the lamp pass's last reading only when no question was answered
                    # (and the arm not let go) since it; otherwise the arm is read once more
                    # first (the recorded ;p025), and a held arm that moved by more than the
                    # arrival tolerance stops the step before anything moves
                    if d.position_now is not None:
                        self._read_again_if_asked(d.position_now, f"row {plan.index + 1}'s "
                                                  "UV pass")
                else:
                    self._step("row", 12, 2)
                self._progress(event="strip_move", row=plan.index + 1, speed=pplan.speed,
                               dual_pass=which)
                guard = self._latency_guard() if self._latency_guard is not None else None
                if guard is not None:
                    guard.__enter__()
                d.dual_phase = which
                try:
                    res = sc.run_row(
                        d, dl.DualPass(scan, which), pplan, d.log, str(folder),
                        confirm_move=(lambda a, b, e=lamp.end: (self._seg_visited(a, b)
                                                                and self._seg_visited(b, e))),
                        uv_pass=(which == "uv"),
                        may_go_on=lambda w=which: self._before_the_scan(w))
                finally:
                    d.dual_phase = None
                    if guard is not None:
                        try:
                            guard.__exit__(None, None, None)
                        except Exception:      # noqa: BLE001 - never the job's concern
                            pass
                self._note_c4(pplan.name, plan, res.c4)
                files = sc.save_row(str(folder), res) if which == "lamp" else \
                    _save_pass(str(folder), res)
                results[which] = res
                if res.kind == "done":
                    # 4.3.53: the pass's ends are places this table's motors reached
                    self._learn_strip_ends(res, pplan)
                rec.setdefault("scan", {})[which] = {
                    "kind": res.kind, "why": res.why, "notes": res.notes, "files": files,
                    "c4": res.c4, "a3": res.a3, "start_read": res.start_read,
                    "at_start": res.at_start, "end_xy": res.end_xy,
                    "fired": {k: (res.fired or {}).get(k) for k in
                              ("ok", "got", "lit_sent", "dark_sent", "ms_lit_trig", "pass",
                               "volts")}}
                if res.kind == "pending":
                    raise Doubt("a scan move may be pending", sc.PENDING_TEXT)
                if res.kind == "after_doubt":
                    raise Doubt(res.why)
                if res.kind != "done":
                    cid = _strip_clean_id(res.why)
                    if which == "uv" and cid != "arrived_beside_the_target":
                        cid = "uv_pass_failed_clean"
                    raise _RowFailed(cid, "")
                self.driven.append((pplan.start, pplan.end))
                self._arrived_at(pplan.start)
                self._arrived_at(pplan.end)
            # item 80b: both passes ran, every arrival confirmed: only what follows is the data's
            self._strip_move_confirmed = True
            # both passes ran: cut both by position, then the helper's M1 / M2
            self._strip_readings_missing = not all(
                (folder / f"{q.name}.spec.csv").is_file() for q in (lamp, uv))
            try:
                wl, lrows = sc.read_spec_csv(str(folder / f"{lamp.name}.spec.csv"))
                _wl2, urows = sc.read_spec_csv(str(folder / f"{uv.name}.spec.csv"))
            except (OSError, ValueError):
                raise _RowFailed("strip_readings_unreadable", "") from None
            judging = self._judging(folder, name)
            cut = dl.cut_dual(lamp, uv, lrows, urows, wavelengths=wl,
                              uniform_row=self._uniform_row(lamp))
            cut.wavelengths = list(wl)
            # SHOULD-2 (table safety review, 2026-11-19): the UV pass's timing against the
            # chart's patches; both passes' best-fitting motion starts go into the record so
            # that a real run tells the true values
            timing = dl.uv_timing_fit(lamp, uv, lrows, urows, wl)
            cut.info["uv_timing"] = timing
            _write_json(folder / f"{name}.dual_cut.json",
                        {"ok": cut.ok, "reason": cut.reason, "info": cut.info})
            rec["cut"] = {"ok": cut.ok, "reason": cut.reason,
                          "lamp_readings_per_patch": cut.info.get("lamp_readings_per_patch"),
                          "uv_readings_per_patch": cut.info.get("uv_readings_per_patch")}
            rec["uv_timing"] = timing
            self._placement_record(rec, plan, cut.info.get("placement"))
            self.diag.log("DATA", f"{name}: best-fitting motion starts: UV "
                          f"{(timing.get('uv') or {}).get('best_motion_start_s')} s (assumed "
                          f"{sc.UV_MOTION_START_AFTER_TRIGGER_S} s), lamp "
                          f"{(timing.get('lamp') or {}).get('best_motion_start_s')} s (assumed "
                          f"{sc.DUAL_LAMP_MOTION_START_S} s); judged {timing.get('checked')}, "
                          f"refused {timing.get('refuse')}; lamp judged "
                          f"{timing.get('lamp_checked')}, refused {timing.get('lamp_refuse')}")
            if not cut.ok:
                raise _RowFailed(cut.reason, str(cut.info.get("loc") or ""))
            if timing.get("lamp_refuse"):
                # SHOULD-A (4.3.48 re-review): the lamp pass judged as the UV pass is
                raise _RowFailed("lamp_pass_timing_off", "")
            if timing.get("refuse"):
                raise _RowFailed("uv_pass_timing_off", "")
            xyz0 = stp._xyz(cut.lamp, cut.wavelengths)
            for q, xyz in zip(plan.patches, xyz0):
                why = sp.plausible(xyz)
                if why or not all(math.isfinite(v) for v in xyz):
                    raise _RowFailed("strip_patch_implausible", q.loc)
            # THE ROW IDENTITY CHECK (the lamp pass: the UV pass belongs to the same row and
            # starts within half a millimetre of its own plan), before any row file
            drop = idn.REASON_STRIP
            verdict = self._judge_row(plan, rec, [{"loc": q.loc, "xyz": x}
                                                  for q, x in zip(plan.patches, xyz0)])
            if verdict == "shifted":
                raise _RowFailed(idn.REASON_STRIP, "")
            if verdict == "beside":
                drop = idn.REASON_PAGE
                raise _RowFailed(idn.REASON_PAGE, "")
            # from here the row is this one's, or nobody's until the person has answered
            drop = idn.REASON_ENDED if verdict == "ask" else None
            dl.write_dual_in(str(folder / f"{name}.dual_in.txt"), cut)
            comp = scan.dual_compute(name, self.dual.scale)
            rec["dual_compute"] = {k: comp.get(k) for k in ("ok", "why", "pairing", "n",
                                                            "usable")}
            if not comp.get("ok"):
                raise _RowFailed(str(comp.get("why") or "uv_pass_missing"), "")
            try:
                m1, m2 = dl.read_dual_out(str(folder / f"{name}.dual_out.txt"),
                                          len(plan.patches), len(cut.wavelengths))
            except (OSError, ValueError):
                raise _RowFailed("record", "") from None
            if verdict == "ask":
                aside = _set_aside([folder / f"{name}.dual_in.txt",
                                    folder / f"{name}.dual_out.txt",
                                    folder / f"{name}.cut.ti3",
                                    folder / f"{uv.name}.cut.ti3"], (), self.diag.log)
                self._close_reader(scan)         # no reader waits while the person looks
                scan = None
                self._asked_about(judging, plan)
                yield from self._ask_row_identity(plan, rec)
                _bring_back(aside)
            drop = None
            white = dl.white_for_place(self.cal_place)
            kws = dl.dual_keywords(self.dual, white)
            row_file = f"{name}.strip{stp.ROW_FILE_SUFFIX}"
            c0 = dl.condition_cut(lamp, cut, cut.lamp)
            stp.write_row_file(str(folder / row_file), c0, self.options_report.options)
            dl.add_keywords(str(folder / row_file), kws)
            conds = {}
            seen: "dict[str, dict]" = {}      # 4.3.134: M1 and M2 per patch, for the preview
            for cond, vals in (("M1", m1), ("M2", m2)):
                f = f"{name}.strip.{cond}{stp.ROW_FILE_SUFFIX}"
                cx = dl.condition_cut(lamp, cut, vals)
                stp.write_row_file(str(folder / f), cx, self.options_report.options)
                for a in stp.accepted_entries(cx, f):
                    seen.setdefault(a["loc"], {})[cond] = list(a["xyz"])
                dl.add_keywords(str(folder / f), kws + [("MEASUREMENT_CONDITION", cond)])
                conds[cond] = f
            rec["reader_ti3"] = row_file
            rec["conditions"] = conds
            rec["accepted"] = stp.accepted_entries(c0, row_file)
            for a in rec["accepted"]:
                self._progress(event="patch_read", row=plan.index + 1, loc=a["loc"],
                               xyz=list(a["xyz"]), cond=seen.get(a["loc"]) or {})
            rec["status"] = "read"
            self._progress(event="row_end", row=plan.index + 1, status="read")
        except _RowFailed as f:
            # 4.3.50 (Basti's rule of 19 Nov 2026, as by hand): the lamp pass ran to its end and
            # only the second pass (UV) failed or was refused: the row keeps its lamp pass as
            # M0 only (its M1 / M2 are missing; every other row keeps its own). The row still
            # counts as failed, so the person is asked as before and may read it again
            if f.reason in PAIRING_REASONS:
                # 4.3.69 (item 77): the pair does not fit, and the lamp may be the bad pass
                self.diag.log("DATA", f"{name}: the two passes do not fit each other "
                                      f"({f.reason}); nothing of the row is kept, its lamp "
                                      "pass included")
            elif f.reason not in ("lamp_pass_timing_off", *PLACE_REASONS) and getattr(
                    results.get("lamp"), "kind", None) == "done":
                self._keep_lamp_pass(rec, plan, lamp, folder, name, f.reason)
            self._progress(event="row_end", row=plan.index + 1, status="failed", loc=f.loc,
                           why=f.reason)
            rec.update(status="failed", why=f.reason, failed_loc=f.loc or None)
        except PersonStopped as exc:
            rec.update(status="stopped", why=exc.reason)
            raise
        except BaseException as exc:      # noqa: BLE001 - recorded, then the step ends
            rec.update(status="stopped" if not isinstance(exc, StageFailed) else "failed",
                       why=getattr(exc, "reason", type(exc).__name__))
            raise
        finally:
            if scan is not None:
                self._close_reader(scan)
            if drop is not None:
                self._drop_row(plan, rec, drop, folder)
            self.diag.write_json(f"{self._block['folder']}/{name}{ms.ROW_RECORD_SUFFIX}", rec)
            self._settled(judging)
            self._block["data"].setdefault("rows", []).append(
                {k: rec[k] for k in ("page", "row", "attempt", "status", "why", "reader_ti3")}
                | {"read": len(rec["accepted"]), "failed": 0, "kind": "strip", "dual": True,
                   "m0_only": bool(rec.get("m0_only")),
                   "notes": [n for v in (rec.get("scan") or {}).values()
                             for n in v.get("notes", [])]})
        return rec

    def _uniform_row(self, plan) -> bool:
        """4.3.54 (the row placement check, review S3): True when the chart gives every patch of
        *plan* the same device values (a row of identical patches, which its own readings can
        never place). Read once from the chart; False when it cannot be read."""
        dev = getattr(self, "_device_by_loc", None)
        if dev is None:
            dev = self._device_by_loc = (ms.device_values_by_loc(self._chart_ti2)
                                         if self._chart_ti2 is not None else {})
        vals = [dev.get(q.loc) for q in plan.patches]
        return bool(vals) and None not in vals and len(set(vals)) == 1

    # ---- the row identity check (identity.py) ------------------------------------------------
    def _row_locs(self, page: int, index: int) -> "list[str]":
        try:
            return [q["loc"] for q in self.sheet["pages"][page]["strips"][index]["patches"]]
        except (KeyError, IndexError, TypeError):
            return []

    def _other_rows(self, page: int, index: int) -> "list[tuple[str, list[str]]]":
        """The rows that could lie in this one's place: its neighbours, and the same row of
        every other page (named as the logs and the question name them)."""
        out = []
        for k in (index - 1, index + 1):
            if k >= 0 and self._row_locs(page, k):
                out.append((f"row {k + 1}", self._row_locs(page, k)))
        for p in range(len(self.sheet.get("pages") or [])):
            if p != page and self._row_locs(p, index):
                out.append((f"page {p + 1}", self._row_locs(p, index)))
        return out

    def _judge_row(self, plan, rec: dict, readings) -> "str | None":
        """The row identity check on what was read of a row ([{loc, xyz}, ...], the plausible
        ones): its verdict into the row's record (scores, never a colour), one line in the
        detailed table log, and one event for the app log. "shifted" (refused), "ask" (the
        person is asked, once per page), else None. A row of a page the person has confirmed is
        never asked about again; the veto stays."""
        if plan.page in self._aims_refused:
            # safety review 81b: the page blend check refused these aims; nothing read on them is
            # judged or kept until the homing
            rec["page_blend"] = {"judged": False, "why": "the page blend check refused these aims "
                                 "before; nothing read on them is kept until the homing",
                                 "share": None, "row": None, "rows": 0, "beside": True}
            self.diag.log("DATA", f"row {plan.index + 1} of page {plan.page + 1}: read on aims "
                                  "the page blend check refused; none of it is kept")
            self._progress(event="row_page_blend", row=plan.index + 1, judged=False,
                           beside=True, share=None, what=rec["page_blend"]["why"])
            return "beside"
        xyz = {r["loc"]: r["xyz"] for r in readings
               if r.get("xyz") is not None and r.get("plausible", True)}
        expected = self.expected_lab or {}
        try:
            lab = {loc: stp.lab_d50(x) for loc, x in xyz.items()}
            others = self._other_rows(plan.page, plan.index)
        except Exception as exc:      # noqa: BLE001 - never in the place of the table's own error
            self.diag.log("DATA", "row identity: the readings could not be converted: "
                                  f"{type(exc).__name__}")
            lab, others = {}, []
        if self.aims_reused is not None and plan.page == self.aims_reused["page"]:
            # 4.3.118 (issue 129): a row on reused aims is first held against its earlier
            # readings; the checks below then judge it as any other row
            if self._check_reused_row(plan, rec, lab) == "beside":
                rec["page_blend"] = {"judged": False, "why": "the aiming points used again: the "
                                     "row differs from its earlier readings", "share": None,
                                     "row": None, "rows": 0, "beside": True}
                return "beside"
        v = idn.judge(lab, self._row_locs(plan.page, plan.index), expected, others)
        if not expected and self.expected_why and idn.ROW_IDENTITY_CHECK:
            v["why"] = self.expected_why
        rec["identity"] = idn.record(v)
        verdict = v["verdict"] if v["judged"] else None
        if verdict == "ask" and plan.page in self.identity_confirmed:
            rec["identity"]["confirmed_by_the_person"] = True
            verdict = None
        # 4.3.95 (option A): this attempt's verdict replaces an earlier attempt's; only a row the
        # check judged "ok" by itself counts as passed (a confirmed "ask" does not)
        self._aim_identity_ok.discard((plan.page, plan.index))
        if v["judged"] and v["verdict"] == "ok":
            self._aim_identity_ok.add((plan.page, plan.index))
            self._passed_a_check(plan)
        text = idn.summary(v)
        key = (f"not judged: {v['why']}" if not v["judged"]
               else "confirmed" if rec["identity"].get("confirmed_by_the_person")
               else v["verdict"])
        self.identity_tally[key] = self.identity_tally.get(key, 0) + 1
        if rec["identity"].get("confirmed_by_the_person"):
            text += "; the person said it is the right sheet"
        self.diag.log("DATA", f"row {plan.index + 1} of page {plan.page + 1}: {text}")
        self._progress(event="row_identity", row=plan.index + 1, judged=v["judged"],
                       verdict=v["verdict"], what=text, **{
                           k: rec["identity"][k] for k in ("own", "shifted", "shift", "other",
                                                           "why")})
        if verdict == "ask" and lab:
            # safety review 81c, F1: a row the person may confirm at the identity question is in
            # the page check's map too, so a later trip on these aims removes it with the others
            self._aim_readings[(plan.page, plan.index)] = dict(lab)
        if verdict in ("shifted", "ask"):
            return verdict
        return self._judge_page(plan, rec, lab, expected)

    def _judge_page(self, plan, rec: dict, lab: dict, expected: dict) -> "str | None":
        """4.3.69 (item 76, ``page_blend.py``): the page blend check over the rows of this page
        judged on the present aims, this one included. "beside" when they hold their neighbours'
        colours (the caller drops this row, and :meth:`_drop_row` every other row of the page read
        on these aims), else None. Its verdict into the row's record, the detailed table log and
        the app log (the row_page_blend event); never raises."""
        try:
            doubt = self._place_doubt.get(plan.page)
            if doubt and plan.index not in doubt:
                doubt.append(plan.index)            # read after it: not checked any more
            if lab:
                if self.hexagonal():
                    # 4.3.121: the honeycomb's check goes by the order the rows were READ in
                    self._aim_readings.pop((plan.page, plan.index), None)
                self._aim_readings[(plan.page, plan.index)] = dict(lab)
            rows = {r: self._row_locs(plan.page, r) for (pg, r) in self._aim_readings
                    if pg == plan.page}
            measured = {}
            for (pg, _r), m in self._aim_readings.items():
                if pg == plan.page:
                    measured.update(m)
            v = (self._judge_hexagons(plan.page) if self.hexagonal() else
                 pb.judge(rows, measured, expected))      # item 80d; 4.3.121
        except Exception as exc:      # noqa: BLE001 - never in the place of the table's own error
            v = {"judged": False, "why": f"could not be judged ({type(exc).__name__})",
                 "share": None, "row": None, "rows": 0, "beside": False}
        try:
            text = self._note_page_verdict(plan, rec, v)
        except Exception as exc:      # noqa: BLE001 - a record only, never the reading's end
            text = f"the page check's verdict could not be noted ({type(exc).__name__})"
        if v["beside"] and self.hexagonal():
            if plan.page in self._place_refused:
                self._doubt_the_page(plan, rec, v)
                text += f"; NOT REFUSED AGAIN: {hp.TWICE}; the rows are kept, unconfirmed"
            else:
                self._place_refused.add(plan.page)
                self._place_kept[plan.page] = set(v.get("keep_rows") or ())
        self.diag.log("DATA", f"row {plan.index + 1} of page {plan.page + 1}: {text}")
        self._progress(event="row_page_blend", row=plan.index + 1, judged=v["judged"],
                       beside=v["beside"], share=v["share"], what=text)
        if v["beside"]:
            self._aims_refused.add(plan.page)
            self._taint_aims("the page blend check refused them")
            return "beside"
        if v["judged"]:
            # safety review 81c, F2: every row this passing check judged is vouched for. Only the
            # rows it really fitted (``judged_rows``): a row read on its own on the same page (the
            # strip K of "A-G,K") was never judged, and was vouched for until 4.3.71's fix
            judged = {(plan.page, r) for r in v.get("judged_rows") or ()}
            self._aim_vouched |= judged
            self._blend_vouched_sitting |= judged
            if (plan.page, plan.index) in judged:
                self._passed_a_check(plan)
        return None

    def _note_page_verdict(self, plan, rec: dict, v: dict) -> str:
        """The page check's verdict *v* into the row's record; its line for the logs."""
        rec["page_blend"] = {k: (round(v[k], 3) if k == "share" and v[k] is not None else v[k])
                             for k in ("judged", "why", "share", "row", "rows", "beside")}
        if "evidence" not in v:
            return pb.summary(v)
        rec["page_place"] = {k: (round(v[k], 2) if isinstance(v[k], float) else v[k])
                             for k in ("evidence", "ratio", "left", "rows_left",
                                       "moved_mm", "along_mm", "across_mm", "from_row")}
        rec["page_place"]["confirmed_rows"] = [r + 1 for r in v["judged_rows"]]
        rec["page_place"]["rows_before_the_move"] = [r + 1 for r in v["keep_rows"]]
        return hp.summary(v)

    def _doubt_the_page(self, plan, rec: dict, v: dict) -> None:
        """4.3.121: the honeycomb's check would refuse a page again although its marks were aimed
        at again after the first refusal (*v*). It refuses nobody twice: the rows are kept as
        4.3.120 kept them (unconfirmed), the check judges this page no further in this sitting,
        and the ending names what it noticed. *v* becomes "not judged"."""
        order = [r for (pg, r) in self._aim_readings if pg == plan.page]
        first = v.get("from_row")
        rows = order[order.index(first):] if first in order else [plan.index]
        self._place_doubt[plan.page] = rows
        self._aim_vouched -= {(plan.page, r) for r in rows}
        self._blend_vouched_sitting -= {(plan.page, r) for r in rows}
        why = hp.TWICE
        v.update(judged=False, beside=False, judged_rows=[], why=why)
        rec.setdefault("page_blend", {}).update(judged=False, beside=False, why=why)
        self._progress(event="page_in_doubt", page=plan.page + 1, row=rows[0] + 1)

    def rows_kept_in_doubt(self) -> "list[dict]":
        """From which row on (in the order they were read) the colours of a page looked read beside
        their place again after new aims, its readings being kept: ``[{page, row, rows}]``, 1-based
        (*rows*: that row and every row of the page read after it)."""
        kept = [(pg, [r for r in rows if self.row_status.get(pg, {}).get(r) == "read"])
                for pg, rows in sorted(self._place_doubt.items())]
        return [{"page": pg + 1, "row": rows[0] + 1, "rows": [r + 1 for r in rows]}
                for pg, rows in kept if rows]

    def _judge_hexagons(self, page: int) -> dict:
        """4.3.121 (``hex_place.py``): the page check of a honeycomb over the rows of *page* read
        on the present aims, in the order they were read. Sends nothing, asks nothing."""
        if page in self._place_doubt:
            return hp.judge(None, [], hp.TWICE)
        kept = self._hex_pages.get(page)
        for other, (pg, _why) in self._hex_pages.items():
            if other != page and pg is not None:
                pg.forget()          # a page that is done: its sums are not needed again
        if kept is None:
            why, pg = "", None
            rgb = hp.device_rgb(self._chart_ti2) if self._chart_ti2 is not None else {}
            if not rgb:
                why = "the chart names no RGB values"
            else:
                try:
                    pg = hp.Page([[(q["loc"], tuple(q["centre_mm"])) for q in st["patches"]]
                                  for st in self.sheet["pages"][page]["strips"]
                                  if st.get("patches")], rgb)
                except (ValueError, KeyError, IndexError, TypeError) as exc:
                    why = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
            kept = self._hex_pages[page] = (pg, why)
        return hp.judge(kept[0], [(r, m) for (pg, r), m in self._aim_readings.items()
                                  if pg == page], kept[1])

    def _ask_row_identity(self, plan, rec: dict):
        """A generator: the question whether the right sheet lies on the table (at most once per
        laying of a page). "right": the row counts as read, and the page is not asked about again
        while that sheet lies there. Anything
        else: PersonStopped (the caller drops the row; "stop" goes to the existing stopped
        page). Nothing is sent for it; hands may go to the sheet, so the next movement is
        preceded by the hands-off GO, exactly as after a failed row."""
        self._go_page = None
        # 4.3.118: hands may reach the sheet at this question: these aims are not left for later
        self._taint_aims("the question whether the right sheet lies there was asked")
        # whatever ends this question unanswered, the row is not read
        self.row_status.setdefault(plan.page, {})[plan.index] = "failed"
        before, self.identity_ended_at = self.identity_ended_at, self._row_seq
        # B1: whatever ends this question but "right", the sheet may be another one or lie
        # elsewhere from here on
        void, self.aims_void = self.aims_void, True
        ans = yield Ask(Confirm.ROW_IDENTITY, {
            "row": plan.index + 1, "page": plan.page + 1,
            "pages": len(self.sheet.get("pages") or []), "kind": plan.kind,
            "other": rec["identity"]["other"]})
        if ans != "right":
            self._void_the_aims("the question about the sheet was not answered with “right”")
            raise PersonStopped("ended_at_the_row_identity_question", row=plan.index + 1)
        self.aims_void = void
        if self._pause_stop:
            # Stop was pressed at the question, then "right": whoever stops to look may move it
            self._void_the_aims("Stop was pressed at the question about the sheet")
        self.identity_ended_at = before
        self.identity_confirmed.add(plan.page)
        rec["identity"]["confirmed_by_the_person"] = True
        self.diag.log("DATA", f"row {plan.index + 1} of page {plan.page + 1}: the person says "
                              "the right sheet lies on the table; the row is kept as read, and "
                              "this page is not asked about again")

    def _judging(self, folder: Path, name: str, cond_before=()) -> "Path | None":
        """This row's values are about to stand on the disk and are nobody's yet (JUDGING_SUFFIX);
        None when it could not be written (a record only: nothing is ever assembled without the
        row's record)."""
        m = Path(folder) / f"{name}{JUDGING_SUFFIX}"
        try:
            m.parent.mkdir(parents=True, exist_ok=True)
            m.write_text(json.dumps({"conditions_before": sorted(f.name for f in cond_before)}),
                         encoding="utf-8")
        except OSError:
            return None
        return m

    def _asked_about(self, marker: "Path | None", plan) -> None:
        """The question about this row opens: a kill from here on is the answer "no" (the next
        START then empties the row's earlier attempts of this sitting too)."""
        if marker is None:
            return
        try:
            doc = json.loads(marker.read_text(encoding="utf-8"))
            doc["asked"] = [plan.page + 1, plan.index + 1]
            marker.write_text(json.dumps(doc), encoding="utf-8")
        except (OSError, ValueError):
            pass

    def _settled(self, marker: "Path | None") -> None:
        """The row's record is written: what stands beside it is settled."""
        if marker is not None:
            _unlink([marker])

    def _drop_row(self, plan, rec: dict, reason: str, folder: Path, readings=None,
                  conditions=(), keep_why: bool = False) -> None:
        """A row the identity check dropped leaves nothing anybody can use: the record names the
        reason and how many readings were refused, the reader's file, the M1 / M2 files and
        every other file of values of this attempt are gone (the raw readings stay in the
        diagnostics, under that reason), and the preview takes the painted patches off. The
        EARLIER ATTEMPTS of this row in this sitting go with it (`_drop_earlier_attempts`).
        Never raises."""
        n = len(readings) if readings is not None else len(plan.patches)
        if self.arm_log is not None:
            self.arm_log.dropped(plan.page, [p.loc for p in plan.patches],
                                 reason == idn.REASON_PAGE)
        _unlink(_value_files(folder, rec["name"], rec) + [Path(c) for c in conditions])
        for r in readings or []:
            r["plausible"], r["why"] = False, reason
        for r in rec.get("failed") or []:
            r.pop("xyz", None)
        rec.update(accepted=[], reader_ti3=None, conditions=None, status="failed",
                   refused_readings=n)
        rec.pop("m0_only", None)
        if not keep_why:
            rec["why"] = reason
        # B1 / R1: what lies there is not what was aimed at, or lies elsewhere: however this row
        # ended (refused, the question, a reading that failed, Stop), its aims are given up
        rec["identity_dropped"] = reason
        self.aims_void = True
        self._taint_aims(f"a row dropped: {reason}")
        if self.identity_ended_at != self._row_seq:
            # also when a Stop or a lost link ended the row and its readings were judged then. Not
            # at the question about the sheet: the rows before it stay, and the ending names them
            self._row_refused, self._refused_plan = (True, rec["why"]), plan
        self.diag.log("DATA", f"row {plan.index + 1} of page {plan.page + 1}: {reason}; none of "
                              f"its {n} readings is kept")
        earlier = self._drop_earlier_attempts(plan, reason)
        self._aim_partial.discard((plan.page, plan.index))
        if reason == idn.REASON_PAGE:
            self._drop_page_rows_on_these_aims(plan, reason)
        try:
            self._progress(event="row_dropped", row=plan.index + 1, why=reason,
                           locs=[p.loc for p in plan.patches] + [
                               q for q in earlier if q not in {p.loc for p in plan.patches}],
                           earlier=len(earlier))
        except Exception:      # noqa: BLE001 - the preview's matter
            pass

    def _page_check_cannot_judge(self) -> "str | None":
        """4.3.95 (option A, Basti 2026-12-05): why the page blend check can NEVER judge a row of
        this chart, whatever is read: hexagonal patches (item 80d), else None. (4.3.121: a
        honeycomb has a check of its own, ``hex_place.py``, and the rows it confirmed are vouched
        for as on a square chart; this rule stays for the rows it could not judge.) Not "too few rows
        yet" and not "neighbours too alike": those are a page's state, not the chart's, and F2
        stays as it was for them. Not the check "switched off" either (KEEPROWS95 safety review,
        S2): that is a ship constant (``page_blend.PAGE_BLEND_CHECK``) no person can change, and
        a build with it off must not quietly relax F2 on square charts too. A chart without
        expected colours is not named: its row identity check cannot judge, so no row of it
        passed one. Never raises."""
        try:
            if self.hexagonal():
                return "hexagonal patches"
        except Exception:      # noqa: BLE001 - then F2 as it was
            return None
        return None

    def _unvouched_rows(self, plan, why: "str | None" = None, beside: bool = False) -> tuple:
        """(the rows :meth:`_drop_unvouched_rows` empties, the rows it keeps by option A, why the
        page check cannot judge this chart), 0-based. Changes nothing. 4.3.120: after a refusal that
        may say where the sheet lies also the rows read in part only (:attr:`_aim_partial`), the
        refused row itself among them; any other refusal leaves those as they are."""
        rows = sorted(r for (pg, r) in self._aim_readings
                      if pg == plan.page and r != plan.index
                      and (pg, r) not in self._aim_vouched
                      and self.row_status.get(pg, {}).get(r) == "read")
        # (KEEP_ROWS_AFTER holds none of idn.REASONS / PLACE_REASONS: pinned by
        # tests/i1io_table/test_4395_end_keeps_rows_the_page_check_cannot_judge.py)
        cannot = (self._page_check_cannot_judge()
                  if rows and not beside and why in KEEP_ROWS_AFTER else None)
        kept = [r for r in rows if cannot is not None and (plan.page, r) in self._aim_identity_ok]
        rows = {r for r in rows if r not in kept}
        if beside or rf.kind(why) == rf.PLACE:
            rows |= {r for (pg, r) in self._aim_partial - self._aim_vouched if pg == plan.page}
        return sorted(rows), kept, cannot

    def _drop_unvouched_rows(self, plan, why: "str | None" = None, beside: bool = False) -> None:
        """Safety review 81c, F2: End this step after a failed row: every other row of this page
        read on the present aims that no passing page check has judged (too few rows to judge
        yet, or a row confirmed at the identity question) is emptied, and read again after the new
        aims. Rows a passing check judged stay.

        4.3.95 (option A, Basti 2026-12-05): on a chart the page check can never judge
        (:meth:`_page_check_cannot_judge`: hexagonal patches) no row can ever be vouched for, so
        F2 emptied the whole page (a real honeycomb: 36 rows, 1764 readings) while
        M-I1IO-DRIVE-ROW-FAILED says the rows read before are kept. There the rows whose row
        identity check judged them "ok" stay; a row it did not judge, or asked about, goes as
        before. Only when the failure says nothing about where the sheet lies (KEEPROWS95 safety
        review, B1): the failed row was not dropped beside its place (*beside*) and its reason
        *why* is one of :data:`KEEP_ROWS_AFTER`. A veto of the identity or page check, a
        placement refusal, or any reason not on that list says the sheet may have moved: the
        rows read before may lie as the failed row did, and F2 empties them as before (no reason
        given: as before too). Nothing else changes: on a chart the check can judge, F2 is as it
        was. Never raises."""
        folder = getattr(self.diag, "folder", None)
        rows, kept, cannot = self._unvouched_rows(plan, why, beside)
        if cannot is not None:
            if kept:
                try:
                    self.diag.log("DATA", f"page {plan.page + 1}: the step ended after a failed "
                                          f"row; the page blend check cannot judge this chart "
                                          f"({cannot}), so the {len(kept)} rows read on these "
                                          "aims that passed their row identity check are kept "
                                          f"({KEPT_UNJUDGED}: rows "
                                          f"{', '.join(str(r + 1) for r in kept)})")
                    self._progress(event="rows_kept_unjudged", page=plan.page + 1,
                                   rows=[r + 1 for r in kept], why=KEPT_UNJUDGED,
                                   cannot=cannot, dropped=[r + 1 for r in rows])
                except Exception:      # noqa: BLE001 - a record only
                    pass
        for r in rows:
            try:
                kept = (empty_row_records(folder, plan.page + 1, r + 1, UNVOUCHED,
                                          self.diag.log) if folder is not None else [])
                status = self.row_status.setdefault(plan.page, {})
                failed = r == plan.index or status.get(r, "read") != "read"
                if status.get(r) == "read":          # (a row the person skipped stays skipped)
                    status.pop(r)
                self.row_speed_marks.pop((plan.page, r), None)
                self._aim_readings.pop((plan.page, r), None)
                self._aim_partial.discard((plan.page, r))
                self._not_kept[(plan.page, r)] = plan.index
                self.diag.log("DATA", f"row {r + 1} of page {plan.page + 1}: the step ended after "
                                      "a failed row before the page check could judge it; none "
                                      f"of its {len(kept)} readings is kept, it is read again "
                                      "after the new aims")
                self._progress(event="row_dropped", row=r + 1, why=UNVOUCHED, locs=kept,
                               earlier=len(kept), failed=failed)
            except Exception:      # noqa: BLE001 - the next row's record says it again
                pass
        if rows and self.run is not None and self.stamp is not None:
            try:
                out = Path(self.run.i1io_table_measurement(self.stamp))
                _unlink([out, *_files_in(out.parent / "conditions")])
            except (OSError, ValueError):
                pass

    def _drop_page_rows_on_these_aims(self, plan, reason: str) -> None:
        """4.3.69 (item 76): the page blend check found the sheet across from where it was aimed:
        every OTHER row of this page read on these aims was read beside its place too, so it is
        emptied as the dropped one is, and read again after the new aims. Never raises.

        Safety review 81, S1: the readings STAY in the page check while these aims stand (until
        the homing that gives them up), so every later row read on these aims, whatever the
        person answered (Read it again, patch by patch, Skip it), is judged with them, trips and
        is dropped too: nothing is ever kept on aims the check has refused.

        4.3.121, a honeycomb: the rows its check found clearly in their place, read before the
        sheet moved (``hex_place._keep``), stay and count as confirmed."""
        folder = getattr(self.diag, "folder", None)
        stay = {r for r in self._place_kept.get(plan.page, ()) if r != plan.index
                and (plan.page, r) not in self._aim_partial
                and self.row_status.get(plan.page, {}).get(r) == "read"}
        if stay:
            self._aim_vouched |= {(plan.page, r) for r in stay}
            self._blend_vouched_sitting |= {(plan.page, r) for r in stay}
            self.diag.log("DATA", f"page {plan.page + 1}: read before the sheet moved and clearly in "
                                  f"their place, so kept: rows "
                                  f"{', '.join(str(r + 1) for r in sorted(stay))}")
        others = sorted({r for (pg, r) in self._aim_partial | set(self._aim_readings)
                         if pg == plan.page and r != plan.index and r not in stay})
        for r in others:
            try:
                kept = (empty_row_records(folder, plan.page + 1, r + 1, reason, self.diag.log)
                        if folder is not None else [])
                self.row_status.setdefault(plan.page, {}).pop(r, None)
                self.row_speed_marks.pop((plan.page, r), None)
                self._aim_partial.discard((plan.page, r))
                if self.hexagonal():
                    self._blend_vouched_sitting.discard((plan.page, r))
                if kept:
                    self._not_kept[(plan.page, r)] = plan.index
                self.diag.log("DATA", f"row {r + 1} of page {plan.page + 1}: {reason}: read on the "
                                      f"same aims; none of its {len(kept)} kept readings is "
                                      "kept, it is read again after the new aims")
                self._progress(event="row_dropped", row=r + 1, why=reason, locs=kept,
                               earlier=len(kept))
            except Exception:      # noqa: BLE001 - the next row's record says it again
                pass
        if others and self.run is not None and self.stamp is not None:
            try:
                out = Path(self.run.i1io_table_measurement(self.stamp))
                _unlink([out, *_files_in(out.parent / "conditions")])
            except (OSError, ValueError):
                pass

    def _drop_earlier_attempts(self, plan, reason: str) -> "list[str]":
        """What earlier attempts of *plan*'s row in THIS sitting kept (a row patch by patch that
        a reading or Stop ended early, too short to be judged; a lamp pass; a row read before):
        the sheet that was read then is the one that does not belong there, as far as anybody
        knows, so the row's records, files and M1 / M2 files are emptied as the dropped one's.
        An earlier sitting's rows stay. Returns the locations that were kept; never raises."""
        kept: "list[str]" = []
        folder = getattr(self.diag, "folder", None)
        if folder is None:
            return kept
        kept = empty_row_records(folder, plan.page + 1, plan.index + 1, reason, self.diag.log)
        self.row_speed_marks.pop((plan.page, plan.index), None)
        # a measurement of this sitting put together before (a row end, a question) may hold them
        if kept and self.run is not None and self.stamp is not None:
            try:
                out = Path(self.run.i1io_table_measurement(self.stamp))
                _unlink([out, *_files_in(out.parent / "conditions")])
            except (OSError, ValueError):
                pass
        return kept

    def _placement_record(self, rec: dict, plan, check) -> None:
        """4.3.54: the row placement check's verdict (placement.py) into the row's record, the
        detailed table log and (through the row_placement event, the window's line) the app
        log, with its numbers: which patch, by how many mm, the fitted start and scale. Only
        when the released checks let the row reach it (a row they refuse is not checked)."""
        if not check:
            return
        rec["placement"] = {k: check.get(k) for k in (
            "confirmed", "reason", "says", "patch", "off_mm", "value_de00", "fit", "ms",
            "refused_patches", "on", "timing_only", "off_patches")}
        text = pl.summary(check)
        self.diag.log("DATA", f"row {plan.index + 1}: {text}")
        self._progress(event="row_placement", row=plan.index + 1,
                       confirmed=bool(check.get("confirmed")), reason=check.get("reason"),
                       patch=check.get("patch"), off_mm=check.get("off_mm"), what=text)

    def _keep_lamp_pass(self, rec: dict, plan, lamp, folder: Path, name: str,
                        why: str) -> bool:
        """4.3.50: a dual row whose second pass failed after a complete lamp pass keeps the lamp
        pass as M0 only, when it can be cut cleanly on its own (``dual_rows.cut_lamp_only``),
        its own timing is not refused and every patch is plausible. Writes the row's M0 file
        (no M1 / M2 files: ``rec["conditions"]`` None) and its accepted readings; nothing is
        sent. False (and nothing kept) otherwise: the row stays unread, as before."""
        try:
            wl, lrows = sc.read_spec_csv(str(folder / f"{lamp.name}.spec.csv"))
        except (OSError, ValueError):
            return False
        cut = dl.cut_lamp_only(lamp, lrows, wavelengths=wl, uniform_row=self._uniform_row(lamp))
        cut.wavelengths = list(wl)
        timing = dl.lamp_timing(lamp, lrows, wl)
        _write_json(folder / f"{name}.lamp_only_cut.json",
                    {"ok": cut.ok, "reason": cut.reason, "info": cut.info, "timing": timing,
                     "second_pass": why})
        if not cut.ok or timing.get("lamp_refuse"):
            self.diag.log("DATA", f"{name}: the lamp pass is not kept on its own "
                                  f"({cut.reason or 'lamp_pass_timing_off'})")
            return False
        xyz0 = stp._xyz(cut.lamp, cut.wavelengths)
        for xyz in xyz0:
            if sp.plausible(xyz) or not all(math.isfinite(v) for v in xyz):
                return False
        # the row identity check: the lamp pass on its own is judged too, and never kept on a
        # veto or where the person would be asked (the row is offered again as it is)
        verdict = self._judge_row(plan, rec, [{"loc": q.loc, "xyz": x}
                                              for q, x in zip(plan.patches, xyz0)])
        if verdict in ("shifted", "ask", "beside"):
            self.diag.log("DATA", f"{name}: the lamp pass is not kept on its own (the row "
                                  "identity check)")
            self._drop_row(plan, rec, {"shifted": idn.REASON_STRIP, "ask": idn.REASON_ENDED,
                                       "beside": idn.REASON_PAGE}[verdict], folder,
                           keep_why=True)
            return False
        white = dl.white_for_place(self.cal_place)
        row_file = f"{name}.strip{stp.ROW_FILE_SUFFIX}"
        c0 = dl.condition_cut(lamp, cut, cut.lamp)
        stp.write_row_file(str(folder / row_file), c0, self.options_report.options)
        dl.add_keywords(str(folder / row_file), dl.dual_keywords(self.dual, white))
        rec["reader_ti3"] = row_file
        rec["conditions"] = None
        rec["accepted"] = stp.accepted_entries(c0, row_file)
        rec["m0_only"] = why
        for a in rec["accepted"]:
            self._progress(event="patch_read", row=plan.index + 1, loc=a["loc"],
                           xyz=list(a["xyz"]))
        self.diag.log("DATA", f"{name}: the second pass could not be used ({why}); the lamp "
                              f"pass is kept as M0 only ({len(rec['accepted'])} patches)")
        return True

    def _before_the_scan(self, which: str = "strip") -> None:
        """scan.run_row asks this where the arm rests and nothing is pending: before the move to
        the row's start, and at the row's start before the instrument is armed. A Stop or a
        problem reported since the step's last look ends the row there; the scan movement is not
        started (review of 85d954bd3, S3-1)."""
        self._soft_stop()
        if self._pause_stop:
            self._pause_stop = False
            raise PersonStopped("stopped_before_the_uv_pass" if which == "uv"
                                else "stopped_before_the_strip")

    def _before_the_first_auto_move(self) -> None:
        """Item 80b, safety review S-1: before the automatic patch try's first move (reads
        nothing, sends nothing): a Stop or End asked for since the strip was refused ends the row
        here, as between two patches; a problem report or the person's "stop now" too."""
        self._between_patches()
        if self.problems or self.stopped_by_person or self.only_home:
            raise PersonStopped("problem_reported")

    def _between_patches(self) -> None:
        self._soft_stop()
        if self._pause_stop:
            self._pause_stop = False
            raise PersonStopped("stopped_between_patches")

    def _reading_place_ok(self, p) -> bool:
        """The reading is taken where the patch is: the arm was read on the target after its
        move (or after the fresh reading of a repeat), and nothing was sent since."""
        d = self._table
        lines, at = getattr(self, "_arrival", (None, None))
        return (at is not None and d.position_now == at and lines == d.lines_sent
                and not d.motion_unconfirmed and _near(at, p.target))

    def _read_patch(self, reader, p, at=None) -> dict:
        d = self._table
        if at is None and not self._reading_place_ok(p):
            raise _PatchFailed("reading_off_target", retry=True)
        try:
            self._last_cond = None
            r = reader.read(p.loc, timeout=sp.READ_TIMEOUT_S)
            # 4.3.134: M1 and M2 of a patch read twice, for the preview only (never recorded)
            self._last_cond = (getattr(r, "event", None) or {}).get("cond")
        except rd.ReaderFailed as exc:
            alive = self._alive(reader)
            rid, det = sp.failure_id(str(exc), self._events(reader), alive)
            if rid == "instrument_asks_for_calibration":
                self.calibration_due = True
            if self.dual is not None and rid == "reading_failed":
                # the dual scan: the UV half of this patch failed (the helper reads the patch
                # again as one unit): said as such
                last = self._dual_event(reader, "dual_pass_result")
                if last is not None and last.get("ok") is False:
                    det = dict(det, dual_why=str(last.get("why") or ""))
                    raise _PatchFailed("uv_spot_failed", retry=alive, **det) from None
            raise _PatchFailed(rid, retry=alive and rid in sp.RETRYABLE, **det) from None
        why = sp.plausible(r.xyz)
        rec = {"sample_id": p.sample_id, "loc": p.loc, "target": list(p.target),
               "read_at": list(d.position_now) if d.position_now else None,
               "xyz": [float(v) for v in r.xyz] if r.xyz is not None and why !=
               "reading_without_values" else None,
               "t": round(float(getattr(r, "t", 0.0) or 0.0), 3), "plausible": why is None}
        if why:
            raise _PatchFailed(why, retry=True, rec=rec)
        return rec

    def _patch(self, reader, p, rec, readings) -> dict:
        """One patch, read again once from a fresh position reading if the reading failed
        (reader alive and on the patch); a second failure fails the row."""
        d = self._table
        for attempt in (1, 2):
            try:
                got = self._read_patch(reader, p)
                readings.append(got)
                return got
            except _PatchFailed as f:
                rec["failed"].append({"sample_id": p.sample_id, "loc": p.loc, "why": f.reason,
                                      "xyz": (f.detail.get("rec") or {}).get("xyz")})
                if attempt == 2 or not f.retry:
                    raise _RowFailed(f.reason, p.loc) from None
            # the fresh reading of where the arm stands: it must still be on the patch; the
            # reader is sent to the patch again (never trusted to sit on it after a failure)
            if hasattr(reader, "ready_loc"):
                reader.ready_loc = None
            self._drain(reader)
            got = d.position()
            if not _near(got, p.target):
                d.outside_at = got
                raise d._doubt(f"before reading {p.loc} again the arm reads {got}, "
                               f"not {p.target}")
            self._arrival = (d.lines_sent, d.position_now)
        raise _RowFailed("reading_failed", p.loc)      # pragma: no cover

    @staticmethod
    def _drain(reader) -> None:
        """Before a patch is read again: the reader's events still waiting from the failed
        reading (a spot_ready for the next patch, say) are taken off, so that the answer to the
        new "goto" is the one that is read."""
        proc = getattr(reader, "proc", None)
        if proc is None or not hasattr(proc, "poll"):
            return
        for _ in range(200):
            if proc.poll("\x00 none") is None:
                return

    def _write_readings(self, folder: Path, name: str, rows) -> None:
        """The raw readings of a row (tester's <name>.readings.csv; numbers only)."""
        import csv
        import io
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["sample_id", "loc", "target_x", "target_y", "read_x", "read_y", "X", "Y",
                    "Z", "seconds", "plausible", "why"])
        for r in rows:
            t = r.get("target") or ("", "")
            at = r.get("read_at") or ("", "")
            x = r.get("xyz") or ("", "", "")
            w.writerow([r.get("sample_id", ""), r.get("loc", ""), *t, *at, *x, r.get("t", ""),
                        r.get("plausible", False), r.get("why", "")])
        try:
            (folder / f"{name}.readings.csv").write_text(buf.getvalue(), encoding="utf-8")
        except OSError:
            pass

    # ---- the measurement (step 7) and the end of a session (step 8) -------------------------
    def _session_dirs(self) -> "list[Path]":
        return list(self._earlier_dirs) + [self.run.i1io_table_session_dir(self.stamp)]

    def _base(self) -> "Path | None":
        """The run's partial measurement this session completes (resume, or an adopted
        interrupted session on top of one), else None."""
        return self._resume_base

    def measurement(self) -> StepResult:
        """This session's readings as one measurement, in the session folder
        (``Run.i1io_table_measurement``): complete or partial, never written into the run."""
        if self.run is None or self.stamp is None or self._chart_ti2 is None:
            return self._result("measurement", Kind.REFUSED, "no_run")
        if self.ended == "discarded":
            return self._result("measurement", Kind.REFUSED, "discarded")
        try:
            a = ms.assemble(self._session_dirs(), self._chart_ti2,
                            self.run.i1io_table_measurement(self.stamp), base_ti3=self._base())
        except OSError as exc:
            # review 8, S-5: a disk error is a named refusal, never an exception that closes
            # the table for sending
            return self._result("measurement", Kind.REFUSED, "measurement_not_written",
                                error=type(exc).__name__)
        self._assembly = a
        extra = {}
        if self.dual is not None and a.state in ("complete", "partial"):
            extra["dual"] = self._dual_measurement(a)
        self.diag.write_json("measurement.json", dict(a.as_dict(), **extra))
        kind = Kind.OK if a.state in ("complete", "partial") else Kind.REFUSED
        return self._result("measurement", kind, a.reason, measurement=a.as_dict(), **extra)

    def _dual_measurement(self, a) -> dict:
        """The dual scan: M1 and M2 of the assembled measurement, each patch from the SAME
        reading as its M0 row (``measurement._assemble_condition``), named by the main file's
        readings as the i1Pro 3 Beta's files are (``conditions/<hash>-M1.ti3``,
        CHROMIQ_CONDITION_OF, MEASUREMENT_CONDITION).

        4.3.50 (Basti's rule of 19 Nov 2026, as by hand since 4.3.49): M1 and M2 are kept PER
        ROW. A patch whose reading has no M1 / M2 (a row whose second pass failed or was
        refused, a base patch that was M0 only) is M0 only; every other patch keeps its M1 / M2.
        When every read patch has both: the complete pair (as before). When some have: the
        PARTIAL pair (``<hash>-M1.partial.ti3`` / ``-M2.partial.ti3``, the hand path's own
        names and rule: only the patches that have all three, in the main file's order), which
        Build Profile never offers and Continue Measurement completes. When none has: no pair
        (a dual measurement whose read patches are all M0 only)."""
        import workflow.i1pro3_conditions as ic
        from workflow.measurement_condition import record_condition
        main = Path(a.path)
        self.dual_conditions_refused = None
        self._dual_files = {}
        self._dual_m0_only = []
        self._dual_pair = "none"
        made = {}
        m0_only: "set[str]" = set()
        for cond in dl.CONDITIONS:
            tmp = main.with_name(f"{main.stem}.{cond}.assembled.ti3")
            c = ms.assemble(self._session_dirs(), self._chart_ti2, tmp, base_ti3=self._base(),
                            cond=cond)
            if c.state == "refused":
                self.dual_conditions_refused = c.reason or "dual_conditions_refused"
                self.diag.log("DATA", f"M1 and M2 are not written for this measurement: "
                                      f"{cond} {c.state} {c.reason} " + json.dumps(c.detail))
                return {"conditions": None, "why": self.dual_conditions_refused,
                        "m0_only": None, "pair": "none"}
            m0_only |= set(c.detail.get("m0_only") or ())
            made[cond] = tmp if c.state in ("complete", "partial") else None
        main_locs = ic._locs_of(main)
        have = [loc for loc in main_locs if loc not in m0_only]
        self._dual_m0_only = sorted(set(main_locs) & m0_only)
        record_condition(main, "M0")
        key = ic.data_block_hash(main)
        if have:
            partial = bool(self._dual_m0_only)
            for cond, tmp in made.items():
                full = _working_condition_file(main, cond)
                dest = (full.with_name(full.name[:-len(".ti3")] + ic.PARTIAL_SUFFIX)
                        if partial else full)
                dest.parent.mkdir(parents=True, exist_ok=True)
                if partial:
                    # only the patches that have BOTH (a patch with one of them only is M0
                    # only: it has no reading with all three)
                    ms.keep_only(tmp, have, dest)
                    tmp.unlink()
                else:
                    os.replace(tmp, dest)
                record_condition(dest, cond)
                ic._set_condition_of(dest, key)
                _stamp_provenance(dest)     # A10 (4.3.50); its pairing key is header-blind
                self._stamp_row_speed(dest)
                self._dual_files[cond] = dest
            self._dual_pair = "partial" if partial else "complete"
        else:
            for tmp in made.values():
                if tmp is not None and tmp.is_file():
                    tmp.unlink()
        self.diag.log("DATA", f"M1 and M2 beside the measurement (dual scan, a first try): "
                              f"{self._dual_pair} pair"
                              + (f", {', '.join(p.name for p in self._dual_files.values())}"
                                 if self._dual_files else "")
                              + (f"; M0 only: {len(self._dual_m0_only)} patches"
                                 if self._dual_m0_only else ""))
        return {"conditions": ({k: v.name for k, v in self._dual_files.items()}
                               if self._dual_pair == "complete" else None),
                "why": "" if self._dual_pair == "complete" else "rows_with_m0_only",
                "m0_only": list(self._dual_m0_only), "pair": self._dual_pair,
                "partial": ({k: v.name for k, v in self._dual_files.items()}
                            if self._dual_pair == "partial" else None)}

    def _dual_rows_m0_only(self) -> "list[str]":
        """The rows (``p<page>_row<n>``) of the sheet with a patch that is M0 only in the
        assembled measurement."""
        m0 = set(getattr(self, "_dual_m0_only", []) or [])
        out = []
        for pg, page in enumerate(self.sheet["pages"]):
            for k, st in enumerate(page["strips"]):
                if {q["loc"] for q in st["patches"]} & m0:
                    out.append(f"p{pg + 1}_row{k + 1}")
        return out

    def _keep_conditions_in_old(self, dest: Path, archive: "Path | None") -> "list[str]":
        """Before a dual Save changes the run's measurement *dest*: its condition files (the
        complete and the partial M1 / M2, by the run's own names) and its dual scan pass record
        are copied into the dated old/ folder that ``MeasurementSession.begin`` copied the main
        file into (*archive* is that copy): ``old/<when>/conditions/`` and
        ``old/<when>/dual_scan/``, under their own names. Copied, never moved (the run keeps its
        files until the filing replaces them). A copy that fails is logged and never blocks the
        Save, the rule of ``begin()``. Returns the names copied."""
        import shutil
        import workflow.i1pro3_conditions as ic
        from core.file_manager import Run
        if archive is None:
            return []
        done: "list[str]" = []
        srcs: "list[tuple[Path, Path]]" = []
        try:
            for cond in dl.CONDITIONS:
                for f in (ic.sibling_path(dest, cond), ic.partial_sibling_path(dest, cond)):
                    if f is not None and f.is_file():
                        srcs.append((f, Path(archive).parent / ic.CONDITION_DIRNAME / f.name))
            rec = Run.dual_pass_record(dest)
            if rec.is_file():
                srcs.append((rec, Path(archive).parent / rec.parent.name / rec.name))
        except Exception as exc:      # noqa: BLE001 - a safety net, never a blocker
            self.diag.log("INFO", f"the M1 / M2 files could not be listed for old/ "
                                  f"({type(exc).__name__})")
            return done
        for src, to in srcs:
            try:
                to.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(str(src), str(to))
                done.append(f"{to.parent.name}/{to.name}")
            except OSError as exc:
                self.diag.log("INFO", f"{src.name} could not be copied into old/ "
                                      f"({type(exc).__name__}); the Save goes on")
        if done:
            self.diag.log("DATA", "kept in old/ before this Save: " + json.dumps(
                {"folder": Path(archive).parent.name, "files": done}))
        return done

    def _file_dual_conditions(self, dest: Path) -> dict:
        """After the person's Save: M1 / M2 into the run beside its measurement (named by the
        same readings: the complete pair, or 4.3.50 the partial pair, exactly as the hand path
        leaves them), and the dual scan's pass record (``Run.dual_pass_record``) with the
        person's choice, so Build Profile starts at it exactly as after a hand dual scan: a row
        with both passes is "both", a row read with M0 only is "lamp only" (its second pass
        due), a row not read is missing."""
        import shutil
        import workflow.i1pro3_conditions as ic
        from workflow.dual_scan.record import PassRecord
        out = {"conditions": None, "why": self.dual_conditions_refused or "",
               "m0_only": list(getattr(self, "_dual_m0_only", []) or []), "partial": None}
        files = getattr(self, "_dual_files", {}) or {}
        pair = getattr(self, "_dual_pair", "none")
        filed = {}
        if not self.dual_conditions_refused and pair != "none" \
                and len(files) == len(dl.CONDITIONS):
            for cond, src in files.items():
                # by the measurement's own path rule (Run.condition_dir_of, as the hand path's
                # TabMeasure._condition_dir_for): a run's conditions/, and for a verification
                # the run's verifications/conditions/. It was self.run.condition_ti3, which only
                # a Run has: a verification or calibration place raised here (4.3.118 audit)
                to = ic.sibling_path(dest, cond)
                if to is None:
                    break
                if pair == "partial":
                    to = ic.partial_sibling_path(dest, cond)
                    if to is None:
                        break
                to.parent.mkdir(parents=True, exist_ok=True)
                tmp = to.with_name(to.name + ".table-part")
                shutil.copyfile(str(src), str(tmp))
                os.replace(tmp, to)
                filed[cond] = to
                # the other kind of pair under the SAME readings' name is never this filing's
                # (readings that came out byte for byte as before): as the hand path's engine
                # does, it goes, so that a complete pair never stands beside a partial one
                other = (ic.partial_sibling_path(dest, cond) if pair == "complete"
                         else ic.sibling_path(dest, cond))
                key = ic.data_block_hash(dest)
                if other is not None and other != to and other.is_file() and key and \
                        ic._written_by_us(other, key):
                    other.unlink()
            if pair == "complete":
                ok = all(ic.condition_file(dest, c) is not None for c in dl.CONDITIONS)
            else:
                ok = len(filed) == len(dl.CONDITIONS) and all(
                    ic.sibling_in_step(dest, f) for f in filed.values())
            if not ok:
                filed = {}
                out["why"] = "conditions_not_in_step"
        if not filed:
            # no pair filed for these readings: none of an earlier filing under the same name
            # may stand in for it (readings that came out byte for byte as before)
            key = ic.data_block_hash(dest)
            for cond in dl.CONDITIONS:
                for other in (ic.sibling_path(dest, cond), ic.partial_sibling_path(dest, cond)):
                    if other is not None and other.is_file() and key and \
                            ic._written_by_us(other, key):
                        other.unlink()
        strips = [f"p{pg + 1}_row{k + 1}" for pg, page in enumerate(self.sheet["pages"])
                  for k in range(len(page["strips"]))]
        rec = PassRecord(strips, chosen=self.dual.chosen)
        have = set(self._assembly.unread)
        # rows whose patches have their M1 / M2 in the filed pair: both passes; every other
        # read row (no pair filed at all: every read row) is M0 only, its second pass due
        m0_rows = set(self._dual_rows_m0_only()) if filed else set(strips)
        for pg, page in enumerate(self.sheet["pages"]):
            for k, st in enumerate(page["strips"]):
                label = f"p{pg + 1}_row{k + 1}"
                locs = {q["loc"] for q in st["patches"]}
                if locs & have:
                    continue
                if label in m0_rows:
                    rec.helper_lamp_only(label, "uv_pass_missing")
                else:
                    rec.helper_strip(label, True)
        from core.file_manager import Run
        rec.save(Run.dual_pass_record(dest))
        if filed and pair == "complete":
            out["conditions"] = {k: v.name for k, v in filed.items()}
        elif filed:
            out["partial"] = {k: v.name for k, v in filed.items()}
            out["why"] = out["why"] or "rows_with_m0_only"
        self.diag.log("DATA", "dual scan filed: " + json.dumps(out))
        return out

    def _sitting_folders(self) -> "list[Path]":
        """Every sitting of this place (run, calibration or verification date)."""
        try:
            return sorted(p for p in Path(self.run.i1io_table_dir).iterdir() if p.is_dir())
        except (OSError, AttributeError, TypeError):
            return []

    def _remove_leftovers(self) -> None:
        """What a killed app left of a row nobody had judged or answered about."""
        for what in remove_unjudged_leftovers(
                d for d in self._sitting_folders() if d.name != self.stamp):
            self.diag.log("DATA", f"{what}: the values of a row that was not settled when the "
                                  "app ended are removed (its raw readings stay)")
        for what in drop_unsure_leftovers(
                d for d in self._sitting_folders() if d.name != self.stamp):
            self.diag.log("DATA", f"{what}: no check had confirmed this row after a refused row when "
                                  "the app ended; its values are removed, as at the ending")

    def rows_not_judged(self) -> "list[dict]":
        """The rows of this sitting that hold accepted readings and that the row identity check
        could not judge, read before the person ended at its question: ``[{page, row, strip,
        read, why}]``, in reading order (empty when that never happened)."""
        out: "dict[tuple, dict]" = {}
        folder = getattr(self.diag, "folder", None)
        for _f, rec in (ms.row_records([folder]) if folder is not None else ()):
            key = (int(rec.get("page") or 0), int(rec.get("row") or 0))
            if not rec.get("accepted") or int(rec.get("seq") or 0) > self.identity_ended_at:
                continue
            v = rec.get("identity") or {}
            if v.get("judged"):
                out.pop(key, None)           # a later attempt of it was judged
                continue
            loc = str(rec["accepted"][0].get("loc", ""))
            out[key] = {"page": key[0], "row": key[1], "strip": _strip_of(loc),
                        "read": len(rec["accepted"]), "why": str(v.get("why") or "")}
        return [out[k] for k in sorted(out)]

    def accepted_in_this_session(self) -> int:
        if self.run is None or self.stamp is None:
            return 0
        return sum(len(rec.get("accepted") or []) for _f, rec in
                   ms.row_records([self.run.i1io_table_session_dir(self.stamp)]))

    def readings_to_save(self) -> int:
        """4.3.122: how many patches Save would write now (this sitting's and those of an earlier one
        it completes, never the run's own): a reading whose reader saved nothing is not one.
        Reads files only."""
        if self.run is None or self.stamp is None or self.ended is not None:
            return 0
        return sum(1 for s in ms.m0_sources(self._session_dirs(), self._base()).values()
                   if s[0] == "row")

    def end_state(self) -> dict:
        """What the session would leave if it ended now (nothing is sent, nothing filed), in
        the binding specs' terms: ``complete`` (every patch of every page, §3a by location),
        ``partial`` (which pages, rows and patches are missing), or ``nothing_read`` (this
        session accepted no reading: M-END-EMPTY); with the arm's true state and way back."""
        new = self.accepted_in_this_session() + sum(
            len(rec.get("accepted") or []) for _f, rec in ms.row_records(self._earlier_dirs))
        out = {"state": se.EMPTY, "read_in_this_session": self.accepted_in_this_session(),
               "pages": len(self.sheet.get("pages", [])), "way_back": self.way_back(),
               "arm_out": self.out_known() or bool(self._table is not None
                                                   and self._table.arm_free),
               "at_rest": self.at_rest() or self.parked() or self.unread_rest(),
               "measurement_before": self._before_state()}
        if new == 0:
            return out
        res = self.measurement()
        a = getattr(self, "_assembly", None)
        if not res.ok and res.reason == "nothing_read":
            # fix round 10 (found on screen): readings were taken, but none can be filed (the
            # only row they belong to failed before its reader saved them): the session ends
            # as one that read nothing, saying so, instead of an ending that can never end
            out["unfiled"] = new
            return out
        if not res.ok or a is None:
            out.update(state="refused", reason=res.reason)
            return out
        unread = list(a.unread)
        if self.chosen_strips is not None:
            # ONLY THESE STRIPS (DESIGN.md v2, step 2): "missing" is what the person named and
            # is not read yet (what Keep measuring reads); the patches of the strips not named
            # are counted apart, never called missing from this session
            outside = [q for q in unread if q not in self.chosen_strips]
            unread = [q for q in unread if q in self.chosen_strips]
            out["not_chosen"] = {"patches": len(outside),
                                 "missing": se.missing_by_page(self.sheet, outside)}
            out["read_without_the_page_check"] = self.rows_read_without_the_page_check()
        out.update(state=a.state, read=a.read, expected=a.expected,
                   missing=se.missing_by_page(self.sheet, unread),
                   rejected=[list(r) for r in a.rejected])
        return out

    def rows_read_without_the_page_check(self) -> "list[dict]":
        """The rows of this sitting that hold accepted readings and that no PASSING page blend
        check judged (a strip without a neighbour row read on the same aims, the first of a run
        whose neighbour was not read, a row whose neighbours differ from it by less than 12 dE76,
        a chart without expected colours): ``[{page, row, loc}]``,
        1-based, in reading order; ``loc`` is a patch of the row (the caller names its strip).
        DESIGN.md v2 §4: the ending names these strips."""
        folder = getattr(self.diag, "folder", None)
        rows: "dict[tuple[int, int], str]" = {}
        for _f, rec in (ms.row_records([folder]) if folder is not None else ()):
            acc = rec.get("accepted") or []
            if not acc:
                continue
            key = (int(rec.get("page") or 0), int(rec.get("row") or 0))
            rows[key] = str(acc[0].get("loc", ""))
        return [{"page": k[0], "row": k[1], "loc": rows[k]} for k in sorted(rows)
                if (k[0] - 1, k[1] - 1) not in self._blend_vouched_sitting]

    def _before_state(self) -> str:
        from workflow.measurement_state import classify
        if self.run is None:
            return "none"
        try:
            return classify(self.run.measurement_ti3, self._chart_ti2).state.value
        except Exception:      # noqa: BLE001 - a question, never a blocker
            return "unreadable"

    def end(self) -> StepResult:
        """The end of the session (M-END), asked only between steps: the session's end state,
        then the person's choice ``save`` (Save and stop), ``keep measuring``, ``discard``
        (Discard and stop); no default. Nothing read in this session: no question, nothing
        saved (M-END-EMPTY). NOTHING MOVES HERE: after save or discard the arm goes home only
        by ``home()`` (its own GO); keep measuring reads on only by ``read_row()`` (its own GO).
        The page's GO is cleared: the person's hands may have been on the bed. Once the session
        has ended (saved, discarded, nothing read), every step but the homing is refused
        ``session_ended`` (review 8, B-1)."""
        if self._gen is not None:
            return self._result("end", Kind.REFUSED, "another_step_waits_for_a_confirmation")
        if self.ended is not None:
            return self._result("end", Kind.REFUSED, f"ended_already_{self.ended}")
        if self.run is None or self.stamp is None:
            # review 8, NOTE: without a run nothing could be counted or saved; "nothing read"
            # would not be true over real readings
            return self._result("end", Kind.REFUSED, "no_run")
        self._go_page = None
        st = self.end_state()
        # 4.3.120: the rows Save would leave out are named in the question, and go only with its
        # answer: "Keep measuring" can still read the refused row and keep them
        unsure = self.rows_unsure()
        if unsure:
            st["unsure"] = unsure
        self._end_state_seen = dict(st)
        self.diag.log("INFO", "end of the session asked: " + json.dumps(
            {k: v for k, v in st.items() if k != "missing"}, default=str))
        if st["state"] == se.EMPTY:
            self.ended = "nothing_read"
            self._end_detail = {"ending": "nothing_read", **self._after_end()}
            return self._result("end", Kind.OK, "", **self._end_detail, end_state=st)
        if st["state"] == "refused":
            return self._result("end", Kind.REFUSED, st.get("reason", "measurement_refused"),
                                end_state=st)
        return self._begin("end", self._end(st))

    def _after_end(self) -> dict:
        """THE ONE DECISION of what follows the end of a page or a sitting (2026-11-21: every
        ending path uses it: end(), its save / discard, and save() / discard() called by the
        window directly, as its replace path does). What may follow an ending: the homing when
        it can run (its own GO). Review 8, NOTE:
        the same test the way back uses for HOME_OFFERED (``_ready("home")``), so ``next``
        never names a homing that would be refused (the instrument out of the arm, say).
        4.3.48: after a stop, the homing after the stop when it is offered."""
        ok = self._table is not None and self._ready("home") is None
        if ok:
            return {"next": ["home"]}
        if self._table is not None and self._home_after_stop_why() is None:
            return {"next": ["home_after_stop"]}
        return {"next": []}

    def _end(self, st):
        ans = yield Ask(Confirm.END, {"end_state": st})
        if ans == "keep measuring":
            rows = [{"page": pg["page"], "row": r["row"], "patches": r["patches"]}
                    for pg in st.get("missing", []) for r in pg["rows"]]
            rows += self._refused_rows_not_missing(rows)
            # 4.3.120: the refused row first, as the question said: it decides about the others
            rows.sort(key=lambda r: (r["page"] - 1, r["row"] - 1) not in self._open_refusals)
            # review 8, NOTE: the missing rows of EVERY page are listed; read_row() reaches
            # only the current page's (``current_page``), the others need next_page()
            return {"ending": "keep_measuring", "missing_rows": rows,
                    "current_page": self.page + 1,
                    "rows_read_again": self.rows_again.get(self.page, 0)}
        if ans == "save" and self._open_refusals:
            self._settle_open_refusals()
            left = self.end_state()
            if left["state"] == se.EMPTY:
                # every reading of this session was one of those rows
                self.ended = "nothing_read"
                self._end_detail = {"ending": "nothing_read", **self._after_end()}
                return {**self._end_detail, "end_state": left}
        # review 9, S-1: only these two calls may save or discard while the ending is shown
        # (the public save()/discard() are refused then), and each one's own result counts
        self._inside_end = True
        try:
            res = self.discard() if ans == "discard" else self.save()
        finally:
            self._inside_end = False
        if ans == "discard":
            if not res.ok:
                raise StageFailed(res.reason, **{**res.detail, **self._after_end()})
            return {"ending": "discarded", **self._after_end(), **res.detail}
        if not res.ok:
            # review 8, S-5: the refusal names what was not done and what may follow (the homing)
            raise StageFailed(res.reason, **{**res.detail, **self._after_end()})
        return {"ending": "saved", **self._after_end(), **res.detail}

    def _refused_rows_not_missing(self, listed) -> "list[dict]":
        """4.3.120: "Keep measuring" offers again the rows this sitting should read and did not
        (refused, or skipped, or refused and left to be read). In a Refine the run holds their
        earlier readings, so they are not among the missing ones (*listed*) and were passed over without a word."""
        have = {(r["page"], r["row"]) for r in listed}
        out = []
        rows = {(pg, k) for pg, st in self.row_status.items() for k, status in st.items()
                if status in ("failed", "skipped")}
        for pg, k in sorted(rows | set(self._open_refusals)):
            n = sum(1 for q in self._row_locs(pg, k)
                    if self.only_locs is None or q in self.only_locs)
            if n and (pg + 1, k + 1) not in have:
                out.append({"page": pg + 1, "row": k + 1, "patches": n})
        return out

    def dismiss_end(self) -> StepResult:
        """The later window's Esc or X on the ending: a withdrawal (measurement_exit_strategy
        note 8b). It takes the option that changes nothing: nothing is saved or discarded and
        NOTHING MOVES; the readings stay where they are and the ending can be asked again."""
        if self._gen is None or self._pending is None or self._pending.kind != Confirm.END:
            return self._result("end", Kind.REFUSED, "no_ending_open")
        gen, self._gen, self._pending = self._gen, None, None
        try:
            gen.close()
        except BaseException:         # noqa: BLE001
            pass
        self._gen_step = None
        self._go_page = None
        self.diag.log("ANSWER", "end: the ending was dismissed (nothing saved, nothing moved)")
        return StepResult("end", Kind.OK, "", self.state(), self.way_back(),
                          detail={"ending": "dismissed"})

    def save(self) -> StepResult:
        """The person's Save: the measurement becomes ``Run.measurement_ti3``, guarded as every
        measurement is (``MeasurementSession``: the run's earlier file copied to ``old/`` and
        C0 recorded first; the verdict of §3b after). A partial one is filed as partial; a later
        START with resume completes it. Never over a measurement the run already has, unless it
        is the partial this session completes. Sends nothing. The window then announces the
        file as after a hand measurement (``detail["announce"]``, the run's measurement)."""
        from workflow.measurement_session import MeasurementSession
        from workflow.measurement_state import can_resume
        # review 8, B-1: Save ends the session in the person's mind; whatever follows (only the
        # homing) asks the hands-off GO again, also when save() is called without end()
        self._go_page = None
        if self._gen is not None and not (self._gen_step == "end" and self._inside_end):
            # review 9, S-1: while the ending (M-END) is shown, only the person's answer to it
            # saves; a direct save() then would make the ending's own answer untrue
            return self._result("save", Kind.REFUSED, "another_step_waits_for_a_confirmation",
                                waiting_step=self._gen_step)
        if self.ended in ("saved", "discarded"):
            return self._result("save", Kind.REFUSED, self.ended)
        self._settle_open_refusals()
        res = self.measurement()
        if not res.ok:
            return replace(res, step="save")
        dest = Path(self.run.measurement_ti3)
        if dest.exists() and (self._base() is None
                              or Path(self._base()).resolve() != dest.resolve()):
            return self._result("save", Kind.REFUSED, "run_has_a_measurement_already")
        # review 8, S-4: earlier sessions whose filing was cut off before their result was
        # recorded are settled first (their filing note against the run's file AS IT IS NOW,
        # before this Save changes it)
        se.settle_filed_sessions(self.run, exclude=self.stamp)
        guard = MeasurementSession(dest, self._chart_ti2,
                                   getattr(self.run, "measurement_old_dir", self.run.old_dir))
        try:
            # review 8, S-4: a filing note (the measurement's checksum) in every session folder
            # that goes into this file BEFORE the run's file changes: a crash between the run's
            # .ti3 and session_result.json is then recognised at the next START as saved
            # A10 (4.3.50): who wrote it, into the assembled file's header, BEFORE the note
            # takes its checksum (the run's .ti3 is a copy of these very bytes)
            _stamp_provenance(self._assembly.path)
            self._stamp_row_speed(self._assembly.path)     # 4.3.54 (review M2)
            note = se.filing_note(self._assembly.path, self.stamp)
            for sdir in self._session_dirs():
                se.write_json_now(Path(sdir) / ms.FILING, note)
            guard.begin()
            if self.dual is not None:
                # DESIGN.md v2 §6 (S-5): the M1 / M2 files and the pass record of the measurement
                # this Save replaces go into the same dated old/ folder as its main file
                self._keep_conditions_in_old(dest, guard.archive)
            why = ms.file_into_run(self._assembly, self.run, may_replace=self._base())
        except OSError as exc:
            # review 8, S-5: a disk error never closes the table for sending: nothing reached
            # the run (one atomic replace), the readings stay in the session folder, the
            # homing stays offered (its own GO), Save may be asked again
            self.diag.log("INFO", f"the measurement could not be written into the run "
                                  f"({type(exc).__name__}); the readings stay in the session")
            return self._result("save", Kind.REFUSED, "measurement_not_written",
                                error=type(exc).__name__, readings_kept=True,
                                **self._after_end())
        if why:
            return self._result("save", Kind.REFUSED, why)
        try:
            outcome = guard.finish(resumed=self._base() is not None)
        except OSError as exc:
            # filed already (the run holds it); only the verdict could not be judged
            outcome = None
            self.diag.log("INFO", f"the saved measurement could not be judged "
                                  f"({type(exc).__name__})")
        self.ended = "saved"
        restored = bool(outcome is not None and outcome.restored)
        dual_filed = None
        if self.dual is not None and not restored:
            try:
                dual_filed = self._file_dual_conditions(dest)
            except (OSError, ValueError) as exc:
                dual_filed = {"conditions": None, "why": f"not_written_{type(exc).__name__}"}
                self.diag.log("INFO", f"M1 / M2 could not be filed ({type(exc).__name__}); "
                                      "the measurement (M0) is filed")
        detail = {"measurement": self._assembly.as_dict(), "announce": dest.name,
                  "verdict": outcome.verdict.value if outcome else None,
                  "before": outcome.before if outcome else None,
                  "after": outcome.after if outcome else None,
                  "added": outcome.added if outcome else None,
                  "restored": restored,
                  "message_id": outcome.message_id if outcome else None,
                  "archive": outcome.archive.parent.name if outcome and outcome.archive
                  else None,
                  "resume_next": (self._assembly.state == "partial"
                                  and can_resume(dest, self._chart_ti2))}
        if outcome is None:
            detail["verdict_not_judged"] = True
        if self.chosen_strips is not None:
            # ONLY THESE STRIPS (DESIGN.md v2 §4, §5): what the tab's words after Save need
            detail["chosen_unread"] = sorted(q for q in self._assembly.unread
                                             if q in self.chosen_strips)
            detail["read_without_the_page_check"] = self.rows_read_without_the_page_check()
        if dual_filed is not None:
            detail["dual"] = dual_filed
        # review 8, NOTE: "filed" is true only when the run keeps this measurement (a §3b
        # restore, M-TI3-SHRANK / M-TI3-EMPTY, put the earlier file back)
        result = {"filed": not restored, "state": self._assembly.state,
                  "verdict": detail["verdict"], "added": detail["added"],
                  "restored": restored}
        self.diag.write_json(ms.SESSION_RESULT, result)
        # review 8, M-4: the adopted earlier sessions ended in this measurement too; recorded
        # in their own folders, so the next START does not offer them as interrupted
        marked, not_marked = [], []
        for sdir in self._earlier_dirs:
            try:
                se.mark_saved_by(sdir, self.stamp, result)
                marked.append(sdir.name)
            except OSError as exc:
                not_marked.append(sdir.name)
                self.diag.log("INFO", f"an adopted session ({sdir.name}) could not be marked "
                                      f"saved ({type(exc).__name__})")
        if self._earlier_dirs:
            detail["adopted_marked_saved"] = marked
        if not_marked:
            detail["adopted_not_marked"] = not_marked
        self.diag.log("INFO", f"the measurement was saved into the run "
                              f"({self._assembly.state}, {self._assembly.read} readings, "
                              f"verdict {detail['verdict']})")
        # 2026-11-21 (the table owner's 4.3.54 page, proven on a real table): a Save ends the
        # sitting, so its result carries THE decision of what follows the end of a page
        # (``_after_end``: the homing when it can run), whichever path called it. Until now only
        # end() added it, and the window's replace path (the run held a measurement; the job's
        # own Save was refused, the earlier file archived, save() called directly) closed the
        # session with the arm out over the sheet and the aiming mode on
        detail.update(self._after_end())
        return self._result("save", Kind.OK, "", **detail)

    def discard(self) -> StepResult:
        """The person's Discard: nothing goes into the run's measurement, and these readings
        are never used by a later assembly. The session folder (its log and raw readings)
        STAYS in the run, marked (the coordinator's decision of 2026-11-17: diagnostics are
        worth keeping; the owner may change it); ``session_end.set_aside`` moves such folders
        into ``old/`` later, never deletes them."""
        self._go_page = None              # review 8, B-1: as for save()
        if self._gen is not None and not (self._gen_step == "end" and self._inside_end):
            # a step waiting for a confirmation (a GO, say) would read on into a discarded
            # session once answered; review 9, S-1: the ending's own question included (only
            # the person's answer to it discards then)
            return self._result("discard", Kind.REFUSED, "another_step_waits_for_a_confirmation",
                                waiting_step=self._gen_step)
        if self.ended == "saved":
            return self._result("discard", Kind.REFUSED, "saved_already")
        self.ended = "discarded"
        # review 8, S-2 (the coordinator's decision): the person dropped the measurement M-END
        # showed, which held the ADOPTED sessions' readings too: those are discarded with it
        # (folders kept, nothing deleted), and the result names every session set to discarded
        marked, not_marked = [], []
        folders = ([(self.diag.folder, "the person discarded the session", None)]
                   if self.diag.folder is not None else [])
        folders += [(sdir, "discarded with the session that had adopted it", self.stamp)
                    for sdir in self._earlier_dirs]
        for sdir, why, by in folders:
            try:
                se.mark_discarded(sdir, why, by=by)
                marked.append(Path(sdir).name)
            except OSError as exc:
                not_marked.append(Path(sdir).name)
                self.diag.log("INFO", f"a session ({Path(sdir).name}) could not be marked "
                                      f"discarded ({type(exc).__name__})")
        self.diag.log("INFO", "the readings were discarded: nothing was written into the "
                              "run's measurement")
        detail = {"session_folder_kept": True, "discarded_sessions": marked}
        if not_marked:
            detail["not_marked"] = not_marked
        detail.update(self._after_end())      # 2026-11-21: as for save(): the homing follows
        return self._result("discard", Kind.OK, "", **detail)

    # ---- what the next START finds (step 8) -------------------------------------------------
    def earlier_sessions(self) -> "list[dict]":
        """The run's earlier table sessions as this START finds them (saved, discarded,
        interrupted by a crash, a logout or a power cut, with or without a pending marker)."""
        if self.run is None:
            return []
        self._remove_leftovers()            # before anything is offered to be completed
        out = [e.as_dict() for e in se.earlier_sessions(self.run, exclude=self.stamp,
                                                        chart_ti2=self._chart_ti2)]
        for e in out:
            sdir = self.run.i1io_table_session_dir(e["stamp"])
            doc = read_unsure_rows(sdir)
            if doc.get("damaged"):
                e["unsure_note_damaged"] = True
            # (rows of another chart or another verification are not to be read again here)
            elif doc.get("not_kept") and (e["state"] == se.INTERRUPTED or (
                    e["state"] == se.EMPTY and not doc.get("told")
                    and not se.belongs_elsewhere(self.run, sdir, self._chart_ti2))):
                e["not_kept"] = [{"page": p, "row": r, "refused": doc["refused"][0][1]}
                                 for p, r in doc["rows"] if doc["refused"]]
        return out

    def told_not_kept(self, stamp: str) -> None:
        """The person read which rows of the earlier sitting *stamp* are not used, and nothing else
        of it is left: it is not said again."""
        sdir = self.run.i1io_table_session_dir(stamp)
        try:
            se.write_json_now(sdir / UNSURE_ROWS, dict(read_unsure_rows(sdir), told=True))
        except OSError:
            pass

    def adopt_earlier(self, stamp: str, replacing: bool = False) -> StepResult:
        """Complete an INTERRUPTED earlier session: its accepted readings become part of this
        session's measurement, and only the patches still missing (with the run's own partial
        measurement, if any) are read. Before any row is read; sends nothing.

        Fix round 10 (review 10, S-2): *replacing* = the person agreed at START to replace the
        run's measurement (M-REPLACE-*). That measurement then stays where it is, untouched,
        and is not built on; the Save refuses ``run_has_a_measurement_already`` and the window
        archives it only then, at the moment the new one is written. A Discard, an ending
        before anything is read, a crash or a quit leave the run as it was."""
        from workflow.measurement_state import Ti3State, classify
        if self.run is None or self._chart_ti2 is None:
            return self._result("adopt", Kind.REFUSED, "no_run")
        if self.ended is not None:
            return self._result("adopt", Kind.REFUSED, SESSION_ENDED)
        if any(self.row_status.values()):
            return self._result("adopt", Kind.REFUSED, "rows_read_already")
        if self.phase != "new":
            # review 8, S-3: the caps are derived at open() from what is to be read
            return self._result("adopt", Kind.REFUSED, "already_opened")
        try:
            sdir = self.run.i1io_table_session_dir(stamp)
        except ValueError:
            return self._result("adopt", Kind.REFUSED, "not_a_session")
        state = se.session_state(sdir, self.run.measurement_ti3) if sdir.is_dir() else None
        if stamp == self.stamp or state != se.INTERRUPTED:
            return self._result("adopt", Kind.REFUSED, "not_an_interrupted_session",
                                state=state)
        # review 12, M-2 / M-3: only a session read from this very chart, for this place (a
        # verification's date), is ever completed into it
        elsewhere = se.belongs_elsewhere(self.run, sdir, self._chart_ti2)
        if elsewhere:
            return self._result("adopt", Kind.REFUSED, elsewhere)
        live = Path(self.run.measurement_ti3)
        facts = classify(live, self._chart_ti2)
        if replacing and live.exists():
            base = None                    # replaced at Save, never built on
            self._replacing = True
        else:
            if facts.state is Ti3State.COMPLETE:
                return self._result("adopt", Kind.REFUSED, "run_has_a_complete_measurement")
            if live.exists() and facts.state is not Ti3State.PARTIAL:
                return self._result("adopt", Kind.REFUSED, "run_has_a_measurement_already",
                                    state=facts.state.value)
            base = live if facts.state is Ti3State.PARTIAL else None
        probe = self.run.i1io_table_session_dir(self.stamp) / f"adopted-{stamp}.ti3"
        a = ms.assemble(list(self._earlier_dirs) + [sdir], self._chart_ti2, probe,
                        base_ti3=base)
        if a.state not in ("complete", "partial"):
            return self._result("adopt", Kind.REFUSED, a.reason or "nothing_to_adopt")
        shape = ms.fields_shape(a.path) if a.path is not None else None
        if shape is not None and shape != shape_of_options(self.options_report.options):
            # review 9, S-2: the options already set would save other fields than these
            # readings hold; adopting them would make the session impossible to save
            return self._result("adopt", Kind.REFUSED, "options_change_the_fields",
                                builds_on=shape,
                                asked=shape_of_options(self.options_report.options),
                                field_options=list(FIELD_OPTIONS))
        self._earlier_dirs.append(sdir)
        self._adopted_shape = shape
        self._adopted_white = ms.white_of(a.path) if a.path is not None else None
        self._adopted = (set(a.unread), base)
        self._apply_locs()
        self.diag.log("INFO", f"an interrupted session ({stamp}) adopted: {a.read} readings, "
                              f"{len(a.unread)} patches still to read")
        return self._result("adopt", Kind.OK, "", read=a.read,
                            still_missing=len(self.only_locs or ()), state=a.state)

    def discard_earlier(self, stamp: str) -> StepResult:
        """An interrupted earlier session the person does not want: marked discarded (its
        folder stays, never used again). Sends nothing."""
        if self.run is None:
            return self._result("discard_earlier", Kind.REFUSED, "no_run")
        if self.ended is not None:
            return self._result("discard_earlier", Kind.REFUSED, SESSION_ENDED)
        try:
            sdir = self.run.i1io_table_session_dir(stamp)
        except ValueError:
            return self._result("discard_earlier", Kind.REFUSED, "not_a_session")
        if stamp == self.stamp or not sdir.is_dir() or se.session_state(
                sdir, self.run.measurement_ti3) in (se.SAVED, se.DISCARDED):
            return self._result("discard_earlier", Kind.REFUSED, "not_an_interrupted_session")
        if sdir in self._earlier_dirs:
            return self._result("discard_earlier", Kind.REFUSED, "adopted_already")
        se.mark_discarded(sdir, "discarded at a later START")
        return self._result("discard_earlier", Kind.OK, "")

    # ---- the write-ahead "table in use" markers (fix round 10, B-1) -------------------------
    def _write_in_use_markers(self) -> None:
        """Written when the USB is opened, before the first line: if the app is killed, the
        markers stay and the next START asks "switched off and on" before anything is sent.
        A marker holds the stamp only. A marker that cannot be written is logged; nothing
        else changes (close() of a running app acknowledges what it wrote)."""
        places = []
        if self.run is not None and self.stamp is not None:
            places.append(se.in_use_marker(self.run, self.stamp))
        if self.app_marker_place is not None and self.stamp is not None:
            folder, prefix = self.app_marker_place
            places.append(Path(folder) / se.app_in_use_name(prefix, self.stamp))
        for m in places:
            try:
                m.parent.mkdir(parents=True, exist_ok=True)
                m.write_text(json.dumps({"stamp": self.stamp, "what": se.IN_USE_WHAT}),
                             encoding="utf-8")
                self._in_use_markers.append(m)
            except OSError as exc:
                self.diag.log("INFO", f"the 'table in use' marker could not be written "
                                      f"({type(exc).__name__})")

    def _acknowledge_in_use_markers(self) -> None:
        for m in self._in_use_markers:
            try:
                se.acknowledged_path(m).write_text(
                    json.dumps({"acknowledged_by": "the job's close()"}), encoding="utf-8")
            except OSError:
                pass

    def rows_sitting_completed(self) -> bool:
        """4.3.52 (the owner: the yellow line under "Patch-by-patch mode (-p)" may go "after a
        measurement has been completed this way"): this sitting read in ROWS (strips) and
        completed it: Save ended it (``ended == "saved"``), nobody pressed Stop or reported a
        problem (``stop_pressed``, ``problems``, ``stopped_by_person``), and at least one page
        has every one of its rows ``read`` (``row_status``) with none of them read patch by patch
        instead (``strip_fallbacks``). Never raises."""
        try:
            if self.row_kind != "strip" or self.ended != "saved" or self.stop_pressed \
                    or self.problems or self.stopped_by_person:
                return False
            for pg, rows in self.row_status.items():
                n = sp.rows_on_page(self.sheet, pg)
                if n and len(rows) == n and all(v == "read" for v in rows.values()) \
                        and not self.strip_fallbacks.get(pg):
                    return True
            return False
        except Exception:      # noqa: BLE001 - when in doubt, not completed
            return False

    def _a_row_failed(self) -> bool:
        """A row failed, was skipped or was read again in this session."""
        return (any(v in ("failed", "skipped") for rows in self.row_status.values()
                    for v in rows.values())
                or any(self.rows_again.values()))

    def _ending_record(self, st: TableState, wb: str) -> dict:
        """2026-11-21: the exit path, what was sent at the end, the table's state left behind
        and what the next START does with it, from the table's own answers. Never raises."""
        try:
            d = self._table
            p = None if d is None else (d.position_now or d.last_read)
            path = self.exit_path or ("ended_" + self.ended if self.ended else
                                      "stopped" if self.stop_pressed or self.stopped_by_person
                                      else "fault" if self._fault_seen else "closed")
            homed = bool(d is not None and d.state == "b_done" and self.at_rest())
            if d is None or (d.motions_sent == 0 and not getattr(d, "mode_left_on", False)):
                nxt = "nothing_needed"
            elif st.movement_may_be_unfinished or st.strip_move_may_be_pending:
                nxt = "power_switch_first_then_start_up_brings_the_arm_home"
            elif st.link_lost:
                nxt = "reconnect_then_start_brings_the_arm_home"
            elif st.mode_on:
                nxt = "start_brings_the_arm_home_and_ends_the_aiming_mode"
            elif st.at_rest or homed:
                nxt = "nothing_needed"
            else:
                nxt = "start_brings_the_arm_home"
            return {"exit_path": path, "ended": self.ended or "no_ending",
                    "sent_at_close": "nothing", "homed_at_end": homed,
                    "last_homing": next((k for k, _t in reversed(d.timings) if k.startswith(
                        "i1")), None) if d is not None else None,
                    "mode_left_on": bool(st.mode_on), "arm": None if p is None else
                    [int(p[0]), int(p[1])], "arm_free": st.arm_free, "at_rest": st.at_rest,
                    "way_back": wb, "next_start": nxt,
                    "repaired_at_start": self.repaired_at_start,
                    "detours": len(self.detours)}
        except Exception:      # noqa: BLE001 - a record, never the job's concern
            return {"exit_path": self.exit_path or "unknown"}

    def _give_the_record_back(self, st) -> None:
        """A START that ended before its first aiming page, having moved nothing and read
        nothing, leaves the record it took as it found it (the next START judges it again,
        a0 included). Not when this START saw the table just switched on, another table, a
        fault, a problem report, a lost link or a movement that may be unfinished."""
        cand = self._reuse_candidate
        if cand is None or self._reuse_considered:
            return
        d = self._table
        why = None
        if st.moves_sent or any(self.row_status.get(pg) for pg in self.row_status):
            why = "it moved or read"
        elif self.problems or self._fault_seen or st.link_lost or st.movement_may_be_unfinished:
            why = "a fault, a problem or a lost link"
        elif d is not None and ra.switched_on_again(getattr(d, "a0_answer", None)):
            why = "the table was just switched on"
        elif d is not None and getattr(d, "memory_ident", None) is not None and \
                ra.ident_hash(d.memory_ident) != cand.get("ident"):
            why = "another table"
        self._reuse_candidate = None
        if why is None:
            ra.put(cand)
            self.diag.log("INFO", "this START ended before its first aiming page and moved and "
                                  "read nothing: the aiming points of the sitting "
                                  f"{cand.get('stamp')} stay kept for the next START")
        else:
            self.diag.log("INFO", "the aiming points of the sitting "
                                  f"{cand.get('stamp')} are no longer kept ({why})")

    def _leave_aims_for_later(self, st, wb) -> None:
        """4.3.118 (issue 129): a sitting that ended CLEANLY (saved, homed at its end, the arm at
        rest, no stop, no fault, no problem report, the link kept) leaves the last page's aims,
        when nothing voided, gave up or refused them, for a later START in this process. Every
        other ending leaves nothing (the job took the earlier record when it was built). Never
        raises."""
        why = None
        try:
            d = self._table
            snap = self._aims_snapshot
            er = self.ending_record or {}
            if ra.REUSE_AIMS and snap is None:
                self._give_the_record_back(st)
            if not ra.REUSE_AIMS or snap is None:
                return                    # nothing to keep, nothing said
            if self._snapshot_tainted or self.aims_void or snap["page"] in self._aims_refused:
                why = "aims_voided_given_up_or_refused"
            elif self.ended != "saved":
                why = f"ended_{self.ended or 'without_save'}"
            elif not (wb == WayBack.NONE and not self.problems and not self.stopped_by_person
                      and not self.stop_pressed and not self._fault_seen
                      and not st.movement_may_be_unfinished and not st.link_lost
                      and d is not None and d.closed_reason == "the session is over"):
                why = "the_ending_was_not_clean"
            elif not (er.get("homed_at_end") and er.get("at_rest")):
                why = "not_homed_at_the_end"
            elif not ra.ident_hash(getattr(d, "memory_ident", None)):
                why = "the_table_is_not_known"
            if why is None:
                kept = ra.record(ident=ra.ident_hash(d.memory_ident), place=ra.place_id(self.run),
                                 chart=ra.chart_sha(self._chart_ti2), page=snap["page"],
                                 aimed_way=snap["aimed_way"], readings=snap["readings"],
                                 stamp=self.stamp, aims_mm=snap["aims_mm"],
                                 read_on=self._read_on_aims)
                if self.first_i1pro:
                    kept = dict(kept, instrument=self.instrument_key)
                ra.put(kept)
                self.diag.log("INFO", f"the aiming points of page {snap['page'] + 1} are kept in "
                                      "this ChromIQ (not on disk) for a later START on the same "
                                      "sheet")
            else:
                self.diag.log("INFO", f"no aiming points are kept for a later START ({why})")
            self._reuse_note({"what": "kept" if why is None else "not_kept", "why": why,
                              "page": snap["page"] + 1, "from": self.stamp})
        except Exception as exc:      # noqa: BLE001 - in doubt, nothing is kept
            ra.put(None)
            self.diag.log("INFO", "no aiming points are kept for a later START "
                                  f"(not known: {type(exc).__name__})")

    # ---- close: sends nothing ----------------------------------------------------------------
    def close(self) -> StepResult:
        if self._gen is not None:
            self.cancel()
        if self.ended is None:
            # not ended by the person: the next START offers this sitting's readings
            self._settle_open_refusals()
        self._press_stop()
        self._press_join()
        self._close_readers()
        d = self._table
        if d is not None:
            d.close_for_sending("the session is over")
        st = self.state()
        wb = self.way_back()
        if st.strip_move_may_be_pending and self.run is not None and self.stamp is not None:
            try:
                marker = self.run.i1io_table_pending_marker(self.stamp)
                marker.parent.mkdir(parents=True, exist_ok=True)
                marker.write_text(sc.PENDING_TEXT + "\n", encoding="utf-8")
            except OSError:
                pass
        if st.strip_move_may_be_pending and self.app_marker_place is not None:
            # review 9, NOTE: and one app-level marker, so a START on another run or project
            # asks too (the stamp only; no path, no name)
            folder, prefix = self.app_marker_place
            stamp = self.stamp or time.strftime("%Y%m%d-%H%M%S")
            try:
                Path(folder).mkdir(parents=True, exist_ok=True)
                (Path(folder) / f"{prefix}{stamp}.json").write_text(
                    json.dumps({"stamp": stamp, "what": "a strip move may still wait"}),
                    encoding="utf-8")
            except OSError:
                pass
        if self.transport is not None:
            try:
                self.transport.close()
            except Exception:      # noqa: BLE001 - closing never raises
                pass
        # fix round 10 (B-1): the session ended through close(): its write-ahead markers are
        # acknowledged (a strip move that may still wait has its own marker above)
        self._acknowledge_in_use_markers()
        if d is not None and d.mode_on:
            # 4.3.50 fix round (MUST-1; the start-up analysis of 19 Nov 2026, 5.1): f0 is sent
            # only after a homing (the only place it is recorded: no recording shows f0 with the
            # arm out), so the table stays in its aiming mode. 2026-11-21: the next START finds
            # it there (a0 with bit 0x40, f4 01) and ends it with the homing, as i1Profiler does
            self.diag.log("INFO", "the table is left in its aiming mode: f1 was sent and no f0 "
                                  "(f0 is sent only after a homing); the next START brings the "
                                  "arm home and ends the mode, after the hands-off question "
                                  f"(arm last read {d.position_now})")
        if d is not None:
            self.diag.log("INFO", f"result: table {d.state or 'not asked'}; "
                                  f"{d.lines_sent} lines sent, {d.motions_sent} movements; "
                                  f"move times {[(k, round(t, 3)) for k, t in d.timings]}; "
                                  f"way back {wb}")
            self.diag.log("INFO", "the job has let go of the table's USB connection (nothing is "
                                  "sent when it does)")
        # 2026-12-01: no "do not ask after each step" offer any more (the option is removed)
        detail = {}
        # 2026-11-21: which way the sitting ended, what was sent at its end, the state the table
        # is left in and what the next START does about it (the app log carries it too)
        self.ending_record = self._ending_record(st, wb)
        self.diag.log("INFO", "the ending: " + json.dumps(self.ending_record, default=str))
        self._leave_aims_for_later(st, wb)
        if not (self.ended == "saved" and wb == WayBack.NONE and not self.problems
                and not self.stopped_by_person and not st.movement_may_be_unfinished
                and not st.link_lost and (d is None or d.closed_reason == "the session is over")):
            # 4.3.52: an ending that is not a clean Save keeps the lines before it
            self.diag.trip(f"the session ended: {self.ended or 'no ending'}, way back {wb}")
        if self.session_notes:
            self.diag.write_json("notes.json", self.session_notes)
        # step 8: the session's summary (beside summary.json, which the analysis script and
        # the log's RESULT blocks already carry): how it ended, and what it read
        if self.identity_tally:
            self.diag.log("DATA", "row identity, this sitting's rows: " + json.dumps(
                self.identity_tally, sort_keys=True))
        self.diag.write_json("session_summary.json", {
            "row_identity": dict(self.identity_tally),
            "rows_not_judged_before_the_question": self.rows_not_judged(),
            "job": JOB_VERSION, "ending": self.ended or "no_ending",
            "pages": len(self.sheet.get("pages", [])),
            "rows": {str(pg + 1): {str(r + 1): v for r, v in rows.items()}
                     for pg, rows in self.row_status.items()},
            "rows_read_again": {str(k + 1): v for k, v in self.rows_again.items()},
            "accepted_readings": self.accepted_in_this_session(),
            "calibration_place": self.cal_place, "problems": [p[0] for p in self.problems],
            "reports": self.reports, "way_back": wb,
            "adopted": [d.name for d in self._earlier_dirs],
            # item 80b: every automatic patch try and its end (only when there was one)
            **({"auto_patch_tries": list(self.auto_patch_tries)}
               if self.auto_patch_tries else {})})
        self.phase = "closed"
        if self.reach is not None:
            self._reach_save()
            self._write_reach_diag()
        self.diag.finish()
        self._say_where_the_arm_stood()
        return StepResult("close", Kind.OK, "", st, wb, detail=detail)


@dataclass(frozen=True)
class _CStep:
    """What Table._write checks while a job step writes its own lines (part C's CStep)."""
    key: str
    max_lines: int
    max_moves: int


def _cold_failure_kind(d: tbl.Table, exc: Doubt) -> str:
    """Tester 0.6.0's cold_failure_kind: link, not_sent, outside, refused, no_answer,
    bad_answer, after."""
    reason = str(exc)
    if reason.startswith(tbl.LINK_FAILED):
        return "link"
    if not d.start_up_sent:
        return "not_sent"
    if d.lines_sent == d.start_up_line_no:
        if d.start_up_took is not None and d.last_move == ("start_up", False):
            return "outside"
        if reason.startswith("the table refused i0"):
            return "refused"
        if reason.startswith("no answer to i0"):
            return "no_answer"
        return "bad_answer"
    return "after"


def _corner_patches_mm(sheet: dict, page: int, aims_mm) -> "list[tuple[float, float]]":
    """The patch nearest each mark, as the sheet lies on the table (mm): on a chart with
    corner brackets, the coloured corner patch beside each bracket (i1Profiler's charts are
    aimed at those)."""
    cells = [tuple(sc.sheet_table_mm(sheet, q["centre_mm"]))
             for st in sheet["pages"][page]["strips"] for q in st["patches"]]
    if not cells:
        return []
    return [min(cells, key=lambda c: math.dist(c, m)) for m in aims_mm]


def _aims_detail(sheet: dict, page: int, aims, aims_mm, readings, reason: str,
                 aim_at: str = sc.AIM_CENTRES) -> dict:
    """4.3.49 (the volunteer's run of 19 Nov 2026): what the refusal page needs to say WHY and
    WHAT TO DO, as numbers and ids only: the mark that lay outside and by how much, the two
    lengths that did not match, how far the sheet would have to lie elsewhere, and whether the
    aims fit the corner patches beside the crosses instead (the usual mix-up for someone who
    knows i1Profiler's charts). Nothing here changes what is refused."""
    out: dict = {}
    try:
        out["sheet_move"] = geo.sheet_move_advice(readings)
    except (TypeError, ValueError, IndexError):
        pass
    m = re.match(r"mark (\d) was aimed at X (-?\d+), Y (-?\d+)", reason)
    if m:
        out["outside_mark"] = int(m.group(1))
    m = re.match(r"marks (\d) and (\d) are ([0-9.]+) mm apart on the table but ([0-9.]+) mm "
                 r"on the sheet \(at most ([0-9.]+) mm", reason)
    if m:
        out["lengths"] = {"marks": [int(m.group(1)), int(m.group(2))],
                          "table_mm": float(m.group(3)), "sheet_mm": float(m.group(4)),
                          "allowed_mm": float(m.group(5))}
        try:
            scaled = geo.print_scale_hint(aims_mm, readings)
            if scaled is not None:
                out["scaled_percent"] = scaled          # words only (item 71 c)
        except (TypeError, ValueError, IndexError):
            pass
    m = re.match(r"the corner at mark 2 measures ([0-9.]+) degrees", reason)
    if m:
        out["corner_deg"] = float(m.group(1))
    if aims and all(a.get("target") in ("cross", "bracket") for a in aims):
        try:
            corners = _corner_patches_mm(sheet, page, aims_mm)
            if (len(corners) == 3 and not geo.lengths_fit(aims_mm, readings)
                    and geo.lengths_fit(corners, readings)):
                out["aimed_at"] = "corner_patches"
        except (KeyError, IndexError, TypeError, ValueError):
            pass
    elif aims and all(a.get("target") == "patch" for a in aims):
        # AIM AT (Beta, 2026-11-29): the mix-up of the two ways. Centres aimed while the
        # corners were expected (or the reverse) put every mark half a patch off on both
        # axes: the sides are a whole patch long or short, so this is always refused. The
        # refusal names it; it never switches the way by itself
        out["aim_at"] = aim_at
        try:
            other = sc.AIM_CENTRES if aim_at == sc.AIM_CORNERS else sc.AIM_CORNERS
            other_mm = [tuple(sc.sheet_table_mm(sheet, a["page_mm"]))
                        for a in sc.aims_of(sheet, page, other)]
            if not geo.lengths_fit(aims_mm, readings) and geo.lengths_fit(other_mm, readings):
                out["aimed_at"] = ("patch_centres" if other == sc.AIM_CENTRES
                                   else "patch_corners")
        except (KeyError, IndexError, TypeError, ValueError, sc.PlanRefused):
            pass
    return out


def _rows_beyond(sheet: dict, page: int, aims_mm, readings) -> dict:
    """For refused aims (nothing moves): which rows could not be reached as the sheet lies."""
    try:
        al = geo.fit_model(aims_mm, readings)
        fit = page_fit(sheet, page, al)
    except (geo.AlignmentRefused, geo.AreaRefused, ValueError, KeyError, IndexError,
            ZeroDivisionError):
        return {}
    return {"spot_outside_rows": fit["spot_outside_rows"],
            "rows_outside_list": fit["rows_outside_list"]}


class _PatchFailed(Exception):
    """A reading that failed (``retry``: the reader is alive and on the patch)."""

    def __init__(self, reason: str, retry: bool = False, **detail):
        super().__init__(reason)
        self.reason, self.retry, self.detail = reason, retry, detail


class _RowFailed(Exception):
    def __init__(self, reason: str, loc: str):
        super().__init__(reason)
        self.reason, self.loc = reason, loc


def _working_condition_file(ti3, cond: str, in_step: bool = False) -> "Path | None":
    """The M1 / M2 file of a WORKING file of a sitting (a row's own .ti3, or the measurement put
    together in the sitting's folder): always in ``conditions/`` beside that very file, where the
    reading program writes a row's. Never by ``Run.condition_dir_of``: that is the rule for
    MEASUREMENTS, and it sends everything under ``verifications/`` to the run's one
    ``verifications/conditions/``, so until 4.3.118 no row of a verification read patch by patch
    with the dual scan found its files. *in_step*: only when the file is there and holds the
    very readings of *ti3*, else None."""
    import workflow.i1pro3_conditions as ic
    key = ic.data_block_hash(ti3)
    if key is None:
        return None
    f = Path(ti3).parent / ic.CONDITION_DIRNAME / f"{key}-{cond}.ti3"
    return f if not in_step or ic.sibling_in_step(ti3, f) else None


#: a dual row read patch by patch whose reading program could not write its M1 / M2 (reading it
#: again ends the same way: the window does not offer it)
NOT_WRITTEN = "dual_conditions_not_written"

# ---- 2026-11-29 (option C of the wavelength study): one wavelength scale on the table --------
#: The i1Pro 2 corrects its own wavelength scale at a calibration (X-Rite's reference LED, which
#: ArgyllCMS reads the same way). Every table row is a NEW reading program that does not
#: calibrate: it restores ArgyllCMS's calibration file. When that restore fails it reads with the
#: instrument's FACTORY scale, about 1 nm off the calibrated one on the instruments measured, and
#: until now nothing stopped it (the helper's "wavelength" event, source "factory", was a log line
#: only). Such a row is refused before anything moves, and the job calibrates again (the
#: existing calibration at home, which makes a new LED fit); nothing new is sent to the table.
WL_FACTORY = "row_wavelength_factory"
#: ...and when a row is refused for its wavelength scale (factory, or a kept dual tile of another
#: scale) right after a calibration made for that very reason, calibrating once more would end
#: the same way: no new calibration is asked for, and the row's words say so (no loop)
WL_AGAIN = "row_wavelength_again"
#: item 49: the dual tile kept for this white was read through filters of another wavelength
#: offset than this row's reader uses (more than 0.20 nm apart; the helper's restore word
#: "other_wavelength"), or kept by an earlier ChromIQ that did not note it
#: ("wavelength_not_recorded"). The job calibrates again, which keeps a tile of the scale the
#: rows then use (the strip tile at exactly that offset, the patch-by-patch tile within 0.03 nm
#: on the owner's real sittings)
DUAL_TILE_WL = "dual_calibration_other_wavelength"
DUAL_TILE_WL_WORDS = ("other_wavelength", "wavelength_not_recorded")
#: how long a strip row's reader is given to report its wavelength scale after it opened the
#: instrument (the helper prints it right after "tscan_instrument", in the same moment); a reader
#: that says nothing in that time is not refused for it (the log says "not reported")
WL_EVENT_WAIT_S = 2.0

#: the longest exception message the logs carry (the rest is cut, with "...")
ERROR_MESSAGE_MAX = 300


def error_words(exc: BaseException) -> dict:
    """An unexpected exception for the logs (4.3.57, item 36): ``message`` (one line, the home
    folder as ``~`` so no user name is written, at most ERROR_MESSAGE_MAX characters), ``at``
    (the innermost code line as ``file.py:line function``, the file name only) and ``text``
    (``Type: message (at)``). Never raises."""
    try:
        msg = " ".join(str(exc).split())
        home = str(Path.home())
        if home and home != "/":
            msg = msg.replace(home, "~")
        if len(msg) > ERROR_MESSAGE_MAX:
            msg = msg[:ERROR_MESSAGE_MAX] + "..."
    except Exception:      # noqa: BLE001
        msg = ""
    at = ""
    try:
        tb = exc.__traceback__
        while tb is not None and tb.tb_next is not None:
            tb = tb.tb_next
        if tb is not None:
            code = tb.tb_frame.f_code
            at = f"{Path(code.co_filename).name}:{tb.tb_lineno} {code.co_name}"
    except Exception:      # noqa: BLE001
        at = ""
    text = type(exc).__name__ + (f": {msg}" if msg else "") + (f" ({at})" if at else "")
    return {"message": msg, "at": at, "text": text}


def _default_reader(folder, name, patches, calibrate, extra_args, log):
    """ChromIQ's own helper for the i1Pro 2, through the app's helper path (reader.py's
    helper_path: core.resource_path), reading patch by patch: ``--json [options] -v -c 1 [-N]
    -p <row chart>``, as tester 0.6.0's Readers.spot started it."""
    return rd.SpotReader(rd.helper_path(), folder, name, patches, log, calibrate,
                         extra_args=tuple(extra_args))


class HelperWithoutButtonWait(Exception):
    """The helper's build string has no button wait (2026-11-17a and older)."""


def _default_press_factory(folder, log):
    """The real helper's button wait (round B), only when its build carries it: an older
    helper is never started for it (``reader.press_wait_supported``)."""
    if not rd.press_wait_supported():
        raise HelperWithoutButtonWait()
    return rd.PressWaiter(rd.helper_path(), folder, log)


def _alive(w) -> "bool | None":
    try:
        return bool(w.alive())
    except Exception:      # noqa: BLE001
        return None


def _close_quietly(w) -> None:
    try:
        w.close()
    except Exception:      # noqa: BLE001 - closing never raises
        pass


def _default_scan_reader(folder, log, extra_args=()):
    """ChromIQ's own helper in its table-scan mode (round B, strip rows). *extra_args*: what
    the job adds to its command line (the dual scan's ``--i1io-table-dual``). 4.3.57 (item
    34): this wrapper once took no *extra_args*, so a dual scan read in rows stopped with a
    TypeError on every real table while the simulated factory, which took it, hid the gap
    (tests/i1io_table/test_4357_real_factories_take_what_the_job_passes.py)."""
    return rd.ScanReader(rd.helper_path(), folder, log, extra_args=tuple(extra_args))


def _is_i1pro2(model) -> bool:
    m = str(model or "")
    return "i1 Pro 2" in m or "i1Pro 2" in m


#: scan.run_row's clean failures (before the scan move, or after it with the arm at the row's
#: end) as ids (the first match wins)
def _row_speed_of(scan_plan) -> "tuple[float, bool]":
    """(the factor a strip row's speed came from, whether it was read with a border narrower
    than the safe one) from its plan's speed note; a re-plan at ChromIQ's own speed after a
    refusal counts at 1.00 (4.3.54, the row speed mark)."""
    note = getattr(scan_plan, "speed_note", None) or {}
    factor = float(note.get("factor", 1.0)) if not note.get("refused") else 1.0
    fast = bool(note.get("edge_mm") is not None and note.get("rule_edge_mm") is not None
                and note["edge_mm"] < note["rule_edge_mm"] - 1e-9 and not note.get("refused"))
    return factor, fast


_STRIP_CLEAN_IDS = (
    ("the free arm moved", "free_arm_moved_between_two_readings"),
    ("the plan was refused", "strip_plan_refused"),
    ("you did not confirm the first move", "first_visit_declined"),
    ("the instrument reader is not running", "strip_reader_not_running"),
    ("the instrument's lights-off failed", "strip_lights_off_failed"),
    ("c4 answered", "strip_c4_not_recorded"),
    ("the move to the row start took", "movement_late_but_arrived"),
    ("the arm stands beside the row start", "arrived_beside_the_target"),
    ("the instrument is not ready to fire", "strip_instrument_not_ready"),
    ("the instrument reads with", "strip_instrument_not_ready"),
    ("the scan move was refused by the program's own checks", "strip_move_refused_here"),
    ("scan move refused", "strip_move_refused_by_the_table"),
    # 4.3.54 (review M1): the a3 answer named another speed than the scan move sent
    ("the table ran another speed than was sent", "strip_speed_not_as_sent"),
    ("the scan move ran and the arm is at the row end, but the instrument did not deliver",
     "strip_instrument_delivered_nothing"),
)


def _save_pass(outdir: str, res) -> "list[str]":
    """A dual row's UV pass: its plan and result (its readings are the helper's own files)."""
    p = Path(outdir) / (res.plan.name + ".plan_and_result.json")
    try:
        p.write_text(json.dumps(res.as_dict(), indent=1, default=str), encoding="utf-8")
    except OSError:
        return []
    return [p.name]


def _write_json(path: Path, data) -> None:
    try:
        Path(path).write_text(json.dumps(data, default=str), encoding="utf-8")
    except OSError:
        pass


def _strip_clean_id(why: str) -> str:
    for prefix, rid in _STRIP_CLEAN_IDS:
        if why.startswith(prefix):
            return rid
    return "strip_failed"


def _default_helper_check() -> "str | None":
    """The helper can be started (read only): it exists and may be run."""
    import os
    path = rd.helper_path()
    if not path.exists():
        return "helper_missing"
    if not os.access(path, os.X_OK):
        return "helper_not_runnable"
    return None


def _stamp_provenance(path) -> None:
    """A10 (4.3.50): CHROMIQ_VERSION and the helper's build into the header of a measurement
    file the job writes (a file on disk; nothing is sent to the table). Never raises."""
    try:
        from workflow.chartread_engine import helper_build_cached
        from workflow.ti3_provenance import stamp
        stamp(path, helper_build_cached() or None)
    except Exception:      # noqa: BLE001
        pass
