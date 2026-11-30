# SPDX-License-Identifier: GPL-3.0-or-later
"""Release 4.3.75: the version is the same everywhere. The pin moved here from
tests/test_4374_release_review.py."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_version_is_4375_everywhere():
    from core.version import APP_VERSION
    assert APP_VERSION == "4.3.75"
    assert "badge/version-4.3.75-" in (ROOT / "README.md").read_text(encoding="utf-8")
    assert '"softwareVersion": "4.3.75"' in (ROOT / "docs/index.html").read_text(
        encoding="utf-8")
    certs = json.loads((ROOT / "data/preset_certificates.json").read_text(encoding="utf-8"))
    assert certs["code_version"].startswith("4.3.75/")


def test_the_4375_changelog_names_both_changes():
    """The release joins two branches: the straight strip letters with the honeycomb row
    frame, and the shutdown fix for the test tools."""
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = text.split("## v4.3.75", 1)[1].split("\n## v", 1)[0]
    assert "one straight line" in section and "outline" in section
    assert "### Fixed" in section and "test tools" in section
    assert "simulated table only" in section
    assert "—" not in section
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    line = readme.split("New in 4.3.75:", 1)[1].split("New in 4.3.74:", 1)[0]
    assert "straight line" in line and "outline" in line
