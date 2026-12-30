"""4.3.139: a second ChromIQ opens a project while the first one builds a chart
in it. It took the running build's copy of the old chart for one a crash had
left, put the old chart back over the new files and removed the copy. Two real
processes; the lock goes with the process, so a crash is repaired as before."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from core import keep_files as KF
from core.file_manager import Project, copy_profiling_aside

ROOT = Path(__file__).resolve().parent.parent
BUILD = '''
import sys
sys.path.insert(0, sys.argv[1])
from pathlib import Path
from core.file_manager import Project, copy_profiling_aside
from core.keep_files import put_back
proj = Project.load(Path(sys.argv[2]))
kind = sys.argv[3]
if kind == "verification":
    at = proj.current_run()
    bak = copy_profiling_aside(at.dir, [at.chart_ti1, at.chart_ti2])
    stash = at.reset_chart_artefacts(stash=True)
elif kind == "run":
    at = proj.current_run()
    stash = at.reset_chart_artefacts(stash=True)
else:
    at = proj.calibration
    stash = at.reset(stash=True).stash
at.chart_ti2.with_suffix(".ti1").write_text("new", encoding="utf-8")
print("building", flush=True)
answer = sys.stdin.readline().strip()
if answer == "finish":
    at.chart_ti2.write_text("new", encoding="utf-8")
    at.settle_chart_stash(stash, built=True)
    if kind == "verification":
        put_back(bak, at.dir)
    print("finished", flush=True)
'''


@pytest.fixture(autouse=True)
def _nothing_locked_by_another_test(monkeypatch):
    """A test that only looks into a stash and never finishes the build leaves
    its lock in this process."""
    monkeypatch.setattr(KF, "_HELD", {})


@pytest.fixture(params=["run", "calibration", "verification"])
def other(tmp_path, request):
    proj = Project.create(tmp_path / "Proj", "Proj")
    at = proj.calibration if request.param == "calibration" \
        else proj.current_run()
    at.dir.mkdir(exist_ok=True)
    at.old_ti1 = at.chart_ti2.with_suffix(".ti1")
    for p in (at.old_ti1, at.chart_ti2):
        p.write_text("old", encoding="utf-8")
    p = subprocess.Popen(
        [sys.executable, "-c", BUILD, str(ROOT), str(proj.root),
         request.param], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        text=True, encoding="utf-8")
    try:
        assert p.stdout.readline().strip() == "building"
        yield request.param, proj, at, p
    finally:
        p.kill()
        p.communicate(timeout=120)


def test_a_running_build_is_left_alone(other):
    kind, proj, at, p = other
    asides = sorted(x.name for x in at.dir.glob(".*") if x.is_dir())
    assert asides
    for _ in range(2):
        Project.load(proj.root)
        assert sorted(x.name for x in at.dir.glob(".*")
                      if x.is_dir()) == asides
        assert at.old_ti1.read_text(encoding="utf-8") == "new"
        assert not at.chart_ti2.exists()
    p.stdin.write("finish\n")
    p.stdin.flush()
    assert p.stdout.readline().strip() == "finished"
    want = "old" if kind == "verification" else "new"
    assert at.chart_ti2.read_text(encoding="utf-8") == want
    assert not [x for x in at.dir.glob(".*") if x.is_dir()]


def test_a_build_that_died_is_repaired_at_once(other):
    _kind, proj, at, p = other
    p.kill()
    p.wait(timeout=120)
    Project.load(proj.root)
    assert at.old_ti1.read_text(encoding="utf-8") == "old"
    assert at.chart_ti2.read_text(encoding="utf-8") == "old"
    assert not [x for x in at.dir.glob(".*") if x.is_dir()]


@pytest.mark.parametrize("why", ["no lock on this disk", "cannot be opened"])
def test_a_disk_without_locks_works_as_before(tmp_path, monkeypatch, why):
    if why == "no lock on this disk":
        monkeypatch.setattr(KF, "_lock", lambda _fd: None)
    else:
        def refuse(*_a, **_k):
            raise OSError(5, "no")
        monkeypatch.setattr(KF.os, "open", refuse)
    proj = Project.create(tmp_path / "Proj", "Proj")
    run = proj.current_run()
    run.chart_ti2.write_text("old", encoding="utf-8")
    stash = run.reset_chart_artefacts(stash=True)
    assert not KF._HELD and not KF.held_elsewhere(stash)
    monkeypatch.undo()
    Project.load(proj.root)
    assert run.chart_ti2.read_text(encoding="utf-8") == "old"


def test_nothing_stays_locked_after_a_build(tmp_path):
    proj = Project.create(tmp_path / "Proj", "Proj")
    run = proj.current_run()
    for built in (True, False):
        run.chart_ti2.write_text("old", encoding="utf-8")
        aside = copy_profiling_aside(run.dir, [run.chart_ti2])
        stash = run.reset_chart_artefacts(stash=True)
        assert set(KF._HELD) == {str(aside), str(stash)}
        run.settle_chart_stash(stash, built=built)
        assert KF.put_back(aside, run.dir) is None
        assert not KF._HELD


@pytest.mark.parametrize("built", [True, False])
@pytest.mark.parametrize("kind", ["run", "calibration"])
def test_a_project_moved_during_the_build_is_repaired(tmp_path, kind, built):
    """The folder was gone when the build ended, so the lock stayed with this
    process: the project opened at its new place without its chart, until
    ChromIQ was started again."""
    proj = Project.create(tmp_path / "Proj", "Proj")
    at = proj.current_run() if kind == "run" else proj.calibration
    at.dir.mkdir(exist_ok=True)
    at.chart_ti2.write_text("old", encoding="utf-8")
    stash = at.reset_chart_artefacts(stash=True) if kind == "run" \
        else at.reset(stash=True).stash
    ti2 = at.chart_ti2
    moved = tmp_path / "Moved"
    proj.root.rename(moved)
    at.settle_chart_stash(stash, built=built)
    assert not KF._HELD
    Project.load(moved)
    assert (moved / ti2.relative_to(proj.root)).read_text(
        encoding="utf-8") == "old"


def test_a_copy_that_is_gone_is_let_go(tmp_path):
    proj = Project.create(tmp_path / "Proj", "Proj")
    run = proj.current_run()
    run.chart_ti2.write_text("old", encoding="utf-8")
    aside = copy_profiling_aside(run.dir, [run.chart_ti2])
    proj.root.rename(tmp_path / "Moved")
    KF.put_back(aside, run.dir)
    assert not KF._HELD
