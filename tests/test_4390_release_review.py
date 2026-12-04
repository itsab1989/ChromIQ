# SPDX-License-Identifier: AGPL-3.0-or-later
"""Release 4.3.90: the version is the same everywhere. The pin moved here from
tests/test_4389_release_review.py."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_version_is_4390_everywhere():
    from core.version import APP_VERSION
    assert APP_VERSION == "4.3.90"
    assert "badge/version-4.3.90-" in (ROOT / "README.md").read_text(encoding="utf-8")
    assert '"softwareVersion": "4.3.90"' in (ROOT / "docs/index.html").read_text(
        encoding="utf-8")
    certs = json.loads((ROOT / "data/preset_certificates.json").read_text(encoding="utf-8"))
    assert certs["code_version"].startswith("4.3.90/")


def test_the_4390_changelog_names_the_changes():
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = text.split("## v4.3.90", 1)[1].split("\n## v", 1)[0]
    assert "Use instrument margins" in section and "i1iSis" in section and "Barbieri" in section
    for heading in [l for l in section.splitlines() if l.startswith("### ")]:
        assert heading in ("### New", "### Changed", "### Fixed", "### Known issues"), heading
    assert "\u2014" not in section
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    line = readme.split("New in 4.3.90:", 1)[1].split("New in 4.3.89:", 1)[0]
    assert "instrument margins" in line
    assert "\u2014" not in line
