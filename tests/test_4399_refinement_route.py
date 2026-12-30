"""The refinement / pre-conditioning route, faults F1 to F5 of the independent
test of 2026-12-09 (``~/Desktop/ChromIQ-work/2026-12-09_refine_test/REPORT.md``).

Each test fails on 4.3.98 and passes with the fix. Basti's ruling: "fix them,
but make sure nothing regresses when chromiq style refinement is turned off",
so every test that touches the option also pins that with it OFF the answer
is the one 4.3.98 gave.
"""
from __future__ import annotations

import inspect
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core.file_manager import Project, Run, RunMeta, meta_to_json   # noqa: E402
from tests.argyll_env import suite_bin  # noqa: E402

TI3 = """CTI3

DESCRIPTOR "Argyll Calibration Target chart information 3"
ORIGINATOR "Argyll chartread"
CREATED "Wed Dec 09 22:00:00 2026"
DEVICE_CLASS "OUTPUT"
COLOR_REP "RGB_XYZ"

NUMBER_OF_FIELDS 7
BEGIN_DATA_FORMAT
SAMPLE_ID RGB_R RGB_G RGB_B XYZ_X XYZ_Y XYZ_Z
END_DATA_FORMAT

NUMBER_OF_SETS {n}
BEGIN_DATA
{rows}
END_DATA
"""


def _ti3(path: Path, n: int, base: float = 0.0) -> Path:
    rows = "\n".join(f"{i + 1} {i:.1f} 0.0 0.0 {i + 1:.1f} {1.0 + base:.1f} 1.0"
                     for i in range(n))
    path.write_text(TI3.format(n=n, rows=rows), encoding="utf-8")
    return path


class _Settings(dict):
    def get(self, key, default=None):
        return super().get(key, default)


def _project(tmp_path: Path) -> Project:
    """run1 measured and built; run2 seeded from run1, measured and built
    MERGED (merged.icc, no chart.icc), as the tester's base project."""
    proj = Project.create(tmp_path / "P", "P")
    r1 = proj.current_run()
    _ti3(r1.measurement_ti3, 6)
    r1.profile_icc.write_bytes(b"RUN1 PROFILE")
    r2 = proj.new_run(preconditioning_from=r1)
    _ti3(r2.measurement_ti3, 4)
    _ti3(r2.merged_ti3, 10)
    r2.merged_icc.write_bytes(b"RUN2 MERGED PROFILE")
    r2.record_profile_build({"builder": "colprof", "profile": "merged.icc"})
    return proj


# --------------------------------------------------------------------- F2
def test_f2_the_run_answers_with_the_profile_its_last_build_wrote(tmp_path):
    proj = _project(tmp_path)
    r2 = proj.run("run2")
    assert r2.built_profile_icc() == r2.merged_icc
    # a later build without merging writes chart.icc and records it
    r2.profile_icc.write_bytes(b"RUN2 NEW PROFILE")
    r2.record_profile_build({"builder": "colprof", "profile": r2.profile_icc.name})
    assert r2.built_profile_icc() == r2.profile_icc, (
        "after a build without merging the run still answers with the stale "
        "merged.icc (F2), so Print, verification and Check & Refine use it")
    # and a merged build after that answers with merged.icc again
    r2.record_profile_build({"builder": "colprof", "profile": "merged.icc"})
    assert r2.built_profile_icc() == r2.merged_icc


def test_f2_option_off_runs_are_answered_as_before(tmp_path):
    """No merged.icc (every run built with the option off): chart.icc, and
    meta.json is not even read."""
    proj = Project.create(tmp_path / "P", "P")
    r1 = proj.current_run()
    r1.profile_icc.write_bytes(b"P")
    r1.meta_path.write_text("not json", encoding="utf-8")
    assert r1.built_profile_icc() == r1.profile_icc


def test_f2_check_and_refine_offers_the_built_profile():
    from ui.tabs.tab_check_refine import TabCheckRefine
    src = inspect.getsource(TabCheckRefine)
    assert "candidates.append(run.merged_icc)" not in src


# --------------------------------------------------------------------- F3
def test_f3_a_merged_run_seeds_a_refinement_from_its_real_profile(tmp_path):
    proj = _project(tmp_path)
    r2 = proj.run("run2")
    r3 = proj.new_run(preconditioning_from=r2)
    assert r3.id == "run3"
    assert r3.preconditioning_icc.read_bytes() == b"RUN2 MERGED PROFILE"
    # a chain keeps all its patches (S4): run 2's own and its seed's
    assert r3.preconditioning_ti3.read_bytes() == r2.merged_ti3.read_bytes()
    meta = r3.load_meta()
    assert meta.parent_run == "run2" and meta.preconditioning_source_run == "run2"


