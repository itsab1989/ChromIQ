"""The small picture of the i1iO table's aiming pages, and where their pop-up opens (4.3.119,
issue #129, requested by crismi2: "please keep the dialog for aiming smaller and with a visual
indication of the aiming").

Display only: nothing here talks to the table job, and nothing here changes what is asked or
answered (``ui.i1io_table_window`` does that).

* :func:`aim_geometry`: the sheet, its patches and the present target in the TABLE's
  millimetres (the landscape sheet as the preview shows it), from the chart's own side file.
* :class:`AimPicture`: draws them, the target ringed, with a round close-up of what the cross
  hairs belong on. Vectors, so it is sharp on every screen.
* :func:`place_beside`: where the pop-up goes, so that the ringed target of the preview stays
  in view.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from PyQt6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF
from PyQt6.QtWidgets import QLabel

#: what the person aims at
BRACKET, PATCH, CORNER, CROSS = "bracket", "patch", "corner", "cross"

#: the box the sheet is drawn in, and the close-up's diameter (logical pixels)
SHEET_BOX = QSize(170, 122)
LOUPE_D = 72
#: how much of the sheet the close-up shows, from its middle (mm)
LOUPE_R_MM = 6.0
#: a sheet drawn narrower than this has its close-up beside it, not over its middle
LOUPE_INSIDE_FROM = 150
_GAP = 8


@dataclass
class AimGeometry:
    """Everything the picture shows, in the table's millimetres (x right, y down)."""

    kind: str
    sheet: "tuple[float, float]"                       # width, height as it lies on the table
    target: "tuple[float, float]"
    patches: "list[list[tuple[float, float]]]" = field(default_factory=list)   # polygons
    #: the patch the target belongs to (its centre or its corner), index into patches
    target_patch: "int | None" = None
    #: the printed lines of this target's bracket, as rects (x0, y0, x1, y1)
    bracket: "list[tuple[float, float, float, float]]" = field(default_factory=list)


def aim_kind(detail: dict) -> str:
    """What an ``aimed`` question of the job asks the person to aim at."""
    if detail.get("target") == "patch" and detail.get("patch"):
        return CORNER if detail.get("aim_at") == "corners" else PATCH
    return CROSS if detail.get("target") == "cross" else BRACKET


def aim_geometry(sheet: dict, page: int, detail: dict) -> "AimGeometry | None":
    """The picture's geometry for page *page* (0-based) of the side file *sheet* and the
    question *detail*; None when the side file does not say where the target is (then the page
    simply has no picture). Never raises."""
    try:
        from workflow.layout_engine import hexagon, page_frame
        pg = sheet["pages"][page]
        w, h = (float(v) for v in sheet["paper_mm"])
        kind = aim_kind(detail)
        aim = next(a for a in pg["aim_points"] if a.get("number") == detail.get("mark"))
        at = aim["page_mm"]
        if kind == CORNER:
            at = detail["page_mm"]                      # the outer corner the job asks for

        def tab(x, y):
            return page_frame.landscape_of_upright(float(x), float(y), h)
        across, along = (float(v) for v in sheet["patch_mm"])
        hexed = sheet.get("patch_shape") == "hexagon"
        polys, mine = [], None
        for st in pg.get("strips") or []:
            for q in st.get("patches") or []:
                cx, cy = (float(v) for v in q["centre_mm"])
                x0, y0 = cx - across / 2.0, cy - along / 2.0
                pts = (hexagon.vertices(x0, y0, across, along,
                                        flat_top=bool(sheet.get("hex_turned")))
                       if hexed else [(x0, y0), (x0 + across, y0), (x0 + across, y0 + along),
                                      (x0, y0 + along)])
                if kind in (PATCH, CORNER) and q.get("loc") == aim.get("patch"):
                    mine = len(polys)
                polys.append([tab(*p) for p in pts])
        tx, ty = tab(*at)
        ink = []
        if kind == BRACKET:
            for r in pg.get("bracket_ink_mm") or []:
                (ax, ay), (bx, by) = tab(r[0], r[1]), tab(r[2], r[3])
                box = (min(ax, bx), min(ay, by), max(ax, bx), max(ay, by))
                # the two lines of THIS bracket meet at the target
                if box[0] - 0.5 <= tx <= box[2] + 0.5 and box[1] - 0.5 <= ty <= box[3] + 0.5:
                    ink.append(box)
        return AimGeometry(kind, (h, w), (tx, ty), polys, mine, ink)
    except Exception:      # noqa: BLE001 - a drawing aid, never a blocker
        from core.logger import get_logger
        get_logger(__name__).debug("i1iO table: no aiming picture", exc_info=True)
        return None


