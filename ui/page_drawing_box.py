# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""The wait while the missing pages of a chart file are drawn.

Importing a .ti2 that has no pages, and Restore Used Chart, draw them
(`workflow.chart_import.rebuild_missing_pages`): well under a second for most
charts, some seconds for one of thousands of patches. The drawing runs on a
worker thread, so the window keeps painting, with the busy cursor from the
start, and after a moment a small window says what is going on. It has no
button: there is nothing to decide, and it closes by itself, when the pages
are drawn and shown.
"""
from __future__ import annotations

import threading
import time

from PyQt6.QtCore import QEventLoop, Qt, QThread, QTimer
from PyQt6.QtWidgets import QApplication, QDialogButtonBox

from ui.raw_read_box import RawReadBox
from ui.styles import SPEC_MAGENTA

#: Shorter waits than this show the busy cursor only: a window that is gone
#: before it can be read is worse than none. What takes this long to draw takes
#: a second and more to load into the tabs afterwards, with the window still up.
SHOW_AFTER_S = 0.4


#: The window on screen, held here: without a main window it has no parent, and
#: nothing else would keep it until it leaves.
_shown: list = []


class PageDrawingBox(RawReadBox):
    """`RawReadBox` without a Stop: it goes when the pages are there."""

    def __init__(self, parent) -> None:
        from workflow import measurement_messages as M
        title, body = M.M_DRAWING_PAGES.render()
        super().__init__(parent, body, SPEC_MAGENTA)
        self.setWindowTitle(title)
        self.setWindowFlag(Qt.WindowType.WindowCloseButtonHint, False)
        self.findChild(QDialogButtonBox).hide()
        self.adjustSize()

    def _cancel(self) -> None:              # Escape and the close button
        pass

    def leave(self) -> None:
        self.hide()
        self.deleteLater()
        _shown.remove(self)


def draw_while_waiting(job):
    """Run *job* on a worker thread and return what it returns (or raise what
    it raises), the window alive meanwhile. Straight away where there is no
    window to keep alive."""
    app = QApplication.instance()
    if app is None or QThread.currentThread() is not app.thread():
        return job()
    out: dict = {}

    def work() -> None:
        try:
            out["result"] = job()
        except BaseException as exc:      # noqa: BLE001 — raised again below
            out["error"] = exc

    worker = threading.Thread(target=work, daemon=True, name="chart-pages")
    box, begun = None, time.monotonic()
    QApplication.setOverrideCursor(Qt.CursorShape.BusyCursor)
    worker.start()
    try:
        while worker.is_alive():
            # no user input: a click on another run or on Quit in the middle
            # of an import would act on a chart that is half there
            app.processEvents(
                QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents, 30)
            worker.join(0.02)
            if box is None and time.monotonic() - begun > SHOW_AFTER_S:
                box = PageDrawingBox(app.activeWindow())
                _shown.append(box)
                box.show()
                # on screen now: the drawing may be over in the next moment
                app.processEvents(
                    QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)
    finally:
        # Not now but as soon as the app is back in its event loop: loading
        # the pages into the tabs comes next, and for a big chart that takes
        # seconds in which the window cannot answer.
        QTimer.singleShot(0, QApplication.restoreOverrideCursor)
        if box is not None:
            QTimer.singleShot(0, box.leave)
    if "error" in out:
        raise out["error"]
    return out.get("result")
