"""A run delete interrupted by a crash is REPORTED on the next open and left
exactly as it is (2026-11-30, `core.renumber_journal`, data-safety review).

Deleting run 2 of 5 is a sequence: run 2 to the Trash, runs 3 to 5 renamed
in two phases through ``runN.chromiq-renumber-tmp``, then every
``meta.json``, the saved reports that name the runs and ``project.json``.
`delete_run` marks the sequence with ``runs/.chromiq-renumber.json``. An
automatic finish on load was built and taken out again: a journal names
files, and a stale or foreign one could have made ChromIQ write outside the
project or hide runs. So, after a crash at ANY step:

* `Project.load` writes nothing and renames nothing, anywhere under the
  folder that holds the project (byte and time-stamp identical);
* it logs what it found, and Delete is greyed with BLOCK_UNFINISHED, whose
  words say nothing was changed and where to ask.

Also here: the guards that survived (journal version, run-folder names, the
re-check inside `delete_run`), the check of every rename before the first
one, and the phase-2 rollback (a failure of the SECOND rename of phase 2
used to leave the first placed folder where it was).
"""
from __future__ import annotations

import json
import logging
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
    """Five runs, references between them, and saved reports naming runs."""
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
    run4 = proj.run("run4")
    meta = run4.load_meta()
    meta.parent_run = "run3"
    run4.save_meta(meta)
    for rid in ("run3", "run4", "run5"):
        _report(proj.run(rid).dir / "reports", root, rid)
    _report(root / "reports", root, "run4")
    return Project.load(root)


