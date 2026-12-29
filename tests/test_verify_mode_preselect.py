"""F1a (Knut, 2026-11-30): a verification starts on its profile's measurement mode.

``docs/design/per_target_settings.md`` F1a; the rules ``workflow/verify_mode.py``, the Measure
tab's part ``ui/verify_mode_ui.py``. Every case of the design's table (DESIGN.md §1, §2, §3) and
of the coordinator's CHALLENGE.md (B1, B2, S1 to S9, T1, T2), offscreen. The on-screen proof is
in the session's report folder.
"""
from __future__ import annotations

import inspect
import json
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QSettings                        # noqa: E402
from PyQt6.QtWidgets import QApplication, QMessageBox     # noqa: E402

from core.argyll_runner import ArgyllRunner               # noqa: E402
from core.file_manager import FileManager, Project        # noqa: E402
from core.measurement_target import (RUN_TYPE_PROFILING,  # noqa: E402
                                     RUN_TYPE_VERIFICATION)
from core.settings import AppSettings                     # noqa: E402
from workflow import verify_mode as V                     # noqa: E402
from workflow.check_colorimetry import fingerprint       # noqa: E402

I1PRO3 = "X-Rite i1Pro 3"
I1PRO2 = "X-Rite i1Pro 2"
MUNKI = "X-Rite ColorMunki"


# ---------------------------------------------------------------------------
# 1. the rules, without a widget
# ---------------------------------------------------------------------------

def _pm(mode, instrument=I1PRO3, dual=None, beta=""):
    return V.ProfileMode(mode, "run1", instrument, dual, False, beta)


HAND = V.Situation(V.KIND_I1PRO, dual_on=False)
HAND_DUAL = V.Situation(V.KIND_I1PRO, dual_on=True)
TABLE = V.Situation(V.KIND_TABLE, dual_on=True, table_dual=True)
TABLE_NO_CAP = V.Situation(V.KIND_TABLE, dual_on=True, table_dual=False)
TABLE_DUAL_OFF = V.Situation(V.KIND_TABLE, dual_on=False, table_dual=True)
FD9 = V.Situation(V.KIND_FD9)
OTHER = V.Situation(V.KIND_OTHER)


@pytest.mark.parametrize("pm,sit,want", [
    # i1Pro 3 profile, read by hand: set, Beta or not
    (_pm("M0"), HAND, ("set", "M0", "")),
    (_pm("M1"), HAND, ("set", "M1", "")),
    (_pm("M2"), HAND, ("set", "M2", "")),
    (_pm("M1"), HAND_DUAL, ("set", "M1", "")),
    # i1Pro 2 dual scan profile: only with the dual scan Beta
    (_pm("M1", I1PRO2, True), HAND, ("cannot", "M1", V.WHY_DUAL_OFF)),
    (_pm("M2", I1PRO2, True), HAND_DUAL, ("set", "M2", "")),
    (_pm("M0", I1PRO2, True), HAND, ("set", "M0", "")),
    # i1Pro 2 single scan / an import naming an i1Pro 2 without a dual_scan field (S4)
    (_pm("M1", I1PRO2, False), HAND, ("cannot", "M1", V.WHY_DUAL_OFF)),
    (_pm("M1", I1PRO2, None), HAND, ("cannot", "M1", V.WHY_DUAL_OFF)),
    (_pm("M0", I1PRO2, False), HAND, ("set", "M0", "")),
    # the i1iO table (i1Pro 2 in the arm), S4
    (_pm("M0"), TABLE_DUAL_OFF, ("set", "M0", "")),
    (_pm("M1"), TABLE, ("set", "M1", "")),
    (_pm("M1"), TABLE_NO_CAP, ("cannot", "M1", V.WHY_TABLE_NO_DUAL)),
    (_pm("M2"), TABLE_DUAL_OFF, ("cannot", "M2", V.WHY_DUAL_OFF)),
    # the FD-9 (Beta on): its own list, every mode
    (_pm("M0", "FD-9"), FD9, ("set", "M0", "")),
    (_pm("M2", "FD-9"), FD9, ("set", "M2", "")),
    # another instrument: nothing (the verification's mode is not known)
    (_pm("M1"), OTHER, ("none", "", "")),
    # nothing known: nothing set
    (_pm("M3"), HAND, ("none", "", "")),
    (_pm("mixed"), HAND, ("none", "", "")),
    (_pm("not recorded"), HAND, ("none", "", "")),
    (_pm(""), HAND, ("none", "", "")),
    (None, HAND, ("none", "", "")),
])
def test_the_decision_table(pm, sit, want):
    d = V.decide(pm, sit)
    assert (d.action, d.mode, d.why) == want


