"""A CHART BEGUN ON 4.3.86 TO 4.3.88 KEEPS ITS PATCHES (the coordinator's ruling S1 on
the review of Knut's 4.3.88 round, 2026-12-03).

No rule version 2: those charts (rule 1) are laid out by today's rules when they are
generated again, so their strip letters and their clip border's content may stand
elsewhere (CHANGELOG). Their PATCHES may not move: loading such a save keeps its saved
margin numbers, ticked or not (Preferences are copied into the boxes only when a person
ticks the box, chooses the i1iO, another paper, or changes Preferences), and the chart
built from the loaded recipe has the strip positions 4.3.88 built.

`tests/data/i1io_rule1_4388_recipes.json` was made by the 4.3.88 panel (master
21d10245e) with an Instrument Limits row of 16/12/15/21: square, clip border, hexagons,
each unticked and ticked, with the strip positions 4.3.88 built from each
(`ChromIQ-work/2026-12-03_knut_4388/build/frozen/make_frozen.py`).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

DATA = json.loads((Path(__file__).parent / "data" / "i1io_rule1_4388_recipes.json")
                  .read_text(encoding="utf-8"))
ROW = {"T": 16.0, "R": 12.0, "B": 15.0, "L": 21.0}
OTHER_ROW = {"T": 9.0, "R": 9.0, "B": 9.0, "L": 9.0}


@pytest.fixture(autouse=True)
def i1io_on():
    from workflow.i1io import support
    before = support._latched
    support.set_enabled_for_this_process(True)
    try:
        yield
    finally:
        support._latched = before


def _panel(qapp, qtbot, row):
    from ui.dialogs.layout_options_panel import LayoutOptionsPanel
    p = LayoutOptionsPanel(with_selectors=True)
    qtbot.addWidget(p)
    p.set_threshold_lookup(lambda inst, paper: dict(row) if inst == "IO2" else None)
    p.show()
    qapp.processEvents()
    return p


def _positions(recipe, tmp_path):
    import _i1io_baseline as base
    from workflow.layout_engine import chart
    kw = {**recipe.build_kwargs(), "seed": 7, "chart_date": "2026-01-01", "dpi": 100}
    ti1 = base.write_ti1(tmp_path / "c.ti1", 400)
    chart.build_chart(ti1, tmp_path / "c", **kw)
    side = json.loads((tmp_path / "c.i1io.json").read_text(encoding="utf-8"))
    pos = [(s.get("x_mm"), s.get("y_mm")) for pg in side.get("pages", [])
           for s in pg.get("strips", [])]
    return hashlib.sha256(json.dumps(pos).encode()).hexdigest()


@pytest.mark.parametrize("name", sorted(DATA))
@pytest.mark.parametrize("row", [ROW, OTHER_ROW], ids=["same-row", "row-changed-since"])
def test_a_loaded_save_keeps_its_margins_and_its_patches(qapp, qtbot, tmp_path, name, row):
    from workflow.layout_engine.presets import LayoutRecipe
    case = DATA[name]
    saved = LayoutRecipe.from_dict(case["recipe"])
    p = _panel(qapp, qtbot, row)
    i = p.instr.findData("IO2")
    p.instr.setCurrentIndex(i)
    p.instr.activated.emit(i)
    p.set_recipe(saved)
    qapp.processEvents()
    r = p.get_recipe()
    assert [r.margin_top, r.margin_right, r.margin_bottom, r.margin_left] == \
        pytest.approx(case["margins"]), name
    assert bool(r.i1io_instr_margins) == bool(case["recipe"].get("i1io_instr_margins"))
    assert _positions(r, tmp_path) == case["strip_positions_sha256"], name


def test_a_persons_tick_copies_the_row(qapp, qtbot):
    from workflow.layout_engine.presets import LayoutRecipe
    p = _panel(qapp, qtbot, OTHER_ROW)
    i = p.instr.findData("IO2")
    p.instr.setCurrentIndex(i)
    p.instr.activated.emit(i)
    p.set_recipe(LayoutRecipe.from_dict(DATA["clip_tick"]["recipe"]))
    qapp.processEvents()
    assert p.get_recipe().margin_top == pytest.approx(22.6)        # as saved
    p.use_instr_margins.setChecked(False)
    p.use_instr_margins.setChecked(True)                           # a person's tick
    r = p.get_recipe()
    assert [r.margin_top, r.margin_right, r.margin_bottom, r.margin_left] == [9.0] * 4
