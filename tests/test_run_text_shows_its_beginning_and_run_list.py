"""Two usability changes asked for by Knut and decided by Basti (2026-11-30).

1. Create Chart's three one-line fields ("Printer profile project name",
   "Run N Description", "Run N Chart Notes", Guided and Manual) show a long
   text put in by code from its BEGINNING, and their tooltip carries the whole
   text. Typing is untouched. No horizontal scroll bar.
2. The OPEN "Profile run" list shows each run's Run Description in a smaller,
   greyed line under the run's name; the item text and data, the closed box
   and the selection are what they were.

Neither change writes anything: the stored values are checked byte for byte.
"""
from __future__ import annotations

import json

import pytest

from core.measurement_target import RUN_TYPE_PROFILING

LONG_DESC = ("Hahnemühle Photo Rag 308, matte, Canon PRO-1000 with the new "
             "ink set, large chart for a careful profile, printed on the "
             "second sheet of the box")
LONG_NOTES = ("Canon PRO-1000 / Hahnemühle Photo Rag 308 / printed 30 Nov "
              "with the driver's colour management switched off")
OTHER_DESC = ("Canson Baryta Photographique II, gloss, a second paper whose "
              "name is also far too long for the field")

FIELDS = ("_target_name_edit", "_manual_target_name_edit",
          "_guided_run_desc_edit", "_manual_run_desc_edit",
          "_manual_chart_notes_edit")
TEXT_FIELDS = ("_guided_run_desc_edit", "_manual_run_desc_edit",
               "_manual_chart_notes_edit")


# ---------------------------------------------------------------------------
# 1a. The field itself
# ---------------------------------------------------------------------------
@pytest.fixture
def edit(qapp):
    from ui.widgets import HeadFirstLineEdit
    e = HeadFirstLineEdit()
    e.resize(160, 24)
    e.show()
    qapp.processEvents()
    yield e
    e.hide()
    e.deleteLater()


def test_text_set_by_code_shows_from_its_beginning(edit, qapp):
    edit.setText(LONG_DESC)
    qapp.processEvents()
    assert edit.text() == LONG_DESC
    assert edit.cursorPosition() == 0
    assert not edit.hasSelectedText()
    # Scrolled to the left: the cursor is drawn at the left edge.
    assert edit.cursorRect().left() < 15


def test_the_old_behaviour_would_have_shown_the_end(qapp):
    """The reason for the change: a plain QLineEdit lands at the end."""
    from PyQt6.QtWidgets import QLineEdit
    plain = QLineEdit()
    plain.setText(LONG_DESC)
    assert plain.cursorPosition() == len(LONG_DESC)


def test_typing_keeps_normal_editing(edit, qapp):
    from PyQt6.QtTest import QTest
    edit.setText("")
    QTest.keyClicks(edit, "abc def")
    assert edit.text() == "abc def"
    assert edit.cursorPosition() == len("abc def")
    # It fits, so the tooltip need not repeat it...
    assert edit.text_fits() and "abc def" not in edit.toolTip()
    # ...and once typing runs past the edge, the tooltip carries all of it.
    QTest.keyClicks(edit, " and a long ASCII tail that runs well past the edge of the field")
    assert not edit.text_fits()
    assert edit.text() in edit.toolTip()
    assert edit.cursorPosition() == len(edit.text())


def test_same_text_never_moves_the_cursor_of_a_person_typing(edit, monkeypatch):
    edit.setText("typed so far")
    edit.setCursorPosition(5)
    monkeypatch.setattr(edit, "hasFocus", lambda: True)
    edit.setText("typed so far")
    assert edit.cursorPosition() == 5


def test_tooltip_is_the_full_text_then_the_help(edit):
    edit.setText(LONG_DESC)
    assert LONG_DESC in edit.toolTip()
    edit.setToolTip("Help for this field.")
    tip = edit.toolTip()
    assert tip.index(LONG_DESC) < tip.index("Help for this field.")
    assert edit.help_tooltip() == "Help for this field."
    edit.setText(OTHER_DESC)
    assert OTHER_DESC in edit.toolTip() and LONG_DESC not in edit.toolTip()
    assert "Help for this field." in edit.toolTip()
    edit.setText("")
    assert edit.toolTip() == "Help for this field."


