# SPDX-License-Identifier: AGPL-3.0-or-later
"""Release 4.3.94: the changelog and README line. The version pin moved on to
tests/test_4395_release_review.py."""
from __future__ import annotations

from pathlib import Path

from tests._release_notes import changelog_section

ROOT = Path(__file__).resolve().parents[1]


def test_the_4394_changelog_names_the_changes():
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = text.split("## v4.3.94", 1)[1].split("\n## v", 1)[0]
    assert "space" in section and "Target information" in section and "honeycomb" in section
    for heading in [l for l in section.splitlines() if l.startswith("### ")]:
        assert heading in ("### New", "### Changed", "### Fixed", "### For contributors",
                           "### Known issues"), heading
    assert "—" not in section
    line = changelog_section("4.3.94")
    assert "Target information" in line
    assert "—" not in line
