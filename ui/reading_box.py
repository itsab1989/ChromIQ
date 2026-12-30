"""The box on the left of the Measure tab in its place: when it is there, and what stands in it at this moment.

The routes of the tab say what is wanted (`TabMeasure._say_now`) and how a reading went (`TabMeasure._say_last`). Three
things go before that, and each is asked of the tab, never kept twice: an open window, a pause made with the instrument's
button, the pause after a page. The box comes at START and goes when the measurement has ended and its last window is
closed. How it looks: `ui/reading_card.py`. The words: `workflow/reading_now.py`.
"""
from __future__ import annotations

import logging

from PyQt6.QtCore import QEvent, QObject, QTimer
from PyQt6.QtWidgets import QApplication, QVBoxLayout, QWidget

from core.i18n import tr
from ui.reading_card import LOW_COLUMN, ReadingCard
from workflow import reading_now as R

log = logging.getLogger(__name__)

#: Preferences: the larger form, as the person left it.
LARGE_KEY = "measure_card_large"
#: After the end the next question may follow the last one: the box waits this long before it goes.
GOES_AFTER_MS = 200

_WINDOW_EVENTS = (QEvent.Type.WindowBlocked, QEvent.Type.WindowUnblocked, QEvent.Type.WindowTitleChange,
                  QEvent.Type.Show, QEvent.Type.Hide)


