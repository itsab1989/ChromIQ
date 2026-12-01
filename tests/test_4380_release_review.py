# SPDX-License-Identifier: GPL-3.0-or-later
"""Release 4.3.80: the version is the same everywhere. The pin moved here from
tests/test_4379_release_review.py."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_version_is_4380_everywhere():
    from core.version import APP_VERSION
    assert APP_VERSION == "4.3.80"
    assert "badge/version-4.3.80-" in (ROOT / "README.md").read_text(encoding="utf-8")
    assert '"softwareVersion": "4.3.80"' in (ROOT / "docs/index.html").read_text(
        encoding="utf-8")
    certs = json.loads((ROOT / "data/preset_certificates.json").read_text(encoding="utf-8"))
    assert certs["code_version"].startswith("4.3.80/")


def test_the_4380_changelog_names_both_changes():
    """The release joins two branches: corner brackets (or no aiming marks) on square i1iO
    charts, with charts printed with crosses refused at START, and the removal of the i1iO
    table's "Guided, step by step measurement" option and the first-sitting rule."""
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = text.split("## v4.3.80", 1)[1].split("\n## v", 1)[0]
    assert "corner brackets" in section and "No aiming marks" in section
    assert "table owner" in section
    assert "same as before" in section
    assert "Guided, step by step measurement" in section and "removed" in section
    assert "Stop" in section
    assert "aiming crosses" in section and "made again" in section
    assert "### Known issues" in section and "proposed" in section
    assert "simulated table only" in section
    for heading in [l for l in section.splitlines() if l.startswith("### ")]:
        assert heading in ("### New", "### Changed", "### Fixed", "### Known issues"), heading
    assert "—" not in section
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    line = readme.split("New in 4.3.80:", 1)[1].split("New in 4.3.79:", 1)[0]
    assert "corner" in line and "brackets" in line and "made again" in line
    assert "Guided, step by step" in line
    assert "—" not in line
