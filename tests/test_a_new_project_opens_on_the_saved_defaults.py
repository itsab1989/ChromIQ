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
    Calibration later. A new project now starts on Profiling (NP-1)."""
    from core.measurement_target import RUN_TYPE_CALIBRATION
    tab = app._tab_chart
    _save_defaults(app)
    _alpha_values(app)
    app._target_ctl.set_calibration_allowed(True)     # the Preference
    app._target_ctl.set_run_type(RUN_TYPE_CALIBRATION)
    _settle(qapp)
    assert tab._pre_cal_snapshot is not None, "the premise: on Calibration"
    _new_project(app, qapp)
    assert not app._target_ctl.target.is_calibration()
    assert tab._pre_cal_snapshot is None
    assert _shown(tab) == SAVED


# ---- the coordinator's four faults (2026-12-13) ----------------------------

def _tree(root):
    """Every file under *root* with its bytes, to prove nothing was written."""
    return {str(p.relative_to(root)): p.read_bytes()
            for p in sorted(root.rglob("*")) if p.is_file()}


def _everything_writes(app, qapp):
    """Every write event a person can cause after the switch: an edit, each
    tab entered and left, a pulldown opened, a target change, quitting."""
    tab = app._tab_chart
    _row(tab, "targen", "-f").set_value(555)
    for i in range(app._tabs.count()):
        app._tabs.setCurrentIndex(i)
        _settle(qapp)
    app._tabs.setCurrentIndex(0)
    _settle(qapp)
    app._save_settings_of_visible_tab()
    app._target_ctl.about_to_change_target.emit()
    app._target_ctl.changed.emit()
    _settle(qapp)
    for t in (app._tab_chart, app._tab_measure, app._tab_print,
              app._tab_profile):
        t.save_target_settings()
    app._save_settings_of_tab_left()


def test_1_the_bar_follows_the_new_project(app, qapp):
    _save_defaults(app)
    _alpha_values(app)
    _new_project(app, qapp)
    t = app._target_ctl.target
    assert t.profile_run == "" and not t.is_calibration() \
        and not t.is_verification(), f"the bar kept {t}"
    combo = app._target_bar._run_combo
    items = [combo.itemText(i) for i in range(combo.count())]
    assert not any("Run 1" in x for x in items), items
    where = app._target_ctl.location_being_edited()
    assert "Bravo/runs/run1" in where and "Alpha" not in where, where
    assert _shown(app._tab_chart) == SAVED


def test_1_nothing_is_written_to_the_old_location_afterwards(app, qapp):
    _save_defaults(app)
    _alpha_values(app)
    _new_project(app, qapp)
    before = _tree(app.work / "Alpha")
    _everything_writes(app, qapp)
    assert _tree(app.work / "Alpha") == before
    assert not (app.work / "Bravo").exists(), "nothing builds Bravo yet"


def test_2_a_project_named_by_a_build_takes_the_store_with_it(app, qapp):
    """Generate with a newly typed name names the project inside the build
    (`self._file_mgr.set_target_name(name)`), with no `changed` of the bar:
    Create Chart's store must follow at once, and nothing written afterwards
    may reach the project left."""
    tab = app._tab_chart
    _alpha_values(app)
    tab.save_target_settings()
    assert tab._settings_store is not None, "the premise: Alpha's store held"
    before = _tree(app.work / "Alpha")
    app._file_mgr.set_target_name("Delta")             # as the build does
    assert tab._settings_store is None
    _everything_writes(app, qapp)
    assert _tree(app.work / "Alpha") == before


def test_3_after_close_project_the_next_project_starts_on_the_defaults(
        app, qapp):
    tab = app._tab_chart
    _save_defaults(app)
    _alpha_values(app)
    _row(tab, "targen", "-f").set_value(334)            # not written yet
    app.close_current_project()                         # writes, then resets
    _settle(qapp)
    assert _shown(tab) == SAVED
    assert _alpha_stored(app) == {**ALPHA, ("targen", "-f"): 334}, (
        "the closed project keeps its own, the last edit included")
    from PyQt6.QtTest import QTest
    edit = tab._manual_target_name_edit
    QTest.keyClicks(edit, "Echo")
    edit.editingFinished.emit()
    _settle(qapp)
    assert _shown(tab) == SAVED


def test_3_without_saved_defaults_close_leaves_the_factory(app, qapp):
    tab = app._tab_chart
    _alpha_values(app)
    app.close_current_project()
    _settle(qapp)
    assert _shown(tab) == _factory(tab)


def _other_value(w):
    """Another value a person could choose, or None."""
    if hasattr(w, "setChecked"):
        return not w.isChecked()
    if w.count() < 2:
        return None
    return w.itemData((w.currentIndex() + 1) % w.count())


def _value(w):
    return w.isChecked() if hasattr(w, "setChecked") else w.currentData()


def _put(w, v):
    if hasattr(w, "setChecked"):
        w.setChecked(v)
    else:
        w.setCurrentIndex(w.findData(v))


@pytest.mark.parametrize("saved_in", ["guided", "manual"])
def test_4_every_measure_pair_comes_back_as_saved_in_both_modules(
        app, qapp, saved_in):
    """Every pair of `_LINKED_PAIRS` that Save as Defaults keeps (resume is
    not a saved default); the Auto bidir box is unticked first so the bidir
    mode combo is the person's."""
    m = app._tab_measure
    m._switch_mode(saved_in)
    for cb in (m._bidir_auto_cb, m._m_bidir_auto_cb):
        cb.setChecked(False)
    tried = []
    for g_name, m_name in m._LINKED_PAIRS:
        if g_name == "_resume_cb":
            continue
        g, mm = getattr(m, g_name), getattr(m, m_name)
        shown = g if saved_in == "guided" else mm
        want = _other_value(shown)
        if want is None:
            continue
        _put(shown, want)
        if _value(shown) != want:
            continue                   # this chart locks it (CR30 -p)
        m._on_save_defaults()
        _put(shown, _other_value(shown))  # the screen moves on
        m._restore_defaults()
        tried.append(g_name)
        assert _value(g) == want and _value(mm) == want, (
            f"{g_name}/{m_name} saved {want!r} in {saved_in} came back "
            f"{_value(g)!r}/{_value(mm)!r}")
    assert {"_pbp_cb", "_bidir_combo", "_g_overlay_mode",
            "_g_aim_help"} <= set(tried), tried


