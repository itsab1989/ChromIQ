# SPDX-License-Identifier: AGPL-3.0-or-later
"""Release 4.3.102: the version is the same everywhere. The version pin moved on to
tests/test_4403_release_review.py."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_4402_changelog_names_the_change():
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = text.split("## v4.3.102", 1)[1].split("\n## v", 1)[0]
    assert "#221" in section and "jiatao99" in section and "soul-traveller" in section
    assert "#223" in section and "Rouli16" in section
    assert "Frame for camera photos" in section and "DCP camera profiles" in section
    assert "off by default" in section
    assert "never in your photo folder" in section
    for heading in [l for l in section.splitlines() if l.startswith("### ")]:
        assert heading in ("### New", "### Changed", "### Fixed", "### For contributors",
                           "### Known issues"), heading
    assert "—" not in section
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    line = readme.split("New in 4.3.102:", 1)[1].split("New in 4.3.101:", 1)[0]
    assert "Beta" in line and "—" not in line
