"""4.3.138, a walk through the release: the look switched while a tool window
is open left parts of it in the old look, and four small texts were wrong."""
import pytest
from PyQt6.QtWidgets import QDialog, QPushButton, QVBoxLayout

from core import i18n
from ui import theme
from ui.styles import SPEC_GREEN, SPEC_MAGENTA
from ui.widgets import (NoScrollDoubleSpinBox, apply_themed_icons, fit_button_width,
                        make_browse_button, restyle_for_mode, tint_dialog_primary)

MODES = ("light", "neutral", "dark")


def _pixels(btn):
    return btn.icon().pixmap(20, 20).toImage()


@pytest.mark.parametrize("first", MODES)
@pytest.mark.parametrize("then", MODES)
def test_the_main_button_follows_the_look(qtbot, monkeypatch, first, then):
    def button(mode):
        monkeypatch.setattr(theme, "active_mode", lambda: mode)
        dlg = QDialog()
        qtbot.addWidget(dlg)
        btn = QPushButton("Start session", dlg)
        btn.setObjectName("primary")
        QVBoxLayout(dlg).addWidget(btn)
        fit_button_width(btn)
        tint_dialog_primary(dlg, SPEC_GREEN)
        return dlg, btn
    dlg, btn = button(first)
    other_dlg, fresh = button(then)
    restyle_for_mode(dlg, then)
    assert btn.styleSheet() == fresh.styleSheet()
    assert btn.styleSheet().count("/*tint*/") == 1
    assert "min-width" in btn.styleSheet()


def test_a_button_greyed_out_since_keeps_its_grey(qtbot):
    dlg = QDialog()
    qtbot.addWidget(dlg)
    btn = QPushButton("Go", dlg)
    btn.setObjectName("primary")
    tint_dialog_primary(dlg, SPEC_GREEN)
    btn.setStyleSheet("QPushButton { color: grey; }")
    restyle_for_mode(dlg, "neutral")
    assert btn.styleSheet() == "QPushButton { color: grey; }"


def test_rules_added_after_the_tint_stay_last(qtbot, monkeypatch):
    """A button that is not ready yet: its rules win over the tint."""
    dlg = QDialog()
    qtbot.addWidget(dlg)
    btn = QPushButton("Done", dlg)
    btn.setObjectName("primary")
    monkeypatch.setattr(theme, "active_mode", lambda: "light")
    tint_dialog_primary(dlg, SPEC_GREEN)
    quiet = "QPushButton { background: transparent; }"
    btn.setStyleSheet(btn.styleSheet() + quiet)
    light = btn.styleSheet()
    restyle_for_mode(dlg, "neutral")
    assert btn.styleSheet() != light
    assert btn.styleSheet().endswith(quiet)


def test_a_tinted_folder_button_follows_the_look(qtbot, monkeypatch):
    dlg = QDialog()
    qtbot.addWidget(dlg)
    monkeypatch.setattr(theme, "active_mode", lambda: "light")
    btn = make_browse_button(dlg, color=SPEC_MAGENTA)
    light = _pixels(btn)
    monkeypatch.setattr(theme, "active_mode", lambda: "neutral")
    apply_themed_icons(dlg)
    assert _pixels(btn) != light
    assert _pixels(btn) == _pixels(make_browse_button(dlg, color=SPEC_MAGENTA))
    monkeypatch.setattr(theme, "active_mode", lambda: "light")
    apply_themed_icons(dlg)
    assert _pixels(btn) == light


@pytest.mark.parametrize("lang, text", [("en", "0.60"), ("de", "0,60"),
                                        ("fr", "0,60"), ("ja", "0.60")])
def test_a_number_field_has_the_decimal_mark_of_chromiq_s_language(qtbot, lang, text):
    try:
        i18n.set_language(lang)
        box = NoScrollDoubleSpinBox()
        qtbot.addWidget(box)
        box.setDecimals(2)
        box.setValue(0.6)
        assert box.text() == text
        for typed in ("0.75", "0,75"):
            assert box.valueFromText(typed) == 0.75
    finally:
        i18n.set_language("en")


def test_the_log_counts_the_strips_of_the_whole_chart():
    from workflow.chart_creator import _engine_summary_log_line as line
    # 7, 7 and 2 strips: the layout itself names the last page's 2
    assert "240 patches (15×16), 3 pages" in line(240, 15, 2, 3, 1)
    assert "525 patches (25×21), 1 page" in line(525, 25, 21, 1, 1)


