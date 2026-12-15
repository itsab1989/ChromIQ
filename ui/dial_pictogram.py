"""The ColorMunki / i1Studio / ColorChecker Studio dial, as a pictogram.

Same house style as `ui/cr30_pictograms.py`, whose `_ink` and `_accent` it
borrows: line art in the theme's own foreground, the Measure tab's green for
the one thing the person must do. It lives in its own module because it is not
a CR30, and the two instruments share nothing but the drawing conventions.

The shape was settled by Basti at the instrument, over a dozen rounds, and
several readings were tried and rejected on the way. What is here is what he
approved:

* the body is a square with ONE very large corner: straight down the left,
  straight along the bottom, a short rise on the right, a quarter circle, and a
  short run back along the top. Not a rounded square, not a quarter disc, and
  NOT concentric with the dial (that was asked for, built, and rejected: it
  puts the join low on the right and dents the outline);
* the dial ring is CLOSED. It was drawn with a wedge cut out of it, which the
  instrument does not have;
* there is no hinged arm across the top;
* the calibration mark is a GEAR, not a sun. At this size the two are nearly
  the same picture, and it was drawn wrong for several rounds. The long-rayed
  sun on the instrument is the AMBIENT position, a different thing;
* the measuring mark is a CROSS INSIDE FOUR CORNER BRACKETS, the registration
  mark, not the four filled squares it resembles at a glance.

The drawing is an i1Studio's, which has small symbols at the dial positions (a
ColorMunki Design or Photo has dots there). The AMBIENT position (#224, 4.3.110)
is the top one, twelve o'clock, marked on an i1Studio with a LITTLE SUN. In
4.3.110 it stood OUTSIDE the body, just above the top edge, drawn only in the
ambient picture; the owner found that "a little weird", because on his
i1Studio the sun is printed on the silver face, inside the body.

The pointer bar rides ON the ring, it does not interrupt it: the ring is drawn
first and whole, the bar over it. Nothing here is a gap in the ring.

THE OWNER'S CHOICE OF 2026-12-15 (variant D of four shown to him on screen,
`~/Desktop/ChromIQ-work/2026-12-15_dial_variants/`). Checked against a front
photograph of an i1Studio (Northlight Images' i1Studio review, front view):
the instrument prints FOUR small symbols of one size on the silver face, each
just outside the black ring and all at the same distance from it: the sun at
twelve, a projector at three, the gear at about half past four, the target at
six. The drawing now does the same:

* every mark (sun, projector, gear, target) has ONE size, about three
  quarters of the old gear (a reach of 0.034 of the picture's width), and
  sits ONE gap (0.012 w) out from the ring's outer edge. This DEPARTS from
  the earlier gear and target, which were drawn larger (reach about 0.045 w)
  for legibility; at 150 px the marks are still about 10 px across;
* the projector mark at three o'clock is NEW. ChromIQ never uses that
  position, so it is always ink and never wears the accent;
* the sun is INSIDE the body, at twelve o'clock, and drawn in EVERY picture,
  as the instrument has it; it wears the accent only in the ambient picture;
* to make room for it the body's top edge is RAISED by 0.033 w, which leaves
  the same 0.012 w between the sun and the top edge as between the sun and
  the ring (the body is a little taller; the dial, its centre and every other
  line stay where they were), and the whole drawing moves down by half that
  so it stays centred.
  This DEPARTS from the approved body height; its shape (one large corner,
  straight runs either side of the arc) is unchanged.

THE CLEARANCES, FROM THE REVIEW OF THE SAME DAY. As first built (reach 0.036,
gap 0.008, the top raised by 0.030) the picture was right on this Mac's Retina
screen, where 150 px are drawn with 300 pixels, but at 150 px on a screen at
100 % (Windows and Linux at their default scale) the sun's bottom ray ran into
the pointer bar and its top ray into the top edge. So the marks are a little
smaller and a little further out, and the bar's round end now stops inside
the ring's outer stroke, as its inner end always stopped inside the inner
stroke, instead of poking 0.65 of a line width past the ring. Every mark now
has at least one clear pixel between it and the ring (and the sun between it
and the top edge) at 150 px on a 100 % screen
(`tests/test_colormunki_dial_pictogram.py`). The look is variant D's.

The gear is still a gear, the target still a cross in brackets, the ring still
closed and the bar still on it. `tests/test_224_ambient_light.py` pins the new
pixels and `tests/test_colormunki_dial_pictogram.py` the structure.
"""
import math
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import QApplication

