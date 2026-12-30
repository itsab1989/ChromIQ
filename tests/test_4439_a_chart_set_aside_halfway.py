"""4.3.139, two faults of setting the old chart aside before a build:

* ChromIQ ended while it was still moving the files: at the next start every
  file that had not been moved yet, the .ti2 among them, was deleted as if a
  build had left it.
* A page locked in the Finder was copied aside and stayed where it was, beside
  the pages of the new chart, and the build counted as a success.
"""
from __future__ import annotations

import os
import shutil
import stat

import pytest

from core import file_manager as FM
from core.file_manager import LockedChartFile, Project


@pytest.fixture(params=["run", "calibration"])
def place(tmp_path, request):
    proj = Project.create(tmp_path / "Proj", "Proj")
    if request.param == "run":
        at = proj.current_run()
        ti2, reset = at.chart_ti2, lambda: at.reset_chart_artefacts(stash=True)
    else:
        at = proj.calibration
        at.ensure_dir()
        ti2, reset = at.chart_ti2, lambda: at.reset(stash=True).stash
    for tail in (".ti1", ".ti2", ".channels.json", "_01.tif", "_02.tif"):
        (at.dir / (ti2.stem + tail)).write_text(f"old {tail}", encoding="utf-8")
    return proj, at, ti2, reset


def files(at):
    return {p.relative_to(at.dir).as_posix(): p.read_bytes()
            for p in at.dir.rglob("*") if p.is_file()
            and p.name != "meta.json"}


class Ended(BaseException):
    """ChromIQ is gone: no handler of its own runs."""


@pytest.mark.parametrize("moved", range(6))
def test_nothing_is_lost_wherever_it_ended(place, monkeypatch, moved):
    proj, at, _ti2, reset = place
    before, done = files(at), []
    real = FM.set_aside

    def one(p, into):
        if len(done) == moved:
            raise Ended
        done.append(p)
        real(p, into)
    monkeypatch.setattr(FM, "set_aside", one)
    if moved < 5:
        with pytest.raises(Ended):
            reset()
    else:
        reset()
    monkeypatch.setattr(FM, "_COMPLETE_HERE", set())     # the next ChromIQ
    assert len([p for p in files(at) if not p.endswith(
        (".complete", ".in-use"))]) == len(before)
    Project.load(proj.root)
    assert files(at) == before
    assert not at.chart_stash_dirs()


@pytest.mark.parametrize("marked", [True, False])
def test_what_a_dead_build_left_still_goes(place, monkeypatch, marked):
    """The mark could not be written (a full disk): this ChromIQ knows."""
    _proj, at, ti2, reset = place
    before = files(at)
    stash = reset()
    if marked:
        monkeypatch.setattr(FM, "_COMPLETE_HERE", set())
    else:
        (stash / FM.COMPLETE).unlink()
    (at.dir / f"{ti2.stem}_03.tif").write_text("new", encoding="utf-8")
    ti2.write_text("half", encoding="utf-8")
    assert at.settle_chart_stash(stash, built=False) is None
    assert files(at) == before


@pytest.mark.skipif(not hasattr(os, "chflags"), reason="a lock of the Finder")
def test_a_locked_page_refuses_the_build_and_is_named(place):
    _proj, at, ti2, reset = place
    page = at.dir / f"{ti2.stem}_02.tif"
    before = files(at)
    os.chflags(page, stat.UF_IMMUTABLE)
    try:
        with pytest.raises(LockedChartFile) as e:
            reset()
        assert page.name in e.value.strerror and "Locked" in e.value.strerror
        assert files(at) == before and not at.chart_stash_dirs()
    finally:
        os.chflags(page, 0)
    stash = reset()
    assert stash is not None and not page.exists()
    shutil.rmtree(stash)


needs_locks = pytest.mark.skipif(not hasattr(os, "chflags"),
                                 reason="a lock of the Finder")


@pytest.fixture
def lock():
    done = []

    def do(p):
        os.chflags(p, stat.UF_IMMUTABLE)
        done.append(p)
    yield do
    for p in done:
        for q in p.parent.rglob("*"):
            os.chflags(q, 0)
        if p.exists():
            os.chflags(p, 0)


@needs_locks
@pytest.mark.parametrize("what", ["_02.tif", ".ti3"])
def test_a_measured_chart_with_a_locked_file_is_refused_too(place, lock, what):
    """The branch that keeps a measured calibration asked nothing: the locked
    page stayed beside the new ones, and a second locked copy lay in old/."""
    _proj, at, ti2, reset = place
    (at.dir / f"{ti2.stem}.ti3").write_text("measured", encoding="utf-8")
    before = files(at)
    lock(at.dir / f"{ti2.stem}{what}")
    with pytest.raises(LockedChartFile) as e:
        reset()
    assert f"{ti2.stem}{what}" in e.value.strerror
    assert files(at) == before


@needs_locks
def test_a_locked_file_of_the_persons_own_refuses_nothing(place, lock):
    _proj, at, ti2, reset = place
    (at.dir / f"{ti2.stem}.ti3").write_text("measured", encoding="utf-8")
    note = at.dir / "my note.txt"
    note.write_text("mine", encoding="utf-8")
    lock(note)
    reset()
    assert note.read_text(encoding="utf-8") == "mine"
    assert [p for p in at.dir.rglob("my note*")] == [note]
    assert not ti2.exists()


