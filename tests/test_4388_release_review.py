# SPDX-License-Identifier: AGPL-3.0-or-later
"""Release 4.3.88: the CHANGELOG and README checks of the release. The version pin moved on to
tests/test_4389_release_review.py with the 4.3.89 bump."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_4388_changelog_names_the_changes():
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = text.split("## v4.3.88", 1)[1].split("\n## v", 1)[0]
    assert "help card" in section and "i1iO" in section and "DEVCALSTD" in section
    for heading in [l for l in section.splitlines() if l.startswith("### ")]:
        assert heading in ("### New", "### Changed", "### Fixed", "### Known issues"), heading
    assert "\u2014" not in section
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    line = readme.split("New in 4.3.88:", 1)[1].split("New in 4.3.87:", 1)[0]
    assert "help cards" in line and "i1iO" in line
    assert "\u2014" not in line
