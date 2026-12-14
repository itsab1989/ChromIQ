# SPDX-License-Identifier: AGPL-3.0-or-later
"""Release 4.3.107: the version is the same everywhere. The pin moved here from
tests/test_4406_release_review.py."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_version_is_4407_everywhere():
    from core.version import APP_VERSION
    assert APP_VERSION == "4.3.107"
    assert "badge/version-4.3.107-" in (ROOT / "README.md").read_text(encoding="utf-8")
    assert '"softwareVersion": "4.3.107"' in (ROOT / "docs/index.html").read_text(
        encoding="utf-8")
    certs = json.loads((ROOT / "data/preset_certificates.json").read_text(encoding="utf-8"))
    assert certs["code_version"].startswith("4.3.107/")


def test_the_4407_changelog_names_the_change():
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = text.split("## v4.3.107", 1)[1].split("\n## v", 1)[0]
    for word in ("Printer profile measured with a camera", "Usage scenario",
                 "reverse table (B2A)", "in minutes", "plain sheet",
                 "Python quit unexpectedly", "printer-profile-with-camera.md"):
        assert word in section, word
    for heading in [l for l in section.splitlines() if l.startswith("### ")]:
        assert heading in ("### New", "### Changed", "### Fixed", "### For contributors",
                           "### Known issues"), heading
    assert "\u2014" not in section
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    line = readme.split("New in 4.3.107:", 1)[1].split("New in 4.3.106:", 1)[0]
    assert "printer-profile-with-camera" in line and "\u2014" not in line