def test_4_a_measure_chartread_row_comes_back_as_saved_in_both_modules(
        app, qapp):
    m = app._tab_measure
    m._switch_mode("guided")
    g = next(o for o in m._chartread_opts if o.key == "tolerance")
    mm = next(o for o in m._m_chartread_opts if o.key == "tolerance")
    g.widget.setValue(1.3)
    m._on_save_defaults()
    g.widget.setValue(0.4)
    m._restore_defaults()
    assert g.widget.value() == pytest.approx(1.3)
    assert mm.widget.value() == pytest.approx(1.3)


@pytest.mark.parametrize("saved_in", ["guided", "manual"])
def test_4_a_build_profile_header_pair_comes_back_as_saved(app, qapp,
                                                           saved_in):
    p = app._tab_profile
    # the OTHER module's older default, which used to win
    other = "manual2_colprof_mfr" if saved_in == "guided" else "colprof_mfr"
    app._settings.set(other, "Old maker")
    app._settings.set(other.replace("mfr", "mfr_enabled"), True)
    p._switch_mode(saved_in)
    edit = p._mfr_edit if saved_in == "guided" else p._m_mfr_edit
    check = p._mfr_check if saved_in == "guided" else p._m_mfr_check
    check.setChecked(True)
    edit.setText("New maker")
    p._on_save_defaults()
    edit.setText("typed later")
    p.open_on_saved_defaults()
    assert p._mfr_edit.text() == p._m_mfr_edit.text() == "New maker"


def test_5_a_new_run_seed_folder_never_follows_a_build_into_another_project(
        app, qapp):
    """Review finding: on "New run" there is no store but a seed folder in
    the project left; a build naming a new project must let go of it too."""
    tab = app._tab_chart
    _alpha_values(app)
    app._target_ctl.set_profile_run("")                 # New run
    _settle(qapp)
    tab.save_target_settings()
    assert tab._new_run_seed_dir is not None, "the premise: a seed folder"
    before = _tree(app.work / "Alpha")
    tab._layout_owned_by_build = True                   # as a build does
    app._file_mgr.set_target_name("Delta")
    tab._layout_owned_by_build = False
    assert tab._new_run_seed_dir is None
    _everything_writes(app, qapp)
    assert _tree(app.work / "Alpha") == before


def test_5_a_build_that_puts_the_old_project_back_gets_its_store_back(
        app, qapp):
    """Review finding: `restore_target` after a "No" (preset route) left the
    tab with no store, although the app is back where it was."""
    tab = app._tab_chart
    _alpha_values(app)
    tab.save_target_settings()
    store = tab._settings_store
    snap = app._file_mgr.target_snapshot()
    tab._layout_owned_by_build = True
    app._file_mgr.set_target_name("Delta")
    assert tab._settings_store is None
    app._file_mgr.restore_target(snap)
    tab._layout_owned_by_build = False
    assert tab._settings_store is store


def test_5_outside_a_build_the_project_left_is_written_first(app, qapp):
    """§2.1 for a route that opens another project without writing first
    (an import's `open_project_at`): the screen is still the project
    left's, so it is written there before the store is let go of."""
    tab = app._tab_chart
    _alpha_values(app)
    tab.save_target_settings()
    _row(tab, "targen", "-f").set_value(336)            # not written yet
    other = Project.create(app.work / "Golf", "Golf")
    other.current_run().ensure_dir()
    app._file_mgr.open_project_at(app.work / "Golf")
    assert _alpha_stored(app)[("targen", "-f")] == 336
