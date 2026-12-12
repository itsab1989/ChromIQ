# SPDX-License-Identifier: AGPL-3.0-or-later
"""Release 4.3.103: the version is the same everywhere. The version pin moved on to
tests/test_4404_release_review.py."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_4403_changelog_names_the_change():
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = text.split("## v4.3.103", 1)[1].split("\n## v", 1)[0]
    assert "#223" in section
    assert "French, Polish, Russian and Ukrainian" in section
    assert "le côté droite" in section and "M-SCAN-LIGHT-PARTS" in section
    assert "SIGKILL" in section
    for heading in [l for l in section.splitlines() if l.startswith("### ")]:
        assert heading in ("### New", "### Changed", "### Fixed", "### For contributors",
                           "### Known issues"), heading
    assert "—" not in section
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    line = readme.split("New in 4.3.103:", 1)[1].split("New in 4.3.102:", 1)[0]
    assert "#223" in line and "—" not in line
