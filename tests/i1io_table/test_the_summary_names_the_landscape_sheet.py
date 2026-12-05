"""The Create Chart summary line names the orientation a chart really has (review of 4.3.93).

An i1iO table chart is a landscape chart since 4.3.86 (the sheet as it lies on the table), but
its paper code stays upright ("A4") for its files and printing. The Manual summary line read that
code with `papers.friendly_label` and said "A4 portrait". It now says "A4 landscape", the way the
paper list names the sheet (`workflow.i1io.chart.i1io_paper_label`); every other instrument's
line is what it was.
"""
from __future__ import annotations

import pytest


def _line(**kw):
    from ui.tabs.tab_chart import TabChart
    from workflow.layout_engine.presets import LayoutRecipe
    return TabChart._engine_info_line_from_recipe(
        LayoutRecipe(patch_w_mm=10.0, patch_h_mm=8.0, layout_mode="patch_first", **kw))


@pytest.mark.parametrize("paper, words", [
    ("A4", "A4 landscape"),
    ("Letter", "Letter landscape"),
    ("148x210", "A5 landscape"),
    ("300x200", "300 × 200 mm landscape"),
])
def test_an_i1io_chart_is_summarised_as_the_landscape_sheet_it_is(paper, words):
    line = _line(instrument="IO2", paper=paper, i1io_limits=2)
    assert f" · {words} · " in line, line
    assert "portrait" not in line.lower(), line


def test_a_larger_sheet_is_named_as_the_paper_list_names_it(monkeypatch):
    """A3 is landscape when the table reaches over it, and cut into pieces when it does not
    (`workflow.i1io.pieces.plan_for`, which depends on the table's reach): either way the
    line follows the paper list's own label and never says portrait."""
    from workflow.i1io import pieces
    line = _line(instrument="IO2", paper="A3", i1io_limits=2)
    assert "portrait" not in line.lower(), line
    monkeypatch.setattr(pieces, "plan_for", lambda wh: None)
    assert " · A3 landscape · " in _line(instrument="IO2", paper="A3", i1io_limits=2)
    monkeypatch.setattr(pieces, "plan_for", lambda wh: type("P", (), {"count": 2})())
    line = _line(instrument="IO2", paper="A3", i1io_limits=2)
    assert " · A3, 2 pieces · " in line, line


@pytest.mark.parametrize("instr", ["i1", "p3", "CM", "SS"])
def test_every_other_instrument_reads_as_before(instr):
    from workflow.layout_engine import papers
    line = _line(instrument=instr, paper="A4")
    assert f" · {papers.friendly_label('A4')} · " in line, line
    assert papers.friendly_label("A4") == "A4 portrait"
    assert f" · {papers.friendly_label('A4R')} · " in _line(instrument=instr, paper="A4R")


def test_the_i1io_paper_code_really_is_upright():
    """What made the old line wrong: the i1iO's paper code is the upright one, so the
    orientation has to come from the i1iO's own label and not from the code."""
    from workflow.i1io.chart import i1io_paper_label, paper_label_code
    assert paper_label_code("A4") == "A4R"
    assert i1io_paper_label("A4").endswith("Landscape")
