"""ONLY THESE STRIPS, the line a person types (DESIGN.md v2 of 2026-11-29, §7, step 1).

Every row of the design's two tables (accepted, refused), the wrap from Z to AA, a numbered
chart, a chart with a custom pattern, the case rule, and the STOP check of step 1: the tab's
``_strip_of`` and ``ChartLabels`` agree on every chart in ``tests/data`` (the field and the
refine list can never disagree about which strip a patch is in).
"""
from __future__ import annotations

import glob
from pathlib import Path

import pytest

from workflow.i1io import strip_choice as sc
from workflow.layout_engine.labels import ChartLabels, labels_for_chart

ROOT = Path(__file__).resolve().parents[1]


def _chart(n_strips=56, steps=24, strip_pattern=None, patch_pattern=None, per_page=23):
    """A chart of *n_strips* strips of *steps* patches, *per_page* strips a page: (labels,
    locations, strip_of, page_of). strip_of is the Measure tab's own rule."""
    cl = ChartLabels(strip_pattern or "A-Z, A-Z", patch_pattern or "0-9,@-9,@-9;1-999")
    locs, page_of = [], {}
    for s in range(n_strips):
        for p in range(steps):
            loc = cl.location(s, p)
            assert loc
            locs.append(loc)
            page_of[loc] = s // per_page + 1

    def strip_of(loc):              # ui/tabs/tab_measure.py::_strip_of
        sp = cl.split(str(loc or ""))
        if sp is not None:
            return cl.strip(sp[0]) or ""
        return "".join(c for c in str(loc) if c.isalpha()).upper()
    return cl, locs, strip_of, page_of


def _parse(text, chart=None):
    cl, locs, strip_of, page_of = chart or _chart()
    return sc.parse(text, cl, locs, strip_of, page_of)


def _refused(text, chart=None) -> sc.StripChoiceError:
    with pytest.raises(sc.StripChoiceError) as e:
        _parse(text, chart)
    return e.value


# ---- accepted (§7, first table) --------------------------------------------------------------
@pytest.mark.parametrize("text", ["A,B,E,G", "A+B+E+G", "A B E G", "A，B，E，G", "a,b , e;g",
                                  "A、B、E、G", "A,,B,E,G,", "ＡＢ"[0] + ",B,E,G"])
def test_single_strips_with_any_separator(text):
    assert _parse(text).strips == ("A", "B", "E", "G")


@pytest.mark.parametrize("text", ["A-G,K,Z", "A-G+K+Z", "a-g, k, z", "A – G, K, Z", "A - G K Z",
                                  "A -G,K,Z", "A- G,K,Z", "A−G,K,Z", "A‐G,K,Z",
                                  "A‑G,K,Z", "A‒G,K,Z", "A—G,K,Z", "A―G,K,Z",
                                  "A﹘G,K,Z", "A﹣G,K,Z", "A－G,K,Z", "Ａ－Ｇ，Ｋ＋Ｚ"])
def test_ranges_and_singles_any_case_any_dash(text):
    c = _parse(text)
    assert c.strips == tuple("ABCDEFG") + ("K", "Z")
    assert c.text() == "A-G, K, Z"
    assert len(c.locs) == 9 * 24


def test_a_range_across_pages_names_both_pages():
    c = _parse("V-AB")                 # page 1 ends at W (23 strips a page)
    assert c.strips == ("V", "W", "X", "Y", "Z", "AA", "AB")
    assert c.pages == (1, 2)


def test_the_wrap_from_z_to_aa_follows_the_label_index():
    c = _parse("Y-AC")
    assert c.strips == ("Y", "Z", "AA", "AB", "AC")
    assert _parse("AZ-BB").strips == ("AZ", "BA", "BB")


@pytest.mark.parametrize("text,want", [("A-E,C-H", tuple("ABCDEFGH")), ("A,A", ("A",)),
                                       ("C-E, A-B", tuple("ABCDE"))])
def test_overlaps_merge(text, want):
    c = _parse(text)
    assert c.strips == want
    assert c.text() == f"{want[0]}-{want[-1]}" if len(want) > 1 else want[0]


