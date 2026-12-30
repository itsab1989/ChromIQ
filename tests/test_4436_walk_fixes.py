"""4.3.136: what the walk through 4.3.135 on screen found."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from PyQt6.QtCore import QRectF, QSettings
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (QAbstractSpinBox, QApplication, QComboBox, QLabel,
                             QWidget)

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


# ---- 1: an open window takes the new appearance -----------------------------

TABLE = "See **this**:<table border='1'><tr><td>x</td></tr></table>"


def _build(what, s, tmp_path):
    from ui.dialogs.settings_dialog import SettingsDialog
    from ui.dialogs.thresholds_dialog import ThresholdsDialog
    from ui.dialogs.ti3_info_dialog import Ti3InfoDialog
    from ui.tooltip_button import _InfoDialog
    if what == "preferences":
        return SettingsDialog(s)
    if what == "scanner":
        from core.argyll_runner import ArgyllRunner
        from ui.dialogs.scanin_dialog import ScannerProfileDialog
        return ScannerProfileDialog(ArgyllRunner(s), s)
    if what == "limits":
        return ThresholdsDialog(s)
    if what == "help":
        return _InfoDialog("Title", "Plain words", None)
    if what == "help with a table":
        return _InfoDialog("Title", TABLE, None)
    w = Ti3InfoDialog(None, s)
    if what == "measurement info, notice":
        bad = tmp_path / "other.ti3"
        bad.write_text("no measurement", encoding="utf-8")
        w._clear_grid()
        w._row_kv("Patches", "24")
        w._section("Chart")
        w.add_readings([bad, bad])
        assert w._banner.styleSheet()
    return w


@pytest.mark.parametrize("what", ["preferences", "limits", "help", "scanner",
                                  "help with a table", "measurement info",
                                  "measurement info, notice"])
def test_an_open_window_takes_the_appearance_macos_switches_to(
        qapp, tmp_path, what):
    """The same sheets, inks and words as the window opened afterwards."""
    from PyQt6.QtGui import QPalette
    from core.settings import AppSettings
    from ui.theme import _APPEARANCE_STYLE
    s = AppSettings()
    s.set("custom_output_path", str(tmp_path / "out"))
    was, before = qapp.palette(), s.get("appearance", "auto")

    def paint(mode):
        s.set("appearance", mode)
        qapp.setPalette(_APPEARANCE_STYLE[mode][1]())

    def looks(w):
        for x in w.findChildren(QLabel):
            x.ensurePolished()
        return sorted((type(x).__name__, x.styleSheet(),
                       x.text() if isinstance(x, QLabel) else "",
                       x.palette().color(QPalette.ColorRole.WindowText).name()
                       if isinstance(x, QLabel) else "")
                      for x in [w, *w.findChildren(QWidget)]
                      if not isinstance(x, (QComboBox, QAbstractSpinBox))
                      # (the word "Light" / "Dark" chosen in Preferences)
                      and not isinstance(x.parent(), QComboBox))
    try:
        for old, new in (("light", "dark"), ("dark", "light")):
            paint(old)
            w = _build(what, s, tmp_path)
            was_ = looks(w)
            paint(new)
            for x in w.findChildren(QWidget):       # apply_theme's broadcast
                if callable(getattr(x, "set_appearance", None)):
                    x.set_appearance(new)
            assert callable(getattr(w, "set_appearance", None)), what
            w.set_appearance(new)
            fresh = _build(what, s, tmp_path)
            a, b = looks(w), looks(fresh)
            wrong = [(x, y) for x, y in zip(a, b) if x != y]
            assert len(a) == len(b) and not wrong, (old, new, wrong[:2])
            assert a != was_
            w.deleteLater()
            fresh.deleteLater()
    finally:
        s.set("appearance", before)
        qapp.setPalette(was)


def test_the_page_of_a_report_changes_its_colours_and_nothing_else():
    """The report on the page is never built again by itself (Knut, #182
    5816794672), and a patch keeps its own colour."""
    import re
    from ui.dialogs import measurement_report_dialog as R
    swatch = R._swatch("#333333")           # the ink of the text, as a patch
    page = ("<div style='color:#333333;border:1px solid #BBBBBB'>a patch of "
            f"#333333, <b style='color:#197a35'>Pass</b></div>{swatch}")
    dark = R._in_palette(page, R._LIGHT_REPORT, R._DARK_REPORT)
    words = lambda p: re.sub(r"<[^>]+>", "", p)              # noqa: E731
    assert words(dark) == words(page) and "a patch of #333333" in dark
    assert "color:#e6e6e6;border:1px solid #5a5a5a" in dark
    assert "color:#4fd77a" in dark
    assert "bgcolor='#333333' style='background-color:#333333'" in dark
    for mode, palette in R._REPORTS.items():
        assert R._in_palette(page, R._LIGHT_REPORT, palette).count("<") == \
            page.count("<"), mode
    # every ink of one palette has one answer in the other two
    for was in (R._LIGHT_REPORT, R._DARK_REPORT):
        for now in (R._LIGHT_REPORT, R._DARK_REPORT):
            for key in ("text", "faint", "pass", "fail", "panel", "zebra"):
                got = R._in_palette(f"<i style='color:{was[key]}'>", was, now)
                assert got == f"<i style='color:{now[key]}'>", key


def test_the_report_window_takes_the_new_appearance(qapp, tmp_path):
    from PyQt6.QtGui import QPalette
    from core.settings import AppSettings
    from ui.dialogs.measurement_report_dialog import (MeasurementReportDialog,
                                                      _TrendChart)
    from ui.theme import _APPEARANCE_STYLE
    s = AppSettings()
    s.set("custom_output_path", str(tmp_path / "out"))
    was, before = qapp.palette(), s.get("appearance", "auto")
    try:
        s.set("appearance", "light")
        qapp.setPalette(_APPEARANCE_STYLE["light"][1]())
        w = MeasurementReportDialog(s)
        words = w._view.toPlainText()
        for mode in ("dark", "light"):
            s.set("appearance", mode)
            qapp.setPalette(_APPEARANCE_STYLE[mode][1]())
            w.set_appearance(mode)
            fresh = MeasurementReportDialog(s)
            assert w.styleSheet() == fresh.styleSheet()
            assert w._view.toHtml() == fresh._view.toHtml()
            assert w._view.toPlainText() == words
            for name in ("_generate_why", "_saved_hint", "_saved_note",
                         "_type_blurb", "_mismatch", "_profile_list"):
                assert (getattr(w, name).styleSheet()
                        == getattr(fresh, name).styleSheet()), name
            assert {c._dark for c in w.findChildren(_TrendChart)} == {mode == "dark"}
            fresh.deleteLater()
        w.deleteLater()
    finally:
        s.set("appearance", before)
        qapp.setPalette(was)


@pytest.mark.parametrize("which", ["name", "project", "slow chart", "rename",
                                   "folder renamed"])
def test_a_question_window_does_not_go_black_on_black(qapp, monkeypatch, tmp_path,
                                                      which):
    from PyQt6.QtGui import QPalette
    from PyQt6.QtWidgets import QDialog
    from ui.dialogs import name_prompt, project_picker
    from ui.dialogs.slow_chart_dialog import SlowChartDialog
    from ui.dialogs.target_change_dialog import TargetChangeDialog
    from ui.theme import _APPEARANCE_STYLE
    from ui.widgets import restyle_for_mode
    was, held = qapp.palette(), []
    monkeypatch.setattr(QDialog, "exec", lambda d: held.append(d) or 0)
    keep = QWidget()
    try:
        qapp.setPalette(_APPEARANCE_STYLE["light"][1]())
        if which == "name":
            name_prompt.ask_for_project_name(keep, prefill="A")
        elif which == "project":
            project_picker.choose_project(keep, tmp_path, body="Which one?",
                                          offer_in_place=True)
        elif which == "slow chart":
            held.append(SlowChartDialog(keep, uses_profile=False))
        else:
            held.append(TargetChangeDialog(
                "Old", "New", tmp_path / "Old", tmp_path / "New", parent=keep,
                **({"folder_renamed": True} if which != "rename" else {})))
        dlg = held[0]
        dark = _APPEARANCE_STYLE["dark"][1]()
        qapp.setPalette(dark)
        restyle_for_mode(keep, "dark")      # what `MainWindow.apply_theme` does
        light_ink = _APPEARANCE_STYLE["light"][1]().color(
            QPalette.ColorRole.WindowText).name()
        ink = dark.color(QPalette.ColorRole.WindowText).name()
        sheets = [x.styleSheet() for x in dlg.findChildren(QLabel)]
        assert sum(f"color: {ink}" in x for x in sheets) >= 2, sheets
        assert not [x for x in sheets if light_ink in x]
    finally:
        qapp.setPalette(was)
        keep.deleteLater()


def test_the_windows_after_a_calibration_take_it_too(qapp):
    from PyQt6.QtWidgets import QDialog
    from ui.tabs.tab_measure import TabMeasure, _calibration_qss
    from ui.widgets import restyle_for_mode

    def frame(mode):
        dlg = QDialog()
        box = TabMeasure._calibration_steps_frame(
            dlg, ["one", "two"], _calibration_qss("frame", mode),
            _calibration_qss("key", mode), "background: transparent;")
        return dlg, lambda: [box.styleSheet()] + [
            x.styleSheet() for x in box.findChildren(QLabel)]
    a, sheets = frame("light")
    b, fresh = frame("dark")
    assert sheets() != fresh()
    restyle_for_mode(a, "dark")         # what `MainWindow.apply_theme` does
    assert sheets() == fresh()
    import inspect
    from ui.main_window import MainWindow
    assert "restyle_for_mode(self," in inspect.getsource(MainWindow.apply_theme)
    a.deleteLater()
    b.deleteLater()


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
    from ui.measurement_target_bar import MeasurementTargetController
    ctl = MeasurementTargetController(fm)
    tab.set_target_controller(ctl)
    ctl.set_profile_run(run.id)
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

@pytest.mark.parametrize("mode, ground", [("light", "#eeece8"), ("dark", "#181818"),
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
