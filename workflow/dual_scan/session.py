"""THE i1Pro 2 DUAL SCAN IN THE MEASURE TAB (the UI step, 2026-11-18).

What the Measure tab asks before START, what it passes the engine, and the
sentences it shows for the engine's dual-scan events. Pure rules: no widget
here, so every decision is tested on its own (``tests/test_i1pro2_dual_scan_
ui.py``).

* **Where it is chosen** (the owner's decision of 2026-12-27: the dual
  scan leaves Beta): Preferences > Measurement, "X-Rite i1Pro 2: M1 and M2 by a
  dual scan", one setting with three values (:data:`CHOICES`): only when M1 or
  M2 is chosen (the default), always, or off. It no longer depends on the
  i1Pro 3 Beta, whose files it shares (``storage``).
* **Three separate questions**, never one switch: may a new dual scan run
  (:func:`switched_on` / :func:`applies`), is the i1Pro 3 Beta on
  (``i1pro3_conditions.stored_value``), and do M1 / M2 files exist for a
  measurement (``i1pro3_conditions.keeps_conditions``). "Off" never hides or
  drops files that exist.
* **Silence** for everybody who chooses neither M1 / M2 nor "always"
  (:func:`asked_for`): no note, no question, no refusal, the same command line.
* **The filter row chooses the MAIN condition** (the coordinator's decision of
  2026-11-18): with the dual scan on, the row's M0 / M1 / M2 is NOT sent as
  ArgyllCMS's ``-F`` (an i1Pro 2 refuses every ``-F``); it is recorded with
  ``--dual-chosen`` and Build Profile is pre-set to it once every strip has
  both passes. The main file stays physically M0. The polariser and the D65
  filter are refused before START (``M-DUAL-FILTER-NOT-DUAL``).
* **Only for an i1Pro 2**: an instrument known to be another model (an
  i1Pro 3 keeps its own ``-F``) is measured as before. Before START the
  Measure tab knows the model from the USB connection, the last report or
  the person's answer (:mod:`workflow.dual_scan.instrument_model`, the
  owner's order of 2026-11-18), and the instrument's own report at the start
  always wins: a start made on a wrong assumption is made again the right
  way before anything is read.
* **Never mixed**: :func:`storage.start_guard` before START; a measurement
  started with another factor continues with its own
  (:func:`storage.continuation_choice`).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable

from core.i18n import tr
from workflow.dual_scan import storage
from workflow.dual_scan.reasons import NOTES, REASONS
from workflow.dual_scan.scale import REFINED_SOURCE, ScaleChoice

#: AppSettings key of the one setting (core/settings.py; schema 41)
SETTING = "i1pro2_dual_scan"
CHOICE_M1_M2 = "m1_m2"     # only when M1 or M2 is chosen before the measurement
CHOICE_ALWAYS = "always"   # every strip twice, M0, M1 and M2 saved
CHOICE_OFF = "off"         # no new dual scan; files that exist stay usable
#: in the order the list in Preferences shows them
CHOICES = (CHOICE_M1_M2, CHOICE_ALWAYS, CHOICE_OFF)
DEFAULT_CHOICE = CHOICE_M1_M2

#: The two keys of the Beta (4.3.45 to 4.3.134): read once by the migration
#: (:func:`migrated_choice`) and left where they are, so that an older version
#: of ChromIQ finds what it stored. Nothing else reads them.
OLD_SETTING = "i1pro2_dual_scan_beta"
OLD_MODE_SETTING = "i1pro2_dual_scan_mode"

#: 4.3.54 (the owner, 2026-11-20): WHEN the dual scan runs. A measurement that
#: is continued keeps the kind it was started with (:func:`started_as`),
#: whatever is chosen now.
MODE_ALWAYS = CHOICE_ALWAYS
MODE_M1_M2 = CHOICE_M1_M2

#: The first released version in which the i1Pro 2 dual scan is no Beta option any more. The
#: one place in the code that names it (the specification and the comments say no number);
#: tests/test_the_dual_scan_names_its_first_version.py checks it against CHANGELOG.md.
OUT_OF_BETA_SINCE = "4.3.137"

#: the filter row's ``-F`` value -> the condition chosen with the dual scan
FILTER_CHOICE = {None: "M0", "": "M0", "n": "M0", "5": "M1", "u": "M2"}
#: the row's choices an i1Pro 2 has nothing for, even with the dual scan
NOT_DUAL_FILTERS = ("p", "6")

#: the reason ids the hand measurement can show (every one has its sentence
#: translated: ``scripts/i18n_extract.py`` reads this tuple). The refining
#: reasons are not here: refining the factor has no window yet.
SHOWN_REASONS = (
    "no_dual_calibration", "uv_tile_dark", "calibration_mismatch",
    "no_uv_tables", "bad_uv_tables",
    "uv_pass_missing", "uv_pass_count", "uv_pass_short", "uv_pass_too_fast",
    "uv_pass_too_long", "uv_pass_stalled", "uv_pass_wrong_strip",
    "uv_pass_no_uv_light", "uv_pass_misaligned", "uv_pass_shifted", "lamp_pass_changed",
    "uv_pass_not_lined_up",
    "dual_needs_ruler", "uv_spot_failed", "no_ruler",
    "calibration_mode_changed", "bad_values", "bad_scale",
    "mixed_scan_kind", "mixed_factor", "dual_high_resolution",
    "mixed_new", "mixed_single_continued",
    # the session-level ends the engine can give besides those (review of
    # 2026-11-18, S-4: none of them may reach the person as its raw id)
    "not_available", "record", "memory", "conversion", "write", "resume",
    "mode", "filter", "files", "instrument", "typed",
)
SHOWN_NOTES = tuple(NOTES)

#: 4.3.115 (issue 226): the reasons a dual calibration gives that a NEW
#: calibration can mend; only for these the engine refuses the next reading
#: once with "calibrate again" (chromiq_dualdev.c ``cq_dd_cal_reason``, the
#: same four words; design ``i1pro2_dual_scan.md`` section 11). Any other
#: reason (the factory tables, a reading that is not a number) keeps the
#: reading as M0 and ends M1 / M2 at once, and no text asks for a calibration.
CALIBRATION_MENDS = ("no_dual_calibration", "uv_tile_dark", "calibration_mismatch",
                     "calibration_mode_changed")
#: the reasons that are the instrument's factory data: neither a calibration
#: nor Continue Measurement changes them (M-DUAL-ENDED-INSTRUMENT)
FACTORY_TABLE_REASONS = ("no_uv_tables", "bad_uv_tables")
#: 4.3.115 review (item 1 and 3): the ends after which no text may promise that
#: a new calibration or Continue Measurement gives M1 / M2 back: the factory
#: data, an instrument without what the dual scan needs, and a value that is not
#: a number (section 11 counts it among the reasons a calibration cannot mend).
#: The note before START says M-DUAL-LAST-CANNOT for them ("ChromIQ tries again
#: ... if the same happens, M0 only"), never a "Continue adds M1 and M2" note.
NO_LATER_PROMISE = FACTORY_TABLE_REASONS + ("not_available", "bad_values")


def calibration_mends(why: str) -> bool:
    """A new calibration can mend this engine ``why`` (:data:`CALIBRATION_MENDS`)."""
    return reason_id(why) in CALIBRATION_MENDS


def factory_tables_reason(why: str) -> bool:
    """This engine ``why`` is about the instrument's factory tables."""
    return reason_id(why) in FACTORY_TABLE_REASONS


