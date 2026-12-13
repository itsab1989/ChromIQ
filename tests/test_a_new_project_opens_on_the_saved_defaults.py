"""per_target_settings.md §4 NP-1: a NEW project started while another
project is open opens on the saved defaults, else factory, exactly like a run
with nothing stored (S4/S5/S8). Basti, 2026-12-13: *"saved defaults, go
ahead"*.

Through 4.3.105 the new project took the OPEN project's values off the screen
(its patch count, paper, instrument, Measure and Build Profile choices) and
filed them into itself at its first Generate. The outgoing project is still
written first (§2.1) and keeps every value it had.

The route is the project name typed anew in Create Chart and the chooser
answered "Keep" or "Delete" (`_maybe_rename_on_edit`). "Rename" moves the open
project and keeps its values; a build route (Generate, a preset, a loaded
patch set) builds with what the person pressed Generate on (S10).

MUTATION: drop the `_open_new_project_on_saved_defaults()` call in
`_maybe_rename_on_edit` and the first three tests are red; drop the
`save_target_settings()` before the chooser and
`test_the_project_left_keeps_what_was_on_screen` is red.
"""
from __future__ import annotations

import pytest

from core.file_manager import Project

SAVED = {("targen", "-f"): 777, ("printtarg", "-p"): "Letter"}
ALPHA = {("targen", "-f"): 333, ("printtarg", "-p"): "A4"}


def _row(tab, tool, flag):
    return next(w for w in tab._manual_widgets[tool] if w.flag == flag)


def _set(tab, values):
    for (tool, flag), v in values.items():
        _row(tab, tool, flag).set_value(v)


def _shown(tab):
    return {k: _row(tab, *k).get_raw_value() for k in SAVED}


def _factory(tab):
    return {k: _row(tab, *k)._param.get("default") for k in SAVED}


def _settle(qapp):
    for _ in range(20):
        qapp.processEvents()


@pytest.fixture
def app(qapp, tmp_path, monkeypatch):
    """The main window with project Alpha open, in a store of its own."""
    from PyQt6.QtCore import QSettings
    from core.settings import AppSettings
    from ui.main_window import MainWindow
    from ui.dialogs import target_change_dialog as tcd
    work = tmp_path / "work"
    work.mkdir()
    alpha = Project.create(work / "Alpha", "Alpha")
    alpha.current_run().ensure_dir()
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "chromiq_test.ini"),
                      QSettings.Format.IniFormat)
    s.set("custom_output_path", str(work))
    s.set("restore_last_session", False)
    s.set("auto_update_preview", False)
    w = MainWindow(s)
    tab = w._tab_chart
    tab.open_project_manifest(work / "Alpha" / "project.json")
    _settle(qapp)
    if tab._manual_auto_patches_check is not None:
        tab._manual_auto_patches_check.setChecked(False)
    choice = {"action": tcd.TargetChangeAction.KEEP}
    monkeypatch.setattr(tcd.TargetChangeDialog, "exec", lambda self: 0)
    monkeypatch.setattr(tcd.TargetChangeDialog, "result_action",
                        lambda self: choice["action"])
    w.choice = choice
    w.tcd = tcd
    w.alpha = alpha
    w.work = work
    yield w
    w.close()


def _save_defaults(w):
    _set(w._tab_chart, SAVED)
    w._tab_chart._on_save_defaults()


def _alpha_values(w):
    """Alpha's own values, typed after the defaults were saved and NOT saved
    as defaults."""
    tab = w._tab_chart
    _set(tab, ALPHA)
    assert _shown(tab) == ALPHA, "the premise failed: the rows did not take"


def _type_name(tab, qapp, name):
    """TYPED, as a person does: a name the app writes with setText is a
    different event (it moves the bar), and is not this route."""
    from PyQt6.QtTest import QTest
    edit = tab._manual_target_name_edit
    edit.selectAll()
    QTest.keyClicks(edit, name)
    assert edit.text() == name
    edit.editingFinished.emit()
    _settle(qapp)


def _new_project(w, qapp, name="Bravo"):
    _type_name(w._tab_chart, qapp, name)
    assert w._file_mgr._target_name == name
    assert not w._file_mgr.has_project(), "the premise failed: not a NEW project"


def _alpha_stored(w):
    meta = Project.load(w.work / "Alpha").current_run().load_meta()
    blob = meta.create_chart_settings or {}
    return {k: (blob.get(f"{k[0]}{k[1]}") or {}).get("value") for k in SAVED}


def test_a_new_project_opens_on_the_saved_defaults(app, qapp):
    _save_defaults(app)
    _alpha_values(app)
    _new_project(app, qapp)
    assert _shown(app._tab_chart) == SAVED, (
        "a new project started while Alpha was open kept Alpha's values "
        f"({_shown(app._tab_chart)}) instead of the saved defaults {SAVED}")


def test_without_saved_defaults_a_new_project_opens_on_the_factory(app, qapp):
    _alpha_values(app)
    _new_project(app, qapp)
    assert _shown(app._tab_chart) == _factory(app._tab_chart)


def test_delete_old_also_starts_the_new_project_on_the_defaults(app, qapp):
    _save_defaults(app)
    _alpha_values(app)
    app.choice["action"] = app.tcd.TargetChangeAction.DELETE
    _new_project(app, qapp)
    assert _shown(app._tab_chart) == SAVED
    assert not (app.work / "Alpha" / "project.json").exists()


def test_the_project_left_keeps_what_was_on_screen(app, qapp):
    """§2.1: written first, with the values typed since the last write, and
    nothing the new project shows reaches it afterwards."""
    _save_defaults(app)
    _alpha_values(app)
    _new_project(app, qapp)
    assert _alpha_stored(app) == ALPHA
    # the tab left and quit: nothing of the new project's screen reaches Alpha
    app._tab_chart.save_target_settings()
    app._save_settings_of_tab_left()
    assert _alpha_stored(app) == ALPHA


