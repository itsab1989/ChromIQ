"""A VERIFICATION STARTS ON ITS PROFILE'S MEASUREMENT MODE (F1a, Knut, 2026-11-30).

``docs/design/per_target_settings.md`` F1a: when a verification is measured, the
Measure tab pre-selects the measurement mode (M0, M1, M2) its profile run was
built from. The value lives in the verification's own store (F1 stands), the
setting stays fully changeable, and a window says so when the person sets, or
is about to measure in, a mode that differs from the profile's.

This module is the RULES, with no widget: which mode the profile was built from
(:func:`profile_mode_of`), what the mode control is set to for it
(:func:`decide`), what the verification's store keeps about it
(:data:`RECORD_KEY`, :func:`should_preselect`, :func:`record_for_save`) and
when a window asks (:func:`needs_warning`). The Measure tab's glue is
``ui/verify_mode_ui.py``.

THE PROFILE'S MODE is read from ``profile_build["measurement_mode"]``
(`workflow.measurement_mode`, recorded by every build since 4.3.76, Beta on or
off), never from the Beta's ``measurement_condition`` key, which says "M0" where
the readings do not say. It counts only while it belongs to the profile that is
there now: the record names the file and its size and SHA-256
(`workflow.check_colorimetry.fingerprint`), and a profile put back from old/,
copied in or rebuilt without a record is "not known" (CHALLENGE S1).

NOTHING HERE TOUCHES A PROFILING RUN, A CALIBRATION OR A NEW RUN: the tab asks
only for a store that is a verification store (CHALLENGE S3), and a Profiling,
Calibration or New run measurement is byte for byte what it was
(``tests/test_verify_mode_changes_nothing_else.py``).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

#: The verification store's key (``measure_settings[RECORD_KEY]``, in
#: ``runs/runN/verifications/meta.json``): ``{"profile": "M1", "set": "M1",
#: "by": "app"|"person", "accepted": "M0"}``. Only ever written into a
#: verification store.
RECORD_KEY = "profile_mode"

#: who set the mode control (the record's ``by``)
BY_APP = "app"
BY_PERSON = "person"

#: the modes a profile can name (``measurement_mode.MODES``)
KNOWN = ("M0", "M1", "M2", "M3")
#: the modes the pre-selection and the windows deal with; M3 (the polariser)
#: is shown in the line only (no instrument family ChromIQ pre-selects for has it)
SETTABLE = ("M0", "M1", "M2")

#: the Manual "Spectral filter type (-F)" row for a mode: (ticked, -F value);
#: M0 is the row OFF, the instrument's normal mode and the factory state, so a
#: stock M0 user sees nothing change
ROW_FOR_MODE = {"M0": (False, None), "M1": (True, "5"), "M2": (True, "u")}

#: the -F value of each mode, for the names the -F list shows
#: (``measurement_condition.filter_choice_label``; CHALLENGE T1: one wording)
CODE_FOR_MODE = {"M0": "n", "M1": "5", "M2": "u", "M3": "p"}

#: chart families of the X-Rite i1Pro family (``data.patch_db.instrument_family_of``)
I1PRO_FAMILIES = ("i1", "p3")

#: what the tab has loaded (:class:`Situation`.kind)
KIND_FD9 = "fd9"          # an FD-9 chart with FD-9 support on (Beta)
KIND_TABLE = "table"      # an i1iO table chart with i1iO support on (Beta)
KIND_I1PRO = "i1pro"      # an i1Pro family chart read by hand
KIND_OTHER = "other"      # any other instrument, or no chart: no mode ChromIQ can set

#: why a mode cannot be set here (:class:`Decision`.why)
WHY_DUAL_OFF = "dual_off"            # an i1Pro 2 without the dual scan Beta
WHY_TABLE_NO_DUAL = "table_no_dual"  # the table, and its helper cannot do the dual scan


@dataclass(frozen=True)
class ProfileMode:
    """The mode the verification's profile run was built from.

    *mode*: "M0".."M3", ``measurement_mode.MIXED``, ``measurement_mode.NOT_RECORDED``
    or "" (no record, or a record of another file: built before 4.3.76, put
    back, copied in). *beta_key*: the Beta's ``measurement_condition`` of the
    same build ("" when it records none): the reports judge a verification in
    the profile's mode only by that key (measurement_report_limits.md §62.1)."""
    mode: str
    run_name: str = ""
    instrument: str = ""
    dual_scan: Any = None
    imported: bool = False
    beta_key: str = ""

    @property
    def known(self) -> bool:
        return self.mode in KNOWN

    @property
    def settable(self) -> bool:
        return self.mode in SETTABLE

    @property
    def from_i1pro2(self) -> bool:
        """The readings came from an X-Rite i1Pro 2 (a dual scan, a single
        scan, or an import naming it), which gives M1 and M2 only through
        the dual scan (CHALLENGE S4)."""
        if self.dual_scan is True:
            return True
        try:
            from core.measure_pace import model_key
            return model_key(self.instrument) == "i1pro2"
        except Exception:  # noqa: BLE001
            return False


