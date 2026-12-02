"""THE CLIP BORDER'S NOTES NAME A LANDSCAPE i1iO CHART'S SHEET AS IT LIES (the 4.3.86 on-screen
test, 2026-12-02, finding 10).

The default Notes box printed "A4 portrait" on the landscape chart. A chart begun on the
i1iO now (rule 1) is a landscape chart, so its notes say "A4 landscape" (a custom size long
side first); an old save (rule 0) keeps the words it printed.
"""
from __future__ import annotations

from dataclasses import replace

import pytest


@pytest.fixture(autouse=True)
def _on():
    from workflow.i1io import support
    was = support.i1io_enabled()
    support.set_enabled_for_this_process(True)
    yield
    support.set_enabled_for_this_process(was)


def _recipe(rules, paper="A4", **fields):
    from workflow.layout_engine.page_frame import recipe_to_landscape
    from workflow.layout_engine.presets import default_recipe
    r = recipe_to_landscape(default_recipe("IO2", paper))
    r = replace(r, i1io_field_frame=1, strip_label_side="left", clip_side="top",
                i1io_numbers_edge_mm=None, i1io_rules=rules, i1io_clip_border=True,
                clip_content_mode="notes")
    return replace(r, **fields)


def _printed_paper(r, tmp_path, monkeypatch):
    """The {paper} the notes strip is drawn with, read where the page draws it."""
    import _i1io_oracle as O
    from workflow.layout_engine import raster
    seen = []
    real = raster.notes_context

    def spy(ctx):
        c = real(ctx)
        seen.append(c["paper"])
        return c
    monkeypatch.setattr(raster, "notes_context", spy)
    res = O.build(r, tmp_path / "c")
    assert res["error"] == ""
    assert seen
    return set(seen)


@pytest.mark.parametrize("paper, want", [("A4", "A4 landscape"),
                                         ("Letter", "Letter landscape")])
def test_a_new_chart_s_notes_say_landscape(paper, want, tmp_path, monkeypatch):
    # (the Top margin the panel gives a clip border: its band and the brackets clear)
    r = _recipe(1, paper, margin_top=29.0)
    # (the engine also draws the strip once to measure how far the content reaches
    # ACROSS the band, with stand-in words; the page itself is drawn with these)
    assert want in _printed_paper(r, tmp_path, monkeypatch)


def test_an_old_save_keeps_portrait(tmp_path, monkeypatch):
    from workflow.layout_engine.presets import default_recipe
    # a 4.3.83 save as it was written (upright words, no rule version)
    r = replace(default_recipe("IO2", "A4"), i1io_rules=0, i1io_clip_border=True, margin_left=45.0,
                clip_content_mode="notes")
    seen = _printed_paper(r, tmp_path, monkeypatch)
    assert "A4 portrait" in seen and not any("landscape" in v for v in seen)


def test_the_name_of_every_kind_of_paper():
    from workflow.layout_engine.chart import _i1io_paper_name
    assert _i1io_paper_name("A4") == "A4 portrait"
    assert _i1io_paper_name("A4", True) == "A4 landscape"
    assert _i1io_paper_name("148x210", True) == "A5 landscape"
    assert _i1io_paper_name("200x280", True) == "280 × 200 mm"
    assert _i1io_paper_name("200x280") == "200 × 280 mm"
