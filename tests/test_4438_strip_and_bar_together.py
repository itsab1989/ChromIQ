"""A strip of the chart and its reading-time bar highlight each other (Basti,
2026-12-29): the bar in full colour and its time in bold, the other bars paler,
the strip in a fine neutral outline. A view only: no click, no tint, and
nothing changes its place or size."""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QEvent, QPointF, QRect, Qt          # noqa: E402
from PyQt6.QtGui import QColor, QMouseEvent, QPixmap         # noqa: E402
from PyQt6.QtWidgets import QApplication                     # noqa: E402

from ui.strip_times_panel import Bar, StripTimesPanel        # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def _move(w, x, y):
    at = QPointF(x, y)
    QApplication.sendEvent(w, QMouseEvent(
        QEvent.Type.MouseMove, at, w.mapToGlobal(at), Qt.MouseButton.NoButton,
        Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))


def _panel(pitch=60, n=6, bars=(0, 1, 2, 4), newest=4):
    p = StripTimesPanel()
    p.resize(700, p.HEIGHT)
    xs = [50 + pitch * i for i in range(n)]
    p.set_position_provider(lambda: xs)
    p.set_bars([Bar(i, 5.0 + i, "ok", 4.0) for i in bars])
    p.newest = newest
    said = []
    p.strip_pointed.connect(said.append)
    return p, xs, said


def _bar_colours(p):
    im = p.grab().toImage()
    r = im.devicePixelRatio()
    return {b.index: im.pixelColor(int(g.center().x() * r), int((g.bottom() - 4) * r))
            for b, g, _h in p.drawing().bars}


def _far(c: QColor, ground: QColor) -> int:
    return sum(abs(a - b) for a, b in zip(c.getRgb()[:3], ground.getRgb()[:3]))


# ---- the bars ---------------------------------------------------------------

def test_the_whole_column_counts_not_only_the_bar(qapp):
    p, xs, said = _panel()
    for y in (1, 30, p.HEIGHT - 1):         # the time, the bar, the sign's row
        _move(p, xs[1] + 27, y)
        _move(p, xs[2] - 27, y)
    assert said == [1, 2, 1, 2, 1, 2]
    _move(p, xs[-1] + 200, 20)              # beside the chart
    assert said[-1] == -1


def test_a_strip_without_a_time_is_named_too(qapp):
    p, xs, said = _panel()
    _move(p, xs[3], 20)
    assert said == [3]


def test_leaving_or_hiding_ends_it(qapp):
    p, xs, said = _panel()
    p.show()
    _move(p, xs[1], 20)
    QApplication.sendEvent(p, QEvent(QEvent.Type.Leave))
    _move(p, xs[1], 20)
    p.hide()
    assert said == [1, -1, 1, -1]


def test_the_others_step_back_and_come_back(qapp):
    p, _xs, _said = _panel()
    ground = p.palette().window().color()
    before = _bar_colours(p)
    p.highlight(1)
    now = _bar_colours(p)
    assert _far(now[1], ground) > _far(before[1], ground)       # full colour
    for i in (0, 2, 4):
        assert 0 < _far(now[i], ground) < _far(before[i], ground), i
    p.highlight(-1)
    assert _bar_colours(p) == before


def test_no_bar_steps_back_for_a_strip_without_a_time(qapp):
    p, _xs, _said = _panel()
    before = _bar_colours(p)
    p.highlight(3)
    assert _bar_colours(p) == before


@pytest.mark.parametrize("pitch", [6, 9, 14, 30, 60])
def test_its_time_is_there_and_touches_no_other(qapp, pitch):
    """Also where only the newest's had room; the bars stay where they are."""
    n = 11
    p, _xs, _said = _panel(pitch, n, range(n), newest=n - 1)
    still = [r for _b, r, _h in p.drawing().bars]
    for i in range(n):
        p.highlight(i)
        d = p.drawing()
        assert i in [q[0] for q in d.numbers]
        assert [r for _b, r, _h in d.bars] == still
        row = sorted(d.numbers, key=lambda q: q[1].left())
        assert all(a[1].right() <= b[1].left() for a, b in zip(row, row[1:]))
        assert p.sizeHint().height() == p.HEIGHT


def test_a_new_page_without_this_strip_forgets_it(qapp):
    p, _xs, _said = _panel()
    p.highlight(4)
    p.set_bars([Bar(0, 5.0)])
    assert p._lit is None


