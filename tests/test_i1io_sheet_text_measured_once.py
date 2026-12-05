"""P1 of Knut's test of 4.3.91 (4.3.93): the i1iO sheet text's depth and reach
are measured once per style, not on every area-fit call.

A preset load on his rectangular presets took 24 to 45 s and one margin step
4 to 5 s, because `sheet_text_floor_mm` measured the line's fonts at 1200 dpi
on every call (77,000 font measurements per load). The two measurements now
keep their answer per style; this pins that they are made once, and that the
kept answer is the one a fresh measurement gives."""
from __future__ import annotations

import pytest

from workflow.i1io import chart as C


@pytest.fixture
def fresh_caches():
    C._sheet_text_half_depth_mm.cache_clear()
    C._sheet_text_reach_up_mm.cache_clear()
    yield
    C._sheet_text_half_depth_mm.cache_clear()
    C._sheet_text_reach_up_mm.cache_clear()


STYLES = (None, C.DEFAULT_TEXT_STYLE,
          C.SheetTextStyle(family="Inter", bold=False, italic=True, size_mm=4.0))


def test_the_fonts_are_measured_once_per_style(fresh_caches, monkeypatch):
    calls = []
    real = C._line_fonts

    def counting(dpi, style):
        calls.append(style)
        return real(dpi, style)

    monkeypatch.setattr(C, "_line_fonts", counting)
    for _ in range(200):
        for style in STYLES:
            kw = {"sheet_text_bottom_mm": 12.0}
            if style is not None:
                kw.update(chart_text_font=style.family)
            C.sheet_text_floor_mm(kw)
            C.sheet_text_half_depth_mm(style)
            C.sheet_text_reach_up_mm(style)
    # depth and reach, once each per distinct style asked for
    assert len(calls) <= 2 * (len(STYLES) + 1), len(calls)


@pytest.mark.parametrize("style", STYLES)
def test_the_kept_answer_is_a_fresh_measurement(fresh_caches, style):
    key = C._line_font_key()
    fresh_depth = C._sheet_text_half_depth_mm.__wrapped__(style, *key)
    fresh_reach = C._sheet_text_reach_up_mm.__wrapped__(style, *key)
    for _ in range(3):
        assert C.sheet_text_half_depth_mm(style) == fresh_depth
        assert C.sheet_text_reach_up_mm(style) == fresh_reach


def test_a_changed_logo_size_is_measured_again(fresh_caches, monkeypatch):
    """The key carries what the fonts depend on besides the style, so a table
    fact changed in a session is never answered from an older measurement."""
    before = C.sheet_text_reach_up_mm(None)
    monkeypatch.setattr(C, "_line_font_key",
                        lambda: (99.0, float(C.TEXT_CAP_MM), C.WORDMARK_FONT))
    C.sheet_text_reach_up_mm(None)
    assert C._sheet_text_reach_up_mm.cache_info().misses == 2
    assert before > 0