def no_later_promise(why: str) -> bool:
    """No text may promise M1 / M2 later after this engine ``why``
    (:data:`NO_LATER_PROMISE`)."""
    return reason_id(why) in NO_LATER_PROMISE


def run_end_without_promise(main) -> str:
    """4.3.115 review: the reason the dual scan of measurement *main* ended with, from its pass
    record (a strip whose second pass is due or failed), when it is one after which nothing may
    promise M1 / M2 (:data:`NO_LATER_PROMISE`); "" when there is none, no record, or the record
    cannot be read. The Measure tab's note before START and Build Profile's explanation both
    ask this. Never raises."""
    try:
        from pathlib import Path
        from core.file_manager import Run
        from workflow.dual_scan.record import OK, PassRecord
        if not main:
            return ""
        path = Run.dual_pass_record(Path(main))
        if not Path(path).is_file():
            return ""
        rec = PassRecord.load(path)
        for strip in rec.strips:
            st = rec.uv.get(strip)
            if st is not None and st.state != OK and no_later_promise(st.reason):
                return reason_id(st.reason)
    except Exception:      # noqa: BLE001 - an explanation never stops anything
        return ""
    return ""


def _is_true(raw: Any) -> bool:
    return raw is True or (isinstance(raw, str)
                           and raw.strip().lower() in ("true", "1", "yes"))


