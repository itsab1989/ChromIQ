"""4.3.136: a verification chart deleted the profiling run's hand-off files.

Every build empties the run's exports/ and writes it again for the new chart.
A verification chart goes through the run's folder too, and the profiling
chart that was put back afterwards came without its exports/: the colour list,
the i1Profiler files and the order file of the turned i1Profiler export, which
is the only thing that pairs a turned measurement of that sheet.

Real builds in the real window: targen, the layout engine, the real handlers.
"""
from __future__ import annotations

import shutil

import pytest

from core.file_manager import exports_subdir
from tests.test_4436_a_rename_keeps_the_bars_chart import (   # noqa: F401
    PRJ, open_project)
from tests.test_i1profiler_turned_export import _chart, _ti1
from tests.test_i1profiler_turned_import import _mxf_from_txf
from workflow import i1profiler_turned as T
from workflow.measurement_import import assess
from workflow.reference_convert import cxf_measurement_to_ti3

SIDE = (".print.json", ".fd9.json", ".cie", ".ps", ".pdf")


@pytest.fixture(scope="module")
def turned(tmp_path_factory):
    """A chart with its hand-off files and its turned export (invented)."""
    d = tmp_path_factory.mktemp("turned")
    ti2 = _chart(d, PRJ, 350)
    out = exports_subdir(d)
    T.write_turned_export(ti2, out, PRJ)
    (out / f"{PRJ}-colours.txt").write_text("old colours", encoding="utf-8")
    (out / "my own list.txt").write_text("a person's file", encoding="utf-8")
    (out / "sub").mkdir()
    (out / "sub" / "note.txt").write_text("in a folder", encoding="utf-8")
    for ext in SIDE:
        (d / f"{PRJ}{ext}").write_text("side " + ext, encoding="utf-8")
    return d


def tree(folder):
    return {str(p.relative_to(folder)): p.read_bytes()
            for p in sorted(folder.rglob("*")) if p.is_file()}


def chart_files(run):
    return {p.name: p.read_bytes() for p in run.iterdir()
            if p.is_file() and p.name.startswith(PRJ)}


@pytest.fixture
def app(open_project, turned, qtbot, monkeypatch):            # noqa: F811
    from PyQt6.QtWidgets import QDialog, QMessageBox
    from ui.tabs import tab_chart as C

    def go(kind="verification", run="run 1", exports=True):
        w, root = open_project(run)
        r = root / "runs/run1"
        for p in list(r.glob(f"{PRJ}*")):
            if p.suffix not in (".ti3", ".icc", ".icm"):
                p.unlink()
        shutil.rmtree(r / "exports", ignore_errors=True)
        shutil.copytree(turned, r, dirs_exist_ok=True)
        if not exports:
            shutil.rmtree(r / "exports")
        tc = w._tab_chart
        for cls in (QDialog, QMessageBox, C.InfoDialog):
            monkeypatch.setattr(cls, "exec", lambda _s: 0)
        monkeypatch.setattr(tc, "_confirm_displacing_results", lambda: True)
        w._target_ctl.set_run_type(kind)
        tc._manual_target_name_edit.setText(PRJ)
        qtbot.waitUntil(tc._generate_btn.isEnabled, timeout=60000)
        tc._preset_ti1_path = tc._preset_ti1_targen_sig = None
        return tc, r
    return go


def build(tc, qtbot, how, tmp_path):
    ended = []
    real = tc._on_generate_finished

    def finished(tiffs):
        real(tiffs)
        ended.append(list(tiffs))
    tc._on_generate_finished = finished
    if how == "patch set":
        assert tc._generate_from_ti1(_ti1(tmp_path / "other.ti1", 60))
    else:
        tc._on_generate()
    if how == "stopped":
        assert not ended
        tc._on_stop_clicked()
    qtbot.waitUntil(lambda: bool(ended), timeout=180000)
    return ended[-1]


def break_the_build(tc, monkeypatch):
    """The layout engine fails after targen has run."""
    def broken(*_a, **_k):
        raise RuntimeError("planted")
    monkeypatch.setattr("workflow.layout_engine.chart.build_chart", broken)


def pairs(ti2, tmp_path):
    files = T.TurnedFiles(exports_subdir(ti2.parent), ti2.stem)
    mxf = _mxf_from_txf(files.txf("i1Pro 3"), tmp_path / "later.mxf")
    v = assess(cxf_measurement_to_ti3(mxf, tmp_path / "later.ti3"), ti2)
    return v.ok and v.turned_order


