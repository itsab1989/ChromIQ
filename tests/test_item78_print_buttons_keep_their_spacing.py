"""ITEM 78: THE FOUR PRINT BUTTONS KEEP THEIR SPACING, IN EVERY LANGUAGE.

Photographed on screen (2026-11-29, German, light): "WARTESCHLANGE LEEREN"
and "ALS STANDARD SICHERN" lay 5 px over each other while English had its
10 px between buttons. The tab decided "one row, labels as they are" while it
was being built, before the buttons wore the font they are painted in, so it
said "fits" for 533 px of buttons in a 548 px row that also has 30 px of
spacing, and the layout squeezed them onto each other.

The offscreen fonts are narrower than the screen's, so here the buttons are
given a larger font to make the row too wide on purpose, as the screen did.

MUTATION: make `TabPrint._fit_button_row` return at once and the long
languages go red (the gap is below the row's spacing, or negative).
"""
from __future__ import annotations

import pytest
from PyQt6.QtCore import QSettings

from core import i18n
from core.settings import AppSettings

LANGS = ("en", "de", "es", "fr", "it", "ja", "nl", "no", "pl", "pt", "ru",
         "sv", "uk", "zh_CN")


@pytest.fixture(autouse=True)
def _english_after(qapp):
    yield
    i18n.set_language("en")


def _tab(tmp_path, code):
    i18n.set_language(code)
    from ui.tabs.tab_print import TabPrint
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    s.set("custom_output_path", str(tmp_path / "out"))
    s.set("use_native_print_dialog", False)
    t = TabPrint(s)
    t._refresh_printers = lambda *a, **k: None
    t._printers_loaded = True
    t.resize(1280, 800)
    return t


def _row(t):
    out = []
    for b in t._row_btns:
        p = b.mapTo(t, b.rect().topLeft())
        out.append((p.x(), p.y(), b.width(), b))
    return out


def _spacing(t):
    sp = t._btn_row.spacing()
    return sp if sp >= 0 else t._left_panel.layout().spacing()


def _words(text):
    return text.replace("\n", " ").split()


def _wide_font(t, px):
    """A larger font, fitted the way the app's ButtonFontFilter fits every
    button when it is polished, and the row laid out again."""
    from ui.widgets import ButtonFontFilter
    for b in t._row_btns:
        f = b.font()
        f.setPixelSize(px)
        b.setFont(f)
        ButtonFontFilter.fit(b)
    t._btn_row.invalidate()
    t._left_panel.layout().activate()


@pytest.mark.parametrize("code", LANGS)
def test_the_row_keeps_its_spacing_when_the_labels_are_wide(qapp, tmp_path,
                                                            code):
    t = _tab(tmp_path, code)
    t.show()
    qapp.processEvents()
    words = [_words(x) for x in t._row_labels]
    _wide_font(t, 17)
    t._fit_button_row()
    qapp.processEvents()
    row = _row(t)
    sp = _spacing(t)
    m = t._left_panel.layout().contentsMargins()
    mids = {y + b.height() // 2 for _x, y, _w, b in row}
    assert max(mids) - min(mids) <= 1, f"[{code}] not one row"
    for (x0, _y, w0, b0), (x1, _y1, _w1, b1) in zip(row, row[1:]):
        assert x1 - (x0 + w0) >= sp, (
            f"[{code}] {b0.text()!r} and {b1.text()!r} are {x1 - (x0 + w0)} "
            f"px apart; the row's spacing is {sp}")
    assert row[0][0] >= m.left()
    assert row[-1][0] + row[-1][2] <= t._left_panel.width() - m.right()
    for (_x, _y, w, b), want in zip(row, words):
        assert w >= max(b.minimumWidth(), b.minimumSizeHint().width()), \
            f"[{code}] {b.text()!r} cut"
        assert _words(b.text()) == want, f"[{code}] a word changed"
    t.hide()


def test_german_really_needed_it(qapp, tmp_path):
    """The case above is not vacuous: at that font German does NOT fit with
    the app's own padding, and the row then overlaps without the fitting."""
    t = _tab(tmp_path, "de")
    t.show()
    qapp.processEvents()
    _wide_font(t, 17)
    t._refit_row_buttons(None)
    need, room = t._row_needs()
    assert need > room
    t._btn_row.invalidate()
    t._left_panel.layout().activate()
    row = _row(t)
    gaps = [x1 - (x0 + w0) for (x0, _y, w0, _b), (x1, *_r) in zip(row, row[1:])]
    squeezed = [b.text() for _x, _y, w, b in row
                if w < max(b.minimumWidth(), b.minimumSizeHint().width())]
    assert min(gaps) < _spacing(t) or squeezed
    t.hide()


def test_english_at_the_apps_font_is_left_as_it_was(qapp, tmp_path):
    t = _tab(tmp_path, "en")
    t.show()
    qapp.processEvents()
    t._fit_button_row()
    for b, text in zip(t._row_btns, t._row_labels):
        assert b.text() == text
        assert "padding" not in b.styleSheet()
    t.hide()
