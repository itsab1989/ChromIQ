"""One line below the box that opens the settings of the running measurement in place, to look at them: they stay locked.

It never takes the keyboard, so no key that is meant for the instrument can press it.
"""
from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFontMetrics
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QToolButton, QWidget

from core.i18n import tr


class SettingsLine(QWidget):
    toggled = pyqtSignal(bool)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.opened = False
        self._text = ""
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 6, 0, 0)
        row.setSpacing(6)
        self.arrow = QToolButton(self)
        self.arrow.setAutoRaise(True)
        self.arrow.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.arrow.clicked.connect(self._press)
        self.label = QLabel("", self)
        self.label.setStyleSheet("font-size: 13px;")
        self.label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        row.addWidget(self.arrow)
        row.addWidget(self.label, 1)
        self.set_open(False)

    def mouseReleaseEvent(self, ev) -> None:      # noqa: N802 - the whole line can be clicked
        if ev.button() == Qt.MouseButton.LeftButton and self.rect().contains(ev.position().toPoint()):
            self._press()

    def _press(self) -> None:
        self.toggled.emit(not self.opened)

    def set_open(self, on: bool) -> None:
        self.opened = on
        self.arrow.setArrowType(Qt.ArrowType.DownArrow if on else Qt.ArrowType.RightArrow)
        words = tr("Hide the settings of this measurement") if on else tr("Show the settings of this measurement")
        self.setToolTip(words)
        self.arrow.setAccessibleName(words)

    def set_text(self, text: str) -> None:
        if text != self._text:
            self._text = text
            self._fit()

    def resizeEvent(self, ev) -> None:      # noqa: N802
        super().resizeEvent(ev)
        self._fit()

    def _fit(self) -> None:
        self.label.setText(QFontMetrics(self.label.font()).elidedText(
            self._text, Qt.TextElideMode.ElideRight, max(60, self.label.width())))
        self.label.setAccessibleName(self._text)
