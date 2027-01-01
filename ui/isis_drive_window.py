# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""START on an i1iSis chart with "Measure with the i1iSis from ChromIQ" on
(Beta sub-option, a first try): the drive runs in a worker thread, the
Measure tab keeps its own layout (log, Stop), and the person meets the
i1iSis only through pop-ups where they must act: lay the sheet in, a model
ChromIQ has not driven before, a device it does not know, the device not
found, a fault, a stop. Basti, 2026-12-04: no guided step-by-step mode and
no first-sitting confirmation; it goes in right away in the regular
interface.

The pop-ups are the table's kind (`ui.i1io_table_window`): an
:class:`AcceptDefaultButtonBox` whose filled answer Return and Enter press,
once per press (:class:`AnswerKeyOnce`).

Nothing of this module is imported while the sub-option is off.
"""
from __future__ import annotations

import logging
import math
import threading
from dataclasses import dataclass, field

from PyQt6.QtCore import QObject, Qt, pyqtSignal
from PyQt6.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QLabel,
                             QPushButton, QVBoxLayout)

from core.i18n import tr
from ui.i1io_table_window import AcceptDefaultButtonBox, AnswerKeyOnce

log = logging.getLogger("chromiq.isis_drive")

#: how the worker opens the i1iSis: ``opener(allow_unknown_model) ->
#: Transport``, raising ``transport.NotFound``. Tests and the on-screen
#: proof put the simulator here; ChromIQ itself never changes it.
OPENER = None

#: the minutes a page of 36 rows took in the recording (R2: 189 s), for the
#: "about N minutes" of the sheet question
_S_PER_ROW = 189.0 / 36.0

#: the answers of the questions the job asks (`workflow.isis.drive.job`)
WIDTH_NARROW_MM = 230.0
WIDTH_WIDE_MM = 330.0


def _opener():
    if OPENER is not None:
        return OPENER
    from workflow.isis.drive.transport import open_isis
    return lambda allow_unknown_model=False: open_isis(
        allow_unknown_model=allow_unknown_model)


@dataclass
class DriveEnding:
    """What the worker hands back: the job's result, or why nothing ran."""
    kind: str                     # "done", "stopped", "cancelled", a fault,
    #                               "not_found", "declined_device"
    detail: str = ""
    measured: int = 0
    expected: int = 0
    ti3: "object | None" = None
    raw: "object | None" = None
    first_try_model: bool = False
    extra: dict = field(default_factory=dict)
    #: a sheet was inside when it ended; the safe ending ran to its end;
    #: the i1iSis had been set moving
    sheet_was_inside: bool = False
    ending_ok: bool = True
    moved: bool = False
    #: several pages: the pages (1-based) kept for a later START, of *pages*
    pages_kept: list = field(default_factory=list)
    pages: int = 1


class IsisPopup(AnswerKeyOnce, QDialog):
    """One question: a title, the text, and its answers. *answers* is a list
    of ``(label, value, primary)``; the filled (primary) answer is the one
    Return and Enter press. Esc gives *esc_value*."""

    def __init__(self, parent, title: str, body: str, answers, *,
                 esc_value=None, accent: str = "#56d6a5"):
        super().__init__(parent)
        self.setObjectName("isis_popup")
        self.setWindowTitle(title)
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.setMinimumWidth(560)
        self.value = esc_value
        self._esc_value = esc_value
        lay = QVBoxLayout(self)
        lay.setSpacing(16)
        lay.setContentsMargins(24, 20, 24, 20)
        text = QLabel(body, self)
        text.setObjectName("isis_popup_text")
        text.setWordWrap(True)
        text.setTextFormat(Qt.TextFormat.PlainText)
        lay.addWidget(text)
        box = AcceptDefaultButtonBox(self)
        self.buttons = {}
        R = QDialogButtonBox.ButtonRole
        for label, value, primary in answers:
            b = QPushButton(label, self)
            if primary:
                b.setObjectName("primary")
            box.addButton(b, R.AcceptRole if primary else R.RejectRole)
            b.clicked.connect(lambda _c=False, v=value: self._answer(v))
            self.buttons[value] = b
        lay.addWidget(box)
        self.box = box
        try:
            from ui.widgets import tint_dialog_primary
            tint_dialog_primary(self, accent)
        except Exception:      # noqa: BLE001 - the look never blocks a question
            pass
        self.watch_answer_key()

    def _answer(self, value) -> None:
        self.value = value
        self.done(QDialog.DialogCode.Accepted)

    def reject(self) -> None:      # Esc and the close box
        self.value = self._esc_value
        super().reject()

    def done(self, r) -> None:     # review S5: the app filter goes with it
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)
        super().done(r)


