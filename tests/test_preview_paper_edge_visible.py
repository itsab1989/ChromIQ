"""THE PAPER'S EDGE IS VISIBLE IN THE PREVIEW (Knut, 2026-12-03, point 6).

He read -4.4 mm with the pointer at the left edge of the paper and 301 mm at its right
edge of an A4 landscape chart. The pointer was right: the preview adds a frame round a
sheet whose own white margin is narrower than its border, and painted that frame in the
paper's white, so the sheet looked a frame wider on every side than the paper. Now a
hairline marks the real edge, exactly where the pointer reads 0 and the paper's width;
a sheet with its own white margin gets no frame and no line, as before.
"""
from __future__ import annotations

import numpy as np
import pytest


@pytest.fixture(autouse=True)
def _the_edge_is_chosen(monkeypatch):
    """The line is off by default since 4.3.93 (Preferences > General); these
    tests are about where it is drawn when it is on."""
    import ui.tiff_preview as TP
    monkeypatch.setattr(TP, "_PAPER_EDGE_CHOSEN", True)


def _grab(prev):
    img = prev._img_label.grab().toImage()
    from PyQt6.QtGui import QImage
    img = img.convertToFormat(QImage.Format.Format_RGB888)
    w, h = img.width(), img.height()
    ptr = img.constBits()
    ptr.setsize(img.sizeInBytes())
    arr = np.frombuffer(ptr, np.uint8).reshape(h, img.bytesPerLine())[:, : w * 3]
    return arr.reshape(h, w, 3).copy(), img.devicePixelRatio() or 1.0


def _page(tmp_path, ink_to_edge: bool):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (1169, 827), (255, 255, 255))     # A4 landscape, 100 dpi
    d = ImageDraw.Draw(im)
    if ink_to_edge:
        d.rectangle((0, 300, 20, 500), fill=(0, 0, 0))       # a letter at the edge
        d.rectangle((1148, 300, 1168, 500), fill=(0, 0, 0))
    d.rectangle((200, 150, 960, 680), fill=(200, 30, 80))
    path = tmp_path / ("edge.tif" if ink_to_edge else "margin.tif")
    im.save(path, dpi=(100, 100))
    return path


def _show(qapp, tmp_path, ink):
    from ui.tiff_preview import TiffPreview
    prev = TiffPreview()
    prev.resize(700, 560)
    prev.load_tiff([_page(tmp_path, ink)])
    prev.show()
    qapp.processEvents()
    prev._repaint_label()
    qapp.processEvents()
    return prev


def test_a_sheet_with_ink_at_its_edge_shows_its_edge(qapp, tmp_path):
    from PyQt6.QtCore import QPoint
    from ui.tiff_preview import TiffPreview
    prev = _show(qapp, tmp_path, True)
    assert prev._paint_border > 0, "the frame is added for ink at the edge"
    arr, dpr = _grab(prev)
    scale, ox, oy = prev._paint_geom
    left = ox - 1                       # the hairline just outside the paper
    mid = int(round((oy + 100 * scale) * dpr))     # a row with no ink at the edge
    near = [tuple(int(c) for c in arr[mid, x])
            for x in range(int(left * dpr) - 2, int(ox * dpr))]
    assert TiffPreview.PAPER_EDGE_RGBA[:3] in near, near
    # …and that is where the pointer reads the paper's edge
    x0, _ = prev._coord_mm_at(QPoint(int(round(ox)), int(oy + 50)))
    assert abs(x0) <= 25.4 / 100 / scale
    right = ox + prev._pixmap.width() * scale
    x1, _ = prev._coord_mm_at(QPoint(int(round(right)), int(oy + 50)))
    assert abs(x1 - 1169 * 25.4 / 100) <= 2 * 25.4 / 100 / scale
    prev.close()


def test_a_sheet_with_its_own_margin_has_no_frame_and_no_line(qapp, tmp_path):
    prev = _show(qapp, tmp_path, False)
    assert prev._paint_border == 0
    prev.close()
