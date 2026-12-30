"""QScrollArea with gradient fade-to-transparent at the top and bottom edges.

The fade colour follows the current ChromIQ theme — set via the standard
``set_appearance(mode)`` broadcast wired in ``MainWindow.apply_theme()``. A
``surface`` keyword chooses between common backdrop colours (tab pane,
dialog body) so callers don't have to thread theme constants by hand.

Typical use:

    scroll = FadeScrollArea(parent)                # default "panel" surface
    scroll = FadeScrollArea(parent, surface="dialog")
    scroll.set_fade_color("#1a1a1a")               # explicit colour override
"""
from __future__ import annotations

import inspect
import weakref

from PyQt6.QtCore import QEvent, QObject, QSize, Qt
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPaintEvent
from PyQt6.QtWidgets import (QAbstractScrollArea, QAbstractSpinBox,
                             QApplication, QComboBox, QScrollArea,
                             QSizePolicy, QWidget,
                             QVBoxLayout)

from ui import neutral_styles


# Per-surface backdrop colours, keyed by appearance.
#
# THIS WAS A (dark, light) PAIR unpacked as `dark, light = _SURFACES[...]` and
# picked with `light if self._mode == "light" else dark`. A tuple of two has
# room for two answers, so a third appearance faded a light-grey panel to
# #181818 — a black band across the top and bottom of every scroll area in the
# app. A mapping per appearance has no such ceiling.
_SURFACES: dict[str, dict[str, str]] = {
    # Tab pane / generic content area. Light mode targets the window tint
    # (#eeece8) — the same colour as the welcome dialog's fade, which reads
    # seamless. Fading to a brighter surface tint left a faint band at the
    # fade edge in tabs that wrap group-box content. Neutral fades to its own
    # panel value, which IS the pane colour, so there is no band to avoid.
    "panel":   {"dark": "#181818", "light": "#eeece8",
                "neutral": neutral_styles.NM_BG_PANEL},
    # QDialog body — matches WelcomeDialog / SettingsDialog backgrounds
    "dialog":  {"dark": "#181818", "light": "#eeece8",
                "neutral": neutral_styles.NM_BG_WINDOW},
    # GroupBox / surface tint
    "surface": {"dark": "#181818", "light": "#f7f4ef",
                "neutral": neutral_styles.NM_BG_SURFACE},
}


def _mode_on_screen() -> str:
    """The appearance on screen now (the app palette `apply_appearance` set).

    A FADE STARTS IN THE APPEARANCE THAT IS ON SCREEN, NOT IN "dark". It
    used to start dark and wait for MainWindow's appearance broadcast, which
    only reaches widgets that exist when it runs: every window built later
    (Measurement info, Profile info, a tool window, from the Tools menu)
    kept a black band at its scroll edges in light mode (Basti, 2026-11-11:
    "it is a black gradient even though the app is in light mode").
    Without a QApplication this is still "dark", as before."""
    from ui.theme import active_mode
    return active_mode()


def _follows_palette(ev) -> bool:
    """The APP's palette changed (`apply_appearance` switching appearance).
    Not a widget's own PaletteChange, which a style sheet's polish sends
    too and which says nothing about the appearance."""
    return ev.type() == QEvent.Type.ApplicationPaletteChange


class _ScrollFade(QWidget):
    """Vertical gradient strip — opaque on the active edge, transparent on
    the inner edge. Overlay child of :class:`FadeScrollArea`."""

    def __init__(self, position: str, parent: QWidget) -> None:
        super().__init__(parent)
        self._position = position  # "top" | "bottom"
        self._color = QColor("#181818")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def set_color(self, color: str) -> None:
        self._color = QColor(color)
        self.update()

    def paintEvent(self, _ev: QPaintEvent) -> None:  # noqa: N802
        p = QPainter(self)
        gradient = QLinearGradient(0, 0, 0, self.height())
        opaque = QColor(self._color); opaque.setAlpha(255)
        clear  = QColor(self._color); clear.setAlpha(0)
        if self._position == "top":
            gradient.setColorAt(0.0, opaque)
            gradient.setColorAt(1.0, clear)
        else:
            gradient.setColorAt(0.0, clear)
            gradient.setColorAt(1.0, opaque)
        p.fillRect(self.rect(), gradient)
        p.end()


