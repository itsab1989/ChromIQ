# SPDX-License-Identifier: AGPL-3.0-or-later
"""Release 4.3.141: its changelog section. The version pin is in
tests/test_4442_release_review.py."""
from __future__ import annotations

from pathlib import Path

from tests._release_notes import changelog_section

ROOT = Path(__file__).resolve().parents[1]


def test_the_4441_changelog_names_the_change():
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = text.split("## v4.3.141", 1)[1].split("\n## v", 1)[0]
    for word in ("Turn the chart", "Save and stop", "Strip reading times", "Windows, macOS or Linux",
                 "simulated instruments"):
        assert word in section, word
    for heading in [l for l in section.splitlines() if l.startswith("### ")]:
        assert heading in ("### New", "### Changed", "### Fixed", "### For contributors",
                           "### Known issues", "### Good to know"), heading
    line = changelog_section("4.3.141")
    assert "Measure tab" in line and "\u2014" not in line
