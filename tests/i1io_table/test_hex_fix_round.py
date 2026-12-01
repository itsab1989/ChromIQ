"""Item 80d, the fix round of the code review (2026-11-30): what a person sees around a chart of
hexagonal patches.

* S-2: the preset summary says what is PRINTED for an i1iO honeycomb (6.35 x 5.5 mm on a 4.76 mm
  pitch at 5.5 mm, straight strips), not the CR30 reading of the typed boxes;
* S-3: square table chart, hexagonal, square again: the person's own tick of "Patch-by-patch
  mode" comes back as it was (and the same for a CR30 chart between two table charts);
* S-4: the controls a honeycomb does not read are greyed with their reason while Hexagonal is
  chosen and come back unchanged with Square (value, state, tooltip); the recipe is unchanged;
* N-2: back to Square, the aiming crosses come back as they were;
* N-3: Guided never builds a honeycomb, whatever Manual's recipe holds;
* N-4: a stem with a dot in its name finds its side file;
* the greyed reason of the CR30's turn says where an i1iO's honeycomb is set.
"""
from __future__ import annotations

import json

import pytest

from tests.i1io_table.test_window_in_the_measure_tab import beta, tab, table_run  # noqa: F401


@pytest.fixture(autouse=True)
def i1io_on():
    from workflow.i1io import support
    before = support._latched
    support.set_enabled_for_this_process(True)
    try:
        yield
    finally:
        support._latched = before


# ---- S-2: the preset summary -----------------------------------------------------------------

@pytest.mark.parametrize("turned,want", [
    (True, "patch 6.35×5.5 mm, column pitch 4.76 mm"),
    (False, "patch 5.5×6.35 mm, row pitch 4.76 mm")])
def test_the_summary_says_what_is_printed(turned, want):
    from ui.tabs.tab_chart import TabChart
    from workflow.layout_engine.presets import LayoutRecipe
    # (an i1iO chart is laid out patch first: Manual's panel saves it so)
    r = LayoutRecipe(instrument="IO2", patch_w_mm=5.5, patch_h_mm=5.5, i1io_hex=True,
                     i1io_hex_turned=turned, i1io_limits=2, layout_mode="patch_first")
    line = TabChart._engine_info_line_from_recipe(r)
    assert want in line, line
    assert "7.33" not in line
    # unequal boxes: one hexagon of the larger size
    r.patch_w_mm, r.patch_h_mm = 6.0, 8.0
    line = TabChart._engine_info_line_from_recipe(r)
    assert ("patch 9.24×8 mm, column pitch 6.93 mm" if turned
            else "patch 8×9.24 mm, row pitch 6.93 mm") in line, line
    # a square i1iO recipe is described as before
    sq = LayoutRecipe(instrument="IO2", patch_w_mm=5.5, patch_h_mm=5.5, i1io_limits=2,
                      layout_mode="patch_first")
    assert "patch 5.5×5.5 mm" in TabChart._engine_info_line_from_recipe(sq)


# ---- S-4, N-2, the reason text: the layout panel ----------------------------------------------

@pytest.fixture
def panel(qapp, qtbot):
    from ui.dialogs.layout_options_panel import LayoutOptionsPanel
    p = LayoutOptionsPanel(with_selectors=True)
    qtbot.addWidget(p)
    p.instr.setCurrentIndex(p.instr.findData("IO2"))
    p.instr.activated.emit(p.instr.currentIndex())
    return p


def _pick(panel, shape):
    i = panel.i1io_shape.findData(shape)
    panel.i1io_shape.setCurrentIndex(i)
    panel.i1io_shape.activated.emit(i)


def _state(panel):
    return {id(w): (w.isEnabled(), w.toolTip()) for w in panel._i1io_hex_idle_widgets()}


