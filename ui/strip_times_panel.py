"""The strip reading times under the chart preview: one small bar per strip.

Each strip that was read has a bar **under the strip it belongs to** (#131,
Knut 2026-07-26). Until 4.3.134 its time stood there as a number turned on its
side; on a chart with narrow strips there was no room for all of them. The
bars are Basti's choice (2026-12-29, 4.3.135):

* a bar's height is its time against the shortest good time OF THAT STRIP; a
  thin line across all strips marks that time, and a bar that reaches it was
  read slowly enough;
* green: read well (the newest one in full colour); amber: accepted although
  too fast; magenta with an ✕ under it: reading that strip failed;
* the newest strip's time stands above its bar, always; the others' too where
  every one of them has room;
* the panel is always equally high, so nothing painted here can decide how
  high the chart is.

The panel knows nothing about measuring and judges nothing: the tab gives it
the verdict and the limit that belong to each strip, and a *position provider*
answering "where is strip N right now?". Positions are asked at PAINT time,
never stored: stored ones kept the old spacing when the chart changed its size
(Sebastian, 2026-08-11).
"""
from __future__ import annotations

from typing import Callable, NamedTuple

from PyQt6.QtCore import QEvent, QPoint, QPointF, QRectF, QSize, Qt
from PyQt6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PyQt6.QtWidgets import QWidget

from core.i18n import decimal_text, tr
from ui.styles import SPEC_AMBER, SPEC_GREEN, SPEC_MAGENTA

GOOD, FAST, FAILED = "good", "fast", "failed"
#: ChromIQ's own accents (Basti, 2026-12-29), also for the verdict's line and
#: the fold's badge
_INK = {GOOD: SPEC_GREEN, FAST: SPEC_AMBER, FAILED: SPEC_MAGENTA}
VERDICT_INK = {"ok": SPEC_GREEN, "close": SPEC_AMBER, "fast": SPEC_MAGENTA}


class Bar(NamedTuple):
    """One strip that was read."""
    index: int                      #: the strip's place on the page
    seconds: float
    state: str = GOOD               #: the verdict, as the tab gave it
    limit: "float | None" = None    #: the shortest good time of this strip


class Drawing(NamedTuple):
    """What a paint draws, in this panel's own coordinates."""
    bars: "list[tuple[Bar, QRectF, bool]]"      #: the strip, its bar, hollow?
    numbers: "list[tuple[int, QRectF, str]]"    #: strip, place, text
    band: "QRectF | None"                       #: from the line to the base
    label: "tuple[QRectF, str] | None"          #: the line's words


def _mix(a: QColor, b: QColor, share: float) -> QColor:
    return QColor(*(round(p + (q - p) * share) for p, q in zip(
        (a.red(), a.green(), a.blue()), (b.red(), b.green(), b.blue()))))