@needs_locks
@pytest.mark.parametrize("verification", [False, True])
def test_a_replace_with_a_locked_page_moves_nothing(tmp_path, lock,
                                                    verification):
    from workflow.chart_import import archive_run_for_replace
    run = Project.create(tmp_path / "Proj", "Proj").current_run()
    folder, stem = ((run.verifications_dir, run.verify_stem) if verification
                    else (run.dir, run.stem))
    folder.mkdir(exist_ok=True)
    for tail in (".ti1", ".ti2", "_01.tif", "_02.tif"):
        (folder / (stem + tail)).write_text("old", encoding="utf-8")
    before = files(run)
    lock(folder / f"{stem}_01.tif")
    with pytest.raises(LockedChartFile):
        archive_run_for_replace(run, verification=verification)
    assert files(run) == before


@needs_locks
def test_a_verification_build_asks_its_own_chart_first(lock, tmp_path, qapp,
                                                       monkeypatch):
    """The new chart is laid out in the run's folder and filed afterwards, so
    the locked page was met when it was too late to refuse."""
    from tests.test_import_measurement_module import _env
    import ui.tabs.tab_chart as TC
    s, fm, ctl = _env(tmp_path)
    run = fm.project().current_run()
    run.verifications_dir.mkdir(exist_ok=True)
    for tail in (".ti2", "_01.tif"):
        (run.verifications_dir / (run.verify_stem + tail)).write_text(
            "old", encoding="utf-8")
    page = run.verifications_dir / f"{run.verify_stem}_01.tif"
    lock(page)
    said = []

    class Tab:
        _verify_profiling_backup = None
        _is_verification_target = staticmethod(lambda: True)
        _current_run_dir_or_none = staticmethod(lambda: run.dir)
        _discard_profiling_backup = staticmethod(lambda: None)
        _snapshot_profiling_chart = staticmethod(
            lambda: pytest.fail("went on to the build"))

        def _the_chart_build_could_not_start(self, exc, *, quiet=False):
            said.append((exc, quiet))
    assert TC.TabChart._arm_verification_snapshot(Tab(), quiet=True) is False
    assert isinstance(said[0][0], LockedChartFile) and said[0][1] is True
    assert page.name in said[0][0].strerror


def _run_with_both_charts(tmp_path):
    run = Project.create(tmp_path / "Proj", "Proj").current_run()
    (run.verifications_dir / "exports").mkdir(parents=True)
    for name in run.chart_artefact_names() + [f"{run.stem}_01.tif"]:
        (run.dir / name).write_text("old", encoding="utf-8")
    for tail in (".ti1", ".ti2", "_01.tif"):
        (run.verifications_dir / (run.verify_stem + tail)).write_text(
            "old", encoding="utf-8")
    (run.verifications_dir / "exports" / f"{run.verify_stem}-colours.txt"
     ).write_text("old", encoding="utf-8")
    return run


@needs_locks
@pytest.mark.parametrize("verification", [False, True])
def test_a_replace_asks_the_files_the_build_moves_next(tmp_path, lock,
                                                       verification):
    """Load patch set, "Replace run 2": the verification chart was in old/
    when the build met the locked page of the run's profiling chart, and the
    window said that nothing was changed."""
    import ui.tabs.tab_chart as TC
    run = _run_with_both_charts(tmp_path)
    said = []

    class Tab:
        _file_mgr = type("F", (), {"project": staticmethod(
            lambda: type("P", (), {"current_run": staticmethod(
                lambda: run)}))})
        _is_verification_target = staticmethod(lambda: verification)
        _the_chart_build_could_not_start = staticmethod(said.append)
    before = files(run)
    for name in run.chart_artefact_names() + [f"{run.stem}_01.tif"]:
        said.clear()
        lock(run.dir / name)
        assert TC.TabChart._archive_run_for_replace(Tab()) is False, name
        assert name in said[0].strerror
        assert files(run) == before, name
        os.chflags(run.dir / name, 0)
    assert TC.TabChart._archive_run_for_replace(Tab()) is True


@needs_locks
def test_an_import_asks_everything_it_moves_and_nothing_else(tmp_path, lock):
    from core.measurement_target import MeasurementTarget
    from workflow.chart_import import import_external_chart
    run = _run_with_both_charts(tmp_path)
    src = tmp_path / "Other.ti2"
    src.write_text("new", encoding="utf-8")
    proj = Project.load(tmp_path / "Proj")
    at = MeasurementTarget(run_type="verification", profile_run="run1")
    assert at.is_verification()
    before = files(run)
    side = run.verifications_dir / "exports" / f"{run.verify_stem}-colours.txt"
    lock(side)
    with pytest.raises(LockedChartFile):
        import_external_chart(src, None, [], proj, at, replace=True)
    assert files(run) == before
    os.chflags(side, 0)
    # the run's own chart stays where it is, so its lock is in nobody's way
    lock(run.dir / f"{run.stem}_01.tif")
    out = import_external_chart(src, None, [], proj, at, replace=True)
    assert out.read_text(encoding="utf-8") == "new"
