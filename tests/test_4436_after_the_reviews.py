"""4.3.136: the small points of the two reviews, and tests for faults that were
planted and that no test found."""
from __future__ import annotations

import json
import shutil
import time
from types import SimpleNamespace

import pytest

from tests.test_182_check_refine_redesign import (  # noqa: F401
    RUN3, _plan, german)
from tests.test_4435_nothing_is_cut_in_the_smallest_window import (  # noqa: F401
    buttons_as_in_the_app, language, window)
from tests.test_4435_strip_time_bars import _defaults, m  # noqa: F401
from tests.test_4436_a_rename_keeps_the_bars_chart import (  # noqa: F401
    NEW, PRJ, open_project, rename)
from tests.test_4436_a_rename_takes_the_settings_along import (  # noqa: F401
    cal_of, strings_below, told, with_calibration)
from tests.test_4436_walk_fixes import LANGS, bar  # noqa: F401


@pytest.fixture
def looks(qapp):
    """Switch the app's appearance; put back afterwards."""
    from core.settings import AppSettings
    from ui.theme import _APPEARANCE_STYLE
    s = AppSettings()
    was, before = qapp.palette(), s.get("appearance", "auto")

    def go(mode):
        s.set("appearance", mode)
        qapp.setPalette(_APPEARANCE_STYLE[mode][1]())
    yield go
    s.set("appearance", before)
    qapp.setPalette(was)


# -- the bar ----------------------------------------------------------------

@pytest.mark.parametrize("lang", LANGS)
def test_a_custom_order_keeps_the_name_of_the_run_whole(bar, language, lang):  # noqa: F811
    from core.measurement_target import RUN_TYPE_VERIFICATION
    language(lang)
    b = bar(1700)
    b._ctl.set_run_type(RUN_TYPE_VERIFICATION)
    b.refresh()
    b._verify_combo.show()
    run = b._run_combo
    places = {f"run{n}": 4 - n for n in (1, 2, 3)}
    entries = [b._run_entry_label(r, places) for r in places]
    was_wide = False
    for px in range(1700, 1000, -4):
        b = bar(px)
        run.blockSignals(True)
        run.clear()
        for r, text in zip(places, entries):
            run.addItem(text, r)
        run.blockSignals(False)
        b._fit_widths()
        need = max(run.fontMetrics().horizontalAdvance(t) for t in entries) \
            + (b._combo_chrome(run) or b._COMBO_CHROME)
        if b._width_for_an_order():
            was_wide = True
            assert run.minimumWidth() >= need, px
    assert was_wide, "the sweep never met the case"


# -- windows that follow a switch -------------------------------------------

def test_the_website_link_follows_the_preview(looks):
    from core.settings import AppSettings
    from ui.dialogs.settings_dialog import SettingsDialog
    from ui.theme import ink_for
    from ui.styles import SPEC_MAGENTA
    looks("neutral")
    w = SettingsDialog(AppSettings())
    for mode in ("dark", "neutral", "light"):
        looks(mode)
        w._apply_indicator_theme(mode)          # what the preview calls
        assert f"color:{ink_for(SPEC_MAGENTA, mode)}" in w._website_label.text()
    w.deleteLater()


def test_a_report_keeps_its_place_and_the_palette_it_was_made_in(looks, qapp):
    from core.settings import AppSettings
    from ui.dialogs import measurement_report_dialog as R
    looks("light")
    w = R.MeasurementReportDialog(AppSettings())
    w.resize(900, 500)
    w.show()

    def page():
        return "".join(f"<p style='color:{R._C['text']}'>Line {i}</p>"
                       for i in range(300))
    looks("dark")
    w.set_appearance("dark")
    w._set_page(page())                          # a report made in Dark
    qapp.processEvents()
    dark = w._view.toHtml()
    bar_ = w._view.verticalScrollBar()
    assert bar_.maximum() > 500, "test setup"
    bar_.setValue(400)
    looks("light")
    w.set_appearance("light")
    assert bar_.value() == 400
    light = w._view.toHtml()
    fresh = R.MeasurementReportDialog(AppSettings())
    fresh._set_page(page())
    assert light == fresh._view.toHtml() != dark
    for x in (w, fresh):
        x.close()
        x.deleteLater()


