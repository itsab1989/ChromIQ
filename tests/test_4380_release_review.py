# SPDX-License-Identifier: AGPL-3.0-or-later
"""Release 4.3.80: the CHANGELOG and README checks of the release. The version pin moved on to
tests/test_4381_release_review.py with the 4.3.81 bump."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_4380_changelog_names_both_changes():
    """The release joins two branches: corner brackets (or no aiming marks) on square i1iO
    charts, with charts printed with crosses refused at START, and the removal of the i1iO
    table's "Guided, step by step measurement" option and the first-sitting rule."""
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = text.split("## v4.3.80", 1)[1].split("\n## v", 1)[0]
    assert "corner brackets" in section and "No aiming marks" in section
    assert "table owner" in section
    assert "same as before" in section
    assert "Guided, step by step measurement" in section and "removed" in section
    assert "Stop" in section
    assert "aiming crosses" in section and "made again" in section
    assert "### Known issues" in section and "proposed" in section
    assert "simulated table only" in section
    for heading in [l for l in section.splitlines() if l.startswith("### ")]:
        assert heading in ("### New", "### Changed", "### Fixed", "### Known issues"), heading
    assert "—" not in section
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    line = readme.split("New in 4.3.80:", 1)[1].split("New in 4.3.79:", 1)[0]
    assert "corner" in line and "brackets" in line and "made again" in line
    assert "Guided, step by step" in line
    assert "—" not in line
