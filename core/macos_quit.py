# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""Quit on a Mac while a window stands in front of the main one.

macOS answers Quit in the app menu, ⌘Q and Quit in the Dock with nothing at
all while a modal window is open, unless that window says it does not mind
(``NSWindow.preventsApplicationTerminationWhenModal``). A window class with
``QUIT_FROM_MENU = True`` says so for itself and for every window opened over
it: Qt then closes them one after the other, as `MainWindow.request_quit`
does.
"""
from __future__ import annotations

import logging
import sys

log = logging.getLogger(__name__)


def wants_quit(widget) -> bool:
    """*widget*, or a window it was opened over, has ``QUIT_FROM_MENU``."""
    while widget is not None:
        if getattr(widget, "QUIT_FROM_MENU", False):
            return True
        widget = widget.parentWidget()
    return False


def let_quit_through(window) -> bool:
    """For a window that is just shown; True when macOS was told. Never
    raises."""
    if sys.platform != "darwin" or not wants_quit(window):
        return False
    try:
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
