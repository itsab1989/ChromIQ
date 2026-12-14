"""DCP camera profiles, a Beta of the scanner / camera window (#223, 2026-12-11).

The writer (tags, structure, a known camera matrix recovered, round trip), the
refusals, the Beta switch OFF changing nothing in the window or the store, the
settings saved with "Save as Defaults", and the ⓘ texts present and translated.
"""
from __future__ import annotations

import json
import os
import struct
from pathlib import Path

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication, QLabel  # noqa: E402

from core.settings import DEFAULTS  # noqa: E402
from workflow import dcp_profile as dp  # noqa: E402
from workflow import dcp_texts  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]

#: Canon EOS 5D, dcraw's adobe_coeff table (D65), as a ground truth only.
CM_5D = np.array([6347, -479, -972, -8297, 15954, 2480, -1968, 2131, 7649],
                 float).reshape(3, 3) / 10000.0

#: X-Rite ColorChecker 24, CIELAB D50 (ArgyllCMS ref/ColorChecker.cie)
CC24_LAB = [
    (37.99, 13.56, 14.06), (65.71, 18.13, 17.81), (49.93, -4.88, -21.93),
    (43.14, -13.10, 21.91), (55.11, 8.84, -25.40), (70.72, -33.40, -0.20),
    (62.66, 36.07, 57.10), (40.02, 10.41, -45.96), (51.12, 48.24, 16.25),
    (30.33, 22.98, -21.59), (72.53, -23.71, 57.26), (71.94, 19.36, 67.86),
    (28.78, 14.18, -50.30), (55.26, -38.34, 31.37), (42.10, 53.38, 28.19),
    (81.73, 4.04, 79.82), (51.94, 49.99, -14.57), (51.04, -28.63, -28.64),
    (96.54, -0.43, 1.19), (81.26, -0.64, -0.34), (66.77, -0.73, -0.50),
    (50.87, -0.15, -0.27), (35.66, -0.42, -1.23), (20.46, -0.08, -0.97),
]


def _lab_to_xyz(lab):
    out = []
    for L, a, b in lab:
        fy = (L + 16) / 116
        fx, fz = fy + a / 500, fy - b / 200
        f = [fx, fy, fz]
        t = [v ** 3 if v ** 3 > 216 / 24389 else (116 * v - 16) / (24389 / 27)
             for v in f]
        out.append(np.array(t) * dp.D50)
    return np.array(out)


def _camera(light="D65", cm=CM_5D, gamma=1.0, exposure=0.8):
    """Camera native RGB of the CC24 under ``light``, white at ``exposure``."""
    xyz = _lab_to_xyz(CC24_LAB)
    a = dp.bradford(dp.D50, dp.xy_to_xyz(dp.LIGHTS[light][1]))
    cam = (cm @ (a @ xyz.T)).T
    cam = np.clip(cam / cam[18].max() * exposure, 0, 1)
    return cam ** (1 / gamma), xyz   # a channel at 0 (out of the camera's reach) is left out by the fit


def _write_ti3(path: Path, rgb, xyz) -> Path:
    rows = "\n".join(
        f"P{i + 1} {x[0] * 100:.5f} {x[1] * 100:.5f} {x[2] * 100:.5f} "
        f"{r[0] * 100:.5f} {r[1] * 100:.5f} {r[2] * 100:.5f}"
        for i, (r, x) in enumerate(zip(rgb, xyz)))
    path.write_text(
        'CTI3\n\nDESCRIPTOR "Argyll Calibration Target chart information 3"\n'
        'DEVICE_CLASS "INPUT"\nCOLOR_REP "XYZ_RGB"\n\nNUMBER_OF_FIELDS 7\n'
        "BEGIN_DATA_FORMAT\nSAMPLE_ID XYZ_X XYZ_Y XYZ_Z RGB_R RGB_G RGB_B\n"
        f"END_DATA_FORMAT\n\nNUMBER_OF_SETS {len(rgb)}\nBEGIN_DATA\n{rows}\n"
        "END_DATA\n", encoding="utf-8")
    return path


# ------------------------------------------------------------------ the fit

@pytest.mark.parametrize("light", ["D65", "D50", "A"])
def test_a_known_camera_matrix_is_recovered(light):
    """Photo made from the 5D's matrix under ``light`` -> that matrix back."""
    rgb, xyz = _camera(light)
    f = dp.fit(rgb, xyz, light)
    want = CM_5D / (CM_5D @ dp.D50).max()
    assert np.abs(f.color_matrix - want).max() < 2e-3
    assert f.mean_de < 0.05 and f.max_de < 0.2
    # the DNG rule: a neutral camera colour goes to D50 white
    assert np.allclose(f.forward_matrix @ np.ones(3), dp.D50, atol=1e-9)
    assert (f.color_matrix @ dp.D50).max() == pytest.approx(1.0)
    assert f.slope == pytest.approx(1.0, abs=0.05)


