# SPDX-License-Identifier: AGPL-3.0-or-later
"""Release 4.3.74: the CHANGELOG and README checks of the release. The version pin moved on to
tests/test_4375_release_review.py with the 4.3.75 bump."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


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
