"""4.3.131, second round of old layout faults, in every language.

1. The list boxes of the option rows cut a long entry in the middle of a
   letter, closed and open ("ColorMunki / i1Studio / ColorChecker Studio" in
   Create Chart > Manual). Closed they end in an ellipsis now, the open list
   shows every entry whole, hovering shows the chosen one; nothing moves.
2. The translation tool could be made too low for its two paragraphs.
3. Four Japanese cards of the welcome window lost a line.
4. Tick boxes of the patch set editor and of the Measurement Report were cut
   (Ukrainian was reported; eight languages were cut in the editor).
5. The i1Profiler converters could be made narrower than their text allows.
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QEvent, QPoint, QSettings  # noqa: E402
from PyQt6.QtGui import QHelpEvent  # noqa: E402
from PyQt6.QtWidgets import QApplication, QLabel, QWidget  # noqa: E402

from core import i18n  # noqa: E402
from core.argyll_runner import ArgyllRunner  # noqa: E402
from core.settings import AppSettings  # noqa: E402
from tests._fontcheck import skip_without_fonts  # noqa: E402
from tests.helpers.languages import shipped_languages  # noqa: E402
from ui.light_styles import LIGHT_STYLESHEET  # noqa: E402

_LANGS = shipped_languages()
_LONG = "ColorMunki / i1Studio / ColorChecker Studio"


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _language_and_widgets_go_back(qapp):
    skip_without_fonts()
    before = i18n.current_language() if hasattr(i18n, "current_language") \
        else getattr(i18n, "_language", "en")
    old = {id(w) for w in QApplication.topLevelWidgets()}
    yield
    for w in QApplication.topLevelWidgets():
        if id(w) not in old:
            w.hide()
            w.deleteLater()
    qapp.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    i18n.set_language(before)


def _settle(qapp):
    for _ in range(8):
        qapp.processEvents()


def _settings(tmp_path):
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    s.set("custom_output_path", str(tmp_path))
    s.set("appearance", "light")
    return s


def _cut(root) -> list:
    """Every wrapped text of *root* that is lower than its lines need."""
    return [(w.height(), w.heightForWidth(w.width()), w.text()[:40])
            for w in root.findChildren(QLabel)
            if w.isVisible() and w.text() and w.wordWrap()
            and w.height() < w.heightForWidth(w.width())]


# -- 1. the option rows ----------------------------------------------------
def _row(qapp, custom=False, width=420):
    from ui.parameter_widget import ParameterWidget
    host = QWidget()
    host.setStyleSheet(LIGHT_STYLESHEET)
    pw = ParameterWidget({
        "tool": "printtarg", "flag": "-i", "type": "choice", "name": "Row",
        "label": "Row", "choices": ["i1", "CM"], "labels": ["i1Pro", _LONG],
        "default": "CM", "custom_dimensions": custom}, host)
    pw.make_compact()
    host.resize(width, 80)
    pw.setGeometry(0, 0, width, 60)
    host.show()
    _settle(qapp)
    return host, pw, (pw._custom_combo or pw._control)


def _hover(qapp, combo):
    at = QPoint(3, 3)
    qapp.sendEvent(combo, QHelpEvent(QEvent.Type.ToolTip, at,
                                     combo.mapToGlobal(at)))
    return combo.toolTip()


def _painted(combo, monkeypatch) -> str:
    """The text the closed box hands to the style."""
    from PyQt6.QtWidgets import QStyle, QStylePainter
    seen = []
    real = QStylePainter.drawControl

    def spy(self, element, opt):
        if element == QStyle.ControlElement.CE_ComboBoxLabel:
            seen.append(opt.currentText)
        return real(self, element, opt)
    monkeypatch.setattr(QStylePainter, "drawControl", spy)
    combo.grab()
    return seen[-1] if seen else ""


@pytest.mark.parametrize("custom", [False, True])
def test_a_long_entry_of_an_option_row(qapp, monkeypatch, custom):
    _host, pw, combo = _row(qapp, custom, width=420)
    assert combo.fontMetrics().horizontalAdvance(_LONG) > combo.width()
    assert _painted(combo, monkeypatch).endswith("…")
    assert _hover(qapp, combo) == _LONG
    # …and what the row stores and says is untouched.
    assert combo.currentText() == _LONG
    assert (combo.currentData(), pw.get_value()) == ("CM", "CM")
    heard = []
    pw.value_changed.connect(lambda *_: heard.append(pw.get_value()))
    combo.setCurrentIndex(0)
    assert heard == ["i1"]
    assert _painted(combo, monkeypatch) == "i1Pro"
    assert _hover(qapp, combo) == ""


def test_the_rows_own_tooltip_is_not_lost(qapp):
    _host, pw, combo = _row(qapp, width=420)
    pw.setToolTip("why this row is locked")
    assert _hover(qapp, combo) == f"{_LONG}\n\nwhy this row is locked"
    combo.setCurrentIndex(0)
    assert _hover(qapp, combo) == ""        # Qt asks the row then


def test_a_kept_tooltip_is_the_apps_own(qapp):
    """The Measure tab greys the filter box for a table chart, keeps its
    tooltip and puts it back. With a shortened entry chosen it kept that
    entry's text, and every later entry showed it on hover (review)."""
    from ui.widgets import SameSizeComboBox, own_tooltip
    box = SameSizeComboBox()
    long = "A very long entry that can never fit into a box this narrow"
    box.addItems([long, "short"])
    box.resize(120, 26)
    box.show()
    _settle(qapp)
    box._refresh_elide_tooltip()
    assert box.toolTip() == long
    kept = own_tooltip(box)
    assert kept == ""
    box.setToolTip("why it is greyed")
    assert own_tooltip(box) == "why it is greyed"
    box.setToolTip(kept)
    box.setCurrentIndex(1)
    box._refresh_elide_tooltip()
    assert box.toolTip() == ""
    box.close()