@pytest.mark.parametrize("pm,model,want", [
    # review: the instrument known before START decides "cannot" before the profile's own
    (_pm("M1"), "i1pro2", ("cannot", "M1", V.WHY_DUAL_OFF)),     # i1Pro 3 profile, i1Pro 2 here
    (_pm("M2", I1PRO2, False), "i1pro3", ("set", "M2", "")),       # i1Pro 2 profile, i1Pro 3 here
    (_pm("M1", I1PRO2, True), None, ("cannot", "M1", V.WHY_DUAL_OFF)),
    (_pm("M1"), None, ("set", "M1", "")),
    (_pm("M0"), "i1pro2", ("set", "M0", "")),
])
def test_a_known_instrument_decides_cannot(pm, model, want):
    d = V.decide(pm, V.Situation(V.KIND_I1PRO, dual_on=False, model=model))
    assert (d.action, d.mode, d.why) == want
    on = V.decide(pm, V.Situation(V.KIND_I1PRO, dual_on=True, model=model))
    assert on.action == "set"


def test_the_row_for_each_mode():
    assert V.decide(_pm("M0"), HAND).row == (False, None)     # off: the factory state
    assert V.decide(_pm("M1"), HAND).row == (True, "5")
    assert V.decide(_pm("M2"), HAND).row == (True, "u")
    assert V.decide(_pm("M1", I1PRO2, True), HAND).row is None


@pytest.mark.parametrize("ticked,code,want", [
    (False, "5", "M0"), (True, None, "M0"), (True, "n", "M0"), (True, "5", "M1"),
    (True, "u", "M2"), (True, "p", "M3"), (True, "6", None)])
def test_the_mode_of_the_row(ticked, code, want):
    """S5: the D65 filter is no mode, so passing through it never warns."""
    assert V.mode_of_row(ticked, code) == want


@pytest.mark.parametrize("stored,want", [
    (None, True), ({}, True),                                            # §4 S5: a new store
    ({"chartread_manual.filter": {"enabled": True, "value": "5"}}, False),  # S7: an old store
    ({"x": {}, V.RECORD_KEY: {"by": "app"}}, True),
    ({"x": {}, V.RECORD_KEY: {"by": "person"}}, False),                  # D-2
])
def test_when_it_preselects(stored, want):
    assert V.should_preselect(stored) is want


def test_by_is_worked_out_from_the_values():
    """S2: comparing values at save time, not watching signals."""
    app = {"profile": "M1", "set": "M1", "by": "app"}
    assert V.record_for_save(app, "M1", "M1")["by"] == "app"
    moved = V.record_for_save(app, "M0", "M1")
    assert moved["by"] == "person" and moved["set"] == "M0"
    person = {"profile": "M1", "set": "M0", "by": "person", "accepted": "M0"}
    again = V.record_for_save(person, "M2", "M1")
    assert again["by"] == "person" and again["set"] == "M2" and again["accepted"] == "M0"
    rebuilt = V.record_for_save(person, "M0", "M2")
    assert "accepted" not in rebuilt and rebuilt["profile"] == "M2"   # S2: cleared
    assert V.record_for_save(None, "M1", "M1") is None


@pytest.mark.parametrize("pm,chosen,record,keeps,want", [
    (_pm("M1"), "M0", None, False, True),
    (_pm("M1"), "M1", None, False, False),
    (_pm("M1"), "M0", {"profile": "M1", "accepted": "M0"}, False, False),   # S5: accepted
    (_pm("M1"), "M2", {"profile": "M1", "accepted": "M0"}, False, True),    # a new decision
    (_pm("M2"), "M0", {"profile": "M1", "accepted": "M0"}, False, True),    # another profile
    (_pm("M1"), "M0", None, True, False),                                    # B2
    (_pm("M1"), "M0", None, None, True),                                     # B2, not known
    (_pm("M1"), None, None, False, False),                                   # D65
    (_pm("M3"), "M0", None, False, False),
    (_pm("mixed"), "M0", None, False, False),
    (_pm("not recorded"), "M0", None, False, False),
    (None, "M0", None, False, False),
])
def test_when_a_window_asks(pm, chosen, record, keeps, want):
    assert V.needs_warning(pm, chosen, record, keeps) is want


def test_the_modes_are_named_as_the_filter_list_names_them():
    """T1: one wording for each mode, the -F list's."""
    from workflow.measurement_condition import filter_choice_label
    assert V.mode_label("M0") == filter_choice_label("n")
    assert V.mode_label("M1") == filter_choice_label("5")
    assert V.mode_label("M2") == filter_choice_label("u")


# ---------------------------------------------------------------------------
# 2. the profile's record (S1)
# ---------------------------------------------------------------------------

