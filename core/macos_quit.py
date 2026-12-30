# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""Quit on a Mac while a window stands in front of the main one.

macOS answers Quit in the app menu, ⌘Q and Quit in the Dock with nothing at
all while a modal window is open, unless that window says it does not mind
(``NSWindow.preventsApplicationTerminationWhenModal``). Only windows that lose
nothing by it say so:

* ``QUIT_FROM_MENU = True``: this window and every one opened over it.
* ``QUIT_CLOSES_IT = ALWAYS``: this window only. It informs, or its own close
  asks about what is not saved.
* ``QUIT_CLOSES_IT = UNTOUCHED``: this window only, and only as long as nothing
  in it was pressed or typed (`note_touch`) and it is not at work (``_busy``).
* A message box that has nothing but OK, unless it was opened from a tab with
  ``QUIT_WAITS_FOR_BOXES`` (Print and Measure go on after some of them).

Everything else keeps the system's answer: a question waits for its answer.
And nothing gives way while ChromIQ is at work (``quit_must_wait`` of the main
window): `docs/design/measurement_exit_strategy.md` is not touched.

`Leaving` then closes the windows ONE AT A TIME, each time letting the code
that opened the window finish, before the main window is asked. Left to
Qt, all of them close inside one call and that code runs after ChromIQ has put
its things away.
"""
from __future__ import annotations

import logging
import sys

from PyQt6.QtCore import QEvent, Qt, QThread, QTimer

log = logging.getLogger(__name__)

ALWAYS = "always"
UNTOUCHED = "untouched"

#: What a person does to a window. The wheel counts only where it can change
#: a value.
TOUCHES = frozenset({QEvent.Type.MouseButtonPress, QEvent.Type.KeyPress,
                     QEvent.Type.ShortcutOverride, QEvent.Type.InputMethod,
                     QEvent.Type.Wheel, QEvent.Type.Drop})

_NO_TOUCH_KEYS = frozenset({
    Qt.Key.Key_Escape, Qt.Key.Key_Tab, Qt.Key.Key_Backtab, Qt.Key.Key_Shift,
    Qt.Key.Key_Control, Qt.Key.Key_Meta, Qt.Key.Key_Alt, Qt.Key.Key_CapsLock})

_MOVE_KEYS = frozenset({
    Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down,
    Qt.Key.Key_Home, Qt.Key.Key_End, Qt.Key.Key_PageUp, Qt.Key.Key_PageDown})


def _is_quit_key(event) -> bool:
    return (event.key() == Qt.Key.Key_Q
            and bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier))


def _changes_nothing(w) -> bool:
    """A press on *w* only shows something else, or nothing at all."""
    from PyQt6.QtWidgets import (QAbstractScrollArea, QFrame, QGroupBox,
                                 QLabel, QScrollArea, QScrollBar, QSplitter,
                                 QStackedWidget, QTabBar, QTabWidget, QWidget)
    if isinstance(w, QGroupBox):
        return not w.isCheckable()
    if isinstance(w, (QTabBar, QTabWidget, QStackedWidget, QScrollBar,
                      QScrollArea, QSplitter)):
        return True
    if getattr(w, "ONLY_SHOWS", False):              # an (i)
        return True
    if type(w) in (QWidget, QFrame):
        # a list's or a text field's viewport is a plain widget, too
        over = w.parentWidget()
        return (not isinstance(over, QAbstractScrollArea)
                or isinstance(over, QScrollArea))
    return type(w) is QLabel or w.isWindow()


def note_touch(obj, event) -> None:
    """Remember that the person did something in the window of *obj*. When in
    doubt it counts: Quit then does what it did before. Never raises."""
    try:
        from PyQt6.QtWidgets import QAbstractSlider, QScrollBar, QWidget
        if not isinstance(obj, QWidget):
            return
        win = obj.window()
        if (getattr(win, "QUIT_CLOSES_IT", None) != UNTOUCHED
                or getattr(win, "_quit_touched", False)):
            return
        kind = event.type()
        if kind in (QEvent.Type.KeyPress, QEvent.Type.ShortcutOverride):
            if event.key() in _NO_TOUCH_KEYS or _is_quit_key(event):
                return
            # a key nobody took reaches the window: its main button (Return)
            # or a shortcut, but no arrow key does anything there
            if _changes_nothing(obj) and (not obj.isWindow()
                                          or event.key() in _MOVE_KEYS):
                return
        elif kind == QEvent.Type.Wheel:
            wheel = Qt.FocusPolicy.WheelFocus
            slider = (isinstance(obj, QAbstractSlider)
                      and not isinstance(obj, QScrollBar))
            if not (slider or obj.focusPolicy() == wheel or (
                    obj.hasFocus() and not _changes_nothing(obj))):
                return
        elif kind == QEvent.Type.MouseButtonPress and _changes_nothing(obj):
            return
        win._quit_touched = True
    except Exception:      # noqa: BLE001 - inside every key press
        log.debug("could not note a touch", exc_info=True)


def _only_ok(w) -> bool:
    """A message box that only informs."""
    from PyQt6.QtWidgets import QMessageBox
    if not isinstance(w, QMessageBox):
        return False
    buttons = w.buttons()
    if w.detailedText():             # Qt's own "Show Details" beside it
        buttons = [b for b in buttons
                   if w.buttonRole(b) != QMessageBox.ButtonRole.ActionRole]
    return (len(buttons) == 1 and w.buttonRole(buttons[0])
            == QMessageBox.ButtonRole.AcceptRole)


def _opened_from(widget, mark: str) -> bool:
    """*widget*, or a window or tab it was opened over, has *mark*."""
    while widget is not None:
        if getattr(widget, mark, False) is True:
            return True
        widget = widget.parentWidget()
    return False


def wants_quit(widget) -> bool:
    """Whether Quit may close *widget*, by what kind of window it is."""
    if _opened_from(widget, "QUIT_FROM_MENU"):
        return True
    if getattr(widget, "QUIT_CLOSES_IT", None) in (ALWAYS, UNTOUCHED):
        box = getattr(widget, "QUIT_IS_A_BOX", False)
    elif _only_ok(widget):
        box = True
    else:
        return False
    return not (box and _opened_from(widget, "QUIT_WAITS_FOR_BOXES"))


def nothing_to_lose(widget) -> bool:
    """Whether Quit may close *widget* now."""
    if not wants_quit(widget):
        return False
    if _opened_from(widget, "QUIT_FROM_MENU"):
        return True                       # it ends its own work tidily
    if getattr(widget, "_busy", False) is True:
        return False
    return not (getattr(widget, "QUIT_CLOSES_IT", None) == UNTOUCHED
                and getattr(widget, "_quit_touched", False))


def _main_window():
    from PyQt6.QtWidgets import QApplication
    for w in QApplication.topLevelWidgets():
        if hasattr(w, "quit_must_wait") and hasattr(w, "request_quit"):
            return w
    return None


def at_work() -> bool:
    main = _main_window()
    return main is not None and bool(main.quit_must_wait())


def _open_modals() -> list:
    from PyQt6.QtWidgets import QApplication
    return [w for w in QApplication.topLevelWidgets()
            if w.isVisible() and w.isModal()]


class Leaving:
    """One Quit over open windows, from the first window to the main one."""

    now: "Leaving | None" = None
    WAIT_MS = 20
    #: How long the code behind a closed window may take before Quit is given up.
    TURNS = 500

    def __init__(self, windows: list) -> None:
        self._windows = windows
        self._level = self._turns = 0

    @classmethod
    def start(cls) -> bool:
        """True when the windows are being closed now."""
        if cls.now is not None:
            return True
        windows = _open_modals()
        stay = [w for w in windows if not nothing_to_lose(w)]
        if stay or at_work():
            log.info("quit: %s", "ChromIQ is at work" if not stay else
                     f"the window {stay[0].windowTitle()!r} stays open")
            return False
        cls.now = cls(windows)
        QTimer.singleShot(0, cls.now._step)
        return True

    def _stop(self, why: str) -> None:
        log.info("quit: given up, %s", why)
        Leaving.now = None

    def _step(self) -> None:
        try:
            self._next()
        except Exception:      # noqa: BLE001 - ChromIQ then just stays open
            log.warning("quit: a window could not be closed", exc_info=True)
            Leaving.now = None

    def _next(self) -> None:
        from PyQt6.QtWidgets import QApplication
        top = QApplication.activeModalWidget()
        if top is not None and not any(top is w for w in self._windows):
            self._stop(f"the window {top.windowTitle()!r} came up")
            return
        if self._level and QThread.currentThread().loopLevel() >= self._level:
            # the code that opened the closed window has not gone on yet
            self._turns += 1
            if self._turns > self.TURNS:
                self._stop("the closed window is still in use")
            else:
                QTimer.singleShot(self.WAIT_MS, self._step)
            return
        self._level = self._turns = 0
        if top is None:
            Leaving.now = None
            main = _main_window()
            if main is not None:
                main.request_quit()          # with its own questions
            return
        if at_work() or not nothing_to_lose(top):
            self._stop("something has begun")
        else:
            log.info("quit: closing the open window %r first",
                     top.windowTitle())
            level = QThread.currentThread().loopLevel()
            if not top.close():              # it asked, and the answer was no
                self._stop("the window stayed open")
                return
            self._level = level
            QTimer.singleShot(0, self._step)


def quit_over_windows(event) -> bool:
    """The app was told to quit. True when that was dealt with here, because
    a modal window is open."""
    if sys.platform != "darwin" or not _open_modals():
        return False
    Leaving.start()
    event.ignore()                 # the main window quits when it is its turn
    return True


def let_quit_through(window) -> bool:
    """For a window that is just shown; True when macOS was told. Never
    raises."""
    if sys.platform != "darwin":
        return False
    try:
        if not wants_quit(window):     # `Leaving.start` asks about the work
            return False
        from PyQt6.QtWidgets import QApplication
        if QApplication.platformName() != "cocoa":
            return False                    # no NSView behind winId()
        import objc
        ns = objc.objc_object(c_void_p=int(window.winId())).window()
        if ns is None:
            return False
        ns.setPreventsApplicationTerminationWhenModal_(False)
        return True
    except Exception:      # noqa: BLE001 - Quit then works as before
        log.debug("could not reach the NSWindow", exc_info=True)
        return False
