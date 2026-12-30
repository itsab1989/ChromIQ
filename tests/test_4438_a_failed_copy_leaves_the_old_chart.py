"""4.3.138: a finished chart is copied into a run all or nothing.

Two routes copy a chart that is already laid out into the run: the layout
editor's (`_import_applied_chart`) and a built-in chart with its pages
(`_create_prebuilt_target`). Both deleted the run's old chart first, so a copy
that then failed left the run without a chart and with half of the new one.
"""
from __future__ import annotations

import errno
import os
import shutil

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core.file_manager import Project                           # noqa: E402
from core.measurement_target import (RUN_TYPE_PROFILING,          # noqa: E402
                                     RUN_TYPE_VERIFICATION)
from tests._cal_target_fixture import write_run_chart              # noqa: E402
from tests.test_preset_honors_bar_run import (                   # noqa: E402
    _no_dialogs, _tab_with_three_runs, qapp)

assert _no_dialogs and qapp

ABW702 = "__chromiq_abw702_builtin__"
ERRORS = {
    "unreadable": PermissionError(errno.EACCES, "Permission denied"),
    "full disk": OSError(errno.ENOSPC, "No space left on device"),
    "other": RuntimeError("something nobody thought of"),
}


def _bytes(folder):
    """Every file that belongs to the chart (what a failed build may not
    change); the archive in old/ and the run's own notes are not the chart."""
    return {str(p.relative_to(folder)): p.read_bytes()
            for p in sorted(folder.rglob("*"))
            if p.is_file() and "old" not in p.relative_to(folder).parts
            and p.name != "meta.json" and "cache" not in p.parts}


def _setup(tmp_path, monkeypatch, route, run_type, with_chart=True):
    from PIL import Image
    tab, fm, ctl = _tab_with_three_runs(tmp_path)
    ctl.set_profile_run("run1")
    ctl.set_run_type(run_type)
    project = Project.load(tmp_path / "P")
    project.set_current_run("run1")
    run = project.run("run1")
    for p in list(run.dir.iterdir()):
        if p.is_file() and p.name != "meta.json":
            p.unlink()
    if with_chart:
        write_run_chart(run, given=False,
                        with_results=run_type == RUN_TYPE_VERIFICATION)
        run.exports_dir.mkdir(exist_ok=True)
        (run.exports_dir / "order.txt").write_text("handed over",
                                                   encoding="utf-8")
    monkeypatch.setattr(tab, "_gate_route_and_replace",
                        lambda *a, **k: (True, True))
    monkeypatch.setattr(tab, "_confirm_displacing_results", lambda: True)
    if route == "prebuilt":
        return tab, run, lambda: tab._apply_prebuilt_preset(ABW702, "P")
    staged = tmp_path / "staged"
    staged.mkdir()
    for ext in ("ti1", "ti2", "channels.json"):
        (staged / f"Layout.{ext}").write_text(f"new {ext}", encoding="utf-8")
    for n in (1, 2, 3):
        Image.new("RGB", (8, 8), "white").save(staged / f"Layout_{n:02d}.tif")
    tab._applied_active = True
    tab._applied_src_dir, tab._applied_stem = staged, "Layout"
    return tab, run, tab._import_applied_chart


def _fail_at(monkeypatch, suffix, error):
    """The copy to a file whose name ends in *suffix* writes a part, then fails."""
    real = shutil.copy

    def copy(src, dst, *a, **k):
        if str(dst).endswith(suffix):
            with open(dst, "wb") as fh:
                fh.write(b"half")
            raise error
        return real(src, dst, *a, **k)
    monkeypatch.setattr(shutil, "copy", copy)


@pytest.mark.parametrize("route", ["applied", "prebuilt"])
@pytest.mark.parametrize("run_type", [RUN_TYPE_PROFILING, RUN_TYPE_VERIFICATION])
@pytest.mark.parametrize("suffix,why", [
    (".ti1", "unreadable"), (".ti2", "other"), ("_01.tif", "full disk"),
    ("_02.tif", "full disk"), ("_02.tif", "other")])
