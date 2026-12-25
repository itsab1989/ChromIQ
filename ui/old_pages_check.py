# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""Pages an older version drew for a chart file that came without any, and that
do not match it (4.3.129): found quietly, said once, drawn again if wanted.

`workflow.old_wrong_pages` knows whether pages are such ones. This is what the
app does with the answer:

* every chart that is shown (any run, any run type) passes the Print Chart tab,
  and is looked at a moment later on a thread of its own. Loading waits for
  nothing;
* the answer is remembered by the CONTENT of the chart file and its pages, so
  a chart is looked at once and never again, whatever it is called;
* pages proved wrong are said so under the preview of Print Chart, and one
  question offers the right ones. It waits until no other window is open and
  nothing is measured, built or running;
* "Leave everything as it is", Escape and the close button are remembered;
* Print Chart asks once more before it prints such pages.

Everything else passes without a word. Nothing here deletes a file.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from PyQt6.QtCore import QEventLoop, QObject, Qt, QTimer
from PyQt6.QtWidgets import QApplication, QDialog, QMessageBox

from core.i18n import tr
from core.logger import get_logger
from workflow import old_wrong_pages as judge

log = get_logger(__name__)

#: The remembered answers, ``{content key: "fine" or "left"}``, newest last.
SETTING = "old_pages_checked"
_REMEMBER = 400
LEFT = "left"

#: A chart must stay on screen this long before it is looked at: stepping
#: through the runs starts nothing.
_WAIT_MS = 700
_POLL_MS = 150
#: How long a print waits for an answer that is still being worked out.
_PRINT_WAIT_S = 30.0


def chart_of(pages) -> "Path | None":
    """The chart file the first of *pages* belongs to, or None."""
    for page in list(pages or [])[:1]:
        page = Path(page[0] if isinstance(page, tuple) else page)
        stem = page.stem
        names = [stem]
        head, _, number = stem.rpartition("_")
        if head and number.isdigit():
            names.append(head)
        for name in names:
            ti2 = page.with_name(name + ".ti2")
            if ti2.is_file():
                return ti2
    return None


def has_measurement(ti2: Path) -> bool:
    """Whether anything was measured with the chart *ti2* of a project: its
    own ``.ti3``, the reads of an average, or a dated verification."""
    if ti2.with_suffix(".ti3").is_file():
        return True
    if any((ti2.parent / "reads").glob("*.ti3")):
        return True
    return ti2.parent.name == "verifications" and any(
        p.parent.parent.name != "old" and p.parent.name != "old"
        for p in ti2.parent.glob("*/*.ti3"))


class _Look:
    """One chart being looked at, on a thread that can be stopped."""

    def __init__(self, ti2: Path, pages: "list[Path]", bin_dir, known) -> None:
        self.ti2, self.pages = ti2, pages
        self.key = self.answer = None
        self._bin, self._known = bin_dir, known
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._work, daemon=True,
                                        name="old-pages")
        self._thread.start()

    def _work(self) -> None:
        try:
            key = judge.key_of(self.ti2, self.pages, self._stop)
            known = self._known.get(key)
            if known == LEFT:
                answer = judge.WRONG
            elif known == judge.FINE:
                answer = judge.FINE
            elif self._bin is None:
                answer = judge.UNKNOWN
            else:
                answer = judge.verdict(self.ti2, self.pages, self._bin,
                                       self._stop)
            self.key, self.answer = key, answer
        except judge.Stopped:
            pass
        except Exception as exc:          # noqa: BLE001 — then nothing is said
            log.debug("%s was not looked at: %s", self.ti2.name, exc)

    def done(self) -> bool:
        return not self._thread.is_alive()

    def stop(self, wait_s: float = 0.0) -> None:
        self._stop.set()
        if wait_s:
            self._thread.join(wait_s)

    def join(self, seconds: float) -> None:
        self._thread.join(seconds)


