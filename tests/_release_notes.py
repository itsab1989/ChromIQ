# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a release's notes say, read from CHANGELOG.md.

Until 2026-12-23 every release also added a "New in 4.3.x" line to README.md, and each release
review pinned that line. The README describes ChromIQ as it is today; the history is in the
CHANGELOG, so the reviews read it there. `test_the_readme_carries_no_version_history.py` keeps
it out of the README."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def changelog_section(version: str) -> str:
    """The CHANGELOG's section of *version* ("4.3.124"), as one line of text."""
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    head = f"## v{version}\n"
    assert text.count(head) == 1, f"CHANGELOG.md has no single section {head.strip()!r}"
    return " ".join(text.split(head, 1)[1].split("\n## v", 1)[0].split())
