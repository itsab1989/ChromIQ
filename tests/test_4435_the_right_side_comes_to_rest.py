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
    keys = {"measure_strip_times_hidden": False, "pace_hint_enabled": True}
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
    ("Good reading speed", "ok", lambda m: m._set_autosave_banner(1234)),
    ("Too fast — read more slowly", "fast",
     lambda m: m._on_autosave_failed("a", "b", "c")),
    ("Too fast — read more slowly", "fast", lambda m: m._preview.set_notice(None)),
]


def _put(m, case):
    said, colour, note = case
    m._refresh_pace_panel(
        tr(said) + " · " + tr("{limit}.").format(
            limit="412 ms, 20. 8.4 s. 200 ms. " * 3), colour)
    note(m)


def _state(m):
    p, t = m._preview, m._pace_panel
    return (p._img_label.height(), p._notice_lbl.height(),
            t.height(), p._nav.height(), p._page_label.text())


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
        assert len(m._pace_panel._bars) == strips
        assert m._pace_panel.isHidden() == folded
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


@pytest.mark.parametrize("lang", ["de", "ja"])
def test_the_left_side_comes_to_rest_on_the_way_up_too(
        window, monkeypatch, tmp_path, lang):  # noqa: F811
    """4.3.141: "Keep calm!" came and went without end at every height from 850
    to 885 px reached from below (German, French), and the whole window was
    painted with it. The column still counted the log at its height before."""
    win = window(lang)
    m = _measuring(win, monkeypatch, tmp_path, 2)
    win.setMinimumHeight(650)
    app = QApplication.instance()
    watch = _Unrest()
    m.installEventFilter(watch)
    _put(m, CASES[0])
    bad, forms = [], {}
    for high in [*range(1000, 649, -5), *range(650, 1001, 5),
                 *range(1000, 649, -11), *range(650, 1001, 3)]:
        win.resize(900, high)
        quiet = 0
        for _ in range(40):
            watch.n = 0
            app.processEvents()
            quiet = 0 if watch.n else quiet + 1
            if quiet == 3:
                break
        form = (m._calm_outer.maximumHeight() > 0, m._log.height(),
                m._g_column.indexOf(m._g_view_wrap) >= 0)
        if quiet < 3:
            bad.append((high, "no rest"))
        elif forms.setdefault(high, form) != form:
            bad.append((high, "up and down differ", forms[high], form))
    assert not bad, bad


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


@pytest.mark.parametrize("other", ["above", "left", "right"])
def test_the_window_starts_on_that_monitor_with_its_size(
        qtbot, monkeypatch, tmp_path, other):
    """The start itself, not only the choice of the screen."""
    from types import SimpleNamespace
    import ui.main_window as mw
    from core.settings import AppSettings

    def screen(name):
        r = QRect(*SCREENS[name])
        return SimpleNamespace(name=name, geometry=lambda: r,
                               availableGeometry=lambda: r)
    all_ = [screen("main"), screen(other)]

    class App:
        screens = staticmethod(lambda: all_)
        primaryScreen = staticmethod(lambda: all_[0])      # noqa: N815

        def __getattr__(self, name):
            return getattr(QApplication, name)
    x, y = SCREENS[other][:2]
    stored = QRect(x + 300, y + 100, 1500, 1200)
    monkeypatch.setattr(mw, "QApplication", App())
    # (the offscreen platform has one small screen and would move it there)
    monkeypatch.setattr(mw.MainWindow, "restoreGeometry",
                        lambda self, _b: self.setGeometry(stored) or True)
    s = AppSettings()
    s.set("custom_output_path", str(tmp_path / "out"))
    s.set("window_geometry", b"stored")
    try:
        win = mw.MainWindow(s)
        qtbot.addWidget(win)
    finally:
        s.set("window_geometry", None)
    assert win.geometry() == stored