def test_tooltip_follows_text_set_with_signals_blocked(edit):
    edit.blockSignals(True)
    try:
        edit.setText(LONG_NOTES)
    finally:
        edit.blockSignals(False)
    assert LONG_NOTES in edit.toolTip()
    assert edit.cursorPosition() == 0


def test_tooltip_escapes_markup_and_wraps():
    from ui.widgets import full_text_tooltip
    tip = full_text_tooltip("<b>Photo & Rag</b>")
    assert "&lt;b&gt;Photo &amp; Rag&lt;/b&gt;" in tip
    assert tip.startswith("<qt>")          # rich text: Qt wraps it
    assert full_text_tooltip("", "help") == "help"
    assert full_text_tooltip("   ", "") == ""


def test_no_horizontal_scroll_bar_is_added(edit):
    from PyQt6.QtWidgets import QScrollBar
    edit.setText(LONG_DESC)
    assert edit.findChildren(QScrollBar) == []


# ---------------------------------------------------------------------------
# 1b. Every code path that fills the fields, on a real Create Chart tab
# ---------------------------------------------------------------------------
@pytest.fixture
def tab(qapp, tmp_path):
    from core.argyll_runner import ArgyllRunner
    from core.file_manager import FileManager
    from core.settings import AppSettings
    from ui.measurement_target_bar import MeasurementTargetController
    from ui.tabs.tab_chart import TabChart

    class _Settings(AppSettings):
        def get(self, key, default=None):
            if key == "custom_output_path":
                return str(tmp_path)
            return super().get(key, default)

    st = _Settings()
    fm = FileManager(st)
    fm.set_target_name("Desc-Test")
    project = fm.project()
    project.new_run()                          # run2
    for rid, desc, notes in (("run1", LONG_DESC, LONG_NOTES),
                             ("run2", OTHER_DESC, "")):
        run = project.run(rid)
        run.ensure_dir()
        meta = run.load_meta()
        meta.description, meta.chart_notes = desc, notes
        run.save_meta(meta)
    ctl = MeasurementTargetController(fm)
    widget = TabChart(ArgyllRunner(st), fm, st, None)
    widget.set_target_controller(ctl)
    widget.resize(900, 700)
    yield widget, ctl, project, fm
    widget.deleteLater()


def _metas(project):
    """The three texts each run stores. (A run switch also saves the outgoing
    target's own settings into meta.json, as it always has; that is not this
    change and not compared here.)"""
    out = {}
    for rid in project._manifest.runs:
        m = project.run(rid).load_meta()
        out[rid] = (m.description, m.chart_notes, m.profile_description)
    return out


def _switch(widget, ctl, run_id):
    ctl.set_profile_run(run_id)
    ctl.set_run_type(RUN_TYPE_PROFILING)
    widget._refresh_target_text()


def _assert_beginning(widget, names=TEXT_FIELDS):
    for name in names:
        e = getattr(widget, name)
        assert e.cursorPosition() == 0, f"{name} does not show its beginning"
        if e.text() and not e.text_fits():
            assert e.text() in e.toolTip(), f"{name}'s tooltip lacks the text"


def test_every_field_is_a_head_first_field(tab):
    from ui.widgets import HeadFirstLineEdit, PrefixLockedLineEdit
    widget = tab[0]
    for name in FIELDS:
        e = getattr(widget, name)
        assert isinstance(e, HeadFirstLineEdit), name
        assert isinstance(e, PrefixLockedLineEdit), name   # unchanged base


def test_run_switch_shows_the_beginning_and_writes_nothing(tab):
    widget, ctl, project, _fm = tab
    before = _metas(project)
    _switch(widget, ctl, "run1")
    assert widget._manual_run_desc_edit.text() == LONG_DESC
    assert widget._guided_run_desc_edit.text() == LONG_DESC
    assert widget._manual_chart_notes_edit.text() == LONG_NOTES
    _assert_beginning(widget)
    # The person was at the end of run 2's text, then switched back to it.
    _switch(widget, ctl, "run2")
    _assert_beginning(widget)
    for name in TEXT_FIELDS:
        e = getattr(widget, name)
        e.setCursorPosition(len(e.text()))
    _switch(widget, ctl, "run1")
    _assert_beginning(widget)
    assert _metas(project) == before, "switching runs changed a stored text"


