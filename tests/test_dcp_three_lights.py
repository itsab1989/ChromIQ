# SPDX-License-Identifier: AGPL-3.0-or-later
"""The DCP Beta's optional third light (#223, Basti 2026-12-11): DNG 1.6's
CalibrationIlluminant3 / ColorMatrix3 / ForwardMatrix3 / ProfileHueSatMapData3.

What the DNG 1.6.0.0 specification requires of a three-light profile (chapter
6, "Requirements for three calibrations"): lights 1 and 2 present, ColorMatrix3
present, all three ForwardMatrix and HueSatMap tags or none, three distinct
white points. It recommends standard lights for 1 and 2, because readers older
than DNG 1.6 use only those two. Checked by hand on 2026-12-11: Camera Raw in
Photoshop (Beta) 28.2 uses the third light, RawTherapee 5.13 and DCamProf read
the file and use lights 1 and 2 only. So the extra tags are written only when a
third light is given."""
from __future__ import annotations

import os
import shutil
import struct
import subprocess
from pathlib import Path

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication  # noqa: E402

from workflow import dcp_profile as dp  # noqa: E402
from workflow import dcp_texts  # noqa: E402

from tests.test_dcp_camera_profile_beta import (  # noqa: E402
    _FakeSettings, _camera, _write_ti3)
from tests.test_dcp_two_lights_and_table import _nonlinear, _one_light  # noqa: E402

THIRD_TAGS = {dp.TAG_CALIBRATION_ILLUMINANT_3, dp.TAG_COLOR_MATRIX_3,
              dp.TAG_FORWARD_MATRIX_3, dp.TAG_HUE_SAT_MAP_DATA_3}


def _tag_numbers(path: Path) -> "list[int]":
    """Every tag number in the DCP's one IFD, straight from the bytes."""
    b = Path(path).read_bytes()
    (off,) = struct.unpack_from("<I", b, 4)
    (n,) = struct.unpack_from("<H", b, off)
    return [struct.unpack_from("<H", b, off + 2 + 12 * k)[0] for k in range(n)]


def _three(tmp, table=dp.TABLE_NONE, lights=("D50", "D65", "A"), data=_camera):
    """This photo in lights[0], the second in lights[1], the third in lights[2]."""
    second = tmp / "second.dcp"
    dp.build(_write_ti3(tmp / "second.ti3", *data(lights[1])), second,
             "Canon EOS 5D", "second", lights[1], table=table)
    third = tmp / "third.dcp"
    dp.build(_write_ti3(tmp / "third.ti3", *data(lights[2])), third,
             "Canon EOS 5D", "third", lights[2], table=table)
    out = tmp / "three.dcp"
    fits = dp.build(_write_ti3(tmp / "now.ti3", *data(lights[0])), out,
                    "Canon EOS 5D", "three", lights[0], table=table,
                    second=second, third=third)
    return out, fits


# ---------------------------------------------------------------- the file

def test_three_lights_warmest_and_coolest_first_the_middle_third(tmp_path):
    out, fits = _three(tmp_path)
    assert [f.light for f in fits] == ["D50", "D65", "A"]       # build order
    tags = dp.read_dcp(out)
    assert tags[dp.TAG_CALIBRATION_ILLUMINANT_1] == 17          # A
    assert tags[dp.TAG_CALIBRATION_ILLUMINANT_2] == 21          # D65
    assert tags[dp.TAG_CALIBRATION_ILLUMINANT_3] == 23          # D50
    for t in (dp.TAG_COLOR_MATRIX_3, dp.TAG_FORWARD_MATRIX_3):
        assert np.asarray(tags[t]).shape == (3, 3)
    # every matrix belongs to its own light
    for cm_tag, light in ((dp.TAG_COLOR_MATRIX_1, "A"), (dp.TAG_COLOR_MATRIX_2, "D65"),
                          (dp.TAG_COLOR_MATRIX_3, "D50")):
        cam = tags[cm_tag] @ dp.xy_to_xyz(dp.LIGHTS[light][1])
        want = dp.fit(*_camera(light), light).color_matrix @ dp.xy_to_xyz(
            dp.LIGHTS[light][1])
        assert np.allclose(cam, want, atol=2e-4), light
    # the DNG rule for every forward matrix: camera white goes to D50
    for fm_tag in (dp.TAG_FORWARD_MATRIX_1, dp.TAG_FORWARD_MATRIX_2,
                   dp.TAG_FORWARD_MATRIX_3):
        assert np.allclose(tags[fm_tag] @ np.ones(3), dp.D50, atol=3e-4)
    # tags sorted, as TIFF requires
    nums = _tag_numbers(out)
    assert nums == sorted(nums) and THIRD_TAGS - {dp.TAG_HUE_SAT_MAP_DATA_3} <= set(nums)


