# SPDX-License-Identifier: AGPL-3.0-or-later
"""Release 4.3.132: the changelog names the change."""
from __future__ import annotations

from pathlib import Path

from tests._release_notes import changelog_section

ROOT = Path(__file__).resolve().parents[1]


def test_the_4432_changelog_names_the_change():
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = text.split("## v4.3.132", 1)[1].split("\n## v", 1)[0]
    for word in ("14 languages", "GUIDED", "One project per printer and paper",
                 "with your profile chosen", "colour of its window", "Change Order",
                 "HEIC", "All Strips Read"):
        assert word in section, word
    for heading in [l for l in section.splitlines() if l.startswith("### ")]:
        assert heading in ("### New", "### Changed", "### Fixed", "### For contributors",
                           "### Known issues"), heading
    line = changelog_section("4.3.132")
    assert "help" in line and "\u2014" not in line
