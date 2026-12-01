# SPDX-License-Identifier: AGPL-3.0-or-later
"""Release 4.3.83: the CHANGELOG and README checks of the release. The version pin moved on to
tests/test_4384_release_review.py with the 4.3.84 bump."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_4383_changelog_names_the_changes():
    """The release ships Change Order from the run list, better Run Description examples, the
    i1Pro short-patch limit of 7.0 mm and the Measure tab option lists following their box."""
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = text.split("## v4.3.83", 1)[1].split("\n## v", 1)[0]
    assert "To change the order of listed profile runs, click here." in section
    assert "Brilliant_Supreme_Matte_230gsm_Media-EM_HighQ_M0_1944p_2026.10.21" in section
    assert "7.0 mm" in section and "50 of the 80" in section
    assert "-F" in section and "-A" in section and "-T" in section
    assert "### Known issues" in section and "proposed" in section
    for heading in [l for l in section.splitlines() if l.startswith("### ")]:
        assert heading in ("### New", "### Changed", "### Fixed", "### Known issues"), heading
    assert "\u2014" not in section
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    line = readme.split("New in 4.3.83:", 1)[1].split("New in 4.3.82:", 1)[0]
    assert "Change Order" in line and "7.0 mm" in line
    assert "\u2014" not in line
