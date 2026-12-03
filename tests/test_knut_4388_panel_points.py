"""KNUT'S CHECK OF 4.3.88 (2026-12-03), the panel points.

* point 2: the clip-border content Preview of an i1iO chart is a shrunk view of the
  band, never a few giant letters (the band's size was rendered swapped, then stood on
  end and fitted to the panel's width, about forty times too large);
* point 6: "Line thickness" and "Line distance" carry their unit, and the letters'
  alignment reads "Centred", the app's British spelling, in Create Chart and Preferences;
* point 12: "T", "B" and "Sides" offer the same range on the i1iO as on every chart (0 is
  "not used, 4.0 mm"), where T alone stopped at 1.0 mm; an old save still builds its
  patch numbers at least 1 mm in.
"""
from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def i1io_on():
    from workflow.i1io import support
    before = support._latched
    support.set_enabled_for_this_process(True)
    try:
        yield
    finally:
        support._latched = before


@pytest.fixture
def panel(qapp, qtbot):
    from ui.dialogs.layout_options_panel import LayoutOptionsPanel
    p = LayoutOptionsPanel(with_selectors=True)
    qtbot.addWidget(p)
    p.resize(520, 900)
    p.show()
    return p


def _to(panel, code):
    panel.instr.setCurrentIndex(panel.instr.findData(code))


@pytest.mark.parametrize("kind", ["notes", "text", "branding"])
def test_the_i1io_clip_preview_is_a_shrunk_band_lying_along(panel, qapp, kind):
    _to(panel, "IO2")
    panel.clip_enable.setCurrentIndex(panel.clip_enable.findData("on"))
    panel.clip_content_mode.setCurrentIndex(panel.clip_content_mode.findData(kind))
    qapp.processEvents()
    panel._refresh_clip_preview()
    pm = panel.clip_preview.pixmap()
    assert pm is not None and not pm.isNull()
    dpr = pm.devicePixelRatio() or 1.0
    w, h = pm.width() / dpr, pm.height() / dpr
    # the band lies along: wider than tall, inside the panel's 360 px budget,
    # and only a few tens of pixels tall (it was 4344)
    assert w > h
    assert w <= 361
    assert h < 120
    assert panel.clip_preview.height() < 130


def test_a_left_band_of_another_instrument_is_drawn_as_before(panel, qapp):
    """The i1Pro's band down the left edge: the same lying-down picture."""
    _to(panel, "i1")
    panel.clip_enable.setCurrentIndex(panel.clip_enable.findData("on"))
    panel.clip_content_mode.setCurrentIndex(panel.clip_content_mode.findData("notes"))
    qapp.processEvents()
    panel._refresh_clip_preview()
    pm = panel.clip_preview.pixmap()
    assert pm is not None and not pm.isNull()
    assert pm.width() > pm.height()


def test_the_underline_boxes_show_their_unit(panel):
    for box in (panel.underline_thickness, panel.underline_gap):
        assert box.suffix() == " mm"
        assert box.text().endswith(" mm")


def test_the_alignment_reads_centred(panel):
    assert panel.ind_align_center.text() == "Centred"
    from pathlib import Path
    src = Path(__file__).resolve().parents[1] / "ui" / "dialogs" / "settings_dialog.py"
    assert 'tr("Centered")' not in src.read_text(encoding="utf-8")
    assert 'tr("Centred")' in src.read_text(encoding="utf-8")


@pytest.mark.parametrize("code", ["IO2", "i1"])
def test_t_b_and_sides_have_one_minimum(panel, qapp, code):
    _to(panel, code)
    qapp.processEvents()
    mins = {panel.text_edge_top.minimum(), panel.text_edge.minimum(),
            panel.text_edge_clip.minimum()}
    assert mins == {0.0}
    panel.text_edge_top.setValue(0.5)
    assert panel.text_edge_top.value() == 0.5


def test_t_as_typed_on_a_new_chart_and_from_1_mm_on_an_old_save():
    from workflow.i1io import chart as C
    assert C.numbers_edge_of({C.NUMBERS_EDGE_KEY: 0.5, "i1io_rules": 1}) == 0.5
    assert C.numbers_edge_of({C.NUMBERS_EDGE_KEY: 0.5, "i1io_rules": 0}) == 1.0
    assert C.numbers_edge_of({C.NUMBERS_EDGE_KEY: 0.5}) == 1.0


def test_a_typed_0_is_4_mm_on_a_new_chart_and_as_it_was_on_an_old_save():
    from workflow.i1io import left_layout as L
    assert L._control({"text_edge_top": 0.0, "i1io_rules": 1}, L.TOP) == 4.0
    assert L._control({"text_edge_top": 0.5, "i1io_rules": 1}, L.TOP) == 0.5
    assert L._control({"text_edge_top": 0.0, "i1io_rules": 0}, L.TOP) == 0.0
