# SPDX-License-Identifier: AGPL-3.0-or-later
"""Release 4.3.78: the CHANGELOG and README checks of the release. The version pin moved on to
tests/test_4379_release_review.py with the 4.3.79 bump."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_4378_changelog_names_both_changes():
    """The release joins two branches: the Create Chart text fields that show their
    beginning and the Profile run list with each run's description (Knut's request), and
    the safer Delete run (refused while busy, renames pre-checked and rolled back, an
    unfinished delete detected and left alone)."""
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = text.split("## v4.3.78", 1)[1].split("\n## v", 1)[0]
    assert "from the beginning" in section and "tooltip" in section
    assert "Profile run list" in section and "description" in section
    assert "Delete run is no longer possible" in section
    assert "renumbering" in section and "did not finish" in section
    assert "### Known issues" in section and "proposed" in section
    for heading in [l for l in section.splitlines() if l.startswith("### ")]:
        assert heading in ("### New", "### Fixed", "### Known issues"), heading
    assert "—" not in section
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    line = readme.split("New in 4.3.78:", 1)[1].split("New in 4.3.77:", 1)[0]
    assert "from the beginning" in line and "Profile run list" in line
    assert "—" not in line
