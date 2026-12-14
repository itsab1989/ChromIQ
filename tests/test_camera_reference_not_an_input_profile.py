"""A camera reference (4.3.107) is fitted on camera RGB scaled per channel,
so it reads only step 2's scaled values. It is never accepted where an
ordinary scanner or camera profile is expected: the scanner's printer path
refuses it (when picked, and again when a build starts), with
M-CAMPRINT-REF-NOT-INPUT; a normal scanner profile goes in exactly as
before; step 2 of the camera printer entry still takes the reference.

The sign is in the profile itself (`reference.ICC_MARK` in its copyright
tag, written by step 1), with the .camera.json record beside it as a second
sign; never the file name."""
from __future__ import annotations

import itertools
import json
import os
import subprocess
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QSettings                       # noqa: E402

from core.settings import AppSettings                    # noqa: E402
from ui.dialogs import scanner_colprof as sc             # noqa: E402
from workflow import measurement_messages as M           # noqa: E402
from workflow.camera_frame import support as frame       # noqa: E402
from workflow.camera_printer import reference as R       # noqa: E402
from workflow.camera_printer import support              # noqa: E402

TITLE = M.M_CAMPRINT_REF_NOT_INPUT.title


def _icc(folder: Path, name: str, copyright: str = "") -> Path:
    """A small real camera profile (colprof -as) from a synthetic reading."""
    from tests.argyll_env import argyll_tool
    folder.mkdir(parents=True, exist_ok=True)
    rows = []
    for k, (r, g, b) in enumerate(itertools.product((5, 30, 60, 90),
                                                    repeat=3), 1):
        rows.append(f"P{k:02d} {r * 0.9:.3f} {g * 0.95:.3f} {b * 0.8:.3f} "
                    f"{r:.3f} {g:.3f} {b:.3f}")
    (folder / f"{name}.ti3").write_text(
        "CTI3\n\nDESCRIPTOR \"t\"\nORIGINATOR \"t\"\nDEVICE_CLASS \"INPUT\"\n"
        "COLOR_REP \"XYZ_RGB\"\n\nNUMBER_OF_FIELDS 7\nBEGIN_DATA_FORMAT\n"
        "SAMPLE_ID XYZ_X XYZ_Y XYZ_Z RGB_R RGB_G RGB_B\nEND_DATA_FORMAT\n\n"
        f"NUMBER_OF_SETS {len(rows)}\nBEGIN_DATA\n" + "\n".join(rows)
        + "\nEND_DATA\n", encoding="utf-8")
    args = [argyll_tool("colprof"), "-v0", "-as", "-qm", "-ua"]
    if copyright:
        args += ["-C", copyright]
    r = subprocess.run(args + [name], cwd=folder, capture_output=True,
                       timeout=300)
    assert r.returncode == 0, r.stderr
    return folder / f"{name}.icc"


@pytest.fixture(scope="module")
def profiles(tmp_path_factory):
    root = tmp_path_factory.mktemp("refnotinput")
    return {"ref": _icc(root / "ref", "Proj camera reference", R.ICC_MARK),
            "scanner": _icc(root / "scan", "my-scanner")}


def test_the_mark_is_in_the_profile_and_read_back(profiles):
    assert R.ICC_MARK in R.icc_copyright(profiles["ref"])
    assert R.is_camera_reference_icc(profiles["ref"])
    assert R.ICC_MARK not in R.icc_copyright(profiles["scanner"])
    assert not R.is_camera_reference_icc(profiles["scanner"])
    assert not R.is_camera_reference_icc(None)
    assert R.icc_copyright(profiles["ref"].with_suffix(".ti3")) == ""


def test_the_record_beside_it_is_a_second_sign_and_the_name_is_none(
        profiles, tmp_path):
    import shutil
    plain = tmp_path / "camera" / "Proj camera reference.icc"
    plain.parent.mkdir()
    shutil.copy2(profiles["scanner"], plain)      # no mark inside
    assert not R.is_camera_reference_icc(plain)   # the name alone: no
    rec = tmp_path / "camera" / "Proj.camera.json"
    rec.write_text(json.dumps({"kind": "camera measurement"}), "utf-8")
    assert not R.is_camera_reference_icc(plain)
    rec.write_text(json.dumps({"kind": "camera reference",
                               "icc": plain.name}), "utf-8")
    assert R.is_camera_reference_icc(plain)


