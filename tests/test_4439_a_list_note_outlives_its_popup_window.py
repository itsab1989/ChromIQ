"""4.3.139: the note under an open list is a child of the list's own window.
When something deletes that window, Qt makes a new list; the note was then a
dead object and every later use of it raised. It is made again."""
from __future__ import annotations

import pytest
from PyQt6 import sip
from PyQt6.QtCore import QCoreApplication, QEvent
from PyQt6.QtWidgets import QVBoxLayout, QWidget


@pytest.fixture
def shown(qapp):
    host = QWidget()

    def put(box):
        box.addItems(["one", "two", "three"])
        QVBoxLayout(host).addWidget(box)
        host.show()
        qapp.processEvents()
        return box
    yield put
    host.close()
    host.deleteLater()


def lose_the_list(box):
    box.view().window().deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
    assert not sip.isdeleted(box)


def test_the_change_order_line(qapp, shown):
    from ui.measurement_target_bar import _RunComboBox
    box = shown(_RunComboBox())
    box.set_order_link(True)
    box.set_note_accent("#ff4573")
    old, words, ink = (box._order_note, box._order_note.text(),
                       box._order_note.colours())
    lose_the_list(box)
    assert sip.isdeleted(old)
    asked = []
    box.order_requested.connect(lambda: asked.append(1))
    box.showPopup()
    qapp.processEvents()
    note = box._order_note
    assert not sip.isdeleted(note) and note.isVisible()
    assert (note.text(), note.colours()) == (words, ink)
    assert note.window() is box.view().window()
    note.link_activated.emit()
    qapp.processEvents()
    assert asked == [1] and not note.isVisible()
    lose_the_list(box)
    box.set_note_accent("#00a0a0")
    assert box.order_link_shown()
    lose_the_list(box)
    box.set_order_link(False)
    assert not box.order_link_shown() and box._order_note.isHidden()


def test_the_preset_lists_note(qapp, shown):
    from ui.tabs.tab_chart import _CappedComboBox
    box = shown(_CappedComboBox())
    box.set_note("Some presets are hidden. Settings", "Settings")
    lose_the_list(box)
    assert box.note() == "Some presets are hidden. Settings"
    lose_the_list(box)
    box.showPopup()
    qapp.processEvents()
    assert box._note_footer.isVisible()
    assert box._arrow_view is box.view()
    box.hidePopup()
    lose_the_list(box)
    box.set_note("")
    assert box.note() == "" and box._note_footer.isHidden()
