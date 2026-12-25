# SPDX-License-Identifier: AGPL-3.0-or-later
"""Release 4.3.129: the version is the same everywhere. The pin moved here from
tests/test_4428_release_review.py."""
from __future__ import annotations

import json
from pathlib import Path

from tests._release_notes import changelog_section

ROOT = Path(__file__).resolve().parents[1]


def test_the_version_is_4429_everywhere():
    from core.version import APP_VERSION
    assert APP_VERSION == "4.3.129"
    assert "badge/version-4.3.129-" in (ROOT / "README.md").read_text(encoding="utf-8")
    assert '"softwareVersion": "4.3.129"' in (ROOT / "docs/index.html").read_text(
        encoding="utf-8")
    certs = json.loads((ROOT / "data/preset_certificates.json").read_text(encoding="utf-8"))
    assert certs["code_version"].startswith("4.3.129/")


def test_the_4429_changelog_names_the_change():
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = text.split("## v4.3.129", 1)[1].split("\n## v", 1)[0]
    for word in ("4.3.0 beta 4 to 4.3.127", "Check for a wrong strip", "on by default",
                 "not shuffled", "Dual scan by hand", "Number of pages", "Save and stop"):
        assert word in section, word
    for heading in [l for l in section.splitlines() if l.startswith("### ")]:
        assert heading in ("### New", "### Changed", "### Fixed", "### For contributors",
                           "### Known issues"), heading
    line = changelog_section("4.3.129")
    assert "wrong strip" in line and "\u2014" not in line
