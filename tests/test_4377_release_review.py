# SPDX-License-Identifier: GPL-3.0-or-later
"""Release 4.3.77: the version is the same everywhere. The pin moved here from
tests/test_4376_release_review.py."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_version_is_4377_everywhere():
    from core.version import APP_VERSION
    assert APP_VERSION == "4.3.77"
    assert "badge/version-4.3.77-" in (ROOT / "README.md").read_text(encoding="utf-8")
    assert '"softwareVersion": "4.3.77"' in (ROOT / "docs/index.html").read_text(
        encoding="utf-8")
    certs = json.loads((ROOT / "data/preset_certificates.json").read_text(encoding="utf-8"))
    assert certs["code_version"].startswith("4.3.77/")


def test_the_4377_changelog_names_the_change():
    """The release ships one branch: the i1iO table's automatic patch-by-patch reading of a
    refused row on by default, without the rest-of-page question while it is on, and the
    hexagonal log line that names the bracket corners."""
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = text.split("## v4.3.77", 1)[1].split("\n## v", 1)[0]
    assert "on by default" in section and "i1iO table" in section
    assert "rest of a page" in section and "Preferences > Beta" in section
    assert "hexagonal" in section and "brackets" in section
    assert "### Known issues" in section and "dual-scan" in section
    assert "proposed" in section
    for heading in [l for l in section.splitlines() if l.startswith("### ")]:
        assert heading in ("### New", "### Fixed", "### Known issues"), heading
    assert "\u2014" not in section
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    line = readme.split("New in 4.3.77:", 1)[1].split("New in 4.3.76:", 1)[0]
    assert "patch by patch" in line and "on by default" in line and "\u2014" not in line