def test_f3_a_failed_seed_leaves_no_run_folder(tmp_path):
    proj = Project.create(tmp_path / "P", "P")
    before = sorted(p.name for p in (proj.root / "runs").iterdir())
    with pytest.raises(FileNotFoundError):
        proj.new_run(preconditioning_from=proj.current_run())
    assert sorted(p.name for p in (proj.root / "runs").iterdir()) == before, (
        "a parent that cannot seed left an empty run folder behind (F3)")
    assert [r.id for r in Project.load(proj.root).all_runs()] == ["run1"]


def test_f3_the_refusal_comes_before_anything_is_changed():
    """In Generate the seed check stands before the §S4.7 gate, the
    displacing-results question, the pending replace and the run choice, so a
    refinement that cannot be seeded moves no file of any run."""
    from ui.tabs.tab_chart import TabChart
    src = inspect.getsource(TabChart._on_generate)
    i = src.index("self._refinement_seed_refused()")
    for later in ("_gate_typed_project_name()", "_confirm_displacing_results()",
                  "_perform_pending_replace()", "target_started.emit()",
                  "proj.new_run(preconditioning_from=parent)"):
        assert i < src.index(later), later


# --------------------------------------------------------------------- F4 / F5
class _Log:
    def __init__(self):
        self.lines = []

    def appendPlainText(self, t):
        self.lines.append(t)


def _chart_stub(proj, parent_id, *, armed=True):
    from ui.tabs.tab_chart import TabChart

    class Stub:
        _refinement_armed = TabChart._refinement_armed
        _refinement_seed_problem = TabChart._refinement_seed_problem
        _refinement_seed_refused = TabChart._refinement_seed_refused
        _tell_refinement_not_started = TabChart._tell_refinement_not_started
        _run_of_profile = TabChart._run_of_profile
        apply_preconditioning = TabChart.apply_preconditioning

    s = Stub()
    s._preconditioning_from_dialog = armed
    s._precond_parent_run_id = parent_id
    s._calibration_selected = lambda: False
    s._file_mgr = SimpleNamespace(project=lambda: proj)
    s._log = _Log()
    return s


def test_f4_the_parent_is_the_run_whose_profile_was_checked(tmp_path):
    proj = _project(tmp_path)
    assert proj.current_run().id == "run2"
    s = _chart_stub(proj, None, armed=False)
    s._target_ctl = None
    s._switch_mode = lambda m: None
    s._guided_precond_path = SimpleNamespace(setText=lambda t: None)
    s._guided_precond_check = SimpleNamespace(setChecked=lambda v: None)
    s._manual_targen_c_pw = None
    s._let_go_of_the_set_for_a_refinement = lambda _p: None      # 4.3.138
    s.apply_preconditioning(proj.run("run1").profile_icc)
    assert s._precond_parent_run_id == "run1", (
        "Use as Pre-conditioning on run 1's profile seeds from the project's "
        "current run (run 2) instead (F4)")
    s.apply_preconditioning(proj.run("run2").merged_icc)
    assert s._precond_parent_run_id == "run2"
    # a profile from outside the project: the current run, as before
    s.apply_preconditioning(tmp_path / "elsewhere.icc")
    assert s._precond_parent_run_id == "run2"


def test_f5_a_refinement_that_cannot_be_seeded_stays_armed_and_makes_no_run(
        tmp_path, monkeypatch):
    import ui.tabs.tab_chart as TC
    shown = []
    monkeypatch.setattr(TC, "InfoDialog", lambda t, b, *a, **k: SimpleNamespace(
        exec=lambda: shown.append((t, b))))
    proj = _project(tmp_path)
    r1 = proj.run("run1")
    r1.profile_icc.unlink()                         # run 1 has no profile now
    runs_before = sorted(p.name for p in (proj.root / "runs").iterdir())
    s = _chart_stub(proj, "run1")
    assert s._refinement_seed_refused() is True
    assert shown and "Run 1 has no profile yet." in shown[0][1]
    assert "no run was added and no files were moved" in shown[0][1]
    # nothing changed, still armed: the next Generate asks again
    assert sorted(p.name for p in (proj.root / "runs").iterdir()) == runs_before
    assert s._preconditioning_from_dialog and s._precond_parent_run_id == "run1"
    assert s._refinement_seed_refused() is True
    # once the parent can seed, the run that is made is recorded as a refinement
    r1.profile_icc.write_bytes(b"RUN1 PROFILE")
    assert s._refinement_seed_refused() is False
    r3 = proj.new_run(preconditioning_from=r1)
    assert r3.load_meta().parent_run == "run1"


def test_f5_unarmed_says_nothing(tmp_path):
    proj = Project.create(tmp_path / "P", "P")
    s = _chart_stub(proj, None, armed=False)
    assert s._refinement_seed_refused() is False and not s._log.lines


def test_f5_a_failed_seed_in_generate_returns_instead_of_building():
    """The old code logged the failure and built on into the current run."""
    from ui.tabs.tab_chart import TabChart
    src = inspect.getsource(TabChart._on_generate)
    assert 'log.warning("Could not seed pre-conditioning run' in src
    seg = src[src.index("proj.new_run(preconditioning_from=parent)"):]
    seg = seg[:seg.index("_align_current_run_to_target")]
    assert "self._tell_refinement_not_started(problem, late=True)" in seg \
        and "return" in seg


