"""4.3.105 on-screen walkthrough (2026-12-12/13): the fixes of its findings.

* Check alignment's corner advice named the OPPOSITE corner for a grid about
  a patch and a half off (8 of 8, French and English), and named all four
  corners for a corner dragged 0.4 of a patch sideways. Cause: Check
  alignment (`_alignment_verdicts`) read the advice off the flagged boxes
  alone (`flank_hint`); only the build's own check had been moved to the
  patch fit in 4.3.105. Now both take it from the fit, and when the fit says
  the grid is too far off to tell, no corner is named and the window says so
  (M-SCAN-CHECK-CORNERS-PARTS).
* "From a photo of a white sheet" took a sheet with a shadow on it (and made
  the colours worse) and a sheet taken under other light (11 % left in)
  without a word: the chart's own white frame and centre cross patches now
  have to agree after the correction (`fall_off.check_sheet_evens_whites`).
* The two lens database entries of the light fall-off list, greyed for a
  TIFF or JPEG, say why in their tooltip.
* The preview's tool row stays in view at the window's minimum height
  (`tests/scanner_button_probe.py::look_preview_row`, every language).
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

NAMES = ["top-left", "top-right", "bottom-right", "bottom-left"]
SQUARE = [(0.0, 0.0), (1000.0, 0.0), (1000.0, 800.0), (0.0, 800.0)]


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


# ------------------------------------------------- 1. the corner advice
def test_check_alignment_takes_its_corner_advice_from_the_fit(
        qapp, tmp_path, monkeypatch):
    """The walkthrough's cause: Check alignment never asked the fit."""
    import ui.dialogs.scanin_dialog as sd
    d = _dialog(tmp_path)
    try:
        ti3 = tmp_path / "a.ti3"
        ti3.write_text("x", encoding="utf-8")
        params = SimpleNamespace(out_ti3=ti3, corners=list(SQUARE),
                                 cht=tmp_path / "c.cht", pbase=tmp_path / "c",
                                 scan_tif=tmp_path / "x.tif")
        monkeypatch.setattr(d, "_read_expected_dicts",
                            lambda *a, **k: ({}, {"A1": 1.0}))
        monkeypatch.setattr(sd, "scan_reference_correlation", lambda _t: None)
        monkeypatch.setattr(sd, "locally_misaligned_groups", lambda *a, **k: [])
        monkeypatch.setattr(d, "_read_verdicts", lambda *a: [])
        report = SimpleNamespace(agreement_pct=100.0, offenders=[])
        monkeypatch.setattr(d, "_dense_report", lambda *a: report)
        monkeypatch.setattr(d, "_flank_offenders", lambda _r: ["A1", "B2"])
        asked = []

        def hint(p, rep, on_edge, exp):
            asked.append((p, rep, list(on_edge), exp))
            return sd.CORNER_HINT_FAR

        monkeypatch.setattr(d, "_corner_hint", hint)
        import workflow.placement_probe as pp
        monkeypatch.setattr(pp, "flank_hint", lambda *a: pytest.fail(
            "Check alignment read the advice off the flagged boxes alone"))
        out = "\n".join(d._alignment_verdicts(params, False, 0, 0))
        assert asked and asked[0][0] is params and asked[0][2] == ["A1", "B2"]
        assert asked[0][3] == {"A1": 1.0}
        assert "too far off the patches to tell which corner to move" in out
        assert "Auto align" in out
        for name in ("top-left", "top-right", "bottom-left", "bottom-right"):
            assert f"the {name} corner" not in out
    finally:
        d.deleteLater()


@pytest.mark.parametrize("reason,want", [
    ("too-far-to-fit", "far"), ("unreadable", None),
    ("grid-outside-the-image", None)])
def test_a_fit_that_cannot_tell_names_no_corner(qapp, tmp_path, monkeypatch,
                                                reason, want):
    import ui.dialogs.scanin_dialog as sd
    import workflow.photo_fit as pf
    d = _dialog(tmp_path)
    try:
        monkeypatch.setattr(pf, "refine_corners",
                            lambda *a, **k: pf.RefineResult(reason=reason))
        cht = tmp_path / "c.cht"
        cht.write_text(
            "BOXES 3\n  F _ _ 0 0 100 0 100 80 0 80\n"
            "  X 1 4 A B 10 10 0 0 10 10\n", encoding="utf-8")
        p = SimpleNamespace(corners=list(SQUARE), cht=cht,
                            scan_tif=tmp_path / "x.tif")
        got = d._corner_hint(p, None, ["A1"])
        assert got == (sd.CORNER_HINT_FAR if want == "far" else None)
    finally:
        d.deleteLater()