from ui.cr30_pictograms import _accent, _ink

#: How far each mark's ink reaches from its centre, in units of its r: the
#: gear's teeth reach 0.93 r, the target's brackets 1.05 r (box plus half the
#: stroke), the sun's rays 1.10 r (1.0 r plus the round cap). "One size" means
#: one reach, so the three look alike on the face.
_GEAR_REACH, _TARGET_REACH, _SUN_REACH = 0.93, 1.05, 1.10
#: The marks' reach and their gap to the ring, fractions of the picture width
#: (the owner's variant D, 2026-12-15).
MARK_REACH = 0.034
MARK_GAP = 0.012
#: The gap between the sun and the body's top edge.
TOP_GAP = 0.012
#: How much higher the body's top edge sits than the 4.3.110 drawing: just
#: enough for ring edge + MARK_GAP + the sun + TOP_GAP below the outline's
#: inner side (ring edge 0.246 w from the centre, centre at 0.480 w, the
#: outline's inner side at 0.175 w before the raise). 0.033 w.
TOP_RAISE = 0.175 - (0.480 - (0.246 + MARK_GAP + 2 * MARK_REACH + TOP_GAP))


#: Where the bar points for each position, on a clock face.
_CLOCK = {"calibrate": 4.5, "measure": 6.0, "ambient": 12.0}


def _at(c: QPointF, r: float, clock: float) -> QPointF:
    ang = math.radians(clock * 30.0 - 90.0)
    return QPointF(c.x() + r * math.cos(ang), c.y() + r * math.sin(ang))


def _gear(p, c, r, ink):
    """The calibration mark: a GEAR, not a sun.

    It was drawn as a sun for several rounds, because at this size the two are
    nearly the same picture: a small circle with short strokes around it.
    ChromIQ's own ColorMunki wording has said "the small gear icon" all along
    (`ui/ti2_loader.py`), and the long-rayed sun on the instrument is the
    AMBIENT position at twelve o'clock, a different thing entirely.

    Drawn so it cannot be mistaken for the sun: the teeth are square, they
    touch the body of the gear, and there is a hole in the middle."""
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(ink)
    teeth, tw, th = 8, r * 0.30, r * 0.42
    for i in range(teeth):
        a = math.radians(i * 360.0 / teeth)
        p.save()
        p.translate(c.x() + math.cos(a) * r * 0.72,
                    c.y() + math.sin(a) * r * 0.72)
        p.rotate(math.degrees(a))
        p.drawRect(QRectF(-th / 2, -tw / 2, th, tw))
        p.restore()
    p.drawEllipse(c, r * 0.74, r * 0.74)
    # the hole, punched by painting the ground back through it
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(ink, r * 0.30))
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
    p.setBrush(ink)
    p.setPen(Qt.PenStyle.NoPen)
    p.drawEllipse(c, r * 0.30, r * 0.30)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
    p.setBrush(Qt.BrushStyle.NoBrush)