def test_the_forward_matrix_does_not_depend_on_the_white_balance_of_the_tiff():
    rgb, xyz = _camera("D55")
    f1 = dp.fit(rgb, xyz, "D55")
    f2 = dp.fit(rgb * np.array([0.5, 0.9, 0.7]), xyz, "D55")
    assert np.abs(f1.forward_matrix - f2.forward_matrix).max() < 1e-6


def test_a_photo_with_a_gamma_is_refused():
    rgb, xyz = _camera("D65", gamma=2.2)
    with pytest.raises(dp.DcpError) as e:
        dp.fit(rgb, xyz, "D65")
    assert e.value.code == "not-linear"


def test_too_few_usable_patches_is_refused():
    rgb, xyz = _camera("D65", exposure=8.0)          # almost all clipped
    with pytest.raises(dp.DcpError) as e:
        dp.fit(rgb, xyz, "D65")
    assert e.value.code == "too-few-patches"


def test_no_camera_name_is_refused(tmp_path):
    ti3 = _write_ti3(tmp_path / "a.ti3", *_camera())
    with pytest.raises(dp.DcpError) as e:
        dp.build_from_ti3(ti3, tmp_path / "a.dcp", "  ", "x")
    assert e.value.code == "no-camera"
    assert not (tmp_path / "a.dcp").exists()


# ------------------------------------------------------------------ the file

def test_the_file_structure_and_round_trip(tmp_path):
    ti3 = _write_ti3(tmp_path / "cc.ti3", *_camera("D65"))
    f = dp.build_from_ti3(ti3, tmp_path / "cc.dcp", "Canon EOS 5D",
                          "My 5D · Studio", "D65")
    b = (tmp_path / "cc.dcp").read_bytes()
    assert b[:4] == b"IIRC" and struct.unpack_from("<I", b, 4)[0] == 8
    (n,) = struct.unpack_from("<H", b, 8)
    tags = [struct.unpack_from("<HHII", b, 10 + 12 * k) for k in range(n)]
    assert [t[0] for t in tags] == sorted(t[0] for t in tags)       # TIFF rule
    assert struct.unpack_from("<I", b, 10 + 12 * n)[0] == 0         # one IFD
    for tag, typ, count, val in tags:
        if dp._TYPE_SIZE[typ] * count > 4:
            assert val % 2 == 0 and val + dp._TYPE_SIZE[typ] * count <= len(b)
    by = {t[0]: t for t in tags}
    assert by[dp.TAG_COLOR_MATRIX_1][1:3] == (10, 9)                # SRATIONAL x9
    assert by[dp.TAG_FORWARD_MATRIX_1][1:3] == (10, 9)
    assert by[dp.TAG_CALIBRATION_ILLUMINANT_1][1:4] == (3, 1, 21)   # SHORT D65
    assert by[dp.TAG_UNIQUE_CAMERA_MODEL][1] == 2                   # ASCII
    assert by[dp.TAG_PROFILE_NAME][1] == 1          # not ASCII -> BYTE, UTF-8
    got = dp.read_dcp(tmp_path / "cc.dcp")
    assert got[dp.TAG_UNIQUE_CAMERA_MODEL] == "Canon EOS 5D"
    assert got[dp.TAG_PROFILE_NAME] == "My 5D · Studio"
    assert got[dp.TAG_PROFILE_EMBED_POLICY] == dp.EMBED_NO_RESTRICTIONS
    assert got[dp.TAG_PROFILE_COPYRIGHT] == "Created with ChromIQ"
    assert np.abs(got[dp.TAG_COLOR_MATRIX_1] - f.color_matrix).max() <= 5e-5
    assert np.abs(got[dp.TAG_FORWARD_MATRIX_1] - f.forward_matrix).max() <= 5e-5


def test_the_writer_carries_the_adobe_notice():
    notice = "This product includes DNG technology under license by Adobe."
    assert notice in (ROOT / "workflow" / "dcp_profile.py").read_text("utf-8")
    assert notice in (ROOT / "NOTICE").read_text("utf-8")


# ------------------------------------------------------------------ the window

