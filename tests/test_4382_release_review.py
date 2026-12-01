# SPDX-License-Identifier: GPL-3.0-or-later
"""Release 4.3.82: the version is the same everywhere. The pin moved here from
tests/test_4381_release_review.py."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_version_is_4382_everywhere():
    from core.version import APP_VERSION
    assert APP_VERSION == "4.3.82"
    assert "badge/version-4.3.82-" in (ROOT / "README.md").read_text(encoding="utf-8")
    assert '"softwareVersion": "4.3.82"' in (ROOT / "docs/index.html").read_text(
        encoding="utf-8")
    certs = json.loads((ROOT / "data/preset_certificates.json").read_text(encoding="utf-8"))
    assert certs["code_version"].startswith("4.3.82/")


def test_the_4382_changelog_names_the_changes():
    """The release ships Change Order for the runs of a project, every firmware of the i1iO 2
    table accepted, and the step question saying why it is asked."""
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = text.split("## v4.3.82", 1)[1].split("\n## v", 1)[0]
    assert "Change Order" in section and "Duplicate and Delete" in section
    assert "run numbers, folders" in section
    assert "every firmware" in section and "1.08" in section
    assert "firmware version into the log" in section
    assert "after a Stop" in section
    assert "### Known issues" in section and "proposed" in section
    for heading in [l for l in section.splitlines() if l.startswith("### ")]:
        assert heading in ("### New", "### Changed", "### Fixed", "### Known issues"), heading
    assert "\u2014" not in section
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    line = readme.split("New in 4.3.82:", 1)[1].split("New in 4.3.81:", 1)[0]
    assert "Change Order" in line and "firmware" in line
    assert "\u2014" not in line