def test_code_that_puts_a_tooltip_back_asks_for_the_apps_own():
    """Every place that keeps the tooltip of controls among which a shortening
    list box can be."""
    import re
    from pathlib import Path
    ui = Path(__file__).resolve().parent.parent / "ui"
    for name in ("tabs/tab_measure.py", "fd9_measurement.py",
                 "dialogs/barbieri_panel.py", "dialogs/isis_panel.py",
                 "dialogs/layout_options_panel.py"):
        src = (ui / name).read_text(encoding="utf-8")
        assert "own_tooltip(" in src, name
        assert not re.search(r"isEnabled\(\),\s*(?:w|c|control)\.toolTip\(\)", src), name


@pytest.mark.parametrize("custom", [False, True])
def test_the_row_asks_for_the_room_it_always_did(qapp, custom):
    from ui.widgets import NoScrollComboBox
    host, _pw, combo = _row(qapp, custom)
    plain = NoScrollComboBox(combo.parentWidget())
    plain.setObjectName(combo.objectName())
    plain.setSizeAdjustPolicy(combo.sizeAdjustPolicy())
    for i in range(combo.count()):
        plain.addItem(combo.itemText(i))
    plain.show()
    _settle(qapp)
    assert combo.sizeHint() == plain.sizeHint()
    assert combo.minimumSizeHint() == plain.minimumSizeHint()


@pytest.mark.parametrize("at_the_edge", [False, True])
def test_the_open_list_is_whole_and_on_the_screen(qapp, at_the_edge):
    host, _pw, combo = _row(qapp, width=420)
    combo.model().item(0).setEnabled(False)
    area = combo.screen().availableGeometry()
    host.move(area.right() - 420 if at_the_edge else area.left() + 20,
              area.top() + 40)
    _settle(qapp)
    combo.showPopup()
    _settle(qapp)
    view = combo.view()
    shown = view.viewport().width()
    frame = view.window().geometry()
    ink = combo.model().item(0).foreground().color()
    combo.hidePopup()
    assert shown > view.fontMetrics().horizontalAdvance(_LONG)
    assert area.contains(frame), (frame, area)
    from PyQt6.QtGui import QPalette
    assert ink == combo.palette().color(QPalette.ColorGroup.Disabled,
                                        QPalette.ColorRole.Text)


def test_an_entry_that_is_whole_stays_whole(qapp, monkeypatch):
    """The advance of a text runs past its last letter; a pixel of that is no
    reason for an ellipsis."""
    from ui.widgets import SameSizeComboBox
    c = SameSizeComboBox()
    c.addItem("CIEDE2000（推奨）")
    fm = c.fontMetrics()
    ink = fm.tightBoundingRect(c.itemText(0))
    right = ink.x() + ink.width()
    assert not c._overflows(c.itemText(0), right)
    assert c._overflows(c.itemText(0), right - 1)


# -- 2. the translation tool -----------------------------------------------
@pytest.mark.parametrize("lang", _LANGS)
def test_the_translation_tool_at_its_smallest(qapp, tmp_path, lang):
    from ui.dialogs.translation_dialog import TranslationDialog
    i18n.set_language(lang)
    dlg = TranslationDialog(_settings(tmp_path))
    dlg.setStyleSheet(LIGHT_STYLESHEET + dlg.styleSheet())
    dlg.show()
    _settle(qapp)
    dlg.resize(10, 10)
    _settle(qapp)
    assert not _cut(dlg), (lang, dlg.size())
    dlg._lang_combo.setCurrentIndex(dlg._lang_combo.count() - 1)  # new language
    dlg._say("word " * 60)
    _settle(qapp)
    assert dlg._new_row.isVisible()
    assert not _cut(dlg), (lang, dlg.size())


