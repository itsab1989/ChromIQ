# SPDX-License-Identifier: GPL-3.0-or-later
"""Release 4.3.81: the version is the same everywhere. The pin moved here from
tests/test_4380_release_review.py."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_version_is_4381_everywhere():
    from core.version import APP_VERSION
    assert APP_VERSION == "4.3.81"
    assert "badge/version-4.3.81-" in (ROOT / "README.md").read_text(encoding="utf-8")
    assert '"softwareVersion": "4.3.81"' in (ROOT / "docs/index.html").read_text(
        encoding="utf-8")
    certs = json.loads((ROOT / "data/preset_certificates.json").read_text(encoding="utf-8"))
    assert certs["code_version"].startswith("4.3.81/")


def test_the_4381_changelog_names_the_change():
    """The release ships one branch: square i1iO charts take the hexagonal charts'
    corner-bracket shape (both lines pointing back towards the patches), charts printed
    with 4.3.80 stay usable, and the patches are unchanged."""
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = text.split("## v4.3.81", 1)[1].split("\n## v", 1)[0]
    assert "corner brackets" in section and "hexagonal" in section
    assert "back towards the patches" in section
    assert "printed with 4.3.80 can still be used" in section
    assert "patches are unchanged" in section
    assert "### Known issues" in section and "proposed" in section
    assert "simulated table only" in section
    for heading in [l for l in section.splitlines() if l.startswith("### ")]:
        assert heading in ("### New", "### Changed", "### Fixed", "### Known issues"), heading
    assert "\u2014" not in section
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    line = readme.split("New in 4.3.81:", 1)[1].split("New in 4.3.80:", 1)[0]
    assert "corner" in line and "hexagonal" in line and "4.3.80 can still be used" in line
    assert "\u2014" not in line
