# SPDX-License-Identifier: AGPL-3.0-or-later
"""The README describes ChromIQ as it is today; what changed when is in CHANGELOG.md.

By 4.3.124 its i1iO chapter had grown to 360 lines of "New in 4.3.x" notes, and what they said
about real tables was out of date (2026-12-23). A release writes its notes into the CHANGELOG and
updates a sentence of the README only when that sentence is no longer true. The checks below
also keep the links, anchors and pictures of the README working."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text(encoding="utf-8")
FEATURES = (ROOT / "docs/guides/features.md").read_text(encoding="utf-8")


def _anchors(text: str) -> "set[str]":
    """The anchors GitHub gives the headings of *text*."""
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    out: "set[str]" = set()
    for head in re.findall(r"^\s*#{1,6} +(.+?)\s*$", text, flags=re.M):
        head = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", head).replace("`", "").replace("*", "")
        slug = re.sub(r"[^\w\- ]", "", head.lower()).replace(" ", "-")
        n, name = 1, slug
        while name in out:
            name = f"{slug}-{n}"
            n += 1
        out.add(name)
    return out


def test_no_new_in_lines():
    assert not re.search(r"new in (version )?v?\d+\.\d+", README, flags=re.I)
    assert not re.search(r"\b(since|from|until|before) (ChromIQ )?v?4\.\d+\.\d+", README, flags=re.I)


def test_the_only_versions_are_the_badge_and_the_licence_change():
    """4.3.85 is when the licence changed, which a user of older versions needs to know."""
    from core.version import APP_VERSION
    found = set(re.findall(r"\b\d+\.3\.\d+(?:-beta\.\d+)?\b", README))
    assert found <= {APP_VERSION, "4.3.85"}, found


def test_no_em_dash():
    assert "\u2014" not in README and "\u2014" not in FEATURES


def test_every_relative_link_and_picture_exists_and_every_anchor_is_a_heading():
    for text, folder in ((README, ROOT), (FEATURES, ROOT / "docs/guides")):
        links = re.findall(r"\]\(([^)\s]+)\)", text) + re.findall(r'(?:src|srcset|href)="([^"]+)"', text)
        assert links
        for link in links:
            if re.match(r"[a-z]+:", link):
                continue
            path, _, anchor = link.partition("#")
            target = (folder / path) if path else None
            assert target is None or target.exists(), link
            if anchor:
                source = target.read_text(encoding="utf-8") if target else text
                assert anchor in _anchors(source), link


def test_every_picture_has_a_dark_twin_and_an_alt_text():
    """GitHub shows the one that fits the reader's theme; the plain <img> is the fallback."""
    for block in re.findall(r"<picture>.*?</picture>", README, flags=re.S):
        dark = re.search(r'\(prefers-color-scheme: dark\)" srcset="([^"]+)-dark\.png"', block)
        light = re.search(r'<img src="([^"]+)-(light|dark)\.png" alt="([^"]{15,})"', block)
        assert dark and light and dark.group(1) == light.group(1), block
        if light.group(2) == "dark":           # the top picture: dark wherever nothing switches
            assert f'(prefers-color-scheme: light)" srcset="{light.group(1)}-light.png"' in block, block
    for img in re.findall(r"<img [^>]*>", README):
        assert re.search(r'alt="[^"]+"', img), img
