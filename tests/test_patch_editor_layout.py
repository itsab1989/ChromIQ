"""The patch set editor's window (4.3.142): every tool, shortcut and the drag
are there, the edges are in line, the tools say when they can act, and the
faults found while it was drawn stay fixed."""
from __future__ import annotations

from pathlib import Path

import pytest
from PyQt6.QtCore import QPoint, Qt, QTimer
from PyQt6.QtGui import QShortcut
from PyQt6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QMessageBox, QPushButton,
    QStyle, QStyleOptionButton,
)

CHART = (Path(__file__).parent / "fixtures/charts/prebuilt/pharmacist/rgb"
         "/i1pro/100x150/photocard600/photocard600.ti2")
TI1 = Path(__file__).parent / "fixtures" / "charts" / "cm_a4_480p_2pages.ti1"
TOOLS = {"colour", "darken", "lighten", "add", "remove", "cube", "first",
         "earlier", "later", "last"}
MAGENTA = "#ff4573"
LANGS = ["en", "de", "es", "fr", "it", "ja", "nl", "no", "pl", "pt", "ru",
         "sv", "uk", "zh_CN"]


@pytest.fixture
def editor(qtbot, monkeypatch):
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from ui.dialogs.ti2_relayout_dialog import Ti2RelayoutDialog

    def make():
        settings = AppSettings()
        dlg = Ti2RelayoutDialog(ArgyllRunner(settings), settings)
        monkeypatch.setattr(dlg, "_regenerate", lambda *a, **k: None)
        monkeypatch.setattr(dlg, "_confirm_discard", lambda: True)
        qtbot.addWidget(dlg)
        dlg.show()
        qtbot.waitExposed(dlg)
        return dlg
    return make


@pytest.fixture
def language():
    from core import i18n
    before = i18n.current_language()
    yield i18n.set_language
    i18n.set_language(before)


def _right(w, dlg):
    return w.mapTo(dlg, QPoint(w.width(), 0)).x()


def _on(dlg):
    return {n for n, b in dlg._tool_btns.items() if b.isEnabled()}


# ---------------------------------------------------------------- the window
def test_nothing_is_gone(editor):
    dlg = editor()
    assert set(dlg._tool_btns) == TOOLS
    dlg.resize(1280, 900)
    for w in (*dlg._tool_btns.values(), dlg._new_btn, dlg._load_btn,
              dlg._undo_btn, dlg._redo_btn, dlg._apply_btn, dlg._close_btn,
              dlg._window_tip, dlg._grid_tip, dlg._size_slider, dlg._info,
              dlg._show_numbers_check, dlg._show_gap_check, dlg._gap_h_spin,
              dlg._gap_v_spin, dlg._grid, dlg._stripe, dlg._mess_box):
        assert w.isVisible(), w
    assert dlg._grid.dragDropMode() == \
        QAbstractItemView.DragDropMode.InternalMove
    assert dlg._grid.selectionMode() == \
        QAbstractItemView.SelectionMode.ExtendedSelection
    keys = {s.key().toString() for s in dlg.findChildren(QShortcut)}
    assert {"F", "L", "Alt+Up", "Alt+Left", "Alt+Down", "Alt+Right",
            "Alt+Home", "Alt+End", "Ctrl+Y"} <= keys


@pytest.mark.parametrize("code", ["en", "de", "fr", "ru", "ja"])
def test_the_edges_are_in_line_at_every_size(qtbot, editor, language, code):
    language(code)
    dlg = editor()
    assert dlg._load_chart_from(CHART)
    for size in ((1000, 620), (1280, 775), (1440, 868), (1700, 1020)):
        dlg.resize(*size)
        qtbot.wait(30)
        edge = dlg.width() - 16
        for w in (dlg._close_btn, dlg._window_tip):
            assert _right(w, dlg) == edge, (size, w)
        frames = [b.parentWidget() for b in dlg._tool_btns.values()]
        # 2 px: the plain style of the suite needs a scroll bar at the
        # smallest size, wider than the margin it runs in.
        assert edge - 2 <= max(_right(f, dlg) for f in frames) <= edge, size
        for b in dlg._tool_btns.values():
            assert b.width() >= b.minimumSizeHint().width(), (size, b.text())
        # the patches stand in the middle of their frame
        m = dlg._grid.viewportMargins()
        gap = dlg._delegate.h_gap
        assert abs(m.left() - (m.right() + gap)) <= 1 and m.left() >= 9


def test_tools_are_offered_when_they_can_act(qtbot, editor):
    dlg = editor()
    assert _on(dlg) == {"add"}
    assert dlg._load_chart_from(CHART)
    assert _on(dlg) == {"add", "cube"}
    assert dlg._tool_btns["remove"].toolTip()        # it says why not
    dlg._grid.item(3).setSelected(True)
    assert _on(dlg) == TOOLS
    n = dlg._grid.count()
    qtbot.mouseClick(dlg._tool_btns["remove"], Qt.MouseButton.LeftButton)
    assert dlg._grid.count() == n - 1
    assert not dlg._tool_btns["remove"].isEnabled()
    assert str(n - 1) in dlg._grid_count_lbl.text()


