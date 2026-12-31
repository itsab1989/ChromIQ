"""The strip reading times beside a turned chart (`ui.turned_view`): one lying bar per strip, at the strip's height.

Under a turned chart the bars could not stand at their strips: the strips are rows then. They take their room beside
the page, inside the preview's picture area (`TiffPreview.set_room`), so the page keeps the whole height. What a
bar means, its colours, its length and its words are `ui.strip_times_panel`'s.
"""
from __future__ import annotations

from PyQt6.QtCore import QObject, QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFontMetricsF, QPainter, QPen

from core.i18n import tr
from ui.strip_times_panel import StripTimesPanel, _mix
from ui.tiff_preview import TiffPreview
from ui.turn_button import corner_room


GAP = TiffPreview.GAP       #: the same gap all round a turned sheet


def fold(words: str, fm: QFontMetricsF, wide: float) -> "list[str]":
    """*words* in one line where it fits, else in two, broken where it means something: before a bracket, else at the
    space (in Japanese and Chinese: the place) that leaves both lines about equally long."""
    if fm.horizontalAdvance(words) <= wide:
        return [words]
    at = [i for i, c in enumerate(words) if c in "(\uff08" and i]
    at = at or [i for i, c in enumerate(words) if c == " "] or list(range(1, len(words)))
    both = [(words[:i].rstrip(), words[i:].lstrip()) for i in at]
    return list(min(both, key=lambda two: max(map(fm.horizontalAdvance, two)))) if both else [words]


