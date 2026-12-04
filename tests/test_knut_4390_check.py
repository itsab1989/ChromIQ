# SPDX-License-Identifier: AGPL-3.0-or-later
"""Knut's check of 4.3.90 (2026-12-04): the points built for 4.3.91.

Each test names its point. Builds use Knut's own kind of chart (an i1iO
honeycomb, Prioritise chart area, the landscape Left layout), from the default
recipe, never his private files.
"""
from __future__ import annotations

import json
import os
from dataclasses import replace
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def io_on():
    from workflow.i1io import support
    support.set_enabled_for_this_process(True)
    yield
    support.set_enabled_for_this_process(None)


def _knut_recipe(**changes):
    """A rule-2 i1iO honeycomb like Knut's run 10: area-first, by width, his
    margins, his label size."""
    from workflow.layout_engine.page_frame import recipe_to_landscape
    from workflow.layout_engine.presets import default_recipe
    r = recipe_to_landscape(default_recipe("IO2", "A4"))
    r = replace(r, strip_label_side="left", i1io_field_frame=1, i1io_rules=2,
                i1io_limits=2, i1io_hex=True,
                layout_mode="area_first", area_method="by_width",
                area_min_patch_mm=5.5, margin_top=7.0, margin_right=6.0,
                margin_bottom=6.0, margin_left=7.5, indicator_size_mm=2.82,
                seed=1, dpi=200)
    return replace(r, **changes)


def _ti1(tmp_path, n=1944):
    """A plain RGB .ti1 of *n* patches."""
    lines = ['CTI1', '', 'DESCRIPTOR "test"', 'ORIGINATOR "test"',
             'NUMBER_OF_FIELDS 4', 'BEGIN_DATA_FORMAT',
             'SAMPLE_ID RGB_R RGB_G RGB_B', 'END_DATA_FORMAT',
             f'NUMBER_OF_SETS {n}', 'BEGIN_DATA']
    for i in range(n):
        lines.append(f"{i + 1} {(i * 37) % 101:.1f} {(i * 53) % 101:.1f} "
                     f"{(i * 71) % 101:.1f}")
    lines.append('END_DATA')
    p = tmp_path / "t.ti1"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p


def _build(tmp_path, recipe, name):
    """Build *recipe* into ``tmp_path/name/chart.*`` (one stem for every
    build, so the chart's name printed on it is the same)."""
    from workflow.layout_engine.chart import build_from_recipe
    out = tmp_path / name
    out.mkdir(parents=True, exist_ok=True)
    res, _r = build_from_recipe(_ti1(out), out / "chart", recipe)
    side = json.loads((out / "chart.i1io.json").read_text(encoding="utf-8"))
    return res, side


def _page(tmp_path, name):
    return sorted((tmp_path / name).glob("chart*.tif"))[0]


# ---- point 1 -----------------------------------------------------------------

def test_point1_the_run_description_names_both_qualities():
    import inspect
    from ui.run_description_example import RUN_DESCRIPTION_EXAMPLE
    from ui.tabs import tab_chart
    src = inspect.getsource(tab_chart.TabChart._run_description_tooltip)
    order = ["5. print quality in the printer driver",
             "6. measure mode (M0, M1 or M2)",
             "7. quality setting used when building the profile",
             "8. number of patches", "9. date"]
    at = [src.index(t) for t in order]
    assert at == sorted(at)
    assert "Profile-High" in RUN_DESCRIPTION_EXAMPLE
    assert "—" not in RUN_DESCRIPTION_EXAMPLE


# ---- point 2 -----------------------------------------------------------------

@pytest.mark.parametrize("rule, min_w, grows", [(2, 8.0, True), (1, 8.0, False)])
def test_point2_a_honeycomb_honours_the_minimum_width(io_on, rule, min_w, grows):
    from workflow.i1io.chart import hex_area_size_mm
    from workflow.layout_engine.page_frame import recipe_to_upright  # noqa: F401
    r = _knut_recipe(i1io_rules=rule, area_min_patch_mm=min_w)
    kw = r.build_kwargs()
    from workflow.i1io.left_layout import upright_kwargs
    up = upright_kwargs({**kw, "area_target_count": 1944})
    s = hex_area_size_mm(up)
    assert s is not None
    assert (s >= min_w - 1e-6) == grows


# ---- point 3 -----------------------------------------------------------------