def test_the_fades_of_the_limits_follow(looks):
    from core.settings import AppSettings
    from ui.dialogs.thresholds_dialog import ThresholdsDialog
    from ui.fade_scroll import _SURFACES
    looks("light")
    w = ThresholdsDialog(AppSettings())
    asked = []
    w._fades._top.set_color = asked.append
    for mode in ("dark", "neutral", "light"):
        looks(mode)
        asked.clear()
        w.set_appearance(mode)
        assert asked[-1] == _SURFACES["dialog"][mode]
    w.deleteLater()


# -- one rounding, wherever a strip's seconds are shown ----------------------

def test_the_tooltip_and_the_log_round_like_the_bar(m, monkeypatch):  # noqa: F811
    from core.measure_pace import PaceConfig, PaceTracker
    config = PaceConfig(min_samples=20, sample_hz=100.0, min_patch_seconds=0.0)
    pace = PaceTracker(config).strip_timed(4.28, 22)       # the limit: 4.4 s
    assert pace.too_fast, "test setup"
    m._show_strip_pace("S1", pace, config)
    assert "S1: 4.2 s (too fast)" in m._pace_group.toolTip()

    m._log.clear()
    m._manager = SimpleNamespace(steps_per_pass=22)
    m._current_strip_letter = "S2"
    monkeypatch.setattr(m, "_pace_tracker", lambda: PaceTracker(config))
    m._scan_started_at = 1000.0
    monkeypatch.setattr(time, "monotonic", lambda: 1003.98)
    m._report_failed_strip_pace("Not enough patches")
    assert "That strip took 3.9 s" in m._log.toPlainText()


def test_the_saved_check_report_keeps_the_decimal_point(german):  # noqa: F811
    """In the share and in the list of strips, as it always had: only the
    window writes those with the comma of the language."""
    from ui.tabs.tab_check_refine import TabCheckRefine
    from workflow.profcheck_runner import ProfcheckResult
    res = ProfcheckResult(avg_de=0.67, peak_de=4.34, raw_log=RUN3)
    plan = _plan(RUN3, 2.0)
    text = TabCheckRefine._report_summary_text(res, plan)
    assert plan.pct_over == "5.9"
    assert "(5.9%)" in text and "5,9" not in text
    for strip in plan.rest:
        assert f"{strip.de:.2f} ({strip.n_over})" in text
    from workflow.refine_plan import plan_text
    assert "(5,9%)" in plan_text(plan, .67, 4.34, on_screen=True).over


# -- help windows are freed ---------------------------------------------------

def test_a_help_window_is_freed_after_it_is_closed(qapp):
    from PyQt6.QtCore import QTimer
    from PyQt6.QtWidgets import QWidget
    from ui.tooltip_button import InfoDialog, TooltipButton
    home = QWidget()
    btn = TooltipButton("Title", "Body", home)
    for _ in range(3):
        QTimer.singleShot(0, lambda: qapp.activeModalWidget().reject())
        btn.click()
    d = InfoDialog("Title", "Body", home)
    QTimer.singleShot(0, d.accept)
    assert d.exec() == 1
    assert d.windowTitle() == "Title", "still there for who asked"
    QTimer.singleShot(50, qapp.quit)
    qapp.exec()
    assert home.findChildren(InfoDialog) == []
    home.deleteLater()


# -- the review of the rename -------------------------------------------------

def test_a_new_run_has_no_recipe_of_another_run(open_project):  # noqa: F811
    w, root = open_project("new run")
    run = w._file_mgr.project().current_run()
    meta = run.load_meta()
    meta.editor_recipe = {"patches": 1}
    run.save_meta(meta)
    tc = w._tab_chart
    assert tc._current_chart_recipe() is None
    w._target_ctl.set_profile_run(run.id)
    assert tc._current_chart_recipe() == {"patches": 1}


@pytest.mark.parametrize("target, folder", [
    ("run 1", "runs/run1/exports"), ("run 2", "runs/run2/exports"),
    ("new run", "exports"), ("calibration", "exports")])
