"""No shipped chart may accuse itself of breaking its own margins (#167).

Every built-in preset that carries a layout recipe declares four margins and
asks the ChromIQ engine to lay the chart out inside them. Two things must hold
and neither had a test:

1. **The engine must actually hold the box.** `geometry.realized_margins_mm` is
   the layout's own answer, before any raster exists.
2. **The margin inspector must not report a violation for a chart the engine
   laid out correctly.** It reads the patch rectangles, which are rounded to
   whole device pixels, so it sees a value up to one pixel short of the truth.

(2) was false for **45 of the 119** recipe-carrying built-ins: every ColorMunki
chart on the right edge (23.945 vs 24.0) and every i1Pro 3 Plus one on the left
(27.94 vs 28.0). Both families declare `dpi: 200`, where one pixel is 0.127 mm
and the fixed 0.05 mm display allowance from #85 no longer covers the rounding.
The user's first act with a factory preset was a red error about the factory
preset. Nothing was wrong with the chart, the recipe or the engine.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from workflow.layout_engine import geometry, instruments, papers
from workflow.layout_engine.presets import LayoutRecipe
from workflow.margin_inspector import (MarginReport, check_violations,
                                       measure_from_engine)


def _builtin_presets_with_recipes():
    """(slug, preset) for every built-in chart preset that carries a recipe.

    Discovered from the module rather than a hand-kept list, so a new family
    is covered the day it is added.
    """
    import ui.tabs.tab_chart as tc
    seen: dict = {}
    for name in dir(tc):
        val = getattr(tc, name)
        if isinstance(val, list) and val and isinstance(val[0], tc._Ti1Preset):
            for p in val:
                # an i1iO chart is laid out by its own pipeline (workflow.i1io),
                # which this file's generic geometry does not know; its three
                # built-ins are built for real and judged by the app's own check
                # in tests/test_i1io_builtins_say_nothing.py
                if p.layout_recipe and p.instrument != "IO2":
                    seen.setdefault(p.slug, p)
    return sorted(seen.items())


_LAID_OUT: dict = {}


def _laid_out(preset):
    """(geom, layout, paper_w, paper_h, dpi) for one preset's recipe.

    Cached: resolving an area-first recipe binary-searches the patch width over
    40 real layouts, which is ~0.27 s per chart and the whole cost of this file.
    """
    if preset.slug in _LAID_OUT:
        return _LAID_OUT[preset.slug]
    rec_d = preset.layout_recipe
    rec = LayoutRecipe.from_dict(rec_d)
    kw = {**rec.build_kwargs(), "area_target_count": preset.patches}
    geom = instruments.geom_from_build_kwargs(kw)
    w_mm, h_mm = papers.dimensions_mm(rec_d.get("paper", "A4"))
    layout = geometry.compute(geom, w_mm, h_mm, preset.patches)
    _LAID_OUT[preset.slug] = (geom, layout, w_mm, h_mm,
                              int(rec_d.get("dpi") or 300))
    return _LAID_OUT[preset.slug]


def _own_thresholds(preset):
    """The chart's own declared minimums, as `_chart_own_margins` builds them."""
    rec_d = preset.layout_recipe
    if rec_d.get("use_instrument_margins", True):
        return None
    return {"L": float(rec_d.get("margin_left", 0.0)),
            "R": float(rec_d.get("margin_right", 0.0)),
            "T": float(rec_d.get("margin_top", 0.0)),
            "B": float(rec_d.get("margin_bottom", 0.0))}


def _inspector_report(preset):
    """What `margin_inspector.measure_from_engine` reports for page 0.

    IT CALLS THAT FUNCTION. It used to re-implement its three steps here, and
    the copy drifted: the shipped one asks `recipe_is_flat_top` which axis the
    hexagons point along, this one always took the vertical apex. On a turned
    honeycomb (`hex_flat_top`, the "Straight strips" tick of #159) the apexes
    point sideways, so the copy moved 1.82 mm off the top and bottom that the
    ink does have, and left 1.59 mm on the left and right that it does not.

    That is not an abstract divergence. Knut's six straight-strip CR30 presets
    were held out of a release for a day on the strength of it: this file
    reported the three A4 charts at Top 10.499 / Bottom 5.112 against their own
    declared 11.0 / 6.0 and called them self-accusing, while the app's margin
    panel, which calls the shipped function, showed Knut 12.3 and 6.9 with no
    warning on beta 7. The panel was right. The presets were always inside
    their box.

    Feeding the shipped function means building the sidecar it reads, which is
    what `chart_creator._embed_layout_geometry` writes: `strips.json` (the
    `patch_rects_px` output, the paper and the dpi) plus the engine marker and
    the recipe.
    """
    import json
    import tempfile

    geom, layout, w_mm, h_mm, dpi = _laid_out(preset)
    doc = {"layout": {
        "engine": "chromiq",
        "dpi": dpi,
        "paper_mm": [w_mm, h_mm],
        "patches": geometry.patch_rects_px(geom, w_mm, h_mm, layout, dpi),
        "recipe": preset.layout_recipe,
    }}
    with tempfile.TemporaryDirectory() as td:
        sc = Path(td) / f"{preset.slug}.channels.json"
        sc.write_text(json.dumps(doc), encoding="utf-8")
        out = measure_from_engine(sc, 0)
    assert out is not None, (
        f"{preset.slug}: measure_from_engine refused the engine's own geometry")
    return out[0]