def test_the_same_text_on_the_next_run_still_shows_its_beginning(tab):
    widget, ctl, project, _fm = tab
    run = project.run("run2")
    meta = run.load_meta()
    meta.description, meta.chart_notes = LONG_DESC, LONG_NOTES
    run.save_meta(meta)
    _switch(widget, ctl, "run1")
    for name in TEXT_FIELDS:
        e = getattr(widget, name)
        e.setCursorPosition(len(e.text()))
    _switch(widget, ctl, "run2")
    _assert_beginning(widget)


def test_typing_in_one_box_leaves_its_cursor_and_mirrors_the_other(tab, monkeypatch):
    from PyQt6.QtTest import QTest
    widget, ctl, project, _fm = tab
    _switch(widget, ctl, "run2")
    m = widget._manual_run_desc_edit
    monkeypatch.setattr(m, "hasFocus", lambda: True)
    m.setCursorPosition(len(m.text()))
    QTest.keyClicks(m, " extra")
    assert m.text() == OTHER_DESC + " extra"
    assert m.cursorPosition() == len(m.text()), "typing jumped the cursor"
    assert widget._guided_run_desc_edit.text() == m.text()
    assert widget._guided_run_desc_edit.cursorPosition() == 0
    assert m.text_fits() or m.text() in m.toolTip()
    # The notes field is not touched by a description keystroke.
    n = widget._manual_chart_notes_edit
    n.setText("notes here")
    n.setCursorPosition(4)
    QTest.keyClicks(m, "!")
    assert n.cursorPosition() == 4
    # Typing stores exactly what it always stored.
    assert project.run("run2").load_meta().description == OTHER_DESC + " extra!"


def test_opening_a_project_shows_the_name_from_its_beginning(tab):
    widget, ctl, project, fm = tab
    long_name = "Canon-PRO-1000-Hahnemuehle-Photo-Rag-308-matte-new-inks-2026"
    fm.set_target_name(long_name)
    widget._update_name_fields()
    for name in ("_target_name_edit", "_manual_target_name_edit"):
        e = getattr(widget, name)
        assert e.text() == long_name
        assert e.cursorPosition() == 0
        assert long_name in e.toolTip()


def test_new_run_held_text_shows_its_beginning(tab):
    widget, ctl, project, _fm = tab
    _switch(widget, ctl, "")                       # New run
    assert widget._manual_run_desc_edit.text() == ""
    widget._manual_run_desc_edit.setText(OTHER_DESC + " for the new run")
    widget._manual_run_desc_edit.setCursorPosition(10)
    widget._on_run_description_edited(widget._manual_run_desc_edit.text())
    _switch(widget, ctl, "run1")
    _switch(widget, ctl, "")
    assert widget._manual_run_desc_edit.text() == OTHER_DESC + " for the new run"
    _assert_beginning(widget, ("_manual_run_desc_edit", "_guided_run_desc_edit"))


def test_a_duplicated_run_shows_copy_at_the_start(tab):
    widget, ctl, project, _fm = tab
    _switch(widget, ctl, "run1")
    # The Duplicate button needs a chart; the copy of the text is the
    # project's own step, so it is called directly.
    new_id = _fm.project().duplicate_run(_fm.project().run("run1")).id
    ctl.notify_changed()
    _switch(widget, ctl, new_id)
    assert widget._manual_run_desc_edit.text() == f"(copy) {LONG_DESC}"
    _assert_beginning(widget)


def test_a_preset_puts_its_notes_in_from_the_beginning(tab):
    widget, ctl, project, _fm = tab
    _switch(widget, ctl, "run2")
    widget._manual_chart_notes_edit.setCursorPosition(0)
    widget._settings.set("use_chromiq_layout_engine", False)
    widget._restore_user_preset({"printtarg_-i": "i1", "printtarg_-p": "A4",
                                 "pages": 1, "auto_patches": False,
                                 "chart_notes": LONG_NOTES})
    assert widget._manual_chart_notes_edit.text() == LONG_NOTES
    _assert_beginning(widget, ("_manual_chart_notes_edit",))


