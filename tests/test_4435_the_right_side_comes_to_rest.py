"""4.3.135 (second review, N1 to N3): Measure's right side has one layout for
one window size. At some heights it swung between two forms without end,
because the rows of strip times were found out by painting."""
from __future__ import annotations

import pytest
from PyQt6.QtCore import QEvent, QObject, QRect
from PyQt6.QtWidgets import QApplication

from core.i18n import tr
from tests.test_4435_a_note_never_lies_on_the_chart import _wrong
from tests.test_4435_nothing_is_cut_in_the_smallest_window import (  # noqa: F401
    LANGS, _settle, buttons_as_in_the_app, language, window)

DAILY = ("en", "ja")
LANG = [x if x in DAILY else pytest.param(x, marks=pytest.mark.slow)
        for x in LANGS]


class _Unrest(QObject):
    n = 0

    def eventFilter(self, _o, e):      # noqa: N802 - Qt API
        if e.type() in (QEvent.Type.LayoutRequest, QEvent.Type.Resize,
                        QEvent.Type.Paint):
            self.n += 1
        return False


@pytest.fixture(autouse=True)
def _defaults():
    from core.settings import AppSettings
    keys = {"measure_details_collapsed": False, "pace_hint_enabled": True}
    for k, v in keys.items():
        AppSettings().set(k, v)
    yield
    for k, v in keys.items():
        AppSettings().set(k, v)


def _measuring(win, monkeypatch, tmp_path, strips):
    """A real page; *strips* of its strips read. With few read they are wide:
    then their times stand near the limit between one row and two just where
    the chart grows and shrinks, which is where the tab used to swing."""
    pitch, count = {30: (37, 30), 7: (124, 9)}.get(strips, (112, 10))
    from PIL import Image
    m = win._tab_measure
    win._tabs.setCurrentWidget(m)
    page = tmp_path / "page.tif"
    if not page.exists():
        Image.new("RGB", (1240, 1754), "white").save(page, dpi=(150, 150))
    m._preview.load_tiff([page])
    m._tiff_pages = [page]
    m._preview.set_stripe_rects(
        [QRect(65 + pitch * i, 120, pitch - 4, 1500) for i in range(count)],
        "base")
    monkeypatch.setattr(type(m._manager), "engine_active", True, raising=False)
    names = [f"S{i}" for i in range(30)]
    monkeypatch.setattr(m, "_locate_strip",
                        lambda s: (0, names.index(s), None))
    m._pace_patches = 21
    m._pace_times = {names[i]: (12.4 + i, i % 3 != 1) for i in range(strips)}
    m._pace_last = names[strips - 1]
    win.resize(900, 672)
    _settle(3)
    assert len(m._preview.stripe_x_centres()) == count, "the page is painted"
    return m


CASES = [
    ("Good reading speed", "#5cb85c", lambda m: m._set_autosave_banner(1234)),
    ("Too fast — read more slowly", "#ff6b6b",
     lambda m: m._on_autosave_failed("a", "b", "c")),
    ("Too fast — read more slowly", "#ff6b6b", lambda m: m._preview.set_notice(None)),
]


def _put(m, case):
    said, colour, note = case
    m._refresh_pace_panel(
        tr(said) + " · " + tr("{limit}.").format(
            limit="412 ms, 20. 8.4 s. 200 ms. " * 3), colour)
    note(m)


def _state(m):
    p, t = m._preview, m._pace_panel
    return (p._img_label.height(), p._notice_lbl.height(), t._bands, t._one_band,
            t.height(), m._pace_verdict_lbl.height(), m._pace_verdict_lbl.shown_text())


@pytest.mark.parametrize("folded", [False, True])
@pytest.mark.parametrize("strips", [1, 2, 7, 30])
@pytest.mark.parametrize("lang", LANG)
def test_every_height_comes_to_rest(
        window, monkeypatch, tmp_path, lang, strips, folded):  # noqa: F811
    win = window(lang)
    m = _measuring(win, monkeypatch, tmp_path, strips)
    win.setMinimumHeight(650)
    if folded:
        m._details_fold.toggle()
    app = QApplication.instance()
    watch = _Unrest()
    for w in (m._preview, m._preview._img_label, m._right_column, m._pace_panel,
              m._details_fold.button, m._details_fold.badge):
        w.installEventFilter(watch)
    n = (LANGS.index(lang) + strips) % len(CASES)
    bad, up = [], {}
    # every note and verdict meets every width; the languages share them out
    for wide, case in ((900, CASES[n]), (1280, CASES[(n + 1) % len(CASES)])):
        _put(m, case)
        assert len(m._pace_panel._columns) == strips
        assert m._pace_group.isHidden() == folded
        for high in [*range(650, 1001), *range(1000, 649, -7)]:
            win.resize(wide, high)
            quiet = 0
            for _ in range(40):         # a swinging layout never gets there
                watch.n = 0
                app.processEvents()
                quiet = 0 if watch.n else quiet + 1
                if quiet == 3:
                    break
            now = _state(m)
            if quiet < 3:
                bad.append((wide, high, "no rest", now))
            elif up.setdefault((wide, high), now) != now:
                bad.append((wide, high, "up and down differ", up[wide, high], now))
            if len(bad) > 5:
                break
    assert not bad, "\n".join(map(str, bad))
    assert not _wrong(m)


