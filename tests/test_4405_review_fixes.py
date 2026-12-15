"""4.3.105 independent picture and flow review (2026-12-13): the fixes.

~/Desktop/ChromIQ-work/2026-12-12_review_4405/REVIEW.md. Pinned here:

* A2a: the Profile format help says that ChromIQ corrects neither lens
  distortion nor light fall-off only while the frame for camera photos beta
  is off; with it on it names the two rows that do (never both at once).
* A2b: the raw program help no longer sends Capture One, RawTherapee (ICC)
  or darktable users to the ICC profile built from ChromIQ's own raw read,
  which is not white balanced; a raw photo's read says so in one line.
* B1: after a fall-off correction, the light check said again after [DONE]
  leaves out its "uneven light, photograph again" sentences.
* B2: the light check calls the printed chart "chart", never "sheet".
* B3: "too much" from the frame way names the white-sheet way.
* B4: the frame way says when the light had spots it cannot even out.
* B5: EV beside the percent; barrel / pincushion; decimal marks.
* B6: Preferences' lens database box has an ⓘ naming Lensfun and its
  licence; the update result does not repeat the status line.
* B7: "too far off to tell" comes without the list of boxes.
* B8: the DCP saved line points to the Install DCP button where there is one.
* C1: lens distortion and light fall-off sit right under the photo.
"""
from __future__ import annotations

import math
import os
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QSettings                        # noqa: E402

from core.settings import AppSettings                     # noqa: E402
from workflow import fall_off as fo                       # noqa: E402
from workflow import measurement_messages as M            # noqa: E402
from workflow.camera_frame import support as cf           # noqa: E402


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


# ------------------------------------------------------------ A2a, the help
def test_the_format_help_says_does_not_correct_only_with_the_beta_off(
        frame_beta_off):
    from workflow import dcp_texts
    off = dcp_texts.format_help()[1]
    assert "ChromIQ does not correct lens distortion" in off
    assert "This window can correct" not in off
    cf.set_enabled_for_this_process(True)
    on = dcp_texts.format_help()[1]
    assert "ChromIQ does not correct" not in on
    # short since 4.3.106
    assert "even out the light toward the corners" in on
    assert "“Lens distortion”" in on and "“Light fall-off correction”" in on


def test_the_beta_off_format_help_bullets_are_the_old_text(frame_beta_off):
    """Off changes nothing: the bullet block is the very string it was, so
    its 13 translations still apply."""
    from workflow import dcp_texts
    bullets = dcp_texts._photo_bullets()
    assert bullets.startswith("• Photograph the chart in raw")
    assert ("• ChromIQ does not correct lens distortion or light that falls "
            "off toward the corners. On a chart with a frame for camera photos "
            "or a centre cross, the log says how even the light was after the "
            "chart has been read.\n") in bullets


# ------------------------------------------------------ A2b, raw programs
def test_no_raw_program_is_sent_to_the_raw_read_icc():
    from workflow import dcp_texts
    text = dcp_texts.programs_help()
    rt, c1, dt = (text.split("• RawTherapee")[1].split("•")[0],
                  text.split("• Capture One")[1].split("•")[0],
                  text.split("• darktable")[1])
    assert "use the DCP" in rt and "does not fit RawTherapee" in rt
    assert "white balance" in rt
    # Capture One: its own exported TIFF, as its profiling guides say (4.3.106:
    # the in-app text is short; the export settings are in the guide, pinned
    # in test_4406_capture_one_light_check_and_help.py)
    for word in ("No color correction", "Linear Response",
                 "TIFF exported by Capture One", "not from the raw file",
                 "does not fit"):
        assert word in c1, word
    # darktable: no ICC advice it cannot back up; its own chart tool instead
    assert "~/.config/darktable/color/in" not in dt
    assert "color calibration" in dt and "does not fit" in dt
    assert "—" not in text


def test_the_icc_paragraph_no_longer_names_capture_one_as_a_target():
    from workflow import dcp_texts
    body = dcp_texts.format_help()[1]
    assert "Use it in Capture One" not in body
    assert "does not fit Capture One, RawTherapee or darktable" in body


