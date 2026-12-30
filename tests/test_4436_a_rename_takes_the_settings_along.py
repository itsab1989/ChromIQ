"""4.3.136: after a rename the settings name the project's files where they are.

The calibration in the layout panel, printtarg's -K / -I and the stored
settings went on naming the old folder. Generate Chart then failed, and only
after the run's measurement had been moved to old/.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from core.stored_paths import after_rename
from tests.test_4436_a_rename_keeps_the_bars_chart import (  # noqa: F401
    NEW, PRJ, open_project, rename)


def cal_of(root: Path, name: str) -> Path:
    return root / "cal" / f"{name}-cal.cal"


def strings_below(root: Path, gone: Path) -> "list[str]":
    """Every settings file of the project that still names *gone*."""
    return [str(p.relative_to(root)) for p in root.rglob("*.json")
            if str(gone) + "/" in p.read_text(encoding="utf-8")]


@pytest.fixture
def told(monkeypatch):
    """What the plain message windows said, instead of opening them."""
    from ui.tabs import tab_chart as T
    said = []

    class Box:
        def __init__(self, title, body, *_a, **_k):
            said.append((title, body))

        def exec(self):
            return 1
    monkeypatch.setattr(T, "InfoDialog", Box)
    return said


def with_calibration(w, root, engine):
    """The project's calibration chosen in every field, and stored."""
    tc = w._tab_chart
    cal = str(cal_of(root, PRJ))
    assert Path(cal).is_file(), "test setup"
    tc._manual_layout_panel.set_cal(cal, "apply")
    tc._manual_cal_k_pw.set_value(cal)
    tc._manual_cal_k_pw.set_user_enabled(True)
    tc.save_target_settings()
    assert strings_below(root, root), "test setup: stored"
    return tc


@pytest.mark.parametrize("engine", [True, False])
def test_the_options_and_the_stored_settings_follow(
        open_project, qapp, monkeypatch, engine):          # noqa: F811
    w, root = open_project("run 1", "manual", engine)
    tc = with_calibration(w, root, engine)
    tc._mark_settings_applied()
    w._settings.set("manual_defaults_test", {"-K": str(cal_of(root, PRJ))})
    now = rename(w, monkeypatch, root)
    qapp.processEvents()
    want = str(cal_of(now, NEW))
    assert Path(want).is_file()
    assert tc._manual_layout_panel.cal_settings() == (want, True)
    assert tc._manual_cal_k_pw.get_raw_value() == want
    assert tc._manual_cal_k_pw.is_enabled_by_user
    assert strings_below(now, root) == []
    assert w._settings.get("manual_defaults_test") == {"-K": want}
    assert tc._applied_sig == tc._chart_settings_fingerprint(), \
        "a rename is no change of the settings"
    assert not tc._missing_build_files(True)


def test_a_change_not_applied_is_still_one(
        open_project, qapp, monkeypatch):                  # noqa: F811
    w, root = open_project("run 1")
    tc = w._tab_chart
    tc._mark_settings_applied()
    tc._manual_layout_panel.set_cal(str(cal_of(root, PRJ)), "embed")
    tc._manual_chart_notes_edit.setText("typed, not applied")
    rename(w, monkeypatch, root)
    qapp.processEvents()
    assert tc._applied_sig != tc._chart_settings_fingerprint()
    assert tc._manual_chart_notes_edit.text() == "typed, not applied"