# --------------------------------------------------------------------- F1
def test_f1_the_choice_is_stored_in_the_run_and_only_when_made(tmp_path):
    proj = _project(tmp_path)
    r2 = proj.run("run2")
    meta = r2.load_meta()
    assert meta.merge_preconditioning is None
    assert "merge_preconditioning" not in meta_to_json(meta), (
        "an unset choice must not change any meta.json")
    meta.merge_preconditioning = True
    r2.save_meta(meta)
    assert json.loads(r2.meta_path.read_text(encoding="utf-8"))["merge_preconditioning"] is True
    assert Run.for_dir(r2.dir).load_meta().merge_preconditioning is True


def _profile_stub(on: bool, source=None):
    from ui.tabs.tab_profile import TabProfile, _note_patches_used

    class Stub:
        _merge_source_for = TabProfile._merge_source_for
        _preconditioning_merge_plan = TabProfile._preconditioning_merge_plan

    s = Stub()
    s._settings = _Settings(chromiq_refinement=on)
    s._preconditioning_source = source
    s._log = _Log()
    s._note_patches_used = lambda *a: _note_patches_used(s, *a)
    return s


def test_f1_a_later_session_builds_merged_when_the_run_chose_it(tmp_path):
    proj = _project(tmp_path)
    r2 = proj.run("run2")
    meta = r2.load_meta()
    meta.merge_preconditioning = True
    r2.save_meta(meta)
    params = SimpleNamespace(ti3_path=r2.measurement_ti3)
    # a new session: nothing handed over from the Measure tab
    plan = _profile_stub(True)._preconditioning_merge_plan(params)
    assert plan == (r2.measurement_ti3, r2.preconditioning_ti3, r2.merged_ti3), (
        "the tick made in an earlier session is ignored and the build uses "
        "only the new patches (F1)")
    # unticked later: not merged, even with a stale hand-off
    meta.merge_preconditioning = False
    r2.save_meta(meta)
    assert _profile_stub(True, r2.preconditioning_ti3) \
        ._preconditioning_merge_plan(params) is None
    # option OFF: never merged, whatever the run says
    meta.merge_preconditioning = True
    r2.save_meta(meta)
    assert _profile_stub(False, r2.preconditioning_ti3) \
        ._preconditioning_merge_plan(params) is None


def test_f1_without_a_stored_choice_the_hand_off_decides_as_before(tmp_path):
    proj = _project(tmp_path)
    r2 = proj.run("run2")
    params = SimpleNamespace(ti3_path=r2.measurement_ti3)
    assert _profile_stub(True)._preconditioning_merge_plan(params) is None
    assert _profile_stub(True, r2.preconditioning_ti3) \
        ._preconditioning_merge_plan(params)[1] == r2.preconditioning_ti3


def test_f1_the_build_says_how_many_patches_it_used(tmp_path):
    from ui.tabs.tab_profile import _note_patches_used
    proj = _project(tmp_path)
    r2 = proj.run("run2")
    s = _profile_stub(True)
    _note_patches_used(s, r2.measurement_ti3, r2.preconditioning_ti3, 10)
    assert "Patches used for this profile: 10 (4 from this run's chart, 6 " \
           "from the pre-conditioning measurement)." in s._build_patch_note
    assert s._log.lines == ["[INFO] " + s._build_patch_note]
    s = _profile_stub(True)
    _note_patches_used(s, r2.measurement_ti3, None)
    assert s._build_patch_note.startswith("Patches used for this profile: 4, all")
    # option off, or a run without pre-conditioning data: nothing is said
    s = _profile_stub(False)
    s._build_patch_note = None
    _note_patches_used(s, r2.measurement_ti3, None)
    assert s._build_patch_note is None and not s._log.lines
    s = _profile_stub(True)
    s._build_patch_note = None
    _note_patches_used(s, proj.run("run1").measurement_ti3, None)
    assert s._build_patch_note is None and not s._log.lines


def test_f1_the_measure_tab_shows_and_stores_the_runs_choice(tmp_path, qapp):
    from PyQt6.QtWidgets import QCheckBox, QWidget
    from ui.tabs.tab_measure import TabMeasure

    class Stub:
        _update_precond_availability = TabMeasure._update_precond_availability
        _stored_precond_choice = TabMeasure._stored_precond_choice
        _on_precond_choice_toggled = TabMeasure._on_precond_choice_toggled
        _refresh_dual_note = lambda _s: None

    proj = _project(tmp_path)
    r2 = proj.run("run2")
    meta = r2.load_meta()
    meta.merge_preconditioning = True
    r2.save_meta(meta)

    def stub(on):
        s = Stub()
        s._settings = _Settings(chromiq_refinement=on)
        s._ti1_path = r2.dir / "P.ti2"
        s._use_precond_cb, s._m_use_precond_cb = QCheckBox(), QCheckBox()
        s._precond_tip, s._m_precond_tip = QWidget(), QWidget()
        for cb in (s._use_precond_cb, s._m_use_precond_cb):
            cb.toggled.connect(s._on_precond_choice_toggled)
        return s

    s = stub(True)
    s._update_precond_availability()            # a new session opens run 2
    assert s._use_precond_cb.isChecked() and s._m_use_precond_cb.isChecked()
    s._m_use_precond_cb.setChecked(False)       # the user unticks
    assert r2.load_meta().merge_preconditioning is False
    assert not s._use_precond_cb.isChecked()
    # option OFF: hidden, unticked, and nothing written
    before = r2.meta_path.read_bytes()
    s = stub(False)
    s._update_precond_availability()
    s._use_precond_cb.setChecked(True)
    assert r2.meta_path.read_bytes() == before


