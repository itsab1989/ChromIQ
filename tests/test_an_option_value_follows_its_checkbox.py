"""A Measure option's value box is usable only while its checkbox is ticked.

Knut, 2026-12-01 (photo of the Measure tab, run3 of a project, preset "none"):
on entering the tab, "Spectral filter type (-F)" had its box OFF and the list
beside it ("M1: D50 daylight (with UV)") enabled and clickable; ticking and
unticking the box locked it again.

The cause: `TabMeasure._apply_cr30_dead_options`, which runs on every chart
load (`set_ti1_path`) and after every per-target settings load, put the CR30's
four dead options back for any other instrument with ``setEnabled(True)`` on
the value box as well as the checkbox, whatever the checkbox said. The same
held for the patch consistency tolerance (-T) spin box. A second way in: the
Guided and Manual twins mirror each other's ticks with signals blocked, so a
tick changed in one module left the other module's value box as it was.

The rule now, on every path: the value box is enabled exactly when its
checkbox is enabled AND ticked (`_ChartreadOption.sync_widget_enabled`).
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QSettings                        # noqa: E402
from PyQt6.QtWidgets import QApplication, QMessageBox     # noqa: E402

from core.argyll_runner import ArgyllRunner               # noqa: E402
from core.file_manager import FileManager, Project        # noqa: E402
from core.measurement_target import RUN_TYPE_PROFILING    # noqa: E402
from core.settings import AppSettings                     # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def no_windows(monkeypatch):
    monkeypatch.setattr(QMessageBox, "exec", lambda self: 0)


def _chart(instrument):
    return (f'CTI2\nKEYWORD "TARGET_INSTRUMENT"\nTARGET_INSTRUMENT "{instrument}"\n'
            "NUMBER_OF_FIELDS 4\nBEGIN_DATA_FORMAT\nSAMPLE_ID SAMPLE_LOC RGB_R RGB_G\n"
            "END_DATA_FORMAT\nNUMBER_OF_SETS 0\nBEGIN_DATA\nEND_DATA\n")


def _pump(n=4):
    for _ in range(n):
        QApplication.processEvents()


def _wrong_rows(tab):
    """Every option row whose value box disagrees with its checkbox."""
    bad = []
    for module, opts in (("guided", tab._chartread_opts),
                         ("manual", tab._m_chartread_opts)):
        for o in opts:
            if o.widget is None or o.checkbox is None:
                continue
            want = o.checkbox.isEnabled() and o.checkbox.isChecked()
            if o.widget.isEnabled() != want:
                bad.append((module, o.key, o.checkbox.isChecked(),
                            o.widget.isEnabled()))
    return bad


@pytest.fixture
def run3(qapp, tmp_path):
    """Knut's case: run3 of a project, an i1Pro 2 chart, no preset."""
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    s.set("chartread_engine", "chromiq")
    root = tmp_path / "ChromIQ"
    root.mkdir()
    s.set("custom_output_path", str(root))
    proj = Project.create(root / "P", "P")
    for _ in range(2):
        proj.new_run()
    run = proj.current_run()
    assert run.id == "run3"
    run.ensure_dir()
    run.chart_ti2.write_text(_chart("X-Rite i1Pro 2"), encoding="utf-8")
    fm = FileManager(s)
    fm.set_target_name("P")
    from ui.measurement_target_bar import MeasurementTargetController
    ctl = MeasurementTargetController(fm)
    ctl.set_profile_run(run.id)
    ctl.set_run_type(RUN_TYPE_PROFILING)
    from ui.tabs.tab_measure import TabMeasure
    tab = TabMeasure(ArgyllRunner(s), s)
    tab.set_target_controller(ctl)
    return tab, run, s


def _enter(tab, run):
    tab.set_ti1_path(run.chart_ti2)
    _pump()
    tab.load_target_settings()
    _pump()


def test_entering_the_measure_tab_leaves_an_unticked_filter_list_locked(run3):
    tab, run, _s = run3
    _enter(tab, run)
    (f,) = [o for o in tab._m_chartread_opts if o.key == "filter"]
    assert not f.checkbox.isChecked()
    assert not f.widget.isEnabled(), (
        "the Spectral filter list is clickable while its checkbox is off")
    assert _wrong_rows(tab) == []


def test_a_saved_record_with_the_filter_off_leaves_it_locked(run3):
    tab, run, s = run3
    _enter(tab, run)
    tab.save_target_settings()
    _enter(tab, run)
    assert _wrong_rows(tab) == []


def test_unticked_tolerance_keeps_its_spin_box_locked(run3):
    tab, run, s = run3
    s.set("manual2_chartread_tolerance_enabled", False)
    s.set("measure_tolerance_enabled", False)
    _enter(tab, run)
    for opts in (tab._chartread_opts, tab._m_chartread_opts):
        (t,) = [o for o in opts if o.key == "tolerance"]
        if not t.checkbox.isChecked():
            assert not t.widget.isEnabled()
    assert _wrong_rows(tab) == []


def test_a_tick_in_one_module_moves_the_twins_value_box_too(run3):
    tab, run, _s = run3
    _enter(tab, run)
    # -T is the one row both modules have (GUIDED_CHARTREAD_KEYS)
    (m,) = [o for o in tab._m_chartread_opts if o.key == "tolerance"]
    (g,) = [o for o in tab._chartread_opts if o.key == "tolerance"]
    for first, twin in ((m, g), (g, m)):
        first.checkbox.setChecked(False)
        assert not twin.checkbox.isChecked()
        assert not first.widget.isEnabled() and not twin.widget.isEnabled()
        first.checkbox.setChecked(True)
        assert twin.checkbox.isChecked()
        assert first.widget.isEnabled() and twin.widget.isEnabled()
        assert _wrong_rows(tab) == []


def test_from_a_cr30_chart_back_to_an_i1pro_chart(run3):
    tab, run, _s = run3
    _enter(tab, run)
    other = run.dir / "cr30.ti2"
    other.write_text(_chart("X-Rite CR30"), encoding="utf-8")
    tab.set_ti1_path(other)
    _pump()
    assert _wrong_rows(tab) == []
    _enter(tab, run)
    assert _wrong_rows(tab) == []