def migrated_choice(conditions_beta: Any, dual_beta: Any, old_mode: Any) -> str:
    """The setting a store of 4.3.134 or earlier gets (REVIEW of 2026-12-28,
    section 4). "always" is taken over only where the dual scan really ran:
    both switches on (Preferences wrote the old mode for everybody). Everyone
    else gets the default; nobody gets "off", because Preferences closed with
    OK stored "off" for everybody and it says nothing about a wish."""
    if (_is_true(conditions_beta) and _is_true(dual_beta)
            and str(old_mode or "").strip().lower() == CHOICE_ALWAYS):
        return CHOICE_ALWAYS
    return DEFAULT_CHOICE


def choice(settings: Any) -> str:
    """The setting (:data:`CHOICES`); anything else stored is the default. A
    store that cannot be read means "off": nothing new is started then."""
    try:
        raw = str(settings.get(SETTING, DEFAULT_CHOICE) or "").strip().lower()
    except Exception:  # noqa: BLE001 - a broken store means "off"
        return CHOICE_OFF
    return raw if raw in CHOICES else DEFAULT_CHOICE


def switched_on(settings: Any) -> bool:
    """A NEW measurement may be a dual scan: the setting is not "off". This
    says nothing about files that exist, nor about the i1Pro 3 Beta."""
    return choice(settings) != CHOICE_OFF


def mode(settings: Any) -> str:
    """When the dual scan runs: :data:`MODE_ALWAYS` or :data:`MODE_M1_M2`
    ("off" reads as the latter: only :func:`switched_on` tells it)."""
    return MODE_ALWAYS if choice(settings) == CHOICE_ALWAYS else MODE_M1_M2


def mode_labels() -> "list[tuple[str, str]]":
    """The entries of the list in Preferences > Measurement (the long
    explanation is in the option's help)."""
    return [(CHOICE_M1_M2, tr("Only when M1 or M2 is chosen")),
            (CHOICE_ALWAYS, tr("Always")),
            (CHOICE_OFF, tr("Off"))]


def choice_label(value: str) -> str:
    return dict(mode_labels()).get(value, "")


def applies(settings: Any, main_ti3=None) -> bool:
    """The dual scan can concern this read: the setting is not "off", or the
    measurement being continued was started as a dual scan ("off" means no NEW
    dual scan; a measurement continues the way it was started)."""
    return switched_on(settings) or started_as(main_ti3) == "dual"


def asked_for(settings: Any, filter_code: "str | None",
              condition_offered: bool = True) -> bool:
    """The person asked for a dual scan: "always", or M1 / M2 chosen where the
    module shows that choice (Manual). Everybody else hears nothing of it."""
    ch = choice(settings)
    if ch == CHOICE_OFF:
        return False
    if ch == CHOICE_ALWAYS:
        return True
    return bool(condition_offered) and _chosen(filter_code) in ("M1", "M2")


def _code(filter_code: "str | None") -> "str | None":
    return (str(filter_code).strip().lower() if filter_code is not None
            else None)


def _chosen(filter_code: "str | None") -> str:
    """The condition the filter row's value means (the polariser and D65: M0,
    they are no choice of a condition)."""
    return FILTER_CHOICE.get(_code(filter_code), "M0")


def started_as(main_ti3) -> str:
    """How the measurement *main_ti3* was started: "dual" (its header has the
    dual record, or its pass record says it was a dual scan), "single" (it
    has readings and neither), or "" (no readings yet: a new measurement).
    4.3.54: under "m1_m2" this, not the condition chosen now, decides how a
    continued measurement goes on."""
    if not main_ti3:
        return ""
    from pathlib import Path
    main = Path(main_ti3)
    try:
        if not main.is_file() or not storage._has_readings(main):
            return ""
        if storage.read_dual_record(main).dual:
            return "dual"
        return "dual" if storage.pass_record_of(main) is not None else "single"
    except Exception:  # noqa: BLE001 - unreadable: as a new measurement
        return ""