def test_a_raw_photo_read_says_which_programs_its_icc_fits():
    """The note is in the catalogue, proposed, and the window says it right
    after M-SCAN-RAW-READ."""
    import inspect

    from ui.dialogs import scanin_dialog
    assert not M.M_SCAN_RAW_ICC_NOTE.approved
    body = M.M_SCAN_RAW_ICC_NOTE.render()[1]
    assert "without white balance" in body and "Capture One" in body
    src = inspect.getsource(scanin_dialog.ScannerProfileDialog)
    at = src.index("M.M_SCAN_RAW_READ.render(")
    assert "M.M_SCAN_RAW_ICC_NOTE.render()" in src[at:at + 900]


# ------------------------------------------------ B1, the light check again
def test_after_a_correction_the_repeat_leaves_out_uneven_light(
        qapp, tmp_path, frame_beta):
    d = _dialog(tmp_path)
    try:
        uneven = "UNEVEN: photograph the chart again."
        d._light_verdicts = [(1, ["Exposure fine.", uneven]),
                             (2, ["Exposure fine.", uneven])]
        d._light_uneven = {1: {uneven}, 2: {uneven}}
        d._light_verdict_add(1, "Light fall-off correction (page 1): done.")
        d._fall_off_corrected_pages().add(1)
        d._log.clear()
        d._say_light_again()
        text = d._log.toPlainText()
        page1 = text.split("Light check, page 2")[0]
        page2 = text.split("Light check, page 2")[1]
        assert "measured before the light fall-off correction" in page1
        assert uneven not in page1
        assert "Exposure fine." in page1 and "done." in page1
        # page 2 was not corrected: said as before, uneven line and all
        assert uneven in page2
        assert "(said again from further up):" in page2
    finally:
        d.deleteLater()


def test_the_uneven_lines_are_the_ones_the_check_printed():
    from workflow.scan_read_check import (FrameEvenness, frame_evenness_lines,
                                          uneven_light_lines)
    res = FrameEvenness(
        whites=20, white_low=0.6, white_high=0.9, white_mean=0.8,
        worst_off=10.0, brighter_side="left", blacks=0, black_low=None,
        black_high=None, even=False, exposure="fine", source="frame",
        centre_mean=0.9, edge_mean=0.7, linear=True)
    lines = frame_evenness_lines(res, 1)
    un = uneven_light_lines(res)
    assert len(un) == 2 and all(u in lines for u in un)
    assert "left side was brighter" in un[0]


# --------------------------------------------------- B2, chart and sheet
def test_the_light_check_says_chart_and_never_sheet():
    texts = [v for k, v in vars(M).items() if k.startswith("_SCAN_LIGHT_")]
    flat = []
    for v in texts:
        flat += list(v.values()) if isinstance(v, dict) else [v]
    assert flat and not any("sheet" in t for t in flat)
    assert "sheet" not in M.M_SCAN_LIGHT_PARTS.title
    # the blank card keeps its name in the fall-off lines
    assert "white sheet" in M._SCAN_FALL_OFF_DONE_SHEET


# --------------------------------------------------- B3, B4, B5 fall-off
def test_too_much_from_the_frame_names_the_white_sheet_way():
    assert "From a photo of a plain white sheet" in \
        M._SCAN_FALL_OFF_TOO_MUCH_FRAME
    assert "white sheet" not in M._SCAN_FALL_OFF_TOO_MUCH


def _grid(n=21, m=15, w=200.0, h=140.0):
    return {f"P{i}_{j}": (w * i / (n - 1), h * j / (m - 1))
            for i in range(n) for j in range(m)}


def _whites(pos, w=200.0, h=140.0):
    return [k for k, (x, y) in pos.items()
            if (x in (0.0, w) or y in (0.0, h) or abs(x - w / 2) < 1
                or abs(y - h / 2) < 1)
            and round(x / 10 + y / 10) % 2 == 0]


