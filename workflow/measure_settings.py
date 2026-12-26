"""Which Measure-tab settings belong to a target, and how to read them back.

Specification: ``docs/design/per_target_settings.md`` §5 puts the Measure tab in
scope; Knut added it (*"measure tab must be included"*) after two of his own
reports came from exactly these controls — the ``-N`` that survived from an
earlier session, and the resume tick that disagreed with itself.

**Why this is not the Create Chart registry.** Only Create Chart is built from
``ParameterWidget``, which knows its own flag, value and enabled-state; that is
what makes ``workflow.per_target_settings`` able to discover its parameters. The
Measure tab is plain Qt controls plus one enumerable list, so it needs its own
reader — same store, different way of reaching the screen.

**The drift guard is the point.** ``MEASURE_CONTROLS`` is hand-written, which is
exactly the shape of mistake that has cost this project several faults. So
``tests/test_measure_settings.py`` checks it against ``MeasureParams``: a field
added there that nobody maps here fails the suite, rather than being silently
absent from every target's stored settings.
"""
from __future__ import annotations

from typing import Any

#: Fields of :class:`MeasureParams` that are NOT user settings, with the reason.
#: Listed so the drift test can tell "deliberately not stored" from "forgotten".
NOT_A_SETTING = {
    "ti1_path":      "the chart being measured, not a preference",
    "extra_args":    "assembled from the chartread options below",
    "engine_helper": "the bundled binary's path — an installation detail",
    "engine_replay": "a developer replay script",
    "instrument":    "which instrument is plugged in, not a property of the run",
    "cal_auto_retries": "a Preferences value, global by §1.1",
    "engine_safenet":   "a Preferences value, global by §1.1",
    "engine_xy_chart":  "a Preferences (Beta) value, global by §1.1",
    "engine_i1pro2_lights": ("a Preferences (Beta) value, global by §1.1 "
                             "(the i1Pro 2 lights, 2026-11-13)"),
    "engine_lights_signals": ("a Preferences (Beta) value, global by §1.1 "
                              "(the lights' result signals, 2026-11-13)"),
    "engine_lights_during_reading": ("a Preferences (Beta) value, global by "
                                     "§1.1 (the lights during a reading, "
                                     "2026-11-13)"),
    "engine_lights_red_at_once": ("a Preferences (Beta) value, global by §1.1 "
                                  "(the opt-in red at once, 4.3.130, 4.3.131)"),
    "engine_lights_quiet_s": ("a Preferences (Beta) value, global by §1.1 "
                              "(the i1Pro 2's quiet time before a reading, "
                              "4.3.52)"),
    "engine_waits_ms": ("Preferences (Beta) values, global by §1.1 (the "
                        "waits around a reading, core/instrument_waits.py, "
                        "4.3.53)"),
    "engine_ruler_check": ("a Preferences (Beta) value, global by §1.1 "
                           "(the ruler check, 2026-11-14)"),
    "engine_margin_tolerance": ("a Preferences (Beta) value, global by §1.1 "
                                "(the margin tolerance, 2026-11-16)"),
    "engine_dual_args": ("worked out at every Start from a Preferences "
                         "(Beta) value, global by §1.1, and the Measure "
                         "tab's filter row (the i1Pro 2 dual scan, "
                         "2026-11-18)"),
    "engine_condition_dir": ("worked out at every Start from a Preferences "
                             "(Beta) value, global by §1.1, and the run's "
                             "folder (M0, M1 and M2 from one scan, "
                             "2026-11-15)"),
    "page_pause":       ("a Preferences value, global by §1.1 (the pause "
                         "between pages, 4.3.10)"),
    "gesture_args":     ("the instrument button shortcuts, a Preferences "
                         "value, global by §1.1 (4.3.14)"),
    "high_res":      ("the UI drives -H through the chartread option 'highres', "
                      "so it is stored as chartread.highres; this dataclass "
                      "field is a second route that nothing on screen sets"),
    "disable_bidir": "derived from the bidirectional choice below",
    "force_bidir":   "derived from the bidirectional choice below",
    "stock_reader_cannot_read": ("a property of the chart, not a preference — "
                                 "read from TARGET_INSTRUMENT at Start (#159)"),
    "external_values": ("a property of the chart, not a preference — ChromIQ "
                        "reads a CR30 itself and supplies the values (#159)"),
    "stock_cannot_read_chart": ("a property of the chart, not a preference: "
                                "set at Start from its labels (#182 "
                                "5965589190)"),
    "stock_cannot_follow_names": ("a property of the chart, not a preference: "
                                  "set at Start from its patch names (4.3.94, "
                                  "crismi2 #129)"),
}

