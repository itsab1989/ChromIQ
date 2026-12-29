"""4.3.135, round 2: on a small page the upper scan arrow ends above the first
patch and the "expected / measured" legend is whole and under the last one."""
from __future__ import annotations

import time

import pytest
from PyQt6.QtCore import QRect
from PyQt6.QtGui import QColor, QFont, QFontMetrics
from PyQt6.QtWidgets import QApplication

from core.i18n import set_language, tr

W, H = 1240, 1754           # A4 at 150 dpi
FIRST, ROWS, PH = 170, 14, 100


def _page(tmp_path, *, spacer=0, letters=True):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(im)
    boxes, strips = [], []
    for c in range(8):
        x = 100 + c * 130
        if letters:
            d.rectangle((x + 40, 95, x + 60, 125), fill="black")
        for r in range(ROWS):
            y = FIRST + r * PH
            d.rectangle((x, y, x + 119, y + PH - 1), fill=(40 + r * 12, 90, 160))
            boxes.append(QRect(x, y, 120, PH))
        if spacer:
            d.rectangle((x, FIRST - spacer, x + 119, FIRST - 1), fill="black")
        top = 130 if letters else FIRST
        strips.append(QRect(x, top, 120, FIRST + ROWS * PH - top))
    p = tmp_path / f"page{spacer}{letters}.png"
    im.save(p)
    return p, boxes, strips


@pytest.fixture
def preview(qtbot, tmp_path):
    from ui.tiff_preview import TiffPreview

    def make(size=(316, 260), mode="base", spacer=0, geometry=True):
        page, boxes, strips = _page(tmp_path, spacer=spacer, letters=mode == "base")
        p = TiffPreview()
        qtbot.addWidget(p)
        p.resize(*size)
        p.show()
        p.load_tiff([page])
        p.set_edge_spacer_px(spacer if geometry else 0)
        p.set_page_patch_boxes({0: boxes} if geometry else {})
        p.set_stripe_rects(strips, mode)
        p.boxes = boxes
        return p
    return make


def _frame(p):
    end = time.monotonic() + 2
    while p._refresh_timer.isActive() and time.monotonic() < end:
        QApplication.processEvents()
        time.sleep(.005)
    for _ in range(3):
        QApplication.processEvents()
    pm = p._img_label.pixmap().toImage()
    pm.setDevicePixelRatio(1)
    return pm


def _painted(p, strip=2):
    """The rows (canvas px) the arrows were painted on, and the scale."""
    p.highlight_stripe(-1)
    before = _frame(p)
    p.highlight_stripe(strip)
    after = _frame(p)
    assert before.size() == after.size()
    dpr = p._img_label.pixmap().devicePixelRatio()
    rows = {y / dpr for y in range(after.height()) for x in range(after.width())
            if before.pixelColor(x, y) != after.pixelColor(x, y)}
    return rows, p._paint_scale_y, p._paint_border


@pytest.mark.parametrize("both_ways", [False, True])
@pytest.mark.parametrize("spacer", [0, 24])
@pytest.mark.parametrize("mode", ["base", "tip"])
@pytest.mark.parametrize("size", [(316, 260), (316, 330), (316, 420), (700, 1000)])
@pytest.mark.parametrize("geometry", [True, False])
def test_the_upper_arrow_never_covers_a_patch(preview, size, mode, spacer,
                                              both_ways, geometry):
    if not geometry and mode == "tip" and spacer:
        pytest.skip("nothing records that such a sheet has a spacer band")
    p = preview(size, mode, spacer, geometry)
    p.set_bidirectional(both_ways)
    rows, sy, border = _painted(p)
    print_top = border + (FIRST - spacer) * sy
    middle = border + H * sy / 2
    upper = [y for y in rows if y < middle]
    assert upper, "no upper arrow"
    assert max(upper) < print_top, (max(upper), print_top)
    assert max(upper) - min(upper) >= p._BOTTOM_ARROW_MIN - 2
    assert max(upper) > print_top - 9, "the arrow stands away from its strip"
    if both_ways:
        assert any(y > middle for y in rows)


