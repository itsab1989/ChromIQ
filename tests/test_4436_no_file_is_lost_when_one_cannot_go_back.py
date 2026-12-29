"""4.3.136: one file that cannot go back never costs the others.

After a verification chart, the first file that would not go back stopped the
loop and the whole copy was then deleted: chart, measurement and exports/ of
the profiling chart. A copy that was not complete to begin with was passed
over in silence, and the build removed the originals. The same in the stash of
a build that failed. Real builds in the real window; only the refusal of the
disk is planted.
"""
from __future__ import annotations

import errno
import os
import shutil
from pathlib import Path

import pytest

from tests.test_4436_a_rename_keeps_the_bars_chart import (   # noqa: F401
    PRJ, open_project)
from tests.test_4436_a_verification_chart_leaves_exports_alone import (  # noqa: F401
    app, break_the_build, build, chart_files, tree, turned)


@pytest.fixture
def told(app, monkeypatch):                                    # noqa: F811
    """Every window's title and text, in order."""
    from ui.tabs import tab_chart as C
    said = []
    real = C.InfoDialog.__init__

    def init(self, title, body, *a, **k):
        said.append((title, body))
        real(self, title, body, *a, **k)
    monkeypatch.setattr(C.InfoDialog, "__init__", init)
    return said


def windows(said, start):
    return [b for t, b in said if t.startswith(start)]


NOT_BACK, NO_COPY = "Some files of your chart", "The verification chart was not"


def refuse(monkeypatch, locked, *, exc=PermissionError(errno.EACCES, "locked")):
    """Nothing may be written, moved or removed at *locked* any more: a file
    another program holds open on Windows."""
    locked = {str(p) for p in locked}

    def guard(module, name, at):
        real = getattr(module, name)

        def wrapped(*a, **k):
            if any(str(a[i]) in locked for i in at if i < len(a)):
                raise exc
            return real(*a, **k)
        monkeypatch.setattr(module, name, wrapped)
    for name in ("rename", "replace"):
        guard(os, name, (1,))
    for name in ("copyfile", "copy2"):
        guard(shutil, name, (1,))


def once_the_pages_are_drawn(tc, act):
    """*act* after the build has emptied the run and before its files go back."""
    real = tc._on_generate_finished

    def finished(tiffs):
        act()
        real(tiffs)
    tc._on_generate_finished = finished


def everything(run):
    return {**chart_files(run),
            **{"exports/" + k: v for k, v in tree(run / "exports").items()}}


@pytest.mark.parametrize("how", ["made", "failed"])
@pytest.mark.parametrize("name", [
    f"{PRJ}.channels.json", f"{PRJ}.ti2", f"exports/{PRJ}-colours.txt"])
def test_one_file_refuses_and_every_other_is_back(
        app, told, qtbot, monkeypatch, tmp_path, how, name):   # noqa: F811
    tc, run = app()
    before = everything(run)
    if how == "failed":
        break_the_build(tc, monkeypatch)
    once_the_pages_are_drawn(
        tc, lambda: refuse(monkeypatch, [run / name]))
    if how == "failed":
        # (the stash of the build puts its files back before that)
        monkeypatch.setattr(
            tc._creator, "_finish", lambda tiffs, _r=tc._creator._finish: (
                refuse(monkeypatch, [run / name]), _r(tiffs)))
    build(tc, qtbot, how, tmp_path)
    qtbot.waitUntil(lambda: bool(windows(told, NOT_BACK)), timeout=20000)
    now = everything(run)
    assert {k: v for k, v in now.items() if k != name} \
        == {k: v for k, v in before.items() if k != name}
    copies = [tree(d) for d in (run / "old").glob("*")]
    assert copies and all(c == {name: before[name]} for c in copies)
    (body,) = windows(told, NOT_BACK)
    assert f"\u2022 {name}" in body and str(run / "old") in body
    assert "Errno" not in body
    assert not list(run.glob(".profiling-chart-*"))


def test_a_full_disk_never_cuts_a_good_file(app, told, qtbot, monkeypatch,  # noqa: F811
                                            tmp_path):
    """The measurement never moved, so nothing is written over it; and a
    file goes back without needing any room."""
    tc, run = app()
    before = everything(run)

    def full():
        def no_room(src, dst, **_k):
            Path(dst).write_bytes(b"half")
            raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
        for n in ("copy2", "copyfile", "copy"):
            monkeypatch.setattr(shutil, n, no_room)
    real = tc._restore_profiling_chart
    monkeypatch.setattr(tc, "_restore_profiling_chart",
                        lambda: (full(), real()))
    build(tc, qtbot, "made", tmp_path)
    assert everything(run) == before
    assert not windows(told, NOT_BACK)


