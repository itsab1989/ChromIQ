"""The box on the left of the Measure tab: what to read now, and below a fine line how the last reading went.

How it looks and nothing else: give it a `Now` and a `Last` (`workflow/reading_now.py`, the words); it knows no tab and no
instrument. The coloured edge stands only while it is the person's turn, and the words say so too. It keeps its height;
only the person makes it larger, with the icon (`size_wanted`), to read it from a distance.
"""
from __future__ import annotations

import re
from collections import namedtuple
from functools import lru_cache

from PyQt6.QtCore import QPointF, QRect, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QSizePolicy, QToolButton, QWidget

from core.i18n import tr
from ui.styles import SPEC_GREEN
from workflow.reading_now import PERSON, Last, Now

LEFT, RIGHT = 22, 18
#: Below this height of the left side the box is the smaller one (a window of 1093 x 600).
LOW_COLUMN = 560
#: The height of its one line, while the settings are open below it.
ONE_LINE = 46

#: The ground of the lower half while it answers a click that did nothing: Light, Dark, Neutral.
HELD_GROUND = ("#e4eee9", "#2c3733", "#d3d3d3")

#: letter, height of the upper and of the lower part, headline and details of the last reading, words above the letter,
#: a title without a letter, the gap below the words above the letter, the first line beside it, swatch, round
Sizes = namedtuple("Sizes", "letter top low head small kick title gap first swatch round")
NORMAL = Sizes(66, 112, 72, 16, 12, 13, 24, 11, 17, 34, 26)
SMALL = Sizes(48, 74, 58, 14, 11, 13, 20, 8, 15, 34, 26)


def large_sizes(height: int) -> Sizes:
    """As high as there is room: the letter's part gets three fifths, everything else grows with it."""
    top = round(height * .60)
    letter = max(48, min(150, round(top * .62)))
    m = letter / 116
    return Sizes(letter, top, height - top, max(17, round(22 * m)), max(12, round(15 * m)), max(14, round(18 * m)),
                 max(20, round(34 * m)), round(20 * m), max(16, round(26 * m)), round(64 * m), round(44 * m))


def _f(px, bold=False) -> QFont:
    f = QFont("Inter")
    f.setPixelSize(int(px))
    f.setWeight(QFont.Weight.Bold if bold else QFont.Weight.Normal)
    return f