# ---- the chart --------------------------------------------------------------

@pytest.fixture
def preview(qapp, tmp_path):
    from ui.tiff_preview import TiffPreview
    from PIL import Image
    files = []
    for n in range(2):
        f = tmp_path / f"c_{n}.tif"
        Image.new("RGB", (600, 800), (200, 90, 40)).save(f)
        files.append(f)
    v = TiffPreview()
    v.resize(500, 700)
    v.load_tiff(files)
    v.show()
    for _ in range(20):
        qapp.processEvents()
    v.set_stripe_rects([QRect(60 + 90 * i, 100, 90, 600) for i in range(5)])
    v._repaint_label()
    v.said = []
    v.strip_pointed.connect(v.said.append)
    yield v
    v.close()


def _over(v, i):
    s, ox, oy = v._paint_geom
    at = v._img_label.mapTo(v, v._img_label.rect().topLeft())
    r = v._stripe_rects[i]
    _move(v, at.x() + r.center().x() * s + ox, at.y() + r.center().y() * s + oy)


def _picture(v):
    return v._img_label.pixmap().toImage()


def test_the_chart_names_the_strip_only_when_asked(preview):
    v = preview
    _over(v, 2)
    assert v.said == []
    v.set_strip_link(True)
    _over(v, 2)
    _over(v, 3)
    QApplication.sendEvent(v, QEvent(QEvent.Type.Leave))
    assert v.said == [2, 3, -1]
    assert v.cursor().shape() == Qt.CursorShape.ArrowCursor     # nothing to click


def test_another_page_ends_it(preview):
    v = preview
    v.set_strip_link(True)
    _over(v, 2)
    v.outline_strip(2)
    v.show_page(1)
    assert v.said == [2, -1] and v._outlined_strip == -1


def test_the_outline_is_neutral_and_leaves_the_patches_alone(preview):
    v = preview
    before = _picture(v)
    v.outline_strip(2)
    after = _picture(v)
    dpr = after.devicePixelRatio()
    s, ox, oy = v._paint_geom           # the label's; the picture is centred in it
    size, room = v._img_label.pixmap().deviceIndependentSize(), v._img_label.size()
    ox, oy = ox - (room.width() - size.width()) / 2, oy - (room.height() - size.height()) / 2
    r = v._stripe_rects[2]
    x0, x1 = (r.x() * s + ox) * dpr, ((r.x() + r.width()) * s + ox) * dpr
    y = int((r.center().y() * s + oy) * dpr)
    changed = [x for x in range(after.width())
               if after.pixel(x, y) != before.pixel(x, y)]
    assert changed
    # only along both edges, and grey all the way: no hue
    assert all(min(abs(x - x0), abs(x - x1)) <= 3 * dpr for x in changed)
    greys = [after.pixelColor(x, y) for x in changed]
    assert any(c.lightness() < 60 for c in greys)
    assert any(c.lightness() > 240 for c in greys)
    v.outline_strip(-1)
    assert _picture(v) == before


def test_a_clickable_strip_keeps_its_own_outline(preview):
    """While a strip can be clicked its frame says so; not two on one strip.
    And that frame, too, goes when the pointer leaves."""
    v = preview
    v.set_strip_link(True)
    v.set_stripe_click_enabled(True, {})
    _over(v, 2)
    alone = _picture(v)
    v.outline_strip(2)
    assert _picture(v) == alone
    QApplication.sendEvent(v, QEvent(QEvent.Type.Leave))
    assert v._hover_stripe == -1


# ---- both, in the Measure tab -----------------------------------------------

def test_the_tab_joins_them_only_while_bars_are_shown():
    import inspect
    from ui.tabs.tab_measure import TabMeasure
    src = inspect.getsource(TabMeasure._refresh_pace_panel)
    assert "set_strip_link(" in src and "_details_hidden(self))" in src


def test_one_slot_highlights_both_and_does_nothing_else():
    from types import SimpleNamespace
    from ui.tabs.tab_measure import TabMeasure
    did = []
    tab = SimpleNamespace(
        _pace_panel=SimpleNamespace(highlight=lambda i: did.append(("bar", i))),
        _preview=SimpleNamespace(outline_strip=lambda i: did.append(("strip", i))))
    TabMeasure._highlight_strip_and_bar(tab, 3)
    assert did == [("bar", 3), ("strip", 3)]