def test_a_file_on_another_drive_is_whole_or_not_there(monkeypatch, tmp_path):
    from core.keep_files import put_back
    aside, place = tmp_path / "aside", tmp_path / "place"
    aside.mkdir()
    place.mkdir()
    (aside / "a.ti3").write_bytes(b"good reading")
    (aside / "b.ti3").write_bytes(b"another")
    (place / "a.ti3").write_bytes(b"what is there")
    real, copy = os.replace, shutil.copy2

    def other_drive(a, b):
        if Path(a).parent == aside:
            raise OSError(errno.EXDEV, "another drive")
        real(a, b)

    def no_room(src, dst, **k):
        if Path(src).name == "a.ti3":
            Path(dst).write_bytes(b"go")
            raise OSError(errno.ENOSPC, "full")
        return copy(src, dst, **k)
    monkeypatch.setattr(os, "replace", other_drive)
    monkeypatch.setattr(shutil, "copy2", no_room)
    left = put_back(aside, place)
    assert left.files == ["a.ti3"]
    assert (place / "a.ti3").read_bytes() == b"what is there"
    assert (place / "b.ti3").read_bytes() == b"another"
    assert (left.folder / "a.ti3").read_bytes() == b"good reading"
    assert left.folder.parent == place / "old"
    assert {p.name for p in place.iterdir()} == {"a.ti3", "b.ti3", "old"}


@pytest.mark.parametrize("route", ["made", "patch set", "editor"])
@pytest.mark.parametrize("name", [f"{PRJ}.ti2", f"exports/{PRJ}-colours.txt"])
def test_without_a_whole_copy_nothing_is_removed(
        app, told, qtbot, monkeypatch, tmp_path, route, name):  # noqa: F811
    from tests.test_i1profiler_turned_export import _chart, _ti1
    tc, run = app()
    before = tree(run)
    if route == "editor":
        src = _chart(tmp_path / "staged", "Layout", 60)
        tc._applied_src_dir, tc._applied_stem = src.parent, "Layout"
        monkeypatch.setattr(tc, "_gate_route_and_replace",
                            lambda *a, **k: (True, True))
    real = shutil.copy2

    def no_room(src, dst, **k):
        if Path(src) == run / name:
            raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
        return real(src, dst, **k)
    monkeypatch.setattr(shutil, "copy2", no_room)
    started = []
    for n in ("generate", "load_ti1_and_generate_preview"):
        monkeypatch.setattr(tc._creator, n, lambda *a, **k: started.append(a))
    if route == "made":
        tc._on_generate()
    elif route == "editor":
        tc._import_applied_chart()
    else:
        tc._generate_from_ti1(_ti1(tmp_path / "o.ti1", 60))
    assert not started
    now = tree(run)
    for f in (now, before):
        f.pop("meta.json", None)           # (the tab's own settings)
    assert now == before
    (body,) = windows(told, NO_COPY)
    assert os.strerror(errno.ENOSPC) in body and "Errno" not in body
    assert tc._generate_btn.isEnabled()
    assert not list(run.glob(".profiling-chart-*"))


@pytest.mark.parametrize("kind", ["profiling", "calibration"])
def test_a_failed_build_keeps_what_its_stash_cannot_put_back(
        app, told, qtbot, monkeypatch, tmp_path, kind):         # noqa: F811
    tc, run = app(kind)
    place = run if kind == "profiling" else run.parents[1] / "cal"
    stem = PRJ if kind == "profiling" else f"{PRJ}-cal"
    if kind == "calibration":
        for p in list(place.glob("*.ti3")) + list(place.glob("*.cal")):
            p.unlink()                     # an unmeasured calibration chart
        shutil.rmtree(place / "old", ignore_errors=True)
    for p in place.glob("*.ic[cm]"):
        p.unlink()
    for p in place.glob("*.ti3"):
        p.unlink()
    before = {k: v for k, v in tree(place).items() if k.startswith(stem)}
    name = f"{stem}.channels.json"
    break_the_build(tc, monkeypatch)
    real = tc._creator._finish
    monkeypatch.setattr(tc._creator, "_finish", lambda tiffs: (
        refuse(monkeypatch, [place / name]), real(tiffs)))
    assert not build(tc, qtbot, "failed", tmp_path)
    qtbot.waitUntil(lambda: bool(windows(told, NOT_BACK)), timeout=20000)
    now = {k: v for k, v in tree(place).items() if k.startswith(stem)}
    assert now == {k: v for k, v in before.items() if k != name}
    # (what the new chart had displaced is in a dated folder of its own)
    assert {name: before[name]} in [tree(d) for d in (place / "old").glob("*")]


@pytest.mark.parametrize("which", ["run", "calibration"])
def test_what_cannot_be_set_aside_is_not_deleted(monkeypatch, tmp_path, which):
    from core.file_manager import Project
    proj = Project.create(tmp_path / "P", "P")
    slot = proj.current_run() if which == "run" else proj.calibration
    slot.ensure_dir()
    stem = slot.stem
    for ext in (".ti1", ".ti2", ".channels.json", ".tif"):
        (slot.dir / f"{stem}{ext}").write_text("chart " + ext, encoding="utf-8")
    (slot.dir / "exports").mkdir()
    (slot.dir / "exports" / f"{stem}-colours.txt").write_text("c", encoding="utf-8")
    if which == "run":
        (slot.dir / f"{stem}.ti3").write_text("reading", encoding="utf-8")
    before = tree(slot.dir)
    full = OSError(errno.ENOSPC, "full")
    rename, copy = os.rename, shutil.copy2

    def no(real):
        def f(a, b, **k):
            if Path(a).name == f"{stem}.ti2" and Path(b).parent != slot.dir:
                raise full
            return real(a, b, **k)
        return f
    monkeypatch.setattr(os, "rename", no(rename))
    monkeypatch.setattr(shutil, "copy2", no(copy))
    with pytest.raises(OSError):
        (slot.reset_chart_artefacts if which == "run" else slot.reset)(
            stash=True)
    assert tree(slot.dir) == before