def test_with_room_the_arrow_is_where_it_always_was(preview):
    p = preview((900, 1500))
    _frame(p)
    strip = p._stripe_rects[0]
    y = strip.y() * p._paint_scale_y + p._paint_border
    p.set_page_patch_boxes({0: [QRect(b.x(), b.y() + 200, b.width(), b.height())
                                for b in p.boxes]})
    assert p._top_arrow_span(strip, p._paint_scale_y, p._paint_border, 20) \
        == (y + 3, y + 23)
    p.set_stripe_rects(p._stripe_rects, "tip")
    p.set_page_patch_boxes({0: [QRect(b.x(), strip.y() + b.y() - FIRST,
                                      b.width(), b.height()) for b in p.boxes]})
    assert p._top_arrow_span(strip, p._paint_scale_y, p._paint_border, 20) \
        == (y - 23, y - 3)


def test_under_the_minimum_it_goes_over_the_letter(preview):
    p = preview()
    strip = QRect(100, FIRST - 4, 120, 1000)
    base, tip = p._top_arrow_span(strip, 0.1, 11, 20)
    assert tip == pytest.approx(11 + FIRST * .1 - 3)
    assert tip - base == p._BOTTOM_ARROW_MIN


def test_a_turned_sheet_and_a_honeycomb(preview):
    p = preview((400, 400))
    p.set_view_rotation(90)
    p.highlight_stripe(1)
    _frame(p)
    base, tip = p._top_arrow_span(p._stripe_rects[1], p._paint_scale_y,
                                  p._paint_border, 20)
    assert base < tip <= p._paint_border + FIRST * p._paint_scale_y - 2.9
    # hexagons reach over their boxes; such a sheet has no swipe arrow at all
    p.set_hex_zigzag(True)
    assert not p.scan_arrows_shown()
    assert p._first_patch_top(p._stripe_rects[1]) < FIRST


def _overlay(p):
    p.set_patch_overlay(0, [(b, QColor("#3366aa"), QColor("#3a6cb0"), False)
                            for b in p.boxes], replace_page=True)
    _frame(p)
    return p._legend_paint


LANGS = ["en", "de", "fr", "es", "it", "nl", "pt", "sv", "no", "pl", "ru", "uk",
         "ja", "zh_CN"]


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("mode", ["both", "expected", "measured"])
def test_the_legend_is_whole_and_off_the_patches(preview, lang, mode):
    set_language(lang)
    try:
        for size in ((316, 260), (316, 288), (316, 330), (316, 420), (316, 700)):
            p = preview(size)
            p.set_overlay_mode(mode)
            for both_ways in (False, True):
                p.set_bidirectional(both_ways)
                x, y, w, h, text, *_font = _overlay(p)
                canvas = p._img_label.pixmap().deviceIndependentSize()
                assert "…" not in text, (size, text)
                assert x >= 0 and x + w <= canvas.width() + .5, (size, x, w)
                assert y + h <= canvas.height() + .5
                last = p._paint_border + (FIRST + ROWS * PH) * p._paint_scale_y
                room = canvas.height() - last
                if room >= h + 3:
                    assert y >= last, (size, both_ways, y, last)
            p.hide()
    finally:
        set_language("en")


def test_a_wide_page_keeps_the_whole_legend(preview):
    p = preview((900, 1100))
    p.set_overlay_mode("both")
    x, y, w, h, text, *font = _overlay(p)
    assert text == tr("expected ◤ · measured ◢ (screen colours approximate)")
    assert not font or font[0] is None
    last = p._paint_border + (FIRST + ROWS * PH) * p._paint_scale_y
    assert y == int(last + 6)


@pytest.mark.parametrize("lang", LANGS)
def test_the_short_legend_fits_the_smallest_page(qapp, lang):
    """125 px of paper and its frame, in the smallest type."""
    set_language(lang)
    try:
        f = QFont(qapp.font())
        f.setPointSizeF(f.pointSizeF() * .72)
        for text in ("expected ◤ · measured ◢", "expected colours",
                     "measured colours"):
            wide = QFontMetrics(f).horizontalAdvance(tr(text)) + 16
            assert wide <= 145, (tr(text), wide)
    finally:
        set_language("en")
