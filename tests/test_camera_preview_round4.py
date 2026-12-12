"""#223 round 4: the scanner / camera window's picture of a raw photo, and its
"which has N patches" line.

* A raw photo ChromIQ read itself is SHOWN white balanced and with a display
  tone curve (workflow/raw_preview.py), at the same pixel size; the linear TIFF
  scanin reads is never touched (the .ti3 / .icc / .dcp were proved
  byte-identical on screen with and without the new preview).
* The camera's as-shot white balance travels from LibRaw through the reading
  process to the window.
* "It will be read as Camera-Target.ti3, which has 0 patches": on a ChromIQ
  chart the count came from the standard-target grid, which is None there.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from workflow import raw_preview as rp  # noqa: E402

#: a linear camera's paper white with no white balance: green-heavy, like the
#: simulated photo whose paper was the grid's own green (90/217/173 of 255)
PAPER = np.array([0.353, 0.851, 0.678])


def _chart_like(h=120, w=160, paper=PAPER, seed=4) -> np.ndarray:
    rng = np.random.default_rng(seed)
    img = np.empty((h, w, 3))
    img[:] = paper
    for k in range(12):                      # some darker coloured patches
        y, x = 10 + (k // 4) * 35, 10 + (k % 4) * 37
        img[y:y + 25, x:x + 25] = paper * rng.uniform(0.05, 0.6, 3)
    img *= 1 + rng.normal(0, 0.003, img.shape)
    return np.round(np.clip(img, 0, 1) * 65535).astype(np.uint16)


def _paper_rgb8(out: np.ndarray) -> np.ndarray:
    return out[2:8, 2:8].reshape(-1, 3).mean(axis=0)


def test_the_preview_keeps_the_size_and_never_changes_the_values_read():
    img = _chart_like()
    before = img.copy()
    out, info = rp.display_rgb8(img, (1 / PAPER[0], 1 / PAPER[1], 1 / PAPER[2]))
    assert out.shape == img.shape and out.dtype == np.uint8
    assert np.array_equal(img, before), "the linear values were changed"
    assert info["from"] == "as-shot"


@pytest.mark.parametrize("as_shot", [(1 / PAPER[0], 1 / PAPER[1], 1 / PAPER[2]), ()])
def test_green_paper_is_shown_white(as_shot):
    """With the camera's white balance, and without it (the brightest part of
    the picture is taken as white), the mint-green paper shows neutral and
    bright, not in the grid's own green."""
    out, _ = rp.display_rgb8(_chart_like(), as_shot)
    r, g, b = _paper_rgb8(out)
    assert max(abs(r - g), abs(b - g)) <= 4, (r, g, b)
    assert 215 <= g <= 250, g


def test_the_unbalanced_paper_really_was_the_grid_green():
    """The cause of the #223 round 4 report, as numbers: shown as it is, a
    linear camera's paper is within a few levels of the accent #56d6a5."""
    accent = np.array([0x56, 0xd6, 0xa5])
    shown_as_is = np.round(PAPER * 255)
    assert np.abs(shown_as_is - accent).max() <= 15


def test_a_clipped_highlight_shows_white_not_pink():
    """Blown sky in a real raw photo: green clipped, red and blue lifted by
    the white balance past it came out pink before the cap."""
    img = _chart_like()
    img[60:80, 60:80] = (40000, 65535, 52000)       # green clipped
    out, _ = rp.display_rgb8(img, (2.0, 1.0, 1.7))
    r, g, b = out[70, 70]
    assert r == g == b, (r, g, b)


def test_a_dark_picture_is_not_blown_up_into_noise():
    img = np.full((40, 40, 3), 3, np.uint16)
    _, info = rp.display_rgb8(img)
    assert info["gain"] <= rp.STRETCH_LIMITS[1]


def test_the_as_shot_white_balance_travels_through_the_reading_process(tmp_path):
    from workflow.raw_photo import RawRead
    from workflow.raw_read_job import result_from_json, result_to_json
    rr = RawRead(tiff=tmp_path / "x.tif", camera="Canon EOS 5D", camera_from="libraw",
                 size=(10, 10), via="libraw", libraw_version="0.22.2",
                 as_shot=(2.1, 1.0, 1.6))
    back = result_from_json(result_to_json(rr))
    assert back.as_shot == (2.1, 1.0, 1.6)
    old = result_to_json(rr)
    del old["as_shot"]                       # an answer without it still reads
    assert result_from_json(old).as_shot == ()