class AimPicture(QLabel):
    """The sheet as the preview shows it, the present target ringed, and a round close-up with
    the sight's cross hairs where they belong. A QLabel, so that its accessible name reaches a
    screen reader; it is painted, never a bitmap. The paper is light in every appearance, as
    the preview's is."""

    PAPER, EDGE = "#fbfaf7", "#77736d"
    CELL, CELL_MINE, CELL_EDGE = "#d3d0ca", "#96928b", "#ffffff"
    INK = "#1c1b19"

    def __init__(self, parent=None, accent: str = "#56d6a5") -> None:
        super().__init__(parent)
        self.setObjectName("i1io_aim_picture")
        self._accent = accent
        self._geo: "AimGeometry | None" = None
        self._sheet = QRectF()
        self._loupe = QRectF()
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def geometry_shown(self) -> "AimGeometry | None":
        return self._geo

    def set_aim(self, geo: "AimGeometry", name: str) -> None:
        self._geo = geo
        w, h = geo.sheet
        k = min(SHEET_BOX.width() / w, SHEET_BOX.height() / h)
        sw, sh = w * k, h * k
        m = 4.0                        # room for the ring on a target at the paper's edge
        self._sheet = QRectF(m, m, sw, sh)
        inside = sw >= LOUPE_INSIDE_FROM and sh >= LOUPE_D + 16
        if inside:
            self._loupe = QRectF(m + (sw - LOUPE_D) / 2, m + (sh - LOUPE_D) / 2, LOUPE_D, LOUPE_D)
            total_w, total_h = sw, sh
        else:
            total_h = max(sh, LOUPE_D)
            self._sheet.moveTop(m + (total_h - sh) / 2)
            self._loupe = QRectF(m + sw + _GAP, m + (total_h - LOUPE_D) / 2, LOUPE_D, LOUPE_D)
            total_w = sw + _GAP + LOUPE_D
        self.setFixedSize(int(total_w + 2 * m + 0.999), int(total_h + 2 * m + 0.999))
        self.setAccessibleName(name)
        self.update()

    def target_px(self) -> "QPointF | None":
        """The target's place in this widget (tests)."""
        g = self._geo
        if g is None:
            return None
        k = self._sheet.width() / g.sheet[0]
        return QPointF(self._sheet.x() + g.target[0] * k, self._sheet.y() + g.target[1] * k)

    # ---- painting --------------------------------------------------------------------------
    def _accent_now(self) -> QColor:
        from ui.theme import accent_for
        return QColor(accent_for(self._accent))

    def paintEvent(self, _event) -> None:      # noqa: N802 - Qt's own name
        g = self._geo
        if g is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        ink, accent = QColor(self.INK), self._accent_now()
        # the sheet and its patches
        p.setPen(QPen(QColor(self.EDGE), 1.0))
        p.setBrush(QColor(self.PAPER))
        p.drawRect(self._sheet)
        k = self._sheet.width() / g.sheet[0]
        self._patches(p, g, k, self._sheet.x(), self._sheet.y(), 0.5)
        at = self.target_px()
        # the way from the target to its close-up, then the ring on the target
        c, r = self._loupe.center(), self._loupe.width() / 2.0
        dx, dy = c.x() - at.x(), c.y() - at.y()
        d = max(1.0, (dx * dx + dy * dy) ** 0.5)
        a = QPointF(at.x() + dx / d * 6, at.y() + dy / d * 6)
        b = QPointF(c.x() - dx / d * r, c.y() - dy / d * r)
        for colour, width in ((QColor(self.PAPER), 4.0), (ink, 1.4)):
            p.setPen(QPen(colour, width))
            p.drawLine(a, b)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for colour, width in ((ink, 5.0), (accent, 2.6)):
            p.setPen(QPen(colour, width))
            p.drawEllipse(at, 6.0, 6.0)
        self._close_up(p, g, ink, accent)
        p.end()

    def _patches(self, p, g, k, ox, oy, edge: float) -> None:
        p.setPen(QPen(QColor(self.CELL_EDGE), edge))
        for i, poly in enumerate(g.patches):
            p.setBrush(QColor(self.CELL_MINE if i == g.target_patch else self.CELL))
            p.drawPolygon(QPolygonF([QPointF(ox + x * k, oy + y * k) for x, y in poly]))

    def _close_up(self, p, g, ink, accent) -> None:
        """What stands around the target, enlarged, with the cross hairs on it."""
        c, r = self._loupe.center(), self._loupe.width() / 2.0
        k = r / LOUPE_R_MM
        ox, oy = c.x() - g.target[0] * k, c.y() - g.target[1] * k
        circle = QPainterPath()
        circle.addEllipse(self._loupe)
        p.save()
        p.setClipPath(circle)
        p.fillRect(self._loupe, QColor(self.PAPER))
        near = [i for i, poly in enumerate(g.patches)
                if any(abs(x - g.target[0]) < 25 and abs(y - g.target[1]) < 25 for x, y in poly)]
        self._patches(p, AimGeometry(g.kind, g.sheet, g.target, [g.patches[i] for i in near],
                                     near.index(g.target_patch) if g.target_patch in near
                                     else None), k, ox, oy, 1.0)
        # the sheet's own edge, when the target stands near it
        p.setPen(QPen(QColor(self.EDGE), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(QRectF(ox, oy, g.sheet[0] * k, g.sheet[1] * k))
        # the sight's cross hairs, a fine line on a coloured one, over the whole close-up; the
        # printed bracket or cross over them, thicker, as the hairs lie along its lines
        for colour, width in ((accent, 3.0), (ink, 0.9)):
            p.setPen(QPen(colour, width))
            p.drawLine(QPointF(self._loupe.left(), c.y()), QPointF(self._loupe.right(), c.y()))
            p.drawLine(QPointF(c.x(), self._loupe.top()), QPointF(c.x(), self._loupe.bottom()))
        p.setPen(QPen(ink, 4.6, cap=Qt.PenCapStyle.SquareCap))
        if g.kind == BRACKET:
            # the printed lines, drawn thicker than they are (0.15 mm would not show)
            for x0, y0, x1, y1 in g.bracket:
                far_x = x1 if abs(x1 - g.target[0]) > abs(x0 - g.target[0]) else x0
                far_y = y1 if abs(y1 - g.target[1]) > abs(y0 - g.target[1]) else y0
                p.drawLine(c, QPointF(ox + far_x * k, c.y()) if x1 - x0 >= y1 - y0
                           else QPointF(c.x(), oy + far_y * k))
        elif g.kind == CROSS:
            p.drawLine(QPointF(c.x() - 2.5 * k, c.y()), QPointF(c.x() + 2.5 * k, c.y()))
            p.drawLine(QPointF(c.x(), c.y() - 2.5 * k), QPointF(c.x(), c.y() + 2.5 * k))
        p.restore()
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(ink, 1.6))
        p.drawEllipse(self._loupe.adjusted(0.8, 0.8, -0.8, -0.8))


# ---- where the pop-up opens -------------------------------------------------------------------

#: free room kept between the ringed target and the pop-up (screen points)
TARGET_CLEAR = 18


def _area(r: QRect) -> int:
    return max(0, r.width()) * max(0, r.height())


def place_beside(target: QRect, size: QSize, screen: QRect, sheet: "QRect | None" = None,
                 keep_free=()) -> QPoint:
    """The top left corner for a window of *size* (its frame included) on *screen* (the
    available area of the main window's screen). Of every place on it, the one that, in this
    order: leaves *target* free (and a little room around it), covers the least of the *sheet*
    in the preview, covers the least of *keep_free* (the tab's switch-off line and its Stop),
    and is nearest to the target. Always on the screen when the window fits it."""
    keep = target.adjusted(-TARGET_CLEAR, -TARGET_CLEAR, TARGET_CLEAR, TARGET_CLEAR)
    w, h = size.width(), size.height()
    x_lo, y_lo = screen.x(), screen.y()
    x_hi, y_hi = max(x_lo, x_lo + screen.width() - w), max(y_lo, y_lo + screen.height() - h)
    others = [r for r in (sheet, *keep_free) if r is not None and not r.isEmpty()]
    # what a place covers changes its slope only where an edge of the window meets an edge of
    # one of these, so the best place is among these few
    c = target.center()
    xs, ys = {x_lo, x_hi, c.x() - w // 2}, {y_lo, y_hi, c.y() - h // 2}
    for r in (keep, *others):
        xs |= {r.x() - w, r.x(), r.x() + r.width() - w, r.x() + r.width()}
        ys |= {r.y() - h, r.y(), r.y() + r.height() - h, r.y() + r.height()}
    xs = {min(max(x, x_lo), x_hi) for x in xs}
    ys = {min(max(y, y_lo), y_hi) for y in ys}

    def cost(at):
        r = QRect(at[0], at[1], w, h)
        m = r.center()
        return (_area(r.intersected(target)), _area(r.intersected(keep)),
                _area(r.intersected(sheet)) if sheet is not None else 0,
                sum(_area(r.intersected(k)) for k in keep_free),
                (m.x() - c.x()) ** 2 + (m.y() - c.y()) ** 2, at)
    return QPoint(*min(((x, y) for x in xs for y in ys), key=cost))
