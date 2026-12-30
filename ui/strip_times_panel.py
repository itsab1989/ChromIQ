"""The strip reading times under the chart preview: one small bar per strip.

Each strip that was read has a bar **under the strip it belongs to** (#131,
Knut 2026-07-26). Until 4.3.134 its time stood there as a number turned on its
side; on a chart with narrow strips there was no room for all of them. The
bars are Basti's choice (2026-12-29, 4.3.135):

* a bar's height is its time against the shortest good time OF THAT STRIP; a
  thin line across all strips marks that time, and a bar that reaches it was
  read slowly enough;
* a bar has the colour the verdict line had for that strip: green, amber
  (close to the limit, or failed for a reason other than speed) or magenta
  (too fast); a quick pass of a good dual scan strip is amber and ends below
  the line (4.3.139); the older green ones are paler. Neutral, which has no hues,
  has dark and quiet bars instead;
* an ✕ under a bar, and nothing else, says that reading that strip failed;
* in a dual scan a bar is the second pass (the panel's title says so); a small
  1 under a bar says that it is the first one instead;
* a strip kept although it was read too fast is a hollow bar, where there is
  the width for it;
* the newest strip's time stands above its bar, always; the others' too where
  every one of them has room;
* the panel is always equally high, so nothing painted here can decide how
  high the chart is;
* the strip under the pointer, in the chart or here, has its bar in full
  colour and its time in bold, and the other bars step back (Basti,
  2026-12-29, 4.3.138). Here its whole column counts: a bar is a narrow aim.
  `strip_pointed` tells the chart, which outlines the strip.

The panel knows nothing about measuring and judges nothing: the tab gives it
the verdict and the limit that belong to each strip, and a *position provider*
answering "where is strip N right now?". Positions are asked at PAINT time,
never stored: stored ones kept the old spacing when the chart changed its size
(Sebastian, 2026-08-11).
"""
from __future__ import annotations

from typing import Callable, NamedTuple

from PyQt6.QtCore import QEvent, QPoint, QPointF, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PyQt6.QtWidgets import QWidget

from core.i18n import tr
from core.measure_pace import PaceConfig, _tenths, strip_seconds_text
from ui.preview_details_fold import BADGE_AMBER, BADGE_GREEN, BADGE_MAGENTA

#: ChromIQ's own accents (Basti, 2026-12-29) for the kinds of the verdict: its
#: line, the strip's bar and the fold's badge
VERDICT_INK = {"ok": BADGE_GREEN, "close": BADGE_AMBER, "fast": BADGE_MAGENTA}


class Bar(NamedTuple):
    """One strip that was read."""
    index: int                      #: the strip's place on the page
    seconds: float
    kind: str = "ok"                #: the verdict's kind (`VERDICT_INK`)
    limit: "float | None" = None    #: the shortest good time of this strip
    failed: bool = False            #: reading it failed: an ✕ under the bar
    first: bool = False             #: a dual scan's first pass: a 1 under it


class Drawing(NamedTuple):
    """What a paint draws, in this panel's own coordinates."""
    bars: "list[tuple[Bar, QRectF, bool]]"      #: the strip, its bar, hollow?
    numbers: "list[tuple[int, QRectF, str]]"    #: strip, place, text
    band: "QRectF | None"                       #: from the line to the base
    label: "tuple[QRectF, str] | None"          #: the line's words
    cross: "tuple[float, float]"                #: an ✕: half its width, its pen
    ones: "list[tuple[int, QRectF]]"            #: strip and place of each 1


def _mix(a: QColor, b: QColor, share: float) -> QColor:
    return QColor(*(round(p + (q - p) * share) for p, q in zip(
        (a.red(), a.green(), a.blue()), (b.red(), b.green(), b.blue()))))