def test_the_old_chart_is_back_and_nothing_of_the_new_one_stays(
        prebuilt_bundles, qapp, tmp_path, monkeypatch, route, run_type, suffix,
        why):
    tab, run, go = _setup(tmp_path, monkeypatch, route, run_type)
    before = _bytes(run.dir)
    shown = []
    monkeypatch.setattr(tab._preview, "load_tiff",
                        lambda t, *a, **k: shown.append([p.name for p in t]))
    done = []
    monkeypatch.setattr(tab, "_on_generate_finished", done.append)
    _fail_at(monkeypatch, suffix, ERRORS[why])
    if why == "other":
        with pytest.raises(RuntimeError):
            go()
    else:
        go()
    assert _bytes(run.dir) == before
    assert not list(run.dir.glob(".chart-stash-*"))
    assert not list(run.dir.glob(".*profiling*"))
    assert done == [], "a failed copy was reported as a finished chart"
    assert not tab._layout_owned_by_build
    assert getattr(tab, "_verify_profiling_backup", None) is None
    if run_type == RUN_TYPE_PROFILING:
        assert shown and shown[-1] == [f"{run.stem}.tif"]


@pytest.mark.parametrize("route", ["applied", "prebuilt"])
def test_a_run_without_a_chart_stays_without_one(
        prebuilt_bundles, qapp, tmp_path, monkeypatch, route):
    tab, run, go = _setup(tmp_path, monkeypatch, route, RUN_TYPE_PROFILING,
                          with_chart=False)
    before = _bytes(run.dir)
    _fail_at(monkeypatch, "_02.tif", ERRORS["full disk"])
    go()
    assert _bytes(run.dir) == before


@pytest.mark.parametrize("route", ["applied", "prebuilt"])
def test_a_chart_that_cannot_be_set_aside_is_not_touched(
        prebuilt_bundles, qapp, tmp_path, monkeypatch, route):
    import core.file_manager as fm
    tab, run, go = _setup(tmp_path, monkeypatch, route, RUN_TYPE_PROFILING)
    before = _bytes(run.dir)

    def no(*a, **k):
        raise ERRORS["full disk"]
    monkeypatch.setattr(fm, "stash_chart", no)
    go()
    assert _bytes(run.dir) == before


@pytest.mark.parametrize("route", ["applied", "prebuilt"])
def test_a_copy_that_works_leaves_only_the_new_chart(
        prebuilt_bundles, qapp, tmp_path, monkeypatch, route):
    tab, run, go = _setup(tmp_path, monkeypatch, route, RUN_TYPE_PROFILING)
    old = _bytes(run.dir)
    done = []
    monkeypatch.setattr(tab, "_on_generate_finished", done.append)
    go()
    assert done and all(p.is_file() for p in done[0])
    now = _bytes(run.dir)
    assert now[f"{run.stem}.ti1"] != old[f"{run.stem}.ti1"]
    assert f"{run.stem}.tif" not in now and f"{run.stem}_01.tif" in now
    assert not list(run.dir.glob(".chart-stash-*"))


@pytest.mark.parametrize("route", ["applied", "prebuilt"])
@pytest.mark.parametrize("measured", [True, False])
def test_the_window_names_the_folder_of_the_moved_results(
        prebuilt_bundles, qapp, tmp_path, monkeypatch, route, measured):
    """The old chart comes back; its measurement and profile stay in old/,
    and without this sentence the run looked as if it had never been read."""
    import ui.tabs.tab_chart as tc
    tab, run, go = _setup(tmp_path, monkeypatch, route, RUN_TYPE_PROFILING)
    if measured:
        write_run_chart(run, given=False, with_results=True)
        ti3 = run.artefact(".ti3").read_bytes()
    said = []

    class Said:
        def __init__(self, title, text, *a, **k):
            said.append((title, text))

        def exec(self):
            return 0
    monkeypatch.setattr(tc, "InfoDialog", Said)
    _fail_at(monkeypatch, "_02.tif", ERRORS["full disk"])
    go()
    text = [t for title, t in said if title == "The chart could not be copied"]
    assert len(text) == 1
    assert ("What was measured and built with that chart is safe" in text[0]) is measured
    if measured:
        folder = [p for p in run.old_dir.iterdir() if p.is_dir()]
        assert len(folder) == 1 and str(folder[0]) in text[0]
        assert (folder[0] / f"{run.stem}.ti3").read_bytes() == ti3