def helper_can(caps: Iterable[str]) -> bool:
    """The engine knows the dual scan's files AND can drive the UV light."""
    caps = set(caps or ())
    return storage.CAPABILITY in caps and storage.DEVICE_CAPABILITY in caps


#: what the Measure tab passes as the model when it knows the instrument is
#: not an i1Pro 2 without a name for it (the USB connection, or the
#: person's answer: :mod:`workflow.dual_scan.instrument_model`)
NOT_I1PRO2 = "<not an i1Pro 2>"


def _known_i1pro2(reported_model: "str | None") -> bool:
    from core.measure_pace import model_key
    return bool(reported_model) and reported_model != NOT_I1PRO2 and \
        model_key(reported_model) == "i1pro2"


def other_instrument(reported_model: "str | None") -> bool:
    """The instrument is known, and it is not an i1Pro 2."""
    from core.measure_pace import model_key
    if reported_model == NOT_I1PRO2:
        return True
    key = model_key(reported_model) if reported_model else None
    return key is not None and key != "i1pro2"


@dataclass(frozen=True)
class Plan:
    """What START does about the dual scan.

    *dual*: pass :meth:`args` (and drop ``-F``); *refusal*: a reason the
    measurement must not start (``"filter_not_dual"`` or a
    :data:`REASONS` id); *why_not*: for the app log only."""
    dual: bool
    chosen: str = "M0"
    refusal: str = ""
    choice: "ScaleChoice | None" = None
    white: str = "instrument"
    why_not: str = ""
    #: the measurement to continue is a dual scan whose M1 / M2 ended: its
    #: condition files no longer belong to its readings, so the engine's
    #: resume cannot take them up again (chromiq_chartread.c cq_cond_resume)
    #: and Continue Measurement reads the rest as M0 (review of 2026-11-18,
    #: M-1). The dual arguments are still passed: the engine refuses a dual
    #: measurement continued without them (mixed_scan_kind).
    ended_before: bool = False
    #: 4.3.49: the strips of the measurement to continue that have M0 only
    #: (``m0_only_strips``); Continue Measurement takes the reader to them
    #: and reads them again with both passes
    m0_only: "tuple[str, ...]" = ()
    #: 4.3.54: the dual scan is on but this read is an ordinary single scan
    #: of an i1Pro 2 (*why_not* "m0_chosen", "guided", "single_record" or
    #: "cal_chart"): the filter row is the condition choice, so it is not
    #: sent as -F (an i1Pro 2 refuses every -F). 2026-12-28: set only when the
    #: instrument is KNOWN to be an i1Pro 2, or M1 / M2 was chosen; for
    #: everybody else the command line is the one without the dual scan.
    single_i1pro2: bool = False
    #: 2026-12-28: the setting is "off", and the measurement being continued was
    #: started as a dual scan, so it goes on as one (the note says so)
    continues_off: bool = False

    def args(self) -> "list[str]":
        if not self.dual or self.choice is None:
            return []
        return storage.helper_args(self.choice, self.white, self.chosen)


