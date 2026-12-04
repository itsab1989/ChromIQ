"""F1 (2026-12-04, the first real i1iSis XL test): an A4 chart's ``.txf``
names the real A4 page when i1Profiler's own rule finds ChromIQ's grid on
it, and keeps the custom page (half a patch larger than the grid)
otherwise. The Start steps then say why i1Profiler shows a custom page."""
from __future__ import annotations

import pytest

from workflow.isis import chart as C
from workflow.isis import export as X


def _side(N, paper=(210, 297), **kw):
    kw = {"patch_w": 6, "patch_h": 6, C.MODEL_KEY: "xl", **kw}
    _o, g, s = C.layout_for(N, paper[0], paper[1], kw)
    return g, C.side_doc(s, paper=f"{paper[0]}x{paper[1]}", name="t",
                         title="t")


@pytest.mark.parametrize("N", [100, 957, 1008, 1500, 2500])
def test_an_a4_chart_names_the_real_a4_page(N):
    g, side = _side(N)
    d = X.design_for(side)
    assert d.paper_format == "2"
    assert (d.page_w, d.page_h) == X.A4_PAGE_MM
    assert X.i1profiler_grid(d, N) == (g.C, g.R, g.P)


def test_another_paper_keeps_the_custom_page():
    g, side = _side(957, paper=(215.9, 279.4))
    d = X.design_for(side)
    assert d.paper_format == "Custom"
    assert X.i1profiler_grid(d, 957) == (g.C, g.R, g.P)


def test_a4_falls_back_when_the_grid_would_differ():
    g, side = _side(957)
    side = dict(side, columns=g.C - 3)     # a grid A4 would not give
    d = X.design_for(side)
    assert d.paper_format == "Custom"


def test_a_pieces_sheet_is_never_a4():
    g, side = _side(957)
    side = dict(side, sheet={"any": 1})
    assert X.design_for(side).paper_format == "Custom"


def test_the_txf_and_order_file_say_the_format(tmp_path):
    from workflow.isis.export import write_txf
    g, side = _side(24)
    out = tmp_path / "t.txf"
    order = [(str(i + 1), f"A{i + 1}", {"R": 0.0, "G": 0.0, "B": 0.0})
             for i in range(24)]
    write_txf(tmp_path / "none.ti2", side, out, "t", order)
    text = out.read_text(encoding="utf-8")
    assert 'PaperFormat="2"' in text
    letter = _side(24, paper=(215.9, 279.4))[1]
    write_txf(tmp_path / "none.ti2", letter, out, "t", order)
    assert 'PaperFormat="Custom"' in out.read_text(encoding="utf-8")


def test_the_custom_page_note_is_in_the_start_steps_only_when_custom():
    from workflow import measurement_messages as M
    from ui.tabs.tab_measure import TabMeasure
    g, a4 = _side(957)
    assert "custom size" not in TabMeasure._isis_page_notes(a4, 1)
    g, letter = _side(957, paper=(215.9, 279.4))
    note = TabMeasure._isis_page_notes(letter, 1)
    d = X.design_for(letter)
    assert note == M.M_ISIS_CUSTOM_PAGE_NOTE.format(
        w=f"{d.page_w:.0f}", h=f"{d.page_h:.0f}")
    two = TabMeasure._isis_page_notes(letter, 2)
    assert two.startswith("This chart has 2 pages.")
    assert "—" not in M.M_ISIS_CUSTOM_PAGE_NOTE