class SideTimesPanel(StripTimesPanel):
    """The same bars, lying to the right of the turned chart, each at the height of its strip."""

    WIDE = 112              #: the panel's room beside the page
    FULL = 44               #: a bar at twice the limit (there is more room this way than under the chart)
    LEAST = 8               #: the shortest bar that can still be seen
    FROM = 20               #: where the bars start: the x and the 1 stand between the chart and here
    words: "list[str]" = []             #: what the bars are, one thing in each line
    corner = corner_room(True)          #: what the round buttons take in the lower right corner

    def __init__(self, preview) -> None:
        super().__init__(preview)
        self._preview = preview
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

    def _columns(self):
        """Every strip's middle, from top to bottom of the screen."""
        p = self._preview
        if p._paint_geom is None or not p._stripe_rects:
            return [], 0.0
        s, ox, oy = p._paint_geom
        sy = p._paint_scale_y or s
        ys = [p._virtual_to_label(QPointF(r.center().x() * s + ox, r.center().y() * sy + oy)).y()
              + p._img_label.y() - self.y() for r in p._stripe_rects]
        a = sorted(ys)
        gaps = [q - w for w, q in zip(a, a[1:])]
        return ys, (min(gaps) if gaps else 24.0)

    def below(self) -> int:
        """What the sheet leaves below: the usual gap, or so much more that the last strip's bar and time stand above
        the round buttons. Worked out from the sizes alone, as `UnderTimesPanel.room`."""
        p, rects = self._preview, self._preview._stripe_rects
        if p._pixmap is None or not rects:
            return GAP
        area, w, h = p._img_label.size(), p._pixmap.width(), p._pixmap.height()
        last = (w - max(r.center().x() for r in rects) if p.view_rotation() == 90
                else min(r.center().x() for r in rects))        # (from the sheet's lower edge on screen, in its pixels)
        half = min(r.width() for r in rects) / 2
        for low in range(GAP, GAP + self.corner[1], 2):
            free = area.height() - GAP - low
            s = min((area.width() - GAP - self.WIDE) / h, free / w)
            if low + (free - w * s) / 2 + last * s - max(half * s, 8) >= self.corner[1] + 2:
                break
        return low

    def _numbers(self, bars):
        return []

    def _ones(self, bars, pitch):
        return []

    def mouseMoveEvent(self, ev) -> None:      # noqa: N802
        self._point_at(self.strip_at(ev.position().y()))

    def paintEvent(self, _ev) -> None:      # noqa: N802
        from core.measure_pace import strip_seconds_text
        ys, pitch = self._columns()
        ground, ink = self.palette().window().color(), self.palette().windowText().color()
        dim = QColor(self._muted_ink())
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        fm = QFontMetricsF(self._font())
        d = StripTimesPanel.drawing(self)
        first = (min(ys) - pitch / 2) if ys else 0.0
        x0, half = float(self.FROM), self.FULL / 2
        if d is not None:
            low, high = min(ys) - pitch / 2 - 3, max(ys) + pitch / 2 + 3
            judged = d.band is not None
            if judged:
                p.fillRect(QRectF(x0, low, half, high - low), _mix(ground, dim, .18))
            shown = self.newest if self._lit is None else self._lit
            roomy = pitch >= fm.height() - 3
            texts = {b.index: strip_seconds_text(b.seconds, b.kind == "fast") for b, _r, _h in d.bars}
            unit = tr("{secs} s").format(secs="")
            # the numbers end at one edge, so that their decimal points stand in a column; a unit stands outside it
            edge = min(x0 + self.FULL + 7 + max(map(fm.horizontalAdvance, texts.values()), default=0.0),
                       self.width() - QFontMetricsF(self._font(bold=True)).horizontalAdvance(unit) - 1)
            for b, r, hollow in d.bars:
                y, long_, thick = ys[b.index], r.height(), min(r.width(), pitch * .66)
                bar = QRectF(x0, y - thick / 2, long_, thick)
                colour = self._ink(b, ground, dim, judged=judged)
                rad = min(thick / 2, 2.0)
                if hollow and judged:
                    self._draw_hollow(p, bar, colour, ground)
                else:
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(colour)
                    p.drawRoundedRect(bar, rad, rad)
                if b.failed:
                    at, a = QPointF(x0 - 8, y), min(3.0, pitch / 3)
                    p.setPen(QPen(colour, 1.5))
                    p.drawLine(at + QPointF(-a, -a), at + QPointF(a, a))
                    p.drawLine(at + QPointF(-a, a), at + QPointF(a, -a))
                if b.first:
                    p.setFont(self._font(bold=True))
                    p.setPen(ink)
                    p.drawText(QRectF(x0 - 18 if b.failed else x0 - 13, y - 8, 10, 16),
                               Qt.AlignmentFlag.AlignCenter, "1")
                if roomy or b.index in (shown, self.newest):
                    strong = b.index in (self.newest, self._lit)
                    p.setFont(self._font(bold=strong))
                    p.setPen(ink if b.index == shown else self._word_ink())
                    p.drawText(QRectF(edge - 60, y - 9, 60, 18),
                               Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, texts[b.index])
                    if strong:
                        p.drawText(QRectF(edge, y - 9, 40, 18),
                                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, unit)
            if judged:
                p.setPen(QPen(dim, .9))
                p.drawLine(QPointF(x0 + half, low), QPointF(x0 + half, high))
                p.setFont(self._font())
                p.setPen(self._word_ink())
                least = self.least_words()
                p.drawText(QPointF(self._left(fm, [least], self.width() - 5), low - fm.descent() - 1), least)
                first = low - fm.height() - 4
        p.setFont(self._font())
        p.setPen(self._word_ink())
        for lines, x, y in self._places(fm, first, max(ys) + pitch / 2 + 3 if ys else 0.0):
            for n, line in enumerate(lines):
                p.drawText(QPointF(x, y + n * fm.height() + fm.ascent()), line)
            break
        p.end()

    def _left(self, fm, lines, wide: float) -> float:
        """All words start where the bars start; what is too long for that starts further left and is not cut."""
        return max(4.0, min(float(self.FROM), 4 + wide - max(map(fm.horizontalAdvance, lines), default=0.0)))

    def _places(self, fm, first: float, last: float):
        """Where the words fit, best place first: above the bars or, in a small window, below them; and in a dual
        scan at least which pass it is, without the line on the small 1 (the tooltip has it). The round buttons stand
        at the top and the bottom right."""
        for words in (self.words, self.words[:1]):
            for wide, top in ((self.width() - 5, 34.0), (self.width() - 40, 0.0)):
                lines = [part for line in words for part in fold(line, fm, wide)]
                high = len(lines) * fm.height()
                if first - 4 - high >= top and all(fm.horizontalAdvance(t) <= wide for t in lines):
                    yield lines, self._left(fm, lines, wide), first - 4 - high
            lines = [part for line in words for part in fold(line, fm, self.width() - 5)]
            if last + 6 + len(lines) * fm.height() <= self.height() - self.corner[1] - 2:
                yield lines, self._left(fm, lines, self.width() - 5), last + 6


