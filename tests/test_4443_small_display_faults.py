"""4.3.143: windows that kept the old look when the appearance was switched while
they were open, a Tab stop nobody could see, and greyed main buttons that
looked ready to be pressed."""
from __future__ import annotations

import re
from types import SimpleNamespace

import pytest
from PyQt6.QtCore import QPoint, QRect, Qt
from PyQt6.QtWidgets import (QApplication, QDialog, QFrame, QLabel, QPushButton, QWidget)

from tests._looks import ROOT, stand_in, the_modules_that_take_the_look
from tests.test_patch_editor_layout import CHART, editor  # noqa: F401
from ui.widgets import reapply_ink, restyle_for_mode, tint_dialog_primary

MODES = ("light", "dark", "neutral")
PAIRS = [(a, b) for a in MODES for b in MODES if a != b]


@pytest.fixture
def look(monkeypatch):
    def to(mode):
        stand_in(monkeypatch, mode)
    return to


# ------------------------------------------------ inks written down only once
@pytest.fixture
def shown(monkeypatch, qapp, tmp_path):
    """The window a method opens, instead of waiting in it."""
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from ui.tabs.tab_check_refine import TabCheckRefine
    from ui.tabs.tab_profile import TabProfile
    monkeypatch.setattr(QDialog, "exec", lambda dlg: seen.append(dlg) or 0)
    seen, keep, s = [], [], AppSettings()
    icc = tmp_path / "x.icc"

    def window(which):
        s.set("calibration_mode", which == "built")
        if which == "quality":
            from tests.test_check_refine_result_window_shows_every_line import CASES
            tab = TabCheckRefine(ArgyllRunner(s), s)
            tab._icc_path, tab._ti3_path = icc, tmp_path / "x.ti3"
            tab._show_result_dialog(*CASES["run2-0.5-start-over"](), None)
        elif which == "reference values":
            from ui.dialogs import reference_values_dialog as rv
            tab = None
            seen.append(rv.ReferenceValuesDialog())
        elif which == "scanner files":          # a box inside two windows
            from PyQt6.QtWidgets import QVBoxLayout
            from ui.tabs.tab_measure import make_scanner_target_row
            tab, dlg = None, QDialog()
            QVBoxLayout(dlg).addWidget(make_scanner_target_row(dlg, True)[0])
            seen.append(dlg)
        elif which == "already measured":
            from ui.tabs.tab_measure import TabMeasure
            tab = TabMeasure(ArgyllRunner(s), s)
            monkeypatch.setattr(tab, "_existing_ti3_for_chart", lambda: icc)
            monkeypatch.setattr(tab, "_replace_warning_scope", lambda: ("x", "y"))
            tab._maybe_offer_existing_overlay()
        elif which == "print settings":
            from ui.dialogs.preflight_dialog import PreflightDialog
            tab = None
            seen.append(PreflightDialog([("Printer", "Any")], ["Too big."]))
        else:
            tab = TabProfile(ArgyllRunner(s), s)
            {"built": lambda: tab._show_build_result_dialog(icc, []),
             "calibration applied": lambda: tab._show_applycal_result_dialog(icc),
             "calibration file": lambda: tab._show_printcal_result_dialog(icc),
             }[which]()
        keep.append(tab)
        return seen[-1]
    yield window
    for w in (*seen, *(t for t in keep if t is not None)):
        w.deleteLater()
    s.set("calibration_mode", False)


def _inks(dlg):
    return [(w.styleSheet(), w.text() if isinstance(w, QLabel) else "")
            for w in dlg.findChildren(QWidget)]


@pytest.mark.parametrize("which", ["built", "calibration applied",
                                   "calibration file", "quality",
                                   "reference values", "print settings",
                                   "scanner files", "already measured"])
