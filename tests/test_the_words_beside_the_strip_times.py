"""The words round the strip reading times: short, quiet, broken where it means something (the owner, 2026-12-30)."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from PyQt6.QtGui import QFontMetricsF

from ui import theme
from ui.side_times_panel import SideTimesPanel, UnderTimesPanel, fold
from ui.strip_times_panel import StripTimesPanel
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
