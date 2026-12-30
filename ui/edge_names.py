"""The names of the edges around a turned page on Create Chart (`ui.turned_view`): "Top" stands at the edge that is at
the top when the page is printed, wherever that edge lies on screen. So "Left margin" and every other left, right, top
and bottom of the settings, the numbers and the warnings can be found on the picture. Upright there is nothing to say,
and nothing is drawn."""
from __future__ import annotations

from unicodedata import east_asian_width

from PyQt6.QtCore import QObject, QPointF, QRectF, Qt
from PyQt6.QtGui import QFont, QFontMetricsF, QPainter
from PyQt6.QtWidgets import QWidget

from core.i18n import tr

ROOM = 17                   #: free on every side of the page, for its name


def edge_names(turn: int) -> "tuple[str, str, str, str]":
    """What the screen's left, top, right and bottom edge of a page turned by *turn* are called on the upright page."""
    left, top, right, bottom = tr("Left"), tr("Top"), tr("Right"), tr("Bottom")
    return (bottom, left, top, right) if turn == 90 else (top, right, bottom, left)


class EdgeNames(QWidget):
    """Lies in the preview's picture area, below the pointer's readout, and lets every click and movement through."""

    def __init__(self, view, panel) -> None:
        super().__init__(view.preview._img_label)
        self._view, self._panel = view, panel
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.hide()
        view.preview.page_painted.connect(self.follow)
        view.preview.pages_shown.connect(self.follow)           # (also: no page any more)

    def follow(self) -> None:
        p, turned = self._view.preview, self._view.is_turned()
        if p.set_room(*((ROOM,) * 4 if turned else p.AT_REST)):
            return                                          # it painted again, and that came back here
        self._panel.set_page_turned(turned)
        self.setVisible(turned)
        if turned:
            self.setGeometry(p._img_label.rect())
            self.lower()
            self.update()

    def paintEvent(self, _ev) -> None:      # noqa: N802
        page = self._view.preview.turned_page_rect()
        if page is None:
            return
        page.translate(-QPointF(self._view.preview._img_label.pos()))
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
            if angle and words and all(east_asian_width(ch) == "W" for ch in words):
                box = QRectF(-20, -150, 40, 300)        # Japanese and Chinese stand upright, one sign below the other
                words = "\n".join(words)
            else:
                p.rotate(angle)
                box = QRectF(-150, -high, 300, 2 * high)
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, words)
            p.restore()
        p.end()
