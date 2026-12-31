"""4.3.132: the selected row of a list wears the colour of its window.

Basti, 2026-12-27, on a photograph of the amber "Apply a device-link to an
image": its selected file was cyan, *"not using the correct accent color"*; and
of a green row he had seen in Neutral, which has no colours at all. One rule in
the dark sheet (`QListWidget::item:selected`) beat what a window said, and the
Tools windows said nothing.

The colour is measured on the painted row, focused and not, and the text on it
has to be readable. A Tools window's accent is read from its own masthead, and
each window also gets one list of every kind put into it, so a list a window
gets tomorrow is checked today. `LISTS` names every list the source creates: a
new one fails until somebody has decided which window's colour it wears.
"""
from __future__ import annotations

import ast
import re
from collections import Counter
from pathlib import Path

import pytest
from PyQt6.QtCore import QItemSelectionModel
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QAbstractItemView, QApplication, QComboBox, QDialog, QHeaderView, QLabel,
    QListWidget, QTableWidget, QTableWidgetItem, QTabWidget, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget)

from tests.test_every_tool_window_ticks_in_its_accent import (  # noqa: F401
    MODES, _accent, _wear, build)
from ui.dialogs.tools_dialogs import TOOL_DIALOG_KEYS

UI = Path(__file__).resolve().parents[1] / "ui"

#: Every list, tree and table the app creates, and whose colour its row wears.
LISTS = {
    "button_shortcuts_section.py": (1, "Preferences: dark in Light, light in Dark"),
    "dialogs/run_order_dialog.py": (1, "the tab that is open"),
    "dialogs/builtin_presets_shown_dialog.py": (1, "the tab it opens from"),
    "dialogs/preset_verification_dialog.py": (1, "the tab it opens from"),
    "dialogs/project_picker.py": (1, "the tab that asked"),
    "dialogs/tools_dialogs.py": (2, "tool"),
    "dialogs/devicelink_apply_dialog.py": (1, "tool"),
    "dialogs/bw_pictures_dialog.py": (1, "tool"),
    "dialogs/devicelink_dialog.py": (1, "tool"),
    "dialogs/ti3_info_dialog.py": (1, "tool"),
    "dialogs/measurement_report_dialog.py": (1, "tool"),
    "dialogs/spot_read_dialog.py": (2, "tool"),
    # its swatches are marked by a frame round the patch, not by a filled row
    "dialogs/ti2_relayout_dialog.py": (1, "swatches"),
}
#: Files that may write a selected-row rule: the three looks and the shared
#: helper, and two windows that are handed the accent of the tab that asked.
MAY_SAY_SELECTED = {"styles.py", "light_styles.py", "neutral_styles.py",
                    "dialogs/project_picker.py", "dialogs/name_prompt.py"}
VIEW = re.compile(r"Q(List|Tree|Table|Column)(Widget|View)$")


def _lum(c: QColor) -> float:
    v = [x / 255 for x in (c.red(), c.green(), c.blue())]
    v = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in v]
    return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]


def _contrast(a: QColor, b: QColor) -> float:
    lo, hi = sorted((_lum(a), _lum(b)))
    return (hi + .05) / (lo + .05)


def _row(view, focused: bool = False) -> "tuple[str, float]":
    """The ground of the first row, selected, and the contrast of its text."""
    if view.model().rowCount() == 0:
        if isinstance(view, QListWidget):
            view.addItem("MMMM one row")
        elif isinstance(view, QTreeWidget):
            view.addTopLevelItem(QTreeWidgetItem(["MMMM one row"]))
        else:
            view.setRowCount(1)
            view.setItem(0, 0, QTableWidgetItem("MMMM one row"))
    view.setMinimumSize(200, 80)
    index = view.model().index(0, 0)
    flag = QItemSelectionModel.SelectionFlag
    view.selectionModel().select(index, flag.ClearAndSelect | flag.Rows)
    if focused:
        view.window().activateWindow()
        view.setFocus()
        QApplication.processEvents()
        assert view.hasFocus()
    rect = view.visualRect(index)
    image = view.viewport().grab().toImage()
    k = image.devicePixelRatio()
    seen: Counter = Counter()
    for y in range(int((rect.top() + 2) * k), int((rect.bottom() - 1) * k)):
        for x in range(int((rect.left() + 2) * k),
                       int(min(rect.right() - 1, rect.left() + 120) * k)):
            if image.valid(x, y):
                seen[QColor(image.pixel(x, y)).name()] += 1
    assert seen, f"{type(view).__name__}: its first row was not painted"
    ground = QColor(seen.most_common(1)[0][0])
    return ground.name(), max(_contrast(ground, QColor(c)) for c in seen)