def test_a_run_without_a_choice_shows_the_default_not_the_last_runs(
        tmp_path, qapp):
    """4.3.133: run 2 ticked, then run 3 (never chosen) in the same session:
    run 3 showed run 2's tick, and its build stored it."""
    from PyQt6.QtWidgets import QCheckBox, QWidget
    from ui.tabs.tab_measure import TabMeasure

    class Stub:
        _update_precond_availability = TabMeasure._update_precond_availability
        _stored_precond_choice = TabMeasure._stored_precond_choice
        _on_precond_choice_toggled = TabMeasure._on_precond_choice_toggled
        _refresh_dual_note = lambda _s: None

    proj = _project(tmp_path)
    r2 = proj.run("run2")
    r3 = proj.new_run(preconditioning_from=proj.run("run1"))
    assert r3.load_meta().merge_preconditioning is None
    s = Stub()
    s._settings = _Settings(chromiq_refinement=True)
    s._use_precond_cb, s._m_use_precond_cb = QCheckBox(), QCheckBox()
    s._precond_tip, s._m_precond_tip = QWidget(), QWidget()
    boxes = (s._use_precond_cb, s._m_use_precond_cb)
    for cb in boxes:
        cb.toggled.connect(s._on_precond_choice_toggled)
    s._ti1_path = r2.dir / "P.ti2"
    s._update_precond_availability()
    s._use_precond_cb.setChecked(True)          # the user's choice for run 2
    s._ti1_path = r3.dir / "P.ti2"
    s._update_precond_availability()
    assert not any(cb.isChecked() for cb in boxes)
    # showing the default is not a choice: nothing is written for run 3
    assert r3.load_meta().merge_preconditioning is None
    s._ti1_path = r2.dir / "P.ti2"              # and run 2 keeps its own
    s._update_precond_availability()
    assert all(cb.isChecked() for cb in boxes)
    # a run whose choice cannot be stored keeps the tick through a refresh
    s._ti1_path = r3.dir / "P.ti2"
    s._update_precond_availability()
    r3.meta_path.unlink()
    s._m_use_precond_cb.setChecked(True)
    s._update_precond_availability()
    assert all(cb.isChecked() for cb in boxes)


# ------------------------------------------------- review of 90775c462
def test_s1_a_run_without_a_build_record_is_answered_as_before(tmp_path):
    """Both profiles, no record (built before the record existed, or never
    through the fixed code): merged.icc answers, chart.icc seeds, as 4.3.98."""
    proj = Project.create(tmp_path / "P", "P")
    r1 = proj.current_run()
    _ti3(r1.measurement_ti3, 6)
    r1.profile_icc.write_bytes(b"CHART")
    r1.merged_icc.write_bytes(b"MERGED")
    assert not r1.has_build_record()
    assert r1.built_profile_icc() == r1.merged_icc
    assert r1.preconditioning_seed_files()[0] == r1.profile_icc
    r2 = proj.new_run(preconditioning_from=r1)
    assert r2.preconditioning_icc.read_bytes() == b"CHART"
    # with a record, the profile the last build wrote seeds
    r1.record_profile_build({"profile": "merged.icc"})
    r1.merged_ti3.write_bytes(r1.measurement_ti3.read_bytes())
    r3 = proj.new_run(preconditioning_from=r1)
    assert r3.preconditioning_icc.read_bytes() == b"MERGED"


def test_s2_a_failing_save_leaves_no_seeded_run_behind(tmp_path, monkeypatch):
    proj = _project(tmp_path)
    runs_before = sorted(p.name for p in (proj.root / "runs").iterdir())

    def boom(self, meta):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(Run, "save_meta", boom)
    with pytest.raises(OSError):
        proj.new_run(preconditioning_from=proj.run("run2"))
    monkeypatch.undo()
    assert sorted(p.name for p in (proj.root / "runs").iterdir()) == runs_before
    assert [r.id for r in Project.load(proj.root).all_runs()] == ["run1", "run2"]
    assert proj.current_run().id == "run2"

    def boom_manifest(self):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(Project, "save_manifest", boom_manifest)
    with pytest.raises(OSError):
        proj.new_run(preconditioning_from=proj.run("run2"))
    monkeypatch.undo()
    assert sorted(p.name for p in (proj.root / "runs").iterdir()) == runs_before
    assert [r.id for r in Project.load(proj.root).all_runs()] == ["run1", "run2"]


