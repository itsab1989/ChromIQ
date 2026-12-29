"""4.3.136: what the walk through 4.3.135 on screen found."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from PyQt6.QtCore import QRectF, QSettings
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QApplication, QLabel, QWidget

from core.i18n import set_language
from core.measure_pace import PaceConfig
from tests.test_182_check_refine_redesign import RUN3, _open, _texts
from tests.test_4435_arrow_and_legend_leave_the_patches import (  # noqa: F401
    FIRST, PH, ROWS, _overlay, preview)
from tests.test_editor_recipe_persistence import _chart_tab

LANGS = ["en", "de", "fr", "es", "it", "nl", "pt", "sv", "no", "pl", "ru", "uk",
         "ja", "zh_CN"]


@pytest.fixture
def language():
    yield set_language
    set_language("en")


def _contrast(a: str, b: str) -> float:
    def lum(c):
        v = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4
             for x in QColor(c).getRgbF()[:3]]
        return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + .05) / (lo + .05)


# ---- 2: a rename keeps the chart whose margins are shown -------------------

def test_after_a_rename_the_margins_are_measured_on_the_renamed_files(
        qapp, tmp_path):
    from PIL import Image
    tab, fm = _chart_tab(tmp_path)
    fm.set_target_name("OldName")
    run = fm.project().current_run()
    run.ensure_dir()
    Image.new("RGB", (60, 85), "white").save(
        run.dir / f"{run.stem}_01.tif", dpi=(72, 72))
    run.chart_ti2.write_text("x", encoding="utf-8")
    tab._set_margin_chart([run.dir / f"{run.stem}_01.tif"], run.chart_ti2)
    fm.rename_existing_project("OldName", "NewName")
    tab._refresh_after_rename("NewName")
    assert tab._margin_tiffs and all(p.is_file() for p in tab._margin_tiffs)
    assert tab._margin_ti2 is not None and tab._margin_ti2.is_file()
    assert "NewName" in str(tab._margin_ti2)


# ---- 3: the names of the boxes before the room for a custom order -----------

@pytest.fixture
def bar(tmp_path):
    from core.file_manager import FileManager
    from core.settings import AppSettings
    from ui.masthead_header import MastheadHeader
    from ui.measurement_target_bar import (MeasurementTargetBar,
                                           MeasurementTargetController)
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    s.set("custom_output_path", str(tmp_path / "ChromIQ"))
    ctl = MeasurementTargetController(FileManager(s))
    b = MeasurementTargetBar(ctl)
    head = MastheadHeader(version="4.3.136")
    head.set_center_widget(b)
    head.show()

    def width(px):
        head.resize(px, head.sizeHint().height())
        for _ in range(3):
            QApplication.processEvents()
        return b
    yield width
    head.hide()
    head.deleteLater()


@pytest.mark.parametrize("lang", LANGS)
def test_the_names_of_the_boxes_go_before_the_room_for_an_order(bar, language, lang):
    """At any width where the names fit beside a run box of its usual width
    they are there, and the bar keeps its height."""
    from core.measurement_target import RUN_TYPE_VERIFICATION
    language(lang)
    b = bar(1700)
    b._type_combo.setCurrentIndex(b._type_combo.findData(RUN_TYPE_VERIFICATION))
    b._ctl.set_run_type(RUN_TYPE_VERIFICATION)
    b.refresh()
    b._verify_combo.show()
    tall, narrowed = None, 0
    for px in range(1700, 900, -10):
        b = bar(px)
        if not b._verify_combo.isVisibleTo(b):
            pytest.skip("no verification box without a project")
        run = b._run_combo
        usual = (b._fixed_row_width(True) - run.minimumWidth() + run._cq_floor)
        if usual <= b._avail:
            assert b._run_label.isVisibleTo(b), (px, usual, b._avail)
        narrowed += run.minimumWidth() < max(run._cq_floor, b._width_for_an_order())
        tall = tall or b.height()
        assert b.height() == tall
    assert narrowed, "the sweep never met the case"


# ---- 4: the legend under the lower arrow ------------------------------------

@pytest.mark.parametrize("mode", ["both", "expected", "measured"])
@pytest.mark.parametrize("size", [(316, 330), (420, 560), (700, 1000), (900, 1100)])
def test_the_legend_stands_under_the_lower_arrow(preview, size, mode):  # noqa: F811
    p = preview(size)
    p.set_overlay_mode(mode)
    p.set_bidirectional(True)
    spots = set()
    for strip in range(4):
        p.highlight_stripe(strip)
        x, y, w, h, *_ = _overlay(p)
        spots.add((x, y, w, h))
    assert len(spots) == 1, "the legend moves from strip to strip"
    border, sy = p._paint_border, p._paint_scale_y
    canvas = p._img_label.pixmap().deviceIndependentSize().height()
    tip, base = p._bottom_arrow_span(sy, border, canvas - border, 20)
    last = border + (FIRST + ROWS * PH) * sy
    assert tip >= last and base - tip >= p._BOTTOM_ARROW_MIN - .01
    if canvas - last >= h + p._BOTTOM_ARROW_GAP + p._BOTTOM_ARROW_MIN + 1:
        assert y >= base - 1, (y, base)
    assert y >= last and y + h <= canvas + .5


# ---- 5: a column title of a language without spaces -------------------------

@pytest.mark.parametrize("chart", [False, True])
@pytest.mark.parametrize("lang", LANGS)
def test_a_column_title_never_stands_one_letter_per_line(qapp, language, lang, chart):
    from ui.chart_layout_info_panel import ChartLayoutInfoPanel
    language(lang)
    p = ChartLayoutInfoPanel()
    narrow = 0
    try:
        # (before the first chart the "on screen" column holds dashes only)
        p.set_estimate(total=768, rows=32, cols=24, pages=2)
        if chart:
            p.set_actual(total=768, rows=32, cols=24, pages=2, patch_w=8.0,
                         patch_h=10.0)
        p.show()
        column = p._name_column
        for width in range(80, 420, 10):
            column.fit(width)
            for head, _values in column._values.values():
                narrow += head.wordWrap()
                for word in head.text().split():
                    assert (head.maximumWidth()
                            >= head.fontMetrics().horizontalAdvance(word)), (
                        width, head.text(), head.maximumWidth())
        assert narrow
    finally:
        p.deleteLater()


# ---- 6: one time for one strip ----------------------------------------------

@pytest.mark.parametrize("elapsed", [2.61, 2.66, 2.699, 3.2399])
def test_a_too_fast_strip_has_one_time_everywhere(qapp, elapsed):
    from ui.strip_times_panel import Bar, StripTimesPanel
    from ui.tabs.tab_measure import TabMeasure
    from workflow.dual_scan import pace as P
    seen = {}
    fake = QWidget()
    fake._manager = SimpleNamespace(engine_active=True)
    fake._exec_measurement_window = lambda dlg: seen.update(
        text=" ".join(x.text() for x in dlg.findChildren(QLabel)))
    fake._log = SimpleNamespace(appendPlainText=lambda *_: None,
                                ensureCursorVisible=lambda: None)
    pace = SimpleNamespace(mean_seconds=elapsed / 27, patches=27, elapsed=elapsed,
                           est_samples=23)
    TabMeasure._prompt_too_fast_strip(fake, "A", pace, PaceConfig(
        min_samples=24, sample_hz=0.0, min_patch_seconds=.12))
    down = f"{int(elapsed * 10) / 10:.1f}"
    assert f"It took {down} s for 27" in seen["text"], seen["text"]
    panel = StripTimesPanel()
    panel.newest = 5
    for failed in (False, True):
        said = panel._numbers([(Bar(0, elapsed, "fast", 3.24, failed),
                                QRectF(50, 5, 20, 10), False)])
        assert said[0][2] == down
    panel.deleteLater()
    from core.measure_pace import strip_seconds_text
    assert strip_seconds_text(elapsed, True) == down
    ev = {"pace": 1, "why": "uv_pass_too_fast", "uv_s": elapsed, "lamp_s": 3.7,
          "need": 3, "fewest_per_patch": 2, "uv_counts": [2, 3, 3, 3],
          "reading_ms": 4.9}
    assert f"{down} s" in P.too_fast_text(ev)[1] + P.too_fast_line(ev)[1]


# ---- 7: the key names -------------------------------------------------------

@pytest.mark.parametrize("mode, ground", [("light", "#f7f4ef"), ("dark", "#181818"),
                                          ("neutral", None)])
def test_the_key_names_can_be_read(mode, ground):
    from ui.tabs import tab_measure as T
    from ui.neutral_styles import NM_BG_SURFACE
    ink = T._key_name_ink(mode)
    ground = ground or NM_BG_SURFACE
    assert _contrast(ink, ground) >= 4.5, (mode, ink)
    if mode == "dark":
        assert ink == T._TAB_COLOR


# ---- 8: the result window of Check & Refine ---------------------------------

def test_the_result_window_has_one_kind_of_number(qapp, tmp_path, monkeypatch,
                                                  language):
    import re
    language("de")
    tab, plan, dlg, _f = _open(qapp, tmp_path, monkeypatch, RUN3, 2.0)
    text = "\n".join(_texts(dlg))
    assert "5,9" in text and "2,26 (2)" in text
    # (the limit and the averages are the German ones already)
    assert not re.findall(r"\d\.\d", text), re.findall(r".{12}\d\.\d.{5}", text)
    # the saved report is the one it always was
    from workflow.refine_plan import plan_text
    saved = plan_text(plan, .67, 4.34)
    assert "5.9" in saved.over
    assert saved.rest_items[0].endswith("2.26 (2)")
    dlg.deleteLater()