def _project(tmp_path, *, mode="M1", instrument=I1PRO3, dual=None, beta="",
             chart_instrument="X-Rite i1Pro 3", record=True, profile=True,
             name="P"):
    root = tmp_path / "ChromIQ"
    root.mkdir(exist_ok=True)
    proj = Project.create(root / name, name)
    run = proj.current_run()
    run.ensure_dir()
    run.chart_ti2.write_text(_chart(chart_instrument), encoding="utf-8")
    run.verifications_dir.mkdir(parents=True, exist_ok=True)
    run.verify_chart_ti2.write_text(_chart(chart_instrument), encoding="utf-8")
    if profile:
        icc = run.profile_icc
        icc.write_bytes(b"ICC-" + mode.encode() + b"-" + os.urandom(8))
        info = {"profile": icc.name, **fingerprint(icc)}
        if record:
            rec = {"mode": mode, "instrument": instrument}
            if dual is not None:
                rec["dual_scan"] = dual
            info["measurement_mode"] = rec
        if beta:
            info["measurement_condition"] = beta
        run.record_profile_build(info)
    return root, proj, run


def _chart(instrument):
    return (f'CTI2\nKEYWORD "TARGET_INSTRUMENT"\nTARGET_INSTRUMENT "{instrument}"\n'
            "NUMBER_OF_FIELDS 4\nBEGIN_DATA_FORMAT\nSAMPLE_ID SAMPLE_LOC RGB_R RGB_G\n"
            "END_DATA_FORMAT\nNUMBER_OF_SETS 0\nBEGIN_DATA\nEND_DATA\n")


def test_the_profiles_mode_is_read_from_its_own_record(tmp_path):
    _, _, run = _project(tmp_path, mode="M2", beta="M2")
    pm = V.profile_mode_of(run)
    assert (pm.mode, pm.beta_key, pm.instrument) == ("M2", "M2", I1PRO3)


def test_a_record_of_another_file_is_not_known(tmp_path):
    _, _, run = _project(tmp_path, mode="M1")
    run.profile_icc.write_bytes(b"put back from old/")          # UNKNOWN_CHANGED
    assert V.profile_mode_of(run).mode == ""
    _, _, run2 = _project(tmp_path, mode="M1", name="Q")
    meta = run2.load_meta()
    meta.profile_build = {**meta.profile_build, "profile": "other.icc"}   # UNKNOWN_OTHER_FILE
    run2.save_meta(meta)
    assert V.profile_mode_of(run2).mode == ""


def test_no_record_and_no_profile(tmp_path):
    _, _, run = _project(tmp_path, record=False)
    assert V.profile_mode_of(run).mode == ""
    _, _, run2 = _project(tmp_path, profile=False, name="Q")
    assert V.profile_mode_of(run2) is None


# ---------------------------------------------------------------------------
# 3. the Measure tab
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def windows(monkeypatch):
    """Every QMessageBox: its text and object name noted, and the button whose
    label is in ``answer[0]`` pressed (None: Esc)."""
    seen: list = []
    answer: list = [None]

    def fake_exec(box):
        seen.append((box.objectName(), box.text(), box.informativeText(),
                     [b.text() for b in box.buttons()],
                     box.defaultButton().text() if box.defaultButton() else None))
        want = answer[0]
        btn = None
        if want is not None:
            btn = next((b for b in box.buttons() if b.text() == want), None)
        if btn is None:
            btn = box.escapeButton()
        if btn is not None:
            btn.click()
        return 0
    monkeypatch.setattr(QMessageBox, "exec", fake_exec)
    return seen, answer


def _pump(n=5):
    for _ in range(n):
        QApplication.processEvents()


def _env(tmp_path, *, settings=None, verification=True, **kw):
    from ui.measurement_target_bar import MeasurementTargetController
    from ui.tabs.tab_measure import TabMeasure
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    s.set("chartread_engine", "chromiq")
    for k, v in (settings or {}).items():
        s.set(k, v)
    root, proj, run = _project(tmp_path, **kw)
    s.set("custom_output_path", str(root))
    fm = FileManager(s)
    fm.set_target_name("P")
    ctl = MeasurementTargetController(fm)
    ctl.set_profile_run(run.id)
    tab = TabMeasure(ArgyllRunner(s), s)
    tab.set_target_controller(ctl)
    if verification:
        ctl.set_run_type(RUN_TYPE_VERIFICATION)
        tab.set_ti1_path(run.verify_chart_ti2)
    else:
        tab.set_ti1_path(run.chart_ti2)
    _pump()
    tab.load_target_settings()
    _pump()
    return s, run, ctl, tab


def _row(tab):
    opt = tab._vm_filter_opt()
    return (opt.checkbox.isChecked(), opt.widget.currentData())


def _stored(run):
    path = run.verifications_dir / "meta.json"
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8")).get("measure_settings") or {}


def test_a_new_verification_starts_on_the_profiles_mode(qapp, tmp_path, windows):
    s, run, ctl, tab = _env(tmp_path, mode="M1")
    assert _row(tab) == (True, "5")
    line = tab._vm_line_lbl.text()
    assert "run1" in line and V.mode_label("M1") in line
    assert "This verification starts in the same mode." in line
    assert not tab._vm_line_row.isHidden()
    assert windows[0] == [], "the pre-selection asks nothing"
    assert tab.save_target_settings()
    rec = _stored(run)[V.RECORD_KEY]
    assert rec == {"profile": "M1", "set": "M1", "by": "app"}
    # the profiling store got nothing of it (S3)
    assert V.RECORD_KEY not in (run.load_meta().measure_settings or {})


