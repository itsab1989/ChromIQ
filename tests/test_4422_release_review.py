# SPDX-License-Identifier: AGPL-3.0-or-later
"""Release 4.3.122: the version is the same everywhere. The pin moved here from
tests/test_4421_release_review.py."""
from __future__ import annotations

import json
from pathlib import Path

from tests._release_notes import changelog_section

ROOT = Path(__file__).resolve().parents[1]


def test_the_4422_changelog_names_the_change():
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = text.split("## v4.3.122", 1)[1].split("\n## v", 1)[0]
    for word in ("Rev A to D", "real table", "M0 only", "GMDI", "Sheet not moved", "Skip initial calibration (-N)"):
        assert word in section, word
    for heading in [l for l in section.splitlines() if l.startswith("### ")]:
        assert heading in ("### New", "### Changed", "### Fixed", "### For contributors",
                           "### Known issues"), heading
    assert "\u2014" not in section
    line = changelog_section("4.3.122")
    assert "first generation" in line and "Nobody has tried this on a real table yet" in line and "\u2014" not in line
