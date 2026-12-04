# SPDX-License-Identifier: AGPL-3.0-or-later
"""Release 4.3.92: the version is the same everywhere. The pin moved here from
tests/test_4391_release_review.py."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_version_is_4392_everywhere():
    from core.version import APP_VERSION
    assert APP_VERSION == "4.3.92"
    assert "badge/version-4.3.92-" in (ROOT / "README.md").read_text(encoding="utf-8")
    assert '"softwareVersion": "4.3.92"' in (ROOT / "docs/index.html").read_text(
        encoding="utf-8")
    certs = json.loads((ROOT / "data/preset_certificates.json").read_text(encoding="utf-8"))
    assert certs["code_version"].startswith("4.3.92/")


def test_the_4392_changelog_names_the_changes():
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = text.split("## v4.3.92", 1)[1].split("\n## v", 1)[0]
    assert "i1iSis" in section and "paper edge" in section and "CR30" in section
    for heading in [l for l in section.splitlines() if l.startswith("### ")]:
        assert heading in ("### New", "### Changed", "### Fixed", "### For contributors",
                           "### Known issues"), heading
    assert "—" not in section
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    line = readme.split("New in 4.3.92:", 1)[1].split("New in 4.3.91:", 1)[0]
    assert "i1iSis" in line
    assert "—" not in line
