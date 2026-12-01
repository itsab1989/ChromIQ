# SPDX-License-Identifier: AGPL-3.0-or-later
"""Release 4.3.76: the CHANGELOG and README checks of the release. The version pin moved on to
tests/test_4377_release_review.py with the 4.3.77 bump."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_4376_changelog_names_both_changes():
    """The release joins two branches: the verification run that starts in its profile's
    measurement mode (F1a), and the measurement mode every profile build records."""
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = text.split("## v4.3.76", 1)[1].split("\n## v", 1)[0]
    assert "Verification runs start in the profile's measurement mode" in section
    assert "dual scan" in section and "warning" in section
    assert "records its measurement mode" in section
    assert "### Known issues" in section and "proposed" in section
    for heading in [l for l in section.splitlines() if l.startswith("### ")]:
        assert heading in ("### New", "### Fixed", "### Known issues"), heading
    assert "—" not in section
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    line = readme.split("New in 4.3.76:", 1)[1].split("New in 4.3.75:", 1)[0]
    assert "measurement mode" in line and "dual" in line and "—" not in line