def _ask_popup(dlg: IsisPopup):
    """Show *dlg*, take its answer, and delete it (review S5)."""
    try:
        dlg.exec()
        return dlg.value
    finally:
        dlg.deleteLater()


class IsisDrive(QObject):
    """One START: the worker thread, the stop, the questions."""

    #: a line for the Measure tab's log (the commands go to the app log only)
    said = pyqtSignal(str)
    #: the worker needs an answer: (kind, details); answered by :meth:`answer`
    asked = pyqtSignal(str, dict)
    #: the session is over (a :class:`DriveEnding`)
    ended = pyqtSignal(object)
    #: the row being read, for the chart preview (the job's ``progress``
    #: events: row_start / row_end)
    progress = pyqtSignal(dict)

    def __init__(self, chart_ti2, side: dict, out_ti3, cache_dir, parent=None,
                 pages: "list[int] | None" = None, raw_dir=None):
        super().__init__(parent)
        #: where the raw scans are kept (`isis_scans_dir` beside the chart)
        self.raw_dir = raw_dir
        #: the pages to read (0-based), None: every page
        self.pages = pages
        self.chart = chart_ti2
        self.side = side
        self.out_ti3 = out_ti3
        self.cache_dir = cache_dir
        self.stop = threading.Event()
        self._answer = None
        self._answered = threading.Event()
        self._thread: "threading.Thread | None" = None
        self.ending: "DriveEnding | None" = None

    # ---- the GUI side ---------------------------------------------------------
    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="isis-drive",
                                        daemon=True)
        self._thread.start()

    def request_stop(self) -> None:
        self.stop.set()

    def answer(self, value) -> None:
        self._answer = value
        self._answered.set()

    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def wait(self, timeout_s: float) -> bool:
        t = self._thread
        if t is not None:
            t.join(timeout_s)
        return not self.running()

    # ---- the worker -------------------------------------------------------------
    def _ask(self, kind: str, **kw):
        self._answered.clear()
        self.asked.emit(kind, dict(kw))
        self._answered.wait()
        return self._answer

    def _log(self, text: str) -> None:
        log.info("%s", text)
        # the commands and answers go to the app log only; the tab's log says
        # what happens
        if not (text.startswith("i1iSis: > ") or text.startswith("i1iSis: < ")):
            self.said.emit(text)

    def _run(self) -> None:
        ending = DriveEnding("other")
        t = None
        try:
            t = self._open()
            if isinstance(t, DriveEnding):
                ending = t
                return
            from workflow.isis.drive.job import ChartJob
            from workflow.isis.drive.transport import usb_summary
            self._log(f"i1iSis: opened ({usb_summary(t)})")
            job = ChartJob(t, self.chart, self.side, log=self._log,
                           ask=self._ask, stop=self.stop,
                           cache_dir=self.cache_dir, out_ti3=self.out_ti3,
                           pages=self.pages, raw_dir=self.raw_dir,
                           progress=lambda ev: self.progress.emit(dict(ev)))
            res = job.run()
            ending = DriveEnding(res.kind, res.detail, res.measured,
                                 res.expected, res.ti3, res.raw,
                                 res.first_try_model,
                                 sheet_was_inside=res.sheet_was_inside,
                                 ending_ok=res.ending_ok, moved=res.moved,
                                 pages_kept=list(res.pages_kept),
                                 pages=res.pages,
                                 extra={"page": res.page_at_end,
                                        "step": res.step_at_end,
                                        "row": res.row_at_end})
        except Exception as exc:      # noqa: BLE001 - said, never a crash
            log.exception("i1iSis drive: unexpected error")
            ending = DriveEnding("other", f"{type(exc).__name__}: {exc}")
        finally:
            if t is not None and not isinstance(t, DriveEnding):
                try:
                    t.close()
                except Exception:      # noqa: BLE001
                    log.debug("i1iSis: close failed", exc_info=True)
            self.ending = ending
            self.ended.emit(ending)

    def _open(self):
        from workflow.isis.drive.transport import NotFound
        opener = _opener()
        try:
            return opener(allow_unknown_model=False)
        except NotFound as exc:
            for line in getattr(exc, "seen", None) or []:
                self._log(f"i1iSis: X-Rite device on USB: {line}")
            if exc.problem != "maybe-other-model":
                self._log(f"i1iSis: not opened ({exc.problem}"
                          f"{': ' + exc.detail if exc.detail else ''})")
                return DriveEnding("not_found", exc.problem,
                                   extra={"ids": exc.detail})
            if not self._ask("other_device", usb_id=str(exc.detail)):
                self._log(f"i1iSis: the unknown X-Rite device {exc.detail}"
                          " was left alone (the person said it is not an "
                          "i1iSis)")
                return DriveEnding("declined_device", exc.detail)
            self._log(f"i1iSis: trying the unknown X-Rite device "
                      f"{exc.detail} as an i1iSis (the person said so), "
                      "with the closest profile, a first try")
            try:
                return opener(allow_unknown_model=True)
            except NotFound as exc2:
                self._log(f"i1iSis: not opened ({exc2.problem})")
                return DriveEnding("not_found", exc2.problem,
                                   extra={"ids": exc2.detail})