def test_only_paths_of_the_project_change(tmp_path):
    old, new = tmp_path / "Demo", tmp_path / "Neu"
    (new / "cal").mkdir(parents=True)
    (new / "cal" / "Neu-cal.cal").write_text("x", encoding="utf-8")
    (new / "Demo-notes.txt").write_text("x", encoding="utf-8")
    assert after_rename(str(old / "cal/Demo-cal.cal"), old, new) == str(
        new / "cal/Neu-cal.cal")
    # a file of the person's own keeps its name, as in the rename itself
    assert after_rename(str(old / "Demo-notes.txt"), old, new) == str(
        new / "Demo-notes.txt")
    # one that is missing gets the name it would have had
    assert after_rename(str(old / "runs/run1/Demo.icc"), old, new) == str(
        new / "runs/run1/Neu.icc")
    for other in (str(tmp_path / "Demo-2/cal/Demo-cal.cal"),
                  str(tmp_path / "Demo.icc"), "Demo", "", "cal/Demo-cal.cal",
                  str(old), "/Library/ColorSync/Demo.icc"):
        assert after_rename(other, old, new) is None, other


# -- opening a project changes no stored path -----------------------------

@pytest.fixture
def renamed_once(tmp_path):
    """The project Second, which was called First, and its stored path."""
    from core.file_manager import FileManager
    from core.settings import AppSettings
    out = tmp_path / "out"
    s = AppSettings()
    s.set("custom_output_path", str(out))
    root = out / "Second"
    (root / "cal").mkdir(parents=True)
    (root / "runs/run1").mkdir(parents=True)
    (root / "project.json").write_text(json.dumps({
        "schema_version": 2, "target_name": "Second", "current_run": "run1",
        "runs": ["run1"], "former_names": ["First"]}), encoding="utf-8")
    (root / "cal/Second-cal.cal").write_text("SECOND", encoding="utf-8")
    meta = root / "runs/run1/meta.json"
    path = out / "First/cal/First-cal.cal"
    meta.write_text(json.dumps(
        {"create_chart_ui": {"engine_cal": {"path": str(path),
                                            "mode": "apply"}}}),
        encoding="utf-8")

    def opened(name="Second"):
        fm = FileManager(s)
        fm.set_target_name(name)
        fm.project()
        return fm
    return out, meta, path, opened


def test_opening_a_renamed_project_changes_no_stored_path(renamed_once):
    _out, meta, _path, opened = renamed_once
    before = meta.read_bytes()
    opened()
    assert meta.read_bytes() == before


@pytest.mark.parametrize("then", ["renamed", "deleted"])
def test_another_projects_calibration_is_never_swapped_for_ours(
        renamed_once, then):
    """First became Second. A NEW First was made, and Second uses that one's
    calibration. The new First goes: Second's own .cal is another printer's."""
    out, meta, path, opened = renamed_once
    path.parent.mkdir(parents=True)
    path.write_text("THE NEW FIRST", encoding="utf-8")
    before = meta.read_bytes()
    fm = opened("First")
    if then == "renamed":
        fm.rename_existing_project(out / "First", "Third")
    else:
        shutil.rmtree(out / "First")
    opened()
    assert meta.read_bytes() == before


# -- Generate Chart asks before it moves anything -------------------------

@pytest.mark.parametrize("engine, option", [
    (True, "panel"), (False, "-K"), (False, "-I"), (True, "-c"), (True, "-C"),
    (True, "picture")])
def test_a_missing_file_stops_the_build_before_the_measurement_moves(
        open_project, qapp, qtbot, monkeypatch, told, engine, option):  # noqa: F811
    w, root = open_project("run 1", "manual", engine)
    tc = w._tab_chart
    gone = str(root.parent / "gone.cal")
    if option == "panel":
        tc._manual_layout_panel.set_cal(gone, "apply")
    elif option == "picture":
        p = tc._manual_layout_panel
        p.clip_image_path.setText(gone)
        p.clip_content_mode.setCurrentIndex(p.clip_content_mode.findData("image"))
        assert not p._clip_content_grp.isHidden(), "test setup"
    else:
        tool = "targen" if option in ("-c", "-C") else "printtarg"
        pw = next(x for x in tc._manual_widgets[tool] if x.flag == option)
        pw.set_value(gone)
        pw.set_user_enabled(True)
    qtbot.waitUntil(lambda: not tc._patch_set_question_pending(),
                    timeout=60000)
    before = sorted(p for p in (root / "runs/run1").rglob("*") if p.is_file())
    assert any(p.suffix == ".ti3" for p in before), "test setup"
    # the questions of the way there are answered "go on"
    monkeypatch.setattr(tc, "_gate_typed_project_name", lambda: (True, True))
    built = []
    for name in ("generate", "load_ti1_and_generate_preview"):
        monkeypatch.setattr(tc._creator, name,
                            lambda *a, **k: built.append(a))
    if option in ("-c", "-C"):
        # targen makes the patches
        tc._preset_ti1_path = tc._preset_ti1_targen_sig = None
    tc._on_generate()
    after = sorted(p for p in (root / "runs/run1").rglob("*")
                   if p.is_file() and p.name != "meta.json")
    assert not built
    assert after == [p for p in before if p.name != "meta.json"]
    assert len(told) == 1 and gone in told[0][1], told
    assert tc._generate_btn.isEnabled()