def test_a_fit_that_is_not_seated_names_no_corner(qapp, tmp_path,
                                                  monkeypatch):
    import ui.dialogs.scanin_dialog as sd
    import workflow.photo_fit as pf
    import workflow.scan_placement as sp
    import numpy as np
    import tifffile
    d = _dialog(tmp_path)
    try:
        tif = tmp_path / "x.tif"
        tifffile.imwrite(tif, np.zeros((80, 100, 3), np.uint8))
        monkeypatch.setattr(pf, "refine_corners", lambda *a, **k:
                            pf.RefineResult(corners=list(SQUARE)))
        monkeypatch.setattr(sp, "seated_verdict",
                            lambda *a, **k: (False, "not-seated"))
        cht = tmp_path / "c.cht"
        cht.write_text(
            "BOXES 3\n  F _ _ 0 0 100 0 100 80 0 80\n"
            "  X 1 4 A B 10 10 0 0 10 10\n", encoding="utf-8")
        p = SimpleNamespace(corners=list(SQUARE), cht=cht, scan_tif=tif)
        assert d._corner_hint(p, None, ["A1"]) == sd.CORNER_HINT_FAR
    finally:
        d.deleteLater()


def test_the_far_text_is_the_catalogues_and_names_no_corner():
    from ui.dialogs.scanin_dialog import CORNER_HINT_FAR
    from ui.dialogs.scanin_dialog import ScannerProfileDialog as D
    from workflow import measurement_messages as M
    text = D._flank_text("Target", None, ["A1"], SQUARE, CORNER_HINT_FAR)
    # the page and the catalogue's line, without the list of boxes (4.3.105
    # review B7)
    assert text == M._SCAN_CHECK_CORNERS_FAR.format(w="Target")
    assert "corner to move" in text
    for name in NAMES:
        assert f"the {name} corner" not in text
    assert "—" not in M._SCAN_CHECK_CORNERS_FAR
    # the other answers are unchanged
    assert "To fix it, drag the top-left corner down" in D._flank_text(
        "Target", None, ["A1"], SQUARE, (["top-left"], "down"))
    assert "Drag the corners until every box sits inside its patch" in \
        D._flank_text("Target", None, ["A1"], SQUARE, None)


@pytest.mark.slow
def test_no_wrong_corner_from_check_alignment_on_a_real_chart_photo(
        qapp, tmp_path, monkeypatch):
    """ColorChecker SG made into a test picture, one corner moved in eight
    directions by 0.4, 1.0 and 1.5 patches, through the dialog's own
    `_corner_hint`: the advice names the moved corner and the way back, or
    says the grid is too far off, or names nothing; never another corner."""
    cht = Path("/Applications/Argyll/ref/ColorCheckerSG.cht")
    if not cht.is_file():
        pytest.skip("ArgyllCMS ref/ColorCheckerSG.cht not installed")
    import ui.dialogs.scanin_dialog as sd
    import workflow.scanin_runner as sr
    from core.text_io import read_text
    from workflow.cht_parser import parse_cht
    from workflow.photo_fit import patch_pitch_px
    from workflow.scan_auto_align import expected_luminance
    from workflow.standard_targets import demo_scan_layout, make_test_scan
    # the bundled .cht holds the full patch boxes already
    monkeypatch.setattr(sr, "sample_margin_inverse", lambda *a: 0.0)
    tif, cie = make_test_scan(cht, tmp_path)
    text = read_text(cht, lenient=True)
    boxes = parse_cht(text).patches
    ey = expected_luminance(text, cie)
    _sc, x0, y0, w, h, *_ = demo_scan_layout(text, boxes)
    truth = [(x0, y0), (x0 + w, y0), (x0 + w, y0 + h), (x0, y0 + h)]
    bbox = (min(b.x1 for b in boxes), min(b.y1 for b in boxes),
            max(b.x2 for b in boxes), max(b.y2 for b in boxes))
    pitch = patch_pitch_px(boxes, truth, bbox)
    # a chart without fiducials: the corners are the patch area's
    plain = tmp_path / "plain.cht"
    plain.write_text("\n".join(ln for ln in text.splitlines()
                               if not ln.strip().startswith("F ")),
                     encoding="utf-8")
    d = _dialog(tmp_path)
    wrong, said = [], {"far": 0, "right": 0, "none": 0}
    try:
        for ci in range(4):
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1),
                           (1, 1), (-1, -1), (1, -1), (-1, 1)):
                for amt in (0.4, 1.0, 1.5):
                    c = [list(p) for p in truth]
                    n = (dx * dx + dy * dy) ** 0.5
                    c[ci][0] += dx / n * amt * pitch
                    c[ci][1] += dy / n * amt * pitch
                    p = SimpleNamespace(corners=[tuple(q) for q in c],
                                        cht=plain, scan_tif=tif)
                    got = d._corner_hint(p, None, ["A1"], ey)
                    if got == sd.CORNER_HINT_FAR:
                        said["far"] += 1
                        continue
                    if got is None:
                        said["none"] += 1
                        continue
                    names, way = got
                    back = {"left" if dx > 0 else "right" if dx < 0 else None,
                            "up" if dy > 0 else "down" if dy < 0 else None
                            } - {None}
                    if names != [NAMES[ci]] or not set(way.split("-")) <= back:
                        wrong.append((NAMES[ci], dx, dy, amt, got))
                    else:
                        said["right"] += 1
    finally:
        d.deleteLater()
    assert not wrong, wrong
    assert said["right"] >= 24, said        # every 0.4 move is named