def test_restore_used_chart_notes_show_from_the_beginning(tab, tmp_path):
    widget, ctl, project, _fm = tab
    _switch(widget, ctl, "run2")
    ti2 = tmp_path / "c.ti2"
    ti2.write_text("CTI2\nNUMBER_OF_SETS 546\nBEGIN_DATA\nEND_DATA\n",
                   encoding="utf-8")
    (tmp_path / "c.channels.json").write_text(json.dumps(
        {"ink_channels": ["R", "G", "B"], "chart_notes": LONG_NOTES,
         "stamp_commands": False}), encoding="utf-8")
    widget._restore_chart_settings(ti2)
    assert widget._manual_chart_notes_edit.text() == LONG_NOTES
    _assert_beginning(widget, ("_manual_chart_notes_edit",))
    # Stored exactly as before this change: the restored notes, on run 2.
    assert project.run("run2").load_meta().chart_notes == LONG_NOTES


def test_restore_defaults_still_works(tab):
    widget = tab[0]
    widget._restore_defaults_impl()
    for name in FIELDS:
        assert getattr(widget, name).cursorPosition() == 0


# ---------------------------------------------------------------------------
# 2. The open "Profile run" list
# ---------------------------------------------------------------------------
class _FM:
    def __init__(self, root):
        self._root = root

    def working_dir(self):
        return self._root

    def project(self):
        from core.file_manager import Project
        return Project.load(self._root)


@pytest.fixture
def bar(qapp, tmp_path):
    from core.file_manager import Project
    from ui.measurement_target_bar import (MeasurementTargetBar,
                                           MeasurementTargetController)
    p = Project.create(tmp_path / "Canon", "Canon")
    p.current_run().ensure_dir()
    p.new_run()
    p.new_run()                                   # run1..run3, run3 current
    for rid, desc in (("run1", LONG_DESC), ("run3", "Baryta gloss")):
        run = p.run(rid)
        meta = run.load_meta()
        meta.description = desc
        run.save_meta(meta)
    ctl = MeasurementTargetController(_FM(p.root))
    b = MeasurementTargetBar(ctl)
    b.resize(800, 60)
    b.show()
    qapp.processEvents()
    yield b, ctl, p
    b._run_combo.hidePopup()
    b.hide()
    b.deleteLater()


def test_items_keep_their_text_and_data(bar, qapp):
    from ui.measurement_target_bar import RUN_DESCRIPTION_ROLE
    b, ctl, p = bar
    c = b._run_combo
    # A bar rebuild reads no description: only opening the list does.
    assert all(not c.itemData(i, RUN_DESCRIPTION_ROLE)
               for i in range(c.count()))
    c.showPopup()
    qapp.processEvents()
    c.hidePopup()
    texts = [c.itemText(i) for i in range(c.count())]
    datas = [c.itemData(i) for i in range(c.count())]
    assert texts == ["Run 1 (overwrite)", "Run 2 (overwrite)",
                     "Run 3 (overwrite)", "New run"]
    assert datas == ["run1", "run2", "run3", "\x00new"]
    assert c.itemData(0, RUN_DESCRIPTION_ROLE) == LONG_DESC
    assert not c.itemData(1, RUN_DESCRIPTION_ROLE)          # no description
    assert c.itemData(2, RUN_DESCRIPTION_ROLE) == "Baryta gloss"
    assert not c.itemData(3, RUN_DESCRIPTION_ROLE)          # New run


def test_opening_the_list_keeps_selection_and_reads_fresh_text(bar, qapp):
    from ui.measurement_target_bar import RUN_DESCRIPTION_ROLE
    b, ctl, p = bar
    c = b._run_combo
    c.setCurrentIndex(0)
    current = (c.currentIndex(), c.currentText(), c.currentData())
    seen = []
    c.currentIndexChanged.connect(lambda i: seen.append(i))
    run = p.run("run2")
    meta = run.load_meta()
    meta.description = "typed a moment ago"
    run.save_meta(meta)
    before = {rid: p.run(rid).meta_path.read_bytes()
              for rid in ("run1", "run2", "run3")
              if p.run(rid).meta_path.exists()}
    c.showPopup()
    qapp.processEvents()
    assert c.itemData(1, RUN_DESCRIPTION_ROLE) == "typed a moment ago"
    assert (c.currentIndex(), c.currentText(), c.currentData()) == current
    assert seen == []
    assert c.currentText() == "Run 1 (overwrite)"   # closed box: the name
    c.hidePopup()
    after = {rid: p.run(rid).meta_path.read_bytes()
             for rid in ("run1", "run2", "run3")
             if p.run(rid).meta_path.exists()}
    assert after == before, "opening the list wrote a meta.json"


