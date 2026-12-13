"""The camera reference is fitted on its reading with each channel evened out
on the paper white, and step 2 applies the same gains (4.3.107, the accuracy
gap: ~/Desktop/ChromIQ-work/2026-12-13_camera_printer_build/accgap/).

Also: step 2's scanin read writes a diagnostic image when asked, and a plain
white sheet that scanin cannot read is logged as information, not as a
warning."""
from __future__ import annotations

import logging
from pathlib import Path

import pytest

from workflow.camera_printer import values as V

TI3 = """CTI3

DESCRIPTOR "Argyll Calibration Target chart information 3"
ORIGINATOR "Argyll target"
DEVICE_CLASS "INPUT"
COLOR_REP "XYZ_RGB"

NUMBER_OF_FIELDS 10
BEGIN_DATA_FORMAT
SAMPLE_ID XYZ_X XYZ_Y XYZ_Z RGB_R RGB_G RGB_B STDEV_R STDEV_G STDEV_B
END_DATA_FORMAT

NUMBER_OF_SETS 4
BEGIN_DATA
A01 84.0 87.0 71.0 55.0 62.0 34.0 0.2 0.2 0.1
A02 84.1 87.2 71.2 55.2 62.2 34.2 0.2 0.2 0.1
A03 20.0 21.0 18.0 13.0 15.0 8.0 0.1 0.1 0.1
A04 3.0 3.1 4.0 2.0 2.5 1.9 0.05 0.05 0.05
END_DATA
"""


def test_the_gain_puts_the_paper_white_at_the_balance_level():
    g = V.balance_gain([[55, 62, 34], [55.2, 62.2, 34.2], [13, 15, 8]],
                       [[84, 87, 71], [84.1, 87.2, 71.2], [20, 21, 18]])
    assert g == pytest.approx((85 / 55.1, 85 / 62.1, 85 / 34.1))


@pytest.mark.parametrize("rgb,xyz", [
    ([], []),
    ([[50, 0.2, 30]], [[80, 85, 70]]),             # a channel at zero
    ([[50, 60, 30]], [[80, 85, 70], [1, 1, 1]]),   # rows do not pair
])
def test_nothing_to_balance_on_is_none(rgb, xyz):
    assert V.balance_gain(rgb, xyz) is None


def test_the_reference_ti3_is_rewritten_with_its_gains(tmp_path):
    p = tmp_path / "ref.ti3"
    p.write_text(TI3, encoding="utf-8")
    g = V.balance_reference_ti3(p)
    assert g == pytest.approx((85 / 55.1, 85 / 62.1, 85 / 34.1))
    rows = V.read_ti3_columns(p, ("RGB_R", "RGB_G", "RGB_B",
                                  "STDEV_R", "XYZ_Y"))
    assert rows["A3"][:3] == pytest.approx((13 * g[0], 15 * g[1], 8 * g[2]),
                                            rel=1e-5)
    assert rows["A3"][3] == pytest.approx(0.1 * g[0], rel=1e-5)
    assert rows["A3"][4] == 21.0                  # XYZ untouched
    # the gains travel with the file, readable by step 2
    assert V.reference_gain({}, p) == pytest.approx(g, rel=1e-5)
    text = p.read_text(encoding="utf-8")
    assert f'KEYWORD "{V.RGB_GAIN}"' in text


def test_the_balanced_reference_ti3_is_one_colprof_reads(tmp_path):
    import subprocess

    from tests.argyll_env import argyll_tool
    p = tmp_path / "ref.ti3"
    rows = []
    import itertools
    k = 0
    for r, g, b in itertools.product((5, 30, 60), repeat=3):
        k += 1
        rows.append(f"P{k:02d} {r * 1.3:.3f} {g * 1.4:.3f} {b * 1.2:.3f} "
                    f"{r:.3f} {g:.3f} {b * 0.5:.3f} 0.1 0.1 0.1")
    # the paper white, brightest in Y and in every channel
    k += 1
    rows.append(f"P{k:02d} 84.0 87.0 71.0 62.000 62.000 30.000 0.1 0.1 0.1")
    data = TI3.split("BEGIN_DATA\n")[0].replace("NUMBER_OF_SETS 4",
                                                f"NUMBER_OF_SETS {k}")
    p.write_text(data + "BEGIN_DATA\n" + "\n".join(rows) + "\nEND_DATA\n",
                 encoding="utf-8")
    assert V.balance_reference_ti3(p) is not None
    r = subprocess.run([argyll_tool("colprof"), "-v0", "-as", "-qm", "-ua",
                        "ref"], cwd=tmp_path, capture_output=True,
                       timeout=300)
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "ref.icc").stat().st_size > 1000