def test_m0_is_the_row_off(qapp, tmp_path, windows):
    s, run, ctl, tab = _env(tmp_path, mode="M0",
                            settings={"manual2_chartread_filter_enabled": True,
                                      "manual2_chartread_filter_value": "5"})
    assert _row(tab)[0] is False


def test_the_line_is_shown_for_a_verification_only(qapp, tmp_path, windows):
    s, run, ctl, tab = _env(tmp_path, mode="M1", verification=False)
    assert tab._vm_line_row.isHidden()
    assert _row(tab) == (False, "5"), "a profiling run is never touched"


def test_an_old_store_is_left_as_it_is_and_start_asks(qapp, tmp_path, windows):
    """S7: settings written before F1a, no record: not rewritten; START covers it."""
    root, proj, run = None, None, None
    s, run, ctl, tab = _env(tmp_path, mode="M1")
    # make it an old store holding the row OFF, as the person may have chosen
    meta = run.load_meta()
    vstore = run.verifications_dir / "meta.json"
    vstore.write_text(json.dumps({"measure_settings": {
        "chartread_manual.filter": {"enabled": False, "value": "5"}}}), encoding="utf-8")
    before = vstore.read_bytes()
    tab.load_target_settings()
    _pump()
    assert _row(tab) == (False, "5"), "an old store's value was rewritten"
    assert vstore.read_bytes() == before
    tab._stack.setCurrentIndex(1)            # MANUAL
    seen, answer = windows
    answer[0] = None                         # Esc: cancel
    assert tab._verify_mode_start_cancelled() is True
    assert seen and seen[-1][0] == "verify_mode_start_window"
    assert sorted(seen[-1][3]) == sorted(["Measure in M1", "Measure in M0", "Cancel"])
    assert seen[-1][4] == "Measure in M1", "the profile's mode is the default answer"
    assert _row(tab) == (False, "5"), "a cancelled START changed something"
    del meta, root, proj


def test_start_measure_in_the_profiles_mode_sets_it_and_carries_on(qapp, tmp_path, windows):
    s, run, ctl, tab = _env(tmp_path, mode="M2")
    tab._stack.setCurrentIndex(1)
    opt = tab._vm_filter_opt()
    opt.checkbox.setChecked(False)           # M0, set without a click (a preset, say)
    seen, answer = windows
    answer[0] = "Measure in M2"
    assert tab._verify_mode_start_cancelled() is False
    assert _row(tab) == (True, "u")


def test_start_measure_as_chosen_is_not_asked_again(qapp, tmp_path, windows):
    s, run, ctl, tab = _env(tmp_path, mode="M1")
    tab._stack.setCurrentIndex(1)
    tab._vm_filter_opt().checkbox.setChecked(False)
    seen, answer = windows
    answer[0] = "Measure in M0"
    assert tab._verify_mode_start_cancelled() is False
    n = len(seen)
    assert tab._verify_mode_start_cancelled() is False
    assert len(seen) == n, "START asked again about an accepted mode"
    tab.save_target_settings()
    rec = _stored(run)[V.RECORD_KEY]
    assert rec["by"] == "person" and rec["accepted"] == "M0"


def test_guided_asks_with_its_own_variant(qapp, tmp_path, windows):
    s, run, ctl, tab = _env(tmp_path, mode="M1")
    tab._stack.setCurrentIndex(0)            # GUIDED: no -F, M0
    seen, answer = windows
    assert tab._verify_mode_start_cancelled() is True
    name, title, body, buttons, default = seen[-1]
    assert sorted(buttons) == ["Cancel", "Measure in M0"] and default == "Measure in M0"
    assert "In Guided mode, the measurement mode cannot be chosen" in body


def test_the_change_window_on_a_click_only(qapp, tmp_path, windows):
    """Knut's case. S5: on the person's own click; never on a load or a pre-selection."""
    s, run, ctl, tab = _env(tmp_path, mode="M1")
    seen, answer = windows
    tab._stack.setCurrentIndex(1)
    opt = tab._vm_filter_opt()
    # a programmatic change (a preset, Restore Defaults): no window
    opt.checkbox.setChecked(False)
    opt.checkbox.setChecked(True)
    _pump()
    assert seen == []
    # the person unticks the row: M0 differs, the window asks; Esc = Use M1
    answer[0] = None
    opt.checkbox.click()
    _pump()
    assert seen and seen[-1][0] == "verify_mode_differs_window"
    assert sorted(seen[-1][3]) == ["Keep M0", "Use M1"] and seen[-1][4] == "Use M1"
    assert _row(tab) == (True, "5"), "Esc did not put the profile's mode back"
    # again, Keep M0
    answer[0] = "Keep M0"
    opt.checkbox.click()
    _pump()
    assert _row(tab)[0] is False
    n = len(seen)
    # START does not ask again about it
    assert tab._verify_mode_start_cancelled() is False
    assert len(seen) == n
    tab.save_target_settings()
    rec = _stored(run)[V.RECORD_KEY]
    assert rec == {"profile": "M1", "set": "M0", "by": "person", "accepted": "M0"}
    # reload: stays M0 (by: person), no new window
    tab.load_target_settings()
    _pump()
    assert _row(tab)[0] is False and len(seen) == n


