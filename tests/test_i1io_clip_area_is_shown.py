"""THE i1iO'S CLIP BORDER IS SHOWN IN THE PANEL (Knut, 2026-12-01, cause B).

With the i1iO chosen and its clip border on, Manual's "Clip area" read "—" and the
content Preview stayed empty: `_clip_band_active` had no branch for the i1iO. Under that,
a second layer: the panel worked the band out from its own values, which the i1iO's build
overrides (`workflow.i1io.chart.fixed_build_kwargs`: the band down the page's left edge,
its content from its own text distances).

Now "Clip area" is the band the i1iO's chart is printed with (the rectangle its build
lays the content into, `chart.py:899`), and the Preview draws the content; with the
border off it reads "—" as before, and every other instrument is answered as before.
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


def _band_on(panel, kind="notes"):
    panel.clip_enable.setCurrentIndex(panel.clip_enable.findData("on"))
    panel.clip_content_mode.setCurrentIndex(panel.clip_content_mode.findData(kind))


def _printed_area(recipe):
    """The rectangle the i1iO's own build puts the band's content in."""
    from workflow.i1io.chart import fixed_build_kwargs
    from workflow.layout_engine import geometry, instruments, papers
    geom = instruments.geom_from_build_kwargs(fixed_build_kwargs(recipe.build_kwargs()))
    w, h = papers.piece_mm_of(recipe)
    return geometry.clip_area_mm(geom, h, w)


@pytest.mark.parametrize("paper", ["A4", "Letter"])
@pytest.mark.parametrize("kind", ["notes", "text", "branding"])
def test_the_clip_area_and_its_preview_are_shown(panel, qapp, paper, kind):
    from core.i18n import tr
    _to(panel, "IO2")
    panel.paper.setCurrentIndex(panel.paper.findData(paper))
    _band_on(panel, kind)
    qapp.processEvents()
    panel._refresh_clip_preview()
    assert panel._clip_band_active()
    r = panel.get_recipe()
    assert r.i1io_clip_border is True
    area = _printed_area(r)
    assert area is not None
    _x, _y, h_mm, w_mm = area
    # the band along the TOP of the landscape sheet (the redesign, step 5): its
    # area is worked out on the upright page it is drawn on, and named as the
    # sheet shows it, the long side first
    assert w_mm > h_mm
    dpi = int(panel.dpi.value())
    assert panel.clip_dims_label.text() == tr(
        "{w:.0f} × {h:.0f} mm  ({wp} × {hp} px @ {dpi} dpi)").format(
        w=w_mm, h=h_mm, wp=round(w_mm * dpi / 25.4), hp=round(h_mm * dpi / 25.4),
        dpi=dpi)
    pm = panel.clip_preview.pixmap()
    assert pm is not None and not pm.isNull() and pm.width() > 50


@pytest.mark.parametrize("fields", [{}, {"text_edge_mm": 25.0, "text_edge_top_mm": 25.0},
                                    {"i1io_numbers_edge_mm": 3.0},
                                    {"clip_border_width_mm": 30.0}])
def test_the_band_is_the_one_the_i1io_builds_not_the_panels_own(panel, qapp, fields):
    """The second layer: the band comes from what the i1iO's build fixes, whatever the
    panel's own boxes hold (the i1iO's build replaces T and B with its band distances).
    `instruments.geom_from_build_kwargs` applies `fixed_build_kwargs` for the i1iO, and
    `_clip_band_build_kwargs` names it as the band's one source; applied twice it is the
    same (it is idempotent)."""
    from dataclasses import replace

    from workflow.i1io.chart import fixed_build_kwargs
    from workflow.layout_engine import geometry, instruments, papers
    _to(panel, "IO2")
    _band_on(panel)
    r = replace(panel.get_recipe(), **fields)
    kw = panel._clip_band_build_kwargs(r)
    assert kw == fixed_build_kwargs(r.build_kwargs())
    w, h = papers.piece_mm_of(r)
    assert geometry.clip_area_mm(instruments.geom_from_build_kwargs(kw), h, w) == \
        pytest.approx(_printed_area(r))


def test_the_band_off_reads_a_dash(panel, qapp):
    _to(panel, "IO2")
    panel.clip_enable.setCurrentIndex(panel.clip_enable.findData("off"))
    qapp.processEvents()
    panel._refresh_clip_preview()
    assert not panel._clip_band_active()
    assert panel.clip_dims_label.text() == "—"


def test_another_instrument_is_answered_as_before(panel, qapp):
    _to(panel, "SS")
    _band_on(panel)
    r = panel.get_recipe()
    from workflow.layout_engine import instruments
    assert panel._clip_band_build_kwargs(r) == r.build_kwargs()
    geom, _h, _w = panel._clip_geom_and_height()
    assert geom == instruments.geom_from_build_kwargs(r.build_kwargs())
