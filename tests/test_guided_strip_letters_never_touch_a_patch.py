"""No strip letter of a Guided CR30 / SpectroScan chart touches a patch, the
tail of the Q included (4.3.96, Basti's ruling of 2026-12-06).

Guided sized the room above the patches from the letters' ink box, which has no
descender. On six Guided CR30 sheets the Q's tail (and on A3+ Landscape every
letter) was printed on the first row of patches, with no warning: confirmed on
screen on A4 Landscape, 368 patches, the tail about 0.9 mm into Q1. A Guided
chart begun from 4.3.96 on carries `letters_clear_patches`, and the patch area
starts below the letters' real ink (`geometry._top_reserve_for_the_letters`,
the same `label_ink_reach_mm` the Manual panel warns from).

The verdict is pixel by pixel (`tests/_strip_letter_overlap.py`): the
renderer's own glyphs against every patch's ink, never the layout's own
numbers, so the rule cannot be judged by itself.
"""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest                                              # noqa: E402

import _strip_letter_overlap as O                           # noqa: E402

CASES = [(inst, hexa, name, code)
         for inst in ("CR30", "SS")
         for hexa in (False, True)
         for name, code in O.guided_papers()]


@pytest.mark.parametrize(
    "inst,hexa,name,code", CASES,
    ids=[f"{i}-{'hex' if h else 'rect'}-{n.replace(' ', '_')}"
         for i, h, n, _c in CASES])
def test_no_strip_letter_touches_a_patch_in_guided(tmp_path, inst, hexa,
                                                   name, code):
    kw = O.guided_kwargs(inst, code, hexa)
    assert kw.get("letters_clear_patches") is True
    r = O.measure(kw, O.one_page_capacity(kw), tmp_path / "c")
    assert r.labels == r.strips > 0
    assert not r.touches, (
        f"Guided {inst} {'hexagons' if hexa else 'squares'} {name}: "
        + ", ".join(f"{t.label} {t.depth_mm} mm ({t.pixels} px)"
                    for t in r.touches))


def test_the_measure_sees_the_q_tail_of_4395(tmp_path):
    """The rule of 4.3.95 (no key) on Guided CR30 A4 Landscape: the Q, and
    only the Q, is on the first row, 0.93 mm deep, as photographed. A measure
    that cannot see this one would pass the test above for nothing."""
    kw = O.guided_kwargs("CR30", "A4R", False)
    kw.pop("letters_clear_patches")
    r = O.measure(kw, O.one_page_capacity(kw), tmp_path / "c")
    assert r.patches == 368
    assert [t.label for t in r.touches] == ["Q"]
    assert r.touches[0].depth_mm == pytest.approx(0.93, abs=0.05)


#: Guided sheets that lose a row to the rule (one page, 4.3.95 -> 4.3.96).
#: Every other Guided CR30 / SpectroScan sheet keeps its count.
LOSES_A_ROW = {
    ("CR30", False, "A4 Landscape"): (368, 345),
    ("CR30", False, "A3+ Landscape"): (988, 950),
    ("CR30", False, "A2 Portrait"): (1584, 1551),
    ("CR30", True, "Letter Landscape"): (384, 360),
    ("CR30", True, "Legal Landscape"): (512, 480),
    ("CR30", True, "A3 Portrait"): (858, 832),
    ("CR30", True, "A2 Landscape"): (1815, 1760),
    ("CR30", True, "Tabloid Portrait"): (816, 792),
}


def test_the_fix_costs_a_row_only_where_the_letters_need_it():
    """The capacity Guided asks for is the capacity the build lays out (a
    first version reserved the Q only when the count was known, so "one full
    page" on CR30 A4 Landscape came out as two pages)."""
    seen = {}
    for inst, hexa, name, code in CASES:
        kw = O.guided_kwargs(inst, code, hexa)
        after = O.one_page_capacity(kw)
        kw.pop("letters_clear_patches")
        before = O.one_page_capacity(kw)
        if before != after:
            seen[(inst, hexa, name)] = (before, after)
    assert seen == LOSES_A_ROW


def test_a_full_guided_page_stays_one_page(tmp_path):
    kw = O.guided_kwargs("CR30", "A4R", False)
    r = O.measure(kw, O.one_page_capacity(kw), tmp_path / "c")
    assert r.patches == 345
    assert len(list((tmp_path / "c").glob("c*.tif"))) == 1


def test_the_key_is_kept_with_a_guided_chart_and_nowhere_else():
    """Guided's stored recipe carries it (Restore Used Chart draws the same
    sheet); a recipe without it (a save of 4.3.95, a Manual chart, a preset)
    builds without it; no other instrument writes it but the two i1Pros, whose
    Manual charts have the rule since 4.3.131
    (tests/test_new_i1pro_charts_start_below_their_letters.py)."""
    from workflow.layout_engine.presets import LayoutRecipe
    rec = LayoutRecipe.from_build_kwargs(O.guided_kwargs("CR30", "A4R", False))
    assert rec.letters_clear_patches is True
    d = rec.to_dict()
    assert d["letters_clear_patches"] is True
    again = LayoutRecipe.from_dict(d)
    assert again.build_kwargs()["letters_clear_patches"] is True
    d.pop("letters_clear_patches")
    assert "letters_clear_patches" not in LayoutRecipe.from_dict(d).build_kwargs()
    assert "letters_clear_patches" not in LayoutRecipe(
        instrument="CR30").build_kwargs()
    other = LayoutRecipe.from_dict(dict(d, instrument="CM",
                                        letters_clear_patches=True))
    assert "letters_clear_patches" not in other.to_dict()
    assert "letters_clear_patches" not in other.build_kwargs()
    for inst in ("i1", "p3", "CM"):
        assert "letters_clear_patches" not in O.guided_kwargs(inst, "A4", False)


def test_a_manual_chart_never_gets_the_key():
    from data.patch_db import INSTRUMENT_DEFAULT_MARGIN
    from workflow.chart_creator import ChartParams, engine_build_kwargs
    for inst in ("CR30", "SS"):
        p = ChartParams(instrument=inst, paper="A4", pages=1, is_manual=True,
                        margin_mm=INSTRUMENT_DEFAULT_MARGIN[inst],
                        tiff_dpi=300)
        assert "letters_clear_patches" not in engine_build_kwargs(p)
