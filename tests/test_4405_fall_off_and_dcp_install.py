"""4.3.105: light fall-off correction (inside the frame for camera photos
Beta), the light check's pointer to it, "Install DCP (Lightroom / Camera
Raw)" (the DCP Beta) with its help per program, and the corner advice of
Check alignment taken from the patch fit.

Pinned here:

* the surface fit and the two ways of correcting recover a known fall-off;
  a white sheet that cannot be used is refused, each for its own reason;
* the corrected ``.ti3`` keeps every byte but the corrected values;
* OFF CHANGES NOTHING: with the Beta off there is no row and the read is
  not touched; with it on and set to Off, the same;
* the setting is kept by Save as Defaults and reset by Restore defaults;
* the DCP button exists only with the DCP Beta, is shown only after a build
  that wrote a DCP, renames Install to "Install ICC profile", and installs
  only into the suite's sandbox folder;
* the corner advice from the fit names the corner that was moved, the way
  back, for every corner and direction.
"""
from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QSettings                        # noqa: E402

from core.settings import AppSettings                     # noqa: E402
from workflow import fall_off as fo                       # noqa: E402
from workflow.camera_frame import support as cf           # noqa: E402


# ------------------------------------------------------------ the fit itself
def _grid(n=21, m=25, size=200.0):
    return {f"P{i}_{j}": (size * i / (n - 1), size * j / (m - 1))
            for i in range(n) for j in range(m)}


def _vignette(x, y, loss=0.25, size=200.0):
    u, v = (x - size / 2) / (size / 2), (y - size / 2) / (size / 2)
    return 1.0 - loss * (u * u + v * v) / 2.0


def _read(pos, level=0.8, loss=0.25, linear=True):
    return {k: tuple(fo.from_linear(level * _vignette(x, y, loss), linear)
                     for _c in range(3)) for k, (x, y) in pos.items()}


@pytest.mark.parametrize("linear", [True, False])
def test_the_frame_way_evens_out_a_known_fall_off(linear):
    pos = _grid()
    dev = _read(pos, linear=linear)
    edge = [k for k, (x, y) in pos.items()
            if x in (0.0, 200.0) or y in (0.0, 200.0)
            or abs(x - 100) < 1 or abs(y - 100) < 5]
    got = fo.from_frame(edge, pos, dev, linear)
    assert abs(got.corner_loss_pct - 25.0) < 0.5
    for k, (x, y) in pos.items():
        fixed = fo.to_linear(dev[k][0], linear) * got.gains[k][0]
        assert abs(fixed - 0.8) < 0.8 * 0.002, k


def test_the_sheet_way_evens_out_a_known_fall_off():
    pos = _grid()
    got = fo.from_sheet(_read(pos, level=0.7), pos, True)
    assert abs(got.corner_loss_pct - 25.0) < 0.5
    assert got.points == len(pos)


def test_too_few_whites_are_refused():
    pos = _grid()
    with pytest.raises(fo.FallOffError) as e:
        fo.from_frame(list(pos)[:3], pos, _read(pos), True)
    assert e.value.code == "too-few-whites" and e.value.values["n"] == 3


@pytest.mark.parametrize("make,code", [
    (lambda pos: {k: (100.0, 100.0, 100.0) for k in pos}, "sheet-clipped"),
    (lambda pos: _read(pos, level=0.01), "sheet-dark"),
    (lambda pos: {k: (v[0] * (1.3 if i % 7 == 0 else 1.0),) * 3
                  for i, (k, v) in enumerate(_read(pos, level=0.5).items())},
     "sheet-not-plain"),
    (lambda pos: {}, "sheet-unreadable"),
])
def test_a_white_sheet_that_cannot_be_used_is_refused(make, code):
    pos = _grid()
    with pytest.raises(fo.FallOffError) as e:
        fo.from_sheet(make(pos), pos, True)
    assert e.value.code == code


def test_too_much_fall_off_is_not_corrected():
    pos = _grid()
    with pytest.raises(fo.FallOffError) as e:
        fo.from_sheet(_read(pos, loss=0.6), pos, True)
    assert e.value.code == "too-much"


