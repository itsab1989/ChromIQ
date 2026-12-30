"""The names of the edges around a turned page on Create Chart (`ui.turned_view`): "Top" stands at the edge that is at
the top when the page is printed, wherever that edge lies on screen. So "Left margin" and every other left, right, top
and bottom of the settings, the numbers and the warnings can be found on the picture. Upright there is nothing to say,
and nothing is drawn."""
from __future__ import annotations

from PyQt6.QtCore import QObject, QPointF, QRectF, Qt
from PyQt6.QtGui import QFont, QFontMetricsF, QPainter
from PyQt6.QtWidgets import QWidget

from core.i18n import tr

ROOM = 20                   #: free on every side of the page, for its name


def edge_names(turn: int) -> "tuple[str, str, str, str]":
    """What the screen's left, top, right and bottom edge of a page turned by *turn* are called on the upright page."""
    left, top, right, bottom = tr("Left"), tr("Top"), tr("Right"), tr("Bottom")
    return (bottom, left, top, right) if turn == 90 else (top, right, bottom, left)


class EdgeNames(QWidget):
    """Lies over the preview's picture area and lets every click and movement through."""

    def __init__(self, view, panel) -> None:
        super().__init__(view.preview)
        self._view, self._panel = view, panel
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.hide()
        view.preview.page_painted.connect(self.follow)
        view.preview.pages_shown.connect(self.follow)           # (also: no page any more)

    def follow(self) -> None:
        p, turned = self._view.preview, self._view.is_turned()
        if p.set_room(*((ROOM,) * 4 if turned else (0,) * 4)):
            return                                          # it painted again, and that came back here
        self._panel.set_page_turned(turned)
        self.setVisible(turned)
        if turned:
            self.setGeometry(p._img_label.geometry())
            self.raise_()
            p._place_corner_extras()        # the round buttons stay above it
            self.update()

    def paintEvent(self, _ev) -> None:      # noqa: N802
        page = self._view.preview.turned_page_rect()
        if page is None:
            return
        page.translate(-QPointF(self.pos()))
        p = QPainter(self)
        f = QFont(self.font())
        f.setPixelSize(11)
        p.setFont(f)
        p.setPen(self.palette().windowText().color())
        high = QFontMetricsF(f).height()
        left, top, right, bottom = edge_names(self._view.preview.view_rotation())
        c = page.center()
        for words, x, y, angle in ((left, page.left() - 3 - high / 2, c.y(), -90), (top, c.x(), page.top() - 3 - high / 2, 0),
                                   (right, page.right() + 3 + high / 2, c.y(), 90),
                                   (bottom, c.x(), page.bottom() + 3 + high / 2, 0)):
            p.save()
            p.translate(x, y)
            p.rotate(angle)
            p.drawText(QRectF(-150, -high / 2, 300, high), Qt.AlignmentFlag.AlignCenter, words)
            p.restore()
        p.end()