def _light(x, y, hot=0.0, w=200.0, h=140.0):
    u, v = (x - w / 2) / (w / 2), (y - h / 2) / (h / 2)
    base = 1.0 - 0.3 * (u * u + v * v) / 2.0
    return base * (1.0 + hot * math.exp(-((x - 150) ** 2 + (y - 40) ** 2)
                                        / (2 * 25.0 ** 2)))


def test_the_frame_way_tells_smooth_light_from_light_with_a_spot():
    """Simulated frames: a smooth 30 % fall-off holds out under 2 %, a 25 %
    hot spot (the review's hot_frame) well over the warning limit."""
    pos = _grid()
    whites = _whites(pos)
    assert len(whites) >= fo.HELD_OUT_MIN_WHITES
    smooth = {k: (80 * _light(x, y),) * 3 for k, (x, y) in pos.items()}
    hot = {k: (80 * _light(x, y, hot=0.25),) * 3 for k, (x, y) in pos.items()}
    a = fo.from_frame(whites, pos, smooth, True)
    b = fo.from_frame(whites, pos, hot, True)
    assert a.left_pct is not None and a.left_pct < 2.0
    assert b.left_pct > fo.FRAME_LEFT_WARN_PCT
    assert not fo.frame_left_warns(a.left_pct, a.points)
    assert fo.frame_left_warns(b.left_pct, b.points)


def test_a_small_frame_with_strong_smooth_fall_off_is_not_called_spotty():
    """Review of the fix: under 40 whites the surface has six terms, and
    leaving a corner white out made a smooth 45 % fall-off read as spots.
    Corners are kept in, and the six-term limit is higher."""
    w, h = 140.0, 90.0
    pos = _grid(15, 10, w, h)
    whites = [k for k, (x, y) in pos.items()
              if (x in (0.0, w) or y in (0.0, h)) and
              round(x / 10 + y / 10) % 2 == 0]
    assert fo.HELD_OUT_MIN_WHITES <= len(whites) < 40

    def cos4(x, y, loss, hot=0.0):
        u, v = (x - w / 2) / (w / 2), (y - h / 2) / (h / 2)
        t2 = (1 - loss) ** -0.5 - 1
        base = 1 / (1 + t2 * (u * u + v * v) / 2) ** 2
        return base * (1.0 + hot * math.exp(
            -((x - 0.75 * w) ** 2 + (y - 0.3 * h) ** 2) / (2 * 17.0 ** 2)))
    for loss in (0.3, 0.45):
        smooth = {k: (80 * cos4(x, y, loss),) * 3 for k, (x, y) in pos.items()}
        c = fo.from_frame(whites, pos, smooth, True)
        assert not fo.frame_left_warns(c.left_pct, c.points), c.left_pct


def test_the_sheet_way_tells_no_held_out_number():
    pos = _grid()
    sheet = {k: (80 * _light(x, y),) * 3 for k, (x, y) in pos.items()}
    assert fo.from_sheet(sheet, pos, True).left_pct is None


def test_ev_is_the_photographers_number():
    assert fo.stops(0.5) == pytest.approx(1.0)
    assert fo.stops(2.0) == pytest.approx(1.0)
    assert fo.ev_text(1.0 - 0.49) == "1.0"
    assert fo.ev_text(1.96) == "1.0"


def test_ev_is_written_with_the_languages_decimal_mark(monkeypatch):
    import core.i18n as i18n
    monkeypatch.setattr(i18n, "_language", "ru")
    assert fo.ev_text(1.0 - 0.3) == "0,5"
    monkeypatch.setattr(i18n, "_language", "ja")
    assert fo.ev_text(1.0 - 0.3) == "0.5"


