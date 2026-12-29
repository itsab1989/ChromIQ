"""4.3.135, round 2 (owner's finding): Create Chart's left column showed two
scroll bars side by side while its log was half empty. The log gives way first,
then the options scroll, and only then the module, alone. Never two bars that
touch, on any tab."""
from __future__ import annotations

import pytest
from PyQt6.QtCore import QPoint, QRect
from PyQt6.QtWidgets import QAbstractScrollArea

from tests.test_4435_nothing_is_cut_in_the_smallest_window import (  # noqa: F401
    EVERY, _settle, buttons_as_in_the_app, language, window)
from ui.fade_scroll import OPTIONS_LEAST
from ui.widgets import LOG_MIN_LINES, log_height_for_lines


def _bars(win):
    """Every vertical scroll bar on screen: its area and its place."""
    out = []
    for area in win.findChildren(QAbstractScrollArea):
        bar = area.verticalScrollBar()
        if bar.isVisible() and not bar.visibleRegion().isEmpty():
            seen = bar.visibleRegion().boundingRect()
            out.append((area, QRect(bar.mapTo(win, QPoint(0, 0)) + seen.topLeft(),
                                    seen.size())))
    return out


def _touching(win):
    bars = _bars(win)
    return [(type(a).__name__, type(b).__name__, r, s)
            for i, (a, r) in enumerate(bars) for b, s in bars[i + 1:]
            if r.adjusted(-6, 0, 6, 0).intersects(s)]


def _state(tab):
    options = tab._manual_scroll if tab._stack.currentIndex() else tab._guided_scroll
    return (tab._stack_scroll.verticalScrollBar().isVisible(),
            options.verticalScrollBar().isVisible(), options.height(),
            tab._log.height(), tab._stack_scroll.height())


def _module(win, mode):
    tab = win._tab_chart
    win._tabs.setCurrentWidget(tab)
    (tab._guided_btn if mode == "guided" else tab._manual_btn).click()
    _settle()
    return tab


@pytest.mark.parametrize("mode", ["guided", "manual"])
@pytest.mark.parametrize("lang", EVERY)
def test_one_scroll_bar_and_the_log_gives_way_first(window, lang, mode):  # noqa: F811
    win = window(lang, size=(1148, 1000))
    tab = _module(win, mode)
    options = tab._manual_scroll if mode == "manual" else tab._guided_scroll
    step = 6 if lang in ("en", "ru") else 24
    down = list(range(1000, 671, -step)) + [672]
    first = {}
    for high in down + down[::-1]:
        win.resize(1148, high)
        _settle(1)
        state = _state(tab)
        assert not _touching(win), (high, _touching(win))
        module_bar, options_bar = state[:2]
        assert not (module_bar and options_bar), high
        smallest = log_height_for_lines(tab._log, LOG_MIN_LINES)
        if module_bar:
            assert tab._log.height() <= smallest + 1, (high, state)
        else:
            assert options.height() >= min(
                OPTIONS_LEAST, options.widget().sizeHint().height()), (high, state)
        for _ in range(3):              # it stands still
            _settle(1)
            assert _state(tab) == state, high
        # the same height gives the same form, from either side
        assert first.setdefault(high, state[:3]) == state[:3], high


def test_at_the_owners_size_output_stays_in_view(window):  # noqa: F811
    win = window("en", size=(1148, 820))
    tab = _module(win, "guided")
    assert not tab._stack_scroll.verticalScrollBar().isVisible()


@pytest.mark.parametrize("lang", ["en", "de", "ru", "ja"])
def test_no_tab_has_two_bars_side_by_side(window, lang):  # noqa: F811
    win = window(lang)
    for size in ((900, 672), (1148, 820), (1280, 760)):
        win.resize(*size)
        for i in range(win._tabs.count()):
            win._tabs.setCurrentIndex(i)
            tab = win._tabs.widget(i)
            for name in ("_guided_btn", "_manual_btn", "_import_btn"):
                button = getattr(tab, name, None)
                if button is not None and button.isVisible() and button.isEnabled():
                    button.click()
                _settle(2)
                assert not _touching(win), (size, i, name, _touching(win))