class SizeButton(QToolButton):
    """The quiet icon at the box's top right: two arrows apart (larger) or together (smaller). It never takes the
    keyboard, so the keys go on to the reading."""

    def __init__(self, parent) -> None:
        super().__init__(parent)
        self.large = False
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(28, 28)
        self.say(False)

    def say(self, large: bool) -> None:
        self.large = large
        words = tr("Smaller") if large else tr("Larger, to read from a distance")
        self.setToolTip(words)
        self.setAccessibleName(words)
        self.update()

    def paintEvent(self, _ev) -> None:      # noqa: N802
        from ui.theme import by_mode
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        ink = QColor(by_mode("#7d7872", "#a0a0a0", "#4a4a4a"))
        if self.underMouse():               # full ink on a soft round ground
            ink = self.palette().windowText().color()
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(by_mode("#ebe7e1", "#383838", "#d2d2d2")))
            p.drawEllipse(QRectF(0, 0, 28, 28))
            p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(ink, 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        far, near, back = (7, 1.5, -5) if not self.large else (1.5, 7, 5)
        for a in (1, -1):                   # the arrow at the top right, then the one at the bottom left
            tip, end = QPointF(14 + a * far, 14 - a * far), QPointF(14 + a * near, 14 - a * near)
            p.drawLine(end, tip)
            p.drawPolyline([QPointF(tip.x() + a * back, tip.y()), tip, QPointF(tip.x(), tip.y() - a * back)])
        p.end()


class ReadingCard(QWidget):
    size_wanted = pyqtSignal(bool)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.now, self.last = Now(), Last()
        self.low = self.large = self.line = False
        self.extra = 0              # higher by this much (a pause in a low window)
        self.beside_at = []         # where the rows beside the letter were drawn: (middle, height, end)
        self.beside_from = 0        # their left edge, and where the small words above the letter end: (x, y)
        self.kicker_at = (0, 0)
        self.covered = False        # another page lies on it (`ui/reading_pause.py`): only the frame is drawn
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.icon = SizeButton(self)
        self.icon.clicked.connect(self._icon_clicked)
        self.fit(False, False)

    def _icon_clicked(self) -> None:
        self.size_wanted.emit(not self.large)

    def fit(self, low: bool, large: bool, line: bool = False, extra: int = 0) -> None:
        """*low*: the column is low. *large*: as high as there is room. *line*: one line, what to do now. *extra*:
        higher by this much."""
        s = SMALL if low else NORMAL
        self.low, self.large, self.line, self.extra = low, large and not line, line, extra
        large = self.large
        if large:
            self.setMinimumHeight(s.top + s.low)
            self.setMaximumHeight(16777215)
        else:
            self.setFixedHeight(ONE_LINE if line else s.top + s.low + extra)
        self.icon.setVisible(not line)
        self.setSizePolicy(QSizePolicy.Policy.Preferred,
                           QSizePolicy.Policy.Expanding if large else QSizePolicy.Policy.Fixed)
        if self.icon.large != large:
            self.icon.say(large)
        self.update()

    def resizeEvent(self, ev) -> None:      # noqa: N802
        super().resizeEvent(ev)
        self.icon.move(self.width() - 39, 11)       # the arrows end where the line below ends

    def sizes(self) -> Sizes:
        return large_sizes(self.height()) if self.large else SMALL if self.low else NORMAL

    def say(self, now: Now, last: Last) -> None:
        if (now, last) != (self.now, self.last):
            self.now, self.last = now, last
            self.setAccessibleName("\n".join(x for x in (now.spoken(), last.spoken()) if x))
            self.update()

    # ------------------------------------------------------------------ paint
    def paintEvent(self, _ev) -> None:      # noqa: N802
        from ui.theme import accent_for, by_mode
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        self.ink = self.palette().windowText().color()
        self.dim = QColor(by_mode("#6f6b66", "#a5a5a5", "#4a4a4a"))
        self.accent = QColor(accent_for(SPEC_GREEN))
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 6, 6)
        p.fillPath(path, QColor(by_mode("#fbfaf8", "#232323", "#e9e9e9")))
        if self.now.actor == PERSON:        # the edge says: it is your turn (and so do the words)
            p.save()
            p.setClipPath(path)
            p.fillRect(QRectF(0, 0, 5, self.height()), self.accent)
            p.restore()
        p.setPen(QPen(QColor(by_mode("#cfcac4", "#3a3a3a", "#9a9a9a")), 1))
        p.drawPath(path)
        if self.covered:
            p.end()
            return
        s = self.sizes()
        if self.last.kind == "held":        # the lower half's own ground, still: something was answered here
            p.save()
            p.setClipPath(path)
            top = 0 if self.line else s.top
            p.fillRect(QRectF(5, top, self.width() - 5, self.height() - top), QColor(by_mode(*HELD_GROUND)))
            p.restore()
            p.setPen(QPen(QColor(by_mode("#cfcac4", "#3a3a3a", "#9a9a9a")), 1))
            p.drawPath(path)
        if self.line:
            self._one_line(p)
            p.end()
            return
        if self.now.label:
            self._now(p, s)
        else:
            self._title(p, s)
        p.setPen(QPen(QColor(by_mode("#dedad4", "#383838", "#b5b5b5")), 1))
        p.drawLine(LEFT, s.top, self.width() - RIGHT, s.top)
        self._last(p, QRect(LEFT, s.top, self.width() - LEFT - RIGHT, s.low), s)
        p.end()

    def _text(self, p, x, middle, text, font, room) -> float:
        """*text* with its capitals centred on *middle*, a little smaller where it does not fit; answers its end."""
        font, text = shown(text, font, room)
        fm = QFontMetrics(font)
        p.setFont(font)
        p.drawText(QPointF(x, middle + fm.capHeight() / 2), text)
        return x + fm.horizontalAdvance(text)

    def _one_line(self, p) -> None:
        n, room = self.now, self.width() - LEFT - RIGHT
        p.setPen(self.ink)
        if self.last.kind == "held":
            ring = QRectF(LEFT, self.height() / 2 - 10, 20, 20)
            self._ring(p, ring, False, self.ink)
            p.setPen(self.ink)
            self._text(p, LEFT + 29, self.height() / 2, self.last.short, _f(17, True), room - 29)
            return
        head = n.in_one_line() if n.label else n.title
        x = self._text(p, LEFT, self.height() / 2, head, _f(17, True), room) + 12
        if n.lines and self.width() - RIGHT - x > 40:
            p.setPen(self.dim)
            self._text(p, x, self.height() / 2, n.brief or n.lines[0], _f(13), self.width() - RIGHT - x)

    def _title(self, p, s) -> None:
        """No letter: a pause, an open window. The title stands on up to three lines, what to do on up to two."""
        n, room = self.now, self.width() - LEFT - 48
        wide = self.width() - LEFT - RIGHT
        f, rows, kick, told = title_and_told(n, s, room, wide, self.low, self.large)
        step = f.pixelSize() * 1.22
        gap, more = s.kick * (TOLD_GAP if self.large else 1.9), kick * 1.35
        below = gap + more * (len(told) - 1) if told else 0
        y = s.top / 2 - (step * (len(rows) - 1) + below) / 2
        p.setPen(self.ink)
        for row in rows:
            self._text(p, LEFT, y, row, f, room)
            y += step
        p.setPen(self.dim)
        for i, row in enumerate(told):
            self._text(p, LEFT, y - step + gap + i * more, row, _f(kick), wide)

    def _now(self, p, s) -> None:
        n = self.now
        above = QFontMetrics(_f(s.kick)).capHeight()
        f = _f(s.letter, True)
        while QFontMetrics(f).horizontalAdvance(n.label) > self.width() * .5 and f.pixelSize() > 20:
            f.setPixelSize(f.pixelSize() - 4)
        while self.large and f.pixelSize() > NORMAL.letter and not self._words_fit(f, s):
            f.setPixelSize(f.pixelSize() - 4)
        cap = QFontMetrics(f).capHeight()
        y = (s.top - above - s.gap - cap) / 2
        p.setPen(self.dim)
        self._text(p, LEFT, y + above / 2, n.kicker, _f(s.kick), self.width() - LEFT - 48)
        mid = y + above + s.gap + cap / 2
        p.setPen(self.ink)
        # (the letter's own left edge on the line of the words above it)
        end = self._text(p, LEFT - QFontMetrics(f).leftBearing(n.label[0]), mid, n.label, f, self.width())
        x = end + max(22, f.pixelSize() * .26)
        if n.colour:
            self._swatch(p, QRectF(x, mid - s.swatch / 2, s.swatch, s.swatch), n.colour)
            x += s.swatch + 12
        if n.passes:
            x = self._rounds(p, x, mid, n.passes, s.round)
        if not n.lines:
            return
        room, quiet, two = self.width() - x - RIGHT, bool(n.colour), len(n.lines) > 1
        rows = self._beside(n, s, room if self.large else min(room, self.width() - x - 42))
        self.beside_at = []
        self.kicker_at = (LEFT + QFontMetrics(_f(s.kick)).horizontalAdvance(n.kicker), y + above)
        if rows:
            high = [f.pixelSize() * 1.25 for _t, f, _d in rows]
            kicker = y + above
            y = min(mid, s.top - 5 - sum(high) / 2) - sum(high) / 2
            if self.large and x < LEFT + QFontMetrics(_f(s.kick)).horizontalAdvance(n.kicker) + 12:
                y = max(y, kicker + 8)      # (the small words above the letter reach over these rows)
            for (text, f, dim), h in zip(rows, high):
                p.setPen(self.dim if dim else self.ink)
                self.beside_at.append((y + h / 2, h / 1.25, self._text(p, x, y + h / 2, text, f, room)))
                self.beside_from = x
                y += h
            return
        step = s.first * .72 if two else 0
        p.setPen(self.dim if quiet else self.ink)
        self._text(p, x, mid - step, n.lines[0], _f(s.kick if quiet else s.first, not quiet), room)
        if two:
            p.setPen(self.dim)
            f, rows = self._second(n.lines[1], s, room)
            for i, row in enumerate(rows):
                self._text(p, x, mid + step + i * f.pixelSize() * 1.25, row, f, room)

    def _beside(self, n, s, room) -> list:
        """The words beside the letter where they need more than the usual two rows: what to do on two, as large as
        there is room. [(row, font, is it the quieter ink)], or nothing where the usual two rows have room."""
        start = 0 if not n.passes and not n.colour else 1
        if len(n.lines) <= start:
            return []
        most, top = (3 if self.low else 4), s.first if start == 0 else max(12, int(s.first * .78))
        alone = _f(top, start == 0)
        if QFontMetrics(alone).horizontalAdvance(n.lines[start]) <= room:
            return []
        others = [(x, _f(s.first if i == 0 and not n.colour else s.kick if i == 0 else max(12, int(s.first * .78)),
                         i == 0 and not n.colour), bool(i) or bool(n.colour))
                  for i, x in enumerate(n.lines) if i != start]
        # (the larger box is read from a distance: a third row before the letters become small)
        for allowed, least in (((2, 15), (3, 10)) if self.large else ((min(2, most - len(others)), 10),)):
            for size in range(top, least, -1):
                f = _f(size, start == 0)
                rows = rows_of(n.lines[start], f, room, 99)
                if len(rows) <= allowed:
                    told = [(x, f, start == 1) for x in rows]
                    for _text, f, quiet in others:      # (the page is never larger than what to do)
                        f.setPixelSize(min(f.pixelSize(), size) if quiet else f.pixelSize())
                    if self.large and start == 0:   # (a second step is as long as the first: on two rows as well)
                        others = [(x, f, quiet) for text, f, quiet in others for x in self._on_two(text, f, room)]
                    return told + others if start == 0 else others[:1] + told + others[1:]
        return []

    def _on_two(self, text, f, room) -> list:
        """*text* on one or two rows; *f* gets smaller until it is."""
        while len(rows_of(text, f, room, 99)) > 2 and f.pixelSize() > 11:
            f.setPixelSize(f.pixelSize() - 1)
        return rows_of(text, f, room, 2)

    def _second(self, text, s, room) -> tuple:
        """The second line beside the letter: on one line, a little smaller if need be, or on two where two have room."""
        px = max(12, int(s.first * .78))
        for most in ((2,) if self.large else (1,) if self.low else (1, 2)):
            for size in range(px, 10, -1):
                if len(rows_of(text, _f(size), room, 99)) <= most:
                    return _f(size), rows_of(text, _f(size), room, most)
        return _f(11), rows_of(text, _f(11), room, most)

    def _words_fit(self, letter, s) -> bool:
        """Is there room beside the large *letter* for the words, in a size that reads from a distance?"""
        n = self.now
        room = (self.width() - LEFT - RIGHT - QFontMetrics(letter).horizontalAdvance(n.label)
                - max(22, letter.pixelSize() * .26) - (s.swatch + 12 if n.colour else 0)
                - (2 * (s.round + 6) + 8 if n.passes else 0))
        first = _f(max(16, (s.kick if n.colour else s.first) * .7), not n.colour)
        second = _f(max(13, s.first * .78 * .7))
        one = bool(n.passes or n.colour)    # (then the first is short, and what to do comes second)
        return all(len(rows_of(x, first, room, 99)) <= (1 if one else 2) for x in n.lines[:1]) and all(
            len(rows_of(x, second, room, 99)) <= (3 if n.passes else 2) for x in n.lines[1:2])

    def _rounds(self, p, x, mid, wanted, d) -> float:
        """Two rounds: the pass that is done has a tick, the wanted one is filled."""
        from ui.theme import by_mode
        for i in (1, 2):
            r = QRectF(x, mid - d / 2, d, d)
            p.setPen(QPen(self.accent if i <= wanted else self.dim, 1.5))
            p.setBrush(self.accent if i == wanted else Qt.BrushStyle.NoBrush)
            p.drawEllipse(r)
            p.setBrush(Qt.BrushStyle.NoBrush)
            if i < wanted:
                self._mark(p, r, True, self.ink)
            else:
                p.setPen(QColor(by_mode("#121212", "#121212", "#ffffff")) if i == wanted else self.dim)
                p.setFont(_f(d * .54, True))
                p.drawText(r, Qt.AlignmentFlag.AlignCenter, str(i))
            x += d + 6
        return x + 8

    def _swatch(self, p, r, expected, measured=()) -> None:
        """The expected colour; with a reading, split as on the chart: expected above, measured below."""
        path = QPainterPath()
        path.addRoundedRect(r, 3, 3)
        p.fillPath(path, QColor(*expected))
        if measured:
            tri = QPainterPath(r.topRight())
            tri.lineTo(r.bottomRight())
            tri.lineTo(r.bottomLeft())
            tri.closeSubpath()
            p.fillPath(tri.intersected(path), QColor(*measured))
        p.setPen(QPen(self.dim, 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)

    @staticmethod
    def _mark(p, r, good, ink) -> None:
        """A tick or "!": the verdict without its colour."""
        c, d = r.center(), r.width()
        p.setPen(QPen(ink, max(1.6, d * .09), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                      Qt.PenJoinStyle.RoundJoin))
        if good:
            p.drawPolyline([QPointF(c.x() - d * .2, c.y() + d * .02), QPointF(c.x() - d * .05, c.y() + d * .17),
                            QPointF(c.x() + d * .22, c.y() - d * .17)])
        else:
            p.drawLine(QPointF(c.x(), c.y() - d * .24), QPointF(c.x(), c.y() + d * .06))
            p.drawPoint(QPointF(c.x(), c.y() + d * .24))

    def _ring(self, p, r, good, ink) -> None:
        p.setPen(QPen(ink, 1.5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(r)
        self._mark(p, r, good, ink)

    def _last(self, p, r, s) -> None:
        from ui.preview_details_fold import verdict_text_ink
        from ui.theme import active_mode
        g, x, mid = self.last, r.x(), r.y() + r.height() / 2
        if not g.kind:
            p.setPen(self.dim)
            self._text(p, x, mid, g.headline, _f(s.small + 1), r.width())
            return
        ink = self.ink if active_mode() == "neutral" or g.kind == "held" else QColor(verdict_text_ink(g.kind))
        side = min(r.height() - 26, max(40, s.swatch)) if g.expected else 0
        mark = s.head + 4
        room = r.width() - (side + 14 if side else 0) - mark - 9
        small, rows = detail_rows(g.detail, s, room, 4 if self.large else 2)
        fm_h, fm_s = QFontMetrics(_f(s.head, True)), QFontMetrics(_f(small))
        line, gap = fm_s.height() + 1, max(6, round(s.head * .56))
        high = fm_h.capHeight() + (gap + line * len(rows) - (line - fm_s.capHeight()) if rows else 0)
        y = mid - high / 2 + fm_h.capHeight() / 2
        if side:
            self._swatch(p, QRectF(x, mid - side / 2, side, side), g.expected, g.measured)
            x += side + 14
        ring = QRectF(x, y - mark / 2, mark, mark)
        self._ring(p, ring, g.kind == "ok", ink)
        x += mark + 9
        p.setPen(ink)
        head = _f(s.head, True)             # (in the larger box a long one goes smaller than `fitted` takes it)
        while head.pixelSize() > 12 and QFontMetrics(head).horizontalAdvance(g.headline) > r.right() - x:
            head.setPixelSize(head.pixelSize() - 1)
        self._text(p, x, y, g.headline, head, r.right() - x)
        p.setPen(self.dim)
        y += fm_h.capHeight() / 2 + gap + fm_s.capHeight() / 2
        for row in rows:
            self._text(p, x, y, row, _f(small), r.right() - x)
            y += line


# ---- how a text is made to fit (the tests ask the same functions) ------------------------------
def fitted(text: str, font: QFont, room: float) -> QFont:
    font, least = QFont(font), max(11, int(font.pixelSize() * .55))
    while font.pixelSize() > least and QFontMetrics(font).horizontalAdvance(text) > room:
        font.setPixelSize(font.pixelSize() - 1)
    return font


def shown(text: str, font: QFont, room: float) -> tuple:
    """How one line is drawn: its font, and the text, cut with a sign only where nothing smaller fits."""
    font = fitted(text, font, room)
    fm = QFontMetrics(font)
    # (a line that was broken to fit may be a part of a pixel wider than whole pixels allow)
    if fm.horizontalAdvance(text) > room + 1:
        text = fm.elidedText(text, Qt.TextElideMode.ElideRight, max(10, int(room)))
    return font, text


#: Chinese and Japanese have no spaces: a line may break after any sign, but none begins with one of `_NEVER_FIRST`.
_WIDE = "[\u3041-\u30ff\u3400-\u9fff]"
_NEVER_FIRST = "[、。，：；？！」』”）ーゃゅょっャュョッ]"
_PIECES = re.compile(rf"\s+|{_WIDE}{_NEVER_FIRST}*|(?:(?!{_WIDE})\S)+")


def rows_of(text: str, font: QFont, room: float, most: int) -> list:
    fm, out, line, gap = QFontMetrics(font), [], "", ""
    for piece in _PIECES.findall(text):
        if piece.isspace():
            gap = " "
            continue
        if line and fm.horizontalAdvance(line + gap + piece) > room:
            out.append(line)
            line = piece
        else:
            line = (line + gap + piece).strip()
        gap = ""
    out.append(line)
    if len(out) > most:                     # never cut in the middle without a sign
        out[most - 1] = fm.elidedText(" ".join(out[most - 1:]), Qt.TextElideMode.ElideRight, int(room))
    return out[:most]


def title_rows(text: str, px: int, room: float, most: int) -> tuple:
    """The largest size at which *text* stands on *most* lines, and those lines."""
    f = _f(px, True)
    longest = max(text.split() or [""], key=len)
    while f.pixelSize() > 13 and (len(rows_of(text, f, room, 99)) > most
                                  or QFontMetrics(f).horizontalAdvance(longest) > room):
        f.setPixelSize(f.pixelSize() - 1)
    return f, rows_of(text, f, room, most)


def title_and_told(n: Now, s: Sizes, room: float, wide: float, low: bool, large: bool) -> tuple:
    """The title and what to do below it. Where a title of two lines leaves one line for what to do and that is not
    enough for all of it, the title is made smaller, onto one line: what to do is never cut off for a large title."""
    if large and n.lines and n.larger:      # (never at the price of what to do in letters that read from a distance)
        more = _large_title_and_told(n.title, (*n.lines, n.larger), s, room, wide)
        usual = _large_title_and_told(n.title, tuple(n.lines), s, room, wide)
        if more[2] >= min(LARGE_TOLD, s.kick, usual[2]) and "".join(more[3]).replace(" ", "").endswith(
                n.larger.replace(" ", "")):     # (all of it, on one row or on several)
            return QFont(more[0]), list(more[1]), more[2], list(more[3])
    f, rows = title_rows(n.title, s.title, room, 2 if low and not large else 3)
    if len(rows) > 1 and not large and n.lines:
        one = title_rows(n.title, s.title, room, 1)
        if len(rows_of(" ".join(n.lines), _f(11), wide, 99)) == 1 or "…" in one[1][0]:
            return (f, rows, *told_rows(n.lines, s.kick, wide, 1))
        f, rows = one
    if large and n.lines:
        f, rows, kick, told = _large_title_and_told(n.title, tuple(n.lines), s, room, wide)
        return QFont(f), list(rows), kick, list(told)
    return (f, rows, *told_rows(n.lines, s.kick, wide, 2))


#: What stays free above and below the words in the larger box's upper part, together.
LARGE_FREE = 44
#: From this size on what to do is read from a distance; the title gives up some of its own size for it.
LARGE_TOLD = 18
#: From the middle of the title's last row to the first row below it, in the larger box.
TOLD_GAP = 2.2


def title_height(f: QFont, rows: list, s: Sizes, kick: int, told: list) -> float:
    """From the top of the title to the bottom of what to do, spaced as `_title` draws them."""
    return f.pixelSize() * 1.22 * len(rows) + s.kick * TOLD_GAP + kick * 1.35 * len(told)


@lru_cache(maxsize=32)            # asked at every painting, and up to 65 ms of measuring in a low window
def _large_title_and_told(title: str, lines: tuple, s: Sizes, room: float, wide: float) -> tuple:
    """2027-01-01: the larger box is there to be read from a distance, and that goes for what to do as well. With two
    rows for it at most, a long instruction stayed as small as in the normal box beside a title of 44 pixels."""
    best = None
    for px in range(s.title, 25, -2):
        f, rows = title_rows(title, px, room, 3)
        for kick in range(s.kick, 10, -1):
            told = [r for x in lines for r in rows_of(x, _f(kick), wide, 99)]
            if title_height(f, rows, s, kick, told) <= s.top - LARGE_FREE:
                if best is None or kick > best[2]:
                    best = f, rows, kick, told
                break
        if best and best[2] >= min(LARGE_TOLD, s.kick):
            return best
    if best:
        return best
    f, rows = title_rows(title, s.title, room, 3)
    return (f, rows, *told_rows(lines, s.kick, wide, 2))


def told_rows(lines, px: int, room: float, most: int) -> tuple:
    """What to do, below a title: every sentence on its own row while there are rows, or broken, or smaller."""
    if not lines:
        return px, []
    for size in range(px, 10, -1):
        rows = [r for x in lines for r in rows_of(x, _f(size), room, 99)]
        if len(rows) <= most:
            return size, rows
    if most == 1:                       # no room for more: the first sentence whole
        return px, [lines[0]]
    return 11, rows_of(" ".join(lines), _f(11), room, most)


def detail_rows(text: str, s: Sizes, room: float, most: int) -> tuple:
    """The details of the last reading: a little smaller before anything is cut off."""
    if not text:
        return s.small, []
    small = s.small
    while small > 11:
        rows = rows_of(text, _f(small), room, 99)
        if len(rows) <= most and s.head + 12 + len(rows) * small * 1.25 < s.low - 16:
            break
        small -= 1
    return small, rows_of(text, _f(small), room, most)