def minutes_for(side: dict) -> int:
    """About how many minutes a page of *side* takes (for the sheet question)."""
    rows = int(side.get("rows") or 36)
    return max(1, int(math.ceil(rows * _S_PER_ROW / 60.0 + 0.5)))


def question(parent, kind: str, kw: dict, side: dict, accent: str):
    """The pop-up for the job's question *kind*; returns the answer."""
    from workflow import measurement_messages as M
    if kind == "insert":
        pages = int(kw.get("pages") or 1)
        title, body = M.M_ISIS_DRIVE_INSERT.render(
            page=int(kw.get("page") or 1), pages=pages,
            takes=M.isis_drive_takes(minutes_for(side)))
        dlg = IsisPopup(parent, title, body,
                        [(tr("Cancel"), False, False),
                         (tr("Continue"), True, True)],
                        esc_value=False, accent=accent)
    elif kind == "model_width":
        title, body = M.M_ISIS_DRIVE_MODEL_WIDTH.render(
            usb_id=str(kw.get("usb_id", "?")),
            firmware=str(kw.get("firmware", "?")))
        dlg = IsisPopup(parent, title, body,
                        [(tr("Up to 330 mm wide"), WIDTH_WIDE_MM, False),
                         (tr("Up to 230 mm wide"), WIDTH_NARROW_MM, True)],
                        esc_value=WIDTH_NARROW_MM, accent=accent)
    elif kind == "other_device":
        title, body = M.M_ISIS_DRIVE_OTHER_DEVICE.render(
            usb_id=str(kw.get("usb_id", "?")))
        dlg = IsisPopup(parent, title, body,
                        [(tr("Cancel"), False, False),
                         (tr("It is an i1iSis"), True, True)],
                        esc_value=False, accent=accent)
    else:      # a question this version does not know: the safe answer
        log.warning("i1iSis: unknown question %r answered with no", kind)
        return False
    return _ask_popup(dlg)


#: the answers of :func:`resume_question`
RESUME_MISSING, RESUME_ALL = "missing", "all"


