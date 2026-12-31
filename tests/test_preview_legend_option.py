"""What the two halves of a read patch mean ("◤ expected ◢ measured"), in the line above the preview, and the option
that leaves it out (Preferences > Measurement; Basti, 2026-10-23: "this one on by default").

Until 2026-12-30 it was a see-through label on the chart, which had to look for a free place, make way for the pointer
and for the pause note, and was left out where an i1iO chart had no room. Above the chart it covers nothing.
The option is the LABEL only, not how the patches are drawn (`TiffPreview.set_overlay_mode`).
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QRect  # noqa: E402
from PyQt6.QtGui import QColor  # noqa: E402

from core.i18n import set_language, tr  # noqa: E402
from ui import preview_line as PL  # noqa: E402

LANGS = ["en", "de", "fr", "es", "it", "nl", "pt", "sv", "no", "pl", "ru", "uk",
         "ja", "zh_CN"]


@pytest.fixture
def preview(qtbot, tmp_path):
    from PIL import Image

    from ui.tiff_preview import TiffPreview
    p = TiffPreview()
    qtbot.addWidget(p)
    p.set_caption(tr("Chart preview"))
    p.resize(700, 700)
    tif = tmp_path / "sheet.tif"
    Image.new("RGB", (600, 600), (245, 245, 245)).save(tif)
    p.load_tiff([tif])
    p.items = [(QRect(60 + 90 * c, 60 + 90 * r, 80, 80), QColor("#3050ff"), QColor("#20c060"), False)
               for r in range(6) for c in range(6)]
    p.show()
    qtbot.waitExposed(p)
    p._repaint_label()
    return p


def _read(p):
    p.set_patch_overlay(0, p.items, replace_page=True)
    p._repaint_label()
    return p._header


def test_on_by_default_so_everybody_keeps_it():
    from core.settings import DEFAULTS
    assert DEFAULTS["measure_preview_legend"] is True


def test_it_comes_with_the_first_reading_and_goes_with_the_chart(preview):
    line = preview._header
    assert not line.key.isVisible()                 # nothing read: nothing to explain
    _read(preview)
    assert line.key.isVisible() and line.key.text() == "◤ expected   ◢ measured"
    assert line.key_note.text() == "screen colours approximate"
    assert line.key.toolTip() == "expected ◤ · measured ◢ (screen colours approximate)"
    preview.clear()
    assert not line.key.isVisible()
    assert preview._patch_overlay == {}, "the previous chart's readings would paint over the next one"


def test_the_words_follow_what_the_patches_show(preview):
    line = _read(preview)
    said = {}
    for mode in ("expected", "measured", "both"):
        preview.set_overlay_mode(mode)
        preview._repaint_label()
        said[mode] = (line.key.text(), line.key_note.text())
    assert said == {"expected": ("expected colours", "screen colours approximate"),
                    "measured": ("measured colours", "unread patches: expected"),
                    "both": ("◤ expected   ◢ measured", "screen colours approximate")}
    preview.set_overlay_mode("measured")
    preview.set_show_only_measured(True)            # unread patches are white then
    preview._repaint_label()
    assert line.key_note.text() == "screen colours approximate" and "white" in line.key.toolTip()


@pytest.mark.parametrize("lang", LANGS)
def test_unread_patches_never_look_measured_for_want_of_room(preview, lang):
    """Its second line gives way to a long name, but the tooltip and the screen reader always have the sentence."""
    set_language(lang)
    try:
        preview.set_caption(tr("Chart preview"))
        line = _read(preview)
        for mode in ("both", "measured", "expected"):
            preview.set_overlay_mode(mode)
            for wide in (316, 420, 560, 900):
                preview.resize(wide, 500)
                preview._repaint_label()
                assert line.key.isVisible(), (lang, mode, wide)
                right = line.key.x() + PL.text_width(line.key.text(), PL.MAIN)
                assert right <= line.width() - PL.EDGE + 1
                assert line.key.toolTip() == line.key.accessibleName() != ""
    finally:
        set_language("en")


def test_off_it_is_gone_and_the_patches_stay(preview):
    line = _read(preview)
    preview.set_overlay_mode("measured")
    preview.set_legend_enabled(False)
    assert not line.key.isVisible() and not preview.legend_enabled()
    _read(preview)
    assert not line.key.isVisible() and preview.overlay_mode() == "measured"
    preview.set_legend_enabled(True)
    assert line.key.isVisible()


def test_nothing_of_it_lies_on_the_chart(preview):
    """The page's picture is the same with the label and without it."""
    _read(preview)
    a = preview._img_label.pixmap().toImage()
    preview.set_legend_enabled(False)
    preview._repaint_label()
    assert preview._img_label.pixmap().toImage() == a


def test_preferences_has_the_option_and_saves_it(qapp):
    from core.settings import AppSettings
    from ui.dialogs.settings_dialog import SettingsDialog, preview_legend_help
    s = AppSettings()
    s.set("measure_preview_legend", True)
    dlg = SettingsDialog(s)
    assert dlg._preview_legend_cb.isChecked()
    dlg._preview_legend_cb.setChecked(False)
    dlg._save_and_close()
    assert s.get("measure_preview_legend") is False
    s.set("measure_preview_legend", True)
    dlg.deleteLater()
    help_ = preview_legend_help()
    for words in ("Each patch shows", "**Default:** on.", "at once", "above the preview",
                  "Only whether that label is shown"):
        assert words in help_, words


def test_it_applies_when_preferences_closes():
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    mw = (root / "ui/main_window.py").read_text(encoding="utf-8")
    assert "self._tab_measure.refresh_preview_legend()" in mw
    tm = (root / "ui/tabs/tab_measure.py").read_text(encoding="utf-8")
    assert tm.count('self._settings.get("measure_preview_legend", True)') == 2
