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


GAP = 10                    #: between a turned sheet and the preview's edges


class SideTimesPanel(StripTimesPanel):
    """The same bars, lying to the right of the turned chart, each at the height of its strip."""

    WIDE = 112              #: the panel's room beside the page
    FULL = 44               #: a bar at twice the limit (there is more room this way than under the chart)
    LEAST = 8               #: the shortest bar that can still be seen
    FROM = 20               #: where the bars start: the x and the 1 stand between the chart and here
    title: str = ""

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

    def _numbers(self, bars):
        return []

    def _ones(self, bars, pitch):
        return []

    def mouseMoveEvent(self, ev) -> None:      # noqa: N802
        self._point_at(self.strip_at(ev.position().y()))

    def paintEvent(self, _ev) -> None:      # noqa: N802
        from core.measure_pace import _tenths, strip_seconds_text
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
            common = self.shared_limit()
            judged = d.band is not None
            if judged:
                p.fillRect(QRectF(x0, low, half, high - low), _mix(ground, dim, .18))
            shown = self.newest if self._lit is None else self._lit
            roomy = pitch >= fm.height() - 3
            for b, r, hollow in d.bars:
                y, long_, thick = ys[b.index], r.height(), min(r.width(), pitch * .66)
                bar = QRectF(x0, y - thick / 2, long_, thick)
                colour = self._ink(b, ground, dim, judged=judged)
                rad = min(thick / 2, 2.0)
                if hollow and judged:
                    p.setPen(QPen(colour, 1.3))
                    p.setBrush(_mix(ground, colour, .25))
                    p.drawRoundedRect(bar.adjusted(.65, .65, -.65, -.65), rad, rad)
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
                    text = strip_seconds_text(b.seconds, b.kind == "fast")
                    if strong:
                        text = tr("{secs} s").format(secs=text)
                    p.setFont(self._font(bold=strong))
                    p.setPen(ink if b.index == shown else dim)
                    p.drawText(QRectF(x0 + self.FULL + 6, y - 9, 60, 18),
                               Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)
            if judged:
                p.setPen(QPen(dim, .9))
                p.drawLine(QPointF(x0 + half, low), QPointF(x0 + half, high))
                p.setFont(self._font())
                p.setPen(dim)
                words = (tr("min {secs} s").format(secs=_tenths(common, up=True)) if common else tr("minimum"))
                w = fm.horizontalAdvance(words) + 2
                p.drawText(QRectF(max(0.0, x0 + half - w / 2), low - fm.height() - 1, w, fm.height()),
                           Qt.AlignmentFlag.AlignCenter, words)
                first = low - fm.height() - 4
        if self.title:
            p.setFont(self._font())
            p.setPen(ink)
            last = max(ys) + pitch / 2 + 3 if ys else 0.0
            for words, r in self._places(fm, first, last):
                p.drawText(r, int(Qt.TextFlag.TextWordWrap), words)
                break
        p.end()

    def _places(self, fm, first: float, last: float):
        """Where the title fits, best place first: above the bars or, in a language with long words, below them; and
        in a dual scan at least which pass it is, without the note on the small 1 (the tooltip has it). The round buttons
        stand at the top and the bottom right."""
        flags = int(Qt.TextFlag.TextWordWrap)
        for words in dict.fromkeys((self.title, self.title.split("\n")[0])):
            for wide, top in ((self.width() - 8, 34.0), (self.width() - 40, 0.0)):
                need = fm.boundingRect(QRectF(0, 0, wide, 400), flags, words)
                y = first - 4 - need.height()
                if y >= top and need.width() <= wide:
                    yield words, QRectF(4, y, wide, need.height() + 2)
            need = fm.boundingRect(QRectF(0, 0, self.width() - 8, 400), flags, words)
            if last + 6 + need.height() <= self.height() - 34 and need.width() <= self.width() - 8:
                yield words, QRectF(4, last + 6, self.width() - 8, need.height() + 2)


class BarsBeside(QObject):
    """Keeps the panel beside the chart in step with the tab's own bars, and shows it while the chart is turned."""

    def __init__(self, tab, view) -> None:
        super().__init__(tab)
        self._tab, self._view, self._preview = tab, view, view.preview
        self.side = SideTimesPanel(self._preview)
        self.side.hide()
        self.side.strip_pointed.connect(tab._highlight_strip_and_bar)
        tab._pace_panel.shown_changed.connect(self.follow)
        self._preview.page_painted.connect(self.follow)
        self._preview.pages_shown.connect(self.follow)          # (also: no page any more)
        view.changed.connect(self._turned)

    def take_over(self) -> bool:
        """The bars stand beside the chart now, not under it (asked by `_sync_pace_area_visible`)."""
        turned = self._view.is_turned()
        self.follow()
        return turned

    def _turned(self) -> None:
        self._tab._sync_pace_area_visible()
        self._tab._fit_right_column()

    def _wanted(self) -> bool:
        t = self._tab
        return self._view.is_turned() and not t._times_hidden() and t._has_times_to_hide()

    def follow(self) -> None:
        """The room beside the page, and the panel in it."""
        p, side, want = self._preview, self.side, self._wanted()
        self._tab._details_fold.set_sideways(self._view.is_turned())
        room = (GAP, GAP, side.WIDE if want else GAP, GAP) if self._view.is_turned() else (0, 0, 0, 0)
        if p.set_room(*room):
            return                                          # it painted again, and that came back here
        page = p.turned_page_rect() if want else None
        side.setVisible(page is not None)
        if page is None:
            return
        area = p._img_label.geometry()
        side.setGeometry(int(page.right()) + 1, area.y() + 1,
                         int(min(area.right() - page.right() - 2, 190)), area.height() - 2)
        bars = self._tab._pace_panel
        side._bars, side.newest, side._lit = bars._bars, bars.newest, bars._lit
        titles = getattr(self._tab, "_pace_titles", None) or [""]
        side.title = titles[-1].replace(" · ", "\n") if bars._bars else ""     # (the shortest form)
        side.setToolTip(self._tab._pace_group.toolTip())
        side.raise_()
        p._place_corner_extras()        # the round buttons stay above it
        side.update()
