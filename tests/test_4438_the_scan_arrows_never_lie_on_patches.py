"""4.3.138: neither scan arrow ever lies on a patch, at any size of the preview
and with any bottom margin, its white halo included; and the "expected /
measured" legend stands under the lower one, not on it.

Before, a sheet with less than 12 px of paper under its patches (every ordinary
one in a small window) had the lower arrow on its last two rows.
"""
from __future__ import annotations

import time

import pytest
from PyQt6.QtCore import QRect
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QApplication

W, H = 827, 1169            # A4 at 100 dpi
TOP, COLS = 110, 27         # narrow strips: the halo's sharp tip is longest


@pytest.fixture
def preview(qtbot, tmp_path):
    from PIL import Image, ImageDraw
    from ui.tiff_preview import TiffPreview

    def make(margin, spacer=0, stagger=0):
        im = Image.new("RGB", (W, H), "white")
        d = ImageDraw.Draw(im)
        end = H - margin - spacer - stagger
        ph = (end - TOP) / 31
        boxes, strips = [], []
        for c in range(COLS):
            x = 55 + c * 26
            for r in range(31):
                y = round(TOP + r * ph) + (stagger if c % 2 else 0)
                h = round(TOP + (r + 1) * ph) - round(TOP + r * ph)
                d.rectangle((x, y, x + 25, y + h - 1), fill=(90, 60 + r * 3, 160))
                boxes.append(QRect(x, y, 26, h))
            strips.append(QRect(x, 80, 26, end - 80))
        if spacer:
            d.rectangle((55, H - margin - spacer, 55 + COLS * 26, H - margin - 1),
                        fill="black")
        page = tmp_path / f"page{margin}-{spacer}-{stagger}.png"
        im.save(page)
        p = TiffPreview()
        qtbot.addWidget(p)
        p.resize(500, 500)
        p.show()
        p.load_tiff([page])
        p.set_edge_spacer_px(spacer)
        p.set_page_patch_boxes({0: boxes})
        p.set_stripe_rects(strips, "base")
        p.set_bidirectional(True)
        p.boxes, p.print_end = boxes, H - margin
        return p
    return make


def _canvas(p):
    end = time.monotonic() + 2
    while p._refresh_timer.isActive() and time.monotonic() < end:
        QApplication.processEvents()
        time.sleep(.003)
    for _ in range(3):
        QApplication.processEvents()
    im = p._img_label.pixmap().toImage()
    dpr = im.devicePixelRatio()
    im.setDevicePixelRatio(1)
    return im, dpr


def _arrow_rows(p, strip):
    """The canvas rows (logical px) the two arrows were painted on."""
    p.highlight_stripe(-1)
    before, dpr = _canvas(p)
    p.highlight_stripe(strip)
    after, dpr = _canvas(p)
    assert before.size() == after.size(), "the sheet changed its size"
    r = p._stripe_rects[strip]
    s = p._paint_geom[0]
    x0 = int((p._paint_border + r.x() * s - 6) * dpr)
    x1 = int((p._paint_border + (r.x() + r.width()) * s + 6) * dpr)
    return [y / dpr for y in range(after.height())
            if any(before.pixel(x, y) != after.pixel(x, y)
                   for x in range(max(0, x0), min(after.width(), x1)))]


def _check(p, tag, strip=4):
    rows = _arrow_rows(p, strip)
    sy, frame = p._paint_scale_y, p._paint_border
    first, last = frame + TOP * sy, frame + p.print_end * sy
    middle = (first + last) / 2
    upper, lower = [y for y in rows if y < middle], [y for y in rows if y > middle]
    assert upper and lower, (tag, "an arrow is missing")
    # a row of the page can be shared by print and paper: half a pixel
    assert max(upper) < first, (tag, "upper", max(upper), first)
    assert min(lower) >= last - .5, (tag, "lower", min(lower), last)
    assert max(lower) - min(lower) >= 6, (tag, "no arrow to speak of")
    assert max(upper) - min(upper) >= 6, tag
    pm = p._img_label.pixmap()
    assert pm.height() / pm.devicePixelRatio() <= p._img_label.height() + 1, (
        tag, "the canvas is higher than its area")
    return rows, last