#: setting key -> the manual-mode attribute on the tab that holds it.
#: Manual only: Guided is a way of *choosing* these, and it fills the same
#: underlying reading — the same rule Create Chart follows.
MEASURE_CONTROLS: "dict[str, str]" = {
    "suppress_warnings":   "_m_suppress_cb",
    "wrong_strip_check":   "_m_wrong_strip_cb",
    "disable_initial_cal": "_m_nocal_cb",
    "patch_by_patch":      "_m_pbp_cb",
    "resume":              "_m_resume_cb",
    "bidirectional":       "_m_bidir_combo",
    # Knut's beta.3 bug-test (2026-08-11): these lived outside the store and
    # so followed the user from run to run. The two Instrument-port spins are
    # separate widgets (Guided and Manual each have one), so both are stored;
    # the Live-preview controls exist once per module and the modules are
    # deliberately independent (#44), so each set is stored under its own key.
    "instrument_port":         "_instr_spin",
    "instrument_port_manual":  "_m_instr_spin",
    "bidirectional_auto":      "_m_bidir_auto_cb",
    "show_overlay":            "_overlay_cb",
    "view_mode_guided":        "_g_overlay_mode",
    "only_measured_guided":    "_g_only_measured",
    "aim_help_guided":         "_g_aim_help",
    "patch_tile_guided":       "_g_patch_tile",
    "view_mode_manual":        "_m_overlay_mode",
    "only_measured_manual":    "_m_only_measured",
    "aim_help_manual":         "_m_aim_help",
    "patch_tile_manual":       "_m_patch_tile",
    # Sebastian's are-you-certain audit (2026-08-11): the GUIDED module's
    # toggles are their own widgets, not mirrors of Manual's — the same
    # independent-widget trap the Build Profile tab had.
    # #182 (Knut, 2026-09-18, B8-388): *"'Save measurement report' parameter is
    # also remembered as all other settings are remembered for a run."* One
    # widget, shared by Guided, Manual and Import, because one report is
    # written whichever of the three finished the measurement.
    "save_measurement_report":    "_save_report_cb",
    "suppress_warnings_guided":   "_suppress_cb",
    "wrong_strip_check_guided":   "_wrong_strip_cb",
    "disable_initial_cal_guided": "_nocal_cb",
    "patch_by_patch_guided":      "_pbp_cb",
    "bidirectional_guided":       "_bidir_combo",
    "bidirectional_auto_guided":  "_bidir_auto_cb",
}


def _read(widget) -> "tuple[bool, Any] | None":
    """``(enabled, value)`` for a control, or None when it is not on screen."""
    if widget is None:
        return None
    if hasattr(widget, "isChecked"):
        return True, bool(widget.isChecked())
    if hasattr(widget, "currentData"):
        return True, widget.currentData()
    if hasattr(widget, "value"):
        return True, widget.value()
    if hasattr(widget, "text"):
        return True, widget.text()
    return None


def _write(widget, value) -> None:
    if widget is None:
        return
    if hasattr(widget, "setChecked"):
        widget.setChecked(bool(value))
    elif hasattr(widget, "findData"):
        i = widget.findData(value)
        if i >= 0:
            widget.setCurrentIndex(i)
    elif hasattr(widget, "setValue"):
        widget.setValue(value)
    elif hasattr(widget, "setText"):
        widget.setText("" if value is None else str(value))


#: The FD-9's own two controls (PR #213, a Beta). Stored ONLY for an FD-9
#: chart while FD-9 support is on (review M1, per_target_settings.md): with it
#: off, or for any other chart, a target's record is exactly what 4.3.21
#: wrote, so no meta.json is rewritten because of the FD-9.
FD9_CONTROLS: "dict[str, str]" = {
    "fd9_resume":         "_fd9_resume",
    "fd9_condition":      "_fd9_condition",
}


