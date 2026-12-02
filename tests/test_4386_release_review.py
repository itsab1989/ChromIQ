# SPDX-License-Identifier: AGPL-3.0-or-later
"""Release 4.3.86: the version is the same everywhere. The pin moved here from
tests/test_4385_release_review.py."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_version_is_4386_everywhere():
    from core.version import APP_VERSION
    assert APP_VERSION == "4.3.86"
    assert "badge/version-4.3.86-" in (ROOT / "README.md").read_text(encoding="utf-8")
    assert '"softwareVersion": "4.3.86"' in (ROOT / "docs/index.html").read_text(
        encoding="utf-8")
    certs = json.loads((ROOT / "data/preset_certificates.json").read_text(encoding="utf-8"))
    assert certs["code_version"].startswith("4.3.86/")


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