def test_the_live_preview_says_nothing(
        open_project, qapp, monkeypatch, told):            # noqa: F811
    w, root = open_project("run 1")
    tc = w._tab_chart
    tc._manual_layout_panel.set_cal(str(root / "gone.cal"), "apply")
    ti1 = root / f"runs/run1/{PRJ}.ti1"
    assert tc._generate_from_ti1(ti1, ask=False, preview=True) is False
    assert told == []


# -- a rename that cannot be done -----------------------------------------

def tree(root: Path) -> dict:
    """Every file but the caches: a background reader may write
    ``cache/patch-set-origin.json`` at any moment (seen in two full runs,
    2026-12-30), and a cache is always safe to delete."""
    return {str(p.relative_to(root)): p.read_bytes()
            for p in root.rglob("*")
            if p.is_file() and "cache" not in p.relative_to(root).parts}


@pytest.mark.parametrize("step", ["folder", "a file", "project.json"])
def test_a_rename_that_fails_leaves_everything_open(
        open_project, qapp, monkeypatch, told, step):      # noqa: F811
    w, root = open_project("run 1")
    tc = w._tab_chart
    tc.save_target_settings()
    tc._manual_chart_notes_edit.setText("typed, not applied")
    before = tree(root)
    real = Path.rename

    def refuse(self, to):
        if ((step == "folder" and self == root)
                or (step == "a file" and Path(to).name == f"{NEW}.icc")
                or (step == "a file" and Path(to).name == f"{NEW}.ti3")):
            raise PermissionError(13, "in use")
        return real(self, to)
    monkeypatch.setattr(Path, "rename", refuse)
    if step == "project.json":
        from core.file_manager import Project
        monkeypatch.setattr(Project, "save_manifest", lambda _s: (
            _ for _ in ()).throw(PermissionError(13, "in use")))
    from ui.tabs import tab_chart as T
    monkeypatch.setattr(T, "TargetChangeDialog", type("D", (), {
        "__init__": lambda *_a, **_k: None, "exec": lambda _s: 1,
        "result_action": lambda _s: T.TargetChangeAction.RENAME}))
    edit = tc._manual_target_name_edit
    monkeypatch.setattr(w._file_mgr, "project_has_built_profile",
                        lambda _n: False)
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QLabel
    edit.selectAll()
    QTest.keyClicks(edit, NEW)
    tc._maybe_rename_on_edit(edit, QLabel())
    qapp.processEvents()
    assert len(told) == 1 and NEW in told[0][1]
    assert edit.text() == PRJ
    assert tc._last_target_name == PRJ
    assert not (root.parent / NEW).exists()
    assert tree(root) == before
    assert w._file_mgr.has_project() and w._file_mgr.project().root == root
    assert tc._manual_chart_notes_edit.text() == "typed, not applied"
    assert tc._shown_chart_ti2 == root / f"runs/run1/{PRJ}.ti2"