def plan_for(settings: Any, caps: Iterable[str], reported_model: "str | None",
             filter_code: "str | None", main_ti3=None,
             choice: "ScaleChoice | None" = None,
             condition_offered: bool = True) -> Plan:
    """The dual scan's plan for one START (see the module docstring).
    *main_ti3*: the measurement this read continues (None: a new one);
    *choice*: the factor (default: the standard one); *condition_offered*:
    the module shows a condition choice (Manual's filter row). Guided has
    none: under "m1_m2" it reads a single pass (no choice = M0; the owner,
    2026-11-21: "make it single pass in guided only and leave the condition
    choice and in turn the dual scan to manual module"); under "always" it
    keeps the dual scan."""
    kind = started_as(main_ti3)
    on = switched_on(settings)
    if not on and kind != "dual":
        return Plan(False, why_not="off")
    code = _code(filter_code)
    chosen = _chosen(code)
    known_i1pro2 = _known_i1pro2(reported_model)
    if kind != "dual" and not asked_for(settings, code, condition_offered):
        # 2026-12-28: nobody asked for a dual scan. The read is the one made with
        # the dual scan off: no refusal (the polariser, D65), no question, and
        # -F as the row says. One exception, on an instrument known to be an
        # i1Pro 2: M0 set in the row is the condition choice, so "-F n" is not
        # sent to an instrument that refuses every -F.
        why = ("guided" if not condition_offered else
               "other_filter" if code in NOT_DUAL_FILTERS else "m0_chosen")
        return Plan(False, "M0", why_not=why,
                    single_i1pro2=known_i1pro2 and chosen == "M0"
                    and code not in NOT_DUAL_FILTERS)
    if not helper_can(caps):
        return Plan(False, why_not="helper")
    if other_instrument(reported_model):
        return Plan(False, why_not="other_instrument")
    if code in NOT_DUAL_FILTERS:
        return Plan(False, refusal="filter_not_dual")
    # 4.3.54: the run's own record decides a continued measurement (review S1,
    # "a run continues the way it was started"); only a new one goes by the
    # setting and the condition chosen now
    if kind == "single":
        return Plan(False, chosen, why_not="single_record", single_i1pro2=True)
    choice = choice or ScaleChoice.standard()
    white = "instrument"
    if ended_before(main_ti3) and not storage.read_dual_record(
            main_ti3).dual:
        # a dual measurement whose header the engine rewrote without the
        # dual record on a Continue after M1 / M2 ended (measured on screen,
        # 2026-11-18): not a single-scan measurement to refuse; it goes on as
        # M0 (the engine's own "mixed"), and the note says so
        return Plan(True, chosen, choice=choice, white=white,
                    ended_before=True, continues_off=not on)
    guard = storage.start_guard(main_ti3, True, choice, white)
    if guard == "mixed_factor":
        cont = storage.continuation_choice(main_ti3)
        if cont is not None:
            choice, white = cont
            guard = storage.start_guard(main_ti3, True, choice, white)
    if guard:
        return Plan(False, refusal=guard)
    return Plan(True, chosen, choice=choice, white=white,
                ended_before=ended_before(main_ti3),
                m0_only=tuple(m0_only_strips(main_ti3)), continues_off=not on)


def ended_before(main_ti3) -> bool:
    """*main_ti3* is a dual measurement whose header no longer says so: a
    Continue after M1 / M2 ended was written by 4.3.48 or earlier without
    the dual record (its pass record still says it was a dual scan). The
    engine continues such a file as M0 only ("mixed"), and M1 / M2 cannot
    come back. Since 4.3.49 the engine keeps the record of every dual
    measurement (``m0_only_strips``), so nothing else is "ended"."""
    if not main_ti3:
        return False
    from pathlib import Path
    main = Path(main_ti3)
    try:
        if not main.is_file() or not storage._has_readings(main):
            return False
        if storage.read_dual_record(main).dual:
            return False
        return storage.pass_record_of(main) is not None
    except Exception:  # noqa: BLE001 - unreadable: say nothing new
        return False


def m0_only_strips(main_ti3, strip_of=None) -> "list[str]":
    """4.3.49: the strips of *main_ti3* that have M0 only while the others
    keep their M1 and M2 (from the files: the partial pair, or for a dual
    measurement without any pair every read strip). Continue Measurement
    reads them again with both passes."""
    from workflow import i1pro3_conditions as ic
    return ic.strips_of(ic.m0_only_locs(main_ti3), strip_of)


def single_scan_refusal(settings: Any, caps: Iterable[str],
                        reported_model: "str | None", main_ti3) -> str:
    """A single-scan START on a dual measurement: ``"mixed_scan_kind"``, else
    "". Asked only where the dual scan does not apply but the engine could
    have done it, so an app without the Beta is unchanged."""
    if not helper_can(caps):
        return ""
    return storage.start_guard(main_ti3, False) or ""


