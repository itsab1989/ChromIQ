# SPDX-License-Identifier: AGPL-3.0-or-later
"""The independent review of 4.3.91 (2026-12-04), fix round 1: the user's paths.

M1  the i1iO clip border's Side = Bottom survives the panel (rule 2; older charts Top);
M2  "Use the current layout" keeps the bottom line (an empty Sheet text gets the
    default `{logo} {project} {page}`);
S2  a rule-0/1 save whose bracket lies in the printer's edge is refused as 4.3.90
    refused it; a rule-2 chart is warned;
S3  the Tab key follows the screen on every main tab and Preferences page, fields made
    after the window was built included (the Measure tab's "Only these strips");
S4  a narrow clip border shrinks the logo and its lines together; 20 mm and wider is
    unchanged;
S5  N-1 through the tab's own save: a stale FD-9 block and an i1iO run give an i1iO
    New run, and a change made after an earlier New run is what the next one starts
    from.
"""
from __future__ import annotations

import json
import os
import sys
from dataclasses import replace
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_knut_4390_check as K  # noqa: E402


@pytest.fixture
def io_on():
    from workflow.i1io import support
    before = support._latched
    support.set_enabled_for_this_process(True)
    try:
        yield
    finally:
        support._latched = before


@pytest.fixture
def panel(qapp, qtbot, io_on):
    from ui.dialogs.layout_options_panel import LayoutOptionsPanel
    p = LayoutOptionsPanel(with_selectors=True)
    qtbot.addWidget(p)
    p.resize(520, 900)
    p.show()
    i = p.instr.findData("IO2")
    p.instr.setCurrentIndex(i)
    p.instr.activated.emit(i)
    qapp.processEvents()
    return p


# ---- M1 ---------------------------------------------------------------------

def _bottom_recipe(rule=2):
    return K._knut_recipe(i1io_rules=rule, i1io_clip_border=True, clip_side="bottom",
                          clip_border_width_mm=20.0, margin_top=8.0,
                          margin_bottom=30.0, clip_content_mode="branding",
                          clip_text="Short line")


def test_m1_bottom_survives_the_panel_and_is_built_at_the_bottom(panel, qapp, tmp_path):
    panel.set_recipe(_bottom_recipe())
    qapp.processEvents()
    assert panel.clip_side.currentData() == "bottom"
    r = panel.get_recipe()
    assert r.clip_side == "bottom"
    _res, side = K._build(tmp_path, r, "m1")
    assert side["clip_border"]["side"] == "right"     # the upright page's right = bottom


def test_m1_choosing_bottom_in_the_box_reaches_the_recipe(panel, qapp):
    panel.set_recipe(replace(_bottom_recipe(), clip_side="top"))
    qapp.processEvents()
    j = panel.clip_side.findData("bottom")
    assert j >= 0
    panel.clip_side.setCurrentIndex(j)
    qapp.processEvents()
    assert panel.get_recipe().clip_side == "bottom"


def test_m1_an_older_chart_stays_at_the_top(panel, qapp):
    panel.set_recipe(_bottom_recipe(rule=1))
    qapp.processEvents()
    assert panel.get_recipe().clip_side == "top"


# ---- M2 ---------------------------------------------------------------------

#: Two older saves like Knut's run 10: a honeycomb without a clip border, and the
#: same with a 26 mm clip border at the top; both with no Sheet text, and with
#: room at the bottom for the line (his own 6 mm leave none, under either rule:
#: the line is left off and said, before and after the conversion)
_OLD = {
    "honeycomb": dict(i1io_rules=1, chart_text="", margin_bottom=14.0),
    "with_clip": dict(i1io_rules=1, chart_text="", margin_bottom=14.0,
                      i1io_clip_border=True,
                      clip_side="top", clip_border_width_mm=26.0, margin_top=30.0,
                      clip_content_mode="branding", clip_text="Short line"),
}


