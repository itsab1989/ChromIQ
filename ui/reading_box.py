"""The box on the left of the Measure tab in its place: when it is there, and what stands in it at this moment.

The routes of the tab say what is wanted (`TabMeasure._say_now`) and how a reading went (`TabMeasure._say_last`). Three
things go before that, and each is asked of the tab, never kept twice: an open window, a pause made with the instrument's
button, the pause after a page (`ui/reading_pause.py`). The box comes at START and goes when the measurement has ended and its last window is
closed. Below it one line opens the settings of the measurement, locked, to look at. How it looks: `ui/reading_card.py`. The words: `workflow/reading_now.py`.
"""
from __future__ import annotations

import logging
from dataclasses import replace

from PyQt6.QtCore import QEvent, QObject, QTimer
from PyQt6.QtWidgets import QApplication, QVBoxLayout, QWidget

from core.i18n import tr
from ui.reading_card import LOW_COLUMN, ReadingCard
from ui.reading_pause import PausePage
from ui.reading_settings_line import SettingsLine
from workflow import reading_now as R
from workflow.measurement_messages import M_PAGE_PAUSE_HELP

log = logging.getLogger(__name__)

#: Preferences: the larger form, as the person left it.
LARGE_KEY = "measure_card_large"
#: After the end the next question may follow the last one: the box waits this long before it goes.
GOES_AFTER_MS = 200
#: The answer to a click or a key that did nothing stands in the lower half this long after the last one.
HELD_MS = 8000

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
        self._also, self._also_for = "", 0
        self._held: "R.Last | None" = None
        self._held_goes = QTimer(self)
        self._held_goes.setSingleShot(True)
        self._held_goes.setInterval(HELD_MS)
        self._held_goes.timeout.connect(self._held_over)
        self._continued = None
        self._reading = 1
        self._watched: list = []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 4, 16, 6)
        lay.setSpacing(0)
        self.card = ReadingCard(self)
        self.card.size_wanted.connect(self.set_large)
        lay.addWidget(self.card)
        self.pause = PausePage(self.card, M_PAGE_PAUSE_HELP.render())
        self.pause.reread.connect(tab._page_pause_reread)
        self.pause.go_on.connect(tab._page_pause_continue)
        self.settings_open = False
        self.line = SettingsLine(self)
        self.line.toggled.connect(self.open_settings)
        lay.addWidget(self.line)
        #: "Live preview" while the settings are closed; it takes the free room as well
        self.hold = QWidget(parent)
        hold = QVBoxLayout(self.hold)
        hold.setContentsMargins(0, 0, 0, 0)
        hold.setSpacing(0)
        hold.addStretch(1)
        self.hold.hide()
        self._scrolled_to: list = []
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
        self.settings_open = False
        self._goes.stop()
        self.want, self.last = R.Want("measuring"), None
        self._also, self._also_for = "", 0
        self._drop_held()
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
        if self._held is not None:          # (nothing else is said any more: the card is drawn here)
            self._drop_held()
            self.card.say(self.card.now, self.last_reading())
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
        if want != self.want:
            self._drop_held()               # another step is wanted: the answer is out of date
        self.want = want
        self.again()

    def say_last(self, last: R.Last) -> None:
        self.last = last
        self._drop_held()
        self._also_for -= 1
        self.again()

    def say_also(self, text: str) -> None:
        """A warning that keeps its line under the chart: the box has it too when it comes, with the reading that
        stands there and the next one. "" takes it away."""
        self._also, self._also_for = text, 2
        self.again()

    def say_held(self, answer: R.Last) -> bool:
        """A click or a key did nothing, and why: in the lower half until `HELD_MS` after the last one, then the last
        reading is back. False: the box is not there to say it."""
        if not (self.shown and self.live):
            return False
        self._held = answer
        self._held_goes.start()             # (one timer: every click begins the time anew)
        self.again()
        return True

    def _drop_held(self) -> None:
        self._held = None
        self._held_goes.stop()

    def _held_over(self) -> None:
        self._drop_held()
        self.again()

    def again(self) -> None:
        """Something the box shows may have changed; many changes in one go are one picture."""
        if self.shown:
            self._soon.start(0)

    def _show_it(self) -> None:
        if not self.shown:
            return
        if self.live and self.takes_the_column() and self._only_the_log_tells() and not self._log_switched_off() \
                and self._tab._log.parentWidget().isHidden():
            self._place(True)               # (the reader changed to ArgyllCMS's own after the start)
        now = self.now()
        if self._held is not None and not self._says_what_is_wanted():
            self._drop_held()
        if now is not None:
            self.card.say(now, self._held or self.last_reading())
        self._show_the_pause()
        self.line.set_text(self._tab._settings_in_words())

    def _says_what_is_wanted(self) -> bool:
        """No window and no pause goes before the step that is wanted."""
        t = self._tab
        return (self.live and self.open_window() is None and not getattr(t, "_gesture_paused", None)
                and (getattr(t, "_page_pause", None) or {}).get("said") is None)

    def page_paused(self) -> None:
        """The pause after a page begins: the settings close, or its buttons would not be there."""
        if self.shown and self.settings_open:
            self.open_settings(False)
        self.again()

    def _said_in_the_pause(self) -> "R.PagePause | None":
        """What the pause after a page says, while nothing goes before it."""
        t = self._tab
        if not self.live or getattr(t, "_gesture_paused", None) or self.open_window() is not None:
            return None
        return (getattr(t, "_page_pause", None) or {}).get("said")

    def _show_the_pause(self) -> None:
        said = None if self.settings_open else self._said_in_the_pause()
        if (said is None) == self.card.covered:
            self.card.covered = said is not None
            self.fit(self._tab._left_panel.height())
            self.pause.setVisible(self.card.covered)
            self.card.icon.raise_()
            self.card.update()
        if said is not None:
            self.pause.say(said)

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
        if pause is not None and pause.get("said") is not None:
            return R.page_pause(pause["said"])     # (the FD-9's has a note of its own, and says what it waits for)
        want = self.want
        return R.say_want(want, t._what_starts_a_reading(want.kind == "patch")
                          if want.kind in ("strip", "patch") else "",
                          t._patches_read_now() if want.kind == "measuring" else None)

    def last_reading(self) -> R.Last:
        last = self._last_reading()
        if self._also and self._also_for > 0:
            if not last.kind:               # nothing read yet: the warning is what there is to say
                return R.Last("close", self._also, last.headline)
            return replace(last, detail=R.sentences(self._also, last.detail))
        return last

    def _last_reading(self) -> R.Last:
        if self.last is not None:
            return self.last.beside(self.want)
        t = self._tab
        kind = "row" if self._by_rows() else self.want.kind
        if kind in ("strip", "patch") and self._only_the_log_tells():
            return R.Last("", tr("Only the log says how it went. You can show the log again in Preferences.") if self._log_switched_off()
                          else tr("The log below shows what the reading program says."))
        return R.nothing_yet(kind, self._continued, self._reading)

    def _by_rows(self) -> bool:
        t = self._tab
        return getattr(t, "_isis_drive", None) is not None or getattr(t, "_table_window", None) is not None

    def _log_switched_off(self) -> bool:
        """Preferences hides the log on every tab (MainWindow._apply_log_visibility): the box never brings its frame back."""
        return self._tab._log.isHidden()

    def _only_the_log_tells(self) -> bool:
        """How a reading went stands in the log and nowhere else (ArgyllCMS's own chartread, the FD-9)."""
        return not self._by_rows() and not self._tab._reader_reports_readings()

    def open_window(self) -> "QWidget | None":
        """The window in front of the measurement, if there is one."""
        found = QApplication.activeModalWidget()
        if found is None:
            table = getattr(self._tab, "_table_window", None)
            pop = table.popup() if table is not None else None
            # (a window that only explains and blocks nothing is no pause: the CR30 is ready behind it)
            found = next((w for w in (pop, *(x for x in reversed(self._tab._live_measure_windows) if x.isModal()))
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
        """The icon: the box takes the room of the settings and the log, or gives it back. The log stays where it is
        the only one to say how a reading went."""
        self.large = bool(on)
        self._tab._settings.set(LARGE_KEY, self.large)
        self._place(self.shown)

    def open_settings(self, on: bool) -> None:
        """The line: the settings in place, below the box in one line; or closed again."""
        self.settings_open = bool(on)
        self._place(self.shown)

    def takes_the_column(self) -> bool:
        return self.shown and self.large and not self.settings_open

    def fit(self, column: int) -> None:
        low, large = column < LOW_COLUMN, self.takes_the_column()
        # in a low window the pause needs the room of the line below the box as well
        both = low and self.card.covered and not large
        self.line.setVisible(self.shown and not large and not both)
        want = (low, large, self.shown and self.settings_open, self.line.sizeHint().height() if both else 0)
        if want != (self.card.low, self.card.large, self.card.line, self.card.extra):
            self.card.fit(*want)

    def _place(self, on: bool) -> None:
        """What has no use while a measurement runs makes room, and comes back after it."""
        t = self._tab
        came, self.shown = on and not self.shown, on
        if came:
            self._scrolled_to = [(s, s.verticalScrollBar().value()) for s in (t._g_scroll, t._m_scroll)]
        large = self.takes_the_column()
        options = not on or self.settings_open
        log_box = t._log.parentWidget()
        had = t.window().focusWidget()
        # whatever is hidden here must not hand its keyboard on: the space bar would press the next button
        no_log = large and not self._only_the_log_tells()
        if had is not None and any(w is had or w.isAncestorOf(had) for w in (
                (log_box,) if no_log else ()) + (() if options else (t._stack,)) + (
                (t._mode_row_widget, t._file_grp) if on else ())):
            t._left_panel.setFocus()
        self.setVisible(on)
        t._sync_mode_row_visibility()
        t._file_grp.setVisible(not on)
        t._stack.setVisible(options)
        self.line.set_open(self.settings_open)
        if on:
            self.line.set_text(t._settings_in_words())
        else:
            self.hold.hide()
            t._started_with = None
        log_box.setVisible(not no_log and not self._log_switched_off())
        self._show_the_pause()
        self.fit(t._left_panel.height())
        t._left_panel.layout().setStretchFactor(self, 1 if large else 0)
        t._live_preview_home(None if on else "options")
        t._share_the_column()
        t._sync_pace_area_visible()
        t._fit_right_column()
        if not on and self._scrolled_to:
            QTimer.singleShot(0, self._scroll_back)     # once the options have their height again

    def _scroll_back(self) -> None:
        for scroll, value in self._scrolled_to:
            scroll.verticalScrollBar().setValue(value)
        self._scrolled_to = []