def test_libraw_records_the_as_shot_white_balance_of_a_dng():
    """ChromIQ's own check DNG carries an as-shot neutral for D65; LibRaw's
    multipliers are its inverse."""
    from workflow import libraw_capi as lc
    lib_path = lc.builtin_library()
    if lib_path is None:
        pytest.skip("no built-in LibRaw in this environment")
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    from make_libraw_check_dng import CM_5D

    from workflow import dcp_profile as dp
    lib = lc.LibRaw.load(lib_path)
    lib.decode(lc.CHECK_FILE, binned=True)
    mul = lib.last_as_shot
    assert len(mul) == 3 and min(mul) > 0
    neutral = CM_5D @ dp.xy_to_xyz(dp.LIGHTS["D65"][1])
    assert mul[0] / mul[1] == pytest.approx(neutral[1] / neutral[0], rel=0.02)
    assert mul[2] / mul[1] == pytest.approx(neutral[1] / neutral[2], rel=0.02)


def test_the_window_shows_a_linear_shot_balanced_and_its_file_untouched(qapp, tmp_path):
    import tifffile

    from ui.dialogs.scanin_dialog import _load_scan_qimage, _shot_qimage
    tif = tmp_path / "photo-linear.tif"
    tifffile.imwrite(tif, _chart_like(), photometric="rgb")
    digest = hashlib.sha256(tif.read_bytes()).hexdigest()
    shown = _shot_qimage({"path": tif, "linear": True,
                          "as_shot": (1 / PAPER[0], 1 / PAPER[1], 1 / PAPER[2])})
    assert (shown.width(), shown.height()) == (160, 120)
    c = shown.pixelColor(4, 4)
    assert max(abs(c.red() - c.green()), abs(c.blue() - c.green())) <= 4
    plain = _shot_qimage({"path": tif, "linear": False})
    ref = _load_scan_qimage(tif)
    assert plain.format() == ref.format() and plain == ref, \
        "a picture that is not a raw read must be shown as it always was"
    assert hashlib.sha256(tif.read_bytes()).hexdigest() == digest


def test_the_preview_is_used_only_for_the_display():
    """The shot's path, which every read hands to scanin, stays the linear
    TIFF; the balanced picture only goes into the marquee."""
    import inspect

    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    src = inspect.getsource(ScannerProfileDialog._load_scan)
    assert 'self._cur_shot()["path"] = use' in src
    assert "_shot_qimage(self._cur_shot())" in src
    assert "_shot_qimage(shot)" in inspect.getsource(
        ScannerProfileDialog._sync_shot_view)