def test_the_notes_of_an_open_window_follow_the_look(shown, look, monkeypatch, which):
    from ui.dialogs import reference_values_dialog as rv
    item = SimpleNamespace(key="k", line="In force.", wraps=True, is_yours=False,
                           detail="The file calls itself: May 2015.")
    real = rv.sources

    def one_item_each():
        out = real()
        for src in out:
            object.__setattr__(src, "items", lambda: [item])
        return out
    monkeypatch.setattr(rv, "sources", one_item_each)
    fresh = {}
    for mode in MODES:
        look(mode)
        fresh[mode] = _inks(shown(which))
    assert fresh["light"] != fresh["dark"]          # there is something to follow
    for first, then in PAIRS:
        look(first)
        dlg = shown(which)
        look(then)
        reapply_ink(dlg, then, status_only=True)    # as MainWindow does
        restyle_for_mode(dlg, then)
        assert _inks(dlg) == fresh[then], (first, then)


def test_the_window_after_a_black_and_white_profile_follows_too():
    """Its notes go through the same door (the window itself is heavy)."""
    import inspect
    from ui.bw_profile import BuiltDialog
    assert "styled_for_mode(w, note_qss)" in inspect.getsource(BuiltDialog.__init__)


# ------------------------------------------------------- the 3D distribution
class _Page:
    def __init__(self):
        self.ground, self.ran = None, []
        self.answer = '{"eye": {"x": 9}}'

    def setBackgroundColor(self, c):            # noqa: N802
        self.ground = c.name()

    def runJavaScript(self, js, back=None):     # noqa: N802
        self.ran.append(js)
        if back is not None:
            back(self.answer)