def test_reopening_the_project_left_brings_its_own_values_back(app, qapp):
    _save_defaults(app)
    _alpha_values(app)
    _new_project(app, qapp)
    assert _shown(app._tab_chart) == SAVED
    app._tab_chart.open_project_manifest(app.work / "Alpha" / "project.json")
    _settle(qapp)
    assert _shown(app._tab_chart) == ALPHA


def test_rename_keeps_the_open_projects_values(app, qapp):
    """Rename moves the open project: it is not a new one."""
    _save_defaults(app)
    _alpha_values(app)
    app.choice["action"] = app.tcd.TargetChangeAction.RENAME
    tab = app._tab_chart
    _type_name(tab, qapp, "Charlie")
    assert app._file_mgr.has_project()
    assert _shown(tab) == ALPHA


def test_cancel_changes_nothing(app, qapp):
    _save_defaults(app)
    _alpha_values(app)
    app.choice["action"] = app.tcd.TargetChangeAction.CANCEL
    tab = app._tab_chart
    _type_name(tab, qapp, "Bravo")
    assert tab._manual_target_name_edit.text() == "Alpha"
    assert _shown(tab) == ALPHA


def test_the_run_texts_of_the_project_left_do_not_follow(app, qapp):
    tab = app._tab_chart
    tab._set_target_text_fields("Alpha's description", "Alpha's notes",
                                typing=True)
    tab._save_target_text()
    _new_project(app, qapp)
    assert tab._current_run_description() == ""
    assert tab._manual_chart_notes_edit.text() == ""
    meta = Project.load(app.work / "Alpha").current_run().load_meta()
    assert meta.description == "Alpha's description"


def test_measure_and_build_profile_open_on_their_saved_defaults(app, qapp):
    m, p = app._tab_measure, app._tab_profile
    # MANUAL: in Guided, Save as Defaults stores Guided's key of a linked
    # pair and the restore lays Manual's key over it last (a separate,
    # older fault of the nothing-stored path, not this route's).
    m._switch_mode("manual")
    p._switch_mode("manual")         # `_m_apply_preset_data` fills Manual's
    assert m._current_mode() == p._current_mode() == "manual"
    # saved: aiming help OFF (factory: on), smoothing 0.8
    m._m_aim_help.setChecked(False)
    m._on_save_defaults()
    p._m_apply_preset_data({"smoothing": 0.8})
    p._on_save_defaults()
    # Alpha's own: aiming help on, smoothing 0.2, not saved as defaults
    m._m_aim_help.setChecked(True)
    p._m_apply_preset_data({"smoothing": 0.2})
    assert p._m_collect_preset_data()["smoothing"] == pytest.approx(0.2)
    _new_project(app, qapp)
    assert not m._m_aim_help.isChecked()
    assert p._m_collect_preset_data()["smoothing"] == pytest.approx(0.8)


def test_measure_and_build_profile_open_on_the_factory_without_defaults(
        app, qapp):
    m, p = app._tab_measure, app._tab_profile
    factory_aim = m._m_aim_help.isChecked()
    factory_smooth = p._m_collect_preset_data()["smoothing"]
    m._m_aim_help.setChecked(not factory_aim)
    p._m_apply_preset_data({"smoothing": 0.2})
    _new_project(app, qapp)
    assert m._m_aim_help.isChecked() is factory_aim
    assert p._m_collect_preset_data()["smoothing"] == pytest.approx(
        factory_smooth)


def test_print_colour_choices_open_on_their_defaults(app, qapp):
    from workflow import verification_print as vp
    pt = app._tab_print
    combo = pt._cm_intent_combo
    other = next(i for i in range(combo.count())
                 if combo.itemData(i) != vp.DEFAULT_INTENT)
    combo.setCurrentIndex(other)
    pt._cm_route_ext_rb.setChecked(True)
    pt._target_printer = "Alphas_Printer"
    _new_project(app, qapp)
    assert combo.currentData() == vp.DEFAULT_INTENT
    assert pt._cm_route_here_rb.isChecked()
    assert pt._target_printer is None


def test_the_guided_name_field_takes_the_same_route(app, qapp):
    from PyQt6.QtTest import QTest
    _save_defaults(app)
    _alpha_values(app)
    edit = app._tab_chart._target_name_edit           # Guided's own box
    edit.selectAll()
    QTest.keyClicks(edit, "Bravo")
    edit.editingFinished.emit()
    _settle(qapp)
    assert not app._file_mgr.has_project()
    assert _shown(app._tab_chart) == SAVED


def test_on_run_type_calibration_the_old_projects_values_do_not_come_back(
        app, qapp):
    """Review finding: on Calibration the six calibration rows were skipped
    and the project left's pre-calibration snapshot came back on leaving
    Calibration later."""
    from core.measurement_target import (RUN_TYPE_CALIBRATION,
                                         RUN_TYPE_PROFILING)
    tab = app._tab_chart
    _save_defaults(app)
    _alpha_values(app)
    app._target_ctl.set_calibration_allowed(True)     # the Preference
    app._target_ctl.set_run_type(RUN_TYPE_CALIBRATION)
    _settle(qapp)
    assert tab._pre_cal_snapshot is not None, "the premise: on Calibration"
    _new_project(app, qapp)
    assert tab._pre_cal_snapshot is not None, "still a calibration chart"
    tab._apply_calibration_knobs(False)               # leaving Calibration
    assert _row(tab, "targen", "-f").get_raw_value() == SAVED[("targen", "-f")]
    assert RUN_TYPE_PROFILING  # imported for the reader: the type left to