# ------------------------------------------- 2. the white sheet is checked
def _grid(n=21, m=25, size=200.0):
    return {f"P{i}_{j}": (size * i / (n - 1), size * j / (m - 1))
            for i in range(n) for j in range(m)}


def _frame(pos, size=200.0):
    return [k for k, (x, y) in pos.items()
            if x in (0.0, size) or y in (0.0, size)]


def _light(x, y, loss, size=200.0):
    u, v = (x - size / 2) / (size / 2), (y - size / 2) / (size / 2)
    return 1.0 - loss * (u * u + v * v) / 2.0


def _photo(pos, loss, level=0.8, shadow=None):
    out = {}
    for k, (x, y) in pos.items():
        lv = level * _light(x, y, loss)
        if shadow is not None and x < shadow:
            lv *= 0.85
        out[k] = tuple(fo.from_linear(lv, True) for _c in range(3))
    return out


@pytest.mark.parametrize("sheet_loss,shadow,ok", [
    (0.25, None, True),        # the same light: accepted
    (0.10, None, False),       # other light: most of the fall-off left in
    (0.45, None, False),       # other light: the corners made too bright
    (0.25, 70.0, False),       # a shadow over a third of the sheet
])
def test_a_sheet_the_white_patches_do_not_confirm_is_refused(
        sheet_loss, shadow, ok):
    pos = _grid()
    chart = _photo(pos, 0.25)
    sheet = _photo(pos, sheet_loss, level=0.7, shadow=shadow)
    try:
        corr = fo.from_sheet(sheet, pos, True)
    except fo.FallOffError as e:
        assert not ok, e.code
        return
    if ok:
        fo.check_sheet_evens_whites(corr, _frame(pos), pos, chart, True)
        assert fo.light_left_pct(corr, _frame(pos), pos, chart, True) < 1.0
        return
    with pytest.raises(fo.FallOffError) as e:
        fo.check_sheet_evens_whites(corr, _frame(pos), pos, chart, True)
    assert e.value.code == "sheet-not-even"
    assert e.value.values["pct"] > fo.SHEET_MAX_LEFT_PCT


def test_a_chart_without_white_patches_is_not_checked():
    pos = _grid()
    corr = fo.from_sheet(_photo(pos, 0.10, level=0.7), pos, True)
    chart = _photo(pos, 0.25)
    fo.check_sheet_evens_whites(corr, [], pos, chart, True)
    fo.check_sheet_evens_whites(corr, _frame(pos)[:3], pos, chart, True)
    assert fo.light_left_pct(corr, [], pos, chart, True) is None


@pytest.mark.parametrize("count", [6, 8, 12, 23])
def test_a_good_sheet_with_few_noisy_whites_is_never_refused(count):
    """Review finding: a quadratic through a handful of noisy whites
    extrapolated their noise to the corners (6 whites, 1.5 % noise: up to
    1018 %). Below SHEET_CHECK_MIN_WHITES the check says nothing."""
    import random
    pos = _grid()
    rnd = random.Random(count)
    chart = {k: tuple(min(100.0, v * (1 + rnd.uniform(-0.015, 0.015)))
                      for v in rgb) for k, rgb in _photo(pos, 0.25).items()}
    corr = fo.from_sheet(_photo(pos, 0.25, level=0.7), pos, True)
    for seed in range(20):
        whites = random.Random(seed).sample(_frame(pos), count)
        assert fo.light_left_pct(corr, whites, pos, chart, True) is None
        fo.check_sheet_evens_whites(corr, whites, pos, chart, True)