# -- 3. the welcome window -------------------------------------------------
@pytest.mark.parametrize("lang", _LANGS)
def test_every_welcome_card_shows_its_whole_text(qapp, tmp_path, lang):
    """The card texts are translated when the module is imported, so each
    card is given this language's text by hand."""
    from ui.dialogs import welcome_dialog as wd
    i18n.set_language(lang)
    flows = [dict(w, title=i18n.tr(w["title"]),
                  subtitle=i18n.tr(w["subtitle"])) for w in wd.WORKFLOWS]
    old = wd.WORKFLOWS
    wd.WORKFLOWS = flows
    try:
        dlg = wd.WelcomeDialog(_settings(tmp_path), None, "light")
        dlg.setStyleSheet(LIGHT_STYLESHEET + dlg.styleSheet())
        dlg.show()
        _settle(qapp)
    finally:
        wd.WORKFLOWS = old
    for c in dlg._cards:
        assert not _cut(c), (lang, c._key)
    # …the rows stay even, and they are higher than the common height exactly
    # where a text would be cut at it (Japanese by a line, Russian by 4 px).
    heights = {c.height() for c in dlg._cards}
    assert len(heights) == 1, (lang, heights)
    for c in dlg._cards:
        c.setFixedHeight(dlg._tile_h)
        c.layout().activate()
    short = [c._key for c in dlg._cards if _cut(c)]
    assert (heights != {dlg._tile_h}) == bool(short), (lang, heights, short)
    if lang == "ja":
        assert short, "the texts this test is about were not laid out"


# -- 4. the tick boxes -----------------------------------------------------
def _whole(box):
    from ui.widgets import WrappingCheckBox
    if isinstance(box, WrappingCheckBox):
        return (box.height() >= box.heightForWidth(box.width())
                and box.width() >= box.minimumSizeHint().width())
    return box.width() >= box.minimumSizeHint().width()


@pytest.mark.parametrize("lang", _LANGS)
def test_the_patch_set_editors_tick_boxes(qapp, tmp_path, lang):
    from ui.dialogs.ti2_relayout_dialog import Ti2RelayoutDialog
    i18n.set_language(lang)
    s = _settings(tmp_path)
    dlg = Ti2RelayoutDialog(ArgyllRunner(s), s, None)
    dlg.setStyleSheet(LIGHT_STYLESHEET + dlg.styleSheet())
    dlg.show()
    _settle(qapp)
    boxes = (dlg._show_numbers_check, dlg._show_gap_check)
    assert all(_whole(b) for b in boxes), (
        lang, [(b.text(), b.size()) for b in boxes])
    if lang in ("en", "ja", "no", "pl", "sv", "zh_CN"):     # fitted before
        assert len({b.height() for b in boxes}) == 1
        assert boxes[0].height() < 2 * boxes[0].fontMetrics().height()


@pytest.mark.parametrize("lang", _LANGS)
def test_the_report_windows_tick_box_at_its_smallest(qapp, tmp_path, lang):
    from ui.dialogs.measurement_report_dialog import MeasurementReportDialog
    i18n.set_language(lang)
    dlg = MeasurementReportDialog(_settings(tmp_path), None)
    dlg.setStyleSheet(LIGHT_STYLESHEET + dlg.styleSheet())
    dlg.show()
    _settle(qapp)
    dlg.resize(10, 10)
    _settle(qapp)
    box = dlg._detail_check
    assert box.isVisible()
    assert _whole(box), (lang, box.text(), box.size())


# -- 5. the converters -----------------------------------------------------
@pytest.mark.parametrize("words", [0, 4, 8, 12, 16])
@pytest.mark.parametrize("key", ["ti1_to_i1p", "i1p_to_ti3", "i1p_to_ti1"])
def test_a_converter_is_never_too_narrow_for_its_text(qapp, tmp_path, key,
                                                      words):
    """Their texts are translated at import, so a language cannot be chosen
    here: texts of five lengths stand in for them (all 14 languages were
    measured with one process each)."""
    from ui.dialogs.tools_dialogs import build_tool_dialog
    s = _settings(tmp_path)
    dlg = build_tool_dialog(key, ArgyllRunner(s), s, None)
    dlg._body.setText(dlg._body.text() + " word" * words)
    dlg.setStyleSheet(LIGHT_STYLESHEET + dlg.styleSheet())
    dlg.show()
    _settle(qapp)
    dlg.resize(10, 10)
    _settle(qapp)
    assert not _cut(dlg), (key, dlg.size())


def test_a_guide_page_is_on_show_while_it_is_filled(qapp, tmp_path, monkeypatch):
    """Opened from the overview, the CMYK+N page got the height of the window
    instead of its text's: its last paragraphs were cut and there was nothing
    to scroll (also in 4.3.130). It happens in a real window only, measured on
    screen; offscreen the page is right either way. So this looks at the
    cause: the page was filled while it was hidden."""
    from ui.dialogs import welcome_dialog as W
    d = W.WelcomeDialog(_settings(tmp_path))
    d.show()
    _settle(qapp)
    seen = []
    colours = W.WelcomeDialog._apply_detail_text_colors
    monkeypatch.setattr(W.WelcomeDialog, "_apply_detail_text_colors",
                        lambda self: (seen.append(self._stack.currentIndex()), colours(self))[1])
    for wf in W.WORKFLOWS:
        d._stack.setCurrentIndex(0)
        seen.clear()
        d._on_card_clicked(wf["key"])
        assert seen and set(seen) == {1}, wf["key"]
        assert d._stack.currentIndex() == 1
    d.close()