def test_a_reader_older_than_dng_16_sees_the_two_light_dcp_of_the_outer_lights(tmp_path):
    """Lights 1 and 2 of the three-light file are byte for byte the matrices
    of a two-light DCP of tungsten and D65."""
    out, _fits = _three(tmp_path)
    two = tmp_path / "two.dcp"
    first = _one_light(tmp_path, "D65", name="d65")
    dp.build(_write_ti3(tmp_path / "a.ti3", *_camera("A")), two, "Canon EOS 5D",
             "two", "A", second=first)
    t3, t2 = dp.read_dcp(out), dp.read_dcp(two)
    for tag in (dp.TAG_COLOR_MATRIX_1, dp.TAG_COLOR_MATRIX_2,
                dp.TAG_FORWARD_MATRIX_1, dp.TAG_FORWARD_MATRIX_2,
                dp.TAG_CALIBRATION_ILLUMINANT_1, dp.TAG_CALIBRATION_ILLUMINANT_2):
        assert np.array_equal(np.asarray(t3[tag]), np.asarray(t2[tag])), tag


def test_one_and_two_light_dcps_carry_no_dng_16_tag(tmp_path):
    one = _one_light(tmp_path, "D65", name="one")
    two = tmp_path / "two.dcp"
    dp.build(_write_ti3(tmp_path / "a.ti3", *_camera("A")), two, "Canon EOS 5D",
             "two", "A", second=one, table=dp.TABLE_HSM)
    for f in (one, two):
        nums = set(_tag_numbers(f))
        assert not nums & THIRD_TAGS, f
        assert max(nums) < 52000, f        # nothing newer than DNG 1.4 at all


def test_with_a_colour_table_all_three_lights_get_one(tmp_path):
    out, fits = _three(tmp_path, table=dp.TABLE_HSM,
                       data=lambda light: _nonlinear(light))
    tags = dp.read_dcp(out)
    nh, ns, nv = tags[dp.TAG_HUE_SAT_MAP_DIMS]
    for t in (dp.TAG_HUE_SAT_MAP_DATA_1, dp.TAG_HUE_SAT_MAP_DATA_2,
              dp.TAG_HUE_SAT_MAP_DATA_3):
        assert tags[t].size == nh * ns * nv * 3, t
    by_light = {f.light: f for f in fits}
    assert np.allclose(tags[dp.TAG_HUE_SAT_MAP_DATA_3],
                       np.asarray(by_light["D50"].hue_sat_map, "<f4").ravel())


def test_the_writer_refuses_the_same_light_twice_and_four_lights():
    f = dp.fit(*_camera("D65"), "D65")
    with pytest.raises(dp.DcpError):
        dp.dcp_bytes([f, f], "Canon EOS 5D", "x")
    fits = [dp.fit(*_camera(k), k) for k in ("A", "D50", "D55", "D65")]
    with pytest.raises(dp.DcpError):
        dp.dcp_bytes(fits, "Canon EOS 5D", "x")


@pytest.mark.skipif(not os.environ.get("CHROMIQ_DCAMPROF"),
                    reason="set CHROMIQ_DCAMPROF to a dcamprof binary")
