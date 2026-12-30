"""Where a ChromIQ window opens: centred on the ChromIQ main window.

Basti, 2026-12-22: *"yes fix the window positions in 4.3.120"*. The rule, in
`docs/design/window_positions.md`: a window opens centred on the window it
belongs to (the main window, or the ChromIQ window that opened it), moved only
as far as needed to lie completely on that window's screen.

QT ALREADY DOES THIS, for a window whose size is final when it is shown and
that nothing has moved before. The two ways it went wrong, both measured on
screen on 2026-12-22:

* A window that takes its size in its own ``showEvent`` keeps the top-left
  corner Qt chose for the smaller size and grows downward ("Merge
  measurements" 73 px too low, "Verify a measurement against a reference" up
  to 32 px). Such a window calls :func:`open_centred` once its size is final.
* A window that was moved BEFORE it was shown (by a clamp, or by centring it
  by hand) is never placed by Qt at all: "Show which presets fit" opened in the
  top-left corner of the screen, and the name prompt 80 px too low. The clamps
  no longer move a window that is not on screen yet.

THE PLACE IS TAKEN BEFORE THE WINDOW IS SEEN (4.3.134). A message box was put
right one turn of the event loop AFTER it was shown, and jumped: 10 px right
and 7 px down as a rule, 27 px near a screen edge, 621 px for a box without a
parent beside a main window that is not in the middle of the screen (measured
on screen, 2026-12-28, from the window server's own list). Two things went
wrong at once. Qt places a box before its text is wrapped; and for a window
opened with ``exec()`` macOS says "centre of the screen" for a moment, before
the window is there, which Qt believes until the next turn: read then, every
position is wrong. :func:`before_it_is_seen` runs in between: the window has
its final size, and nothing of it is on the screen yet.

Nothing here raises or activates a window.
"""
from __future__ import annotations

import logging
import weakref
from functools import partial

from PyQt6.QtCore import QPoint, QRect, QSize, QTimer
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import QApplication, QMainWindow, QWidget

_log = logging.getLogger("chromiq.window_place")

#: Dynamic property: this window has had its opening place.
_PLACED = "chromiq_placed"
#: Dynamic property: true only while :func:`before_it_is_seen` does its work.
_OPENING = "chromiq_opening"
#: Qt's own centring is 9 or 10 px left and 7 or 8 px up of the exact middle
#: (it allows for a window frame it does not know yet). Nobody sees that, so
#: such a window is left alone instead of being nudged after it is shown.
SLACK = 16
#: The size is looked at once more this long after the window was placed.
SETTLE_MS = 120


def spot(size: QSize, home: QRect, area: QRect) -> QPoint:
    """The top-left corner of a window of *size* (frame and all) centred on
    *home*, moved only as far as needed to lie inside *area*. A window larger
    than *area* keeps its top left corner, where the title bar is, on it."""
    x = home.x() + (home.width() - size.width()) // 2
    y = home.y() + (home.height() - size.height()) // 2
    x = max(area.x(), min(x, area.x() + area.width() - size.width()))
    y = max(area.y(), min(y, area.y() + area.height() - size.height()))
    return QPoint(x, y)


def home_window(dlg: QWidget) -> "QWidget | None":
    """The window *dlg* belongs to: its parent's window, or, for a window
    without a (visible) parent, the ChromIQ main window. None when neither is
    on screen."""
    def usable(w) -> bool:
        return (w is not None and w is not dlg and w.isVisible()
                and not w.isMinimized())
    parent = dlg.parentWidget()
    host = parent.window() if parent is not None else None
    if usable(host):
        return host
    for w in QApplication.topLevelWidgets():
        if isinstance(w, QMainWindow) and usable(w):
            return w
    return None


def centre_now(dlg: QWidget) -> None:
    """Move *dlg* to its opening place, with the size it has now. A window
    that is there within :data:`SLACK` is not touched."""
    home = home_window(dlg)
    screen = ((home.screen() if home is not None else dlg.screen())
              or QGuiApplication.primaryScreen())
    if screen is None:
        return
    area = screen.availableGeometry()
    frame = dlg.frameGeometry()
    at = spot(frame.size(),
              home.frameGeometry() if home is not None else area, area)
    off = at - frame.topLeft()
    if (abs(off.x()) <= SLACK and abs(off.y()) <= SLACK
            and area.contains(frame)):
        return
    dlg.move(at)