def test_point3a_a_greyed_entry_is_painted_grey(qapp):
    from PyQt6.QtCore import Qt
    from ui.widgets import NoScrollComboBox, grey_disabled_items
    box = NoScrollComboBox()
    for t in ("Left", "Right", "Top"):
        box.addItem(t)
    box.model().item(0).setEnabled(False)
    grey_disabled_items(box)
    fg = box.model().index(0, 0).data(Qt.ItemDataRole.ForegroundRole)
    assert fg is not None
    assert box.model().index(2, 0).data(Qt.ItemDataRole.ForegroundRole) is None
    box.model().item(0).setEnabled(True)
    grey_disabled_items(box)
    assert box.model().index(0, 0).data(Qt.ItemDataRole.ForegroundRole) is None


def test_point3b_the_bottom_line_is_the_sheet_text(io_on, tmp_path):
    from workflow.i1io.chart import I1IO_SHEET_TEXT_DEFAULT
    r = _knut_recipe(margin_bottom=14.0, chart_text=I1IO_SHEET_TEXT_DEFAULT,
                     stamp_command=True)
    _res, side = _build(tmp_path, r, "r2text")
    text = side["pages"][0]["text_line"]["text"]
    assert "ChromIQ engine" in text            # the layout summary
    assert side["pages"][0].get("wordmark_mm") is None   # no logo of its own


def test_point3b_an_empty_sheet_text_prints_nothing_and_says_nothing(io_on, tmp_path):
    res, side = _build(tmp_path, _knut_recipe(chart_text=""), "r2empty")
    assert side["pages"][0]["text_line"]["text"] == ""
    assert not [w for w in (res.warnings or []) if "left off" in w]


def test_point3b_the_clip_border_can_run_along_the_bottom(io_on, tmp_path):
    r = _knut_recipe(i1io_clip_border=True, clip_side="bottom",
                     clip_border_width_mm=20.0, margin_top=8.0,
                     margin_bottom=30.0, clip_content_mode="branding",
                     clip_text="Short line")
    _res, side = _build(tmp_path, r, "r2bottom")
    assert side["clip_border"]["side"] == "right"     # the upright page's
    # an older save keeps its band at the top
    _res, old = _build(tmp_path, replace(r, i1io_rules=1), "r1bottom")
    assert old["clip_border"]["side"] == "left"


# ---- point 4 -----------------------------------------------------------------

def test_point4_tab_goes_from_the_clip_width_to_the_next_box(qapp, io_on):
    from PyQt6.QtCore import Qt
    from ui.dialogs.layout_options_panel import LayoutOptionsPanel
    from ui.tab_order import order_by_layout
    p = LayoutOptionsPanel(None, with_selectors=True)
    order_by_layout(p)
    w = p.clip_width
    nxt = None
    for _ in range(200):
        w = w.nextInFocusChain()
        if (w is not p.clip_width and w.focusPolicy() & Qt.FocusPolicy.TabFocus
                and w.parent() is not p.clip_width):
            nxt = w
            break
    assert nxt is p.dpi


def test_point4_the_chain_is_the_layout_order(qapp, io_on):
    from ui.dialogs.layout_options_panel import LayoutOptionsPanel
    from ui.tab_order import inputs_in_layout_order, order_by_layout
    p = LayoutOptionsPanel(None, with_selectors=True)
    order_by_layout(p)
    want = inputs_in_layout_order(p)
    members = {id(w): w for w in want}
    seen, w = [], want[0]
    for _ in range(20000):
        if id(w) in members and (not seen or seen[-1] is not w):
            if w in seen:
                break
            seen.append(w)
        w = w.nextInFocusChain()
        if w is want[0]:
            break
    assert seen == want


def test_point4_the_info_buttons_are_not_in_the_chain(qapp):
    from PyQt6.QtCore import Qt
    from ui.tooltip_button import TooltipButton
    assert not (TooltipButton("a", "b").focusPolicy() & Qt.FocusPolicy.TabFocus)


# ---- point 5 -----------------------------------------------------------------

@pytest.mark.parametrize("rule, built", [(2, 12.0), (1, 20.0)])
def test_point5_the_clip_border_goes_down_to_10_mm(rule, built):
    from workflow.i1io.chart import clip_width_of
    kw = {"i1io_clip_border": True, "clip_border_width": 12.0, "i1io_rules": rule}
    assert clip_width_of(kw) == built
    assert clip_width_of({**kw, "clip_border_width": 8.0}) == (10.0 if rule == 2 else 20.0)


# ---- points 6, 7 and 8 -------------------------------------------------------