def test_dcamprof_reads_a_three_light_dcp(tmp_path):
    out, _fits = _three(tmp_path)
    js = tmp_path / "three.json"
    r = subprocess.run([os.environ["CHROMIQ_DCAMPROF"], "dcp2json", str(out), str(js)],
                       capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    text = js.read_text(encoding="utf-8")
    assert '"StdA"' in text and '"D65"' in text


# ---------------------------------------------------------------- refusals

@pytest.mark.parametrize("case, code", [
    ("no-second", "third-without-second"),
    ("same-as-this-photo", "third-same-light"),
    ("same-as-second", "third-same-light"),
    ("other-camera", "third-other-camera"),
    ("other-chart", "third-other-chart"),
    ("no-reading", "third-no-reading"),
    ("two-lights", "third-not-one-light"),
    ("not-a-dcp", "third-unreadable"),
])
def test_every_wrong_third_light_is_refused_in_words(tmp_path, case, code):
    now = _write_ti3(tmp_path / "now.ti3", *_camera("A"))
    second = _one_light(tmp_path, "D65", name="second")
    if case == "same-as-this-photo":
        third = _one_light(tmp_path, "A", name="third")
    elif case == "same-as-second":
        third = _one_light(tmp_path, "D65", name="third")
    elif case == "other-camera":
        third = _one_light(tmp_path, "D50", camera="Nikon D850", name="third")
    elif case == "other-chart":
        rgb, xyz = _camera("D50")
        third = _one_light(tmp_path, "D50", name="third", data=(rgb, xyz * 1.1))
    elif case == "no-reading":
        third = _one_light(tmp_path, "D50", name="third")
        third.with_suffix(".ti3").unlink()
    elif case == "two-lights":
        third = tmp_path / "third.dcp"
        dp.build(_write_ti3(tmp_path / "third.ti3", *_camera("D50")), third,
                 "Canon EOS 5D", "third", "D50", second=second)
    elif case == "not-a-dcp":
        third = tmp_path / "third.dcp"
        third.write_bytes(b"IIRC")
    else:
        third = _one_light(tmp_path, "D50", name="third")
    with pytest.raises(dp.DcpError) as e:
        dp.build(now, tmp_path / "out.dcp", "Canon EOS 5D", "out", "A",
                 second=None if case == "no-second" else second, third=third)
    assert e.value.code == code
    assert not (tmp_path / "out.dcp").exists()
    reason = dcp_texts.failure_reason(code)
    assert code not in reason
    assert ("Third light from" in reason) or ("second light" in reason)


def test_a_three_light_dcp_is_not_taken_as_an_earlier_one_light_dcp(tmp_path):
    out, _fits = _three(tmp_path)
    for slot in ("second", "third"):
        with pytest.raises(dp.DcpError) as e:
            dp.second_light(out, slot)
        assert e.value.code == f"{slot}-not-one-light"


def test_close_lights_are_named_and_far_ones_are_not():
    assert dp.close_lights(["D55", "D50"]) == [("D50", "D55")]
    assert dp.close_lights(["A", "D65"]) == []
    assert dp.close_lights(["A", "D50", "D65"]) == []
    assert dp.close_lights(["D50", "D55", "D65"]) == [("D50", "D55")]


# ---------------------------------------------------------------- the window

@pytest.fixture
def _app():
    return QApplication.instance() or QApplication([])


def _window(tmp, **extra):
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    s = _FakeSettings(tmp, camera_profiles_beta=True, scanner_dcp={
        "format": dp.FORMAT_ICC_DCP, "camera": "Canon EOS 5D", **extra})
    return ScannerProfileDialog(object(), s), s


def test_the_third_row_is_on_only_once_a_second_light_is_set(_app, tmp_path):
    dlg, s = _window(tmp_path, light="A")
    try:
        assert dlg._dcp_second.isEnabled()
        assert not dlg._dcp_third.isEnabled() and not dlg._dcp_third_btn.isEnabled()
        dlg._dcp_second.setText(str(tmp_path / "x.dcp"))
        assert dlg._dcp_third.isEnabled() and dlg._dcp_third_btn.isEnabled()
        dlg._dcp_second.setText("")
        assert not dlg._dcp_third.isEnabled()
        # matrix-only ICC: everything off
        dlg._dcp_second.setText(str(tmp_path / "x.dcp"))
        dlg._dcp_format.setCurrentIndex(dlg._dcp_format.findData(dp.FORMAT_ICC))
        assert not dlg._dcp_third.isEnabled()
        # never saved with Save as Defaults
        dlg._dcp_third.setText(str(tmp_path / "y.dcp"))
        dlg._save_defaults_clicked()
        assert set(s.get("scanner_dcp")) == {"format", "camera", "light", "table"}
    finally:
        dlg.deleteLater()


def test_the_third_row_is_label_control_and_info_only(_app, tmp_path):
    from PyQt6.QtWidgets import QLabel
    dlg, _s = _window(tmp_path)
    try:
        labels = {w.text() for w in dlg._dcp_box.findChildren(QLabel)}
        assert dcp_texts.third_label() in labels
        title, body = dcp_texts.third_help()
        for word in ("Camera Raw", "RawTherapee", "DCamProf", "first two lights",
                     "Second light from"):
            assert word in body, word
        assert "terminal" not in body.lower() and "command line" not in body.lower()
    finally:
        dlg.deleteLater()


def test_the_window_snapshots_the_third_light_before_it_archives():
    import inspect
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    src = inspect.getsource(ScannerProfileDialog._build_profile)
    assert src.index("_snapshot_dcp_third()") < src.index("_archive_previous_profile(")
    assert "second, third)" in src


def test_the_window_writes_three_lights_and_warns_about_close_ones(_app, tmp_path):
    from workflow import measurement_messages as M
    second = _one_light(tmp_path, "D50", name="second")
    third = _one_light(tmp_path, "D55", name="third")
    dlg, _s = _window(tmp_path, light="A")
    try:
        dlg._dcp_light.setCurrentIndex(dlg._dcp_light.findData("A"))
        dlg._dcp_second.setText(str(second))
        dlg._dcp_third.setText(str(third))
        ti3 = _write_ti3(tmp_path / "scan.ti3", *_camera("A"))
        dlg._write_dcp(ti3, tmp_path / "scan.icc", "", dlg._snapshot_dcp_second(),
                       dlg._snapshot_dcp_third())
        tags = dp.read_dcp(tmp_path / "scan.dcp")
        assert (tags[dp.TAG_CALIBRATION_ILLUMINANT_1],
                tags[dp.TAG_CALIBRATION_ILLUMINANT_2],
                tags[dp.TAG_CALIBRATION_ILLUMINANT_3]) == (17, 20, 23)   # A, D55, D50
        log = dlg._log.toPlainText()
        assert dcp_texts.light_three("A", "D50", "D55") in log
        title, body = M.M_SCAN_DCP_LIGHTS_CLOSE.render(
            first=dcp_texts.light_name("D50"), second=dcp_texts.light_name("D55"),
            mired=18)
        assert title in log and body in log
    finally:
        dlg.deleteLater()


def test_a_refused_third_light_writes_no_dcp_and_says_why(_app, tmp_path):
    second = _one_light(tmp_path, "D65", name="second")
    third = _one_light(tmp_path, "A", name="third")          # same as this photo
    dlg, _s = _window(tmp_path, light="A")
    try:
        dlg._dcp_light.setCurrentIndex(dlg._dcp_light.findData("A"))
        dlg._dcp_second.setText(str(second))
        dlg._dcp_third.setText(str(third))
        ti3 = _write_ti3(tmp_path / "scan.ti3", *_camera("A"))
        dlg._write_dcp(ti3, tmp_path / "scan.icc", "", dlg._snapshot_dcp_second(),
                       dlg._snapshot_dcp_third())
        assert not (tmp_path / "scan.dcp").exists()
        assert dcp_texts.failure_reason("third-same-light") in dlg._log.toPlainText()
    finally:
        dlg.deleteLater()