def test_passing_through_d65_does_not_ask(qapp, tmp_path, windows):
    s, run, ctl, tab = _env(tmp_path, mode="M1")
    seen, _ = windows
    tab._stack.setCurrentIndex(1)
    combo = tab._vm_filter_opt().widget
    combo.setCurrentIndex(combo.findData("6"))
    combo.activated.emit(combo.currentIndex())
    _pump()
    assert seen == []


def test_a_person_record_is_never_moved(qapp, tmp_path, windows):
    s, run, ctl, tab = _env(tmp_path, mode="M1")
    (run.verifications_dir / "meta.json").write_text(json.dumps({"measure_settings": {
        "chartread_manual.filter": {"enabled": True, "value": "u"},
        V.RECORD_KEY: {"profile": "M1", "set": "M2", "by": "person"}}}), encoding="utf-8")
    tab.load_target_settings()
    _pump()
    assert _row(tab) == (True, "u")


def test_a_rebuilt_profile_moves_an_app_value(qapp, tmp_path, windows):
    s, run, ctl, tab = _env(tmp_path, mode="M0")
    tab.save_target_settings()
    assert _stored(run)[V.RECORD_KEY]["by"] == "app"
    icc = run.profile_icc
    icc.write_bytes(b"rebuilt in M2")
    run.record_profile_build({"profile": icc.name, **fingerprint(icc),
                              "measurement_mode": {"mode": "M2", "instrument": I1PRO3}})
    tab.load_target_settings()
    _pump()
    assert _row(tab) == (True, "u")


def test_a_part_read_dated_verification_is_not_re_evaluated(qapp, tmp_path, windows):
    """S6: decided from the target (a dated verification whose .ti3 holds readings)."""
    s, run, ctl, tab = _env(tmp_path, mode="M1")
    tab._vm_filter_opt().checkbox.setChecked(False)
    dated = run.verification("2026-11-30_101010")
    dated.ensure_dir()
    dated.measurement_ti3.write_text(
        "CTI3\nNUMBER_OF_FIELDS 2\nBEGIN_DATA_FORMAT\nSAMPLE_ID SAMPLE_LOC\nEND_DATA_FORMAT\n"
        "NUMBER_OF_SETS 1\nBEGIN_DATA\n1 A1\nEND_DATA\n", encoding="utf-8")
    (run.verifications_dir / "meta.json").unlink(missing_ok=True)
    ctl.set_verification_id(dated.id)
    _pump()
    tab.load_target_settings()
    _pump()
    assert tab._vm_state is not None
    assert tab._vm_state["record"] is None, "a part-read verification was re-evaluated"


def test_a_profile_without_a_record_changes_nothing(qapp, tmp_path, windows):
    s, run, ctl, tab = _env(tmp_path, record=False)
    assert _row(tab) == (False, "5")
    assert "does not record which measurement mode" in tab._vm_line_lbl.text()
    tab.save_target_settings()
    assert V.RECORD_KEY not in _stored(run)
    assert tab._verify_mode_start_cancelled() is False


def test_mixed_is_said_and_nothing_set(qapp, tmp_path, windows):
    s, run, ctl, tab = _env(tmp_path, mode="mixed")
    assert _row(tab) == (False, "5")
    assert "more than one measurement mode" in tab._vm_line_lbl.text()


def test_an_i1pro2_dual_profile_with_the_dual_scan_off_cannot_be_set(qapp, tmp_path, windows):
    s, run, ctl, tab = _env(tmp_path, mode="M1", instrument=I1PRO2, dual=True,
                            chart_instrument="X-Rite i1Pro 2",
                            settings={"i1pro2_dual_scan": "off"})
    assert _row(tab) == (False, "5"), "set although START would only refuse it"
    assert "cannot be set to that mode here" in tab._vm_line_lbl.text()
    tab._stack.setCurrentIndex(1)
    seen, answer = windows
    assert tab._verify_mode_start_cancelled() is True
    assert sorted(seen[-1][3]) == ["Cancel", "Measure in M0"]
    assert "Preferences > Measurement" in seen[-1][2]


