# SPDX-License-Identifier: GPL-3.0-or-later
"""Release 4.3.74: the version is the same everywhere. The pin moved here from
tests/test_4373_release_review.py."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_version_is_4374_everywhere():
    from core.version import APP_VERSION
    assert APP_VERSION == "4.3.74"
    assert "badge/version-4.3.74-" in (ROOT / "README.md").read_text(encoding="utf-8")
    assert '"softwareVersion": "4.3.74"' in (ROOT / "docs/index.html").read_text(
        encoding="utf-8")
    certs = json.loads((ROOT / "data/preset_certificates.json").read_text(encoding="utf-8"))
    assert certs["code_version"].startswith("4.3.74/")


def test_the_4374_changelog_names_both_halves_and_no_placeholder():
    """The release was put together from two branches (item 80b, the automatic patch try,
    and item 80d, hexagonal i1iO patches); the placeholder left for the second must be gone."""
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = text.split("## v4.3.74", 1)[1].split("\n## v", 1)[0]
    assert "PLACEHOLDER" not in section
    assert "read it patch by patch automatically" in section
    assert "Hexagonal (patch by patch only)" in section
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    line = readme.split("New in 4.3.74:", 1)[1].split("New in 4.3.73:", 1)[0]
    assert "hexagonal" in line and "patch by patch" in line