def test_the_frame_way_in_the_window_says_ev_and_warns_of_spots(
        qapp, tmp_path, frame_beta, monkeypatch):
    from tests.test_4405_fall_off_and_dcp_install import _job
    d = _dialog(tmp_path)
    try:
        d._fall_off.setCurrentIndex(d._fall_off.findData(fo.FRAME))
        job = _job(tmp_path)
        pos = {"A1": (0.0, 0.0), "A2": (100.0, 100.0)}
        monkeypatch.setattr(fo, "cht_positions", lambda _c: pos)
        monkeypatch.setattr(d, "_fall_off_white_ids", lambda _p: ["A1"])
        monkeypatch.setattr(fo, "from_frame", lambda *a: fo.Correction(
            50.0, 100.0, 30, {"A1": (1.2, 1.2, 1.2)}, left_pct=9.0))
        d._correct_fall_off(job)
        text = d._log.toPlainText()
        assert "50 % less light than its middle (about 1.0 EV)" in text
        assert "brightened by 100 %, about 1.0 EV" in text
        assert "as far as these white patches show the light" in text
        assert "differ by up to 9 %" in text
        assert 1 in d._fall_off_corrected_pages()
    finally:
        d.deleteLater()


def test_too_much_from_the_frame_way_in_the_window(
        qapp, tmp_path, frame_beta, monkeypatch):
    from tests.test_4405_fall_off_and_dcp_install import _job
    d = _dialog(tmp_path)
    try:
        d._fall_off.setCurrentIndex(d._fall_off.findData(fo.FRAME))
        monkeypatch.setattr(fo, "cht_positions", lambda _c: {})
        monkeypatch.setattr(d, "_fall_off_white_ids", lambda _p: ["A1"])

        def too_much(*a):
            raise fo.FallOffError("too-much", pct=60)

        monkeypatch.setattr(fo, "from_frame", too_much)
        d._correct_fall_off(_job(tmp_path))
        text = d._log.toPlainText()
        assert "about 60 % toward the corners" in text
        assert "From a photo of a plain white sheet" in text
        assert not d._fall_off_corrected_pages()
    finally:
        d.deleteLater()


def test_the_lens_lines_name_barrel_and_pincushion():
    from workflow import lens_window as L
    assert L._kind(-3.1) == "BARREL" and L._kind(1.2) == "PINCUSHION"
    for key in ("DONE_CHART_BARREL", "DONE_CHART_PINCUSHION",
                "DONE_LENS_BARREL", "DONE_LENS_PINCUSHION"):
        text = L.message(key, bend="0.08", pct="3.1", lens="RF35mm F1.8",
                         focal="35", px="40")
        assert ("barrel distortion of about 3.1 %" in text
                if "BARREL" in key else
                "pincushion distortion of about 3.1 %" in text), key
    for key in ("FALL_OFF_DONE_LENS", "FALL_OFF_DONE_LENS_FRAME"):
        assert "{gain}" in getattr(M, "_SCAN_LENS_" + key)
        assert "{stops}" in getattr(M, "_SCAN_LENS_" + key)


def test_lens_numbers_take_the_languages_decimal_mark(monkeypatch):
    import core.i18n as i18n
    from workflow import lens_window as L
    monkeypatch.setattr(i18n, "_language", "ru")
    assert "24,5" in L.lens_line("RF24-105mm", 24.5)
    text = L.message("DONE_CHART_BARREL", bend="0.08", pct="3.1")
    assert "0,08" in text and "3,1" in text and "0.08" not in text


# ------------------------------------------------- B6, the lens database box
def test_the_lens_database_box_has_an_info_naming_lensfun(qapp):
    from ui.lens_database_box import LensDatabaseBox
    from workflow import lens_window as L
    box = LensDatabaseBox()
    try:
        assert box.help_btn is not None
        title, body = L.database_help()
        for word in ("Lensfun", "CC BY-SA 3.0", "Licences",
                     "Update lens database", "lensfun.github.io",
                     "Open lens folder", "XML", "raw photos"):
            assert word in body, word
        assert "—" not in body
    finally:
        box.deleteLater()


def test_the_update_result_does_not_repeat_the_status_line():
    from workflow import lens_window as L
    done = L.update_result_text(SimpleNamespace(code="updated", lenses=1234,
                                                timestamp=1796650163))
    same = L.update_result_text(SimpleNamespace(code="up-to-date",
                                                timestamp=1796650163))
    assert "1234" not in done and "2026" not in done
    assert "2026" not in same