def test_a_sheet_of_another_size_or_turned_is_refused(tmp_path):
    import numpy as np
    import tifffile
    a, b, c = tmp_path / "a.tif", tmp_path / "b.tif", tmp_path / "c.tif"
    tifffile.imwrite(a, np.zeros((40, 30, 3), np.uint8))
    tifffile.imwrite(b, np.zeros((30, 40, 3), np.uint8))
    tifffile.imwrite(c, np.zeros((41, 30, 3), np.uint8))
    fo.check_sheet_matches(a, a)
    for other, code in ((b, "sheet-turned"), (c, "sheet-size")):
        with pytest.raises(fo.FallOffError) as e:
            fo.check_sheet_matches(other, a)
        assert e.value.code == code


TI3 = """CTI3

DESCRIPTOR "Argyll Calibration Target chart information 3"
CREATED "Sat Dec 12 16:16:20 2026"

NUMBER_OF_FIELDS 7
BEGIN_DATA_FORMAT
SAMPLE_ID XYZ_X XYZ_Y XYZ_Z RGB_R RGB_G RGB_B
END_DATA_FORMAT

NUMBER_OF_SETS 2
BEGIN_DATA
A01 86.73482 90.29068 74.35043 77.66959 79.56469 83.06942
A02 1.442210 1.498570 1.239420 9.597483 9.925081 10.58954
END_DATA
"""


def test_the_corrected_ti3_changes_only_the_corrected_values(tmp_path):
    p = tmp_path / "r.ti3"
    p.write_text(TI3, encoding="utf-8")
    n = fo.write_corrected_ti3(p, {"A1": (1.1, 1.1, 1.1)}, True)
    assert n == 1
    got = p.read_text(encoding="utf-8").splitlines()
    want = TI3.splitlines()
    diff = [i for i, (a, b) in enumerate(zip(got, want)) if a != b]
    assert len(got) == len(want) and len(diff) == 1
    assert got[diff[0]].startswith("A01 86.73482 90.29068 74.35043 85.43655 ")
    assert fo.read_ti3_rgb(p)["A2"] == (9.597483, 9.925081, 10.58954)


# ---------------------------------------------------------------- the window
class _Runner:
    is_running = False

    def run(self, *a, **k):
        raise AssertionError("no Argyll in this test")


def _settings(tmp_path, **values) -> AppSettings:
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "t.ini"), QSettings.Format.IniFormat)
    for k, v in values.items():
        s.set(k, v)
    return s


@pytest.fixture
def frame_beta():
    cf.set_enabled_for_this_process(True)
    yield
    cf.set_enabled_for_this_process(None)


@pytest.fixture
def frame_beta_off():
    cf.set_enabled_for_this_process(False)
    yield
    cf.set_enabled_for_this_process(None)


def _dialog(tmp_path, **values):
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    return _camera_entry(
        ScannerProfileDialog(_Runner(), _settings(tmp_path, **values)))


def _camera_entry(d):
    """4.3.112: with the camera Beta on, the camera rows belong to the camera
    entries; the window opens on the scanner's everyday entry, so these
    tests choose the camera's (same everyday setup)."""
    if d._scenario_combo.findData("camera_everyday") >= 0:
        d._select_scenario("camera_everyday")
    return d


def _job(tmp_path):
    ti3 = tmp_path / "read.ti3"
    ti3.write_text(TI3, encoding="utf-8")
    cht = tmp_path / "c.cht"
    cht.write_text("", encoding="utf-8")
    params = SimpleNamespace(is_printer=False, out_ti3=ti3, cht=cht,
                             scan_tif=tmp_path / "x.tif", corners=None,
                             perspective=True)
    return {"kind": "scanin", "params": params, "page": 1, "shot": 1}


def test_with_the_beta_off_there_is_no_row_and_no_correction(
        qapp, tmp_path, frame_beta_off):
    d = _dialog(tmp_path)
    try:
        assert d._fall_off_box is None
        assert d._fall_off_mode() == fo.OFF
        job = _job(tmp_path)
        before = job["params"].out_ti3.read_bytes()
        d._correct_fall_off(job)
        assert job["params"].out_ti3.read_bytes() == before
        assert d._fall_off_hint([], {}, {}, False) == ""
    finally:
        d.deleteLater()


def test_with_the_beta_on_and_off_chosen_the_read_is_not_touched(
        qapp, tmp_path, frame_beta):
    d = _dialog(tmp_path)
    try:
        assert d._fall_off_box is not None
        assert d._fall_off.currentData() == fo.OFF
        job = _job(tmp_path)
        before = job["params"].out_ti3.read_bytes()
        d._correct_fall_off(job)
        assert job["params"].out_ti3.read_bytes() == before
    finally:
        d.deleteLater()