def _target_mark(p, c, r, ink):
    """The measuring mark: a CROSS inside four corner brackets.

    Drawn from a close photograph of the instrument (Basti, 2026-09-01). It had
    been four filled squares for several rounds, which is what it looks like at
    a glance and is not what it is: the corners are open brackets framing a
    plus, the registration mark every printer knows. "Target" is the honest
    name for it; ChromIQ's own wording already calls it "the target / aperture
    icon".
    """
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(ink, r * 0.26, cap=Qt.PenCapStyle.FlatCap,
                  join=Qt.PenJoinStyle.MiterJoin))
    box = r * 0.92          # half the distance between opposite brackets
    arm = r * 0.46          # how long each bracket arm is
    for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        x, y = c.x() + sx * box, c.y() + sy * box
        path = QPainterPath()
        path.moveTo(x, y - sy * arm)      # the vertical arm
        path.lineTo(x, y)                 # to the corner
        path.lineTo(x - sx * arm, y)      # and out along the horizontal
        p.drawPath(path)
    # the cross in the middle
    cross = r * 0.62
    p.setPen(QPen(ink, r * 0.26, cap=Qt.PenCapStyle.FlatCap))
    p.drawLine(QPointF(c.x() - cross, c.y()), QPointF(c.x() + cross, c.y()))
    p.drawLine(QPointF(c.x(), c.y() - cross), QPointF(c.x(), c.y() + cross))


def _sun(p, c, r, ink):
    """The ambient mark: a LITTLE SUN, as on an i1Studio at twelve o'clock.

    Kept apart from the gear on purpose: a round disc with NO hole, and eight
    thin rays with round ends that stand free of it, where the gear's square
    teeth touch its body."""
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(ink)
    p.drawEllipse(c, r * 0.42, r * 0.42)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(ink, r * 0.20, cap=Qt.PenCapStyle.RoundCap))
    for i in range(8):
        a = math.radians(i * 45.0)
        p.drawLine(QPointF(c.x() + math.cos(a) * r * 0.66,
                           c.y() + math.sin(a) * r * 0.66),
                   QPointF(c.x() + math.cos(a) * r * 1.0,
                           c.y() + math.sin(a) * r * 1.0))


def _projector(p, c, reach, ink):
    """The i1Studio's projector mark at three o'clock: a small box with its
    lens at the front (right). Always ink: ChromIQ never uses that position,
    so the accent is never on it."""
    bw, bh = reach * 2.0, reach * 1.25
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(ink)
    box = QRectF(c.x() - bw / 2, c.y() - bh / 2, bw, bh)
    p.drawRoundedRect(box, bh * 0.18, bh * 0.18)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
    p.drawEllipse(QPointF(box.right() - bh * 0.48, c.y()), bh * 0.27, bh * 0.27)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
    p.setBrush(Qt.BrushStyle.NoBrush)


