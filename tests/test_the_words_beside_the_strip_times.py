"""The words round the strip reading times: short, quiet, broken where it means something (the owner, 2026-12-30)."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from PyQt6.QtCore import QRect, QSize
from PyQt6.QtGui import QFontMetricsF

from ui import theme
from ui.side_times_panel import SideTimesPanel, UnderTimesPanel, fold
from ui.strip_times_panel import Bar, StripTimesPanel
from ui.tabs.tab_measure import TabMeasure

I18N = Path(__file__).parent.parent / "data" / "i18n"
LANGUAGES = sorted(p.stem for p in I18N.glob("*.json") if not p.stem.startswith("parameters"))
WORDS = ("Reading times", "Pass 2 (UV light)", "1 = pass 1 (lamp)", "Pass 1 (lamp)")


@pytest.mark.parametrize("bars, words", [
    ([], ["Reading times"]),
    ([False, False], ["Pass 2 (UV light)"]),
    ([True, True], ["Pass 1 (lamp)"]),
    ([False, True], ["Pass 2 (UV light)", "1 = pass 1 (lamp)"])])
def test_which_pass_is_always_said(bars, words):
    assert TabMeasure._times_words(SimpleNamespace(
        _pace_dual_bars=bars, _pace_panel=SimpleNamespace(_bars=bars or [1]))) == words


def test_the_hint_says_how_many_patches_a_strip_has():
    """Never "(1 patches per strip)"."""
    assert [TabMeasure._times_title(n, []) for n in (0, 1, 15)] == [
        "Strip reading times", "Strip reading times (1 patch per strip)", "Strip reading times (15 patches per strip)"]
    assert TabMeasure._times_title(1, [False]) == "Strip reading times, pass 2 (UV light)"


@pytest.mark.parametrize("language", ["en", *LANGUAGES])
def test_a_line_breaks_only_before_a_bracket_or_between_words(qapp, language):
    said = {} if language == "en" else json.loads((I18N / f"{language}.json").read_text(encoding="utf-8"))
    fm = QFontMetricsF(StripTimesPanel(None)._font())
    for key in WORDS:
        text = said.get(key, key)
        lines = fold(text, fm, SideTimesPanel.WIDE - 5)
        assert len(lines) <= 2 and "".join(lines).replace(" ", "") == text.replace(" ", "")
        assert all(line.count("(") == line.count(")") for line in lines), lines
        assert all(fm.horizontalAdvance(line) <= SideTimesPanel.WIDE - 5 for line in lines), lines


class _Sheet:
    """What the panel asks the preview for: a page, its strips and the size of its area."""

    def __init__(self, wide, high, page, last):
        n = 30
        step = (last - 300) // n
        self._stripe_rects = [QRect(300 + i * step, 300, step, 1900) for i in range(n)]
        self._pixmap = SimpleNamespace(width=lambda: page[0], height=lambda: page[1])
        self._img_label = SimpleNamespace(size=lambda: QSize(wide, high))


def _under(wide, high, page, last):
    sheet = _Sheet(wide, high, page, last)
    p = UnderTimesPanel.__new__(UnderTimesPanel)
    StripTimesPanel.__init__(p)
    p._preview = sheet
    p.resize(wide, p.room())
    s = min((wide - 20) / page[0], (high - p.height() - 20) / page[1])
    left = (wide - page[0] * s) / 2
    p.set_position_provider(lambda: [int(left + r.center().x() * s) for r in sheet._stripe_rects])
    return p


@pytest.mark.parametrize("language", ["en", *LANGUAGES])
@pytest.mark.parametrize("wide, high", [(509, 397), (696, 525), (1300, 760)])
def test_the_shortest_good_time_is_never_missing_under_a_sheet(qapp, monkeypatch, language, wide, high):
    """On a wide sheet it vanished, or stood at the panel's edge."""
    from ui import side_times_panel, strip_times_panel
    said = {} if language == "en" else json.loads((I18N / f"{language}.json").read_text(encoding="utf-8"))
    for module in (side_times_panel, strip_times_panel):
        monkeypatch.setattr(module, "tr", lambda t: said.get(t, t))
    for page in ((3508, 2480), (2480, 3508)):
        p = _under(wide, high, page, page[0] - 100)
        p.words = [said.get(w, w) for w in ("Pass 2 (UV light)", "1 = pass 1 (lamp)")]
        for bars in ([Bar(0, 5.0, "ok", 12.3)], [Bar(0, 5.0, "ok", 4.4), Bar(1, 5.0, "ok", 3.1)]):
            p._bars = bars
            d, fm, least = p.drawing(), QFontMetricsF(p._font()), p.least_words()
            if d.label is None:
                line = p.title_line()
                assert p._own_line() and p.words[0] in line and least in line
                place = p.title_place()
                assert place.left() >= 4 and place.right() <= p.width() - p.corner[0], line
                assert place.bottom() <= p.height() and fm.horizontalAdvance(line) <= place.width(), line
            else:
                r, text = d.label
                assert not p._own_line() and text == least
                assert r.left() > d.band.right() and r.right() <= p.width() - p.corner[0]
            if d.band.right() > p.width() - p.corner[0]:
                assert p.CROSS + d.cross[0] <= p.height() - p.corner[1], "the last strips' bars stand above the round buttons"


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_unit_stands_after_the_number(language):
    """Beside the turned sheet it is drawn on its own, outside the column of the numbers."""
    said = json.loads((I18N / f"{language}.json").read_text(encoding="utf-8"))
    assert said.get("{secs} s", "{secs} s").startswith("{secs}")


def test_the_signs_under_the_upright_sheet_keep_their_distances(qapp):
    p = _under(696, 525, (2480, 3508), 2380)
    p.newest = 2
    p._bars = [Bar(0, 1.0, "fast", 4.4, True), Bar(1, 5.0, "ok", 4.4, False, True), Bar(2, 20.0, "ok", 4.4)]
    d = p.drawing()
    digits = QFontMetricsF(p._font(bold=True)).tightBoundingRect("6.4").height()
    number = next(r for i, r, _t in d.numbers if i == 2).center().y()
    assert number - digits / 2 >= 6
    assert number + digits / 2 + 5 <= min(r.top() for _b, r, _h in d.bars)
    small = p._font(bold=True)
    small.setPixelSize(10)
    one = QFontMetricsF(small).tightBoundingRect("1").height() / 2
    assert d.ones and all(p.BASE + 2 <= r.center().y() - one and r.center().y() + one <= p.ROOM - 3 for _i, r in d.ones)
    assert p.CROSS + d.cross[0] <= p.ROOM - 3


def test_one_size_and_only_the_newest_time_is_bold(qapp):
    assert UnderTimesPanel._font is SideTimesPanel._font is StripTimesPanel._font
    for p in (StripTimesPanel(None),):
        assert p._font().pixelSize() == p._font(bold=True).pixelSize() == 12
        assert not p._font().bold()


@pytest.mark.parametrize("mode, ground", [("light", "#efebe6"), ("dark", "#111111"), ("neutral", "#e2e2e2")])
def test_the_words_are_readable(qapp, monkeypatch, mode, ground):
    from ui.tiff_preview import chip_contrast
    monkeypatch.setattr(theme, "active_mode", lambda: mode)
    assert chip_contrast(StripTimesPanel(None)._word_ink().name(), ground) >= 4.5
