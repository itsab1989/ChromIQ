# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the README promises, and what it must not promise.

Each check looks for the meaning (a few words near each other), not for a whole sentence, so the
README can be reworded freely. `test_each_check_notices_the_opposite` breaks each statement on
purpose and expects its check to fail."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text(encoding="utf-8")


def _sentences(text: str) -> "list[str]":
    flat = " ".join(re.sub(r"[*`>|]", " ", text).split())
    return re.split(r"(?<=[.!?:;]) ", flat)


def _says(text: str, *patterns: str) -> bool:
    """True when one sentence of *text* matches every pattern."""
    return any(all(re.search(p, s, re.I) for p in patterns) for s in _sentences(text))


def _section(text: str, heading: str) -> str:
    """The text under the heading that contains *heading*, up to the next heading."""
    m = re.search(rf"^#+ [^\n]*{heading}[^\n]*\n(.*?)(?=^#+ |\Z)", text, re.S | re.M | re.I)
    return m.group(1) if m else ""


def _presets(text: str) -> bool:
    from ui.tabs.tab_chart import BUILTIN_PRESET_KEYS
    counts = re.findall(r"(\d+)\s+(?:ready-made|finished|built-in)\s+(?:charts|presets)",
                        re.sub(r"[*\[\]]", "", text))
    return bool(counts) and {int(c) for c in counts} == {len(BUILTIN_PRESET_KEYS)}


_NOT = r"\b(not|never|no|cannot)\b|n't\b"


def _clean_room(text: str) -> bool:
    found = [s for s in _sentences(text) if re.search(r"clean[- ]room", s, re.I)]
    return bool(found) and all(re.search(_NOT, s, re.I) for s in found)


def _certifies(text: str) -> bool:
    found = [s for s in _sentences(text) if re.search(r"certif|conform", s, re.I)]
    return bool(found) and all(re.search(_NOT, s, re.I) for s in found)


def _i1io3(text: str) -> bool:
    found = [s for s in _sentences(text) if re.search(r"i1iO 3\b", s) and re.search(r"support", s)]
    return bool(found) and all(re.search(_NOT, s, re.I) for s in found)


def _engine(text: str) -> bool:
    part = _section(text, "profile engine")
    return ("experimental" in part.lower()
            and _says(part, r"default", r"reference|recommend")
            and "colprof" in part
            and not re.search(r"(better|more accurate|superior)\b[^.]*\bcolprof", part, re.I))


def _credit(text: str) -> bool:
    top = text.split("\n## ", 1)[0]
    return ("ArgyllCMS" in top and "Graeme Gill" in top and bool(re.search(r"thank", top, re.I))
            and bool(re.search(r"exists\s+because\s+of|owes\s+its\s+existence|whole\s+reason", top)))


def _donations(text: str) -> bool:
    """One or two links to Ko-fi: easy to find, never repeated all over the page."""
    links = re.findall(r"ko-fi\.com/itsab1989", text)
    return 1 <= len(links) <= 2


def _plus(line: str):
    return lambda text: text + "\n\n" + line + "\n"


def _without(word: str):
    return lambda text: re.sub(word, "", text, flags=re.I)


#: name -> (check, the ways to break it)
CHECKS = {
    "the number of ready-made charts is the app's": (
        _presets, [_plus("ChromIQ has 192 ready-made charts."), _without(r"\d+ (?=ready|finished)")]),
    "clean-room is only ever denied": (_clean_room, [_plus("It is a clean-room implementation.")]),
    "nothing is certified": (
        _certifies, [_plus("The report certifies your print."),
                     _plus("Your print then conforms to ISO 12647-7.")]),
    "the i1iO 3 is not supported": (_i1io3, [_plus("The i1iO 3 is supported.")]),
    "the engine is experimental, colprof the default": (
        _engine, [_without("experimental"), _without("default"), _without("colprof")]),
    "ArgyllCMS is credited at the top": (
        _credit, [_without("Graeme Gill"), _without("ArgyllCMS"), _without("thank"),
                  _without(r"exists\s+because\s+of|whole\s+reason")]),
    "Ko-fi is linked at most twice": (
        _donations, [_plus("[A coffee?](https://ko-fi.com/itsab1989)"),
                    _plus("<https://ko-fi.com/itsab1989>"), _without("ko-fi")]),
}


@pytest.mark.parametrize("name", CHECKS)
def test_the_readme_says_it(name):
    assert CHECKS[name][0](README), name


@pytest.mark.parametrize("name", CHECKS)
def test_each_check_notices_the_opposite(name):
    check, faults = CHECKS[name]
    for n, fault in enumerate(faults):
        assert not check(fault(README)), f"{name}: planted fault {n + 1} was not noticed"