def _fd9_target(tab: Any) -> bool:
    ask = getattr(tab, "_is_fd9_target", None)
    try:
        return bool(callable(ask) and ask())
    except Exception:  # noqa: BLE001
        return False


#: Every key the FD-9 (Beta) may have stored in a target's record, the
#: contributor's early "fd9_research" included.
FD9_STORED_KEYS = (*FD9_CONTROLS, "fd9_research")


def carry_fd9_keys(tab: Any, wanted: "dict[str, dict]",
                   stored: "dict[str, dict] | None") -> "dict[str, dict]":
    """*wanted* with the FD-9 keys of *stored* carried through UNCHANGED while
    this tab has no FD-9 controls (FD-9 support off, review r1 F6).

    With the Beta off, `apply` leaves those keys alone and `snapshot` cannot
    produce them, so without this the next write of a target measured with the
    FD-9 dropped them: a meta.json rewritten because of the FD-9, the record
    gone when the Beta is turned on again. With the Beta on the tab writes its
    own FD-9 keys (`snapshot`), as before."""
    if getattr(tab, "_fd9_condition", None) is not None or not stored:
        return wanted
    carried = {k: stored[k] for k in FD9_STORED_KEYS if k in stored}
    if not carried:
        return wanted
    return {**wanted, **carried}


#: Only these strips (the i1iO table, a Beta, 2026-11-29): the field's TEXT, stored per target
#: only while the field exists (a table chart was loaded with the Beta on) and holds a line;
#: never the tick, never in the defaults or presets. Without the field the target's record is
#: carried through unchanged (as the FD-9's keys), so no meta.json is rewritten because of it.
ONLY_STRIPS_KEY = "i1io_only_strips"


def carry_only_strips_key(tab: Any, wanted: "dict[str, dict]",
                          stored: "dict[str, dict] | None") -> "dict[str, dict]":
    """*wanted* with the stored Only these strips record carried through while the tab has no
    such field (the Beta off, or no table chart loaded in this session yet)."""
    has = getattr(tab, "_only_strips_widgets", None)
    try:
        exists = bool(callable(has) and has())
    except Exception:  # noqa: BLE001
        exists = False
    if exists or not stored or ONLY_STRIPS_KEY not in stored:
        return wanted
    return {**wanted, ONLY_STRIPS_KEY: stored[ONLY_STRIPS_KEY]}


#: Aim at (the i1iO table, a Beta, 2026-11-29): "centres" or "corners", stored per target only
#: while the box exists (a table chart was loaded with the Beta on); without it the target's
#: record is carried through unchanged, as the Only these strips key
AIM_AT_KEY = "i1io_table_aim_at"

#: F1a (Knut, 2026-11-30): the verification store's record of its profile's measurement mode
#: (``workflow.verify_mode.RECORD_KEY``)
VERIFY_MODE_KEY = "profile_mode"


def carry_aim_at_key(tab: Any, wanted: "dict[str, dict]",
                     stored: "dict[str, dict] | None") -> "dict[str, dict]":
    """*wanted* with the stored Aim at record carried through while the tab has no such box."""
    has = getattr(tab, "_aim_at_widgets", None)
    try:
        exists = bool(callable(has) and has())
    except Exception:  # noqa: BLE001
        exists = False
    if exists or not stored or AIM_AT_KEY not in stored:
        return wanted
    return {**wanted, AIM_AT_KEY: stored[AIM_AT_KEY]}