class _Runner:
    is_running = False

    def run(self, *a, **k):
        raise AssertionError("no Argyll in this test")


@pytest.fixture(params=[True, False], ids=["beta-on", "beta-off"])
def dlg(request, qapp, tmp_path):
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    support.set_enabled_for_this_process(request.param)
    frame.set_enabled_for_this_process(False)
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "t.ini"), QSettings.Format.IniFormat)
    d = ScannerProfileDialog(_Runner(), s)
    d._select_scenario(sc.SCENARIO_PRINTER)
    qapp.processEvents()
    yield d
    d.close()
    d.deleteLater()
    support.set_enabled_for_this_process(None)
    frame.set_enabled_for_this_process(None)


def test_the_scanner_printer_path_refuses_a_camera_reference(dlg, profiles):
    before = dlg._printer_scan_profile
    dlg._log.clear()
    dlg._use_scanner_profile(str(profiles["ref"]))
    assert dlg._printer_scan_profile == before
    assert dlg._printer_prof_field.text() != str(profiles["ref"])
    log = dlg._log.toPlainText()
    assert "⚠ " + TITLE in log and profiles["ref"].name in log


def test_a_normal_scanner_profile_goes_in_as_before(dlg, profiles):
    data = profiles["scanner"].read_bytes()
    dlg._log.clear()
    dlg._use_scanner_profile(str(profiles["scanner"]))
    assert dlg._printer_scan_profile == profiles["scanner"]
    assert dlg._printer_prof_field.text() == str(profiles["scanner"])
    assert TITLE not in dlg._log.toPlainText()
    assert profiles["scanner"].read_bytes() == data


def test_a_build_with_a_camera_reference_left_in_the_row_stops_first(
        dlg, profiles, tmp_path):
    chart = tmp_path / "chart"
    chart.mkdir()
    dlg._printer_scan_profile = profiles["ref"]    # e.g. restored settings
    dlg._log.clear()
    dlg._set_busy(True)
    try:
        dlg._execute_printer(chart / "Proj", 0.5)
    finally:
        dlg._set_busy(False)
    assert "⚠ " + TITLE in dlg._log.toPlainText()
    assert list(chart.iterdir()) == []


def test_step2_of_the_camera_printer_entry_takes_the_reference(
        qapp, tmp_path, profiles):
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    support.set_enabled_for_this_process(True)
    frame.set_enabled_for_this_process(False)
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "t.ini"), QSettings.Format.IniFormat)
    d = ScannerProfileDialog(_Runner(), s)
    try:
        d._select_scenario(sc.SCENARIO_CAMERA_PRINTER)
        qapp.processEvents()
        assert d._camera_printer_mode()
        d._log.clear()
        d._use_scanner_profile(str(profiles["ref"]))
        assert d._printer_scan_profile == profiles["ref"]
        assert TITLE not in d._log.toPlainText()
    finally:
        d.close()
        d.deleteLater()
        support.set_enabled_for_this_process(None)
        frame.set_enabled_for_this_process(None)


def test_step1_marks_only_a_balanced_reference():
    from ui.dialogs.scanin_camera_printer import CameraPrinterMixin

    class _W(CameraPrinterMixin):
        _camera_build = None

    class _P:
        copyright = ""
    w, p = _W(), _P()
    w._camera_build = {"mode": "reference", "rgb_gain": [1.5, 1.4, 2.6]}
    w._mark_camera_reference(p)
    assert p.copyright == R.ICC_MARK
    p.copyright = "(c) 2026 Me"
    w._mark_camera_reference(p)
    assert p.copyright == f"(c) 2026 Me ({R.ICC_MARK})"
    p.copyright = ""
    w._camera_build = {"mode": "reference", "rgb_gain": None}
    w._mark_camera_reference(p)
    assert p.copyright == ""
    w._camera_build = {"mode": "measure", "rgb_gain": [1, 1, 1]}
    w._mark_camera_reference(p)
    assert p.copyright == ""