def test_the_choice_is_saved_as_a_default_and_restored(
        qapp, tmp_path, frame_beta):
    d = _dialog(tmp_path)
    try:
        d._fall_off.setCurrentIndex(d._fall_off.findData(fo.SHEET))
        assert not d._fall_off_sheet_row.isHidden()
        d._save_defaults_clicked()
        assert d._settings.get(fo.SETTING) == fo.SHEET
        d._restore_defaults_clicked()
        assert d._fall_off.currentData() == fo.OFF
        assert d._fall_off_sheet_row.isHidden()
    finally:
        d.deleteLater()
    again = _dialog(tmp_path / "x", **{fo.SETTING: fo.SHEET})
    try:
        assert again._fall_off.currentData() == fo.SHEET
    finally:
        again.deleteLater()


def test_from_the_frame_is_only_offered_for_a_chart_with_one(
        qapp, tmp_path, frame_beta):
    d = _dialog(tmp_path)
    try:
        item = d._fall_off.model().item(d._fall_off.findData(fo.FRAME))
        d._layout = {"patches": []}
        d._sync_fall_off_rows()
        assert not item.isEnabled()
        d._layout = {"edge_frame": {"mode": "measured", "patches": [
            {"loc": "A1", "colour": "white", "page": 0}]}}
        d._sync_fall_off_rows()
        assert item.isEnabled()
    finally:
        d.deleteLater()


def test_the_sheet_way_without_a_sheet_does_not_build(
        qapp, tmp_path, frame_beta):
    d = _dialog(tmp_path)
    try:
        d._fall_off.setCurrentIndex(d._fall_off.findData(fo.SHEET))
        d._set_busy(True)
        d._execute()
        assert "choose the photo of the plain white sheet first" in \
            d._log.toPlainText()
        assert not d._busy
    finally:
        d.deleteLater()


def test_the_light_check_points_to_the_correction_only_when_it_is_off(
        qapp, tmp_path, frame_beta):
    d = _dialog(tmp_path)
    try:
        pos = _grid()
        edge = [{"loc": k, "colour": "white"} for k, (x, y) in pos.items()
                if x in (0.0, 200.0) or y in (0.0, 200.0)
                or abs(x - 100) < 1]
        dev = _read(pos, loss=0.2)
        hint = d._fall_off_hint(edge, pos, dev, True)
        assert "20 % less light" in hint
        assert d._fall_off_hint(edge, pos, _read(pos, loss=0.03), True) == ""
        d._fall_off.setCurrentIndex(d._fall_off.findData(fo.SHEET))
        assert d._fall_off_hint(edge, pos, dev, True) == ""
    finally:
        d.deleteLater()


def test_the_frame_way_corrects_the_read_in_the_window(
        qapp, tmp_path, frame_beta, monkeypatch):
    d = _dialog(tmp_path)
    try:
        d._fall_off.setCurrentIndex(d._fall_off.findData(fo.FRAME))
        job = _job(tmp_path)
        pos = {"A1": (0.0, 0.0), "A2": (100.0, 100.0)}
        monkeypatch.setattr(fo, "cht_positions", lambda _c: pos)
        monkeypatch.setattr(d, "_fall_off_white_ids", lambda _p: ["A1"])
        monkeypatch.setattr(fo, "from_frame", lambda *a: fo.Correction(
            18.0, 22.0, 30, {"A1": (1.2, 1.2, 1.2)}))
        d._correct_fall_off(job)
        text = d._log.toPlainText()
        assert "the corners of the chart got 18 % less light" in text
        assert "the sRGB curve" in text      # an untagged TIFF, not a raw read
        assert fo.read_ti3_rgb(job["params"].out_ti3)["A1"][0] > 77.67
    finally:
        d.deleteLater()