def resume_question(parent, kept: "list[int]", pages: int, accent: str):
    """START on a chart of several pages, some of them read and kept by an
    earlier START: read only the missing pages (RESUME_MISSING, the filled
    answer), the whole chart again (RESUME_ALL), or nothing (None)."""
    from workflow import measurement_messages as M
    missing = [p for p in range(1, pages + 1) if p not in kept]
    title, body = M.M_ISIS_DRIVE_RESUME.render(
        done=M.isis_drive_pages(kept), missing=M.isis_drive_pages(missing),
        kept=len(kept))
    return _ask_popup(IsisPopup(
        parent, title, body,
        [(tr("Cancel"), None, False),
         (tr("Read the whole chart again"), RESUME_ALL, False),
         (tr("Read the missing pages"), RESUME_MISSING, True)],
        esc_value=None, accent=accent))


def not_found_detail(problem: str, platform: str, ids: str = "") -> str:
    """{detail} of M-ISIS-DRIVE-NOT-FOUND, by ``NotFound.problem``."""
    if problem == "other-shape":
        return tr("an X-Rite device was found ({ids}), but ChromIQ cannot "
                  "talk to it the way it talks to the i1iSis XL. Please send "
                  "the app log: it lists the device, so that it can be "
                  "added").format(ids=ids or "?")
    why = {
        "none": tr("no i1iSis was found"),
        "several": tr("more than one i1iSis is connected: please connect only one"),
        "no-usb": tr("ChromIQ's USB library could not be loaded"),
        "find": tr("the list of USB devices could not be read"),
        "claim": tr("the i1iSis was found but could not be opened"),
    }.get(problem) or tr("the i1iSis could not be opened")
    if platform == "win32" and problem == "no-usb" \
            and ids == "libusb0-does-not-load-arm64":
        # the x64 build on a Windows for ARM computer (the i1iO table's rule)
        return tr("this copy of ChromIQ is the version for Intel and AMD "
                  "processors (x64), and on this Windows for ARM computer it "
                  "cannot reach the i1iSis. Use the ARM64 version of ChromIQ, "
                  "the download named ChromIQ-Windows-arm64")
    if platform == "win32" and problem in ("none", "claim", "find", "no-usb"):
        # 2026-12-05: ChromIQ installs the driver for the i1iSis, as for the
        # i1iO table, in the Instrument drivers window
        why = tr("{why}. On Windows the i1iSis needs the libusb-win32 driver: "
                 "if it is connected and switched on, \u201c{opener}\u201d in "
                 "Preferences lists it and can install that driver (a model "
                 "ChromIQ does not know yet is listed as an X-Rite device, "
                 "possibly an i1iSis, and you confirm it is yours first)"
                 ).format(why=why, opener=tr("Instrument drivers\u2026"))
    return why


#: the answer of the driver offer that opens the Instrument drivers window
INSTALL_DRIVER = "install_driver"


def driver_offer(parent, problem: str, accent: str, ids: str = ""):
    """Windows, 2026-12-05: START found a known i1iSis without libusb-win32
    ("driver-missing") or the driver's libusb0.dll missing ("driver-file").
    Offers the Instrument drivers window as the i1iO table's START does
    (`ui.i1io_table_window._show_driver_offer`): "Not now" installs nothing,
    the install answer returns INSTALL_DRIVER and the Measure tab opens that
    window, where nothing is installed until the person presses the i1iSis's
    own button and allows Windows' permission prompt. Nothing was sent."""
    from workflow import measurement_messages as M
    fill = {}
    if problem == "driver-file":
        msg = M.M_ISIS_DRIVE_DRIVER_FILE
        install = tr("Install the driver for the i1iSis again")
        button = tr("Reinstall Driver for the i1iSis")
    elif problem == "driver-missing-unknown":
        # review of 4.3.93, M2: an X-Rite device ChromIQ does not know, without the driver
        msg = M.M_ISIS_DRIVE_DRIVER_UNKNOWN
        install = tr("Open the Instrument drivers window")
        button = tr("Install Driver for the i1iSis")
        fill["ids"] = ids or "?"
    else:
        msg = M.M_ISIS_DRIVE_DRIVER
        install = tr("Install the driver for the i1iSis now")
        button = tr("Install Driver for the i1iSis")
    title, body = msg.render(install=install, window=tr("Instrument drivers"),
                             button=button, **fill)
    return _ask_popup(IsisPopup(
        parent, title, body,
        [(tr("Not now"), None, False), (install, INSTALL_DRIVER, True)],
        esc_value=None, accent=accent))