class FadeScrollArea(QScrollArea):
    """QScrollArea whose top/bottom edges fade to the surface colour."""

    FADE_H = 24

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        surface: str = "panel",
    ) -> None:
        super().__init__(parent)
        self._surface: str | None = surface if surface in _SURFACES else "panel"
        self._mode = _mode_on_screen()
        self._top_fade = _ScrollFade("top", self)
        self._bot_fade = _ScrollFade("bottom", self)
        self.verticalScrollBar().valueChanged.connect(self._refresh_fade)
        # A BOUND METHOD, NEVER A LAMBDA THAT CAPTURES `self`. See
        # `_on_range_changed` — this line used to segfault the process.
        self.verticalScrollBar().rangeChanged.connect(self._on_range_changed)
        self._refresh_color()

    def _on_range_changed(self, _minimum: int, _maximum: int) -> None:
        """`rangeChanged(int, int)` -> the no-argument refresh.

        THIS EXISTS ONLY SO THAT THE SLOT IS A BOUND METHOD. It was

            self.verticalScrollBar().rangeChanged.connect(
                lambda _mn, _mx: self._refresh_fade())

        and that line crashed the process — SIGSEGV, `EXC_BAD_ACCESS ...
        address=0x20`, a `Py_INCREF` of a pointer read from NULL+0x20 inside
        `_PyEval_EvalFrameDefault` while PyQt6 was setting up the lambda's own
        frame (`PyQtSlotProxy::unislot` -> `PyQtSlot::invoke` ->
        `PyQtSlot::call` -> `_PyEval_Vector`).

        HOW IT WAS PINNED DOWN, because the shape of the evidence is the point.
        The crash needs `rangeChanged` to be emitted RE-ENTRANTLY: `main.py`
        installs `CompositeAppFilter`, whose `ButtonFontFilter` calls
        `relayout_around()` -> `layout.invalidate(); layout.activate()`
        synchronously from inside an application event filter, so
        `QScrollAreaPrivate::updateScrollBars()` runs inside itself and calls
        `QAbstractSlider::setRange` a second time. Four variants of this one
        line were then run against a standalone reproduction that faults on the
        eighth widget build, every time:

            connected as a self-capturing lambda   -> crash on build 8
            slot body emptied to `return None`     -> crash on build 8
            connected as a bound method            -> 52 builds, clean
            lambda capturing nothing               -> 52 builds, clean

        So it is not what the slot does (an empty body still crashes) and not
        the re-entrancy on its own (a bound method survives it). It is PyQt6
        6.11 calling a Python closure that captures the very widget whose child
        scroll bar owns the proxy holding that closure. A bound method is the
        pattern PyQt is built for: it keeps a WEAK reference to the receiver and
        lets Qt sever the connection with the receiver, instead of parking a
        Python closure in a C++ object on the other side of the cycle.

        The same crash reached the release gate as a phantom red in FOUR OF TEN
        measured runs — always in
        `tests/test_the_manual_panel_does_not_scroll_sideways.py`, because that
        is the only test file that installs the application event filter — and
        each time it took an unrelated test down with it, so the run came out
        red naming something that passes on its own.
        """
        self._refresh_fade()

    def event(self, ev) -> bool:  # noqa: A003
        """An appearance switched while this is open follows on screen, also
        in a window MainWindow's broadcast does not reach."""
        if _follows_palette(ev):
            mode = _mode_on_screen()
            if mode != self._mode:
                self._mode = mode
                self._refresh_color()
        return super().event(ev)

    def set_appearance(self, mode: str) -> None:
        """Picked up automatically by MainWindow.apply_theme()'s broadcast."""
        from ui.theme import accept_mode
        self._mode = accept_mode(mode)
        self._refresh_color()

    def set_fade_color(self, color: str) -> None:
        """Pin an explicit fade colour — overrides the surface preset."""
        self._surface = None
        self._top_fade.set_color(color)
        self._bot_fade.set_color(color)

    def _refresh_color(self) -> None:
        if self._surface is None:
            return  # explicit colour pinned via set_fade_color
        surfaces = _SURFACES[self._surface]
        color = surfaces.get(self._mode, surfaces["dark"])
        self._top_fade.set_color(color)
        self._bot_fade.set_color(color)

    def resizeEvent(self, ev) -> None:  # noqa: N802
        super().resizeEvent(ev)
        self._refresh_fade()

    def _refresh_fade(self) -> None:
        # NEVER TALLER THAN WHAT IT STANDS FOR (2026-12-22): 24 px of fade over
        # 5 hidden px veiled a row that was in view, and in a view of 30 or
        # 40 px the two fades covered nearly all of it.
        vw, vh = self.viewport().width(), self.viewport().height()
        sb = self.verticalScrollBar()
        most = min(self.FADE_H, max(1, vh // 4))
        top = min(most, max(1, sb.value() - sb.minimum()))
        bot = min(most, max(1, sb.maximum() - sb.value()))
        self._top_fade.setGeometry(0, 0, vw, top)
        self._bot_fade.setGeometry(0, vh - bot, vw, bot)
        scrollable = sb.maximum() > sb.minimum()
        at_top = sb.value() <= sb.minimum()
        at_bot = sb.value() >= sb.maximum()
        self._top_fade.setVisible(scrollable and not at_top)
        self._bot_fade.setVisible(scrollable and not at_bot)
        self._top_fade.raise_()
        self._bot_fade.raise_()


class EdgeFades(QObject):
    """Attach the same top/bottom fade-to-surface gradient to *any* existing
    scroll area — a ``QTextBrowser``, ``QListWidget``, etc. — that already
    manages its own scrolling, without re-parenting it into a FadeScrollArea.

    The fades are overlaid on the area's viewport and follow the theme via
    :meth:`set_appearance` (call once with the current mode; dialogs rarely
    change theme while open). Keep the returned object alive."""

    FADE_H = FadeScrollArea.FADE_H

    def __init__(self, area: QAbstractScrollArea, *, surface: str = "dialog") -> None:
        super().__init__(area)
        self._area = area
        self._surface = surface if surface in _SURFACES else "dialog"
        self._mode = _mode_on_screen()
        vp = area.viewport()
        self._top = _ScrollFade("top", vp)
        self._bot = _ScrollFade("bottom", vp)
        sb = area.verticalScrollBar()
        sb.valueChanged.connect(self._refresh)
        # A bound method, for the reason spelt out in
        # `FadeScrollArea._on_range_changed`: a lambda here that captures `self`
        # is what segfaulted the process.
        sb.rangeChanged.connect(self._on_range_changed)
        vp.installEventFilter(self)
        self._refresh_color()
        self._refresh()

    def _on_range_changed(self, _minimum: int, _maximum: int) -> None:
        """`rangeChanged(int, int)` -> the no-argument refresh, as a BOUND
        METHOD. See `FadeScrollArea._on_range_changed` for what a lambda here
        cost."""
        self._refresh()

    def set_appearance(self, mode: str) -> None:
        from ui.theme import accept_mode
        self._mode = accept_mode(mode)
        self._refresh_color()

    def _refresh_color(self) -> None:
        surfaces = _SURFACES[self._surface]
        color = surfaces.get(self._mode, surfaces["dark"])
        self._top.set_color(color)
        self._bot.set_color(color)

    def eventFilter(self, obj: QObject, ev: QEvent) -> bool:  # noqa: N802
        if ev.type() == QEvent.Type.Resize:
            self._refresh()
        elif _follows_palette(ev):
            mode = _mode_on_screen()
            if mode != self._mode:
                self._mode = mode
                self._refresh_color()
        return False

    def _refresh(self) -> None:
        vp = self._area.viewport()
        w, h = vp.width(), vp.height()
        self._top.setGeometry(0, 0, w, self.FADE_H)
        self._bot.setGeometry(0, h - self.FADE_H, w, self.FADE_H)
        sb = self._area.verticalScrollBar()
        scrollable = sb.maximum() > sb.minimum()
        self._top.setVisible(scrollable and sb.value() > sb.minimum())
        self._bot.setVisible(scrollable and sb.value() < sb.maximum())
        self._top.raise_()
        self._bot.raise_()


def attach_edge_fades(area: QAbstractScrollArea, *, surface: str = "dialog") -> EdgeFades:
    """Convenience wrapper around :class:`EdgeFades`."""
    return EdgeFades(area, surface=surface)


#: The height a tab's scrolling options ask for: two or three rows in view. It
#: was one (40 px): the log, which takes whatever the column's minimums leave,
#: and the groups around the options had the rest (4.3.122).
OPTIONS_VIEW = 110
#: The least of them before a group that stands beside them scrolls too: two
#: rows (4.3.135; in the 900 x 650 window there was one).
OPTIONS_LEAST = 80


class OptionsScroll(FadeScrollArea):
    """The options' scroll area. Its least height is what it ASKS for, never a
    fixed minimum: in a window too short for everything (900 x 650 with a
    status line) the layout then cuts the views alike, where a fixed minimum
    was drawn 9 px over the group below. It never asks for more than its
    contents are high, and for less where the tab has less to give
    (:meth:`set_least`)."""

    _least = OPTIONS_VIEW
    _most = OPTIONS_VIEW
    _whole = False

    @classmethod
    def instead_of_the_options(cls, what: QWidget, parent) -> "OptionsScroll":
        """*what*, which stands where a tab's options usually stand (the black
        and white mode). It asks for its whole height, so the log gives way
        before anything of it has to be scrolled to."""
        view = cls(parent)
        view._least = view._most = 10_000      # never more than it is high
        view.setWidgetResizable(True)
        view.setFrameShape(view.Shape.NoFrame)
        view.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scrolled_column(view, what)
        return view

    def set_whole(self, on: bool) -> None:
        """Stand at the contents' full height and scroll nothing: for options
        inside something that scrolls itself (Create Chart's module). Two
        scroll bars stood side by side there (4.3.135)."""
        if on != self._whole:
            self._whole = on
            self.setVerticalScrollBarPolicy(
                Qt.ScrollBarPolicy.ScrollBarAlwaysOff if on
                else Qt.ScrollBarPolicy.ScrollBarAsNeeded)
            self.updateGeometry()

    def _whole_height(self) -> int:
        inner = self.widget()
        high = inner.minimumSizeHint().height()
        if inner.layout() is not None and inner.layout().hasHeightForWidth():
            high = max(high, inner.layout().totalHeightForWidth(
                max(self.width(), inner.minimumSizeHint().width())))
        return high

    def set_least(self, px: int) -> None:
        """Ask for *px*, never for less than one row or more than usual."""
        px = max(40, min(self._most, int(px)))
        if px != self._least:
            self._least = px
            self.updateGeometry()

    def minimumSizeHint(self) -> QSize:  # noqa: N802 (Qt override)
        inner = self.widget()
        if self._whole and inner is not None:
            return QSize(super().minimumSizeHint().width(), self._whole_height())
        high = (self._least if inner is None
                else min(self._least, inner.sizeHint().height()))
        return QSize(super().minimumSizeHint().width(), high)


def scrolled_column(scroll: QScrollArea, options: QWidget):
    """Put *options* into *scroll* inside a holder, and return the holder's
    layout: a group that scrolls along in a low window joins it there. It is
    then not a child of *options*, which a measurement locks."""
    holder = QWidget()
    column = QVBoxLayout(holder)
    column.setContentsMargins(0, 0, 0, 0)
    column.setSpacing(0)
    column.addWidget(options, 1)
    scroll.setWidget(holder)
    return column


def count_only_the_page_on_show(stack) -> None:
    """Make *stack* (a QStackedWidget) ask for the height of the page on show.
    It asks for that of its highest page otherwise, and the column then has
    less room than there is (the Check & Refine tab's Guided page is 70 px
    high and was given the Manual page's 186). Call it after every change."""
    for i in range(stack.count()):
        page = stack.widget(i)
        policy = page.sizePolicy()
        policy.setVerticalPolicy(
            QSizePolicy.Policy.Preferred if i == stack.currentIndex()
            else QSizePolicy.Policy.Ignored)
        page.setSizePolicy(policy)


class RoomWatch(QObject):
    """Calls *then* whenever *watched* gets another height or its contents ask
    for one. For a column that gives its room to the controls first.

    A bound method is held weakly: a preview that watches itself would hold
    itself through this child, wait for the garbage collector, and get its last
    events when its Python side is already empty (4.3.135)."""

    def __init__(self, watched: QWidget, then) -> None:
        super().__init__(watched)
        self._then = (weakref.WeakMethod(then) if inspect.ismethod(then)
                      else lambda: then)
        self._busy = False
        watched.installEventFilter(self)

    def eventFilter(self, obj, ev) -> bool:  # noqa: N802 (Qt override)
        if (ev.type() in (QEvent.Type.Resize, QEvent.Type.Show,
                          QEvent.Type.LayoutRequest) and not self._busy):
            then = self._then()
            if then is None:
                return False
            self._busy = True
            try:
                then()
            finally:
                self._busy = False
        return False


def banner_shown(banner: QWidget, on: bool) -> None:
    """Give a decorative banner its height, or none. Not ``setVisible``: which
    module shows it is decided elsewhere, and this must not answer that."""
    high = 16777215 if on else 0        # QWIDGETSIZE_MAX, "no limit"
    if banner.maximumHeight() != high:
        banner.setMaximumHeight(high)


class YieldingGroup(FadeScrollArea):
    """A group of controls that stands at its full height where there is room,
    and scrolls where there is not.

    For a group that stands OUTSIDE a panel's scrolling options so that it is
    always in reach (the Measure tab's "Live preview"). A plain widget there
    cannot give way: in the 1000 x 740 window, once the status line under the
    log was showing, the column needed 22 px more than it had and the layout
    took them from the group, whose rows were drawn over each other
    (2026-12-22). The group itself keeps its size now; what is short is the
    view onto it.

    THE WHEEL SCROLLS HERE AND CHANGES NOTHING. A combo box that has the focus
    takes the wheel (`NoScrollComboBox`), and these groups are now something
    people scroll: choose a preset, scroll on, and another preset was loaded.
    Its open list keeps the wheel; that is a window of its own.
    """

    def __init__(self, group: QWidget, parent: "QWidget | None" = None) -> None:
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(self.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Preferred,
                           QSizePolicy.Policy.Maximum)
        self._group = group
        self.setWidget(group)
        group.installEventFilter(self)
        for kind in (QComboBox, QAbstractSpinBox):
            for box in group.findChildren(kind):
                box.installEventFilter(self)
        self.setVisible(not group.isHidden())

    def sizeHint(self) -> QSize:  # noqa: N802 (Qt override)
        g = self._group
        hint = g.sizeHint()
        rows = g.heightForWidth(self.width()) if g.hasHeightForWidth() else -1
        return QSize(hint.width(), max(hint.height(), rows))    # rows may wrap

    def minimumSizeHint(self) -> QSize:  # noqa: N802 (Qt override)
        # The full height, not a smaller one: the log panel takes whatever
        # the column says it can spare. It is only a view, so when the column
        # is short all the same the layout may cut it without harm.
        return QSize(self._group.minimumSizeHint().width(),
                     self.sizeHint().height())

    def resizeEvent(self, ev) -> None:  # noqa: N802 (Qt override)
        super().resizeEvent(ev)
        if ev.size().width() != ev.oldSize().width():
            self.updateGeometry()       # another width may wrap differently

    def eventFilter(self, obj, ev) -> bool:  # noqa: N802 (Qt override)
        if obj is self._group:
            t = ev.type()
            if t == QEvent.Type.LayoutRequest:
                self.updateGeometry()
            elif t in (QEvent.Type.ShowToParent, QEvent.Type.HideToParent):
                # hidden with the group: an empty view would leave a gap
                self.setVisible(not self._group.isHidden())
        elif (ev.type() == QEvent.Type.Wheel
              and isinstance(obj, (QComboBox, QAbstractSpinBox))):
            QApplication.sendEvent(self.verticalScrollBar(), ev)
            return True
        return super().eventFilter(obj, ev)
