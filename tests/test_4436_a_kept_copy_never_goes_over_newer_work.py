"""4.3.136: a copy that stayed in the run never costs newer work.

A chart is set aside while another is made. When its files could not all go
back, the copy could stay in the run's folder, and the next opening of the
project put it back over the chart and the reading made since; the files that
were already back were swept as a dead build's leftovers. So a copy is marked
before its first file goes back, and a marked one takes nothing and replaces
nothing: it goes back only while the run has no other chart.
"""
from __future__ import annotations

import errno
import os
import shutil
import stat
from pathlib import Path

import pytest

import core.file_manager as F
import core.keep_files as K
from core.file_manager import Project
from tests.test_4436_a_rename_keeps_the_bars_chart import (   # noqa: F401
    PRJ, open_project)
from tests.test_4436_a_verification_chart_leaves_exports_alone import (  # noqa: F401
    app, build, chart_files, tree, turned)

CHART = (".ti1", ".ti2", ".channels.json", "_01.tif")


class Died(BaseException):
    """ChromIQ ends here: nothing after it runs."""


def write(run, tag, exts=CHART):
    for e in exts:
        (run.dir / f"P{e}").write_text(f"{tag} {e}", encoding="utf-8")


def there(run):
    """Every file in the run's folder, the copies included."""
    return {k: v.decode("utf-8") for k, v in tree(run.dir).items()
            if k != "meta.json"}


def lost(before, run):
    now = list(there(run).values())
    return sorted(k for k, v in before.items() if v not in now)


@pytest.fixture
def run(tmp_path):
    r = Project.create(tmp_path / "P", "P").current_run()
    r.ensure_dir()
    write(r, "OLD")
    (r.dir / "exports").mkdir()
    (r.dir / "exports" / "P-colours.txt").write_text("OLD c", encoding="utf-8")
    return r


def set_chart_aside(run, kind):
    """The run's chart in a copy, and gone from the run."""
    if kind == "stash":
        return run.reset_chart_artefacts(stash=True)
    files = [p for p in run.dir.iterdir() if p.name.startswith("P")]
    aside = copy_aside(run.dir, files + [run.dir / "exports"])
    for p in files:
        p.unlink()
    shutil.rmtree(run.dir / "exports")
    return aside


def copy_aside(folder, paths):
    return F.copy_profiling_aside(folder, paths)


def go_back(run, aside, kind):
    return (run.settle_chart_stash(aside, built=False) if kind == "stash"
            else K.put_back(aside, run.dir))


def nothing_moves(monkeypatch, after=0):
    """The drive answers *after* more files, then no more."""
    real, count = os.replace, [0]

    def replace(a, b):
        count[0] += 1
        if count[0] > after:
            raise OSError(errno.EIO, "the drive is gone")
        real(a, b)

    def rename(a, b):
        raise OSError(errno.EIO, "the drive is gone")
    monkeypatch.setattr(os, "replace", replace)
    monkeypatch.setattr(os, "rename", rename)


def open_again(run, monkeypatch):
    """The project opened by the next ChromIQ (another process number)."""
    pid = os.getpid()
    with monkeypatch.context() as m:
        m.setattr(os, "getpid", lambda: pid + 1)
        Project.load(run.dir.parent.parent)


def left_hidden(run):
    return [p.name for p in run.dir.iterdir()
            if p.is_dir() and p.name.startswith(".")]


KINDS = pytest.mark.parametrize("kind", ["profiling copy", "stash"])


@KINDS
def test_a_newer_chart_and_its_reading_stay(run, monkeypatch, kind):
    write(run, "OLD", (".ti3",))
    before = there(run)
    aside = set_chart_aside(run, kind)
    with monkeypatch.context() as m:
        nothing_moves(m)
        kept = go_back(run, aside, kind)
    assert kept is not None and kept.folder == aside
    new = CHART + (".ti3",)
    write(run, "NEW", new)
    open_again(run, monkeypatch)
    now = there(run)
    assert [e for e in new if now[f"P{e}"] != f"NEW {e}"] == []
    assert lost(before, run) == []
    assert not left_hidden(run)
    # …and the copy is where a person finds it, without ChromIQ's own mark
    assert len(list((run.dir / "old").glob("*/P.ti2"))) == 1
    assert ".putting-back" not in {Path(k).name for k in now}


@KINDS
def test_nothing_old_joins_a_newer_chart(run, monkeypatch, kind):
    """The old one had two pages and a reading; the new one has one page and
    is not measured. A reading beside a chart it does not belong to makes a
    wrong profile."""
    write(run, "OLD", ("_02.tif",) + ((".ti3",) if kind != "stash" else ()))
    before = there(run)
    aside = set_chart_aside(run, kind)
    with monkeypatch.context() as m:
        nothing_moves(m)
        go_back(run, aside, kind)
    write(run, "NEW")
    open_again(run, monkeypatch)
    assert [p.name for p in run.chart_tiffs()] == ["P_01.tif"]
    assert not run.measurement_ti3.exists()
    assert tree(run.dir / "exports") == {}
    assert [e for e in CHART if there(run)[f"P{e}"] != f"NEW {e}"] == []
    assert lost(before, run) == []


@KINDS
@pytest.mark.parametrize("after", [0, 1, 2, 3, 4])
def test_the_drive_goes_while_files_go_back(run, monkeypatch, kind, after):
    before = there(run)
    aside = set_chart_aside(run, kind)
    (run.dir / "P_02.tif").write_text("half", encoding="utf-8")
    with monkeypatch.context() as m:
        nothing_moves(m, after)
        assert go_back(run, aside, kind) is not None
    assert lost(before, run) == []
    open_again(run, monkeypatch)
    now = there(run)
    assert {k: now.get(k) for k in before} == before
    assert not left_hidden(run)


