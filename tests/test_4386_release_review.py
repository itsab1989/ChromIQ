# SPDX-License-Identifier: AGPL-3.0-or-later
"""Release 4.3.86: the CHANGELOG and README checks of the release. The version pin moved on to
tests/test_4387_release_review.py with the 4.3.87 bump."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_4386_changelog_names_the_changes():
    """The release ships the i1iO chart on the standard landscape layout, "Strip label
    position" and "Sides" (Knut)."""
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = text.split("## v4.3.86", 1)[1].split("\n## v", 1)[0]
    assert "i1iO" in section and "Strip label position" in section and "Sides" in section
    assert "540" in section and "Instrument Limits" in section
    for heading in [l for l in section.splitlines() if l.startswith("### ")]:
        assert heading in ("### New", "### Changed", "### Fixed", "### Known issues"), heading
    assert "—" not in section
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    line = readme.split("New in 4.3.86:", 1)[1].split("New in 4.3.85:", 1)[0]
    assert "i1iO" in line and "Strip label position" in line and "Sides" in line
    assert "—" not in line
