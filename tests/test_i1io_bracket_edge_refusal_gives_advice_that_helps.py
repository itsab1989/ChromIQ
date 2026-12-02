"""THE REFUSAL OF CORNER BRACKETS IN THE PRINTER'S EDGE GIVES ADVICE THAT HELPS (the 4.3.86
on-screen test, 2026-12-02, finding 9).

With "Corner brackets" chosen under "Aiming marks", a margin so small that the brackets
would lie in the printer's edge was refused, and the refusal advised to "choose Corner
brackets under Aiming marks", which was already chosen. With brackets chosen every page has
them, so the refusal now says where they stand and what moves them in
(`_I1IO_CHOSEN_BRACKET_IN_PRINTER_EDGE`); the old advice stays for a chart without aiming
marks whose pages get brackets, where choosing Corner brackets does help.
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
                i1io_numbers_edge_mm=None, i1io_rules=1)
    return replace(r, **fields)


@pytest.mark.parametrize("fields", [dict(margin_top=3.0), dict(margin_bottom=3.0),
                                    dict(margin_top=4.0, margin_bottom=4.0)])
def test_with_brackets_chosen_the_refusal_does_not_advise_choosing_them(fields, tmp_path):
    import _i1io_oracle as O
    from core.i18n import tr
    from workflow import measurement_messages as mm
    r = _recipe(**fields)
    assert r.i1io_crosses is not False          # Corner brackets, the default
    res = O.build(r, tmp_path / "c")
    want = tr(mm._I1IO_CHOSEN_BRACKET_IN_PRINTER_EDGE).format(page=1, mm="5")
    assert res["error"] == "I1ioSheetRefused: " + want
    assert "choose Corner brackets" not in res["error"]
    assert "margins larger" in res["error"]


def test_the_chosen_message_is_a_part_of_the_catalogued_check():
    from workflow import measurement_messages as mm
    assert mm._I1IO_CHOSEN_BRACKET_IN_PRINTER_EDGE in mm.M_I1IO_SHEET_CHECK_PARTS.body
    assert "—" not in mm._I1IO_CHOSEN_BRACKET_IN_PRINTER_EDGE
