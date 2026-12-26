"""#131 (Knut, 2026-07-26): each engine's help must show, side by side, what
that engine gives you and what the ArgyllCMS original does not.

The tables are the answer to "which of these should I switch on?", so they are
pinned here — including the two honest rows, since those are the ones a future
edit is most likely to quietly drop.
"""
from __future__ import annotations

import pathlib
import re

SETTINGS = (pathlib.Path(__file__).resolve().parents[1]
            / "ui" / "dialogs" / "settings_dialog.py").read_text(encoding="utf-8")
SETTINGS = re.sub(r'"\s*\n\s*"', "", SETTINGS)      # join wrapped literals
TAB_CHART = (pathlib.Path(__file__).resolve().parents[1]
             / "ui" / "tabs" / "tab_chart.py").read_text(encoding="utf-8")
TAB_CHART = re.sub(r'"\s*\n\s*"', "", TAB_CHART)


def test_the_reading_engine_help_compares_it_with_chartread():
    """Grouped lists rather than columns: a plain-text info window uses a
    proportional font, so aligned columns wrap into nonsense (Knut saw exactly
    that). The two groups carry the same information without needing to line
    up."""
    assert "**What the ChromIQ engine adds:**" in SETTINGS
    for item in ("saved after every strip", "You see what was measured",
                 "read too fast",
                 # 4.3.116 (issue 226): no longer "the measured values
                 # themselves, down to the numbers" (the engine's i1Pro 2
                 # lamp wait differs from ArgyllCMS's)
                 "The measured values are worked out by the same ArgyllCMS code"):
        assert item in SETTINGS, item


def test_the_reading_help_says_why_pace_needs_the_engine():
    """The limitation has to travel with the table, or the missing rows look
    arbitrary rather than physical."""
    assert "the exact moment the instrument begins to read" in SETTINGS


def test_the_reading_help_admits_the_beeps_cannot_be_silenced_on_the_old_path():
    """Knut hit this himself: on the separate chartread you may hear its beeps
    as well as your chosen sounds, and nothing can stop that."""
    assert "The other program also beeps by itself, and ChromIQ cannot switch those beeps off" in SETTINGS


def test_the_layout_engine_help_compares_it_with_printtarg():
    assert "**What you can do only with the ChromIQ layout engine:**" in TAB_CHART
    for item in ("a few more patches on a sheet", "set the size of the patches and each margin separately",
                 "the size and the colours of the spacers", "462 instead of 441"):
        assert item in TAB_CHART, item


def test_the_layout_help_says_the_result_is_equally_valid():
    """A comparison table must not imply the old path produces worse data."""
    assert "your chart is measured and made into a profile in the same way" in TAB_CHART