def _clip_measure(path, band_mm=26.0, dpi=200):
    import numpy as np
    from PIL import Image
    k = 25.4 / dpi
    a = np.asarray(Image.open(path).convert("RGB")).astype(int)[:int(band_mm / k)]
    ink = a.min(axis=2) < 160
    mag = (a[:, :, 0] > 180) & (a[:, :, 1] < 120) & (a[:, :, 2] > 80)
    xs = np.where(mag.any(axis=0))[0]
    logo_end = xs.max()
    first = np.where(ink[:, :logo_end + 1].any(axis=0))[0].min()
    # "Chrom" only: the italic "IQ" and the tail of its "Q" are the last 40 %
    chrom = ink[:, first:first + int((logo_end - first) * 0.6)]
    ys = np.where(chrom.any(axis=1))[0]
    t = ink[:, logo_end + 5:]
    tys = np.where(t.any(axis=1))[0]
    txs = np.where(t.any(axis=0))[0]
    left = ink[:, :logo_end + 1].any(axis=0) | mag[:, :logo_end + 1].any(axis=0)
    return {"logo_end": logo_end * k, "logo_x0": np.where(left)[0].min() * k,
            "text_x0": (txs.min() + logo_end + 5) * k,
            "text_x1": (txs.max() + logo_end + 5) * k,
            "chrom_mid": (ys.min() + ys.max()) / 2 * k,
            "text_mid": (tys.min() + tys.max()) / 2 * k}


def _branded(**changes):
    base = dict(i1io_clip_border=True, clip_border_width_mm=26.0,
                margin_top=30.0, clip_content_mode="branding",
                clip_text="Short line", clip_image_scale=100.0,
                # no patch numbers under the band: only its content is measured
                show_row_indicators=False)
    base.update(changes)
    return _knut_recipe(**base)


def test_point6_alignment_left_puts_the_text_beside_the_logo(io_on, tmp_path):
    _res, _s = _build(tmp_path, _branded(clip_text_align="left"), "al")
    m = _clip_measure(_page(tmp_path, "al"))
    assert 2.5 <= m["text_x0"] - m["logo_end"] <= 4.5


def test_point6_alignment_right_and_the_centre(io_on, tmp_path):
    _build(tmp_path, _branded(clip_text_align="right"), "ar")
    m = _clip_measure(_page(tmp_path, "ar"))
    assert abs((297.0 - 4.0) - m["text_x1"]) < 1.0        # at "Sides"
    _build(tmp_path, _branded(clip_text_align="available"), "ac")
    m = _clip_measure(_page(tmp_path, "ac"))
    assert abs((m["text_x0"] + m["text_x1"]) / 2 - 297.0 / 2) < 0.5


def test_point6_no_alignment_is_the_old_placement(io_on, tmp_path):
    _build(tmp_path, _branded(), "a0")
    _build(tmp_path, _branded(clip_text_align=""), "a1")
    import numpy as np
    from PIL import Image
    a0 = np.asarray(Image.open(_page(tmp_path, "a0")))
    a1 = np.asarray(Image.open(_page(tmp_path, "a1")))
    assert (a0 == a1).all()


def test_point7_logo_move_x_goes_right_and_y_down_on_rule_2(io_on, tmp_path):
    _build(tmp_path, _branded(), "m0")
    _build(tmp_path, _branded(clip_image_offset_x_mm=3.0), "mx")
    _build(tmp_path, _branded(clip_image_offset_y_mm=3.0), "my")
    m0, mx, my = (_clip_measure(_page(tmp_path, n)) for n in ("m0", "mx", "my"))
    assert abs(mx["logo_x0"] - m0["logo_x0"] - 3.0) < 0.3
    assert abs(my["chrom_mid"] - m0["chrom_mid"] - 3.0) < 0.3


def test_point8_the_text_stands_on_the_middle_of_the_logos_letters(io_on, tmp_path):
    _build(tmp_path, _branded(clip_text_rule=1), "c1")
    m = _clip_measure(_page(tmp_path, "c1"))
    assert abs(m["text_mid"] - m["chrom_mid"]) < 0.2


def test_point7_the_row_is_called_logo_move():
    import inspect
    from ui.dialogs import layout_options_panel as lop
    src = inspect.getsource(lop)
    assert 'tr("Logo move:")' in src and 'tr("Content move:")' not in src


# ---- point 9 -----------------------------------------------------------------

def test_point9_the_letters_are_modelled_on_the_chart_that_is_built(io_on):
    from workflow.i1io.left_layout import furniture_of
    f = furniture_of(_knut_recipe().build_kwargs(), 1960)
    gap = f["patch_area"][0] - f["formula"]["label_ink_reach_mm"]
    assert 1.0 <= gap <= 3.0           # measured on Knut's sheet: 1.9 to 2.2 mm
    f2 = furniture_of(_knut_recipe(strip_label_offset_x_mm=-1.0).build_kwargs(), 1960)
    assert f2["formula"]["label_ink_top_mm"] < 4.0    # past "Sides" 4: said