class UnderTimesPanel(StripTimesPanel):
    """The same bars standing under the upright sheet, inside the preview. What they are stands left of them, or in a
    line of its own where the sheet is too wide for that; as quiet as the other words, only the newest time is bold."""

    ROOM, LINE = 60, 16         #: the bars' room under the sheet; and the title's own line
    TALL = 32                   #: that line where the round buttons need it too: the last strips' bars stand above them
    BESIDE = 96                 #: from this width left of the first strip on, the title stands there
    # The time has 6 pt of air under the sheet, and the lowest sign 3 pt above the preview's lower line. (The sheet's
    # height does not depend on these.)
    NUMBERS, BASE, CROSS = 11, 47, 53
    words: "list[str]" = []
    corner = corner_room(True)  #: what the round buttons take in the lower right corner

    def __init__(self, preview) -> None:
        super().__init__(preview)
        self._preview = preview
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.set_reference_widget(preview, preview._img_label)
        self.set_position_provider(preview.stripe_x_centres)

    def room(self) -> int:
        """What the sheet has to leave. Worked out from the preview's size and the page alone, never from what is on
        screen now, so two forms cannot alternate."""
        p, rects = self._preview, self._preview._stripe_rects
        if p._pixmap is None or not rects:
            return self.ROOM
        area, w, h = p._img_label.size(), p._pixmap.width(), p._pixmap.height()
        s = min((area.width() - 20) / w, (area.height() - self.ROOM - 20) / h)
        edge = (area.width() - w * s) / 2
        left, right = edge + min(r.left() for r in rects) * s, area.width() - edge - max(r.right() for r in rects) * s
        fm = QFontMetricsF(self._font())
        least = max(map(fm.horizontalAdvance, (tr("minimum"), tr("min {secs} s").format(secs="88.8"))))
        if right < self.corner[0] + 2:
            return self.ROOM + self.TALL
        return self.ROOM + (0 if left - 13 >= self.BESIDE and right - 15 >= least + self.corner[0] else self.LINE)

    def _own_line(self) -> bool:
        return self.height() >= self.ROOM + self.LINE

    def drawing(self):
        """In a narrow place the shortest good time stands in the title's own line, never at the panel's edge."""
        d = super().drawing()
        return d._replace(label=None) if d is not None and self._own_line() else d

    def title_line(self) -> str:
        """The title's own line: which bars these are, the shortest good time, and the small 1 where that fits."""
        d, fm = self.drawing(), QFontMetricsF(self._font())
        least = [self.least_words()] if d is not None and d.band is not None else []
        lines = (self.words[:1] + least + self.words[1:], self.words[:1] + least)
        return next((t for t in map(" · ".join, lines) if fm.horizontalAdvance(t) <= self.width() - 8 - self.corner[0]),
                    " · ".join(lines[-1]))

    def title_place(self) -> QRectF:
        """In the middle of the preview, or as far left of it as the round buttons ask for."""
        wide = QFontMetricsF(self._font()).horizontalAdvance(self.title_line()) + 2
        x = min((self.width() - wide) / 2, self.width() - self.corner[0] - wide)
        return QRectF(max(4.0, x), self.HEIGHT + (5 if self.height() >= self.ROOM + self.TALL else 1), wide, self.LINE)

    def paintEvent(self, ev) -> None:      # noqa: N802
        super().paintEvent(ev)
        xs, pitch = self._columns()
        if not self.words or not xs:
            return
        p = QPainter(self)
        p.setFont(self._font())
        p.setPen(self._word_ink())
        fm = QFontMetricsF(self._font())
        if self._own_line():
            p.drawText(self.title_place(), Qt.AlignmentFlag.AlignCenter, self.title_line())
        else:
            right = min(xs) - pitch / 2 - 9             # (the line's own words stand as far from it)
            for words in (self.words, self.words[:1]):
                lines = [part for line in words for part in fold(line, fm, right - 8)]
                if len(lines) <= 3:
                    break
            y = self.BASE - self.FULL / 2 - len(lines) * fm.height() / 2        # centred on the thin line
            for n, line in enumerate(lines):
                p.drawText(QPointF(right - fm.horizontalAdvance(line), y + n * fm.height() + fm.ascent()), line)
        p.end()


