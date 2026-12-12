"""THE STRIP INDICATORS' HELP QUOTES THE TOP TEXT-DISTANCE BOX AS THE PANEL SHOWS IT
(DESIGN.md section 12 of the i1iO redesign, 2026-12-01).

The box under "Text distance from edge (mm)" for the top edge is labelled "T" (German
"O", Spanish "Sup.", ...). The help of "Strip indicators" quoted it as "Top" in three
places, a word no box carries (the margin box "Top" is another control). In every
language the help now quotes that box exactly as the panel's own label for it reads, and
never the language's old word for "Top".
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
START = "The small label printed above each strip so you always know"
LANGS = sorted(p.stem for p in (ROOT / "data" / "i18n").glob("*.json"))
#: what each catalogue called the box before (the word for "Top" in quotes)
OLD = {"de": "„Oben“", "es": "«Arriba»", "fr": "« Haut »", "it": "«Alto»",
       "nl": "“Boven”", "no": "«Topp»", "pl": "„Góra”", "pt": "«Superior»",
       "ru": "«Верх", "sv": "”Överkant”", "uk": "«Зверху»", "zh_CN": "「顶部」"}


def _english() -> str:
    src = (ROOT / "ui" / "dialogs" / "layout_options_panel.py").read_text(encoding="utf-8")
    i = src.index('"' + START[:40])
    j = src.index('Preferences → Chart Layout."', i)
    return "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', src[i:j + 28])).replace("\\n", "\n")


def test_the_english_help_quotes_t():
    text = _english()
    assert text.count("“T”") == 3
    assert "“Top”" not in text


@pytest.mark.parametrize("lang", LANGS)
def test_each_catalogue_quotes_its_own_t_label(lang):
    d = json.loads((ROOT / "data" / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
    keys = [k for k in d if k.startswith(START)]
    if not keys:
        pytest.skip(f"{lang}: the help is not translated")
    assert keys == [_english()]
    value = d[keys[0]]
    t = d.get("T", "T")
    assert len(re.findall(r"[“„«「”][ \u00a0]?" + re.escape(t) + r"[ \u00a0]?[”“»」]", value)) == 3, value
    if lang in OLD:
        assert OLD[lang] not in value