def test_s2_a_late_refusal_does_not_say_nothing_was_changed(
        qapp, tmp_path, monkeypatch):
    """A refinement armed from project A's run 2, then Generate under a new
    name with "keep both": the early check passes on A, the new project B has
    no run 2. The window must not claim that nothing was changed."""
    from PyQt6.QtCore import QSettings
    from core.argyll_runner import ArgyllRunner
    from core.file_manager import FileManager
    from core.settings import AppSettings
    from ui.dialogs import target_change_dialog as tcd
    import ui.tabs.tab_chart as TC

    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    s.set("custom_output_path", str(tmp_path / "projects"))
    fm = FileManager(s)
    fm.set_target_name("ProjA")
    proj = fm.project()
    r1 = proj.current_run()
    _ti3(r1.measurement_ti3, 6)
    r1.profile_icc.write_bytes(b"A1")
    r2 = proj.new_run(preconditioning_from=r1)
    _ti3(r2.measurement_ti3, 4)
    r2.profile_icc.write_bytes(b"A2")
    root_a = fm.root_dir() / "ProjA"
    a_before = sorted(str(p.relative_to(root_a)) for p in root_a.rglob("*"))

    t = TC.TabChart(ArgyllRunner(s), fm, s)
    t._switch_mode("guided")
    t._last_target_name = "ProjA"
    t._guided_precond_path.setText(str(r2.profile_icc))
    t._guided_precond_check.setChecked(True)
    t._preconditioning_from_dialog = True
    t._precond_parent_run_id = "run2"
    t._target_name_edit.setText("ProjB")

    monkeypatch.setattr(tcd.TargetChangeDialog, "exec", lambda self: 0)
    monkeypatch.setattr(tcd.TargetChangeDialog, "result_action",
                        lambda self: tcd.TargetChangeAction.KEEP)
    shown = []
    monkeypatch.setattr(TC, "InfoDialog", lambda title, body, *a, **k:
                        SimpleNamespace(exec=lambda: shown.append((title, body))))
    # the app's bar reads "New run" here (`apply_preconditioning`); this tab
    # has no bar, so the displacing-results question is answered "go on"
    t._confirm_displacing_results = lambda *a, **k: True
    t._on_generate()

    late = [b for ti, b in shown if ti == "Refined chart not started"]
    assert late, shown
    assert "Run 2 is no longer in this project." in late[0]
    assert "no files were moved" not in late[0]
    assert "No new run was added." in late[0]
    assert "“Pre-conditioning profile (refinement)” in GUIDED" in late[0]
    root_b = fm.root_dir() / "ProjB"
    assert not (root_b / "runs" / "run2").exists()
    assert sorted(str(p.relative_to(root_a)) for p in root_a.rglob("*")) == a_before
    assert t._generate_btn.isEnabled()


def test_s3_a_carried_over_tick_is_stored_when_a_build_uses_it(
        tmp_path, monkeypatch):
    import ui.tabs.tab_profile as TP
    from workflow.profile_builder import ProfileParams
    proj = _project(tmp_path)
    r2 = proj.run("run2")
    assert r2.load_meta().merge_preconditioning is None
    monkeypatch.setattr(TP, "merge_preconditioning",
                        lambda fresh, src, out, **k: (_ti3(out, 10), 10)[1])

    class Stub:
        _apply_preconditioning_merge = TP.TabProfile._apply_preconditioning_merge
        _merge_source_for = TP.TabProfile._merge_source_for
        _preconditioning_merge_plan = TP.TabProfile._preconditioning_merge_plan

    s = Stub()
    s._settings = _Settings(chromiq_refinement=True)
    s._preconditioning_source = r2.preconditioning_ti3   # the carried-over tick
    s._log = _Log()
    out = s._apply_preconditioning_merge(ProfileParams(ti3_path=r2.measurement_ti3))
    assert out.ti3_path == r2.merged_ti3
    assert r2.load_meta().merge_preconditioning is True, (
        "the next session would build this run without merging (S3)")
    # a choice the run made is never overwritten by a build
    meta = r2.load_meta()
    meta.merge_preconditioning = False
    r2.save_meta(meta)
    out = s._apply_preconditioning_merge(ProfileParams(ti3_path=r2.measurement_ti3))
    assert out.ti3_path == r2.measurement_ti3
    assert r2.load_meta().merge_preconditioning is False