def test_no_builtin_preset_breaks_its_own_declared_margins():
    """Both answers for every built-in chart, in one pass over the presets.

    ``analytic`` is the engine's own placement (no pixels). ``reported`` is what
    the margin inspector puts on screen. The first passed all along and is kept
    so a future failure can be told apart from a reporting artefact; the second
    failed for 45 of the 119 charts before #167.
    """
    analytic: list[str] = []
    reported: list[str] = []
    n = 0
    for slug, preset in _builtin_presets_with_recipes():
        thr = _own_thresholds(preset)
        if not thr:
            continue
        n += 1
        geom, layout, w_mm, h_mm, _dpi = _laid_out(preset)
        realised = dict(zip("LRTB", geometry.realized_margins_mm(
            geom, w_mm, h_mm, layout)))
        for edge, got in realised.items():
            if got < thr[edge] - 1e-6:
                analytic.append(f"{slug} {edge}: {got:.4f} < {thr[edge]}")
        for v in check_violations(_inspector_report(preset), thr):
            reported.append(
                f"{slug}: {v.edge} {v.measured_mm:.4f} < {v.threshold_mm}")
    assert n > 100, f"only {n} built-in recipes found — the discovery broke"
    assert not analytic, ("the engine laid a chart inside its own margin box:\n"
                          + "\n".join(analytic))
    assert not reported, (
        f"{len(reported)} built-in charts accuse themselves of breaking their "
        f"own margins:\n" + "\n".join(reported))


@pytest.mark.parametrize("dpi", [200, 300, 600])
def test_a_shortfall_larger_than_one_pixel_is_still_a_violation(dpi):
    """The tolerance is one device pixel, not an amnesty.

    Without this the fix for the two tests above could be "stop checking".
    """
    px = 25.4 / dpi
    base = dict(left_mm=10.0, top_mm=10.0, bottom_mm=10.0,
                strip_width_mm=None, page_w_mm=210.0, page_h_mm=297.0, dpi=dpi)
    thr = {"L": 10.0, "R": 24.0, "T": 10.0, "B": 10.0}

    within = MarginReport(right_mm=24.0 - 0.9 * px, **base)
    assert check_violations(within, thr) == [], "sub-pixel shortfall must pass"

    over = MarginReport(right_mm=24.0 - 1.5 * px, **base)
    assert [v.edge for v in check_violations(over, thr)] == ["Right"], \
        "a shortfall of more than one pixel must still be flagged"

    gross = MarginReport(right_mm=18.0, **base)
    assert [v.edge for v in check_violations(gross, thr)] == ["Right"]


def test_the_85_display_allowance_survives_an_unknown_dpi():
    """A report with no dpi keeps exactly the old behaviour (#85)."""
    base = dict(right_mm=30.0, top_mm=40.0, bottom_mm=20.0, strip_width_mm=None,
                page_w_mm=210.0, page_h_mm=297.0)
    assert check_violations(MarginReport(left_mm=5.997, **base), {"L": 6.0}) == []
    assert [v.edge for v in check_violations(
        MarginReport(left_mm=5.90, **base), {"L": 6.0})] == ["Left"]


def test_a_coarse_chart_is_judged_by_its_own_pixel_not_a_capped_one():
    """The tolerance follows the chart's OWN raster, and is not capped.

    It was capped once, at one pixel of 200 dpi, on the argument that a coarse
    chart should not buy itself a bigger allowance: `printtarg_dpi` is written
    from one place only — Create Chart Manual's "Save as defaults" — and read by
    Guided, which has no control for it, so a stray "Resolution: 72 dpi" saved
    there widened this safety check 4.2x.

    The cap was reverted the same day, because it accuses correct charts. With
    it in place the factory preset "A3Plus-616p-1page-Landscape-w10.0mm" — with
    nothing changed but Resolution 200 -> 180 — reported "Top margin 33.9 mm is
    below the 34 mm minimum set for this chart" against a layout that lands
    exactly on its box. Over the 119 built-ins: 2 false alarms at 180 dpi, 5 of
    9 sampled at 120, 5 of 9 at 72; zero at any dpi without the cap. That is
    #167's original symptom — the user's first act with a factory preset was a
    red error about the factory preset.

    A check cannot honestly claim more precision than the raster it reads. If a
    72 dpi chart hides a 0.30 mm shortfall, the fix is to stop rastering charts
    at 72 dpi, not to report a fault this measurement cannot see. See
    tests/test_a_coarse_chart_is_not_accused.py.
    """
    from workflow.margin_inspector import MarginReport, _tolerance_mm

    def rep(dpi):
        return MarginReport(6.0, 6.0, 6.0, 6.0, None, 210.0, 297.0, dpi=dpi)

    for dpi in (200, 180, 150, 120, 100, 72, 36):
        assert _tolerance_mm(rep(dpi)) == pytest.approx(25.4 / dpi), (
            f"a {dpi} dpi chart was judged more finely than its own pixel, "
            "which is how a correct chart comes to accuse itself")
    # A finer chart gets its own, smaller, pixel...
    assert _tolerance_mm(rep(300)) == pytest.approx(25.4 / 300.0)
    # ...until the #85 display floor takes over.
    assert _tolerance_mm(rep(600)) == pytest.approx(0.05)