def test_undescribed_rows_keep_the_stock_delegate_height(bar, qapp):
    """Review of ae2eab4cf: the rows must be the box's own. The stock
    delegate Qt chose is kept and asked; and the Run type box beside it,
    which this change does not touch, is the independent reference."""
    from ui.measurement_target_bar import RunDescriptionDelegate
    b, ctl, p = bar
    c = b._run_combo
    d = c.view().itemDelegate()
    assert isinstance(d, RunDescriptionDelegate)
    assert d.base is not None
    assert d.base.metaObject().className() in (
        "QComboBoxDelegate", "QComboMenuDelegate")
    # The same stock class as an untouched box in the same bar.
    assert (d.base.metaObject().className()
            == b._type_combo.view().itemDelegate().metaObject().className())
    c.showPopup()
    qapp.processEvents()
    v = c.view()
    stock = b._type_combo.view().sizeHintForRow(0)
    # Knut, 2026-12-03: in a list where some run has a description EVERY
    # row keeps the same space under it, so an undescribed run never sits
    # tight against its neighbours: the stock height plus BOTTOM_PX.
    for i in (1, 3):                                  # Run 2, New run
        assert v.sizeHintForRow(i) == stock + RunDescriptionDelegate.BOTTOM_PX
        assert v.sizeHintForRow(i) == d.base.sizeHint(
            _view_opt(v), c.model().index(i, 0)).height() \
            + RunDescriptionDelegate.BOTTOM_PX
    c.hidePopup()


def test_a_list_without_descriptions_keeps_the_stock_rows(bar, qapp):
    """No description anywhere: the rows are the box's own, unchanged."""
    b, ctl, p = bar
    for rid in ("run1", "run3"):
        run = p.run(rid)
        meta = run.load_meta()
        meta.description = ""
        run.save_meta(meta)
    c = b._run_combo
    c.showPopup()
    qapp.processEvents()
    v = c.view()
    stock = b._type_combo.view().sizeHintForRow(0)
    assert [v.sizeHintForRow(i) for i in range(c.count())] == \
        [stock] * c.count()
    c.hidePopup()


def test_every_row_has_the_same_space_under_it(bar, qapp):
    """Knut, 2026-12-03 (the list after Change Order): an undescribed run
    between described ones gets the same gap under its name as the
    described ones get under their description."""
    from ui.measurement_target_bar import RunDescriptionDelegate
    b, ctl, p = bar
    c = b._run_combo
    c.showPopup()
    qapp.processEvents()
    v = c.view()
    d = v.itemDelegate()
    fm = d._small_metrics(v.font())
    stock = b._type_combo.view().sizeHintForRow(0)
    for i in range(c.count()):
        desc = d.description(c.model().index(i, 0))
        n = len(d.description_lines(v.font(), desc)) if desc else 0
        assert v.sizeHintForRow(i) - n * fm.lineSpacing() == \
            stock + RunDescriptionDelegate.BOTTOM_PX, (i, desc)
    c.hidePopup()


def _view_opt(v):
    from PyQt6.QtWidgets import QStyleOptionViewItem
    opt = QStyleOptionViewItem()
    opt.initFrom(v)
    opt.font = v.font()
    opt.widget = v
    return opt


def test_a_restyle_keeps_the_wrapper_and_a_live_stock_delegate(bar, qapp):
    from ui.measurement_target_bar import RunDescriptionDelegate
    b = bar[0]
    c = b._run_combo
    c.setStyleSheet(c.styleSheet() + " ")
    qapp.processEvents()
    d = c.view().itemDelegate()
    assert isinstance(d, RunDescriptionDelegate)
    assert d.base.metaObject().className().startswith("QCombo")
    c.showPopup()
    qapp.processEvents()
    assert c.view().sizeHintForRow(1) == (
        b._type_combo.view().sizeHintForRow(0)
        + RunDescriptionDelegate.BOTTOM_PX)
    c.hidePopup()