class OldPagesCheck(QObject):
    """Owned by the main window; see the module's head."""

    def __init__(self, window, settings, print_tab, *, busy, redrawn) -> None:
        """*busy()*: whether a window would come at a bad moment.
        *redrawn(ti2, pages, line)*: show the new pages everywhere."""
        super().__init__(window)
        self._window, self._settings, self._print = window, settings, print_tab
        self._busy, self._redrawn = busy, redrawn
        self._session_began = time.time()
        self._shown: "tuple[Path, list[Path]] | None" = None
        self._look: "_Look | None" = None
        self._answers: dict = {}          # (paths, sizes, dates) -> (key, answer)
        self._to_ask: "tuple | None" = None
        self._asking = self._closed = False
        self._print_asked: "set[str]" = set()
        self._begin = QTimer(self)
        self._begin.setSingleShot(True)
        self._begin.setInterval(_WAIT_MS)
        self._begin.timeout.connect(self._start)
        self._poll = QTimer(self)
        self._poll.setInterval(_POLL_MS)
        self._poll.timeout.connect(self._tick)
        print_tab.pages_shown.connect(self._on_pages_shown)
        print_tab.may_print_pages = self.may_print

    # -- what is on screen ---------------------------------------------------
    def _on_pages_shown(self, pages, by_hand: bool) -> None:
        """Print Chart has got other pages (or none). Images a person picked
        there are only looked at when they are to be printed."""
        self._forget_the_chart_on_screen()
        if self._closed or by_hand or not pages:
            return
        ti2 = chart_of(pages)
        if ti2 is None:
            return
        self._shown = (ti2, self._pages_of(ti2))
        self._begin.start()

    def _forget_the_chart_on_screen(self) -> None:
        self._begin.stop()
        self._poll.stop()
        self._shown = self._to_ask = None
        if self._look is not None:
            self._look.stop()
            self._look = None

    @staticmethod
    def _pages_of(ti2: Path) -> "list[Path]":
        from workflow.chart_import import chart_page_tiffs
        return chart_page_tiffs(ti2)

    @staticmethod
    def _stamp(ti2: Path, pages: "list[Path]") -> "tuple | None":
        try:
            return tuple((str(p), p.stat().st_size, p.stat().st_mtime_ns)
                         for p in (ti2, *pages))
        except OSError:
            return None

    def _new(self, pages: "list[Path]") -> bool:
        """Pages written since the app was started: most likely just drawn, and
        many of them soon drawn again. Their answer is kept for the session
        only. (They are looked at all the same: a preset can hold a chart with
        its old pages, and loading it writes them anew.)"""
        try:
            return all(p.stat().st_mtime > self._session_began for p in pages)
        except OSError:
            return True

    def _known(self) -> dict:
        try:
            got = json.loads(self._settings.get(SETTING, "") or "{}")
            return got if isinstance(got, dict) else {}
        except (TypeError, ValueError):
            return {}

    def _remember(self, key: str, what: str) -> None:
        known = self._known()
        if known.get(key) == what:
            return
        known.pop(key, None)
        known[key] = what
        for old in list(known)[:-_REMEMBER]:
            known.pop(old)
        self._settings.set(SETTING, json.dumps(known))

    # -- looking -------------------------------------------------------------
    def _begin_look(self, ti2: Path, pages: "list[Path]") -> "_Look | None":
        from ui.ti2_loader import _bin_dir
        if not pages:
            return None
        bin_dir = _bin_dir(self._settings)
        return _Look(ti2, pages, Path(bin_dir) if bin_dir else None,
                     self._known())

    def _start(self) -> None:
        if self._closed or self._shown is None:
            return
        ti2, pages = self._shown
        got = self._answers.get(self._stamp(ti2, pages))
        if got is not None:
            self._heard(*got)
            return
        self._look = self._begin_look(ti2, pages)
        if self._look is not None:
            self._poll.start()

    def _tick(self) -> None:
        """While something is looked at, or a question waits for a quiet
        moment."""
        if self._closed:
            self._poll.stop()
            return
        if self._look is not None:
            if not self._look.done():
                return
            look, self._look = self._look, None
            got = self._take(look)
            self._heard(*got)
        if self._to_ask is None:
            self._poll.stop()
        elif not self._asking and self._quiet():
            self._ask()

    def _take(self, look: _Look) -> tuple:
        """The answer of a finished look, remembered."""
        got = (look.key, look.answer or judge.UNKNOWN)
        stamp = self._stamp(look.ti2, look.pages)
        if stamp is not None:
            self._answers[stamp] = got
        if look.answer == judge.FINE and not self._new(look.pages):
            self._remember(look.key, judge.FINE)
        return got

    def _heard(self, key: "str | None", answer: str) -> None:
        if answer != judge.WRONG or self._shown is None:
            return
        from workflow import measurement_messages as M
        self._print.set_wrong_pages_notice(
            M.M_OLD_PAGES_NOTICE.render()[1])
        if self._known().get(key) != LEFT:
            self._to_ask = (key, *self._shown)
            self._poll.start()

    # -- asking --------------------------------------------------------------
    def _quiet(self) -> bool:
        """No other window, no open list, and nothing at work."""
        if (QApplication.activeModalWidget() is not None
                or QApplication.activePopupWidget() is not None
                or not self._window.isVisible()
                or self._window.isMinimized()):
            return False
        if any(isinstance(w, QDialog) and w.isVisible()
               for w in QApplication.topLevelWidgets()):
            return False
        return not self._busy()

    def _say(self, message, buttons=(), by_itself: bool = False,
             **values) -> int:
        """Show *message* with *buttons* (what QMessageBox.addButton takes;
        none: OK). The first is Return's, the last Escape's and the close
        button's. Returns the number of the one pressed.

        *by_itself*: nobody pressed anything for this window, so it can open
        while somebody is typing. Then no button is the default and none has
        the keyboard: Return and Space do nothing. (Its first button is no
        AcceptRole: Qt makes the first of those the default on showing.)"""
        from ui.warning_sign import set_warning_icon
        from ui.widgets import (fit_message_box_buttons,
                                keep_message_box_inside_the_work_area)
        title, body = message.render(**values)
        box = QMessageBox(self._window)
        box.setWindowTitle(title)
        set_warning_icon(box)
        box.setText(title)
        box.setInformativeText(body)
        made = [box.addButton(*b) for b in
                buttons or [(QMessageBox.StandardButton.Ok,)]]
        if by_itself:
            from ui.dialogs.no_default_button import no_default_button
            no_default_button(box)
            box.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            box.setFocus()
        else:
            box.setDefaultButton(made[0])
        box.setEscapeButton(made[-1])
        keep_message_box_inside_the_work_area(box)
        fit_message_box_buttons(box)
        self._exec(box)
        pressed = box.clickedButton()
        box.deleteLater()
        return next((i for i, b in enumerate(made) if b is pressed),
                    len(made) - 1)

    @staticmethod
    def _exec(box: QMessageBox) -> None:
        box.exec()

    def _ask(self) -> None:
        from workflow import measurement_messages as M
        key, ti2, pages = self._to_ask
        self._to_ask = None
        self._poll.stop()
        measured = ("\n" + tr(M._OLD_PAGES_MEASURED)
                    if has_measurement(ti2) else "")
        self._asking = True
        try:
            pressed = self._say(
                M.M_OLD_PAGES_FOUND,
                [(tr("Draw the right pages"),
                  QMessageBox.ButtonRole.ActionRole),
                 (tr("Leave everything as it is"),
                  QMessageBox.ButtonRole.RejectRole)],
                by_itself=True, name=ti2.stem, measured=measured)
            if self._closed:
                return
            if pressed == 0:
                self._draw(key, ti2, pages)
            else:
                log.info("%s: the pages that do not match the chart file stay",
                         ti2.name)
                self._remember(key, LEFT)
        finally:
            self._asking = False

    # -- the right pages -----------------------------------------------------
    def _draw(self, key, ti2: Path, pages: "list[Path]") -> bool:
        from ui.ti2_loader import _bin_dir
        from workflow import measurement_messages as M
        from workflow.chart_import import draw_right_pages
        try:
            got, folder = draw_right_pages(ti2, pages, _bin_dir(self._settings))
        except OSError as exc:
            log.warning("%s: the right pages could not be put in place, so "
                        "everything is as it was: %s", ti2.name, exc)
            self._say(M.M_OLD_PAGES_NOT_PLACED, name=ti2.stem)
            return False
        if not got:
            self._remember(key, LEFT)     # asking again would change nothing
            self._say(M.M_OLD_PAGES_NOT_DRAWN, name=ti2.stem,
                      generate=tr("Generate Chart"))
            return False
        self._redrawn(ti2, got, tr(M._OLD_PAGES_DRAWN).format(
            name=ti2.stem, folder=f"old/{folder.name}"))
        return True

    # -- before printing -----------------------------------------------------
    def may_print(self, pages) -> bool:
        """Asked by both print buttons. False: nothing is printed now."""
        ti2 = chart_of(pages)
        if ti2 is None and self._shown is not None:
            ti2 = self._shown[0]          # its sheets, under another name
        if ti2 is None or self._closed:
            return True
        self._asking = True               # (one question at a time)
        try:
            own = self._pages_of(ti2)
            key, answer = self._answer_now(ti2, own)
            if answer != judge.WRONG or key in self._print_asked:
                return True
            return self._ask_before_printing(key, ti2, own)
        finally:
            self._asking = False

    def _ask_before_printing(self, key, ti2: Path, own: "list[Path]") -> bool:
        from workflow import measurement_messages as M
        self._to_ask = None               # this is the question now, and no
        #                                   second one follows its answer
        pressed = self._say(
            M.M_OLD_PAGES_PRINT,
            [(tr("Draw the right pages"), QMessageBox.ButtonRole.AcceptRole),
             (tr("Print these pages anyway"),
              QMessageBox.ButtonRole.DestructiveRole),
             (QMessageBox.StandardButton.Cancel,)],
            name=ti2.stem)
        if pressed == 1:
            log.warning("%s: printed although the pages do not match the "
                        "chart file", ti2.name)
            self._print_asked.add(key)
            self._remember(key, LEFT)
            return True
        if pressed == 0:
            self._draw(key, ti2, own)
        return False

    def _answer_now(self, ti2: Path, pages: "list[Path]") -> tuple:
        """The answer for a chart about to be printed, waited for if need be
        (a second or two at most, and only before it is known)."""
        on_screen = self._shown == (ti2, pages)
        if on_screen:
            self._begin.stop()            # the answer is wanted now
        got = self._answers.get(self._stamp(ti2, pages))
        if got is not None:
            if on_screen:
                self._heard(*got)
            return got
        if self._look is None or not on_screen:
            look = self._begin_look(ti2, pages)
        else:
            look = self._look
        if look is None:
            return None, judge.FINE
        end = time.monotonic() + _PRINT_WAIT_S
        QApplication.setOverrideCursor(Qt.CursorShape.BusyCursor)
        try:
            while not look.done() and time.monotonic() < end:
                QApplication.processEvents(
                    QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents, 30)
                look.join(0.02)
        finally:
            QApplication.restoreOverrideCursor()
        if not look.done():
            if look is not self._look:
                look.stop()               # (the other one goes on: `_tick`)
            return None, judge.UNKNOWN
        if look is self._look:
            self._look = None             # taken here, so not again by `_tick`
        got = self._take(look)
        if on_screen:
            self._heard(*got)
        return got

    # -- the end -------------------------------------------------------------
    def shutdown(self) -> None:
        """The app is closing: end what runs, ask nothing any more."""
        self._closed = True
        look = self._look
        self._forget_the_chart_on_screen()
        if look is not None:
            look.stop(2.0)
