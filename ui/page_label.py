"""The label that carries the page's picture in every chart preview.

A QLabel tells the whole window to lay itself out again at every `setPixmap`, also when the new picture is exactly as
large as the old one. The layout then finds nothing to do, but the main window's tab widget paints everything in it once
more: measured on the Measure tab (31 Dec 2026), 80 events and two paint passes over the window for one hovered strip,
of which 14 events and one pass, over the picture alone, are needed.

So a picture that takes the place of one of the same size is only painted. Everything else (the first picture, another
size, another screen scale, a text) goes through QLabel as before.
"""
from __future__ import annotations

from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtGui import QPainter, QPixmap
from PyQt6.QtWidgets import QLabel, QStyle


class PageLabel(QLabel):
    #: the picture on screen where it is newer than the one QLabel holds; None: QLabel's own
    _page: "QPixmap | None" = None

    #: size and screen scale of the picture QLabel holds, as they were given (it answers with rounded ones)
    _kind = None

    @staticmethod
    def _kind_of(pm: QPixmap) -> "tuple | None":
        return None if pm.isNull() else (pm.width(), pm.height(), pm.devicePixelRatio())

    @staticmethod
    def _in_whole_points(pm: QPixmap) -> QPixmap:
        """*pm* as QLabel shows it: in a whole number of points, so on a 200 % display a picture with an odd number of
        screen pixels is stretched by one pixel, smoothly. Painted any other way it is not the same picture."""
        want = pm.deviceIndependentSize().toSize() * pm.devicePixelRatio()
        if want == pm.size():
            return pm
        out = pm.scaled(want, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        out.setDevicePixelRatio(pm.devicePixelRatio())
        return out

    def _only_paint(self, pm: QPixmap) -> bool:
        """*pm* covers the picture QLabel holds completely, so painting it over that one is all there is to do."""
        return (self._kind == self._kind_of(pm) and not super().pixmap().isNull()
                and pm.devicePixelRatio() == self.devicePixelRatioF() and not pm.hasAlphaChannel()
                and self.isEnabled() and not self.hasScaledContents())

    def setPixmap(self, pm: QPixmap) -> None:  # noqa: N802 - Qt API
        if self._only_paint(pm):
            self._page = QPixmap(pm)
            self._shown = self._in_whole_points(self._page)
            self.update(self.contentsRect())
            return
        self._page, self._kind = None, self._kind_of(pm)
        super().setPixmap(pm)

    def pixmap(self) -> QPixmap:
        return super().pixmap() if self._page is None else QPixmap(self._page)

    def setText(self, text: str) -> None:  # noqa: N802 - Qt API
        self._page = self._kind = None
        super().setText(text)

    def clear(self) -> None:
        self._page = self._kind = None
        super().clear()

    def _give_back(self) -> None:
        """QLabel holds the picture on screen again."""
        if self._page is not None:
            pm, self._page = self._page, None
            super().setPixmap(pm)

    def event(self, event) -> bool:
        if event.type() == QEvent.Type.DevicePixelRatioChange:      # another screen
            self._give_back()
        return super().event(event)

    def changeEvent(self, event) -> None:  # noqa: N802 - Qt API
        # QLabel greys the picture of a disabled label itself: it gets the one on screen back for that
        if event.type() == QEvent.Type.EnabledChange:
            self._give_back()
        super().changeEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt API
        super().paintEvent(event)
        if self._page is None:
            return
        size, room = self._page.deviceIndependentSize().toSize(), self.contentsRect()
        painter = QPainter(self)
        painter.setClipRect(room)                       # never over the frame, also where the picture is larger
        painter.drawPixmap(QStyle.alignedRect(self.layoutDirection(), self.alignment(), size, room).topLeft(),
                           self._shown)
        painter.end()