def dial(position: str = "calibrate", widget=None, size: int = 260) -> QPixmap:
    """`position` is "calibrate" (the white bar at half past four, pointing at
    the gear mark), "measure" (the bar at six o'clock, pointing at the target
    mark) or "ambient" (the bar at twelve o'clock, pointing at the little sun,
    which every picture draws, in ink unless the bar points at it). The mark
    being pointed at wears the accent; the others, and the projector mark at
    three o'clock which ChromIQ never uses, stay ink.

    Any other `position` is a ValueError: it used to draw the bar at six
    o'clock without a word, a picture that tells the user the wrong thing."""
    if position not in _CLOCK:
        raise ValueError(f"unknown dial position {position!r}; "
                         f"one of {', '.join(_CLOCK)}")
    dpr = (widget.devicePixelRatioF() if widget is not None
           else (QApplication.instance().devicePixelRatio()
                 if QApplication.instance() else 1.0))
    px = QPixmap(int(size * dpr), int(size * dpr))
    px.setDevicePixelRatio(dpr)
    px.fill(Qt.GlobalColor.transparent)
    ink, acc = _ink(widget), _accent(widget)

    p = QPainter(px)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    w = size
    lw = w * 0.030
    # The body's top edge is raised (2026-12-15): move the whole drawing down
    # by half of it, so it stays centred in its square.
    p.translate(0, w * TOP_RAISE / 2)
    p.setPen(QPen(ink, lw, cap=Qt.PenCapStyle.RoundCap,
                  join=Qt.PenJoinStyle.RoundJoin))
    p.setBrush(Qt.BrushStyle.NoBrush)

    # --- THE BODY, in Basti's words and his correction (2026-09-01):
    #
    #   "on the left a straight line down, then from its bottom a line of the
    #    same length 90 degrees to the right, and the ends of those lines
    #    connected by an arc"
    #   "it is not completely an arc ... from both ends it starts straight
    #    before it turns into an arc"
    #
    # So: straight down the left, straight along the bottom, a short straight
    # rise on the right, one big sweeping arc, and a short straight run back
    # along the top. A square with a single very large corner, not a rounded
    # square and not a quarter disc, both of which were drawn and rejected.
    approved = QRectF(w * 0.14, w * 0.16, w * 0.72, w * 0.70)
    small = w * 0.055            # the three ordinary corners

    # CONCENTRIC WITH THE DIAL WAS TRIED AND REJECTED (Basti, 2026-09-01):
    # sharing the dial's centre put the join low on the right-hand side and
    # dented the body. A quarter circle of its own is the shape he approved.
    # The dial keeps the place it had in the approved body; only the body's
    # top edge goes up, to make room for the sun inside it (2026-12-15).
    c = QPointF(approved.center().x() - w * 0.020,
                approved.center().y() - w * 0.030)
    body = QRectF(approved)
    body.setTop(approved.top() - w * TOP_RAISE)
    path = QPainterPath()
    path.moveTo(body.left(), body.top() + small)
    path.quadTo(body.left(), body.top(), body.left() + small, body.top())
    big = body.width() * 0.56
    path.lineTo(body.right() - big, body.top())                 # straight, top
    path.arcTo(QRectF(body.right() - big * 2, body.top(),
                      big * 2, big * 2), 90.0, -90.0)           # the big arc
    path.lineTo(body.right(), body.bottom() - small)            # straight, right
    path.quadTo(body.right(), body.bottom(),
                body.right() - small, body.bottom())
    path.lineTo(body.left() + small, body.bottom())             # straight, base
    path.quadTo(body.left(), body.bottom(), body.left(),
                body.bottom() - small)
    path.closeSubpath()
    p.drawPath(path)

    # the small hole by the bottom corner
    p.drawEllipse(QPointF(body.left() + w * 0.078,
                          body.bottom() - w * 0.072), w * 0.024, w * 0.024)
    # --- THE DIAL, and its wedge. The ring is a thick annulus with a piece
    # missing at the lower right; the pointer bar sits in that gap. This is the
    # shape that makes the device recognisable, and the first attempt put it in
    # the body instead.
    clock = _CLOCK[position]
    r_out, r_in = w * 0.231, w * 0.133
    # A CLOSED RING. It was drawn open at one point, with a wedge cut out
    # where the pointer sits; Basti has the instrument in front of him and the
    # ring is continuous. The pointer bar rides ON it, it does not interrupt it.
    p.drawEllipse(QPointF(c.x(), c.y()), r_out, r_out)
    p.drawEllipse(QPointF(c.x(), c.y()), r_in, r_in)

    # --- the pointer bar, in the gap, pointing outward. Both round ends stop
    # inside the ring's strokes (0.9 lw in, the cap is 1.15 lw), so the bar
    # never reaches past the ring towards the mark it points at.
    p.setPen(QPen(acc, lw * 2.3, cap=Qt.PenCapStyle.RoundCap))
    p.drawLine(_at(c, r_in + lw * 0.9, clock), _at(c, r_out - lw * 0.9, clock))

    # --- the marks the dial points at, as the instrument prints them
    # (2026-12-15): one size for all, one gap out from the ring's outer edge.
    reach = w * MARK_REACH
    mark_r = r_out + lw * 0.5 + w * MARK_GAP + reach
    _gear(p, _at(c, mark_r, 4.5), reach / _GEAR_REACH,
          acc if position == "calibrate" else ink)
    _target_mark(p, _at(c, mark_r, 6.0), reach / _TARGET_REACH,
                 acc if position == "measure" else ink)
    _projector(p, _at(c, mark_r, 3.0), reach, ink)
    _sun(p, _at(c, mark_r, 12.0), reach / _SUN_REACH,
         acc if position == "ambient" else ink)
    p.end()
    return px