def test_a_numbered_chart_names_strips_by_number():
    chart = _chart(n_strips=30, steps=10, strip_pattern="0-9,@-9", patch_pattern="A-Z")
    c = _parse("1-5,9", chart)
    assert c.strips == ("1", "2", "3", "4", "5", "9")
    assert c.locs == {f"{s}{p}" for s in ("1", "2", "3", "4", "5", "9") for p in "ABCDEFGHIJ"}
    # on such a chart a number is a strip, and a location is still a patch
    assert _refused("12C", chart).code == sc.PATCH


def test_a_custom_pattern_without_i_and_o():
    chart = _chart(n_strips=30, steps=6, strip_pattern="A-HJ-NP-Z, A-Z")
    c = _parse("H-J", chart)
    assert c.strips == ("H", "J")      # I is not a strip of this chart
    assert _refused("I", chart).code == sc.UNKNOWN
    assert _parse("Y-AB", chart).strips == ("Y", "Z", "AA", "AB")


def test_lower_case_labels_are_named_in_either_case():
    chart = _chart(n_strips=30, steps=6, strip_pattern="a-z, a-z")
    assert _parse("A-C, AA", chart).strips == ("a", "b", "c", "aa")


def test_labels_that_differ_only_by_case_are_named_as_printed():
    # strips A ... Z, a ... z, then AA ... Az, ... aB ...: "AB", "Ab", "aB", "ab" are four strips
    chart = _chart(n_strips=1500, steps=1, strip_pattern="A-Za-z, A-Za-z", per_page=1500)
    order = {chart[0].strip(i) for i in range(1500)}
    assert {"A", "a", "AB", "Ab", "aB", "ab"} <= order
    # typed as printed: that strip, never its twin
    for word in ("a", "A", "aB", "Ab", "AB", "ab"):
        assert _parse(word, chart).strips == (word,)
    assert _parse("A-C", chart).strips == ("A", "B", "C")


def test_a_word_two_labels_match_by_case_only_is_unclear():

    class OnlyTwo:
        """A chart that has the two strips "Ab" and "aB" and no "AB": "ab" names neither
        exactly and both by case."""
        def strip_index(self, s):
            return {"Ab": 0, "aB": 1}.get(s, -1)

        def split(self, loc):
            return None

        def strip(self, i):
            return ["Ab", "aB"][i]
    locs = ["Ab1", "aB1"]
    strip_of = lambda l: l[:-1]
    with pytest.raises(sc.StripChoiceError) as e:
        sc.parse("ab", OnlyTwo(), locs, strip_of)
    assert e.value.code == sc.UNCLEAR
    assert e.value.text == ("ab could name more than one strip of this chart: Ab, aB. Write it "
                            "as it is printed beside the strip.")
    assert sc.parse("aB", OnlyTwo(), locs, strip_of).strips == ("aB",)


# ---- refused (§7, second table) --------------------------------------------------------------
def test_unknown_strip_says_what_the_chart_has():
    e = _refused("BZ")
    assert e.code == sc.UNKNOWN
    assert e.text == "This chart has no strip BZ. Its strips are A to BD (pages 1 to 3)."


def test_a_range_past_the_end_is_never_cut_short():
    e = _refused("A-ZZ")
    assert e.code == sc.UNKNOWN and "ZZ" in e.text and "A to BD" in e.text


def test_backwards():
    e = _refused("G-A")
    assert e.code == sc.BACKWARDS
    assert e.text == "G-A runs backwards. Did you mean A-G?"
    assert _refused("g-a").text == "g-a runs backwards. Did you mean A-G?"


@pytest.mark.parametrize("text", ["A-", "-G", "A,-G", "A-,B"])
def test_open_range(text):
    e = _refused(text)
    assert e.code == sc.OPEN_RANGE
    assert e.text == "A range needs a first and a last strip, for example A-G."


def test_chained_range():
    e = _refused("A-C-E")
    assert e.code == sc.CHAINED
    assert e.text == "Write one range at a time, for example A-C, C-E."


@pytest.mark.parametrize("text,strip", [("A12", "A"), ("a1", "A"), ("AB3", "AB"),
                                        ("A1-A5", "A")])
def test_a_patch_location(text, strip):
    e = _refused(text)
    assert e.code == sc.PATCH
    word = text.split("-")[0]
    assert e.text == (f"{word} is a patch. Name its strip instead: {strip}. Only whole strips "
                      "can be read.")