def without_filter(extra_args: str) -> str:
    """*extra_args* (chartread's extra arguments, one string) with ``-F``
    and its value taken out: the dual scan records the row's choice instead
    of sending it."""
    import shlex
    if not extra_args:
        return extra_args
    try:
        toks = shlex.split(extra_args)
    except ValueError:
        return extra_args
    out: "list[str]" = []
    skip = False
    for t in toks:
        if skip:
            skip = False
            continue
        if t == "-F":
            skip = True
            continue
        if t.startswith("-F") and len(t) > 2:
            continue
        out.append(t)
    return shlex.join(out)


# ---------------------------------------------------------------------------
# The engine's events, in words
# ---------------------------------------------------------------------------

#: refusals of a second pass that a wrong cut of the FIRST pass brings about (4.3.149)
LAMP_CUT_REASONS = frozenset({"uv_pass_short", "uv_pass_too_fast", "uv_pass_count",
                              "uv_pass_misaligned", "uv_pass_wrong_strip"})


def reason_id(why: str) -> str:
    """The :data:`REASONS` id behind an engine ``why`` ("dual_uv_tile_dark",
    "dual_dual_needs_ruler", "dual_high_resolution", "uv_pass_short"), or ""."""
    w = str(why or "").strip()
    for cand in (w, w[5:] if w.startswith("dual_") else ""):
        if cand and cand in REASONS:
            return cand
    if w == "mixed":
        return "mixed_scan_kind"
    return ""


def reason_sentence(why: str) -> str:
    """The sentence for an engine ``why``, translated. A reason without a
    sentence of its own (an engine newer than this app) gets a plain one
    that never shows the id itself: the id goes to the app log (review of
    2026-11-18, S-4)."""
    rid = reason_id(why)
    if rid:
        return tr(REASONS[rid])
    import logging
    logging.getLogger(__name__).warning(
        "dual scan: the engine gave a reason without a sentence: %r", why)
    return tr(
        "Something unexpected happened while ChromIQ worked out M1 and M2, "
        "so it stops working them out for this measurement. The app's log "
        "file has the details for the ChromIQ project.")


def note_sentence(note: str) -> str:
    return tr(NOTES[note]) if note in NOTES else ""


def what_it_is_for(chosen: str, *, where: str = "note", verifying: bool = False,
                   merging: bool = False) -> str:
    """What the M1 and M2 of this measurement are for, one sentence that is
    true for its run type (review 5, 2026-12-29: in a verification the note
    said that the profile is made from M1).

    *chosen*: the condition chosen in the filter row, by its name. *where*:
    "note" (before START), "strips" / "patches" (the log), "table" (the
    table's panel). *merging*: the run also uses its pre-conditioning data,
    which Build Profile puts together with the measurement's own M0 only
    (``i1pro3_conditions.choices_for``). A calibration has no dual scan."""
    if verifying:
        # by the build record: i1pro3_conditions.profile_readings
        return tr("A verification is judged in the condition its profile was "
                  "built from.")
    if merging:
        return tr("The profile is made from M0, because this run also uses the "
                  "measurement data from the pre-conditioning profile.")
    if where == "strips":
        text = tr("Build Profile is set to {chosen} once every strip has both passes.")
    elif where == "patches":
        text = tr("Build Profile is set to {chosen} once every patch has M1 and M2.")
    elif where == "table":
        text = tr("Build Profile starts at {chosen}, the condition chosen in the "
                  "filter row.")
    else:
        text = tr("The profile is made from {chosen}.")
    return text.format(chosen=chosen)


def source_word(source: str) -> str:
    return tr("refined") if source == REFINED_SOURCE else tr("standard")


def is_dual_conditions_event(ev: dict) -> bool:
    return bool(ev.get("active")) and bool(ev.get("dual"))


def ends_dual(ev: dict) -> bool:
    """A conditions event that ends M1 / M2 of a dual session (``why``
    "dual_..." or "mixed"); the i1Pro 3 Beta's own reasons are not."""
    if ev.get("active"):
        return False
    why = str(ev.get("why") or "")
    return why.startswith("dual_") or why == "mixed"


def calibration_ok(ev: dict) -> bool:
    return bool(ev.get("ok"))


def switch_label() -> str:
    """The setting in Preferences > Measurement, as it is named everywhere: the
    group's title and the row's name (4.3.138)."""
    return tr("Save M0, M1 and M2: X-Rite i1Pro 2")


def where_label() -> str:
    return tr("Preferences > Measurement")
