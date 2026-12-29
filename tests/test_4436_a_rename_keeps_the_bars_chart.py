"""4.3.136: after "Rename the existing project" every tab holds the files of
the run and Run type the BAR names.

It took the project's own current run, the last one: with the bar on run 1 or
on Calibration, Print Chart and Measure then held run 3's chart, so the wrong
sheet could be printed or measured (since 9b47243aa).
"""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest

PRJ, NEW = "Demo-Full-RGB", "Renamed-One"

#: (run, run type) -> the chart file of that target, below the project
TARGETS = {
    "run 1": ("run1", "profiling", "runs/run1/{p}.ti2"),
    "run 2": ("run2", "profiling", "runs/run2/{p}.ti2"),
    "run 3": ("run3", "profiling", "runs/run3/{p}.ti2"),
    "new run": ("", "profiling", None),
    "calibration": ("run2", "calibration", "cal/{p}-cal.ti2"),
    "verification": ("run2", "verification", "runs/run2/verifications/{p}-verify.ti2"),
    "verification without a chart": ("run1", "verification", None),
    "run without a chart": ("run2", "profiling", None),
    "chart without pages": ("run2", "profiling", "runs/run2/{p}.ti2"),
}


@pytest.fixture
def open_project(qapp, tmp_path, demo_projects_root, monkeypatch):
    from core.settings import AppSettings
    from ui.main_window import MainWindow
    out = tmp_path / "out"
    shutil.copytree(demo_projects_root / PRJ, out / PRJ)
    s = AppSettings()
    for k, v in {"custom_output_path": str(out), "session_project": "",
                 "restore_last_session": False, "calibration_mode": True,
                 "auto_update_preview": False}.items():
        s.set(k, v)
    made = []

    def go(target, mode="manual", engine=True):
        run, kind, chart = TARGETS[target]
        r2 = out / PRJ / "runs/run2"
        if target in ("run without a chart", "chart without pages"):
            for f in list(r2.glob(f"{PRJ}*")):
                if f.suffix == ".tif" or target == "run without a chart":
                    f.unlink()
        if target == "verification":
            v = r2 / "verifications"
            v.mkdir(exist_ok=True)
            for f in (out / PRJ / "runs/run1").glob(f"{PRJ}*"):
                if f.suffix in (".ti1", ".ti2", ".tif"):
                    shutil.copy(f, v / f.name.replace(PRJ, PRJ + "-verify"))
        w = MainWindow(s)
        made.append(w)
        qapp.processEvents()
        w._target_ctl.set_calibration_allowed(True)
        tc = w._tab_chart
        tc.set_calibration_mode(True)
        w._file_mgr.set_target_name(PRJ)
        tc._last_target_name = PRJ
        w._target_ctl.changed.emit()
        w._target_ctl.set_profile_run("run3")
        # (a real selection each time, through another one)
        w._target_ctl.set_profile_run("run1")
        w._target_ctl.set_run_type(kind)
        w._target_ctl.set_profile_run(run)
        for f in (tc._target_name_edit, tc._manual_target_name_edit):
            f.setText(PRJ)
        tc._switch_mode(mode)
        tc._manual_engine_check.setChecked(engine)
        qapp.processEvents()
        return w, out / PRJ
    yield go
    for w in made:
        w.close()


def rename(w, monkeypatch, root, name=NEW):
    from ui.tabs import tab_chart as T

    class Chooser:
        def __init__(self, *_a, **_k):
            pass

        def exec(self):
            return 1

        def result_action(self):
            return T.TargetChangeAction.RENAME
    monkeypatch.setattr(T, "TargetChangeDialog", Chooser)
    assert w._tab_chart._handle_target_rename(name)
    return root.parent / name


def held(w):
    """Every file every tab holds."""
    c, p, m, b, r = (w._tab_chart, w._tab_print, w._tab_measure,
                     w._tab_profile, w._tab_check)
    return {
        "preview": [str(x) for x in c._preview._rotation_paths],
        "margins": [str(x) for x in c._margin_tiffs or []],
        "margins of": str(c._margin_ti2),
        "on screen": bool(c._layout_info_panel._actual),
        "chart shown": str(c._shown_chart_ti2),
        "patch set": str(c._current_ti1_path),
        "patch set to lay out again": str(c._preset_ti1_path),
        "settings": str(getattr(c._settings_store, "dir", None)),
        "print": [str(x) for x in p._tiff_pages],
        "measure": str(m._ti1_path),
        "build": str(b._ti3_path),
        "profile": str(b._icc_path),
        "build says": b._file_lbl.text(),
        "check": str(r._ti3_path),
        "check says": r._ti3_edit.text(),
        "checked profile": str(r._icc_path),
        "checked profile says": r._icc_edit.text(),
        "calibration": str(b._cal_ti3_path),
    }


def renamed(value, root, now):
    if isinstance(value, list):
        return [renamed(v, root, now) for v in value]
    if isinstance(value, str):
        return value.replace(str(root), str(now)).replace(PRJ, NEW)
    return value


@pytest.mark.parametrize("mode, engine", [("manual", True), ("manual", False),
                                          ("guided", True)])
@pytest.mark.parametrize("target", TARGETS)
def test_every_tab_holds_the_same_files_under_their_new_names(
        open_project, qapp, monkeypatch, target, mode, engine):
    w, root = open_project(target, mode, engine)
    bar = (w._target_ctl.target.profile_run, w._target_ctl.target.run_type)
    before = held(w)
    chart = TARGETS[target][2]
    want = str(root / chart.format(p=PRJ)) if chart else "None"
    assert before["measure"] == want, "test setup: the bar's own chart"
    now = rename(w, monkeypatch, root)
    qapp.processEvents()
    after = held(w)
    wrong = {k: (after[k], renamed(v, root, now)) for k, v in before.items()
             if after[k] != renamed(v, root, now)}
    assert not wrong, "\n".join(f"{k}: {str(a).replace(str(root.parent), '')} "
                                f"instead of {str(b).replace(str(root.parent), '')}"
                                for k, (a, b) in wrong.items())
    assert (w._target_ctl.target.profile_run,
            w._target_ctl.target.run_type) == bar
    assert not root.exists(), sorted(root.rglob("*"))
    for path in [*after["preview"], *after["print"]]:
        assert Path(path).is_file()


def test_a_change_not_applied_yet_survives_the_rename(open_project, qapp,
                                                      monkeypatch):
    """Lost on a change of run and Close Project only (per_target_settings
    §2.2)."""
    w, root = open_project("run 1")
    c = w._tab_chart
    row = next(x for x in c.per_target_widgets()["targen"] if x.flag == "-f")
    row.set_value(321)
    was = row.get_value()
    rename(w, monkeypatch, root)
    qapp.processEvents()
    assert row.get_value() == was
    assert w._tab_measure._ti1_path.parent.name == "run1"


def test_after_the_rename_the_bar_still_brings_each_runs_own_chart(
        open_project, qapp, monkeypatch):
    w, root = open_project("run 1")
    now = rename(w, monkeypatch, root)
    for run in ("run3", "run2", "run1"):
        w._target_ctl.set_profile_run(run)
        qapp.processEvents()
        got = held(w)
        assert got["measure"] == str(now / f"runs/{run}/{NEW}.ti2")
        assert {Path(x).parent for x in got["print"] + got["margins"]} == {
            now / "runs" / run}
    assert not root.exists()
