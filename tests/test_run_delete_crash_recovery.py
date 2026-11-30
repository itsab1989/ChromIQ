"""A run delete interrupted by a crash is finished (or rolled back) on the
next open, never left half done (2026-11-30, `core.renumber_journal`).

Deleting run 2 of 5 is a sequence: run 2 to the Trash, runs 3 to 5 renamed
in two phases through ``runN.chromiq-renumber-tmp``, then every
``meta.json``, the saved reports that name the runs and ``project.json``.
Before the journal a crash between two steps was never repaired: a leftover
temporary folder showed as a run, and moved folders whose meta and reports
were not yet rewritten pointed at the OTHER run's measurement.

Each test here kills the delete at one step (a ``BaseException`` the
delete's own ``except OSError`` rollback cannot catch, which is what a dead
process looks like from the disk), opens the project again with
`Project.load`, and compares EVERYTHING with the same delete run without a
crash on an identical project: folder names and contents, each meta's run
ids, each report's text, the manifest. A crash before the run left changes
nothing at all.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import core.renumber_journal as journal
import core.run_delete as rd
from core.file_manager import Project, RunMeta

NAME = "Crash-Test-P"


class _Crash(BaseException):
    """The process died here."""


class _Target:
    def __init__(self, profile_run):
        self.profile_run = profile_run
        self.run_type = "profiling"
        self.verification_id = ""

    def is_verification(self):
        return False


def _project(base: Path) -> Project:
    """Five runs; run 4 refined from run 3, run 5 seeded from run 2 (the one
    deleted) and duplicated from run 4; a saved report in runs 3, 4 and 5
    naming its own run, and one in the project's reports folder naming run 4."""
    root = base / NAME
    (root / "runs").mkdir(parents=True)
    (root / Project.MANIFEST).write_text(json.dumps({
        "schema_version": 3, "created_at": "", "target_name": NAME,
        "current_run": "run1", "runs": ["run1"]}), encoding="utf-8")
    proj = Project.load(root)
    for _ in range(4):
        proj.new_run()
    for r in proj.all_runs():
        r.ensure_dir()
        if not r.meta_path.exists():
            r.save_meta(RunMeta.fresh(r.id))
        (r.dir / "marker.txt").write_text(r.id, encoding="utf-8")
    for rid, attrs in (("run4", {"parent_run": "run3",
                                 "preconditioning_source_run": "run3"}),
                       ("run5", {"preconditioning_source_run": "run2",
                                 "duplicated_from": "run4"})):
        run = proj.run(rid)
        meta = run.load_meta()
        for k, v in attrs.items():
            setattr(meta, k, v)
        run.save_meta(meta)
    for rid in ("run3", "run4", "run5"):
        _report(proj.run(rid).dir / "reports", root, rid)
    _report(root / "reports", root, "run4")
    return Project.load(root)


