"""4.3.146: the preview of the Soft-proof window had no line on its left. On the main tabs the splitter handle beside
the preview is that line; this window has none, so it asks the preview for it."""
from __future__ import annotations

import pytest
from PIL import Image
from PyQt6.QtGui import QColor

from core.argyll_runner import ArgyllRunner
from core.settings import AppSettings

MODES = ("light", "dark", "neutral")


def _sides(w) -> dict:
    """The colours of each side of *w*, without its corners and the first pixels beside them."""
    i = w.grab().toImage()
    r = i.devicePixelRatio()
    assert r == 1.0
    a, b = i.width(), i.height()
    assert a > 60 and b > 60
    return {"left": {i.pixelColor(0, y).name() for y in range(5, b - 5)},
            "right": {i.pixelColor(a - 1, y).name() for y in range(5, b - 5)},
            "top": {i.pixelColor(x, 0).name() for x in range(5, a - 5)},
            "bottom": {i.pixelColor(x, b - 1).name() for x in range(5, a - 5)}}


@pytest.fixture
def picture(tmp_path):
    f = tmp_path / "red.tif"
    Image.new("RGB", (300, 200), (255, 0, 0)).save(f)
    return f


@pytest.fixture
def window(qapp, qtbot, tmp_path, picture, monkeypatch):
    import ui.dialogs.softproof_dialog as SD
    monkeypatch.setattr(SD, "detect_display_profile", lambda: None)
    s = AppSettings()
    s.set("appearance", "light")
    w = SD.SoftproofDialog(ArgyllRunner(s), s)
    qtbot.addWidget(w)
    w.resize(1180, 800)
    w.show()
    w._preview.load_tiff([picture])
    qtbot.wait(50)
    yield w
    w.reject()


def _line(mode: str) -> str:
    from ui.tiff_preview import _PREVIEW_BY_MODE
    return QColor(_PREVIEW_BY_MODE[mode]["img_border"]).name()


def test_all_four_sides_in_every_appearance_also_changed_while_open(window, qtbot):
    for mode in (*MODES, "light"):
        window._preview.set_appearance(mode)        # (as the main window does for everything below it)
        window.set_appearance(mode)
        qtbot.wait(50)
        assert _sides(window._preview._img_label) == dict.fromkeys(("left", "right", "top", "bottom"), {_line(mode)}), mode


def test_the_second_page_has_them_too(window, qtbot):
    window._show_view(1)
    for mode in MODES:
        window.set_appearance(mode)
        qtbot.wait(50)
        line = QColor(window._pal()["border"]).name()
        assert _sides(window._gamut_frame) == dict.fromkeys(("left", "right", "top", "bottom"), {line}), mode


def test_the_main_tabs_keep_theirs(qapp, qtbot, picture):
    """Three sides, and the very style sheet they had: the handle is the fourth."""
    from ui.tiff_preview import TiffPreview
    w = TiffPreview()
    qtbot.addWidget(w)
    w.resize(600, 500)
    w.show()
    w.load_tiff([picture])
    for mode in MODES:
        w.set_appearance(mode)
        qtbot.wait(50)
        sides = _sides(w._img_label)
        assert sides["left"] != {_line(mode)} and sides["right"] == sides["top"] == sides["bottom"] == {_line(mode)}
        assert " border-left: none;" in w._img_label.styleSheet()
        m = w._img_label.contentsMargins()
        assert (m.left(), m.top(), m.right(), m.bottom()) == (10, 1, 10, 1)
