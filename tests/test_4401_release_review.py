# SPDX-License-Identifier: AGPL-3.0-or-later
"""Release 4.3.101: the version is the same everywhere. The pin moved here from
tests/test_4400_release_review.py."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_version_is_4401_everywhere():
    from core.version import APP_VERSION
    assert APP_VERSION == "4.3.101"
    assert "badge/version-4.3.101-" in (ROOT / "README.md").read_text(encoding="utf-8")
    assert '"softwareVersion": "4.3.101"' in (ROOT / "docs/index.html").read_text(
        encoding="utf-8")
    certs = json.loads((ROOT / "data/preset_certificates.json").read_text(encoding="utf-8"))
    assert certs["code_version"].startswith("4.3.101/")


def test_the_4401_changelog_names_the_change():
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = text.split("## v4.3.101", 1)[1].split("\n## v", 1)[0]
    assert "#221" in section and "jiatao99" in section
    assert "Verify a profile" in section
    # Bug 1 of #221 (strip letters) was not changed in this release.
    assert "letter" not in section.lower()
    assert "Run {run} already has a measurement" in section
    for heading in [l for l in section.splitlines() if l.startswith("### ")]:
        assert heading in ("### New", "### Changed", "### Fixed", "### For contributors",
                           "### Known issues"), heading
    assert "\u2014" not in section
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    line = readme.split("New in 4.3.101:", 1)[1].split("New in 4.3.100:", 1)[0]
    assert "scanner" in line and "Verify a profile" in line and "\u2014" not in line