def test_two_rows_where_the_strips_stand_close_one_where_there_is_room(
        window, monkeypatch, tmp_path):  # noqa: F811
    win = window("en")
    m = _measuring(win, monkeypatch, tmp_path, 30)
    _put(m, CASES[2])
    seen = {}
    for size in ((900, 672), (900, 950), (1500, 1000), (2300, 1900)):
        win.resize(*size)
        _settle(2)
        seen[size] = m._pace_panel._bands
        got = m._preview.stripe_gap_at(
            m._preview._img_label.width(), m._preview._img_label.height(),
            list(range(30)))
        xs = m._preview.stripe_x_centres()
        real = (xs[-1] - xs[0]) / 29
        assert abs(got - real) < .6, (size, got, real)
    assert seen[900, 950] == 2 and seen[2300, 1900] == 1, seen


def test_failed_neighbours_can_be_read_and_the_tooltip_has_every_strip(
        window, monkeypatch, tmp_path):  # noqa: F811
    win = window("en")
    m = _measuring(win, monkeypatch, tmp_path, 30)
    m._pace_times = {f"S{i}": (1.4, i not in (3, 4, 19, 20)) for i in range(30)}
    # S3 is read again and fails again: now it is newer than its neighbour
    m._pace_times.pop("S3")
    m._pace_times["S3"] = (1.6, False)
    m._pace_times.pop("S29")
    m._pace_times["S29"] = (6.2, True)
    m._pace_last = "S29"
    _put(m, CASES[2])
    from PyQt6.QtGui import QFontMetrics
    t = m._pace_panel
    fm = QFontMetrics(t._time_font())
    for size in ((900, 672), (900, 950), (1280, 850), (2300, 1900)):
        win.resize(*size)
        _settle(3)
        placed = t._placed_columns(0, fm)
        for band in (0, 1):
            xs = [x for x, _t, _f, b in placed if b == band]
            assert all(b - a >= fm.height() for a, b in zip(xs, xs[1:])), size
        texts = [x[1] for x in placed]
        assert "6.2 s" in texts and "1.6 s ✕" in texts, (size, texts)
    tip = m._pace_group.toolTip()
    assert all(f"S{i}: " in tip for i in range(30))
    assert tip.index("S3: ") < tip.index("S4: ") < tip.index("S29: ")
    assert "reading this strip failed" in tip


def test_the_page_is_drawn_for_the_room_a_longer_note_leaves(
        window, monkeypatch, tmp_path):  # noqa: F811
    win = window("en")
    m = _measuring(win, monkeypatch, tmp_path, 2)
    win.resize(1280, 800)
    _put(m, CASES[0])
    _settle(2)
    p = m._preview
    for put in (lambda: m._on_autosave_failed("a", "b", "c"),
                lambda: m._set_autosave_banner(32),
                lambda: p.set_notice(None)):
        put()
        _settle(1)
        assert p._painted_for == p._img_label.size()
        assert p._img_label.pixmap().deviceIndependentSize().height() \
            <= p._img_label.height()


SCREENS = {"main": (0, 0, 1512, 900), "above": (0, -1400, 2560, 1400),
           "left": (-2560, 0, 2560, 1400), "right": (1512, 0, 2560, 1400)}


@pytest.mark.parametrize("other", ["above", "left", "right", None])
def test_a_window_stays_on_the_monitor_it_was_stored_on(
        qtbot, monkeypatch, other):
    from types import SimpleNamespace
    import ui.main_window as mw

    def screen(name):
        r = QRect(*SCREENS[name])
        return SimpleNamespace(name=name, geometry=lambda: r,
                               availableGeometry=lambda: r)
    all_ = [screen("main")] + ([screen(other)] if other else [])

    class App(mw.QApplication):
        screens = staticmethod(lambda: all_)
        primaryScreen = staticmethod(lambda: all_[0])      # noqa: N815
    monkeypatch.setattr(mw, "QApplication", App)
    x, y = SCREENS[other or "above"][:2]
    stored = QRect(x + 300, y + 100, 1500, 1200)
    got = mw.MainWindow._screen_under(stored)
    assert got.name == (other or "main")
    # a window half on each: the one with more of it
    assert mw.MainWindow._screen_under(QRect(10, 10, 800, 700)).name == "main"