def what_of(kind: str) -> str:
    """{what} of M-ISIS-DRIVE-ENDED, by the step's fault."""
    return {
        "timeout": tr("The i1iSis did not answer in time."),
        "answer": tr("The i1iSis answered in a way ChromIQ does not know yet."),
        "position": tr("The i1iSis did not arrive where ChromIQ sent it. The "
                       "sheet may be stuck or laid in crooked."),
        "white": tr("The i1iSis's lamp reading is outside what ChromIQ has "
                    "seen before."),
        "bar": tr("ChromIQ could not find this chart on the sheet. Check that "
                  "it is the chart loaded in ChromIQ, laid in straight, bar "
                  "end first."),
        "link": tr("The USB connection to the i1iSis was lost."),
        "forbidden": tr("ChromIQ stopped before a movement it does not allow."),
        "incomplete": tr("Not every patch of the chart could be read."),
        "save": tr("Every patch was read, but the measurement could not be "
                   "written to disk."),
    }.get(kind) or tr("Something unexpected happened, so ChromIQ ended the "
                      "measurement.")


def ending_window(parent, ending: DriveEnding, accent: str):
    """The pop-up for an ending that is not a complete chart (a complete one
    ends in the Measure tab's own completion window). Every text says what
    really happened: whether a sheet was inside, whether the ending was
    answered, what is kept. Cancelled at the first sheet question and a
    device left alone need none: the person chose it, and nothing is kept."""
    import sys
    from workflow import measurement_messages as M
    if ending.kind in ("done", "cancelled", "declined_device"):
        return None
    if ending.kind == "not_found" and ending.detail in ("driver-missing",
                                                        "driver-file",
                                                        "driver-missing-unknown"):
        # Windows only (`transport.open_isis`); returns INSTALL_DRIVER or None
        return driver_offer(parent, ending.detail, accent,
                            ids=str((ending.extra or {}).get("ids") or ""))
    sheet = M.isis_drive_sheet(ending.moved, ending.sheet_was_inside,
                               ending.ending_ok)
    if ending.kind == "not_found":
        title, body = M.M_ISIS_DRIVE_NOT_FOUND.render(
            detail=not_found_detail(ending.detail, sys.platform,
                                    str(ending.extra.get("ids") or "")))
    elif ending.kind == "cancelled_later":
        title, body = M.M_ISIS_DRIVE_PAGES_KEPT.render(
            page=int(ending.extra.get("page") or
                     (max(ending.pages_kept or [0]) + 1)),
            kept=M.isis_drive_kept(ending.pages_kept, ending.pages)
            if ending.pages_kept else M.isis_drive_saved(
                [], ending.pages, stopped=False))
    elif ending.kind == "stopped":
        saved = M.isis_drive_saved(ending.pages_kept, ending.pages,
                                   stopped=True)
        if ending.sheet_was_inside:
            msg = M.M_ISIS_DRIVE_STOPPED
        elif ending.measured or ending.pages_kept:
            msg = M.M_ISIS_DRIVE_STOPPED_BETWEEN
        else:
            title, body = M.M_ISIS_DRIVE_STOPPED_EARLY.render(sheet=sheet)
            msg = None
        if msg is M.M_ISIS_DRIVE_STOPPED_BETWEEN:
            sheet = M.isis_drive_sheet(ending.moved, False, ending.ending_ok,
                                       between=True)
        if msg is not None:
            title, body = msg.render(sheet=sheet, n=ending.measured,
                                     total=ending.expected, saved=saved)
    else:
        title, body = M.M_ISIS_DRIVE_ENDED.render(
            what=what_of(ending.kind), sheet=sheet,
            saved=M.isis_drive_saved(ending.pages_kept, ending.pages,
                                     stopped=False))
    _ask_popup(IsisPopup(parent, title, body, [(tr("OK"), True, True)],
                         esc_value=True, accent=accent))
    return None
