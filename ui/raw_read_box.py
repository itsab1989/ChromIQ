# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""The app's small waiting window: a text, a moving bar in the window's accent, and a way out.

Made for "Reading the raw photo" of the scanner / camera tool; the driver windows of Preferences
use it too, with their own title and button (`title`, `stop`), since 4.3.144.

It was a bare QProgressDialog (#223 round 3), and Basti's picture of it
(round 4) showed why that was not good enough: the bar in macOS's own blue
instead of the window's green, the Stop button filled in the accent as if it
were the primary action (QProgressDialog makes its cancel button the default
button, and the app paints the default button in the accent), the button
pressed against the bar, cramped margins, and a sheet with no title bar.

So this is a plain QDialog laid out like the app's other small windows: a
title bar with its own title, the usual 24 / 20 px margins, the text, an
indeterminate bar in the PARENT window's accent (`ui.theme.accent_for`, so
Neutral gets its single action colour), and Stop as an ordinary button at the
right of a button box, never the default. Escape and the window's close
button stop the reading too. A long file name is shortened in the middle, so
its start and its ending (the camera's raw format) stay visible.

It keeps the three things the window and its tests use from QProgressDialog:
`canceled`, `setLabelText` and `labelText`, and `wasCanceled`.
"""
from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (QDialog, QDialogButtonBox, QLabel, QProgressBar,
                             QPushButton, QVBoxLayout)

from core.i18n import tr

#: the text's width; the window is this plus its margins
TEXT_WIDTH = 420
#: a file name longer than this many pixels is shortened in the middle
NAME_WIDTH = 300


def elide_middle(name: str, widget, width: int = NAME_WIDTH) -> str:
    """*name* shortened in the middle with an ellipsis when it is wider than
    *width* pixels in *widget*'s font, so "IMG_…_0042.CR3" keeps both ends."""
    return widget.fontMetrics().elidedText(name, Qt.TextElideMode.ElideMiddle,
                                           width)


class RawReadBox(QDialog):
    """Application-modal busy window with a Stop. ``canceled`` is emitted once,
    by Stop, Escape or the close button."""

    canceled = pyqtSignal()

    def __init__(self, parent, text: str, accent: str, *, title: str = "",
                 stop: str = "") -> None:
        super().__init__(parent)
        # A real window with a title bar, not a macOS sheet: the title says
        # what is going on, and the window can be moved off the photo.
        self.setWindowFlags(Qt.WindowType.Dialog
                            | Qt.WindowType.WindowTitleHint
                            | Qt.WindowType.CustomizeWindowHint
                            | Qt.WindowType.WindowCloseButtonHint)
        self.setWindowTitle(title or tr("Reading the raw photo"))
        # APPLICATION-modal: macOS turns a window-modal dialog into a sheet,
        # which has no title bar (measured, round 4). Reading takes seconds,
        # and nothing else in ChromIQ should start meanwhile anyway.
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        self._sent = False

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 16)
        lay.setSpacing(14)

        self._label = QLabel(text, self)
        self._label.setWordWrap(True)
        self._label.setFixedWidth(TEXT_WIDTH)
        lay.addWidget(self._label)
        self._fit_label()

        self._bar = QProgressBar(self)
        self._bar.setRange(0, 0)                 # busy: no percentage is known
        self._bar.setTextVisible(False)
        self._bar.setFixedHeight(8)
        from ui.theme import accent_for
        self._bar.setStyleSheet(
            "QProgressBar { border: none; border-radius: 4px;"
            " background: rgba(128, 128, 128, 60); }"
            f"QProgressBar::chunk {{ background: {accent_for(accent)};"
            " border-radius: 4px; }")
        lay.addWidget(self._bar)
        lay.addSpacing(4)

        box = QDialogButtonBox(self)
        self._stop = QPushButton(stop or tr("Stop"), self)
        # An ordinary button: stopping is the way OUT, not the action the
        # window is for, so it is never the default (accent-filled) button.
        self._stop.setAutoDefault(False)
        self._stop.setDefault(False)
        box.addButton(self._stop, QDialogButtonBox.ButtonRole.RejectRole)
        self._stop.clicked.connect(self._cancel)
        lay.addWidget(box)

    # ---- the QProgressDialog surface the window uses
    def setLabelText(self, text: str) -> None:  # noqa: N802 (Qt vocabulary)
        self._label.setText(text)
        self._fit_label()

    def _fit_label(self) -> None:
        """The label as tall as its wrapped lines, and the window grown to
        hold it. A window does not lay a word-wrapped label out by its
        height-for-width, so a longer text (the file name, French) pushed
        Stop under the bottom edge (4.4.04 picture review B5, fr-20b)."""
        self._label.ensurePolished()         # the look's own font decides the lines
        self._label.setFixedHeight(
            max(self._label.heightForWidth(TEXT_WIDTH),
                self._label.fontMetrics().height()))
        lay = self.layout()
        if lay is not None:
            lay.activate()
        self.adjustSize()

    def showEvent(self, e) -> None:    # noqa: N802
        """Fitted once more with the font it is really shown in: the look's stylesheet reaches the
        label only now, and one more line would be cut off (seen in English and Neutral)."""
        self._fit_label()
        super().showEvent(e)

    def labelText(self) -> str:  # noqa: N802
        return self._label.text()

    def wasCanceled(self) -> bool:  # noqa: N802
        return self._sent

    # ---- stopping
    def _cancel(self) -> None:
        if not self._sent:
            self._sent = True
            self._stop.setEnabled(False)
            self.canceled.emit()

    def reject(self) -> None:          # Escape
        if getattr(self, "_closing", False):    # the window's own close()
            super().reject()
            return
        self._cancel()

    def closeEvent(self, e) -> None:   # noqa: N802 — the title bar's close button
        if not self._sent and self.isVisible() and not getattr(self, "_closing", False):
            self._cancel()
            e.ignore()
            return
        super().closeEvent(e)

    def close(self) -> bool:           # the window closes it when the reading ends
        self._closing = True
        return super().close()