def _report(folder: Path, root: Path, rid: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    d = str(root / "runs" / rid)
    (folder / f"report_{rid}.json").write_text(json.dumps({
        "document": {"measurements": [{"dir": d, "key": d}]}}),
        encoding="utf-8")


def _disk(base: Path) -> dict:
    """Every file's bytes and modification time, and every folder, under
    *base* (the folder that HOLDS the project, so a write beside it counts)."""
    out = {}
    for p in sorted(base.rglob("*")):
        rel = p.relative_to(base).as_posix()
        if p.is_dir():
            out[rel + "/"] = None
        else:
            st = p.stat()
            out[rel] = (p.read_bytes(), st.st_mtime_ns)
    return out


def _crash_at(monkeypatch, step):
    def point(name, i=0):
        if (name, i) == step:
            raise _Crash(step)
    monkeypatch.setattr(rd, "_crash_point", point)


STEPS = [("journal_written", 0), ("trashed", 0), ("phase1", 0),
         ("phase1", 2), ("phase1_recorded", 0), ("phase2", 0), ("phase2", 1),
         ("phase2_recorded", 0), ("meta", 2), ("metas_written", 0),
         ("reports_written", 0), ("manifest_written", 0)]


def _assert_left_alone(base: Path, caplog) -> Project:
    before = _disk(base)
    with caplog.at_level(logging.ERROR, logger="core.renumber_journal"):
        again = Project.load(base / NAME)
    assert _disk(base) == before, "opening the project changed the disk"
    assert again.unfinished_delete is not None
    assert "did not finish" in caplog.text
    code = rd.plan_for(again, _Target("run1"))
    assert code == rd.BLOCK_UNFINISHED
    words = rd.block_tooltip(code)
    assert "has not changed anything" in words
    assert "GitHub" in words and "forum" in words
    assert "—" not in words
    return again


@pytest.mark.parametrize("step", STEPS, ids=[f"{n}-{i}" for n, i in STEPS])
def test_a_crash_at_any_step_is_reported_and_nothing_is_changed(
        tmp_path, monkeypatch, caplog, step):
    proj = _project(tmp_path / "crash")
    _crash_at(monkeypatch, step)
    with pytest.raises(_Crash):
        rd.delete_run(proj, rd.plan_for(proj, _Target("run2")))
    monkeypatch.setattr(rd, "_crash_point", lambda *a, **k: None)
    assert journal.journal_path(proj.runs_root).is_file()

    again = _assert_left_alone(tmp_path / "crash", caplog)
    assert again.unfinished_delete.journal_state == "ok"
    assert again.unfinished_delete.deleted == "run2"
    # a second open is the same: still nothing, still refused
    _assert_left_alone(tmp_path / "crash", caplog)


def test_a_crash_inside_the_report_rewrite_is_left_alone(
        tmp_path, monkeypatch, caplog):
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
    _assert_left_alone(tmp_path / "crash", caplog)


def test_a_leftover_temporary_folder_alone_is_enough(tmp_path, caplog):
    """A crash in a ChromIQ that wrote no journal leaves only the folder."""
    proj = _project(tmp_path / "crash")
    (proj.runs_root / "run3").rename(
        proj.runs_root / f"run3{journal.TMP_SUFFIX}")
    again = _assert_left_alone(tmp_path / "crash", caplog)
    assert again.unfinished_delete.journal is False
    assert again.unfinished_delete.tmp_folders == [f"run3{journal.TMP_SUFFIX}"]


def test_the_journal_names_no_file_and_carries_no_content(tmp_path,
                                                          monkeypatch):
    """Nothing in it could ever be written anywhere: run ids and a phase."""
    proj = _project(tmp_path / "crash")
    _crash_at(monkeypatch, ("phase1", 0))
    with pytest.raises(_Crash):
        rd.delete_run(proj, rd.plan_for(proj, _Target("run2")))
    data = json.loads(journal.journal_path(proj.runs_root).read_text(
        encoding="utf-8"))
    assert set(data) == {"operation", "deleted", "renumbering", "phase",
                         "version", "pid"}


def test_a_project_of_a_newer_chromiq_is_not_inspected(tmp_path):
    proj = _project(tmp_path / "crash")
    journal.write(proj.runs_root, {"deleted": "run2", "renumbering": [],
                                   "phase": "trash"})
    mp = proj.root / Project.MANIFEST
    data = json.loads(mp.read_text(encoding="utf-8"))
    data["schema_version"] = 999
    mp.write_text(json.dumps(data), encoding="utf-8")
    assert Project.load(proj.root).unfinished_delete is None


def test_no_journal_no_finding(tmp_path):
    proj = _project(tmp_path / "crash")
    assert Project.load(proj.root).unfinished_delete is None
    assert not journal.unfinished(proj.runs_root)


# ---------------------------------------------------------------------------
# The guards that survived: what the log is told, and the re-check
# ---------------------------------------------------------------------------

def _journal(runs: Path, data) -> None:
    journal.journal_path(runs).write_text(
        data if isinstance(data, str) else json.dumps(data), encoding="utf-8")


def test_a_journal_of_another_version_is_not_read_as_ours(tmp_path):
    runs = tmp_path / "runs"
    runs.mkdir()
    _journal(runs, {"version": 2, "deleted": "run2",
                    "renumbering": [["run3", "run2"]], "phase": "place"})
    found = journal.summarise(runs)
    assert found.journal_state == "unknown version"
    assert found.deleted == "" and found.renumbering == []


@pytest.mark.parametrize("deleted, pairs", [
    ("../../etc", [["run3", "run2"]]),
    ("run2", [["/tmp/x", "run2"]]),
    ("run2", [["run3", "../run2"]]),
    ("run2", [["run3", "runX"]]),
    ("run2", "run3"),
])
def test_names_that_are_not_run_folders_are_not_echoed(tmp_path, deleted,
                                                       pairs):
    runs = tmp_path / "runs"
    runs.mkdir()
    _journal(runs, {"version": journal.VERSION, "deleted": deleted,
                    "renumbering": pairs, "phase": "place"})
    found = journal.summarise(runs)
    assert found.journal_state == "implausible"
    assert found.deleted == "" and found.renumbering == []


@pytest.mark.parametrize("text", ["{not json", "[1, 2]"])
def test_an_unreadable_journal_is_said_to_be_so(tmp_path, text):
    runs = tmp_path / "runs"
    runs.mkdir()
    _journal(runs, text)
    assert journal.summarise(runs).journal_state == "unreadable"


def test_a_marker_too_large_is_not_read(tmp_path):
    """Safety review nit (2026-11-30): the marker is read only up to
    MAX_JOURNAL_BYTES; a bigger file is reported unreadable, unread."""
    runs = tmp_path / "runs"
    runs.mkdir()
    padding = " " * (journal.MAX_JOURNAL_BYTES + 10)
    _journal(runs, json.dumps({"version": journal.VERSION, "deleted": "run2",
                               "renumbering": [["run3", "run2"]],
                               "phase": "place"}) + padding)
    found = journal.summarise(runs)
    assert found.journal_state == "unreadable"
    assert found.deleted == "" and found.renumbering == []


def test_the_phase_cannot_add_lines_to_the_log(tmp_path, caplog):
    """Safety review nit (2026-11-30): a hand-made ``phase`` is logged with
    repr and cut short, so it cannot write a fake log line."""
    root = tmp_path / "proj"
    runs = root / "runs"
    runs.mkdir(parents=True)
    fake = "place\nERROR fake line " + "x" * 500
    _journal(runs, {"version": journal.VERSION, "deleted": "run2",
                    "renumbering": [["run3", "run2"]], "phase": fake})
    with caplog.at_level(logging.ERROR, logger=journal.__name__):
        found = journal.inspect(root)
    assert found is not None
    assert len(found.phase) <= journal.MAX_PHASE_CHARS
    text = "\n".join(r.getMessage() for r in caplog.records)
    assert "\nERROR fake line" not in text
    assert "'place\\nERROR fake line" in text
    assert "x" * (journal.MAX_PHASE_CHARS + 1) not in text


@pytest.mark.parametrize("leftover", ["journal", "tmp"])
def test_delete_run_asks_again_and_moves_nothing(tmp_path, leftover):
    """The plan was made before the leftover appeared: delete_run itself
    refuses, with the §M window's words, and nothing moves."""
    proj = _project(tmp_path / "crash")
    plan = rd.plan_for(proj, _Target("run2"))
    assert isinstance(plan, rd.DeletePlan)
    if leftover == "journal":
        _journal(proj.runs_root, "{}")
    else:
        (proj.runs_root / f"run9{journal.TMP_SUFFIX}").mkdir()
    before = _disk(tmp_path / "crash")
    with pytest.raises(rd.DeleteFailed) as exc:
        rd.delete_run(proj, plan)
    assert _disk(tmp_path / "crash") == before
    title, body = exc.value.message
    assert title == rd.refusal_title()
    assert rd.block_tooltip(rd.BLOCK_UNFINISHED) in body


# ---------------------------------------------------------------------------
# Every rename is checked before the first one
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("with_content", [True, False])
def test_a_folder_in_the_way_stops_the_delete_before_anything_moves(
        tmp_path, with_content):
    """Manifest run1, run3, run4 and a stray ``run2`` folder: deleting run1
    would move run4 onto ``run2``. An EMPTY one would be replaced by a POSIX
    rename without a word; a full one would stop the renames half way."""
    base = tmp_path / "crash"
    proj = _project(base)
    rd.delete_run(proj, rd.plan_for(proj, _Target("run2")))   # run1..run4
    proj = Project.load(proj.root)
    proj.set_runs(["run1", "run3", "run4"], current="run4")    # run2 unlisted
    stray = proj.runs_root / "run2"
    if not with_content:
        for f in sorted(stray.rglob("*"), reverse=True):
            f.unlink() if f.is_file() else f.rmdir()
    plan = rd.plan_for(proj, _Target("run1"))
    assert plan.renumbering == [("run3", "run1"), ("run4", "run2")]
    before = _disk(base)
    with pytest.raises(rd.DeleteFailed) as exc:
        rd.delete_run(proj, plan)
    assert _disk(base) == before, "something moved"
    assert exc.value.paths == [str(stray)]
    title, body = exc.value.message
    assert title == "Profile run 1 was not deleted"
    assert str(stray) in body and "Nothing was deleted or renumbered." in body
    assert not journal.unfinished(proj.runs_root)


# ---------------------------------------------------------------------------
# The phase-2 rollback (review item c)
# ---------------------------------------------------------------------------

def test_a_failure_of_the_second_rename_of_phase_2_puts_everything_back(
        tmp_path, monkeypatch):
    """Phase 1 is calls 1 to 3, phase 2 calls 4 to 6: call 5 fails with
    run3 already placed as run2. Before the fix only phase 1 was rolled
    back, so run3's folder stayed under the name run2."""
    proj = _project(tmp_path / "crash")
    real = Path.rename
    calls = {"n": 0}

    def flaky(self, target):
        calls["n"] += 1
        if calls["n"] == 5:
            raise OSError("in use")
        return real(self, target)

    monkeypatch.setattr(Path, "rename", flaky)
    with pytest.raises(rd.DeleteFailed):
        rd.delete_run(proj, rd.plan_for(proj, _Target("run2")))
    monkeypatch.setattr(Path, "rename", real)
    runs = proj.runs_root
    assert sorted(d.name for d in runs.iterdir() if d.is_dir()) == \
        ["run1", "run3", "run4", "run5"]
    for rid in ("run1", "run3", "run4", "run5"):
        assert (runs / rid / "marker.txt").read_text(encoding="utf-8") == rid
    assert not journal.unfinished(runs), "a clean rollback leaves no marker"


def test_a_rollback_that_fails_keeps_the_marker(tmp_path, monkeypatch, caplog):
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
    assert data["phase"] == journal.PHASE_ROLLBACK_FAILED
    _assert_left_alone(tmp_path / "crash", caplog)


def test_an_ordinary_delete_leaves_no_marker(tmp_path):
    proj = _project(tmp_path / "crash")
    rd.delete_run(proj, rd.plan_for(proj, _Target("run2")))
    assert not journal.unfinished(proj.runs_root)
    assert not any(p.name.startswith(".chromiq-renumber")
                   for p in proj.runs_root.iterdir())
    assert [r.id for r in Project.load(proj.root).all_runs()] == \
        ["run1", "run2", "run3", "run4"]