def _lists(window) -> list:
    found = []
    for view in window.findChildren(QAbstractItemView):
        above = view.parentWidget()
        while above is not None and not isinstance(above, QComboBox):
            above = above.parentWidget()
        if (above is None and view.window() is window
                and not isinstance(view, QHeaderView)):
            found.append(view)
    return found


def _probes(window) -> list:
    return [QListWidget(window), QTreeWidget(window), QTableWidget(0, 2, window)]


def _check(views, accent: str, where: str, focused: bool = False,
           least: float = 4.5) -> None:
    wrong = {}
    for view in views:
        ground, contrast = _row(view, focused)
        # A row that also holds the focus is drawn a shade lighter by the style.
        far = max(abs(a - b) for a, b in zip(QColor(ground).getRgb(),
                                             QColor(accent).getRgb()))
        if far > (24 if view.hasFocus() else 0) or contrast < least:
            wrong[f"{type(view).__name__} {view.objectName()}"] = (
                ground, round(contrast, 1))
    assert not wrong, f"{where}: accent {accent}, but {wrong}"


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("key", TOOL_DIALOG_KEYS)
def test_a_selected_row_wears_the_masthead_accent(key, mode, build):  # noqa: F811
    dlg = build(key, mode)
    views = [v for v in _lists(dlg)
             if type(v).__name__ != "_ReorderListWidget"] + _probes(dlg)
    _check(views, _accent(dlg), f"{key} ({mode})")


@pytest.fixture
def tab(request):
    """One tab of the main window with the sheet the main window gives it."""
    from core.settings import AppSettings
    from ui.main_window import MainWindow
    app = QApplication.instance() or QApplication([])
    before, settings, made = app.palette(), AppSettings(), []

    class _Stub:
        def __init__(self, mode, top):
            self._title_bar_mode = mode
            self._styled_tab_theme: dict = {}
            self._tabs = QTabWidget(top)
            for _ in range(5):
                self._tabs.addTab(QWidget(), "t")

    def _tab(index: int, mode: str) -> QWidget:
        settings.set("appearance", mode)
        top = QWidget()
        made.append(top)
        _wear(mode, app, top)
        stub = _Stub(mode, top)
        MainWindow._apply_tab_widget_styling(stub, index)
        return stub._tabs.widget(index)

    yield _tab
    for top in made:
        top.deleteLater()
    app.setPalette(before)


def _tab_accent(index: int, mode: str) -> str:
    from ui.styles import TAB_COLORS
    from ui.theme import accent_for
    return QColor(accent_for(TAB_COLORS[index], mode)).name()


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("index", range(5))
def test_a_window_opened_from_a_tab_wears_the_tabs(index, mode, tab):
    dlg = QDialog(tab(index, mode))
    lay = QVBoxLayout(dlg)
    views = _probes(dlg)
    for view in views:
        lay.addWidget(view)
    dlg.show()
    where, accent = f"tab {index} ({mode})", _tab_accent(index, mode)
    _check(views, accent, where + ", focused", focused=True)
    views[0].setFocus()
    _check(views[1:], accent, where + ", not focused")
    dlg.close()


@pytest.mark.parametrize("mode", MODES)
def test_the_real_windows_opened_from_a_tab(mode, tab, tmp_path, monkeypatch):
    from ui.dialogs import project_picker
    from ui.dialogs.builtin_presets_shown_dialog import BuiltinPresetsShownDialog
    from ui.dialogs.preset_verification_dialog import (
        PresetRow, PresetVerificationDialog)
    chart, measure = tab(0, mode), tab(2, mode)
    gear = BuiltinPresetsShownDialog([("G", [("one", "", "k")])], {"k"}, chart)
    gear.show()
    QApplication.processEvents()
    _check(_lists(gear), _tab_accent(0, mode), f"gear window ({mode})")
    asked = PresetVerificationDialog([], None, chart, current=PresetRow(
        group="", label="now", chart=None, patches=10, pages=1, builtin=False,
        is_current_chart=True))
    asked.show()
    QApplication.processEvents()
    _check(_lists(asked), _tab_accent(0, mode), f"verification presets ({mode})")
    seen = []

    def _exec(dlg):
        seen.append(dlg)
        views = _lists(dlg)
        assert views
        # Its chosen line has the text of the button beside it: white in Light,
        # on every accent (Basti, 2026-12-31), which is 1.8 : 1 on this green.
        _check(views, _tab_accent(2, mode), f"project picker ({mode})",
               least=1.7 if mode == "light" else 4.5)
        return 0

    (tmp_path / "Demo").mkdir()
    (tmp_path / "Demo" / "project.json").write_text(
        "{}", encoding="utf-8")
    monkeypatch.setattr(QDialog, "exec", _exec)
    project_picker.choose_project(measure, tmp_path, title="Which project?",
                                  accent="#56d6a5")
    assert seen