class BarsBeside(QObject):
    """Gives the bars their place: under the upright sheet, or in the panel beside the turned one."""

    def __init__(self, tab, view) -> None:
        super().__init__(tab)
        self._tab, self._view, self._preview = tab, view, view.preview
        self.side = SideTimesPanel(self._preview)
        self.side.hide()
        self.under = tab._pace_panel                    # (it holds the bars, whichever of the two is on screen)
        self.side.strip_pointed.connect(tab._highlight_strip_and_bar)
        tab._pace_panel.shown_changed.connect(self.follow)
        self._preview.page_painted.connect(self.follow)
        self._preview.pages_shown.connect(self.follow)          # (also: no page any more)
        view.changed.connect(self._turned)

    def _turned(self) -> None:
        self._tab._sync_pace_area_visible()
        self._tab._fit_right_column()

    def _wanted(self) -> bool:
        t = self._tab
        return not t._times_hidden() and t._has_times_to_hide()

    def follow(self) -> None:
        """The room beside the page, and the panel in it."""
        p, side, want = self._preview, self.side, self._wanted()
        self._tab._details_fold.set_sideways(self._view.is_turned())
        turned = self._view.is_turned()
        side.corner = self.under.corner = corner_room(self._view.available())
        room = ((GAP, GAP, side.WIDE if want else GAP, side.below() if want else GAP) if turned
                else (GAP, 0, GAP, self.under.room() if want else 0))
        if p.set_room(*room):
            return                                          # it painted again, and that came back here
        self.under.waiting = want and not self.under._bars
        if self.under.waiting:                              # nothing read on this page yet: what the place is for
            self.under.expected = self._tab._times_limit()
            self.under.setToolTip(self._tab._times_waiting_hint(self.under.expected))
        self._stand_under(want and not turned)
        page = p.turned_page_rect() if want else None
        side.setVisible(page is not None)
        if page is None:
            return
        area = p._img_label.geometry()
        side.setGeometry(int(page.right()) + 1, area.y() + 1,
                         int(min(area.right() - page.right() - 2, 190)), area.height() - 2)
        bars = self.under
        side._bars, side.newest, side._lit = bars._bars, bars.newest, bars._lit
        side.waiting, side.expected = bars.waiting, bars.expected
        side.words = self._tab._times_words()
        side.setToolTip(self.under.toolTip())
        side.raise_()
        p._place_corner_extras()        # the round buttons stay above it
        side.update()

    def _stand_under(self, want: bool) -> None:
        p, under = self._preview, self.under
        if not want or p._paint_geom is None or p._pixmap is None:
            under.setVisible(False)
            return
        area = p._img_label.geometry()
        s, _ox, oy = p._paint_geom
        foot = area.y() + oy + p._pixmap.height() * (p._paint_scale_y or s) + max(10, p._paint_border + p._arrow_band)
        # (the sheet's white edge, and what the lower scan arrow needs of the frame below it)
        high = under.room()
        under.setGeometry(area.x() + 1, int(min(foot + 1, area.bottom() - high)), area.width() - 2, high)
        under.words = self._tab._times_words()
        under.setVisible(True)
        under.raise_()
        p._place_corner_extras()
        under.update()