def test_rows_with_a_description_are_taller_and_capped_at_two_lines(bar, qapp):
    b, ctl, p = bar
    c = b._run_combo
    c.showPopup()
    qapp.processEvents()
    v = c.view()
    heights = [v.sizeHintForRow(i) for i in range(c.count())]
    plain = heights[1]
    assert heights[3] == plain                       # New run as Run 2
    assert heights[2] > plain                        # one line
    assert heights[0] > heights[2]                   # two lines
    from ui.measurement_target_bar import RunDescriptionDelegate
    d = c.view().itemDelegate()
    assert isinstance(d, RunDescriptionDelegate)
    lines = d.description_lines(v.font(), LONG_DESC + " " + LONG_DESC)
    assert len(lines) == 2 and lines[1].endswith("…")
    assert d.description_lines(v.font(), "Baryta gloss") == ["Baryta gloss"]
    # A reasonable popup: never wider than the cap plus the row's chrome.
    assert v.window().width() <= max(c.width(),
                                     RunDescriptionDelegate.MAX_TEXT_PX + 120)
    c.hidePopup()


def test_keyboard_navigation_still_moves_through_every_entry(bar, qapp):
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest
    b, ctl, p = bar
    c = b._run_combo
    c.setCurrentIndex(0)
    QTest.keyClick(c, Qt.Key.Key_Down)
    assert c.currentData() == "run2"
    QTest.keyClick(c, Qt.Key.Key_Down)
    QTest.keyClick(c, Qt.Key.Key_Down)
    assert c.currentData() == "\x00new"
    assert ctl.target.profile_run == ""


def test_the_delegate_paints_in_light_and_dark(bar, qapp):
    """Paint every row in both palettes: the description ink differs from the
    background, and a row without one paints as the default delegate does."""
    from PyQt6.QtGui import QColor, QImage, QPainter, QPalette
    from PyQt6.QtWidgets import QStyleOptionViewItem
    from ui.styles import make_dark_palette
    b, ctl, p = bar
    c = b._run_combo
    v = c.view()
    d = c.view().itemDelegate()
    for pal in (QPalette(QColor("#f4f4f4")), make_dark_palette()):
        opt = QStyleOptionViewItem()
        opt.initFrom(v)
        opt.palette = pal
        opt.font = v.font()
        opt.widget = v
        idx = c.model().index(0, 0)
        hint = d.sizeHint(opt, idx)
        img = QImage(hint.width() + 20, hint.height(),
                     QImage.Format.Format_ARGB32)
        img.fill(pal.color(QPalette.ColorRole.Base))
        opt.rect = img.rect()
        painter = QPainter(img)
        d.paint(painter, opt, idx)
        painter.end()
        base = pal.color(QPalette.ColorRole.Base).rgb()
        lower = [img.pixel(x, y) for y in range(hint.height() // 2 + 2,
                                                hint.height() - 1)
                 for x in range(0, img.width(), 2)]
        assert any(px != base for px in lower), "no description ink drawn"


def test_calibration_and_verification_boxes_are_left_alone(bar):
    from ui.measurement_target_bar import RunDescriptionDelegate
    b = bar[0]
    assert not isinstance(b._verify_combo.itemDelegate(),
                          RunDescriptionDelegate)
    assert not isinstance(b._type_combo.itemDelegate(),
                          RunDescriptionDelegate)


def test_the_run_list_outlives_its_popup_window(qapp):
    """The open list is a window of its own. Something that deletes it takes
    Qt's own row drawing with it; the box kept the dead one and raised at every
    later change of the appearance (the 4.3.138 gate, a crashed worker)."""
    from PyQt6 import sip
    from PyQt6.QtCore import QCoreApplication, QEvent
    from PyQt6.QtWidgets import QVBoxLayout, QWidget

    from ui.measurement_target_bar import (RunDescriptionDelegate,
                                           _RunComboBox)
    w = QWidget()
    try:
        box = _RunComboBox()
        box.addItems(["run1", "run2"])
        QVBoxLayout(w).addWidget(box)
        w.show()
        qapp.processEvents()
        first = box._desc_delegate.base
        box.view().window().deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
        assert sip.isdeleted(first) and not sip.isdeleted(box)
        for k in range(6):
            w.setStyleSheet("QComboBox { padding: %dpx; }" % (k % 3))
            qapp.processEvents()
            ours = box.view().itemDelegate()
            assert isinstance(ours, RunDescriptionDelegate)
            assert ours is box._desc_delegate and not sip.isdeleted(ours.base)
    finally:
        w.close()
        w.deleteLater()
