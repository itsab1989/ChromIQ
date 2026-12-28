"""4.3.132: a window's boxes and main button in its own colour, and the New
patch set window as wide as its CMYK rows."""
import ast
from pathlib import Path

import pytest
from PyQt6.QtWidgets import QApplication, QCheckBox, QScrollArea

from tests.test_every_tool_window_ticks_in_its_accent import (MODES, _accent,
                                                              _painted, _wear)

ROOT = Path(__file__).resolve().parents[1]
LANGUAGES = ["en"] + sorted(p.stem for p in (ROOT / "data/i18n").glob("*.json"))


@pytest.mark.parametrize("mode", MODES)
def test_the_update_window_ticks_in_its_masthead_colour(mode):
    from PyQt6.QtWidgets import QWidget
    from ui.dialogs.update_dialog import UpdateAvailableDialog
    app = QApplication.instance() or QApplication([])
    before = app.palette()
    parent = QWidget()
    try:
        _wear(mode, app, parent)
        dlg = UpdateAvailableDialog("v9.9.9", parent)
        assert _painted(dlg.findChild(QCheckBox)) == _accent(dlg)
    finally:
        parent.deleteLater()
        app.setPalette(before)


def test_every_door_of_the_cxf_question_names_its_colour():
    """Without one its main button was a blue that belongs to no window, under
    options in the window's own colour."""
    doors, bare = 0, []
    for path in sorted((ROOT / "ui").rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        if "choose_cxf_condition(" not in text:
            continue
        for node in ast.walk(ast.parse(text)):
            if (isinstance(node, ast.Call)
                    and getattr(node.func, "id", "") == "choose_cxf_condition"):
                doors += 1
                if not any(k.arg == "accent" for k in node.keywords):
                    bare.append(f"{path.name}:{node.lineno}")
    assert doors >= 7
    assert not bare


@pytest.fixture
def in_language():
    from core import i18n
    was = i18n.current_language()
    yield i18n.set_language
    i18n.set_language(was)


@pytest.fixture
def laptop(monkeypatch):
    """The suite's own screen is 800 px wide, less than the RGB window."""
    from PyQt6.QtCore import QRect
    from ui.dialogs.ti2_relayout_dialog import _NewChartDialog

    class Screen:
        def availableGeometry(self):
            return QRect(0, 0, 1440, 875)
    monkeypatch.setattr(_NewChartDialog, "screen", lambda self: Screen(),
                        raising=False)


def _too_wide(dlg) -> int:
    """How many px of the options lie outside the window."""
    app = QApplication.instance()
    for _ in range(4):
        app.processEvents()
    # the options' scroll area: the one that holds the device choice
    scroll = next(a for a in dlg.findChildren(QScrollArea)
                  if a.widget() is not None
                  and a.widget().isAncestorOf(dlg._device_type))
    return scroll.widget().minimumSizeHint().width() - scroll.viewport().width()


@pytest.mark.parametrize("lang", LANGUAGES)
def test_new_patch_set_holds_its_cmyk_rows(lang, in_language, laptop,
                                              tmp_path):
    from core.settings import AppSettings
    from ui.dialogs.ti2_relayout_dialog import _NewChartDialog
    QApplication.instance() or QApplication([])
    in_language(lang)
    settings = AppSettings()
    settings.set("new_chart_gen", None)
    settings.set("new_chart_show_cube", False)
    dlg = _NewChartDialog(tmp_path, settings)
    try:
        dlg.show()
        rgb = dlg.width()
        assert _too_wide(dlg) <= 0
        for device, inks in (("cmyk", ()), ("cmykplus", ("o", "g", "v")),
                             ("cmykplus", tuple(dlg._extra_ink_labels()))):
            dlg._device_type.setCurrentIndex(
                dlg._device_type.findData(device))
            for code in inks:
                dlg._on_add_ink(dlg._nch_add_ink.findData(code))
            assert _too_wide(dlg) <= 0, (device, inks)
            assert dlg.width() < rgb + 160       # wider by what it needs only
        assert len(dlg._extra_inks) == len(dlg._extra_ink_labels())
        for code in tuple(dlg._extra_inks):
            dlg._remove_ink(code)
        assert dlg._nch_chip_bar.count() == 0
    finally:
        dlg.close()
        dlg.deleteLater()


def test_print_rgb_keeps_its_width(laptop, tmp_path):
    """#207: the RGB window is not to change."""
    from core.settings import AppSettings
    from ui.dialogs.ti2_relayout_dialog import _NewChartDialog
    settings = AppSettings()
    settings.set("new_chart_gen", None)
    settings.set("new_chart_show_cube", False)
    dlg = _NewChartDialog(tmp_path, settings)
    try:
        opening = dlg._controls_w
        dlg.show()
        _too_wide(dlg)
        assert dlg._controls_w == opening
        assert dlg.width() == opening
    finally:
        dlg.close()
        dlg.deleteLater()