def test_keys_and_buttons_move_a_patch(qtbot, editor):
    dlg = editor()
    assert dlg._load_chart_from(CHART)
    role = Qt.ItemDataRole.UserRole
    colour = dlg._grid.item(5).data(role)
    dlg._grid.item(5).setSelected(True)
    for s in dlg._grid.findChildren(QShortcut):
        if s.key().toString() == "F":
            s.activated.emit()
    assert dlg._grid.item(0).data(role) == colour
    last = dlg._grid.count() - 1
    for name, place in (("later", 1), ("earlier", 0), ("last", last),
                        ("earlier", last - 1), ("later", last), ("first", 0)):
        qtbot.mouseClick(dlg._tool_btns[name], Qt.MouseButton.LeftButton)
        assert dlg._grid.item(place).data(role) == colour, name


def test_return_presses_what_it_always_pressed(editor):
    assert editor()._load_btn.isDefault()


@pytest.mark.parametrize("mode", ["light", "dark", "neutral"])
def test_apply_takes_its_label_colour_from_the_shared_rule(mode):
    """One rule for the text on every filled button of the app."""
    from ui.dialogs.patch_editor_layout import main_button_qss
    from ui.widgets import primary_label
    assert f" color: {primary_label(mode)};" in main_button_qss(mode)


# ------------------------------------------- the faults found on the way
@pytest.mark.parametrize("change", ["darken", "set colour"])
def test_a_recoloured_patch_keeps_its_size(editor, monkeypatch, change):
    from PyQt6.QtGui import QColor
    from PyQt6.QtWidgets import QColorDialog
    dlg = editor()
    assert dlg._load_chart_from(CHART)
    dlg._set_swatch_size(90)
    dlg._grid.item(2).setSelected(True)
    if change == "darken":
        dlg._transform_selection(0.9)
    else:
        monkeypatch.setattr(QColorDialog, "getColor",
                            staticmethod(lambda *a, **k: QColor("#336699")))
        dlg._set_patch_colour()
    assert dlg._grid.item(2).icon().availableSizes()[0].width() == 90


@pytest.mark.parametrize("move", ["_move_front", "_move_up", "_move_down",
                                  "_move_back"])
def test_moved_patches_are_numbered_and_counted(editor, move):
    """They kept their old numbers, and the head said 3 patches too few."""
    dlg = editor()
    assert dlg._load_chart_from(CHART)
    n = dlg._grid.count()
    for row in (10, 11, 12):
        dlg._grid.item(row).setSelected(True)
    getattr(dlg, move)()
    assert [dlg._grid.item(i).text() for i in range(n)] == \
        [str(i + 1) for i in range(n)]
    assert f"{n} patches" in dlg._info.text()


def test_the_colour_window_has_a_translated_title(editor, monkeypatch,
                                                  language):
    from PyQt6.QtGui import QColor
    from PyQt6.QtWidgets import QColorDialog
    language("de")
    dlg = editor()
    assert dlg._load_chart_from(CHART)
    dlg._grid.item(2).setSelected(True)
    seen = []

    def ask(_initial, _parent, title, *_a, **_k):
        seen.append(title)
        return QColor()
    monkeypatch.setattr(QColorDialog, "getColor", staticmethod(ask))
    dlg._set_patch_colour()
    assert seen == ["Messfeldfarbe"]


def test_a_ti1_says_its_number_of_patches_once(editor):
    dlg = editor()
    assert dlg._load_chart_from(TI1)
    said = str(dlg._grid.count()) + " patch"
    assert dlg._info.text().count(said) == 1, dlg._info.text()


def test_no_word_about_spacers_after_a_change(editor, tmp_path):
    """The hidden page render used to answer every change with "0 spacers on
    this page ... Spacers mode": a mode this window does not offer."""
    from types import SimpleNamespace

    from PIL import Image
    dlg = editor()
    assert dlg._load_chart_from(CHART)
    dlg._status.setText("Removed 1 patch.")
    page = tmp_path / "page_01.tif"
    Image.new("RGB", (60, 90), "white").save(page)
    dlg._on_regen_done(SimpleNamespace(ti2=CHART, tiffs=[page], bw_tiffs=[],
                                       twin_tiffs=[], spacer_tiffs=[]))
    assert dlg._status.text() == "Removed 1 patch."


def test_the_window_names_only_what_it_shows(editor):
    """Buttons and both (i) texts: no Up / Down, no place that is gone."""
    dlg = editor()
    dlg.resize(1280, 900)
    texts = {b.text() for b in dlg.findChildren(QPushButton) if b.isVisible()}
    assert {"Earlier", "Later"} <= texts and not {"Up", "Down"} & texts
    for tip in (dlg._window_tip, dlg._grid_tip):
        body = tip._body
        assert body and "—" not in body
        for name in ("Colour", "Order", "Patch set", "Earlier"):
            if tip is dlg._grid_tip or name != "Earlier":
                assert f"“{name}”" in body
        for gone in ("Up”", "Down”", "below the grid", "under the grid"):
            assert gone not in body, (gone, body)