def profile_mode_of(run) -> "ProfileMode | None":
    """The mode *run*'s profile was built from, or None when the run has no
    profile (nothing to verify, so nothing to say). Never raises."""
    try:
        icc = run.built_profile_icc()
        if not Path(icc).is_file():
            return None
    except Exception:  # noqa: BLE001
        return None
    name = getattr(run, "id", "") or Path(getattr(run, "dir", "")).name
    try:
        built = dict(getattr(run.load_meta(), "profile_build", None) or {})
    except Exception:  # noqa: BLE001
        built = {}
    from workflow.measurement_mode import MODE_KEY
    rec = built.get(MODE_KEY)
    if not isinstance(rec, dict) or not rec:
        return ProfileMode("", name)
    # S1: the record must be about THIS file, as it is now
    # (check_colorimetry.built_colorimetry: UNKNOWN_OTHER_FILE / UNKNOWN_CHANGED)
    if str(built.get("profile") or "") != Path(icc).name:
        return ProfileMode("", name)
    from workflow.check_colorimetry import fingerprint
    fp = fingerprint(icc)
    if (not fp or not built.get("profile_sha256")
            or built.get("profile_sha256") != fp["profile_sha256"]
            or built.get("profile_size") != fp["profile_size"]):
        return ProfileMode("", name)
    from workflow.i1pro3_conditions import BUILT_FROM_KEY
    beta = str(built.get(BUILT_FROM_KEY) or "").upper()
    return ProfileMode(str(rec.get("mode") or ""), name,
                       str(rec.get("instrument") or ""), rec.get("dual_scan"),
                       bool(rec.get("imported")), beta)


@dataclass(frozen=True)
class Situation:
    """What the verification will be measured with, as far as the tab can
    know before START. *dual_on*: Preferences > Beta's i1Pro 2 dual scan
    (with its parent option); *table_dual*: the helper can do the dual scan on
    the i1iO table (``i1io_table_dual``)."""
    kind: str
    dual_on: bool = False
    table_dual: bool = False
    #: the instrument model as far as the tab knows it before START
    #: (``core.measure_pace.model_key``: "i1pro3", "i1pro2", ...), else None
    model: "str | None" = None


@dataclass(frozen=True)
class Decision:
    """What the mode control is set to for the profile's mode.

    *action*: "set" (put *mode* on the control), "cannot" (the profile's mode
    cannot be set for this chart here, *why* says why) or "none" (nothing to
    set and nothing to warn about: unknown, mixed, M3, another instrument)."""
    action: str
    mode: str = ""
    why: str = ""

    @property
    def row(self) -> "tuple[bool, str | None] | None":
        return ROW_FOR_MODE.get(self.mode) if self.action == "set" else None