def test_what_a_honeycomb_does_not_read_is_greyed_and_comes_back(panel):
    from ui.dialogs.layout_options_panel import i1io_hex_idle_reason
    panel.spacer_mode.setCurrentIndex(panel.spacer_mode.findData("bw"))
    panel.spacer_width.setValue(1.5)
    panel.strip_gap.setValue(0.7)
    panel.inter_patch.setValue(0.4)
    panel.edge_spacers_cb.setChecked(True)
    before_state = _state(panel)
    before = panel.get_recipe().to_dict()
    _pick(panel, "hex")
    why = i1io_hex_idle_reason()
    for name in panel._I1IO_HEX_IDLE:
        w = getattr(panel, name)
        assert not w.isEnabled() and w.toolTip() == why, name
    # nothing is written under them: the values are the person's still
    r = panel.get_recipe()
    assert (r.spacer_mode, r.spacer_width_mm, r.strip_gap_mm, r.inter_patch_mm,
            r.edge_spacers) == ("bw", 1.5, 0.7, 0.4, True)
    _pick(panel, "square")
    assert _state(panel) == before_state
    after = panel.get_recipe().to_dict()
    assert after == before


def test_hexagons_grey_the_aiming_marks_on_brackets_and_square_gives_the_choice_back(panel):
    """1 Dec 2026: a honeycomb is always aimed at its brackets: "Aiming marks" shows Corner
    brackets, greyed with the reason; the person's square choice is kept and comes back."""
    from ui.i1io_aim_marks import hex_reason
    cb = panel.i1io_marks_box
    assert cb.isChecked() and cb.currentData() is True
    _pick(panel, "hex")
    assert cb.is_hex() and not cb.isEnabled() and cb.currentData() is True
    assert cb.toolTip() == hex_reason()
    assert cb.isChecked()                      # the stored choice is the person's
    _pick(panel, "square")
    assert cb.isEnabled() and cb.isChecked() and cb.currentData() is True
    # "No aiming marks" chosen by the person before: shown as brackets on hexagons, kept
    cb.setChecked(False)
    _pick(panel, "hex")
    assert cb.currentData() is True and not cb.isChecked()
    assert panel.get_recipe().i1io_crosses is False
    _pick(panel, "square")
    assert not cb.isChecked() and cb.currentData() is False and cb.isEnabled()


def test_the_turns_greyed_reason_says_where_an_i1io_honeycomb_is_set():
    from ui.dialogs.layout_options_panel import i1io_greyed_why
    text = i1io_greyed_why()["hex"]
    assert "never a honeycomb" not in text and "Patch shape" in text


# ---- N-3: Guided never builds a honeycomb ------------------------------------------------------

@pytest.fixture
def chart_tab(qapp, tmp_path):
    from PyQt6.QtCore import QSettings
    from core.argyll_runner import ArgyllRunner
    from core.file_manager import FileManager
    from core.settings import AppSettings
    from ui.tabs.tab_chart import TabChart
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "app.ini"), QSettings.Format.IniFormat)
    s.set("custom_output_path", str(tmp_path / "out"))
    t = TabChart(ArgyllRunner(s), FileManager(s), s)
    yield t
    t.deleteLater()


def test_guided_never_builds_a_honeycomb(chart_tab):
    from workflow.i1io import chart as C
    from workflow.layout_engine.presets import LayoutRecipe
    t = chart_tab
    # Manual holds a honeycomb
    t._init_manual_layout_panel()
    t._manual_layout_panel.set_recipe(LayoutRecipe(instrument="IO2", i1io_hex=True,
                                                   i1io_limits=2))
    assert t._manual_layout_panel.get_recipe().i1io_hex is True
    # ...Guided builds the i1iO chart without it
    t._instr_combo.setCurrentIndex(t._instr_combo.findData("IO2"))
    p = t._collect_guided()
    kw = t._creator._engine_build_kwargs(p)
    assert C.HEX_KEY not in kw and not kw.get("hflag")
    f = C.fixed_build_kwargs(kw)
    assert f["hflag"] is False and f["hex_flat_top"] is False
    rec = getattr(p, "layout_recipe", None)
    assert rec is None or getattr(rec, "i1io_hex", False) is False


# ---- N-4: a stem with a dot ---------------------------------------------------------------------

