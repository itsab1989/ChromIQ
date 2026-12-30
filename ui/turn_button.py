"""The round button that turns the chart on the Measure tab (`ui.turned_view`), left of the fold's in the corner."""
from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QPainter, QPen

from core.i18n import tr
from ui.preview_details_fold import PILL, RING, CornerFoldButton


def draw_symbol(p: QPainter, c: QPointF, ink: QColor, ground: QColor, kind: str = "A") -> None:
    """An upright sheet and a lying one, overlapping; no curved arrow (the owner, 2026-12-30).
    A: the lying sheet filled. B, the one in use: the lying sheet with two strip lines (A and C look like an open padlock
    at the real size). C: both in outline."""
    pen = QPen(ink, 1.4, join=Qt.PenJoinStyle.RoundJoin)
    up = QRectF(c.x() - 5.4, c.y() - 6.0, 6.8, 9.6)
    flat = QRectF(c.x() - 3.2, c.y() - 1.0, 9.0, 6.2)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(up, .8, .8)
    # a gap, so that the front sheet stands clear of the other (up and to the left only: the ring stays whole)
    p.fillRect(flat.adjusted(-2.0, -2.0, 0, 0), ground)
    p.setPen(pen)
    p.setBrush(ink if kind == "A" else ground)
    p.drawRoundedRect(flat, .8, .8)
    if kind == "B":
        p.setPen(QPen(ink, 1.1))
        for dy in (2.1, 4.1):
            p.drawLine(QPointF(flat.left() + 1.8, flat.top() + dy), QPointF(flat.right() - 1.8, flat.top() + dy))


class TurnButton(CornerFoldButton):
    """An upright and a lying sheet. *view*: the `TurnedView` it turns; None for a picture of the button alone."""

    kind = "B"

    def __init__(self, view, parent) -> None:
        super().__init__(None, parent)
        self._view = view
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)     # (while measuring the keyboard belongs to the instrument)
        self.setAccessibleName(tr("Turn the chart"))
        self.setToolTip(tr(
            "Turn the chart: show it with its strips lying across, as the sheet lies in front of you on the ruler "
            "board, or upright, as it is printed.\n\nOnly the picture turns. The file, the print and the measurement "
            "stay as they are, and you can turn it at any time, also while you measure."))
        if view is not None:
            self.clicked.connect(view.toggle)
            view.preview.corner_placed.connect(self.place)
            self.place()

    def place(self) -> None:
        """Left of the fold's button, or in its place while that one is away; the fold's badge steps aside."""
        p = self._view.preview
        ex = getattr(p, "_corner_extras", None)
        self.setVisible(bool(ex) and self._view.available())
        if not ex or not self._view.available():
            return
        fold, badge = ex
        there = fold.isVisibleTo(p)
        self.set_colours(*fold._colours)
        self.move(fold.x() - (self.width() - 2 if there else 0), fold.y())
        badge.move(max(0, self.x() - badge.width() - 4), badge.y())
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
        draw_symbol(p, r.center(), ink, ground, self.kind)
        p.end()
