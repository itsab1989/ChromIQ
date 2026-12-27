"""New patch set and Add patches fill their main button in their own magenta.

Basti, 2026-12-27, asked whether "Create" and "Add to chart" should be magenta
like the rest of these windows (they were white in Dark, black in Light): *"yes
make them magenta"*. Measured on the painted button, in all three appearances;
Neutral has one accent for everything and keeps it.
"""
from __future__ import annotations

import pytest
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QApplication, QPushButton, QWidget

from tests.test_every_tool_window_ticks_in_its_accent import _wear


def _fill(btn) -> QColor:
    img = btn.grab().toImage()
    k = img.devicePixelRatio()
    return QColor(img.pixel(int(6 * k), img.height() // 2))


def _far(a: QColor, b: QColor) -> int:
    return max(abs(a.red() - b.red()), abs(a.green() - b.green()),
               abs(a.blue() - b.blue()))


@pytest.mark.parametrize("mode", ["light", "dark", "neutral"])
@pytest.mark.parametrize("which, label", [("new", "Create"),
                                          ("add", "Add to chart")])
def test_the_main_button_wears_the_accent(which, label, mode, tmp_path,
                                          monkeypatch):
    from core.settings import AppSettings
    from ui import theme
    from ui.dialogs import ti2_relayout_dialog as R
    from ui.styles import SPEC_MAGENTA
    app = QApplication.instance() or QApplication([])
    before = app.palette()
    monkeypatch.setattr(theme, "active_mode", lambda: mode)
    parent = QWidget()
    settings = AppSettings()
    settings.set("appearance", mode)
    dlg = None
    try:
        _wear(mode, app, parent)
        dlg = (R._NewChartDialog(tmp_path, settings, parent) if which == "new"
               else R._AddPatchesDialog(settings, parent))
        buttons = {b.text(): b for b in dlg.findChildren(QPushButton)}
        main, cancel = buttons[label], buttons["Cancel"]
        assert main.isDefault()
        want = QColor(theme.accent_for(SPEC_MAGENTA, mode))
        for b in (main, cancel):
            b.resize(b.sizeHint())
        assert _far(_fill(main), want) <= 20, (mode, _fill(main).name())
        assert _far(_fill(cancel), want) > 60, (mode, _fill(cancel).name())
        if mode != "neutral":        # (there a disabled button is see-through)
            main.setEnabled(False)
            assert _far(_fill(main), want) > 60, "a disabled button is not filled"
    finally:
        if dlg is not None:
            dlg.deleteLater()
        parent.deleteLater()
        app.setPalette(before)
