"""THE STRIP LETTERS HANG NEXT TO THE STRIPS AND "SIDES" IS THEIR LIMIT (Knut,
2026-12-03, point 6, and the coordinator's ruling Q2; this replaces Knut's 2026-12-01
20:32 rule "Left puts the letters against Sides", which made "Line distance" 7.8 mm).

On an i1iO chart with "Strip label position" Left, laid out by Knut's rules (rule 1):

* the letters stand in a column as wide as the widest label, beside their underline
  (`tests/test_i1io_letter_column.py` proves the column itself); "Sides" moves neither
  the letters nor a patch, in any alignment;
* the Sides warning ("letters_past_sides") fires exactly where the letters' ink comes
  nearer the left edge than Sides;
* the built page draws the letters where the model says;
* an old save (rule 0) is unchanged: Sides is still 4.3.83's letters' edge there.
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


def test_the_wiring_names_the_column_for_rule_1_only():
    from workflow.i1io import chart as C
    from workflow.i1io import left_layout as L
    assert L.WIRING[L.RULES_KNUT]["LETTERS_ALIGNED_AT"] == "column"
    assert L.WIRING[L.RULES_4383]["LETTERS_ALIGNED_AT"] == "letters edge"
    kw = {"instrument": "IO2", "strip_label_side": "left", "text_edge_clip": 6.5,
          "margins": (16.0, 12.0, 15.0, 21.0)}
    new = L.upright_kwargs({**kw, "i1io_rules": 1})
    assert new[C.LETTER_COLUMN_KEY] is True
    assert C.LETTERS_ALIGN_EDGE_KEY not in new
    # an old save is handed nothing new: its letters' edge is Sides, as 4.3.83's B was
    old = L.upright_kwargs(kw)
    assert C.LETTER_COLUMN_KEY not in old and C.LETTERS_ALIGN_EDGE_KEY not in old
    assert old["text_edge"] == 6.5


@pytest.mark.parametrize("name", ["m_square_A4_noclip_labels", "m_hex_Letter_noclip_labels"])
@pytest.mark.parametrize("align", ["left", "center", "right"])
def test_sides_moves_neither_the_letters_nor_a_patch(name, align):
    from workflow.i1io.left_layout import furniture_of
    a = furniture_of(_kw(name, 2.0, align=align), N, dpi=base.DPI)
    for sides in (4.0, 8.0):
        b = furniture_of(_kw(name, sides, align=align), N, dpi=base.DPI)
        assert a["letters"] == b["letters"] and a["patch_area"] == b["patch_area"]
        assert b["letter_band"][2] <= b["patch_area"][0]        # never on the patches


@pytest.mark.parametrize("name", ["m_square_A4_noclip_labels", "m_hex_Letter_noclip_labels"])
def test_the_sides_warning_fires_exactly_where_the_letters_cross(name):
    from workflow.i1io.left_layout import furniture_of
    f0 = furniture_of(_kw(name, 4.0), N, dpi=base.DPI)
    ink = f0["formula"]["label_ink_top_mm"]
    assert ink > 3.0                                   # the cases below are real ones
    for sides in (0.5, ink - 0.1):
        f = furniture_of(_kw(name, sides), N, dpi=base.DPI)
        assert "letters_past_sides" not in _findings(f, sides), sides
    for sides in (ink + 0.2, 30.0):
        f = furniture_of(_kw(name, sides), N, dpi=base.DPI)
        assert "letters_past_sides" in _findings(f, sides), sides


def test_an_old_save_still_moves_its_letters_with_sides_as_4383_did():
    from workflow.i1io.left_layout import furniture_of
    a = furniture_of(_kw("m_square_A4_noclip_labels", 4.0, rules=0), N, dpi=base.DPI)
    b = furniture_of(_kw("m_square_A4_noclip_labels", 6.0, rules=0), N, dpi=base.DPI)
    # rule 0: Sides is 4.3.83's letters' edge, and it lays the chart out (its band)
    assert min(x[0] for x in b["letters"]) == pytest.approx(6.0, abs=0.05)
    assert a["patch_area"] != b["patch_area"]


@pytest.mark.slow
def test_the_built_page_draws_the_letters_where_the_model_says(tmp_path):
    """On the drawn landscape page: the first ink column of the letters is where
    `furniture_of` puts them (Left alignment, the column's left edge)."""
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
    assert first_ink / k == pytest.approx(x0, abs=0.35)


class _null:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_the_alignment_help_describes_the_column_in_every_language():
    import json
    from pathlib import Path

    import ui.dialogs.layout_options_panel as P
    src = Path(P.__file__).read_text(encoding="utf-8")
    assert "the letters stand in a column as wide as the widest label" in src
    from core import i18n
    with i18n.temporarily_english() if hasattr(i18n, "temporarily_english") else _null():
        key = P.i1io_letter_align_help()
    for f in sorted((Path(P.__file__).parents[2] / "data" / "i18n").glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        assert key in d, f.name
        assert d.get("Sides", "Sides") in d[key], f.name
