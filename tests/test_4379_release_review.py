# SPDX-License-Identifier: AGPL-3.0-or-later
"""Release 4.3.79: the CHANGELOG and README checks of the release. The version pin moved on to
tests/test_4380_release_review.py with the 4.3.80 bump."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_4379_changelog_names_the_change():
    """The release ships one branch: the i1iO table's "Guided, step by step measurement"
    off by default, the first measurement on a table without a completed one still guided,
    the consent page shown once more (CONSENT_VERSION 5), and the session-log line that no
    longer claims a re-read at ChromIQ's own speed when the automatic patch try takes the
    row."""
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = text.split("## v4.3.79", 1)[1].split("\n## v", 1)[0]
    assert "Guided, step by step measurement" in section and "off by default" in section
    assert "first measurement" in section and "stays on" in section
    assert "consent page" in section
    assert "61 mm/s" in section
    assert "### Known issues" in section and "proposed" in section
    assert "simulated table only" in section
    for heading in [l for l in section.splitlines() if l.startswith("### ")]:
        assert heading in ("### New", "### Fixed", "### Known issues"), heading
    assert "—" not in section
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    line = readme.split("New in 4.3.79:", 1)[1].split("New in 4.3.78:", 1)[0]
    assert "off by default" in line and "first measurement" in line
    assert "—" not in line