class _FakeSettings:
    def __init__(self, tmp, **overrides):
        self._store = {**DEFAULTS, "custom_output_path": str(tmp), **overrides}
        self.written: list[str] = []

    def get(self, key, default=None):
        return self._store.get(key, default)

    def set(self, key, value):
        self.written.append(key)
        self._store[key] = value


@pytest.fixture
def _app():
    return QApplication.instance() or QApplication([])


def _dialog(settings):
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    return ScannerProfileDialog(object(), settings)


def _dcp_words():
    words = [dcp_texts.format_label(), dcp_texts.camera_label(),
             dcp_texts.light_label()]
    return words


def test_beta_off_the_window_has_no_dcp_rows_and_saves_no_dcp_key(_app, tmp_path):
    s = _FakeSettings(tmp_path)
    dlg = _dialog(s)
    try:
        assert dlg._dcp_box is None
        texts = {w.text() for w in dlg.findChildren(QLabel)}
        assert not texts & set(_dcp_words())
        dlg._save_defaults_clicked()
        assert "scanner_dcp" not in s.written
        assert not dlg._dcp_wanted()
    finally:
        dlg.deleteLater()


def test_beta_off_no_dcp_is_written_after_a_build(_app, tmp_path):
    s = _FakeSettings(tmp_path)
    dlg = _dialog(s)
    try:
        ti3 = _write_ti3(tmp_path / "scan.ti3", *_camera())
        dlg._write_dcp(ti3, tmp_path / "scan.icc", "x")
        assert not list(tmp_path.glob("*.dcp"))
        assert "DCP" not in dlg._log.toPlainText()
    finally:
        dlg.deleteLater()


def test_beta_on_rows_save_restore_and_printer_mode(_app, tmp_path):
    s = _FakeSettings(tmp_path, camera_profiles_beta=True)
    dlg = _dialog(s)
    try:
        assert dlg._dcp_box is not None
        texts = {w.text() for w in dlg.findChildren(QLabel)}
        assert set(_dcp_words()) <= texts
        # factory state: ICC only, camera and light greyed
        assert dlg._dcp_format.currentData() == dp.FORMAT_ICC
        assert not dlg._dcp_camera.isEnabled()
        dlg._dcp_format.setCurrentIndex(dlg._dcp_format.findData(dp.FORMAT_ICC_DCP))
        assert dlg._dcp_camera.isEnabled() and dlg._dcp_light.isEnabled()
        dlg._dcp_camera.setText("Canon EOS 5D")
        dlg._dcp_light.setCurrentIndex(dlg._dcp_light.findData("A"))
        dlg._save_defaults_clicked()
        assert s.get("scanner_dcp") == {"format": dp.FORMAT_ICC_DCP,
                                        "camera": "Canon EOS 5D", "light": "A",
                                        "table": dp.TABLE_NONE}
        # the same combo height as the window's other combos
        assert dlg._dcp_format.sizeHint().height() == dlg._pq.sizeHint().height()
        dlg._restore_defaults_clicked()
        assert dlg._dcp_format.currentData() == dp.FORMAT_ICC
        assert dlg._dcp_camera.text() == ""
        dlg._select_scenario("printer")
        assert dlg._dcp_box.isHidden() and not dlg._dcp_wanted()
        dlg._select_scenario("everyday")
        assert not dlg._dcp_box.isHidden()
    finally:
        dlg.deleteLater()


def test_beta_on_a_saved_choice_is_loaded_and_a_dcp_written(_app, tmp_path):
    s = _FakeSettings(tmp_path, camera_profiles_beta=True, scanner_dcp={
        "format": dp.FORMAT_ICC_DCP, "camera": "Canon EOS 5D", "light": "D65"})
    dlg = _dialog(s)
    try:
        assert dlg._dcp_camera.text() == "Canon EOS 5D"
        assert dlg._dcp_wanted()
        ti3 = _write_ti3(tmp_path / "scan.ti3", *_camera("D65"))
        dlg._write_dcp(ti3, tmp_path / "scan.icc", "")
        dcp = tmp_path / "scan.dcp"
        got = dp.read_dcp(dcp)
        assert got[dp.TAG_PROFILE_NAME] == "scan"
        assert got[dp.TAG_CALIBRATION_ILLUMINANT_1] == 21
        assert str(dcp) in dlg._log.toPlainText()
        # a gamma photo: no file, the proposed text in the log
        dcp.unlink()
        ti3 = _write_ti3(tmp_path / "scan.ti3", *_camera("D65", gamma=2.2))
        dlg._write_dcp(ti3, tmp_path / "scan.icc", "")
        assert not dcp.exists()
        from workflow import measurement_messages as M
        assert M.M_SCAN_DCP_NOT_LINEAR.render()[1] in dlg._log.toPlainText()
    finally:
        dlg.deleteLater()