def test_a_chromiq_chart_counts_its_patches_from_the_grid_on_screen(qapp):
    """It said "which has 0 patches" under "Ready: 525 patches" (4.3.103)."""
    from types import SimpleNamespace

    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    from ui.scan_grid_marquee import GridSpec, ScanGridMarquee
    m = ScanGridMarquee()
    m.set_grid(GridSpec([(0.1 * i, 0.0, 0.08, 0.5) for i in range(7)]))
    no_layout = SimpleNamespace(_marquee=m, _std_grid=None, _layout={},
                                _standard_mode=lambda: False)
    assert ScannerProfileDialog._loaded_patch_count(no_layout) == 7
    # a two-page chart: the line names the WHOLE chart's .ti3, so all pages
    two_pages = SimpleNamespace(
        _marquee=m, _std_grid=None, _standard_mode=lambda: False,
        _layout={"patches": [{"page": i // 10} for i in range(20)]})
    assert ScannerProfileDialog._loaded_patch_count(two_pages) == 20
    standard = SimpleNamespace(_marquee=ScanGridMarquee(), _layout={},
                               _standard_mode=lambda: True,
                               _std_grid=GridSpec([(0, 0, 1, 1)] * 3))
    assert ScannerProfileDialog._loaded_patch_count(standard) == 3


# ---- the "Reading the raw photo" window (round 4: it looked crippled)
def test_the_reading_window_is_the_apps_own_small_window(qapp):
    from PyQt6.QtWidgets import QDialogButtonBox, QProgressBar, QPushButton

    from ui.raw_read_box import RawReadBox
    from ui.styles import SPEC_GREEN
    from ui.theme import accent_for
    box = RawReadBox(None, "Reading the raw photo IMG_1.CR3…", SPEC_GREEN)
    try:
        assert box.windowTitle() == "Reading the raw photo"
        (stop,) = box.findChildren(QPushButton)
        assert stop.text() == "Stop"
        assert not stop.isDefault() and not stop.autoDefault(), \
            "Stop is the way out, never the accent-filled default button"
        (bb,) = box.findChildren(QDialogButtonBox)
        assert bb.buttonRole(stop) == QDialogButtonBox.ButtonRole.RejectRole
        (bar,) = box.findChildren(QProgressBar)
        assert accent_for(SPEC_GREEN) in bar.styleSheet()
        m = box.layout().contentsMargins()
        assert (m.left(), m.top(), m.right()) == (24, 20, 24)
        assert box.layout().spacing() >= 12
        from PyQt6.QtCore import Qt
        # window-modal becomes a title-less sheet on macOS (measured, round 4)
        assert box.windowModality() == Qt.WindowModality.ApplicationModal
    finally:
        box.deleteLater()


def test_stop_escape_and_close_each_stop_the_reading_once(qapp):
    from ui.raw_read_box import RawReadBox
    box = RawReadBox(None, "x", "#56d6a5")
    got = []
    box.canceled.connect(lambda: got.append(1))
    box.show()
    box.reject()                 # Escape
    box.reject()
    box._stop.click()
    assert got == [1]
    assert box.isVisible(), "it stays until the reading has really ended"
    box.close()                  # the window closes it when the answer comes
    assert not box.isVisible()
    box.deleteLater()


def test_a_long_file_name_is_shortened_in_the_middle(qapp):
    from PyQt6.QtWidgets import QLabel

    from ui.raw_read_box import NAME_WIDTH, elide_middle
    w = QLabel()
    name = "2026-12-12_Hexenbesen_Waldweg_Morgenlicht_ColorChecker_Aufnahme_0042.CR3"
    short = elide_middle(name, w)
    assert short != name and "…" in short
    assert short.startswith("2026") and short.endswith(".CR3")
    assert w.fontMetrics().horizontalAdvance(short) <= NAME_WIDTH
    assert elide_middle("IMG_1.CR3", w) == "IMG_1.CR3"


def test_the_balanced_preview_is_made_once_per_photo(qapp, tmp_path, monkeypatch):
    """Switching shot or page and back must not compute a 45-megapixel
    preview again; a different photo replaces it (only one is held)."""
    import tifffile

    import ui.dialogs.scanin_dialog as SD
    calls = []
    real = rp.display_rgb8
    monkeypatch.setattr(rp, "display_rgb8",
                        lambda *a, **k: calls.append(1) or real(*a, **k))
    SD._PREVIEW_CACHE.clear()
    a, b = tmp_path / "a.tif", tmp_path / "b.tif"
    tifffile.imwrite(a, _chart_like(seed=1), photometric="rgb")
    tifffile.imwrite(b, _chart_like(seed=2), photometric="rgb")
    SD._linear_preview_qimage(a); SD._linear_preview_qimage(a)
    assert len(calls) == 1
    SD._linear_preview_qimage(b)
    assert len(calls) == 2 and len(SD._PREVIEW_CACHE) == 1
    SD._PREVIEW_CACHE.clear()


def test_the_halo_is_thin_and_does_not_grow_with_zoom(qapp):
    """Basti, round 4: a thick outline would hide the patch edges the
    corners are aligned to. In Light the dark band under the frame line is
    at most one widget pixel wider than the line, half a pixel a side, at
    fit and at the highest zoom (every pen is in widget pixels)."""
    from PyQt6.QtGui import QColor, QImage
    from ui import scan_grid_marquee as SGM
    from ui.light_styles import make_light_palette

    def band(zoom: float) -> tuple[int, int]:
        white = QImage(800, 600, QImage.Format.Format_RGB32)
        white.fill(QColor("#ffffff"))
        m = SGM.ScanGridMarquee()
        m.resize(400, 300)
        m.setPalette(make_light_palette())
        m.set_image(white)
        m._recompute_fit()                 # not shown, so no resize event
        m.set_grid(SGM.GridSpec([(0.0, 0.0, 1.0, 1.0)]))
        m.set_corners([(200, 150), (600, 150), (600, 450), (200, 450)])
        if zoom > 1:                       # the frame's left edge mid-view
            m._zoom = zoom
            s = m._scale * zoom
            m._pan = [200 - m._ox - 200 * s, 150 - m._oy - 220 * s]
        at = m._to_widget(200, 220)   # clear of the side handle
        img = m.grab().toImage()
        x0, y = int(round(at.x())), int(round(at.y()))
        assert 10 < x0 < 390 and 10 < y < 290, (x0, y)
        row = [img.pixelColor(x, y) for x in range(x0 - 8, x0 + 9)]
        accent = QColor("#56d6a5")
        halo = sum(1 for c in row if c != accent and c.lightness() < 200)
        drawn = sum(1 for c in row if c.lightness() < 245)
        m.deleteLater()
        return halo, drawn

    widths = {}
    for zoom in (1.0, 16.0):
        halo, drawn = band(zoom)
        widths[zoom] = drawn
        assert halo >= 1, f"zoom {zoom}: no halo at all"
        # the 2 px line plus at most one pixel of halo on each side
        assert drawn <= 4, f"zoom {zoom}: the line and its halo are {drawn} px wide"
    assert widths[1.0] == widths[16.0], f"the halo grows with zoom: {widths}"
