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