def test_single_patches_are_saved_beside_the_bars_run(
        open_project, target, folder):                     # noqa: F811
    from ui.dialogs.tools_dialogs import build_tool_dialog
    w, root = open_project(target)
    dlg = build_tool_dialog("spot_read", w._runner, w._settings, w)
    assert dlg._suggested_save_path() == root / folder / "spot-readings.csv"
    dlg.deleteLater()


def test_a_device_links_name_says_both_profiles(open_project, tmp_path):  # noqa: F811
    from ui.dialogs.devicelink_dialog import DeviceLinkDialog
    w, root = open_project("run 1")
    dlg = DeviceLinkDialog(w._runner, w._settings, w)
    assert dlg._output.name == f"{PRJ}-devicelink"
    names = []
    for src in ("AdobeRGB1998", "sRGB", "A" * 90):
        p = tmp_path / f"{src}.icc"
        shutil.copy(root / f"runs/run1/{PRJ}.icc", p)
        dlg._use_source(p)
        names.append(dlg._output.name)
    assert names[:2] == [f"{PRJ}-from-AdobeRGB1998-devicelink",
                         f"{PRJ}-from-sRGB-devicelink"]
    assert len(names[2]) < 90
    dlg._output._name_edit.setText("My link")
    dlg._use_source(tmp_path / "sRGB.icc")
    assert dlg._output.name == "My link"
    dlg.deleteLater()


def test_a_preset_saved_after_a_rename_names_the_new_folder(
        open_project, qapp, monkeypatch):                  # noqa: F811
    from PyQt6.QtWidgets import QCheckBox, QDialog, QLineEdit
    from core.preset_store import load_presets
    w, root = open_project("run 1", "manual", True)
    tc = with_calibration(w, root, True)
    now = rename(w, monkeypatch, root)
    qapp.processEvents()

    def answer(dlg):
        for box in dlg.findChildren(QCheckBox):
            if "Add a descriptive prefix" in box.text():
                box.setChecked(False)
        dlg.findChildren(QLineEdit)[0].setText("After the rename")
        return QDialog.DialogCode.Accepted
    monkeypatch.setattr(QDialog, "exec", answer)
    tc._on_preset_save()
    saved = load_presets("create_chart")["After the rename"]
    text = json.dumps(saved)
    assert str(root) + "/" not in text
    assert str(cal_of(now, NEW)) in text


def test_a_refused_preset_after_a_rename_puts_the_new_names_back(
        open_project, qapp, monkeypatch):                  # noqa: F811
    w, root = open_project("run 1", "manual", True)
    tc = with_calibration(w, root, True)
    now = rename(w, monkeypatch, root)
    qapp.processEvents()
    snap = tc._snapshot_preset_state()
    assert str(root) + "/" not in repr(snap)
    tc._manual_cal_k_pw.set_value("/elsewhere.cal")
    tc._preset_ti1_path = None
    tc._restore_preset_state(snap)
    assert tc._manual_cal_k_pw.get_raw_value() == str(cal_of(now, NEW))
    assert tc._preset_ti1_path == snap["attrs"]["_preset_ti1_path"]


def test_the_used_chart_comes_back_after_a_rename(
        open_project, qapp, monkeypatch):                  # noqa: F811
    """"Restore Used Chart", the bar's undo: the stored copy was renamed with
    the project, and Print Chart is handed the renamed run's pages."""
    from workflow.chart_slot import slot_for
    from workflow.verify_chart_snapshot import snapshot_slot
    w, root = open_project("run 1", "manual", True)
    with_calibration(w, root, True)
    snapshot_slot(slot_for(w._file_mgr.project().run("run1")))
    now = rename(w, monkeypatch, root)
    qapp.processEvents()
    assert strings_below(now, root) == []
    run = w._file_mgr.project().run("run1")
    good = run.chart_ti2.read_bytes()
    run.chart_ti2.write_bytes(good.replace(b"RGB_R", b"RGB_X", 1))
    result = w._target_ctl.restore_used_chart()
    qapp.processEvents()
    assert result is not None and result.ok
    assert run.chart_ti2.read_bytes() == good
    pages = [str(p) for p in w._tab_print._tiff_pages]
    assert pages and all(p.startswith(str(now / "runs/run1" / NEW))
                         for p in pages)
    assert not root.exists()