def decide(pm: "ProfileMode | None", situation: Situation) -> Decision:
    """The design's §1 table (DESIGN.md, CHALLENGE S4)."""
    if pm is None or not pm.settable:
        return Decision("none")
    mode = pm.mode
    if situation.kind == KIND_FD9:
        return Decision("set", mode)
    if situation.kind == KIND_TABLE:
        # the table reads with an i1Pro 2: M1 and M2 only through the dual scan
        if mode == "M0":
            return Decision("set", mode)
        if not situation.dual_on:
            return Decision("cannot", mode, WHY_DUAL_OFF)
        if not situation.table_dual:
            return Decision("cannot", mode, WHY_TABLE_NO_DUAL)
        return Decision("set", mode)
    if situation.kind == KIND_I1PRO:
        if mode == "M0" or situation.dual_on:
            return Decision("set", mode)
        # M1 / M2 without the dual scan: an i1Pro 2 has nothing for them. The instrument
        # known before START decides (review): an i1Pro 2 cannot, an i1Pro 3 can whatever
        # read the profile; unknown, the profile's own instrument decides (S4)
        if situation.model in ("i1pro3", "i1pro3plus"):
            return Decision("set", mode)
        if situation.model == "i1pro2" or (situation.model is None and pm.from_i1pro2):
            return Decision("cannot", mode, WHY_DUAL_OFF)
        return Decision("set", mode)
    return Decision("none")


def mode_of_row(ticked: bool, code: "str | None") -> "str | None":
    """The mode the Manual "Spectral filter type (-F)" row gives: off = the
    instrument's normal mode (M0 on the i1Pro family), else the -F value's
    condition (with the dual scan the same, ``session.FILTER_CHOICE``); None
    for the D65 filter, which is no ISO 13655 condition."""
    if not ticked or not code:
        return "M0"
    from workflow.measurement_condition import condition_for_filter
    return condition_for_filter(code)


def mode_of_code(code: "str | None") -> "str | None":
    """The mode of the -F a read would pass (None / no -F: M0)."""
    return mode_of_row(bool(code), code)


# ---------------------------------------------------------------------------
# The verification store's record
# ---------------------------------------------------------------------------

def should_preselect(stored: "dict | None") -> bool:
    """CHALLENGE S7: pre-select when the verification's Measure store is
    empty (a new store, §4 S5), or when its record says the app set the
    mode (re-evaluated at every load, so a rebuilt profile moves it). An old
    store (settings, no record) and a record ``by: person`` are left alone:
    who chose an old store's value cannot be known, and START covers it."""
    if not stored:
        return True
    rec = stored.get(RECORD_KEY)
    return isinstance(rec, dict) and rec.get("by") == BY_APP


def record_for_save(record: "dict | None", control_mode: "str | None",
                    profile: str) -> "dict | None":
    """The record to store, worked out from the VALUES at save time
    (CHALLENGE S2): the control still holds what the app set = ``by: app``;
    anything else = ``by: person`` (which stays). ``accepted`` is dropped
    when the profile's mode changed. None: nothing to store (no record)."""
    if not isinstance(record, dict):
        return None
    out = dict(record)
    if out.get("profile") != profile:
        out.pop("accepted", None)
        out["profile"] = profile
    if out.get("by") == BY_APP and control_mode != out.get("set"):
        out["by"] = BY_PERSON
    if out.get("by") == BY_PERSON:
        out["set"] = control_mode or ""
    return out


def needs_warning(pm: "ProfileMode | None", chosen: "str | None",
                  record: "dict | None", keeps: "bool | None") -> bool:
    """Whether a window asks: the profile's mode and the chosen one are
    both known and differ, the person has not already accepted this one
    (S5), and the read will not keep the profile's mode anyway (B2: with
    "keep M0, M1 and M2" on, §62.1 judges in the profile's mode). *keeps*
    None = it may (the instrument is not known yet): the window asks, and
    says so."""
    if pm is None or not pm.settable or chosen not in KNOWN:
        return False
    if chosen == pm.mode or keeps is True:
        return False
    if isinstance(record, dict) and record.get("accepted") == chosen \
            and record.get("profile") == pm.mode:
        return False
    return True


def mode_label(mode: str) -> str:
    """A mode by the name the "Spectral filter type (-F)" list gives it
    (CHALLENGE T1), e.g. "M1: D50 daylight (with UV)"."""
    from workflow.measurement_condition import filter_choice_label
    code = CODE_FOR_MODE.get(str(mode or "").upper())
    return filter_choice_label(code) if code else str(mode or "")
