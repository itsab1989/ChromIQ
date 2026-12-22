"""Two is "both", never "All 2" (4.3.11, Basti; CLAUDE.md's count rule).

The re-read window said "All 2 chart strips have been re-measured
successfully." Every counted "all {n}" text that can meet n = 2 now has an
explicit "both" sentence, in English and in all 13 catalogues; one and many
are unchanged.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

BOTH_KEYS = [
    "<b>Both chart strips have been re-measured successfully.</b>",
    "<b>Both patches have been re-measured successfully.</b>",
    "Delete both verifications",
    "Delete this run's whole verification folder: the verification chart and both results",
    "•  both verification results:",
    "Re-measure both strips above your limit",
    "[Guided Refinement] Both patches above the limit have been read again.",
    "[OK] This measurement carries no device values, so ChromIQ paired it "
    "with {chart} by patch name and took the device values of both patches "
    "from the chart.",
]
LANGS = sorted(p.stem for p in (ROOT / "data" / "i18n").glob("*.json"))


def test_the_opening_line_counts_one_two_and_many():
    from ui.tabs.tab_measure import remeasured_opening as o
    assert o(1) == "<b>The chart strip has been re-measured successfully.</b>"
    assert o(2) == "<b>Both chart strips have been re-measured successfully.</b>"
    assert o(3) == "<b>All 3 chart strips have been re-measured successfully.</b>"
    assert o(5, 1) == "<b>The patch has been re-measured successfully.</b>"
    assert o(5, 2) == "<b>Both patches have been re-measured successfully.</b>"
    assert o(1, 7) == "<b>All 7 patches have been re-measured successfully.</b>"


def test_an_early_end_is_not_called_all():
    """The table was ended after 3 of 5 patches (walkthrough of 4.3.119)."""
    from ui.tabs.tab_measure import remeasured_opening as o
    said = o(2, 5, 3)
    assert "3 of 5" in said and "All" not in said
    assert "stay as they were" in said
    assert o(1, 7, 7) == o(1, 7) == o(1, 7, None)
    assert o(1, 1, 0) != o(1, 1)


def test_both_windows_take_the_line_from_the_one_helper():
    src = (ROOT / "ui" / "tabs" / "tab_measure.py").read_text(encoding="utf-8")
    # 4.3.49: the count is the strips the guide visited (_guided_strip_count:
    # the refinement list, or that list with the strips it completed)
    assert len(re.findall(
        r"remeasured_opening\(\s*self\._guided_strip_count\(\)", src)) == 3
    # the old inline form, which had only one and many, is gone
    assert src.count('tr("<b>All {n} chart strips have been re-measured') == 1


def test_the_delete_texts_say_both_for_two(tmp_path):
    from core import run_delete as rd
    plan = rd.DeletePlan.__new__(rd.DeletePlan)
    plan.kind = rd.KIND_VERIFY_ALL
    plan.run_id = "run1"
    plan.verification_ids = ["2026-07-14_090211", "2026-07-21_114035"]
    assert rd.tooltip_for(plan).endswith("the verification chart and both results")
    plan.verification_ids.append("2026-07-28_101010")
    assert "all 3 results" in rd.tooltip_for(plan)


def test_the_choice_of_two_strips_says_both():
    from workflow import measurement_messages as mm
    assert mm._CR_CHOICE_BOTH in mm.M_CR_STRIPS.body
    src = (ROOT / "workflow" / "refine_plan.py").read_text(encoding="utf-8")
    assert "_CR_CHOICE_BOTH" in src


def test_the_preset_noise_text_says_both_pages():
    from ui.dialogs.preset_verification_dialog import _noise_count_body as b
    two = b(have=40, need=60, pages=2, low=40, high=40, total=2)
    assert "both pages" in two and "all 2" not in two
    assert "all 3 pages" in b(have=40, need=60, pages=3, low=40, high=40,
                              total=3)
    spread = b(have=40, need=60, pages=2, low=30, high=50, total=2)
    assert "both pages" in spread and "all 2" not in spread


@pytest.mark.parametrize("lang", LANGS)
def test_every_catalogue_has_the_both_sentences(lang):
    cat = json.loads((ROOT / "data" / "i18n" / f"{lang}.json")
                     .read_text(encoding="utf-8"))
    for k in BOTH_KEYS:
        assert cat.get(k), f"{lang}: no translation of {k!r}"
        assert "{n}" not in cat[k] and "{c}" not in cat[k], (lang, k)
        assert "—" not in cat[k], (lang, k)


@pytest.mark.parametrize("lang", ["ru", "uk"])
def test_three_or_four_strips_read_right_in_russian_and_ukrainian(lang):
    """"Все 3 полос" / "Усі 3 смуг" is the genitive plural that only fits 5
    and more; the count now sits in brackets, as the patch line already did."""
    cat = json.loads((ROOT / "data" / "i18n" / f"{lang}.json")
                     .read_text(encoding="utf-8"))
    t = cat["<b>All {n} chart strips have been re-measured successfully.</b>"]
    assert "({n})" in t
    assert not re.search(r"\{n\} (полос|смуг)", t)


# ---- the two whole-chart messages (4.3.11, item 6e) -------------------------
@pytest.mark.parametrize("n,want", [
    (1, "The chart's one patch has been read"),
    (2, "Both of the chart's patches have been read"),
    (3, "All 3 patches have been read")])
def test_replace_complete_counts_one_two_and_many(n, want):
    from workflow import measurement_messages as M
    _t, body = M.M_REPLACE_COMPLETE.render(a=n, path="/x")
    assert body.startswith(want)
    # the variant for a run without a profile built from it (2026-12-18)
    _t, body = M.M_REPLACE_COMPLETE_NO_PROFILE.render(a=n, path="/x")
    assert body.startswith(want + ".\n\n")


@pytest.mark.parametrize("n,want", [
    (1, "Its one reading names a patch"),
    (2, "Both readings name a patch"),
    (5, "All 5 readings name a patch")])
def test_import_from_chart_counts_one_two_and_many(n, want):
    """MUTATION: drop body_two (or the count_key): n = 2 reads 'All 2'."""
    from workflow import measurement_messages as M
    _t, body = M.M_IMPORT_DEVICE_FROM_CHART.render(count=n, chart="C.ti2")
    assert want in body


@pytest.mark.parametrize("lang", LANGS)
def test_the_one_and_two_forms_are_in_every_catalogue(lang):
    from workflow import measurement_messages as M
    cat = json.loads((ROOT / "data" / "i18n" / f"{lang}.json")
                     .read_text(encoding="utf-8"))
    for k in (M.M_REPLACE_COMPLETE.body_one, M.M_REPLACE_COMPLETE.body_two,
              M.M_REPLACE_COMPLETE_NO_PROFILE.body_one,
              M.M_REPLACE_COMPLETE_NO_PROFILE.body_two,
              M.M_IMPORT_DEVICE_FROM_CHART.body_two):
        assert cat.get(k), lang
        assert "—" not in cat[k], lang
