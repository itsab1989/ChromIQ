"""LESSONS AUDIT OF 2026-12-04 (i1iSis and Barbieri against the 4.3.89 lessons),
F5 to F10.

* F5: a Barbieri page that would hold more than Gateway's 99 patches across
  (or down) is built with a wider right (bottom) margin; the box says so with
  a red outline and a tooltip (checklist 3.13). A default chart is not flagged.
* F6: on an i1iSis chart, T, B and the chart text's typeface, size, bold,
  italic and alignment print nothing, so they are greyed with the reason, and
  changing them does not change the page (checklist 3.14).
* F7: the Barbieri's one-entry "Mode" is greyed with its reason; "Check
  patches at the corners" is greyed on a calibration run.
* F8: the first label-style answer reaches the auto-update (Bold pressed,
  the preview rebuilt bold); a greyed Bold / Italic says why.
* F9: Barbieri strip letters, when switched on, are readable at "auto"
  (they were 0.34 mm tall) and the underline keeps "Line distance" from their
  ink for every alignment (checklist 2.19). Off by default, as before.
* F10: the i1iSis underline keeps "Line distance" from the ink, not the box.
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(autouse=True)
def betas_on():
    from workflow.barbieri import support as bs
    from workflow.isis import support as isup
    b0, i0 = bs._latched, isup._latched
    bs.set_enabled_for_this_process(True)
    isup.set_enabled_for_this_process(True)
    yield
    bs._latched, isup._latched = b0, i0


def _panel():
    from ui.dialogs.layout_options_panel import LayoutOptionsPanel
    p = LayoutOptionsPanel(with_selectors=True)
    p.set_threshold_lookup(lambda inst, paper: None)
    return p


def _pick(p, inst):
    i = p.instr.findData(inst)
    assert i >= 0, inst
    p.instr.setCurrentIndex(i)


# ---- F5 ---------------------------------------------------------------------

def test_the_99_columns_cap_outlines_the_right_box(qapp):
    from workflow.barbieri.chart import cap_margin_needs
    from workflow.layout_engine.presets import default_recipe
    p = _panel()
    p.set_recipe(default_recipe("B100XY", "A4R"))
    p.use_instr_margins.setChecked(False)
    p._check_margin_room()
    assert "Gateway" not in p.margins["r"].toolTip()   # default: not flagged
    assert cap_margin_needs(p.get_recipe().build_kwargs()) == {}
    for box in (p.patch_x, p.patch_y):
        box.setValue(1.0)                            # 280 columns would fit
    p._check_margin_room()
    needs = cap_margin_needs(p.get_recipe().build_kwargs())
    assert set(needs) == {"r", "b"}
    n, cap, extra = needs["r"]
    assert cap == 99 and n > 99 and extra > 0
    assert "Gateway" in p.margins["r"].toolTip()
    assert "99" in p.margins["r"].toolTip()
    assert "Gateway" in p.margins["b"].toolTip()
    assert "Gateway" not in p.margins["l"].toolTip()
    # back to a size that fits: the outline goes
    for box in (p.patch_x, p.patch_y):
        box.setValue(6.5)
    p._check_margin_room()
    assert "Gateway" not in p.margins["r"].toolTip()


def test_the_cap_flag_is_the_barbieris_alone(qapp):
    p = _panel()
    _pick(p, "SS")
    assert p._barbieri_cap_flags() == {}


# ---- F6 ---------------------------------------------------------------------

ISIS_TEXT_CONTROLS = ("text_edge_top", "text_edge", "chart_text_font",
                      "chart_text_size", "ct_bold", "ct_italic",
                      "chart_text_align")


def test_the_isis_text_controls_are_greyed_with_their_reason(qapp):
    p = _panel()
    _pick(p, "XRISIS")
    for name in ISIS_TEXT_CONTROLS:
        w = getattr(p, name)
        assert not w.isEnabled(), name
        assert "name line" in w.toolTip(), name
    # a font chosen while the i1iSis is chosen (a load) keeps Bold greyed
    p._update_style_enabled(p.chart_text_font, p.ct_bold, p.ct_italic)
    assert not p.ct_bold.isEnabled()
    # leaving gives them back
    _pick(p, "i1")
    for name in ("text_edge_top", "text_edge", "chart_text_size",
                 "chart_text_align", "chart_text_font"):
        assert getattr(p, name).isEnabled(), name


def _isis_page(tmp_path, name, **changes):
    from PIL import Image

    from workflow.layout_engine import chart
    from workflow.layout_engine.presets import default_recipe
    src = tmp_path / "s.ti1"
    if not src.exists():
        rows = ["%d %.4f %.4f %.4f 50 50 50" % (i + 1, (i * 7) % 101,
                (i * 10) % 101, (i * 13) % 101) for i in range(200)]
        src.write_text(
            "CTI1\n\nDESCRIPTOR \"x\"\nCOLOR_REP \"RGB\"\n\nNUMBER_OF_FIELDS 7"
            "\nBEGIN_DATA_FORMAT\nSAMPLE_ID RGB_R RGB_G RGB_B XYZ_X XYZ_Y "
            "XYZ_Z\nEND_DATA_FORMAT\n\nNUMBER_OF_SETS 200\nBEGIN_DATA\n%s\n"
            "END_DATA\n" % "\n".join(rows), encoding="utf-8")
    r = default_recipe("XRISIS", "A4")
    r.chart_text = "Sheet text {page}"
    for k, v in changes.items():
        setattr(r, k, v)
    kw = r.build_kwargs()
    kw.update(dpi=100, seed=1, chart_date="2026-01-01", project="P")
    chart.build_chart(src, tmp_path / name, **kw)
    tif = sorted(tmp_path.glob(f"{name}*.tif"))[0]
    return Image.open(tif).convert("RGB").tobytes()


def test_the_greyed_isis_text_controls_print_nothing(tmp_path):
    base = _isis_page(tmp_path, "base")
    for name, changes in {
            "t": {"text_edge_top_mm": 9.0}, "b": {"text_edge_mm": 9.0},
            "size": {"chart_text_size_mm": 6.0},
            "bold": {"chart_text_bold": True},
            "italic": {"chart_text_italic": True},
            "align": {"chart_text_align": "left"},
            "font": {"chart_text_font": "JetBrains Mono"}}.items():
        assert _isis_page(tmp_path, name, **changes) == base, name
    # ...while the text itself does print
    assert _isis_page(tmp_path, "text", chart_text="Other words") != base


# ---- F7 ---------------------------------------------------------------------

def test_the_barbieri_mode_is_greyed_with_its_reason(qapp):
    p = _panel()
    _pick(p, "B100XY")
    assert p.mode.count() == 1
    assert not p.mode.isEnabled()
    assert "one mode" in p.mode.toolTip()
    _pick(p, "i1")
    assert p.mode.isEnabled()


def test_check_patches_are_greyed_on_a_calibration_run(qapp):
    p = _panel()
    _pick(p, "B100XY")
    assert p.barbieri_check.isEnabled()
    p.barbieri_check.setChecked(True)
    p.set_calibration_chart(True)
    assert not p.barbieri_check.isEnabled()
    assert "calibration chart" in p.barbieri_check.toolTip()
    assert p.barbieri_check.isChecked()               # the choice is kept
    assert p.get_recipe().barbieri_check_patches is True
    # another instrument and back: still greyed while the run is calibration
    _pick(p, "i1")
    _pick(p, "B100XY")
    assert not p.barbieri_check.isEnabled()
    p.set_calibration_chart(False)
    assert p.barbieri_check.isEnabled()
    assert p.barbieri_check.toolTip() == ""


def test_the_tab_tells_the_panel_the_run_type():
    src = (Path(__file__).resolve().parents[1] / "ui" / "tabs"
           / "tab_chart.py").read_text(encoding="utf-8")
    body = src[src.index("def _apply_calibration_knobs"):]
    body = body[:body.index("if on:")]
    assert "set_calibration_chart(bool(on))" in body


# ---- F8 ---------------------------------------------------------------------

def test_the_first_bold_reaches_the_auto_update(qapp):
    from workflow.layout_engine.presets import default_recipe
    p = _panel()
    p.set_recipe(default_recipe("SS", "A4"))
    assert p._label_style_inert is not None          # Preferences' style
    seen = []
    p.changed.connect(lambda: seen.append(p.get_recipe().indicator_bold))
    p.ind_bold.setEnabled(True)
    p.ind_bold.click()
    assert seen and seen[-1] is True, seen


def test_a_greyed_italic_says_why(qapp):
    from workflow.layout_engine.raster import font_supports
    p = _panel()
    for i in range(p.indicator_font.count()):
        fam = p.indicator_font.itemData(i)
        if fam and not font_supports(fam)[1]:
            p.indicator_font.setCurrentIndex(i)
            break
    else:
        pytest.skip("every font here has an italic")
    p._update_style_enabled(p.indicator_font, p.ind_bold, p.ind_italic)
    assert not p.ind_italic.isEnabled()
    assert "no italic style" in p.ind_italic.toolTip()


# ---- F9: Barbieri letters and their line ------------------------------------

def _barbieri_page(tmp_path, name, **changes):
    import numpy as np
    from PIL import Image

    from workflow.layout_engine import chart
    from workflow.layout_engine.presets import default_recipe
    src = tmp_path / "b.ti1"
    if not src.exists():
        rows = ["%d %.4f %.4f %.4f 50 50 50" % (i + 1, (i * 7) % 101,
                (i * 10) % 101, (i * 13) % 101) for i in range(300)]
        src.write_text(
            "CTI1\n\nDESCRIPTOR \"x\"\nCOLOR_REP \"RGB\"\n\nNUMBER_OF_FIELDS 7"
            "\nBEGIN_DATA_FORMAT\nSAMPLE_ID RGB_R RGB_G RGB_B XYZ_X XYZ_Y "
            "XYZ_Z\nEND_DATA_FORMAT\n\nNUMBER_OF_SETS 300\nBEGIN_DATA\n%s\n"
            "END_DATA\n" % "\n".join(rows), encoding="utf-8")
    paper = changes.pop("paper", "A4R")
    r = default_recipe("B100XY", paper)
    for k, v in changes.items():
        setattr(r, k, v)
    kw = r.build_kwargs()
    kw.update(dpi=300, seed=1, chart_date="2026-01-01", project="P")
    chart.build_chart(src, tmp_path / name, **kw)
    tif = sorted(tmp_path.glob(f"{name}*.tif"))[0]
    import json
    side = json.loads(sorted(tmp_path.glob(f"{name}*.barbieri.json"))[0]
                      .read_text(encoding="utf-8"))
    grid = side["pages_detail"][0]["grid_mm"]
    return np.asarray(Image.open(tif).convert("L")), grid


@pytest.mark.parametrize("paper", ("A4R", "A4"))     # A to K; A to AD with Q
@pytest.mark.parametrize("gap", (0.5, 1.0, 2.0))
@pytest.mark.parametrize("align", ("left", "center", "right"))
@pytest.mark.parametrize("thick", (0.3, 1.0))
def test_barbieri_letters_keep_the_line_distance_from_their_ink(
        tmp_path, paper, gap, align, thick):
    """The row's lowest ink (a Q tail on a chart with a column Q) to the
    line is the Line distance, for every alignment and thickness."""
    import numpy as np
    mm = 25.4 / 300
    a, grid = _barbieri_page(tmp_path, f"g{gap}{align}{thick}", paper=paper,
                             show_strip_indicators=True,
                             underline_mode="black", underline_gap_mm=gap,
                             underline_thickness_mm=thick,
                             indicator_align=align)
    # the band above the grid, across every column
    dark = a[: int((grid[1] - 0.05) / mm),
             int((grid[0] + 0.3) / mm):int((grid[2] - 0.3) / mm)] < 128
    frac = dark.mean(axis=1)
    line = np.where(frac > 0.6)[0]
    assert len(line), "no underline"
    letters = np.where((frac > 0) & (frac <= 0.6))[0]
    letters = letters[letters < line.min()]
    height = (letters.max() + 1 - letters.min()) * mm
    assert height >= 1.5, f"letters {height:.2f} mm tall"      # readable
    got = (line.min() - letters.max() - 1) * mm
    assert abs(got - gap) <= 0.1, (gap, align, thick, got)


@pytest.mark.parametrize("paper", ("A4R", "A4"))
@pytest.mark.parametrize("gap,thick", ((2.0, 1.0), (3.0, 1.0), (2.0, 0.5)))
def test_barbieri_auto_letters_and_line_end_above_the_patches(
        tmp_path, paper, gap, thick):
    """Review S2: with Size "auto" the letters are set smaller until the
    letters, the line and white end above the first row, and the line keeps
    its distance from the ink."""
    import numpy as np
    mm = 25.4 / 300
    a, grid = _barbieri_page(tmp_path, f"fit{gap}{thick}", paper=paper,
                             show_strip_indicators=True,
                             underline_mode="black", underline_gap_mm=gap,
                             underline_thickness_mm=thick)
    dark = a[: int((grid[1] + 0.5) / mm),
             int((grid[0] + 0.3) / mm):int((grid[2] - 0.3) / mm)] < 128
    frac = dark.mean(axis=1)
    line = np.where(frac > 0.6)[0]
    grid_top = int(round(grid[1] / mm))
    line = line[line < grid_top - 1]
    assert len(line), "no underline above the grid"
    white = (grid_top - (line.max() + 1)) * mm
    assert white >= 0.4, f"only {white:.2f} mm between line and patches"
    letters = np.where((frac > 0) & (frac <= 0.6))[0]
    letters = letters[letters < line.min()]
    assert (letters.max() + 1 - letters.min()) * mm >= 1.0
    got = (line.min() - letters.max() - 1) * mm
    assert abs(got - gap) <= 0.1, got


def test_barbieri_letters_that_cannot_fit_are_said(qapp, tmp_path):
    """A typed size too large for the top margin is kept, and the build and
    the Top margin box say so."""
    from workflow.barbieri.chart import letters_fit
    from workflow.layout_engine.presets import default_recipe
    r = default_recipe("B100XY", "A4R")
    r.show_strip_indicators = True
    r.underline_mode = "black"
    r.underline_gap_mm = 2.0
    r.indicator_size_mm = 6.0
    kw = r.build_kwargs()
    fit = letters_fit(kw)
    assert fit is not None and not fit["auto"] and not fit["fits"]
    from workflow.barbieri.chart import option_notes
    assert any("touch or overlap the first row" in t
               for t in option_notes(kw))
    p = _panel()
    p.set_recipe(r)
    p.use_instr_margins.setChecked(False)
    p._check_margin_room()
    assert "first row" in p.margins["t"].toolTip()
    r.indicator_size_mm = 0.0                     # auto: fits, nothing said
    assert letters_fit(r.build_kwargs())["fits"]


def test_barbieri_default_chart_prints_no_letters(tmp_path):
    """Off by default, and the default page is the page it was."""
    import numpy as np
    mm = 25.4 / 300
    a, _grid = _barbieri_page(tmp_path, "default")
    band = a[: int(9.5 / mm), int(15.5 / mm):int(80 / mm)] < 128
    assert not np.any(band.mean(axis=1) > 0.05)


# ---- F10: i1iSis line from the ink ------------------------------------------

@pytest.mark.parametrize("dpi", (300, 600))
@pytest.mark.parametrize("rot", (0, 90, 180, 270))
def test_isis_underline_keeps_the_line_distance_from_the_ink(rot, dpi):
    """At the page's own resolution (a Q tail's pixels differ between 300
    and 600 dpi: 0.17 mm on a 3 mm label, measured on screen), and on a
    chart whose columns run to AB, so a Q is among them."""
    import numpy as np
    from PIL import Image

    from workflow.isis import chart as C
    s = dpi / 25.4
    worst = 0.0
    for size in (0.0, 2.0, 3.0):
        for gap in (0.0, 0.5, 1.0, 2.0):
            for align in ("left", "center", "right"):
                for place in ("top", "bottom"):
                    kw = {C.COUNT_KEY: 1008, C.MODEL_KEY: "",
                          "draw_indicators": True, C.LETTERS_KEY: place,
                          "underline_mode": "black", "underline_gap_mm": gap,
                          "underline_thickness_mm": 0.5,
                          "indicator_align": align, "indicator_rotation": rot,
                          "indicator_size_mm": size}
                    _o, _g, sheet = C.layout_for(1008, 210.0, 297.0, kw)
                    items, _off = C.plan_page(sheet, 0, name="x", title="x",
                                              dpi=dpi)
                    lets = [i for i in items if i.role == "strip_letter"]
                    uls = [i for i in items if i.role == "underline"]
                    if not lets:
                        continue
                    img = Image.new("RGB", (int(210 * s) + 2,
                                            int(297 * s) + 2),
                                    (255, 255, 255))
                    C.draw_page(img, None, sheet, lets, dpi)
                    # any visible ink, the antialiased edge included
                    a = np.asarray(img.convert("L")) < 250
                    meas = []
                    for L, U in zip(lets, uls):
                        # the whole column: a turned label's ink may be
                        # wider than its box (columns are 6 mm apart)
                        x0 = int((L.box[0] - 0.8) * s)
                        x1 = int((L.box[0] + L.box[2] + 0.8) * s)
                        y0 = int((L.box[1] - 1) * s)
                        yl = int(round(U.box[1] * s))
                        rows = np.where(a[y0:yl, x0:x1].any(axis=1))[0]
                        meas.append((yl, y0 + rows.max() + 1))
                    # upright letters stand in one row: the line is measured
                    # from the row's lowest ink; turned ones each from its own
                    deepest = max(m[1] for m in meas)
                    for yl, inkb in meas:
                        got = (yl - (deepest if rot == 0 else inkb)) / s
                        worst = max(worst, abs(got - gap))
    assert worst <= 0.1, worst


def test_the_fit_warning_says_what_is_left():
    """Re-check: with white left but under 0.5 mm the warning says how much;
    with none it says the letters touch or overlap the first row."""
    from workflow.barbieri.chart import letters_fit_text
    near = letters_fit_text({"end": 9.8, "top": 10.0})
    assert "only 0.2 mm of white" in near and "0.5 mm is needed" in near
    assert "touch or overlap" not in near
    over = letters_fit_text({"end": 10.3, "top": 10.0})
    assert "touch or overlap the first row" in over