@pytest.mark.parametrize("which", sorted(_OLD))
def test_m2_the_conversion_keeps_the_bottom_line(panel, qapp, tmp_path, which):
    from workflow.i1io.chart import I1IO_SHEET_TEXT_DEFAULT
    _res, before = K._build(tmp_path, K._knut_recipe(**_OLD[which]), which + "_old")
    assert all((pg.get("text_line") or {}).get("text") for pg in before["pages"])
    panel.set_recipe(K._knut_recipe(**_OLD[which]))
    qapp.processEvents()
    assert panel.chart_text.text() == ""
    panel._i1io_old_button.click()
    qapp.processEvents()
    assert panel.chart_text.text() == I1IO_SHEET_TEXT_DEFAULT
    r = panel.get_recipe()
    assert r.i1io_rules == 2 and r.chart_text == I1IO_SHEET_TEXT_DEFAULT
    _res, side = K._build(tmp_path, r, which)
    assert all((pg.get("text_line") or {}).get("text") for pg in side["pages"]), (
        "the converted chart lost the line with its name and page number")


def test_m2_a_typed_sheet_text_is_kept(panel, qapp):
    panel.set_recipe(K._knut_recipe(i1io_rules=1, chart_text="My paper"))
    qapp.processEvents()
    panel._i1io_old_button.click()
    qapp.processEvents()
    assert panel.chart_text.text() == "My paper"


# ---- S2 ---------------------------------------------------------------------

def _edge_recipe(rule):
    return K._knut_recipe(i1io_rules=rule, margin_top=4.0, margin_right=4.0,
                          margin_bottom=4.0, margin_left=4.0, text_edge_mm=1.0,
                          text_edge_top_mm=1.0, text_edge_clip_mm=1.0)


def test_s2_an_older_save_is_refused_as_it_was(io_on, tmp_path):
    from workflow.i1io.chart import I1ioSheetRefused
    with pytest.raises(I1ioSheetRefused) as e:
        K._build(tmp_path, _edge_recipe(1), "old")
    assert "corner brackets" in str(e.value)


def test_s2_a_rule_2_chart_is_built_and_warned(io_on, tmp_path):
    res, _side = K._build(tmp_path, _edge_recipe(2), "new")
    assert any("closer than the 5 mm set as your printer's unprinted edge" in w
               for w in res.warnings)


# ---- S3 ---------------------------------------------------------------------

def _laid_out_rect(w, win):
    """*w*'s place in *win* as laid out, scroll positions ignored."""
    from PyQt6.QtWidgets import QScrollArea
    x = y = 0
    v = w
    while v is not None and v is not win:
        par = v.parentWidget()
        sa = par.parentWidget() if par is not None else None
        if not (isinstance(sa, QScrollArea) and sa.widget() is v):
            x += v.x()
            y += v.y()
        v = par
    return x, y, w.width(), w.height()


def _backward_steps(win, stops):
    """Each Tab step from *a* to *b* that goes UP the screen without going to a
    column to the right: what a person would call out of order. Compared inside
    one scroll area by the laid-out place; across two, by the places of the two
    panes that hold them."""
    from PyQt6.QtCore import QPoint
    from PyQt6.QtWidgets import QScrollArea

    def scroller(w):
        v = w.parentWidget()
        while v is not None and v is not win:
            if isinstance(v, QScrollArea):
                return v
            v = v.parentWidget()
        return None

    def common(a, b):
        anc, v = set(), a
        while v is not None:
            anc.add(id(v))
            v = v.parentWidget()
        v = b
        while v is not None and id(v) not in anc:
            v = v.parentWidget()
        return v

    def under(w, top):
        v = w
        while v.parentWidget() is not None and v.parentWidget() is not top:
            v = v.parentWidget()
        return v

    bad = []
    for a, b in zip(stops, stops[1:]):
        if scroller(a) is not scroller(b):
            c = common(a, b)
            a2, b2 = under(a, c), under(b, c)
            pa, pb = a2.mapTo(win, QPoint(0, 0)), b2.mapTo(win, QPoint(0, 0))
            ra = (pa.x(), pa.y(), a2.width(), a2.height())
            rb = (pb.x(), pb.y(), b2.width(), b2.height())
        else:
            ra, rb = _laid_out_rect(a, win), _laid_out_rect(b, win)
        if rb[1] < ra[1] - 4 and rb[0] < ra[0] + ra[2] - 2:
            bad.append((type(a).__name__, ra, type(b).__name__, rb))
    return bad


