"""Charts for the printer's own black and white mode (a Beta, 4.3.138).

The preset charts, the mark in their side file and where it goes, the window
a preset opens with, and what Print Chart shows for such a chart.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tifffile                                           # noqa: E402
from PyQt6.QtCore import QSettings                        # noqa: E402
from PyQt6.QtWidgets import QMessageBox                   # noqa: E402

import ui.tabs.tab_chart as T                             # noqa: E402
from core.resource_path import resource_path              # noqa: E402
from workflow import measurement_messages as MM           # noqa: E402
from workflow import verification_print as vp             # noqa: E402
from workflow.bw_mode import charts, support              # noqa: E402
from workflow.layout_engine.chart import build_chart      # noqa: E402
from workflow.layout_engine.presets import (              # noqa: E402
    LayoutRecipe, stored_recipe)

ROOT = Path(__file__).resolve().parent.parent
FIRST = T.BW_PRESETS[0]


@pytest.fixture(autouse=True)
def betas_on():
    from workflow.fd9 import support as fd9
    from workflow.i1io import support as i1io
    mods = (support, fd9, i1io)
    before = [m._latched for m in mods]
    for m in mods:
        m.set_enabled_for_this_process(True)
    yield
    for m, b in zip(mods, before):
        m._latched = b


def _build(preset, out: Path, **over):
    kw = LayoutRecipe.from_dict(preset.layout_recipe).build_kwargs()
    kw.update(side_stamp=True)
    if preset.instrument == "IO2":
        kw.update(i1io_landscape=True, i1io_notes=preset.chart_notes)
    kw.update(over)
    res = build_chart(str(resource_path(preset.ti1_asset)), out,
                      project="Demo", **kw)
    _store(LayoutRecipe.from_dict(preset.layout_recipe), res)
    return res


def _store(recipe, res) -> None:
    """The recipe beside the chart, as `workflow.chart_creator` writes it."""
    side = res.ti2_path.with_suffix(".channels.json")
    doc = json.loads(side.read_text(encoding="utf-8")) if side.exists() else {}
    doc.setdefault("layout", {})["recipe"] = stored_recipe(recipe, res)
    side.write_text(json.dumps(doc), encoding="utf-8")


def _ti1(path: Path, rows) -> Path:
    path.write_text(
        'CTI1\n\nCOLOR_REP "iRGB"\n\nNUMBER_OF_FIELDS 7\nBEGIN_DATA_FORMAT\n'
        "SAMPLE_ID RGB_R RGB_G RGB_B XYZ_X XYZ_Y XYZ_Z\nEND_DATA_FORMAT\n\n"
        f"NUMBER_OF_SETS {len(rows)}\nBEGIN_DATA\n"
        + "\n".join(f"{i + 1} {r} {g} {b} 50 50 50"
                    for i, (r, g, b) in enumerate(rows))
        + "\nEND_DATA\n", encoding="utf-8")
    return path


# ------------------------------------------------------------- the presets
def test_the_patch_lists_are_what_their_script_makes():
    r = subprocess.run([sys.executable,
                        str(ROOT / "scripts" / "make_bw_mode_charts.py"),
                        "--check"], capture_output=True, text=True,
                       encoding="utf-8", timeout=600, cwd=str(ROOT))
    assert r.returncode == 0, r.stdout + r.stderr


@pytest.mark.parametrize("preset", T.BW_PRESETS, ids=lambda p: p.slug)
def test_every_preset_is_one_readable_page_with_mark_and_srgb(preset, tmp_path):
    res = _build(preset, tmp_path / "c")
    pages = sorted(tmp_path.glob("c*.tif"))
    assert len(pages) == 1
    assert res.bw_mode is True and support.is_bw_chart(res.ti2_path)
    assert not res.low_contrast_labels
    with tifffile.TiffFile(pages[0]) as t:
        assert t.pages[0].iccprofile == support.srgb_profile()
        assert t.pages[0].bitspersample == 16
    if preset.instrument == "CR30":
        w, h = res.patch_size_mm
        assert 14.0 <= w <= 14.6 and 14.0 <= h <= 14.6
    if preset.instrument in ("i1", "p3", "CM"):
        # strips read by hand: mixed well enough to be tagged as mixed
        from workflow.ti2_relayout import analyze_randomisation
        assert analyze_randomisation(res.ti2_path).safe


def test_each_grey_is_there_as_often_as_the_name_says():
    from workflow.layout_engine.ti1_reader import read_ti1
    for c in (*charts.CHARTS, *charts.BETA_CHARTS):
        greys = [round(d[0], 2) for d, _x in
                 read_ti1(resource_path(c.ti1_asset)).patches]
        assert len(set(greys)) == 51 and {0.0, 100.0} <= set(greys)
        assert all(greys.count(g) == c.repeats for g in set(greys)), c.slug


def test_listed_only_with_the_beta_and_the_instruments_own():
    def keys():
        return {k for h, es in T.BUILTIN_PRESET_GROUPS if h == T._BW_GROUP
                for _c, _o, k in es}
    from workflow.fd9 import support as fd9
    from workflow.i1io import support as i1io
    assert keys() == set(T.BW_PRESET_KEYS)
    fd9.set_enabled_for_this_process(False)
    i1io.set_enabled_for_this_process(False)
    assert len(keys()) == len(charts.CHARTS) == 10
    support.set_enabled_for_this_process(False)
    assert not keys()


def test_never_offered_for_verification():
    assert not [r for r in T.verification_preset_rows({})
                if r.key in T.BW_PRESET_KEYS]


# ---------------------------------------------------------------- the mark
def test_the_mark_is_written_only_when_on_and_read_strictly():
    assert "bw_mode" not in LayoutRecipe().to_dict()
    assert "bw_mode" not in LayoutRecipe().build_kwargs()
    assert LayoutRecipe(bw_mode=True).to_dict()["bw_mode"] is True
    assert LayoutRecipe.from_dict({"bw_mode": "yes"}).bw_mode is False


def test_a_colour_chart_never_gets_it_and_is_byte_for_byte_the_same(tmp_path):
    ti1 = _ti1(tmp_path / "s.ti1", [(i * 2, 50, 50) for i in range(40)])
    kw = LayoutRecipe.from_dict(FIRST.layout_recipe).build_kwargs()
    out = {}
    for name, mark in (("a", True), ("b", False)):
        (tmp_path / name).mkdir()
        res = build_chart(str(ti1), tmp_path / name / "c",
                          **{**kw, "bw_mode": mark})
        assert res.bw_mode is False
        assert "bw_mode" not in stored_recipe(
            LayoutRecipe(bw_mode=True), res)
        _store(LayoutRecipe(bw_mode=mark), res)
        assert not support.is_bw_chart(res.ti2_path)
        out[name] = sorted(p.read_bytes() for p in
                           (tmp_path / name).glob("*.tif"))
    assert out["a"] == out["b"]


def test_a_mark_beside_a_colour_chart_means_nothing(tmp_path):
    res = _build(FIRST, tmp_path / "c")
    assert support.is_bw_chart(res.ti2_path)
    t = res.ti2_path.read_text(encoding="utf-8").splitlines()
    i = t.index("BEGIN_DATA") + 1
    f = t[t.index("BEGIN_DATA_FORMAT") + 1].split().index("RGB_R")
    row = t[i].split()
    row[f] = "12.0" if float(row[f]) > 50 else "88.0"
    t[i] = " ".join(row)
    res.ti2_path.write_text("\n".join(t) + "\n", encoding="utf-8")
    assert not support.is_bw_chart(res.ti2_path)


def test_with_the_beta_off_no_chart_is_one_of_them(tmp_path):
    res = _build(FIRST, tmp_path / "c")
    support.set_enabled_for_this_process(False)
    assert not support.is_bw_chart(res.ti2_path)


def test_it_goes_with_a_duplicated_run_and_a_renamed_project(tmp_path):
    from core.file_manager import Project
    p = Project.create(tmp_path / "Paper", "Paper")
    run = p.current_run()
    run.ensure_dir()
    _build(FIRST, run.dir / run.stem)
    assert support.is_bw_chart(run.chart_ti2)
    copy = p.duplicate_run(run)
    copy = copy[0] if isinstance(copy, tuple) else copy
    assert support.is_bw_chart(copy.chart_ti2)
    # as `FileManager.rename_existing_project` does it
    (tmp_path / "Paper").rename(tmp_path / "Other")
    Project.load(tmp_path / "Other").rename("Other")
    p = Project.load(tmp_path / "Other")
    assert [support.is_bw_chart(r.chart_ti2) for r in p.all_runs()] \
        == [True, True]


# --------------------------------------------------------------- the panel
@pytest.fixture
def panel(qapp):
    from ui.dialogs.layout_options_panel import LayoutOptionsPanel
    w = LayoutOptionsPanel(with_selectors=True)
    yield w
    w.deleteLater()


def test_the_panel_keeps_it_until_another_layout_is_loaded(panel):
    r = LayoutRecipe.from_dict(FIRST.layout_recipe)
    panel.set_recipe(r)
    assert panel.get_recipe().bw_mode is True
    panel.set_recipe(LayoutRecipe(instrument="i1", paper="A4"))
    assert panel.get_recipe().bw_mode is False
    support.set_enabled_for_this_process(False)
    panel.set_recipe(r)
    assert panel.get_recipe().bw_mode is False


# ------------------------------------------------------------ Create Chart
class _Tab:
    """What the two questions of Create Chart ask of the tab."""

    _bw_preset_agreed = T.TabChart._bw_preset_agreed
    _refuse_bw_chart = T.TabChart._refuse_bw_chart

    def __init__(self, verification=False, marked=True, hidden=False):
        self.v = verification
        self._settings = {support.HIDE_INFO_SETTING: hidden}
        self._settings_set = {}
        self._manual_layout_panel = type("P", (), {"_bw_mode": marked})()

    def _is_verification_target(self):
        return self.v

    def _manual_panel_lays_out(self):
        return True


@pytest.fixture
def said(monkeypatch):
    out = []

    class D:
        def __init__(self, title, body, *_a, **_k):
            out.append(title)

        def exec(self):
            return 1
    monkeypatch.setattr(T, "InfoDialog", D)
    return out


def test_refused_for_a_verification_chart_at_the_pick_and_at_generate(said):
    tab = _Tab(verification=True)
    assert tab._bw_preset_agreed() is False
    assert tab._refuse_bw_chart(resource_path(FIRST.ti1_asset), None)
    assert said == [MM.M_BW_CHART_NOT_VERIFICATION.title] * 2


def test_refused_with_a_printer_calibration_and_only_for_these_charts(
        said, tmp_path):
    greys = resource_path(FIRST.ti1_asset)
    cal = tmp_path / "p.cal"
    assert _Tab()._refuse_bw_chart(greys, cal)
    assert said == [MM.M_BW_CHART_NO_CALIBRATION.title]
    assert _Tab()._refuse_bw_chart(greys, cal, preview=True)
    assert len(said) == 1                       # the live preview says nothing
    assert not _Tab()._refuse_bw_chart(greys, None)
    assert not _Tab(marked=False)._refuse_bw_chart(greys, cal)
    colour = _ti1(tmp_path / "c.ti1", [(10, 20, 30), (0, 0, 0)])
    assert not _Tab()._refuse_bw_chart(colour, cal)


@pytest.fixture
def chart_tab(qapp, tmp_path):
    from core.argyll_runner import ArgyllRunner
    from core.file_manager import FileManager
    from core.settings import AppSettings
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "c.ini"), QSettings.Format.IniFormat)
    s.set("custom_output_path", str(tmp_path / "out"))
    t = T.TabChart(ArgyllRunner(s), FileManager(s), s)
    yield t, s
    t.close()
    t.deleteLater()


@pytest.mark.parametrize("go,tick", [(False, True), (True, False),
                                     (True, True)])
def test_the_window_before_a_preset_changes_anything(
        chart_tab, monkeypatch, go, tick):
    tab, s = chart_tab
    seen = []

    def run(box):
        seen.append(box.text())
        box.checkBox().setChecked(tick)
        for b in box.buttons():
            is_go = box.buttonRole(b) == QMessageBox.ButtonRole.AcceptRole
            if is_go == go:
                b.click()
        return 0
    monkeypatch.setattr(QMessageBox, "exec", run)
    applied = []
    monkeypatch.setattr(tab, "_apply_knut_preset",
                        lambda *a, **k: applied.append(a[0]) or True)
    before = tab._preset_combo.currentIndex()
    i = tab._preset_combo.findData(FIRST.key)
    assert i > 0, "the preset is not in the list"
    tab._preset_combo.setCurrentIndex(i)
    tab._on_preset_activated(i)
    assert seen == [MM.M_BW_CHART_INFO.title]
    assert applied == ([FIRST.key] if go else [])
    if not go:
        assert tab._preset_combo.currentIndex() == before
    # Cancel stores nothing, whatever the tick says
    assert bool(s.get(support.HIDE_INFO_SETTING, False)) is (go and tick)


# ------------------------------------------------------------- Print Chart
@pytest.fixture
def print_tab(qapp, tmp_path):
    from core.file_manager import FileManager, Project
    from core.settings import AppSettings
    from ui.measurement_target_bar import MeasurementTargetController
    from ui.tabs.tab_print import TabPrint
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    s.set("custom_output_path", str(tmp_path))
    s.set("use_native_print_dialog", False)
    p = Project.create(tmp_path / "P", "P")
    run = p.current_run()
    run.ensure_dir()
    _build(FIRST, run.dir / run.stem)
    fm = FileManager(s)
    fm.set_target_name("P")
    ctl = MeasurementTargetController(fm)
    ctl.set_profile_run("run1")
    plain = tmp_path / "plain"
    plain.mkdir()
    build_chart(str(resource_path(FIRST.ti1_asset)), plain / "c",
                instrument="i1", paper="A4")
    tab = TabPrint(s)
    tab.set_target_controller(ctl)

    def load(ti2):
        tab.note_generated_chart(ti2)
        tab.load_tiffs(sorted(ti2.parent.glob(ti2.stem + "*.tif")))
    yield tab, load, run, plain / "c.ti2", ctl
    tab.close()
    tab.deleteLater()


def _shown(w) -> bool:
    return w.isVisibleTo(w.parentWidget())


@pytest.mark.parametrize("own_route", ["here", "elsewhere"])
def test_print_chart_holds_the_route_and_gives_it_back(
        print_tab, monkeypatch, own_route):
    from workflow.per_target_settings import store_for_target
    tab, load, run, plain, ctl = print_tab
    external = own_route == "elsewhere"
    load(plain)
    (tab._cm_route_ext_rb if external else tab._cm_route_here_rb).setChecked(True)
    assert tab._bw_lbl is None and _shown(tab._warn_lbl)

    load(run.chart_ti2)
    assert _shown(tab._bw_lbl) and not _shown(tab._warn_lbl)
    assert MM.M_BW_PRINT.title.split(",")[0] in tab._bw_lbl.text().replace(
        "&#x27;", "'")
    assert not tab._cm_route_here_rb.isEnabled()
    assert tab._cm_selected_route() == vp.ROUTE_EXTERNAL
    assert _shown(tab._bw_route_tip) and not _shown(tab._cm_route_tip)
    assert tab._compute_print_tooltip()[0] == MM.M_BW_PRINT.title
    # the user's own choice is what is stored, not the one held
    tab.save_target_settings()
    kept = store_for_target(ctl).load_meta().print_settings["route"]
    assert kept == (vp.ROUTE_EXTERNAL if external else vp.ROUTE_CHROMIQ)
    tab.load_target_settings()
    assert tab._cm_selected_route() == vp.ROUTE_EXTERNAL

    # the notice stays away when the usual one is written again
    tab._set_native_mode(True)
    tab._update_cmyk_route_note()
    assert not _shown(tab._warn_lbl) and not _shown(tab._warn_tip)
    tab._set_native_mode(False)

    load(plain)
    assert not _shown(tab._bw_lbl) and _shown(tab._warn_lbl)
    assert tab._cm_route_here_rb.isEnabled()
    assert tab._cm_route_ext_rb.isChecked() is external
    assert tab._compute_print_tooltip()[0] != MM.M_BW_PRINT.title


def test_the_print_buttons_only_open_the_folder(print_tab, monkeypatch):
    tab, load, run, plain, _ctl = print_tab
    load(run.chart_ti2)
    opened = []
    import core.preset_store as store
    monkeypatch.setattr(store, "reveal_in_file_manager", opened.append)
    for name in ("_print_pages", "_print_native"):
        monkeypatch.setattr(tab, name, lambda *a, **k: pytest.fail("printed"))
    # even if the row were on "Print here"
    tab._cm_route_here_rb.setChecked(True)
    tab._on_print_current()
    tab._on_print_all()
    assert [Path(o) for o in opened] == [run.dir, run.dir]
    assert "black and white" in tab._status_lbl.text()
    load(plain)                      # and says so no longer for another chart
    assert "black and white" not in tab._status_lbl.text()


def test_with_the_beta_off_print_chart_is_the_usual_one(print_tab):
    tab, load, run, _plain, _ctl = print_tab
    support.set_enabled_for_this_process(False)
    load(run.chart_ti2)
    assert tab._bw_lbl is None and _shown(tab._warn_lbl)
    assert tab._cm_route_here_rb.isEnabled()
    assert tab._cm_selected_route() == vp.ROUTE_CHROMIQ