@pytest.mark.parametrize("mode", MODES)
def test_preferences_wears_its_own_dark_or_light_accent_from_any_tab(mode, tab):
    """Dark in Light, light in Dark, as its ticks and its OK button (Basti,
    2026-12-27); also as the child of a tab, and after a live preview."""
    from core.settings import AppSettings
    from ui import neutral_styles
    from ui.dialogs.settings_dialog import SettingsDialog
    fills = {"light": "#121212", "dark": "#f4f4f4",
             "neutral": QColor(neutral_styles.NM_ACTION).name()}
    dlg = SettingsDialog(AppSettings(), tab(0, mode))
    dlg._apply_indicator_theme(mode)
    lists = dlg.findChildren(QListWidget, "buttonTryList")
    assert lists
    combo = QComboBox(dlg)
    combo.addItems(["one", "two"])
    for view in (*lists, combo.view()):
        ground, contrast = _row(view)
        assert ground == fills[mode], (mode, view)
        assert contrast >= 4.5
    dlg.deleteLater()


@pytest.mark.parametrize("index", range(5))
@pytest.mark.parametrize("mode", MODES)
def test_change_order_wears_the_open_tabs_accent(mode, index, tab, monkeypatch):
    """Opened from the bar above the tabs, so from any of them."""
    from types import SimpleNamespace

    from ui.dialogs.run_order_dialog import RunOrderDialog
    from ui.measurement_target_bar import MeasurementTargetBar
    from ui.styles import TAB_COLORS

    parent = tab(index, mode)
    seen = []

    def _exec(dlg):
        _check(_lists(dlg), _tab_accent(index, mode), f"Change Order ({mode}, {index})")
        seen.append(dlg)
        return dlg.DialogCode.Rejected

    monkeypatch.setattr(RunOrderDialog, "exec", _exec)
    ctl = SimpleNamespace(
        project_or_none=lambda: object(), can_change_order=lambda: True,
        is_measuring=lambda: False, run_ids=lambda: ["run1", "run2"],
        run_description=lambda _r: "", target=SimpleNamespace(profile_run="run1"))
    bar = SimpleNamespace(_ctl=ctl, _accent=TAB_COLORS[index], window=lambda: parent)
    MeasurementTargetBar._on_change_order_clicked(bar)
    assert seen


@pytest.mark.parametrize("ground", ["#000000", "#ffffff", "#808080", "#ff4573", "#0000ff"])
@pytest.mark.parametrize("mode", MODES)
def test_the_frame_of_a_chosen_patch(mode, ground, tab):
    """Magenta in Light and Dark. In Neutral no hue at all, the patch keeps its
    own colour, and black and white together show on every patch."""
    from PyQt6.QtCore import QRect, QSize, Qt
    from PyQt6.QtGui import QIcon, QImage, QPainter, QPixmap
    from PyQt6.QtWidgets import QListWidgetItem, QStyle, QStyleOptionViewItem

    from ui.dialogs.ti2_relayout_dialog import _SwatchDelegate

    host = QListWidget(tab(0, mode))
    pm = QPixmap(QSize(40, 40))
    pm.fill(QColor(ground))
    host.addItem(QListWidgetItem(QIcon(pm), ""))
    delegate = _SwatchDelegate(host, 40)
    delegate.show_label = False
    option = QStyleOptionViewItem()
    option.rect = QRect(0, 0, 43, 43)
    option.state = QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_Enabled
    img = QImage(43, 43, QImage.Format.Format_RGB32)
    img.fill(Qt.GlobalColor.white)
    p = QPainter(img)
    delegate.paint(p, option, host.model().index(0, 0))
    p.end()
    seen = {img.pixelColor(x, 20).name() for x in range(6)}
    if mode == "neutral":
        assert seen <= {"#000000", "#ffffff", ground}, seen
        assert {"#000000", "#ffffff"} <= seen
        assert img.pixelColor(20, 20).name() == ground
    else:
        assert "#ff4573" in seen