# ------------------------------------------------------------- install DCP
def test_the_dcp_install_folder(monkeypatch):
    from core import platform_paths as pp
    monkeypatch.delenv(pp.DCP_INSTALL_ENV, raising=False)
    monkeypatch.setattr(pp, "is_windows", lambda: False)
    monkeypatch.setattr(pp, "is_macos", lambda: True)
    assert pp.dcp_install_dir() == (Path.home() / "Library" / "Application Support"
                                    / "Adobe" / "CameraRaw" / "CameraProfiles")
    monkeypatch.setattr(pp, "is_macos", lambda: False)
    monkeypatch.setattr(pp, "is_windows", lambda: True)
    monkeypatch.setenv("APPDATA", r"C:\Users\x\AppData\Roaming")
    assert str(pp.dcp_install_dir()).replace("\\", "/").endswith(
        "Adobe/CameraRaw/CameraProfiles")
    monkeypatch.setattr(pp, "is_windows", lambda: False)
    assert pp.dcp_install_dir() is None             # Linux: no button


def test_no_dcp_button_without_the_dcp_beta(qapp, tmp_path):
    d = _dialog(tmp_path)
    try:
        assert d._install_dcp_btn is None
        d._last_profile = tmp_path / "p.icc"
        d._offer_install(False)
        from core.i18n import tr
        assert d._install_btn.text() == tr("Install profile")
    finally:
        d.deleteLater()


def _built(tmp_path):
    icc = tmp_path / "Cam.icc"
    icc.write_bytes(b"icc")
    dcp = tmp_path / "Cam.dcp"
    dcp.write_bytes(b"dcp")
    return icc, dcp


def test_the_dcp_button_appears_after_a_build_that_wrote_one(
        qapp, tmp_path, monkeypatch):
    d = _dialog(tmp_path, camera_profiles_beta=True)
    try:
        b = d._install_dcp_btn
        assert b is not None and b.isHidden()
        icc, dcp = _built(tmp_path)
        d._last_profile = icc
        d._dcp_written = None
        d._offer_install(False)
        assert b.isHidden()
        d._dcp_written = dcp
        d._offer_install(False)
        assert not b.isHidden()
        assert d._install_btn.text() == "Install ICC profile"
        d._offer_install(True)
        assert d._install_btn.text() == "Install ICC Profile Anyway"
    finally:
        d.deleteLater()


def test_install_dcp_copies_into_the_sandbox_and_asks_before_replacing(
        qapp, tmp_path, monkeypatch):
    from core.platform_paths import dcp_install_dir
    folder = dcp_install_dir()
    assert "Adobe" not in folder.parts           # the suite's sandbox
    d = _dialog(tmp_path, camera_profiles_beta=True)
    try:
        icc, dcp = _built(tmp_path)
        d._last_profile, d._dcp_written = icc, dcp
        asked = []
        import ui.install_profile as ip
        real = ip.ask_install_path

        def ask(parent, dest):
            asked.append(Path(dest).exists())
            return None if Path(dest).exists() else real(parent, dest)

        monkeypatch.setattr(ip, "ask_install_path", ask)
        target = folder / dcp.name
        target.unlink(missing_ok=True)
        d._install_dcp()
        assert target.read_bytes() == dcp.read_bytes()
        assert "Restart Lightroom or Photoshop" in d._log.toPlainText()
        dcp.write_bytes(b"newer")
        d._install_dcp()                         # exists: asked, cancelled
        assert asked == [False, True]
        assert target.read_bytes() == b"dcp"
    finally:
        d.deleteLater()


def test_the_dcp_help_names_every_program():
    from workflow import dcp_texts
    body = dcp_texts.format_help()[1]
    for word in ("Lightroom Classic", "Camera Raw", "RawTherapee",
                 "Capture One", "No color correction", "Linear Response",
                 "darktable", "color calibration",
                 "Install DCP (Lightroom / Camera Raw)"):
        assert word in body, word
    assert "—" not in dcp_texts.programs_help()


def test_the_dcp_help_mentions_the_correction_only_with_the_frame_beta(
        frame_beta_off):
    from workflow import dcp_texts
    assert "Light fall-off correction" not in dcp_texts.format_help()[1]
    cf.set_enabled_for_this_process(True)
    assert "Light fall-off correction" in dcp_texts.format_help()[1]


# ------------------------------------------- Check alignment's corner advice
SQUARE = [(0.0, 0.0), (1000.0, 0.0), (1000.0, 800.0), (0.0, 800.0)]
NAMES = ["top-left", "top-right", "bottom-right", "bottom-left"]


@pytest.mark.parametrize("corner", range(4))
@pytest.mark.parametrize("dx,dy", [(1, 0), (-1, 0), (0, 1), (0, -1),
                                   (1, 1), (-1, -1), (1, -1), (-1, 1)])
