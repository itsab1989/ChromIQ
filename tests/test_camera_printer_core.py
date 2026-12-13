"""A printer profile measured with a camera (4.3.107 Beta): the switch, the
Preferences row and its consent window, and the pieces of
``workflow/camera_printer`` one by one. No Argyll, no photo: the simulated
end-to-end tests are ``tests/test_camera_printer_sim_e2e.py``.

DESIGN: ~/Desktop/ChromIQ-work/2026-12-13_camera_printer_design/DESIGN.md.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from PyQt6.QtCore import QSettings

from core.settings import AppSettings
from workflow.camera_printer import accuracy as A
from workflow.camera_printer import checks as K
from workflow.camera_printer import reference as R
from workflow.camera_printer import support
from workflow.camera_printer import values as V


def _settings(tmp_path, **values) -> AppSettings:
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "t.ini"), QSettings.Format.IniFormat)
    for k, v in values.items():
        s.set(k, v)
    return s


@pytest.fixture
def latched_off():
    support.set_enabled_for_this_process(False)
    yield
    support.set_enabled_for_this_process(None)


# ------------------------------------------------------------- the switch
def test_the_switch_is_off_by_default_and_listed():
    from core import beta_registry
    from core.settings import DEFAULTS
    assert DEFAULTS[support.SETTING] is False
    assert support.SETTING in beta_registry.BETA_SWITCHES


def test_the_switch_is_latched_once_per_run(tmp_path):
    try:
        support.set_enabled_for_this_process(None)
        s = _settings(tmp_path, camera_printer_beta=True)
        assert support.latch_from(s) is True
        assert support.camera_printer_enabled() is True
        s.set("camera_printer_beta", False)       # changed during the run
        assert support.camera_printer_enabled() is True
    finally:
        support.set_enabled_for_this_process(None)


def test_main_latches_it_and_the_session_header_names_it():
    import inspect
    import main
    from core import session_header
    src = inspect.getsource(main)
    assert "workflow.camera_printer.support import latch_from" in src
    assert src.index("_latch_camprint(settings)") > src.index(
        "_latch_frame(settings)")
    assert ("camera_printer", "workflow.camera_printer.support",
            "camera_printer_enabled") in session_header._latched


def test_preferences_row_saves_and_asks_first(qapp, tmp_path, monkeypatch,
                                             latched_off):
    from PyQt6.QtWidgets import QMessageBox
    from ui.dialogs import settings_dialog as sd
    asked = []

    def answer(box):
        asked.append(box.text())
        return QMessageBox.StandardButton.Cancel
    monkeypatch.setattr(QMessageBox, "exec", answer)
    s = _settings(tmp_path)
    dlg = sd.SettingsDialog(s, None)
    try:
        box = dlg._camera_printer_check
        assert box.objectName() == "camera_printer_check"
        assert not box.isChecked()
        box.click()                                  # "Keep it off"
        assert len(asked) == 1 and not box.isChecked()
        assert "spectrophotometer" in asked[0]
        monkeypatch.setattr(QMessageBox, "exec",
                            lambda b: QMessageBox.StandardButton.Ok)
        box.click()                                  # "Turn it on"
        assert box.isChecked()
        assert not dlg._camera_printer_restart_hint.isHidden()
        dlg._save_and_close()
        assert s.get("camera_printer_beta") is True
    finally:
        dlg.deleteLater()


def test_the_help_states_the_limits():
    from ui.dialogs import camera_printer_help as H
    text = H.camera_printer_beta_help() + H.what_to_expect()
    for word in ("spectrophotometer", "0.5", "proof"):
        assert word in text, word
    assert "—" not in text


# ------------------------------------------------------------- accuracy
def test_de2000_is_the_engines_de2000():
    """accuracy.py keeps its own dE2000 so that the scanner window does not
    load the profile engine; it must be the same formula."""
    from workflow.profile_engine import metrics
    rng = np.random.default_rng(3)
    a = np.column_stack([rng.uniform(0, 100, 400), rng.uniform(-90, 90, 400),
                         rng.uniform(-90, 90, 400)])
    b = a + rng.normal(0, 4, a.shape)
    np.testing.assert_allclose(A.de2000(a, b), metrics.delta_e_2000(a, b),
                               atol=1e-9)
    # Sharma, Wu and Dalal's test pair 1
    assert A.de2000(np.array([[50, 2.6772, -79.7751]]),
                    np.array([[50, 0, -82.7485]]))[0] == pytest.approx(
        2.0425, abs=1e-4)


def test_held_out_check_needs_fifty_patches_and_judges_the_rest():
    rng = np.random.default_rng(1)
    rgb = rng.uniform(0.02, 1, (49, 3))
    assert A.held_out_check(rgb, rgb * 90) is None
    rgb = rng.uniform(0.02, 1, (300, 3))
    m = np.array([[41, 36, 18], [21, 72, 7], [2, 12, 95]]) / 100.0
    xyz = rgb @ m.T * 100.0
    res = A.held_out_check(rgb, xyz)
    assert res.held_out == 45 and res.fitted == 255
    assert res.mean < 0.05 and res.verdict == A.GOOD
    noisy = A.held_out_check(rgb, xyz + rng.normal(0, 2.5, xyz.shape))
    assert noisy.verdict in (A.USABLE, A.CHECK)
    assert json.dumps(res.as_record())


def test_verdict_bands():
    assert A.verdict_for(1.5) == A.GOOD
    assert A.verdict_for(1.51) == A.USABLE
    assert A.verdict_for(3.0) == A.USABLE
    assert A.verdict_for(3.01) == A.CHECK


# ----------------------------------------------------------------- checks
def _ti2(path: Path, rows, kind="RGB", verify=False) -> Path:
    names = ["RGB_R", "RGB_G", "RGB_B"] if kind == "RGB" else \
        ["CMYK_C", "CMYK_M", "CMYK_Y", "CMYK_K"]
    head = ["CTI2", ""]
    if verify:
        head += ['KEYWORD "CHROMIQ_VERIFICATION"',
                 'CHROMIQ_VERIFICATION "true"']
    head += [f'COLOR_REP "{"iRGB" if kind == "RGB" else "CMYK"}"', "",
             f"NUMBER_OF_FIELDS {2 + len(names)}", "BEGIN_DATA_FORMAT",
             "SAMPLE_ID SAMPLE_LOC " + " ".join(names), "END_DATA_FORMAT",
             f"NUMBER_OF_SETS {len(rows)}", "BEGIN_DATA"]
    body = [f'{i + 1} "A{i + 1}" ' + " ".join(f"{v:.2f}" for v in r)
            for i, r in enumerate(rows)]
    path.write_text("\n".join(head + body + ["END_DATA", ""]),
                    encoding="utf-8")
    return path


_RGB_CORNERS = [(100, 100, 100), (0, 0, 0), (100, 0, 0), (0, 100, 0),
                (0, 0, 100), (0, 100, 100), (100, 0, 100), (100, 100, 0)]


def test_a_chart_with_every_corner_is_a_good_reference(tmp_path):
    ti2 = _ti2(tmp_path / "c.ti2", _RGB_CORNERS + [(50, 50, 50)])
    assert K.reference_not_device(tmp_path / "c.ti3", ti2) is None


def test_a_chart_without_a_solid_green_is_named(tmp_path):
    rows = [r for r in _RGB_CORNERS if r != (0, 100, 0)] + [(10, 98.5, 3)]
    f = K.reference_not_device(tmp_path / "c.ti3",
                               _ti2(tmp_path / "c.ti2", rows))
    assert f.id == "M-CAMPRINT-REF-NOT-DEVICE"
    assert f.values == {"why": "corner", "colours": ("green",)}


def test_verification_through_profile_and_no_ti2(tmp_path):
    ti2 = _ti2(tmp_path / "c.ti2", _RGB_CORNERS)
    assert K.reference_not_device(tmp_path / "c-verify.ti3", ti2).values == \
        {"why": "verification"}
    v = _ti2(tmp_path / "v.ti2", _RGB_CORNERS, verify=True)
    assert K.reference_not_device(v, ti2).values == {"why": "verification"}
    (tmp_path / "p.print.json").write_text(
        json.dumps({"colour": "through-profile"}), encoding="utf-8")
    assert K.reference_not_device(tmp_path / "p.ti3", ti2).values == \
        {"why": "through-profile"}
    assert K.reference_not_device(tmp_path / "x.ti3", None).values == \
        {"why": "no-ti2"}


def test_cmyk_corners(tmp_path):
    corners = list(K._corners("CMYK").values())
    ti2 = _ti2(tmp_path / "k.ti2", corners, kind="CMYK")
    assert K.reference_not_device(tmp_path / "k.ti3", ti2) is None


def test_patch_count_bands():
    assert K.few_patches(99).id == "M-CAMPRINT-FEW-PATCHES"
    assert K.few_patches(100).id == "M-CAMPRINT-FEW-PATCHES-MILD"
    assert K.few_patches(199).id == "M-CAMPRINT-FEW-PATCHES-MILD"
    assert K.few_patches(200) is None


def test_other_paper_only_when_both_name_one():
    assert K.other_paper("Premium Glossy", " premium  glossy ") is None
    assert K.other_paper("", "Matte") is None
    f = K.other_paper("Premium Glossy", "Matte")
    assert f.id == "M-CAMPRINT-OTHER-PAPER"
    assert f.values == {"ref_paper": "Premium Glossy", "this_paper": "Matte"}


def test_photo_checks():
    assert K.halogen(R.LIGHT_HALOGEN, None).id == "M-CAMPRINT-HALOGEN"
    assert K.halogen("daylight", 17).id == "M-CAMPRINT-HALOGEN"
    assert K.halogen("daylight", 1) is None
    assert K.exposure((0.98, 0.9, 0.8), 1.0).id == "M-CAMPRINT-CLIPPED"
    assert K.exposure((0.2, 0.24, 0.1), 1.0).values == {"pct": 24}
    assert K.exposure((0.6, 0.7, 0.5), 1.0) is None
    assert K.light_changed((1, 2, 1.5), (1.02, 2, 1.52)) is None
    assert K.light_changed((1, 2, 1.5), (1.1, 2, 1.5)).values == {"pct": 10.0}
    assert K.patch_pixels([(30, 40), (19.6, 25)]).values == {"px": 19}
    assert K.patch_pixels([(30, 40)]) is None


def test_fall_off_checks():
    from workflow import fall_off
    assert K.no_fall_off(fall_off.OFF).id == "M-CAMPRINT-NO-FALLOFF"
    assert K.no_fall_off("") is not None
    assert K.no_fall_off("sheet") is None
    assert K.fall_off_differs("sheet", "sheet") is None
    assert K.fall_off_differs("sheet", "").values == {"ref_mode": "sheet",
                                                      "this_mode": "off"}


def test_brighteners_outside_and_stale():
    assert K.optical_brighteners((96, 1, -6)).id == "M-CAMPRINT-OBA"
    assert K.optical_brighteners((96, 0, -2)) is None
    ref = np.array([[50, 60 * math.cos(h), 60 * math.sin(h)]
                    for h in np.linspace(0, 2 * math.pi, 48)]
                   + [[10, 0, 0], [95, 0, 0]])
    inside = ref * [1, 0.8, 0.8] + [0, 0, 0]
    assert K.outside_reference(inside, ref) is None
    out = np.vstack([inside, ref[:5] * [1, 1.3, 1.3]])
    assert K.outside_reference(out, ref).values == {"n": 5}
    assert K.stale(True, "2").values == {"run": "2"}
    assert K.stale(False, "2") is None


# -------------------------------------------------------------- reference
def _ref_files(run_dir: Path, stem="chart", created="2026-12-13T10:00:00",
               ti3_text="measured"):
    (run_dir / f"{stem}.ti3").write_text(ti3_text, encoding="utf-8")
    R.camera_dir(run_dir).mkdir(parents=True, exist_ok=True)
    R.reference_icc(run_dir, stem).write_bytes(b"icc" + created.encode())
    R.write_record(R.reference_record(run_dir, stem), {
        "created": created, "run_uid": "u-" + run_dir.name,
        "reference_ti3": f"{stem}.ti3",
        "ti3_sha256": R.sha256_of(run_dir / f"{stem}.ti3")})


def test_references_are_found_newest_first_and_go_stale(tmp_path):
    proj = tmp_path / "Proj"
    for n, when in (("run1", "2026-12-13T10:00:00"),
                    ("run3", "2026-12-13T12:00:00")):
        (proj / "runs" / n).mkdir(parents=True)
        _ref_files(proj / "runs" / n, created=when)
    (proj / "runs" / "run2").mkdir()
    refs = R.find_references(proj)
    assert [r.run_id for r in refs] == ["run3", "run1"]
    assert not R.is_stale(refs[0])
    (proj / "runs" / "run3" / "chart.ti3").write_text("again",
                                                      encoding="utf-8")
    assert R.is_stale(refs[0])
    tag = R.reference_tag(refs[1])
    assert tag.startswith("Proj/run1 u-run1 ") and len(tag.split()[-1]) == 12
    by_hand = R.reference_from_icc(refs[1].icc)
    assert by_hand.run_id == "run1" and by_hand.run_dir == proj / "runs" / "run1"
    assert R.reference_from_icc(tmp_path / "other.icc") is None


def test_a_reference_without_its_profile_is_not_listed(tmp_path):
    run = tmp_path / "P" / "runs" / "run1"
    run.mkdir(parents=True)
    _ref_files(run)
    R.reference_icc(run, "chart").unlink()
    assert R.find_references(tmp_path / "P") == []


def test_setup_comparison():
    ref = R.photo_setup(SimpleNamespace(
        make="Canon", model="EOS R5", lens_model="RF 100mm", focal_mm=100,
        f_number=8, iso=100, exposure_s=1 / 60, light_source=None),
        "daylight")
    same = dict(ref)
    c = R.compare_setup(ref, same)
    assert c.differs == () and c.notes == () and not c.no_exif
    assert c.ev_brighter == pytest.approx(0.0)
    brighter = dict(ref, exposure_s=1 / 30, f_number=9, focal_mm=120)
    c = R.compare_setup(ref, brighter)
    assert c.ev_brighter == pytest.approx(1 - 2 * math.log2(9 / 8))
    assert set(c.notes) == {"focal"}       # 9 vs 8 is a third of a stop
    other = dict(ref, model="EOS R6", lens="RF 50mm", light="halogen")
    assert set(R.compare_setup(ref, other).differs) == {
        "camera", "lens", "light"}
    assert R.compare_setup(ref, dict(ref, light="")).differs == ()
    assert R.compare_setup(ref, R.photo_setup(None, "daylight")).no_exif
    assert R.describe_setup(ref, lambda k: k.title()) == \
        "Canon EOS R5, RF 100mm, 100 mm, f/8, Daylight"


# ----------------------------------------------------------------- values
def test_exposure_scale_ways():
    assert V.exposure_scale((50, 60, 40), (100, 120, 80), 1.0, True) == \
        (0.5, "paper")
    assert V.exposure_scale((50, 60, 40), (100, 120, 80), 1.0, False) == \
        (0.5, "exif")
    assert V.exposure_scale(None, None, None, True) == (1.0, "none")


def test_the_measurement_keeps_the_chart_rows_and_says_camera(tmp_path):
    ti2 = _ti2(tmp_path / "c.ti2", _RGB_CORNERS)
    xyz = {f"A{i + 1}": (10.0 * i, 11.0 * i, 12.0 * i) for i in range(8)}
    del xyz["A3"]                            # not read: left out
    out, n = V.write_printer_ti3(ti2, xyz, tmp_path / "run" / "c.ti3",
                                 reference_tag='P/run1 "u" abc')
    assert n == 7
    text = out.read_text(encoding="utf-8")
    assert 'COLOR_REP "iRGB_XYZ"' in text
    assert V.measured_with_camera(out)
    assert V.read_keyword(out, V.CAMERA_REFERENCE) == "P/run1 _u_ abc"
    kind, ids, rows = K.read_device_values(out)
    assert kind == "RGB" and "A3" not in ids and len(rows) == 7
    assert rows[1] == (0.0, 0.0, 0.0)
    assert not V.measured_with_camera(ti2)


def test_camera_rgb_round_trips_through_the_fall_off_reader(tmp_path):
    p = V.write_camera_rgb_ti3(tmp_path / "cam.ti3", ["A1", "A2"],
                               [(10, 20, 30), (40.5, 50.25, 60)])
    got = V.read_camera_rgb(p)
    assert got["A1"] == pytest.approx((10, 20, 30))
    assert got["A2"] == pytest.approx((40.5, 50.25, 60))


# ------------------------------------------------------------- photo EXIF
def test_photo_exif_reads_exposure_iso_and_light(tmp_path):
    from tests.camera_printer.sim import render
    from workflow import photo_exif
    img = np.full((8, 8, 3), 1000.0)
    dng = render.write_dng(tmp_path / "x.dng", img, exif={
        "exposure_s": 1 / 125, "f_number": 8, "iso": 200, "light_source": 17,
        "focal_mm": 50, "lens": "Sim 50mm"})
    info = photo_exif.read_photo_info(dng)
    assert info.exposure_s == pytest.approx(1 / 125)
    assert info.iso == 200 and info.light_source == 17
    assert info.f_number == pytest.approx(8)