def _press_tab_through(qapp, win):
    """The stops the Tab key visits in *win*, from its first, by Qt's own
    `focusNextPrevChild` (what the key calls), once round."""
    from PyQt6.QtTest import QTest

    from ui.tab_order import tab_stops
    stops = tab_stops(win)
    assert stops
    for _ in range(5):
        stops[0].setFocus()
        qapp.processEvents()
        if win.focusWidget() is stops[0]:
            break
    seen = [win.focusWidget()]
    for _ in range(len(stops) + 2):
        win.focusNextPrevChild(True)
        qapp.processEvents()
        w = win.focusWidget()
        if w is None or w is seen[0]:
            break
        seen.append(w)
    QTest.qWait(1)
    return stops, seen


@pytest.fixture
def main_window(qapp, io_on, tmp_path):
    from PyQt6.QtTest import QTest

    from core.settings import AppSettings
    from ui.main_window import MainWindow
    s = AppSettings()
    s.set("custom_output_path", str(tmp_path))
    s.set("restore_last_session", False)
    s.set("session_project", "")
    s.set("sound_enabled", False)
    win = MainWindow(s)
    win.resize(1500, 950)
    win.show()
    QTest.qWait(400)      # the window's own stray-focus passes come first
    yield win
    win.close()
    win.deleteLater()
    qapp.processEvents()


def test_s3_every_main_tab_follows_the_screen(qapp, main_window):
    from PyQt6.QtTest import QTest
    win = main_window
    for i in range(win._tabs.count()):
        win._tabs.setCurrentIndex(i)
        QTest.qWait(200)
        stops, seen = _press_tab_through(qapp, win)
        assert seen == stops, f"tab {i}: the Tab key skipped or repeated a field"
        assert _backward_steps(win, seen) == [], f"tab {i}"


def test_s3_manual_panels_follow_the_screen_too(qapp, main_window):
    """Create Chart's Manual panel with the i1iO chosen (Knut's own case) and
    the Measure tab's Manual panel."""
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QPushButton
    win = main_window
    for i in (0, 2):
        win._tabs.setCurrentIndex(i)
        QTest.qWait(200)
        page = win._tabs.widget(i)
        manual = [b for b in page.findChildren(QPushButton)
                  if b.text() == "MANUAL" and b.isVisible()]
        assert manual
        manual[0].click()
        QTest.qWait(300)
        if i == 0:
            p = win._tab_chart._manual_layout_panel
            j = p.instr.findData("IO2")
            p.instr.setCurrentIndex(j)
            p.instr.activated.emit(j)
            QTest.qWait(300)
        stops, seen = _press_tab_through(qapp, win)
        assert len(stops) > 20
        assert seen == stops, f"tab {i}"
        assert _backward_steps(win, seen) == [], f"tab {i}"


def test_s3_only_these_strips_stands_where_it_is_shown(qapp, main_window):
    from PyQt6.QtTest import QTest

    from ui.tab_order import tab_stops
    win = main_window
    win._tabs.setCurrentIndex(2)
    QTest.qWait(200)
    tab = win._tab_measure
    tab._only_strips_follow(True)      # an i1iO chart: the rows are made now
    QTest.qWait(200)
    shown = [(t, f) for _m, row, t, f in tab._only_strips_widgets()
             if row.isVisible()]
    assert shown, "no Only these strips row is shown"
    stops = tab_stops(win)
    tick, field = shown[0]
    assert stops.index(field) == stops.index(tick) + 1
    _stops, seen = _press_tab_through(qapp, win)
    assert _backward_steps(win, seen) == []


def test_s3_every_preferences_page_follows_the_screen(qapp, main_window):
    from PyQt6.QtTest import QTest

    from core.settings import AppSettings
    from ui.dialogs.settings_dialog import SettingsDialog
    dlg = SettingsDialog(AppSettings(), main_window)
    dlg.show()
    QTest.qWait(400)
    try:
        for i in range(dlg._tabs.count()):
            dlg._tabs.setCurrentIndex(i)
            QTest.qWait(150)
            stops, seen = _press_tab_through(qapp, dlg)
            assert seen == stops, f"Preferences page {i}"
            assert _backward_steps(dlg, seen) == [], f"Preferences page {i}"
    finally:
        dlg.reject()


def test_s3_the_preview_pane_comes_after_the_panel(qapp, main_window):
    """The Create Chart tab's preview pane was made before its panel, and its
    "Next ›" was reached before GUIDED."""
    from PyQt6.QtWidgets import QPushButton

    from ui.tab_order import inputs_in_layout_order
    tab = main_window._tab_chart
    order = inputs_in_layout_order(tab)
    by_text = {}
    for w in order:
        if isinstance(w, QPushButton):
            by_text.setdefault(w.text(), order.index(w))
    assert by_text["GUIDED"] < by_text["Next ›"]


