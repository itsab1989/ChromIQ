"""4.3.138: neither scan arrow ever lies on a patch, at any size of the preview
and with any bottom margin, its white halo included.

Before, a sheet with less than 12 px of paper under its patches (every ordinary
one in a small window) had the lower arrow on its last two rows.
"""
from __future__ import annotations

import time

import pytest
from PyQt6.QtCore import QPointF, QRect
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QApplication

W, H = 827, 1169            # A4 at 100 dpi
TOP, COLS = 110, 27         # narrow strips: the halo's sharp tip is longest


@pytest.fixture
def preview(qtbot, tmp_path):
    from PIL import Image, ImageDraw
    from ui.tiff_preview import TiffPreview

    def make(margin, spacer=0, stagger=0, white_rows=0):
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
                d.rectangle((x, y, x + 25, y + h - 1), fill="white" if r >= 31 - white_rows else (90, 60 + r * 3, 160))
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
    # its last rows are paper white: it seems to have a wide margin, gets no frame, and the arrow has no room of its own
    p = preview(3, white_rows=4)
    p.resize(560, 420)
    _canvas(p)
    assert p._arrow_band > 0
    p.set_bidirectional(False)
    _canvas(p)
    assert p._arrow_band == 0
    p.set_bidirectional(True)
    _canvas(p)
    p.set_hex_zigzag(True)
    p._repaint_label()
    assert p._arrow_band == 0


def _found_in_the_picture(tmp_path, qtbot, wide, high, page_ends, marks):
    """Pages whose patches no file records: the strips run from the letters to the lowest ink of the sheet, as the
    detector gives them. *page_ends*: for each page where every strip's last patch ends."""
    from PIL import Image, ImageDraw
    from ui.tiff_preview import TiffPreview
    files, low = [], high
    for n, ends in enumerate(page_ends):
        im = Image.new("RGB", (wide, high), "white")
        d = ImageDraw.Draw(im)
        for c, end in enumerate(ends):
            x = 60 + c * 26
            for k, y in enumerate(range(TOP, end, 30)):
                # the last patch of every second strip is paper white
                white = c % 2 and y + 30 >= end
                d.rectangle((x, y, x + 25, min(y + 29, end - 1)), fill="white" if white else (90, 40 + k * 5, 160))
        if marks:                                   # ruler helper marks, a logo's letters and a line at the sheet's edge
            for x in range(20, wide, 40):
                d.line((x, high - 14, x, high - 3), fill="black")
            d.text((70, high - 30), "ChromIQ i1Pro A4", fill="black")
        else:
            d.line((60, high - 2, 60 + 26 * len(ends), high - 2), fill="black")
        f = tmp_path / f"found{n}.png"
        im.save(f)
        files.append(f)
    p = TiffPreview()
    qtbot.addWidget(p)
    p.resize(560, 500)
    p.show()
    p.load_tiff(files)
    p.set_bidirectional(True)
    p.strips = [[QRect(60 + c * 26, 80, 26, low - 81) for c in range(len(ends))] for ends in page_ends]
    return p


@pytest.mark.parametrize("marks", [True, False])
@pytest.mark.parametrize("wide, high, page_ends", [
    (W, H, [[1010] * 25]), (H, W, [[700] * 38]),                    # upright and lying paper
    (W, H, [[1010] * 25, [1010] * 6 + [410]]), (W, H, [[1010] * 25, [410]])])   # a second page, a short last strip
def test_a_chart_without_its_layout_file(qtbot, tmp_path, wide, high, page_ends, marks):
    """4.3.140 took the lower end of the sheet for the end of the print: the arrow stood at the paper's edge."""
    p = _found_in_the_picture(tmp_path, qtbot, wide, high, page_ends, marks)
    for n, ends in enumerate(page_ends):
        p.show_page(n)
        p.set_stripe_rects(p.strips[n], "base")
        p.print_end = max(ends)
        for size in (330, 520, 900):
            p.resize(560, size)
            rows, last = _check(p, (n, size), strip=0)
            low = [y for y in rows if y > last - .5]
            assert min(low) <= last + 5 and max(low) <= last + 26, (n, size, "far from the patches")


@pytest.mark.parametrize("angle", [0, 90, 270])
@pytest.mark.parametrize("margin", [0, 3, 12, 90])
def test_the_arrow_is_whole_in_every_view(preview, margin, angle):
    """Turned, the sheet made no room for it at all."""
    p = preview(margin)
    p.set_view_rotation(angle)
    for size in ((420, 420), (560, 700), (900, 500)):
        p.resize(*size)
        p.highlight_stripe(4)
        _canvas(p)
        sy, frame = p._paint_scale_y, p._paint_border
        foot = frame + p._pixmap.height() * sy
        tip, base = p._bottom_arrow_span(sy, frame, foot, 20)
        assert tip >= frame + p.print_end * sy + 1
        assert base - tip >= 10 and base <= foot + frame + p._arrow_band
        pm = p._img_label.pixmap()
        across = pm.width() if angle else pm.height()
        assert abs(across / pm.devicePixelRatio() - (foot + frame + p._arrow_band)) < 1.5
        # the picture and the pointer agree about where the patches lie, beside the added white too
        shown = pm.toImage()
        dpr, area = pm.devicePixelRatio(), p._img_label.contentsRect()
        dx = area.x() + (area.width() - pm.width() / dpr) / 2
        dy = area.y() + (area.height() - pm.height() / dpr) / 2
        s_, ox, oy = p._paint_geom
        for k in (0, 30, len(p.boxes) - 1):
            c = p.boxes[k].center()
            at = p._virtual_to_label(QPointF(c.x() * s_ + ox, c.y() * sy + oy))
            room = p._room
            q = at - QPointF(dx + (room[0] - room[2]) / 2, dy + (room[1] - room[3]) / 2)
            assert shown.pixelColor(int(q.x() * dpr), int(q.y() * dpr)).green() == 60 + (k % 31) * 3, (size, k)


@pytest.mark.parametrize("instrument", ["i1", "CM", "p3"])
def test_the_black_and_white_charts_helper_marks_are_not_the_end_of_the_strip(qtbot, tmp_path, instrument):
    from core.resource_path import resource_path  # noqa: F401
    from tests import test_bw_mode_charts as B
    from ui.tabs import tab_measure as T
    from ui.tiff_preview import TiffPreview
    pre = next(q for q in B.T._bw_presets() if q.instrument == instrument)
    res = B._build(pre, tmp_path / "bw")
    boxes = list(T.patch_boxes_from_sidecar(res.ti2_path, len(res.tiff_paths))[0].values())
    p = TiffPreview()
    qtbot.addWidget(p)
    p.load_tiff(list(res.tiff_paths))
    rects = T._detect_uniform_stripe_rects(res.tiff_paths[0], T.parse_passes_per_page(res.ti2_path)[0])
    p.set_edge_spacer_px(T.edge_spacer_px_from_sidecar(res.ti2_path))
    p.set_stripe_rects(rects)
    end = max(b.y() + b.height() for b in boxes) + p._edge_spacer_px
    p.show()
    _canvas(p)
    assert max(r.bottom() for r in rects) > end + 100, "the strips reach the marks at the edge"
    assert abs(p._lowest_print_px() - end) <= 3, "found in the picture"
    p.set_page_patch_boxes({0: boxes})
    assert p._lowest_print_px() == end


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