class _View(QWidget):
    """A web view that only remembers what it was asked."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._page, self.loads = _Page(), 0

    def page(self):
        return self._page

    def setUrl(self, url):                      # noqa: N802
        self.loads += 1
        with open(url.toLocalFile(), encoding="utf-8") as f:
            self.html = f.read()


@pytest.fixture
def panel(qtbot):
    from ui.patch_cube_panel import PatchCubePanel

    def make(mode):
        p = PatchCubePanel(mode=mode)
        qtbot.addWidget(p)
        p._web = p._web_view = _View(p)
        p._view_ready = True
        p.set_program([(0, 0, 0), (100, 50, 0)])
        p._render()
        p._on_load_finished(True)
        return p, p._web_view
    return make


@pytest.mark.parametrize("first, then", PAIRS)
def test_the_plot_follows_the_look_and_stays_turned(panel, first, then):
    from ui.patch_cube_panel import _THEME
    p, view = panel(first)
    p.set_appearance(then)
    want = _THEME[then]
    assert view.page().ground == want["bg"].lower()
    for key in ("bg", "fg", "grid"):
        assert want[key] in view.html
    assert _THEME[first]["bg"] not in view.html
    p._on_load_finished(True)
    assert '"x": 9' in view.page().ran[-1]      # turned as it was
    loads = view.loads
    p.set_appearance(then)                      # nothing new: nothing drawn
    assert view.loads == loads


def test_the_colours_through_the_profile_come_back(panel):
    from ui.patch_cube_panel import _THEME
    p, view = panel("light")
    p.set_lab_cloud([(50, 10, 10)], [(200, 20, 20)], stats="one patch")
    p.set_appearance("dark")
    p._on_load_finished(True)
    pushed = view.page().ran[-2]
    assert "one patch" in pushed and _THEME["dark"]["bg"] in pushed
    p.set_program([(0, 0, 0)])                  # back to the ink amounts
    p.set_appearance("light")
    p._on_load_finished(True)
    assert "one patch" not in "".join(view.page().ran[-2:])


def test_the_key_above_the_plot_follows(qtbot):
    from ui.dialogs.patch_cube_dialog import PatchCubeDialog
    from ui.patch_cube_panel import _THEME
    dlg = PatchCubeDialog([(0, 0, 0)], mode="light",
                          colour_view=([(50, 0, 0)], [(9, 9, 9)], None))
    qtbot.addWidget(dlg)
    dlg.set_appearance("dark")
    assert _THEME["dark"]["bg"] in dlg._legend.styleSheet()
    assert {s._bg.name() for s in dlg._legend.samples} == {_THEME["dark"]["bg"]}


def test_the_3d_difference_map_follows(qtbot, look, tmp_path, monkeypatch):
    from ui.dialogs import drift_plot_dialog as dd
    page = tmp_path / "map.x3d.html"
    page.write_text("<html><head></head><body></body></html>", encoding="utf-8")
    look("light")
    monkeypatch.setitem(__import__("sys").modules, "PyQt6.QtWebEngineWidgets",
                        SimpleNamespace(QWebEngineView=_View))
    monkeypatch.setattr(_View, "settings", lambda _s: SimpleNamespace(
        setAttribute=lambda *_a: None), raising=False)
    monkeypatch.setattr(dd, "drain_web_view", lambda _v: None)
    dlg = dd.DriftPlotDialog(page, SimpleNamespace(get=lambda *_a: "light"))
    qtbot.addWidget(dlg)
    view = dlg._web_view
    assert dd._BG_LIGHT in view.html
    dlg.set_appearance("dark")
    # the page on show is given its ground; it is not loaded again, which
    # would turn the map back to where it started
    assert view.page().ground == dd._BG_DARK
    assert f"'{dd._BG_DARK}'" in view.page().ran[-1] and view.loads == 1
    # a page that is not there yet is loaded in the new ground
    view.page().answer = None
    dlg.set_appearance("light")
    assert view.loads == 2
    assert dd._BG_LIGHT in view.html and dd._BG_DARK not in view.html
    # closed in between: the last answer of the page loads nothing
    monkeypatch.setattr(view.page(), "runJavaScript", lambda _js, back: asked.append(back))
    monkeypatch.setattr(dd, "drain_web_view", lambda _v: asked[-1](None))
    asked = []
    dlg.set_appearance("dark")
    dlg.reject()
    assert asked and view.loads == 2


def test_the_maps_words_and_dots_name_the_same_colours(qtbot, look, tmp_path,
                                                       monkeypatch):
    """Green and magenta; Neutral has no hues and shows white and black. The
    legend, the page on show and the file change together with the look."""
    from ui.dialogs import drift_plot_dialog as dd
    from ui.neutral_styles import NM_ACTION, NM_BG_INPUT
    from ui.status_colours import status_ink
    from ui.styles import SPEC_GREEN, SPEC_MAGENTA
    from workflow.colverify_runner import x3d_colour
    page = tmp_path / "map.x3d.html"
    page.write_text(
        "<html><head></head><Material diffuseColor='0.200000 1.000000 0.200000'>"
        "<Material diffuseColor='1.000000 0.200000 0.200000'></html>", encoding="utf-8")
    look("light")
    monkeypatch.setitem(__import__("sys").modules, "PyQt6.QtWebEngineWidgets",
                        SimpleNamespace(QWebEngineView=_View))
    monkeypatch.setattr(_View, "settings", lambda _s: SimpleNamespace(
        setAttribute=lambda *_a: None), raising=False)
    monkeypatch.setattr(dd, "drain_web_view", lambda _v: None)
    dlg = dd.DriftPlotDialog(page, SimpleNamespace(get=lambda *_a: "light"))
    qtbot.addWidget(dlg)
    legend = next(x for x in dlg.findChildren(QLabel) if "Each line runs" in x.text())
    hues = (SPEC_GREEN, SPEC_MAGENTA)
    for mode, dots in (("light", hues), ("dark", hues),
                       ("neutral", (NM_BG_INPUT, NM_ACTION)), ("light", hues)):
        look(mode)
        dlg.set_appearance(mode)
        restyle_for_mode(dlg, mode)
        found = re.findall(r"class='(\w+)' diffuseColor='([^']+)'",
                           page.read_text(encoding="utf-8"))
        assert found == list(zip(("reference", "measurement"), map(x3d_colour, dots)))
        if dlg._web_view.page().ran:
            assert all(x3d_colour(c) in dlg._web_view.page().ran[-1] for c in dots)
        text = legend.text()
        if mode == "neutral":
            assert "<b>White</b> dots are the reference" in text
            assert "<b>black</b> dots are your measurement" in text
            assert "color:" not in text         # ordinary ink: readable
        else:
            assert f"color:{status_ink('ok', mode)};'>Green</span></b> dots are the ref" in text
            assert (f"color:{status_ink('problem', mode)};'>magenta</span></b> dots are "
                    "your measurement") in text


def test_a_plot_closed_while_it_is_asked_for_its_view_loads_nothing(panel, monkeypatch):
    """A page that is destroyed answers what it was still asked."""
    from ui import patch_cube_panel as pc
    p, view = panel("light")
    asked = []
    monkeypatch.setattr(view.page(), "runJavaScript", lambda _js, back: asked.append(back))
    monkeypatch.setattr(pc, "drain_web_view", lambda _v: asked[-1](None))
    p.set_appearance("dark")
    loads = view.loads
    p.teardown()
    assert asked and view.loads == loads


# ------------------------------------------------------ one frame, not twelve
@pytest.mark.parametrize("which", ["reference values", "print settings"])
@pytest.mark.parametrize("mode", MODES)
def test_only_the_section_has_a_frame(shown, look, mode, which):
    """`QFrame { border }` reached every label in the section, a QLabel being
    a QFrame, and each line of text stood in a frame of its own."""
    look(mode)
    dlg = shown(which)
    dlg.show()
    QApplication.processEvents()
    frames = [f for f in dlg.findChildren(QFrame)
              if type(f) is QFrame and f.frameShape() == QFrame.Shape.StyledPanel]
    assert frames
    for f in frames:
        assert f.contentsRect() != f.rect()             # it kept its own
        labels = f.findChildren(QLabel)
        assert labels
        for lab in labels:
            assert lab.contentsRect() == lab.rect(), lab.text()


# ------------------------------------------------------------ this very suite
def test_no_window_keeps_a_look_a_test_stood_in_for(monkeypatch):
    names = the_modules_that_take_the_look()
    assert "ui.dialogs.scanin_dialog" in names
    import sys
    stand_in(monkeypatch, "neutral")
    for name in names:
        for what in ("resolve_mode", "active_mode"):
            f = getattr(sys.modules[name], what, None)
            assert f is None or f.__module__ == "ui.theme", name
    by_hand = re.compile(r"setattr\([^\n]*resolve_mode")
    assert [p.name for p in sorted((ROOT / "tests").rglob("test_*.py"))
            if p.name != "test_4443_small_display_faults.py"
            and by_hand.search(p.read_text(encoding="utf-8"))] == []


# ------------------------------------------------ the patch set editor's Tab
def _stops(dlg, key, start, end):
    """Every widget the keyboard stands on from *start* to *end*."""
    from PyQt6.QtTest import QTest
    start.setFocus(Qt.FocusReason.TabFocusReason)
    out = []
    for _ in range(60):
        w = dlg.focusWidget()
        out.append(w)
        if w is end and len(out) > 1:
            return out
        QTest.keyClick(w, key)
        QApplication.processEvents()
    raise AssertionError("never came round")


def test_every_tab_stop_of_the_editor_can_be_seen(qtbot, editor):  # noqa: F811
    from ui.dialogs.patch_editor_layout import _ColumnScroll
    dlg = editor()
    assert dlg._load_chart_from(CHART)
    column = dlg.findChild(_ColumnScroll)
    dlg.activateWindow()
    after_close = _stops(dlg, Qt.Key.Key_Tab, dlg._close_btn, dlg._new_btn)
    assert column not in after_close, after_close


@pytest.mark.parametrize("key", [Qt.Key.Key_Tab, Qt.Key.Key_Backtab])
def test_a_hidden_tool_is_scrolled_to_when_the_keyboard_comes(
        qtbot, editor, key):  # noqa: F811
    from ui.dialogs.patch_editor_layout import _ColumnScroll
    dlg = editor()
    assert dlg._load_chart_from(CHART)
    dlg._grid.item(3).setSelected(True)
    column = dlg.findChild(_ColumnScroll)
    dlg.setMinimumSize(0, 0)
    dlg.resize(900, 420)
    qtbot.wait(50)
    bar = column.verticalScrollBar()
    assert bar.maximum() > 40
    there = key == Qt.Key.Key_Tab
    bar.setValue(bar.maximum() if there else 0)     # the first one it meets is hidden
    seen = 0
    for w in _stops(dlg, key, dlg._grid if there else dlg._apply_btn,
                    dlg._apply_btn if there else dlg._grid)[1:-1]:
        assert w is not column
        if column.isAncestorOf(w):
            seen += 1
    assert seen == len(dlg._tool_btns)
    # …and once more, looking at each while the keyboard is on it
    from PyQt6.QtTest import QTest
    bar.setValue(bar.maximum() if there else 0)
    (dlg._grid if there else dlg._apply_btn).setFocus()
    for _ in range(seen):
        QTest.keyClick(dlg.focusWidget(), key)
        w = dlg.focusWidget()
        at = QRect(w.mapTo(column.viewport(), QPoint(0, 0)), w.size())
        assert column.viewport().rect().contains(at), w.text()


# ------------------------------------------------------- greyed main buttons
@pytest.mark.parametrize("mode", MODES)
def test_a_greyed_main_button_looks_as_in_the_tabs(qtbot, look, mode):
    """The five tabs write their rules in ``MainWindow``; a pop-up says the
    same, and Neutral what it always said."""
    import inspect
    from tests.test_text_on_an_accent_fill import rules
    from ui import main_window, neutral_styles
    look(mode)
    dlg = QDialog()
    qtbot.addWidget(dlg)
    btn = QPushButton("Continue", dlg)
    btn.setObjectName("primary")
    tint_dialog_primary(dlg, "#ff4573")
    said = rules(btn.styleSheet())
    grey, live = said["QPushButton:disabled"], said["QPushButton"]
    if mode == "neutral":
        assert (grey.get("background", live["background"]), grey["color"]) == (
            neutral_styles.NM_ACTION, neutral_styles.NM_ON_ACTION)
        return
    src = inspect.getsource(main_window)
    pairs = list(zip(re.findall(r'primary_disabled_bg\s*= "(#\w+)"', src),
                     re.findall(r'primary_disabled_fg\s*= "(#\w+)"', src)))
    assert (grey["background"], grey["color"]) == pairs[MODES.index(mode)]
    assert grey["background"] != live["background"]
    assert "border" not in grey and "#ff4573" in live["border"]


# ------------------------------------------------- the gamut's view buttons
@pytest.mark.parametrize("size", [(500, 580), (320, 480)])
@pytest.mark.parametrize("mode", MODES)
def test_the_gamut_view_buttons_are_complete(qapp, look, mode, size):
    """PROFILE A, COMBINED and PROFILE B lost their last 6 points to a fixed
    height of 30, and in the smallest window they and the sliders were drawn
    over the 3D view and over each other."""
    from PyQt6.QtCore import QPoint, QRect
    from PyQt6.QtWidgets import QWidget
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from ui.gamut_panel import GamutPanel
    from ui.neutral_styles import NEUTRAL_STYLESHEET
    from ui.light_styles import LIGHT_STYLESHEET
    from ui.styles import APP_STYLESHEET
    from ui.widgets import ButtonFontFilter
    look(mode)
    s = AppSettings()
    host = QWidget()
    p = GamutPanel(runner=ArgyllRunner(s), settings=s, parent=host)
    try:
        p.setStyleSheet({"light": LIGHT_STYLESHEET, "dark": APP_STYLESHEET,
                         "neutral": NEUTRAL_STYLESHEET}[mode])
        p.setMinimumWidth(200)
        host.resize(*size)
        host.show()
        p.setGeometry(0, 0, *size)
        three = [p._view_primary_btn, p._view_combined_btn, p._view_compare_btn]
        p._view_toggle_row.setVisible(True)
        for sliders in (False, True):
            p._compare_controls.setVisible(sliders)
            for b in three:
                ButtonFontFilter.fit(b)
            for _ in range(8):
                qapp.processEvents()

            def at(w):
                return QRect(w.mapTo(p, QPoint(0, 0)), w.size())
            box = at(p._view_toggle_row)
            for i, b in enumerate(three):
                assert b.height() >= b.sizeHint().height() > 30, b.text()
                row = at(b.parentWidget())
                assert row.contains(at(b)), (b.text(), at(b), row)
                assert b.width() >= b.minimumSizeHint().width(), b.text()
                assert not any(at(b).intersects(at(c)) for c in three[i + 1:])
            assert at(p._viewer_widget).bottom() < box.top()
            assert box.bottom() < at(p._scroll).top()
            assert at(p._scroll).bottom() < at(p._run_btn).top()
            if sliders:
                assert box.contains(at(p._compare_controls))
                for sl in (p._a_sat_slider, p._sat_slider):
                    assert at(sl).right() < size[0] - 12
    finally:
        host.hide()
        p.deleteLater()
        host.deleteLater()