def snapshot(tab: Any) -> "dict[str, dict]":
    """What the Measure tab would store for the selected target, right now."""
    out: "dict[str, dict]" = {}
    for key, attr in MEASURE_CONTROLS.items():
        got = _read(getattr(tab, attr, None))
        if got is not None:
            out[key] = {"enabled": got[0], "value": got[1]}
    if _fd9_target(tab):
        for key, attr in FD9_CONTROLS.items():
            got = _read(getattr(tab, attr, None))
            if got is not None:
                out[key] = {"enabled": got[0], "value": got[1]}
    strips = getattr(tab, "_only_strips_for_store", None)
    if callable(strips):
        try:
            rec = strips()
        except Exception:  # noqa: BLE001 - a Beta's record, never the store
            rec = None
        if rec:
            out[ONLY_STRIPS_KEY] = rec
    aim = getattr(tab, "_aim_at_for_store", None)
    if callable(aim):
        try:
            rec = aim()
        except Exception:  # noqa: BLE001 - a Beta's record, never the store
            rec = None
        if rec:
            out[AIM_AT_KEY] = rec
    # …and every chartread option of BOTH modules, which the tab already
    # keeps as lists — enumerable, so they cannot be forgotten. Guided and
    # Manual are separate rows on screen, so each set is stored under its
    # own prefix (Sebastian's audit: only the Guided list was stored).
    for prefix, attr in (("chartread", "_chartread_opts"),
                         ("chartread_manual", "_m_chartread_opts")):
        for opt in getattr(tab, attr, []) or []:
            cb, w = getattr(opt, "checkbox", None), getattr(opt, "widget", None)
            if cb is None:
                continue
            rec: dict = {"enabled": bool(cb.isChecked())}
            got = _read(w)
            if got is not None:
                rec["value"] = got[1]
            out[f"{prefix}.{opt.key}"] = rec
    return out


def apply(tab: Any, stored: "dict[str, dict]") -> "list[str]":
    """Put ``stored`` on screen. Returns the keys it did not recognise.

    Unknown keys are reported rather than raised: a target stored before an
    option was renamed must still open (§7 A).
    """
    unknown: list[str] = []
    opts = {f"chartread.{o.key}": o
            for o in (getattr(tab, "_chartread_opts", []) or [])}
    opts.update({f"chartread_manual.{o.key}": o
                 for o in (getattr(tab, "_m_chartread_opts", []) or [])})
    # LEGACY KEYS FROM BEFORE THE MODULES SPLIT (#160, data safety).
    #
    # `chartread_manual.*` first shipped in v4.0.0-beta.4; `measure_settings`
    # itself shipped in v3.14.8-beta.173. Every run written in that window
    # stored the five advanced options as `chartread.<key>` ONLY — Guided owned
    # them then. Guided no longer does, so without this those keys would be
    # "unknown": the target's own stored choice would be ignored, whatever the
    # PREVIOUS target left on screen would stay (the §4 leak
    # `load_target_settings` exists to prevent), and the next save would rewrite
    # meta.json without them — losing the user's record. Route them to the
    # Manual twin, which is where those options live now, unless the file
    # already carries one.
    stored = dict(stored or {})
    # The FD-9's keys: put back when this tab has the FD-9 controls (FD-9
    # support on), and otherwise left alone, never "unknown" (§7 A). The
    # "fd9_research" key of the contributor's early builds is dropped: the
    # FD-9 chart itself selects the driver.
    stored.pop("fd9_research", None)
    # Only these strips: put on screen by the tab itself (`_only_strips_from_record`)
    stored.pop(ONLY_STRIPS_KEY, None)
    # Aim at: put on screen by the tab itself (`_aim_at_from_record`)
    stored.pop(AIM_AT_KEY, None)
    # F1a: the record of the profile's measurement mode (a verification store only), read by
    # the tab itself (ui/verify_mode_ui.py); never a control
    stored.pop(VERIFY_MODE_KEY, None)
    for key, attr in FD9_CONTROLS.items():
        rec = stored.pop(key, None)
        if isinstance(rec, dict) and getattr(tab, attr, None) is not None:
            _write(getattr(tab, attr), rec.get("value"))
    for key in [k for k in stored if k.startswith("chartread.")]:
        suffix = key.split(".", 1)[1]
        manual_key = f"chartread_manual.{suffix}"
        if key not in opts and manual_key in opts and manual_key not in stored:
            stored[manual_key] = stored[key]
    # The two modules mirror their shared controls, so restoring one module's
    # stored value would otherwise write it into the other's — see the note in
    # `TabMeasure._link_mode_controls`. Each module gets its own record back.
    had_suspend = getattr(tab, "_suspend_linking", False)
    tab._suspend_linking = True
    try:
        _apply_defaults_of_new_settings(tab, stored)
        _apply_records(tab, stored, opts, unknown)
        _finish_half_covered_pairs(tab, stored, opts)
    finally:
        tab._suspend_linking = had_suspend
    return unknown