def test_a_stem_with_a_dot_finds_its_side_file(tmp_path):
    from workflow.hex_support import chart_is_flat_top, chart_is_hexagonal, i1io_side_shape
    stem = tmp_path / "Hex-TC9.18-extended"
    (tmp_path / "Hex-TC9.18-extended.i1io.json").write_text(
        json.dumps({"patch_shape": "hexagon", "hex_turned": True}), encoding="utf-8")
    for p in (stem, tmp_path / "Hex-TC9.18-extended.ti2"):
        assert i1io_side_shape(p) == (True, True), p
        assert chart_is_hexagonal(p) and chart_is_flat_top(p)


# ---- S-3: the Measure tab gives the person's table tick back ----------------------------------

def _hex_side(tmp_path):
    from tests.test_i1io_aiming_marks import _build
    _build(tmp_path, 300, i1io_crosses=False, patch_w=8.0, patch_h=8.0, i1io_limits=2,
           i1io_hex=True)
    return json.loads(next(tmp_path.glob("*.i1io.json")).read_text(encoding="utf-8"))


def test_square_hex_square_keeps_the_persons_table_tick(tab, beta, tmp_path):
    square, _ = table_run(tmp_path / "square")
    hexa, _ = table_run(tmp_path / "hex", sheet=_hex_side(tmp_path / "hexchart"))
    tab.set_ti1_path(square.artefact(".ti1"))
    for cb in (tab._m_pbp_cb, tab._pbp_cb):
        assert cb.isEnabled()
        cb.setChecked(False)                    # the person reads strips
    tab.set_ti1_path(hexa.artefact(".ti1"))
    assert tab._m_pbp_cb.isChecked() and not tab._m_pbp_cb.isEnabled()
    tab.set_ti1_path(square.artefact(".ti1"))
    for cb in (tab._m_pbp_cb, tab._pbp_cb):
        assert cb.isEnabled() and not cb.isChecked(), "the strip choice was lost"
    # and the person's TICKED choice comes back ticked
    tab._m_pbp_cb.setChecked(True)
    tab._pbp_cb.setChecked(True)
    tab.set_ti1_path(hexa.artefact(".ti1"))
    tab.set_ti1_path(square.artefact(".ti1"))
    assert tab._m_pbp_cb.isChecked() and tab._m_pbp_cb.isEnabled()


def test_a_cr30_chart_between_two_table_charts_keeps_the_persons_tick(tab, beta, tmp_path,
                                                                      monkeypatch):
    """The CR30 lock has the same pattern (review S-3): table chart (strips chosen), a CR30
    chart (locked, ticked), the table chart again: the strip choice is back. A chart that
    stays CR30 keeps its lock exactly as before."""
    run, _ = table_run(tmp_path / "t")
    tab.set_ti1_path(run.artefact(".ti1"))
    tab._m_pbp_cb.setChecked(False)
    tab._pbp_cb.setChecked(False)
    state = {"cr30": True}
    monkeypatch.setattr(type(tab), "_chart_is_cr30", lambda self: state["cr30"])
    tab._apply_cr30_pbp_lock()
    tab._apply_cr30_pbp_lock()                      # still a CR30: the lock as it was
    assert tab._m_pbp_cb.isChecked() and not tab._m_pbp_cb.isEnabled()
    state["cr30"] = False
    tab._apply_cr30_pbp_lock()
    assert tab._m_pbp_cb.isEnabled() and not tab._m_pbp_cb.isChecked()


def test_a_table_chart_after_a_table_chart_keeps_the_tick_as_before(tab, beta, tmp_path):
    a, _ = table_run(tmp_path / "a")
    b, _ = table_run(tmp_path / "b")
    tab.set_ti1_path(a.artefact(".ti1"))
    tab._m_pbp_cb.setChecked(False)
    tab._pbp_cb.setChecked(False)
    tab.set_ti1_path(b.artefact(".ti1"))
    assert not tab._m_pbp_cb.isChecked() and tab._m_pbp_cb.isEnabled()
