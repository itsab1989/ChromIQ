# SPDX-License-Identifier: AGPL-3.0-or-later
"""Release 4.3.139: the version is the same everywhere. The pin moved here from
tests/test_4438_release_review.py."""
from __future__ import annotations

import json
from pathlib import Path

from tests._release_notes import changelog_section

ROOT = Path(__file__).resolve().parents[1]


def test_the_version_is_4439_everywhere():
    from core.version import APP_VERSION
    assert APP_VERSION == "4.3.139"
    assert "badge/version-4.3.139-" in (ROOT / "README.md").read_text(encoding="utf-8")
    assert '"softwareVersion": "4.3.139"' in (ROOT / "docs/index.html").read_text(
        encoding="utf-8")
    certs = json.loads((ROOT / "data/preset_certificates.json").read_text(encoding="utf-8"))
    assert certs["code_version"].startswith("4.3.139/")


def test_the_4439_changelog_names_the_change():
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = text.split("## v4.3.139", 1)[1].split("\n## v", 1)[0]
    for word in ("Install Profile", "Minimum readings per patch", "unfinished", "Pre-conditioning",
                 "simulated instrument"):
        assert word in section, word
    for heading in [l for l in section.splitlines() if l.startswith("### ")]:
        assert heading in ("### New", "### Changed", "### Fixed", "### For contributors",
                           "### Known issues", "### Good to know"), heading
    line = changelog_section("4.3.139")
    assert "lack and white" in line and "\u2014" not in line
