"""4.3.95: the i1iO's patch numbers on a ZIGZAG honeycomb no longer run together
(Basti's ruling of 2026-12-05, only for new charts).

On a zigzag honeycomb the numbers stand at the patch pitch along the row,
0.866 of the hexagon, while their automatic size was fitted to the hexagon's
other width: measured on the printed TIFF, 1.02 to 1.65 mm of paper between
two numbers against 0.38 to 0.76 mm between the two digits of one, so on the
preview "10 11 12 13" read as one row of digits. A chart begun from 4.3.95 on
carries `LayoutRecipe.i1io_number_fit` and its numbers keep the #93 rule
(`raster.INDICATOR_FIT_FRAC`) against the pitch they stand at; a save without
the marker builds byte for byte as in 4.3.94; the labels are print only, so
the .ti2 and the side file do not change with it.
(`~/Desktop/ChromIQ-work/2026-12-05_release_4394/COLNUM95.md`)
"""
from __future__ import annotations

from dataclasses import replace

import pytest


@pytest.fixture
def beta():
    from workflow.i1io import support
    before = support._latched
    support.set_enabled_for_this_process(True)
    yield
    support._latched = before


def _hex(paper="A4", ps=5.5, turned=False, fit=False):
    from workflow.layout_engine import presets
    return replace(presets.default_recipe("IO2", paper), i1io_hex=True,
                   i1io_hex_turned=turned, patch_w_mm=ps, patch_h_mm=ps,
                   i1io_number_fit=fit)


def _geom(recipe, dpi=200):
    from workflow.chart_creator import ChartParams
    from workflow.layout_engine import instruments
    import tests._i1io_frame_helpers as H
    kw = H.base._creator()._engine_kwargs(ChartParams(
        instrument="IO2", paper=recipe.paper, is_manual=True, tiff_dpi=dpi,
        layout_recipe=replace(recipe, dpi=dpi), target_name="P"))
    return instruments.geom_from_build_kwargs(kw), kw


def _numbers_mm(geom, kw, dpi=200):
    from workflow.layout_engine import raster
    return raster.effective_row_label_size_mm(
        geom, dpi, kw.get("indicator_font") or raster.DEFAULT_INDICATOR_FONT, 0.0)


def test_the_marker_is_written_only_for_an_i1io_chart_that_has_it():
    from workflow.layout_engine.presets import LayoutRecipe
    r = _hex(fit=True)
    d = r.to_dict()
    assert d["i1io_number_fit"] is True
    assert LayoutRecipe.from_dict(d).i1io_number_fit is True
    assert r.build_kwargs()["i1io_number_fit"] is True
    d.pop("i1io_number_fit")
    old = LayoutRecipe.from_dict(d)
    assert old.i1io_number_fit is False
    assert "i1io_number_fit" not in old.to_dict()
    assert "i1io_number_fit" not in old.build_kwargs()
    other = replace(r, instrument="i1")
    assert "i1io_number_fit" not in other.to_dict()


@pytest.mark.parametrize("paper", ["A4", "A3"])
@pytest.mark.parametrize("ps", [5.5, 6.0])
def test_zigzag_numbers_print_the_size_a_straight_chart_prints(beta, paper, ps):
    """With the marker a zigzag chart's numbers are fitted by the #93 rule to
    their own pitch, which makes them the size the Straight strip chart of the
    same patch prints; without it they are 4.3.94's. Straight: unchanged."""
    from workflow.layout_engine import raster
    zig_old, kw = _geom(_hex(paper, ps))
    zig_new, _ = _geom(_hex(paper, ps, fit=True))
    st_old, kws = _geom(_hex(paper, ps, turned=True))
    st_new, _ = _geom(_hex(paper, ps, turned=True, fit=True))
    assert zig_new.i1io_number_fit and not zig_old.i1io_number_fit
    old, new = _numbers_mm(zig_old, kw), _numbers_mm(zig_new, kw)
    straight = _numbers_mm(st_old, kws)
    assert new < old - 0.3
    assert new == pytest.approx(straight, abs=0.02)
    assert _numbers_mm(st_new, kws) == straight
    assert new >= raster.I1IO_NUMBER_MIN_MM
    # the #93 rule against the pitch the numbers stand at
    pitch = float(zig_new.plen) + float(zig_new.pspa)
    fitted = raster.effective_indicator_size_mm(replace(zig_new, pwid=pitch), 200,
                                                kw.get("indicator_font"), 0.0)
    assert new == pytest.approx(fitted)