class ReadingBox(QWidget):
    def __init__(self, tab, parent) -> None:
        super().__init__(parent)
        self._tab = tab
        self.live = self.shown = False
        self.large = bool(tab._settings.get(LARGE_KEY, False))
        self.want = R.Want()
        self.last: "R.Last | None" = None
        self._continued = None
        self._reading = 1
        self._watched: list = []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 4, 16, 6)
        lay.setSpacing(0)
        self.card = ReadingCard(self)
        self.card.size_wanted.connect(self.set_large)
        lay.addWidget(self.card)
        self._soon = QTimer(self)
        self._soon.setSingleShot(True)
        self._soon.timeout.connect(self._show_it)
        self._goes = QTimer(self)
        self._goes.setSingleShot(True)
        self._goes.setInterval(GOES_AFTER_MS)
        self._goes.timeout.connect(self._leave_unless_a_window_is_open)
        self.hide()

    # ---- the session ---------------------------------------------------------------------------
    def begin(self) -> None:
        """A measurement starts. Until a route says more, the box says only what is true of every instrument."""
        t = self._tab
        if self.live or (getattr(t, "_table_window", None) is not None and not getattr(t, "_table_quiet", False)):
            return                          # (the i1iO table's own panel says it all, in the options' place)
        self.live = True
        self._goes.stop()
        self.want, self.last = R.Want("measuring"), None
        self._continued = t._patches_read_now()
        self._reading = t._number_of_this_reading()
        self._watch(t.window())
        table = getattr(t, "_table_window", None)
        if table is not None and table.popup() is not None:
            self._watch(table.popup())
        self._place(True)
        self.again()

    def end(self) -> None:
        self.live = False
        if self.shown:
            self._goes.start()

    def session(self, on: bool) -> None:
        if on:
            self.begin()
        else:
            self.end()

    def _leave_unless_a_window_is_open(self) -> None:
        if self.live or not self.shown:
            return
        if self.open_window() is not None:
            self.again()                    # its closing asks again
            return
        for w in self._watched:
            try:
                w.removeEventFilter(self)
            except RuntimeError:            # gone
                pass
        self._watched = []
        self._place(False)

    # ---- what stands in it ---------------------------------------------------------------------
    def say_now(self, want: R.Want) -> None:
        self.want = want
        self.again()

    def say_last(self, last: R.Last) -> None:
        self.last = last
        self.again()

    def again(self) -> None:
        """Something the box shows may have changed; many changes in one go are one picture."""
        if self.shown:
            self._soon.start(0)

    def _show_it(self) -> None:
        if not self.shown:
            return
        now = self.now()
        if now is not None:
            self.card.say(now, self.last_reading())

    def now(self) -> "R.Now | None":
        """What stands above; None: nothing new to say (the measurement has ended, no window is open)."""
        t = self._tab
        window = self.open_window()
        if window is not None:
            table = getattr(t, "_table_window", None)
            counting = (table is not None and window is table.popup()
                        and getattr(table, "_page_id", "") == "countdown")
            return R.window_open(window.windowTitle().strip(), answer=not counting)
        if not self.live:
            self._goes.start()
            return None
        stop = getattr(t, "_gesture_paused", None)
        if stop:
            return R.paused_by_button(stop.get("where") or "", stop.get("label") or "?")
        pause = getattr(t, "_page_pause", None)
        if pause is not None:
            return R.page_pause(pause.get("title") or tr("Paused"))
        want = self.want
        return R.say_want(want, t._what_starts_a_reading(want.kind == "patch")
                          if want.kind in ("strip", "patch") else "",
                          t._patches_read_now() if want.kind == "measuring" else None)

    def last_reading(self) -> R.Last:
        if self.last is not None:
            return self.last
        kind = self.want.kind
        if kind in ("strip", "patch") and not self._tab._reader_reports_readings():
            return R.Last("", tr("The log below shows what the reading program says."))
        return R.nothing_yet(kind, self._continued, self._reading)

    def open_window(self) -> "QWidget | None":
        """The window in front of the measurement, if there is one."""
        found = QApplication.activeModalWidget()
        if found is None:
            table = getattr(self._tab, "_table_window", None)
            pop = table.popup() if table is not None else None
            found = next((w for w in (pop, *reversed(self._tab._live_measure_windows))
                          if w is not None and w.isVisible()), None)
        if found is not None:
            self._watch(found)              # its title, its closing, and a window it opens itself
        return found

    def _watch(self, window: QWidget) -> None:
        if window not in self._watched:
            self._watched.append(window)
            window.installEventFilter(self)
            window.destroyed.connect(self._forget_the_gone)

    def _forget_the_gone(self) -> None:
        from PyQt6 import sip
        self._watched = [w for w in self._watched if not sip.isdeleted(w)]

    def eventFilter(self, _obj: QObject, ev: QEvent) -> bool:      # noqa: N802
        if ev.type() in _WINDOW_EVENTS:
            self.again()
        return False

    # ---- its place -----------------------------------------------------------------------------
    def set_large(self, on: bool) -> None:
        """The icon: the box takes the room of the settings and the log, or gives it back."""
        self.large = bool(on)
        self._tab._settings.set(LARGE_KEY, self.large)
        self._place(self.shown)

    def takes_the_column(self) -> bool:
        return self.shown and self.large

    def fit(self, column: int) -> None:
        low = column < LOW_COLUMN
        if low != self.card.low or self.takes_the_column() != self.card.large:
            self.card.fit(low, self.takes_the_column())

    def _place(self, on: bool) -> None:
        """What has no use while a measurement runs makes room, and comes back after it."""
        t = self._tab
        self.shown = on
        large = on and self.large
        log_box = t._log.parentWidget()
        had = t.window().focusWidget()
        # whatever is hidden here must not hand its keyboard on: the space bar would press the next button
        if had is not None and any(w is had or w.isAncestorOf(had) for w in (
                (t._stack, log_box) if large else ()) + ((t._mode_row_widget, t._file_grp) if on else ())):
            t._left_panel.setFocus()
        self.setVisible(on)
        t._sync_mode_row_visibility()
        t._file_grp.setVisible(not on)
        t._stack.setVisible(not large)
        log_box.setVisible(not large)
        self.fit(t._left_panel.height())
        t._left_panel.layout().setStretchFactor(self, 1 if large else 0)
        t._share_the_column()
