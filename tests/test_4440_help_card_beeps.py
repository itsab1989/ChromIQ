"""4.3.140: the help card in Preferences > Sounds said ArgyllCMS's own beeps are silenced on
ChromIQ's reading engine. They are heard there (#148)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
LANGS = ("de", "es", "fr", "it", "ja", "nl", "no", "pl", "pt", "ru", "sv", "uk", "zh_CN")


def test_the_help_card_no_longer_says_the_beeps_are_silenced():
    from core.measure_windows import windows_and_sounds_html
    card = windows_and_sounds_html()
    assert "beeps are silenced" not in card and "the only ones you hear" not in card
    assert "one when the instrument is ready for you to slide, and one or two after a reading" in card
    assert "“Play sounds during measurement” is off" in card
    # the engine does play them: the three wrappers reach ArgyllCMS's own functions, ungated
    c = (ROOT / "native/chartread_helper/chromiq_chartread.c").read_text(encoding="utf-8")
    for name in ("good", "bad", "normal"):
        assert f"{{ {name}_beep(); }}" in c
    for f in ("core/sound.py", "core/measure_windows.py", "native/chartread_helper/chromiq_chartread.c"):
        text = " ".join((ROOT / f).read_text(encoding="utf-8").split())
        for wrong in ("engine silences ArgyllCMS", "beeps are silenced", "our sounds are the only ones heard"):
            assert wrong not in text, (f, wrong)


@pytest.mark.parametrize("code", LANGS)
def test_the_card_is_translated_and_names_the_apps_own_switch(code):
    from scripts.i18n_extract import extract_keys
    cat = json.loads((ROOT / f"data/i18n/{code}.json").read_text(encoding="utf-8"))
    key = next(k for k in extract_keys() if k.startswith("The completion sound waits half a second"))
    assert cat.get(key) and cat[key] != key
    assert cat["Play sounds during measurement"] in cat[key]
    assert "ArgyllCMS" in cat[key].rsplit("chartread", 1)[-1]