# ---- S4 ---------------------------------------------------------------------

@pytest.mark.parametrize("band", [20.0, 26.0, 40.0])
def test_s4_twenty_mm_and_wider_is_unchanged(band):
    from workflow.layout_engine import raster
    for t in (31, 79, 126, 300):
        assert (raster._wordmark_geometry(t, 2276, 200, 100.0, band)["size"]
                == raster._wordmark_geometry(t, 2276, 200, 100.0)["size"])


def test_s4_a_narrow_band_keeps_a_logo_and_the_text_follows_it(io_on, tmp_path):
    """14 mm with the i1iO's own distances: the logo used to be the 8 px minimum
    beside a line at its full floor size."""
    import numpy as np
    from PIL import Image
    K._build(tmp_path, K._branded(clip_border_width_mm=14.0), "n14")
    a = np.asarray(Image.open(K._page(tmp_path, "n14")).convert("L"))[:150] < 160

    def height(region):
        rows = np.where(region.any(axis=1))[0]
        return int(rows[-1] - rows[0] + 1) if len(rows) else 0
    logo, text = height(a[:, :900]), height(a[:, 900:])
    assert logo > 0 and text > 0
    assert text <= logo, f"the line ({text} px) is taller than the logo ({logo} px)"
    from workflow.layout_engine import raster
    assert (raster._wordmark_geometry(31, 2276, 200, 100.0, 14.0)["size"]
            > raster._wordmark_geometry(31, 2276, 200, 100.0)["size"])


# ---- S5: N-1 through the tab's save --------------------------------------------

class _W:
    def __init__(self, flag, value):
        self.flag, self._v = flag, value

    def get_raw_value(self):
        return self._v

    def set_value(self, v):
        self._v = v

    @property
    def is_enabled_by_user(self):
        return True

    def set_user_enabled(self, b):
        pass


def test_s5_a_stale_fd9_block_gives_an_i1io_new_run(tmp_path, qapp):
    """Knut's run 10: the run is an i1iO chart, its New-run block still FD-9.
    Visiting the run and choosing New run then Generate makes an i1iO run; a
    change made afterwards is what the next New run starts from."""
    import test_new_run_seed as S

    from core.file_manager import Project
    from workflow.per_target_settings import new_run_seed_path
    import ui.tabs.tab_chart as tc
    for name in ("save_target_settings", "load_target_settings",
                 "_target_settings_key", "_new_run_seed_path",
                 "_seed_new_run_block", "clear_new_run_block",
                 "_adopt_new_run_settings", "_written_cache",
                 "_align_current_run_to_target"):
        setattr(S._Tab, name, getattr(tc.TabChart, name))
    S._Tab._CAL_VALUES = tc.TabChart._CAL_VALUES
    S._Tab._write_target_text_into = lambda self, run: None

    proj = Project.create(tmp_path / "Demo", "Demo")
    run10 = proj.run("run10")
    run10.ensure_dir()
    seed = new_run_seed_path(run10)
    seed.parent.mkdir(parents=True, exist_ok=True)
    seed.write_text(json.dumps({"printtarg-i": {"enabled": True, "value": "FD9"}}),
                    encoding="utf-8")
    widget = _W("-i", "IO2")
    tab = S._Tab(run10, {"printtarg": [widget]})
    tab._target_ctl = S._Ctl(proj)
    tab._new_run_seed_dir = run10.dir

    # leaving run 10 saves it: the block is written from it (Knut's N-1 ruling)
    assert tab.save_target_settings() is True
    assert json.loads(seed.read_text(encoding="utf-8"))["printtarg-i"]["value"] == "IO2"
    tab._align_current_run_to_target()        # Generate Chart on "New run"
    run11 = proj.run(tab._target_ctl.selected)
    assert run11.load_meta().create_chart_settings["printtarg-i"]["value"] == "IO2"

    # the chart is changed afterwards on run 10, then New run again
    tab._store = run10
    widget.set_value("i1")
    assert tab.save_target_settings() is True
    tab._target_ctl = S._Ctl(proj)
    tab._align_current_run_to_target()
    run12 = proj.run(tab._target_ctl.selected)
    assert run12.load_meta().create_chart_settings["printtarg-i"]["value"] == "i1"
