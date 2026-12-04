"""A CORNER BRACKET IN THE PRINTER'S EDGE IS SAID, WITH THE MARGIN TO MAKE LARGER (the
4.3.86 on-screen test, finding 9; Knut's check of 4.3.90, point 9; Basti's ruling Q4).

Until 4.3.90 such a chart was refused, first with advice to choose what was chosen, then
with "make the margins larger" without saying which. The edge is the printer's, not the
table's: it is a value in Preferences > Printing ("Printer's unprinted edge", 5 mm unless
set), and on a chart of rule 2 a bracket inside it is a warning that names the margin box
and by how much (`_I1IO_BRACKET_NEAR_PRINTER_EDGE`). The chart is made.

A chart saved under rule 0 or 1 builds as it was built, so it is still refused, with the
4.3.90 advice (the review of 4.3.91, S2).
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


def _recipe(**fields):
    from workflow.layout_engine.page_frame import recipe_to_landscape
    from workflow.layout_engine.presets import default_recipe
    r = recipe_to_landscape(default_recipe("IO2", "A4"))
    r = replace(r, i1io_field_frame=1, strip_label_side="left", clip_side="top",
                i1io_numbers_edge_mm=None, i1io_rules=2)
    return replace(r, **fields)


@pytest.mark.parametrize("fields, box", [(dict(margin_top=3.0), "Top"),
                                         (dict(margin_bottom=3.0), "Bottom"),
                                         (dict(margin_top=4.0, margin_bottom=4.0), None)])
def test_the_bracket_in_the_printers_edge_is_said_with_its_margin(fields, box, tmp_path):
    import json
    import _i1io_oracle as O
    r = _recipe(**fields)
    assert r.i1io_crosses is not False          # Corner brackets, the default
    res = O.build(r, tmp_path / "c")
    assert res["error"] == ""                    # made, not refused
    meta = (tmp_path / "c" / "chart.ti2").is_file()
    assert meta
    from workflow.i1io import chart as C
    from workflow.layout_engine import instruments, papers
    kw = r.build_kwargs()
    from workflow.i1io.left_layout import upright_kwargs
    up = C.fixed_build_kwargs(upright_kwargs({**kw, "instrument": "IO2"}))
    geom = instruments.geom_from_build_kwargs(up)
    w, h = papers.dimensions_mm("A4")
    from workflow.layout_engine import geometry
    lay = geometry.compute(geom, w, h, res["count"])
    warn = C.check_sheet(geom, lay, w, h, C.marked_of(up), landscape=True)
    said = [x for x in warn if "set as your printer's unprinted edge" in x]
    assert said
    if box:
        assert any("“" + box + "”" in x for x in said), said
    assert not any("choose Corner brackets" in x for x in said)
    json.dumps(said)


def test_the_message_is_a_part_of_the_catalogued_check():
    from workflow import measurement_messages as mm
    assert mm._I1IO_BRACKET_NEAR_PRINTER_EDGE in mm.M_I1IO_SHEET_CHECK_PARTS.body
    assert "\u2014" not in mm._I1IO_BRACKET_NEAR_PRINTER_EDGE
    for kept in ("_I1IO_BRACKET_IN_PRINTER_EDGE", "_I1IO_CHOSEN_BRACKET_IN_PRINTER_EDGE",
                 "_I1IO_HEX_BRACKET_IN_PRINTER_EDGE"):
        assert getattr(mm, kept) in mm.M_I1IO_SHEET_CHECK_PARTS.body


@pytest.mark.parametrize("fields", [dict(margin_top=3.0), dict(margin_bottom=3.0),
                                    dict(margin_top=4.0, margin_bottom=4.0)])
def test_an_older_save_is_refused_as_4390_refused_it(fields, tmp_path):
    """Rule 1 (and 0): the 4.3.90 refusal, with brackets chosen not advising to choose
    them (the 4.3.86 test, finding 9)."""
    import _i1io_oracle as O
    from core.i18n import tr
    from workflow import measurement_messages as mm
    r = replace(_recipe(**fields), i1io_rules=1)
    assert r.i1io_crosses is not False
    res = O.build(r, tmp_path / "c")
    want = tr(mm._I1IO_CHOSEN_BRACKET_IN_PRINTER_EDGE).format(page=1, mm="5")
    assert res["error"] == "I1ioSheetRefused: " + want
    assert "choose Corner brackets" not in res["error"]
