"""F1a's "nothing else changes" net (DESIGN.md §7, the owner's requirement of 2026-11-30).

A Profiling, Calibration or New run measurement must be byte for byte what it was. Each case
runs the same scenario twice, once with F1a switched out of the Measure tab (its one entry
point, ``ui.tabs.tab_measure._verify_mode``, made a no-op) and once with it, and compares what a
measurement is made from: the stored ``measure_settings`` (the file's bytes), the snapshot the
tab would store, and the chartread arguments of both modules. The scenario visits a
verification whose profile was built in M1 first, so the pre-selection has really happened on
the screen the next target opens on.

A verification whose profile records no mode ({}) is compared the same way: its store and its
command line are what they were before F1a.
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QSettings                        # noqa: E402
from PyQt6.QtWidgets import QApplication, QMessageBox     # noqa: E402

from core.argyll_runner import ArgyllRunner               # noqa: E402
from core.file_manager import FileManager, Project        # noqa: E402
from core.measurement_target import (RUN_TYPE_CALIBRATION,  # noqa: E402
                                     RUN_TYPE_PROFILING, RUN_TYPE_VERIFICATION)
from core.settings import AppSettings                     # noqa: E402
from workflow.check_colorimetry import fingerprint       # noqa: E402

INSTRUMENTS = ["X-Rite i1Pro 3", "X-Rite i1Pro 2", "X-Rite i1Pro 3 Plus", "X-Rite ColorMunki",
               "GretagMacbeth SpectroScan", "X-Rite CR30"]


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


def _scenario(tmp_path, instrument, target, *, mode_record=True, defaults=None):
    """Visit the verification, then *target*; what the next measurement is made from."""
    from ui.measurement_target_bar import MeasurementTargetController
    from ui.tabs.tab_measure import TabMeasure
    from workflow.measure_settings import snapshot
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    s.set("chartread_engine", "chromiq")
    for k, v in (defaults or {}).items():
        s.set(k, v)
    root = tmp_path / "ChromIQ"
    root.mkdir()
    s.set("custom_output_path", str(root))
    proj = Project.create(root / "P", "P")
    run = proj.current_run()
    run.ensure_dir()
    run.chart_ti2.write_text(_chart(instrument), encoding="utf-8")
    run.verifications_dir.mkdir(parents=True, exist_ok=True)
    run.verify_chart_ti2.write_text(_chart(instrument), encoding="utf-8")
    icc = run.profile_icc
    icc.write_bytes(b"ICC-profile-bytes")
    info = {"profile": icc.name, **fingerprint(icc)}
    if mode_record:
        info["measurement_mode"] = {"mode": "M1", "instrument": instrument}
    run.record_profile_build(info)
    proj.calibration.dir.mkdir(parents=True, exist_ok=True)
    fm = FileManager(s)
    fm.set_target_name("P")
    ctl = MeasurementTargetController(fm)
    ctl.set_calibration_allowed(True)
    ctl.set_profile_run(run.id)
    tab = TabMeasure(ArgyllRunner(s), s)
    tab.set_target_controller(ctl)
    # the verification first
    ctl.set_run_type(RUN_TYPE_VERIFICATION)
    tab.set_ti1_path(run.verify_chart_ti2)
    _pump()
    tab.load_target_settings()
    verification_args = (tab._collect_manual().extra_args, tab._collect_guided().extra_args)
    tab.save_target_settings()
    verification_store = (run.verifications_dir / "meta.json").read_bytes() \
        if (run.verifications_dir / "meta.json").is_file() else b""
    # then the target under test
    if target == "new run":
        ctl.set_run_type(RUN_TYPE_PROFILING)
        ctl.set_profile_run("")
    elif target == "calibration":
        ctl.set_run_type(RUN_TYPE_CALIBRATION)
    elif target == "verification":
        pass
    else:
        ctl.set_run_type(RUN_TYPE_PROFILING)
    _pump()
    if target != "verification":
        tab.set_ti1_path(run.chart_ti2)
        _pump()
    tab.load_target_settings()
    _pump()
    tab.save_target_settings()
    out = {
        "snapshot": snapshot(tab),
        "manual": tab._collect_manual().extra_args,
        "guided": tab._collect_guided().extra_args,
        "run_meta": run.meta_path.read_bytes() if run.meta_path.is_file() else b"",
        "cal_meta": (proj.calibration.dir / "meta.json").read_bytes()
        if (proj.calibration.dir / "meta.json").is_file() else b"",
    }
    if target == "verification":
        out["verification_store"] = verification_store
        out["verification_args"] = verification_args
    return out


def _without_f1a(monkeypatch):
    import ui.tabs.tab_measure as TM
    monkeypatch.setattr(TM, "_verify_mode", lambda tab, name, *a, default=False: default)


def _strip_times(d: dict) -> dict:
    """A meta.json carries time stamps (created, the build's "at") that are the same in both
    runs only by accident of the clock: every value that is a date and time is compared as
    "<time>"; everything else byte for byte."""
    import json
    import re
    stamp = re.compile(r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}")

    def clean(v):
        if isinstance(v, dict):
            return {k: clean(x) for k, x in v.items()}
        if isinstance(v, list):
            return [clean(x) for x in v]
        if isinstance(v, str) and stamp.match(v):
            return "<time>"
        return v
    out = {}
    for k, v in d.items():
        if isinstance(v, bytes) and v.startswith(b"{"):
            out[k] = json.dumps(clean(json.loads(v)), sort_keys=True)
        else:
            out[k] = v
    return out


@pytest.mark.parametrize("instrument", INSTRUMENTS)
@pytest.mark.parametrize("target", ["profiling", "calibration", "new run"])
@pytest.mark.parametrize("defaults", [{}, {"manual2_chartread_filter_enabled": True,
                                           "manual2_chartread_filter_value": "u"}],
                         ids=["factory", "saved-M2"])
def test_profiling_calibration_and_new_run_are_unchanged(qapp, tmp_path, monkeypatch,
                                                          instrument, target, defaults):
    (tmp_path / "off").mkdir()
    (tmp_path / "on").mkdir()
    with monkeypatch.context() as m:
        _without_f1a(m)
        before = _scenario(tmp_path / "off", instrument, target, defaults=defaults)
    after = _scenario(tmp_path / "on", instrument, target, defaults=defaults)
    assert _strip_times(after) == _strip_times(before)


@pytest.mark.parametrize("instrument", INSTRUMENTS[:3])
def test_a_verification_whose_profile_records_no_mode_is_unchanged(qapp, tmp_path, monkeypatch,
                                                                    instrument):
    (tmp_path / "off").mkdir()
    (tmp_path / "on").mkdir()
    with monkeypatch.context() as m:
        _without_f1a(m)
        before = _scenario(tmp_path / "off", instrument, "verification", mode_record=False)
    after = _scenario(tmp_path / "on", instrument, "verification", mode_record=False)
    assert _strip_times(after) == _strip_times(before)


def test_the_store_keeps_its_bytes_through_apply():
    """`measure_settings.apply` never puts the record on a control or calls it unknown."""
    from workflow.measure_settings import apply

    class Tab:
        _chartread_opts = []
        _m_chartread_opts = []

    assert apply(Tab(), {"profile_mode": {"profile": "M1", "set": "M1", "by": "app"}}) == []
