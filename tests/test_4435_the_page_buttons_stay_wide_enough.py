"""4.3.135, round 2 (owner's finding): the page buttons of a narrow preview were
7 to 10 px wide after the appearance had changed. Asked of the laid-out width."""
from __future__ import annotations

import pytest
from PyQt6.QtWidgets import QWidget

from tests.test_4435_nothing_is_cut_in_the_smallest_window import (  # noqa: F401
    EVERY, _pages, _settle, buttons_as_in_the_app, language, window)


def _sheets():
    from ui.theme import _APPEARANCE_STYLE
    return {mode: _APPEARANCE_STYLE[mode][0] for mode in ("light", "dark", "neutral")}


def _check(p, where):
    for b in (p._prev_btn, p._next_btn):
        assert b.isVisible(), where
        assert b.width() >= 40, (where, b.text(), b.width())
        assert b.height() >= 24, (where, b.text(), b.height())
        assert b.fontMetrics().horizontalAdvance(b.text().upper()) < b.width(), where


@pytest.mark.parametrize("lang", EVERY)
def test_in_every_tab_and_appearance(window, tmp_path, lang):  # noqa: F811
    win = window(lang)
    pages = _pages(tmp_path, 12)
    tabs = [win._tab_chart, win._tab_print, win._tab_measure]
    for t in tabs:
        t._preview.load_tiff(pages)
    seen = set()
    for mode in ("light", "dark", "neutral", "dark", "light"):
        win.setStyleSheet(_sheets()[mode])      # what a switch does to them all
        win.apply_theme(mode)
        for wide in (900, 1500, 900):           # to words and back
            win.resize(wide, 820)
            for t in tabs:
                win._tabs.setCurrentWidget(t)
                _settle(1)
                _check(t._preview, (mode, wide, type(t).__name__))
                seen.add(t._preview._nav_compact)
    assert seen == {True, False}


@pytest.mark.parametrize("mode", ["light", "dark", "neutral"])
def test_a_preview_in_a_window_of_its_own(qtbot, buttons_as_in_the_app,  # noqa: F811
                                          tmp_path, mode):
    """Soft proof and any other window with this preview."""
    from ui.tiff_preview import TiffPreview
    w = QWidget()           # (no layout: it would not let it get narrower)
    p = TiffPreview(w)
    qtbot.addWidget(w)
    w.setStyleSheet(_sheets()["light"])
    w.resize(900, 500)
    p.resize(300, 500)
    w.show()
    p.load_tiff(_pages(tmp_path, 12))
    _settle(1)
    assert p._nav_compact
    _check(p, "first")
    w.setStyleSheet(_sheets()[mode])
    p.set_appearance(mode)
    _settle(1)
    _check(p, "switched")
    for wide in (900, 300, 900):
        p.resize(wide, 500)
        _settle(1)
        assert p._nav_compact == (wide == 300)
        _check(p, wide)


def test_a_preview_goes_away_without_the_garbage_collector(qapp):
    """It watches its own room. Held by that watch it stayed until a
    collection and got its last events when its Python side was empty."""
    import weakref
    from core.gc_guard import gc
    from ui.tiff_preview import TiffPreview
    assert not gc.isenabled()       # (the app's rule: only between events)
    p = TiffPreview()
    p.show()
    qapp.processEvents()
    gone = weakref.ref(p)
    del p
    assert gone() is None