def test_the_build_writes_the_dcp_only_after_a_good_icc():
    import inspect
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    src = inspect.getsource(ScannerProfileDialog._build_profile)
    ok = src.index('Scanner or camera profile saved: {p}')
    # the fit is set up after the [OK] line and runs once (on a worker
    # since 4.3.107, `_start_dcp_fit`)
    assert src.index("self._dcp_fit_job(") > ok
    assert src.count("self._dcp_fit_job(") == 1


def test_preferences_writes_the_switch_only_once_it_was_on(_app, tmp_path):
    from ui.dialogs import settings_dialog as sd
    src = __import__("inspect").getsource(sd.SettingsDialog._save_and_close)
    # 4.3.108: the one camera switch, written only when it differs from the
    # store (so never for anyone who never ticks it)
    i = src.index('s.set("camera_profiles_beta",')
    assert "!= _camera_beta_stored(s)" in src[i - 200:i]


# ------------------------------------------------------------------ the words

def _all_texts():
    out = [dcp_texts.format_label(),
           dcp_texts.camera_label(), dcp_texts.light_label()]
    out += dcp_texts.beta_switch_paragraphs()
    for t, b in (dcp_texts.format_help(),
                 dcp_texts.camera_help(), dcp_texts.light_help()):
        out += [t] + [part for part in b.split("\n\n")
                      if part != dcp_texts.programs_help()]
    # 4.3.106: the raw programs paragraph is several strings, one per
    # Capture One step, each translated on its own
    import ast
    import inspect
    for fn in (dcp_texts.programs_help, dcp_texts.capture_one_help):
        tree = ast.parse(inspect.getsource(fn).strip())
        out += [ast.literal_eval(c.args[0]) for c in ast.walk(tree)
                if isinstance(c, ast.Call) and getattr(c.func, "id", "") == "tr"]
    out += [lab for _d, lab in dcp_texts.format_choices()]
    out += [lab for _d, lab in dcp_texts.light_choices()]
    return out


def test_every_info_text_exists_and_is_translated():
    from core.i18n import tr  # noqa: F401
    langs = sorted((ROOT / "data" / "i18n").glob("*.json"))
    assert len(langs) >= 13
    texts = _all_texts()
    assert all(texts)
    for path in langs:
        cat = json.loads(path.read_text("utf-8"))
        missing = [t for t in texts if t not in cat]
        assert not missing, (path.name, missing[:3])


def test_the_info_windows_say_what_they_must():
    fmt = dcp_texts.format_help()[1]
    for word in ("Lightroom", "Camera Raw", "RawTherapee", "Capture One",
                 "raw file itself", "CameraProfiles", "no white balance",
                 "DNG Converter"):
        assert word in fmt, word
    assert "Adobe Standard" in dcp_texts.camera_help()[1]
    assert "As Shot" in dcp_texts.light_help()[1]


# ------------------------------------------------------------------ review round

def test_the_color_matrix_takes_the_light_to_the_neutral():
    """Independent of how the test photo was made: CM . white(light) is the
    camera's neutral, the DNG definition of the ColorMatrix."""
    for light in ("D55", "A"):
        rgb, xyz = _camera(light)
        f = dp.fit(rgb, xyz, light)
        got = f.color_matrix @ dp.xy_to_xyz(dp.LIGHTS[light][1])
        assert np.allclose(got / got.max(), f.neutral, atol=1e-9)


def test_a_real_scanin_read_with_stdev_fields():
    """The .ti3 ArgyllCMS scanin wrote from a synthetic linear 16-bit TIFF of a
    ColorChecker 24 (camera values from the 5D matrix under D65)."""
    ids, rgb, xyz = dp.read_ti3(ROOT / "tests" / "data" /
                                "dcp_cc24_canon5d_d65_scanin.ti3")
    assert len(ids) == 24 and ids[0] == "A01"
    f = dp.fit(rgb, xyz, "D65")
    want = CM_5D / (CM_5D @ dp.D50).max()
    assert np.abs(f.color_matrix - want).max() < 2e-3
    assert f.mean_de < 0.1