def test_s5_a_duplicate_answers_with_the_same_profile(tmp_path):
    proj = _project(tmp_path)
    r2 = proj.run("run2")
    r2.profile_icc.write_bytes(b"RUN2 NEW PROFILE")
    r2.record_profile_build({"builder": "colprof", "profile": r2.profile_icc.name})
    assert r2.built_profile_icc() == r2.profile_icc
    copy = proj.duplicate_run(r2)
    assert copy.merged_icc.exists() and copy.profile_icc.exists()
    assert copy.built_profile_icc() == copy.profile_icc, (
        "the copy answers with the stale merged.icc again (S5)")


def test_s5_a_duplicate_without_merged_profile_keeps_the_record(tmp_path):
    """Option OFF (no merged.icc): the build record goes with the profile it
    describes (Sebastian, 2026-12-28; before 4.3.134 it was dropped)."""
    proj = Project.create(tmp_path / "P", "P")
    r1 = proj.current_run()
    _ti3(r1.measurement_ti3, 6)
    r1.profile_icc.write_bytes(b"P")
    r1.record_profile_build({"builder": "colprof", "profile": r1.profile_icc.name})
    copy = proj.duplicate_run(r1)
    meta = json.loads(copy.meta_path.read_text(encoding="utf-8"))
    assert meta["profile_build"] == r1.load_meta().profile_build != {}
    assert "merge_preconditioning" not in meta


# ------------------------------------------------- S4 / S6 (2026-12-10)
ARGYLL = suite_bin()


def _rows(path: Path) -> "list[tuple]":
    from core.file_manager import _cgats_rows
    return [tuple(round(float(x), 4) for x in r.split()[1:])
            for r in _cgats_rows(path.read_text(encoding="utf-8"))]


def _icc_with_targ(path: Path, ti3: Path) -> Path:
    """A minimal ICC whose embedded measurement ('targ') is *ti3*, as colprof
    writes it."""
    import struct
    text = b"text\0\0\0\0" + ti3.read_bytes() + b"\0"
    off = 128 + 4 + 12
    head = bytearray(128)
    struct.pack_into(">I", head, 0, off + len(text))
    path.write_bytes(bytes(head) + struct.pack(">I", 1)
                     + struct.pack(">4sII", b"targ", off, len(text)) + text)
    return path


def _merge(run: Run) -> int:
    from workflow.ti3_merge import merge_preconditioning
    n = merge_preconditioning(run.measurement_ti3, run.preconditioning_ti3,
                              run.merged_ti3, bin_dir=ARGYLL)
    _icc_with_targ(run.merged_icc, run.merged_ti3)
    run.record_profile_build({"builder": "colprof", "profile": "merged.icc"})
    return n


@pytest.mark.skipif(not (ARGYLL / "average").exists(), reason="ArgyllCMS")
def test_s4_a_chain_keeps_every_patch_exactly_once(tmp_path):
    """run1 -> run2 -> run3, each built merged: run 3's merge holds run 3's,
    run 2's and run 1's patches, each exactly once."""
    proj = Project.create(tmp_path / "P", "P")
    r1 = proj.current_run()
    _ti3(r1.measurement_ti3, 6, base=1)
    r1.profile_icc.write_bytes(b"RUN1")
    r1.record_profile_build({"builder": "colprof", "profile": r1.profile_icc.name})
    r2 = proj.new_run(preconditioning_from=r1)
    assert r2.preconditioning_ti3.read_bytes() == r1.measurement_ti3.read_bytes()
    _ti3(r2.measurement_ti3, 4, base=2)
    assert _merge(r2) == 10
    r3 = proj.new_run(preconditioning_from=r2)
    assert r3.preconditioning_icc.read_bytes() == r2.merged_icc.read_bytes()
    assert _rows(r3.preconditioning_ti3) == _rows(r2.merged_ti3)
    _ti3(r3.measurement_ti3, 3, base=3)
    assert _merge(r3) == 13
    final = _rows(r3.merged_ti3)
    for run in (r1, r2, r3):
        for row in _rows(run.measurement_ti3):
            assert final.count(row) == 1, (run.id, row)
    assert len(final) == 6 + 4 + 3
    # and the build says so: 13 = 3 new + 10 earlier
    from ui.tabs.tab_profile import _note_patches_used
    s = _profile_stub(True)
    _note_patches_used(s, r3.measurement_ti3, r3.preconditioning_ti3, 13)
    assert "13 (3 from this run's chart, 10 from the pre-conditioning " \
           "measurement)" in s._build_patch_note


def test_s4_a_merged_seed_is_the_byte_copy_of_merged_ti3(tmp_path):
    """Review S7/S8: equal readings in merged.ti3 are real readings the
    profile used, so the seed keeps every one of them, byte for byte."""
    proj = _project(tmp_path)
    r2 = proj.run("run2")
    text = r2.merged_ti3.read_text(encoding="utf-8")
    first = [ln for ln in text.splitlines() if ln.startswith("1 ")][0]
    text = text.replace("NUMBER_OF_SETS 10", "NUMBER_OF_SETS 11").replace(
        "END_DATA", "99 " + first.split(None, 1)[1] + "\nEND_DATA")
    r2.merged_ti3.write_text(text, encoding="utf-8")
    _icc_with_targ(r2.merged_icc, r2.merged_ti3)
    r3 = proj.new_run(preconditioning_from=r2)
    assert r3.preconditioning_ti3.read_bytes() == r2.merged_ti3.read_bytes()