def test_step2_takes_the_record_first_then_the_ti3_then_none(tmp_path):
    p = tmp_path / "ref.ti3"
    p.write_text(TI3, encoding="utf-8")
    assert V.reference_gain({"rgb_gain": [2, 3, 4]}, p) == (2.0, 3.0, 4.0)
    assert V.reference_gain(None, p) == (1.0, 1.0, 1.0)   # not balanced
    assert V.reference_gain({}, None) == (1.0, 1.0, 1.0)
    assert V.reference_gain({"rgb_gain": [2, 0, 4]}, None) == (1.0, 1.0, 1.0)


def test_the_values_pass_writes_a_diagnostic_image_when_asked():
    from workflow.scanin_runner import scanin_values_args
    args = scanin_values_args(Path("a.tif"), Path("c.cht"), "v.val",
                              diag=Path("/x/a-diag.tif"))
    assert "-dipon" in args and args[-1] == "/x/a-diag.tif"
    assert args[args.index("-O") + 1] == "v.val"
    plain = scanin_values_args(Path("a.tif"), Path("c.cht"), "v.val")
    assert "-dipon" not in plain and plain[-1] == "c.cht"


def test_a_sheet_scanin_cannot_read_is_information_not_a_warning(
        tmp_path, caplog):
    from workflow.scan_device_values import measure_scan_device_values
    with caplog.at_level(logging.INFO):
        assert measure_scan_device_values(
            tmp_path / "no-scanin", tmp_path / "s.tif", tmp_path / "c.cht",
            tmp_path / "w", expect_failure=True) is None
    rec = [r for r in caplog.records if "did not produce" in r.getMessage()]
    assert rec and all(r.levelno == logging.INFO for r in rec)
    caplog.clear()
    with caplog.at_level(logging.INFO):
        measure_scan_device_values(
            tmp_path / "no-scanin", tmp_path / "s.tif", tmp_path / "c.cht",
            tmp_path / "w")
    rec = [r for r in caplog.records if "did not produce" in r.getMessage()]
    assert rec and all(r.levelno == logging.WARNING for r in rec)


def test_the_window_reads_the_sheet_with_expect_failure():
    import inspect

    from ui.dialogs import scanin_dialog
    src = inspect.getsource(scanin_dialog.read_white_sheet)
    assert "expect_failure=True" in src and "sample_sheet" in src
    fix = inspect.getsource(scanin_dialog.ScannerProfileDialog
                            ._correct_fall_off)
    assert "read_white_sheet(" in fix


def test_a_channel_is_never_lifted_past_what_colprof_takes():
    # a patch brighter than the paper white in blue (a brightener)
    g = V.balance_gain([[50, 60, 30], [10, 10, 40]],
                       [[80, 85, 70], [20, 20, 30]])
    assert g[2] == pytest.approx(V.BALANCE_MAX / 40)
    assert 40 * g[2] <= 100


def test_a_row_that_does_not_parse_leaves_the_file_as_it_was(tmp_path):
    p = tmp_path / "ref.ti3"
    bad = TI3.replace("A04 3.0 3.1 4.0 2.0 2.5 1.9", "A04 3.0 3.1 4.0 x 2.5 1.9")
    p.write_text(bad, encoding="utf-8")
    assert V.balance_reference_ti3(p) is None
    assert p.read_text(encoding="utf-8") == bad


def test_a_nan_is_nothing_to_balance_on():
    nan = float("nan")
    assert V.balance_gain([[50, 60, 30], [10, 10, 10]],
                          [[80, nan, 70], [20, 20, 30]]) is None


def test_the_dcp_gets_the_reading_as_the_camera_gave_it(tmp_path):
    """A DCP fits the camera's own RGB, so a balanced camera reference hands
    it an unbalanced copy (the review of 4.3.107)."""
    from ui.dialogs.scanin_camera_printer import CameraPrinterMixin

    class _W(CameraPrinterMixin):
        _camera_build = None
    w = _W()
    p = tmp_path / "ref.ti3"
    p.write_text(TI3, encoding="utf-8")
    w._camera_build = {"mode": "reference"}
    w._balance_camera_reference(p)
    assert w._camera_build["rgb_gain"]
    raw = w._unbalanced_reference_ti3(p)
    try:
        assert raw.read_text(encoding="utf-8") == TI3
    finally:
        import shutil
        shutil.rmtree(raw.parent)
    w._camera_build = {"mode": "measure"}
    assert w._unbalanced_reference_ti3(p) is None
    import inspect

    from ui.dialogs import scanin_dialog
    src = inspect.getsource(scanin_dialog.ScannerProfileDialog._build_profile)
    assert "self._dcp_fit_job(raw or combined" in src