def test_another_instrument_is_never_set_or_asked(qapp, tmp_path, windows):
    s, run, ctl, tab = _env(tmp_path, mode="M1", chart_instrument=MUNKI)
    assert _row(tab) == (False, "5")
    assert V.mode_label("M1") in tab._vm_line_lbl.text()
    assert tab._verify_mode_start_cancelled() is False


def test_keep_m0_m1_m2_with_an_i1pro3_asks_nothing(qapp, tmp_path, windows):
    """B2: §62.1 already judges in the profile's mode."""
    s, run, ctl, tab = _env(tmp_path, mode="M1", beta="M1",
                            settings={"i1pro3_conditions_beta": True})
    tab._dual_last_model = "X-Rite i1Pro 3"
    tab._stack.setCurrentIndex(0)            # Guided, M0
    seen, _ = windows
    assert tab._verify_mode_start_cancelled() is False
    assert seen == []


def test_keep_m0_m1_m2_with_an_unknown_instrument_says_it_may(qapp, tmp_path, windows):
    """B2: the instrument is not known before START: the softer paragraph."""
    s, run, ctl, tab = _env(tmp_path, mode="M1", beta="M1",
                            settings={"i1pro3_conditions_beta": True})
    tab._dual_last_model = None
    tab._dual_model_decision = lambda fresh=False: type(
        "D", (), {"kind": "ask", "source": "", "family": None})()
    tab._stack.setCurrentIndex(0)
    seen, _ = windows
    assert tab._verify_mode_start_cancelled() is True
    assert "Good to know" in seen[-1][2]


def test_keep_m0_m1_m2_knows_an_i1pro3_from_its_last_report(qapp, tmp_path, windows):
    """B2: the model the instrument reported last time (the dual scan's own memory)."""
    from workflow.dual_scan import instrument_model as IM
    s, run, ctl, tab = _env(tmp_path, mode="M1", beta="M1",
                            settings={"i1pro3_conditions_beta": True})
    tab._dual_last_model = None
    IM.remember_reported(s, "X-Rite i1Pro 3")
    tab._dual_model_decision = lambda fresh=False: IM.resolve(s, None)
    tab._stack.setCurrentIndex(0)
    assert tab._verify_mode_start_cancelled() is False
    assert windows[0] == []


def test_keep_beta_on_but_the_profile_built_without_it_still_asks(qapp, tmp_path, windows):
    """B2 holds only when the reports judge in the profile's mode (its build recorded it)."""
    s, run, ctl, tab = _env(tmp_path, mode="M1", beta="",
                            settings={"i1pro3_conditions_beta": True})
    tab._dual_last_model = "X-Rite i1Pro 3"
    tab._stack.setCurrentIndex(0)
    assert tab._verify_mode_start_cancelled() is True


def test_t2_a_new_run_opens_on_the_defaults(qapp, tmp_path, windows):
    """CHALLENGE T2: a verification with the app's M1, then New run: the defaults, not M1."""
    s, run, ctl, tab = _env(tmp_path, mode="M1")
    assert _row(tab) == (True, "5")
    tab.save_target_settings()
    ctl.set_run_type(RUN_TYPE_PROFILING)
    ctl.set_profile_run("")                  # New run
    _pump()
    tab.load_target_settings()
    assert _row(tab)[0] is False, "New run inherited the app's M1"
    # …and back to the verification: M1 again (by: app)
    ctl.set_profile_run(run.id)
    ctl.set_run_type(RUN_TYPE_VERIFICATION)
    _pump()
    tab.load_target_settings()
    assert _row(tab) == (True, "5")
    # …and a mode the PERSON chose does travel, as §4a seeds a New run from the screen
    tab._stack.setCurrentIndex(1)
    windows[1][0] = "Keep M2"
    combo = tab._vm_filter_opt().widget
    combo.setCurrentIndex(combo.findData("u"))
    combo.activated.emit(combo.currentIndex())
    _pump()
    tab.save_target_settings()
    ctl.set_run_type(RUN_TYPE_PROFILING)
    ctl.set_profile_run("")
    _pump()
    tab.load_target_settings()
    assert _row(tab) == (True, "u")


def test_save_as_defaults_does_not_take_the_apps_value(qapp, tmp_path, windows):
    """D-3."""
    s, run, ctl, tab = _env(tmp_path, mode="M1")
    tab._stack.setCurrentIndex(1)
    before = (s.get("manual2_chartread_filter_enabled"), s.get("manual2_chartread_filter_value"))
    tab._on_save_defaults()
    after = (s.get("manual2_chartread_filter_enabled"), s.get("manual2_chartread_filter_value"))
    assert after == before
    # the person's own value is saved as always
    tab._vm_filter_opt().checkbox.setChecked(False)
    tab._vm_state["record"]["by"] = "person"
    tab._on_save_defaults()
    assert s.get("manual2_chartread_filter_enabled") is False


