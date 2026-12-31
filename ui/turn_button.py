"""The round button that turns the chart on Measure and Create Chart (`ui.turned_view`), beside the fold's in the corner."""
from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen

from core.i18n import tr
from ui.preview_details_fold import PILL, RING, CornerFoldButton

STEP = PILL + 2 * RING - 2              #: from one round button to the next


def corner_room(two: bool) -> "tuple[int, int]":
    """How far the round buttons (*two*: the turn button and the fold's) reach from the right and from the lower edge of
    the picture area, with a little air: what nothing else may cover."""
    return 10 + PILL + (STEP if two else 0) + 6, 10 + PILL


def draw_symbol(p: QPainter, c: QPointF, ink: QColor) -> None:
    """An upright sheet and in front of it a lying one with two strip lines (the owner's choice; no curved arrow). The
    outline of the sheet behind has its three corners and ends straight, with the same gap above and beside the front
    one."""
    x, y = c.x() + .15, c.y() + .4
    up = QRectF(x - 6.1, y - 6.0, 6.8, 9.6)
    flat = QRectF(x - 3.2, y - 1.0, 9.0, 6.2)
    half, gap, r = .7, .8, .8
    behind = QPainterPath(QPointF(flat.left() - half - gap, up.bottom()))
    behind.lineTo(up.left() + r, up.bottom())
    behind.quadTo(up.bottomLeft(), QPointF(up.left(), up.bottom() - r))
    behind.lineTo(up.left(), up.top() + r)
    behind.quadTo(up.topLeft(), QPointF(up.left() + r, up.top()))
    behind.lineTo(up.right() - r, up.top())
    behind.quadTo(up.topRight(), QPointF(up.right(), up.top() + r))
    behind.lineTo(up.right(), flat.top() - half - gap)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(ink, 2 * half, cap=Qt.PenCapStyle.FlatCap, join=Qt.PenJoinStyle.RoundJoin))
    p.drawPath(behind)
    p.drawRoundedRect(flat, r, r)
    p.setPen(QPen(ink, 1.1))
    for dy in (2.1, 4.1):
        p.drawLine(QPointF(flat.left() + 1.8, flat.top() + dy), QPointF(flat.right() - 1.8, flat.top() + dy))


class TurnButton(CornerFoldButton):
    """An upright and a lying sheet. *view*: the `TurnedView` it turns; None for a picture of the button alone."""

    def __init__(self, view, parent) -> None:
        super().__init__(None, parent)
        self._view = view
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)     # (while measuring the keyboard belongs to the instrument)
        self.setAccessibleName(tr("Turn the chart"))
        self.setToolTip(tr(
            "Turn the chart by a quarter turn, and back.\n\nTurned, its strips lie across, as the sheet lies in front of "
            "you on the ruler board.\n\nOnly the picture turns. The file, the print and the measurement stay as they "
            "are, and you can turn it at any time, also while you measure.\n\nChromIQ remembers your choice, "
            "separately for pages in portrait and in landscape format."))
        if view is not None:
            self.clicked.connect(view.toggle)
            view.preview.corner_placed.connect(self.place)
            self.place()

    def place(self) -> None:
        """In the corner, on both tabs, with the fold's button left of it and that one's badge left of both. On Measure
        the fold comes with the measurement: neither jumps then."""
        p = self._view.preview
        ex = getattr(p, "_corner_extras", None)
        self.setVisible(bool(ex) and self._view.available())
        if not ex or not self._view.available():
            return
        fold, badge = ex
        self.set_colours(*fold._colours)
        self.move(fold.pos())
        fold.move(self.x() - STEP, fold.y())
        badge.move(max(0, fold.x() - badge.width() - 4), badge.y())
        for w in (fold, self, badge):
            w.raise_()

    def paintEvent(self, _event) -> None:         # noqa: N802
        ground, ink, _ring, edge = (QColor(c) for c in self._colours)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(RING, RING, PILL, PILL)
        p.setPen(QPen(edge, 1.0))
        p.setBrush(ground)
        p.drawEllipse(r.adjusted(.5, .5, -.5, -.5))
        draw_symbol(p, r.center(), ink)
        p.end()