@pytest.mark.parametrize("spacer", [0, 5])
@pytest.mark.parametrize("margin", [0, 3, 12, 36, 90])
def test_no_arrow_on_a_patch_at_any_height(preview, margin, spacer):
    p = preview(margin, spacer)
    for high in range(330, 1000, 57):
        p.resize(560, high)
        _check(p, (margin, spacer, high))


def test_a_patch_that_hangs_below_its_strip_counts(preview):
    p = preview(20, stagger=18)
    for high in (330, 420, 700):
        p.resize(560, high)
        _check(p, high)            # a strip that ends higher than its neighbour


@pytest.mark.parametrize("margin", [3, 36, 90])
def test_the_legend_stands_under_the_arrow_not_on_it(preview, margin):
    p = preview(margin)
    red, blue = QColor(200, 0, 0), QColor(0, 0, 200)
    p.set_patch_overlay(0, [(b, red, blue, False) for b in p.boxes[:31]])
    for high in range(330, 1000, 95):
        p.resize(560, high)
        p.highlight_stripe(13)
        _canvas(p)
        sy, frame = p._paint_scale_y, p._paint_border
        _tip, base = p._bottom_arrow_span(
            sy, frame, frame + p._pixmap.height() * sy, 20)
        chip = p._legend_rect
        assert chip is not None
        assert chip.top() >= base - 1.5, (high, chip, base)
        assert chip.bottom() <= p._img_label.pixmap().height() \
            / p._img_label.pixmap().devicePixelRatio() + 1


def test_the_sheet_keeps_its_size_while_it_is_measured(preview):
    p = preview(20)
    p.resize(560, 420)
    sizes = set()
    red = QColor(200, 0, 0)
    for n in range(3):
        p.highlight_stripe(n)
        p.set_patch_overlay(0, [(b, red, red, False)
                                for b in p.boxes[n * 31:n * 31 + 31]])
        _canvas(p)
        sizes.add((p._paint_scale_y, p._img_label.pixmap().height()))
    assert len(sizes) == 1


def test_a_preview_that_shows_no_lower_arrow_keeps_its_page(preview):
    """Create Chart and Print Chart, and a chart read one way."""
    p = preview(3)
    p.set_bidirectional(False)
    p.resize(560, 420)
    _canvas(p)
    assert p._arrow_band == 0
    p.set_bidirectional(True)
    _canvas(p)
    assert p._arrow_band > 0
    p.set_hex_zigzag(True)
    p._repaint_label()
    assert p._arrow_band == 0


@pytest.mark.parametrize("angle", [90, 180, 270])
def test_a_turned_view(preview, angle):
    p = preview(3)
    p.set_view_rotation(angle)
    for size in ((420, 420), (560, 700)):
        p.resize(*size)
        p.highlight_stripe(4)
        _canvas(p)
        sy, frame = p._paint_scale_y, p._paint_border
        tip, base = p._bottom_arrow_span(
            sy, frame, frame + p._pixmap.height() * sy, 20)
        assert tip >= frame + p.print_end * sy + 1 and base - tip >= 7


def test_a_redraw_follows_every_change_of_the_image_area(preview):
    """The page is never drawn for another size than the area has: a line that
    appears under the chart takes its height from it."""
    p = preview(36)
    p.resize(560, 700)
    _canvas(p)
    for note in ("One line.", "A long note. " * 30, "", "One line."):
        p.set_notice(note or None)
        QApplication.processEvents()
        pm = p._img_label.pixmap()
        high = pm.height() / pm.devicePixelRatio()
        assert abs(high - p._img_label.height()) <= 1.5 or \
            pm.width() / pm.devicePixelRatio() >= p._img_label.width() - 1.5
        assert high <= p._img_label.height() + 1