class StripTimesPanel(QWidget):
    """One bar per strip read, drawn under the preview."""

    #: the pointer is in another strip's column (its place on the page, -1: none)
    strip_pointed = pyqtSignal(int)
    #: other bars, or another one in full colour (ui/side_times_panel.py shows the same)
    shown_changed = pyqtSignal()

    #: the panel's height, always the same
    HEIGHT = 58
    BASE = 45               #: the line the bars stand on
    FULL = 26               #: a bar at twice the limit, and the highest one
    LEAST = 6               #: the lowest one
    NUMBERS = 8             #: the middle of the numbers above the bars
    CROSS = 52              #: the middle of a failed strip's ✕
    WIDEST = 12             #: a bar's greatest width
    HOLLOW = 4              #: narrower, an outline has nothing inside: only then is a too-fast bar filled
    AIR = 4                 #: the least room between two numbers
    #: from this share of the limit on it counts as met (the clock's error)
    MET = 1.0 - PaceConfig.too_fast_tolerance_percent / 100.0
    BACK = .38              #: what a bar keeps of its colour as it steps back

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._reference: "QWidget | None" = None
        self._moving_part: "QWidget | None" = None
        self._provider: "Callable[[], list[int]] | None" = None
        self._bars: "list[Bar]" = []
        #: the strip read last
        self.newest: "int | None" = None
        #: strips are being read and this page has no bar yet: its empty band
        #: stands there, with the shortest good time if that is known already
        self.waiting = False
        self.expected: "float | None" = None
        self._pointed = -1                      # the column under the pointer
        self._lit: "int | None" = None          # the highlighted strip
        self.setMouseTracking(True)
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
        if not any(b.index == self._lit for b in self._bars):
            self._lit = None
        self.setVisible(bool(self._bars))
        self.setMinimumHeight(self.sizeHint().height())
        self.updateGeometry()
        self.update()
        self.shown_changed.emit()

    def clear(self) -> None:
        self.set_bars([])

    # ---- strip and bar belong together --------------------------------------
    def highlight(self, index: int) -> None:
        """This strip's bar in full colour, the others paler; -1 for none. A
        strip without a time has no bar to show, so none steps back."""
        lit = index if any(b.index == index for b in self._bars) else None
        if lit != self._lit:
            self._lit = lit
            self.update()
            self.shown_changed.emit()

    def strip_at(self, x: float) -> int:
        """The strip whose column *x* (this panel's own) is in, or -1."""
        xs, pitch = self._columns()
        if not xs:
            return -1
        i = min(range(len(xs)), key=lambda n: abs(xs[n] - x))
        return i if abs(xs[i] - x) <= pitch / 2 else -1

    def _point_at(self, index: int) -> None:
        if index != self._pointed:
            self._pointed = index
            self.strip_pointed.emit(index)

    def mouseMoveEvent(self, ev) -> None:      # noqa: N802
        self._point_at(self.strip_at(ev.position().x()))
        super().mouseMoveEvent(ev)

    def leaveEvent(self, ev) -> None:      # noqa: N802
        self._point_at(-1)
        super().leaveEvent(ev)

    def hideEvent(self, ev) -> None:      # noqa: N802
        self._point_at(-1)
        super().hideEvent(ev)

    def shared_limit(self) -> "float | None":
        """The shortest good time, where every strip on the page has the same."""
        if not self._bars and self.waiting:
            return self.expected
        known = [b.limit for b in self._bars if b.limit]
        return known[0] if known and max(known) - min(known) < 1e-6 else None

    def least_words(self) -> str:
        """What the thin line means, wherever that is written."""
        common = self.shared_limit()
        return tr("min {secs} s").format(secs=_tenths(common, up=True)) if common else tr("minimum")

    # ---- geometry ---------------------------------------------------------
    def sizeHint(self) -> QSize:      # noqa: N802
        return QSize(200, self.HEIGHT)      # also before the first bar: the chart does not move when it comes

    def minimumSizeHint(self) -> QSize:      # noqa: N802
        return self.sizeHint()

    def _font(self, *, bold: bool = False) -> QFont:
        """One size for every word and number round the bars, the page row's
        (the owner, 2026-12-30: "a little big"); only the newest time is bold."""
        f = QFont(self.font())
        f.setPixelSize(12)
        f.setBold(bold)
        return f

    def _ink(self, b: Bar, ground: QColor, dim: QColor, *,
             judged: bool) -> QColor:
        """A bar's colour, paler while another strip is highlighted."""
        lit = self._lit
        colour = self._own_ink(b, ground, dim, judged=judged,
                               full=b.index == (self.newest if lit is None
                                                else lit))
        return (colour if lit is None or b.index == lit
                else _mix(ground, colour, self.BACK))

    def _own_ink(self, b: Bar, ground: QColor, dim: QColor, *,
                 judged: bool, full: bool) -> QColor:
        """Neutral has no hues: dark for the newest strip and for one that was
        too fast or failed, quiet for the others."""
        from ui.theme import APPEARANCE_NEUTRAL, active_mode, ink_for
        if active_mode() == APPEARANCE_NEUTRAL:
            strong = QColor(ink_for("#909090"))
            loud = full or b.failed or (judged and b.kind == "fast")
            return strong if loud else _mix(ground, strong, .42)
        if not b.failed and not judged:
            return dim                      # nothing to judge it by
        colour = QColor(VERDICT_INK.get(b.kind, VERDICT_INK["ok"]))
        return (_mix(ground, colour, .62) if b.kind == "ok" and not full
                else colour)

    def _muted_ink(self) -> str:
        """The quiet ink of the appearance on screen NOW (asked at paint time).
        In Neutral `#909090` would read as "disabled": darker there."""
        from ui.theme import ink_for
        return ink_for("#909090", level="dim")

    def _word_ink(self) -> QColor:
        """The quiet ink for words and numbers: darker in Light, where
        `#909090` has only 2.7:1 on the preview's ground (this has 4.7:1)."""
        from ui.theme import active_mode
        return QColor("#6b6762" if active_mode() == "light" else self._muted_ink())

    def _offset(self) -> int:
        if self._reference is None:
            return 0
        try:
            return self.mapFromGlobal(
                self._reference.mapToGlobal(QPoint(0, 0))).x()
        except Exception:      # noqa: BLE001 - never break a paint
            return 0

    def _columns(self) -> "tuple[list[float], float]":
        """Every strip's middle, here and now, and the room from one to the
        next."""
        try:
            xs = [x + self._offset() for x in self._provider()]
        except Exception:      # noqa: BLE001 - never break a paint
            return [], 0.0
        across = sorted(xs)
        gaps = [b - a for a, b in zip(across, across[1:])]
        pitch = min(gaps) if gaps else 2.0 * self.WIDEST
        if pitch < 2:       # a chart turned on its side: strips above each other
            pitch = min(30.0, self.width() / (len(xs) + 1))
            first = (self.width() - pitch * (len(xs) - 1)) / 2
            xs = [first + pitch * i for i in range(len(xs))]
        return xs, pitch

    def drawing(self) -> "Drawing | None":
        """Everything the next paint draws. Decides nothing for the layout."""
        xs, pitch = self._columns()
        bars = [b for b in self._bars if 0 <= b.index < len(xs)]
        if not bars and not (self.waiting and xs):
            return None
        across = sorted(xs)
        wide = max(2.0, min(pitch * .66, self.WIDEST))
        half = self.FULL / 2
        common = self.shared_limit()
        limits = bool(common) or any(b.limit for b in bars)
        longest = max((b.seconds for b in bars), default=0.0) or 1.0
        out = []
        for b in bars:
            limit = b.limit or common
            if limit:
                h = b.seconds / limit * half
                # a quick pass of a dual scan is not "fast": the strip is good
                quick = b.seconds < limit * self.MET - 1e-9
                if (b.seconds < limit if b.failed
                        else b.kind == "fast" or quick):
                    h = min(h, half - 1.5)          # clearly below the line
                elif not b.failed:
                    h = max(h, half)                # the verdict's own margin
            else:
                h = b.seconds / longest * self.FULL
            h = max(self.LEAST, min(self.FULL, h))
            out.append((b, QRectF(xs[b.index] - wide / 2, self.BASE - h, wide, h),
                        b.kind == "fast" and not b.failed
                        and wide >= self.HOLLOW))
        band = label = None
        if limits:
            left = max(0.0, across[0] - pitch / 2 - 4)
            right = min(float(self.width()), across[-1] + pitch / 2 + 4)
            band = QRectF(left, self.BASE - half, right - left, half)
            text = self.least_words()
            fm = QFontMetricsF(self._font())
            w = fm.horizontalAdvance(text) + 1
            for x in (right + 5, left - 5 - w):
                if 0 <= x and x + w <= self.width():
                    label = (QRectF(x, band.top() - fm.height() / 2, w,
                                    fm.height()), text)
                    break
        # two neighbours' ✕ stay at least 1 pt apart
        pen = 1.4 if pitch >= 6 else 1.0
        cross = min(2.5, (pitch - 1 - .75 * pen) / 2), pen
        return Drawing(out, self._numbers(out), band, label, cross,
                       self._ones(out, pitch))

    def _ones(self, bars, pitch: float) -> "list[tuple[int, QRectF]]":
        """The 1 stands under its bar, or to the right of the ✕ there. Left out
        where it would touch the next strip's sign: the hint has it too."""
        return [(b.index, QRectF(r.center().x() + (4 if b.failed else -3),
                                 self.CROSS - 6, 6, 12))
                for b, r, _hollow in bars
                if b.first and pitch >= (14 if b.failed else 7)]

    def _number(self, b: Bar, r: QRectF, *,
                bold: bool, unit: bool) -> "tuple[int, QRectF, str]":
        text = strip_seconds_text(b.seconds, b.kind == "fast")
        if unit:
            text = tr("{secs} s").format(secs=text)
        fm = QFontMetricsF(self._font(bold=bold))
        w = fm.horizontalAdvance(text) + 1
        x = max(0.0, min(self.width() - w, r.center().x() - w / 2))
        return (b.index, QRectF(x, self.NUMBERS - fm.height() / 2, w,
                                fm.height()), text)

    def _numbers(self, bars) -> "list[tuple[int, QRectF, str]]":
        """All of them where no two come close, else only the newest's, and
        the highlighted strip's, which the newest's gives way to."""
        out = [self._number(b, r, bold=b.index == self.newest,
                            unit=b.index == self.newest)
               for b, r, _hollow in bars]
        row = sorted(out, key=lambda n: n[1].left())
        roomy = all(b[1].left() - a[1].right() >= self.AIR
                    for a, b in zip(row, row[1:]))
        lit = next((self._number(b, r, bold=True, unit=not roomy)
                    for b, r, _hollow in bars
                    if b.index == self._lit and b.index != self.newest), None)
        if roomy:
            return [lit if lit and n[0] == lit[0] else n for n in row]
        return [n for n in out if n[0] == self.newest
                and (lit is None or n[1].left() - lit[1].right() >= self.AIR
                     or lit[1].left() - n[1].right() >= self.AIR)
                ] + ([lit] if lit else [])

    # ---- painting ---------------------------------------------------------
    @staticmethod
    def _draw_hollow(p: QPainter, r: QRectF, colour: QColor, ground: QColor) -> None:
        """An outline, the inside almost the ground: read too fast, but kept. The same in both views; finer in a
        narrow bar, so that its inside can still be seen."""
        pen = 1.3 if min(r.width(), r.height()) >= 7 else 1.0
        radius = min(r.width() / 2, 2.0) if pen > 1 else 1.0
        p.setPen(QPen(colour, pen))
        p.setBrush(_mix(ground, colour, .25 if pen > 1 else .1))
        p.drawRoundedRect(r.adjusted(pen / 2, pen / 2, -pen / 2, -pen / 2), radius, radius)

    def paintEvent(self, _ev) -> None:      # noqa: N802
        d = self.drawing()
        if d is None:
            return
        ground = self.palette().window().color()
        ink = self.palette().windowText().color()
        dim = QColor(self._muted_ink())
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        if d.band is not None:
            p.fillRect(d.band, _mix(ground, dim, .18))
        for b, r, hollow in d.bars:
            colour = self._ink(b, ground, dim, judged=d.band is not None)
            radius = min(r.width() / 2, 2.0)
            if hollow and d.band is not None:
                self._draw_hollow(p, r, colour, ground)
                p.setPen(Qt.PenStyle.NoPen)
            else:
                p.setBrush(colour)
                p.drawRoundedRect(r, radius, radius)
            if b.failed:
                a, pen = d.cross
                at = QPointF(r.center().x(), self.CROSS)
                p.setPen(QPen(colour, pen, cap=Qt.PenCapStyle.FlatCap))
                p.drawLine(at + QPointF(-a, -a), at + QPointF(a, a))
                p.drawLine(at + QPointF(-a, a), at + QPointF(a, -a))
                p.setPen(Qt.PenStyle.NoPen)
        if d.band is not None:
            p.setPen(QPen(dim, .9))
            p.drawLine(d.band.topLeft(), d.band.topRight())
        flags = Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextDontClip
        if d.ones:
            small = self._font(bold=True)
            small.setPixelSize(10)
            p.setFont(small)
            for i, r in d.ones:
                p.setPen(ink if self._lit in (None, i)
                         else _mix(ground, ink, self.BACK))
                p.drawText(r, flags, "1")
        shown = self.newest if self._lit is None else self._lit
        for i, r, text in d.numbers:
            p.setFont(self._font(bold=i in (self.newest, self._lit)))
            p.setPen(ink if i == shown else self._word_ink())
            p.drawText(r, flags, text)
        if d.label is not None:
            p.setFont(self._font())
            p.setPen(self._word_ink())
            p.drawText(d.label[0], flags, d.label[1])
        p.end()