def test_the_advice_from_the_fit_names_the_moved_corner_and_the_way_back(
        corner, dx, dy):
    """The guide driver on 4.3.104: the top-left corner dragged right and
    down read "drag the bottom-left corner down a little"."""
    from workflow.placement_probe import corner_hint_from_fit
    placed = [list(c) for c in SQUARE]
    placed[corner][0] += 30 * dx
    placed[corner][1] += 30 * dy
    got = corner_hint_from_fit([tuple(c) for c in placed], SQUARE, 50.0)
    way = "-".join(w for w in (("up" if dy > 0 else "down") if dy else "",
                               ("left" if dx > 0 else "right") if dx else "")
                   if w)
    assert got == ([NAMES[corner]], way)


def test_the_advice_from_the_fit_for_a_whole_edge_and_for_nothing():
    from workflow.placement_probe import corner_hint_from_fit
    placed = [(x, y - 20 if y > 0 else y) for x, y in SQUARE]   # bottom up
    names, way = corner_hint_from_fit(placed, SQUARE, 50.0)
    assert sorted(names) == ["bottom-left", "bottom-right"] and way == "down"
    assert corner_hint_from_fit(SQUARE, SQUARE, 50.0) is None


def test_far_off_grids_get_no_corner_named(qapp, tmp_path, monkeypatch):
    """The fit refuses (too far, or not seated): no corner is named, the
    window says the grid is too far off to tell (4.3.105 walkthrough,
    `tests/test_4405_walkthrough_fixes.py`)."""
    from ui.dialogs.scanin_dialog import ScannerProfileDialog as D
    import workflow.photo_fit as pf
    d = _dialog(tmp_path)
    try:
        asked = []

        def refuse(*a, **k):
            asked.append(1)
            return pf.RefineResult(reason="too-far-to-fit")

        monkeypatch.setattr(pf, "refine_corners", refuse)
        cht = tmp_path / "c.cht"
        cht.write_text(
            "BOXES 3\n  F _ _ 0 0 100 0 100 80 0 80\n"
            "  X 1 4 A B 10 10 0 0 10 10\n", encoding="utf-8")
        p = SimpleNamespace(corners=list(SQUARE), cht=cht,
                            scan_tif=tmp_path / "x.tif")
        from ui.dialogs.scanin_dialog import CORNER_HINT_FAR
        hint = d._corner_hint(p, None, ["A1"])
        assert hint == CORNER_HINT_FAR
        assert asked == [1]          # the fit was asked and refused
        text = D._flank_text("Page 1", None, ["A1"], SQUARE, hint)
        assert "too far off the patches to tell which corner to move" in text
        assert "drag the corners until every box sits inside its patch" in text
    finally:
        d.deleteLater()


@pytest.mark.slow
def test_no_wrong_corner_on_a_real_chart_photo(tmp_path):
    """ColorChecker SG made into a test picture: every corner, eight
    directions, from a quarter of a patch to two patches off. The advice
    names the moved corner and the way back, or no corner at all."""
    cht = Path("/Applications/Argyll/ref/ColorCheckerSG.cht")
    if not cht.is_file():
        pytest.skip("ArgyllCMS ref/ColorCheckerSG.cht not installed")
    from PIL import Image

    from core.text_io import read_text
    from workflow.cht_parser import parse_cht
    from workflow.photo_fit import patch_pitch_px, refine_corners
    from workflow.placement_probe import corner_hint_from_fit
    from workflow.scan_auto_align import expected_luminance
    from workflow.scan_placement import seated_verdict
    from workflow.standard_targets import demo_scan_layout, make_test_scan
    tif, cie = make_test_scan(cht, tmp_path)
    text = read_text(cht, lenient=True)
    boxes = parse_cht(text).patches
    ey = expected_luminance(text, cie)
    _sc, x0, y0, w, h, *_ = demo_scan_layout(text, boxes)
    truth = [(x0, y0), (x0 + w, y0), (x0 + w, y0 + h), (x0, y0 + h)]
    bbox = (min(b.x1 for b in boxes), min(b.y1 for b in boxes),
            max(b.x2 for b in boxes), max(b.y2 for b in boxes))
    pitch = patch_pitch_px(boxes, truth, bbox)
    size = Image.open(tif).size
    wrong = []
    for ci in range(4):
        for dx, dy in ((1, 0), (0, 1), (1, 1), (-1, -1)):
            for amt in (0.25, 0.7, 2.2):
                c = [list(p) for p in truth]
                c[ci][0] += dx * amt * pitch
                c[ci][1] += dy * amt * pitch
                c = [tuple(p) for p in c]
                fit = refine_corners(tif, boxes, c)
                if not fit.ok or not seated_verdict(
                        tif, boxes, fit.corners, expected_y=ey,
                        image_size=size)[0]:
                    continue
                got = corner_hint_from_fit(c, list(fit.corners), pitch)
                if got is None:
                    continue
                names, way = got
                # the way back is against the move: dragged right/down, the
                # advice says left/up (image y points down)
                back = {"left" if dx > 0 else "right" if dx < 0 else None,
                        "up" if dy > 0 else "down" if dy < 0 else None} - {None}
                if names != [NAMES[ci]] or not set(way.split("-")) <= back:
                    wrong.append((NAMES[ci], dx, dy, amt, got))
    assert not wrong, wrong