# ------------------------------------------- the windows opened from it
def _modal_seen(open_it, first=lambda _w: None):
    """What the window *open_it* opens looks like: the colour of its default
    button and of its ticks."""
    seen = {}

    def pixel(w, x, y):
        img = w.grab().toImage()
        r = img.devicePixelRatio()
        return img.pixelColor(int(x * r), int(y * r)).name()

    def look():
        w = QApplication.activeModalWidget()
        first(w)
        try:
            for b in w.findChildren(QPushButton):
                if b.isVisible() and b.isDefault():
                    seen["default"] = pixel(b, 2, 2)
            for c in w.findChildren(QCheckBox):
                if c.isVisible() and c.isChecked():
                    o = QStyleOptionButton()
                    c.initStyleOption(o)
                    at = c.style().subElementRect(
                        QStyle.SubElement.SE_CheckBoxIndicator, o, c).center()
                    seen["tick"] = pixel(c, at.x(), at.y())
        finally:
            w.reject()
    QTimer.singleShot(150, look)
    open_it()
    return seen


@pytest.mark.parametrize("mode", ["light", "dark", "neutral"])
def test_the_windows_opened_from_the_editor_wear_its_accent(
        qtbot, monkeypatch, mode):
    """Save chart as, the questions and the messages came with the app's blue
    tick and its plain main button. Neutral has no accent colour at all."""
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from ui import theme
    from ui.dialogs.ti2_relayout_dialog import Ti2RelayoutDialog
    from ui.warning_sign import warn
    from ui.widgets import restyle_for_mode
    settings = AppSettings()
    dlg = Ti2RelayoutDialog(ArgyllRunner(settings), settings)
    monkeypatch.setattr(dlg, "_regenerate", lambda *a, **k: None)
    qtbot.addWidget(dlg)
    dlg.show()
    assert dlg._load_chart_from(CHART)
    restyle_for_mode(dlg, mode)
    want = theme.accent_for(MAGENTA, mode)
    saveas = _modal_seen(dlg._prompt_save_as_name)
    assert saveas["default"] == saveas["tick"] == want
    place = _modal_seen(lambda: dlg._place_patches_into_grid(
        [(1.0, 2.0, 3.0)], "x"))
    assert place["default"] == want
    assert _modal_seen(lambda: warn(dlg, "a", "b"))["default"] == want
    # and a careful answer stays plain (main.py's filter marks it on Show)
    from ui.default_button import mark_safe_buttons
    careful = _modal_seen(dlg._prompt_apply_action, mark_safe_buttons)
    assert careful["default"] != want


@pytest.mark.parametrize("code", LANGS)
def test_the_crowded_colours_question_cuts_no_button(editor, monkeypatch,
                                                     language, code):
    """German: the last button of the first row ran out of the window."""
    language(code)
    dlg = editor()
    assert dlg._load_chart_from(CHART)
    out, seen = [], []

    def fake_exec(box):
        box.show()
        for _ in range(6):
            QApplication.processEvents()
        for b in box.findChildren(QPushButton):
            if b.isVisible():
                seen.append(b.text())
                if b.visibleRegion().boundingRect() != b.rect():
                    out.append(b.text())
        box.hide()
        return 0
    monkeypatch.setattr(QMessageBox, "exec", fake_exec)
    dlg._resolve_existing_overlap(list(dlg._program_from_grid()[:5]))
    assert len(seen) == 5 and not out, (code, seen, out)


def test_buttons_in_rows_never_run_out_of_their_window(qtbot):
    """The same fault for any width of the buttons: the room was counted 14 px
    too wide, so in some languages one button too many went into a row."""
    from PyQt6.QtWidgets import QWidget
    from ui.widgets import (
        arrange_message_box_buttons, keep_message_box_inside_the_work_area,
    )
    out = []
    for letters in range(8, 60):
        parent = QWidget()
        qtbot.addWidget(parent)
        box = QMessageBox(parent)
        box.setText("Two patches that are almost the same colour")
        box.setInformativeText("measure almost the same thing. " * 12)
        buttons = [box.addButton(f"{i} " + "i" * letters,
                                 QMessageBox.ButtonRole.AcceptRole)
                   for i in range(5)]
        keep_message_box_inside_the_work_area(box)
        arrange_message_box_buttons(box, buttons, buttons[0])
        box.show()
        for _ in range(4):
            QApplication.processEvents()
        out += [(letters, b.text()[:1]) for b in box.findChildren(QPushButton)
                if b.isVisible()
                and (b.width() < b.sizeHint().width()
                     or b.visibleRegion().boundingRect() != b.rect())]
        box.hide()
    assert not out