def test_what_cannot_be_put_back_is_said(tmp_path, monkeypatch, qapp):
    from core.file_manager import FileManager, ProjectRenameHalfDone
    from core.settings import AppSettings
    from workflow import measurement_messages as M
    out = tmp_path / "out"
    s = AppSettings()
    s.set("custom_output_path", str(out))
    fm = FileManager(s)
    fm.set_target_name("Demo")
    run = fm.project().current_run()
    for ext in ("ti1", "ti2"):
        (run.dir / f"Demo.{ext}").write_text("x", encoding="utf-8")
    real = Path.rename

    def refuse(self, to):
        if Path(to).name in ("Neu.ti2", "Demo.ti1") \
                or (self.name == "Neu" and Path(to).name == "Demo"):
            raise PermissionError(13, "in use")
        return real(self, to)
    monkeypatch.setattr(Path, "rename", refuse)
    with pytest.raises(ProjectRenameHalfDone) as e:
        fm.rename_existing_project(out / "Demo", "Neu")
    assert e.value.folder == out / "Neu"
    assert e.value.files == [out / "Neu/runs/run1/Neu.ti1"]
    _t, body = M.rename_half_done_text(e.value, name="Demo", new="Neu")
    assert str(out / "Neu") in body and "Neu.ti1" in body
    monkeypatch.undo()
    # opened again, it is offered to finish: its files carry the old name
    assert fm.name_its_files_carry(out / "Neu") == "Demo"


def test_a_guide_that_cannot_be_written_is_no_failure(tmp_path, monkeypatch):
    from core.file_manager import FileManager, Project
    from core.settings import AppSettings
    s = AppSettings()
    s.set("custom_output_path", str(tmp_path))
    fm = FileManager(s)
    fm.set_target_name("Demo")
    fm.project()
    real = Project.write_readme
    monkeypatch.setattr(Project, "write_readme", lambda p: real(p) if
                        p.target_name != "Neu" else (_ for _ in ()).throw(
                            PermissionError(13, "no")))
    assert fm.rename_existing_project(tmp_path / "Demo", "Neu").is_dir()
    assert fm.project().target_name == "Neu"


def test_a_project_that_cannot_be_deleted_stays_open(
        open_project, qapp, monkeypatch, told):            # noqa: F811
    from core import trash
    from ui.tabs import tab_chart as T
    w, root = open_project("run 1")
    tc = w._tab_chart
    before = tree(root)
    monkeypatch.setattr(trash, "move_to_trash",
                        lambda _p: trash.TrashResult(False, reason="Because."))
    monkeypatch.setattr(T, "TargetChangeDialog", type("D", (), {
        "__init__": lambda *_a, **_k: None, "exec": lambda _s: 1,
        "result_action": lambda _s: T.TargetChangeAction.DELETE}))
    assert tc._handle_target_rename(NEW) is False
    assert len(told) == 1 and "Because." in told[0][1]
    assert tree(root) == before and w._file_mgr.project().root == root


def test_a_stored_path_is_followed_even_when_its_file_is_missing(tmp_path):
    from core.stored_paths import follow_rename
    new = tmp_path / "Neu"
    (new / "runs/run1/old/x").mkdir(parents=True)
    gone = json.dumps({"a": [str(tmp_path / "Demo/cal/Demo-cal.cal")],
                       "Grün": 1.50, "b": "/elsewhere/Demo/x.icc"},
                      ensure_ascii=False)
    for p in (new / "runs/run1/meta.json", new / "runs/run1/old/x/meta.json"):
        p.write_text(gone, encoding="utf-8")
    assert follow_rename(tmp_path / "Demo", new) == 1
    assert (new / "runs/run1/meta.json").read_text(encoding="utf-8") == \
        gone.replace(str(tmp_path / "Demo/cal/Demo-cal.cal"),
                     str(new / "cal/Neu-cal.cal"))
    assert (new / "runs/run1/old/x/meta.json").read_text(
        encoding="utf-8") == gone, "what lies in old/ is history"
