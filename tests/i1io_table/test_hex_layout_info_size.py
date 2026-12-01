"""ITEM 80d, the i1iO honeycomb: the "Chart layout information" panel reports the hexagon that is
PRINTED, as the Create Chart summary does (6.35 x 5.5 mm on a 4.76 mm column pitch for a 5.5 mm
straight-strip honeycomb).

Seen in a proof picture: the summary said "patch 6.35×5.5 mm, column pitch 4.76 mm" and the panel
"6.43×5.5" and "4.83". The panel took the FIRST SLOT in whole pixels (B8-1571, so the estimate
matches the on-screen column), and on a honeycomb that slot is a column pitch whose pixel width
alternates (56 / 57 px at 300 dpi): 57 px = 4.83 mm, and 4/3 of that 6.43. The renderer draws every
hexagon vertex from its exact position, so the printed chart is the nominal 6.35 / 4.76 (each
column within one pixel). Square i1iO charts, and every other instrument, keep the pixel rule.
"""
from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from tests.i1io_table.test_hex_patches import _build_chart, _geom_layout

pytestmark = pytest.mark.timeout(600, method="thread")


class _Panel:
    def __init__(self):
        self.est = None

    def set_estimate(self, **kw):
        self.est = kw

    def clear_estimate(self):
        self.est = "cleared"

    def show_placeholder(self):
        self.est = "placeholder"


def _estimate(geom, dpi):
    from ui.tabs.tab_chart import TabChart
    stub = SimpleNamespace(_layout_info_panel=_Panel())
    lay = TabChart._predict_layout_info(stub, geom, "A4", 1, dpi=dpi)
    assert lay is not None
    e = stub._layout_info_panel.est
    return e["patch_w"], e["patch_h"], e["row_pitch"]


@pytest.mark.parametrize("dpi", [300, 400, 600])
def test_the_estimate_shows_the_printed_hexagon_at_any_dpi(dpi):
    g, _lay, _w, _h = _geom_layout(None, True)
    pw, ph, pitch = _estimate(g, dpi)
    assert math.isclose(pw, 5.5 * 2 / math.sqrt(3), abs_tol=1e-6)      # 6.35 point to point
    assert math.isclose(ph, 5.5, abs_tol=1e-6)
    assert math.isclose(pitch, 5.5 * math.sqrt(3) / 2, abs_tol=1e-6)   # 4.76 column pitch


def _record(ti2, recipe):
    """The chart's engine record as the app writes it, with the first slot of the case seen:
    57 x 65 px at 300 dpi (4.83 x 5.50 mm)."""
    import json
    ti2.with_suffix(".channels.json").write_text(json.dumps({"layout": {
        "engine": "chromiq", "dpi": 300, "recipe": recipe,
        "patches": [{"x": 0, "y": 0, "w": 57, "h": 65}]}}), encoding="utf-8")


def test_the_on_screen_column_shows_the_same_hexagon(tmp_path):
    from ui.tabs.tab_chart import TabChart
    folder, _sheet = _build_chart(tmp_path / "hex", 300, turned=True)
    ti2 = next(folder.glob("*.ti2"))
    _record(ti2, {"instrument": "IO2", "i1io_hex": True, "i1io_hex_turned": True})
    pw, ph, pitch = TabChart._chart_patch_size_mm(ti2)
    assert (round(pw, 2), round(ph, 2), round(pitch, 2)) == (6.35, 5.5, 4.76)


def test_a_square_i1io_chart_keeps_the_pixel_rule(tmp_path):
    """A square chart's first patch is still read in whole pixels (B8-1571), unchanged."""
    from ui.tabs.tab_chart import TabChart
    folder, _sheet = _build_chart(tmp_path / "sq", 300, hexed=False, crosses=True)
    ti2 = next(folder.glob("*.ti2"))
    _record(ti2, {"instrument": "IO2"})
    assert TabChart._chart_patch_size_mm(ti2) == (57 * 25.4 / 300, 65 * 25.4 / 300, 0.0)


def test_a_square_i1io_estimate_keeps_the_pixel_rule():
    from workflow.i1io import chart as C
    from workflow.layout_engine import geometry, instruments, papers
    from tests.i1io_table.test_hex_patches import _on
    support, before = _on()
    try:
        kw = {"instrument": "IO2", "paper": "A4", "patch_w": 6.1, "patch_h": 6.1,
              C.LIMITS_KEY: 2}
        kw["margins"] = C.least_margins_mm(kw)
        g = instruments.geom_from_build_kwargs(kw)
    finally:
        support._latched = before
    w, h = papers.dimensions_mm("A4")
    pw, ph, pitch = _estimate(g, 300)
    lay = geometry.compute(g, w, h, geometry.patches_per_sheet(g, w, h))
    r0 = geometry.patch_rects_px(g, w, h, lay, 300)[0]
    assert (pw, ph, pitch) == (r0["w"] * 25.4 / 300, r0["h"] * 25.4 / 300, 0.0)


def test_the_panel_reads_the_shape_by_the_side_files_own_names():
    """`TabChart._chart_patch_size_mm` reads the side file as plain JSON (so that, with the
    Beta off, no i1iO code is loaded: tests/test_i1io_off_stale_project.py); its two literals
    are the chart's own."""
    import inspect
    from ui.tabs.tab_chart import TabChart
    from workflow.i1io import chart as C
    src = inspect.getsource(TabChart._chart_patch_size_mm)
    assert f'"{C.SHAPE_FIELD}"' in src and f'"{C.SHAPE_HEXAGON}"' in src
    assert "workflow.i1io" not in src
