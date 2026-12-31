# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""The Measure tab's window that drives the X-Rite i1iO 2 table (build step 9, 2026-11-17).

Inside the EXISTING Beta "X-Rite i1iO support" (``workflow.i1io.support``): START MEASUREMENT on
a chart made for an i1iO 2 with an i1Pro 2 opens this window, in Manual and in Guided alike. The
IMPORT module stays the place for measurements made in i1Profiler. With the Beta off nothing here
is imported (the Measure tab asks ``workflow.i1io.support.i1io_enabled()`` first).

What the window does, and what it never does:

* It drives the table only through the job (``workflow.i1io.table.job.TableJob``), which owns
  every safety rule: the allow-list, the caps, the hands-off GO, the stops, the true state. The
  window shows the job's questions, passes the person's answers, and shows the job's true state
  after every step. It never talks to the table itself.
* The job's steps run in a worker thread (``_JobWorker``), so the GUI thread is never blocked:
  Stop and Report a problem stay pressable while a line is on its way (the job is built for
  ``stop_at_next_pause()`` and ``report_problem()`` from another thread).
* No button is a default, so Enter never answers a question (STEP8_NOTES: no confirmation has a
  default). No native QMessageBox: the questions are pages of this one window. No slot is a
  lambda that captures ``self`` on a child's signal (CLAUDE.md): each connection is a bound
  method.
* Every text is the §M catalogue's (``workflow.measurement_messages``, M-I1IO-DRIVE-*, proposed
  texts shown as Knut ruled on 2026-10-14); button labels and short state lines go through
  ``tr()``.

The job is imported lazily (``default_job_factory``), only after START on such a chart; the
on-screen driver of this step replaces ``JOB_FACTORY`` with the simulated table the tests use, so
no USB device is ever opened by a driver.
"""
from __future__ import annotations

import functools
import json
import logging
import sys
import re
import threading
import time
from pathlib import Path

from PyQt6.QtCore import QEvent, QObject, QRunnable, Qt, QThreadPool, QTimer, pyqtSignal, pyqtSlot
from PyQt6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFrame, QGridLayout, QHBoxLayout, QLabel,
                             QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout,
                             QWidget)

from core.i18n import tr

log = logging.getLogger(__name__)

#: the version of M-I1IO-DRIVE-CONSENT's text; a changed text raises it and asks again (2: the
#: volunteer's results of 17 Nov 2026 in "What has been tried"; 3: 4.3.50, the first real page,
#: the first row from the free arm, the homing at the ending, no mark-3 check; 4: 4.3.52, the
#: reader's facts, "Guided, step by step measurement" and its countdown, the switch-off alarm,
#: M-I1IO-DRIVE-CONSENT-GUIDANCE). DECIDED BY US, NOT BY THE OWNER: raising it shows the consent
#: page once more to every user of the table Beta (3 here puts 4.3.51's behaviour back, and the
#: reader consent is then asked even with the guidance off: job.CONSENT_WITH_READER_FACTS;
#: 5: 2026-11-30, "Guided, step by step measurement" is OFF by default, and
#: M-I1IO-DRIVE-CONSENT-GUIDANCE said so, with a tick for the person's own value).
#: 2026-12-01 (Basti): the option "Guided, step by step measurement" is removed, and with it the
#: page's guidance paragraph and tick. The version STAYS 5: removing a paragraph gives the person
#: nothing new to consent to, and the table owner has just confirmed version 5. The sentence "The
#: arm also goes into parts of the table it has not visited before, and towards the front in
#: small steps, without asking." (from the removed help, safety review) was added to
#: M-I1IO-DRIVE-CONSENT-GUIDANCE on the same day WITHOUT asking for consent again: it says what
#: version 5 already covered for a measurement with the guidance off.
CONSENT_VERSION = 5
CONSENT_KEY = "i1io_table_consent_given"
#: 4.3.52: "Keep the table's detailed log" (Preferences > Beta), read once at START
EXTRA_LOG_KEY = "i1io_table_extra_logging"
#: 4.3.54: "Row speed" (Preferences > Beta), a factor on a strip row's speed, read once at START
ROW_SPEED_KEY = "i1io_table_row_speed_factor"
#: 4.3.52: the tables (their salted keys, reach.table_key: no serial) on which a measurement in
#: rows was completed (TableJob.rows_sitting_completed), comma-separated; and the key of the
#: table connected last. The Measure tab's line under "Patch-by-patch mode (-p)" is not shown
#: for a table on that list (rows_note_retired)
ROWS_DONE_KEY = "i1io_table_rows_completed_on"
LAST_TABLE_KEY = "i1io_table_last_key"
#: 4.3.52 (design3 F8): THE SWITCH-OFF ALARM. Decided by us, not by the owner. False (the
#: default, as measurement_window_sounds.md W-3 and core/sound.py's master switch say): the
#: alarm is the "Instrument error" sound through the user's own sound settings, so it is silent
#: while "Play sounds during measurement" is off (the default) or the sound is set to Off.
#: True: it plays even then, with the bundled "error" sound (the design's proposal; the owner
#: decides: it contradicts W-3).
ALARM_IGNORES_SOUND_SETTING = False
ALARM_SOUND = "INSTRUMENT_ERROR"
ALARM_REPEAT_MS = 3000
ALARM_FOR_MS = 60000
#: where the i1Pro 2 is calibrated: the table's tile unless the person chose the own tile in
#: Preferences > Beta or from the panel's first page (never asked: the volunteer's table of
#: 17 Nov 2026 gave whites 0.13 dE00 apart, and i1Profiler calibrates on the table's tile). The
#: job still asks its question every time (it never answers it itself); the panel answers it
#: from this.
CAL_KEY = "i1io_table_calibration_place"
CAL_PLACES = ("table tile", "own tile")
#: the only chart the window drives (STEP4_PROPOSAL section 2): an i1iO 2 with an i1Pro 2
CHART_TABLE, CHART_HEAD = "i1iO 2", "i1Pro 2"

#: THE QUIET MODE'S PRESENTATION (the owner, 2026-11-18): "After the first measurement with the
#: table went well and the user confirmed he does not want to be asked those questions every
#: time i want the left panel in the measure tab to look the same as for the handheld devices
#: [...] for the other instruments we are using pop up windows when something needs the users
#: attention ... i would like to keep things similar actually." With "ask after each step" OFF
#: the tab keeps its own layout and every question of this window opens as a pop-up
#: (:class:`TablePopup`); with it ON the reviewed panel is shown, unchanged. The ONE switch:
#: False puts every START back on the panel.
QUIET_POPUPS = True
PRESENTATION_PANEL, PRESENTATION_POPUPS = "panel", "popups"
#: where the person last moved the pop-up ("x,y" in screen points), for the session and across
#: sessions
#: (4.3.122: a new name. Under the old one, "i1io_table_popup_pos", the middle of the screen could be
#: stored without anybody having dragged the pop-up there; nothing tells such a place from a real one)
POPUP_POS_KEY = "i1io_table_popup_place"
#: 4.3.122: a move the window server makes this soon after a pop-up opens is not the person's (seconds)
POPUP_SETTLE_S = 1.0
#: the pop-up's width (it stands over the Measure tab's left column, beside the chart preview)
POPUP_MIN_W, POPUP_MAX_W = 380, 560
#: the widest a pop-up gets so that its answers stay in one row (then they are stacked). 1000,
#: not 900 (4.3.52 release): the widest German page needed 897 px on screen and the Russian one
#: about 916; a 1280 px screen still has 280 px beside it (_popup_width also keeps 80 px of the
#: screen free). tests/i1io_table/test_4352_every_popup_page_fits_the_cap.py measures every page
#: in every language against it.
POPUP_WIDE_MAX_W = 1000
#: 4.3.119 (issue 129): the small aiming window's width, before its buttons ask for more
POPUP_AIM_W = 440
#: the same with the offer of the last aiming points: more text, so wider and lower (at most as
#: wide as the left column)
POPUP_AIM_OFFER_W = 540
#: the sound a pop-up plays as it opens (measurement_window_sounds.md, rule W-1: a warning or an
#: error window sounds as it appears; a question that is part of the normal flow, like the
#: hand path's "Calibrate the instrument" or the pause after a page, makes none): a row that
#: could not be read as "Patch read failed" does, everything that refused or stopped the table as
#: the instrument windows do
POPUP_SOUND = {
    "row_failed": "STRIP_FAIL", "row_failed_strip": "STRIP_FAIL",
    "refused": "INSTRUMENT_ERROR", "stopped": "INSTRUMENT_ERROR",
    "open_refused": "INSTRUMENT_ERROR", "error": "INSTRUMENT_ERROR",
    "usb_missing": "INSTRUMENT_ERROR", "stored_white_refused": "INSTRUMENT_ERROR",
    "white_later_refused": "INSTRUMENT_ERROR",
    "pending_marker": "INSTRUMENT_ERROR",
    # the row identity check asks whether the right piece lies on the table
    "row_identity": "INSTRUMENT_ERROR",
    # fix round, S-1 (awaiting confirmation): the countdown before the arm moves with the
    # guidance off, as its pop-up opens (W-1), through the person's sound settings: Knut's
    # "attention" sound (measurement_window_sounds.md §4b)
    "countdown": "INSTRUMENT_ERROR",
}


#: REVIEW 14, S-1: an answer that IS the hands-off confirmation (QUESTIONS.md: its page asks the
#: person to take the hands away, and the arm moves at once after it) is taken only once its page
#: has been on screen this long: a click meant for the window before (the second click of a double
#: click on Aimed, say) can never move the arm. The button shows as not yet ready meanwhile, in
#: its own size. The instrument's button keeps the same minimum (job.BUTTON_MIN_MS).
HANDS_OFF_READY_MS = 600
HANDS_OFF_LABELS = (
    "Go", "Start the table, my hands are away",
    "The page is laid, and my hands are away from the table",
    "Make this move, my hands are away", "As described, my hands are away",
    "Go forward carefully, my hands are away", "Bring the arm home, my hands are away")
#: REVIEW 14, S-3: the pages after whose answer the arm moves at once; as a pop-up each carries
#: the one-line switch-off sentence itself (the tab's line stands behind the pop-up)
MOVES_AT_ONCE_PAGES = ("go", "start_up", "sheet_laid", "first_visit", "report_after_step",
                       "home_at_end", "home_not_now", "home_at_start", "repair_at_start",
                       # 4.3.57 (item 10): the countdown with the guidance off (the arm moves
                       # when it ends) ends with the same line
                       "countdown")
#: REVIEW 14, M-1: the ways back that mean a move may still be waiting, or a movement (or the
#: start-up) was never reported as finished: "Switch the table off now" is the first thing shown,
#: and no later page hides or contradicts it
#: 4.3.50 (safety review 449, SHOULD-2): the ends of the table part inside a creep step that
#: get their own page (M-I1IO-DRIVE-FRONT-STOPPED)
FRONT_STOP_IDS = ("table_answered_a_status", "table_refused_a_line", "table_did_not_answer")


def front_stop_what(rid: str, beyond_known_front: bool = True) -> str:
    """What happened at the creep step, in plain words, one case each (true for that case).
    4.3.50 fix round (review SHOULD-4): the end of the arm's travel is named as a likely cause
    only for a step beyond the ground the arm is known to have reached (*beyond_known_front*)."""
    if not beyond_known_front:
        if rid == "table_answered_a_status":
            return tr("During one of the small 5 mm steps towards the front of the table, the "
                      "table answered with an error code instead of reporting the step "
                      "finished. The arm has reached this place before, so the end of its range of "
                      "movement is not the likely cause."
                      "")
        if rid == "table_refused_a_line":
            return tr("The table refused the command for one of the small 5 mm steps towards "
                      "the front of the table. ChromIQ cannot tell whether the arm moved before "
                      "that.")
        return tr("The table did not answer one of the small 5 mm steps towards the front of "
                  "the table: it never reported the step finished. The motor may still be "
                  "trying to move the arm.")
    if rid == "table_answered_a_status":
        return tr("During one of the small 5 mm steps towards the front of the table, the table "
                  "answered with an error code instead of reporting the step finished. Most likely "
                  "the arm reached the end of its range of movement there."
                  "")
    if rid == "table_refused_a_line":
        return tr("The table refused the command for one of the small 5 mm steps towards the "
                  "front of the table. ChromIQ cannot tell whether the arm moved before that, "
                  "or whether it stands at the end of its range of movement.")
    return tr("The table did not answer one of the small 5 mm steps towards the front of the "
              "table: it never reported the step finished. The arm may have reached the end of its "
              "range of movement there"
              ", and the motor may still be trying to move it.")


def _xy_text(p) -> str:
    if not p:
        return tr("no position")
    return tr("X {x}, Y {y} (in tenths of a millimetre)").format(x=int(p[0]), y=int(p[1]))


SWITCH_OFF_WAYS = ("switch_off_pending", "switch_off_unfinished", "link_lost_switch_off_first",
                   "cold_way_out")


def switch_off_line() -> str:
    """The one-line switch-off sentence (the same words as the tab's own line)."""
    return tr("To stop the arm at once, switch the table off at its power switch.")


def stop_button_qss(selector: str = "QPushButton", own_size: bool = True) -> str:
    """The table's Stop look (review 10, M-3): red, the strongest control while anything can
    move. Shared by the asking-mode panel's Stop and, in quiet mode, the Measure tab's Stop while
    a table session is open (review 14, S-4: there *own_size* False keeps the tab's button in
    the size its row gives it, so START keeps its room)."""
    size = " font-size: 15px; letter-spacing: 1px; padding: 6px 18px;" if own_size else ""
    return (f"{selector} {{ background: #c62828; color: #ffffff;"
            f" border: 1px solid #8e1b1b; border-radius: 6px; font-weight: 700;{size} }}"
            f"{selector}:hover {{ background: #b71c1c; }}"
            f"{selector}:pressed {{ background: #8e1b1b; }}")


#: the role each answer has in the pop-up's button box (by its English label, compared through
#: tr()), as the hand path's windows give theirs: the application's style orders the roles for
#: the platform; the AcceptRole answer is filled in the Measure tab's accent and is the default;
#: a DestructiveRole one is never filled (ui.default_button); every other answer is plain
_ACCEPT_LABELS = (
    "I understand, drive my table", "Start", "Start the table, my hands are away", "Go",
    "The page is laid, and my hands are away from the table", "It moves freely", "Aimed",
    "Go forward carefully, my hands are away", "Make this move, my hands are away",
    "I switched it off and on",
    "As described, my hands are away", "Open the instrument", "Ready", "Seated",
    "Read it again", "Read it again as a strip", "Save and stop",
    "Go on", "Next step", "Bring the arm home", "Bring the arm home, my hands are away",
    "Complete it", "Continue", "Measure the rest that way", "Calibrate again",
    "Table's tile", "Yes. Start the table")
_REJECT_LABELS = ("Not now", "Cancel", "No", "Back", "End this step", "Leave it there",
                  "I will move the sheet", "Keep measuring", "Not sure", "End measurement")
_DESTRUCTIVE_LABELS = ("Discard and stop", "Discard it", "Send nothing more")


#: answers whose role depends on the page (review 14, S-2: after a clean strip measurement the
#: offer's neutral answer "Not now" stands where Close stands, and "Yes, make strips the
#: default" is a plain answer beside it, never the filled one)
_PAGE_ROLES = {("done", "Not now"): "accept", ("done", "Yes, make strips the default"): "action"}


def answer_role(label: str, alone: bool = False, page: str = ""):
    """The QDialogButtonBox role of one answer of the pop-up (*alone*: the page's only
    answer, which is then its confirming one, as "Close" in the hand path's windows)."""
    R = QDialogButtonBox.ButtonRole
    if alone:
        return R.AcceptRole
    for (pg, english), role in _PAGE_ROLES.items():
        if pg == page and label == tr(english):
            return R.AcceptRole if role == "accept" else R.ActionRole
    if label in {tr(x) for x in _DESTRUCTIVE_LABELS}:
        return R.DestructiveRole
    if label in {tr(x) for x in _ACCEPT_LABELS}:
        return R.AcceptRole
    if label in {tr(x) for x in _REJECT_LABELS} or label == tr("Close"):
        return R.RejectRole
    return R.ActionRole


def measure_tab_accent() -> str:
    """The Measure tab's accent, as its own windows are tinted (``tint_dialog_primary``)."""
    try:
        from ui.tabs.tab_measure import _TAB_COLOR
        return _TAB_COLOR
    except Exception:      # noqa: BLE001 - the tab's value, as written there
        return "#56d6a5"


def presentation_for(settings) -> str:
    """The presentation a START uses: the pop-ups (every START is unguided since 2026-12-01),
    the panel only with QUIET_POPUPS off. Decided at START."""
    if QUIET_POPUPS:
        return PRESENTATION_POPUPS
    return PRESENTATION_PANEL

# the job's result kinds (``workflow.i1io.table.job.Kind``), by value: the job is not imported here
OK, REFUSED, STOPPED, NEEDS = "ok", "refused", "stopped", "needs_confirmation"
REPORT = "report_after_step"


# ---- which charts the window drives ----------------------------------------------------------

def table_place(chart_ti2):
    """Where a table measurement of *chart_ti2* is saved, by the chart's run type (round A,
    the owner: "it just has to save the measurement in the correct folder for every runtype
    with the correct name"): a profiling run's chart (``runs/<run>/``) its ``Run``; the
    calibration chart (``<project>/cal/``) the project's ``Calibration``; a run's shared
    verification chart (``runs/<run>/verifications/``) its ``VerificationChart``. Decided by
    the chart's folder, as the hand path decides a calibration (``_chart_is_calibration``).
    None for any other place. Path only; nothing is read or created."""
    try:
        from core.file_manager import Calibration, Run, VERIFICATIONS_DIRNAME
        chart = Path(chart_ti2)
        folder = chart.parent
        if folder.name == "cal":
            return Calibration(folder.parent)
        if folder.name == VERIFICATIONS_DIRNAME and folder.parent.parent.name == "runs":
            return Run.for_dir(folder.parent).verification_chart()
        if folder.parent.name == "runs":
            return Run.for_dir(folder)
    except Exception:      # noqa: BLE001 - not a place the table measures into
        return None
    return None


def dual_patch_by_patch_minutes(sheet, only_locs=None) -> "tuple[int, int, int] | None":
    """Item 71 b: (patches, from, to minutes) when the rows of *sheet* are too short for the dual
    scan's strips, so that the table reads them patch by patch, and that takes some time; None
    otherwise. Never raises."""
    try:
        from workflow.i1io.table import spot as sp
        n = sp.dual_rows_too_short(sheet, only_locs)
        low, high = (int(round(n * s / 60.0)) for s in sp.DUAL_SPOT_PATCH_S)
        return (n, low, high) if high >= 5 else None
    except Exception:      # noqa: BLE001 - never in the way of a START
        log.debug("i1iO table: the dual rows were not looked at", exc_info=True)
        return None


def drivable_sheet(chart_ti2) -> "dict | None":
    """The side file of a chart this window drives, or None (then START keeps today's window).

    A chart of every run type (round A): a profiling run's, the calibration chart, a run's
    verification chart (``table_place``), and only when the chart's own side file names an
    i1iO 2 with an i1Pro 2. Reads the side file only; never raises."""
    try:
        chart = Path(chart_ti2)
        if table_place(chart) is None:
            return None
        name = chart.name[:-4] if chart.name.lower().endswith(".ti2") else chart.stem
        side = chart.with_name(name + ".i1io.json")
        if not side.is_file():
            return None
        sheet = json.loads(side.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return None
    if not isinstance(sheet, dict):
        return None
    if sheet.get("table_model") != CHART_TABLE or sheet.get("head_model") != CHART_HEAD:
        return None
    if not sheet.get("pages"):
        return None
    return sheet


def consent_given(settings) -> bool:
    try:
        return int(settings.get(CONSENT_KEY, 0) or 0) >= CONSENT_VERSION
    except (TypeError, ValueError):
        return False


def row_speed_factor(settings) -> float:
    """4.3.54: "Row speed" (1.00 = ChromIQ's own choice; 0.50 to 2.00)."""
    from core.i1io_row_speed import clean
    try:
        return clean(settings.get(ROW_SPEED_KEY, 1.0))
    except Exception:      # noqa: BLE001 - the default
        return 1.0


def row_speed_for(sheet: dict, factor: float) -> "tuple[float, str]":
    """``(the factor this chart is read with, what to say)``: a "Row speed" above 1.00 never acts
    on a chart whose patches are shorter along the strip than `table_facts.ROW_SPEED_FROM_MM`
    (9.5 mm): it is 1.00 there, and said (M-I1IO-ROW-SPEED-NOT-USED). A factor of 1.00 or below
    acts on every chart. Decided BEFORE the table is opened, so the wire gate and the rows agree."""
    from workflow.i1io.table_facts import ROW_SPEED_FROM_MM
    try:
        along = float((sheet or {}).get("patch_mm")[1])
        if not along > 0.0:
            raise ValueError(along)
    except (TypeError, ValueError, IndexError):
        # no patch length to go by: never faster than ChromIQ's own speed
        return min(factor, 1.0), ""
    if factor <= 1.0 + 1e-9 or along >= ROW_SPEED_FROM_MM.value - 1e-9:
        return factor, ""
    from core.i18n import decimal_text as d
    from workflow import measurement_messages as M
    return 1.0, M.M_I1IO_ROW_SPEED_NOT_USED.render(
        factor=d(factor, 2), mm=d(round(along, 2)), from_mm=d(ROW_SPEED_FROM_MM.value))[1]


def extra_logging(settings) -> bool:
    """4.3.52: "Keep the table's detailed log" (on by default: the data is still needed)."""
    try:
        return bool(settings.get(EXTRA_LOG_KEY, True))
    except Exception:      # noqa: BLE001 - the default
        return True


def rows_note_retired(settings, key: "str | None" = None) -> bool:
    """True when a measurement in rows has been completed on the table *key* (None: the table
    connected last). False while no table is known (the safe default: the line shows)."""
    try:
        k = key if key is not None else str(settings.get(LAST_TABLE_KEY, "") or "")
        done = [x for x in str(settings.get(ROWS_DONE_KEY, "") or "").split(",") if x]
        return bool(k) and k in done
    except Exception:      # noqa: BLE001 - the safe default
        return False


def _remember_table_after(win, job) -> None:
    """4.3.52: after a sitting: the table connected last, and, when it completed a measurement
    in rows, that table on the list (the app log says so once). Never raises."""
    try:
        key = getattr(getattr(job, "reach", None), "key", None)
        if not key:
            return
        s = win._settings
        s.set(LAST_TABLE_KEY, key)
        if job.rows_sitting_completed() and not rows_note_retired(s, key):
            done = [x for x in str(s.get(ROWS_DONE_KEY, "") or "").split(",") if x]
            s.set(ROWS_DONE_KEY, ",".join(done + [key]))
            from core.app_log import line
            line("table rows note retired", why="a measurement in rows was completed on this "
                 "table", pages_read=len(job.row_status))
    except Exception:      # noqa: BLE001
        pass


def consent_version_given(settings) -> int:
    try:
        return int(settings.get(CONSENT_KEY, 0) or 0)
    except (TypeError, ValueError):
        return 0


#: the place used while the person has not chosen one
CAL_PLACE_DEFAULT = "table tile"
#: D-4b: the table's stored white tile values, ON by default (the owner, 2026-11-18)
STORED_WHITE_KEY = "i1io_table_stored_tile_white"


def calibration_place(settings) -> str:
    """The place the table's i1Pro 2 is calibrated: the stored choice, else the table's
    tile."""
    try:
        v = str(settings.get(CAL_KEY, "") or "")
    except Exception:      # noqa: BLE001 - not readable: the default
        return CAL_PLACE_DEFAULT
    return v if v in CAL_PLACES else CAL_PLACE_DEFAULT


#: item 80b (Preferences > Beta, ON by default since 2026-11-30, Basti after the owner's first
#: real-table run): a strip row refused only for its readings is read patch by patch by itself,
#: once. A person who switched it off keeps it off: the box writes the key only when it changes
AUTO_PATCH_KEY = "i1io_table_auto_patch_fallback"


def auto_patch_fallback(settings) -> bool:
    try:
        return bool(settings.get(AUTO_PATCH_KEY, True))
    except Exception:      # noqa: BLE001 - the default: on
        return True


def stored_tile_white(settings) -> bool:
    try:
        return bool(settings.get(STORED_WHITE_KEY, True))
    except Exception:      # noqa: BLE001 - the default: on (the owner, 2026-11-18)
        return True


def stored_white_reason(why: str) -> str:
    """The words for why the table's stored white tile values were not used (D-4b)."""
    words = {
        "stored_white_not_readable": tr(
            "the table did not give ChromIQ those values when it was opened"),
        "stored_white_not_a_white_tile": tr(
            "the values the table holds there do not look like those of a white tile"),
        "stored_white_no_tile_reading": tr(
            "the reading of the table's white tile that ChromIQ needs for them did not work"),
        "stored_white_too_far_from_the_reading": tr(
            "they differ too much from what the i1Pro 2 read on the table's white tile"),
        "stored_white_needs_spectral_values": tr(
            "this measurement keeps no spectral values (the option -n is on), and the values "
            "can only be applied to a spectrum"),
        # 4.3.122, a first i1Pro only
        "stored_white_standard_not_known": tr(
            "ChromIQ could not tell in which colour standard this i1Pro measures"),
    }
    return words.get(why, tr("ChromIQ could not use them"))


def _calibrate_if_needed(job):
    """4.3.53: the job call for "Skip initial calibration (-N)" at a START (as a hand
    measurement with -N: calibrate only when the instrument asks for it)."""
    return functools.partial(job.calibrate, if_needed=True)


def table_reach_store():
    """4.3.49: where the tables' remembered reaches are kept (workflow.i1io.table.reach): one
    value in ChromIQ's settings, sandboxed by CHROMIQ_SETTINGS_FILE like every other. Each load
    and save makes its own AppSettings, so the job's thread may use it."""
    from core.settings import AppSettings
    from workflow.i1io.table import reach as rc

    def load() -> str:
        return str(AppSettings().get(rc.SETTINGS_KEY, "") or "")

    def save(text: str) -> None:
        AppSettings().set(rc.SETTINGS_KEY, text)
    return rc.ReachStore(load, save)


def default_job_factory(sheet: dict, page: int, run, stamp: str, guided: bool,
                        extra_logging: bool = True, consent_version: int = 0):
    """The real job: ChromIQ's own USB route, the real helper, the app-level marker place.
    4.3.52: *guided* is "Guided, step by step measurement" (the job owns what OFF means)."""
    from workflow.i1io.table import job as J
    from workflow.i1io.table_settle import app_marker_place
    from core.app_nap import latency_critical
    # 4.3.53 fix round (waits review M1): ArgyllCMS's lamp wait from Preferences > Beta reaches
    # the table's patch-by-patch readings, as it reaches a hand measurement
    from core import instrument_waits as _iw
    from core.settings import AppSettings
    _s = AppSettings()
    lamp_ms = _iw.to_ms(_iw.LAMP_OFF, _s.get(_iw.LAMP_OFF.key, _iw.LAMP_OFF.default_s))
    # after 4.3.54 (second fix round, V2): the i1Pro 2's own field reaches the table too; the
    # driver picks by the model it opens (an original i1Pro in the arm keeps the i1Pro field)
    lamp2_ms = _iw.to_ms(_iw.I1PRO2_LAMP_OFF, _s.get(_iw.I1PRO2_LAMP_OFF.key,
                                                    _iw.I1PRO2_LAMP_OFF.default_s))
    return J.TableJob(sheet, page, run=run, stamp=stamp, guided=guided,
                      app_marker_place=app_marker_place(), latency_guard=latency_critical,
                      reach_store=table_reach_store(), extra_logging=extra_logging,
                      consent_version=consent_version, lamp_off_ms=lamp_ms,
                      lamp_off_i1pro2_ms=lamp2_ms)


#: replaced by the on-screen driver (and the tests) with the simulated table
JOB_FACTORY = default_job_factory


def table_can_dual(caps) -> bool:
    """Read only: can this helper do the i1Pro 2 dual scan on the table (its
    ``i1io_table_dual`` word among *caps*)? A plain question for code outside the
    table package (the verification mode line, 4.3.76): it sends nothing to a
    table and builds no table object."""
    from workflow.i1io.table import dual_rows as dl
    return dl.CAPABILITY in set(caps or ())


def table_dual_setup(plan, caps):
    """The i1Pro 2 dual scan on the table (2026-11-18, a first try): START's plan
    (``workflow.dual_scan.session.Plan``, dual) as the job's ``dual_rows.DualSetup``; None when
    this helper cannot do the dual scan on the table (no ``i1io_table_dual`` word)."""
    if not table_can_dual(caps):
        return None
    from workflow.i1io.table import dual_rows as dl
    return dl.DualSetup(tuple(plan.args()), float(plan.choice.value), plan.choice.source,
                        plan.chosen, "table")


def usb_status():
    """(ok, message id) of the USB library, read only (no device is touched)."""
    try:
        import core.usb_library as usb_library
        st = usb_library.table_usb_status()      # review 13, S-6: what can be loaded decides
    except Exception:      # noqa: BLE001 - said, never a crash
        return False, "M-I1IO-DRIVE-USB-MISSING"
    if st.ok:
        return True, ""
    return False, usb_library.MESSAGE_FOR_PROBLEM.get(st.problem, "M-I1IO-DRIVE-USB-MISSING")


#: replaced by the tests; the driver keeps the real (read-only) check
USB_STATUS = usb_status


def new_stamp() -> str:
    return time.strftime("%Y%m%d-%H%M%S")


def unique_stamp(run, now: "str | None" = None) -> str:
    """A session stamp no session of *run* has yet: two STARTs in the same second get
    ``_2``, ``_3`` (the form ``Run.i1io_table_session_dir`` accepts), never one folder."""
    base = now or new_stamp()
    stamp, n = base, 1
    try:
        while run is not None and run.i1io_table_session_dir(stamp).exists():
            n += 1
            stamp = f"{base}_{n}"
    except (ValueError, OSError, AttributeError):
        return base
    return stamp


def stamp_text(stamp: str) -> str:
    """"2026-11-17 14:00" from a session stamp (numbers only: the same in every language)."""
    try:
        return f"{stamp[0:4]}-{stamp[4:6]}-{stamp[6:8]} {stamp[9:11]}:{stamp[11:13]}"
    except (TypeError, IndexError):
        return str(stamp)


# ---- words for the job's ids --------------------------------------------------------------------

def in_pieces(sheet) -> bool:
    """Whether the chart's pages are pieces of a larger sheet that is cut (its side file says it)."""
    return bool(isinstance(sheet, dict) and isinstance(sheet.get("sheet"), dict))


def piece_choice_label(kind: str, value: str) -> "str | None":
    """The button of `choice_label` that speaks of the piece on a chart in pieces, else None."""
    return {
        ("sheet_laid", "yes"): tr("The piece is laid, and my hands are away from the table"),
        ("row_identity", "right"): tr("It is the right piece, and it was not moved"),
        # 4.3.118 (issue 129): the aiming points of the last measurement used again
        ("aimed", "same place"): tr("Piece not moved"),
    }.get((kind, value))


def choice_label(kind: str, value: str) -> str:
    """The button for one choice of one confirmation."""
    labels = {
        # final fix round, M-1: the answers that are the hands-off confirmation say so (their
        # page asks the person to take the hands away and names the move that follows)
        ("start_up", "yes"): tr("Start the table, my hands are away"),
        ("start_up", "i1profiler"): tr("Not now"),
        # 4.3.52: the unguided page's answers (M-I1IO-DRIVE-START-UP-ARM)
        ("start_up_arm", "yes"): tr("Yes. Start the table"),
        ("start_up_arm", "arm out"): tr("No, the arm is out over the table"),
        ("start_up_arm", "i1profiler"): tr("Not now"),
        ("go", "yes"): tr("Go"),
        ("go", "back"): tr("Back"),
        ("sheet_laid", "yes"): tr("The page is laid, and my hands are away from the table"),
        # review 10, M-3: the panel has ONE Stop (the footer's); an answer that only ends
        # the step on screen says so
        ("sheet_laid", "stop"): tr("End this step"),
        ("arm_felt", "free"): tr("It moves freely"),
        ("arm_felt", "holds"): tr("It does not move"),
        ("arm_felt", "not sure"): tr("Not sure"),
        ("aimed", "aimed"): tr("Aimed"),
        # 4.3.118 (issue 129): shown only on the first aiming page that offers it
        ("aimed", "same place"): tr("Sheet not moved"),
        ("aimed", "stop"): tr("End this step"),
        # 4.3.50: ONE front question; "go on" is the hands-off confirmation (its page says so)
        ("front_choice", "back"): tr("I will move the sheet"),
        ("front_choice", "go on"): tr("Go forward carefully, my hands are away"),
        ("first_visit", "yes"): tr("Make this move, my hands are away"),
        ("first_visit", "no"): tr("No"),
        ("pending_marker", "switched off and on"): tr("I switched it off and on"),
        ("pending_marker", "stop"): tr("Not now"),
        ("ready_to_open", "yes"): tr("Start"),
        ("ready_to_open", "stop"): tr("Not now"),
        # 4.3.48: the arm is not at its resting place (an earlier stop left it out)
        ("ready_to_open", "arm out"): tr("The arm is out"),
        ("report_after_step", "as described"): tr("As described, my hands are away"),
        ("report_after_step", "something wrong"): tr("Something was wrong"),
        ("report_after_step", "not sure"): tr("Not sure"),
        ("reader_consent", "yes"): tr("Open the instrument"),
        ("reader_consent", "no"): tr("No"),
        ("calibration_place", "own tile"): tr("Its own white tile"),
        ("calibration_place", "table tile"): tr("Table's tile"),
        ("calibration_place", "stop"): tr("End this step"),
        ("calibration_own_tile", "ready"): tr("Ready"),
        ("calibration_own_tile", "stop"): tr("End this step"),
        ("calibration_reseated", "seated"): tr("Seated"),
        ("calibration_reseated", "stop"): tr("End this step"),
        ("row_failed", "again"): tr("Read it again"),
        ("row_failed", "skip"): tr("Skip it"),
        ("row_failed", "stop"): tr("End this step"),
        ("row_failed_strip", "again"): tr("Read it again as a strip"),
        ("row_failed_strip", "patch by patch"): tr("Read it patch by patch"),
        # 4.3.54: offered once per page, after its second row the row placement check refused
        ("row_failed_strip", "rest patch by patch"): tr("Rest patch by patch"),
        ("row_failed_strip", "skip"): tr("Skip it"),
        ("row_failed_strip", "stop"): tr("End this step"),
        ("row_identity", "right"): tr("It is the right sheet, and it was not moved"),
        ("row_identity", "stop"): tr("End measurement"),
        ("end_of_session", "save"): tr("Save and stop"),
        ("end_of_session", "discard"): tr("Discard and stop"),
        ("end_of_session", "keep measuring"): tr("Keep measuring"),
    }
    return labels.get((kind, value), value)


#: the answer that withdraws a question (End measurement pressed while it is open): the choice
#: that moves nothing
WITHDRAW = {"go": "back", "sheet_laid": "stop", "aimed": "stop", "front_choice": "back",
            "first_visit": "no", "pending_marker": "stop",
            "ready_to_open": "stop", "reader_consent": "no", "calibration_place": "stop",
            "calibration_own_tile": "stop", "calibration_reseated": "stop",
            "row_failed": "stop", "row_failed_strip": "stop", "row_identity": "stop",
            "start_up": "i1profiler",
            "arm_felt": "not sure"}

#: the pages that show one of the JOB's questions (answered through ``job.answer`` or the
#: report, which keep the hands-off rule themselves); every other page's buttons tell the job
#: that a question was answered (final fix round, M-1). 4.3.50: the mark-3 check is gone
JOB_QUESTION_PAGES = frozenset({
    "pending_marker", "ready_to_open", "start_up", "go", "sheet_laid", "arm_felt", "aimed",
    "front_choice", "first_visit", "reader_consent", "calibration_place",
    "calibration_own_tile", "calibration_reseated", "row_failed", "row_failed_strip",
    "row_identity", "end_of_session", "report_after_step", "home_at_end",
    # 4.3.50 fix round: the homing's question, still open after "Not now"
    "home_not_now",
    # 4.3.52: the job's START_UP question, as the unguided page asks it
    "start_up_arm"})

#: the job's refusals that are the person's own Stop taking effect
STOP_REASONS = ("stopped_before_the_next_move", "stopped_between_patches",
                "stopped_at_a_creep_pause", "stopped_before_the_strip",
                "stopped_before_the_uv_pass")

#: the choices the window offers (the job's ``CHOICES``, in the order shown; "skip" at the free
#: arm is not offered: every answer but "free" ends the alignment the same way)
SHOWN_CHOICES = {"arm_felt": ("free", "holds", "not sure"),
                 # ONE way to end, always in the same place (the coordinator, 2026-11-25): the
                 # footer's "End measurement" withdraws the question with its own "stop" (WITHDRAW)
                 # and goes to the ending; the question itself has one answer
                 "row_identity": ("right",),
                 # 4.3.51 (review of 4.3.50): the page explains "Go forward carefully, my hands
                 # are away" first, and the app shows a page's confirming answer first (its
                 # dialogs use the Windows button order on every platform, main.py; the table's
                 # pop-ups place it by role, first): so does the panel now, on this page
                 "front_choice": ("go on", "back")}


def strips_named(rows: "list[dict]", pages: int = 1, pieces: bool = False) -> str:
    """Rows as their strips' letters: "A, C", on a chart of several pages "page 1: A, C; page 2:
    B" (the table's "row" is the chart's strip)."""
    by: "dict[int, list[str]]" = {}
    for r in rows:
        by.setdefault(int(r["page"]), []).append(str(r["strip"]))
    if int(pages or 1) <= 1:
        return ", ".join(s for v in by.values() for s in v)
    return "; ".join((tr("piece {n}: {strips}") if pieces else tr("page {n}: {strips}")).format(
        n=k, strips=", ".join(v)) for k, v in sorted(by.items()))


#: 4.3.120: the pages that may lead to an ending or to the way home: they say first which rows
#: would be lost there (`TableJob.rows_unsure`)
UNSURE_PAGES = frozenset({"stopped_by_you", "refused", "stopped", "after_problem", "ending_closed"})


def one_of(msg, n: int, **kw) -> "tuple[str, str]":
    """*msg* rendered for *n* rows: one row has its own words (`Message.body_one`)."""
    return msg.render(**{msg.count_key or "count": int(n)}, **kw)


def names_joined(names: "list[str]") -> str:
    """"A", "A and B", "A, B and D"."""
    return names[0] if len(names) == 1 else tr("{first} and {last}").format(
        first=", ".join(names[:-1]), last=names[-1]) if names else ""


def row_ranges(rows, label=None) -> str:
    """Rows of one page in short: "1\u20133 and 5", or by *label* (a row's number: its printed
    name): "A\u2013C and E"."""
    name = label or str
    out: "list[list[int]]" = []
    for r in sorted({int(x) for x in rows}):
        if out and r == out[-1][-1] + 1:
            out[-1].append(r)
        else:
            out.append([r])
    parts: "list[str]" = []
    for g in out:
        parts += [name(g[0]), name(g[1])] if len(g) == 2 else [
            name(g[0]) if len(g) == 1 else f"{name(g[0])}\u2013{name(g[-1])}"]
    return names_joined(parts)


def _counted(text: str, pieces: bool = False, several: bool = False) -> str:
    """Rows named by their number, where no label is printed beside them: what the number counts."""
    if several:
        return (tr("{rows} (counted from the first row of the piece)") if pieces else
                tr("{rows} (counted from the first row of the page)")).format(rows=text)
    return (tr("{row} (counted from the first row of the piece)") if pieces else
            tr("{row} (counted from the first row of the page)")).format(row=text)


def rows_named(rows: "list[dict]", pages: int = 1, pieces: bool = False, label=None) -> str:
    """Rows ("page" and "row", from 1) in short, with their page on a chart of several: "page 1:
    A\u2013C; page 2: H". *label*(page, row): the name printed beside a row, "" where none is."""
    by: "dict[int, list[int]]" = {}
    for r in rows:
        by.setdefault(int(r["page"]), []).append(int(r["row"]))
    out = []
    for p, v in sorted(by.items()):
        names = {r: str(label(p, r) or "") for r in v} if label is not None else {}
        text = row_ranges(v, names.get if names and all(names.values()) else None)
        if label is not None and not all(names.values()):
            text = _counted(text, pieces, len(set(v)) > 1)
        out.append({"page": p, "strip": text})
    return strips_named(out, pages, pieces)


def rows_not_kept_text(rows: "list[dict]", pages: int = 1, pieces: bool = False,
                       label=None) -> str:
    """Which rows were read but not kept (`TableJob.rows_not_kept`); "" without any."""
    if not rows:
        return ""
    from workflow import measurement_messages as M
    # (one paragraph per refused row: "Row {row} could not be read" is said of one row)
    by: "dict[tuple, list[dict]]" = {}
    for r in rows:
        by.setdefault((r["page"], r["refused"]), []).append(r)
    return "\n\n".join(one_of(
        M.M_I1IO_DRIVE_ROWS_NOT_KEPT, len({r["row"] for r in some}),
        rows=rows_named(some, pages, pieces, label),
        row=row_text(page, refused, pieces, label))[1]
        for (page, refused), some in sorted(by.items()))


def row_text(page, row, pieces: bool = False, label=None) -> str:
    """One row for a sentence that says "row {row}": its printed label ("D"), its number and what it
    counts where none is printed, its number alone without *label* (`rows_named`)."""
    if label is None or not isinstance(row, int) or not isinstance(page, int):
        return str(row)
    return str(label(page, row) or "") or _counted(str(row), pieces)


def rows_not_judged_text(rows: "list[dict]", pages: int = 1, pieces: bool = False,
                         label=None) -> str:
    """What the ending says about rows read before the question that could not be judged
    (`TableJob.rows_not_judged`); "" without any."""
    if not rows:
        return ""
    from workflow import measurement_messages as M
    return one_of(M.M_I1IO_DRIVE_ROWS_NOT_JUDGED, len(rows), strips=strips_named(
        rows, pages, pieces) if label is None else rows_named(rows, pages, pieces, label))[1]


def row_identity_page(d: dict, pieces: bool = False, label=None) -> "tuple[str, str]":
    """The title and text of the question whether the right sheet lies on the table (the row
    identity check). *d*: the job's detail (row, page, pages, other). *pieces*: the chart's pages
    are pieces of a larger sheet. *label*: `row_text`."""
    from workflow import measurement_messages as M
    other = str(d.get("other") or "").split()
    tail = ""
    if len(other) == 2 and other[0] == "row":
        tail = tr("; they look like row {n}").format(n=row_text(
            d.get("page"), int(other[1]) if other[1].isdigit() else other[1], pieces, label))
    elif len(other) == 2 and other[0] == "page":
        tail = (tr("; they look like piece {n}") if pieces else
                tr("; they look like page {n}")).format(n=other[1])
    if pieces:
        return M.M_I1IO_DRIVE_OTHER_OF_PIECES.render(page=d.get("page", "?"), other=tail)
    if int(d.get("pages") or 1) > 1:
        return M.M_I1IO_DRIVE_OTHER_PIECE.render(page=d.get("page", "?"), other=tail)
    return M.M_I1IO_DRIVE_OTHER_SHEET.render(other=tail)


def step_done_text(step: str, detail: dict, page: "int | None" = None,
                   reason: str = "", patches: "list | None" = None,
                   pieces: bool = False, label=None) -> str:
    """What the step that just ran did, for M-I1IO-DRIVE-REPORT's first paragraph. *page*
    (1-based) when the step's own result does not name it (a row that failed and was ended:
    found on screen, the text said "page ?"). *reason*: the step's refusal, when it ended
    without reading its row (review 11, S-4: a failed row was reported as read). *pieces*: the
    chart's pages are pieces of a larger sheet. *label*: `row_text`."""
    if step == "read_row":
        pg = detail.get("page") or page or "?"
        row = row_text(pg, detail.get("row", "?"), pieces, label)
        status = detail.get("status", "")
        if detail.get("check_patches") and (reason in STOP_REASONS
                                            or reason == "stopped_by_person"):
            return (tr("The arm moved over piece {page} to the patches ChromIQ reads to check "
                       "the aiming points, but the check was not finished, because you pressed "
                       "Stop.") if pieces else
                    tr("The arm moved over page {page} to the patches ChromIQ reads to check "
                       "the aiming points, but the check was not finished, because you pressed "
                       "Stop.")).format(page=pg)
        if reason in STOP_REASONS or reason == "stopped_by_person":
            return (tr("The arm moved along row {row} of piece {page}, but the row was not "
                       "read to its end, because you pressed Stop.") if pieces else
                    tr("The arm moved along row {row} of page {page}, but the row was not "
                       "read to its end, because you pressed Stop.")).format(row=row, page=pg)
        if reason == "stopped_after_failed_check_patches" or (
                detail.get("check_patches") and reason):
            return (tr("The arm moved over piece {page} to the patches ChromIQ reads to check "
                       "the aiming points; the check did not pass.") if pieces else
                    tr("The arm moved over page {page} to the patches ChromIQ reads to check "
                       "the aiming points; the check did not pass.")).format(page=pg)
        if status in ("failed", "skipped") or reason == "stopped_after_a_failed_row" \
                or (reason and status != "read"):
            return (tr("The arm moved along row {row} of piece {page}; the row could not be "
                       "read.") if pieces else
                    tr("The arm moved along row {row} of page {page}; the row could not be "
                       "read.")).format(row=row, page=pg)
        if detail.get("row_kind") == "strip":
            return (tr("The arm drove along row {row} of piece {page} while the instrument "
                       "read it as a strip, and ChromIQ found its patches in the readings.")
                    if pieces else
                    tr("The arm drove along row {row} of page {page} while the instrument read "
                       "it as a strip, and ChromIQ found its patches in the "
                       "readings.")).format(row=row, page=pg)
        return (tr("The arm moved along row {row} of piece {page} and read its patches.")
                if pieces else
                tr("The arm moved along row {row} of page {page} and read its "
                   "patches.")).format(row=row, page=pg)
    if step == "align" and reason and detail.get("arm_at_rest"):
        step = "park"                 # stopped after its homing, before the way out
    elif step == "align" and reason and detail.get("aims_taken") is False:
        return tr("The arm moved to the place where you aim it, and the table let go of it. The "
                  "aiming was not finished.")
    if patches and step == "align":
        return tr("The arm moved to the place where you aim it, the table let go of it, and "
                  "you aimed it at patches {a}, {b} and {c}.").format(
            a=patches[0], b=patches[1], c=patches[2])
    return {
        "start_up": tr("The table started, the way i1Profiler starts a table that was just "
                       "switched on."),
        "park": tr("The arm made its recorded homing at its resting place."),
        "align": tr("The arm moved to the place where you aim it, the table let go of it, and "
                    "you aimed it at the three marks."),
        "creep": tr("The arm moved slowly towards the front of the table, 5 mm at a time."),
    }.get(step, tr("The table did the step that was described."))


def rows_read_line(page, pages, read, rows, pieces: bool = False) -> str:
    """"Page 1 of 2: 3 of 22 rows read." with its singular (review 11, NOTE); "Piece" on a chart in
    pieces."""
    if pieces:
        return (tr("Piece {page} of {pages}: {read} of 1 row read.") if rows == 1 else
                tr("Piece {page} of {pages}: {read} of {rows} rows read.")).format(
            page=page, pages=pages, read=read, rows=rows)
    if rows == 1:
        return tr("Page {page} of {pages}: {read} of 1 row read.").format(
            page=page, pages=pages, read=read)
    return tr("Page {page} of {pages}: {read} of {rows} rows read.").format(
        page=page, pages=pages, read=read, rows=rows)


def corner_text(corner: str) -> str:
    return {"top-left": tr("the one at the top left"),
            "bottom-left": tr("the one at the bottom left"),
            "bottom-right": tr("the one at the bottom right"),
            "top-right": tr("the one at the top right")}.get(corner, tr("as printed"))


def option_text(flag: str, why: str) -> str:
    """One line of M-I1IO-DRIVE-OPTIONS / -OPTION-REFUSED: the option and why."""
    names = {
        "-T": tr("Patch consistency tolerance (-T)"),
        "-B": tr("Bidirectional strip reading"),
        "-b": tr("Bidirectional strip reading"),
        "strip": tr("Patch-by-patch mode (-p) is off"),
        "-F": tr("Spectral filter (-F)"),
        "-x": tr("External values (-x)"),
        "-l": tr("Save Lab (-l)"),
        "-L": tr("Save Lab and XYZ (-L)"),
        "-n": tr("No spectral values (-n)"),
        "-H": tr("High resolution spectral mode (-H)"),
    }
    whys = {
        "the_table_knows_where_each_patch_is": tr(
            "the table knows where each patch is, so no strip is recognised"),
        "no_meaning_for_spot_readings": tr("the table reads one patch at a time"),
        "i1pro2_refuses_every_filter": tr("the i1Pro 2 cannot measure with a filter"),
        "external_values_not_with_the_table": tr(
            "values from another program cannot be combined with the table"),
        "fields": tr("the earlier readings were measured with another setting"),
        # review 12, S-2: every reason the table job can give has a sentence
        "xrga_value_unknown": tr(
            "the calibration standard (-A) has a value ChromIQ does not know, so it is not "
            "passed on"),
        "option_unknown_to_the_table_job": tr(
            "the table measurement does not know this option, so it does not measure with it"),
        "the_table_check_picks_its_own_i1pro2": tr(
            "ChromIQ checks for itself which i1Pro 2 sits in the table's arm"),
        "the_reader_always_reports_the_instrument": tr(
            "ChromIQ always records which instrument it reads with"),
        "the_table_moves_the_instrument": tr("the table moves the instrument"),
        "no_recogniser_the_table_reads_by_position": tr(
            "the table knows where each patch is, so no strip is recognised"),
        "no_ruler_is_read_in_the_arm": tr("no ruler is read while the instrument sits in the "
                                          "table's arm"),
        "the_spot_reader_does_not_use_the_lights": tr(
            "the instrument's lights are not used for readings on the table"),
        "the_button_is_not_used_on_the_table": tr(
            "the instrument's button is not used on the table"),
        "only_an_i1pro2_is_driven": tr(
            "the table measures only with an i1Pro 2 or an i1Pro of the first generation"),
        "a_second_pass_is_filed_by_step_8": tr(
            "a second pass is not read by the table yet"),
        # round B's strip reasons (integration for 4.3.45: each with a sentence, review 12 S-2)
        "xrga_not_with_strip_rows": tr(
            "when the table reads rows as strips, ChromIQ cannot convert the readings to "
            "another calibration standard. To measure with it, tick “Patch-by-patch mode (-p)”"),
        "the_strip_reading_has_no_high_resolution": tr(
            "when the table reads rows as strips, the instrument reads in standard resolution, "
            "so this measurement is made without high resolution"),
        "strip_rows_a_first_try_not_confirmed_on_a_real_table": tr(
            "reading rows as strips has been used by one table owner so far, "
            "with good results"),
    }
    name = names.get(flag)
    if name is None:
        # an option as the person typed it (-Q); never anything else on screen
        name = (tr("Option {option}").format(option=flag)
                if re.fullmatch(r"-[A-Za-z0-9]{1,3}", str(flag)) else tr("An option"))
    why_text = whys.get(why)
    if why_text is None:
        # never the id itself on screen (review 12, S-2); it is in the log
        log.info("i1iO table: option %r refused with %r (no sentence of its own)", flag, why)
        why_text = tr("the table measurement cannot use it")
    return f"•  {name}: {why_text}"


def seen_text(d: dict) -> str:
    """What the instrument check found, in words (review 11: never the check's own keys)."""
    parts = []
    n = d.get("i1pro_devices")
    if isinstance(n, int):
        parts.append(tr("no instrument of the i1Pro family") if n == 0 else
                     tr("one instrument of the i1Pro family") if n == 1 else
                     tr("{n} instruments of the i1Pro family").format(n=n))
    others = [str(x) for x in (d.get("other_instruments") or [])]
    if len(others) == 1:
        parts.append(tr("another measuring instrument (USB id {ids})").format(ids=others[0]))
    elif others:
        parts.append(tr("{n} other measuring instruments (USB ids {ids})").format(
            n=len(others), ids=", ".join(others)))
    model = d.get("model")
    if isinstance(model, str) and model:
        parts.append(tr("an instrument that names itself {model}").format(model=model))
    return ", ".join(parts) if parts else tr("nothing it could name")


def second_move_line() -> str:
    """Safety review 448, SHOULD-4: shown in the live state while a row is read patch by patch."""
    return tr("When the arm stops a little beside a patch, ChromIQ moves it there a second time, "
              "by about 1 mm, before it reads the patch, so a second small movement is normal.")


#: the full stops a translated sentence can end with: the ASCII one, and the ideographic and
#: full-width ones of the Japanese and Chinese catalogues
SENTENCE_STOPS = ".\u3002\uff0e"


def as_clause(sentence: str) -> str:
    """*sentence* without its closing full stop, for a template that puts its own stop after
    it ("could not be read: {why}. ..."). 4.3.48 merge: ``rstrip(".")`` left the Japanese and
    Chinese "\u3002" in place, so every such page read "\u3002\u3002" there."""
    return sentence.rstrip().rstrip(SENTENCE_STOPS)


def _ways_text(advice: dict) -> str:
    """'about 19 mm towards the back of the table (away from you) and about 6 mm to the left'
    from a geometry advice dict ({"back_mm", "front_mm", "left_mm", "right_mm"}); "" when
    nothing is to move."""
    parts = []
    for key, text in (("back_mm", tr("about {n} mm towards the back of the table (away from "
                                     "you)")),
                      ("front_mm", tr("about {n} mm towards the front of the table (towards "
                                      "you)")),
                      ("left_mm", tr("about {n} mm to the left")),
                      ("right_mm", tr("about {n} mm to the right"))):
        try:
            n = int((advice or {}).get(key) or 0)
        except (TypeError, ValueError):
            n = 0
        if n > 0:
            parts.append(text.format(n=n))
    if not parts:
        return ""
    return (tr("{first} and {second}").format(first=", ".join(parts[:-1]), second=parts[-1])
            if len(parts) > 1 else parts[0])


def push_text(push: dict) -> str:
    """4.3.49: how far to push a free arm by hand, in words ("" when it need not move)."""
    return _ways_text(push)


def aims_text(rid: str, d: dict) -> str:
    """4.3.49 (the volunteer's run of 19 Nov 2026): the refused aims, saying WHICH check did
    not fit, by how much, and what to do. "" for the ids that keep the general sentence."""
    patch = d.get("aim_target") == "patch"
    corners = patch and d.get("aim_at") == "corners"
    again = (tr("Then press “Next step” and aim again at the outer corner of each corner patch, "
                "where its two outer edges meet, in the order shown.") if corners else
             tr("Then press “Next step” and aim again at the centre of each corner patch, in the "
                "order shown.") if patch else
             tr("Then press “Next step” and aim again at the corner of each bracket, where its "
                "two lines meet, in the order shown."))
    if rid == "aims_outside_area":
        ways = _ways_text(d.get("sheet_move") or {})
        # 4.3.53 fix round: only two sides still refuse an aim (the right and the front
        # backstops are gone): the left, where the table's own move to the aiming place
        # stops the arm, and the back strip beside the white tile's holder
        first = (tr("Your three aims have the right shape for this sheet, so you aimed at the "
                    "right points. But mark {n} lies where ChromIQ does not send the arm: "
                    "further left than the place where the table itself stops the arm, or in "
                    "the strip at the back beside the holder of the white tile. So nothing "
                    "has moved over your sheet.").format(n=d.get("outside_mark", "?")))
        if ways:
            return first + " " + tr("Please lay the sheet {ways}. {again}").format(
                ways=ways, again=again)
        return first + " " + again
    if rid in ("aims_distance_1_2", "aims_distance_2_3"):
        ln = d.get("lengths") or {}
        try:
            a, b = ln["marks"]
            first = tr("Marks {a} and {b} are {table} mm apart on the table, but {sheet} mm "
                       "apart on this sheet (ChromIQ accepts up to {allowed} mm difference), so "
                       "at least one aim was on another point. Nothing has moved over your "
                       "sheet.").format(a=a, b=b, table=f"{float(ln['table_mm']):.1f}",
                                        sheet=f"{float(ln['sheet_mm']):.1f}",
                                        allowed=f"{float(ln['allowed_mm']):.1f}")
        except (KeyError, TypeError, ValueError):
            return ""
        if d.get("aimed_at") in ("patch_centres", "patch_corners"):
            # AIM AT (Beta, 2026-11-29): the other way was aimed at; refused, the cause named
            from workflow import measurement_messages as M
            msg = (M.M_I1IO_DRIVE_AIMS_WERE_CENTRES if d["aimed_at"] == "patch_centres"
                   else M.M_I1IO_DRIVE_AIMS_WERE_CORNERS)
            return first + " " + msg.render()[1]
        if d.get("scaled_percent") and d.get("aimed_at") != "corner_patches":
            # item 71 c: words only, the aims stay refused
            from workflow import measurement_messages as M
            return M.M_I1IO_DRIVE_AIMS_SCALED.render(percent=d["scaled_percent"])[1] + " " + again
        if d.get("aimed_at") == "corner_patches":
            return first + " " + tr(
                "Your three aims fit the centres of the coloured corner patches exactly. Charts "
                "made in i1Profiler are aimed at such a patch, but this chart is aimed at its "
                "corner brackets: the thin printed lines just outside the top-left, bottom-left "
                "and bottom-right corners of the patches.") + " " + again
        return first + " " + again
    if rid == "aims_corner_not_square" and d.get("corner_deg") is not None:
        return tr("The corner at mark 2 measures {deg} degrees on the table, but it is a right "
                  "angle on the sheet (ChromIQ accepts 1 degree either way), so one aim was "
                  "probably off. Nothing has moved over your sheet.").format(
                      deg=f"{float(d['corner_deg']):.1f}") + " " + again
    if rid == "aims_not_moved":
        return tr("Two of the three readings lie less than 1 cm apart: the arm was not moved "
                  "from one mark to the next before Aimed was pressed. Nothing has moved over "
                  "your sheet. Please push the arm to each mark in turn, and press Aimed (or "
                  "the button on the i1Pro 2) only when the cross hairs sit on that mark.")
    return ""


ALIGNMENT_REFUSALS = ("sheet_marks_on_one_line", "sheet_turned", "alignment_refused")


def is_alignment_refusal(rid: str) -> bool:
    """The ids of refused aims (job.alignment_id)."""
    return bool(rid) and (rid.startswith("aims_") or rid in ALIGNMENT_REFUSALS)


def _old_i1p(text: str) -> str:
    """4.3.51: a window text that sends the person to i1Profiler 3.8.6 or older: flagged, so
    the page gets M-I1IO-DRIVE-I1PROFILER-LIMIT (as a message with needs_old_i1profiler)."""
    from workflow.measurement_messages import mark_needs_old_i1profiler
    return mark_needs_old_i1profiler(text)


def table_state_text(a0) -> str:
    """4.3.49 (the volunteer's run of 19 Nov 2026): the table answered its status question (a0)
    with a value no recording shows. Nothing that moves was sent and the arm was not read.
    2026-11-21: the answers of a table left in its aiming mode (511800, 530000, 540000) are known
    now and handled at the START; this page is for any other answer, and its way on stays inside
    ChromIQ (the owner: "driving the table should work without involving i1profiler")."""
    a0 = str(a0 or "")
    first = (tr("The table answered ChromIQ's first question about its state with {a0}, an "
                "answer ChromIQ does not know. So ChromIQ sent nothing that could move the arm, "
                "and it has not read where the arm is.").format(a0=a0) if a0 else
             tr("The table answered ChromIQ's first question about its state in a way the "
                "recordings ChromIQ is built from do not show. So ChromIQ sent nothing that "
                "could move the arm, and it has not read where the arm is."))
    return first + "\n\n" + tr(
        "What you can do:\n"
        "1. Press End measurement. Until you do, ChromIQ still holds the table's connection.\n"
        "2. Switch the table off at its power switch, wait ten seconds and switch it on again.\n"
        "3. Press START MEASUREMENT. When the table then reports that it was just switched on, "
        "ChromIQ offers its start-up, which brings the arm home.\n"
        "4. If the table gives the same answer again, ChromIQ cannot drive it in this state: "
        "please do not force the arm by hand, and send us the diagnostics file of this "
        "measurement.")


def piece_reason_text(rid: str) -> "str | None":
    """`reason_text` where it speaks of a page, for a chart in pieces; None for every other."""
    return {
        "chart_page_without_three_aim_points": tr(
            "A piece of this chart does not name the three points to aim at (three corner "
            "brackets, or three corner patches), so the table cannot be aimed at it. Please make "
            "the chart again in Create Chart. Nothing was sent to the table."),
        "rows_read_again_limit": tr("Two rows of this piece have been read again already, "
                                    "which is the most a piece allows."),
        "row_not_in_chart": tr("That row is not on this piece."),
        "page_read": tr("Every row of this piece has been read."),
        "no_more_pages": tr("There is no further piece to read."),
        "nothing_missing_on_this_page": tr("Nothing is missing on this piece."),
        "an_earlier_page_is_to_be_read_first": tr("An earlier piece has to be read first."),
        "ran_as_often_as_allowed": tr("This step has run as often as a piece allows."),
    }.get(rid)


def reason_text(rid: str, detail: "dict | None" = None, pieces: bool = False) -> str:
    """Why a step was refused or stopped, in a sentence (M-I1IO-DRIVE-REFUSED's {why}). *pieces*:
    the chart's pages are pieces of a larger sheet."""
    if pieces:
        own = piece_reason_text(rid)
        if own is not None:
            return own
    from workflow import measurement_messages as M
    from workflow.dual_scan import session as D
    d = detail or {}
    texts = {
        "chart_not_for_i1io2_with_i1pro2": tr(
            "This chart was not made for an i1iO 2 with an i1Pro 2."),
        # item 80d
        "hexagon_chart_patch_by_patch_only": tr(
            "This chart has hexagonal patches, and the table reads those one patch at a time "
            "only, never as strips. Please tick “Patch-by-patch mode” on the Measure tab and "
            "press START MEASUREMENT again. Nothing was sent to the table."),
        "chart_page_without_three_aim_points": tr(
            "A page of this chart does not name the three points to aim at (three corner "
            "brackets, or three corner patches), so the table cannot be aimed at it. Please make "
            "the chart again in Create Chart. Nothing was sent to the table."),
        # a chart printed with aiming crosses by 4.3.79 or earlier (1 Dec 2026)
        "chart_has_crosses": M.M_I1IO_CHART_HAS_CROSSES.render()[1],
        "not_ready_to_open": tr("You chose Not now, so ChromIQ did not connect to the table."),
        "pending_marker_not_cleared": tr(
            "You chose Stop at the question about switching the table off, so ChromIQ did not "
            "connect to the table."),
        "start_up_left_to_i1profiler": tr(
            "You chose not to start the table now. ChromIQ has let go of the table, and nothing "
            "moved."),
        "person_chose_back": tr("You chose Back, so the arm did not move."),
        "sheet_not_laid": tr("You chose Stop before the arm moved to the aiming place."),
        # 4.3.47: the freed arm shifted further than a freed arm settles (RELEASE_SETTLE_UNITS)
        "free_arm_moved_at_the_alignment_start": tr(
            "When the motors let the arm go at the place where the aiming starts, it moved "
            "further than a freed arm settles by itself (more than 5 mm). ChromIQ cannot tell "
            "whether a hand or the table moved it, so it sends nothing more to the table."),
        # 4.3.47 MUST-1 (safety review): the arm read again after the last question had moved
        "free_arm_moved_while_asked": tr(
            "While the last question was open, the free arm moved a little (more than 0.2 mm). A "
            "hand may still be on it, so ChromIQ did not drive it anywhere. Please take your "
            "hands off the arm, make sure nothing touches it, and press “Next step”: ChromIQ then "
            "reads again where the arm stands and checks the whole way from there before it "
            "moves the arm."),
        "arm_moved_while_asked": tr(
            "While the last question was open, the arm moved by more than 0.5 mm, although the "
            "motors hold it. ChromIQ did not drive it any further. Please make sure nothing "
            "touches the arm or the sheet, and press “Next step”: ChromIQ then reads again where "
            "the arm stands and tries this step once more from there. If this happens again, "
            "please end the measurement and send us its diagnostics file."),
        # 4.3.47 fix2 (suspect 4): read twice beside the target by 0.6 to 1 mm, the step ended
        "arrived_beside_the_target": tr(
            "The arm stopped a little beside the place it was sent to (at most 1 mm off in each "
            "direction, read twice), so ChromIQ took no reading there and did not move on from there. The "
            "table finished the move normally. You can simply try again: ChromIQ then reads "
            "where the arm stands and moves it from there."),
        # 4.3.48: in a patch row, beside again after ChromIQ moved it there a second time
        "arrived_beside_the_target_again": tr(
            "The arm stopped a little beside the place it was sent to, and again after ChromIQ "
            "had moved it there a second time (at most 1 mm off in each direction, read twice "
            "each time). So ChromIQ took no reading there. The table finished both moves "
            "normally. You can simply try again: ChromIQ then reads where the arm stands and "
            "moves it from there."),
        "arm_did_not_give_way_at_the_alignment_start": tr(
            "The arm did not move freely when you pushed it, so ChromIQ does not aim with it."),
        "stopped_during_the_aims": tr("You chose Stop while aiming."),

        "first_visit_declined": tr("You chose not to make that move, so the arm did not move."),
        # round B: strip rows (a first try)
        "needs_strip_calibration": tr(
            "The i1Pro 2 has no calibration for reading strips yet. Please calibrate it first."),
        "strip_calibration_failed": tr(
            "The calibration for reading strips did not succeed."),
        "strip_reading_not_available": tr(
            "Reading strips is not available with this version of ChromIQ's reading program."),
        "strip_reader_did_not_open": tr(
            "ChromIQ's reading program did not get the i1Pro 2 ready for reading a strip."),
        "strip_instrument_delivered_nothing": tr(
            "the instrument did not deliver its readings of the strip"),
        "strip_readings_unreadable": tr("the readings of the strip could not be read back"),
        "strip_dark_unsure": tr(
            "the dark reading right before the strip was missing or doubtful, so ChromIQ did not "
            "use the strip"),
        "strip_fewer_readings_than_planned": tr(
            "the instrument delivered fewer readings than the strip needs"),
        "strip_patches_outside_the_readings": tr(
            "some patches lie outside the readings the instrument took"),
        "strip_patch_count_differs": tr(
            "the readings could not be cut into the number of patches the row has"),
        "strip_patch_too_few_readings": tr("a patch got too few readings"),
        "strip_patch_not_on_one_colour": tr(
            "the readings of a patch did not all show the same colour, so ChromIQ could not be "
            "sure where that patch is"),
        "strip_patch_implausible": tr("a patch came out with values no printed patch can have"),
        # 4.3.54: the row placement check (workflow/i1io/table/placement.py)
        "strip_placement_not_confirmed": tr(
            "the readings did not confirm where the patches are in this row, so ChromIQ did "
            "not use them"),
        # the row identity check (workflow/i1io/table/identity.py)
        "strip_row_not_in_its_place": tr(
            "the colours show that the row was read one or two patches beside its place, so "
            "ChromIQ did not use them"),
        "row_not_in_its_place": tr(
            "the colours show that the row was read one or two patches beside its place, so "
            "ChromIQ did not use them"),
        "row_not_of_this_piece": tr("the colours were not the colours of this row, so ChromIQ did "
                                    "not use them"),
        # 4.3.69 (item 76): the page blend check (workflow/i1io/table/page_blend.py)
        "page_not_where_aimed": M.M_I1IO_DRIVE_PAGE_BESIDE.render()[1],
        "ended_at_the_row_identity_question": tr(
            "You ended the measurement because the colours ChromIQ read are not the colours of "
            "this row. Nothing of that row is kept."),
        "strip_plan_refused": tr("the strip move was not inside the part of the table ChromIQ "
                                 "uses"),
        "strip_reader_not_running": tr("ChromIQ's reading program had stopped"),
        "strip_lights_off_failed": tr("the instrument did not switch its lights off"),
        "strip_c4_not_recorded": tr("the table answered in a way not seen in the recordings, "
                                    "before anything moved"),
        "strip_instrument_not_ready": tr(
            "the instrument was not ready to start the strip at once, so the strip move was "
            "never sent"),
        "strip_move_refused_here": tr("ChromIQ's own checks refused the strip move before it "
                                      "was sent"),
        "strip_move_refused_by_the_table": tr("the table refused the strip move"),
        "strip_speed_not_as_sent": tr("the table answered that it ran another speed than "
                                      "ChromIQ sent, so the readings cannot be placed and are "
                                      "not used. If you read the row again, ChromIQ uses its "
                                      "own speed for it"),
        "strip_failed": tr("the strip could not be read"),
        "strip_row_too_long": tr("the row is too long for one strip move"),
        "strip_row_patches_too_short": tr("the patches are too short for enough readings of "
                                          "each while the arm moves"),
        "strip_row_outside_area": tr("the strip would start or end outside the part of the "
                                     "table ChromIQ may send the arm to now"),
        "strip_row_too_short": tr("the row is not one straight run of at least 10 mm"),
        "strip_row_not_on_a_line": tr("the row is not one straight run of at least 10 mm"),
        "strip_only_some_patches": tr("only some patches of the row are to be read"),
        "stopped_before_the_next_move": tr("You pressed Stop, so ChromIQ stopped before the "
                                           "next move."),
        # the reader's consent page and the calibration's pages, answered No / End this step
        "reader_not_started": tr("You chose not to go on with this step."),
        "calibration_not_started": tr("You chose not to go on with this step."),
        "stopped_before_the_strip": tr("You pressed Stop, so ChromIQ stopped before the "
                                       "next move."),
        "stopped_between_patches": tr("You pressed Stop, so ChromIQ stopped before the "
                                      "next move."),
        "stopped_at_a_creep_pause": tr("You pressed Stop, so ChromIQ stopped before the "
                                       "next move."),
        "stopped_by_person": tr("You chose Send nothing more, so ChromIQ sends nothing more "
                                "to the table in this measurement."),
        "only_the_homing_now": tr(
            "After a problem was reported, only bringing the arm home is possible."),
        "report_due": tr("Please first answer the question about the last step."),
        "option_refused": tr("An option on the Measure tab cannot be used with the table."),
        # AIM AT (Beta, 2026-11-29): a caller's fault only; nothing was sent
        "aim_at_unknown": tr("ChromIQ does not know the way to aim that was asked for. Nothing "
                             "was sent to the table. Please choose Patch centres or Outer "
                             "patch corners under Aim at, on the Measure tab, and press START "
                             "MEASUREMENT again."),
        "options_change_the_fields": tr(
            "These options would not match the readings this measurement completes."),
        "needs_calibration": tr("The instrument has to be calibrated first."),
        "calibration_due": tr("The instrument's calibration is about to run out, so it is "
                              "calibrated again first, with the arm at home."),
        "instrument_not_in_the_arm": tr("The i1Pro 2 is not back in the arm yet."),
        "helper_missing": tr("ChromIQ's reading program for the i1Pro 2 is missing from this "
                             "installation."),
        "helper_not_runnable": tr("ChromIQ's reading program for the i1Pro 2 cannot be "
                                  "started on this computer."),
        # 4.3.122: the first i1Pro (Rev A to D) is taken as well
        "wrong_instrument": tr("The instrument in the arm is neither an i1Pro 2 nor an i1Pro of "
                               "the first generation (Rev A to D)."),
        "instrument_changed": tr(
            "The instrument in the arm is not the one this measurement was started with. Please "
            "put the first one back, or end this measurement and start a new one."),
        "built_on_another_instrument": tr(
            "The readings this measurement would complete were made with another instrument. An "
            "i1Pro of the first generation (Rev A to D) and an i1Pro 2 measure colours in "
            "slightly different ways, so ChromIQ never puts their readings into one "
            "measurement. Please use the same instrument as before, or start a new measurement."),
        "readings_of_two_instruments": tr(
            "Some of the readings were made with an i1Pro of the first generation (Rev A to D) "
            "and some with another instrument, so they cannot go into one file. They stay in "
            "this measurement's folder."),
        "instrument_not_reported": tr("The instrument did not say which model it is."),
        "reader_died": tr("ChromIQ's reading program for the i1Pro 2 stopped unexpectedly."),
        "reading_timed_out": tr("The instrument did not answer in time."),
        "instrument_asks_for_calibration": tr("The instrument asks for a new calibration."),
        "rows_read_again_limit": tr("Two rows of this page have been read again already, "
                                    "which is the most a page allows."),
        "row_not_in_chart": tr("That row is not on this page."),
        "page_read": tr("Every row of this page has been read."),
        "no_more_pages": tr("There is no further page to read."),
        "nothing_missing_on_this_page": tr("Nothing is missing on this page."),
        "an_earlier_page_is_to_be_read_first": tr("An earlier page has to be read first."),
        "session_ended": tr("This measurement has ended. Only bringing the arm home is "
                            "possible now."),
        "measurement_not_written": tr(
            "The measurement could not be written into the run (the disk did not take it). "
            "Nothing reached the run; your readings stay in this measurement's folder."),
        "run_has_a_measurement_already": tr("This run holds another measurement already."),
        "run_has_a_complete_measurement": tr(
            "This run holds a complete measurement, so the interrupted readings cannot be "
            "completed into it."),
        "not_an_interrupted_session": tr("That earlier session is not an interrupted one."),
        # review 12, M-2 / M-3: a session is completed only into its own chart and date
        "earlier_readings_of_another_chart": tr(
            "Those earlier readings were taken from another chart: the chart has been "
            "replaced, made again or restored since. They stay in their own folder and are "
            "not used for this chart."),
        "earlier_readings_of_another_verification": tr(
            "Those earlier readings belong to another verification of this chart (another "
            "printed sheet). They stay in their own folder and are not used for this one."),
        "earlier_readings_chart_unknown": tr(
            "ChromIQ cannot tell which chart those earlier readings were taken from, so it "
            "does not use them. They stay in their own folder."),
        "adopted_already": tr("That earlier session is being completed already."),
        "readings_with_different_fields": tr(
            "The readings were measured with different settings and cannot go into one file."),
        "readings_with_different_white_references": tr(
            "Some of the readings were made with the table's stored white tile values and some "
            "with the i1Pro 2's own white reference, so they cannot go into one file. Your "
            "readings stay in this measurement's folder. Please measure the chart again, and "
            "send us the diagnostics file of this measurement: this should not happen."),
        # review 14, M-2
        "stored_white_refused_later": tr(
            "The table's stored white values could not be used with this calibration, and this "
            "measurement keeps the white reference it started with, so the calibration is not "
            "used."),
        "built_on_another_white_reference": tr(
            "The readings this measurement would complete were made with another white "
            "reference than the one set in Preferences > Beta."),
        "nothing_to_resume": tr("There is nothing to resume: the run has no partial "
                                "measurement of this chart."),
        # ONLY THESE STRIPS (Beta, 2026-11-29, DESIGN.md v2 §1, §5)
        "chosen_strips_without_base": tr(
            "The run's measurement holds readings that Only these strips cannot build on, and "
            "Only these strips never replaces the whole measurement. Nothing was sent to the "
            "table, and "
            "your measurement is unchanged. To measure the whole chart again, untick Only these "
            "strips."),
        "chosen_strips_read_already": tr(
            "Every patch of the strips you named has a reading already, so there is nothing to "
            "resume in them. To read these strips again, untick “Refine / resume existing "
            "measurement (-r)” and keep Only these strips ticked."),
        "chosen_strips_outside_the_refine_list": tr(
            "None of the strips you named is on the list of strips to refine, so there is "
            "nothing to read. Name strips from the list, or untick “Use refinement strips file "
            "for guided re-measurement”."),
        "averaged_base": M.M_I1IO_DRIVE_STRIPS_AVERAGED.render(n=d.get("reads", 2))[1],
        "i1profiler_running": tr("i1Profiler is open on this computer."),
        "table_not_open": tr("ChromIQ is not connected to the table."),
        "sending_closed": tr("ChromIQ sends nothing more to the table in this measurement."),
        "movement_may_be_unfinished": tr("The last movement was not reported as finished."),
        "table_not_started": tr("The table has not been started."),
        "arm_not_at_rest": tr("The arm is not at its resting place."),
        # 4.3.48
        "homing_not_from_here": tr(
            "ChromIQ does not bring the arm home from where it stands: no recording shows the "
            "table's homing starting from there."),
        # safety review 448, SHOULD-2: one sentence per case, each true (mode_flag_detail);
        # this one when nothing says which case it was
        "mode_flag_unexpected": tr(
            "The table answered the question about its mode for aiming by hand in a way no "
            "recording shows at this point. ChromIQ cannot tell whether the motors hold the "
            "arm, so it sends nothing more to the table."),
        "moved_in_this_sitting": tr(
            "The table reported a movement as finished, but the arm was not where that movement "
            "should have taken it. ChromIQ cannot tell why, so it sends nothing more to the "
            "table."),
        # 4.3.52: the one place ChromIQ does not bring a held arm home from (job.in_back_strip)
        "arm_in_the_back_strip": tr(
            "The arm is at the back of the table, beside the holder of the white tile. ChromIQ "
            "does not move it from there."),
        # 2026-11-21: the table found in its aiming mode at the START is put right first
        "aiming_mode_left_on": tr(
            "The table is still in its aiming mode from an earlier measurement. ChromIQ brings "
            "the arm home and ends that mode first."),
        "aiming_mode_not_left_on": tr("The table is not in its aiming mode."),
        "arm_out_start_up_not_recorded": tr(
            "You said the arm is out over the table. The table has just been switched on, and "
            "its start-up has never been recorded with the arm out over the table, so ChromIQ "
            "does not start it now. Nothing was sent to the table."),
        "arm_not_out_on_the_table": tr("The arm is not out on the table."),
        "arm_not_out_on_the_sheet": tr("The arm is not out over the sheet."),
        "needs_alignment": tr("The sheet has to be aimed at first."),
        "ran_as_often_as_allowed": tr("This step has run as often as a page allows."),
        "cancelled_by_person": tr("You stopped it."),
        "link_lost": tr("The table's USB connection was lost."),
        "table_did_not_answer": tr("The table did not answer."),
        "table_refused_a_line": tr("The table refused a command."),
        "movement_outside_time_window": tr("A movement took longer or shorter than recorded."),
        # 4.3.50: the arm arrived, but the move ended outside its time window (either side)
        "movement_late_but_arrived": tr("A movement took longer or shorter than recorded."),
        "movement_early_but_arrived": tr("A movement took longer or shorter than recorded."),
        "arm_not_where_expected": tr("The arm did not report the place it was sent to."),
        # 4.3.50 (table re-review, MUST-A): nothing was sent; the held arm was moved
        "arm_moved_before_homing": tr(
            "Right before the homing, the arm was not at the place where ChromIQ left it, so it "
            "was moved while it waited. ChromIQ sent no movement."),
        "target_outside_area": tr("The place lies outside the area ChromIQ sends the arm to."),
        "target_off_sheet": tr("The place lies outside the three points of the sheet you "
                               "aimed at."),
        # 4.3.49: in front of the area aimed at (the same words: the aimed points bound it)
        "target_beyond_the_aimed_area": tr("The place lies outside the three points of the "
                                           "sheet you aimed at."),
        "path_leaves_area": tr("The way there would leave the area ChromIQ allows."),
        "target_beyond_confirmed_front": tr(
            "This position is further forward than the arm has gone in this measurement."),
        "unexpected_error": tr("Something unexpected happened inside ChromIQ."),
        "no_run": tr("No profile run is selected."),
        "nothing_waits_for_a_confirmation": tr("No question is open."),
        "another_step_waits_for_a_confirmation": tr("Another question is still open."),
        # review 11, M-1 and the sweep: every id the job can return has a sentence; an id
        # without one gets the plain fallback below, never its own name on screen
        "ended_already_saved": tr("This measurement has been saved and has ended already."),
        "ended_already_discarded": tr("This measurement has been discarded and has ended "
                                      "already."),
        "ended_already_nothing_read": tr("This measurement has ended already; nothing was "
                                         "read in it."),
        "saved": tr("This measurement has been saved and has ended already."),
        "discarded": tr("This measurement has been discarded and has ended already."),
        "nothing_read": tr("This measurement has ended already; nothing was read in it."),
        "saved_already": tr("This measurement has been saved already, so it cannot be "
                            "discarded any more."),
        "already_opened": tr("ChromIQ is connected to the table already."),
        "rows_read_already": tr("Rows have been read in this measurement already, so this "
                                "cannot be changed any more."),
        "not_a_session": tr("That earlier measurement could not be found."),
        "nothing_to_adopt": tr("That earlier measurement holds no readings ChromIQ can use."),
        "no_ending_open": tr("No question about ending the measurement is open."),
        "no_report_due": tr("No question about the last step is open."),
        "not_one_of_the_choices": tr("That answer is not one of the answers offered."),
        "not_the_confirmation_asked_for": tr("That answer belongs to another question."),
        "table_not_just_switched_on": tr("The table was not just switched on, so it needs "
                                         "no start-up."),
        "stopped_after_a_failed_row": tr("You chose to end this step after the row could "
                                         "not be read."),
        "stopped_after_failed_check_patches": tr("You chose to end this step after the "
                                                 "check of the aiming points did not pass."),
        "measurement_refused": tr("The readings could not be put together into a "
                                  "measurement file."),
        "reading_failed": tr("The instrument could not take a reading there."),
        "reading_implausible": tr("A reading came back with values no printed patch can "
                                  "have, so ChromIQ did not keep it."),
        "reading_without_values": tr("A reading came back without any values."),
        "reading_off_target": tr("A reading was not taken where the patch is."),
        "reading_of_another_patch": tr("A reading belonged to another patch than the one the "
                                       "arm stood on."),
        "reader_did_not_go_to_patch": tr("ChromIQ's reading program did not go on to the "
                                         "patch the arm stood on."),
        "reader_chart_refused": tr("ChromIQ's reading program could not use this chart."),
        "reader_did_not_get_ready": tr("ChromIQ's reading program did not get ready in "
                                       "time."),
        "reader_error": tr("ChromIQ's reading program reported a fault."),
        "helper_error": tr("ChromIQ's reading program reported a fault."),
        "helper_gone": tr("ChromIQ's reading program stopped unexpectedly."),
        "calibration_failed": tr("The calibration on the white tile did not succeed."),
        # final fix round, S-2
        "button_wait_still_holds_the_instrument": tr(
            "ChromIQ's wait for the button on the i1Pro 2 has not let go of the instrument, so "
            "ChromIQ did not open it for reading. Nothing moved for this. Press “Next step” to try "
            "again in a moment; if this happens again, please end the measurement and send us "
            "its diagnostics file."),
        # final fix round, S-1: where the white is made, and its level
        "arm_not_over_the_tile": tr(
            "After its homing the arm still does not stand where every recorded calibration "
            "was made, over the small white tile, so ChromIQ did not calibrate the i1Pro 2. "
            "Nothing was read."),
        "white_level_implausible": tr(
            "With the white the i1Pro 2 has just made, the table's white tile reads Y {y}, and "
            "a white tile normally reads between {lo} and {hi}. Most likely the instrument did "
            "not sit flat on its white tile during the calibration. ChromIQ does not use this "
            "white, and nothing has been read with it. Press “Next step” to calibrate again.").format(
            y=d.get("tile_y", "?"), lo=int(d.get("lowest", 82)), hi=int(d.get("highest", 97))),
        "white_level_not_checked": tr(
            "ChromIQ could not read the table's white tile to check the white the i1Pro 2 has "
            "just made, so it does not use that white, and nothing has been read with it. "
            "Press “Next step” to calibrate again."),
        "calibration_not_done": tr("The instrument has not been calibrated yet."),
        # the X-Rite i1Pro 2 dual scan on the table (2026-11-18, a first try)
        "uv_pass_failed_clean": tr(
            "the second pass, with the UV light, could not be started, so the arm did not "
            "drive back over the row"),
        "uv_pass_wrong_strip": tr(
            "the second pass, with the UV light, does not match the first pass of this row, "
            "so ChromIQ cannot be sure both passes read the same patches"),
        "uv_pass_timing_off": tr(
            "the second pass, with the UV light, did not lie over the patches where ChromIQ "
            "expected it (it was off by about 0.7 mm or more), so its values could include a "
            "little of the neighbouring patches"),
        "lamp_pass_timing_off": tr(
            "the first pass, with the lamp, did not lie over the patches where ChromIQ "
            "expected it (it was off by about 1.2 mm or more), so its values could include a "
            "little of the neighbouring patches"),
        "uv_spot_failed": tr(
            "the reading with the UV light did not succeed on a patch, even when it was read "
            "again"),
        # 2026-11-24: the calibration WAS made; the row's reading program did not find it again
        # (the table owner's tries of 23 Nov). No longer "please calibrate again": ChromIQ does
        # that by itself, and a second time would end the same way
        "dual_calibration_not_kept": tr(
            "the calibration with the UV light was made, but the reading program for this row "
            "could not find it again, so nothing was moved. ChromIQ calibrates again before "
            "it reads any further. If this happens again after that calibration, calibrating once more "
            "will not help: please end this step and send the app log, which names the reason. To "
            "measure M0 only, set the dual scan to “Off” in Preferences > Measurement and start a "
            "new measurement: one that was started as a dual scan stays a dual scan when you "
            "continue it"),
        "dual_calibration_not_found_again": tr(
            "The reading program could not find the calibration with the UV light again, so "
            "the instrument is calibrated again first, with the arm at home."),
        # 2026-11-29 (option C of the wavelength study): one wavelength scale on the table. The
        # row is refused before anything moves; ChromIQ calibrates again by itself, once
        "row_wavelength_factory": tr(
            "the reading program for this row could not take up the i1Pro 2's saved "
            "calibration, so it would have read with the instrument's factory wavelength "
            "scale, which is a little different from the scale the instrument measured at its "
            "calibration. Nothing was moved. ChromIQ calibrates again before it reads any "
            "further"),
        "dual_calibration_other_wavelength": tr(
            "the calibration with the UV light was made while the i1Pro 2's wavelength scale "
            "was set a little differently from now (the instrument sets its scale again at "
            "every calibration, also in Read single patches), or by an earlier version of "
            "ChromIQ that did not note the scale. Nothing was moved. ChromIQ calibrates again "
            "before it reads any further, and that makes both match again"),
        "row_wavelength_again": tr(
            "the reading program for this row could not use the i1Pro 2's wavelength "
            "calibration again, even after a new calibration. Nothing was moved. Calibrating "
            "once more will not help: please end this step and send the app log, which names "
            "the reason"),
        "wavelength_calibrated_again": tr(
            "The i1Pro 2's wavelength calibration does not match this row's reading program, "
            "so the instrument is calibrated again first, with the arm at home."),
        "dual_calibration_failed": tr(
            "The calibration on the white tile worked, but its second part, the reading of the "
            "tile with the UV light that M1 and M2 need, did not. Nothing has been read with "
            "this calibration. Please calibrate again; if this happens again, set the dual scan "
            "to “Off” in Preferences > Measurement and start a new measurement, which then "
            "measures M0 only. (A measurement that was started as a dual scan stays a dual scan "
            "when you continue it.)"),
        "dual_not_available": tr(
            "this i1Pro 2 cannot do the dual scan, so nothing was moved"),
        "dual_no_uv_tables": tr(
            "this i1Pro 2 has no UV light, or does not hold the factory values the dual scan "
            "needs, so nothing was moved. To measure with it as always, without the dual "
            "scan, choose M0 in “{row}”. If the dual scan is set to “{always}” in Preferences > "
            "Measurement, set it to “{off}” there as well. Then start a new measurement: one that was "
            "started as a dual scan stays a dual scan when you continue it").format(
                row=tr("Spectral filter type (-F)"), always=D.choice_label(D.CHOICE_ALWAYS),
                off=D.choice_label(D.CHOICE_OFF)),
        "dual_high_resolution": tr(
            "The dual scan reads in the standard resolution only. Please untick “High "
            "resolution spectral mode (-H)” and start again."),
        "dual_needs_a_calibration": tr(
            "The dual scan needs a calibration at the start, which also reads the white tile "
            "with the UV light. Please untick “Skip initial calibration (-N)” and start "
            "again."),
        "dual_conditions_missing": tr(
            "the row was read, but the reading program did not write its M1 and M2 values, so "
            "the row is offered to you again"),
        "dual_conditions_not_written": tr(
            "the reading program could not write the row's M1 and M2 values into this run's folder"),
        "dual_row_patches_too_short": tr(
            "the patches are too short to be read twice as a strip"),
        "stopped_before_the_uv_pass": tr(
            "You pressed Stop, so ChromIQ stopped after the first pass of the row, before the "
            "pass with the UV light. None of the row's values are used; its raw readings stay "
            "in the measurement's session folder."),
        "mixed_scan_kind": tr(
            "The readings this measurement would complete were made in another way (with or "
            "without the dual scan), so they cannot go into one file. Please start a new "
            "measurement."),
        "mixed_factor": tr(
            "The readings this measurement would complete were made with another factor for "
            "M1 and M2, so they cannot go into one file."),
    }
    if rid == "table_state_unknown":
        return table_state_text(d.get("a0"))
    if rid == "dual_calibration_failed" and d.get("why"):
        # 4.3.115 (issue 226, review of 2026-12-18): "calibrate again" only when a new
        # calibration can help (session.CALIBRATION_MENDS, the helper's cq_dd_cal_reason); for
        # the factory tables or a value that is not a number the reason itself is said instead
        if not D.calibration_mends(d.get("why")):
            return tr(
                "The calibration on the white tile worked, but M1 and M2 cannot be worked out "
                "from it: {reason} Nothing has been read with this calibration. Calibrating "
                "again does not help here. To measure this chart, set the dual scan to “Off” in "
                "Preferences > Measurement and start a new measurement, which then measures M0 "
                "only. (A measurement that was started as a dual scan stays a dual scan when you "
                "continue it.)").format(
                    reason=D.reason_sentence(d.get("why")))
    if rid in ("free_arm_outside_area", "homing_only_from_inside_the_area"):
        push = push_text(d.get("push") or {})
        if rid == "free_arm_outside_area":
            if push:
                return tr("The free arm stands outside the part of the table where ChromIQ "
                          "starts a move from, so nothing has moved. Please push the arm "
                          "gently {push} by hand, let go of it, and press “Next step”. ChromIQ "
                          "reads the arm again before anything moves, and asks you first to "
                          "take your hands away.").format(push=push)
            return tr("The free arm stands outside the part of the table where ChromIQ starts "
                      "a move from, so nothing has moved.")
        if push and d.get("arm_free"):
            return tr("ChromIQ does not bring the arm home from where it stands now: no "
                      "recording shows the table's homing starting there. The arm is free, so "
                      "you can move it: please push it gently by hand {push}, let go of it, and "
                      "press Bring the arm home again.").format(push=push)
        return texts["homing_not_from_here"]
    if rid.startswith("aims_") and aims_text(rid, d):
        return aims_text(rid, d)
    if (rid.startswith("aims_") or rid in ("sheet_marks_on_one_line", "sheet_turned",
                                           "alignment_refused")) and d.get("aim_target") == "patch":
        if d.get("aim_at") == "corners":
            return tr("The three corner patches you aimed at do not fit this sheet. Nothing has "
                      "moved over your sheet; please aim again, at the outer corner of each "
                      "patch, in the order shown.")
        return tr("The three corner patches you aimed at do not fit this sheet. Nothing has "
                  "moved over your sheet; please aim again, at the centre of each patch, in the "
                  "order shown.")
    if rid.startswith("aims_") or rid in ("sheet_marks_on_one_line", "sheet_turned",
                                          "alignment_refused"):
        return tr("The three marks you aimed at do not fit this sheet. Nothing has moved over "
                  "your sheet; please aim again, in the order shown.")
    if rid == "creep_step_did_not_arrive" and d.get("short_mm"):
        # 4.3.49 (Basti's ruling: the targets follow what was aimed at): the creep is where an
        # aim further forward than the arm can take its measuring opening is found out
        # 4.3.49 fix round (safety review 449, MUST-1): the homing from there works: back along
        # the way the arm came first (job._way_back), then the homing; never a pull by hand
        return tr("The arm could not go as far towards the front of the table as this sheet "
                  "needs: it stopped about {mm} mm short, most likely at the end of its travel. "
                  "The cross hairs sit about 3 cm in front of the measuring opening, so they "
                  "can be aimed at points the opening cannot reach. ChromIQ moves the arm no "
                  "further forward.\n\nPlease press Bring the arm home. ChromIQ asks you to take "
                  "your hands away first, then takes the arm back along the way it came, to a "
                  "place it has already reached in this measurement, and brings it home from "
                  "there. Then lay the sheet about {mm} mm further towards the back of the table "
                  "(away from you) and start the measurement again.").format(mm=d.get("short_mm"))
    if rid == "creep_step_outside_time_window" and d.get("read"):
        # 4.3.50 (safety review 449, SHOULD-2): the step was reported finished, but not in the
        # time such a step takes; the arm was read, the homing is offered as after a stall
        rd_ = d.get("read") or (0, 0)
        return tr("One of the small 5 mm steps towards the front of the table took more time or "
                  "less time than a normal step takes"
                  ", so ChromIQ moves the arm no further forward. "
                  "The table reported the step finished, and the arm is now at X {x}, Y {y} (in "
                  "tenths of a millimetre).\n\nPlease press Bring the arm home. ChromIQ asks "
                  "you to take your hands away first, then takes the arm back along the way it "
                  "came, to a place it has already reached in this measurement, and brings it "
                  "home from there. If the arm reached the end of its range of movement, lay the "
                  "sheet about "
                  "{mm} mm further towards the back of the table (away from you) and start the "
                  "measurement again.").format(x=int(rd_[0]), y=int(rd_[1]),
                                               mm=d.get("short_mm") or 1)
    if rid.startswith("creep_"):
        return tr("The slow steps towards the front stopped at a step where the arm did not reach "
                  "the exact place.")
    if rid == "instrument_not_seated_again":
        # 4.3.122: "End this step" before the instrument was back in the arm
        return M.M_I1IO_DRIVE_CAL_NOT_SEATED.render()[1]
    if rid.startswith("instrument_") and rid not in texts:
        # the check of what is connected (instrument_<state>); the others have their own sentence
        return tr("ChromIQ needs exactly one i1Pro in the table's arm (an i1Pro 2 or one of the first "
                  "generation, Rev A to D) and no other measuring instrument connected. Please unplug every"
                  " other one, also a second i1Pro.")
    if rid.startswith("session_") or rid == "step_cap":
        return tr("The measurement reached the number of commands ChromIQ allows for it.")
    if rid == "mode_flag_unexpected":
        got, want = d.get("mode_answer"), d.get("mode_expected")
        if want == "00" and got == "01" and d.get("at_opening"):
            # 4.3.50 fix round (MUST-1): its true cause (the mode stays on until a homing's f0;
            # the arm may be held), never "stopped while the arm was free"
            return tr(
                "The table reported that it is still in its aiming mode, the mode in which you "
                "aim at the marks by hand. Most likely an earlier measurement ended with the arm "
                "out over the table, before the arm was brought home. ChromIQ does not start on "
                "a table in this mode, because no recording shows how to take it back from "
                "there.")
        if want == "00" and got == "01":
            return tr(
                "The table reported that it has switched into the mode for aiming by hand, in "
                "which the motors let the arm go, at a point where its motors should be holding "
                "the arm. No recording shows this, so ChromIQ does not move the arm and sends "
                "nothing more to the table.")
        if want == "01" and got == "00":
            return tr(
                "The table reported that its motors are holding the arm, at a point where the "
                "mode for aiming by hand should be on, with the motors letting the arm go. No "
                "recording shows this, so ChromIQ sends nothing more to the table.")
    if rid == "sheet_to_be_laid_further_back":
        # 4.3.50: the front question names no distance (a real user, issue 129: the number
        # confused more than it helped); the page after "I will move the sheet" does
        if d.get("back_mm"):
            return tr("You chose to move the sheet. Please lay it about {mm} mm further away "
                      "from you, then aim at it again. Nothing has moved.").format(
                mm=int(d["back_mm"]))
        return tr("You chose to move the sheet. Please lay it further away from you, then aim "
                  "at it again. Nothing has moved.")
    # 1 Dec 2026 (the owner's ruling: a table is never refused for not being the recorded one;
    # every firmware of the i1iO 2 is accepted): only an answer that is no i1iO 2's stops here
    if rid == "not_an_i1io2_table":
        if d.get("answer"):
            return tr("ChromIQ asked the table which model it is, and the answer ({answer}) is "
                      "not the answer of an i1iO 2. ChromIQ sent nothing that moves the arm and "
                      "has let go of the table. If this is an i1iO 2, please send us the app "
                      "log, so that we can make ChromIQ work with your table. You can still "
                      "measure in i1Profiler 3.8.6 or older and bring the file back with "
                      "IMPORT.").format(answer=d["answer"])
        return tr("ChromIQ asked the table which model it is, and the answer is not the answer "
                  "of an i1iO 2. ChromIQ sent nothing that moves the arm and has let go of the "
                  "table. If this is an i1iO 2, please send us the app log, so that we can make "
                  "ChromIQ work with your table. You can still measure in i1Profiler 3.8.6 or "
                  "older and bring the file back with IMPORT.")
    if rid == "table_describes_itself_differently":
        if d.get("answer"):
            return tr("The table answered as an i1iO 2, but it describes itself in a way no "
                      "i1iO 2 has done so far (it answered {answer}). ChromIQ sent nothing that "
                      "moves the arm and has let go of the table. Please send us the app log, "
                      "so that we can make ChromIQ work with your table.").format(
                answer=d["answer"])
        return tr("The table answered as an i1iO 2, but it describes itself in a way no i1iO 2 "
                  "has done so far. ChromIQ sent nothing that moves the arm and has let go of "
                  "the table. Please send us the app log, so that we can make ChromIQ work with "
                  "your table.")
    if rid in texts:
        return texts[rid]
    try:
        # the dual scan's own reasons (the helper's words for a row's M1 / M2), as by hand
        from workflow.dual_scan import session as _D
        if _D.reason_id(rid):
            return _D.reason_sentence(rid)
    except Exception:      # noqa: BLE001
        pass
    # never the id itself on screen (review 11, M-1): it is in the log and in the
    # measurement's diagnostics file
    log.info("i1iO table: a step ended with %r (no sentence of its own)", rid)
    return no_sentence_of_its_own()


def no_sentence_of_its_own() -> str:
    """:func:`reason_text` for a reason ChromIQ has no words for."""
    return tr("ChromIQ could not do this step. The diagnostics file of this measurement "
              "has the details.")


# ---- the worker -------------------------------------------------------------------------------

class _Signals(QObject):
    """A job call's result and the job's progress reach the window through it (queued).
    Review 2, M-1: it has NO Qt parent. It belongs to a :class:`_JobRelay`, which keeps it
    alive for as long as anything on the job's thread can still reach it, so an emit from
    that thread never writes into an object the window took with it when it was deleted."""

    done = pyqtSignal(int, object)
    #: the job's display-only progress, emitted from the job's thread
    progress = pyqtSignal(dict)


#: relays that are open, or detached and waiting for the pool to be idle (GUI thread only)
_RELAYS: "list[_JobRelay]" = []
#: how often, and how many times, a detached relay looks for an idle pool before its
#: signals object is let go (after that it is simply kept: a few bytes, never a crash)
RELAY_REAP_MS = 100
RELAY_REAP_TRIES = 600


class _JobRelay:
    """THE ONLY WAY BACK FROM THE JOB'S THREAD TO THE WINDOW (review 2, M-1).

    The job is handed :meth:`progress` (a plain Python callable), never a bound emit of an
    object the window owns: a stored ``pyqtBoundSignal.emit`` keeps a raw pointer to its
    QObject, and when the window (its parent) was deleted before the job's thread called it,
    the job wrote through a dead pointer (SIGSEGV). Here the signals object is parentless
    and held by this relay, which the module keeps until the pool is idle; each call looks at
    an "open" flag under a lock and emits through the signals object, whose connections to
    the window are queued, so nothing on the job's thread ever touches a Qt object of the
    window. :meth:`detach` (the window finishing, or being destroyed) closes the flag: after
    it returns no emit is running and none follows."""

    def __init__(self) -> None:
        self.signals = _Signals()
        self._lock = threading.Lock()
        self._open = True
        self._tries = 0
        #: the job this relay was handed to (its on_progress is cleared on detach)
        self.job = None
        _RELAYS.append(self)

    @property
    def is_open(self) -> bool:
        return self._open

    def progress(self, ev: dict) -> None:
        """Called on the job's thread (and sometimes on the GUI thread): queued, never direct."""
        with self._lock:
            if not self._open:
                return
            self.signals.progress.emit(ev)

    def done(self, token: int, res) -> None:
        with self._lock:
            if not self._open:
                return
            self.signals.done.emit(token, res)

    def detach(self, *_args) -> None:
        """GUI thread: nothing reaches the window through this relay any more. Idempotent;
        also the window's ``destroyed`` slot (a bound method of a plain object, no lambda)."""
        with self._lock:
            was_open, self._open = self._open, False
        j = self.job
        if j is not None and getattr(j, "on_progress", None) == self.progress:
            try:
                j.on_progress = None
            except Exception:      # noqa: BLE001 - a job without the attribute: nothing held
                pass
        self.job = None
        if was_open:
            self._reap()

    def _reap(self) -> None:
        """Lets the signals object go only when no job call can still run (the pool idle),
        on the GUI thread; until then, and if the pool never gets idle, it is kept."""
        if self._open or self not in _RELAYS:
            return
        if _pool_is_idle():
            _RELAYS.remove(self)
            return
        self._tries += 1
        if self._tries <= RELAY_REAP_TRIES:
            QTimer.singleShot(RELAY_REAP_MS, self._reap)


class _JobCall(QRunnable):
    """One job call, run in the window's own one-thread pool (so calls never overlap and the
    GUI thread is never blocked). The result, or the exception it raised, goes back through
    the window's *relay*; a window finished or deleted meanwhile gets nothing."""

    def __init__(self, token: int, fn, relay: "_JobRelay") -> None:
        super().__init__()
        self.token, self.fn, self.relay = token, fn, relay
        self.setAutoDelete(True)

    def run(self) -> None:
        try:
            res = self.fn()
        except BaseException as exc:      # noqa: BLE001 - every way a call can end is shown
            log.exception("i1iO table job call failed")
            res = exc
        try:
            self.relay.done(self.token, res)
        except RuntimeError:              # the window is gone
            pass


_POOL: "QThreadPool | None" = None


def _pool() -> QThreadPool:
    global _POOL
    if _POOL is None:
        _POOL = QThreadPool()
        _POOL.setMaxThreadCount(1)
    return _POOL


def _pool_is_idle() -> bool:
    """No job call can still run. A pool whose C++ side is gone counts as idle: that happens
    only when the interpreter finalizes normally (a driver, a test process; the app itself
    leaves through ``os._exit``) and sip destroys the pool before the main window, whose
    panel's ``destroyed`` then reaches :meth:`_JobRelay.detach`. QThreadPool's destructor
    waits for every call it started, so none is left; asking the dead wrapper raised
    "wrapped C/C++ object of type QThreadPool has been deleted" (4.3.74 drives)."""
    from PyQt6 import sip
    if _POOL is not None and sip.isdeleted(_POOL):  # the C++ pool is gone, with every call it ran
        return True
    try:
        return _pool().activeThreadCount() == 0
    except RuntimeError:        # fallback only: a wrapper that died between the two questions
        return True


#: panels finished and waiting for the pool to be idle before they are deleted (GUI thread)
_RETIRING: "list[_Retire]" = []
#: how often, and for how long, a finished panel waits for an idle pool (100 ms x 100 = 10 s);
#: after that it is kept (hidden, its relay detached) rather than deleted under a running call,
#: and deleted once the call has returned
RETIRE_POLL_MS = 100
RETIRE_TRIES = 100
#: ...and after that, how often it looks again until the call has returned (then it is deleted)
RETIRE_SLOW_MS = 1000


class _Retire:
    """Deletes a finished panel only when no job call runs (review 2, M-1, belt and braces):
    the usual case (the pool idle) deletes it at once, exactly as before; otherwise it looks
    again every RETIRE_POLL_MS on the GUI thread and never blocks it."""

    def __init__(self, win) -> None:
        self.win, self.tries = win, 0
        _RETIRING.append(self)

    def step(self) -> None:
        from PyQt6 import sip
        win = self.win
        if win is None or sip.isdeleted(win):
            self._drop()
            return
        if _pool_is_idle():
            win.deleteLater()
            self._drop()
            return
        self.tries += 1
        if self.tries <= RETIRE_TRIES:
            QTimer.singleShot(RETIRE_POLL_MS, self.step)
            return
        if self.tries == RETIRE_TRIES + 1:
            log.warning("i1iO table: a job call still runs %d ms after the panel finished; the "
                        "panel is kept (hidden) until the call returns, never deleted under it",
                        RETIRE_POLL_MS * RETIRE_TRIES)
        # 4.3.52 release (re-review SHOULD-1): a call that outlived the bound still ends some
        # day; the panel is deleted then, looked at once a second (before: kept for ever)
        QTimer.singleShot(RETIRE_SLOW_MS, self.step)

    def _drop(self) -> None:
        self.win = None
        if self in _RETIRING:
            _RETIRING.remove(self)


def retire_window(win) -> None:
    """The tab's way to delete a finished table panel (never ``deleteLater`` directly)."""
    try:
        relay = getattr(win, "_relay", None)
        if relay is not None:
            relay.detach()
        win._keep_awake(False)
    except Exception:      # noqa: BLE001 - the deletion below decides
        pass
    _Retire(win).step()


class _StatusLine(QLabel):
    """The status line under the answers; in the pop-up presentation a line said while no
    pop-up is open goes to the Measure tab's log instead (``on_text``)."""

    on_text = None

    def setText(self, text) -> None:      # noqa: N802 - Qt's own name
        super().setText(text)
        # an empty line takes no room (quiet round, part 3: the smallest window's ending)
        self.setVisible(bool(text))
        hook = self.on_text
        if hook is not None:
            hook(text)


def filled_answer(box: QDialogButtonBox) -> "QPushButton | None":
    """The answer of *box* drawn filled in the accent: its AcceptRole button named "primary"
    (one per page; a page without one has none). Item 80: this is the button Return presses."""
    R = QDialogButtonBox.ButtonRole
    for b in box.buttons():
        if isinstance(b, QPushButton) and box.buttonRole(b) == R.AcceptRole \
                and b.objectName() == "primary" and not b.isHidden():
            return b
    return None


class AcceptDefaultButtonBox(QDialogButtonBox):
    """A QDialogButtonBox whose default is its filled AcceptRole answer, and only that one
    (condition 4, item 80, decided by Basti on 27 Nov 2026: "just allow it like for everything
    else"). Return and Enter press it the way they press every other ChromIQ dialog's filled
    button; a page without a filled answer has no default; a default that cannot be pressed yet
    (the hands-off answer while it waits) is not pressed by Return either (QDialog's own rule).
    Qt's own box makes its FIRST AcceptRole button the default when it is shown, also one that
    is not filled (the row identity check's answer): this box keeps its own choice instead."""

    def event(self, ev) -> bool:
        res = super().event(ev)
        from PyQt6.QtCore import QEvent
        if ev.type() in (QEvent.Type.Show, QEvent.Type.ChildAdded, QEvent.Type.LayoutRequest):
            self.apply_default()
        return res

    def apply_default(self) -> None:
        main = filled_answer(self)
        for b in self.buttons():
            if isinstance(b, QPushButton):
                b.setAutoDefault(False)          # the default never follows the focus (K44)
                if b is not main:
                    b.setDefault(False)
        if main is not None and not main.isDefault():
            main.setDefault(True)


class AnswerKeyOnce:
    """Return and Enter press a pop-up's filled answer ONCE (item 80, safety review S1), mixed
    into a QDialog before QDialog: a held key counts once, its auto-repeat answers nothing, and a
    key still held when the next page appears does not answer that page either (a new press is
    needed, its release seen). The table's pop-ups (4.3.68) and the i1iSis drive's pop-ups use
    this one mechanism, with an :class:`AcceptDefaultButtonBox` for their answers."""

    #: Return and Enter, the keys that press the filled answer (condition 4)
    _ANSWER_KEYS = (Qt.Key.Key_Return, Qt.Key.Key_Enter)

    def watch_answer_key(self) -> None:
        """Called once from the dialog's __init__."""
        #: Return / Enter pressed and its release not seen yet (a held key counts once)
        self._answer_key_held = False
        from PyQt6.QtWidgets import QApplication
        app = QApplication.instance()
        if app is not None:
            # removed by Qt with this object
            app.installEventFilter(self)

    def keyPressEvent(self, event) -> None:      # noqa: N802 - Qt's own name
        # safety review of item 80, S1: A HELD KEY COUNTS ONCE, as in an ordinary dialog that one
        # press closes. Its auto-repeat answers nothing, and a key still held when the next page
        # appears does not answer that page either: a new press is needed (its release seen)
        if event.key() in self._ANSWER_KEYS:
            if event.isAutoRepeat() or self._answer_key_held:
                event.accept()
                return
            self._answer_key_held = True
        super().keyPressEvent(event)

    def eventFilter(self, obj, event) -> bool:      # noqa: N802 - Qt's own name
        """The release of Return / Enter, wherever it lands (the pop-up is hidden while a step
        runs, so the release of the key that answered may reach another window). Never eats it."""
        if event.type() == QEvent.Type.KeyRelease and not event.isAutoRepeat() \
                and event.key() in self._ANSWER_KEYS:
            self._answer_key_held = False
        return False


def _near(a, b) -> bool:
    return abs(a.x() - b.x()) <= 4 and abs(a.y() - b.y()) <= 4


class TablePopup(AnswerKeyOnce, QDialog):
    """The quiet mode's pop-up: the window's question (title, text, ticks, note, answers) in a
    small, MOVABLE top-level dialog, in the style of the other instruments' measurement windows
    (the owner, 2026-11-18). One definition of every question: the window builds its pages as
    always and this dialog only hosts them, so no text or answer exists twice.

    Its four conditions (awaiting confirmation, the coordinator's):

    1. a normal top-level dialog, APPLICATION-modal like the hand path's windows (never
       ``WindowModal``, which is a macOS sheet over the main window), opened over the Measure
       tab's left column beside the chart preview, and where the person last moved it;
    2. open only while an answer is needed: the window hides it before every job call;
    3. nothing moves while it is open: the job waits for the answer (the window starts no job
       call before it has hidden the pop-up), and every pop-up of an open table offers End
       measurement, since the tab's Stop is behind it (an aiming page by its X and Esc and by
       the page after "End this step": Basti, 2026-12-22);
    4. THE KEYS AS IN EVERY OTHER CHROMIQ DIALOG (item 80, decided by Basti on 27 Nov 2026,
       "just allow it like for everything else"; it replaces "no default button"): Return and
       Enter press the filled (AcceptRole) answer, and nothing on a page without one or while
       that answer waits to be ready; Space presses the button the person moved the keyboard
       focus to (no button starts with it, the application's DialogFocusFilter); Esc is the
       window's own Esc (the panel's: a question is withdrawn with the answer that moves
       nothing, the ending's Esc is a withdrawal), never an answer that leads to a move."""

    def __init__(self, win: "TableMeasureWindow") -> None:
        super().__init__(win, Qt.WindowType.Dialog | Qt.WindowType.CustomizeWindowHint
                         | Qt.WindowType.WindowTitleHint | Qt.WindowType.WindowCloseButtonHint)
        # A4 (4.3.50): the window logs this pop-up's page and answer itself
        self._cq_question_skip = True
        self._win = win
        self.setObjectName("i1io_table_popup")
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.setSizeGripEnabled(False)
        self.setWindowTitle(tr("X-Rite i1iO table (Beta)"))
        # THE HAND PATH'S MEASUREMENT WINDOWS ARE THE MODEL (the owner, 2026-11-18: "look how
        # we handle button positioning and colors in other pop ups so things look similar"):
        # the margins and spacing of "All Strips Read" and the unread-patches window, a bold
        # title above the text, no icon, the answers in a QDialogButtonBox by role, so the
        # application's style (main.py: WinButtonLayoutStyle) puts them in the platform's
        # order, the confirming answer filled in the Measure tab's accent through
        # tint_dialog_primary, a discarding one marked destructive (never filled), as M-END.
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(16)
        # the window's question area and answers are put here by the window (_build_popup)
        self.foot = AcceptDefaultButtonBox(self)
        self.foot.setObjectName("i1io_table_popup_footer")
        self.problem_btn = QPushButton(tr("Report a problem"), self.foot)
        self.problem_btn.setObjectName("i1io_table_popup_problem")
        self.end_btn = QPushButton(tr("End measurement"), self.foot)
        self.end_btn.setObjectName("i1io_table_popup_end")
        self.close_btn = QPushButton(tr("Close"), self.foot)
        self.close_btn.setObjectName("i1io_table_popup_close")
        #: fix round, S-1: the countdown page's only button (the tab's Stop is behind the modal
        #: pop-up): stops before the arm moves, as the tab's Stop does
        self.stop_btn = QPushButton(tr("Stop"), self.foot)
        self.stop_btn.setObjectName("i1io_table_popup_stop")
        self.stop_btn.setMinimumHeight(46)
        self.foot.addButton(self.problem_btn, QDialogButtonBox.ButtonRole.HelpRole)
        self.foot.addButton(self.end_btn, QDialogButtonBox.ButtonRole.DestructiveRole)
        self.foot.addButton(self.close_btn, QDialogButtonBox.ButtonRole.RejectRole)
        self.foot.addButton(self.stop_btn, QDialogButtonBox.ButtonRole.DestructiveRole)
        for b in (self.problem_btn, self.end_btn, self.close_btn, self.stop_btn):
            # the height the application's button style gives (a fixed 32 px, as the hand
            # path's horizontal rows set, was overridden by the style's own minimum and the
            # last button of a stacked box was cut: measured on screen)
            b.setAutoDefault(False)
            b.setDefault(False)
            b.setVisible(False)
        self.problem_btn.clicked.connect(win._on_problem)
        self.end_btn.clicked.connect(win._on_end_pressed)
        self.close_btn.clicked.connect(win._on_close_pressed)
        self.stop_btn.clicked.connect(win._on_stop)
        lay.addWidget(self.foot)
        #: where the window last put the pop-up (a later difference is the person's move)
        self.placed_at = None
        #: 4.3.122: where the SYSTEM put it while it opened. macOS moves a window that becomes modal
        #: to the middle of the screen and Qt moves it back, 6 to 100 ms later (measured on screen);
        #: a pop-up closed in between (the countdown) looked dragged there, and that was remembered
        self.put_by_system = None
        self._opened_at = 0.0
        self.watch_answer_key()

    def showEvent(self, event) -> None:      # noqa: N802
        self.put_by_system, self._opened_at = None, time.monotonic()
        super().showEvent(event)

    def moveEvent(self, event) -> None:      # noqa: N802
        super().moveEvent(event)
        if event.spontaneous() and time.monotonic() - self._opened_at < POPUP_SETTLE_S:
            self.put_by_system = self.pos()

    def away(self) -> bool:
        """It is not where the window put it (4 px are nothing)."""
        return self.placed_at is not None and not _near(self.pos(), self.placed_at)

    def dragged(self) -> bool:
        """The person moved it: it is neither where the window nor where the system put it."""
        return self.away() and not (self.put_by_system is not None
                                    and _near(self.pos(), self.put_by_system))

    def reject(self) -> None:      # Esc: the window's own Esc, never a hidden answer
        self._win.reject()

    def closeEvent(self, event) -> None:      # noqa: N802 - the title bar's close box
        if self._win._finished:
            event.accept()
            return
        event.ignore()
        self._win._on_close_pressed()


class _AimSession:
    """4.3.119 (issue 129): what the aiming pages remember while this ChromIQ runs, never on
    disk: the kinds of target whose full explanation was shown, and where the person dragged an
    aiming window to."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.explained: "set[str]" = set()
        self.place = None               # QPoint of the pop-up's frame, or None


AIM_SESSION = _AimSession()


class _AimForm:
    """How one aiming question is shown in the pop-ups: in full (the first of its kind in this
    ChromIQ) or small, with its picture. The question, its answers and its texts are the same."""

    def __init__(self, small: bool, kind: str, title: str, body: str, line: str, geo,
                 pieces: bool, offer: bool) -> None:
        self.small, self.kind, self.title, self.body = small, kind, title, body
        self.line, self.geo, self.pieces, self.offer = line, geo, pieces, offer


# ---- the window -------------------------------------------------------------------------------

class TableMeasureWindow(QFrame):
    """One START on the i1iO table: a PANEL in the Measure tab's own measurement area (Basti,
    2026-11-17, after watching the first version: no window over the chart preview). The
    tab puts it where its options stand while a hand measurement runs, locks the rest of the
    app as a hand measurement does, and lets the preview follow the job (:attr:`progress`).
    Nothing of it is modal and nothing covers the preview; the GUI thread keeps running."""

    #: display only, for the tab's preview: the job's row / patch progress, and where the arm
    #: should point while the person aims (a dict, see TableJob.on_progress and _aim_event)
    progress = pyqtSignal(dict)

    #: the run's measurement file was written: (path, the job's Save detail)
    saved = pyqtSignal(object, dict)
    #: the window is done: "consent_declined", "not_started", "ended", "usb_missing", ...
    finished_with = pyqtSignal(str)
    #: the pop-up presentation (quiet mode): a line for the Measure tab's log (what the table
    #: does, each question asked and the answer given)
    log_line = pyqtSignal(str)
    #: the pop-up presentation: whether anything can move now (the tab's Stop and Report a
    #: problem follow it)
    moving_changed = pyqtSignal(bool)
    #: the pop-up presentation: the sound a pop-up plays as it opens (a ``core.sound`` name)
    cue = pyqtSignal(str)
    #: 4.3.52: the switch-off alarm (a ``core.sound`` name, and whether it plays even with the
    #: sounds switched off: ALARM_IGNORES_SOUND_SETTING); connected in both presentations
    alarm = pyqtSignal(str, bool)
    #: 4.3.52: a line for the Measure tab's notice area ("" clears it): the guidance is off,
    #: or the countdown before the arm moves
    notice = pyqtSignal(str)
    #: what that line says in one short line where the room is short (4.3.135);
    #: written by `_tell` before `notice` is sent, "" = the text's first sentence
    notice_short = ""

    def __init__(self, parent, settings, sheet: dict, run, chart_args, *, only_locs=None,
                 mode: str = "manual", replace_agreed: bool = False, archive=None,
                 stamp: "str | None" = None, presentation: "str | None" = None,
                 dual=None, dual_use: str = "", chosen=None, chosen_note: str = "", strip_of=None,
                 aim_at: "str | None" = None) -> None:
        super().__init__(parent)
        self.setObjectName("i1io_table_window")
        self._settings = settings
        #: the X-Rite i1Pro 2 dual scan on the table (Preferences > Beta, 2026-11-18, a first
        #: try): workflow.i1io.table.dual_rows.DualSetup, or None (the table as always)
        self._dual = dual
        #: what its M1 and M2 are for, a sentence true for the run type (the Measure tab says it)
        if dual is not None and not dual_use:
            from workflow.dual_scan.session import what_it_is_for
            dual_use = what_it_is_for(dual.chosen, where="table")
        self._dual_use = dual_use
        #: 4.3.122: whether the notice about a first i1Pro (Rev A to D) was shown
        self._first_i1pro_said = False
        self._standard_said = False
        #: "panel" (the first measurement, asking after each step) or "popups" (quiet mode),
        #: decided at START and kept for the whole session
        self.presentation = presentation or presentation_for(settings)
        self._popups = self.presentation == PRESENTATION_POPUPS
        self._popup: "TablePopup | None" = None
        self._popup_area = None
        self._keep_free = None
        self._place_is_the_persons = False
        #: 4.3.119: the small aiming window (see _aim_form_for)
        self._aim_spot = None
        self._aim_next: "_AimForm | None" = None
        self._aim_form: "_AimForm | None" = None
        self._aim_asked = None
        self._aim_picture = self._aim_info = None
        self._logged_state: "list[str]" = []
        self._sheet = sheet
        self._run = run
        self._chart_args = list(chart_args or [])
        self._only_locs = only_locs
        #: ONLY THESE STRIPS (Beta, 2026-11-29): the tab's StripChoice (None: off), the START
        #: line for the first page, and the tab's location -> strip label rule
        self._chosen = chosen
        self._chosen_note = str(chosen_note or "")
        self._strip_of = strip_of
        #: AIM AT (Beta, 2026-11-29): "centres" or "corners", the Measure tab's choice at
        #: START, kept for the whole sitting (the job's set_options)
        self._aim_at = aim_at if aim_at in ("centres", "corners") else "centres"
        self._mode = mode
        self._replace_agreed = bool(replace_agreed)
        self._archive = archive
        self._stamp = stamp or unique_stamp(run)
        self.job = None
        self._token = 0
        self._busy = False
        self._then = None
        self._last = None
        self._again_rows: "list[int]" = []
        #: 4.3.95: a row was refused because a new white is due, and nothing a person answered
        #: and no row read has come since (the second such refusal stops, see _on_refused)
        self._cal_due_refused = False
        #: 4.3.95 (CALLOOP95 review, SHOULD-1): the Keep measuring row _ReadRow took off
        #: _again_rows for the call now running; put back when that call is refused because a
        #: new white is due, so it is read after the white and the new aims
        self._again_taken: "int | None" = None
        self._finished = False
        self._closed_job = False
        self._ending_open = False
        self._report_step: "str | None" = None
        self._pending_save_retry = False
        self._log_name = ""
        self.pages_shown: "list[str]" = []      # what the window showed, in order (tests)
        #: a Stop, a failed row or a problem in this window: the "don't ask again" offer is
        #: not made (NEXT_STEPS 4d), whatever the job's close() says
        self._troubled = False
        #: review 10, B-1: the person quit ChromIQ during this session
        self._quit_wanted = False
        self._archived = False
        #: round B: the token a press of the instrument's button must carry to answer the
        #: aiming question shown now (None: no such question, or it was answered here)
        self._aim_token: "str | None" = None
        self._press_seen = 0
        #: the mark the last aiming question was answered for by the instrument's button
        self._aimed_by_button: "int | None" = None
        #: review 14, S-1: the hands-off answers of the page shown that are not pressable yet
        self._not_ready: "list" = []
        self._ready_timer = QTimer(self)
        self._ready_timer.setSingleShot(True)
        self._ready_timer.timeout.connect(self._hands_off_ready)
        self._press_timer = QTimer(self)
        self._press_timer.setInterval(100)
        self._press_timer.timeout.connect(self._poll_button)
        #: 4.3.52: the switch-off alarm's repeat, and how often it played (tests, the log)
        self._alarm_timer = QTimer(self)
        self._alarm_timer.setInterval(ALARM_REPEAT_MS)
        self._alarm_timer.timeout.connect(self._alarm_tick)
        self.alarm_plays = 0
        #: 4.3.52: every countdown second the window was told about (tests, the driver)
        self.countdowns_seen: "list[int]" = []
        self._build()
        # review 2, M-1: the job reaches the window only through this relay (see _JobRelay)
        self._relay = _JobRelay()
        self._signals = self._relay.signals
        self.destroyed.connect(self._relay.detach)
        self._signals.done.connect(self._on_done, Qt.ConnectionType.QueuedConnection)
        self._signals.progress.connect(self._relay_progress, Qt.ConnectionType.QueuedConnection)

    # ---- layout --------------------------------------------------------------------------
    #: the Stop button's own look (review 10, M-3): the one Stop, the strongest control of the
    #: panel while anything can move, in the same place on every page
    STOP_QSS = stop_button_qss("QPushButton#i1io_table_stop")
    #: an answer button is never squeezed below its own height (review 10, M-2)
    ANSWER_MIN_H = 34

    def _build(self) -> None:
        """Review 10, M-2: the question's text and the note stand in ONE scroll area that
        takes all the free height (it scrolls only when the page is longer than the tab); the
        ticks under it, always in view; the answers under them in rows that never overlap (two to a row only when
        both labels fit), then the true state, and the footer is pinned at the bottom: the
        switch-off line, Report a problem and End measurement, and the one Stop."""
        body = QVBoxLayout(self)
        body.setContentsMargins(16, 8, 16, 8)
        body.setSpacing(8)
        self._header = QLabel(tr("MEASURE · X-RITE i1iO TABLE (BETA)"), self)
        self._header.setObjectName("i1io_table_header")
        self._header.setStyleSheet("letter-spacing: 1px; font-size: 11px;")
        body.addWidget(self._header)

        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        page = QWidget(self._scroll)
        self._page = QVBoxLayout(page)
        self._page.setContentsMargins(0, 0, 6, 0)
        self._page.setSpacing(10)
        self._title = QLabel("", page)
        self._title.setObjectName("i1io_table_title")
        self._title.setWordWrap(True)
        f = self._title.font()
        f.setBold(True)
        f.setPointSizeF(f.pointSizeF() * 1.15)
        self._title.setFont(f)
        self._text = QLabel("", page)
        self._text.setObjectName("i1io_table_text")
        self._text.setWordWrap(True)
        self._text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._text.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self._page.addWidget(self._title)
        self._page.addWidget(self._text)

        # the person's own words (M-I1IO-DRIVE-NOTE), under the question it is about
        self._note_box = QWidget(page)
        nb = QVBoxLayout(self._note_box)
        nb.setContentsMargins(0, 4, 0, 0)
        nb.setSpacing(4)
        from workflow import measurement_messages as M
        n_title, n_body = M.M_I1IO_DRIVE_NOTE.render()
        self._note_title = QLabel(n_title, self._note_box)
        self._note_title.setWordWrap(True)
        self._note_edit = QPlainTextEdit(self._note_box)
        self._note_edit.setObjectName("i1io_table_note")
        self._note_edit.setFixedHeight(64)
        self._note_hint = QLabel(n_body, self._note_box)
        self._note_hint.setWordWrap(True)
        self._note_save = QPushButton(tr("Save note"), self._note_box)
        self._note_save.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._note_save.clicked.connect(self._on_save_note)
        nb.addWidget(self._note_title)
        nb.addWidget(self._note_edit)
        nb.addWidget(self._note_hint)
        nb.addWidget(self._note_save, 0, Qt.AlignmentFlag.AlignRight)
        self._note_box.setVisible(False)
        self._page.addWidget(self._note_box)
        self._page.addStretch(1)
        self._scroll.setWidget(page)
        # the text's height follows the width the viewport really has (it is known only once
        # the panel is laid out, and changes when the scroll bar comes or goes)
        self._scroll.viewport().installEventFilter(self)
        body.addWidget(self._scroll, 1)

        # the ticks, the answers and the status line in one box under the text (round A: in
        # the lowest panel the box scrolls with the text, so nothing ever stands over it)
        self._answers = QWidget(self)
        av = QVBoxLayout(self._answers)
        av.setContentsMargins(0, 0, 0, 0)
        av.setSpacing(8)
        # the ticks under the text they confirm, never scrolled out of sight (on screen, the
        # consent's tick sat under a long text and its button stayed grey with no tick in view)
        self._ticks = QVBoxLayout()
        self._ticks.setSpacing(4)
        av.addLayout(self._ticks)

        # the answers: two to a row when both labels fit the column, else one
        self._choices = QGridLayout()
        self._choices.setHorizontalSpacing(8)
        self._choices.setVerticalSpacing(6)
        av.addLayout(self._choices)

        # one line for what the panel is waiting for or what was just done
        self._status = _StatusLine("", self._answers)
        self._status.setVisible(False)
        self._status.setObjectName("i1io_table_status")
        self._status.setWordWrap(True)
        av.addWidget(self._status)
        body.addWidget(self._answers)

        # the true state, after every step, and live while a step runs
        self._state = QLabel("", self)
        self._state.setObjectName("i1io_table_state")
        self._state.setWordWrap(True)
        self._state.setFrameShape(QFrame.Shape.StyledPanel)
        self._state.setContentsMargins(8, 6, 8, 6)
        self._state.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        self._state.setVisible(False)
        body.addWidget(self._state)
        # 4.3.57 (item 21): every text of a page can be selected and copied (the table owner
        # could not copy the positions a stop page showed him): mouse selection, the context
        # menu's Copy, and Cmd+C once clicked (ClickFocus; no Tab stop, so the no-default-button
        # rule of the pop-up stays as it is)
        for lab in (self._title, self._text, self._state, self._status):
            lab.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        # the footer: pinned, the same place on every page
        line = QFrame(self)
        line.setFrameShape(QFrame.Shape.HLine)
        body.addWidget(line)
        self._switch_off = QLabel(tr("To stop the arm at once, switch the table off at its "
                                     "power switch. Stop below lets the move that has "
                                     "started finish, then nothing more moves."), self)
        self._switch_off.setWordWrap(True)
        f2 = self._switch_off.font()
        f2.setBold(True)
        self._switch_off.setFont(f2)
        body.addWidget(self._switch_off)
        foot = QHBoxLayout()
        foot.setSpacing(8)
        self._problem_btn = QPushButton(tr("Report a problem"), self)
        self._problem_btn.setObjectName("i1io_table_problem")
        self._problem_btn.clicked.connect(self._on_problem)
        self._end_btn = QPushButton(tr("End measurement"), self)
        self._end_btn.setObjectName("i1io_table_end")
        self._end_btn.clicked.connect(self._on_end_pressed)
        self._close_btn = QPushButton(tr("Close"), self)
        self._close_btn.clicked.connect(self._on_close_pressed)
        for b in (self._problem_btn, self._end_btn, self._close_btn):
            b.setMinimumHeight(self.ANSWER_MIN_H)
        foot.addWidget(self._problem_btn)
        foot.addStretch(1)
        foot.addWidget(self._end_btn)
        foot.addWidget(self._close_btn)
        body.addLayout(foot)
        self._stop_btn = QPushButton(tr("Stop"), self)
        self._stop_btn.setObjectName("i1io_table_stop")
        self._stop_btn.setToolTip(tr("ChromIQ stops before the next move. A move that has "
                                     "started finishes first."))
        self._stop_btn.setStyleSheet(self.STOP_QSS)
        self._stop_btn.setMinimumHeight(46)
        self._stop_btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._stop_btn.clicked.connect(self._on_stop)
        body.addWidget(self._stop_btn)
        self._moving_controls(False)
        self._end_btn.setVisible(False)
        # Esc as on the hand path's ending (review 10, S-1): the Close button's way out, never
        # an answer that moves (a question open is withdrawn with its own "no")
        from PyQt6.QtGui import QKeySequence, QShortcut
        # (the whole main window, as the hand path's key filter takes Esc anywhere in it; a
        # hidden panel's shortcut is never live)
        self._esc = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        self._esc.setContext(Qt.ShortcutContext.WindowShortcut)
        self._esc.activated.connect(self.reject)
        if self._popups:
            self._build_popup()

    # ---- the pop-up presentation (quiet mode, the owner 2026-11-18) ----------------------------
    def _build_popup(self) -> None:
        """The question area and the answers move into the pop-up: the same widgets, built by the
        same page builders, so the panel and the pop-ups share one definition of every question
        (title, text, answers, which answer is the hands-off confirmation)."""
        pop = self._popup = TablePopup(self)
        body = self.layout()
        for w in (self._scroll, self._answers):
            body.removeWidget(w)
            w.setParent(pop)
        plo = pop.layout()
        plo.insertWidget(0, self._scroll, 1)
        plo.insertWidget(1, self._answers)
        # the title as the hand path's windows set theirs: bold, in the text's size
        f = self._title.font()
        f.setPointSizeF(self._text.font().pointSizeF())
        self._title.setFont(f)
        # the answers in a button box by role (the grid stays empty in this presentation)
        self._answer_box = AcceptDefaultButtonBox(self._answers)
        self._answer_box.setObjectName("i1io_table_popup_answers")
        av = self._answers.layout()
        av.insertWidget(av.indexOf(self._status), self._answer_box)
        #: the aiming page's third answer (_offer_answer) at the left of the answers' own row
        #: (Basti, 2026-12-22); where that row is too long for the left column, a row above it
        self._answer_line = QHBoxLayout()
        self._answer_line.setSpacing(12)
        av.insertLayout(av.indexOf(self._answer_box), self._answer_line)
        av.removeWidget(self._answer_box)
        self._answer_line.addWidget(self._answer_box, 1)
        self._offer_row = QHBoxLayout()
        self._offer_row.addStretch(1)
        av.insertLayout(av.indexOf(self._answer_line), self._offer_row)
        self._button_roles = {}
        # the true state goes to the log in this presentation (after every step, and live)
        self._state.setVisible(False)
        self._status.on_text = self._status_said

    def set_popup_area(self, fn) -> None:
        """*fn()* gives the screen rectangle the pop-up opens in (the Measure tab's left column,
        beside the chart preview), or None."""
        self._popup_area = fn

    def set_aim_spot(self, fn) -> None:
        """4.3.119: *fn()* gives (the preview's ringed target, the page in the preview, the
        available area of the main window's screen), all in screen coordinates, or None."""
        self._aim_spot = fn

    def set_keep_free(self, fn) -> None:
        """4.3.141: *fn()* gives the height on the screen (y) below which the pop-up covers nothing: the
        tab's switch-off line and, under it, the tab's Stop. None: not known."""
        self._keep_free = fn

    def popup(self) -> "TablePopup | None":
        return self._popup

    # ---- the small aiming window (4.3.119, issue 129) ----------------------------------------
    def _aim_form_for(self, res, title: str, body: str, offer_text: str) -> "tuple[str, _AimForm]":
        """(the text to show, the form) of the aiming question *res*, whose full text is
        *body*: the full page the first time its kind of target is asked for in this ChromIQ,
        after that the small window (with *offer_text*, the short offer of the last aiming
        points, where the job offers them). Display only: the question and its answers do not
        change, and the same question shown again keeps its form."""
        from ui import i1io_aim_picture as P
        from workflow import measurement_messages as M
        d = res.detail
        kind = P.aim_kind(d)
        if self._aim_asked is not None and self._aim_asked[0] is res:
            small = self._aim_asked[1]
        else:
            # a cross has no short words of its own (START refuses such a chart first)
            small = kind in AIM_SESSION.explained and kind != P.CROSS
        self._aim_asked = (res, small)
        AIM_SESSION.explained.add(kind)
        line, safety = M.M_I1IO_DRIVE_AIM_SMALL.render(patch=d.get("patch") or "?")
        if kind != P.PATCH:
            line = title                 # "Aim at the bracket at the top-left corner"
        text = body
        if small:
            parts = [safety]
            if d.get("button_unavailable") in _BUTTON_MEANT_BUT_NOT_NOW and not (
                    d.get("button") and d.get("button_token")):
                parts.append(M.M_I1IO_DRIVE_AIM_SMALL_NOT_NOW.render()[1])
            if offer_text:
                parts.append(offer_text)
            text = "\n\n".join(parts)
        geo = P.aim_geometry(self._sheet, self.job.page, d) if self.job is not None else None
        try:
            from core.app_log import line as _log_line
            _log_line("table aiming window", form="small" if small else "full", target=kind,
                      picture=geo is not None, offer=bool(offer_text))
        except Exception:      # noqa: BLE001
            pass
        return text, _AimForm(small, kind, title, body, line, geo, in_pieces(self._sheet),
                              bool(offer_text))

    def _dress_popup(self, form: "_AimForm | None") -> None:
        """The pop-up's margins, the picture and the (i) for *form*; None: any other page, as it
        always was."""
        small = form is not None and form.small
        lay = self._popup.layout()
        lay.setContentsMargins(*((18, 16, 18, 14) if small else (24, 20, 24, 20)))
        lay.setSpacing(10 if small else 16)
        page = self._scroll.widget()
        if form is not None and self._aim_picture is None:
            from ui.i1io_aim_picture import AimPicture
            from ui.tooltip_button import TooltipButton
            self._aim_picture = AimPicture(page, measure_tab_accent())
            self._aim_info = TooltipButton("", "", page)
        left = top = 0
        if self._aim_picture is not None:
            geo = form.geo if form is not None else None
            self._aim_picture.setVisible(geo is not None)
            self._aim_info.setVisible(small)
            if geo is not None:
                self._aim_picture.set_aim(geo, (
                    tr("Picture of the piece with the place to aim at marked. {target}")
                    if form.pieces else
                    tr("Picture of the sheet with the place to aim at marked. {target}")
                ).format(target=form.line))
                self._aim_picture.move(0, 0)
                left = self._aim_picture.width() + 14 if small else 0
                top = 0 if small else self._aim_picture.height() + 12
            if small:
                self._aim_info.set_content(form.title, form.body)
                self._aim_info.raise_()
        self._title.setContentsMargins(0, 0, 28 if small else 0, 0)
        self._page.setContentsMargins(left, top, 6, 0)
        page.setMinimumHeight(self._aim_picture.height() if left else 0)

    def _put_aim_info(self) -> None:
        """The (i) at the end of the small window's first line."""
        b = self._aim_info
        if b is not None and not b.isHidden():
            b.move(self._scroll.viewport().width() - 6 - b.width(), 0)

    def _close_aim_help(self) -> None:
        """The (i)'s own window never outlives its question: the instrument's button can answer
        while it is open, and nothing may stand open while the arm moves (condition 2)."""
        if self._aim_info is None or self._popup is None:
            return
        for w in self._popup.findChildren(QDialog):
            if w.isVisible():
                w.reject()

    def _place_aim_popup(self) -> bool:
        """The aiming pages' own place: where the person dragged one in this ChromIQ, else
        beside the target ringed in the preview. False: no such place (the usual one then)."""
        from PyQt6.QtCore import QPoint, QSize
        pop = self._popup
        pos = AIM_SESSION.place
        if pos is not None and not self._on_a_screen(pos):
            pos = None
        if pos is None:
            try:
                spot = self._aim_spot() if self._aim_spot is not None else None
            except Exception:      # noqa: BLE001 - the usual place then
                log.debug("i1iO table: the ringed target's place is not known", exc_info=True)
                spot = None
            if spot is None:
                return False
            from ui.i1io_aim_picture import place_beside
            size = pop.frameGeometry().size()
            if not pop.isVisible():
                size = QSize(pop.width(), pop.height() + 28)       # the title bar to come
            pos = place_beside(spot[0], size, spot[2], spot[1], *spot[3:])
        if pop.pos() != pos:
            pop.move(pos)
        pop.placed_at = QPoint(pos)
        return True

    def _popup_was_dragged(self) -> bool:
        return self._popup.dragged()

    def popup_open(self) -> bool:
        """A pop-up of this window is on screen (the job waits for its answer)."""
        p = self._popup
        try:
            return p is not None and p.isVisible()
        except RuntimeError:          # gone
            return False

    def _say(self, text: str) -> None:
        """A line for the Measure tab's log (pop-up presentation only)."""
        if self._popups and text:
            self.log_line.emit(self._for_the_instrument(str(text)))

    def _for_the_instrument(self, text: str) -> str:
        """4.3.122: the pages and log lines name the i1Pro 2 as the instrument in the arm. With
        a first i1Pro there they say i1Pro, in every language (the name is never translated). A
        text that tells the two apart (it names "Rev A") stays as it is."""
        if text and self.job is not None and getattr(self.job, "first_i1pro", False) \
                and "Rev A" not in text:
            return text.replace("i1Pro 2", "i1Pro")
        return text

    def _status_said(self, text: str) -> None:
        # a status line said while no pop-up shows it (a Stop pressed while a step runs, a quit)
        if text and not self.popup_open():
            self._say(text)

    def _area_rect(self):
        fn = self._popup_area
        try:
            r = fn() if fn is not None else None
        except Exception:      # noqa: BLE001 - placed by the screen then
            r = None
        if r is not None and r.width() > 0 and r.height() > 0:
            return r
        from PyQt6.QtGui import QGuiApplication
        scr = QGuiApplication.primaryScreen()
        if scr is None:
            return None
        av = scr.availableGeometry()
        from PyQt6.QtCore import QRect
        return QRect(av.x() + 40, av.y() + 40, min(POPUP_MAX_W + 32, av.width() - 80),
                     max(300, av.height() - 80))

    def _popup_width(self) -> int:
        """The pop-up's width: the Measure tab's left column (at most POPUP_MAX_W), WIDER when
        the page's answers would not fit side by side in it (the project owner, 2026-11-20: a
        table pop-up had its buttons under each other; the app's other pop-ups keep them in one
        row). Widened up to POPUP_WIDE_MAX_W and the screen; only answers that do not fit even
        then are stacked."""
        r = self._area_rect()
        base = POPUP_MAX_W if r is None else max(POPUP_MIN_W, min(POPUP_MAX_W, r.width() - 32))
        need = self._popup_row_need()
        if self._aim_form is not None and self._aim_form.small:
            # 4.3.119: the small aiming window
            base = POPUP_AIM_W
            if self._aim_form.offer:
                base = max(base, min(POPUP_AIM_OFFER_W, r.width() if r else POPUP_AIM_OFFER_W))
        if need <= base:
            return base
        cap = POPUP_WIDE_MAX_W
        try:
            from PyQt6.QtGui import QGuiApplication
            scr = (self._popup.screen() if self._popup is not None else None) \
                or QGuiApplication.primaryScreen()
            if scr is not None:
                cap = min(cap, scr.availableGeometry().width() - 80)
        except Exception:      # noqa: BLE001 - the cap alone then
            pass
        return max(base, min(need, cap))

    #: the third answer has room in the answers' row (_popup_row_need)
    _offer_beside = True

    def _popup_row_need(self) -> int:
        """The pop-up's width that holds this page's answers in one row (0: no answers)."""
        pop = self._popup
        box = getattr(self, "_answer_box", None)
        made = list(getattr(self, "_buttons", []) or [])
        if pop is None or box is None or not made:
            return 0
        try:
            m = pop.layout().contentsMargins()
            sp = box.layout().spacing() if box.layout() is not None else 12
            alone = self._offer_answer(made)
            row = sum(max(b.sizeHint().width(), b.minimumSizeHint().width()) for b in made
                      if b is not alone) + max(6, sp) * (len(made) - 1 - (alone is not None))
            sides = m.left() + m.right()
            if alone is not None:
                own = max(alone.sizeHint().width(), alone.minimumSizeHint().width())
                line = row + self._answer_line.spacing() + own
                r = self._area_rect()
                # one row, as wide as the left column at most: a wider window covers the sheet
                self._offer_beside = r is None or line + sides <= r.width()
                row = line if self._offer_beside else max(row, own)
            return row + sides
        except RuntimeError:          # a button gone with its page
            return 0

    def _offer_answer(self, made) -> "QPushButton | None":
        """The aiming page's third answer, "Sheet not moved", on a page that offers the last
        aiming points (4.3.119): it stands at the left of the answers' row, so "Aimed" and "End
        this step" stay where every aiming page has them. None on every other page."""
        f = self._aim_form
        if f is None or not f.offer:
            return None
        want = (choice_label("aimed", "same place"), piece_choice_label("aimed", "same place"))
        return next((b for b in made if b.text() in want), None)

    def _host_width(self) -> int:
        """The width the answers are laid out in: the panel's, or the pop-up's."""
        if self._popups:
            m = self._popup.layout().contentsMargins()
            return self._popup_width() - m.left() - m.right() + 32
        return self.width()

    def _fit_popup(self) -> None:
        """The pop-up's size for the page it shows: its width from the left column, its height
        what the page needs, at most the column's height. A page longer than that scrolls with
        its answers after its text (review 13, S-3: no part of a question, a safety sentence
        least of all, below the edge while its answers are in view); the ending's answers stay
        under its text (nothing moves on them)."""
        pop = self._popup
        if pop is None or getattr(self, "_fitting_popup", False):
            return
        self._fitting_popup = True
        try:
            area = self._area_rect()
            w = self._popup_width()
            max_h = max(260, area.height() - 32) if area is not None else 700
            if self._aim_form is not None and pop.screen() is not None:
                # 4.3.119: an aiming page stands beside its target, anywhere on the screen, so
                # the left column's height does not bound it
                max_h = max(max_h, pop.screen().availableGeometry().height() - 60)
            lay = pop.layout()
            m = lay.contentsMargins()
            sp = lay.spacing()
            inner = max(1, w - m.left() - m.right())
            sb = self._scroll.verticalScrollBar().sizeHint().width()
            pm = self._page.contentsMargins()       # 4.3.119: the aiming picture's room
            tw = max(1, inner - 2 * self._scroll.frameWidth() - sb - 6 - pm.left() - pm.right())
            text_h, n = 0, 0
            real = pop.isVisible() and self._scroll.viewport().width() > 40
            if real:
                # on screen: the heights the labels really have at the viewport's width
                # (_fit_text set them), not an estimate
                tw = max(1, self._scroll.viewport().width() - 6 - pm.left())
            for lab in (self._title, self._text):
                if lab.text():
                    # a label's heightForWidth never answers less than its own minimum, which
                    # _fit_text may have set at an older, narrower width (measured on screen:
                    # an empty band under the ending's text)
                    old_min = lab.minimumHeight()
                    lab.setMinimumHeight(0)
                    text_h += lab.heightForWidth(tw)
                    lab.setMinimumHeight(old_min)
                    n += 1
            if self._note_box.isVisibleTo(pop) or getattr(self, "_note_sticky", False):
                text_h += self._note_box.sizeHint().height()
                n += 1
            text_h += self._page.spacing() * max(0, n - 1) + 8 + pm.top()
            if self._scroll.widget() is not None:
                text_h = max(text_h, self._scroll.widget().minimumHeight())
            alay = self._answers.layout()
            ans_h = (alay.totalHeightForWidth(inner) if alay is not None
                     and alay.hasHeightForWidth() else 0)
            # the polished buttons (the app's button font makes them taller than a hint taken
            # before the pop-up was shown: measured on screen, the last answer was cut)
            ans_h = max(ans_h, self._answers.sizeHint().height(),
                        self._answers.minimumSizeHint().height())
            foot_h = pop.foot.sizeHint().height() if not pop.foot.isHidden() else 0
            fixed = m.top() + m.bottom() + foot_h + sp * 2
            if self._aim_form is not None and not foot_h:
                fixed -= sp                       # an aiming page: no footer, one gap less
            fits = fixed + text_h + ans_h + sp <= max_h
            pinned = self._answers_pinned()
            in_scroll = not fits and not pinned
            self._place(self._answers, in_scroll, after=self._scroll)
            if fits:
                self._scroll.setMinimumHeight(text_h)
                # 4.3.50 integration: what the layout really gives the answers when the page
                # fits (the scroll area takes any extra height, the answers keep their minimum,
                # and the layout has two spacings, not three): the size hint here left an empty
                # band of 31 px under a longer text (home_at_end, test_quiet_popups); the
                # layout's own minimum below still keeps every button whole
                ans_fit = max(alay.totalHeightForWidth(inner) if alay is not None
                              and alay.hasHeightForWidth() else 0,
                              self._answers.minimumSizeHint().height())
                h = fixed + text_h + ans_fit
            else:
                left = max_h - fixed - (0 if in_scroll else ans_h + sp)
                self._scroll.setMinimumHeight(max(self._text.fontMetrics().lineSpacing() * 3,
                                                  left))
                h = max_h
            self._room_level = 2 if in_scroll else 0
            pop.setFixedWidth(w)
            # never lower than what the layout itself needs at this width (measured on screen:
            # the buttons' own height under the app's button font is more than a size hint
            # counted, and the lowest row was cut)
            lay.activate()
            h = max(int(h), int(lay.totalMinimumSize().height()))
            if pop.height() != h:
                pop.setFixedHeight(int(h))
        finally:
            self._fitting_popup = False

    def _place_offer_answer(self, alone) -> None:
        """The aiming page's third answer at the left of the answers' row (Basti, 2026-12-22:
        the one answer whose place is fixed and not the style's), or in the row above them where
        the left column has no room for it."""
        self._popup_row_need()                        # says whether it has room beside them
        here, other = ((self._answer_line, self._offer_row) if self._offer_beside
                       else (self._offer_row, self._answer_line))
        other.removeWidget(alone)
        if here.indexOf(alone) < 0:
            here.insertWidget(0, alone)

    def _flow_popup_choices(self, made) -> None:
        """The answers into the pop-up's button box, each with its role (the platform's order,
        through the application's style); one above the other when they do not fit side by
        side at the pop-up's width."""
        box = self._answer_box
        roles = self._button_roles
        alone = self._offer_answer(made)
        if alone is not None:
            self._place_offer_answer(alone)
        made = [b for b in made if b is not alone]
        for b in made:
            if box.buttonRole(b) == QDialogButtonBox.ButtonRole.InvalidRole:
                box.addButton(b, roles.get(id(b), QDialogButtonBox.ButtonRole.ActionRole))
        if not made:
            return
        m = self._popup.layout().contentsMargins()
        inner = self._popup_width() - m.left() - m.right()
        sp = box.layout().spacing() if box.layout() is not None else 12
        need = sum(max(b.sizeHint().width(), b.minimumSizeHint().width()) for b in made) \
            + max(6, sp) * (len(made) - 1)
        box.setOrientation(Qt.Orientation.Horizontal if need <= inner
                           else Qt.Orientation.Vertical)
        self._choice_cols = len(made) if need <= inner else 1

    def _style_popup_buttons(self) -> None:
        """The answers' look, as the hand path's windows: the confirming answer filled in the
        Measure tab's accent (``tint_dialog_primary``, objectName "primary") while it can be
        pressed, a discarding one marked destructive, the rest plain; End measurement in the
        look of the tab's own Stop. The filled answer is the default (condition 4, item 80)."""
        from ui.default_button import mark_destructive
        from ui.widgets import tint_dialog_primary
        R = QDialogButtonBox.ButtonRole
        for b in list(self._answer_box.buttons()):
            role = self._answer_box.buttonRole(b)
            b.setStyleSheet("")
            waiting = b in self._not_ready
            # the row identity check's one answer keeps values that looked wrong: it is never the
            # filled button that invites a quick press
            b.setObjectName("primary" if role == R.AcceptRole and (b.isEnabled() or waiting)
                            and self._page_id_now() != "row_identity" else "")
            if role == R.DestructiveRole:
                mark_destructive(b)
            b.style().unpolish(b)
            b.style().polish(b)
        alone = self._offer_answer(list(getattr(self, "_buttons", []) or []))
        if alone is not None:
            alone.setStyleSheet("")
            alone.setObjectName("")
            alone.style().unpolish(alone)
            alone.style().polish(alone)
        tint_dialog_primary(self._answers, measure_tab_accent())
        for b in self._not_ready:
            # review 14, S-1: not yet ready: the same font and frame (so the same size), no fill
            try:
                b.setStyleSheet(b.styleSheet() + self.NOT_READY_QSS)
            except RuntimeError:          # gone with its page
                pass
        qss = getattr(self, "_stop_qss", "")
        if qss:
            self._popup.end_btn.setStyleSheet(qss)
        mark_destructive(self._popup.end_btn)
        self._answer_box.apply_default()

    #: fix round, S-1: the countdown's title, large
    COUNTDOWN_TITLE_QSS = "QLabel { font-size: 22pt; font-weight: 600; }"

    #: review 14, S-1: a hands-off answer in its first moment: shown, but not yet pressable
    NOT_READY_QSS = ("\nQPushButton:disabled { background: transparent; color: #8a8a8a;"
                     " border: 1px dashed #8a8a8a; }")

    def _hold_hands_off_answers(self, made) -> None:
        """Review 14, S-1: the answers of this page that ARE the hands-off confirmation are
        taken only once the page has been on screen for HANDS_OFF_READY_MS (in both
        presentations): until then they show as not yet ready, in their own size."""
        self._ready_timer.stop()
        labels = {tr(x) for x in HANDS_OFF_LABELS}
        held = [b for b in made if b.text() in labels and b.isEnabled()]
        self._not_ready = held
        if not held or HANDS_OFF_READY_MS <= 0:
            self._not_ready = []
            return
        for b in held:
            b.setEnabled(False)
            b.setToolTip(tr("This answer can be pressed in a moment."))
        # one timer, restarted by every page: only the page on screen now becomes ready
        self._ready_timer.start(int(HANDS_OFF_READY_MS))

    def _hands_off_ready(self) -> None:
        held, self._not_ready = list(self._not_ready), []
        for b in held:
            try:
                b.setEnabled(True)
                b.setToolTip("")
            except RuntimeError:          # gone with its page
                pass
        if self._popups and held:
            self._style_popup_buttons()

    def set_stop_style(self, qss: str) -> None:
        """The look of the tab's own Stop, for the pop-up's End measurement."""
        self._stop_qss = str(qss or "")

    def _refit_popup_unseen(self) -> None:
        """The re-fits of an opening pop-up while Qt shows it and the screen does not yet. Placing
        only. Twice: the second one knows the heights the texts and the answers have at the width
        the first one gave them."""
        pop = self._popup
        for _ in range(2):
            for w in [*reversed(pop.findChildren(QWidget)), pop]:       # the innermost first
                if w.layout() is not None:
                    w.layout().activate()
            self._refit_popup()

    def _refit_popup(self) -> None:
        try:
            if self._popup is not None and self._popup.isVisible():
                # the answers side by side when their POLISHED widths fit (the hand path's
                # M-END shows its three in one row; a hint taken before the style was applied
                # stacked them)
                self._flow_choices()
                self._fit_text()
                self._fit_popup()
                if self._popup.away() and not self._popup.dragged():
                    self._popup.move(self._popup.placed_at)      # the system moved it (put_by_system)
                if self._aim_form is not None and AIM_SESSION.place is None \
                        and not self._popup_was_dragged():
                    self._place_aim_popup()          # beside the target, at its real size
                self._keep_popup_on_screen()
        except RuntimeError:          # gone
            pass

    def _sync_popup_footer(self) -> None:
        """The pop-up's footer offers what the panel's footer offers now (Report a problem while
        the table is open, End measurement, Close), except an answer the page has already."""
        pop = self._popup
        if pop is None:
            return
        labels = {b.text() for b in getattr(self, "_buttons", [])}
        pairs = ((pop.problem_btn, self._problem_btn), (pop.end_btn, self._end_btn),
                 (pop.close_btn, self._close_btn))
        # the ending itself offers no End measurement (it IS the ending)
        on_ending = getattr(self, "_page_id", "") in ("end_of_session", "done")
        counting = getattr(self, "_page_id", "") == "countdown"
        # Basti, 2026-12-22: an aiming page keeps only its own answers. Nothing moves while it is
        # open, "End this step" leads to a page that offers End measurement, and the window's X
        # and Esc end the measurement as that button does (_on_close_pressed)
        aiming = getattr(self, "_page_id", "") == "aimed"
        pop.stop_btn.setVisible(counting)
        if counting:
            # the panel's own Stop look (red), by this button's own name (the tab's style
            # sheet names the tab's button, so it would not apply here: seen on screen)
            pop.stop_btn.setStyleSheet(stop_button_qss("QPushButton#i1io_table_popup_stop"))
        for mine, theirs in pairs:
            mine.setVisible(not theirs.isHidden() and mine.text() not in labels
                            and not (aiming and mine is not pop.close_btn)
                            and not ((on_ending or counting) and mine is pop.end_btn)
                            and not (getattr(self, "_page_id", "") == "problem"
                                     and mine is pop.problem_btn))
            mine.setEnabled(theirs.isEnabled())
        pop.foot.setVisible(counting or any(not b.isHidden() for b, _t in pairs))

    def _present_popup(self, page_id: str, title: str) -> None:
        """Open (or refresh) the pop-up for the page just built: only when an answer is
        needed, never while a job call runs."""
        pop = self._popup
        if pop is None:
            return
        if self._busy and page_id != "countdown":
            # never over a running step (condition 3); the step's result builds the next page.
            # The one exception is the countdown (fix round, S-1): it asks nothing, only Stop,
            # and it is closed one slice before the arm moves (job._countdown)
            log.warning("i1iO table: a page was built while a step runs; no pop-up for %s",
                        page_id)
            return
        self._style_popup_buttons()
        pop.setWindowTitle(title or tr("X-Rite i1iO table (Beta)"))
        self._sync_popup_footer()
        self._fit_popup()
        was_open = pop.isVisible()
        if not was_open:
            snd = POPUP_SOUND.get(page_id)
            if snd:
                self.cue.emit(snd)          # W-1: as the window appears
            # 4.3.134: its place and size before it is seen. The first page of a sitting was
            # seen about 66 px too low for about 30 ms, and grew by a line of text. The window
            # itself is made (hidden) before it is placed: made by show(), macOS counted its
            # title bar twice
            pop.winId()
            self._move_popup_into_place()
            from ui.window_place import before_it_is_seen
            before_it_is_seen(pop, self._refit_popup_unseen)
            pop.show()
            self._ask_for_attention(pop)
        # once shown and polished, again from the real heights (and once the text has been
        # fitted to the real width)
        QTimer.singleShot(0, self._refit_popup)
        QTimer.singleShot(120, self._refit_popup)
        self._answer_box.apply_default()
        pop.foot.apply_default()
        self._keep_popup_on_screen()

    @staticmethod
    def _ask_for_attention(pop) -> None:
        """Review 14, S-8: a pop-up that opens while ChromIQ is not the front app asks for
        attention (the Dock icon bounces, the taskbar entry flashes) until the person comes
        back; it never takes the keyboard from another app."""
        try:
            from PyQt6.QtGui import QGuiApplication
            from PyQt6.QtWidgets import QApplication
            if QGuiApplication.applicationState() != Qt.ApplicationState.ApplicationActive:
                QApplication.alert(pop, 0)
        except Exception:      # noqa: BLE001 - only a convenience
            log.debug("i1iO table: the attention request failed", exc_info=True)

    def _move_popup_into_place(self) -> None:
        pop = self._popup
        if self._aim_form is not None and self._place_aim_popup():
            return
        from PyQt6.QtCore import QPoint
        pos = None
        raw = ""
        try:
            raw = str(self._settings.get(POPUP_POS_KEY, "") or "")
        except Exception:      # noqa: BLE001 - the default place then
            raw = ""
        mt = re.fullmatch(r"\s*(-?\d+)\s*,\s*(-?\d+)\s*", raw)
        if mt:
            pos = QPoint(int(mt.group(1)), int(mt.group(2)))
            if not self._on_a_screen(pos):
                pos = None
        self._place_is_the_persons = pos is not None
        if pos is None:
            area = self._area_rect()
            pos = QPoint(area.x() + 16, area.y() + 16) if area is not None else QPoint(80, 80)
        pop.move(pos)
        pop.placed_at = QPoint(pos)

    @staticmethod
    def _on_a_screen(pos) -> bool:
        from PyQt6.QtGui import QGuiApplication
        from PyQt6.QtCore import QPoint
        for scr in QGuiApplication.screens():
            if scr.availableGeometry().contains(pos + QPoint(40, 20)):
                return True
        return False

    def _keep_the_stop_in_view(self) -> None:
        """4.3.141: the pop-up ends above the tab's switch-off line and Stop. It opens in the left
        column's corner as before, and higher (over the locked bar and tabs) where the page is too
        long for that; its size, its text and its answers are not touched. Where the person put it,
        it stays; an aiming window has a place of its own (`_place_aim_popup`)."""
        pop = self._popup
        if (pop is None or self._keep_free is None or self._aim_form is not None
                or self._place_is_the_persons or pop.dragged()):
            return
        try:
            below = self._keep_free()
        except Exception:      # noqa: BLE001 - the usual place then
            below = None
        area = self._area_rect()
        if below is None or area is None:
            return
        from PyQt6.QtCore import QPoint
        bar = pop.frameGeometry().height() - pop.height() or 28     # (no title bar before it is shown)
        y = min(area.y() + 16, int(below) - 8 - bar - pop.height())
        if pop.y() != y:
            pop.move(pop.x(), y)
            pop.placed_at = QPoint(pop.x(), y)

    def _keep_popup_on_screen(self) -> None:
        """Review 14, S-5: the whole pop-up (its frame, all four edges) stays inside the screen
        it opens on, after every show and re-fit: a remembered place near an edge, a smaller
        resolution or a main window standing partly off screen never puts an answer out of
        reach. Taller or wider than the screen: its top-left corner stays on it."""
        pop = self._popup
        if pop is None:
            return
        self._keep_the_stop_in_view()
        from PyQt6.QtGui import QGuiApplication
        fg = pop.frameGeometry()
        scr = QGuiApplication.screenAt(fg.center()) or pop.screen() \
            or QGuiApplication.primaryScreen()
        if scr is None:
            return
        av = scr.availableGeometry()
        x = min(fg.left(), av.left() + av.width() - fg.width())
        y = min(fg.top(), av.top() + av.height() - fg.height())
        x, y = max(av.left(), x), max(av.top(), y)
        dx, dy = x - fg.left(), y - fg.top()
        if dx or dy:
            pop.move(pop.x() + dx, pop.y() + dy)
            if pop.placed_at is not None:
                from PyQt6.QtCore import QPoint
                pop.placed_at = QPoint(pop.x(), pop.y())

    def _hide_popup(self) -> None:
        """Closes the pop-up (a job call starts, or the session is over); a place the person
        moved it to is remembered (the setting)."""
        pop = self._popup
        if pop is None:
            return
        try:
            self._close_aim_help()
            if pop.isVisible():
                self._remember_popup_place()
                pop.hide()
        except RuntimeError:          # gone
            pass

    def _remember_popup_place(self) -> None:
        pop = self._popup
        here = pop.pos()
        if not pop.dragged():
            return
        try:
            self._settings.set(POPUP_POS_KEY, f"{here.x()},{here.y()}")
        except Exception:      # noqa: BLE001 - only a convenience
            log.debug("the table pop-up's place was not stored", exc_info=True)
        pop.placed_at = here
        if self._aim_form is not None:
            # 4.3.119: an aiming window dragged stays there for the rest of this ChromIQ
            AIM_SESSION.place = here

    def _log_state(self) -> None:
        """The true state in the log, line by line, whenever a line of it changed."""
        if not self._popups:
            return
        try:
            text = self.state_text()
        except Exception:      # noqa: BLE001 - display only
            return
        lines = [ln for ln in text.split("\n") if ln]
        for ln in lines:
            if ln not in self._logged_state:
                self._say(ln)
        self._logged_state = lines

    def _text_min_height(self) -> int:
        """The question's area never shrinks below about eight lines of its text."""
        return self._text.fontMetrics().lineSpacing() * 8 + 12

    def _sync_footer(self) -> None:
        """End measurement while the table is open and the session not over; Close only when
        the window may close (nothing opened, or the job has let go of the table)."""
        j = self.job
        open_ = j is not None and j.phase == "open" and not self._closed_job
        self._end_btn.setVisible(open_)
        own = {tr("Close"), tr("Cancel"), tr("Not now")}
        page_close = any(b.text() in own for b in getattr(self, "_buttons", []))
        self._close_btn.setVisible(not open_ and not page_close)
        self._sync_popup_footer()

    # ---- review 14, M-1: the arm's true state decides every text about it -------------------
    def _switch_off_needed(self) -> bool:
        """A move may still be waiting, or a movement (or the start-up) was never reported as
        finished: only the power switch is a safe way out now. From the job's true state;
        False while a step runs (its state is in flux; its result is shown when it returns)."""
        j = self.job
        if j is None or self._busy:
            return False
        try:
            if j.phase == "new":
                return False
            st = j.state()
            if st.table is None:
                return False
            return bool(st.movement_may_be_unfinished or st.strip_move_may_be_pending) \
                or j.way_back() in SWITCH_OFF_WAYS
        except Exception:      # noqa: BLE001 - the state could not be read: say nothing new
            log.debug("i1iO table: the state for the switch-off line was not read", exc_info=True)
            return False

    @staticmethod
    def _result_says_switch_off(res) -> bool:
        """A step's result that must be shown at once, before any problem window (M-1): the table
        part has ended, or a move may still wait."""
        if getattr(res, "kind", "") == STOPPED:
            return True
        if getattr(res, "way_back", "") in SWITCH_OFF_WAYS + ("link_lost_replug",):
            return True
        st = getattr(res, "state", None)
        return bool(st is not None and (st.movement_may_be_unfinished
                                        or st.strip_move_may_be_pending))

    def _arm_at_rest(self) -> bool:
        """The table REPORTED the arm at its resting place (never assumed)."""
        j = self.job
        try:
            return j is not None and (bool(j.state().at_rest) or j.parked())
        except Exception:      # noqa: BLE001 - not known: not at rest
            return False

    @staticmethod
    def _switch_off_first() -> str:
        return tr("Switch the table off now with its power switch: a move may still be waiting, "
                  "or a movement was not reported as finished.")

    def _moving_controls(self, on: bool) -> None:
        """Stop and Report a problem, and the switch-off line: visible while anything can move.
        Review 14, M-1: never hidden while a move may still be waiting (the line stays even
        after the table has been let go of)."""
        pending = self._switch_off_needed()
        j = self.job
        on = bool(on) or (pending and j is not None and j.phase == "open")
        for w in (self._stop_btn, self._problem_btn, self._switch_off):
            w.setVisible(on)
        if pending and not on:
            self._switch_off.setVisible(True)
        if self._popups:
            # the tab's own Stop and Report a problem stand for the panel's (quiet mode)
            self.moving_changed.emit(bool(on))
            self._sync_popup_footer()

    def _clear_page(self) -> None:
        # HIDDEN BEFORE ITS PARENT IS TAKEN AWAY: a layout that just got a widget has queued a
        # "show it unless somebody hid it" for it (QLayout.addWidget, also from `_flow_choices`
        # when the panel is resized). A page cleared before that came left a button without a
        # parent that then showed itself as a little window of its own, for as long as a nested
        # event loop kept its deletion waiting. An explicit hide cancels it
        self._ready_timer.stop()
        self._not_ready = []
        box = getattr(self, "_answer_box", None)
        if box is not None:
            for b in list(box.buttons()):
                box.removeButton(b)
                b.hide()
                b.setParent(None)
                b.deleteLater()
            self._button_roles = {}
            for row in (self._offer_row, self._answer_line):
                b = row.itemAt(0).widget()            # the third answer stands first in either
                if b is not None and b is not box:
                    row.removeWidget(b)
                    b.hide()
                    b.setParent(None)
                    b.deleteLater()
        for lay in (self._choices, self._ticks):
            while lay.count():
                it = lay.takeAt(0)
                w = it.widget()
                if w is not None:
                    w.hide()
                    w.setParent(None)
                    w.deleteLater()

    def _flow_choices(self) -> None:
        """Lay the answer buttons out: two to a row when the two widest labels fit side by
        side in the panel's width, else one to a row (review 10, M-2: never on top of each
        other, at any width the main window allows and in every language)."""
        made = list(getattr(self, "_buttons", []))
        if self._popups:
            self._flow_popup_choices(made)
            return
        while self._choices.count():
            self._choices.takeAt(0)
        if not made:
            return
        room = max(0, self._host_width() - 32 - self._choices.horizontalSpacing())
        widest = max(b.sizeHint().width() for b in made)
        cols = 2 if widest * 2 <= room and len(made) > 1 else 1
        if self._page_id_now() in self.ONE_ROW_ANSWER_PAGES and len(made) > 2 \
                and widest * len(made) + self._choices.horizontalSpacing() * (len(made) - 2) \
                <= room:
            cols = len(made)           # review 12, S-3: the ending's answers in one row
        for n, b in enumerate(made):
            self._choices.addWidget(b, n // cols, n % cols)
        self._choice_cols = cols

    def resizeEvent(self, event) -> None:      # noqa: N802
        super().resizeEvent(event)
        self._flow_choices()
        self._fit_room()
        self._fit_text()

    def _fit_room(self) -> None:
        """Review 11, NOTE (text cut at the scroll edge in the smallest window): the question's
        area gets what the rest of the panel leaves, and nothing ever stands over it (a
        minimum larger than the room made the answers stand over the text). The footer (the
        switch-off line, Report a problem, End measurement and the one Stop) always stays
        where it is. When the panel is too low for six lines of text, first the true-state
        box, then the ticks and answers move into the scrolling area under the text (they are
        still there, a scroll away), and they come back when there is room."""
        if self._popups:
            self._fit_popup()
            return
        ls = self._text.fontMetrics().lineSpacing()
        lay = self.layout()
        if lay is None or ls <= 0:
            return
        sp = lay.spacing()
        m = lay.contentsMargins()
        fixed, n = m.top() + m.bottom(), 0
        for i in range(lay.count()):
            it = lay.itemAt(i)
            w = it.widget()
            if w in (self._scroll, self._state, self._answers):
                continue
            if w is not None and w.isHidden():
                continue
            h = w.sizeHint().height() if w is not None else it.sizeHint().height()
            if w is not None and self._answers_pinned():
                h = max(h, w.minimumHeight())     # review 12, S-3: the Stop's own minimum
            if h > 0:
                fixed += h
                n += 1
        fixed += sp * (n + 2)
        state_h = (self._state.sizeHint().height() + sp) if self._state.text() else 0
        # (no adjustSize: called from the re-fit after the layout has placed the answers, it
        # shrank them to their hint, and the status line ran under the footer's rule)
        ans_h = self._answers.sizeHint().height() + sp
        alay = self._answers.layout()
        if alay is not None and alay.hasHeightForWidth():
            # review 12, S-3: the answers' true height at the panel's width (their status
            # line wraps; a width-less hint under-counted it and the text area overlapped);
            # review 13, S-3: on every page (a stale hint kept a long text above the answers)
            ans_h = max(ans_h, alay.totalHeightForWidth(max(1, self.width() - m.left()
                                                           - m.right())) + sp)
        need = ls * 6 + 12
        # review 13, S-3: the answers stay under the text only while the WHOLE question fits
        # above them; a text longer than that scrolls with its answers after it, so no part of
        # it (a safety sentence least of all) can stand below the edge while the answers are
        # in view. The true-state box is the first to give way.
        need = max(need, self._page_need_height())
        room = self.height() - fixed
        if room - ans_h - state_h >= need:
            level = 0
        elif room - ans_h >= need:
            level = 1
        else:
            level = 2
        pinned = self._answers_pinned()
        if level == 2 and pinned:
            # review 12, S-3: the ending's answers stay in view at any height the main
            # window allows; its question's text scrolls above them instead
            level = 1
        self._place(self._answers, level >= 2, after=self._scroll)
        self._place(self._state, level >= 1, after=self._answers)
        left = room - (ans_h if level < 2 else 0) - (state_h if level < 1 else 0)
        if pinned:
            # never a minimum the panel cannot give: the text area takes what is left (it
            # stretches), down to its title's line, and never reaches over the answers
            self._scroll.setMinimumHeight(min(ls * 3 + 12, max(ls + 12, left)))
        else:
            self._scroll.setMinimumHeight(max(ls * 3 + 12, min(self._text_min_height(), left)))
        self._room_level = level

    def _page_need_height(self) -> int:
        """Review 13, S-3: the height the question's title, text and note need at the width
        the scrolling area gives them (counted as if its scroll bar showed)."""
        try:
            sb = self._scroll.verticalScrollBar().sizeHint().width()
            m = self.layout().contentsMargins()
            # the panel's own width (its children's geometry may not have followed a resize
            # yet): the scrolling area spans the panel between its margins
            vw = max(1, self.width() - m.left() - m.right() - 2 * self._scroll.frameWidth()
                     - sb - 6 - self._page.contentsMargins().right())
            sp = self._page.spacing()
            h = 0
            n = 0
            for lab in (self._title, self._text):
                if lab.text():
                    h += lab.heightForWidth(vw)
                    n += 1
            if self._note_box.isVisibleTo(self) or getattr(self, "_note_sticky", False):
                h += self._note_box.sizeHint().height()
                n += 1
            return h + sp * max(0, n - 1) + 12
        except RuntimeError:          # the panel is gone
            return 0

    #: the pages whose answers never scroll away. Review 12, S-3 pinned the ending's question;
    #: the 4.3.48 re-review (MUST-1) found the failed row's answers out of view in a small
    #: window (German, 900 x 930): the text, then empty space, the answers only at a middle
    #: scroll position, while the arm stood over the sheet waiting for them. So EVERY page that
    #: waits for an answer keeps its answers in view; a text longer than the room scrolls above
    #: them (its scroll bar says there is more). A page added later must be named here
    #: (tests/i1io_table/test_must1_answers_always_in_view.py fails on a page left out).
    PINNED_ANSWER_PAGES = (
        # the panel's own pages
        "error", "usb_missing", "consent", "earlier_elsewhere", "earlier", "option_refused",
        "earlier_not_kept",
        # 4.3.52: the countdown (guidance off; no answer, Stop below) and the unguided arm
        # question after power-on
        "countdown", "start_up_arm",
        "white_other_reference", "options_fields", "cal_choice", "prepare",
        "stored_white_refused", "white_later_refused", "report_after_step",
        "next_page", "open_refused", "driver_offer", "refused", "stopped_by_you", "stopped",
        "problem", "after_problem", "end_of_session", "ending_closed", "home_offered", "done",
        # 4.3.48: the arm brought home after a stop
        "home_after_stop_done",
        # the job's questions
        "pending_marker", "ready_to_open", "start_up", "go", "sheet_laid", "arm_felt", "aimed",
        "front_choice", "first_visit", "reader_consent", "calibration_place",
        "calibration_own_tile", "calibration_reseated", "row_failed", "row_failed_strip",
        "row_identity",
        # 4.3.50: the homing of the ending (and its question still open after "Not now")
        "home_at_end", "home_not_now",
        # 4.3.52: the START rule's one question (the arm not at its resting place)
        "home_at_start",
        # 2026-11-21: the table found in its aiming mode: the arm home and the mode ended
        "repair_at_start",
        # 4.3.122: a first i1Pro in the arm, and readings in another colour standard
        "first_i1pro", "another_standard",
    )
    #: the pages whose answers stand in one row when they fit (review 12, S-3: the ending)
    ONE_ROW_ANSWER_PAGES = ("end_of_session",)

    def _page_id_now(self):
        return getattr(self, "_page_id", None)

    def _answers_pinned(self) -> bool:
        return self._page_id_now() in self.PINNED_ANSWER_PAGES

    def _place(self, w, in_scroll: bool, after) -> None:
        """*w* into the scrolling page (before the note box) or back into the panel's body, or
        the pop-up's (after *after*)."""
        lay = self._popup.layout() if self._popups else self.layout()
        in_body = lay.indexOf(w) >= 0
        if in_scroll and in_body:
            lay.removeWidget(w)
            k = self._page.indexOf(self._note_box)
            if w is self._state:
                k = self._page.count() - 1           # under the note, before the stretch
            self._page.insertWidget(k, w)
        elif not in_scroll and not in_body:
            self._page.removeWidget(w)
            lay.insertWidget(lay.indexOf(after) + 1, w)

    def eventFilter(self, obj, event) -> bool:      # noqa: N802
        from PyQt6.QtCore import QEvent
        if obj is self._scroll.viewport() and event.type() == QEvent.Type.Resize:
            self._fit_text()
            if not getattr(self, "_refit_pending", False):
                # review 13, S-3: once the layout has settled, the answers' place again
                self._refit_pending = True
                QTimer.singleShot(0, self._refit_room)
        return False

    def _refit_room(self) -> None:
        self._refit_pending = False
        try:
            self._fit_room()
        except RuntimeError:          # the panel is gone
            pass

    def _fit_text(self) -> None:
        """A word-wrapped label in a scroll area is laid out at its one-line minimum, so its
        last lines were cut off (review 10, M-2): the title and the text get the height their
        words need at the width they really have, and the scroll area scrolls the rest."""
        self._put_aim_info()
        vw = self._scroll.viewport().width() - 6 - self._page.contentsMargins().left()
        if vw <= 0:
            return
        for lab in (self._title, self._text):
            # QLabel's heightForWidth never answers less than the label's own minimum, so
            # the minimum is taken off first (measured on screen: a two-line text kept the
            # 736 px of a long page before it, and the page scrolled over empty space)
            old = lab.minimumHeight()
            lab.setMinimumHeight(0)
            need = lab.heightForWidth(vw) if lab.text() else 0
            lab.setMinimumHeight(max(0, need))
            if old != need:
                lab.updateGeometry()
        QTimer.singleShot(0, self._snap_to_whole_lines)

    def _snap_to_whole_lines(self) -> None:
        """Review 11, NOTE: a text longer than the room the panel has scrolls, and its last
        visible line was cut in half by the scroll edge. The visible part now ends on a whole
        line of the text: the few pixels left over are kept free under it (the viewport's
        bottom margin), so what shows is always whole lines and the scroll bar says there is
        more."""
        try:
            sc = self._scroll
            full = sc.height() - 2 * sc.frameWidth()
            inner = sc.widget()
            want = 0
            if inner is not None and inner.sizeHint().height() > full:
                want = self._cut_above(full)
            if sc.viewportMargins().bottom() != want:
                sc.setViewportMargins(0, 0, 0, want)
        except RuntimeError:          # the panel is gone
            pass

    def _cut_above(self, full: int) -> int:
        """Quiet round, part 3 (the final round's pictures: the state box cut at the scroll edge
        on the start-up page): the pixels kept free under the visible part so that it ends on
        a whole line of the text or the title, else above any other part it would cut (the
        framed true-state box, the ticks and answers, the note), which then shows whole when
        scrolled to, never with its last line or its frame half below the edge. The answers'
        box is never cut above its first row (MUST-1, 4.3.48): the edge then stays under the
        last of its rows (ticks, buttons, status line) that is whole above it."""
        lay = self._page
        for i in range(lay.count()):
            w = lay.itemAt(i).widget()
            if w is None or w.isHidden():
                continue
            top, bottom = w.y(), w.y() + w.height()
            if not (top < full < bottom):
                continue
            if w is self._answers:
                room = full - top
                whole = [c.y() + c.height() for c in w.findChildren(QWidget)
                         if c.parentWidget() is w and not c.isHidden()
                         and c.y() + c.height() <= room]
                if whole:
                    return max(0, room - max(whole))
                return max(0, room)
            if isinstance(w, QLabel) and w.text() and w.frameShape() == QFrame.Shape.NoFrame:
                ls = w.fontMetrics().lineSpacing()
                first = top + w.contentsRect().y()
                if ls > 0 and full - first > ls:
                    return int((full - first) % ls)
            return max(0, full - top)
        return 0

    def _show(self, page_id: str, title: str, text: str, buttons=(), ticks=(),
              main: "str | None" = None) -> "list":
        """One page: a title, its text, optional ticks and the answer buttons (none default).
        *main*: the label of the answer the pop-up fills in and Return presses, where the page
        decides that and not the label (:func:`answer_role`). Returns the buttons in order."""
        from ui.widgets import WrappingCheckBox
        if self._popups:
            self._close_aim_help()
            if self._aim_form is not None and self.popup_open():
                self._remember_popup_place()       # the aiming window was dragged
        self._aim_form, self._aim_next = self._aim_next, None
        self._clear_page()
        self.pages_shown.append(page_id)
        self._page_id = page_id
        _applog_table_page(self, page_id, title, buttons)
        self._status.setText(self._quit_hint())
        # the note field stays while what it is about is on screen (a problem, a stop, a
        # failure); the next job call clears that
        self._note_box.setVisible(bool(getattr(self, "_note_sticky", False)))
        if page_id in UNSURE_PAGES:
            text = "\n\n".join(t for t in (text, self._rows_unsure_text(),
                                           self._not_kept_text()) if t)
        says_it, self._says_switch_off = getattr(self, "_says_switch_off", False), False
        if not says_it and self._switch_off_needed():
            # review 14, M-1: while a move may still be waiting, "Switch the table off now" is
            # the first thing every page shows, whatever else it asks
            text = self._switch_off_first() + "\n\n" + text
        if page_id in MOVES_AT_ONCE_PAGES and switch_off_line() not in text:
            # review 14, S-3: a pop-up covers the tab's switch-off line, so a page after whose
            # answer the arm moves at once says it itself (in the panel too: one definition of
            # every page)
            text = text + "\n\n" + switch_off_line()
        from workflow import measurement_messages as _M
        if _M.needs_i1profiler_limit(text):
            # 4.3.51, the owner's decision of 2026-11-20: "the i1io 2 is not supported by the
            # most recent i1profiler anymore so we should not rely on it". The parts' own flag
            # decides (needs_old_i1profiler), never the wording (re-review S1, S2)
            text = text + "\n\n" + _M.M_I1IO_DRIVE_I1PROFILER_LIMIT.render()[1]
        title, text = self._for_the_instrument(title), self._for_the_instrument(text)
        self._title.setText(title)
        if self._popups:
            self._dress_popup(self._aim_form)
        # fix round, S-1: the countdown is shown large (both presentations)
        self._title.setStyleSheet(self.COUNTDOWN_TITLE_QSS if page_id == "countdown" else "")
        self._text.setText(text)
        self._scroll.verticalScrollBar().setValue(0)
        made_ticks = []
        for label in ticks:
            cb = WrappingCheckBox(label, self)
            cb.setObjectName(f"i1io_tick_{len(made_ticks)}")
            self._ticks.addWidget(cb)
            made_ticks.append(cb)
        j = self.job
        if j is None or j.phase != "open":
            # nothing is open on the table: nothing to stop, nothing to report yet
            self._moving_controls(False)
        made = []
        # the answer helpers live as long as their page (a connection to a bound method of a
        # plain object does not keep that object alive)
        self._slot_owners = [getattr(slot, "__self__", None) for _l, slot in buttons]
        for label, slot in buttons:
            # A4 (4.3.50): the answer given, by page id and in English, in the app log
            logged = _LoggedAnswer(self, page_id, label, slot)
            self._slot_owners.append(logged)
            slot = logged.fire
            b = QPushButton(label, self)
            b.setAutoDefault(False)
            b.setDefault(False)
            if self._popups:
                # the hand path's windows' buttons (TablePopup), by role, in the height the
                # application's button style gives them
                role = answer_role(label, alone=len(buttons) == 1, page=page_id)
                if main is not None:
                    R = QDialogButtonBox.ButtonRole
                    role = (R.AcceptRole if label == main else
                            R.ActionRole if role == R.AcceptRole else role)
                if role == QDialogButtonBox.ButtonRole.AcceptRole and any(
                        r == QDialogButtonBox.ButtonRole.AcceptRole
                        for r in self._button_roles.values()):
                    # ONE confirming answer per window, as the hand path's windows have
                    # (measured on screen: "Next step" and "Bring the arm home" both filled)
                    role = QDialogButtonBox.ButtonRole.ActionRole
                self._button_roles[id(b)] = role
            else:
                b.setMinimumHeight(self.ANSWER_MIN_H)
                b.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            if page_id not in JOB_QUESTION_PAGES:
                # final fix round, M-1: an answer to one of the panel's own questions counts
                # as a question answered at the table (the next movement asks GO first)
                pressed = _Pressed(self, page_id, slot)
                self._slot_owners.append(pressed)
                slot = pressed.fire
            if self._popups:
                # quiet mode: the answer given goes to the log
                said = _Said(self, label, slot)
                self._slot_owners.append(said)
                slot = said.fire
            b.clicked.connect(slot)
            made.append(b)
        # the panel lives in the main window, where no button is a default (as beside every
        # other measurement); the pop-up's filled answer becomes its default below
        # (_present_popup, item 80)
        from ui.dialogs.no_default_button import no_default_button
        no_default_button(self)
        self._tick_widgets = made_ticks
        self._buttons = made
        self._hold_hands_off_answers(made)
        if self._popups:
            self._say(tr("In the table's window: {title}").format(title=title))
        self._flow_choices()
        self._fit_room()
        self._fit_text()
        QTimer.singleShot(0, self._fit_text)
        self._sync_footer()
        if self._popups:
            self._present_popup(page_id, title)
        if self._page_says_switch_off(says_it, page_id):
            # 4.3.52: the page tells the person to switch the table off now
            self.alarm_for_switch_off()
        return made

    def _page_says_switch_off(self, says_it: bool, page_id: str) -> bool:
        """The page shown tells the person to switch the table off now (a move may still wait,
        a movement or the start-up was never reported finished, the link was lost with
        something waiting): from the job's true state, never from the text."""
        try:
            if page_id in ("countdown", "working"):
                return False
            if self._switch_off_needed():
                return True
            j = self.job
            return bool(says_it and j is not None and j.phase != "new"
                        and j.way_back() in SWITCH_OFF_WAYS)
        except Exception:      # noqa: BLE001
            return False

    # ---- the true state --------------------------------------------------------------------
    def state_text(self) -> str:
        j = self.job
        if j is None:
            return ""
        st = j.state()
        lines = []
        if st.table is None:
            lines.append(tr("Table: not connected."))
        elif st.link_lost:
            lines.append(tr("Table: the USB connection was lost."))
        elif st.sending_closed:
            lines.append(tr("Table: ChromIQ sends nothing more to it in this measurement."))
        else:
            lines.append(tr("Table: connected."))
        p = st.position_now or st.last_read
        if st.table is None:
            pass
        elif st.movement_may_be_unfinished:
            lines.append(tr("Arm: a movement was not reported as finished."))
        elif st.at_rest or j.parked():
            lines.append(tr("Arm: at its resting place."))
        elif st.arm_free:
            lines.append(tr("Arm: free (the table has let go of it)."))
        elif p is not None:
            lines.append(tr("Arm: out over the table; the table reports X {x}, Y {y} (in "
                            "tenths of a millimetre).").format(x=int(p[0]), y=int(p[1])))
        else:
            lines.append(tr("Arm: its position is not known."))
        pages = j.pages_in_chart()
        rows = self._rows_on_page()
        status = j.row_status.get(j.page, {})
        read = sum(1 for v in status.values() if v == "read")
        lines.append(rows_read_line(j.page + 1, pages, read, rows, in_pieces(self._sheet)))
        # (4.3.121: and the rows whose readings were dropped with a refused row, and that row)
        gone = {n for r in j.rows_not_kept() if r["page"] == j.page + 1
                for n in (r["row"], r["refused"]) if status.get(n - 1) != "read"}
        missing = sorted({k + 1 for k, v in status.items() if v in ("failed", "skipped")} | gone)
        pc = in_pieces(self._sheet)
        if len(missing) == 1:
            lines.append((tr("Missing on this piece: row {row}.") if pc else
                          tr("Missing on this page: row {row}.")).format(
                row=self._row_name(j.page + 1, missing[0])))
        elif missing:
            lines.append((tr("Missing on this piece: rows {rows}.") if pc else
                          tr("Missing on this page: rows {rows}.")).format(
                rows=rows_named([{"page": 1, "row": r} for r in missing], 1, pc,
                                self._labels_of(j.page + 1))))
        if j.ended == "discarded":
            # 4.3.124: not "0 readings taken": they were taken, and then discarded
            lines.append(tr("The readings of this measurement were discarded; nothing was "
                            "written into the run's measurement."))
            return "\n".join(lines)
        n = j.accepted_in_this_session()
        lines.append(tr("Readings taken in this measurement: 1.") if n == 1 else
                     tr("Readings taken in this measurement: {n} (a patch read again counts "
                        "again).").format(n=n))
        return "\n".join(lines)

    @staticmethod
    def _mm(units) -> str:
        from core.i18n import decimal_text
        try:
            return decimal_text(float(units) / 10.0, 1)
        except (TypeError, ValueError):
            return "?"

    def _rows_on_page(self) -> int:
        try:
            return len(self._sheet["pages"][self.job.page]["strips"])
        except (KeyError, IndexError, TypeError):
            return 0

    def _refresh_state(self) -> None:
        if self.job is not None and self.job.phase not in ("new", "closed"):
            self._state.setText(self.live_state_text() if self._busy else self.state_text())
            self._state.setVisible(not self._popups)
            if not self._busy:
                self._log_state()

    # ---- the state while a step runs (review 10, M-3: counts as they are read) -----------
    def _live_begin(self) -> None:
        """Before a job call starts (GUI thread, the job idle): the counts the live state line
        starts from."""
        j = self.job
        if j is None:
            return
        try:
            status = j.row_status.get(j.page, {})
            self._live = {"page": j.page + 1, "rows": self._rows_on_page(),
                          "rows_read": {k + 1 for k, v in status.items() if v == "read"},
                          "readings": j.accepted_in_this_session(), "now": "",
                          "table": self.state_text().split("\n", 1)[0]}
        except Exception:      # noqa: BLE001 - display only
            self._live = {}

    def _live_event(self, ev: dict) -> None:
        _kind = ev.get("event")
        if _kind == "strip_move" and ev.get("speed_line"):
            # 4.3.54 ("Row speed"): the factor, the speed and the border of every strip row
            try:
                from core.app_log import line
                line("table row speed", row=ev.get("row"), speed=ev.get("speed"),
                     factor=f"{float(ev.get('factor', 1.0)):.2f}",
                     edge_mm=f"{float(ev.get('edge_mm', 0.0)):.2f}",
                     what=ev.get("speed_line"))
            except Exception:      # noqa: BLE001 - a log line never stops a row
                pass
        if _kind == "row_placement":
            # 4.3.54: the row placement check's verdict, with its numbers
            try:
                from core.app_log import line
                line("table row placement", row=ev.get("row"),
                     confirmed="yes" if ev.get("confirmed") else "no",
                     reason=ev.get("reason") or None, patch=ev.get("patch"),
                     off_mm=ev.get("off_mm"), what=ev.get("what"))
            except Exception:      # noqa: BLE001 - a log line never stops a row
                pass
        if _kind == "aims_reuse":
            # 4.3.118 (issue 129): the aiming points of the last sitting: offered or why not,
            # chosen, every row's check with its numbers and verdict, kept for later or not
            try:
                from core.app_log import line
                passed = ev.get("passed")
                verdict = None if passed is None else ("passed" if passed else "not passed")
                line("table aims reuse", what=ev.get("what"), page=ev.get("page"),
                     row=ev.get("row"), from_sitting=ev.get("from"), why=ev.get("why"),
                     compared=ev.get("compared"), median=ev.get("median"),
                     worst=ev.get("worst"), worst_patch=ev.get("worst_patch"),
                     limit=ev.get("limit"), verdict=verdict, over=ev.get("over"),
                     not_judged=ev.get("not_judged"), reason=ev.get("reason"),
                     each=ev.get("each"),
                     _level=logging.WARNING if passed is False else logging.INFO)
            except Exception:      # noqa: BLE001 - a log line never stops a row
                pass
        if _kind == "first_i1pro":
            # 4.3.122: a first i1Pro in the arm: what it says of itself (no serial number)
            try:
                from core.app_log import line
                facts = ev.get("facts") or {}
                line("table instrument", model=ev.get("model"), generation="first i1Pro",
                     firmware=facts.get("firmware"), cpld=facts.get("cpld"),
                     filter=facts.get("filter"), shortest_ms=facts.get("shortest_ms"),
                     standard=facts.get("standard"), native=facts.get("native"),
                     not_used="+".join(ev.get("dropped") or ()) or None,
                     reads="whole rows on trial, M0" if ev.get("rows") == "place"
                     else "patch by patch, M0", why=ev.get("rows_why"))
            except Exception:      # noqa: BLE001 - a log line never stops a row
                pass
        if _kind == "row_report":
            # 4.3.122: a whole row with an instrument whose rows are on trial, complete enough to
            # cut it again from this log alone (row_report.py: numbers only, already in short
            # lines; app_log.line would cut them)
            for ln in ev.get("lines") or ():
                logging.getLogger("chromiq.events").info("%s", ln)
        if _kind in ("row_identity", "row_dropped"):
            # the row identity check: one line per row, judged or not, and every row dropped
            try:
                from core.app_log import line
                if _kind == "row_identity":
                    line("table row identity", row=ev.get("row"), page=ev.get("page"),
                         judged="yes" if ev.get("judged") else "no",
                         why=ev.get("why") or None, verdict=ev.get("verdict"), own=ev.get("own"),
                         shifted=ev.get("shifted"), at=ev.get("shift"),
                         other=ev.get("other"), what=ev.get("what"))
                else:
                    line("table row dropped", row=ev.get("row"), page=ev.get("page"),
                         why=ev.get("why"), patches=len(ev.get("locs") or ()),
                         earlier_attempts=ev.get("earlier") or None,
                         _level=logging.WARNING)
            except Exception:      # noqa: BLE001 - a log line never stops a row
                pass
        live = getattr(self, "_live", None)
        if not live:
            return
        kind = ev.get("event")
        if kind == "row_start":
            # safety review 448, SHOULD-4: a row read patch by patch may move the arm a second
            # time to a patch (job._move_again_beside); a strip row never does
            live["patch_row"] = ev.get("kind") != "strip"
        elif kind in ("patch_next", "strip_fallback"):
            live["patch_row"] = True
        elif kind == "strip_move":
            live["patch_row"] = False
        pc = in_pieces(self._sheet)
        # 4.3.122: the row as the sheet prints it
        row = self._row_name(ev.get("page") or live.get("page"), ev.get("row", "?"))
        if kind == "row_start":
            live["now"] = (tr("Now: moving to row {row} of piece {page}.") if pc else
                           tr("Now: moving to row {row} of page {page}.")).format(
                row=row, page=ev.get("page", "?"))
        elif kind == "patch_next":
            live["now"] = (tr("Now: reading row {row} of piece {page}, patch {loc}.") if pc else
                           tr("Now: reading row {row} of page {page}, patch {loc}.")).format(
                row=row, page=ev.get("page", "?"), loc=ev.get("loc", "?"))
        elif kind == "aims_check_patch":
            # the check patches of the aiming points used again (hexagons); never a row's
            live["patch_row"] = True
            live["now"] = tr("Now: reading check patch {number} of {count}, patch {loc}.").format(
                number=ev.get("number", "?"), count=ev.get("count", "?"),
                loc=ev.get("loc", "?"))
        elif kind == "patch_read":
            live["readings"] = int(live.get("readings", 0)) + 1
        elif kind == "row_end":
            if ev.get("status") == "read":
                live["rows_read"].add(int(ev.get("row") or 0))
                live["now"] = tr("Now: row {row} has been read.").format(
                    row=row)
            else:
                live["now"] = tr("Now: row {row} could not be read.").format(
                    row=row)
        elif kind == "aim":
            live["now"] = (tr("Now: aiming at patch {patch}.").format(patch=ev["patch"])
                           if ev.get("patch") else
                           tr("Now: aiming at mark {mark}.").format(mark=ev.get("mark", "?")))
        elif kind == "strip_fallback" and ev.get("auto"):
            # item 80b: a strip row refused for its readings, read patch by patch by itself
            live["now"] = self.auto_patch_text(ev)
        elif kind == "strip_fallback":
            from workflow import measurement_messages as M
            why = ev.get("why")
            # 4.3.53: every reason in its own true words (M.strip_fallback_text)
            live["now"] = (M.strip_fallback_text(why, row, pc)
                           or tr("Now: row {row} is read patch by patch, because only some of "
                                 "its patches are to be read.").format(row=row))
        elif kind == "strip_move" and ev.get("dual_pass") == "lamp":
            live["now"] = (
                tr("Now: the arm drives along row {row} of piece {page} while the instrument "
                   "reads it with its lamp (the first of two passes).") if pc else
                tr("Now: the arm drives along row {row} of page {page} while the "
                   "instrument reads it with its lamp (the first of two passes).")).format(
                row=row, page=ev.get("page", "?"))
        elif kind == "strip_move" and ev.get("dual_pass") == "uv":
            live["now"] = (
                tr("Now: the arm drives straight back along row {row} of piece {page} while "
                   "the instrument reads it with its UV light (the second pass).") if pc else
                tr("Now: the arm drives straight back along row {row} of page {page} "
                   "while the instrument reads it with its UV light (the second "
                   "pass).")).format(row=row, page=ev.get("page", "?"))
        elif kind == "strip_move":
            live["now"] = (
                tr("Now: the arm drives along row {row} of piece {page} while the instrument "
                   "reads it as a strip.") if pc else
                tr("Now: the arm drives along row {row} of page {page} while the "
                   "instrument reads it as a strip.")).format(
                row=row, page=ev.get("page", "?"))
        if self._busy and self._state.isVisible():
            self._state.setText(self.live_state_text())
        if self._popups and live.get("now") and live["now"] != getattr(self, "_said_now", ""):
            self._said_now = live["now"]
            self._say(live["now"])

    def live_state_text(self) -> str:
        """While a step runs: what the job reported last, without asking the job (it works
        in its own thread): the table, the arm moving, the rows and readings so far."""
        live = getattr(self, "_live", None) or {}
        if not live:
            return self._state.text()
        lines = [live.get("table") or tr("Table: connected."),
                 tr("Arm: moved by the table now.")]
        if live.get("now"):
            lines.append(live["now"])
        if live.get("patch_row"):
            lines.append(second_move_line())
        lines.append(rows_read_line(live.get("page", 1),
                                    self.job.pages_in_chart() if self.job else 1,
                                    len(live.get("rows_read", ())), live.get("rows", 0),
                                    in_pieces(self._sheet)))
        n = int(live.get("readings", 0))
        lines.append(tr("Readings taken in this measurement: 1.") if n == 1 else
                     tr("Readings taken in this measurement: {n} (a patch read again counts "
                        "again).").format(n=n))
        return "\n".join(lines)

    # ---- calling the job -------------------------------------------------------------------
    def _call(self, fn, then=None, status: str = "") -> None:
        """Run one job call in the worker; *then* (a bound method) gets its result."""
        self._token += 1
        self._live_begin()
        self._busy = True
        self._note_sticky = False
        self._then = then or self._on_result
        self._end_btn.setEnabled(False)
        self._close_btn.setEnabled(False)
        self._show_working(status)
        if self._popups:
            # condition 3: never a job call (and so never a move) while a pop-up is open
            self._hide_popup()
        _pool().start(_JobCall(self._token, fn, self._relay))

    def _show_working(self, status: str = "") -> None:
        """While a job call runs: no answer buttons (an answer given is not shown as open),
        what is happening, and the hands-off reminder; Stop and Report a problem stay."""
        if getattr(self, "_page_id", "") == "problem" and not self._popups:
            return
        if self._popups:
            # condition 2: no pop-up is open while the table works; what it does goes to the log
            self._hide_popup()
            if status:
                self._say(status)
        self._clear_page()
        self._buttons = []
        self._tick_widgets = []
        self._page_id = "working"
        self._title.setStyleSheet("")
        self._title.setText(status or tr("The table is working"))
        QTimer.singleShot(0, self._fit_text)
        self._text.setText(tr("Please keep your hands away from the table and the arm while it "
                              "works. Stop and Report a problem stay available below."))
        self._status.setText("")
        self._refresh_state()

    @pyqtSlot(int, object)
    def _on_done(self, token: int, res) -> None:
        if token != self._token:
            return
        _applog_table_result(self, res)
        self._busy = False
        self._end_btn.setEnabled(True)
        self._close_btn.setEnabled(True)
        self._status.setText("")
        then, self._then = self._then, None
        if getattr(self, "_page_id", "") == "problem" and not isinstance(res, BaseException) \
                and not self._result_says_switch_off(res):
            # the person is choosing what to report: the step's result waits behind it
            self._last = res
            self._deferred = (then, res)
            self._refresh_state()
            return
        if getattr(self, "_page_id", "") == "problem":
            # review 14, M-1: a result that says "switch the table off" (or that the table part
            # has ended) is never kept behind the problem page: it replaces it at once (the
            # note field and Report a problem stay)
            self._deferred = None
            self._problem_by_stop = False
        if isinstance(res, BaseException):
            self._show_error(res)
            return
        if getattr(self, "_problem_wanted", False) and self._result_says_switch_off(res):
            # review 14, M-1: Report a problem was pressed while the step ran, and the step ended
            # with a move that may still wait (or the table part ended): "Switch the table off
            # now" comes first and is never replaced by the problem window; Report a problem
            # and the note field stay on it
            self._problem_wanted = False
            self._problem_by_stop = False
        if getattr(self, "_problem_wanted", False):
            # quiet mode: Report a problem was pressed while the step ran; the table has
            # stopped before its next move, and only now (nothing moving) the problem window
            # opens, with the step's result waiting behind it
            self._problem_wanted = False
            self._last = res
            self._deferred = (then, res)
            self._refresh_state()
            self._on_problem()
            return
        if self.job is not None and self.job.phase == "open" and not self._closed_job \
                and not getattr(self, "_moving_shown", False):
            # the table is open (also when no ready-to-open question was asked)
            self._moving_shown = True
            self._moving_controls(True)
        self._last = res
        self._refresh_state()
        then(res)

    def _show_error(self, exc: BaseException) -> None:
        from workflow import measurement_messages as M
        title, body = _refused(M, self._reason("unexpected_error"))
        self._show("error", title, body, [(tr("End measurement"), self._on_end_pressed)])
        self._after_stop_controls()

    # ---- start ------------------------------------------------------------------------------
    def start(self) -> None:
        """The first page: the USB library, the explanation once, earlier sessions, options.
        Once per window (review 14, NOTE: a second call never builds a second job)."""
        if getattr(self, "_started", False):
            log.warning("i1iO table: start() called again on the same window; ignored")
            return
        self._started = True
        ok, mid = USB_STATUS()
        if not ok:
            from workflow import measurement_messages as M
            msg = M.I1IO_DRIVE_USB_MESSAGE.get(mid, M.M_I1IO_DRIVE_USB_MISSING)
            title, body = msg.render(log=tr("not written: nothing was started"))
            self._show("usb_missing", title, body, [(tr("Close"), self._finish_not_started)])
            self._why_not = "usb_missing"
            return
        if not consent_given(self._settings):
            self._show_consent()
            return
        self._build_job()

    def _show_consent(self) -> None:
        from workflow import measurement_messages as M
        title, body = M.M_I1IO_DRIVE_CONSENT.render()
        # 4.3.52, version 4: the reader's facts, the countdown, the alarm
        mac = M.M_I1IO_DRIVE_READER_CONSENT_MAC.render()[1] if sys.platform == "darwin" else ""
        body += "\n\n" + M.M_I1IO_DRIVE_CONSENT_GUIDANCE.render(
            mac=mac, countdown=M.i1io_countdown_sentence(countdown_seconds() or 0),
            alarm=M.i1io_alarm_sentence(ALARM_IGNORES_SOUND_SETTING))[1]
        btns = self._show("consent", title, body,
                          [(tr("Not now"), self._on_consent_declined),
                           (tr("I understand, drive my table"), self._on_consent_given)],
                          ticks=[tr("I have read this.")])
        self._consent_go = btns[1]
        self._consent_go.setEnabled(False)
        if self._popups:
            self._style_popup_buttons()
        self._tick_widgets[0].toggled.connect(self._on_consent_tick)

    def _on_consent_tick(self, on: bool) -> None:
        self._consent_go.setEnabled(bool(on))
        if self._popups:
            self._style_popup_buttons()

    def _on_consent_declined(self) -> None:
        self._why_not = "consent_declined"
        self._finish_not_started()

    def _on_consent_given(self) -> None:
        if not self._tick_widgets or not self._tick_widgets[0].isChecked():
            return
        self._settings.set(CONSENT_KEY, CONSENT_VERSION)
        self._build_job()

    def _rows_at_row_speed(self) -> bool:
        """Whether this session reads rows as strips in one scan, the only reading "Row speed"
        acts on: patch by patch and with the dual scan its note says nothing."""
        return self._dual is None and self.job is not None and self.job.row_kind == "strip"

    def _row_speed_said(self) -> str:
        note = getattr(self, "_row_speed_note", "") or ""
        return note if note and self._rows_at_row_speed() else ""

    def _build_job(self) -> None:
        page = 0
        # 2026-12-01 (Basti): every START is unguided (the option "Guided, step by step
        # measurement" is removed); a sitting still turns guided after trouble (job.TURNS_GUIDED)
        self.job = JOB_FACTORY(self._sheet, page, self._run, self._stamp, False,
                               extra_logging=extra_logging(self._settings),
                               consent_version=consent_version_given(self._settings))
        # D-4b (Preferences > Beta, off by default): the table's stored white tile values
        self.job.stored_tile_white = stored_tile_white(self._settings)
        # item 80b (Preferences > Beta, on by default): a refused strip row patch by patch by
        # itself (read once here, at START)
        self.job.auto_patch_fallback = auto_patch_fallback(self._settings)
        # 4.3.54: "Row speed" (Preferences > Beta): the factor on a strip row's speed
        # (the new chart layout: never above 1.00 on a chart of short patches, decided here, before
        # the table is opened, and said on the first page or in the log and the notice area)
        _asked = row_speed_factor(self._settings)
        self.job.row_speed_factor, self._row_speed_note = row_speed_for(self._sheet, _asked)
        if self._row_speed_note:
            try:
                from core.app_log import line
                line("table row speed not used", setting=f"{_asked:.2f}", used="1.00",
                     patch_mm=(self._sheet.get("patch_mm") or [None, None])[1])
            except Exception:      # noqa: BLE001 - a record only
                pass
        # the row identity check: the colours this chart expects (the table package reads no
        # chart for it), or why there are none
        try:
            from core.file_manager import Calibration
            from workflow.i1io.expected import expected_lab
            self.job.expected_lab, self.job.expected_why = expected_lab(
                getattr(self.job, "_chart_ti2", None),
                calibration=isinstance(self._run, Calibration))
        except Exception:      # noqa: BLE001 - the rows are then not judged, and the logs say so
            log.debug("the chart's expected colours could not be read", exc_info=True)
        # 4.3.52: where the i1Pro 2 is calibrated (Preferences > Beta): the job takes it as its
        # place, so the window never answers a question of the job itself
        self.job.calibration_place_preference = calibration_place(self._settings)
        # the i1Pro 2 dual scan (Preferences > Measurement): decided at START, None = off
        self.job.dual = self._dual
        # 4.3.124: where the arm stood over a page, worked out for the app log only
        try:
            from workflow.i1io.table.arm_place import Record
            self.job.arm_log = Record(self._sheet, getattr(self.job, "_chart_ti2", None),
                                      _applog_arm_place)
        except Exception:      # noqa: BLE001 - then the log does not say it
            log.debug("where the arm stood is not worked out", exc_info=True)
        # the preview follows the job (display only; emitted from the job's thread)
        # review 2, M-1: a plain callable of the relay, never a stored bound emit
        self.job.on_progress = self._relay.progress
        self._relay.job = self.job
        try:
            log_path = self._run.i1io_table_log(self._stamp)
            self._log_name = tr("{path}, in this run's folder").format(
                path=Path(log_path).relative_to(self._run.dir).as_posix())
        except Exception:      # noqa: BLE001
            self._log_name = ""
        _applog_table_opened(self)
        _applog_row_names(self)
        from workflow.i1io.table import session_end as _se
        found = self.job.earlier_sessions()
        # 4.3.120: a sitting ChromIQ did not end, of which nothing is left to complete
        self._lost_rows = [e for e in found if e.get("state") == "nothing_read"
                           and e.get("not_kept")]
        found = [e for e in found if e.get("state") == "interrupted"]
        # review 12, M-2 / M-3: only a session read from this very chart, for this place (a
        # verification's date), is offered for completion; any other is named, never offered
        self._earlier = [e for e in found if _se.offered_for_completion(e)]
        elsewhere = [e for e in found if not _se.offered_for_completion(e)]
        if elsewhere:
            self._show_earlier_elsewhere(elsewhere)
            return
        self._next_earlier()

    def _show_earlier_elsewhere(self, sessions) -> None:
        """M-I1IO-DRIVE-EARLIER-ELSEWHERE: interrupted readings that are kept but never
        completed into this measurement (another chart, another dated verification, or a chart
        ChromIQ cannot name), with why, before anything is opened."""
        from workflow import measurement_messages as M
        lines = "\n".join(
            tr("•  Started on {when}: {why}").format(
                when=stamp_text(e.get("stamp", "")),
                why=self._reason(str(e.get("belongs_elsewhere") or "")))
            for e in sessions)
        title, body = M.M_I1IO_DRIVE_EARLIER_ELSEWHERE.render(sessions=lines)
        self._show("earlier_elsewhere", title, body,
                   [(tr("Continue"), self._next_earlier),
                    (tr("Cancel"), self._finish_not_started)])

    def _next_earlier(self) -> None:
        if not self._earlier:
            if getattr(self, "_lost_rows", None):
                self._show_lost_rows()
                return
            self._set_options()
            return
        e = self._earlier[0]
        from workflow import measurement_messages as M
        read = int(e.get("accepted") or e.get("read") or 0)
        title, body = M.M_I1IO_DRIVE_EARLIER.render(when=stamp_text(e.get("stamp", "")),
                                                    read=read)
        lost = self._not_kept_text(e.get("not_kept") or [])
        if lost:
            body += "\n\n" + lost
        if e.get("unsure_note_damaged"):
            body += "\n\n" + M.M_I1IO_DRIVE_ROWS_UNSURE_UNKNOWN.render()[1]
        self._show("earlier", title, body,
                   [(tr("Complete it"), self._on_adopt), (tr("Discard it"), self._on_discard_e),
                    (tr("Cancel"), self._finish_not_started)])

    def _show_lost_rows(self) -> None:
        """ChromIQ ended by itself before a refused row was read again, and every row of that
        sitting depended on it: said once, before anything is opened on the table."""
        from workflow import measurement_messages as M
        rows = [r for e in self._lost_rows for r in e["not_kept"]]
        self._show("earlier_not_kept", one_of(
            M.M_I1IO_DRIVE_ROWS_NOT_KEPT, len({(r["page"], r["row"]) for r in rows}),
            rows="", row="")[0],
                   self._not_kept_text(rows),
                   [(tr("Continue"), self._lost_rows_read),
                    (tr("Cancel"), self._finish_not_started)])

    def _lost_rows_read(self) -> None:
        """"Continue" on that page: it was read, so it is not said again ("Cancel" says it at the
        next START)."""
        for e in self._lost_rows:
            self.job.told_not_kept(e["stamp"])
        self._lost_rows = []
        self._next_earlier()

    def _on_adopt(self) -> None:
        e = self._earlier.pop(0)
        # review 10, S-2: with the replace agreed at START (M-REPLACE-*) the run's measurement
        # stays where it is until the Save writes the new one (the Save path archives it then,
        # through the tab's own archive); a Discard, an ending before any reading, a crash or a
        # quit leave the run exactly as it was
        replacing = bool(self._replace_agreed and self._run is not None
                         and Path(self._run.measurement_ti3).exists())
        res = self.job.adopt_earlier(e["stamp"], replacing=replacing)
        self._adopted_any = self._adopted_any or res.ok if hasattr(self, "_adopted_any") \
            else res.ok
        if not res.ok:
            self._show_refusal(res, after=self._next_earlier)
            return
        self._next_earlier()

    def _on_discard_e(self) -> None:
        e = self._earlier.pop(0)
        self.job.discard_earlier(e["stamp"])
        self._next_earlier()

    def _reads_note_from(self, res) -> None:
        """Open point a: what this session reads, said on the first page (a refinement's
        patches, or the patches a resume completes)."""
        from workflow import measurement_messages as M
        self._reads_note = ""
        self._unread_at_start = (self._unread_of_the_run()
                                 if self._only_locs and self._chosen is None else None)
        d = res.detail or {}
        if d.get("refine"):
            self._reads_note = M.M_I1IO_DRIVE_REFINE.render(n=int(d["refine"]))[1]
        elif "read_again" in d:
            # a list of strips to refine on a PARTIAL measurement: all of it is read in one go
            again = int(d["read_again"])
            self._reads_note = M.M_I1IO_DRIVE_REFINE_PARTIAL.render(
                first=int(d["resume_unread"]) - again, again=again)[1]
        elif d.get("resume_unread"):
            self._reads_note = M.M_I1IO_DRIVE_RESUME.render(n=int(d["resume_unread"]))[1]

    def _unread_of_the_run(self) -> "set[str] | None":
        """The chart's patches the run's measurement holds no reading of, on disk now; None
        when it cannot be told."""
        try:
            from workflow.measurement_state import unread_locations
            return unread_locations(self._run.measurement_ti3,
                                    getattr(self.job, "_chart_ti2", None))
        except Exception:      # noqa: BLE001 - words only, never a blocker
            log.debug("the unread patches were not counted", exc_info=True)
            return None

    def _chosen_locs(self) -> "set[str] | None":
        return set(self._chosen.locs) if self._chosen is not None else None

    def _set_options(self) -> None:
        res = self.job.set_options(self._chart_args, only_locs=self._only_locs,
                                   chosen_strips=self._chosen_locs(), aim_at=self._aim_at)
        self._options_note = ""
        self._reads_note_from(res)
        if res.reason == "option_refused":
            from workflow import measurement_messages as M
            lines = "\n".join(option_text(k, v) for k, v in res.detail.get("refused", {}).items())
            title, body = M.M_I1IO_DRIVE_OPTION_REFUSED.render(options=lines)
            self._show("option_refused", title, body,
                       [(tr("Close"), self._finish_not_started)])
            return
        if res.reason == "built_on_another_white_reference":
            # review 14, M-2: refused before anything is opened, with what the person can do
            from workflow import measurement_messages as M
            msg = (M.M_I1IO_DRIVE_WHITE_BASE_STORED if res.detail.get("built_on") == "stored"
                   else M.M_I1IO_DRIVE_WHITE_BASE_OWN)
            title, body = msg.render()
            self._show("white_other_reference", title, body,
                       [(tr("Close"), self._finish_not_started)])
            return
        if res.reason == "options_change_the_fields":
            from workflow import measurement_messages as M
            used = [t for t in self._chart_args if t in res.detail.get("field_options", [])]
            lines = "\n".join(option_text(t, "fields") for t in used) or "•  -"
            title, body = M.M_I1IO_DRIVE_OPTIONS_FIELDS.render(options=lines)
            self._show("options_fields", title, body,
                       [(tr("Measure the rest that way"), self._measure_the_rest_that_way),
                        (tr("Cancel"), self._finish_not_started)])
            return
        if not res.ok:
            self._show_refusal(res, after=self._finish_not_started)
            return
        shown = {k: v for k, v in res.detail.get("no_meaning", {}).items()
                 if k in ("-T", "-B", "-b", "strip")}
        if shown:
            from workflow import measurement_messages as M
            _t, body = M.M_I1IO_DRIVE_OPTIONS.render(
                options="\n".join(option_text(k, v) for k, v in shown.items()))
            self._options_note = body
        self._show_prepare()

    def _prepare_body_for_the_pages_read(self, body: str, pages: int) -> str:
        """Safety review S-4 (2026-11-29): when this session reads only some of the chart's pages
        (Only these strips, a refinement, a resume), the first page says which page or piece is
        laid, in place of "This chart has N pages; ChromIQ reads them one after the other",
        which is then untrue. The paragraph replaced is the one of the shown template that names
        {pages}; nothing changes when every page is read."""
        try:
            read = list(self.job.pages_to_read())
        except Exception:      # noqa: BLE001 - the words only
            return body
        if pages <= 1 or not read or len(read) >= pages:
            return body
        from workflow import measurement_messages as M
        pieces = in_pieces(self._sheet)
        msg = (M.M_I1IO_DRIVE_PREPARE_PIECES if pieces else M.M_I1IO_DRIVE_PREPARE)
        kw = dict(page=self.job.page + 1, pages=pages, corner=self._corner_text())
        template = tr(msg.body)
        paras = template.split("\n\n")
        at = [k for k, p in enumerate(paras) if "{pages}" in p]
        if len(at) != 1:
            return body
        if len(read) == 1:
            own = (M.M_I1IO_DRIVE_PREPARE_ONE_PIECE if pieces
                   else M.M_I1IO_DRIVE_PREPARE_ONE_PAGE).render(page=read[0], pages=pages)[1]
        else:
            names = [str(p) for p in read]
            listed = tr("{first} and {last}").format(first=", ".join(names[:-1]),
                                                     last=names[-1])
            own = (M.M_I1IO_DRIVE_PREPARE_SOME_PIECES if pieces
                   else M.M_I1IO_DRIVE_PREPARE_SOME_PAGES).render(read=listed, pages=pages)[1]
        try:
            kept = [p.format(**kw) if p.strip() else p for k, p in enumerate(paras)
                    if k != at[0]]
        except (KeyError, IndexError, ValueError):
            return body
        kept.insert(at[0], own)
        return "\n\n".join(kept)

    def _measure_the_rest_that_way(self) -> None:
        """Review 10, M-4: the field options are taken from the readings being completed; the
        resume, its base, the patches to read and every other option stay as asked, so only
        the rest is measured, as M-I1IO-DRIVE-OPTIONS-FIELDS says."""
        res = self.job.set_options(self._chart_args, only_locs=self._only_locs,
                                   fields_as_built_on=True, chosen_strips=self._chosen_locs(),
                                   aim_at=self._aim_at)
        if not res.ok:
            self._show_refusal(res, after=self._finish_not_started)
            return
        self._reads_note_from(res)
        self._show_prepare()

    def _first_page(self) -> int:
        pages = self.job.pages_to_read()
        return (pages[0] - 1) if pages else 0

    def _show_cal_choice(self) -> None:
        """The calibration place, only when the person asks to change it on the first page
        (the table's tile is the default and never asked); also in Preferences > Beta."""
        from workflow import measurement_messages as M
        title, body = M.M_I1IO_DRIVE_CAL_PLACE.render()
        self._show("cal_choice", title, body,
                   [(choice_label("calibration_place", "table tile"),
                     _CalChoice(self, "table tile").fire),
                    (choice_label("calibration_place", "own tile"),
                     _CalChoice(self, "own tile").fire),
                    (tr("Not now"), self._finish_not_started)])

    def choose_calibration_place(self, place: str) -> None:
        if place in CAL_PLACES:
            self._settings.set(CAL_KEY, place)
            if self.job is not None:
                self.job.calibration_place_preference = place
        self._show_prepare()

    def _show_prepare(self) -> None:
        # the job is built on the first page with something to read (review 9, NOTE)
        first = self._first_page()
        if first != self.job.page and self.job.phase == "new":
            self.job.page = first
        from workflow import measurement_messages as M
        pages = self.job.pages_in_chart()
        title, body = (M.M_I1IO_DRIVE_PREPARE_PIECES.render(
            page=self.job.page + 1, pages=pages, corner=self._corner_text())
            if in_pieces(self._sheet) else
            M.M_I1IO_DRIVE_PREPARE.render(page=self.job.page + 1, pages=pages,
                                          corner=self._corner_text()))
        body = self._prepare_body_for_the_pages_read(body, pages)
        notes = [n for n in (getattr(self, "_reads_note", ""), self._options_note) if n]
        if self._row_speed_said():
            notes.append(self._row_speed_note)
            body = self._row_speed_note + "\n\n" + body
        if getattr(self, "_reads_note", ""):
            body = self._reads_note + "\n\n" + body
        if self._chosen_note:
            body = self._chosen_note + "\n\n" + body
        if self._options_note:
            body += "\n\n" + self._options_note
        if self.job.row_kind == "strip":
            # round B (proposed text): the rows are read as strips, a first try
            body += "\n\n" + M.M_I1IO_DRIVE_STRIP_FIRST_TRY.render()[1]
        if self._dual is not None:
            # the i1Pro 2 dual scan on the table (proposed text): a first try, both modes
            body += "\n\n" + (M.M_I1IO_DRIVE_DUAL_ROWS if self.job.row_kind == "strip"
                              else M.M_I1IO_DRIVE_DUAL_SPOT).render(use=self._dual_use)[1]
        if self.job.row_kind == "strip":
            notes.append(M.M_I1IO_DRIVE_STRIP_FIRST_TRY.render()[1])
        if self._dual is not None:
            notes.append((M.M_I1IO_DRIVE_DUAL_ROWS if self.job.row_kind == "strip"
                          else M.M_I1IO_DRIVE_DUAL_SPOT).render(use=self._dual_use)[1])
        body += "\n\n" + (tr("The i1Pro 2 is calibrated on the table's white tile; it stays "
                              "in the arm.")
                           if calibration_place(self._settings) == "table tile" else
                           tr("The i1Pro 2 is calibrated on its own white tile: ChromIQ asks "
                              "you to lift it out of the arm for that and to seat it again."))
        # D-4b (the owner, 2026-11-18): which white reference this measurement uses
        body += "\n\n" + (tr("White reference: the values the table keeps for its white tile, "
                              "as i1Profiler uses them (Preferences > Beta). If the table does "
                              "not give usable values at the first calibration, ChromIQ says so "
                              "and uses the i1Pro 2's own reference instead. Either way, the "
                              "whole measurement keeps the white reference it starts with.")
                           if stored_tile_white(self._settings) else
                           tr("White reference: the i1Pro 2's own, as when you measure by hand "
                              "(Preferences > Beta)."))
        if not self.job.guided:
            # 4.3.52 (design3 F2 #4): with the guidance off the first page is not shown: START
            # MEASUREMENT is the start. Its notes go to the Measure tab's log and the app log
            # (and its instructions too, which a guided START shows here). Since 2026-12-01 the
            # window builds only unguided jobs, so this is every START from the app
            self._unguided_start(body, notes)
            return
        # a job built guided (tests and drivers with their own JOB_FACTORY; never from the app)
        self._show("prepare", title, body,
                   [(tr("Not now"), self._finish_not_started),
                    (tr("Start"), self._on_start_pressed),
                    (tr("Change where it is calibrated"), self._show_cal_choice)])

    def _unguided_start(self, body: str, notes) -> None:
        """4.3.52: the first page skipped (guidance off): what it says, in the tab's log and the
        app log; the notice; then the START itself."""
        try:
            for text in [body]:
                for para in str(text).split("\n\n"):
                    if para.strip():
                        self._say(para.strip())
            from core.app_log import line
            line("table first page", shown=False, why="guidance_off",
                 notes=len([n for n in notes if n]) or None)
            from core.question_log import auto_answered
            auto_answered("M-I1IO-DRIVE-PREPARE", "not_shown", answered_by_setting="prepare",
                          why="guidance_off")
        except Exception:      # noqa: BLE001 - a record, never in the way of the start
            log.debug("i1iO table: the first page's notes were not logged", exc_info=True)
        self._row_speed_notice()
        self._on_start_pressed()

    def row_speed_notice_text(self) -> str:
        """What the notice area says while the sitting is unguided: a "Row speed" that is not
        used for this chart (the first page that says it is not shown), back after every
        countdown; "" clears it. 2026-12-01: the line about the guidance setting is gone with the
        option."""
        return self._row_speed_said()

    def _tell(self, text: str, short: str = "") -> None:
        """Send the notice area its line, with its short form."""
        self.notice_short = short
        self.notice.emit(text)

    @staticmethod
    def _row_speed_short() -> str:
        return tr("“Row speed” not used for this chart")

    @staticmethod
    def _turned_guided_short() -> str:
        return tr("ChromIQ asks every question again")

    def _row_speed_notice(self) -> None:
        """At an unguided START: the "Row speed" note in the Measure tab's notice area, when there
        is one (nothing is sent otherwise; the countdown's end clears the area itself). Never
        raises."""
        try:
            j = self.job
            if j is not None and not j.guided:
                text = self.row_speed_notice_text()
                if text:
                    self._tell(text, self._row_speed_short())
                    self._say(text)
        except Exception:      # noqa: BLE001
            pass

    def _keep_awake(self, on: bool) -> None:
        """Item 74, P5: the computer does not go to sleep while the table's session is open (a
        page read patch by patch takes half an hour without a key; the USB link would be lost
        with the arm out). Held from the press that opens it, released when the job has let go
        of the table and when the panel is finished, whatever ended it; on macOS the assertion
        ends with ChromIQ's process in any case. Never in the way of a step."""
        try:
            from core.keep_awake import keep_awake
            if on:
                keep_awake.hold()
            elif getattr(self, "_awake_held", False):
                keep_awake.release()
            self._awake_held = bool(on)
        except Exception:      # noqa: BLE001
            log.debug("i1iO table: keep awake", exc_info=True)

    def _on_start_pressed(self) -> None:
        # review 11, opinion (iii): Stop and Report a problem appear when the USB is opened
        # (the "Start" answer on the ready-to-open question), not before
        self._end_btn.setVisible(True)
        self._keep_awake(True)
        self._call(self.job.open, status=tr("Connecting to the table..."))

    # ---- one result --------------------------------------------------------------------------
    def _on_result(self, res) -> None:
        if res.kind == NEEDS:
            if getattr(self, "_end_after", False) and res.confirm != "end_of_session":
                # End measurement was pressed while a question was open: it is withdrawn with
                # its own "no" (nothing moves), then the ending is asked
                self._pending_kind = res.confirm
                self.answer(WITHDRAW.get(res.confirm, "stop"))
                return
            self._ask(res)
            return
        if res.confirm == REPORT and self.job.report_due is not None:
            self._ask_report(res)
            return
        if getattr(self, "_end_after", False):
            self._end_after = False
            if self.job.ended is not None or self.job.phase != "open":
                # review 11, M-1 / M-2: the ending has run already (a quit while the arm
                # was brought home after Save), or the table was never opened: nothing
                # is asked again; the table is let go of and a quit goes on. Item 74, P1: not
                # before the homing was offered (a quit asked while the Save itself ran)
                if set((res.detail or {}).get("next") or ()) & {"home", "home_after_stop"}:
                    self._dispatch(res)
                elif self.job.phase == "open":
                    self._close_job()
                else:
                    self._finish_not_started()
                return
            self._call(self.job.end)
            return
        self._dispatch(res)

    def _dispatch(self, res) -> None:
        if res.kind == OK and res.step == "read_row":
            self._cal_due_refused = False      # 4.3.95: a row was read, so no loop
        taken = None
        if res.step == "read_row":
            taken, self._again_taken = self._again_taken, None
        if taken is not None and res.kind == REFUSED and res.reason == "calibration_due" \
                and (res.detail or {}).get("row") == taken and taken not in self._again_rows:
            # SHOULD-1: the Keep measuring row is read first after the new white and aims
            self._again_rows.insert(0, taken)
        if res.kind == OK:
            self._after_ok(res)
            return
        if res.kind == REFUSED:
            self._on_refused(res)
            return
        self._on_stopped(res)

    def _after_ok(self, res) -> None:
        step = res.step
        if (res.detail or {}).get("stop_asked_at_the_question"):
            self._show_stopped_by_you(res)
            return
        if step == "open" and res.detail.get("table") == "cold":
            self._call(self.job.start_up)
            return
        if step == "open" and res.detail.get("aiming_mode_left_on"):
            # 2026-11-21 (the owner: "driving the table should work without involving
            # i1profiler"): an earlier ending left the table in its aiming mode; ChromIQ asks the
            # hands-off question, brings the arm home and ends the mode, as i1Profiler does
            self._call(self.job.repair_at_start, status=tr("Bringing the arm home..."))
            return
        if step == "repair_at_start" and self.job.state().sending_closed:
            # last round: the repair after mode answers that differed ends the sitting: the
            # page says the arm is home and that START opens the table afresh
            self._show_home_after_stop_done()
            return
        if step == "repair_at_start":
            if self._guidance_off_now():
                self._next()
                return
            from workflow import measurement_messages as M
            title, body = M.M_I1IO_DRIVE_HOME_AT_START_DONE.render()
            self._show("home_after_stop_done", title, body, [(tr("Go on"), self._next)])
            return
        if step == "open" and res.detail.get("arm_out"):
            self._call(self.job.where_is_the_arm, status=tr("Reading where the arm is..."))
            return
        if step == "home_after_stop":
            self._show_home_after_stop_done()
            return
        sw = res.detail.get("stored_white") if step == "calibrate" else None
        if step == "calibrate" and self._popups:
            # quiet mode: the white reference this calibration uses, in the log (the first
            # page's own sentences)
            if isinstance(sw, dict) and sw.get("used"):
                self._say(tr("White reference: the values the table keeps for its white tile, "
                             "as i1Profiler uses them (Preferences > Beta). If the table does "
                             "not give usable values at the first calibration, ChromIQ says so "
                             "and uses the i1Pro 2's own reference instead. Either way, the "
                             "whole measurement keeps the white reference it starts with."))
            else:
                self._say(tr("White reference: the i1Pro 2's own, as when you measure by hand "
                             "(Preferences > Beta)."))
        self._white_refused_why = (str(sw.get("why", "")) if isinstance(sw, dict)
                                   and not sw.get("used") else None)
        if step == "calibrate" and not self._standard_said \
                and getattr(self.job, "standards_differ", None):
            self._standard_said = True
            self._show_another_standard()
            return
        if step == "calibrate" and self.job.first_i1pro and not self._first_i1pro_said:
            # 4.3.122: once per sitting, with the arm at home and before anything is aimed
            self._first_i1pro_said = True
            self._show_first_i1pro()
            return
        if self._white_refused_why is not None:
            self._show_stored_white_refused(self._white_refused_why)
            return
        if step == "next_page":
            self._show_next_page(res)
            return
        if step == "end":
            self._after_end(res)
            return
        if step == "save":
            self._after_saved(res)
            return
        if step == "home" and self.job.ended is not None:
            self._close_job()
            return
        if step == "home" and self.job.only_home:
            if getattr(self.job, "creep_stopped", False) and self._arm_at_rest() \
                    and not self.job.problems:
                # 4.3.49 fix round: the arm came home after the creep met the front end; no
                # problem was reported, so not "After the problem you reported"
                self._show_home_after_stop_done()
                return
            self._show_after_problem()
            return
        if step == "home" and getattr(self, "_home_then_stop", False):
            self._home_then_stop = False
            self._show_stopped_by_you(None)
            return
        self._next()

    def _show_first_i1pro(self) -> None:
        """4.3.122: a first i1Pro (Rev A to D) sits in the arm: what to expect of it."""
        from workflow import measurement_messages as M
        title, body = M.M_I1IO_DRIVE_FIRST_I1PRO.render(rows=self._first_i1pro_rows())
        buttons = [(tr("Go on"), self._after_first_i1pro)]
        if self.job.rows_can_be_tried_again:
            buttons.append((tr("Try whole rows again"), self._try_whole_rows_again))
        self._show("first_i1pro", title, body, buttons)

    def _try_whole_rows_again(self) -> None:
        """The way back when whole rows are not tried by themselves any more."""
        self.job.try_whole_rows_again()
        self._after_first_i1pro()

    def _first_i1pro_rows(self) -> str:
        """How this sitting's rows are read with a first i1Pro."""
        from workflow.i1io.table import job as J
        if self.job.row_trial == "place":
            text = tr("You chose to read whole rows. ChromIQ tries that one step at a time: it "
                      "reads the first row patch by patch, then one whole row near the middle. "
                      "If that row is fine, the others are read the same way. If "
                      "two whole rows one after the other cannot be used, ChromIQ reads the rest "
                      "patch by patch. Should the arm "
                      "stay still at a whole row, ChromIQ asks you to switch the table off. Your "
                      "readings up to then are kept.")
            if self.job.row_trial_again:
                text += "\n\n" + tr(
                    "The last whole row with this instrument did not come to its end, for example "
                    "because the connection was lost or ChromIQ was closed. That says nothing "
                    "about the instrument, so ChromIQ tries again. If you would rather not, press "
                    "“End measurement”, tick “Patch-by-patch mode (-p)” and press START "
                    "MEASUREMENT again.")
            return text
        if self.job.row_trial_why in (J.ROWS_LAMP, J.ROWS_TWICE):
            if self.job.row_trial_why == J.ROWS_LAMP:
                text = tr("ChromIQ reads the chart patch by patch with it. At an earlier whole row "
                          "the lamp of this instrument did not start the arm, so ChromIQ does not "
                          "try whole rows by itself. It takes longer, but the readings are just "
                          "as good.")
            else:
                text = tr("ChromIQ reads the chart patch by patch with it. More than one whole row "
                          "with this instrument did not end as expected, so ChromIQ does not try "
                          "whole rows by itself any more. It cannot tell whether the reason was the "
                          "connection, the table or the instrument. Patch by patch takes longer, "
                          "but the readings are just as good.")
            if self.job.rows_can_be_tried_again:
                text += " " + tr("If you want ChromIQ to try once more, press “Try whole rows "
                                 "again”.")
            return text
        if self.job.row_trial_why == J.ROWS_NOT_PREPARED:
            return tr("ChromIQ reads the chart patch by patch with it, because it does not know "
                      "the reading speed this instrument reports. It takes longer than whole "
                      "rows, but the readings are just as good.")
        return tr("ChromIQ reads the chart patch by patch with it, as you chose.")

    def _show_another_standard(self) -> None:
        """4.3.122: the readings this measurement builds on are in another colour standard."""
        from workflow import measurement_messages as M
        had, now = self.job.standards_differ
        title, body = M.M_I1IO_DRIVE_ANOTHER_STANDARD.render(earlier=", ".join(had), now=now)
        self._show("another_standard", title, body, [(tr("Go on"), self._after_the_standard)])

    def _after_the_standard(self) -> None:
        if self.job.first_i1pro and not self._first_i1pro_said:
            self._first_i1pro_said = True
            self._show_first_i1pro()
        else:
            self._after_first_i1pro()

    def _after_first_i1pro(self) -> None:
        why = getattr(self, "_white_refused_why", None)
        if why is not None:
            self._show_stored_white_refused(why)
        else:
            self._next()

    def _show_stored_white_refused(self, why: str) -> None:
        """D-4b: the stored white tile values cannot be used this time; said in the panel
        (nothing modal), and the measurement goes on with the i1Pro 2's own white."""
        from workflow import measurement_messages as M
        title, body = M.M_I1IO_DRIVE_STORED_WHITE_REFUSED.render(why=stored_white_reason(why))
        self._show("stored_white_refused", title, body, [(tr("Go on"), self._next)])

    def _show_white_later_refused(self, res) -> None:
        """Review 14, M-2: a calibration that could not give the session's white reference (the
        table's stored values) is not used: calibrate again, or save what was read with the
        first reference and end. Never a silent switch, never a Save refused afterwards."""
        from workflow import measurement_messages as M
        title, body = M.M_I1IO_DRIVE_WHITE_LATER_REFUSED.render(
            why=stored_white_reason(str((res.detail or {}).get("why", ""))))
        self._troubled = True
        self._show("white_later_refused", title, body,
                   [(tr("Save what was read and end"), self._on_save_and_end),
                    (tr("Calibrate again"), self._next)])

    def _on_save_and_end(self) -> None:
        """The ending, answered with Save and stop (nothing moves for it)."""
        self._save_at_ending = True
        self._on_end_pressed()

    def _next(self) -> None:
        """The next step of the measurement, from the job's true state."""
        act = self._next_action()
        if act is None:
            return
        fn, status, _moves = act
        if fn is None:
            self._on_end_pressed()
            return
        owner = getattr(fn, "__self__", None)
        if isinstance(owner, (_ReadRow, _PageDone)):
            owner.prepare()               # on the GUI thread, before the call runs
        if status is None:
            self._call(fn)
            return
        self._call(fn, status=status)

    def _next_action(self):
        """What :meth:`_next` does now, without doing it: (the job call, its status line or
        None, the words for the movement it starts or None when it moves nothing before its
        next question). (None, None, None) is the ending; None: nothing (the session ended).
        Final fix round, M-1: the report's "As described" names the move that follows."""
        j = self.job
        if j.ended is not None:
            return None
        out = j.out_known() or bool(j.state().arm_free)
        home_txt = tr("the arm goes back to its resting place")
        if j.calibration_due:
            if out:
                return (j.home, tr("Bringing the arm home before the new calibration..."),
                        home_txt)
            return (j.calibrate, tr("Calibrating the instrument..."), None)
        if j.calibration is None and (not j.options_report.options.skip_initial_calibration
                                      or j.instrument_out):
            # (with -N too while the instrument is out of the arm after an own-tile calibration
            # that did not finish: the job refuses every other step until it is made again)
            if out:
                return (j.home, tr("Bringing the arm home first."), home_txt)
            return (j.calibrate, tr("Calibrating the instrument..."), None)
        if (j.calibration is None and j.options_report.options.skip_initial_calibration
                and not j.minus_n_checked):
            # 4.3.53: "Skip initial calibration (-N)", as in a hand measurement: the instrument
            # is opened first, and calibrated only when it asks for it (before the aims)
            if out:
                return (j.home, tr("Bringing the arm home first."), home_txt)
            return (_calibrate_if_needed(j), tr("Checking whether the instrument needs a new "
                                                "calibration..."), None)
        # a page with nothing missing (a resume, an adopted session) is never aligned or read
        # and a row with nothing to read is never the next one (nothing is sent for it)
        left = j.rows_to_read() if j.page_has_something_to_read() else []
        want = bool(left or self._again_rows)
        if want and (j.alignment is None or getattr(j, "aims_void", False)):
            st = j.state()
            if out and not (st.arm_free and st.mode_on):
                # the aims were given up with the arm held over the sheet (the row identity
                # check): home first, as before every sheet that is laid
                return (j.home, tr("Bringing the arm home first."), home_txt)
            return (j.align, tr("Aiming at the sheet..."), None)
        if want and j.front_need is not None and j.front_reached() < j.front_need:
            return (j.creep, tr("Moving the arm forward slowly..."),
                    tr("the arm moves slowly towards the front of the table, 5 mm at a time"))
        first = self._refused_row_first()
        if first is not None and (self._again_rows or left and left[0] != first):
            # 4.3.120: as the page before said: it decides about the rows not confirmed yet
            return (_ReadRow(self, first).fire, self._row_status(first),
                    self._move_before_row(first))
        if self._again_rows:
            row = self._again_rows[0]
            return (_ReadRow(self, row).fire, self._row_status(row),
                    self._move_before_row(row))
        if left:
            return (j.read_row, self._row_status(left[0]),
                    self._move_before_row(left[0]))
        later = [p for p in j.pages_to_read() if p > j.page + 1]
        if later:
            if out:
                return (_PageDone(self, home=True).fire, tr("Bringing the arm home first."),
                        home_txt)
            return (_PageDone(self, home=False).fire, None, None)
        return (None, None, None)

    def _refused_row_first(self) -> "int | None":
        """The refused row whose reading decides about others (`TableJob.rows_unsure`), while it
        can still be read on these aims."""
        u = self.job.rows_unsure()
        return int(u["refused"][0]) if u and u["can_keep"] else None

    def _not_again_why(self, d: dict) -> str:
        """M-I1IO-DRIVE-ROW-NOT-AGAIN's {why}: the real reason reading the row again is not
        possible now (the row's own reason first, then a calibration due, then the limit)."""
        why = d.get("why")
        if why == "dual_calibration_not_kept":
            return self._reason("dual_calibration_not_found_again")
        if why in ("row_wavelength_factory", "dual_calibration_other_wavelength"):
            # 2026-11-29: a calibration is due because of the wavelength scale, not its age
            return self._reason("wavelength_calibrated_again")
        if d.get("calibration_due"):
            return self._reason("calibration_due")
        return self._reason("rows_read_again_limit")

    def _reason(self, rid: str, detail: "dict | None" = None) -> str:
        """`reason_text` in this chart's words."""
        if rid == "page_not_where_aimed" and self.job.hexagonal():
            # 4.3.121: a honeycomb's page check finds a sheet off in any direction
            from workflow import measurement_messages as M
            return M.M_I1IO_DRIVE_PAGE_BESIDE_HEX.render()[1]
        return reason_text(rid, detail, in_pieces(self._sheet))

    def _move_before_row(self, row: int) -> "str | None":
        """The first movement :meth:`_next` leads to when *row* is the next row: the check of
        the aiming points used again, or the row itself. None when a new white is due first: the
        row is then refused, and the way home after a refusal asks its own GO."""
        first = self.job.before_the_row(row)
        if first == "white":
            return None
        if first == "check":
            return (tr("the arm moves over piece {page} to the patches ChromIQ reads to check "
                       "the aiming points") if in_pieces(self._sheet) else
                    tr("the arm moves over page {page} to the patches ChromIQ reads to check "
                       "the aiming points")).format(page=self.job.page + 1)
        return self._row_move_text(row)

    def _row_move_text(self, row: int) -> str:
        return (tr("the arm moves to row {row} of piece {page} and reads it")
                if in_pieces(self._sheet) else
                tr("the arm moves to row {row} of page {page} and reads it")).format(
            row=self._row_name(self.job.page + 1, row), page=self.job.page + 1)

    def _report_next_text(self, res) -> str:
        """Final fix round, M-1: the paragraph of the report question that makes its "As
        described" the hands-off confirmation, with the move that follows it."""
        moves = self._move_after(res)
        j = self.job
        stopped = getattr(j, "_pause_stop", False) or bool(
            (res.detail or {}).get("stop_asked_during_the_last_patch"))
        if moves and stopped:
            # NOTE-4 (table safety review, 2026-11-19): Stop was pressed while the step ran (a
            # dual row's UV pass, say; the row's result then carries
            # stop_asked_during_the_last_patch); it is honoured before the next move, so the arm does
            # NOT go on to the next row whatever the answer is
            return tr("You pressed Stop, so the arm does not go on: it stays where it is. "
                      "Please still tell ChromIQ whether the table and the arm did what you "
                      "expected; after your answer ChromIQ shows what you can do next.")
        if moves:
            return tr("If it did, please take your hands away from the table and the arm, and "
                      "then press “As described, my hands are away”. ChromIQ goes on at once: "
                      "{move}.").format(move=moves)
        return tr("If it did, please take your hands away from the table and the arm, and then "
                  "press “As described, my hands are away”. Nothing moves before ChromIQ's next "
                  "question.")

    def _move_after(self, res) -> "str | None":
        """The movement that follows the answer "As described" with no question before it, in
        words; None: none does."""
        step = res.step
        j = self.job
        moves = None
        if res.kind == OK and step not in ("next_page", "end", "save") and not (
                step == "home" and (j.ended is not None or j.only_home
                                    or getattr(self, "_home_then_stop", False))):
            sw = res.detail.get("stored_white") if step == "calibrate" else None
            if not (isinstance(sw, dict) and not sw.get("used")):
                act = self._next_action()
                # a step that asks its own GO first moves nothing before that question
                moves = act[2] if act and not j.asks_go_first() else None
        return moves

    @staticmethod
    def _moved_ask_again(d: dict, body: str) -> "tuple[str, str]":
        """4.3.57 (item 21): the homing question asked again after the held arm moved more than
        its own creep while it waited (M-I1IO-DRIVE-ARM-MOVED-ASK-AGAIN above the question)."""
        from workflow import measurement_messages as M
        try:
            mm = f"{float(d.get('moved_mm')):.1f}"
        except (TypeError, ValueError):
            mm = "?"
        title, note = M.M_I1IO_DRIVE_ARM_MOVED_ASK_AGAIN.render(mm=mm)
        return title, note + "\n\n" + body

    def _session_log_path(self) -> "Path | None":
        """4.3.57 (item 22): this session's log file, when it exists."""
        try:
            p = Path(self._run.i1io_table_log(self._stamp))
            return p if p.is_file() else None
        except Exception:      # noqa: BLE001
            return None

    def _on_show_log(self) -> None:
        """4.3.57 (item 22): open the session's log with the computer's own viewer for text
        files. Nothing is sent to the table; the page stays as it is."""
        p = self._session_log_path()
        if p is None:
            return
        try:
            from PyQt6.QtCore import QUrl
            from PyQt6.QtGui import QDesktopServices
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))
        except Exception:      # noqa: BLE001 - a convenience, never a fault
            log.debug("the table's log could not be opened", exc_info=True)

    def _row_status(self, row: int) -> str:
        label = self._row_label(self.job.page + 1, row)
        if label:
            # 4.3.122: a printed label is no number of so many
            return (tr("Reading row {row} on piece {page} of {pages}...")
                    if in_pieces(self._sheet) else
                    tr("Reading row {row} on page {page} of {pages}...")).format(
                row=label, page=self.job.page + 1, pages=self.job.pages_in_chart())
        return (tr("Reading row {row} of {rows} on piece {page} of {pages}...")
                if in_pieces(self._sheet) else
                tr("Reading row {row} of {rows} on page {page} of {pages}...")).format(
            row=row, rows=self._rows_on_page(), page=self.job.page + 1,
            pages=self.job.pages_in_chart())

    # ---- questions --------------------------------------------------------------------------
    def _ask(self, res) -> None:
        from workflow import measurement_messages as M
        kind, d = res.confirm, res.detail
        page = (d.get("page") or self.job.page + 1)
        row = self._row_name(page, d.get("row", "?"))      # 4.3.122: as the sheet prints it
        if kind == "ready_to_open":
            title, body = M.M_I1IO_DRIVE_READY.render()
            # 4.3.48: an arm left out by an earlier stop is said so, never ticked falsely
            body += "\n\n" + tr(
                "Is the arm still out over the table after an earlier stop? Then tick only the "
                "second box and press \u201cThe arm is out\u201d. ChromIQ connects, reads where "
                "the arm is and moves nothing by itself. It then tells you whether it can bring "
                "the arm home, and asks you to take your hands away before it does.")
            btns = self._show("ready_to_open", title, body,
                              [(choice_label(kind, "stop"), self._answer_stop),
                               (choice_label(kind, "arm out"), self._answer_arm_out),
                               (choice_label(kind, "yes"), self._answer_yes)],
                              ticks=[tr("The arm is at its resting place, over the small white "
                                        "tile."),
                                     tr("Nothing lies on the table's bed except your sheet.")])
            self._ready_go = btns[2]
            self._ready_out = btns[1]
            self._ready_go.setEnabled(False)
            self._ready_out.setEnabled(False)
            if self._popups:
                self._style_popup_buttons()
            for cb in self._tick_widgets:
                cb.toggled.connect(self._on_ready_tick)
            self._pending_kind = kind
            return
        if kind == "go" and d.get("step") == "home" and self.job.ended is not None:
            # 4.3.50: the homing that is part of the ending (saved, discarded, nothing read)
            title, body = M.M_I1IO_DRIVE_HOME_AT_END.render(what=self._ended_what())
            self._pending_kind = kind
            # 4.3.50 fix round (review of 20 Nov 2026, MUST-1): the second answer is no longer a
            # way to walk off with the table in a state ChromIQ cannot start from: "Not now"
            # sends nothing and keeps this question open (M-I1IO-DRIVE-HOME-NOT-NOW), so the
            # way home stays here while this window is open; only Close ends the connection
            self._show("home_at_end", title, body,
                       [(tr("Not now"), self._home_not_now),
                        (tr("Bring the arm home, my hands are away"), self._answer_slot("yes"))])
            self._status.setText(tr("ChromIQ waits for your answer. Nothing moves until you "
                                    "answer."))
            return
        if kind == "go" and d.get("step") == "repair_at_start":
            # 2026-11-21: the table found in its aiming mode at a START: the arm home and the
            # mode ended, after this one question
            title, body = (M.M_I1IO_DRIVE_REPAIR_MIXED if d.get("f4_mixed")
                           else M.M_I1IO_DRIVE_REPAIR_AT_START).render()
            self._pending_kind = kind
            self._show("repair_at_start", title, body,
                       [(tr("Not now"), self._answer_slot("back")),
                        (tr("Bring the arm home, my hands are away"), self._answer_slot("yes"))])
            self._status.setText(tr("ChromIQ waits for your answer. Nothing moves until you "
                                    "answer."))
            return
        if kind == "go" and d.get("step") == "home_at_start":
            # 4.3.52, THE START RULE (the owner, 2026-11-20): the arm is not at its resting
            # place; ChromIQ brings it there now, from wherever it is, after this one question
            title, body = M.M_I1IO_DRIVE_HOME_AT_START.render()
            if d.get("moved_while_asked"):
                # 4.3.57 (item 21): asked again, the held arm moved while it waited
                title, body = self._moved_ask_again(d, body)
            self._pending_kind = kind
            self._show("home_at_start", title, body,
                       [(tr("Not now"), self._answer_slot("back")),
                        (tr("Bring the arm home, my hands are away"), self._answer_slot("yes"))])
            self._status.setText(tr("ChromIQ waits for your answer. Nothing moves until you "
                                    "answer."))
            return
        if kind == "start_up" and self._guidance_off_now() and _start_up_asks_about_the_arm():
            # 4.3.52 (the owner, W9): with the guidance off, the ONE arm question after the
            # table was switched on (M-I1IO-DRIVE-START-UP-ARM); "Yes" is followed by the
            # countdown, "No" sends nothing (the 4.3.48 refusal)
            title, body = M.M_I1IO_DRIVE_START_UP_ARM.render(
                countdown=M.i1io_countdown_sentence(countdown_seconds() or 0))
            self._pending_kind = kind
            self._show("start_up_arm", title, body,
                       [(choice_label("start_up_arm", v), self._answer_slot(v))
                        for v in ("i1profiler", "arm out", "yes")])
            self._status.setText(tr("ChromIQ waits for your answer. Nothing moves until you "
                                    "answer."))
            return
        texts = {
            "pending_marker": (M.M_I1IO_DRIVE_MARKER_APP_ENDED.render
                               if d.get("app_ended") and d.get("app_ended") == d.get("markers")
                               else M.M_I1IO_DRIVE_MARKER.render),
            "start_up": M.M_I1IO_DRIVE_START_UP.render,
            "go": M.M_I1IO_DRIVE_GO.render,
            "arm_felt": M.M_I1IO_DRIVE_ARM_FELT.render,
            "first_visit": M.M_I1IO_DRIVE_FIRST_VISIT.render,
            "calibration_place": M.M_I1IO_DRIVE_CAL_PLACE.render,
            "calibration_own_tile": M.M_I1IO_DRIVE_CAL_OWN_TILE.render,
            "calibration_reseated": M.M_I1IO_DRIVE_CAL_RESEAT.render,
        }
        if kind in texts:
            title, body = texts[kind]()
            if kind == "start_up" and d.get("a0_unknown"):
                # last round: an a0 never seen in the just-switched-on family: said first
                body = M.M_I1IO_DRIVE_START_UP_UNKNOWN.render(a0=d.get("a0_unknown"))[1] + \
                    "\n\n" + body
            if kind == "go" and d.get("moved_while_asked"):
                title, body = self._moved_ask_again(d, body)
            if kind == "start_up" and d.get("aiming_left_on"):
                # 2026-11-21: a table just switched on with its aiming mode still on (a0 511800)
                body += "\n\n" + M.M_I1IO_DRIVE_START_UP_AIMING.render()[1]
        elif kind == "sheet_laid":
            title, body = (M.M_I1IO_DRIVE_SHEET_LAID_PIECE.render(
                page=page, corner=self._corner_text())
                if in_pieces(self._sheet) else M.M_I1IO_DRIVE_SHEET_LAID.render(
                    page=page, corner=self._corner_text()))
        elif kind == "aimed":
            patch = d.get("patch") if d.get("target") == "patch" else None
            corner_aim = bool(patch) and d.get("aim_at") == "corners"
            if corner_aim:
                # AIM AT (Beta, 2026-11-29): the outer corner of the corner patch, named
                title, body = M.M_I1IO_DRIVE_AIM_CORNER.render(
                    patch=patch, corner=M.i1io_outer_corner_text(d.get("corner", "")))
            elif patch:
                # final fix round (the owner): a chart without crosses: the corner PATCH
                title, body = M.M_I1IO_DRIVE_AIM_PATCH.render(
                    patch=patch, corner=corner_text(d.get("corner", "")))
            else:
                # the corner BRACKET (every chart with aiming marks since 1 Dec 2026, and
                # every chart of hexagonal patches), ringed in the preview from its own sheet
                # point. A chart with crosses never gets here: START refuses it first
                title, body = M.M_I1IO_DRIVE_AIM_BRACKET.render(
                    corner=M.i1io_outer_corner_text(d.get("corner", "")))
            if d.get("button") and d.get("button_token"):
                # round B (proposed text): the instrument's own button answers too
                body += "\n\n" + (M.M_I1IO_DRIVE_AIM_BUTTON_CORNER.render(
                                       patch=patch,
                                       corner=M.i1io_outer_corner_text(d.get("corner", "")))[1]
                                   if corner_aim else
                                   M.M_I1IO_DRIVE_AIM_BUTTON_PATCH.render(patch=patch)[1]
                                   if patch else
                                   M.M_I1IO_DRIVE_AIM_BUTTON.render(mark=d.get("mark", "?"))[1])
            elif d.get("button_unavailable") in _BUTTON_MEANT_BUT_NOT_NOW:
                # 4.3.57 (item 32): a button wait was started for these aims but does not listen
                # for this mark: said plainly, the panel's Aimed is the way
                body += "\n\n" + M.M_I1IO_DRIVE_AIM_BUTTON_NOT_NOW.render()[1]
            short_offer = ""
            if d.get("reuse_offer"):
                # 4.3.118 (issue 129): the last measurement's aiming points, beside Aimed
                offer = (M.M_I1IO_DRIVE_AIM_REUSE_DUAL if d.get("reuse_dual")
                         # hexagons: eight single patches are read instead of a row
                         else M.M_I1IO_DRIVE_AIM_REUSE_PATCHES if d.get("reuse_patches")
                         else M.M_I1IO_DRIVE_AIM_REUSE)
                clock = str(d.get("reuse_clock") or "?")
                body += "\n\n" + M.of_pieces(offer, in_pieces(self._sheet)).render(
                    clock=clock)[1]
                # 4.3.119: the same choice in the small aiming window
                short_offer = M.of_pieces(M.M_I1IO_DRIVE_AIM_REUSE_SMALL,
                                          in_pieces(self._sheet)).render(
                    clock=clock, seconds=M.REUSE_CHECK_SECONDS[offer.id])[1]
            self._aim_event(d.get("mark"), d.get("patch") if d.get("target") == "patch"
                            else None, d.get("page_mm") if corner_aim else None)
            if self._popups:
                # 4.3.119: the page has no End measurement of its own, so its text says what its
                # close box does
                body += "\n\n" + M.M_I1IO_DRIVE_AIM_CLOSE.render()[1]
                # 4.3.119 (issue 129): after the first page of its kind, the small window
                body, self._aim_next = self._aim_form_for(res, title, body, short_offer)
                if self._aim_next.small:
                    title = self._aim_next.line      # the title bar and the line say the same
        elif kind == "front_choice":
            title, body = M.M_I1IO_DRIVE_FRONT.render(back_mm=d.get("back_mm", "?"))
        elif kind == "reader_consent":
            mac = ""
            if "macos_normally_starts_that_service_again_by_itself" in d.get("facts", []):
                mac = M.M_I1IO_DRIVE_READER_CONSENT_MAC.render()[1]
            title, body = M.M_I1IO_DRIVE_READER_CONSENT.render(mac=mac)
        elif kind == "row_failed_strip" and d.get("aims_check_row"):
            # 4.3.118: the check row of the reused aiming points has its own page (the release
            # walkthrough, 2026-12-21: inside the page below it read "Row 12 could not be read")
            msg = (M.M_I1IO_DRIVE_REUSE_CHECK_ROW_UNREAD if d.get("check_refused")
                   else M.M_I1IO_DRIVE_REUSE_CHECK_ROW_FAILED)
            if d.get("check_patches"):
                msg = (M.M_I1IO_DRIVE_REUSE_CHECK_PATCHES_UNREAD if d.get("check_refused")
                       else M.M_I1IO_DRIVE_REUSE_CHECK_PATCHES_FAILED)
            title, body = M.of_pieces(msg, in_pieces(self._sheet)).render(
                row=row, page=d.get("page", page))
        elif kind == "row_failed_strip" and d.get("only_end"):
            # safety review 81b: the page blend check refused the aims: End this step only
            title, body = M.of_pieces(M.M_I1IO_DRIVE_ROW_FAILED_BESIDE,
                                      in_pieces(self._sheet)).render(
                row=row, page=d.get("page", page),
                why=as_clause(self._failed_row_why(d)))
        elif kind == "row_failed_strip":
            # 4.3.50: a dual row that keeps its lamp pass as M0 only has its own words
            msg = (M.M_I1IO_DRIVE_ROW_M0_ONLY_STRIP if d.get("m0_kept")
                   # 4.3.54: the second row of this page the row placement check refused
                   else M.M_I1IO_DRIVE_ROW_PLACEMENT_REST if d.get("offer_rest")
                   else M.M_I1IO_DRIVE_ROW_FAILED_STRIP if d.get("moved", True)
                   # nothing moved: no "held where the strip move ended", and no loop
                   else M.M_I1IO_DRIVE_ROW_FAILED_STRIP_NOT_MOVED)
            title, body = M.of_pieces(msg, in_pieces(self._sheet)).render(
                row=row, page=d.get("page", page),
                why=as_clause(self._failed_row_why(d)))
            if not d.get("again_allowed", True):
                why = self._not_again_why(d)
                body += "\n\n" + M.M_I1IO_DRIVE_ROW_NOT_AGAIN.render(why=why)[1]
        elif kind == "row_failed":
            # the reading program cannot write M1 / M2: reading the row again ends the same way,
            # so this page does not offer it (below)
            not_written = d.get("why") == "dual_conditions_not_written"
            msg = (M.M_I1IO_DRIVE_ROW_M1_M2_NOT_WRITTEN if not_written
                   else M.M_I1IO_DRIVE_ROW_M0_ONLY if d.get("m0_kept")
                   # safety review 81, S2: the rows before it were dropped with it
                   else M.M_I1IO_DRIVE_ROW_FAILED_BESIDE if d.get("why") == "page_not_where_aimed"
                   # 4.3.120: not every row read before it is kept whatever is answered
                   else M.M_I1IO_DRIVE_ROW_FAILED_UNSURE if d.get("unsure_rows")
                   else M.M_I1IO_DRIVE_ROW_FAILED)
            title, body = M.of_pieces(msg, in_pieces(self._sheet)).render(
                row=row, page=d.get("page", page),
                why=as_clause(self._failed_row_why(d)))
            if d.get("after_auto") and msg in (M.M_I1IO_DRIVE_ROW_FAILED,
                                               M.M_I1IO_DRIVE_ROW_FAILED_UNSURE):
                # item 80b: tried as a strip and then patch by patch by itself; said first, on
                # the plain failed-row page only (review item 1: the M0-only, the M1 / M2 not
                # written and the page-beside pages keep their own titles and words)
                title, first = M.M_I1IO_DRIVE_ROW_FAILED_AFTER_AUTO.render(
                    row=row,
                    strip_why=as_clause(self._reason(str(d.get("strip_why") or ""))))
                body = first + "\n\n" + body
            if not d.get("again_allowed", True) and not not_written:
                why = self._not_again_why(d)
                body += "\n\n" + M.M_I1IO_DRIVE_ROW_NOT_AGAIN.render(why=why)[1]
        elif kind == "row_identity":
            title, body = row_identity_page(d, in_pieces(self._sheet), self._row_label)
        elif kind == "end_of_session":
            self._ask_end(res)
            return
        else:
            title, body = kind, ""
        if kind in ("row_failed", "row_failed_strip") and d.get("aim_again"):
            # the row identity check's refusal: the one way on after the sheet was moved. First,
            # so that it is seen without scrolling (found on screen)
            if d.get("aims_check_row"):
                # 4.3.118 (review S4): the check row is never read again, End is the only way
                lead = (M.M_I1IO_DRIVE_REUSE_CHECK_PATCHES_AIM_AGAIN if d.get("check_patches")
                        else M.M_I1IO_DRIVE_REUSE_CHECK_AIM_AGAIN)
            else:
                lead = (M.M_I1IO_DRIVE_ROW_AIM_AGAIN_PIECE if in_pieces(self._sheet)
                        else M.M_I1IO_DRIVE_ROW_AIM_AGAIN)
            body = lead.render()[1] + "\n\n" + body
        if (kind in ("row_failed", "row_failed_strip") and not d.get("m0_kept")
                and not d.get("aims_check_row") and d.get("why") != "dual_conditions_not_written"
                and self._had_readings([d])):
            # 4.3.120: a refused row that has readings already keeps them (not a dual row whose
            # lamp pass is kept: that replaces them)
            body += "\n\n" + M.M_I1IO_DRIVE_ROW_OLD_READINGS.render()[1]
        if kind in ("row_failed", "row_failed_strip") and d.get("unsure_rows"):
            body += "\n\n" + self._unsure_failed_text(d)
        if kind == "go" and d.get("again"):
            body = M.M_I1IO_DRIVE_GO.render()[1]
        if kind == "go" and d.get("step") in ("home", "home_after_stop"):
            unsure = self._rows_unsure_text(home=True)
            if unsure:
                body += "\n\n" + unsure
        self._pending_kind = kind
        values = SHOWN_CHOICES.get(kind, res.choices)
        if kind == "row_failed_strip":
            # 4.3.54: "Rest patch by patch" takes the place of "Read it patch by patch" on the
            # one page that offers it (four answers fit in one row in every language)
            drop = "patch by patch" if d.get("offer_rest") else "rest patch by patch"
            values = tuple(v for v in values if v != drop)
        if kind == "aimed" and not d.get("reuse_offer"):
            # 4.3.118: "Sheet not moved" only where the job offers it
            values = tuple(v for v in values if v != "same place")
        no_again = kind == "row_failed" and d.get("why") == "dual_conditions_not_written"
        if no_again:
            values = tuple(v for v in values if v != "again")
        if kind in ("row_failed", "row_failed_strip") and d.get("only_end"):
            # safety review 81b: nothing read on these aims is kept: End this step only
            values, no_again = ("stop",), True
        buttons = [((piece_choice_label(kind, v) if in_pieces(self._sheet) else None)
                    or choice_label(kind, v), self._answer_slot(v)) for v in values]
        made = self._show(kind, title, body, buttons)
        if (kind in ("row_failed", "row_failed_strip") and not d.get("again_allowed", True)
                and not no_again):
            made[0].setEnabled(False)
            if kind == "row_failed_strip":
                made[1].setEnabled(False)       # patch by patch (or the rest) is a row read again
            if self._popups:
                self._style_popup_buttons()
        self._status.setText(tr("ChromIQ waits for your answer. Nothing moves until you "
                                "answer."))
        if kind == "aimed" and d.get("button") and d.get("button_token"):
            self._aim_token = str(d["button_token"])
            self._aim_res = res
            self._button_status()
            self._press_timer.start()
        if kind in ("row_failed", "row_failed_strip"):
            self._troubled = True
            self._show_note()

    def _window_answered(self, page_id: str, what: str = "") -> None:
        """Final fix round, M-1: one of the panel's own questions was answered while the table
        is open and nothing runs: the next movement asks the hands-off GO first."""
        self._cal_due_refused = False          # 4.3.95: the person answered
        j = self.job
        if j is None or j.phase != "open" or self._busy:
            return
        try:
            j.person_answered(page_id, what)
        except Exception:      # noqa: BLE001 - never in the way of the button
            log.exception("i1iO table: the answer could not be noted")

    def _failed_row_why(self, d: dict) -> str:
        """The failed-row page's reason: 4.3.118, the check of the aiming points used again has
        its own words (the way on is the page blend check's); every other reason as before."""
        if d.get("reused_aims_failed"):
            from workflow import measurement_messages as M
            return M.of_pieces(M.M_I1IO_DRIVE_REUSE_CHECK_FAILED,
                               in_pieces(self._sheet)).render()[1]
        return self._reason(d.get("why", ""))

    def _answer_slot(self, value: str):
        """A bound answer for one button (no lambda capturing self on a child's signal)."""
        return _Answer(self, value).fire

    def answer(self, value: str) -> None:
        self._cal_due_refused = False          # 4.3.95: the person answered
        kind = self._pending_kind
        job = self.job
        # round B: the panel's answer was given; a press arriving after it is not taken
        self._aim_token = None
        self._aimed_by_button = None
        if kind == "ready_to_open" and value in ("yes", "arm out"):
            self._moving_controls(True)        # the USB is opened now
        self._call(lambda: job.answer(kind, value))

    # ---- round B: the instrument's button as "Aimed" ---------------------------------------
    def _button_events(self) -> list:
        try:
            return self.job.press_events() if self.job is not None else []
        except Exception:      # noqa: BLE001 - display only
            return []

    def _button_status(self) -> None:
        """One line under the question: whether the instrument's button can be used now."""
        evs = self._button_events()
        names = [e.get("event") for e in evs]
        if "press_wait_ready" in names:
            line = tr("The button on the i1Pro 2 is ready: one press counts as Aimed.")
            if self._aimed_by_button is not None:
                patch = self._aim_patch(self._aimed_by_button)
                line = (tr("Patch {patch} was aimed by the button on the i1Pro 2.").format(
                    patch=patch) if patch else
                    tr("Mark {mark} was aimed by the button on the i1Pro 2.").format(
                        mark=self._aimed_by_button)) + "\n" + line
        elif "error" in names or "helper_gone" in names:
            line = tr("The button on the i1Pro 2 cannot be used this time. Please press Aimed "
                      "here.")
        else:
            line = tr("ChromIQ is getting the button on the i1Pro 2 ready. Until then, please "
                      "press Aimed here.")
        self._status.setText(tr("ChromIQ waits for your answer. Nothing moves until you "
                                "answer.") + "\n" + line)

    def _poll_button(self) -> None:
        """Every 100 ms while an aiming question is shown: a press the helper reported for its
        token answers it, exactly as the Aimed button does (the job checks the token again)."""
        token = self._aim_token
        if token is None or getattr(self, "_page_id", "") != "aimed" or self.job is None:
            self._press_timer.stop()
            return
        evs = self._button_events()
        if len(evs) < self._press_seen:
            self._press_seen = 0              # a new button wait (a new alignment)
        new, self._press_seen = evs[self._press_seen:], len(evs)
        if any(e.get("event") in ("press_wait_ready", "error", "helper_gone") for e in new):
            self._button_status()
        for ev in new:
            if ev.get("event") != "press":
                continue
            if self._busy or ev.get("id") != token:
                self.job.note_button_ignored("not_this_question")
                continue
            self._aim_token = None
            self._press_timer.stop()
            mark = (getattr(self, "_aim_res", None).detail.get("mark")
                    if getattr(self, "_aim_res", None) is not None else None)
            self._aimed_by_button = mark
            job = self.job
            self._call(lambda: job.answer_by_button(token), then=self._after_button,
                       status=tr("Aimed by the button on the i1Pro 2"))
            return

    def _after_button(self, res) -> None:
        """The job took the press as Aimed (its next question follows), or ignored it (the
        question that was shown comes back unchanged; nothing was sent)."""
        if getattr(res, "reason", "") == "button_press_ignored" and \
                getattr(self, "_aim_res", None) is not None:
            self._on_result(self._aim_res)
            return
        self._on_result(res)

    def _answer_yes(self) -> None:
        if self._pending_kind == "ready_to_open" and not all(
                cb.isChecked() for cb in self._tick_widgets):
            return
        self.answer("yes")

    def _answer_stop(self) -> None:
        self.answer("stop")

    def _arm_out_ticks_ok(self) -> bool:
        """4.3.48: "The arm is out" needs the bed clear and the arm NOT ticked as at rest."""
        t = self._tick_widgets
        return len(t) == 2 and t[1].isChecked() and not t[0].isChecked()

    def _answer_arm_out(self) -> None:
        if self._pending_kind == "ready_to_open" and not self._arm_out_ticks_ok():
            return
        self.answer("arm out")

    def _on_ready_tick(self, _on: bool) -> None:
        self._ready_go.setEnabled(all(cb.isChecked() for cb in self._tick_widgets))
        out = getattr(self, "_ready_out", None)
        if out is not None:
            out.setEnabled(self._arm_out_ticks_ok())
        if self._popups:
            self._style_popup_buttons()

    def _ask_report(self, res) -> None:
        from workflow import measurement_messages as M
        step = self.job.report_due
        title, body = M.M_I1IO_DRIVE_REPORT.render(step=step_done_text(
            step, res.detail, page=self.job.page + 1,
            reason=res.reason if res.kind != OK else "",
            patches=self._aim_patches(), pieces=in_pieces(self._sheet),
            label=self._row_label),
            next=self._report_next_text(res))
        self._report_res = res
        buttons = [(choice_label(REPORT, v), _Report(self, v).fire)
                   for v in ("as described", "something wrong", "not sure")]
        self._show("report_after_step", title, body, buttons)
        self._status.setText(tr("ChromIQ waits for your answer. Nothing moves until you "
                                "answer."))

    def report(self, value: str) -> None:
        res = self.job.report_after_step(value)
        self._refresh_state()
        if not res.ok:
            self._show_refusal(res)
            return
        if value != "as described":
            self._troubled = True
            self._show_note()
            self._show_after_problem()
            return
        if getattr(self, "_end_after", False):
            # End measurement (or a quit) was asked while the step ran: the ending now, after
            # the report it was waiting for (fix round 10)
            self._end_after = False
            self._call(self.job.end)
            return
        self._dispatch(self._report_res)

    def _aim_patches(self) -> "list[str] | None":
        """The three corner patches of this page in aiming order, when its chart has no
        aiming marks (None: it aims at its brackets)."""
        names = [self._aim_patch(m) for m in (1, 2, 3)]
        return names if all(names) else None

    def _aim_patch(self, mark) -> "str | None":
        try:
            for a in self._sheet["pages"][self.job.page]["aim_points"]:
                if a.get("number") == mark and a.get("target") == "patch":
                    return a.get("patch")
        except (KeyError, IndexError, TypeError, AttributeError):
            pass
        return None

    def _corner_text(self) -> str:
        """What lies at the top left of the page (or piece) that is laid now: its first strip
        and that strip's first patch (with corner brackets or without)."""
        from workflow import measurement_messages as M
        return tr(M._I1IO_CORNER_PATCH)

    def _show_next_page(self, res) -> None:
        from workflow import measurement_messages as M
        nxt = res.detail.get("page", self.job.page + 1)
        title, body = (M.M_I1IO_DRIVE_NEXT_PIECE if in_pieces(self._sheet)
                       else M.M_I1IO_DRIVE_NEXT_PAGE).render(
            page=getattr(self, "_page_done", nxt - 1), next=nxt)
        # one way to end, always in the same place: the footer's End measurement
        self._show("next_page", title, body, [(tr("Go on"), self._next)])

    # ---- refusals, stops, problems ------------------------------------------------------
    def _on_refused(self, res) -> None:
        reason = res.reason
        if res.step == "home" and reason == "person_chose_back" and self.job is not None \
                and self.job.ended is not None:
            # 4.3.50: Close after "Not now" at the homing of the ending: nothing moved; the
            # done page says where the arm is and what is true about bringing it home
            self._close_job()
            return
        if reason in STOP_REASONS:
            self._show_stopped_by_you(res)
            return
        if reason in ("problem_reported", "only_the_homing_now") and res.kind == REFUSED:
            self._show_after_problem()
            self._show_note()
            return
        if reason == "calibration_due":
            # 4.3.95: the job has set its calibration_due flag, so _next brings the arm home and
            # makes a new white (then the aims, then the row). The same refusal a second time
            # with no answer of the person's and no row read in between is never asked again
            # by itself: the refused page is shown and the window waits (crismi2's sitting of
            # 5 Dec 2026 looped here every 10 ms until 4.3.94)
            if self._cal_due_refused:
                self._cal_due_refused = False
                self._show_refusal(res)
                return
            self._cal_due_refused = True
            self._next()
            return
        if reason == "stored_white_refused_later":
            self._show_white_later_refused(res)
            return
        if reason == "report_due" and self.job.report_due is not None:
            self._ask_report(getattr(self, "_report_res", res))
            return
        if reason == "run_has_a_measurement_already" and res.step in ("save", "end") \
                and self._replace_agreed and self._archive is not None \
                and not self._strips_would_replace_readings():
            # the person agreed at START to replace the run's measurement (the hand path's
            # M-REPLACE window): it is moved to old/ now, at the moment the new one is
            # written, through the tab's own archive (review 10, S-2)
            self._archive()
            self._archived = True
            self._call(self.job.save)
            return
        if res.step == "open" and reason in ("usb_open_refused", "driver_not_installed_for_table",
                                             "driver_not_installed_for_instrument",
                                             "driver_file_missing_for_table",
                                             "i1profiler_running",
                                             "table_held_by_another_program",
                                             "table_held_by_a_kernel_driver") \
                or res.step == "open" and reason.startswith("instrument_"):
            self._show_open_refused(res)
            return
        if res.step == "open":
            self._show_refusal(res, after=self._finish_not_started)
            return
        self._show_refusal(res)

    def _strips_would_replace_readings(self) -> bool:
        """ONLY THESE STRIPS (DESIGN.md v2 §1, B-1), the window's own net: a strips session
        never archives and replaces a run's measurement that holds readings, whatever was
        agreed at START (the job's Save refused it, so the subset would stand alone)."""
        if self._chosen is None or self._run is None:
            return False
        try:
            from workflow.measurement_state import classify
            return bool(classify(Path(self._run.measurement_ti3),
                                 Path(self._run.chart_ti2)).has_readings)
        except Exception:      # noqa: BLE001 - not known: never replaced
            return True

    def _show_open_refused(self, res) -> None:
        from workflow import measurement_messages as M
        d, reason = res.detail, res.reason
        logname = self._log_name
        if reason == "usb_open_refused" and \
                M.I1IO_DRIVE_USB_MESSAGE.get(d.get("message_id", "")) is M.M_I1IO_DRIVE_TABLE_DRIVER:
            # the opening itself found the table without the driver: the same offer as before
            # the opening. Review 446, W-S3: libusb0.dll missing while Windows lists the driver
            # is not "no driver" (the Instrument drivers window shows it installed): its own words
            reason = ("driver_file_missing_for_table" if d.get("problem") == "no-libusb0-dll"
                      else "driver_not_installed_for_table")
        if reason in _DRIVER_OFFERS and self._x64_build_on_an_arm_pc():
            # review 446, W-M1 (revised 2026-11-18): EVERY way into the offer passes here, and the
            # x64 build on a Windows for ARM computer never gets it (it cannot drive the table
            # there, so an install cannot help it): the truthful message, which names the ARM64
            # version. The ARM64 build there is offered the install like x64 on x64.
            reason, d = "usb_open_refused", {"message_id": "M-I1IO-DRIVE-USB-NOT-ON-THIS-SYSTEM"}
        if reason in _DRIVER_OFFERS:
            self._show_driver_offer(reason)
            return
        if reason == "usb_open_refused":
            mid = d.get("message_id", "")
            msg = (M.I1IO_DRIVE_USB_MESSAGE.get(mid)
                   or M.CATALOGUE.get(mid) or M.M_I1IO_DRIVE_USB_UNEXPECTED)
            title, body = msg.render(**_fill(msg, log=logname))
        elif reason == "i1profiler_running":
            title, body = M.M_I1IO_DRIVE_I1PROFILER_OPEN.render()
        elif reason == "table_held_by_another_program":
            title, body = M.M_I1IO_DRIVE_BUSY.render(holder=busy_holder_text(d))
        elif reason == "table_held_by_a_kernel_driver":
            title, body = M.M_I1IO_DRIVE_USB_LINUX_KERNEL_DRIVER.render(log=logname)
        else:
            title, body = M.M_I1IO_DRIVE_NOT_I1PRO2.render(seen=seen_text(d))
        self._moving_controls(False)
        self._end_btn.setVisible(False)
        self._show("open_refused", title, body, [(tr("Close"), self._close_job_then_finish)])

    def _x64_build_on_an_arm_pc(self) -> bool:
        """Whether this is an x64 ChromIQ under emulation on a Windows for ARM computer, the one
        combination that cannot drive the table (2026-11-18), as the job's own check before the
        opening read it (`Preflight.x64_on_arm64`); without that reading, asked of this process
        and machine on Windows only. The ARM64 build on an ARM PC is not this. Read only."""
        pf = getattr(self.job, "preflight_seen", None) if self.job is not None else None
        if pf is not None:
            return pf.system == "windows" and bool(getattr(pf, "x64_on_arm64", False))
        import sys
        if sys.platform != "win32":
            return False
        try:
            import core.usb_library as usb_library
            return bool(usb_library.table_drive_impossible_here())
        except Exception:      # noqa: BLE001 - cannot tell: the job's own checks decided
            return False

    def _show_driver_offer(self, reason: str) -> None:
        """4.3.46 (the owner, 2026-11-18): the table, and the i1Pro 2 in its arm, are helped to
        the driver as every instrument is. "Not now" ends as Close did; the install answer opens
        the same Instrument drivers window Preferences opens, where nothing is installed until
        the person presses its install button and allows Windows' permission prompt. Nothing
        has been sent to the table: the driver is checked before the table is opened."""
        from ui.dialogs.settings_dialog import _label_install_driver
        from workflow import measurement_messages as M
        if reason == "driver_file_missing_for_table":
            # review 446, W-S3: Windows lists the driver, its file is missing: the window will
            # show the table "driver installed" with its Reinstall button, and this says so
            msg, install = (M.M_I1IO_DRIVE_TABLE_DRIVER_FILE,
                            tr("Install the driver for the table again"))
            button = tr("Reinstall Driver for the Table")
        elif reason == "driver_not_installed_for_table":
            msg, install = (M.M_I1IO_DRIVE_TABLE_DRIVER,
                            tr("Install the driver for the table now"))
            button = tr("Install Driver for the Table")
        else:
            msg, install = (M.M_I1IO_DRIVE_I1PRO2_DRIVER,
                            tr("Install the driver for the i1Pro now"))
            button = _label_install_driver()
        title, body = msg.render(**_fill(msg, install=install, window=tr("Instrument drivers"),
                                         button=button))
        self._moving_controls(False)
        self._end_btn.setVisible(False)
        self._why_not = "driver_offer_declined"
        self._show("driver_offer", title, body,
                   [(tr("Not now"), self._close_job_then_finish),
                    (install, self._on_install_driver_pressed)])

    def _on_install_driver_pressed(self) -> None:
        """The driver offer's install answer: this window lets go (nothing was opened: the
        driver is checked before the table is), and the Measure tab then opens the Instrument
        drivers window (`finished_with("install_driver")`), where the person chooses the
        install themselves."""
        if self._busy:
            return
        self._why_not = "install_driver"
        if self.job is None or self._closed_job:
            self._finish("install_driver")
            return
        self._call(self.job.close, then=self._after_close_for_driver)

    def _after_close_for_driver(self, res) -> None:
        self._closed_job = True
        self._keep_awake(False)
        if getattr(res, "way_back", "none") not in ("none", "home_offered"):
            # never expected before the table was opened; if it ever is, the usual ending
            # says what is true about the table first, and nothing else opens
            self._after_close(res)
            return
        self._finish("install_driver")

    def _show_refusal(self, res, after=None) -> None:
        from workflow import measurement_messages as M
        detail = dict(res.detail or {})
        if self._aim_patches():
            detail["aim_target"] = "patch"
            detail.setdefault("aim_at", self._aim_at)
        why = self._reason(res.reason, detail)
        if res.reason == "measurement_not_written" and getattr(self, "_archived", False):
            why += " " + tr("Your previous measurement was moved to the run's old folder for "
                            "this Save. If this measurement ends without a Save, ChromIQ puts "
                            "it back where it was.")
        buttons = self._way_on_buttons() if after is None else None
        j = self.job
        if after is None and j is not None and j.ended is None and \
                j.way_back() == "repair_at_start":
            # 2026-11-21: "Not now" at the question that ends the aiming mode found at the start:
            # the same page, and the same homing when the person is ready
            jt = getattr(j, "_table", None)
            if getattr(jt, "f4_mixed", False):
                # last round: back to the truthful page and its two answers
                title, body = M.M_I1IO_DRIVE_STILL_AIMING.render(log=self._log_name, sent=self._what_was_sent())
                self._show("refused", title, body,
                           [(tr("End measurement"), self._on_end_pressed),
                            (tr("Try to bring the arm home"), self._on_repair)])
                return
            title, body = M.M_I1IO_DRIVE_REPAIR_AT_START.render()
            self._show("refused", title, body,
                       [(tr("End measurement"), self._on_end_pressed),
                        (tr("Bring the arm home"), self._on_repair)])
            return
        if res.reason in ("arm_not_at_rest", "person_chose_back", "arm_in_the_back_strip") \
                and after is None and j is not None and j.ended is None and \
                j.way_back() == "home_after_stop":
            # 4.3.52, THE START RULE: the arm away from its resting place, the homing not taken
            # yet ("Not now"): the same short page, and the homing from wherever the arm is
            title, body = M.M_I1IO_DRIVE_HOME_AFTER_STOP.render(
                **_fill(M.M_I1IO_DRIVE_HOME_AFTER_STOP, where=self._where(),
                        log=self._log_name))
            self._show("refused", title, body,
                       [(tr("Bring the arm home"), self._on_home_after_stop),
                        (tr("End measurement"), self._on_end_pressed)])
            return
        if res.reason in ("arm_not_at_rest", "arm_in_the_back_strip") and after is None and \
                j is not None and j.ended is None and _J_no_way_home(j.state().position_now):
            # 4.3.52: the one place ChromIQ does not bring a held arm home from (physical)
            title, body = M.M_I1IO_DRIVE_ARM_OUT_BACK.render(way=no_way_home_way())
            self._show("refused", title, body, [(tr("End measurement"), self._on_end_pressed)])
            return
        if res.reason == "arm_not_at_rest" and after is None:
            # 4.3.48: the arm found out at a START (or before a calibration): plainly what
            # ChromIQ can do, and the old way as the fallback; "Next step" would only read it again
            why += "\n\n" + self._arm_out_text()
            buttons = [b for b in buttons if b[0] != tr("Next step")] or \
                [(tr("End measurement"), self._on_end_pressed)]
        if after is None and is_alignment_refusal(res.reason):
            # 4.3.49 (the volunteer's run of 19 Nov 2026: five refused aim rounds, then the
            # stop): the page never loops silently. From the second refusal in a row it says
            # so, and End measurement is always on the page, not only in the footer
            n = int(detail.get("refusals_in_a_row") or 0)
            if n >= 2:
                why += "\n\n" + tr(
                    "The aims have not fitted {n} times in a row now. If the reason above does "
                    "not help, press End measurement: ChromIQ then tells you how to bring the "
                    "arm home, and the diagnostics file of this measurement shows us what "
                    "happened.").format(n=n)
            if not any(b[0] == tr("End measurement") for b in buttons) and self.job is not None \
                    and self.job.ended is None and self.job.phase == "open":
                buttons = list(buttons) + [(tr("End measurement"), self._on_end_pressed)]
        title, body = _refused(M, why)
        if res.reason == "creep_step_did_not_arrive" and detail.get("short_mm"):
            # 4.3.49 fix round (safety review 449, SHOULD-3): the arm did move, and met what is
            # most likely the end of its travel
            title, body = M.M_I1IO_DRIVE_FRONT_END.render(why=why)
        elif res.reason == "creep_step_outside_time_window" and detail.get("read") \
                and detail.get("target") and \
                float(detail["read"][1]) < float(detail["target"][1]) - 5:
            # 4.3.50: the arm moved, outside a step's time, and stopped short of the step's
            # target: the same headline, its own reason
            title, body = M.M_I1IO_DRIVE_FRONT_END.render(why=why)
        if after is not None:
            self._show("refused", title, body, [(tr("Close"), after)])
            return
        self._show("refused", title, body, buttons)
        if (res.detail.get("by_person") and res.reason != "person_chose_back") \
                or res.kind == STOPPED:
            self._show_note()

    def _way_on_buttons(self) -> list:
        """What may follow a refusal: carry on, the homing, the ending."""
        j = self.job
        out = []
        if j is not None and j.phase == "open" and j.ended is None and not j.only_home \
                and not j.stopped_by_person and j.state().table is not None \
                and not j.state().sending_closed:
            out.append((tr("Next step"), self._next))
        if j is not None and j.way_back() == "home_offered":
            out.append((tr("Bring the arm home"), self._on_home))
        if j is not None and j.way_back() == "repair_at_start":
            out.append((tr("Bring the arm home"), self._on_repair))
        if j is not None and j.way_back() == "home_after_stop":
            # 4.3.48: after a stop at a place check, ChromIQ's own homing, once, or the ending
            out.append((tr("Bring the arm home"), self._on_home_after_stop))
            if j.ended is None and j.phase == "open":
                out.append((tr("End measurement"), self._on_end_pressed))
        if j is None or j.ended is not None or j.phase != "open":
            out.append((tr("Close"), self._close_job))
        elif not out:
            # 4.3.47 (the volunteer's run of 18 Nov): a page with no answer at all looked like
            # a hang; the one way on (the footer's End measurement) is offered on the page too
            out.append((tr("End measurement"), self._on_end_pressed))
        return out

    def _show_stopped_by_you(self, res) -> None:
        from workflow import measurement_messages as M
        title, body = M.M_I1IO_DRIVE_STOPPED_BY_YOU.render()
        self._show("stopped_by_you", title, body, self._way_on_buttons())
        self._show_note()

    def _on_stopped(self, res) -> None:
        """The table part has ended (nothing more is sent): the way back, then the ending."""
        from workflow import measurement_messages as M
        wb = res.way_back
        where = self._where()
        msgs = {"switch_off_pending": M.M_I1IO_DRIVE_SWITCH_OFF,
                "switch_off_unfinished": M.M_I1IO_DRIVE_SWITCH_OFF,
                "link_lost_replug": M.M_I1IO_DRIVE_LINK_LOST,
                "link_lost_switch_off_first": M.M_I1IO_DRIVE_LINK_LOST_SWITCH_OFF,
                "cold_not_started": M.M_I1IO_DRIVE_COLD,
                "cold_way_out": M.M_I1IO_DRIVE_COLD_WAY_OUT,
                "home_offered": M.M_I1IO_DRIVE_HOME_OFFERED,
                "home_after_stop": M.M_I1IO_DRIVE_HOME_AFTER_STOP}
        msg = msgs.get(wb)
        self._says_switch_off = wb in SWITCH_OFF_WAYS
        j_failed = self.job is not None and getattr(self.job, "start_homing_failed", False) \
            and self.job.ended is None
        if (getattr(res, "step", "") == "home_after_stop" or j_failed) \
                and wb not in SWITCH_OFF_WAYS \
                and not str(wb).startswith("link_lost") and res.reason not in (
                    "stopped_by_person", "cancelled_by_person", "person_chose_back"):
            # 4.3.51, the owner's decision of 2026-11-20: ONE page when the homing at a START
            # did not bring the arm home: the power switch first, i1Profiler only as a further
            # option, with its version limit (a move that may still wait keeps its switch-off
            # page above everything)
            why = {"table_answered_a_status": tr(
                       "The table answered the homing with an error code instead of reporting "
                       "it finished."),
                   "table_refused_a_line": tr("The table refused the homing command.")}.get(
                res.reason) or self._reason(res.reason, res.detail)
            title, body = M.M_I1IO_DRIVE_HOME_TRY_FAILED.render(
                why=why, where=where,
                way=M.M_I1IO_DRIVE_ARM_WAY_OUT.render()[1], log=self._log_name)
            self._show("stopped", title, body, self._way_on_buttons())
            self._after_stop_controls()
            self._show_note()
            return
        jb = self.job
        if wb == "end_then_start_again" and jb is not None and jb.ended is None and \
                jb.phase == "open" and jb.state().arm_free is False and \
                _J_no_way_home(jb.state().position_now):
            # 4.3.52: the one place ChromIQ does not bring a held arm home from (physical)
            title, body = M.M_I1IO_DRIVE_ARM_OUT_BACK.render(way=no_way_home_way())
            self._show("stopped", title, body, self._way_on_buttons())
            self._after_stop_controls()
            self._show_note()
            return
        front = self._front_stop_page(res)
        if front is not None:
            # 4.3.50 (safety review 449, SHOULD-2): the table part ended inside one of the
            # careful 5 mm steps towards the front: its own page, never the generic one
            title, body = front
            self._says_switch_off = True
            self._show("stopped", title, body, self._way_on_buttons())
            self._after_stop_controls()
            self._show_note()
            return
        j0 = self.job
        if j0 is not None and j0.ended is not None and res.reason == "arm_moved_before_homing":
            # 4.3.50 (table re-review, MUST-A): the homing of the ending found the held arm
            # moved (after "Not now" the person reached the sheet): nothing was sent, the
            # readings are as the ending left them; the done page after Close gives the way on
            title, body = M.M_I1IO_DRIVE_HOME_ARM_MOVED.render(what=self._ended_what(),
                                                               log=self._log_name)
            self._show("stopped", title, body, self._way_on_buttons())
            self._after_stop_controls()
            self._show_note()
            return
        opening = getattr(res, "step", "") == "open" and (
            self.job is None or self.job.accepted_in_this_session() == 0)
        d = getattr(res, "detail", None) or {}
        jt = getattr(self.job, "_table", None) if self.job is not None else None
        if msg is None and res.reason in ("mode_flag_unexpected", "person_chose_back") and \
                getattr(jt, "f4_mixed", False) and self.job.way_back() == "repair_at_start":
            # last round (the coordinator, under the owner's rule): the four mode answers
            # differed (at the opening or after the start-up): the truthful page, End first,
            # and the repair offered as the person's own choice (it asks hands away first)
            title, body = M.M_I1IO_DRIVE_STILL_AIMING.render(log=self._log_name, sent=self._what_was_sent())
            self._show("stopped", title, body,
                       [(tr("End measurement"), self._on_end_pressed),
                        (tr("Try to bring the arm home"), self._on_repair)])
            self._after_stop_controls()
            self._show_note()
            return
        if msg is None and opening and res.reason == "mode_flag_unexpected" and d.get(
                "at_opening"):
            # 2026-11-21: at the opening this means the state answer (a0) and the mode answers
            # (f4) disagree: a table left in its aiming mode is put right at START instead
            # 4.3.50 fix round (MUST-1): the table is still in its aiming mode at a START (most
            # likely an earlier measurement ended with the arm out): its own page, with its
            # real cause and what to do, and no readings that do not exist
            title, body = M.M_I1IO_DRIVE_STILL_AIMING.render(log=self._log_name, sent=self._what_was_sent())
        elif msg is None and wb == "none" and res.reason in ("stopped_by_person",
                                                             "cancelled_by_person"):
            title, body = _refused(M, self._reason(res.reason))
        elif msg is None and opening:
            # 4.3.50 fix round (MUST-1): a stop at the opening read nothing: no "your readings
            # so far are kept, and you can still save them"
            title, body = M.M_I1IO_DRIVE_STOPPED_AT_OPENING.render(log=self._log_name)
            body = self._reason(res.reason, res.detail) + "\n\n" + body
        else:
            j = self.job
            if msg is None and wb == "end_then_start_again" and j is not None \
                    and j.ended is None and j.phase == "open":
                # 4.3.47: the job still holds the USB connection until End measurement, so the
                # way back says that first; the free arm and the readings as they are
                msg = M.M_I1IO_DRIVE_STOPPED_END_FIRST
            msg = msg or M.M_I1IO_DRIVE_STOPPED
            free_arm = ("\n\n" + M.M_I1IO_DRIVE_FREE_LEFT.render()[1]
                        if msg is M.M_I1IO_DRIVE_STOPPED_END_FIRST and self._arm_left_free()
                        else "")
            msg, out = self._not_all_kept(msg)
            title, body = msg.render(**_fill(msg, where=where, log=self._log_name,
                                             free_arm=free_arm, **out,
                                             instead=tr("press End measurement, then")))
            if msg is M.M_I1IO_DRIVE_STOPPED_END_FIRST:
                body += self._stopped_extras()
            elif msg in self._no_word_of_readings():
                body += self._readings_now()
            if wb in SWITCH_OFF_WAYS:
                # review 14, M-1: "Switch the table off now" first, then why
                why = self._reason(res.reason, res.detail)
                if wb not in ("switch_off_pending", "switch_off_unfinished") \
                        or why != no_sentence_of_its_own():
                    # 4.3.122: "could not do this step" says nothing beside "Switch it off now"
                    body = body + "\n\n" + why
                why_off = getattr(j, "row_trial_why", None)
                if why_off == "rows_trial_lamp":
                    # 4.3.122: the whole row was a try with a first i1Pro
                    body += "\n\n" + tr(
                        "This was a whole row with an i1Pro of the first generation. Its lamp "
                        "was lit, but it did not start the arm. The next time you press START "
                        "MEASUREMENT, ChromIQ reads patch by patch, unless you then press “Try "
                        "whole rows again”.")
                elif why_off == "rows_trial_twice":
                    body += "\n\n" + tr(
                        "This was a whole row with an i1Pro of the first generation, and not the "
                        "first one that did not end as expected. ChromIQ cannot tell whether the "
                        "reason was the connection, the table or the instrument. The next "
                        "time you press START MEASUREMENT, ChromIQ reads patch by patch, unless "
                        "you then press “Try whole rows again”.")
                elif why_off == "rows_trial_odd":
                    body += "\n\n" + tr(
                        "This was a whole row with an i1Pro of the first generation. The next "
                        "time you press START MEASUREMENT, ChromIQ tries whole rows again, one "
                        "step at a time. If you "
                        "would rather not, tick “Patch-by-patch mode (-p)” before you press "
                        "START MEASUREMENT.")
                if why_off in ("rows_trial_lamp", "rows_trial_odd", "rows_trial_twice") \
                        and not j.rows_worked:
                    body += " " + tr("On this computer, no whole row with it has worked yet.")
            elif wb == "home_after_stop":
                # 4.3.52: the page itself says where the arm is and what ChromIQ can do (short)
                pass
            else:
                why = self._reason(res.reason, res.detail)
                if wb == "end_then_start_again" and j is not None and j.phase == "open":
                    # 4.3.48: why ChromIQ does not bring the arm home itself this time
                    why += " " + tr("ChromIQ brings the arm home itself only after a stop at "
                                    "which the table answered every line as recorded, the "
                                    "motors hold the arm, and the arm was not found away from where a "
                                    "movement of the table should have taken it. This stop is "
                                    "not one of those, so please use the way below.")
                body = why + "\n\n" + body
            if getattr(res, "step", "") == "home_after_stop":
                body = tr("ChromIQ could not bring the arm home.") + " " + body
        self._show("stopped", title, body, self._way_on_buttons())
        self._after_stop_controls()
        self._show_note()

    def _front_stop_page(self, res) -> "tuple[str, str] | None":
        """4.3.50 (safety review 449, SHOULD-2; re-review S-4): the page after the table
        answered one of the creep's 5 mm steps towards the front with a status, refused it, or
        did not answer it. What happened, that nothing more is sent, where the arm is as far as
        known, and the honest way on: ChromIQ's own homing only where the reviewed rules allow
        it (never after such an answer: the table's state is not known), so the power switch,
        then i1Profiler once. None for any other result."""
        from workflow import measurement_messages as M
        d = getattr(res, "detail", None) or {}
        rid = d.get("creep_stop")
        if getattr(res, "step", "") != "creep" or rid not in FRONT_STOP_IDS \
                or rid != getattr(res, "reason", ""):
            return None
        what = front_stop_what(rid, d.get("beyond_known_front", True) is not False)
        way = self._front_stop_way(rid, ending=False)
        before, target = d.get("creep_from"), d.get("creep_to")
        title, body = M.M_I1IO_DRIVE_FRONT_STOPPED.render(
            what=what, before=_xy_text(before), target=_xy_text(target), way=way,
            back_mm=d.get("back_mm") or 1, log=self._log_name)
        return title, body

    def _front_stop_way(self, rid: str, ending: bool) -> str:
        """The numbered way on after a creep stop: the power switch first (at once when the
        step was never reported finished, else when the motor keeps running), End measurement
        while the measurement is open, then the table off for ten seconds, then i1Profiler once.
        *ending*: shown after the measurement has ended (no End measurement step)."""
        lines = []
        if rid == "table_did_not_answer":
            lines.append(tr("Switch the table off now with its power switch. Please do not "
                            "unplug its USB cable instead: that does not switch the table off, "
                            "so a move that is waiting would still be waiting."))
        else:
            lines.append(tr("If you hear the motor keep running, switch the table off at its "
                            "power switch at once."))
        lost = [] if ending else self._rows_out_list()
        out = self._rows_named(lost) if lost else ""
        if out and self._none_kept():
            lines.append(tr("Press “End measurement”. None of the readings from this session can be "
                            "kept. Please read this row again later: {rows}.").format(rows=out)
                         if len(lost) == 1 else tr("Press End measurement. None of the readings from this session can be "
                            "kept. Please read these rows again later: {rows}.").format(rows=out))
        elif out:
            lines.append(tr("Press “End measurement”. ChromIQ then asks whether to save your "
                            "readings. Those of this row are not kept: {rows}.").format(rows=out)
                         if len(lost) == 1 else
                         tr("Press End measurement. ChromIQ then asks whether to save your "
                            "readings. Those of these rows are not kept: {rows}.").format(rows=out))
        elif not ending:
            lines.append(tr("Press End measurement. Your readings so far are kept, and ChromIQ "
                            "asks whether to save them."))
        if rid == "table_did_not_answer":
            lines.append(tr("Leave the table off for ten seconds, then switch it on again."))
        else:
            lines.append(tr("Switch the table off with its power switch, leave it off for ten "
                            "seconds and switch it on again."))
        # 4.3.50 (table re-review, SHOULD-2): no recording shows i1Profiler's homing from the
        # front of the table, so the page says "should", and to stay beside the table
        # 2026-11-21: the way on stays inside ChromIQ: the table's start-up after the power switch
        # brings the arm home (the table owner's recording N4 of 21 Nov 2026), and a table still
        # in its aiming mode is put right at the START
        lines.append(tr("Then stay beside the table, with its power switch in reach, and press "
                        "START MEASUREMENT. The table's start-up brings the arm home, and ChromIQ "
                        "ends the table's aiming mode if it is still on."))
        out = tr("What to do now:") + "\n" + "\n".join(
            f"{k}. {ln}" for k, ln in enumerate(lines, 1))
        out += "\n\n" + tr(
            "ChromIQ does not bring the arm home itself this time. It does that only after a "
            "stop at which the table answered every command in the same way as in the recordings, "
            "and here the table's "
            "state is not known.")
        return out

    def _arm_left_free(self) -> bool:
        j = self.job
        st = j.state() if j is not None else None
        return bool(st is not None and st.arm_free is True and not st.at_rest)

    def _stopped_extras(self) -> str:
        """4.3.47: after M-I1IO-DRIVE-STOPPED-END-FIRST, what happens to the readings (the free
        arm, M-I1IO-DRIVE-FREE-LEFT, now stands inside it, before the steps: SHOULD-1)."""
        out = ""
        n = self.job.accepted_in_this_session() if self.job is not None else 0
        lost = self._rows_out_list()
        rows = self._rows_named(lost) if lost else ""
        if rows and not self._none_kept():
            out += "\n\n" + (
                tr("Your readings so far are kept, except those of this row: {rows}. When you press "
                   "“End measurement”, ChromIQ asks whether to save the others.") if len(lost) == 1
                else tr("Your readings so far are kept, except those of these rows: {rows}. "
                        "When you press End measurement, ChromIQ asks whether to save the "
                        "others.")).format(rows=rows)
        elif rows:
            pass                    # (the page names these rows, and nothing else was read)
        elif n:
            out += "\n\n" + tr("Your readings so far are kept: when you press End measurement, "
                                "ChromIQ asks whether to save them.")
        else:
            out += "\n\n" + tr("Nothing was measured yet, so there is nothing to save.")
        return out

    def _readings_now(self) -> str:
        """4.3.122: after M-I1IO-DRIVE-SWITCH-OFF, what is true of the readings: safe, and asked
        about at the end, only while the measurement is open and Save would write some; nothing
        once it has ended (the last page says what became of them)."""
        j = self.job
        if j is None or j.ended is not None or j.phase != "open":
            return ""
        try:
            if j.readings_to_save():
                from workflow import measurement_messages as M
                return "\n\n" + M.M_I1IO_DRIVE_READINGS_SAFE.render()[1]
            if j.accepted_in_this_session():
                return ""             # read, but never saved by the reader: no promise
        except Exception:      # noqa: BLE001 - a sentence, never the page
            log.debug("i1iO table: the readings to save were not counted", exc_info=True)
            return ""
        return "\n\n" + tr("Nothing was measured yet, so there is nothing to save.")

    def _no_readings_to_keep(self) -> bool:
        """4.3.124: nothing was read in this measurement, or it was saved or discarded already."""
        j = self.job
        try:
            return j is None or j.ended is not None or not (
                j.accepted_in_this_session() or j.readings_to_save())
        except Exception:      # noqa: BLE001 - a sentence, never the page
            log.debug("i1iO table: the readings were not counted", exc_info=True)
            return False

    def _after_stop_controls(self) -> None:
        j = self.job
        can_move = (j is not None and j.state().table is not None
                    and not j.state().sending_closed)
        self._moving_controls(can_move)
        if not can_move:
            self._notice_after_the_table_part()

    def _notice_after_the_table_part(self) -> None:
        """4.3.123: "asks every question again ... also before the arm moves" stood on after a lost
        connection, when nothing is asked before a movement and nothing moves any more. But
        "ChromIQ sends nothing more" is not "nothing moves": a move the table holds may still run,
        unasked (the line then says so, instead of promising a question), and after a stop at a
        place check ChromIQ still offers to bring the arm home, and asks first. So the line goes
        only where the way back says that nothing waits; in every other case it stays."""
        j = self.job
        if self._switch_off_needed():
            if getattr(j, "turned_guided", None):
                self._tell(self._switch_off_first(), tr("Switch the table off now"))
        elif j is None or j.way_back() in ("none", "link_lost_replug", "cold_not_started"):
            self.notice.emit("")

    def _where(self) -> str:
        j = self.job
        st = j.state() if j is not None else None
        p = (st.position_now or st.last_read) if st is not None else None
        if p is None:
            return tr("no position")
        return tr("X {x}, Y {y} (in tenths of a millimetre)").format(x=int(p[0]), y=int(p[1]))

    def _say_below(self, text: str) -> None:
        """The status line of a page that is open already: a longer line takes its room from the
        pop-up's height, never from the text above the buttons (walkthrough of 4.3.119, fault 7)."""
        self._status.setText(text)
        if self._popups:
            QTimer.singleShot(0, self._refit_popup)

    def _on_stop(self) -> None:
        self._alarm_stop("button")
        if self.job is None:
            return
        self.job.stop_at_next_pause()
        self._aim_token = None              # round B: Stop cancels the button's wait too
        self._troubled = True
        self._say_below(tr("Stop pressed: ChromIQ stops before the next move. A move that "
                           "has started finishes first."))
        # the report question (asking mode) stays: the stop acts at the next move, after it
        if not self._busy and getattr(self, "_page_id", "") in ("next_page",):
            # no step runs or waits: the stop takes effect here, once (final fix round: Carry
            # on showed "Stopped" a second time); the next movement asks GO first
            self.job.stop_honoured_between_steps()
            self._show_stopped_by_you(None)

    def _on_problem(self) -> None:
        from workflow import measurement_messages as M
        if self._popups and self._busy:
            # condition 3 (quiet mode): no pop-up while anything can move. The table stops
            # before its next move (a move that has started finishes), then the problem window
            # opens (_on_done)
            if self.job is not None:
                self.job.stop_at_next_pause()
                self._problem_by_stop = True
            self._aim_token = None
            self._troubled = True
            self._problem_wanted = True
            self._say(tr("Report a problem: ChromIQ stops the table before its next move (a "
                         "move that has started finishes first) and then asks what is wrong."))
            return
        title, body = M.M_I1IO_DRIVE_PROBLEM.render()
        if self._no_readings_to_keep():
            # 4.3.124: the page promises nothing about readings there are none of
            title, body = M.M_I1IO_DRIVE_PROBLEM_NO_READINGS.render()
            body += self._readings_now()
        unsure = self._unsure_now(asked=True)
        if unsure:
            # 4.3.120: both answers end the reading on these aims
            title, body = (M.M_I1IO_DRIVE_PROBLEM_NONE_KEPT if self._none_kept()
                           else M.M_I1IO_DRIVE_PROBLEM_UNSURE).render(
                               rows=self._unsure_named(unsure), count=len(unsure["rows"]))
            if unsure["can_keep"] or getattr(self, "_page_id", "") in ("row_failed",
                                                                        "row_failed_strip"):
                body += "\n\n" + (
                    tr("“Cancel” takes you back. The readings of this row can still be kept there.")
                    if len(unsure["rows"]) == 1 else
                    tr("“Cancel” takes you back. The readings of "
                       "these rows can still be kept there."))
        self._problem_back = getattr(self, "_page_id", "")
        self._aim_token = None              # round B: no press is taken while this is open
        self._troubled = True
        self._show("problem", title, body,
                   [(tr("Cancel"), self._problem_cancel),
                    (tr("Send nothing more"), self._problem_stop_now),
                    (tr("Something looks or sounds wrong"), self._problem_wrong)])
        # the note field with the report (the owner: "it opens the problem window with the
        # note field"); its text says the person can tell us in their own words
        self._show_note()
        if self._popups:
            QTimer.singleShot(0, self._refit_popup)

    def _problem_cancel(self) -> None:
        # nothing reported: the page that was shown comes back with the job's last result
        deferred, self._deferred = getattr(self, "_deferred", None), None
        if getattr(self, "_problem_by_stop", False):
            # quiet mode: the stop that made room for the problem window is not a Stop of the
            # person's: honoured here when no step waits (the next movement asks GO first,
            # the problem page's answer made it due)
            self._problem_by_stop = False
            if self.job is not None:
                self.job.stop_honoured_between_steps()
        if deferred is not None:
            then, res = deferred
            then(res)
            return
        if self._busy:
            self._page_id = "working"
            self._show_working(tr("The step goes on"))
            return
        if self._last is not None:
            self._on_result(self._last)

    def _problem_stop_now(self) -> None:
        self._deferred = None                 # a question it held is closed by the report
        res = self.job.report_problem("stop now")
        self._refresh_state()
        self._reported_while_busy()
        self._show_note()
        if not self._busy:
            self._on_stopped(res)

    def _problem_wrong(self) -> None:
        self._deferred = None                 # a question it held is closed by the report
        self.job.report_problem("something looked or sounded wrong")
        self._refresh_state()
        self._reported_while_busy()
        self._show_note()
        if not self._busy:
            self._show_after_problem()

    def _reported_while_busy(self) -> None:
        """The report is in while a step runs: the problem page gives way, and the step's
        result is shown when it comes (the step finishes its move first)."""
        if self._busy:
            self._page_id = "problem_reported"
            self._show_working(tr("Your report is in. The move that has started finishes "
                                  "first; then nothing more moves except bringing the arm "
                                  "home."))

    def _show_after_problem(self) -> None:
        """What follows a reported problem, from the job's TRUE state (review 14, M-1): a move
        that may still wait says "Switch the table off now" first and keeps the switch-off line
        and Stop; an arm ChromIQ can bring home is offered the homing; "at its resting place"
        only when the table reported it there; else where the arm last reported, with the
        switch-off line and Stop kept."""
        from workflow import measurement_messages as M
        j = self.job
        wb = j.way_back()
        if self._switch_off_needed():
            msg = {"link_lost_switch_off_first": M.M_I1IO_DRIVE_LINK_LOST_SWITCH_OFF,
                   "cold_way_out": M.M_I1IO_DRIVE_COLD_WAY_OUT}.get(wb, M.M_I1IO_DRIVE_SWITCH_OFF)
            msg, out = self._not_all_kept(msg)
            title, body = msg.render(**_fill(msg, where=self._where(), log=self._log_name,
                                             **out))
            if msg in self._no_word_of_readings():
                body += self._readings_now()
            self._says_switch_off = True
            self._show("after_problem", title, body, self._way_on_buttons())
            self._after_stop_controls()
            return
        if wb == "home_offered" and j.ended is None:
            title, body = M.M_I1IO_DRIVE_HOME_OFFERED.render(where=self._where())
            self._show("after_problem", title, body, self._way_on_buttons())
            return
        if self._arm_at_rest():
            title, body = M.M_I1IO_DRIVE_AFTER_PROBLEM.render()
            self._show("after_problem", title, body, self._way_on_buttons())
            self._moving_controls(False)       # nothing can move any more
            return
        title, body = M.M_I1IO_DRIVE_AFTER_PROBLEM_OUT.render(where=self._where())
        self._show("after_problem", title, body, self._way_on_buttons())
        # the arm stands out over the bed and ChromIQ cannot bring it home: the switch-off line
        # and Stop stay while the table is open
        self._moving_controls(j.phase == "open" and not self._closed_job)

    def _show_note(self) -> None:
        self._note_sticky = True
        self._note_box.setVisible(True)

    def _on_save_note(self) -> None:
        text = self._note_edit.toPlainText()
        if self.job is not None and text.strip():
            self.job.add_note(text)
            self._note_edit.setPlainText("")
            self._say_below(tr("Your note was saved in the diagnostics file of this "
                               "measurement."))

    def _on_home(self) -> None:
        self._call(self.job.home, status=tr("Bringing the arm home..."))

    def _on_the_homing_page(self) -> bool:
        """The page that asks the homing of the ending is on screen and waits for its answer."""
        return (getattr(self, "_page_id", "") == "home_at_end" and not self._busy
                and self.job is not None and self.job.phase == "open" and not self._closed_job)

    def _home_not_now(self) -> None:
        """4.3.50 fix round (MUST-1): "Not now" on the homing of the ending. Nothing is sent and
        the job's hands-off question stays open: this page says what that means and keeps
        "Bring the arm home, my hands are away" (the same answer to the same question); Close
        answers it "back" and ends the connection to the table."""
        from workflow import measurement_messages as M
        j = self.job
        if j is not None:
            try:
                j.diag.log("ANSWER", "home_at_end -> not now (nothing is sent; the homing's "
                                     "question stays open while the window is open)")
            except Exception:      # noqa: BLE001 - never in the way of the button
                log.exception("i1iO table: the answer could not be noted")
        title, body = M.M_I1IO_DRIVE_HOME_NOT_NOW.render()
        self._pending_kind = "go"
        self._show("home_not_now", title, body,
                   [(tr("Close"), self._answer_slot("back")),
                    (tr("Bring the arm home, my hands are away"), self._answer_slot("yes"))])
        self._status.setText(tr("ChromIQ waits for your answer. Nothing moves until you "
                                "answer."))

    # ---- 4.3.48: the homing after a stop, and the arm found out at a START ------------------
    def _what_was_sent(self) -> str:
        """Last fixes (review): the true sentence for M-I1IO-DRIVE-STILL-AIMING's {sent}: nothing
        moved when the answers differed at the opening; after the start-up the arm has moved."""
        jt = getattr(self.job, "_table", None) if self.job is not None else None
        if jt is not None and getattr(jt, "start_up_sent", False):
            return tr("The start-up has run, so the arm may have moved. Since then ChromIQ has "
                      "sent nothing that could move it. Nothing was read.")
        return tr("It has sent nothing that could move the arm. Nothing was read.")

    def _on_repair(self) -> None:
        if self.job is None or self._busy:
            return
        self._call(self.job.repair_at_start, status=tr("Bringing the arm home..."))

    def _on_home_after_stop(self) -> None:
        if self.job is None or self._busy:
            return
        self._call(self.job.home_after_stop, status=tr("Bringing the arm home..."))

    def _show_home_after_stop_done(self) -> None:
        from workflow import measurement_messages as M
        j = self.job
        if j is not None and j.ended is None and j.phase == "open" and \
                not j.state().sending_closed:
            # 4.3.51: the START rule's homing ran with the sending open: the measurement goes on
            title, body = M.M_I1IO_DRIVE_HOME_AT_START_DONE.render()
            self._show("home_after_stop_done", title, body, [(tr("Go on"), self._next)])
            return
        if j is not None and j.ended is not None:
            nxt, buttons = tr("Press Close to finish."), [(tr("Close"), self._close_job)]
        else:
            nxt = tr("Press End measurement to keep or discard what was read. Afterwards you "
                     "can start again with START MEASUREMENT.")
            buttons = [(tr("End measurement"), self._on_end_pressed)]
        title, body = M.M_I1IO_DRIVE_HOME_AFTER_STOP_DONE.render(next=nxt)
        self._show("home_after_stop_done", title, body, buttons)
        self._moving_controls(False)

    def _arm_out_text(self) -> str:
        """The arm found away from its resting place at a START: what ChromIQ can do (2026-11-21:
        never i1Profiler; the next START brings it home)."""
        j = self.job
        if j is not None and j.way_back() == "home_offered":
            return tr("It last reported {where}. ChromIQ can bring it home now: press Bring the "
                      "arm home. ChromIQ first asks you to take your hands away from the table "
                      "and the arm, then sends it home and checks that it arrived. After that the "
                      "measurement goes on as usual. If you would rather not now, press End "
                      "measurement: the next START MEASUREMENT brings the arm home first.").format(
                where=self._where())
        return tr("It last reported {where}. ChromIQ cannot bring it home in this measurement, "
                  "so it moves nothing now. Please press End measurement, then START "
                  "MEASUREMENT: ChromIQ asks you to take your hands away and brings the arm home "
                  "first. If the table does not answer then, switch it off at its power switch, "
                  "wait ten seconds, switch it on and press START MEASUREMENT again: its start-up "
                  "brings the arm home.").format(where=self._where())

    # ---- endings --------------------------------------------------------------------------
    def _on_end_pressed(self) -> None:
        self._alarm_stop("button")
        if self.job is None or self._busy:
            return
        case = getattr(self.job, "start_case", None)
        if case and case.get("offered") == "homing_at_start" and not case.get(
                "answer_to_offer") and self.job._nothing_moved_yet():
            # 4.3.51: the START case's answer, for the logs (nothing is sent for it)
            self.job._start_case_answer("end measurement")
            _applog_table_start_case(self)
        if self._on_the_homing_page():
            # item 74, P2: the homing of the ending is asked: End measurement (and the X, Esc) is
            # its "Not now", whose page says what that means; only its Close lets go of the table
            self._home_not_now()
            return
        if self.job.ended is not None:
            self._close_job()
            return
        if self.job.phase == "new":
            self._finish_not_started()
            return
        if isinstance(self._last, object) and getattr(self._last, "kind", "") == NEEDS \
                and self._pending_kind != "end_of_session":
            self._end_after = True
            self.answer(WITHDRAW.get(self._pending_kind, "stop"))
            return
        # item 74, P1: the ending is asked NOW; a wish for it kept from an earlier press (the report
        # about the last step came in between) is fulfilled by it. Left standing, it was taken up
        # only after the ending, which then let go of the table without offering the homing
        self._end_after = False
        self._call(self.job.end)

    def _ask_end(self, res) -> None:
        from workflow import measurement_messages as M
        doubts = self.job.rows_kept_in_doubt()
        save, self._save_at_ending = getattr(self, "_save_at_ending", False), False
        if save and not doubts:
            # review 14, M-2: "Save what was read and end" was pressed: that IS the answer
            # (4.3.121: not while a page is in doubt, which only this question says)
            self._pending_kind = "end_of_session"
            self.answer("save")
            return
        st = res.detail.get("end_state", {})
        n = int(st.get("read_in_this_session") or 0)
        if getattr(self, "_adopted_any", False) and "read" in st:
            total = int(st["read"]) - int((st.get("unsure") or {}).get("readings") or 0)
            read_line = (tr("This measurement holds 1 patch, together with the readings of "
                            "the earlier session you chose to complete.") if total == 1 else
                         tr("This measurement holds {n} patches, together with the readings "
                            "of the earlier session you chose to complete.").format(n=total))
        else:
            if "read" in st:
                # distinct patches (a row read again is counted once), as the file will hold
                n = min(n, int(st["read"])) if n else int(st["read"])
            read_line = (tr("You have read 1 patch in this session.") if n == 1
                         else tr("You have read {n} patches in this session.").format(n=n))
        # review 10, S-6: the table's own variant of M-END's choices (§M-PROPOSED): no
        # "window" to close, and no em dash
        # what Keep measuring does depends on the aims: never both wordings on one page
        void = getattr(self.job, "aims_void", False)
        # 4.3.120: started again with a list of strips to refine, the table reads all of it
        unsure = st.get("unsure")
        over = self._nothing_more_can_be_sent()
        choices = (
            (M.M_I1IO_DRIVE_END_CHOICES_LIST_OVER if self._reads_a_list()
             else M.M_I1IO_DRIVE_END_CHOICES_OVER) if over
            else (M.M_I1IO_DRIVE_END_CHOICES_LIST_AIM_AGAIN if void
             else M.M_I1IO_DRIVE_END_CHOICES_LIST) if self._reads_a_list()
            else M.M_I1IO_DRIVE_END_CHOICES_AIM_AGAIN if void
            else M.M_I1IO_DRIVE_END_CHOICES).render()[1]
        if unsure and not getattr(self, "_adopted_any", False):
            # 4.3.120: how many of them Save writes, in place of "they are not in your file yet";
            # which rows it leaves out, and what keeps them, is said first
            m = int(unsure["others"])
            n = m + int(unsure["readings"])
            read_line = (tr("You have read 1 patch in this session.") if n == 1
                         else tr("You have read {n} patches in this session.").format(n=n))
            read_line += " " + (tr("If you save now, nothing is written.") if m == 0 else
                                tr("If you save now, 1 of them is written.") if m == 1 else
                                tr("If you save now, {m} of them are written.").format(m=m))
            choices = "\n\n" + choices.split("\n\n", 1)[1]
        body = read_line + ("" if choices.startswith("\n") else " ") + choices
        # the person ended because the sheet looked wrong: rows read before that and never
        # judged stay (nothing is deleted without the person), and are named here, first
        try:
            rows = self.job.rows_not_judged()
        except Exception:      # noqa: BLE001 - a sentence, never the ending
            log.debug("i1iO table: the rows not judged were not listed", exc_info=True)
            rows = []
        # 4.3.120: rows Save leaves out, and rows left out already
        lost = "\n\n".join(t for t in (self._rows_unsure_text(ending=True),
                                        self._not_kept_text()) if t)
        if lost:
            body = lost + "\n\n" + body
        # 4.3.121: Save would put rows in doubt in the place of earlier readings
        replaces = self._had_readings([{"page": m["page"], "row": r}
                                       for m in doubts for r in m["rows"]])
        if replaces:
            body = M.M_I1IO_DRIVE_ROWS_BESIDE_EARLIER.render()[1] + "\n\n" + body
        for m in reversed(doubts):
            # 4.3.121: a honeycomb that looked read beside its place again after new aims
            body = M.M_I1IO_DRIVE_ROWS_BESIDE_TWICE.render(
                row=self._row_on_the_sheet(m["page"], m["row"]))[1] + "\n\n" + body
        text = rows_not_judged_text(rows, len((self._sheet or {}).get("pages") or ()),
                                    in_pieces(self._sheet), self._row_label)
        if text:
            body = text + "\n\n" + body
            from core.app_log import line
            line("table rows not judged before the question", rows=len(rows),
                 what="; ".join(f"page {r['page']} strip {r['strip']}: {r['read']} read, "
                                f"{r['why'] or 'not judged'}" for r in rows),
                 _level=logging.WARNING)
        if self._chosen is not None:
            # ONLY THESE STRIPS (DESIGN.md v2 §4): the strips no page check judged, named here
            unchecked = self._strips_unchecked_text(st.get("read_without_the_page_check"))
            if unchecked:
                body = unchecked + "\n\n" + body
        if over:
            body += "\n\n" + (M.M_I1IO_DRIVE_END_ONLY_HOME if self._only_the_way_home_is_left()
                              else M.M_I1IO_DRIVE_END_OVER).render()[1]
        elif not self._switch_off_needed():
            # (review 14, M-1: while a move may still wait, the switch-off line is first and
            # nothing here says ChromIQ brings the arm home)
            body += "\n\n" + M.M_I1IO_DRIVE_END.render()[1]
        self._ending_open = True
        self._pending_kind = "end_of_session"
        self._show("end_of_session", tr("Keep what you have measured so far?"), body,
                   [(choice_label("end_of_session", "save"), self._answer_slot("save")),
                    (choice_label("end_of_session", "discard"), self._answer_slot("discard"))]
                   + ([] if over else [(choice_label("end_of_session", "keep measuring"),
                                        self._answer_slot("keep measuring"))]),
                   # 4.3.120: while rows can still be kept, the answer that keeps them; 4.3.121:
                   # none is filled (and Return presses none) where Save replaces earlier readings
                   main=choice_label("end_of_session", "keep measuring") if unsure
                   and unsure["can_keep"] else "" if replaces
                   else choice_label("end_of_session", "save"))

    def _nothing_more_can_be_sent(self) -> bool:
        """4.3.122: this sitting is over for the table, so nothing can be read on in it: its
        connection was lost, "Send nothing more", a move that may still wait; or only the way
        home is left (a reported problem, a careful step that did not arrive: ``only_home``,
        which nothing takes back). False while ChromIQ may still bring the arm home itself after
        a stop: the sitting goes on after that. False also with the instrument out of the arm
        (a calibration on its own tile that failed): the next step makes that calibration again
        and asks for the instrument back in the arm, and the reading goes on."""
        j = self.job
        try:
            return j is not None and j.phase == "open" and (bool(j.only_home) or (
                j._sending_ready() is not None
                and j.way_back() not in ("home_after_stop", "repair_at_start")))
        except Exception:      # noqa: BLE001 - offered then, as before
            log.debug("i1iO table: whether the sitting can go on is not known", exc_info=True)
            return False

    def _only_the_way_home_is_left(self) -> bool:
        """Nothing more is read, but ChromIQ may still bring the arm home (after the ending, or on
        a page before it). False where nothing at all is sent any more."""
        j = self.job
        return bool(j.only_home) and not self._switch_off_needed() and (
            j._sending_ready() is None or j.way_back() == "home_after_stop")

    def _rows_unsure_text(self, ending: bool = False, home: bool = False) -> str:
        """4.3.120: which rows are saved only when a refused row is read after all, before they
        can be lost; "" without any. *ending*: on the question at the ending; *home*: the way
        home is asked, which takes that chance."""
        u = self._unsure_now(asked=home)
        if not u:
            return ""
        from workflow import measurement_messages as M
        msg = (M.M_I1IO_DRIVE_ROWS_UNSURE_LOST if not u["can_keep"]
               else M.M_I1IO_DRIVE_ROWS_UNSURE_HOME if home
               else M.M_I1IO_DRIVE_ROWS_UNSURE_END if ending else M.M_I1IO_DRIVE_ROWS_UNSURE)
        if len(u["refused"]) > 1:
            msg = M.I1IO_SEVERAL_REFUSED[msg.id]
        return msg.render(**_fill(msg, row=rows_named(
            [{"page": 1, "row": r} for r in u["refused"]], 1, in_pieces(self._sheet),
            self._labels_of(u["page"])), rows=self._unsure_named(u), count=len(u["rows"])))[1]

    def _unsure_failed_text(self, d: dict) -> str:
        """What "End this step" at the refused row's page (*d*, its question) does not keep."""
        from workflow import measurement_messages as M
        rows = [{"page": d["page"], "row": r} for r in d.get("unsure_rows") or ()]
        return "" if not rows else one_of(M.M_I1IO_DRIVE_ROWS_UNSURE_FAILED, len(rows),
                                          rows=self._rows_named(rows))[1]

    def _unsure_now(self, asked: bool = False) -> "dict | None":
        """`TableJob.rows_unsure`, never in the way of the page; None once the measurement ended."""
        j = self.job
        if j is None or j.ended is not None:
            return None
        try:
            return j.rows_unsure(asked=asked)
        except Exception:      # noqa: BLE001 - a sentence, never the page
            log.debug("i1iO table: the rows not confirmed were not listed", exc_info=True)
            return None

    def _rows_named(self, rows) -> str:
        """:func:`rows_named` for this chart."""
        return rows_named(list(rows), len((self._sheet or {}).get("pages") or ()),
                          in_pieces(self._sheet), self._row_label)

    def _row_label(self, page: int, row: int) -> str:
        """The label the sheet prints beside a row (*page*, *row*: from 1); "" where none is."""
        try:
            if self._strip_of is not None and (self._sheet or {}).get("labels_printed", True):
                return str(self._strip_of(str(self.job._row_locs(page - 1, row - 1)[0])) or "")
        except Exception:      # noqa: BLE001 - a sentence, never the page
            log.debug("i1iO table: the row's label was not looked up", exc_info=True)
        return ""

    def _row_name(self, page, row) -> str:
        """A row for a sentence that says "row {row}" (`row_text`)."""
        return row_text(page, row, in_pieces(self._sheet), self._row_label)

    def _labels_of(self, page: int):
        """`_row_label` for a list of rows that are all of *page* and named without it."""
        return lambda _one, row: self._row_label(page, row)

    def _row_on_the_sheet(self, page: int, row: int) -> str:
        """A row (*page*, *row*: from 1) by the label printed beside it: "row D", on a chart of
        several pages "page 2, row D"; its number, and what it counts, where none is printed."""
        sheet, pieces, label = self._sheet or {}, in_pieces(self._sheet), self._row_label(page, row)
        text = (tr("row {row}").format(row=label) if label else
                (tr("row {row} (counted from the first row of the piece)") if pieces else
                 tr("row {row} (counted from the first row of the page)")).format(row=row))
        if len(sheet.get("pages") or ()) <= 1:
            return text
        return (tr("piece {page}, {row}") if pieces else tr("page {page}, {row}")).format(
            page=page, row=text)

    def _page_in_doubt_event(self, ev: dict) -> None:
        """4.3.121: a page looks read beside its place again after new aims: one line in the tab's
        log now, the rest at the ending. Display only; never raises."""
        try:
            if ev.get("event") != "page_in_doubt":
                return
            from workflow import measurement_messages as M
            row = self._row_on_the_sheet(int(ev["page"]), int(ev["row"]))
            self._say(M.M_I1IO_DRIVE_ROWS_BESIDE_LOG.render(row=row[:1].upper() + row[1:])[1])
        except Exception:      # noqa: BLE001 - a line, never in the way
            log.debug("i1iO table: the page in doubt was not said", exc_info=True)

    def _unsure_named(self, u: dict) -> str:
        return self._rows_named({"page": u["page"], "row": r} for r in u["rows"])

    def _rows_out(self) -> str:
        """`_rows_out_list` in words; "" without any."""
        rows = self._rows_out_list()
        return self._rows_named(rows) if rows else ""

    def _rows_out_list(self) -> "list[dict]":
        """The rows whose readings are not kept, or will not be as things stand."""
        u = self._unsure_now(asked=True) or {}
        rows = [{"page": u["page"], "row": r} for r in u.get("rows", ())]
        rows += self.job.rows_not_kept() if self.job is not None else []
        return [dict(page=p, row=r) for p, r in sorted({(q["page"], q["row"]) for q in rows})]

    @staticmethod
    def _no_word_of_readings() -> tuple:
        """The pages that say nothing of the readings themselves, because they are shown also where
        there are none and after they were saved or discarded: "Switch the table off now" and
        (4.3.123) the two after a lost connection and "ChromIQ has stopped and let go of the
        table". `_readings_now` says what is true."""
        from workflow import measurement_messages as M
        return (M.M_I1IO_DRIVE_SWITCH_OFF, M.M_I1IO_DRIVE_LINK_LOST,
                M.M_I1IO_DRIVE_LINK_LOST_SWITCH_OFF, M.M_I1IO_DRIVE_STOPPED)

    def _not_all_kept(self, msg) -> tuple:
        """(*msg*, or the one that says which rows are not kept where *msg* says that the readings
        are kept; what it says of those rows, for `_fill`)."""
        from workflow import measurement_messages as M
        out = self._rows_out_list()
        if msg in self._no_word_of_readings() and self.job is not None \
                and self.job.ended is not None:
            # 4.3.122: saved or discarded already: this page promises nothing about readings then,
            # and the last page names the rows left out
            return msg, {}
        twins = M.I1IO_NO_ROWS_KEPT_TWINS if self._none_kept() else M.I1IO_ROWS_NOT_KEPT_TWINS
        return (twins.get(msg.id, msg) if out else msg), {
            "rows": self._rows_named(out) if out else "", "count": len(out)}

    def _none_kept(self) -> bool:
        """Rows are not kept (`_rows_out`), and this measurement holds no other reading: neither of
        this sitting nor of an earlier one it completes."""
        j = self.job
        if j is None or getattr(self, "_adopted_any", False):
            return False
        u = self._unsure_now(asked=True)
        return not (u["others"] if u else j.accepted_in_this_session())

    def _not_kept_text(self, rows: "list[dict] | None" = None) -> str:
        """The rows read and not kept: of this sitting, or *rows* of an earlier one."""
        if rows is None:
            rows = self.job.rows_not_kept() if self.job is not None else []
        return rows_not_kept_text(rows, len((self._sheet or {}).get("pages") or ()),
                                  in_pieces(self._sheet), self._row_label)

    def _reads_a_list(self) -> bool:
        """This sitting reads a list of strips to refine (the job's own word for it)."""
        return bool(getattr(self.job, "_refine_list", False))

    def _had_readings(self, rows: "list[dict]") -> bool:
        """The measurement this sitting builds on has a reading of one of *rows* ("page" and
        "row", from 1); False when it builds on none or it cannot be told."""
        try:
            if self.job._resume_base is None:
                return False
            unread = self._unread_of_the_run()
            return unread is not None and any(
                q not in unread for r in rows
                for q in self.job._row_locs(int(r.get("page") or self.job.page + 1) - 1,
                                            int(r["row"]) - 1))
        except Exception:      # noqa: BLE001 - a sentence, never the page
            log.debug("i1iO table: the earlier readings were not looked up", exc_info=True)
            return False

    def _not_kept_at_the_end(self) -> str:
        """`_not_kept_text` once the measurement has ended; with a list of strips to refine also
        that the rows' earlier readings are still there, and what reads the rows again."""
        text = self._not_kept_text()
        if text and self._reads_a_list() and self._had_readings(self.job.rows_not_kept()):
            from workflow import measurement_messages as M
            text += "\n\n" + one_of(M.M_I1IO_DRIVE_ROWS_OLD_READINGS,
                                    len(self.job.rows_not_kept()))[1]
        return text

    def _strips_unchecked_text(self, rows) -> str:
        """"These strips were read without the page check: A, C, E." ("" for none)."""
        if not rows or self._chosen is None:
            return ""
        from workflow import measurement_messages as M
        strip_of = self._strip_of or (lambda loc: str(loc))
        pos = {s: i for i, s in enumerate(self._chosen.order)}
        names: "list[str]" = []
        for r in rows:
            s = str(strip_of(str(r.get("loc", ""))) or "")
            if s and s not in names:
                names.append(s)
        if not names:
            return ""
        names.sort(key=lambda s: pos.get(s, len(pos)))
        return M.M_I1IO_DRIVE_STRIPS_UNCHECKED.render(strips=names_joined(names), n=len(names))[1]

    def _after_end(self, res) -> None:
        self._ending_open = False
        self._save_at_ending = False
        ending = res.detail.get("ending")
        if ending in ("keep_measuring", "dismissed") and self._quit_wanted:
            # the hand path's rule: Keep measuring cancels the quit
            self._quit_wanted = False
        if ending == "keep_measuring":
            page = res.detail.get("current_page", self.job.page + 1)
            self._again_rows = [r["row"] for r in res.detail.get("missing_rows", [])
                                if r.get("page") == page]
            self._next()
            return
        if ending == "dismissed":
            from workflow import measurement_messages as M
            buttons = self._way_on_buttons()
            title, body = (
                M.M_I1IO_DRIVE_ENDING_CLOSED if not self._nothing_more_can_be_sent()
                else M.M_I1IO_DRIVE_ENDING_CLOSED_OVER_HOME
                if any(b[0] == tr("Bring the arm home") for b in buttons)
                else M.M_I1IO_DRIVE_ENDING_CLOSED_OVER).render()
            self._show("ending_closed", title, body, buttons)
            self._status.setText(tr("ChromIQ stays open."))
            return
        if ending == "saved":
            self._after_saved(res)
            return
        # discarded, or nothing read
        if ending == "discarded":
            self.progress.emit({"event": "discarded"})      # 4.3.124: the progress bar goes back
        self._unfiled = bool((res.detail.get("end_state") or {}).get("unfiled"))
        self._offer_home_or_close(res, nothing_read=(ending == "nothing_read"))

    def _after_saved(self, res) -> None:
        if self._run is not None:
            read = self._locs_read()
            detail = dict(res.detail, read_locs=read, **self._what_the_file_holds())
            before = getattr(self, "_unread_at_start", None)
            if before and read is not None:
                asked = set(self._only_locs or ())
                done = asked & set(read)
                first = done & before
                left = self._unread_of_the_run()
                detail["read_first"] = sorted(first)
                if left:
                    from workflow import measurement_messages as M
                    self._list_left = M.M_I1IO_DRIVE_REFINE_LIST_LEFT.render(
                        n=len(asked), first=len(first), again=len(done - first),
                        kept=len(asked - done), left=len(left),
                        cont=tr("Continue Measurement"),
                        list_box=tr("Use refinement strips file for guided "
                                    "re-measurement"))[1]
                    detail["list_left_text"] = self._list_left
            self.saved.emit(Path(self._run.measurement_ti3), detail)
        self._offer_home_or_close(res)

    def _offer_home_or_close(self, res, nothing_read: bool = False) -> None:
        if "home_after_stop" in (res.detail.get("next") or []):
            # 4.3.48: the ending after a stop at a place check: the homing after the stop
            from workflow import measurement_messages as M
            title, body = M.M_I1IO_DRIVE_HOME_AFTER_STOP.render(
                **_fill(M.M_I1IO_DRIVE_HOME_AFTER_STOP, where=self._where(),
                        log=self._log_name, instead=tr("press Leave it there, then")))
            if nothing_read:
                body = self._nothing_read_text() + "\n\n" + body
            self._show("home_offered", title, body,
                       [(tr("Leave it there"), self._close_job),
                        (tr("Bring the arm home"), self._on_home_after_stop)])
            return
        if "home" in (res.detail.get("next") or []):
            # 4.3.50 (the first real page, 19 Nov 2026: the homing OFFERED after Save was not
            # taken, the arm stayed out over the sheet): the homing is part of the ending. It
            # starts at once and asks its hands-off GO first (M-I1IO-DRIVE-HOME-AT-END, whose
            # "Leave it there" closes as before); the job's own rule decides where it may start
            # from (the reviewed way back first, then the recorded homing)
            self._on_home()
            return
        self._close_job()

    def _what_the_file_holds(self) -> dict:
        """4.3.124, for the record of the confirmed patches: ``read_here``, the patches whose
        reading of THIS sitting is kept, ``read_xyz``, those readings as they were shown (the file
        holds them scaled when the table's stored white is used), and ``file_xyz``, every colour
        of the saved file. ``read_conditions`` and ``file_conditions`` are the same two for M1 and
        M2, {"M1": {patch: XYZ}}: a reading judged in M1 is compared with these (4.3.134). Empty when it cannot be told (the record is then not written)."""
        try:
            from workflow.i1io.table import measurement as ms
            from workflow.i1io.table.job import _xyz_by_loc
            here: "dict[str, object]" = {}
            conds: "dict[str, dict]" = {"M1": {}, "M2": {}}
            for f, rec in ms.row_records([self._run.i1io_table_session_dir(self.job.stamp)]):
                names = rec.get("conditions") or {}
                rows = {c: _xyz_by_loc(f.parent / names[c]) for c in conds
                        if names.get(c) and (f.parent / names[c]).is_file()}
                for a in rec.get("accepted") or []:
                    loc = str(a["loc"])
                    here[loc] = a.get("xyz")
                    for c, kept in conds.items():       # the reading kept last, or none
                        kept.pop(loc, None)
                        if loc in rows.get(c, {}):
                            kept[loc] = rows[c][loc]
            saved = {c: ms.base_condition_file(self._run.measurement_ti3, c) for c in conds}
            return {"read_here": set(here), "read_xyz": {q: x for q, x in here.items() if x},
                    "file_xyz": _xyz_by_loc(self._run.measurement_ti3),
                    "read_conditions": conds,
                    "file_conditions": {c: _xyz_by_loc(p) for c, p in saved.items() if p}}
        except Exception:      # noqa: BLE001 - never breaks a save that has worked
            log.debug("what the saved file holds was not read", exc_info=True)
            return {}

    def _locs_read(self) -> "list[str] | None":
        """The patches this measurement has readings of (this sitting's and the adopted
        ones'), for the window that says how many were read again; None when not known."""
        try:
            from workflow.i1io.table import measurement as ms
            dirs = list(self.job._earlier_dirs) + [
                self._run.i1io_table_session_dir(self.job.stamp)]
            return sorted({str(a["loc"]) for _f, rec in ms.row_records(dirs)
                           for a in rec.get("accepted") or []})
        except Exception:      # noqa: BLE001 - a count in a text, never a blocker
            log.debug("the patches read were not counted", exc_info=True)
            return None

    def _nothing_read_text(self) -> str:
        lost = self._not_kept_at_the_end()
        if lost:
            return tr("Nothing was saved.") + " " + lost
        if getattr(self, "_unfiled", False):
            return tr("The readings taken in this measurement cannot be kept: the row they "
                      "belong to failed before they were saved. So nothing was saved.")
        return tr("Nothing was measured, so nothing was saved.")

    def _ended_what(self) -> str:
        """How the measurement ended, in the done page's own sentence."""
        j = self.job
        lost = self._not_kept_at_the_end() if j is not None and j.ended == "saved" else ""
        return {"saved": tr("The measurement was saved into the run.")
                + ("\n\n" + lost if lost else ""),
                "discarded": tr("The readings of this measurement were discarded; nothing was "
                                "written into the run's measurement."),
                "nothing_read": self._nothing_read_text()}.get(
            (j.ended if j is not None else None) or "", tr("The measurement was not saved."))

    def _exit_path_now(self) -> str:
        """2026-11-21: the window's name for the way the sitting ends, for the logs."""
        if getattr(self, "_quit_wanted", False):
            return "app_quit"
        if getattr(self, "_closed_by_window", False):
            return "window_closed"
        page = getattr(self, "_page_id", "") or ""
        j = self.job
        if page in ("", "working") and j is not None and j.ended is not None:
            return "ended_" + str(j.ended)          # the ending ran (and its homing, if any)
        return {"home_not_now": "home_not_now_then_close", "home_offered": "leave_it_there",
                "home_at_end": "home_at_end_not_now_then_close",
                "done": "done_page"}.get(page, "close_on_" + page if page else "close")

    def _close_job(self) -> None:
        if self.job is None or self._closed_job:
            self._finish("ended")
            return
        if getattr(self.job, "exit_path", None) is None:
            try:
                self.job.exit_path = self._exit_path_now()
            except Exception:      # noqa: BLE001 - a record only
                pass
        self._call(self.job.close, then=self._after_close)

    def _close_job_then_finish(self) -> None:
        self._close_job()

    def _after_close(self, res) -> None:
        self._closed_job = True
        self._keep_awake(False)
        _applog_row_identity_total(self.job)
        _remember_table_after(self, self.job)
        self._moving_controls(False)
        self._end_btn.setVisible(False)
        from workflow import measurement_messages as M
        j = self.job
        what = self._ended_what()
        if getattr(self, "_list_left", ""):
            what += "\n\n" + self._list_left      # 4.3.120: why the chart is not complete
        title, body = M.M_I1IO_DRIVE_DONE.render(what=what, log=self._log_name)
        wb = res.way_back
        front_rid = (getattr(j, "creep_doubt", None) or {}).get("creep_stop")
        if j.ended is not None and front_rid in FRONT_STOP_IDS and wb in (
                "end_then_start_again", "switch_off_unfinished"):
            # 4.3.50: after a creep stop the way home stays the one its own page gave (the
            # power switch first, then i1Profiler once), also once the measurement has ended
            body = self._front_stop_way(front_rid, ending=True) + "\n\n" + body
            self._says_switch_off = True
        elif j.ended is not None and wb == "end_then_start_again":
            # the session has ended (saved, discarded or nothing read) and the arm was left
            # out: only the way home is said, never "you can still save them" beside "saved".
            # 4.3.50 fix round (MUST-1): a held arm with the aiming mode still on gets the whole
            # truth (M-I1IO-DRIVE-LEFT-OUT): no START until the arm is home, and no promise
            # of an i1Profiler homing from a place no recording shows
            st = j.state()
            if self._arm_left_free():
                way = M.M_I1IO_DRIVE_FREE_LEFT.render()[1]
            elif st.mode_on:
                way = M.M_I1IO_DRIVE_LEFT_OUT.render()[1]
            else:
                # 4.3.52 (review 2, S-1): the way the stop page gave (ARM-WAY-OUT), without its
                # End measurement step: the power switch first, i1Profiler last with its limit
                way = M.M_I1IO_DRIVE_ARM_WAY_OUT_ENDED.render()[1]
            body = way + "\n\n" + body
        elif wb not in ("none", "home_offered"):
            msgs = {"switch_off_pending": M.M_I1IO_DRIVE_SWITCH_OFF,
                    "switch_off_unfinished": M.M_I1IO_DRIVE_SWITCH_OFF,
                    "link_lost_replug": M.M_I1IO_DRIVE_LINK_LOST,
                    "link_lost_switch_off_first": M.M_I1IO_DRIVE_LINK_LOST_SWITCH_OFF,
                    "cold_not_started": M.M_I1IO_DRIVE_COLD,
                    "cold_way_out": M.M_I1IO_DRIVE_COLD_WAY_OUT}
            msg, out = self._not_all_kept(msgs.get(wb, M.M_I1IO_DRIVE_STOPPED))
            above = msg.render(**_fill(msg, where=self._where(), log=self._log_name,
                                       **out))[1]
            if self._log_name and self._log_name in above:
                # 4.3.124: the diagnostics file is named once
                body = M.M_I1IO_DRIVE_DONE_AFTER_A_STOP.render(what=what)[1]
            body = above + "\n\n" + body
            self._says_switch_off = wb in SWITCH_OFF_WAYS
        if self._quit_wanted and wb in ("none", "home_offered"):
            # review 10, B-1: the person quit ChromIQ; the job has let go of the table and
            # nothing waits to be said: ChromIQ closes now
            self._finish("quit")
            return
        buttons = [(tr("Close"), self._on_done_close)]
        if self._session_log_path() is not None:
            # 4.3.57 (item 22): the table's own log (every line sent and answered, the mode
            # answers) one press away, instead of only its path in the text
            buttons.insert(0, (tr("Show the table's log"), self._on_show_log))
        if self._strip_default_offer_due():
            # the owner (4.3.45): after a clean strip measurement, the strip choice may become
            # the table's default; offered once, quietly, never as a default button
            _t, offer = M.M_I1IO_DRIVE_STRIP_DEFAULT_OFFER.render()
            body += "\n\n" + _t + ".\n\n" + offer
            buttons = [(tr("Not now"), self._on_strip_offer_declined),
                       (tr("Yes, make strips the default"), self._on_strip_offer_taken)]
            self._strip_offer_shown = True
        self._show("done", title, body, buttons)
        if self._quit_wanted:
            self._status.setText(tr("ChromIQ closes when you press Close."))
        self._close_btn.setVisible(False)
        self._state.setVisible(False)          # the session is over; the text says how

    TABLE_PBP_KEY = "i1io_table_patch_by_patch"
    STRIP_OFFER_DECLINED_KEY = "i1io_table_strip_offer_declined"

    def _strip_default_offer_due(self) -> bool:
        """After a COMPLETE table measurement read as strips with no failed, skipped or re-read
        row, no row read patch by patch instead, no Stop and no problem report, while the
        table's default is still patch by patch and the offer was never declined."""
        j = self.job
        try:
            if j is None or j.ended != "saved" or j.row_kind != "strip" or self._troubled \
                    or self._quit_wanted or j.stop_pressed or j.problems:
                return False
            if j._a_row_failed() or any(j.strip_fallbacks.values()):
                return False
            if not bool(self._settings.get(self.TABLE_PBP_KEY, True)) or \
                    bool(self._settings.get(self.STRIP_OFFER_DECLINED_KEY, False)):
                return False
            from workflow.measurement_state import Ti3State, classify
            return classify(self._run.measurement_ti3, self._run.chart_ti2).state \
                is Ti3State.COMPLETE
        except Exception:      # noqa: BLE001 - no offer when anything is unclear
            return False

    def _on_strip_offer_taken(self) -> None:
        self._settings.set(self.TABLE_PBP_KEY, False)
        self._on_done_close()

    def _on_strip_offer_declined(self) -> None:
        self._settings.set(self.STRIP_OFFER_DECLINED_KEY, True)
        self._on_done_close()

    def _on_done_close(self) -> None:
        self._finish("ended")

    # ---- closing the window ----------------------------------------------------------------
    def _table_can_be_left(self) -> bool:
        """The window may close: nothing opened yet, or the job closed (let go of the USB)."""
        return self.job is None or self.job.phase in ("new", "closed")

    def _on_close_pressed(self) -> None:
        self._alarm_stop("button")
        if self._busy:
            return
        if self._on_the_homing_page():
            self._home_not_now()            # item 74, P2
            return
        self._closed_by_window = True
        if self._closed_job:
            # review 12, M-1: the job has let go after its ending (the last page, which has
            # no Close of its own in the footer): Esc or the window's close ends the panel as
            # its Close does, so what was saved is filed (a verification on its date) and the
            # usual windows follow
            self._finish("ended")
            return
        if self._table_can_be_left():
            self._finish(getattr(self, "_why_not", "not_started"))
            return
        if self._ending_open:
            self._dismiss_end()
            return
        self._on_end_pressed()

    def _dismiss_end(self) -> None:
        self._ending_open = False
        self._call(self.job.dismiss_end)

    def _finish_not_started(self) -> None:
        if self.job is not None and self.job.phase == "open":
            self._close_job()
            return
        self._finish(getattr(self, "_why_not", "not_started"))

    def _finish(self, why: str) -> None:
        if self._finished:
            return
        _flush_result_repeats(self)            # 4.3.95 (review NIT-2): the count is not lost
        self._alarm_stop("finished")
        self.notice.emit("")
        self._finished = True
        self._keep_awake(False)
        self._hide_popup()
        self.progress.emit({"event": "end"})
        # review 2, M-1: the panel is finished (and the tab deletes it): nothing on the job's
        # thread reaches it any more (no call is running: every path here checks _busy)
        self._relay.detach()
        self.setVisible(False)
        self.finished_with.emit("quit" if self._quit_wanted else why)

    # ---- quitting ChromIQ during a session (review 10, B-1) ---------------------------------
    def _quit_hint(self) -> str:
        if not getattr(self, "_quit_wanted", False):
            return ""
        return tr("You asked ChromIQ to quit. It closes once this table measurement has "
                  "ended here.")

    def request_quit(self) -> bool:
        """The main window's close (Cmd-Q, the close box, a logout) during this session. True:
        nothing is open, the panel has finished and ChromIQ may close now. False: the table's
        own ending is asked here first (the same questions as End measurement; nothing moves
        without the hands-off GO), and when it has run and the job has let go of the table
        (``close()``: the USB released, the session's markers written), the panel finishes
        with "quit" and the tab closes ChromIQ. A step that is running ends at its next pause
        (Stop: the move that has started finishes) before the ending is asked."""
        if self._finished:
            return True
        j = self.job
        if self._busy and j is not None:
            # review 11, M-2: a step is running in the worker (also while the USB is being
            # opened, before the job's phase says "open"): never finish under it. The step
            # ends at its next pause; its result decides (the ending, or letting go).
            self._quit_wanted = True
            j.stop_at_next_pause()
            self._troubled = True
            # an ending only when none has run (M-1: a quit while the arm is brought home
            # after Save needs no second ending)
            self._end_after = j.ended is None
            self._status.setText(tr("You asked ChromIQ to quit. The table stops before its next "
                                    "move; then ChromIQ asks what to do with your readings, "
                                    "and closes after that.") if j.ended is None else
                                 self._quit_hint())
            return False
        if j is None or j.phase == "new" or self._closed_job or j.phase == "closed":
            self._finish(getattr(self, "_why_not", "not_started") if self._closed_job is False
                         else "ended")
            return True
        self._quit_wanted = True
        if self._ending_open or j.ended is not None:
            # the ending is on screen, or saved / discarded already and the homing offer (or
            # Close) on screen decides: the person's answer there ends it
            self._say_below(self._quit_hint())
            return False
        self._on_end_pressed()
        return False

    def _relay_progress(self, ev: dict) -> None:
        self._live_event(ev)
        self._auto_patch_event(ev)
        self._turned_guided_event(ev)
        self._page_in_doubt_event(ev)
        self._countdown_event(ev)
        self.progress.emit(dict(ev))
        _applog_table_row(self, ev)

    # ---- item 80b: a refused strip row read patch by patch by itself -----------------------
    def auto_patch_text(self, ev: dict) -> str:
        from workflow import measurement_messages as M
        return M.M_I1IO_DRIVE_STRIP_AUTO_PATCH.render(
            row=self._row_name(ev.get("page") or self.job.page + 1, ev.get("row", "?")),
            why=as_clause(self._reason(str(ev.get("strip_why") or ""))))[1]

    def _auto_patch_event(self, ev: dict) -> None:
        """The job read a refused strip row patch by patch by itself (item 80b), or ended that
        try: the app log says so, with the numbers; the notice area and the tab's log say what
        happens. Display and record only; never raises."""
        try:
            kind = ev.get("event")
            if kind == "strip_fallback" and ev.get("auto"):
                from core.app_log import line
                line("table row fallback", page=ev.get("page"), row=ev.get("row"),
                     strip_why=ev.get("strip_why"), patches=ev.get("patches"),
                     result="started")
                text = self.auto_patch_text(ev)
                from workflow import measurement_messages as M
                self._tell(text, M.M_I1IO_DRIVE_STRIP_AUTO_PATCH.render(
                    row=self._row_name(ev.get("page") or self.job.page + 1,
                                       ev.get("row", "?")), why="")[0])
                self._say(text)
            elif kind == "auto_patch_result":
                from core.app_log import line
                line("table row fallback", page=ev.get("page"), row=ev.get("row"),
                     strip_why=ev.get("strip_why"), patches=ev.get("patches"),
                     result=ev.get("result"), why=ev.get("why") or None,
                     seconds=ev.get("seconds"),
                     _level=logging.INFO if ev.get("result") == "read" else logging.WARNING)
                # the try's notice no longer says what happens now (fix round): a read row says
                # so in one line; otherwise the area is given back (the failed-row page, the
                # stop page or the ending speaks). Only this notice, no other.
                if ev.get("result") == "read":
                    from workflow import measurement_messages as M
                    said, done = M.M_I1IO_DRIVE_AUTO_PATCH_DONE.render(row=self._row_name(
                        ev.get("page") or self.job.page + 1, ev.get("row", "?")))
                    self._tell(done, said)
                    self._say(done)
                else:
                    self.notice.emit("")
        except Exception:      # noqa: BLE001 - a record, never in the way
            log.debug("i1iO table: the automatic patch try was not shown", exc_info=True)

    # ---- 4.3.52 fix round (MUST-1): the rest of the sitting is guided ----------------------
    def turned_guided_text(self) -> str:
        return tr("The measurement was stopped, or something did not go as expected. So "
                  "ChromIQ now asks every question again until this measurement ends, also "
                  "before the arm moves.")

    def _turned_guided_event(self, ev: dict) -> None:
        """The job turned the rest of the sitting guided (a Stop, a problem, a fault): the app
        log says so and why; the notice area and the tab's log say what it means. Display and
        record only (the policy is the job's); never raises."""
        try:
            kind = ev.get("event")
            if kind not in ("turned_guided",):
                return
            from core.app_log import line
            line("table guidance", now="guided", was="off", why=str(ev.get("why") or ""),
                 rest_of_sitting="every question asked, no countdown, nothing answered by "
                                 "the setting")
            text = self.turned_guided_text()
            self._tell(text, self._turned_guided_short())
            self._say(text)
        except Exception:      # noqa: BLE001 - a record, never in the way
            log.debug("i1iO table: the guided rest of the sitting was not shown", exc_info=True)

    def _guidance_off_now(self) -> bool:
        j = self.job
        return j is not None and not getattr(j, "guided_now", j.guided)

    # ---- 4.3.52: the countdown (guidance off) ----------------------------------------------
    def _countdown_event(self, ev: dict) -> None:
        """The job counts down before the arm moves (it sends nothing meanwhile): the panel
        shows the countdown page with its Stop below. In the pop-up presentation (fix round,
        safety review S-1: a strip under the preview is easy to miss while the person stands at
        the table) the countdown opens as the table's own pop-up page, large, with ONE button,
        Stop, and its sound (POPUP_SOUND, through the person's sound settings); the notice
        area shows it too. It is the one pop-up open during a job call: it asks nothing, and the
        job tells its end one slice before the arm moves, so it is closed before the first
        line. Display only; never raises."""
        try:
            kind = ev.get("event")
            if kind not in ("countdown", "countdown_end"):
                return
            from workflow import measurement_messages as M
            if kind == "countdown":
                n = int(ev.get("left") or 0)
                title, body = M.M_I1IO_DRIVE_COUNTDOWN.render(n=n)
                if ev.get("for_step") == "repair_at_start":
                    # 2026-11-21: the table found in its aiming mode, with the guidance off
                    # item 71 d: what was found and what moves
                    title, found = M.M_I1IO_DRIVE_REPAIR_COUNTDOWN.render()
                    body = found + "\n\n" + body
                elif ev.get("for_step") == "home_at_start":
                    # 4.3.52: the START rule's homing with the guidance off: what moves, first
                    title = M.M_I1IO_DRIVE_HOME_AT_START.render()[0]
                    body = M.M_I1IO_DRIVE_HOME_AT_START.render()[1].split("\n\n")[0] + \
                        "\n\n" + body
                first = not getattr(self, "_counting", False)
                self._counting = True
                self.countdowns_seen.append(n)
                if self._popups:
                    self._tell(body.split("\n\n")[0], (
                        tr("The arm moves in 1 second: hands away!") if n == 1 else
                        tr("The arm moves in {n} seconds: hands away!").format(n=n)))
                    if first:
                        self._say(body)
                        self._show("countdown", title, body)
                    elif getattr(self, "_page_id", "") == "countdown":
                        # 4.3.57 (item 10): every tick keeps the switch-off line
                        self._text.setText(body + "\n\n" + switch_off_line()
                                           if switch_off_line() not in body else body)
                else:
                    self._show("countdown", title, body)
                    self._status.setText(tr("Stop below keeps the arm where it is."))
                return
            self._counting = False
            if self._popups:
                if getattr(self, "_page_id", "") == "countdown":
                    self._show_working()          # closes the pop-up (condition 2)
                if self._guidance_off_now():
                    self._tell(self.row_speed_notice_text(), self._row_speed_short())
                elif self.job is not None and getattr(self.job, "turned_guided", None):
                    self._tell(self.turned_guided_text(), self._turned_guided_short())
                else:
                    self.notice.emit("")
            elif self._busy:
                self._show_working(tr("The table is working"))
        except Exception:      # noqa: BLE001 - display only
            log.debug("i1iO table: the countdown was not shown", exc_info=True)

    # ---- 4.3.52: the switch-off alarm (design3 F8; ALARM_IGNORES_SOUND_SETTING) -------------
    def alarm_for_switch_off(self) -> None:
        """A page that tells the person to switch the table off now has opened: "Instrument
        error" now (W-1), again every ALARM_REPEAT_MS while such a page is open, for at most
        ALARM_FOR_MS; any button stops it for this window. Only for a page that really opened
        (W-2: a pop-up that was not shown plays nothing). Never raises (W-4)."""
        try:
            if getattr(self, "_alarm_ack", False) or self._alarm_timer.isActive():
                return
            if self._popups and not self.popup_open():
                return
            self._alarm_t0 = time.monotonic()
            self._alarm_page = getattr(self, "_page_id", "")
            self._alarm_play()
            self._alarm_timer.start()
        except Exception:      # noqa: BLE001
            log.debug("i1iO table: the alarm did not start", exc_info=True)

    def _alarm_play(self) -> None:
        try:
            self.alarm_plays += 1
            self.alarm.emit(ALARM_SOUND, bool(ALARM_IGNORES_SOUND_SETTING))
            from core.app_log import line
            line("table alarm", sound=ALARM_SOUND, n=self.alarm_plays,
                 page=getattr(self, "_page_id", None),
                 ignores_sound_setting=bool(ALARM_IGNORES_SOUND_SETTING))
        except Exception:      # noqa: BLE001
            pass

    def _alarm_tick(self) -> None:
        try:
            open_now = (self.popup_open() if self._popups else self.isVisible()) \
                and not self._finished
            if not open_now or (time.monotonic() - getattr(self, "_alarm_t0", 0.0)) * 1000 \
                    >= ALARM_FOR_MS:
                self._alarm_stop("over" if open_now else "page_closed")
                return
            self._alarm_play()
        except Exception:      # noqa: BLE001
            self._alarm_timer.stop()

    def _alarm_stop(self, why: str) -> None:
        try:
            if not self._alarm_timer.isActive():
                if why == "button":
                    self._alarm_ack = getattr(self, "_alarm_ack", False) or bool(
                        self.alarm_plays)
                return
            self._alarm_timer.stop()
            if why == "button":
                self._alarm_ack = True
            from core.app_log import line
            line("table alarm stopped", why=why, plays=self.alarm_plays)
        except Exception:      # noqa: BLE001
            pass

    def _aim_event(self, mark, patch=None, point_mm=None) -> None:
        """Where the arm should point now (display only): mark *mark* of the job's page, or
        the corner patch the chart names for it; with Aim at: Outer patch corners, *point_mm*
        is that patch's outer corner (page mm) and the preview rings that point."""
        page = (self.job.page + 1) if self.job is not None else 1
        ev = {"event": "aim", "mark": mark, "patch": patch, "page": page}
        if point_mm is not None:
            ev["point_mm"] = [float(v) for v in point_mm]
        self.progress.emit(ev)

    def reject(self) -> None:          # Esc
        # review 11, NOTE: Esc in the note field (or any text field, the log) is the field's
        # own key, as on the hand path where typing keys never reach the measurement
        from PyQt6.QtWidgets import QApplication, QLineEdit, QPlainTextEdit, QTextEdit
        fw = QApplication.focusWidget()
        if isinstance(fw, (QPlainTextEdit, QTextEdit, QLineEdit)):
            return
        self._on_close_pressed()

    def closeEvent(self, event) -> None:   # the window's X
        if self._finished:
            event.accept()
            return
        event.ignore()
        self._on_close_pressed()


class _Pressed:
    """A button of one of the panel's own pages: the job hears that a question was answered
    (final fix round, M-1), then the button does what it does."""

    def __init__(self, win: TableMeasureWindow, page_id: str, slot) -> None:
        self.win, self.page_id, self.slot = win, page_id, slot

    def fire(self) -> None:
        self.win._window_answered(self.page_id, getattr(self.slot, "__name__", ""))
        self.slot()


class _Said:
    """Quiet mode: an answer button whose label goes to the log before it acts."""

    def __init__(self, win: TableMeasureWindow, label: str, slot) -> None:
        self.win, self.label, self.slot = win, label, slot

    def fire(self) -> None:
        self.win._say(tr("Your answer: {answer}").format(answer=self.label))
        self.slot()


class _ReadRow:
    """The job call that reads one row again (Keep measuring), bound (no lambda)."""

    def __init__(self, win: TableMeasureWindow, row: int) -> None:
        # review 2, M-1: the job is taken here, on the GUI thread; fire() runs on the job's
        # thread and touches nothing of the window
        self.win, self.row, self.job = win, row, win.job

    def prepare(self) -> None:
        if self.row in self.win._again_rows:
            self.win._again_rows.remove(self.row)
            self.win._again_taken = self.row

    def fire(self):
        return self.job.read_row(self.row)


class _PageDone:
    """A page is read and another follows: the homing first when the arm is out, else the next
    page (the job's calls, run in the worker)."""

    def __init__(self, win: TableMeasureWindow, home: bool) -> None:
        # review 2, M-1: the job is taken on the GUI thread (fire() runs on the job's thread)
        self.win, self.home, self.job = win, home, win.job

    def prepare(self) -> None:
        self.win._page_done = self.job.page + 1

    def fire(self):
        return self.job.home() if self.home else self.job.next_page()


class _Answer:
    """A bound method for one answer button."""

    def __init__(self, win: TableMeasureWindow, value: str) -> None:
        self.win, self.value = win, value

    def fire(self) -> None:
        self.win.answer(self.value)


class _CalChoice:
    def __init__(self, win: TableMeasureWindow, place: str) -> None:
        self.win, self.place = win, place

    def fire(self) -> None:
        self.win.choose_calibration_place(self.place)


class _Report:
    def __init__(self, win: TableMeasureWindow, value: str) -> None:
        self.win, self.value = win, value

    def fire(self) -> None:
        self.win.report(self.value)


def _refused(M, why: str) -> "tuple[str, str]":
    """M-I1IO-DRIVE-REFUSED with the reason; the true state is the panel under it."""
    return M.M_I1IO_DRIVE_REFUSED.render(why=why)


#: the refusals that become the offer to open the Instrument drivers window (never on ARM)
_DRIVER_OFFERS = ("driver_not_installed_for_table", "driver_not_installed_for_instrument",
                  "driver_file_missing_for_table")


def _start_up_asks_about_the_arm() -> bool:
    """job.START_UP_ASKS_ABOUT_THE_ARM (4.3.52: False; True brings back the arm question after
    power-on and its refusal)."""
    from workflow.i1io.table import job as _J
    return bool(getattr(_J, "START_UP_ASKS_ABOUT_THE_ARM", False))


def _J_no_way_home(p) -> bool:
    """2026-11-21 fix round (review M-1): ONLY a reading from which geometry.homing_detour gives
    no way home (since the fix round: none a table can report); every other place, the back
    strip included, has the vendor's way home and gets the ordinary pages. Never raises."""
    try:
        from workflow.i1io.table import geometry as _G
        return p is not None and _G.homing_detour(p) is None
    except Exception:      # noqa: BLE001
        return False


def no_way_home_way() -> str:
    """2026-11-21 fix round (review M-2): the way on where ChromIQ has no way home, the power
    switch FIRST (a START would only refuse again while the table answers). What is known: the
    table's start-up after the power switch brought an arm home that had been moved off its
    resting place by hand (the table owner's recording N4); no recording shows it from such a
    place."""
    return tr("What you can do:\n"
              "1. Press End measurement. Until you do, ChromIQ still holds the table's USB "
              "connection.\n"
              "2. Switch the table off at its power switch, leave it off for ten seconds and "
              "switch it on again.\n"
              "3. Press START MEASUREMENT. ChromIQ starts the table, and the table's start-up "
              "brings the arm home. It has done that with an arm moved away from its resting "
              "place by hand; no recording shows it from exactly where the arm is now, so please "
              "stay beside the table with the power switch in reach.\n"
              "4. If the arm still does not get home, please do not force it by hand, and send us "
              "the diagnostics file of this measurement.")


def _J_in_back_strip(p) -> bool:
    """job.in_back_strip, never raising (a page never fails on it)."""
    try:
        from workflow.i1io.table import job as _J
        return _J.in_back_strip(p)
    except Exception:      # noqa: BLE001
        return False


def busy_holder_text(detail: dict) -> str:
    """The program names for M-I1IO-DRIVE-BUSY's {holder}, from a "table held" refusal.

    4.3.97: the job passes them under ``programs`` (`usb_system.holders_macos`: a list of
    ``{"how", "program"}``; `holders_linux`: a list of names), and this window read only
    ``holders`` / ``names``, so the message always said "(?)" (crismi2, 4.3.96). Those two keys
    are still read when ``programs`` is missing. Each name once, in the order given; "?" when
    there is none. Display only: nothing here decides whether the table is refused."""
    raw = detail.get("programs")
    if raw is None:
        raw = detail.get("holders", detail.get("names", []))
    names: list[str] = []
    for x in raw or []:
        name = str(x.get("program") or "").strip() if isinstance(x, dict) else str(x).strip()
        if name and name not in names:
            names.append(name)
    return ", ".join(names) or "?"


def _fill(msg, **kw) -> dict:
    """Only the placeholders *msg* has (a message never gets a key it does not name)."""
    import re
    names = set(re.findall(r"\{(\w+)\}", msg.body + msg.title + (msg.body_one or "")))
    names.add(msg.count_key)            # (one row has its own words)
    return {k: v for k, v in kw.items() if k in names}


# ---- the app log (4.3.50, A4 / A6) ------------------------------------------------------------
# A few lines per sitting in the app log; the wire traffic stays in the session folder
# (i1io-table/<date-time>/), which the first line names. Every function here runs on the GUI
# thread, AFTER a job call's result arrived or when a page is shown, never inside a move's timed
# window, and never raises.
#: 4.3.57 (item 32): job.button_unavailable values for which the button was meant to answer
#: these aims but cannot now (the page then asks for the panel's Aimed in so many words)
_BUTTON_MEANT_BUT_NOT_NOW = ("button_not_listening", "button_wait_stopped",
                             "button_wait_still_holds_the_instrument")

_TABLE_RESULT_SKIP = ("state", "readings", "patches", "rows_data", "second_moves", "values")


def _table_state_pairs(st) -> dict:
    if st is None:
        return {}
    try:
        p = st.position_now or st.last_read
        return {"table": st.table, "position": (f"{int(p[0])},{int(p[1])}" if p else None),
                "at_rest": st.at_rest, "arm_free": st.arm_free,
                "movement_unfinished": st.movement_may_be_unfinished or None,
                "link_lost": st.link_lost or None, "sending_closed": st.sending_closed or None,
                "moves_sent": st.moves_sent, "only_homing": st.only_homing or None,
                "stopped_by_person": st.stopped_by_person or None}
    except Exception:      # noqa: BLE001
        return {}


def _applog_row_names(win) -> None:
    """The printed name of the rows this log and the table's own log number: one line a page."""
    try:
        from core.app_log import line
        for p, page in enumerate((win._sheet or {}).get("pages") or (), 1):
            n = len(page.get("strips") or ())
            first, last = win._row_label(p, 1), win._row_label(p, n)
            line("table row names", page=p, rows=n, first=first or "not printed",
                 last=last or "not printed")
    except Exception:      # noqa: BLE001 - a log line only
        pass


def _applog_table_opened(win) -> None:
    try:
        from core.app_log import line
        from workflow.i1io.table import job as J
        folder = None
        try:
            folder = win._run.i1io_table_session_dir(win._stamp)
        except Exception:      # noqa: BLE001
            folder = None
        job = win.job
        line("table session", stamp=win._stamp, folder=str(folder) if folder else None,
             job_version=getattr(J, "JOB_VERSION", None),
             pages=job.pages_in_chart() if job is not None else None,
             guided="on" if bool(getattr(job, "guided", True)) else "off",
             countdown_s=countdown_seconds(),
             detailed_log="on" if bool(getattr(job, "extra_logging", True)) else "off",
             report_after_each_step=bool(getattr(job, "ask_after_each_step", True)),
             dual_scan=getattr(job, "dual", None) is not None,
             stored_tile_white=bool(getattr(job, "stored_tile_white", False)),
             auto_patch_fallback="on" if bool(getattr(job, "auto_patch_fallback", False))
             else "off",
             row_placement_check=_row_placement_check(),
             row_identity_check=_row_identity_check(),
             aim_at=getattr(win, "_aim_at", None) or getattr(job, "aim_at", None),
             patch_shape=_patch_shape_of(getattr(job, "sheet", None)),
             rows_read=_rows_read_of(getattr(win, "_chart_args", None)),
             popups=bool(getattr(win, "_popups", False)))
    except Exception:      # noqa: BLE001
        pass


def _rows_read_of(chart_args) -> str:
    """4.3.88: how the rows are read, for the app log's "table session" line: "patch by patch"
    when the Measure tab's "Patch-by-patch mode (-p)" is on, else "strip" (as
    ``spot.options_from_chartread_args`` decides). The line is written before the options are
    set, so it says what was asked; a hexagonal chart refuses strips right after. Never
    raises."""
    try:
        return "patch by patch" if "-p" in [str(t) for t in (chart_args or [])] else "strip"
    except Exception:      # noqa: BLE001
        return "unknown"


def _patch_shape_of(sheet) -> str:
    """Item 80d: "square", "hexagon (straight strips)" or "hexagon (zigzag strips)", for the
    app log's "table session" line. Never raises."""
    try:
        if isinstance(sheet, dict) and sheet.get("patch_shape") == "hexagon":
            return ("hexagon (straight strips)" if sheet.get("hex_turned")
                    else "hexagon (zigzag strips)")
    except Exception:      # noqa: BLE001
        pass
    return "square"


def _row_placement_check() -> str:
    """4.3.54: "on" or "off" (the table code's developer switch)."""
    try:
        from workflow.i1io.table import placement as P
        return "on" if P.ROW_PLACEMENT_CHECK else "off"
    except Exception:      # noqa: BLE001
        return "unknown"


def _row_identity_check() -> str:
    """"on" or "off" (the table code's ship switch of the row identity check)."""
    try:
        from workflow.i1io.table import identity as I
        return "on" if I.ROW_IDENTITY_CHECK else "off"
    except Exception:      # noqa: BLE001
        return "unknown"


def _applog_row_identity_total(job) -> None:
    """One line per sitting: how many rows the row identity check judged, how it judged them, and
    how many it could not judge, with the reasons and how often each came."""
    try:
        t = dict(getattr(job, "identity_tally", None) or {})
        if not t:
            return
        from core.app_log import line
        why = {k: n for k, n in t.items() if k.startswith("not judged: ")}
        line("table row identity total", rows=sum(t.values()), ok=t.get("ok", 0),
             asked=t.get("ask", 0), confirmed_by_person=t.get("confirmed", 0),
             refused=t.get("shifted", 0), not_judged=sum(why.values()),
             why="; ".join(f"{n} x {k[len('not judged: '):]}" for k, n in
                           sorted(why.items())) or None)
    except Exception:      # noqa: BLE001 - a record only
        pass


#: 4.3.95: the same refusal (step, reason, row) this many times in a row is written to the app
#: log; the rest only as a count when something else follows (a loop must never fill the log:
#: crismi2's sitting of 5 Dec 2026 wrote about 50,000 such lines in 19 minutes)
_REPEAT_LINES = 3


def _table_result_repeats(win, res) -> bool:
    """True: this result is the same refusal as the ones just written (not written again).
    Only refusals are counted; every other result is always written, and first says how many
    refusals were left out."""
    if res.kind == "refused":
        key = (res.step, res.reason, (getattr(res, "detail", None) or {}).get("row"))
    else:
        key = None
    last, n = getattr(win, "_result_repeat", (None, 0))
    if key is not None and key == last:
        n += 1
        win._result_repeat = (key, n)
        return n > _REPEAT_LINES
    _flush_result_repeats(win)
    win._result_repeat = (key, 1) if key is not None else (None, 0)
    return False


def _flush_result_repeats(win) -> None:
    """Writes the count of the refusals left out of the app log, if any (when another result
    follows, and when the window finishes, so a count is never lost). Never raises."""
    try:
        from core.app_log import line
        last, n = getattr(win, "_result_repeat", (None, 0))
        if last is not None and n > _REPEAT_LINES:
            line("table result repeated", step=last[0], reason=last[1], row=last[2],
                 times_not_written=n - _REPEAT_LINES, _level=logging.WARNING)
        win._result_repeat = (None, 0)
    except Exception:      # noqa: BLE001 - logging only
        pass


def _applog_table_result(win, res) -> None:
    try:
        from core.app_log import flat, line
        if isinstance(res, BaseException):
            try:
                from workflow.i1io.table.job import error_words
                words = error_words(res)
            except Exception:      # noqa: BLE001
                words = {"message": None, "at": None}
            line("table result", step=None, kind="error", error=type(res).__name__,
                 error_message=words["message"] or None, error_at=words["at"] or None,
                 _level=logging.WARNING)
            return
        if not hasattr(res, "step") or not hasattr(res, "kind"):
            return
        if _table_result_repeats(win, res):
            return
        detail = {k: v for k, v in (getattr(res, "detail", None) or {}).items()
                  if k not in _TABLE_RESULT_SKIP}
        extra = {}
        job = win.job
        tbl_ = getattr(job, "_table", None) if job is not None else None
        if res.step in ("open", "start_up", "repair_at_start") and tbl_ is not None:
            # 4.3.57 (item 22): the state and mode answers of the opening ("the mode answers:"
            # of the session log), in the app log too (the app log is the one log)
            extra["a0"] = getattr(tbl_, "a0_answer", None)
            extra["f4"] = getattr(tbl_, "f4_answer", None)
            extra["mode_left_on"] = getattr(tbl_, "mode_left_on", None)
            extra["firmware"] = getattr(tbl_, "firmware", None)
        if res.step == "align" and job is not None and getattr(job, "alignment", None):
            try:
                extra["aims"] = ";".join(f"{int(p[0])},{int(p[1])}"
                                         for p in job.alignment.readings)
                # AIM AT (Beta): the way this page was aimed and the sheet points it was fitted
                # to (sheet mm as it lies), so the log tells centres from corners
                extra["aimed"] = (getattr(job, "aimed_ways", None) or {}).get(job.page)
                extra["aimed_sheet_mm"] = ";".join(f"{float(u[0]):.2f},{float(u[1]):.2f}"
                                                   for u in job.alignment.aims_mm)
            except Exception:      # noqa: BLE001
                pass
        level = logging.INFO if res.kind in ("ok", "needs", "needs_confirmation") else logging.WARNING
        kv = dict(step=res.step, kind=res.kind, reason=res.reason or None,
                  confirm=res.confirm, way_back=res.way_back,
                  page=(job.page + 1) if job is not None else None,
                  **extra, **_table_state_pairs(getattr(res, "state", None)),
                  **flat(detail, depth=2))
        line("table result", _level=level, **{k: v for k, v in kv.items() if v is not None})
        _applog_table_firmware(win, job, tbl_)
        _applog_table_start_case(win)
        if (res.kind == "ok" and job is not None and not getattr(job, "ask_after_each_step", True)
                and res.step not in ("home", "note", "report", "options", "close", "end",
                                     "save", "discard", "problem", None)):
            from core.question_log import auto_answered
            auto_answered("M-I1IO-DRIVE-AFTER-STEP", "not_asked", step=res.step,
                          why="ask_after_each_step_off",
                          answered_by_setting="report_after_step")
        _applog_table_by_setting(win)
        if res.step in ("close", "end", "save", "discard") and res.kind != "needs_confirmation":
            rec = (getattr(job, "ending_record", None) if res.step == "close" else None) or {}
            kv = dict(step=res.step, kind=res.kind, reason=res.reason or None,
                      ending=(getattr(res, "detail", None) or {}).get("ending"),
                      # 2026-11-21: the exit path, what was sent, the state left, the next START
                      exit_path=rec.get("exit_path"), sent_at_close=rec.get("sent_at_close"),
                      homed_at_end=rec.get("homed_at_end"),
                      mode_left_on=rec.get("mode_left_on"),
                      arm_left=",".join(str(v) for v in rec["arm"]) if rec.get("arm") else None,
                      next_start=rec.get("next_start"),
                      **_table_state_pairs(getattr(res, "state", None)))
            line("table session end", **{k: v for k, v in kv.items() if v is not None})
    except Exception:      # noqa: BLE001
        pass


def _applog_table_firmware(win, job, tbl_) -> None:
    """1 Dec 2026 (the owner's ruling, issue 129: a table is never refused for not being the
    recorded one): the table's firmware in the app log at every START, in plain words, once per
    sitting, after the first result that follows the model question answered as an i1iO 2's
    (the opening of an unguided sitting runs on into the calibration in one call, so the open
    step's own result is not always seen). Never raises, sends nothing."""
    try:
        fw = getattr(tbl_, "firmware", None) if tbl_ is not None else None
        if not fw or getattr(win, "_applog_firmware_of", None) is job:
            return
        win._applog_firmware_of = job
        from core.app_log import text_line
        from workflow.i1io.table import session_table as T
        if fw == T.RECORDED_FIRMWARE:
            text = (f"The table reports firmware {fw}, the firmware ChromIQ's recordings were "
                    "made on.")
        else:
            text = (f"The table reports firmware {fw}. ChromIQ's recordings were made on "
                    f"firmware {T.RECORDED_FIRMWARE}; ChromIQ sends the same recorded commands "
                    "to every firmware of the i1iO 2.")
        # 1 Dec 2026 (the owner: k2 only written into the log): the table's k2 in the same line,
        # whether a real i1iO 2 gave it before or not
        k2 = getattr(tbl_, "k2_answer", None)
        kv = {}
        if k2:
            known = T.k2_known(k2)
            kv = {"k2": k2, "k2_known": "yes" if known else "no"}
            text += (f" It describes itself with k2 = {k2}, " + (
                "an answer a real i1iO 2 has given before." if known else
                "an answer ChromIQ has not seen from an i1iO 2 so far; its meaning is not known "
                "and nothing ChromIQ sends depends on it, so it is only logged."))
        text_line("table firmware", text, firmware=fw, recorded=T.RECORDED_FIRMWARE, **kv)
    except Exception:      # noqa: BLE001 - a log line never stops a START
        pass


def countdown_seconds():
    """The job's UNGUIDED_COUNTDOWN_S (the countdown with the guidance off), or None."""
    try:
        from workflow.i1io.table import job as J
        return float(J.UNGUIDED_COUNTDOWN_S)
    except Exception:      # noqa: BLE001
        return None


def _applog_table_by_setting(win) -> None:
    """4.3.52: every question the job answered itself since the last result (with its message
    id and the kind), and every countdown, one line each. On the GUI thread after a result;
    never raises, sends nothing."""
    try:
        job = win.job
        if job is None:
            return
        from core.app_log import line
        from core.question_log import auto_answered
        answers = list(getattr(job, "auto_answers", []) or [])
        n = getattr(win, "_applog_auto_n", 0)
        for a in answers[n:]:
            auto_answered(a.get("id"), a.get("answer"), answered_by_setting=a.get("kind"),
                          step=a.get("step"), guided="off")
        win._applog_auto_n = len(answers)
        cds = list(getattr(job, "countdowns", []) or [])
        m = getattr(win, "_applog_cd_n", 0)
        for c in cds[m:]:
            auto_answered("M-I1IO-DRIVE-GO", "countdown", answered_by_setting="go",
                          step=c.get("step"), countdown_s=c.get("seconds"),
                          result=c.get("result"), shown_as="M-I1IO-DRIVE-COUNTDOWN")
        win._applog_cd_n = len(cds)
    except Exception:      # noqa: BLE001
        pass


def _applog_table_start_case(win) -> None:
    """4.3.51: the START case the job decided (table state, where the arm was read, what was
    offered and why, the answer at the ready question, the answer to the offer), one line each
    time the job's record changes. After the result was handled, on the GUI thread; never
    raises, sends nothing."""
    try:
        from core.app_log import line
        job = win.job
        case = getattr(job, "start_case", None) if job is not None else None
        seq = getattr(job, "start_case_seq", 0) if job is not None else 0
        if not case or seq == getattr(win, "_applog_start_seq", 0):
            return
        win._applog_start_seq = seq
        place = case.get("place")
        kv = dict(table=case.get("table"), a0=case.get("a0"),
                  place=f"{place[0]},{place[1]}" if place else None,
                  where=case.get("where"), offered=case.get("offered"),
                  form=case.get("form"), why=case.get("why"), by=case.get("by"),
                  answer_at_start=case.get("answer_at_start"),
                  answer_to_offer=case.get("answer_to_offer"))
        line("table start case", **{k: v for k, v in kv.items() if v is not None})
    except Exception:      # noqa: BLE001
        pass


def _applog_table_row(win, ev) -> None:
    """A3 for the table: one line per row as the job reports its end (the queued progress
    signal, on the GUI thread; the job thread only emitted it, as before)."""
    try:
        kind = ev.get("event")
        if kind == "speed_answer":
            # 4.3.57 (item 23): the table's speed answer for a row read in one move
            from core.app_log import line
            line("table speed answer", page=(win.job.page + 1) if win.job is not None
                 else None, row=ev.get("row"), a3=ev.get("a3"), sent=ev.get("sent"),
                 verdict=str(ev.get("note") or "").split("): ", 1)[-1] or None)
            return
        if kind == "wavelength_check":
            # 2026-11-29 (option C of the wavelength study): every row's wavelength decision
            from core.app_log import line
            line("table wavelength", page=(win.job.page + 1) if win.job is not None else None,
                 row=ev.get("row"), decision=ev.get("decision"), source=ev.get("source"),
                 offset_nm=ev.get("offset_nm"), reason=ev.get("reason"),
                 tile=ev.get("tile"), tile_detail=ev.get("tile_detail"))
            return
        if kind == "c4_answer":
            # an answer outside the ones known until 4.3.123, once per session and value
            from core.app_log import line
            line("table c4 answer", page=(win.job.page + 1) if win.job is not None else None,
                 row=ev.get("row"), value=ev.get("value"), what=ev.get("note"))
            return
        if kind not in ("row_start", "row_end", "strip_fallback"):
            return
        from workflow.measure_log import StripLog
        sl = getattr(win, "_applog_rows", None)
        if sl is None:
            sl = win._applog_rows = StripLog()
        rid = f"page{ev.get('page', '?')}-row{ev.get('row', '?')}"
        if kind == "row_start":
            sl.ready()
            win._applog_row_kind = ev.get("kind")
        elif kind == "strip_fallback":
            win._applog_row_why = ev.get("why")
        else:
            st = ev.get("status")
            sl.decided(rid, "kept" if st == "read" else str(st or "?"), path="table",
                       read_as=getattr(win, "_applog_row_kind", None),
                       patch_by_patch_because=getattr(win, "_applog_row_why", None),
                       failed_at=ev.get("loc") if st != "read" else None,
                       # 4.3.95: the reason the job already knows (log only)
                       why=ev.get("why") if st != "read" else None)
            win._applog_row_why = None
    except Exception:      # noqa: BLE001
        pass


def _applog_arm_place(page: int, lines) -> None:
    """4.3.124: the block of ``arm_place.py``; called from its own thread, touches no widget."""
    from core.app_log import text_line
    for text in lines:
        text_line("table arm place", text, page=page)


def _applog_table_page(win, page_id, title, buttons) -> None:
    try:
        from core.app_log import line
        from core.question_log import english
        win._applog_page_t0 = __import__("time").monotonic()
        line("table page", id=page_id, title=english(title),
             answers=[english(lb) for lb, _s in buttons][:6] or None,
             popup=bool(getattr(win, "_popups", False)))
    except Exception:      # noqa: BLE001
        pass


class _LoggedAnswer:
    """An answer button of the table window: its answer goes to the app log, then it acts
    (a plain object with a bound method, never a lambda)."""

    def __init__(self, win, page_id: str, label: str, slot) -> None:
        self.win, self.page_id, self.label, self.slot = win, page_id, label, slot

    def fire(self, *_a):
        try:
            self.win._alarm_stop("button")
        except Exception:      # noqa: BLE001
            pass
        try:
            import time as _t
            from core.question_log import answered, english
            t0 = getattr(self.win, "_applog_page_t0", None)
            answered(f"table:{self.page_id}", english(self.label),
                     slot=getattr(self.slot, "__name__", None),
                     open_s=round(_t.monotonic() - t0, 1) if t0 else None)
        except Exception:      # noqa: BLE001
            pass
        return self.slot()