def test_the_fd9_list_is_set_from_the_tab(qapp, tmp_path, windows, monkeypatch):
    """FD-9 (Beta on): its own list, set and read from here; ui/fd9_measurement.py unchanged."""
    from PyQt6.QtWidgets import QComboBox
    s, run, ctl, tab = _env(tmp_path, mode="M0", instrument="FD-9")
    combo = QComboBox(tab)
    for c in ("M0", "M1", "M2"):
        combo.addItem(c, c)
    combo.setCurrentText("M1")                # the FD-9's own default
    tab._fd9_condition = combo
    monkeypatch.setattr("workflow.fd9.measurement.is_fd9_chart", lambda p: True)
    tab._vm_watched = False
    tab.load_target_settings()
    assert combo.currentText() == "M0"
    assert tab._vm_state["kind"] == V.KIND_FD9


# ---------------------------------------------------------------------------
# 4. where it sits
# ---------------------------------------------------------------------------

def test_the_start_check_comes_before_the_fd9_and_table_hand_offs():
    """B1: one check, before `_start_fd9_measurement` and `_started_the_table_drive`."""
    from ui.tabs.tab_measure import TabMeasure
    src = inspect.getsource(TabMeasure._on_start)
    i = src.index('_verify_mode(self, "start_cancelled")')
    assert i < src.index("self._start_fd9_measurement()")
    assert i < src.index("self._started_the_table_drive()")


def test_the_start_check_only_asks():
    """It never sends a table or instrument command: no job, no runner, no wire, no write.
    Everything it calls is scanned: the window, the model (_vm_known_model: the settings and
    the operating system's USB list) and _vm_keeps (the reading program's --caps list, asked
    only while the dual scan Beta is on, see the next test)."""
    from ui import verify_mode_ui
    K = verify_mode_ui.VerifyModeMixin
    src = "".join(inspect.getsource(f) for f in (
        K._verify_mode_start_cancelled, K._vm_start_window, K._vm_keeps, K._vm_known_model,
        K._vm_resumes_an_autosave, K._vm_put_mode, K._vm_person_chose, K._vm_maybe_kept))
    for word in ("TableJob", "JOB_FACTORY", "_runner.run(", "_start_fd9", "_started_the_table",
                 "send(", ".write(", "_table_window", "open_instrument", "chartread",
                 "spotread", "_recover_engine_autosave()", "save_meta"):
        assert word not in src, word


def test_the_reading_programs_list_is_not_asked_while_the_dual_scan_is_off(
        qapp, tmp_path, windows):
    """_vm_keeps / _vm_situation ask `_dual_caps()` (which may start the helper with --caps)
    only while the dual scan Beta is on."""
    s, run, ctl, tab = _env(tmp_path, mode="M1", beta="M1",
                            settings={"i1pro3_conditions_beta": True,
                                      "i1pro2_dual_scan": "off"})

    def boom():
        raise AssertionError("_dual_caps asked with the dual scan off")
    tab._dual_caps = boom
    tab.load_target_settings()
    tab._stack.setCurrentIndex(0)
    tab._verify_mode_start_cancelled()          # asks, and never reaches _dual_caps
    assert tab._vm_keeps("M0") is None          # the instrument is not known


def test_no_report_reads_or_writes_through_this_feature():
    """The reports keep reading `measurement_condition`; nothing here writes it."""
    from ui import verify_mode_ui
    for mod in (V, verify_mode_ui):
        src = inspect.getsource(mod)
        assert "save_meta" not in src and "record_profile_build" not in src
    import workflow.measurement_report as R
    assert "verify_mode" not in inspect.getsource(R)


# ---------------------------------------------------------------------------
# 5. the fix round (review of 2026-11-30)
# ---------------------------------------------------------------------------

def test_a_continued_measurement_is_not_asked_about(qapp, tmp_path, windows):
    """S-A1 / M-RESUME-CONDITION govern a continued measurement (mutation-proved)."""
    s, run, ctl, tab = _env(tmp_path, mode="M1")
    tab._stack.setCurrentIndex(0)                         # Guided: M0 against M1
    seen, _ = windows
    tab._measurement_to_continue = lambda: run.verifications_dir / "x.ti3"
    assert tab._verify_mode_start_cancelled() is False
    assert seen == []
    tab._measurement_to_continue = lambda: None           # …and without it, it asks
    assert tab._verify_mode_start_cancelled() is True


def test_an_engine_autosave_to_continue_is_not_asked_about(qapp, tmp_path, windows):
    """A resume that exists only in the engine's kept save (.ti3.cqtmp) is a continued
    measurement too; START recovers it after this check."""
    s, run, ctl, tab = _env(tmp_path, mode="M1")
    tab._stack.setCurrentIndex(0)
    seen, _ = windows
    kept = run.verify_chart_ti2.with_suffix(".ti3")
    kept = kept.with_name(kept.name + ".cqtmp")
    kept.write_text("CTI3\nNUMBER_OF_FIELDS 2\nBEGIN_DATA_FORMAT\nSAMPLE_ID SAMPLE_LOC\n"
                    "END_DATA_FORMAT\nNUMBER_OF_SETS 1\nBEGIN_DATA\n1 A1\nEND_DATA\n",
                    encoding="utf-8")
    tab._will_resume = lambda mode=None: True
    assert tab._verify_mode_start_cancelled() is False
    assert seen == []
    tab._will_resume = lambda mode=None: False
    assert tab._verify_mode_start_cancelled() is True