def test_the_fall_off_field_lines_up_with_the_dcp_fields(qapp, tmp_path,
                                                          frame_beta):
    """Seen on screen in French: the row's field stood 7 px left of the DCP
    rows above it (its own widget took the style's spacing, not the
    column's)."""
    d = _dialog(tmp_path, camera_profiles_beta=True)
    try:
        d.resize(1240, 936)
        d.show()
        qapp.processEvents()
        x = d._fall_off.mapTo(d, d._fall_off.rect().topLeft()).x()
        x_dcp = d._dcp_format.mapTo(d, d._dcp_format.rect().topLeft()).x()
        r = d._fall_off.mapTo(d, d._fall_off.rect().topRight()).x()
        r_dcp = d._dcp_format.mapTo(d, d._dcp_format.rect().topRight()).x()
        assert (x, r) == (x_dcp, r_dcp)
    finally:
        d.hide()
        d.deleteLater()


def test_a_ti3_with_windows_line_endings_keeps_them(tmp_path):
    p = tmp_path / "r.ti3"
    p.write_bytes(TI3.replace("\n", "\r\n").encode("utf-8"))
    fo.write_corrected_ti3(p, {"A2": (1.0, 1.0, 1.0)}, True)
    got = p.read_bytes()
    assert got.count(b"\r\n") == TI3.count("\n") and b"\r\r" not in got
    assert got == TI3.replace("\n", "\r\n").encode("utf-8")


def test_install_dcp_hides_itself_when_the_dcp_is_gone(qapp, tmp_path):
    d = _dialog(tmp_path, camera_profiles_beta=True)
    try:
        icc, dcp = _built(tmp_path)
        d._last_profile, d._dcp_written = icc, dcp
        d._offer_install(False)
        assert not d._install_dcp_btn.isHidden()
        dcp.unlink()
        d._install_dcp()
        assert d._install_dcp_btn.isHidden()
    finally:
        d.deleteLater()


def test_a_reading_process_never_imports_from_its_working_folder(tmp_path):
    """The raw reading process (and the LibRaw check) start with ``-c``, so
    the working folder is ``sys.path[0]``. A file there named like a module
    (a scratch ``numbers.py``, 4.4.05) was imported in its place and every
    raw read failed with that file's own TypeError. ChromIQ's folder now
    REPLACES that entry."""
    import inspect
    import subprocess
    import sys

    from workflow import libraw_capi, raw_read_job
    prog, args = raw_read_job.command()
    head = args[1].split("from workflow")[0]
    assert "sys.path[0] = sys.argv[1]" in head
    assert "sys.path[0] = sys.argv[1]" in inspect.getsource(
        libraw_capi.check_library)
    assert "sys.path.insert(0, sys.argv[1])" not in inspect.getsource(
        libraw_capi.check_library)
    (tmp_path / "numbers.py").write_text(
        "raise SystemExit('the scratch numbers.py was imported')\n",
        encoding="utf-8")
    out = subprocess.run(
        [prog, "-c", head + "import numpy, fractions; print('clean')",
         args[-1]], cwd=tmp_path, capture_output=True, text=True, encoding="utf-8",
        timeout=120)
    assert out.stdout.strip() == "clean", out.stderr[-500:]
