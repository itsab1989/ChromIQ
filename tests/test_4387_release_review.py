# SPDX-License-Identifier: AGPL-3.0-or-later
"""Release 4.3.87: the CHANGELOG and README checks of the release. The version pin moved on to
tests/test_4388_release_review.py with the 4.3.88 bump."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_4387_changelog_names_the_changes():
    """The release fixes what testing 4.3.86 on screen found on i1iO charts."""
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = text.split("## v4.3.87", 1)[1].split("\n## v", 1)[0]
    assert "i1iO" in section and "margin" in section and "chart offset" in section
    assert "landscape" in section and "clip" in section
    for heading in [l for l in section.splitlines() if l.startswith("### ")]:
        assert heading in ("### New", "### Changed", "### Fixed", "### Known issues"), heading
    assert "\u2014" not in section
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    line = readme.split("New in 4.3.87:", 1)[1].split("New in 4.3.86:", 1)[0]
    assert "i1iO" in line and "Margins" in line and "landscape" in line
    assert "\u2014" not in line