def keep_on_screen(dlg: QWidget) -> None:
    """*dlg* has grown where it stands: moved only if a part of it is now off
    its screen. A window that is not on screen yet is left to Qt."""
    screen = dlg.screen() or QGuiApplication.primaryScreen()
    if screen is None or not dlg.isVisible():
        return
    frame = dlg.frameGeometry()
    at = spot(frame.size(), frame, screen.availableGeometry())
    if at != frame.topLeft():
        dlg.move(at)


def grow_about(dlg: QWidget, centre: QPoint) -> None:
    """*dlg* has just changed its size while it was open: keep it centred on
    *centre* (where its middle was before), moved in where it would leave the
    screen it is on."""
    screen = dlg.screen() or QGuiApplication.primaryScreen()
    if screen is None:
        return
    size = dlg.frameGeometry().size()
    dlg.move(spot(size, QRect(centre, QSize(1, 1)), screen.availableGeometry()))


def before_it_is_seen(dlg: QWidget, work) -> None:
    """Call *work* once, when *dlg* is shown next: after the window's own
    ``showEvent`` (a message box wraps its text and takes its size there, a
    dialog is given Qt's place), before the platform puts it on the screen.

    PyQt looks for ``showEvent`` on the object itself before its class, so it
    is set there for one call. Not an event filter: one that ran the event
    itself would hide it from the window's other filters. A second call before
    the window is shown adds its work after the first one's."""
    ref = weakref.ref(dlg)
    earlier = dlg.__dict__.get("showEvent")

    def show_event(event) -> None:
        win = ref()
        if win is None:
            return
        win.__dict__.pop("showEvent", None)
        (earlier or win.showEvent)(event)
        win.setProperty(_OPENING, True)
        try:
            work()
        except Exception:      # noqa: BLE001 - never fail to open a window
            _log.debug("could not prepare a window", exc_info=True)
        finally:
            win.setProperty(_OPENING, False)
    dlg.showEvent = show_event


def check_the_edge(dlg: QWidget) -> None:
    """Look once more, :data:`SETTLE_MS` later, whether *dlg* is on its screen:
    on Linux the window manager's title bar has no height before the window is
    there. A window that is on the screen is not touched."""
    ref = weakref.ref(dlg)

    def look() -> None:
        win = ref()
        try:
            if win is not None:
                keep_on_screen(win)
        except RuntimeError:       # closed and deleted meanwhile
            pass
    QTimer.singleShot(SETTLE_MS, look)


def is_opening(dlg: QWidget) -> bool:
    """Whether *dlg* is being shown just now and nobody can see it yet."""
    return bool(dlg.property(_OPENING))


def open_centred(dlg: QWidget) -> None:
    """Give *dlg* its opening place. Call it from ``showEvent``, after the
    window has taken its size. ONCE PER WINDOW: a second call does nothing, so
    a window the person has moved stays where it is."""
    try:
        if dlg.property(_PLACED):
            return
        dlg.setProperty(_PLACED, True)
        centre_now(dlg)
        QTimer.singleShot(SETTLE_MS, partial(
            _settle, weakref.ref(dlg), dlg.pos(), dlg.size()))
    except Exception:      # noqa: BLE001 - never fail to open a window
        _log.debug("could not place a window", exc_info=True)


def _settle(ref, at: QPoint, size: QSize) -> None:
    """The window GREW after it was placed and nobody has moved it since:
    centre it for the size it has now. In every other case, hands off."""
    try:
        dlg = ref()
        if (dlg is not None and dlg.isVisible() and dlg.pos() == at
                and dlg.size() != size):
            centre_now(dlg)
    except RuntimeError:       # closed and deleted meanwhile, nothing to say
        pass
    except Exception:      # noqa: BLE001 - never fail over a window's place
        _log.debug("could not check a window's place", exc_info=True)