@pytest.mark.parametrize("optional", [False, True])
@pytest.mark.parametrize("mode", MODES)
def test_the_step_numbers_of_the_guides_have_no_hue_in_neutral(mode, optional, tab):
    from ui.dialogs.welcome_dialog import StepBadge
    from ui.styles import TAB_COLORS
    parent = tab(0, mode)
    for i, colour in enumerate(TAB_COLORS, 1):
        sheet = StepBadge(i, i, parent, optional=optional).styleSheet()
        if mode != "neutral":
            assert colour in sheet
            continue
        found = re.findall(r"#[0-9a-fA-F]{6}", sheet)
        assert found and all(QColor(c).hsvSaturation() < 12 for c in found), sheet


def test_every_list_of_the_app_is_known_here():
    found: Counter = Counter()
    for path in sorted(UI.rglob("*.py")):
        name = path.relative_to(UI).as_posix()
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call):
                called = getattr(node.func, "id", getattr(node.func, "attr", ""))
                found[name] += bool(VIEW.match(called))
            elif isinstance(node, ast.ClassDef):
                found[name] += any(
                    VIEW.match(getattr(b, "id", getattr(b, "attr", "")))
                    for b in node.bases)
    assert {k: n for k, n in found.items() if n} == {
        k: n for k, (n, _why) in LISTS.items()}, (
        "a list was added or removed: decide whose colour its selected row "
        "wears, see that it does, and name it in LISTS")


def test_no_window_writes_a_selected_row_of_its_own():
    """The measurement report did, in green, and was green in Neutral."""
    loose = [p.relative_to(UI).as_posix() for p in sorted(UI.rglob("*.py"))
             if re.search(r"Q(List|Tree|Table)(Widget|View)::item:selected\s*\{",
                          p.read_text(encoding="utf-8"))]
    assert set(loose) <= MAY_SAY_SELECTED


# -- the other coloured places Neutral had ----------------------------------

def _ink(label) -> str:
    return re.findall(r"(?<![-\w])color:\s*(#\w{6})", label.styleSheet())[-1]


@pytest.mark.parametrize("mode", MODES)
def test_the_headings_of_the_inspected_measurement(mode, build):  # noqa: F811
    dlg = build("ti3_info", mode)
    dlg._row = 0
    dlg._section("A heading")
    label = [w for w in dlg.findChildren(QLabel) if w.text() == "A heading"][-1]
    assert QColor(_ink(label)).name() == _accent(dlg)


@pytest.mark.parametrize("mode", MODES)
def test_the_already_exists_line_and_the_other_entry(mode, tab, monkeypatch):
    from core.settings import AppSettings
    from ui.dialogs.name_prompt import ask_for_project_name
    from ui.status_colours import status_ink
    from ui.target_info_combo import KIND_ROLE, TargetInfoCombo
    page, want, seen = tab(0, mode), _tab_accent(0, mode), []

    def _exec(dlg):
        seen.extend(_ink(w) for w in dlg.findChildren(QLabel)
                    if w.text().startswith("You already"))
        return 0

    monkeypatch.setattr(QDialog, "exec", _exec)
    ask_for_project_name(page, prefill="Demo", exists=lambda _n: True)
    # a status line: darker as text in Light (`ui.status_colours`)
    line = QColor(status_ink("problem", mode)).name()
    assert seen and {QColor(c).name() for c in seen} == {line}

    combo = TargetInfoCombo("paper", AppSettings(), page, other_label="Other…")
    combo.rebuild()
    model = combo.model()
    other = [model.item(r) for r in range(model.rowCount())
             if model.item(r).data(KIND_ROLE) == "other"]
    assert other and other[0].foreground().color().name() == want


def test_the_patch_distribution_dropdown_goes_through_the_theme():
    """Its window needs a browser view, so the source is read here; the painted
    pulldown is in test_the_patch_distribution_pulldown_matches_create_chart."""
    text = (UI / "dialogs/patch_cube_dialog.py").read_text(encoding="utf-8")
    assert "combo_popup_qss(SPEC_MAGENTA)" not in text
    assert "*_popup_pair(SPEC_MAGENTA, mode)" in text
