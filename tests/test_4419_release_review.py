# SPDX-License-Identifier: AGPL-3.0-or-later
"""Release 4.3.119: the version is the same everywhere. The pin moved here from
tests/test_4418_release_review.py."""
from __future__ import annotations

import json
from pathlib import Path

from tests._release_notes import changelog_section

ROOT = Path(__file__).resolve().parents[1]


def test_the_4419_changelog_names_the_change():
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = text.split("## v4.3.119", 1)[1].split("\n## v", 1)[0]
    for word in ("Sheet not moved", "hexagonal", "smaller window", "Stop", "power switch",
                 "verification", "calibration charts"):
        assert word in section, word
    for heading in [l for l in section.splitlines() if l.startswith("### ")]:
        assert heading in ("### New", "### Changed", "### Fixed", "### For contributors",
                           "### Known issues"), heading
    assert "\u2014" not in section
    line = changelog_section("4.3.119")
    assert "Sheet not moved" in line and "Stop" in line and "\u2014" not in line
