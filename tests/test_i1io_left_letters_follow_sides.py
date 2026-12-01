"""LETTER ALIGNMENT "LEFT" PUTS THE STRIP LETTERS AGAINST "SIDES" (Knut, 2026-12-01 20:32
and answer 3; DESIGN.md section 12).

On an i1iO chart with "Strip label position" Left the strip letters stand at the left of
every strip. With "Letter alignment" Left they are aligned against the "Sides" text
distance from the page's left edge ("Right": against the strips). Until this change they
sat at a fixed 4 mm (`table_facts.LETTER_EDGE_MM`), which matched only while Sides was at
its default 4 mm, so a larger Sides fired the Sides warning on letters that had room.

Proved here, on a chart laid out by Knut's rules (rule 1):

* the letters' left ink starts at Sides for Sides 2, 4, 6 and 8 mm, and the patches do
  not move (Sides places the letters in their band, it does not lay the chart out);
* the Sides warning ("letters_past_sides") fires only where the letters really cross:
  never while they fit, and when Sides is larger than their band leaves room;
* "Right" (next to the strips, the i1iO's default) is untouched by Sides;
* Sides at its default 4 mm is the chart it was, so the default chart stays 4.3.83's
  (the pixel proof: tests/test_i1io_panel_is_landscape.py and the reference set);
* an old save (rule 0) is unchanged: the build is handed no new value.
"""
from __future__ import annotations

import pytest

import _i1io_baseline as base

from test_i1io_left_layout import _pair  # noqa: E402  (the reference set's kwargs)


@pytest.fixture(autouse=True)
def _i1io_on():
    from workflow.i1io import support
    before = support._latched
    support.set_enabled_for_this_process(True)
    try:
        yield
    finally:
        support._latched = before


N = 300


def _kw(name, sides, align="left", rules=1):
    _old, kw = _pair(name)
    return {**kw, "i1io_rules": rules, "text_edge_clip": sides, "indicator_align": align}


def _findings(f, sides, rules=1):
    from workflow import warning_frame as wf
    return {x.message for x in wf.left_findings(f, t=10.0, b=7.3, sides=sides,
                                                rules=rules)}


def test_the_wiring_names_sides_for_rule_1_only():
    from workflow.i1io import chart as C
    from workflow.i1io import left_layout as L
    assert L.WIRING[L.RULES_KNUT]["LETTERS_ALIGNED_AT"] == L.SIDES
    assert L.WIRING[L.RULES_4383]["LETTERS_ALIGNED_AT"] == "letters edge"
    kw = {"instrument": "IO2", "strip_label_side": "left", "text_edge_clip": 6.5,
          "margins": (16.0, 12.0, 15.0, 21.0)}
    assert L.upright_kwargs({**kw, "i1io_rules": 1})[C.LETTERS_ALIGN_EDGE_KEY] == 6.5
    # an old save is handed nothing new: its letters' edge is Sides, as 4.3.83's B was
    old = L.upright_kwargs(kw)
    assert C.LETTERS_ALIGN_EDGE_KEY not in old and old["text_edge"] == 6.5


def _room(name):
    """How far from the left edge a letter may start before it would come nearer the
    strips than "Right" (next to the strips) puts it: the furthest Sides can take it."""
    from workflow.i1io.left_layout import furniture_of
    f = furniture_of(_kw(name, 4.0, align="right"), N, dpi=base.DPI)
    return min(b[0] for b in f["letters"])


@pytest.mark.parametrize("name", ["m_square_A4_noclip_labels", "m_hex_Letter_noclip_labels"])
def test_left_aligned_letters_start_at_sides_and_no_patch_moves(name):
    from workflow.i1io.left_layout import furniture_of
    base_f = furniture_of(_kw(name, 4.0), N, dpi=base.DPI)
    room = _room(name)
    assert room > 6.0                                  # the cases below are real ones
    for sides in (2.0, 4.0, 6.0, room + 2.0):
        f = furniture_of(_kw(name, sides), N, dpi=base.DPI)
        left = min(b[0] for b in f["letters"])
        assert left == pytest.approx(min(sides, room), abs=0.05), sides
        assert f["patch_area"] == base_f["patch_area"]          # Sides moves no patch
        assert f["numbers"] == base_f["numbers"]
        assert f["letter_band"][2] <= f["patch_area"][0]        # never on the patches


