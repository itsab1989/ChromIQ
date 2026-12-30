"""The pause after a page, in the box on the left of the Measure tab: what is done, what is worth a second look, and the
two buttons. It knows no tab: give it a `PagePause` (`workflow/reading_now.py`), listen to `reread` and `go_on`. It stays
until the pause ends and takes no keyboard focus, so Return and the space bar keep the meaning the Measure tab gives them.
"""
from __future__ import annotations

from PyQt6.QtCore import QEvent, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFontMetrics, QPainter, QPen
from PyQt6.QtWidgets import QPushButton, QWidget

from ui.reading_card import LEFT, RIGHT, _f, rows_of, title_rows
from ui.styles import SPEC_GREEN
from ui.tooltip_button import TooltipButton
from workflow.reading_now import PagePause


class PausePage(QWidget):
    reread = pyqtSignal()
    go_on = pyqtSignal()

    def __init__(self, card, help_text: tuple) -> None:
        super().__init__(card)
        from ui.widgets import tint_dialog_primary
        self.card, self.said = card, PagePause()
        self.top_of_buttons = 0
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.left, self.right = QPushButton(self), QPushButton(self)
        self.right.setObjectName("primary")
        self.left.clicked.connect(self.reread)
        self.right.clicked.connect(self.go_on)
        for b in (self.left, self.right):
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        tint_dialog_primary(self, SPEC_GREEN)
        self.help = TooltipButton(*help_text, self)
        self.help.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        card.installEventFilter(self)
        self.hide()

    def eventFilter(self, _obj, ev) -> bool:      # noqa: N802 - the card's size is this page's size
        if ev.type() == QEvent.Type.Resize and not self.isHidden():
            self.fit()
        return False

    def say(self, said: PagePause) -> None:
        self.said = said
        self.left.setText(said.reread.replace("&", "&&"))
        self.right.setText(said.go_on.replace("&", "&&"))
        self.left.setToolTip(said.reread_tip)
        self.setToolTip("\n".join([said.head, *said.full]) if said.full else "")
        self.setAccessibleName(" ".join([said.title, said.text, said.head, *said.full, said.click]))
        self.fit()

    def fit(self) -> None:
        """Over the whole card; the buttons stand on its lower edge, the longer text gets the more room."""
        self.setGeometry(self.card.rect())
        w, h, large, low = self.width(), self.height(), self.card.large, self.card.low
        high, below = (40, 18) if large else (34, 10) if low else (36, 12)
        room = w - LEFT - RIGHT - 10
        a, b = (max(x.sizeHint().width(), 120) for x in (self.left, self.right))
        if a + b > room:
            a = room * a // (a + b)
            b = room - a
        self.top_of_buttons = h - below - high
        for x in (self.left, self.right):
            x.setFixedHeight(high)
        self.left.setGeometry(LEFT, self.top_of_buttons, a, high)
        self.right.setGeometry(w - RIGHT - b, self.top_of_buttons, b, high)
        s = self.help.sizeHint()
        self.help.move(w - 39 - 6 - s.width(), 25 - s.height() // 2)      # beside the icon for the size
        self.update()

    def marks_line(self, font, room) -> str:
        """The marked strips in one line; what does not fit is counted (all of them are in the log and the tooltip)."""
        s, fm = self.said, QFontMetrics(font)
        for n in range(len(s.marks), 0, -1):
            rest = len(s.marks) - n
            text = s.head + " " + ", ".join(s.marks[:n]) + (" " + s.more.format(n=rest) if rest else "")
            if fm.horizontalAdvance(text) <= room:
                return text
        return s.head

    def paintEvent(self, _ev) -> None:      # noqa: N802
        from ui.theme import by_mode
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        self.ink = self.palette().windowText().color()
        self.dim = QColor(by_mode("#6f6b66", "#a5a5a5", "#4a4a4a"))
        self.fine = QPen(QColor(by_mode("#dedad4", "#383838", "#b5b5b5")), 1)
        (self._large if self.card.large else self._normal)(p, self.width() - LEFT - RIGHT)
        p.end()

    def _rows(self, p, y, text, font, room, step, most) -> float:
        for row in rows_of(text, font, room, most):
            self.card._text(p, LEFT, y, row, font, room)
            y += step
        return y

    def _normal(self, p, room) -> None:
        c, s = self.card, self.said
        small, title, px, step = (11, 19, 12, 16) if c.low else (13, 22, 13, 17)
        from core.i18n import tr
        y = 14 if c.low else 17
        p.setPen(self.dim)
        c._text(p, LEFT, y, tr("Paused"), _f(small), room - 70)
        p.setPen(self.ink)
        y += 21 if c.low else 25
        c._text(p, LEFT, y, s.title, _f(title, True), room - 60)
        y += 22 if c.low else 23
        most = 2 if c.low else 3
        while px > 11 and len(rows_of(s.text, _f(px), room, 99)) > 2:
            px -= 1
        two = len(rows_of(s.text, _f(px), room, 99)) <= 2
        y = self._rows(p, y, s.text, _f(px), room, step, most)
        if two and not c.low:
            p.setPen(self.dim)
            whole = len(rows_of(s.click, _f(11), room, 99)) <= 1
            c._text(p, LEFT, y, s.click if whole else s.short or s.click, _f(px), room)
        bottom = self.top_of_buttons
        line = bottom - (22 if c.low else 24)
        p.setPen(self.fine)
        p.drawLine(LEFT, line - 1, self.width() - RIGHT, line - 1)
        p.setPen(self.ink if s.marks else self.dim)
        f = _f(px, bool(s.marks))
        c._text(p, LEFT, (line + bottom) / 2, self.marks_line(f, room) if s.marks else s.head, f, room)

    def _large(self, p, room) -> None:
        c, s, m = self.card, self.said, min(1.0, self.height() / 420)
        small, px = max(13, round(18 * m)), max(13, round(18 * m))
        from core.i18n import tr
        y = 14 + small
        p.setPen(self.dim)
        c._text(p, LEFT, y, tr("Paused"), _f(small), room - 80)
        p.setPen(self.ink)
        f, rows = title_rows(s.title, max(22, round(34 * m)), room, 2)
        y += small + f.pixelSize() * .75
        for row in rows:
            c._text(p, LEFT, y, row, f, room)
            y += f.pixelSize() * 1.2
        y += px * .3
        for text, pen in ((s.text, self.ink), (s.click, self.dim)):
            p.setPen(pen)
            y = self._rows(p, y, text, _f(px), room, px * 1.4, 3) + px * .25
        p.setPen(self.fine)
        p.drawLine(LEFT, int(y), LEFT + room, int(y))
        y += px * 1.1
        p.setPen(self.ink if s.full else self.dim)
        c._text(p, LEFT, y, s.head, _f(px, bool(s.full)), room)
        y += px * 1.5
        fits = max(1, int((self.top_of_buttons - y) // (px * 1.4)))
        lines = s.full if len(s.full) <= fits else (*s.full[:fits - 1], s.more.format(n=len(s.full) - fits + 1))
        p.setPen(self.dim)
        for row in lines:
            c._text(p, LEFT, y, row, _f(px), room)
            y += px * 1.4