def test_a_number_on_a_lettered_chart():
    e = _refused("5")
    assert e.code == sc.NUMBER
    assert e.text == "Patches cannot be chosen by number. Name strips by their letters."


@pytest.mark.parametrize("text", ["A-F:5-12", "A.B", "A/B", "A*", "A|C"])
def test_other_characters(text):
    e = _refused(text)
    assert e.code == sc.CHARACTERS
    assert e.text == "Only whole strips can be chosen. Use letters, commas, + and -."


@pytest.mark.parametrize("text", ["", "   ", ",,", " + ; "])
def test_ticked_but_empty(text):
    e = _refused(text)
    assert e.code == sc.EMPTY
    assert e.text == "Name the strips to measure, for example A-G, K, Z."


def test_text_saved_for_a_chart_that_was_regenerated_smaller():
    small = _chart(n_strips=10, steps=24, per_page=10)
    e = _refused("A-G, K, Z", small)
    assert e.code == sc.UNKNOWN
    assert e.text == "This chart has no strip K. Its strips are A to J (page 1)."


def test_a_chart_without_strips():
    with pytest.raises(sc.StripChoiceError) as e:
        sc.parse("A", ChartLabels(), [], lambda l: "", {})
    assert e.value.code == sc.NO_CHART


# ---- the summary of a valid field ------------------------------------------------------------
def test_the_tooltip_of_a_valid_field():
    c = _parse("A-G,K,Z")
    assert c.summary() == "A-G, K, Z: 9 strips, 216 patches, pages 1 and 2"
    assert _parse("A-G").summary() == "A-G: 7 strips, 168 patches, page 1"
    assert _parse("A-G,K,Z,AA").summary() == "A-G, K, Z-AA: 10 strips, 240 patches, pages 1 and 2"
    assert _parse("A,X,AU").counts() == "3 strips, 72 patches, pages 1, 2 and 3"
    assert _parse("C").counts() == "1 strip, 24 patches, page 1"


def test_without_pages_the_summary_leaves_them_out():
    cl, locs, strip_of, _ = _chart()
    c = sc.parse("A-C", cl, locs, strip_of)
    assert c.pages == ()
    assert c.summary() == "A-C: 3 strips, 72 patches"


# ---- strips the page blend check cannot judge (§3, §4) ---------------------------------------
def _sheet(chart):
    cl, locs, strip_of, page_of = chart
    pages: dict = {}
    for loc in locs:
        pages.setdefault(page_of[loc], {}).setdefault(strip_of(loc), []).append({"loc": loc})
    return {"pages": [{"strips": [{"patches": ps} for ps in rows.values()]}
                      for _p, rows in sorted(pages.items())]}


def test_lone_strips_are_those_without_a_chosen_neighbour_row_on_their_page():
    chart = _chart()
    sheet = _sheet(chart)
    strip_of = chart[2]
    lone = lambda t: sc.lone_strips(_parse(t, chart).locs, sheet, strip_of)
    assert lone("A,C,E") == ["A", "C", "E"]
    assert lone("A-E") == []
    assert lone("A-C, K, M-N") == ["K"]
    # W ends page 1 and X begins page 2: neighbours by label, not on one page
    assert lone("W-X") == ["W", "X"]


# ---- STOP check of step 1 --------------------------------------------------------------------
def _tab_strip_of(cl):
    def strip_of(loc):
        sp = cl.split(str(loc or ""))
        if sp is not None:
            return cl.strip(sp[0]) or ""
        return "".join(c for c in str(loc) if c.isalpha()).upper()
    return strip_of


@pytest.mark.parametrize("ti2", sorted(glob.glob(str(ROOT / "tests/data/**/*.ti2"),
                                                 recursive=True)))
def test_the_tabs_strip_of_and_chart_labels_agree_on_every_chart_in_tests_data(ti2):
    from workflow.measurement_pairing import chart_locations
    cl = labels_for_chart(ti2)
    locs = chart_locations(ti2)
    assert locs
    strip_of = _tab_strip_of(cl)
    for loc in locs:
        assert cl.split(loc) is not None, loc
        assert strip_of(loc) == cl.strip_of(loc), loc
    # and the field reads every strip of it back to exactly its patches
    every = sc.parse(",".join(sorted({strip_of(l) for l in locs})), cl, locs, strip_of)
    assert every.locs == set(locs)