def _report(folder: Path, root: Path, rid: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    d = str(root / "runs" / rid)
    (folder / f"report_{rid}.json").write_text(json.dumps({
        "document": {"measurements": [{"dir": d, "key": d}]},
        "note": f"made in {rid}"}, indent=2), encoding="utf-8")


def _state(root: Path) -> dict:
    """Everything a delete changes, with the project's own path taken out so
    two identical projects in different places compare equal."""
    out: dict = {}
    for f in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = f.relative_to(root).as_posix()
        if rel.startswith("README") or rel.endswith(".refs-tmp"):
            continue
        text = f.read_text(encoding="utf-8")
        if f.name == "meta.json":
            m = json.loads(text)
            text = {k: m.get(k) for k in journal.META_FIELDS}
        elif f.name == Project.MANIFEST:
            m = json.loads(text)
            text = {k: m.get(k) for k in ("runs", "current_run")}
        else:
            text = text.replace(str(root), "<ROOT>")
        out[rel] = text
    out["<dirs>"] = sorted(d.name for d in (root / "runs").iterdir()
                           if d.is_dir())
    return out


@pytest.fixture
def reference(tmp_path):
    """The state an uninterrupted delete of run 2 leaves, and before it."""
    proj = _project(tmp_path / "ref")
    before = _state(proj.root)
    rd.delete_run(proj, rd.plan_for(proj, _Target("run2")))
    after = _state(proj.root)
    # the fixture itself is checked: the delete really did rewrite every kind
    # of reference, so the crash tests below compare something real
    assert after["<dirs>"] == ["run1", "run2", "run3", "run4"]
    assert after["runs/run3/meta.json"] == {
        "run_id": "run3", "parent_run": "run2",
        "preconditioning_source_run": "run2", "duplicated_from": None}
    assert after["runs/run4/meta.json"] == {
        "run_id": "run4", "parent_run": None,
        "preconditioning_source_run": None, "duplicated_from": "run3"}
    assert "<ROOT>/runs/run3" in after["runs/run3/reports/report_run4.json"]
    assert "<ROOT>/runs/run3" in after["reports/report_run4.json"]
    assert after[Project.MANIFEST]["runs"] == ["run1", "run2", "run3", "run4"]
    return before, after


STEPS = [("trashed", 0), ("phase1", 0), ("phase1", 1), ("phase1", 2),
         ("phase1_recorded", 0), ("phase2", 0), ("phase2", 1), ("phase2", 2),
         ("phase2_recorded", 0), ("meta", 1), ("meta", 3),
         ("metas_written", 0), ("reports_written", 0),
         ("manifest_written", 0)]


def _crash_at(monkeypatch, step):
    def point(name, i=0):
        if (name, i) == step:
            raise _Crash(step)
    monkeypatch.setattr(rd, "_crash_point", point)


def _as_if_the_process_died(root: Path, monkeypatch) -> None:
    """The journal's owner is gone: pid 0 is never a live ChromIQ."""
    jp = journal.journal_path(root / "runs")
    data = json.loads(jp.read_text(encoding="utf-8"))
    data["pid"] = 0
    jp.write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(rd, "_crash_point", lambda *a, **k: None)


@pytest.mark.parametrize("step", STEPS, ids=[f"{n}-{i}" for n, i in STEPS])
def test_a_crash_at_any_step_is_finished_on_the_next_open(
        tmp_path, monkeypatch, reference, step):
    _before, after = reference
    proj = _project(tmp_path / "crash")
    _crash_at(monkeypatch, step)
    with pytest.raises(_Crash):
        rd.delete_run(proj, rd.plan_for(proj, _Target("run2")))
    assert journal.pending(proj.runs_root), "the journal must survive a crash"
    _as_if_the_process_died(proj.root, monkeypatch)

    again = Project.load(proj.root)

    assert again.renumber_recovery.outcome == "finished", \
        again.renumber_recovery
    assert not journal.pending(proj.runs_root)
    assert _state(proj.root) == after
    assert not any(journal.TMP_SUFFIX in d.name
                   for d in proj.runs_root.iterdir())
    assert [r.id for r in again.all_runs()] == ["run1", "run2", "run3", "run4"]
    # …and Delete works again
    assert isinstance(rd.plan_for(again, _Target("run1")), rd.DeletePlan)


def test_a_crash_before_the_run_left_changes_nothing(
        tmp_path, monkeypatch, reference):
    before, _after = reference
    proj = _project(tmp_path / "crash")
    _crash_at(monkeypatch, ("journal_written", 0))
    with pytest.raises(_Crash):
        rd.delete_run(proj, rd.plan_for(proj, _Target("run2")))
    _as_if_the_process_died(proj.root, monkeypatch)

    again = Project.load(proj.root)

    assert again.renumber_recovery.outcome == "rolled_back"
    assert not journal.pending(proj.runs_root)
    assert _state(proj.root) == before


def test_a_crash_inside_the_report_rewrite_is_finished(
        tmp_path, monkeypatch, reference):
    """`apply_plan` writes one file at a time: a crash after the first."""
    _before, after = reference
    import core.report_refs as rr
    proj = _project(tmp_path / "crash")
    real = rr._swap_in
    calls = {"n": 0}

    def swap(path, data):
        calls["n"] += 1
        if calls["n"] == 2:
            raise _Crash("mid-report")
        return real(path, data)

    monkeypatch.setattr(rr, "_swap_in", swap)
    with pytest.raises(_Crash):
        rd.delete_run(proj, rd.plan_for(proj, _Target("run2")))
    monkeypatch.setattr(rr, "_swap_in", real)
    _as_if_the_process_died(proj.root, monkeypatch)

    again = Project.load(proj.root)

    assert again.renumber_recovery.outcome == "finished"
    assert _state(proj.root) == after


def test_a_delete_still_running_is_left_alone(tmp_path, monkeypatch):
    """A journal whose process is alive (this one) belongs to a delete that
    is WORKING: a second load must not 'repair' it under its feet."""
    proj = _project(tmp_path / "crash")
    _crash_at(monkeypatch, ("phase1", 1))
    with pytest.raises(_Crash):
        rd.delete_run(proj, rd.plan_for(proj, _Target("run2")))
    dirs = sorted(d.name for d in proj.runs_root.iterdir() if d.is_dir())

    again = Project.load(proj.root)

    assert again.renumber_recovery.outcome == "busy"
    assert journal.pending(proj.runs_root)
    assert sorted(d.name for d in proj.runs_root.iterdir()
                  if d.is_dir()) == dirs


def test_a_folder_put_back_by_hand_stops_the_repair_and_keeps_everything(
        tmp_path, monkeypatch):
    """Phase 2 half done, then somebody makes a folder where a run has to
    go. Recovery must not rename onto it (POSIX lets a rename replace an
    EMPTY folder): it stops, keeps every folder and the journal, and Delete
    says why it is refused."""
    proj = _project(tmp_path / "crash")
    _crash_at(monkeypatch, ("phase2", 0))      # run3 -> run2 placed
    with pytest.raises(_Crash):
        rd.delete_run(proj, rd.plan_for(proj, _Target("run2")))
    (proj.runs_root / "run3").mkdir()           # where run4 must go
    _as_if_the_process_died(proj.root, monkeypatch)
    dirs = sorted(d.name for d in proj.runs_root.iterdir() if d.is_dir())

    again = Project.load(proj.root)

    assert again.renumber_recovery.outcome == "stuck"
    assert journal.pending(proj.runs_root)
    assert sorted(d.name for d in proj.runs_root.iterdir()
                  if d.is_dir()) == dirs
    assert (proj.runs_root / f"run4{journal.TMP_SUFFIX}" / "marker.txt"
            ).read_text(encoding="utf-8") == "run4"
    code = rd.plan_for(again, _Target("run1"))
    assert code == rd.BLOCK_UNFINISHED
    assert ".chromiq-renumber.json" in rd.block_tooltip(code)


def test_a_report_changed_after_the_crash_is_not_overwritten(
        tmp_path, monkeypatch):
    proj = _project(tmp_path / "crash")
    _crash_at(monkeypatch, ("metas_written", 0))
    with pytest.raises(_Crash):
        rd.delete_run(proj, rd.plan_for(proj, _Target("run2")))
    mine = proj.root / "reports" / "report_run4.json"
    mine.write_text('{"edited": "by hand"}', encoding="utf-8")
    _as_if_the_process_died(proj.root, monkeypatch)

    Project.load(proj.root)

    assert json.loads(mine.read_text(encoding="utf-8")) == {"edited": "by hand"}
    assert not journal.pending(proj.runs_root)


def test_a_rollback_that_fails_keeps_the_journal_and_refuses_delete(
        tmp_path, monkeypatch):
    """A rename fails (a file open on Windows) and so does putting a folder
    back: the folders are in no numbering at all. The journal is kept, marked,
    nothing is guessed on the next open, and Delete says why."""
    proj = _project(tmp_path / "crash")
    real = Path.rename
    calls = {"n": 0}

    def flaky(self, target):
        calls["n"] += 1
        if calls["n"] >= 3:
            raise OSError("in use")
        return real(self, target)

    monkeypatch.setattr(Path, "rename", flaky)
    with pytest.raises(rd.DeleteFailed):
        rd.delete_run(proj, rd.plan_for(proj, _Target("run2")))
    monkeypatch.setattr(Path, "rename", real)
    data = json.loads(journal.journal_path(proj.runs_root).read_text(
        encoding="utf-8"))
    assert data["phase"] == "rollback_failed"
    _as_if_the_process_died(proj.root, monkeypatch)
    dirs = sorted(d.name for d in proj.runs_root.iterdir() if d.is_dir())

    again = Project.load(proj.root)

    assert again.renumber_recovery.outcome == "stuck"
    assert sorted(d.name for d in proj.runs_root.iterdir()
                  if d.is_dir()) == dirs
    assert rd.plan_for(again, _Target("run1")) == rd.BLOCK_UNFINISHED


def test_a_rollback_that_works_leaves_no_journal(tmp_path, monkeypatch):
    """The old promise still holds: a rename that fails is rolled back and
    the numbering is left as it was, with nothing left to repair."""
    proj = _project(tmp_path / "crash")
    real = Path.rename
    calls = {"n": 0}

    def flaky(self, target):
        calls["n"] += 1
        if calls["n"] == 4:                    # the first rename of phase 2
            raise OSError("in use")
        return real(self, target)

    monkeypatch.setattr(Path, "rename", flaky)
    with pytest.raises(rd.DeleteFailed):
        rd.delete_run(proj, rd.plan_for(proj, _Target("run2")))
    monkeypatch.setattr(Path, "rename", real)
    assert not journal.pending(proj.runs_root)
    assert sorted(d.name for d in proj.runs_root.iterdir() if d.is_dir()) \
        == ["run1", "run3", "run4", "run5"]


def test_an_ordinary_delete_leaves_no_journal(tmp_path):
    proj = _project(tmp_path / "crash")
    rd.delete_run(proj, rd.plan_for(proj, _Target("run5")))
    assert not journal.pending(proj.runs_root)
    assert not any(p.name.startswith(".chromiq-renumber")
                   for p in proj.runs_root.iterdir())


def test_a_project_without_a_journal_costs_nothing(tmp_path):
    proj = _project(tmp_path / "crash")
    assert Project.load(proj.root).renumber_recovery is None