def test_an_independent_parser_reads_every_tag(tmp_path):
    import shutil
    import subprocess
    exiftool = shutil.which("exiftool")
    if exiftool is None:
        pytest.skip("exiftool is not installed")
    ti3 = _write_ti3(tmp_path / "cc.ti3", *_camera("D50"))
    f = dp.build_from_ti3(ti3, tmp_path / "cc.dcp", "Canon EOS 5D", "Mine", "D50")
    out = subprocess.run([exiftool, "-j", "-n", str(tmp_path / "cc.dcp")],
                         capture_output=True, text=True, encoding="utf-8", timeout=60)
    got = json.loads(out.stdout)[0]
    assert got["FileType"] == "DCP"
    assert got["UniqueCameraModel"] == "Canon EOS 5D"
    assert got["ProfileName"] == "Mine"
    assert got["CalibrationIlluminant1"] == 23
    cm = np.array([float(v) for v in str(got["ColorMatrix1"]).split()]).reshape(3, 3)
    fm = np.array([float(v) for v in str(got["ForwardMatrix1"]).split()]).reshape(3, 3)
    assert np.abs(cm - f.color_matrix).max() <= 1e-4
    assert np.abs(fm - f.forward_matrix).max() <= 1e-4


def test_a_chart_without_greys_is_written_unchecked():
    rgb, xyz = _camera("D65")
    keep = [i for i in range(24) if i < 18]          # no grey row
    f = dp.fit(rgb[keep], xyz[keep], "D65")
    assert f.slope is None and f.greys_used == 0


def test_a_malformed_read_is_refused_in_words(tmp_path):
    bad = tmp_path / "bad.ti3"
    bad.write_text("CTI3\nBEGIN_DATA_FORMAT\nSAMPLE_ID XYZ_X XYZ_Y XYZ_Z RGB_R "
                   "RGB_G RGB_B\nEND_DATA_FORMAT\nBEGIN_DATA\nA1 1 2\nEND_DATA\n", encoding="utf-8")
    with pytest.raises(dp.DcpError) as e:
        dp.read_ti3(bad)
    assert e.value.code == "no-camera-data"


def test_a_failed_write_leaves_no_part_file(tmp_path):
    rgb, xyz = _camera()
    f = dp.fit(rgb, xyz, "D65")
    target = tmp_path / "ro"
    target.mkdir()
    target.chmod(0o500)
    try:
        with pytest.raises(OSError):
            dp.write_dcp(target / "x.dcp", f, "Cam", "x")
        assert not list(target.iterdir())
    finally:
        target.chmod(0o700)


@pytest.mark.parametrize("case", ["bad-ti3", "no-folder", "not-ascii", "no-camera"])
def test_the_window_reports_every_failure_and_still_finishes(_app, tmp_path, case):
    from workflow import measurement_messages as M
    camera = {"not-ascii": "Kämera", "no-camera": ""}.get(case, "Canon EOS 5D")
    s = _FakeSettings(tmp_path, camera_profiles_beta=True, scanner_dcp={
        "format": dp.FORMAT_ICC_DCP, "camera": camera, "light": "D65"})
    dlg = _dialog(s)
    try:
        ti3 = _write_ti3(tmp_path / "scan.ti3", *_camera())
        if case == "bad-ti3":
            ti3.write_text("CTI3\nBEGIN_DATA\nEND_DATA\n", encoding="utf-8")
        icc = (tmp_path / "missing" / "scan.icc" if case == "no-folder"
               else tmp_path / "scan.icc")
        dlg._write_dcp(ti3, icc, "")                 # must not raise
        log_text = dlg._log.toPlainText()
        title = (M.M_SCAN_DCP_NO_CAMERA if case == "no-camera"
                 else M.M_SCAN_DCP_FAILED).render(reason="x")[0]
        assert title in log_text
        assert ": no-" not in log_text and "fit-failed" not in log_text
        assert not list(tmp_path.rglob("*.dcp*"))
    finally:
        dlg.deleteLater()


def test_a_replaced_dcp_is_archived_only_with_the_beta_on(_app, tmp_path):
    for on in (False, True):
        folder = tmp_path / ("on" if on else "off")
        folder.mkdir()
        (folder / "scan.icc").write_bytes(b"x" * 2000)
        (folder / "scan.dcp").write_bytes(b"old dcp")
        s = _FakeSettings(folder, camera_profiles_beta=on)
        dlg = _dialog(s)
        try:
            dest = dlg._archive_previous_profile(folder / "scan.ti3", "scan")
            assert dest is not None and (dest / "scan.icc").exists()
            assert (dest / "scan.dcp").exists() is on
            assert (folder / "scan.dcp").exists() is (not on)
        finally:
            dlg.deleteLater()