@pytest.mark.parametrize("how", ["made", "patch set", "stopped", "failed"])
def test_the_profiling_chart_keeps_its_hand_off_files(
        app, qtbot, monkeypatch, tmp_path, how):
    tc, run = app()
    assert pairs(run / f"{PRJ}.ti2", tmp_path)
    before, chart = tree(run / "exports"), chart_files(run)
    if how == "failed":
        break_the_build(tc, monkeypatch)
    pages = build(tc, qtbot, how, tmp_path)
    assert bool(pages) is (how in ("made", "patch set"))
    assert tree(run / "exports") == before
    assert chart_files(run) == chart
    assert pairs(run / f"{PRJ}.ti2", tmp_path)
    theirs = run / "verifications/exports"
    if pages:
        assert (run / f"verifications/{PRJ}-verify.ti2").is_file()
        names = set(tree(theirs))
        assert f"{PRJ}-verify-colours.txt" in names
        assert all(n.startswith(f"{PRJ}-verify") for n in names)
        # …and the side files of the profiling chart did not go with it
        for ext in SIDE:
            side = run / f"verifications/{PRJ}-verify{ext}"
            assert not side.is_file() or side.read_text(
                encoding="utf-8", errors="replace") != "side " + ext


def test_a_run_without_hand_off_files_gets_none(app, qtbot, tmp_path):
    tc, run = app(exports=False)
    assert build(tc, qtbot, "made", tmp_path)
    assert not (run / "exports").exists()


def test_the_editors_chart_leaves_them_alone(app, qtbot, tmp_path, monkeypatch):
    """The route that copies finished pages in, without the chart creator."""
    tc, run = app()
    before = tree(run / "exports")
    src = _chart(tmp_path / "staged", "Layout", 60)
    tc._applied_src_dir, tc._applied_stem = src.parent, "Layout"
    monkeypatch.setattr(tc, "_gate_route_and_replace", lambda *a, **k: (True, True))
    tc._import_applied_chart()
    assert (run / f"verifications/{PRJ}-verify.ti2").is_file()
    assert tree(run / "exports") == before


def test_a_new_profiling_chart_still_empties_exports(app, qtbot, tmp_path):
    tc, run = app("profiling")
    old = tree(run / "exports")
    assert build(tc, qtbot, "made", tmp_path)
    now = tree(run / "exports")
    assert f"{PRJ}-colours.txt" in now
    assert now[f"{PRJ}-colours.txt"] != old[f"{PRJ}-colours.txt"]
    assert not [n for n in now if "turned" in n or n.startswith(("my", "sub"))]


@pytest.mark.parametrize("how", ["stopped", "failed"])
def test_a_profiling_chart_that_stays_keeps_them_too(
        app, qtbot, monkeypatch, tmp_path, how):
    tc, run = app("profiling")
    before = tree(run / "exports")
    if how == "failed":
        break_the_build(tc, monkeypatch)
    assert not build(tc, qtbot, how, tmp_path)
    assert tree(run / "exports") == before


def test_a_calibration_chart_leaves_the_runs_files_alone(app, qtbot, tmp_path):
    tc, run = app("calibration")
    before, chart = tree(run / "exports"), chart_files(run)
    assert build(tc, qtbot, "made", tmp_path)
    assert tree(run / "exports") == before
    assert chart_files(run) == chart


def test_a_new_run_leaves_the_other_runs_files_alone(app, qtbot, tmp_path):
    tc, run = app("profiling")
    before, chart = tree(run / "exports"), chart_files(run)
    tc._target_ctl.set_profile_run("")
    tc._preset_ti1_path = tc._preset_ti1_targen_sig = None
    assert build(tc, qtbot, "made", tmp_path)
    assert tree(run / "exports") == before
    assert chart_files(run) == chart


def test_an_imported_verification_chart_leaves_them_alone(app, tmp_path):
    from workflow.chart_import import import_external_chart
    tc, run = app()
    before = tree(run / "exports")
    src = _chart(tmp_path / "outside", "Other", 60)
    import_external_chart(src, src.with_suffix(".ti1"),
                          sorted(src.parent.glob("*.tif")),
                          tc._file_mgr.project(), tc._target_ctl.target)
    assert (run / f"verifications/{PRJ}-verify.ti2").is_file()
    assert tree(run / "exports") == before
