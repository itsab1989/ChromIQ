# SPDX-License-Identifier: AGPL-3.0-or-later
"""Release 4.3.91: the version is the same everywhere. The pin moved here from
tests/test_4390_release_review.py."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_4391_changelog_names_the_changes():
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = text.split("## v4.3.91", 1)[1].split("\n## v", 1)[0]
    assert "Alignment" in section and "Logo move" in section and "Tab key" in section
    for heading in [l for l in section.splitlines() if l.startswith("### ")]:
        assert heading in ("### New", "### Changed", "### Fixed", "### For contributors",
                           "### Known issues"), heading
    assert "—" not in section
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    line = readme.split("New in 4.3.91:", 1)[1].split("New in 4.3.90:", 1)[0]
    assert "clip border" in line
    assert "—" not in line