def test_s4_a_missing_or_stale_merged_measurement_is_refused(tmp_path):
    from core.file_manager import MergedMeasurementMissing
    proj = _project(tmp_path)
    r2 = proj.run("run2")
    _icc_with_targ(r2.merged_icc, r2.merged_ti3)
    assert proj.run("run2").preconditioning_seed_files()[1] == r2.merged_ti3
    runs_before = sorted(p.name for p in (proj.root / "runs").iterdir())
    _ti3(r2.merged_ti3, 9, base=5)                    # changed since the build
    with pytest.raises(MergedMeasurementMissing):
        proj.new_run(preconditioning_from=r2)
    r2.merged_ti3.unlink()                              # gone
    with pytest.raises(MergedMeasurementMissing):
        proj.new_run(preconditioning_from=r2)
    assert sorted(p.name for p in (proj.root / "runs").iterdir()) == runs_before
    s = _chart_stub(proj, "run2")
    assert s._refinement_seed_problem(proj) == (
        "Run 2 no longer has the combined measurement its profile was built from.")


def test_s4_unmerged_parents_seed_exactly_as_before(tmp_path):
    """Option OFF (or an unmerged build): chart.icc and the run's own
    measurement, byte for byte."""
    proj = Project.create(tmp_path / "P", "P")
    r1 = proj.current_run()
    _ti3(r1.measurement_ti3, 6)
    r1.profile_icc.write_bytes(b"P")
    r1.record_profile_build({"builder": "colprof", "profile": r1.profile_icc.name})
    r2 = proj.new_run(preconditioning_from=r1)
    assert r2.preconditioning_ti3.read_bytes() == r1.measurement_ti3.read_bytes()
    assert r2.preconditioning_icc.read_bytes() == b"P"


def test_s6_a_folder_already_on_disk_is_never_removed(tmp_path, monkeypatch):
    from core.file_manager import NewRunNotCreated
    proj = _project(tmp_path)
    foreign = proj.root / "runs" / "run3"
    foreign.mkdir()
    (foreign / "somebodys-work.txt").write_text("keep me", encoding="utf-8")
    monkeypatch.setattr(Project, "_next_run_index", lambda self: 3)
    with pytest.raises(NewRunNotCreated):
        proj.new_run(preconditioning_from=proj.run("run1"))
    assert (foreign / "somebodys-work.txt").read_text(encoding="utf-8") == "keep me"
    assert [r.id for r in Project.load(proj.root).all_runs()] == ["run1", "run2"]


def test_s6_a_failed_save_is_named_truly_in_generate():
    from ui.tabs.tab_chart import TabChart
    src = inspect.getsource(TabChart._on_generate)
    assert 'tr("The new run could not be created: {error}")' in src
    assert "isinstance(exc, NewRunNotCreated)" in src


def test_s7_an_unmerged_seed_is_a_byte_copy_even_with_identical_rows(tmp_path):
    """Review S7: an unmerged parent's measurement, two identical readings
    and all, is copied byte for byte, as on master."""
    proj = Project.create(tmp_path / "P", "P")
    r1 = proj.current_run()
    rows = "1 100.0 100.0 100.0 95.0 100.0 108.0\n" \
           "2 100.0 100.0 100.0 95.0 100.0 108.0\n" \
           "3 0.0 0.0 0.0 1.0 1.0 1.0"
    r1.measurement_ti3.write_text(TI3.format(n=3, rows=rows), encoding="utf-8")
    r1.profile_icc.write_bytes(b"P")
    r1.record_profile_build({"builder": "colprof", "profile": r1.profile_icc.name})
    r2 = proj.new_run(preconditioning_from=r1)
    assert r2.preconditioning_ti3.read_bytes() == r1.measurement_ti3.read_bytes()
    # and with no build record at all (option OFF, as master)
    r3 = proj.new_run(preconditioning_from=Run.for_dir(r1.dir))
    assert r3.preconditioning_ti3.read_bytes() == r1.measurement_ti3.read_bytes()


def test_s8_a_transliterated_patch_name_is_not_a_changed_measurement(tmp_path):
    """The profile engine embeds the .ti3 as 7-bit ASCII: a patch name with an
    accent comes back re-spelled. The readings are what is compared."""
    from core.file_manager import merged_ti3_matches_profile
    fmt = TI3.replace("SAMPLE_ID RGB_R", "SAMPLE_ID SAMPLE_NAME RGB_R") \
             .replace("NUMBER_OF_FIELDS 7", "NUMBER_OF_FIELDS 8")
    rows = "1 \"Weiß\" 100.0 100.0 100.0 95.0 100.0 108.0\n2 \"K\" 0.0 0.0 0.0 1.0 1.0 1.0"
    merged = tmp_path / "merged.ti3"
    merged.write_text(fmt.format(n=2, rows=rows), encoding="latin-1")
    icc = tmp_path / "merged.icc"
    ascii_copy = tmp_path / "ascii.ti3"
    ascii_copy.write_text(fmt.format(n=2, rows=rows.replace("ß", "ss")),
                          encoding="latin-1")
    _icc_with_targ(icc, ascii_copy)
    assert merged_ti3_matches_profile(merged, icc)
    ascii_copy.write_text(fmt.format(n=2, rows=rows.replace("95.0", "96.0")),
                          encoding="latin-1")
    _icc_with_targ(icc, ascii_copy)
    assert not merged_ti3_matches_profile(merged, icc)


