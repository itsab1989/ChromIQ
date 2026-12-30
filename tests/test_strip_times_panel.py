"""The strip reading times are small bars under their strips (#131, Knut
2026-07-26; as bars: Basti, 2026-12-29, 4.3.135).

Geometry, not looks: every bar stands under the position provider's CURRENT
answer (stored positions went stale when the preview changed its size,
Sebastian, 2026-08-11), no two numbers touch, and the panel's height never
depends on what is drawn in it.
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QEvent                       # noqa: E402
from PyQt6.QtWidgets import QApplication, QWidget     # noqa: E402

from ui.strip_times_panel import (                    # noqa: E402
    VERDICT_INK, Bar, StripTimesPanel)

#: how a strip can have been read: the verdict's kind, and whether it failed
GOOD, CLOSE, FAST = ("ok", False), ("close", False), ("fast", False)
FAILED, MISREAD = ("fast", True), ("close", True)


def B(index, seconds, how=GOOD, limit=None):
    return Bar(index, seconds, how[0], limit, how[1])


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def _panel(xs, bars, *, width=700, newest=None):
    p = StripTimesPanel()
    p.resize(width, p.HEIGHT)
    p.set_position_provider(lambda: list(xs))
    p.set_bars(bars)
    p.newest = newest
    return p


def test_it_stays_out_of_the_way_until_there_is_something_to_say(qapp):
    panel = StripTimesPanel()
    assert panel.isHidden() and panel.sizeHint().height() == panel.HEIGHT      # (its room is the tab's to give)
    panel.set_bars([B(0, 5.1)])
    assert not panel.isHidden() and panel.sizeHint().height() == panel.HEIGHT
    panel.clear()
    assert panel.isHidden() and panel.sizeHint().height() == panel.HEIGHT      # (its room is the tab's to give)
    assert panel.drawing() is None


def test_the_height_is_always_the_same(qapp):
    """What is painted must never decide how high the chart is: with one or
    two rows of numbers the tab swung between two layouts."""
    seen = set()
    for n in (1, 2, 7, 22, 45):
        for pitch in (4, 9, 30, 60):
            p = _panel([40 + pitch * i for i in range(n)],
                       [B(i, 3.0 + i, FAILED if i % 5 == 3 else GOOD, 4.4)
                        for i in range(n)], newest=n - 1)
            p.grab()
            seen.add((p.sizeHint().height(), p.minimumHeight()))
    assert seen == {(StripTimesPanel.HEIGHT, StripTimesPanel.HEIGHT)}


def test_positions_come_from_the_provider_at_paint_time(qapp):
    where = [80, 240, 400]
    p = _panel(where, [B(i, 5.0, GOOD, 4.0) for i in range(3)])
    p.set_position_provider(lambda: where)
    assert [round(r.center().x()) for _b, r, _h in p.drawing().bars] == where
    where[:] = [60, 180, 300]
    assert [round(r.center().x()) for _b, r, _h in p.drawing().bars] == where


@pytest.mark.parametrize("n", [1, 2, 7, 22, 45])
@pytest.mark.parametrize("pitch", [4, 6, 9, 14, 30, 60])
def test_bars_and_numbers_never_touch_and_nothing_is_cut(qapp, n, pitch):
    width = max(200, 2 * 20 + pitch * n)
    xs = [20 + pitch * i for i in range(n)]
    for newest in {0, n // 2, n - 1}:
        states = [(GOOD, FAILED, MISREAD, FAST, CLOSE)[i % 5] for i in range(n)]
        p = _panel(xs, [B(i, 9.9 if s in (GOOD, CLOSE) else 1.4, s, 4.4)
                        for i, s in enumerate(states)], width=width, newest=newest)
        d = p.drawing()
        assert d == p.drawing(), "the same at every repaint"
        assert len(d.bars) == n
        rects = [r for _b, r, _h in d.bars]
        assert all(b.left() - a.right() >= 1 for a, b in zip(rects, rects[1:]))
        for b, r, hollow in d.bars:
            assert r.width() <= p.WIDEST and p.LEAST <= r.height() <= p.FULL
            assert r.bottom() == p.BASE and r.top() > p.NUMBERS + 8
            assert hollow == ((b.kind, b.failed) == FAST and r.width() >= p.HOLLOW)
        arm, pen = d.cross
        assert arm >= 1 and (n == 1 or pitch - 2 * arm - .71 * pen >= 1), "the ✕ apart"
        assert newest in [i for i, _r, _t in d.numbers], "the newest always"
        assert len(d.numbers) in (1, n), "all or only the newest"
        for i, r, text in d.numbers:
            assert r.left() >= 0 and r.right() <= width and r.top() >= -2
            assert text.endswith(" s") == (i == newest)
        row = sorted(r.left() for _i, r, _t in d.numbers)
        ends = sorted(r.right() for _i, r, _t in d.numbers)
        assert all(b - a >= p.AIR for a, b in zip(ends, row[1:]))
        assert d.band.left() >= 0 and d.band.right() <= width
        if d.label:
            r = d.label[0]
            assert 0 <= r.left() and r.right() <= width
            assert r.left() > d.band.right() or r.right() < d.band.left()
        p.grab()
    if pitch == 60:
        assert len(d.numbers) == n


def test_the_height_says_the_verdict(qapp):
    """Twice the limit is full; good reaches the line, too fast never does,
    also inside the verdict's own margin (`too_fast_tolerance_percent`)."""
    p = StripTimesPanel
    line = p.FULL / 2

    def high(secs, state, limit=4.0):
        return _panel([50], [B(0, secs, state, limit)]).drawing().bars[0][1].height()
    assert high(8.0, GOOD) == high(30.0, GOOD) == p.FULL
    assert high(6.0, GOOD) == pytest.approx(line * 1.5)
    assert high(3.95, CLOSE) == line and high(4.2, CLOSE) > line
    assert high(3.91, FAST) < line and high(3.0, FAST) < line
    assert high(3.99, FAILED) < line < high(7.0, MISREAD)
    assert high(0.1, FAILED) == p.LEAST