#: Settings a record written before they existed cannot name: (Manual key, Guided key, the
#: saved default's key). 4.3.129: the wrong strip check.
NEW_SETTINGS = (("wrong_strip_check", "wrong_strip_check_guided", "measure_wrong_strip_check"),)


def _apply_defaults_of_new_settings(tab: Any, stored: dict) -> None:
    """A target stored before a setting existed opens on the user's saved default for it, not on
    what the previous target left on screen (docs/design/per_target_settings.md section 4)."""
    settings = getattr(tab, "_settings", None)
    for m_key, g_key, default_key in NEW_SETTINGS:
        if not stored or m_key in stored or g_key in stored:
            continue
        value = settings.get(default_key, True) if settings is not None else True
        for key in (m_key, g_key):
            _write(getattr(tab, MEASURE_CONTROLS[key], None), value)


def _finish_half_covered_pairs(tab: Any, stored: dict, opts: dict) -> None:
    """Give BOTH halves of a linked pair the value the record carried for one.

    Suspending the mirror is right when the record speaks for both modules —
    each gets its own stored value back. It is wrong when the record speaks for
    only one, which is the common case: `resume` has no Guided key at all, and
    any file written before a key existed carries just the one half. The mirror
    used to cover that; without it the other half kept whatever the PREVIOUS
    target left on screen, which is the §4 leak the per-target store exists to
    prevent (docs/design/per_target_settings.md) — and the next save filed the
    leaked value as this target's own.

    So: both halves stored → each keeps its own; one half stored → the other
    follows it; neither stored → untouched, and `load_target_settings` restores
    the defaults for a record that is empty altogether.
    """
    attr_of = dict(MEASURE_CONTROLS)
    key_of = {attr: key for key, attr in attr_of.items()}
    for a_attr, b_attr in getattr(tab, "_LINKED_PAIRS", ()) or ():
        a_key, b_key = key_of.get(a_attr), key_of.get(b_attr)
        a_has, b_has = (a_key in stored), (b_key in stored)
        if a_has == b_has:
            continue                       # both spoken for, or neither
        src, dst_attr = (stored[a_key], b_attr) if a_has else (stored[b_key], a_attr)
        _write(getattr(tab, dst_attr, None), src.get("value"))

    # The chartread option rows are paired by KEY, not by attribute — tolerance
    # is the one both modules still own, and the legacy migration deliberately
    # leaves it alone (it belongs to both), so a pre-beta.4 record carries only
    # the Guided half of a number that goes to the instrument.
    for key, opt in opts.items():
        prefix, _, suffix = key.partition(".")
        twin_key = (f"chartread_manual.{suffix}" if prefix == "chartread"
                    else f"chartread.{suffix}")
        if key not in stored or twin_key in stored or twin_key not in opts:
            continue
        rec, twin = stored[key], opts[twin_key]
        if "value" in rec:
            _write(getattr(twin, "widget", None), rec["value"])
        cb = getattr(twin, "checkbox", None)
        if cb is not None:
            cb.setChecked(bool(rec.get("enabled", False)))
    return None


def _apply_records(tab: Any, stored: dict, opts: dict,
                   unknown: "list[str]") -> None:
    for key, rec in stored.items():
        if not isinstance(rec, dict):
            unknown.append(key)
            continue
        if key.startswith("chartread.") and key not in opts:
            continue          # migrated above; not an error, and not dropped
        if key in MEASURE_CONTROLS:
            _write(getattr(tab, MEASURE_CONTROLS[key], None), rec.get("value"))
        elif key in opts:
            opt = opts[key]
            if "value" in rec:
                _write(getattr(opt, "widget", None), rec["value"])
            cb = getattr(opt, "checkbox", None)
            if cb is not None:
                cb.setChecked(bool(rec.get("enabled", False)))
        else:
            unknown.append(key)