def test_s6_the_window_gets_a_plain_reason_never_errno(tmp_path, monkeypatch):
    """NIT: no "[Errno N]" reaches the user's window."""
    from core.file_manager import NewRunNotCreated, _plain_os_reason
    proj = _project(tmp_path)
    (proj.root / "runs" / "run3").mkdir()
    monkeypatch.setattr(Project, "_next_run_index", lambda self: 3)
    with pytest.raises(NewRunNotCreated) as info:
        proj.new_run(preconditioning_from=proj.run("run1"))
    shown = _plain_os_reason(info.value.__cause__ or info.value)
    assert "Errno" not in shown and "Errno" not in str(info.value)
    assert shown == "File exists"
    from ui.tabs.tab_chart import TabChart
    assert "_plain_os_reason(exc.__cause__ or exc)" in inspect.getsource(
        TabChart._on_generate)


@pytest.mark.slow
@pytest.mark.skipif(not (ARGYLL / "colprof").exists(), reason="ArgyllCMS")
def test_s8_a_real_colprof_merged_profile_is_believed_and_seeds(tmp_path):
    """Review S8 on real files: targen + fakeread make two measurements, the
    app's own merge joins them, the real colprof builds merged.icc from it.
    The check believes that profile (no false refusal), the next run seeds
    the merged measurement, and a merged.ti3 changed afterwards is refused."""
    import shutil
    import subprocess
    from core.file_manager import MergedMeasurementMissing, merged_ti3_matches_profile
    from workflow.ti3_merge import merge_preconditioning
    srgb = ARGYLL.parent / "ref" / "sRGB.icm"
    if not srgb.exists():
        pytest.skip("ArgyllCMS ref/sRGB.icm")

    def measure(stem: Path, patches: int) -> Path:
        subprocess.run([str(ARGYLL / "targen"), "-v0", "-d2", "-G",
                        "-f", str(patches), str(stem)],
                       check=True, capture_output=True, timeout=120)
        subprocess.run([str(ARGYLL / "fakeread"), str(srgb), str(stem)],
                       check=True, capture_output=True, timeout=120)
        return stem.with_suffix(".ti3")

    proj = Project.create(tmp_path / "P", "P")
    r1 = proj.current_run()
    shutil.copy2(measure(tmp_path / "a", 60), r1.measurement_ti3)
    r1.profile_icc.write_bytes(b"RUN1")
    r1.record_profile_build({"builder": "colprof", "profile": r1.profile_icc.name})
    r2 = proj.new_run(preconditioning_from=r1)
    shutil.copy2(measure(tmp_path / "b", 40), r2.measurement_ti3)
    n = merge_preconditioning(r2.measurement_ti3, r2.preconditioning_ti3,
                              r2.merged_ti3, bin_dir=ARGYLL)
    subprocess.run([str(ARGYLL / "colprof"), "-v0", "-qm", "-O", "merged.icc",
                    "merged"], cwd=r2.dir, check=True, capture_output=True,
                   timeout=600)
    r2.record_profile_build({"builder": "colprof", "profile": "merged.icc"})
    assert merged_ti3_matches_profile(r2.merged_ti3, r2.merged_icc)
    assert r2.preconditioning_seed_files() == (r2.merged_icc, r2.merged_ti3)
    r3 = proj.new_run(preconditioning_from=r2)
    from workflow.ti3_merge import set_count
    assert set_count(r3.preconditioning_ti3) == n
    text = r2.merged_ti3.read_text(encoding="latin-1")
    r2.merged_ti3.write_text(text.replace("END_DATA", "END_DATA\n", 1)
                             .replace("BEGIN_DATA\n", "BEGIN_DATA\n", 1),
                             encoding="latin-1")
    assert merged_ti3_matches_profile(r2.merged_ti3, r2.merged_icc)  # layout only
    rows = text.split("BEGIN_DATA\n", 1)
    first, rest = rows[1].split("\n", 1)
    parts = first.split()
    parts[-1] = f"{float(parts[-1]) + 1.0:.6f}"
    r2.merged_ti3.write_text(rows[0] + "BEGIN_DATA\n" + " ".join(parts) + "\n" + rest,
                             encoding="latin-1")
    with pytest.raises(MergedMeasurementMissing):
        r2.preconditioning_seed_files()