@pytest.mark.parametrize("name", ["m_square_A4_noclip_labels", "m_hex_Letter_noclip_labels"])
def test_the_sides_warning_fires_only_where_the_letters_cross(name):
    from workflow.i1io.left_layout import furniture_of
    room = _room(name)
    for sides in (2.0, 4.0, 6.0, room - 0.05):
        f = furniture_of(_kw(name, sides), N, dpi=base.DPI)
        assert "letters_past_sides" not in _findings(f, sides), sides
    # a Sides further in than the letters' band leaves them room for: they keep clear
    # of the strips, so they DO cross it, and that is said
    for sides in (room + 0.5, 30.0):
        f = furniture_of(_kw(name, sides), N, dpi=base.DPI)
        assert "letters_past_sides" in _findings(f, sides), sides


@pytest.mark.parametrize("name", ["m_square_A4_noclip_labels"])
def test_right_aligned_letters_ignore_sides(name):
    from workflow.i1io.left_layout import furniture_of
    a = furniture_of(_kw(name, 4.0, align="right"), N, dpi=base.DPI)
    b = furniture_of(_kw(name, 8.0, align="right"), N, dpi=base.DPI)
    assert a["letters"] == b["letters"] and a["patch_area"] == b["patch_area"]


@pytest.mark.parametrize("name", ["m_square_A4_noclip_labels", "m_square_A4_clip_labels"])
def test_sides_at_4_mm_is_the_chart_it_was(name):
    """The value at its default: the same letters as the fixed 4 mm gave (so the
    default chart, which is pixel-proved elsewhere, cannot have moved)."""
    from workflow.i1io import chart as C
    from workflow.i1io.left_layout import furniture_of, upright_kwargs
    kw = _kw(name, 4.0)
    up = upright_kwargs(kw)
    assert up[C.LETTERS_ALIGN_EDGE_KEY] == C.F.LETTER_EDGE_MM.value == up["text_edge"]
    f = furniture_of(kw, N, dpi=base.DPI)
    assert min(b[0] for b in f["letters"]) == pytest.approx(4.0, abs=0.05)


def test_an_old_save_still_moves_its_letters_with_sides_as_4383_did():
    from workflow.i1io.left_layout import furniture_of
    a = furniture_of(_kw("m_square_A4_noclip_labels", 4.0, rules=0), N, dpi=base.DPI)
    b = furniture_of(_kw("m_square_A4_noclip_labels", 6.0, rules=0), N, dpi=base.DPI)
    # rule 0: Sides is 4.3.83's letters' edge, and it lays the chart out (its band)
    assert min(x[0] for x in b["letters"]) == pytest.approx(6.0, abs=0.05)
    assert a["patch_area"] != b["patch_area"]


@pytest.mark.slow
def test_the_built_page_has_its_letters_at_sides(tmp_path):
    """On the drawn landscape page: the first ink column of the letters is Sides."""
    import numpy as np
    import tifffile

    from workflow.i1io.left_layout import furniture_of
    from workflow.layout_engine import chart
    kw = {**_kw("m_square_A4_noclip_labels", 7.0), "project": "Proof"}
    out = tmp_path / "c"
    out.mkdir()
    ti1 = base.write_ti1(out / "chart.ti1", N)
    chart.build_chart(ti1, out / "chart", **kw)
    img = np.asarray(tifffile.imread(str(sorted(out.glob("chart*.tif"))[0])))
    gray = img.mean(axis=2) if img.ndim == 3 else img
    k = base.DPI / 25.4
    f = furniture_of(kw, N, dpi=base.DPI)
    x0, y0, x1, y1 = f["letters"][0]
    rows = gray[int(y0 * k):int(np.ceil(y1 * k)), :int(np.ceil(x1 * k)) + 2]
    first_ink = int(np.argmax((rows < 128).any(axis=0)))
    assert first_ink / k == pytest.approx(7.0, abs=0.35)


def test_the_alignment_help_says_left_is_at_sides_in_every_language():
    import json
    from pathlib import Path

    from core.i18n import tr  # noqa: F401  (the catalogue's key is the English)
    import ui.dialogs.layout_options_panel as P
    src = Path(P.__file__).read_text(encoding="utf-8")
    assert "Left lines the letters up at the “Sides” distance from the" in src
    key = ("For the i1iO, whose strip letters stand to the left of the strips: Right puts "
           "each letter right next to its strip, which is the default. Left lines the "
           "letters up at the “Sides” distance from the left edge of the paper. Centered "
           "puts each letter in the middle of the band.")
    for f in sorted((Path(P.__file__).parents[2] / "data" / "i18n").glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        if key in d:
            assert d.get("Sides", "Sides") in d[key], f.name