def _fd9_tab(tmp_path, monkeypatch, mode="M0"):
    from PyQt6.QtWidgets import QCheckBox, QComboBox
    s, run, ctl, tab = _env(tmp_path, mode=mode, instrument="FD-9")
    combo = QComboBox(tab)
    for c in ("M0", "M1", "M2"):
        combo.addItem(c, c)
    combo.setCurrentText("M1")
    tab._fd9_condition = combo
    tab._fd9_resume = QCheckBox(tab)
    monkeypatch.setattr("workflow.fd9.measurement.is_fd9_chart", lambda p: True)
    tab._vm_watched = False
    tab.load_target_settings()
    return s, run, tab, combo


def test_the_fd9_resume_is_not_asked_about(qapp, tmp_path, windows, monkeypatch):
    s, run, tab, combo = _fd9_tab(tmp_path, monkeypatch)
    seen, _ = windows
    combo.setCurrentText("M2")                           # differs from the profile's M0
    tab._fd9_resume.setChecked(True)
    assert tab._verify_mode_start_cancelled() is False
    assert seen == []
    tab._fd9_resume.setChecked(False)
    assert tab._verify_mode_start_cancelled() is True
    assert seen and seen[-1][0] == "verify_mode_start_window"


def test_save_as_defaults_keeps_manuals_row_on_an_fd9_verification(
        qapp, tmp_path, windows, monkeypatch):
    """The app's value sits on the FD-9's list, so MANUAL's -F row is saved as always."""
    s, run, tab, combo = _fd9_tab(tmp_path, monkeypatch)
    tab._stack.setCurrentIndex(1)
    opt = tab._vm_filter_opt()
    opt.widget.setCurrentIndex(opt.widget.findData("u"))
    opt.checkbox.setChecked(True)
    assert tab._verify_mode_app_value_on_screen()
    tab._on_save_defaults()
    assert s.get("manual2_chartread_filter_enabled") is True
    assert s.get("manual2_chartread_filter_value") == "u"


def test_the_info_names_the_fd9_list_on_an_fd9_verification(qapp, tmp_path, windows,
                                                             monkeypatch):
    s, run, tab, combo = _fd9_tab(tmp_path, monkeypatch)
    assert "“Measurement condition” list" in tab._vm_info_btn.dialog_body()
    (tmp_path / "hand").mkdir()
    s2, run2, ctl2, tab2 = _env(tmp_path / "hand", mode="M1")
    assert "in MANUAL mode, under “Spectral filter type (-F)”" in tab2._vm_info_btn.dialog_body()


def test_review_1_an_app_value_that_can_no_longer_be_set_goes_back(qapp, tmp_path, windows):
    """The reproduced T2 leak: M1 set by the app with the dual scan Beta on, the Beta then off:
    the row goes back to the defaults; New run and Save as Defaults never take M1."""
    on = {"i1pro3_conditions_beta": True, "i1pro2_dual_scan": "m1_m2"}
    s, run, ctl, tab = _env(tmp_path, mode="M1", instrument=I1PRO2, dual=True,
                            chart_instrument="X-Rite i1Pro 2", settings=on)
    assert _row(tab) == (True, "5")
    tab.save_target_settings()
    assert _stored(run)[V.RECORD_KEY]["by"] == "app"
    s.set("i1pro2_dual_scan", "off")
    tab.load_target_settings()
    assert tab._vm_state["decision"].action == "cannot"
    assert _row(tab)[0] is False, "the app's M1 stayed although it cannot be set now"
    tab._stack.setCurrentIndex(1)
    tab._on_save_defaults()
    assert s.get("manual2_chartread_filter_enabled") is not True, \
        "Save as Defaults took the app's M1"
    tab.save_target_settings()
    ctl.set_run_type(RUN_TYPE_PROFILING)
    ctl.set_profile_run("")
    _pump()
    tab.load_target_settings()
    assert _row(tab)[0] is False, "New run inherited the app's M1"


def test_review_1_a_profile_no_longer_known_puts_the_app_value_back(qapp, tmp_path, windows):
    s, run, ctl, tab = _env(tmp_path, mode="M1")
    assert _row(tab) == (True, "5")
    tab.save_target_settings()
    run.profile_icc.write_bytes(b"replaced")                 # the record no longer fits
    tab.load_target_settings()
    assert _row(tab)[0] is False
