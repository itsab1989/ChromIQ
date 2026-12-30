# SPDX-License-Identifier: AGPL-3.0-or-later
"""Release 4.3.138: the version is the same everywhere. The pin moved here from
tests/test_4437_release_review.py."""
from __future__ import annotations

import json
from pathlib import Path

from tests._release_notes import changelog_section

ROOT = Path(__file__).resolve().parents[1]


def test_the_version_is_4438_everywhere():
    from core.version import APP_VERSION
    assert APP_VERSION == "4.3.138"
    assert "badge/version-4.3.138-" in (ROOT / "README.md").read_text(encoding="utf-8")
    assert '"softwareVersion": "4.3.138"' in (ROOT / "docs/index.html").read_text(
        encoding="utf-8")
    certs = json.loads((ROOT / "data/preset_certificates.json").read_text(encoding="utf-8"))
    assert certs["code_version"].startswith("4.3.138/")


def test_the_4438_changelog_names_the_change():
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = text.split("## v4.3.138", 1)[1].split("\n## v", 1)[0]
    for word in ("black and white mode", "Prepare black and white pictures", "Save M0, M1 and M2",
                 "Windows on ARM", "Epson ET-8550", "4.3.137 or older", "simulated instrument"):
        assert word in section, word
    for heading in [l for l in section.splitlines() if l.startswith("### ")]:
        assert heading in ("### New", "### Changed", "### Fixed", "### For contributors",
                           "### Known issues", "### Good to know"), heading
    line = changelog_section("4.3.138")
    assert "black and white" in line and "\u2014" not in line
