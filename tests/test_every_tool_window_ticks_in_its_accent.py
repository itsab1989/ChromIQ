"""Every Tools window ticks its boxes in its own accent.

Basti, 2026-12-27: *"the tools usually use an accent color. i noticed on some
tools that were popping up that a checkbox used grey instead of the accent
color"*. He was right: the shared base of the Tools windows painted a ticked
box, a chosen radio button and the focus ring in Preferences' own indicator
(light grey in Dark, near-black in Light), and only the windows that asked for
it a second time got the colour of their masthead. Seven never asked.

The accent a window must use is read from its own masthead, and the windows
from `TOOL_DIALOG_KEYS`, so a new Tools window is checked without being named
here. The colour is measured on the painted box, under the application's own
sheet, as the app stacks them.
"""
from __future__ import annotations

import re

import pytest
from PyQt6.QtCore import QPoint, QSize
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QApplication, QCheckBox, QRadioButton, QStyle, QStyleOptionButton, QWidget)

from ui.dialogs.tools_dialogs import TOOL_DIALOG_KEYS

MODES = ("light", "dark", "neutral")

#: Tools menu entries that `build_tool_dialog` does not build: the 3D view has
#: no boxes, the CR30 report is a message window.
NOT_BUILT_HERE = {"patch_cube", "cr30_bt_report"}

#: The patch set editor writes its own rules for each of its panels, so a box
#: put loose into the window is not one of its own. Its real boxes are measured.
OWN_PANEL_RULES = {"ti2_relayout"}


def _wear(mode, app, parent):
    from ui import light_styles, neutral_styles, styles
    make, sheet = {
        "light": (light_styles.make_light_palette,
                  light_styles.LIGHT_STYLESHEET),
        "dark": (styles.make_dark_palette, styles.APP_STYLESHEET),
        "neutral": (neutral_styles.make_neutral_palette,
                    neutral_styles.NEUTRAL_STYLESHEET)}[mode]
    app.setPalette(make())
    parent.setStyleSheet(sheet)      # not the application: see conftest


def _painted(box) -> str:
    """The middle of the box's indicator, ticked and enabled."""
    box.blockSignals(True)
    box.setAutoExclusive(False)
    if box.group() is not None:
        box.group().setExclusive(False)
    box.setEnabled(True)
    box.setChecked(True)
    # its own size, whatever a closed panel around it holds it to
    box.setFixedSize(box.sizeHint().expandedTo(QSize(60, 24)))
    opt = QStyleOptionButton()
    box.initStyleOption(opt)
    part = (QStyle.SubElement.SE_RadioButtonIndicator
            if isinstance(box, QRadioButton)
            else QStyle.SubElement.SE_CheckBoxIndicator)
    at = box.style().subElementRect(part, opt, box).center()
    img = box.grab().toImage()
    k = img.devicePixelRatio()
    px = QPoint(int(at.x() * k), int(at.y() * k))
    assert img.valid(px), f"{box.text()!r}: its indicator was not painted"
    return QColor(img.pixel(px)).name()


@pytest.fixture
def build(tmp_path):
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from ui.dialogs.tools_dialogs import build_tool_dialog
    app = QApplication.instance() or QApplication([])
    before = app.palette()
    parent = QWidget()
    settings = AppSettings()
    settings.set("custom_output_path", str(tmp_path))
    made = []

    def _build(key, mode):
        settings.set("appearance", mode)
        _wear(mode, app, parent)
        dlg = build_tool_dialog(key, ArgyllRunner(settings), settings, parent)
        assert dlg is not None, key
        made.append(dlg)
        return dlg

    yield _build
    for dlg in made:
        dispose = getattr(dlg, "dispose", None)
        if dispose is not None:
            dispose()
        else:
            dlg.deleteLater()
    parent.deleteLater()
    app.setPalette(before)


def _accent(dlg) -> str:
    from ui.tab_header import TabHeader
    header = dlg.findChild(TabHeader)
    assert header is not None, f"{type(dlg).__name__} has no masthead"
    return QColor(header._accent).name()


def test_every_tools_menu_entry_is_covered():
    from ui.tools_popup import _ENTRIES
    assert {e.key for e in _ENTRIES} - NOT_BUILT_HERE == set(TOOL_DIALOG_KEYS)


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("key", TOOL_DIALOG_KEYS)
def test_a_ticked_box_wears_the_masthead_accent(key, mode, build):
    dlg = build(key, mode)
    accent = _accent(dlg)
    boxes = [b for b in dlg.findChildren(QCheckBox)
             + dlg.findChildren(QRadioButton) if b.window() is dlg]
    if key not in OWN_PANEL_RULES:
        # One of each put into the window too: a window that has no box today
        # may get one tomorrow, and then it has to be right.
        boxes += [QCheckBox("probe", dlg), QRadioButton("probe", dlg)]
    assert boxes
    wrong = {f"{type(b).__name__} {b.text()!r}": colour
             for b in boxes for colour in [_painted(b)] if colour != accent}
    assert not wrong, f"{key} ({mode}): masthead {accent}, but {wrong}"


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("key", TOOL_DIALOG_KEYS)
def test_the_focus_ring_wears_the_masthead_accent(key, mode, build):
    dlg = build(key, mode)
    rings = re.findall(r"QSpinBox:focus[^{]*\{\s*border-color:\s*(#\w{6})",
                       dlg.styleSheet())
    if key in OWN_PANEL_RULES and not rings:
        return
    assert rings, f"{key}: the window sets no focus ring of its own"
    assert QColor(rings[-1]).name() == _accent(dlg), f"{key} ({mode})"


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("key", TOOL_DIALOG_KEYS)
def test_the_info_icons_wear_the_masthead_accent(key, mode, build,
                                                 monkeypatch):
    """An icon given no colour takes the main window's current TAB's, so the
    same window would look different from another tab."""
    from ui.theme import accent_for
    from ui.tooltip_button import TooltipButton
    monkeypatch.setattr(TooltipButton, "ACCENT", "#123456")
    dlg = build(key, mode)
    accent = _accent(dlg)
    # The patch set editor's "ChromIQ layout" panel is the Create Chart tab's
    # own, shared; its icons are a separate matter.
    panel = getattr(dlg, "_engine_panel", None)
    shared = set(panel.findChildren(TooltipButton)) if panel is not None else ()
    wrong = {}
    for b in dlg.findChildren(TooltipButton):
        if b in shared:
            continue
        given = getattr(b, "_color_override", None) or TooltipButton.ACCENT
        if b.window() is dlg and QColor(accent_for(given, mode)).name() != accent:
            wrong[getattr(b, "_title", "?")] = given
    assert not wrong, f"{key} ({mode}): masthead {accent}, but {wrong}"