def test_a_typed_size_is_left_as_typed(beta):
    from workflow.layout_engine import raster
    g, kw = _geom(_hex(fit=True))
    assert raster.effective_row_label_size_mm(g, 200, "JetBrains Mono", 3.5) == 3.5


def test_another_instruments_geometry_never_takes_the_marker(beta):
    from workflow.layout_engine import instruments
    g, kw = _geom(_hex(fit=True))
    kw = dict(kw, instrument="i1")
    assert instruments.geom_from_build_kwargs(kw).i1io_number_fit is False


def test_the_layout_does_not_move(beta):
    """Print only: the count and every patch's place are those without it."""
    from workflow.layout_engine import geometry, papers
    for ps in (5.5, 6.0):
        a, kw = _geom(_hex(ps=ps))
        b, _ = _geom(_hex(ps=ps, fit=True))
        w, h = papers.dimensions_mm(kw["paper"])
        assert replace(b, i1io_number_fit=False) == a
        na = geometry.patches_per_sheet(a, w, h)
        assert na == geometry.patches_per_sheet(b, w, h)


@pytest.mark.slow
def test_old_saves_build_byte_for_byte_and_new_ones_change_only_the_print(
        beta, tmp_path, monkeypatch):
    """A save without the marker builds byte for byte as the code without the
    fit; one with it has the same .ti2 and side file and new TIFF pixels."""
    import tests._i1io_frame_helpers as H
    from workflow.layout_engine import raster
    old = H.build_recipe(_hex(ps=6.0), tmp_path / "old", count=300)
    new = H.build_recipe(_hex(ps=6.0, fit=True), tmp_path / "new", count=300)
    monkeypatch.setattr(raster, "_turned_number_fit", lambda g, d, f, s: s)
    before = H.build_recipe(_hex(ps=6.0, fit=True), tmp_path / "before",
                            count=300)
    tifs = sorted(p.name for p in old.glob("chart*.tif"))
    assert tifs
    for t in tifs:
        assert (old / t).read_bytes() == (before / t).read_bytes()
        assert (new / t).read_bytes() != (old / t).read_bytes()
    H.assert_same_geometry(old, new)
    H.assert_same_geometry(old, before)


def test_knuts_built_in_i1io_presets_carry_the_marker():
    """Basti, 2026-12-05: Knut's three built-in i1iO hexagon presets take the
    new numbers (their certificates were remade for it, COLNUM95.md)."""
    from ui.tabs.tab_chart import I1IO_PRESETS
    from workflow.layout_engine.presets import LayoutRecipe
    assert len(I1IO_PRESETS) == 3
    for p in I1IO_PRESETS:
        assert p.layout_recipe.get("i1io_number_fit") is True
        r = LayoutRecipe.from_dict(dict(p.layout_recipe))
        assert r.i1io_number_fit is True and r.build_kwargs()["i1io_number_fit"] is True


def test_a_new_i1io_chart_carries_the_marker(qapp, qtbot, beta):
    from ui.dialogs.layout_options_panel import LayoutOptionsPanel
    from core.settings import thresholds_for_combo
    from workflow.layout_engine import papers, presets
    p = LayoutOptionsPanel(with_selectors=True)
    qtbot.addWidget(p)
    w, h = papers.dimensions_mm("A4")
    p.set_threshold_lookup(lambda inst, _p: thresholds_for_combo({}, inst, w, h))
    p.instr.setCurrentIndex(p.instr.findData("IO2"))
    qapp.processEvents()
    r = p.get_recipe()
    assert r.i1io_number_fit is True and r.to_dict()["i1io_number_fit"] is True
    # an old save loaded keeps its numbers (no marker), and so does its re-save
    d = r.to_dict()
    d.pop("i1io_number_fit")
    p.set_recipe(presets.LayoutRecipe.from_dict(d))
    qapp.processEvents()
    assert p.get_recipe().i1io_number_fit is False