def test_whites_on_one_side_only_or_clipped_are_not_checked():
    pos = _grid()
    corr = fo.from_sheet(_photo(pos, 0.10, level=0.7), pos, True)
    chart = _photo(pos, 0.25)
    left_half = [k for k in _frame(pos) if pos[k][0] < 100.0]
    assert len(left_half) >= fo.SHEET_CHECK_MIN_WHITES
    assert fo.light_left_pct(corr, left_half, pos, chart, True) is None
    clipped = {k: (100.0, 100.0, 100.0) for k in chart}
    assert fo.light_left_pct(corr, _frame(pos), pos, clipped, True) is None
    # the same sheet IS refused once the whites can tell
    with pytest.raises(fo.FallOffError):
        fo.check_sheet_evens_whites(corr, _frame(pos), pos, chart, True)


def test_a_failed_sheet_check_is_no_refusal():
    """The check is a guard: if it cannot run, the correction goes ahead."""
    import inspect
    from ui.dialogs import scanin_dialog as SD
    src = inspect.getsource(SD.ScannerProfileDialog._correct_fall_off)
    at = src.index("check_sheet_evens_whites")
    tail = src[at:at + 600]
    assert "except fall_off.FallOffError:" in tail and "raise" in tail
    assert "except Exception" in tail


def test_the_window_refuses_the_sheet_and_leaves_the_read_alone(
        qapp, tmp_path, frame_beta, monkeypatch):
    import workflow.scan_device_values as sdv
    ti3 = tmp_path / "read.ti3"
    pos = _grid()
    chart = _photo(pos, 0.25)
    rows = "\n".join(f"{k} 50 50 50 {v[0]:.5f} {v[1]:.5f} {v[2]:.5f}"
                     for k, v in chart.items())
    ti3.write_text(
        "CTI3\n\nNUMBER_OF_FIELDS 7\nBEGIN_DATA_FORMAT\n"
        "SAMPLE_ID XYZ_X XYZ_Y XYZ_Z RGB_R RGB_G RGB_B\nEND_DATA_FORMAT\n\n"
        f"NUMBER_OF_SETS {len(chart)}\nBEGIN_DATA\n{rows}\nEND_DATA\n",
        encoding="utf-8")
    before = ti3.read_bytes()
    sheet_vals = _photo(pos, 0.10, level=0.7)           # other light
    ids = list(sheet_vals)
    monkeypatch.setattr(sdv, "measure_scan_device_values", lambda *a, **k:
                        SimpleNamespace(ids=ids,
                                        scan_rgb=[sheet_vals[k] for k in ids]))
    monkeypatch.setattr(fo, "cht_positions", lambda _c: pos)
    monkeypatch.setattr(fo, "check_sheet_matches", lambda *a: None)
    d = _dialog(tmp_path)
    try:
        d._fall_off.setCurrentIndex(d._fall_off.findData(fo.SHEET))
        sheet = tmp_path / "sheet.tif"
        sheet.write_bytes(b"x")
        d._fall_off_sheet.setText(str(sheet))
        d._fall_off_sheet_tif = sheet
        d._fall_off_sheet_linear = True
        monkeypatch.setattr(d, "_fall_off_white_ids", lambda _p: _frame(pos))
        monkeypatch.setattr(d, "_job_is_linear", lambda _j: True)
        monkeypatch.setattr(d, "_job_curve", lambda _j: True)
        monkeypatch.setattr(d._runner, "resolve_tool", lambda _n: "scanin",
                            raising=False)
        job = {"kind": "scanin", "page": 1, "shot": 1, "params": SimpleNamespace(
            is_printer=False, out_ti3=ti3, cht=tmp_path / "c.cht",
            scan_tif=tmp_path / "x.tif", corners=list(SQUARE),
            perspective=True)}
        d._correct_fall_off(job)
        text = d._log.toPlainText()
        assert "does not even out the light on this chart" in text
        assert "sheet.tif" in text and "Nothing was corrected" in text
        assert ti3.read_bytes() == before
    finally:
        d.deleteLater()


# ---------------------------------- 4. the greyed lens entries say why
def test_the_greyed_lens_database_entries_say_why(qapp, tmp_path,
                                                  frame_beta):
    from workflow import lens_vignetting, lens_window
    d = _dialog(tmp_path)
    try:
        d._sync_fall_off_rows()
        m = d._fall_off.model()
        want = lens_window.reason_text("not-raw")
        for data in (lens_vignetting.LENS, lens_vignetting.LENS_FRAME):
            item = m.item(d._fall_off.findData(data))
            assert not item.isEnabled()
            assert item.toolTip() == want and want
        # a raw photo whose lens has no light fall-off data: that reason
        shot = d._cur_shot()
        shot["photo_lens"] = lens_window.PhotoLens(
            reason="", vignetting=None,
            vignetting_reason="no-vignetting-data")
        d._sync_fall_off_rows()
        item = m.item(d._fall_off.findData(lens_vignetting.LENS))
        assert item.toolTip() == lens_window.reason_text("no-vignetting-data")
    finally:
        d.deleteLater()