@KINDS
@pytest.mark.parametrize("after", range(6))
def test_chromiq_ends_while_files_go_back(run, monkeypatch, kind, after):
    before = there(run)
    aside = set_chart_aside(run, kind)
    (run.dir / "P.ti1").write_text("half", encoding="utf-8")
    real, count = os.replace, [0]

    def replace(a, b):
        if count[0] == after:
            raise Died
        count[0] += 1
        real(a, b)

    def rmtree(*_a, **_k):          # every file is back, the empty copy stays
        raise Died
    with monkeypatch.context() as m:
        m.setattr(os, "replace", replace)
        m.setattr(shutil, "rmtree", rmtree)
        with pytest.raises(Died):
            go_back(run, aside, kind)
    open_again(run, monkeypatch)
    assert lost(before, run) == []
    now = there(run)
    # all back in place; a half .ti1 that was not replaced yet stays, because
    # nothing is replaced then, and the good one is in old/
    assert [k for k, v in before.items() if now.get(k) != v] \
        in ([], ["P.ti1"])
    assert after < len(before) or not (run.dir / "old").exists()
    assert not left_hidden(run)


def test_a_chart_of_another_name_is_a_chart_too(run, monkeypatch):
    before = there(run)
    aside = set_chart_aside(run, "stash")
    with monkeypatch.context() as m:
        nothing_moves(m)
        go_back(run, aside, "stash")
    (run.dir / "Q.ti2").write_text("NEW", encoding="utf-8")
    open_again(run, monkeypatch)
    assert [p.name for p in run.dir.glob("*.ti2")] == ["Q.ti2"]
    assert lost(before, run) == []


@pytest.mark.parametrize("newer", ["profiling copy", "stash"])
def test_the_chart_of_the_build_that_died_comes_before_an_older_copy(
        run, monkeypatch, newer):
    """An old copy stayed, a newer chart was made, and ChromIQ ended while a
    third was built: the run is empty then, and the second one belongs there."""
    write(run, "OLD", ("_02.tif",))
    before = there(run)
    old = set_chart_aside(run, "stash")
    with monkeypatch.context() as m:
        nothing_moves(m)
        go_back(run, old, "stash")
    write(run, "NEW")
    second = {f"P{e}": f"NEW {e}" for e in CHART}
    set_chart_aside_without_exports(run, newer)
    (run.dir / "P.ti1").write_text("half", encoding="utf-8")
    open_again(run, monkeypatch)
    now = there(run)
    assert {k: v for k, v in now.items() if "/" not in k} == second
    assert lost(before, run) == []


def set_chart_aside_without_exports(run, kind):
    if kind == "stash":
        return run.reset_chart_artefacts(stash=True)
    files = [p for p in run.dir.iterdir() if p.name.startswith("P")]
    aside = copy_aside(run.dir, files)
    for p in files:
        p.unlink()
    return aside


def test_a_copy_that_is_not_complete_is_never_put_back(run, monkeypatch):
    real, count = shutil.copy2, [0]

    def copy(a, b, **k):
        if count[0] == 2:
            raise Died
        count[0] += 1
        return real(a, b, **k)
    with monkeypatch.context() as m:
        m.setattr(shutil, "copy2", copy)
        with pytest.raises(Died):
            copy_aside(run.dir, [run.dir / f"P{e}" for e in CHART])
    write(run, "NEW")
    now = there(run)
    open_again(run, monkeypatch)
    assert {k: v for k, v in there(run).items()} \
        == {k: v for k, v in now.items() if not k.startswith(".")}
    assert not left_hidden(run)


def test_a_disk_with_no_room_for_the_mark(run, monkeypatch):
    before = there(run)
    aside = set_chart_aside(run, "stash")
    real = Path.touch

    def touch(self, *a, **k):
        if self.name == ".putting-back":
            raise OSError(errno.ENOSPC, "full")
        real(self, *a, **k)
    monkeypatch.setattr(Path, "touch", touch)
    assert go_back(run, aside, "stash") is None
    assert there(run) == before


@pytest.mark.skipif(not hasattr(os, "chflags"), reason="a lock of the Finder")
@pytest.mark.parametrize("name", ["exports/my own list.txt", f"{PRJ}.icc"])
def test_a_file_locked_in_the_finder(
        app, qtbot, tmp_path, name):                           # noqa: F811
    """The verification chart is made and nothing is lost; the lock goes from
    our copy only. (exports/ is set aside as a whole folder, so the file that
    comes back there is that copy: the same bytes, no lock.)"""
    tc, run = app()
    file = run / name
    if not file.is_file():
        file.write_text("x", encoding="utf-8")
    before = {**chart_files(run), **tree(run / "exports")}
    os.chflags(file, stat.UF_IMMUTABLE)
    try:
        assert build(tc, qtbot, "made", tmp_path)
        assert (run / f"verifications/{PRJ}-verify.ti2").is_file()
        assert {**chart_files(run), **tree(run / "exports")} == before
        if file.parent == run:
            assert file.stat().st_flags & stat.UF_IMMUTABLE
        assert not [p.name for p in run.iterdir()
                    if p.name.startswith(".profiling-")]
    finally:
        for p in run.rglob("*"):
            if p.is_file():
                os.chflags(p, 0)
