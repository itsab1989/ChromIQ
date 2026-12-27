"""The two scrolling check windows keep their rows whole at their smallest
width, in every language (4.3.132).

Tools > "Verify a profile (independent check)" could be dragged to 660 px. Its
rows stand in a scroll area without a horizontal bar, so nothing told the
window how wide they are: the right end of the option row ("List worst patches
first") was cut off, most in Polish, Italian and Norwegian.
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication  # noqa: E402

from core import i18n  # noqa: E402
from core.settings import AppSettings  # noqa: E402

LANGS = [code for code, _name in i18n.available_languages()]


@pytest.fixture
def language():
    before = i18n.current_language()
    yield i18n.set_language
    i18n.set_language(before)


def _settle(app):
    for _ in range(8):
        app.processEvents()


def test_every_language_is_asked():
    assert len(LANGS) >= 14


@pytest.mark.parametrize("window", ["VerifyProfileDialog",
                                    "VerifyAgainstReferenceDialog"])
@pytest.mark.parametrize("code", LANGS)
def test_the_rows_are_whole_at_the_smallest_width(language, monkeypatch,
                                                  code, window):
    from ui.dialogs import tools_dialogs as td
    app = QApplication.instance() or QApplication([])
    language(code)
    # a wide screen, so that the work area is not what decides
    monkeypatch.setattr(td._ToolDialogBase, "_work_area_width_cap",
                        lambda self, fallback: 4000)
    dlg = getattr(td, window)(None, AppSettings())
    try:
        dlg.show()
        _settle(app)
        opened = dlg.width()
        # as small as a person can drag it: low, so the vertical bar is there
        dlg.resize(1, 1)
        _settle(app)
        inside = dlg._scroll.widget()
        need = inside.minimumSizeHint().width()
        room = dlg._scroll.viewport().width()
        assert room >= need, (
            f"{code}: the rows need {need} px and get {room} at the smallest "
            f"window ({dlg.width()} px)")
        assert opened >= dlg.minimumWidth() >= dlg.MIN_WIDTH
    finally:
        dlg.done(0)
        dlg.deleteLater()


def test_the_minimum_never_exceeds_the_screen(monkeypatch):
    from ui.dialogs import tools_dialogs as td
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(td._ToolDialogBase, "_work_area_width_cap",
                        lambda self, fallback: 670)
    dlg = td.VerifyProfileDialog(None, AppSettings())
    try:
        dlg.show()
        _settle(app)
        assert dlg.minimumWidth() <= 670
    finally:
        dlg.done(0)
        dlg.deleteLater()