# ------------------------------------------------------ B7, corner advice
def test_too_far_off_comes_without_the_box_list():
    from ui.dialogs.scanin_dialog import CORNER_HINT_FAR
    from ui.dialogs.scanin_dialog import ScannerProfileDialog as D
    text = D._flank_text("Page 1", None, ["F6", "P10", "G4"], [],
                         CORNER_HINT_FAR)
    assert text.startswith("Page 1: the grid is too far off the patches")
    assert "F6" not in text and "Boxes on an edge" not in text


# ------------------------------------------------------------ B8, DCP saved
def test_the_dcp_saved_line_points_to_the_button():
    _t, body = M.M_SCAN_DCP_SAVED_INSTALL.render(
        path="x.dcp", camera="Canon EOS R5", light="D55", mean="0.5",
        max="1.2")
    assert "press “Install DCP (Lightroom / Camera Raw)” below" in body
    _t, old = M.M_SCAN_DCP_SAVED.render(
        path="x.dcp", camera="Canon EOS R5", light="D55", mean="0.5",
        max="1.2")
    assert "Install DCP" not in old          # Linux: no button, the ⓘ


# ------------------------------------------------------ C1, the row order
def test_lens_and_fall_off_sit_right_under_the_photo(qapp, tmp_path,
                                                      frame_beta):
    d = _dialog(tmp_path, camera_profiles_beta=True)
    try:
        d.resize(1240, 936)
        d.show()
        qapp.processEvents()

        def y(w):
            return w.mapTo(d, w.rect().topLeft()).y()

        scan, lens, fall = y(d._scan_field), y(d._lens), y(d._fall_off)
        # 4.3.109: the DCP rows joined the lens and fall-off rows in the
        # "For camera photos" group under the photo, so they come before the
        # profile type now
        assert scan < lens < fall < y(d._dcp_format) < y(d._ptype)
        # and on the left, beside the settings, not in the preview pane
        x = d._lens.mapTo(d, d._lens.rect().topLeft()).x()
        assert x < d._marquee.mapTo(d, d._marquee.rect().topLeft()).x()
    finally:
        d.hide()
        d.deleteLater()


def test_with_the_beta_off_the_panes_split_where_they_did(qapp, tmp_path,
                                                         frame_beta_off):
    d = _dialog(tmp_path)
    try:
        assert d._lens_box is None and d._fall_off_box is None
        assert d._right_first == d._photo_rows_at
    finally:
        d.deleteLater()


# --------------------------------------------- after the independent review
def test_capture_one_keeps_linear_response_and_builds_an_icc_only():
    from workflow import dcp_texts
    text = dcp_texts.programs_help()
    assert "set the Curve back to Auto" not in text
    assert "keep the Curve at “Linear Response”" in text
    assert "choose “ICC profile” as the Profile format" in text
    assert "with its usual white balance" in text


def test_the_lens_database_alone_keeps_the_light_advice_in_the_repeat():
    """Only the lens's own vignetting is corrected from the lens database:
    a lamp off to one side is still there, so the page is not marked."""
    import inspect
    from ui.dialogs import scanin_dialog as sd
    src = inspect.getsource(sd.ScannerProfileDialog)
    i = src.index('log.info("fall-off correction (%s): page %s, %d patches", '
                  'mode, page, n)')
    tail = src[i:i + 600]
    assert "if mode != LV.LENS:" in tail
    assert tail.index("if mode != LV.LENS:") < \
        tail.index("_fall_off_corrected_pages().add(page)")


def test_every_shot_of_an_averaged_page_adds_its_uneven_sentences():
    import inspect
    from ui.dialogs import scanin_dialog as sd
    src = inspect.getsource(sd.ScannerProfileDialog)
    assert ".setdefault(\n                page, set()).update(" \
        "uneven_light_lines(got))" in src
