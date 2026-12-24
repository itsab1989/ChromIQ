# SPDX-License-Identifier: AGPL-3.0-or-later
"""Release 4.3.90: the version is the same everywhere. The pin moved here from
tests/test_4389_release_review.py."""
from __future__ import annotations

from pathlib import Path

from tests._release_notes import changelog_section

ROOT = Path(__file__).resolve().parents[1]


def test_the_4390_changelog_names_the_changes():
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = text.split("## v4.3.90", 1)[1].split("\n## v", 1)[0]
    assert "Use instrument margins" in section and "i1iSis" in section and "Barbieri" in section
    for heading in [l for l in section.splitlines() if l.startswith("### ")]:
        assert heading in ("### New", "### Changed", "### Fixed", "### Known issues"), heading
    assert "\u2014" not in section
    line = changelog_section("4.3.90")
    assert "instrument margins" in line
    assert "\u2014" not in line