class StripTimesPanel(QWidget):
    """One bar per strip read, drawn under the preview."""

    #: the panel's height, always the same
    HEIGHT = 58
    BASE = 45               #: the line the bars stand on
    FULL = 26               #: a bar at twice the limit, and the highest one
    LEAST = 6               #: the lowest one
    NUMBERS = 8             #: the middle of the numbers above the bars
    CROSS = 52              #: the middle of a failed strip's ✕
    WIDEST = 12             #: a bar's greatest width
    HOLLOW = 7              #: from this width a too-fast bar is hollow
    AIR = 4                 #: the least room between two numbers

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._reference: "QWidget | None" = None
        self._moving_part: "QWidget | None" = None
        self._provider: "Callable[[], list[int]] | None" = None
        self._bars: "list[Bar]" = []
        #: the strip read last
        self.newest: "int | None" = None
        self.setVisible(False)

    # ---- content ----------------------------------------------------------
    def set_reference_widget(self, widget: "QWidget | None",
                             moving_part: "QWidget | None" = None) -> None:
        """The widget whose coordinates the provider's x values are in (the
        chart preview). They are mapped into this panel at paint time, when
        both have their real places. The panel watches it for resizes, and
        *moving_part*, the chart's own area in it, which also changes alone."""
        for w in (self._reference, self._moving_part):
            if w is not None:
                w.removeEventFilter(self)
        self._reference, self._moving_part = widget, moving_part
        for w in (widget, moving_part):
            if w is not None:
                w.installEventFilter(self)

    def set_position_provider(
            self, provider: "Callable[[], list[int]] | None") -> None:
        """A callable answering, right now, where each strip of the current
        page sits: x centres in the reference widget's coordinates, by the
        strip's place on the page. Asked again at every paint."""
        self._provider = provider

    def eventFilter(self, obj, ev) -> bool:      # noqa: N802
        if ev.type() in (QEvent.Type.Resize, QEvent.Type.Move):
            # (a window being torn down: the preview still moves while this
            # panel's own attributes are already gone)
            mine = self.__dict__
            if obj in (mine.get("_reference"), mine.get("_moving_part")):
                self.update()
        return False

    def set_bars(self, bars) -> None:
        """The strips read on this page."""
        self._bars = sorted(bars)
        self.setVisible(bool(self._bars))
        self.setMinimumHeight(self.sizeHint().height())
        self.updateGeometry()
        self.update()

    def clear(self) -> None:
        self.set_bars([])

    def shared_limit(self) -> "float | None":
        """The shortest good time, where every strip on the page has the same."""
        known = [b.limit for b in self._bars if b.limit]
        return known[0] if known and max(known) - min(known) < 1e-6 else None

    # ---- geometry ---------------------------------------------------------
    def sizeHint(self) -> QSize:      # noqa: N802
        return QSize(200, self.HEIGHT if self._bars else 0)

    def minimumSizeHint(self) -> QSize:      # noqa: N802
        return self.sizeHint()

    def _font(self, *, bold: bool = False) -> QFont:
        """The interface's normal size (Knut, #131 2026-07-27), as long as it
        fits above the highest bar."""
        f = QFont(self.font())
        f.setBold(bold)
        room = 2 * self.NUMBERS + 2
        if QFontMetricsF(f).height() > room:
            f.setPixelSize(12)
        return f

    def _offset(self) -> int:
        if self._reference is None:
            return 0
        try:
            return self.mapFromGlobal(
                self._reference.mapToGlobal(QPoint(0, 0))).x()
        except Exception:      # noqa: BLE001 - never break a paint
            return 0

    def drawing(self) -> "Drawing | None":
        """Everything the next paint draws. Decides nothing for the layout."""
        try:
            xs = [x + self._offset() for x in self._provider()]
        except Exception:      # noqa: BLE001 - never break a paint
            return None
        bars = [b for b in self._bars if 0 <= b.index < len(xs)]
        if not bars:
            return None
        across = sorted(xs)
        gaps = [b - a for a, b in zip(across, across[1:])]
        pitch = min(gaps) if gaps else 2.0 * self.WIDEST
        if pitch < 2:       # a chart turned on its side: strips above each other
            pitch = min(30.0, self.width() / (len(xs) + 1))
            first = (self.width() - pitch * (len(xs) - 1)) / 2
            xs = [first + pitch * i for i in range(len(xs))]
            across = xs
        wide = max(2.0, min(pitch * .66, self.WIDEST))
        half = self.FULL / 2
        limits = any(b.limit for b in bars)
        common = self.shared_limit()
        longest = max(b.seconds for b in bars) or 1.0
        out = []
        for b in bars:
            limit = b.limit or common
            if limit:
                h = b.seconds / limit * half
                if b.state == FAST or (b.state == FAILED and b.seconds < limit):
                    h = min(h, half - 1.5)          # clearly below the line
                elif b.state == GOOD:
                    h = max(h, half)                # the verdict's own margin
            else:
                h = b.seconds / longest * self.FULL
            h = max(self.LEAST, min(self.FULL, h))
            out.append((b, QRectF(xs[b.index] - wide / 2, self.BASE - h, wide, h),
                        b.state == FAST and wide >= self.HOLLOW))
        band = label = None
        if limits:
            left = max(0.0, across[0] - pitch / 2 - 4)
            right = min(float(self.width()), across[-1] + pitch / 2 + 4)
            band = QRectF(left, self.BASE - half, right - left, half)
            text = (tr("min {secs} s").format(secs=tenths(common, up=True))
                    if common else tr("minimum"))
            fm = QFontMetricsF(self._font())
            w = fm.horizontalAdvance(text) + 1
            for x in (right + 5, left - 5 - w):
                if 0 <= x and x + w <= self.width():
                    label = (QRectF(x, band.top() - fm.height() / 2, w,
                                    fm.height()), text)
                    break
        return Drawing(out, self._numbers(out), band, label)

    def _numbers(self, bars) -> "list[tuple[int, QRectF, str]]":
        """All of them where no two come close, else only the newest's."""
        out = []
        for b, r, _hollow in bars:
            newest = b.index == self.newest
            text = tenths(b.seconds, up=None if b.state != FAST else False)
            if newest:
                text = tr("{secs} s").format(secs=text)
            fm = QFontMetricsF(self._font(bold=newest))
            w = fm.horizontalAdvance(text) + 1
            x = max(0.0, min(self.width() - w, r.center().x() - w / 2))
            out.append((b.index, QRectF(x, self.NUMBERS - fm.height() / 2, w,
                                        fm.height()), text))
        row = sorted(out, key=lambda n: n[1].left())
        if all(b[1].left() - a[1].right() >= self.AIR
               for a, b in zip(row, row[1:])):
            return row
        return [n for n in out if n[0] == self.newest]

    # ---- painting ---------------------------------------------------------
    def paintEvent(self, _ev) -> None:      # noqa: N802
        d = self.drawing()
        if d is None:
            return
        from ui.theme import ink_for
        ground = self.palette().window().color()
        ink = self.palette().windowText().color()
        # (asked at paint time: the appearance may be switched under the panel)
        dim = QColor(ink_for("#909090", level="dim"))
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        if d.band is not None:
            p.fillRect(d.band, _mix(ground, dim, .18))
        for b, r, hollow in d.bars:
            colour = QColor(_INK[b.state])
            if b.state != FAILED and d.band is None:
                colour = dim                # nothing to judge it by
            elif b.state == GOOD and b.index != self.newest:
                colour = _mix(ground, colour, .62)
            radius = min(r.width() / 2, 2.0)
            if hollow and d.band is not None:
                p.setPen(QPen(colour, 1.3))
                p.setBrush(_mix(ground, colour, .25))
                p.drawRoundedRect(r.adjusted(.65, .65, -.65, -.65), radius, radius)
                p.setPen(Qt.PenStyle.NoPen)
            else:
                p.setBrush(colour)
                p.drawRoundedRect(r, radius, radius)
            if b.state == FAILED:
                a = max(1.4, min(2.5, r.width() * .45))
                at = QPointF(r.center().x(), self.CROSS)
                p.setPen(QPen(colour, 1.4))
                p.drawLine(at + QPointF(-a, -a), at + QPointF(a, a))
                p.drawLine(at + QPointF(-a, a), at + QPointF(a, -a))
                p.setPen(Qt.PenStyle.NoPen)
        if d.band is not None:
            p.setPen(QPen(dim, .9))
            p.drawLine(d.band.topLeft(), d.band.topRight())
        flags = Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextDontClip
        for i, r, text in d.numbers:
            newest = i == self.newest
            p.setFont(self._font(bold=newest))
            p.setPen(ink if newest else dim)
            p.drawText(r, flags, text)
        if d.label is not None:
            p.setFont(self._font())
            p.setPen(dim)
            p.drawText(d.label[0], flags, d.label[1])
        p.end()


def tenths(seconds: float, *, up: "bool | None" = None) -> str:
    """Seconds with one decimal. A limit is rounded up and a too-fast time
    down, as in the verdict's own sentence (`core.measure_pace`)."""
    from core.measure_pace import _tenths
    return decimal_text(seconds, 1) if up is None else _tenths(seconds, up=up)