def test_the_line_names_a_time_only_where_every_strip_has_the_same(qapp):
    xs = [50, 100, 150]
    same = _panel(xs, [B(i, 5.0, GOOD, 4.35) for i in range(3)])
    assert same.drawing().label[1] == "min 4.4 s", "rounded up, as the verdict's"
    other = _panel(xs, [B(0, 5.0, GOOD, 4.4), B(1, 3.0, GOOD, 2.2)])
    d = other.drawing()
    assert d.label[1] == "minimum" and d.band is not None
    assert d.bars[0][1].height() < d.bars[1][1].height(), "each by its own"
    none = _panel(xs, [B(0, 5.0), B(1, 2.5)]).drawing()
    assert none.label is None and none.band is None
    assert none.bars[0][1].height() == 2 * none.bars[1][1].height()
    # a strip that failed before the count was known takes the page's limit
    mixed = _panel(xs, [B(0, 1.0, FAILED), B(1, 5.0, GOOD, 4.0)])
    assert mixed.drawing().bars[0][1].height() == StripTimesPanel.LEAST
    # across the whole page, also with one strip read
    d = _panel(xs, [B(1, 5.0, GOOD, 4.0)]).drawing()
    assert d.band.left() < 50 and d.band.right() > 150


def test_a_page_turned_on_its_side_has_its_bars_beside_each_other(qapp):
    """Its strips lie above each other: they share one x."""
    p = _panel([300] * 9, [B(i, 5.0, GOOD, 4.0) for i in range(9)], newest=8)
    xs = [r.center().x() for _b, r, _h in p.drawing().bars]
    assert xs == sorted(xs) and min(b - a for a, b in zip(xs, xs[1:])) > 20
    # upside down: from right to left, still each under its own
    p = _panel([400, 300, 200], [B(0, 5.0, GOOD, 4.0), B(2, 5.0, GOOD, 4.0)])
    assert [r.center().x() for _b, r, _h in p.drawing().bars] == [400, 200]


def test_a_strip_index_the_provider_cannot_answer_is_skipped(qapp):
    p = _panel([40], [B(0, 5.1), B(5, 9.9)])
    assert [b.index for b, _r, _h in p.drawing().bars] == [0]
    p.set_position_provider(lambda: [])
    assert p.drawing() is None
    p.set_position_provider(None)
    assert p.drawing() is None
    p.grab()


def test_a_decimal_comma_where_the_language_has_one(qapp, monkeypatch):
    from core import i18n
    monkeypatch.setattr(i18n, "_language", "de", raising=False)
    from core.i18n import decimal_text
    p = _panel([100], [B(0, 7.7, GOOD, 4.4)], newest=0)
    assert p.drawing().numbers[0][2].startswith(decimal_text(7.7, 1))


@pytest.mark.parametrize("pitch", [7, 9, 10, 11, 14, 30])
def test_a_strip_read_too_fast_but_kept_is_hollow_in_both_views(qapp, pitch):
    """Upright and beside the turned chart, from 50 strips in the smallest window to 7 wide ones. Filled means another
    state; up to 4.3.140 a bar narrower than 7 px was filled."""
    from ui.side_times_panel import SideTimesPanel
    xs = [40 + pitch * i for i in range(3)]
    marks = [B(0, 6, GOOD, 4), B(1, 2, FAST, 4), B(2, 6, GOOD, 4)]
    up = _panel(xs, marks, newest=2)

    class Beside(SideTimesPanel):
        def _columns(self):
            return [float(x) for x in xs], float(pitch)
    side = Beside(None)
    side.set_position_provider(lambda: xs)
    side.resize(112, 160)
    side.set_bars(marks)
    side.newest = 2
    for p, sideways in ((up, False), (side, True)):
        _b, r, hollow = p.drawing().bars[1]
        assert hollow, pitch
        x, y = (side.FROM + r.height() / 2, xs[1]) if sideways else (r.center().x(), r.center().y())
        im = p.grab().toImage()
        k = im.width() / p.width()
        inside = im.pixelColor(int(x * k), int(y * k))
        assert inside.saturation() < 120, (pitch, sideways, inside.name())