def test_a_chromiq_that_ended_in_the_middle_puts_them_back(tmp_path):
    from core.file_manager import PROFILING_ASIDE_PREFIX, Project
    proj = Project.create(tmp_path / "P", "P")
    run = proj.current_run()
    run.ensure_dir()
    run.chart_ti2.write_text("half a verification chart", encoding="utf-8")
    dead = run.dir / f"{PROFILING_ASIDE_PREFIX}1-0"
    mine = run.dir / f"{PROFILING_ASIDE_PREFIX}{os.getpid()}-0"
    for d in (dead, mine):
        (d / "exports").mkdir(parents=True)
    (dead / "P.ti2").write_text("the profiling chart", encoding="utf-8")
    (dead / "exports" / "P-colours.txt").write_text("c", encoding="utf-8")
    (mine / "P.ti2").write_text("a build that runs", encoding="utf-8")
    Project.load(tmp_path / "P")
    assert run.chart_ti2.read_text(encoding="utf-8") == "the profiling chart"
    assert (run.exports_dir / "P-colours.txt").read_text(encoding="utf-8") == "c"
    assert not dead.exists() and mine.is_dir()


@pytest.mark.parametrize("any_name_works", [True, False])
def test_a_kept_folder_can_be_seen_when_old_takes_nothing(
        monkeypatch, tmp_path, any_name_works):
    from core.file_manager import PROFILING_ASIDE_PREFIX
    from core.keep_files import put_back
    place = tmp_path / "run1"
    aside = place / f"{PROFILING_ASIDE_PREFIX}1-0"
    aside.mkdir(parents=True)
    (aside / "a.ti2").write_bytes(b"the chart")
    (place / "a.ti2").mkdir()                       # nothing can replace that
    (place / "old").write_bytes(b"a file, not a folder")
    if not any_name_works:
        def no(a, b):
            raise PermissionError(errno.EACCES, "no")
        monkeypatch.setattr(os, "rename", no)
    left = put_back(aside, place)
    assert left.files == ["a.ti2"]
    assert (left.folder / "a.ti2").read_bytes() == b"the chart"
    assert left.folder.parent == place
    assert left.folder.name.startswith(
        "chart-files-kept-" if any_name_works else PROFILING_ASIDE_PREFIX)


def _a_copy(tmp_path):
    from core.file_manager import PROFILING_ASIDE_PREFIX
    place = tmp_path / "run1"
    aside = place / f"{PROFILING_ASIDE_PREFIX}1-0"
    aside.mkdir(parents=True)
    (aside / "a.ti2").write_bytes(b"the chart")
    (aside / "a.ti3").write_bytes(b"the old reading")
    return aside, place


def test_a_marked_copy_replaces_nothing(tmp_path):
    """The mark says an earlier try had begun: what lies in the folder now
    may be the person's newer work, so it stays and the copy's file is kept."""
    from core.keep_files import PUTTING_BACK, put_back
    aside, place = _a_copy(tmp_path)
    (aside / PUTTING_BACK).touch()
    (place / "a.ti3").write_bytes(b"read again since")
    left = put_back(aside, place)
    assert (place / "a.ti3").read_bytes() == b"read again since"
    assert (place / "a.ti2").read_bytes() == b"the chart"
    assert left.files == ["a.ti3"]
    assert (left.folder / "a.ti3").read_bytes() == b"the old reading"
    assert left.folder.parent == place / "old"


def test_a_copy_that_has_to_stay_is_marked_at_the_second_try(
        monkeypatch, tmp_path):
    """No room for the mark at first, and the copy cannot be moved to old/:
    it stays, and the next start must know that it was begun."""
    from core.keep_files import PUTTING_BACK, put_back, putting_back_began
    aside, place = _a_copy(tmp_path)
    (place / "a.ti2").mkdir()                       # nothing can replace that
    real, tries = Path.touch, []

    def touch(self, *a, **k):
        if self.name == PUTTING_BACK:
            tries.append(self)
            if len(tries) == 1:
                raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
        return real(self, *a, **k)

    def no(a, b):
        raise PermissionError(errno.EACCES, "no")
    monkeypatch.setattr(Path, "touch", touch)
    monkeypatch.setattr(os, "rename", no)
    left = put_back(aside, place)
    assert left.folder == aside and (aside / "a.ti2").is_file()
    assert len(tries) == 2 and putting_back_began(aside)
