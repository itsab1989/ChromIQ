# SPDX-License-Identifier: AGPL-3.0-or-later
"""Release 4.3.84: the CHANGELOG and README checks of the release. The version pin moved on to
tests/test_4385_release_review.py with the 4.3.85 bump."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_4384_changelog_names_the_changes():
    """The release ships the Calibration Complete texts for the i1Pro 2 dual scan, the
    SpectroScan and the ColorMunki."""
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = text.split("## v4.3.84", 1)[1].split("\n## v", 1)[0]
    assert "Calibration Complete" in section and "dual scan" in section
    assert "SpectroScan" in section and "ColorMunki" in section
    assert "### Known issues" in section and "proposed" in section
    for heading in [l for l in section.splitlines() if l.startswith("### ")]:
        assert heading in ("### New", "### Changed", "### Fixed", "### Known issues"), heading
    assert "\u2014" not in section
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    line = readme.split("New in 4.3.84:", 1)[1].split("New in 4.3.83:", 1)[0]
    assert "Calibration Complete" in line and "ColorMunki" in line
    assert "\u2014" not in line