def test_the_trend_note_has_no_line_through_it(qtbot):
    from PyQt6.QtGui import QFont
    from ui.dialogs.measurement_report_dialog import _TrendChart
    c = _TrendChart()
    qtbot.addWidget(c)
    c._dark = False
    c.resize(900, 150)
    with_note = c.grab().toImage()
    c.empty_reason = lambda: ""
    bare = c.grab().toImage()
    r = with_note.devicePixelRatio()
    x, h = int(470 * r), with_note.height()
    # the bare graph has its middle line in that column; the note's has a gap
    mid = [y for y in range(int(h * .4), int(h * .65))
           if bare.pixelColor(x, y).lightness() < 250]
    assert mid
    # left of the sentence the line is still there
    left = int(60 * r)
    assert any(with_note.pixelColor(left, y).lightness() < 250 for y in mid)
    # in the 6 px the sentence keeps free on its left, nothing is drawn
    font = QFont()
    font.setPixelSize(10)
    from PyQt6.QtCore import QRectF, Qt
    from PyQt6.QtGui import QPainter, QImage
    img = QImage(10, 10, QImage.Format.Format_ARGB32)
    p = QPainter(img)
    p.setFont(font)
    del c.empty_reason
    said = p.boundingRect(QRectF(50, 0, 900 - 72, 100),
                          Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                          c.empty_reason())
    p.end()
    free = int((said.left() - 3) * r)
    assert all(with_note.pixelColor(free, y).lightness() >= 250 for y in mid)


@pytest.mark.parametrize("mode", MODES)
def test_the_rule_under_a_heading_shows_the_step_in_every_look(qtbot, monkeypatch, mode):
    from PyQt6.QtWidgets import QWidget
    from ui.tab_header import dialog_masthead
    monkeypatch.setattr(theme, "active_mode", lambda: mode)
    host = QWidget()
    qtbot.addWidget(host)
    assert dialog_masthead(host, "MEASURE", "Title", accent=SPEC_GREEN)[2].step() == 3


def test_a_length_field_is_built_without_an_error(qtbot, capfd):
    """The base asks for its text while it is built, before the field knows
    its unit: an error in a Qt slot, which ends the app outside of a test."""
    from ui.dialogs.length_units import LEN_IN, LengthSpinBox
    box = LengthSpinBox()
    qtbot.addWidget(box)
    box.setDecimals(2)
    box.setMaximum(1000)
    box.setValue(25.4)
    assert box.text() == "25.40"
    assert box._len_unit != LEN_IN
    assert "AttributeError" not in capfd.readouterr().err


@pytest.mark.parametrize("mode,ground", [("light", "#f7f4ef"), ("neutral", None),
                                         ("dark", None)])
def test_a_box_in_a_window_opened_in_light_is_cream(qtbot, monkeypatch, mode, ground):
    """The same ground as after a switch back to Light; the others unchanged."""
    from PyQt6.QtWidgets import QApplication, QGroupBox
    from ui.widgets import GroupBoxSurfaceFilter
    app = QApplication.instance()
    monkeypatch.setattr(theme, "active_mode", lambda: mode)

    def paint(with_filter):
        dlg = QDialog()
        qtbot.addWidget(dlg)
        # a sheet of the window's own: it is what takes the ground away at polish
        dlg.setStyleSheet("QDialog { background: #eeece8; }"
                          "QGroupBox { border: 1px solid #808080; }")
        box = QGroupBox("Group", dlg)
        QVBoxLayout(dlg).addWidget(box)
        dlg.resize(240, 160)
        keep = GroupBoxSurfaceFilter(app) if with_filter else None
        if keep is not None:
            app.installEventFilter(keep)
        try:
            dlg.show()
            qtbot.waitExposed(dlg)
        finally:
            if keep is not None:
                app.removeEventFilter(keep)
        im = dlg.grab().toImage()
        at = box.geometry().center() * im.devicePixelRatio()
        return im.pixelColor(at.toPoint() if hasattr(at, "toPoint") else at).name()
    if ground:
        assert paint(True) == ground
    else:
        assert paint(True) != "#f7f4ef"
