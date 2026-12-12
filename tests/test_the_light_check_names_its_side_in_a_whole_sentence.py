"""The light check's uneven line and white-balance line are whole sentences.

4.3.102 put a side word ("right") or a colour word into one sentence with
``{side}`` / ``{colour}``. The word was translated on its own and could not
agree with the sentence around it: French read "le côté droite était plus
clair" (Basti's #223 how-to picture). Since 4.3.103 each side (left, right,
top, bottom) and each cast colour has a sentence of its own in every catalogue.
"""
from __future__ import annotations

import inspect
import json
from pathlib import Path

from tests.helpers.languages import catalogue_languages
from workflow import measurement_messages as M
from workflow import scan_read_check as src

ROOT = Path(__file__).resolve().parents[1]


def shipped_catalogues():
    return [ROOT / "data" / "i18n" / f"{code}.json"
            for code in catalogue_languages()]


_FAMILIES = (M._SCAN_LIGHT_UNEVEN_BY_SIDE, M._SCAN_LIGHT_UNEVEN_LINEAR_BY_SIDE,
             M._SCAN_LIGHT_CAST_BY_COLOUR)


def test_no_side_or_colour_word_is_put_into_a_sentence():
    for family in _FAMILIES:
        for text in family.values():
            assert "{side}" not in text and "{colour}" not in text
    body = inspect.getsource(src.frame_evenness_lines)
    assert "side_name" not in body and ".format(side=" not in body
    assert "colour=" not in body
    assert set(M._SCAN_LIGHT_UNEVEN_BY_SIDE) == {"left", "right", "top", "bottom"}
    assert set(M._SCAN_LIGHT_CAST_BY_COLOUR) == {
        "red", "green", "blue", "cyan", "magenta", "yellow"}


def test_every_catalogue_has_a_different_sentence_per_side_and_colour():
    for path in shipped_catalogues():
        cat = json.loads(path.read_text(encoding="utf-8"))
        for family in _FAMILIES:
            got = [cat.get(t) for t in family.values()]
            assert all(got), f"{path.name}: a light check sentence is missing"
            assert len(set(got)) == len(got), (
                f"{path.name}: two sides or colours read the same")


def test_french_says_le_cote_droit():
    cat = json.loads(next(p for p in shipped_catalogues()
                          if p.stem == "fr").read_text(encoding="utf-8"))
    for family in (M._SCAN_LIGHT_UNEVEN_BY_SIDE,
                   M._SCAN_LIGHT_UNEVEN_LINEAR_BY_SIDE):
        assert "le côté droit était plus clair" in cat[family["right"]]
        assert "côté droite" not in cat[family["right"]]
    assert "une dominante verte" in cat[M._SCAN_LIGHT_CAST_BY_COLOUR["green"]]


def test_the_lines_pick_the_sentence_of_the_brighter_side_and_the_cast():
    got = src.FrameEvenness(
        whites=8, white_low=200, white_high=215, white_mean=207,
        worst_off=8, brighter_side="right", blacks=0, black_low=None,
        black_high=None, even=False, exposure="fine", source="frame",
        centre_mean=None, edge_mean=None, white_rgb=(205.0, 206.0, 216.0),
        greys=0, grey_mean=None, linear=False)
    lines = src.frame_evenness_lines(got, 1)
    assert M._SCAN_LIGHT_UNEVEN_BY_SIDE["right"] in lines
    assert any(ln.startswith("The white patches lean towards blue:")
               for ln in lines)
