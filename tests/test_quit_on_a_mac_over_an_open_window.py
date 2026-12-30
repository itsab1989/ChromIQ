"""Quit in the Mac menu, Cmd+Q and Quit in the Dock while a window is open
(4.3.140). macOS answers with nothing unless the window allows it; that part
is proved on screen. Here: which windows allow it, and in which order they
close (`core.macos_quit`)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from PyQt6.QtCore import QEvent, Qt, QTimer
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog,
                             QLabel, QLineEdit, QListWidget, QMessageBox,
                             QSpinBox, QTabWidget, QVBoxLayout, QWidget)

from core import macos_quit as mq


class Main(QWidget):
    def __init__(self):
        super().__init__()
        self.working, self.told = False, []

    def quit_must_wait(self):
        return self.working

    def request_quit(self):
        self.told.append("quit")


@pytest.fixture
def main(qapp, monkeypatch):
    from ui.widgets import CompositeAppFilter
    w = Main()
    monkeypatch.setattr(mq, "_main_window", lambda: w)
    monkeypatch.setattr(mq, "sys", SimpleNamespace(platform="darwin"))
    monkeypatch.setattr(mq.Leaving, "TURNS", 20)
    mq.Leaving.now = None
    f = CompositeAppFilter()
    qapp.installEventFilter(f)
    yield w
    qapp.removeEventFilter(f)
    mq.Leaving.now = None
    w.deleteLater()


class Info(QDialog):
    QUIT_CLOSES_IT = mq.ALWAYS


class Tool(QDialog):
    QUIT_CLOSES_IT = mq.UNTOUCHED

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        self.label, self.box = QLabel("Words", self), QCheckBox("Tick", self)
        self.line, self.list = QLineEdit(self), QListWidget(self)
        self.spin, self.combo = QSpinBox(self), QComboBox(self)
        self.tabs = QTabWidget(self)
        self.tabs.addTab(QWidget(), "One")
        self.tabs.addTab(QWidget(), "Two")
        from ui.tooltip_button import TooltipButton
        self.info = TooltipButton("Title", "Body", self)
        for w in (self.label, self.box, self.line, self.list, self.spin,
                  self.combo, self.tabs, self.info):
            lay.addWidget(w)


def quit_app():
    """What macOS sends once every open window allows it."""
    QApplication.sendEvent(QApplication.instance(), QEvent(QEvent.Type.Quit))


def opened(window, then, qapp, *, ms=0):
    """Open *window* as the app does, do *then*, and make sure it ends."""
    def end():
        if window.isVisible():
            window.done(99)
    QTimer.singleShot(ms, then)
    stop = QTimer(window)
    stop.setSingleShot(True)
    stop.timeout.connect(end)
    stop.start(1500)
    answer = window.exec()
    stop.stop()
    return answer


def settle(qapp):
    for _ in range(5):
        QTest.qWait(15)


def test_the_windows_close_one_by_one_and_then_chromiq_is_asked(main, qapp):
    """The code that opened a window goes on before the next one closes. Qt
    alone closes all of them, the main window too, inside one call."""
    told, tool = main.told, Tool()

    def over():
        info = Info(tool)
        opened(info, quit_app, qapp)
        told.append("after the information")
        assert tool.isVisible()
    opened(tool, over, qapp)
    told.append("after the tool")
    settle(qapp)
    assert told == ["after the information", "after the tool", "quit"]


def test_without_an_open_window_quit_is_left_to_qt(main, qapp):
    assert not mq.quit_over_windows(QEvent(QEvent.Type.Quit))


def test_a_mac_only(main, qapp, monkeypatch):
    monkeypatch.setattr(mq, "sys", SimpleNamespace(platform="win32"))
    seen = []
    opened(Info(), lambda: seen.append(
        mq.quit_over_windows(QEvent(QEvent.Type.Quit))) or
        QApplication.activeModalWidget().accept(), qapp)
    assert seen == [False]


@pytest.mark.parametrize("touch", [
    lambda t: QTest.mouseClick(t.box, Qt.MouseButton.LeftButton),
    lambda t: QTest.keyClicks(t.line, "a"),
    lambda t: QTest.mouseClick(t.list.viewport(), Qt.MouseButton.LeftButton),
    lambda t: QTest.keyClick(t.box, Qt.Key.Key_Space),
    lambda t: QTest.keyClick(t.tabs.tabBar(), Qt.Key.Key_Return),
])
def test_a_window_somebody_worked_in_stays(main, qapp, touch):
    t = Tool()

    def go():
        touch(t)
        if t.isVisible():
            quit_app()
    assert opened(t, go, qapp) == 99, "it was closed"
    settle(qapp)
    assert main.told == []


def test_looking_around_in_a_window_is_no_change(main, qapp):
    t = Tool()

    def go():
        QTest.mouseClick(t.label, Qt.MouseButton.LeftButton)
        QTest.mouseClick(t.tabs.tabBar(), Qt.MouseButton.LeftButton)
        QTest.keyClick(t.tabs.tabBar(), Qt.Key.Key_Right)
        QTest.keyClick(t.line, Qt.Key.Key_Tab)
        QTest.keyClick(t.line, Qt.Key.Key_Q, Qt.KeyboardModifier.ControlModifier)
        QTimer.singleShot(0, lambda: QApplication.activeModalWidget().close())
        QTest.mouseClick(t.info, Qt.MouseButton.LeftButton)      # the (i)
        quit_app()
    assert opened(t, go, qapp) != 99
    settle(qapp)
    assert main.told == ["quit"]


def test_a_tool_at_work_stays(main, qapp):
    t = Tool()
    t._busy = True
    assert opened(t, quit_app, qapp) == 99 and main.told == []


def test_nothing_gives_way_while_chromiq_is_at_work(main, qapp):
    main.working = True                       # a measurement, a build
    assert opened(Info(), quit_app, qapp) == 99 and main.told == []


def test_a_window_below_that_must_stay_keeps_both(main, qapp):
    below, seen = QDialog(), []

    def over():
        seen.append(opened(Info(below), quit_app, qapp))
        below.done(1)
    opened(below, over, qapp)
    settle(qapp)
    assert seen == [99] and main.told == []


def test_a_window_that_asks_and_is_told_to_stay(main, qapp):
    class Editor(Info):
        asked = 0

        def closeEvent(self, event):
            self.asked += 1
            event.ignore()
    w = Editor()
    assert opened(w, quit_app, qapp) == 99
    settle(qapp)
    assert w.asked == 1 and main.told == [] and mq.Leaving.now is None


def test_a_window_that_comes_up_in_between_ends_the_quitting(main, qapp):
    """It wants to be read, or has a question: nothing closes it unread."""
    def chain():
        opened(Info(), quit_app, qapp)
        second = Info()
        main.told.append(opened(second, lambda: None, qapp))
    chain()
    settle(qapp)
    assert main.told == [99] and mq.Leaving.now is None


def test_work_that_begins_behind_a_window_ends_the_quitting(main, qapp):
    opened(Info(), quit_app, qapp)
    outer = Tool()
    assert main.told == []
    main.told.clear()

    def over():
        opened(Info(outer), quit_app, qapp)
        main.working = True
    assert opened(outer, over, qapp) == 99
    settle(qapp)
    assert main.told == []


# ------------------------------------------------------------- which windows
def _box(parent, *buttons):
    b = QMessageBox(parent)
    for text, role in buttons:
        b.addButton(text, role)
    return b


def test_a_question_waits_for_its_answer(qapp):
    R = QMessageBox.ButtonRole
    assert mq.wants_quit(_box(None, ("OK", R.AcceptRole)))
    assert not mq.wants_quit(_box(None, ("Yes", R.AcceptRole),
                                  ("No", R.RejectRole)))
    # a box that only offers Cancel waits for something
    assert not mq.wants_quit(_box(None, ("Cancel", R.RejectRole)))
    more = _box(None, ("OK", R.AcceptRole))
    more.setDetailedText("Long")
    assert mq.wants_quit(more)


def test_boxes_of_print_and_measure_wait(qapp):
    """Some of them go on to print or to measure once they are closed."""
    from ui.tabs.tab_measure import TabMeasure
    from ui.tabs.tab_print import TabPrint
    from ui.tooltip_button import InfoDialog
    R = QMessageBox.ButtonRole
    assert TabMeasure.QUIT_WAITS_FOR_BOXES and TabPrint.QUIT_WAITS_FOR_BOXES
    tab = QWidget()
    assert mq.wants_quit(InfoDialog("T", "B", tab))
    tab.QUIT_WAITS_FOR_BOXES = True
    assert not mq.wants_quit(InfoDialog("T", "B", tab))
    assert not mq.wants_quit(_box(tab, ("OK", R.AcceptRole)))
    # …a window that is no box was opened to be looked at
    assert mq.wants_quit(Info(tab))


def test_the_kinds_of_windows():
    from ui.bw_profile import BuiltDialog
    from ui.dialogs.name_prompt import ask_for_project_name    # noqa: F401
    from ui.dialogs.preset_verification_dialog import PresetVerificationDialog
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    from ui.dialogs.settings_dialog import SettingsDialog
    from ui.dialogs.spot_read_dialog import SpotReadDialog
    from ui.dialogs.target_change_dialog import TargetChangeDialog
    from ui.dialogs.ti2_relayout_dialog import (Ti2RelayoutDialog,
                                                _NewChartDialog)
    from ui.dialogs.tools_dialogs import AverageMeasurementsDialog
    from ui.i1io_table_window import TablePopup
    from ui.isis_drive_window import IsisPopup
    from ui.raw_read_box import RawReadBox
    from ui.tabs.tab_measure import _WaitsForAChoice

    def kind(c):
        return getattr(c, "QUIT_CLOSES_IT", None)
    assert {kind(c) for c in (BuiltDialog, Ti2RelayoutDialog)} == {mq.ALWAYS}
    assert {kind(c) for c in (SettingsDialog, ScannerProfileDialog,
                              AverageMeasurementsDialog)} == {mq.UNTOUCHED}
    # a measurement, a reading, a question, entries nobody asks about
    for c in (SpotReadDialog, TablePopup, IsisPopup, _WaitsForAChoice,
              RawReadBox, TargetChangeDialog, PresetVerificationDialog,
              _NewChartDialog):
        assert kind(c) is None and not hasattr(c, "QUIT_FROM_MENU"), c


def test_preferences_give_way_until_something_is_changed(main, qapp):
    from core.settings import AppSettings
    from ui.dialogs.settings_dialog import SettingsDialog
    s = AppSettings()
    d = SettingsDialog(s)
    d.show()
    qapp.processEvents()
    assert mq.nothing_to_lose(d), "opening it is no change"
    QTest.mouseClick(d._tabs.tabBar(), Qt.MouseButton.LeftButton)
    assert mq.nothing_to_lose(d)
    for i in range(d._tabs.count()):
        d._tabs.setCurrentIndex(i)
        box = next((b for b in d.findChildren(QCheckBox)
                    if b.isVisible() and b.isEnabled()), None)
        if box is not None:
            break
    assert mq.nothing_to_lose(d)
    box.blockSignals(True)               # the box, not what hangs on it
    QTest.mouseClick(box, Qt.MouseButton.LeftButton)
    assert not mq.nothing_to_lose(d)
    d.reject()
    d.deleteLater()


@pytest.mark.parametrize("busy", ["measuring", "session", "averaging",
                                  "a tool of ArgyllCMS", "a chart", None])
def test_when_chromiq_is_at_work(busy):
    from ui.main_window import MainWindow
    w = SimpleNamespace(
        _tab_measure=SimpleNamespace(
            a_measurement_is_running=lambda: busy == "measuring",
            _session_live=busy == "session",
            _averaging_active=busy == "averaging"),
        _tab_chart=SimpleNamespace(
            _chart_build_in_flight=lambda: busy == "a chart"),
        _runner=SimpleNamespace(is_running=busy == "a tool of ArgyllCMS"))
    assert bool(MainWindow.quit_must_wait(w)) is (busy is not None)
    assert MainWindow.quit_must_wait(SimpleNamespace()) is True, "unsure"


def test_a_window_opened_during_the_work_allows_quit_later(main, qapp,
                                                           monkeypatch):
    """macOS is told when the window opens; whether ChromIQ is at work is asked
    when somebody quits (an (i) opened during a chart build)."""
    asked = []
    monkeypatch.setattr(mq.sys, "platform", "darwin")
    monkeypatch.setattr(mq, "at_work", lambda: asked.append(1) or True)
    monkeypatch.setattr(QApplication, "platformName",
                        staticmethod(lambda: "offscreen"))
    d = QDialog(main)
    d.QUIT_CLOSES_IT = mq.ALWAYS
    mq.let_quit_through(d)
    assert asked == []