def test_point9_a_bracket_in_the_printer_edge_is_a_warning_that_names_the_box(io_on, tmp_path):
    from core.i18n import tr
    res, _side = _build(tmp_path, _knut_recipe(margin_bottom=4.0, margin_right=4.0), "edge")
    said = [w for w in res.warnings if "set as your printer's" in w]
    assert said, res.warnings
    assert any("“" + tr("Bottom") + "”" in w for w in said)


def test_point9_a_honeycomb_takes_its_own_limits_row():
    from core.settings import i1io_limits_row, i1io_row_upright
    from workflow.i1io.chart import (base_margins_hex_landscape_mm,
                                     instrument_margins_mm)
    from workflow.layout_engine.page_frame import landscape_margins_of_upright
    row = i1io_row_upright(i1io_limits_row({}))
    kw = {"i1io_rules": 2, "i1io_hex": True, "paper": "A4", "instrument": "IO2"}
    got = landscape_margins_of_upright(instrument_margins_mm(kw, row))
    assert tuple(round(v, 2) for v in got) == tuple(
        round(v, 2) for v in base_margins_hex_landscape_mm())
    assert base_margins_hex_landscape_mm()[1] < 12.0       # no runs


def test_point9_the_numbers_stand_next_to_the_patches(io_on, tmp_path):
    import numpy as np
    from PIL import Image
    r = _branded(clip_content_mode="notes", show_row_indicators=True,
                 margin_top=26.0)
    _build(tmp_path, r, "nums")
    k = 25.4 / 200
    a = np.asarray(Image.open(_page(tmp_path, "nums")).convert("RGB")).astype(int)
    ink = a.min(axis=2) < 200
    prof = ink[:int(45 / k), int(30 / k):int(260 / k)].any(axis=1)
    ys = np.where(prof)[0]
    groups, s, p = [], ys[0], ys[0]
    for y in ys[1:]:
        if y > p + 1:
            groups.append((s * k, p * k))
            s = y
        p = y
    groups.append((s * k, p * k))
    numbers, patches = groups[-2], groups[-1]
    assert 0.6 <= patches[0] - numbers[1] <= 1.8


# ---- point 10 ----------------------------------------------------------------

def test_point10_the_panel_follows_the_new_run_blocks_instrument(qapp, io_on):
    from PyQt6.QtWidgets import QComboBox
    from ui.tabs.tab_chart import TabChart

    class _Panel:
        def __init__(self):
            self.instr = QComboBox()
            for code in ("i1", "FD9", "IO2"):
                self.instr.addItem(code, code)
            self.instr.setCurrentIndex(2)

    class _Tab:
        _align_panel_to_row_instrument = TabChart._align_panel_to_row_instrument

        def __init__(self):
            self._manual_layout_panel = _Panel()
            self.moved = []

        def _manual_get(self, tool, flag, default):
            return "FD9" if flag == "-i" else "A4"

        def _sync_engine_panel_selection(self, instr, paper):
            self.moved.append(instr)
            p = self._manual_layout_panel.instr
            p.setCurrentIndex(p.findData(instr))

    t = _Tab()
    assert t._align_panel_to_row_instrument("test") is True
    assert t.moved == ["FD9"]
    assert t._align_panel_to_row_instrument("test") is False     # agree now


# ---- point 11 ----------------------------------------------------------------

@pytest.mark.parametrize("inst, shown", [("IO2", False), ("FD9", False),
                                         ("CR30", True), ("i1", True)])
def test_point11_mode_and_patch_scale_are_not_shown_for_the_table_and_the_fd9(inst, shown):
    from ui.dialogs.layout_options_panel import LayoutOptionsPanel
    assert LayoutOptionsPanel.mode_row_shown(inst) is shown
    assert LayoutOptionsPanel.patch_scale_row_shown(inst) is shown


def test_point11_patch_shape_stays_in_prioritise_chart_area(qapp, io_on):
    from ui.dialogs.layout_options_panel import LayoutOptionsPanel
    p = LayoutOptionsPanel(None, with_selectors=True)
    p.instr.setCurrentIndex(p.instr.findData("IO2"))
    qapp.processEvents()
    i = p.layout_mode.findData("area_first")
    p.layout_mode.setCurrentIndex(i)
    qapp.processEvents()
    assert p.i1io_shape.isVisibleTo(p)
    assert not p.mode.isVisibleTo(p)
    assert p.i1io_shape.itemText(0) == "Rectangular"


def test_point11_the_fd9_recipe_carries_none_of_the_new_keys():
    from workflow.layout_engine.presets import default_recipe
    kw = default_recipe("FD9", "A4").build_kwargs()
    assert "clip_text_align" not in kw and "clip_text_rule" not in kw
    d = default_recipe("FD9", "A4").to_dict()
    assert "clip_text_align" not in d and "clip_text_rule" not in d