# ---- review of 2026-12-05: any shape where the numbers are tight (Basti) ---------------

def _rect(h=None, w=None, fit=False):
    """An i1iO rectangular chart of patch_h_mm *h* x patch_w_mm *w*; no
    sizes = the default (8 x 10)."""
    from workflow.layout_engine import presets
    r = replace(presets.default_recipe("IO2", "A4"), i1io_hex=False,
                i1io_number_fit=fit)
    if h is not None:
        r = replace(r, patch_w_mm=w, patch_h_mm=h)
    return r


def test_a_rectangular_chart_with_short_patches_along_the_row_is_fitted(beta):
    """8 mm across, 6 mm along: with the marker its numbers are fitted to
    their pitch (4.96 -> 4.35 mm); without it they are as in 4.3.94."""
    from workflow.layout_engine import raster
    g_old, kw = _geom(_rect(6.0, 8.0))
    g_new, _ = _geom(_rect(6.0, 8.0, fit=True))
    old, new = _numbers_mm(g_old, kw), _numbers_mm(g_new, kw)
    assert new < old - 0.3
    pitch = float(g_new.plen) + float(g_new.pspa)
    assert new == pytest.approx(raster.effective_indicator_size_mm(
        replace(g_new, pwid=pitch), 200, kw.get("indicator_font"), 0.0))


def test_charts_with_room_print_their_numbers_as_before(beta):
    for make in (lambda fit: _rect(fit=fit),
                 lambda fit: _hex(turned=True, fit=fit),
                 lambda fit: _hex(ps=6.0, turned=True, fit=fit)):
        g_old, kw = _geom(make(False))
        g_new, _ = _geom(make(True))
        assert g_new.i1io_number_fit is True
        assert _numbers_mm(g_new, kw) == _numbers_mm(g_old, kw)


@pytest.mark.slow
@pytest.mark.parametrize("which", ["rect_default", "straight_hex"])
def test_default_rectangular_and_straight_charts_build_byte_for_byte(
        beta, tmp_path, which):
    import tests._i1io_frame_helpers as H
    make = ((lambda fit: _rect(fit=fit)) if which == "rect_default"
            else (lambda fit: _hex(ps=6.0, turned=True, fit=fit)))
    old = H.build_recipe(make(False), tmp_path / "old", count=300)
    new = H.build_recipe(make(True), tmp_path / "new", count=300)
    tifs = sorted(p.name for p in old.glob("chart*.tif"))
    assert tifs
    for t in tifs:
        assert (old / t).read_bytes() == (new / t).read_bytes()
    H.assert_same_geometry(old, new)


def test_use_the_current_layout_gives_an_old_save_the_marker(qapp, qtbot, beta):
    """"Use the current layout" makes an old save a chart of today's rules,
    so it takes the marker too; before Generate the tab files the old value
    (`_i1io_number_fit_before`), as it does the page number."""
    from ui.dialogs.layout_options_panel import LayoutOptionsPanel
    p = LayoutOptionsPanel(with_selectors=True)
    qtbot.addWidget(p)
    p.resize(520, 900)
    p.show()
    i = p.instr.findData("IO2")
    p.instr.setCurrentIndex(i)
    p.instr.activated.emit(i)
    qapp.processEvents()
    old = replace(p.get_recipe(), i1io_rules=0, i1io_page_number=False,
                  i1io_number_fit=False)
    p.set_recipe(old)
    qapp.processEvents()
    assert p.get_recipe().i1io_number_fit is False
    p._i1io_old_button.click()
    qapp.processEvents()
    r = p.get_recipe()
    assert r.i1io_number_fit is True and r.to_dict()["i1io_number_fit"] is True
    assert p._i1io_number_fit_before is False