def test_before_the_first_strip_there_is_a_band_and_no_time(qapp):
    p = _panel([100, 130, 160], [])
    assert p.drawing() is None
    p.waiting = True
    assert p.drawing().band is None and p.drawing().label is None, "nothing known, nothing claimed"
    p.expected = 4.4
    d = p.drawing()
    assert d.band is not None and d.label[1] == "min 4.4 s" and not d.bars and not d.numbers


def test_the_colours_are_the_apps_accents(qapp):
    from ui.styles import SPEC_AMBER, SPEC_GREEN, SPEC_MAGENTA
    assert VERDICT_INK == {"ok": SPEC_GREEN, "close": SPEC_AMBER,
                             "fast": SPEC_MAGENTA}

    def at(p, i, dy=3):
        r = p.drawing().bars[i][1]
        im = p.grab().toImage()
        k = im.width() / p.width()
        return im.pixelColor(int(r.center().x() * k), int((r.bottom() - dy) * k)).name()
    p = _panel([50, 100, 150], [B(0, 6, GOOD, 4), B(1, 6, GOOD, 4),
                                B(2, 1, FAILED, 4)], newest=1)
    assert at(p, 1) == SPEC_GREEN and at(p, 2) == SPEC_MAGENTA
    assert at(p, 0) not in (SPEC_GREEN, SPEC_MAGENTA), "an older one is paler"
    narrow = _panel([50, 58], [B(0, 2, FAST, 4), B(1, 6, GOOD, 4)], newest=1)
    assert at(narrow, 0) != SPEC_MAGENTA == at(narrow, 0, 1), "narrow: hollow as well"
    wide = _panel([50, 90], [B(0, 2, FAST, 4), B(1, 6, GOOD, 4)], newest=1)
    assert at(wide, 0) != SPEC_MAGENTA == at(wide, 0, 1), "wide: hollow"
    for how in (CLOSE, MISREAD):
        p = _panel([50, 90], [B(0, 6, how, 4), B(1, 6, GOOD, 4)], newest=1)
        assert at(p, 0) == SPEC_AMBER
    # nothing to judge by: grey
    from PyQt6.QtGui import QColor
    c = QColor(at(_panel([50], [B(0, 6)], newest=0), 0))
    assert max(c.red(), c.green(), c.blue()) - min(c.red(), c.green(), c.blue()) < 12


def test_neutral_says_it_without_a_hue(qapp):
    """Dark for the newest, the too-fast and the failed; quiet for the rest."""
    from tests.test_neutral_states_and_configs import _in_appearance
    from ui.theme import active_mode
    was = active_mode()
    p = _panel([50, 100, 150, 200, 250, 300],
               [B(0, 6, GOOD, 4), B(1, 4.1, CLOSE, 4), B(2, 2, FAST, 4),
                B(3, 1, FAILED, 4), B(4, 9, MISREAD, 4), B(5, 6, GOOD, 4)], newest=5)
    try:
        _in_appearance("neutral")
        im = p.grab().toImage()
        k = im.width() / p.width()
        light = []
        for _b, r, _h in p.drawing().bars:
            # (the darkest at its foot: a hollow bar is only an outline)
            c = min((im.pixelColor(int(r.center().x() * k), y)
                     for y in range(int((r.bottom() - 3) * k), int(r.bottom() * k))),
                    key=lambda c: c.lightness())
            assert max(c.red(), c.green(), c.blue()) - min(c.red(), c.green(), c.blue()) <= 6
            light.append(c.lightness())
        assert min(light[:2]) - max(light[2:]) > 60, light
        for x in range(0, im.width(), 2):
            for y in range(0, im.height(), 2):
                c = im.pixelColor(x, y)
                assert c.hsvSaturation() < 25, (x, y, c.name())
    finally:
        _in_appearance(was)


def test_the_panel_follows_the_preview_it_is_anchored_to(qapp):
    host = QWidget()
    host.resize(800, 300)
    preview = QWidget(host)
    preview.setGeometry(40, 0, 700, 200)
    p = StripTimesPanel(host)
    p.setGeometry(10, 210, 760, p.HEIGHT)
    p.set_reference_widget(preview)
    p.set_position_provider(lambda: [100])
    p.set_bars([B(0, 5.0, GOOD, 4.0)])
    assert p.drawing().bars[0][1].center().x() == 130


def test_a_panel_being_torn_down_does_not_mind_a_last_resize(qapp):
    """Its attributes can go before its widget does (4.3.135)."""
    panel, preview = StripTimesPanel(), QWidget()
    panel.set_reference_widget(preview, preview)
    panel.__dict__.clear()
    assert panel.eventFilter(preview, QEvent(QEvent.Type.Resize)) is False
