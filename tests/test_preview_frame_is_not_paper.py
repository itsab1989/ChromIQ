"""THE PREVIEW'S DISPLAY FRAME CANNOT BE MISTAKEN FOR PAPER (Knut, 2026-12-01).

With "Clip" 1.0 mm and the helper markers, ink comes within 15 screen pixels of the sheet
edge, and the preview pads the page with a display frame (`TiffPreview._border_px`,
c53b93bd9: so ink hard against the edge does not run into the dark window). That frame
was WHITE: it looked like more paper, so at the edge one sees, the pointer read -3.1 mm.
The pointer was right; the picture was not.

The frame is a neutral grey now, unlike the paper and unlike both viewer backgrounds,
for every instrument's chart; the pointer's readout is unchanged (0 mm where the white
begins); a tint set on purpose (the soft-proof's paper) is untouched.
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PyQt6")

from PyQt6.QtCore import QPointF                            # noqa: E402
from PyQt6.QtGui import QColor, QImage, QPainter            # noqa: E402


def _flush_page(path, w=840, h=1188, dpi=100):
    """A white page with ink 1 px from its left and top edge, as a chart with 1 mm
    margins and helper markers has, written as a TIFF of *dpi*."""
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (w, h), (255, 255, 255))
    d = ImageDraw.Draw(img)
    d.rectangle((1, 1, w // 3, 40), fill=(0, 0, 0))
    d.rectangle((1, 1, 30, h // 2), fill=(30, 60, 200))
    img.save(path, dpi=(dpi, dpi))
    return path


@pytest.fixture
def shown(qapp, qtbot, tmp_path):
    from ui.tiff_preview import TiffPreview
    pv = TiffPreview()
    qtbot.addWidget(pv)
    pv.resize(700, 700)
    pv.show()
    pv.load_tiff([_flush_page(tmp_path / "flush.tif")])
    for _ in range(3):
        qapp.processEvents()
    pv._repaint_label()
    qapp.processEvents()
    return pv


def _frame_pixel(pv):
    img = pv._img_label.pixmap().toImage()
    dpr = img.devicePixelRatio()
    B = pv._paint_border
    assert B > 0, "the page must need the frame for this test"
    # the middle of the frame's width, beside the page's top-left corner, and below
    # the ink band
    x = int(B / 2 * dpr)
    y = int((B + 200) * dpr)
    return img.pixelColor(x, y)


def test_the_frame_is_not_paper_white(shown):
    c = _frame_pixel(shown)
    paper = QColor(255, 255, 255)
    assert max(abs(c.red() - paper.red()), abs(c.green() - paper.green()),
               abs(c.blue() - paper.blue())) >= 60, c.name()


def test_nor_the_viewer_background(shown):
    from ui.tiff_preview import _PREVIEW_DARK, _PREVIEW_LIGHT
    c = _frame_pixel(shown)
    for pal in (_PREVIEW_DARK, _PREVIEW_LIGHT):
        bg = QColor(pal["img_bg"])
        assert max(abs(c.red() - bg.red()), abs(c.green() - bg.green()),
                   abs(c.blue() - bg.blue())) >= 40, (c.name(), bg.name())


def test_the_pointer_reads_zero_where_the_paper_begins(shown):
    scale, ox, oy = shown._paint_geom
    x_mm, y_mm = shown._coord_mm_at(QPointF(ox, oy))
    assert x_mm == pytest.approx(0.0, abs=1e-6) and y_mm == pytest.approx(0.0, abs=1e-6)
    # on the frame it reads below 0, as it always did
    x_mm, _ = shown._coord_mm_at(QPointF(ox - shown._paint_border / 2, oy))
    assert x_mm < 0


def test_a_tint_set_on_purpose_is_kept(shown):
    shown.set_frame_color(QColor(236, 228, 209))
    assert shown._frame_color == QColor(236, 228, 209)
    shown.set_frame_color(None)
    from ui.tiff_preview import _FRAME_SURROUND
    assert shown._frame_color == QColor(_FRAME_SURROUND)
