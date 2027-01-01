"""Answering the helper's spot prompts with readings from a CR30 (#159).

Under ``-xx`` ``chromiq-chartread`` opens no instrument. It offers one patch at
a time as ``{"event":"spot_ready","loc":"A1",…}`` and waits for
``{"cmd":"value","xyz":"X Y Z"}`` on its stdin. **This module is the only place
that answers**, and the whole point of it is the protocol discipline, not the
device access — obtaining the reading is injected, so every rule below is
provable without a CR30 attached.

Three measured hazards it exists to prevent
-------------------------------------------

**Never send a value before its prompt.** A value written ahead of the
``spot_ready`` it answers is not queued and not refused — it is simply consumed
by the wrong prompt or lost. A lost patch is invisible; a mis-paired one is a
wrong colour in the ``.ti3`` that nothing downstream can detect. So a reading is
requested only in response to a prompt, and sent only while that prompt is still
the outstanding one.

**The same patch can be offered more than once.** ``{"cmd":"ok"}`` and
``{"cmd":"retry"}`` are not recognised by the external-value parser and simply
loop the prompt, each producing a **duplicate ``spot_ready`` for the same
``loc``** — and ``MeasureManager.send_post_retry_key`` sends ``ok`` from the
existing failure-recovery UI, so this is reached by real users, not only in
theory. A backend that counts events therefore sends three values for one patch
and loses two of them. **The latch is keyed on ``loc`` and on transitions, never
on the event count.**

**A jump must not be answered with the old patch's reading.** The Measure tab
advertises "click any patch in the preview to jump straight to it", which sends
``{"cmd":"goto"}``. While a jump is outstanding, any reading that arrives
belongs to the patch the user is leaving, so it is **dropped with a log line**
and the operator simply reads the patch again — a dropped reading costs one
button press, a mis-paired one costs a wrong profile.

And afterwards, the pairing is **verified**: ``patch_read`` carries its own
``loc``, so if the helper recorded a value against a patch other than the one
that was answered, the read is stopped and said out loud rather than continuing
into a chart nobody can trust.

Threading
---------
Obtaining a CR30 reading waits on a human pressing the instrument's own button,
so it **must not run on the Qt main thread**. Each reading is taken on a worker
thread; the worker and its ``QThread`` are kept referenced until the thread has
finished, or Qt collects a running thread and the process dies.
"""
from __future__ import annotations

import logging

from PyQt6.QtCore import QObject, QThread, pyqtSignal, pyqtSlot

log = logging.getLogger(__name__)


def _device_tag(value) -> str:
    """A unit id for the app log, as its short hash (4.3.50)."""
    from core.log_privacy import device_tag
    return device_tag(value)

#: How a dropped or refused reading is reported, so the strings live in one
#: place and the tab can show whichever it wants to.
DROPPED_NAVIGATING = "navigating"
DROPPED_NO_PROMPT = "no_prompt"
DROPPED_STALE_LOC = "stale_loc"

#: Read threads that have been started but may not have finished yet.
#:
#: NOT PARENTED TO THE BRIDGE, AND THAT IS THE WHOLE POINT — the same decision
#: `workflow/cr30_spot_manager.py` records for its own read loop, in the same
#: words, for the same reason. A QThread parented to the bridge is destroyed
#: WITH it, and a QThread destroyed while it is still running calls `qFatal()`,
#: which takes the process down: SIGABRT here, exit `0xC0000409` on Windows —
#: a fail-fast that bypasses SEH, so faulthandler never runs and pytest-xdist
#: reports only `[gw0] node down: Not properly terminated`, with no traceback
#: anywhere.
#:
#: `self._threads` alone could not prevent it. The bridge, its `_threads` list,
#: the thread and the `finished` lambda that closes back onto the bridge form a
#: REFERENCE CYCLE, so the whole of it is freed by the CYCLIC collector — at
#: some arbitrary later moment, and a still-running thread inside it is
#: destroyed there. Holding the last reference HERE, outside the bridge, makes
#: the thread reachable from a module global, so nothing in that cycle can be
#: collected until the thread has reported itself finished.
_LIVE: "list[tuple]" = []


def _no_device_help(usb_err: object, ble_err: object) -> str:
    """Why neither transport worked, in words the user can act on.

    Both failures are reported: a single "no instrument" hides the fact that one
    transport got much further than the other. The platform-specific hints are
    the ones people actually hit, and none of them is guessable from the raw
    exception:

    * **Linux** — a serial port belongs to the ``dialout`` group, so a user who
      is not in it gets a bare permission error from a device that is plugged in
      and working.
    * **Windows** — the CH34x bridge needs its driver; Windows chooses it from
      Windows Update and a machine that has never seen one offline may not have
      it.
    * **macOS** — nothing to install for USB (Apple ships AppleUSBCHCOM), and
      Bluetooth needs the system's permission, which a packaged app asks for the
      first time it scans.

    And on every platform: the CR30 stops advertising while a phone app holds
    it, which looks exactly like a device that is not there.
    """
    import sys
    from core.i18n import tr
    lines = [tr("ChromIQ could not open your CR30."),
             "",
             tr("  Over USB:       {err}").format(err=usb_err),
             tr("  Over Bluetooth: {err}").format(err=ble_err),
             "",
             tr("Things worth checking:"),
             # FIRST, because it is the one that has actually worked. The
             # instrument went silent over USB while still advertising over
             # Bluetooth, and no amount of replugging or reconnecting helped;
             # switching it off and on again did (2026-08-28).
             tr("  \u2022 Switch the instrument off and on again. A CR30 can "
                "stop answering while still looking connected, and a power "
                "cycle is the only thing that clears it."),
             tr("  \u2022 Is the instrument switched on and, for USB, plugged "
                "in?"),
             tr("  \u2022 Is the phone app connected to it? A CR30 stops being "
                "visible over Bluetooth while another device holds it \u2014 "
                "disconnect there and try again.")]
    if sys.platform.startswith("linux"):
        lines += [tr("  \u2022 On Linux a serial port belongs to the "
                     "\u201cdialout\u201d group. If the instrument is plugged "
                     "in but ChromIQ is refused, add yourself with "
                     "\u201csudo usermod -aG dialout $USER\u201d and log out "
                     "and back in."),
                  tr("  \u2022 Bluetooth needs BlueZ running "
                     "(\u201csystemctl status bluetooth\u201d).")]
    elif sys.platform == "win32":
        lines += [tr("  \u2022 On Windows the CR30 needs its USB-serial "
                     "driver. Windows usually fetches it automatically the "
                     "first time the instrument is plugged in; on a machine "
                     "with no internet you may have to install the CH34x "
                     "driver yourself."),
                  tr("  \u2022 Check Device Manager \u2192 Ports (COM & LPT) "
                     "for the instrument.")]
    else:
        lines += [tr("  \u2022 On macOS there is nothing to install for USB "
                     "\u2014 the driver ships with the system."),
                  tr("  \u2022 The first time ChromIQ uses Bluetooth, macOS "
                     "asks for permission. If you declined it, turn it back on "
                     "in System Settings \u2192 Privacy & Security \u2192 "
                     "Bluetooth.")]
    return "\n".join(lines)


class _ReadWorker(QObject):
    """One reading, taken off the main thread."""

    done = pyqtSignal(str, object)        # loc, (X, Y, Z)
    #: loc, message, exception class name. The NAME matters: a refused reading
    #: and a vanished instrument need opposite answers ("press the button
    #: again" versus "the instrument is not there"), and a signal carrying only
    #: str(e) flattens them into one sentence. Deciding between them by
    #: matching on that sentence is the trap this argument exists to avoid.
    failed = pyqtSignal(str, str, str)

    def __init__(self, loc: str, reader, generation=None) -> None:
        super().__init__()
        self._loc, self._reader = loc, reader
        # Captured when the read is ARMED, not when it starts running. A second
        # click while this thread is still queued would otherwise read the
        # generation AFTER the bump and survive it — the same zombie, now
        # hidden behind a three-minute wait.
        self._generation = generation

    @pyqtSlot()
    def run(self) -> None:
        # Home before the thread ends (core/worker_home.py, the 4.3.91 gate
        # hang): `_reap` deletes this worker, and it must die on the GUI
        # thread. After the last signal, so nothing the instrument sees moves.
        from core.worker_home import go_home
        try:
            self._run()
        finally:
            go_home(self)

    def _run(self) -> None:
        try:
            xyz = (self._reader(self._generation)
                   if self._generation is not None else self._reader())
        except Exception as e:            # noqa: BLE001 — a device error is news
            # WAS THIS READ ABANDONED, or did it actually fail? The difference
            # decides whether the user hears anything at all. Answered from the
            # token, never from the message text — deciding by matching on a
            # sentence is exactly the "adjacent in the log is not causal" trap.
            kind = type(e).__name__
            if (self._generation is not None
                    and self._generation != getattr(self._reader,
                                                    "_generation", None)):
                kind = "ReadAbandoned"
            self.failed.emit(self._loc, str(e) or e.__class__.__name__, kind)
            return
        try:
            x, y, z = (float(v) for v in xyz)
        except (TypeError, ValueError) as e:
            self.failed.emit(self._loc, f"unusable reading {xyz!r}: {e}",
                             type(e).__name__)
            return
        self.done.emit(self._loc, (x, y, z))


class Cr30MeasureBridge(QObject):
    """Drive one ``-xx`` spot session from a CR30.

    *send* is called with the command dict to write to the helper — in the app
    that is ``MeasureManager.send_command``. *reader* is called on a worker
    thread and must return ``(X, Y, Z)`` or raise.
    """

    #: A reading was refused rather than sent: (loc, one of DROPPED_*).
    reading_dropped = pyqtSignal(str, str)
    #: An already-measured patch was armed again because the user navigated to
    #: it deliberately: (loc). They must be told, or the re-arm looks exactly
    #: like the dead session it replaces.
    patch_rearmed = pyqtSignal(str)
    #: Readings the instrument took while no patch was armed, and which were
    #: therefore discarded: (count). To the operator these are presses that did
    #: nothing, so they cannot be left to a debug log.
    readings_discarded = pyqtSignal(int)
    #: The device could not be read, but the session is alive and the patch
    #: has been RE-ARMED: (loc, message). Pressing the button again works.
    read_failed = pyqtSignal(str, str)
    #: The instrument is gone — unplugged, switched off, or the Bluetooth link
    #: dropped: (loc, message). Nothing has been re-armed; pressing the button
    #: cannot help, and telling the user to press it is the wrong advice.
    device_lost = pyqtSignal(str, str)
    #: A magnet was at the aperture, so the instrument has ALREADY recalibrated
    #: itself against whatever it was sitting on: (loc, message). Nothing is
    #: re-armed and nothing more may be measured until the white reference is
    #: retaken — every later reading would be wrong by an unknown factor, and
    #: invisibly so.
    magnet_gated = pyqtSignal(str, str)
    #: A read failed and could not be re-armed because it kept failing:
    #: (loc, message). The session is stalled and the user must be told.
    read_gave_up = pyqtSignal(str, str)
    #: The helper recorded a value against a patch we did not answer:
    #: (answered_loc, reported_loc). The read must stop.
    mispaired = pyqtSignal(str, str)

    def __init__(self, send, reader, parent: "QObject | None" = None) -> None:
        super().__init__(parent)
        self._send, self._reader = send, reader
        # Let the reader tell us about presses that landed on nothing, so they
        # can reach the screen instead of a debug log.
        if hasattr(reader, "on_dropped"):
            reader.on_dropped = self.readings_discarded.emit
        #: Failed reads per patch, so a permanently broken device stops rather
        #: than spinning. Per-PATCH, not per-session: a session where five
        #: different patches each needed one retry is a session going fine.
        self._retries: dict[str, int] = {}
        #: The prompt currently outstanding, or None. Set from `on_patch_ready`,
        #: cleared when its value goes out.
        self._awaiting_loc: "str | None" = None
        #: The patch a reading is being taken for, so a second prompt for the
        #: same loc (an `ok`/`retry` echo) does not start a second read. A
        #: PROPERTY (below): assigning it also arms or disarms the reader, so
        #: "a press belongs to this patch" and "this patch is being read"
        #: cannot drift apart. They did, and Space in the gap was refused with
        #: the wrong explanation on screen.
        self._reading_loc: "str | None" = None
        #: The last loc we sent a value for, so `patch_read` can be checked.
        self._answered_loc: "str | None" = None
        #: A jump is outstanding; every reading until the new prompt arrives
        #: belongs to the patch being left.
        self._nav_target: "str | None" = None
        self._stopped = False
        self._threads: list = []          # kept referenced until finished

    # -- state, for the tab and for tests ------------------------------
    #: THE ARM AND THE PATCH ARE ONE FACT, SO THEY ARE ONE ASSIGNMENT.
    #:
    #: `_reading_loc` is set in `_start_read` before the worker thread is even
    #: started, and cleared on every way a read can end -- which is exactly
    #: when a press does and does not belong to that patch. Telling the reader
    #: separately would mean six call sites that have to agree, and the tab's
    #: keyboard filter already asks `armed_for` (this same field) before it
    #: will accept Space at all. Routing the assignment through here makes the
    #: two impossible to contradict.
    @property
    def _reading_loc(self) -> "str | None":
        return self.__reading_loc

    @_reading_loc.setter
    def _reading_loc(self, loc: "str | None") -> None:
        self.__reading_loc = loc
        reader = getattr(self, "_reader", None)
        try:
            if loc is None:
                disarm = getattr(reader, "disarm_trigger", None)
                if callable(disarm):
                    disarm()
            else:
                arm = getattr(reader, "arm_trigger", None)
                if callable(arm):
                    arm(loc)
        except Exception:          # noqa: BLE001 — never break a read over it
            log.debug("CR30: could not tell the reader what is armed",
                      exc_info=True)

    @property
    def awaiting_loc(self) -> "str | None":
        return self._awaiting_loc

    @property
    def navigating(self) -> bool:
        return self._nav_target is not None

    # -- the helper's side ---------------------------------------------
    def on_patch_ready(self, ev: dict) -> None:
        """A ``spot_ready``: this patch is now the one the helper is waiting on.

        Keyed on ``loc``, never on arrival count — the same patch is re-offered
        after an inert command, and after every value.
        """
        if self._stopped:
            return
        loc = str(ev.get("loc") or "")
        if not loc:
            return
        # Did the user ASK for this patch? A jump we sent lands as the very
        # next prompt for its target, so this is the one place that knows.
        asked_for = (self._nav_target is not None and loc == self._nav_target)
        # GUIDED REFINEMENT CHOSE IT, which is the user asking too (issue 220,
        # jiatao99): the guide takes the reader patch by patch to the patches
        # Check & Refine found above the limit, every one of them measured.
        # Its jumps reach `note_goto` like a click; this covers the patch the
        # reader opens on, where the guide sends no jump. Without it nothing
        # was armed, so the preview highlighted nothing while the log said
        # "please read it now".
        if ev.get("guided") and self._nav_target in (None, loc):
            asked_for = True
        if self._nav_target is not None:
            if loc != self._nav_target:
                # Still the patch we are leaving: the jump has not landed yet.
                return
            self._nav_target = None       # the jump landed; normal service
        self._awaiting_loc = loc
        # Nothing left unread. Do NOT ask for the next unread patch here —
        # there is none, and the helper would answer with this same patch for
        # ever. The tab says so instead.
        if ev.get("all_done") and not asked_for:
            # Nothing left unread, and the user did not ask for this patch:
            # there is nothing to arm. But once a chart is COMPLETE the helper
            # sets all_done on every prompt, so returning here unconditionally
            # made the re-read below unreachable for exactly the person who
            # needs it most — a finished chart with one patch that took the
            # wrong colour, and no way left to correct it.
            return
        if ev.get("read") and not asked_for:
            # ALREADY RECORDED, AND ARRIVED AT RATHER THAN CHOSEN.
            #
            # Passing over it is right — traversing a chart must not re-measure
            # everything already done. But simply returning left the session
            # DEAD, and silently: the helper advances by index after every
            # reading, never to the next unread one, so on a resumed chart it
            # lands on measured patches constantly. Each time, nothing was
            # armed, the tab highlighted the patch anyway, and the operator
            # pressed the button at something that was not listening. Basti hit
            # it the moment a re-read finished and the helper stepped to A20.
            #
            # The same shape reaches a FRESH chart too: when a reading is wildly
            # off the expected colour the helper re-offers the same patch marked
            # read, and that landed in this branch as well.
            #
            # So move on instead of stopping. "next_unread" is the helper's own
            # 'n', and it searches AFTER the current patch — with all_done
            # false there is guaranteed to be an unread one to find, so this
            # cannot circle.
            self._send({"cmd": "next_unread"})
            return
        if ev.get("read"):
            # ALREADY READ, AND THE USER CLICKED IT ANYWAY.
            #
            # The old code returned here whatever the reason, with a comment
            # saying "re-reading it would need the user to ask" — and clicking
            # the patch IS the user asking. That is what click-to-jump is for.
            # So a patch that had been given the wrong colour could never be
            # corrected: the preview highlighted it, the helper waited on it,
            # the screen said read this patch, and no reader was ever started.
            # The owner pressed the button repeatedly at nothing.
            #
            # Safe to re-arm: the helper accepts a value for whatever patch it
            # is sitting on, overwrites that row in place and re-saves the
            # measurement file, so nothing is appended and nothing duplicated.
            log.info("CR30: %s was already read and the user asked for it "
                     "again — arming it", loc)
            self.patch_rearmed.emit(loc)
        if self._reading_loc == loc:
            # A duplicate prompt for the patch already being read — an `ok` or
            # `retry` echo. Do NOT start a second read; that is the shape that
            # sends three values for one patch.
            return
        self._start_read(loc)

    def on_patch_measured(self, ev: dict) -> None:
        """A ``patch_read``: verify it landed where we answered (B.6)."""
        if self._stopped:
            return
        loc = str(ev.get("loc") or "")
        answered = self._answered_loc
        self._answered_loc = None
        if answered and loc and loc != answered:
            log.error("CR30: value answered for %s was recorded against %s",
                      answered, loc)
            self._stopped = True
            self.mispaired.emit(answered, loc)

    def armed_for(self, loc: str) -> bool:
        """Is a reader actually running for this patch?

        The tab asks before it highlights. Highlighting a patch nothing is
        listening to is the single shape every fault in this area has taken:
        the preview says read this, the helper waits, and the button is
        connected to nothing.
        """
        return self._reading_loc == loc

    def resume_after_magnet(self) -> bool:
        """Carry on after the white reference has been retaken.

        A magnet stops the session on purpose — nothing may be measured under a
        reference that has just been overwritten. This is the ONE way back, and
        it exists so that recalibrating is a real remedy rather than advice the
        app cannot act on. The caller must actually have recalibrated first.

        ⚠ THIS USED TO RETURN True WHEN THERE WAS NOTHING TO RESUME, and that
        one line is the root of both dead ends found in this area. "Not stopped"
        does not mean "carrying on" — it means the bridge in front of us is not
        the session that was stopped, because something rebuilt it underneath
        us. The tab took the True at face value and printed "Carrying on. Read
        the highlighted patch again" over a session with no reader in it.

        So the answer is now the honest one either way: True only if a patch is
        genuinely being read when this returns.
        """
        if not self._stopped:
            return self._awaiting_loc is not None and self.armed_for(
                self._awaiting_loc)
        self._stopped = False
        self._retries.pop(self._awaiting_loc, None)
        return self.rearm()

    def rearm(self) -> bool:
        """Start reading the outstanding patch again. True if there was one.

        For the case where a reading ended the session's contact with the
        instrument and the user chose to carry on anyway: the prompt is still
        outstanding on the helper's side, so all that is missing is a reader.
        Without this, "Keep measuring" would leave a live session with nothing
        listening — the same dead end this round removed elsewhere.
        """
        if self._stopped or self._awaiting_loc is None:
            return False
        if self._reading_loc == self._awaiting_loc:
            return True                    # already reading it
        self._retries.pop(self._awaiting_loc, None)
        self._start_read(self._awaiting_loc)
        return True

    def note_goto(self, target: str) -> None:
        """Call when a ``{"cmd":"goto"}`` is sent, BEFORE it goes out.

        Until the prompt for *target* arrives, any reading belongs to the patch
        the user is leaving and must not be sent.
        """
        self._nav_target = str(target)
        self._awaiting_loc = None
        # A click starts the patch fresh: after giving up its count stayed at
        # the limit, so each click allowed one attempt and not the usual ones.
        self._retries.pop(self._nav_target, None)
        # LET GO OF THE READ FOR THE PATCH BEING LEFT.
        #
        # It is still blocked waiting for a button, and the operator's next
        # press satisfies THAT read — which then finds the prompt has moved and
        # is discarded as stale. So the first press after every click was
        # thrown away, on both transports, and the user was told "the reading
        # arrived when ChromIQ was not waiting for one". It cost a press every
        # single time.
        #
        # Abandoning is not cancelling: the reader stays usable, only this one
        # read is given up. The reader's own cancel is a one-way latch and
        # using it here would end the session.
        abandon = getattr(self._reader, "abandon_current", None)
        if callable(abandon) and self._reading_loc is not None:
            abandon()
            self._reading_loc = None
        log.debug("CR30: navigation to %s outstanding — holding readings",
                  target)

    def goto_refused(self, target: str) -> None:
        """The engine could not make the jump announced to *target* (it
        answered ``patch_not_found``). Stop waiting for it to land: until
        now every later prompt counted as "the patch being left" and nothing
        was ever armed again (issue 220 review)."""
        nav = self._nav_target
        if nav is not None and nav.strip().lower() == str(target).strip().lower():
            self._nav_target = None
            log.debug("CR30: the jump to %s was refused — normal service", nav)

    def stop(self) -> None:
        """End the session: no further value is sent, whatever arrives."""
        self._stopped = True
        self._awaiting_loc = self._reading_loc = self._nav_target = None
        # Wake the reader too. Ending the session while a wait is in progress
        # is the NORMAL case -- the user presses Stop precisely because they do
        # not want to read the armed patch -- and that wait runs for
        # button_timeout_s. Cancelling here means every stop path gets it
        # rather than only the one that remembers to ask. Measured on the
        # user's hardware twice: 180.5 s and 180.0 s of frozen UI.
        reader = getattr(self, "_reader", None)
        cancel = getattr(reader, "cancel", None)
        if callable(cancel):
            cancel()

    # -- the device's side ---------------------------------------------
    def _start_read(self, loc: str) -> None:
        self._reading_loc = loc
        gen = getattr(self._reader, "_generation", None)
        from core.thread_stack import roomy
        thread = roomy(QThread())   # unparented on purpose — see `_LIVE`
        worker = _ReadWorker(loc, self._reader, gen)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.done.connect(self._on_reading)
        worker.failed.connect(self._on_read_failed)
        for sig in (worker.done, worker.failed):
            sig.connect(lambda *_a, t=thread: t.quit())
        # BOTH must stay referenced until the thread has finished. A QThread
        # collected while running takes the process with it.
        thread.finished.connect(lambda t=thread, w=worker: self._reap(t, w))
        self._threads.append((thread, worker))
        _LIVE.append((thread, worker))
        _LIVE[:] = [(t, w) for (t, w) in _LIVE
                    if t is thread or not t.isFinished()]
        thread.start()

    def _reap(self, thread, worker) -> None:
        self._threads = [(t, w) for (t, w) in self._threads if t is not thread]
        _LIVE[:] = [(t, w) for (t, w) in _LIVE if t is not thread]
        # The worker lives on the GUI thread again (end of `run`), so this
        # deleteLater runs HERE; `wait` first, so the thread is really gone.
        thread.wait()
        worker.deleteLater()
        thread.deleteLater()

    #: How many times one patch may be re-armed after a failed read before the
    #: bridge stops trying. Generous: every ordinary cause is something the
    #: operator fixes and retries by hand (cap left on, instrument lifted too
    #: early, a reading refused as a repeat).
    MAX_READ_RETRIES = 5

    def _on_read_failed(self, loc: str, message: str,
                        exc_type: str = "") -> None:
        if self._reading_loc == loc:
            self._reading_loc = None
        if self._stopped:
            # Stop cancels the wait in progress, so the read this ends is the
            # one the user just chose to abandon. Reporting it would put "press
            # the instrument's button" on screen for a session that has already
            # finished -- on EVERY stop, since cancelling is now what makes
            # Stop responsive at all.
            log.debug("CR30: read for %s ended by the stop (%s)", loc, message)
            return

        if exc_type == "ReadAbandoned":
            # The user navigated away and we let this read go. Nothing failed,
            # nothing is owed to them, and re-arming would fight the patch they
            # actually asked for. Silent on purpose — the only case in here
            # that is.
            log.debug("CR30: read for %s abandoned on navigation", loc)
            self._retries.pop(loc, None)
            return

        if exc_type == "MagnetGated":
            # DO NOT RE-ARM. The reading was refused, but the damage is already
            # done: the instrument recalibrated itself against whatever was
            # under it, so anything measured from here would be wrong by an
            # unknown factor. Inviting another press is the worst available
            # answer, and it is what this code used to do — the owner hit it
            # with a sheet of paper on a MacBook and the session carried
            # blithely on.
            log.error("CR30: magnet at the aperture while reading %s — the "
                      "white reference has probably been overwritten (%s)",
                      loc, message)
            self._stopped = True
            self.magnet_gated.emit(loc, message)
            return

        if exc_type == "DeviceLost":
            # The instrument is not there. Re-arming would wait 180 s for a
            # button on a device that cannot answer, and the message that goes
            # with a re-arm -- "press the button again" -- is the wrong advice.
            log.warning("CR30: instrument lost while reading %s (%s)",
                        loc, message)
            self.device_lost.emit(loc, message)
            return

        # THE SESSION MUST SURVIVE A FAILED READING.
        #
        # `_start_read` has one caller: `on_patch_ready`, which runs only on a
        # new `spot_ready`, which the helper only sends when it receives a
        # command. So a failed read that re-armed nothing left NO reader
        # running and NO prompt ever coming again -- while the preview kept the
        # patch highlighted, the helper still said "Ready to read patch ...",
        # and the message on screen said "press the button on the instrument
        # again". Nothing was listening. The presses landed in a buffer.
        #
        # And the way in is the likeliest first-run mistake there is: start a
        # chart with the magnetic cap still on -- the instrument's resting
        # state -- and patch A1 is refused by the magnet guard. One mistake,
        # whole session dead, no way back except restarting it.
        tries = self._retries.get(loc, 0) + 1
        self._retries[loc] = tries
        if tries > self.MAX_READ_RETRIES:
            log.error("CR30: giving up on %s after %d failed reads (%s)",
                      loc, tries - 1, message)
            self.read_gave_up.emit(loc, message)
            return
        log.info("CR30: read of %s failed (%s) — re-arming, attempt %d",
                 loc, message, tries + 1)
        self.read_failed.emit(loc, message)
        if self._awaiting_loc == loc:
            self._start_read(loc)

    def _on_reading(self, loc: str, xyz) -> None:
        """A reading arrived. Send it ONLY if its prompt is still outstanding."""
        if self._reading_loc == loc:
            self._reading_loc = None
        if self._stopped:
            return
        why = self._why_not(loc)
        if why is not None:
            log.info("CR30: reading for %s dropped (%s) — read the patch again",
                     loc, why)
            self.reading_dropped.emit(loc, why)
            return
        self._awaiting_loc = None
        self._answered_loc = loc
        self._retries.pop(loc, None)      # it worked; the patch starts fresh
        x, y, z = xyz
        self._send({"cmd": "value", "xyz": f"{x:.6f} {y:.6f} {z:.6f}"})

    def _why_not(self, loc: str) -> "str | None":
        if self._nav_target is not None:
            return DROPPED_NAVIGATING
        if self._awaiting_loc is None:
            return DROPPED_NO_PROMPT
        if self._awaiting_loc != loc:
            return DROPPED_STALE_LOC
        return None


class DeviceReader:
    """`reader` for :class:`Cr30MeasureBridge`, backed by a real CR30.

    Opens the instrument on first use and keeps it, because opening it costs
    seconds and the operator is standing over the chart. Both the open and the
    read happen on whichever worker thread the bridge is using, never on the Qt
    main thread; a lock serialises them, which is enough because the bridge
    never has two readings outstanding at once — that is the same latch that
    stops a value being sent ahead of its prompt.

    It WAITS for the operator to press the instrument's own button
    (`read_next_measurement`) rather than reading whatever the device already
    holds. That distinction is the whole spot workflow: a CR30 keeps its last
    reading indefinitely, so a plain read returns instantly, looks successful,
    and writes the previous patch's colour under the new patch's id.

    The reading is returned as **XYZ on a 0-100 scale, D50 / CIE 1931 2°** —
    what `chartread -xx` and `colprof` expect, and the condition
    `workflow.cr30.colour` defaults to. `read_measurement` is left to enforce
    its own guards (`Measurement.check_usable`), so a tile constant, a set
    magnet-gate flag or a bit-identical repeat RAISES rather than being handed
    on as a patch colour — a stale reading recorded under a new patch id is the
    exact mislabelling this whole module exists to prevent.
    """

    def __init__(self, transport: str = "auto", *, port: str | None = None,
                 address: str | None = None) -> None:
        import threading
        self._transport, self._port, self._address = transport, port, address
        self._lock = threading.Lock()
        self._dev = None
        #: How long to wait for the operator's button press. Generous on
        #: purpose: finding the right patch on a 390-patch honeycomb and
        #: seating a 33 mm barrel on it is not a two-second job.
        self.button_timeout_s = 180.0
        #: Called with a count when the instrument had taken readings before a
        #: patch was armed. Set by the bridge so the user hears about presses
        #: that did nothing.
        self.on_dropped = None
        #: Bumped to abandon the read in flight WITHOUT ending the reader.
        #: Distinct from `_cancel`, which means "this reader is finished" and
        #: is never cleared — cancelling one read through that latch would make
        #: every later patch fail instantly, which is the dead session this
        #: whole line of work has been removing.
        self._generation = 0
        #: Set once, by stop()/close(), and never cleared: a cancelled reader
        #: is a FINISHED one. Safe because the tab builds a fresh DeviceReader
        #: for every session (ui/tabs/tab_measure.py, _open_cr30_bridge) -- if
        #: one is ever reused, every read would cancel the instant it started.
        self._cancel = False
        #: The instrument this session is talking to, when it is known. Used to
        #: keep one unit's learned tile constant from being applied to another.
        self.unit_id: "str | None" = None
        #: Set by the keyboard, consumed by the reader thread. A trigger has to
        #: leave from the thread that owns the link -- see `request_trigger`.
        self._trigger_requested = False
        #: True only while a read is actually waiting for the operator.
        #: DIAGNOSTIC, and one of the two ways a request can be accepted --
        #: NOT the whole answer to "may this press be accepted", which is what
        #: it used to be. See `_arm_token` immediately below.
        self._reading_in_flight = False
        #: WHICH READ A PRESS BELONGS TO, or None when there is no such read.
        #:
        #: Set by whoever is about to start a read, on the thread that starts
        #: it, BEFORE the read is running -- so the fact is true from the
        #: moment the user could act on it, not from the moment a worker thread
        #: happens to get scheduled. `_reading_in_flight` alone could not do
        #: that: it becomes true inside `__call__`, after the lock is taken and
        #: after the transport has been opened, which on Bluetooth is seconds
        #: later. A press in between was refused and kept nowhere, so it
        #: vanished with no error at all.
        #:
        #: A token, not a bool, because that is what makes the carried request
        #: safe. `arm_trigger` clears any pending request when the token
        #: changes, so a press made for one read can never be spent by a
        #: different one -- the mislabelling hazard the rest of this module
        #: exists to prevent. The Measure tab's token is the patch id; the spot
        #: window's is the session, because there every read is "whatever is
        #: under the aperture now" and they are interchangeable.
        self._arm_token: object | None = None
        #: The arming whose stale presses have ALREADY been dropped, or None.
        #:
        #: Stale presses (announced before a read was armed) are dropped once
        #: per arming, not at the start of every read. The spot window arms one
        #: token for the whole session and says Ready after the drop; dropping
        #: again when each read started threw away a press made after Ready
        #: (beta 17 review). Cleared whenever the arming or the instrument
        #: changes, so the Measure tab, which disarms between patches, drops
        #: exactly as it always did.
        self._drained_for: object | None = None
        #: Set once by close() and never cleared: a CLOSED reader may not open
        #: the instrument again. It used to, silently: the teach-in window was
        #: handed a reader its window had already closed, `learn_tile` found
        #: `_dev` empty and opened a fresh Bluetooth link on it -- one nobody
        #: held any more, so nobody ever closed it. A CR30 that is still
        #: connected stops advertising, and the next session reported "No
        #: CR30 found over Bluetooth" (Basti, beta 16, his log of 20:59:12).
        self._closed = False
        _LIVE_READERS.add(self)

    def _ensure_open(self):
        """The open device, opening it if this reader is still in use.

        Every path that talks to the instrument comes through here, so a
        closed reader refuses in ONE place rather than in each caller.
        """
        if self._closed:
            raise ConnectionError(
                "this connection to the instrument has already been closed")
        if self._dev is None:
            dev = self._open()
            if self._closed:
                # CLOSED WHILE IT WAS OPENING. Over Bluetooth an open can take
                # twenty seconds, and the window's close waits two for this
                # lock before it gives up and closes whatever is there -- which
                # was nothing yet. The link that arrives afterwards belongs to
                # nobody, so it is let go here, the moment it exists. Measured
                # on screen with a simulated radio: without this, a window
                # closed during the open left the instrument connected.
                try:
                    dev.close()
                except Exception:    # noqa: BLE001 — closing anyway
                    log.debug("CR30: could not close a late link",
                              exc_info=True)
                raise ConnectionError(
                    "the connection was closed while the instrument was "
                    "being opened")
            self._dev = dev
            self._drained_for = None
            log.info("CR30: opened over %s", self._dev.kind)
        return self._dev

    def open_now(self) -> None:
        """Open the instrument if it is not open yet, and say so if it cannot be.

        For a session that has to know the instrument is THERE before it tells
        anybody to press its button: after a reconnect the window must not say
        "Ready" while the link is still being found, because a press made in
        that time is not collected (a press made before its read is armed is
        dropped on purpose, so it can never be filed under the wrong patch).
        """
        from .device import DeviceLost
        with self._lock:
            if self._dev is not None:
                return
            try:
                self._ensure_open()
                self._dev.on_dropped = self.on_dropped
            except Exception as exc:  # noqa: BLE001 — classified as lost
                raise DeviceLost(
                    f"the instrument could not be opened ({exc})") from exc

    def drop_stale_presses(self) -> int:
        """Drop the presses announced so far, for the read that is armed now.

        Called by a host BEFORE it tells anybody to press the button (the spot
        window's read loop, before Ready). A press after this belongs to the
        armed read and is collected by it however soon it comes; the reads of
        the same arming do not drop again. Returns how many were dropped, so
        the host can say so: to the person who pressed, a dropped press is a
        press that did nothing.
        """
        with self._lock:
            dev = self._dev
            if dev is None:
                return 0
            dropper = getattr(dev, "drop_stale_presses", None)
            dropped = dropper() if callable(dropper) else 0
            self._drained_for = self._arm_token
            return int(dropped or 0)

    #: Where the last Bluetooth address is remembered between sessions.
    REMEMBERED_ADDRESS_KEY = "cr30_ble_address"

    @staticmethod
    def _remembered_address() -> "str | None":
        """The address this Mac last reached a CR30 at, if any."""
        try:
            from core.settings import AppSettings
            value = AppSettings().get(DeviceReader.REMEMBERED_ADDRESS_KEY, "")
            return str(value) or None
        except Exception:            # noqa: BLE001 — a hint, never a hard need
            log.debug("could not read the remembered CR30 address",
                      exc_info=True)
            return None

    @staticmethod
    def _remember_address(dev) -> None:
        """Store the address a successful Bluetooth open actually used."""
        address = getattr(getattr(dev, "_t", None), "address", None)
        if not address:
            return
        try:
            from core.settings import AppSettings
            AppSettings().set(DeviceReader.REMEMBERED_ADDRESS_KEY, str(address))
        except Exception:            # noqa: BLE001 — never fail an open over it
            log.debug("could not remember the CR30 address", exc_info=True)

    def _open_ble(self):
        """Bluetooth, trying the remembered address before scanning for one.

        MEASURED ON THE OWNER'S MAC, 2026-08-30, with the app instrumented:

            found in 15.42 s, connected in 2.33 s, notifications in 0.06 s

        The scan is six times the connection and nearly twenty times the
        calibration exchange it precedes — it IS his "when i click the button to
        calibrate ... it takes a while". An address skips it entirely.

        The remembered address is a HINT and never an identity: it is stable per
        host but says nothing about which unit answers there, so a failure falls
        straight back to the scan rather than reporting the device missing. That
        also covers a second CR30, a reset Bluetooth stack, or another Mac.
        """
        from .device import CR30
        remembered = self._address or self._remembered_address()
        if remembered:
            dev = None
            try:
                dev = CR30.open_ble(address=remembered)
                # CHECK WHAT ANSWERED, not merely that something did. The
                # address is a HINT: it is stable per host but says nothing
                # about which unit -- or which DEVICE -- answers there, and
                # `ffe0` is the generic HM-10 service every hobby gadget
                # exposes. Without this, the next application bytes written to
                # a stranger are `bb 11` white calibration, because the tab
                # calibrates through the reader before anything else.
                #
                # On BLE `identify()` RAISES for a stranger and returns a plain
                # DICT, which has no `is_cr30()`. So the exception is the whole
                # test -- copying the USB branch's `ident.is_cr30()` expression
                # here would refuse every genuine CR30.
                dev.identify()
                self._remember_address(dev)
                return dev
            except Exception as exc:  # noqa: BLE001 — fall back to discovery
                # CLOSE IT, OR THE SCAN CANNOT FIND IT. A connected peripheral
                # stops advertising, so a real CR30 that failed transiently
                # would be invisible to the very fallback meant to recover it.
                if dev is not None:
                    try:
                        dev.close()
                    except Exception:  # noqa: BLE001 — teardown only
                        log.debug("could not close %s", remembered,
                                  exc_info=True)
                log.info("CR30: the device at the remembered Bluetooth address "
                         "did not answer as a CR30 (%s); searching for the "
                         "instrument instead", exc)
        # Do NOT hand the failed address straight back: if a chooser passed
        # `self._address` explicitly, re-opening it here would reach the same
        # unidentified device with the check bypassed by its own fallback.
        dev = CR30.open_ble(
            address=None if self._address == remembered else self._address)
        self._remember_address(dev)
        return dev

    #: Where the last USB port that answered as a CR30 is remembered.
    REMEMBERED_PORT_KEY = "cr30_usb_port"

    @staticmethod
    def _remembered(key: str) -> "str | None":
        try:
            from core.settings import AppSettings
            return str(AppSettings().get(key, "")) or None
        except Exception:            # noqa: BLE001 — a hint, never a hard need
            log.debug("could not read the remembered %s", key, exc_info=True)
            return None

    @staticmethod
    def _remember(key: str, value: "str | None") -> None:
        if not value:
            return
        try:
            from core.settings import AppSettings
            AppSettings().set(key, str(value))
        except Exception:            # noqa: BLE001 — never fail an open over it
            log.debug("could not remember %s", key, exc_info=True)

    def _open_usb(self):
        """USB, trying the port that answered last before probing others.

        WHY THIS EXISTS, AND IT IS NOT SPEED. `1a86:7523` is the generic CH340
        bridge, so the candidate list can contain an Arduino, a 3D printer or a
        CNC controller. `CR30.open_usb()` now identifies each candidate rather
        than trusting the first — which is right, and which also means it may
        write its one identify frame to MORE of the user's devices than the old
        code did. Remembering the port that answered keeps the ordinary case to
        a single probe, of the right device.

        The port is a HINT, never an identity: a `/dev/cu.usbserial-*` path is
        reused by whatever is plugged in next, so the remembered port is still
        identified before it is accepted, and a failure falls back to the full
        search. Same discipline as the remembered Bluetooth address.
        """
        from .device import CR30
        remembered = self._port or self._remembered(self.REMEMBERED_PORT_KEY)
        if remembered:
            dev = None
            try:
                dev = CR30.open_usb(remembered)
                # CHECK THE ANSWER, not merely that one came back. `identify()`
                # returns an Identity for whatever replied; `is_cr30()` is the
                # test. The path may belong to something else entirely now — a
                # /dev/cu.usbserial-* name is reused by whatever is plugged in
                # next, and on Windows a COM number is reassigned freely.
                ident = dev.identify()
                if not getattr(ident, "is_cr30", lambda: False)():
                    raise ConnectionError(
                        f"answered as {getattr(ident, 'model', None)!r}")
                self._remember(self.REMEMBERED_PORT_KEY, remembered)
                return dev
            except Exception as exc:  # noqa: BLE001 — fall back to the search
                # CLOSE IT, OR THE SEARCH CANNOT REOPEN IT. A serial port is
                # EXCLUSIVE on Windows, so leaving this one open would make the
                # fallback fail on the very device we are looking for — the
                # remembered port is usually the right one, which is what makes
                # the leak so unhelpful.
                if dev is not None:
                    try:
                        dev.close()
                    except Exception:  # noqa: BLE001 — teardown only
                        log.debug("could not close %s", remembered, exc_info=True)
                log.info("CR30: %s did not answer as a CR30 (%s); looking at "
                         "the other serial devices", remembered, exc)
        dev = CR30.open_usb(self._port)
        self._remember(self.REMEMBERED_PORT_KEY, getattr(dev._t, "port", None))
        return dev

    @staticmethod
    def _signature_key(dev) -> "str | None":
        """What this instrument's learned tile constant is filed under.

        The unit's own id where we have it -- over USB that is its serial, read
        by `identify()`. Over Bluetooth there is none: the reply carries only
        the spectral axis, and the remembered-address fast path never scans, so
        the advertised name is not available either.

        The ADDRESS stands in there, and it works on all three platforms for
        two different reasons:

        * **macOS** hands back a CoreBluetooth UUID, host-local and stable for
          this Mac and this instrument.
        * **Windows and Linux** hand back the device's MAC, stable everywhere.

        Either way it is DIFFERENT for two instruments on the same machine,
        which is the only property this needs: a second CR30 must never inherit
        the first one's constant. Settings are per-host and never synced, so the
        macOS form being host-local costs nothing.

        It is not an identity, and is not used as one. If the stored key ever
        stops matching -- a reset pairing database changes a CoreBluetooth UUID
        -- the result is "no signature found, guard unarmed", which is every
        owner's position today, and the user is offered the learning step again.
        It can never be "a real patch refused": matching 31 bands to 0.001 %R
        against a foreign constant cannot happen (the two units in evidence sit
        4.69 %R apart, ~4,700x the tolerance).
        """
        uid = getattr(dev, "unit_id", None)
        if uid:
            return str(uid)
        address = getattr(getattr(dev, "_t", None), "address", None)
        return f"ble:{address}" if address else None

    def _note_device(self, dev) -> None:
        """Log what the unit says about itself, once per connection.

        Model, serial, internal id, software and hardware version (Basti,
        2026-10-09), so a bug report can say which unit and which firmware it
        came from, with a marked line when the firmware is not the one ChromIQ
        was tested with. Never on screen: there is no way for an owner to
        update the firmware, so a note would only worry them.

        AND THE SERIAL BECOMES THE UNIT'S KEY. The learned white-tile signature
        is filed under the serial the unit states itself -- over USB from
        `AA 0A 01`, over Bluetooth from `BB 12 01` -- rather than under the
        advertised name, which a connection by address may not even have. A
        signature kept under the older key is re-filed here, over this very
        link (`tile_learning.adopt_legacy_key`).

        A failure is logged and ignored. Over Bluetooth the question is bounded
        at five seconds; nobody is ever kept from measuring by it.
        """
        try:
            from .device_info import log_connect, remember_last
            from .tile_learning import adopt_legacy_key
        except Exception:            # noqa: BLE001 — a log line, never a need
            log.debug("CR30: device info support unavailable", exc_info=True)
            return
        reader = getattr(dev, "read_device_info", None)
        if reader is None:
            return
        import time as _t
        t0 = _t.monotonic()
        try:
            info = reader()
        except Exception as exc:     # noqa: BLE001 — logged, never fatal
            log.info("CR30: the instrument did not describe itself over %s "
                     "(%s after %.1f s); carrying on without it",
                     "Bluetooth" if getattr(dev, "kind", "") == "ble"
                     else "USB", exc or type(exc).__name__,
                     _t.monotonic() - t0)
            return
        log_connect(info)
        remember_last(info)
        serial = (getattr(info, "serial", "") or "").strip()
        if not serial:
            return
        before = getattr(dev, "unit_id", None)
        address = getattr(getattr(dev, "_t", None), "address", None)
        for legacy in (before, getattr(info, "internal_id", None),
                       f"ble:{address}" if address else None):
            if legacy and legacy != serial:
                adopt_legacy_key(legacy, serial)
        dev.unit_id = serial

    def _arm_tile_guard(self, dev):
        """Give the instrument its OWN tile constant, if we have learned it.

        Without this the magnet guard compares against a constant captured from
        one particular unit, and the only other CR30 anyone has measured sits up
        to 4.69 %R away -- 94x the tolerance -- so on that unit the check
        matches nothing and the owner has no magnet protection at all. Armed,
        the same check works on any unit that has been through the learning
        step. `learned_signature` returns None for a signature belonging to a
        different unit, so the failure direction stays "unarmed", never "a real
        patch refused".
        """
        self._note_device(dev)
        try:
            from .tile_learning import adopt_address_key, learned_signature
            # THE IDENTITY IS THE UNIT, THE ADDRESS IS A LOCATOR.
            #
            # A signature learned on the Bluetooth fast path before ChromIQ
            # could name the connected unit is filed under `ble:<address>`, and
            # the same instrument over USB never found it (Knut, 2026-09-03).
            # `ble.py` now asks a CONNECTED peripheral what it is called, so
            # the moment below is the one moment the two keys can be reconciled
            # with proof rather than a guess: this link is that address, and
            # the device has just named itself over it.
            uid = getattr(dev, "unit_id", None)
            address = getattr(getattr(dev, "_t", None), "address", None)
            if uid and address:
                adopt_address_key(address, str(uid))
            # The device's own id, set by `identify()`, is the real key. Over
            # USB that is the unit's serial; over Bluetooth it is the same
            # string, read from the advertisement or from the open connection.
            # Only when neither is available does the address stand in, and
            # `learned_signature` then arms only if exactly one instrument has
            # ever been learned here.
            self.unit_id = self._signature_key(dev) or self.unit_id
            dev.learned_tile = learned_signature(self.unit_id)
            if dev.learned_tile:
                log.info("CR30: magnet guard armed with the learned tile "
                         "signature of unit %s",
                         _device_tag(self.unit_id) if self.unit_id else "(this one)")
        except Exception:            # noqa: BLE001 — never fail an open over it
            log.debug("could not arm the learned tile guard", exc_info=True)
        return dev

    def _open(self):
        from .device import CR30
        if self._transport == "usb":
            return self._arm_tile_guard(self._open_usb())
        if self._transport == "ble":
            return self._arm_tile_guard(self._open_ble())
        try:
            return self._arm_tile_guard(self._open_usb())
        except Exception as usb_err:      # noqa: BLE001 — try the other one
            log.info("CR30: no USB device (%s); trying Bluetooth", usb_err)
            try:
                return self._arm_tile_guard(self._open_ble())
            except Exception as ble_err:  # noqa: BLE001 — report BOTH honestly
                # SAY SO IN THE LOG. Until now a failed Bluetooth open left no
                # trace at all: the "trying Bluetooth" line above was written,
                # and then nothing -- so the difference between "it worked" and
                # "it failed" was an ABSENCE, which no diagnostic can read and
                # no user can be asked about. It is the exact question now
                # being reconstructed from memory across a forum.
                log.warning("CR30: Bluetooth failed too (%s); no instrument "
                            "could be opened", ble_err)
                raise ConnectionError(_no_device_help(usb_err, ble_err)) from ble_err

    def __call__(self, generation: "int | None" = None):
        # WAIT for the operator's button press; do NOT read what is already
        # there. The CR30 holds its last reading indefinitely, so
        # `read_measurement()` returns instantly with the previous value and
        # every appearance of success. Measured on a real chart: patch A1
        # received the stale white-tile cache at delta E 60.5, silently, and
        # every patch after it then failed the bit-identical guard with nothing
        # to retry — the session was dead at patch two while the message still
        # said "press the button again".
        with self._lock:
            if self._dev is None:
                try:
                    self._ensure_open()
                    self._dev.on_dropped = self.on_dropped
                except Exception as exc:      # noqa: BLE001 — classified below
                    # AN INSTRUMENT THAT CANNOT BE OPENED IS A LOST ONE.
                    #
                    # Failing to open raises ConnectionError and its kin, none
                    # of which is a DeviceLost — so it took the "refused
                    # reading" path and a CR30 that was switched OFF was told
                    # "the magnetic cap is still on the instrument". The
                    # silence this whole round removed, re-created one layer
                    # up, and with worse advice than saying nothing.
                    from .device import DeviceLost
                    raise DeviceLost(
                        f"the instrument could not be opened ({exc})") from exc
            from .device import DeviceLost
            self._reading_in_flight = True
            armed_as = self._arm_token
            # Stale presses go ONCE per arming (see `_drained_for`). A read
            # with nothing armed keeps the old rule: it drops, every time.
            drop_stale = armed_as is None or armed_as is not self._drained_for
            self._drained_for = armed_as
            try:
                m = self._dev.read_next_measurement(
                    timeout=self.button_timeout_s,
                    trigger_wanted=self._take_trigger_request,
                    drop_stale=drop_stale,
                    cancelled=lambda: self._cancelled() or (
                        generation is not None
                        and generation != self._generation))
            except DeviceLost:
                # Let go of the handle. It belongs to an instrument that is no
                # longer there, and keeping it means a reconnected instrument
                # can never be opened — which would make "Keep measuring" a
                # promise the session cannot keep.
                try:
                    self._dev.close()
                except Exception:          # noqa: BLE001 — it is already gone
                    pass
                self._dev = None
                self._drained_for = None
                raise
            finally:
                self._reading_in_flight = False
                # A TRIGGER REQUEST BELONGS TO ONE READ, AND DIES WITH IT.
                #
                # The flag survived an abandoned read, a failed read and a
                # given-up patch -- and the next read consumed it on its FIRST
                # iteration, firing the instrument at whatever it happened to
                # be resting on, with nobody having pressed anything. The
                # reading that came back was plausible, so it went in as the
                # patch value in silence. That is the exact class of fault this
                # whole module exists to prevent.
                #
                # "ONE READ" IS THE ARM TOKEN, NOT THIS CALL. A read that ends
                # while its caller is still armed for the same thing is not the
                # end of anything the user can see: the spot window's loop
                # simply arms the next wait, and the Measure tab re-arms the
                # same patch after a refusal. Clearing here regardless was the
                # other half of the dropped press -- a press landing in that
                # gap was accepted and then thrown away, which is worse than
                # being refused, because the window had already said yes.
                # Whenever the arm has gone or moved on, the old rule applies
                # unchanged and the request dies here.
                if self._arm_token is None or self._arm_token is not armed_as:
                    self._trigger_requested = False
        from .colour import spectrum_to_xyz
        return spectrum_to_xyz(m.values)

    # -- teaching this unit its own tile constant -------------------------
    #: How many presses the learning step will ever ask for. Over USB one
    #: flagged press settles it; over Bluetooth two bit-identical ones do. A
    #: third is allowed only because a first press can be a mis-seated cap.
    MAX_LEARNING_PRESSES = 3

    @property
    def open_transport(self) -> str:
        """"usb", "ble", or "" when nothing is open.

        `self._transport` is the PREFERENCE and is usually "auto", so it cannot
        answer this. The tile-learning window needs the real answer, because
        over USB one press proves the tile (the header carries the gate flag)
        and over Bluetooth it takes two bit-identical ones — and a window that
        asks for the wrong number is how somebody sits pressing once and
        waiting for ever.
        """
        dev = getattr(self, "_dev", None)
        return getattr(dev, "kind", "") or ""

    @property
    def guard_is_armed(self) -> bool:
        """Does the magnet guard work on THIS instrument?

        False means the tile check is running on the built-in constant, which
        was captured from one particular unit and matches nothing on another.
        """
        return bool(getattr(self._dev, "learned_tile", None))

    def learn_tile(self, *, timeout: float = 180.0, cancelled=None,
                   on_press=None) -> dict:
        """Teach this unit's tile constant from capped presses.

        Returns {"learned": bool, "provenance": str, "presses": int}. Never
        raises for an ordinary refusal -- a failed learn leaves the guard
        exactly as it was, which is the state every user is in today.

        The presses MUST be capped: a magnet at the aperture is what makes the
        instrument return the constant instead of measuring. That is safe to
        ask for -- a capped press does not damage the white reference, measured
        on 2026-08-30 across three experiments -- and it is the only source of
        the value, because the read-back after a white calibration is
        zero-filled.
        """
        from .tile_learning import TileLearner, remember_signature
        learner, presses = TileLearner(), 0
        with self._lock:
            self._ensure_open()
            for _ in range(self.MAX_LEARNING_PRESSES):
                if cancelled is not None and cancelled():
                    break
                m = self._dev.read_next_measurement(
                    timeout=timeout, cancelled=cancelled, for_learning=True)
                presses += 1
                if callable(on_press):
                    on_press(presses)
                proven = learner.offer(m)
                if proven is None:
                    continue
                unit = self._signature_key(self._dev) or self.unit_id
                if remember_signature(proven, unit):
                    self._dev.learned_tile = proven
                    return {"learned": True, "presses": presses,
                            "provenance": learner.provenance}
                break
        return {"learned": False, "presses": presses, "provenance": ""}

    # -- reading without touching the instrument ---------------------------
    def arm_trigger(self, token: object) -> None:
        """Declare which read a "take the reading now" press belongs to.

        Called by whoever is about to start a read, on the thread that starts
        it, BEFORE the control that asks for one is live. That ordering is the
        whole point: the reader thread sets `_reading_in_flight` only once it
        is inside the wait, which is after the lock and after the transport has
        been opened, and a press before that was refused and kept nowhere. It
        did nothing, said nothing, and looked exactly like a broken instrument.

        *token* names the read. Arming for a DIFFERENT token throws away any
        request still pending, because a press made for one read must never be
        spent by another -- that is the mislabelling this module exists to
        prevent, and it is why this is a token and not a bool. Arming again for
        the same token keeps it, which is what a re-armed patch and a spot
        window's next wait both are.
        """
        if token is None:
            self.disarm_trigger()
            return
        if token != self._arm_token:
            self._trigger_requested = False
            self._drained_for = None
        self._arm_token = token

    def disarm_trigger(self) -> None:
        """No read is expecting a press any more; anything pending dies here."""
        self._arm_token = None
        self._trigger_requested = False
        self._drained_for = None

    @property
    def trigger_armed(self) -> bool:
        """Is there a read for a press to belong to?"""
        return self._arm_token is not None

    def request_trigger(self) -> bool:
        """Ask for the NEXT reading to be taken without a button press.

        The reader thread owns the link for the whole of its wait, so a trigger
        sent from the GUI thread would race it: two readers of one serial
        stream, and the reply going to whichever arrived first. This only sets
        a flag; `read_next_measurement` acts on it and collects its own reply.

        Returns False, and does nothing, when the guard is not armed for this
        instrument (see `trigger_allowed`) or when NO READ IS LISTENING.

        The second condition is the important one. A request with no read to
        belong to used to be kept, and the next read consumed it on its first
        iteration -- firing the instrument at whatever it was resting on, with
        nobody having pressed anything, and sending the plausible reading that
        came back as the patch value in silence. A request is a live user
        action about the patch on screen now; if nothing is waiting for that
        patch, there is nothing to ask for.

        "NO READ IS LISTENING" IS NOT THE SAME AS "NO WORKER IS INSIDE THE
        WAIT", and reading it that way is what dropped the press. A read that
        has been armed but whose thread has not reached the wait yet is a read
        the press belongs to: the button was live, the user pressed it for that
        reading, and it arrives a moment later. So both facts accept, and only
        the two of them together being false refuses -- see `arm_trigger`.
        """
        if not self.trigger_allowed():
            return False
        if not (self._reading_in_flight or self._arm_token is not None):
            return False
        self._trigger_requested = True
        return True

    def _take_trigger_request(self) -> bool:
        """One shot: the reader asks, and the request is spent."""
        wanted, self._trigger_requested = self._trigger_requested, False
        return wanted

    def trigger_allowed(self) -> bool:
        """May a reading be taken from the host instead of the button?

        ONLY with the magnet guard armed for this unit. A host-triggered reply
        cannot report gatedness -- byte 58 marks it solicited and the flag at
        offset 24 is meaningful only in an unsolicited header, so
        `button_header_is_gated` correctly answers "cannot tell". The tile check
        is what replaces the flag, and it is bit-exact on a gated read
        (EXP-MEAS-004: the host trigger returned the constant with a worst-band
        delta of 0.0000 %R). Without an armed signature there is no replacement,
        and a magnet would go unnoticed.
        """
        return self.guard_is_armed

    def trigger_and_read(self, generation: "int | None" = None):
        """Take a reading now, without the operator touching the instrument.

        Worth having on accuracy alone: pressing the instrument's own button
        shifts the reading by ~0.5 %R, ten times its own repeat noise of
        0.05 %R (EXP-TILE-003/004). A host trigger removes that error.

        The reading goes through the SAME guards as a button press, which is
        the whole safety argument: `read_measurement` enforces
        `check_usable`, so a gated trigger is refused by the learned tile
        signature exactly as a gated press is refused by the flag.
        """
        from .measurement import MeasurementError
        with self._lock:
            self._ensure_open()
            if not self.trigger_allowed():
                raise MeasurementError(
                    "ChromIQ will not take a reading for you on this "
                    "instrument yet, because it cannot tell whether a magnet "
                    "is at the opening. Calibrate once with the cap on and it "
                    "learns what to look for.")
            if generation is not None and generation != self._generation:
                raise MeasurementError("cancelled before the reading was taken")
            self._dev.trigger_unsafe()
            m = self._dev.read_measurement()
        from .colour import spectrum_to_xyz
        return spectrum_to_xyz(m.values)

    def calibrate(self, black: bool = False) -> None:
        """Ask the instrument to take a calibration, now.

        `black` picks the DARK reference instead of the white one. This flag was
        once added to `CR30.calibrate` and not to this wrapper — which is what
        the tab actually calls — so every calibration raised TypeError and no
        CR30 measurement could start at all. Three tests covered this flow and
        all three read the SOURCE rather than running it, so the suite stayed
        green through it.

        Uses THIS reader's device handle on purpose. Building a second one
        would mean opening the instrument twice: seconds on USB, and on
        Bluetooth a full disconnect and reconnect of a peripheral that accepts
        one connection at a time — the CR30 stops being visible while anything
        holds it. Sharing the handle also leaves the reading this takes as the
        device's `_previous`, which is exactly the baseline the Bluetooth
        change-detection needs, so the first patch no longer has to establish
        one.

        It takes NO timeout and NO cancel, and neither is an oversight. This
        sends one command and reads the answer — unlike a patch read it does
        not wait for a human, so there is nothing to wait out and nothing to
        give up on. An earlier signature offered both, used neither, and would
        have been believed.

        What it must never take is the reader's own `_cancel` latch: that means
        "this reader is finished", is never cleared, and is checked by every
        wait in device.py — so cancelling a calibration through it would make
        every patch read for the rest of the session fail instantly, which is
        precisely the dead session this work has been removing.
        """
        with self._lock:
            self._ensure_open()
            self._dev.calibrate(black=black)
            if black:
                # The dark reference leaves nothing we want to keep as the
                # patch baseline, and read_zero asks its own question straight
                # after. Reading here would only consume the answer.
                return
            # Take the reading the calibration produced, so the device's stored
            # value is known to us rather than left as a surprise for patch A1.
            #
            # ⚠ IT IS ZERO-FILLED, AND THAT IS THE ANSWER, NOT A FAILURE.
            #
            # This loop used to read without `allow_dark`, so the zero-filled
            # reply was rejected as truncated and it retried until its twelve
            # second deadline expired — EVERY TIME. Measured on the owner's own
            # Bluetooth session, 2026-08-30: the calibration answered at
            # 04:46:27.8 and this gave up at 04:46:41.5. Fourteen seconds of a
            # calibration he described as slow were spent here, waiting for an
            # answer the device had already given.
            #
            # An earlier note here read the same symptom as "the device saying
            # not finished", from a run that asked 1.8 s after triggering. That
            # was the wrong conclusion: waiting twelve seconds produces exactly
            # the same reply. After a calibration the stored slot IS zeros, and
            # knowing that is precisely what this read is for.
            import time as _t
            deadline = _t.monotonic() + 12.0
            while True:
                try:
                    self._dev.read_measurement(enforce=False, allow_dark=True)
                    break
                except Exception:        # noqa: BLE001 — informational only
                    if _t.monotonic() > deadline:
                        log.debug("CR30: could not read back after "
                                  "calibrating", exc_info=True)
                        break
                    _t.sleep(0.5)

    def abandon_current(self) -> int:
        """Give up on the read in flight; later reads are unaffected.

        For when the user navigates away from the patch being read. Returns the
        new generation, which is the token a caller may compare against.
        """
        self._generation += 1
        return self._generation

    def read_zero(self) -> "float | None":
        """Mean reflectance of whatever the instrument is looking at, now.

        Used straight after a black calibration, when the instrument should be
        pointing at nothing: the answer ought to be nothing. It is the ONLY
        honest check either calibration has — the device reports no success
        signal, and for white it returns the same canned value whatever is
        under the cap, so there is nothing there to test at all.

        One-sided, and the window says so: this catches a dark reference set
        too LOW (something was in front of the opening). A reference set too
        high would clamp to a healthy-looking zero and pass.
        """
        with self._lock:
            if self._dev is None:
                return None
            try:
                # TAKE A READING, do not read the stored one. What a
                # calibration command leaves in the stored slot has never been
                # established, and reading it without asking for a fresh
                # measurement is the same stale-cache pattern that once wrote
                # the white-tile cache onto patch A1 at delta E 60.5. So this
                # triggers, waits for the instrument to finish, and then reads.
                self._dev.trigger_unsafe()
                m = self._read_after_trigger()
            except Exception:            # noqa: BLE001 — informational only
                log.debug("CR30: could not read back after the black "
                          "calibration", exc_info=True)
                return None
        return sum(m.values) / len(m.values) if m and m.values else None

    def _read_after_trigger(self, tries: int = 8):
        """Read once the instrument has finished, not once a timer has run.

        A reply that comes back zero-filled is the device saying "not yet", not
        a bad reading — the owner's calibration read-back failed on exactly
        that, 1.8 s after asking. So ask again rather than guess at a sleep.
        """
        import time as _t
        last = None
        for _ in range(tries):
            try:
                # allow_dark: this is the read-back after a BLACK calibration,
                # so the instrument is pointing at open air and the honest
                # answer is exactly zero — which the truncated-reply guard
                # rejects, because over air the two are indistinguishable.
                return self._dev.read_measurement(enforce=False,
                                                  allow_dark=True)
            except Exception as exc:      # noqa: BLE001 — retried below
                last = exc
                _t.sleep(0.4)
        if last is not None:
            raise last
        return None

    def cancel(self) -> None:
        """Stop a wait in progress, so Stop does not block for the timeout."""
        self._cancel = True
        # Nothing will collect a press now. A request left standing here would
        # be the stale one this module refuses to keep.
        self.disarm_trigger()

    def _cancelled(self) -> bool:
        return self._cancel

    def close(self) -> None:
        # Cancel FIRST, then take the lock with a bound. The worker holds this
        # lock for the whole of read_next_measurement, so an unconditional
        # `with self._lock:` here put the GUI thread behind a wait for the
        # operator's button -- the beachball the user hit twice.
        #
        # Closing the transport is NOT an alternative way out: a closed port
        # makes the read raise, and the waiting loop treats "no frame yet" as
        # normal and goes round again. Cancelling is what the loop actually
        # checks.
        self._cancel = True
        self._closed = True
        self.disarm_trigger()
        got = self._lock.acquire(timeout=2.0)
        try:
            dev, self._dev = self._dev, None
        finally:
            if got:
                self._lock.release()
        if not got:
            # The worker is still in a read that did not honour the cancel in
            # time. Close anyway: leaving the port open leaks the instrument
            # and the next session cannot open it.
            log.warning("CR30: reader did not stop within 2 s; "
                        "closing the instrument anyway")
        if dev is not None:
            try:
                dev.close()
            except Exception:             # noqa: BLE001 — teardown only
                log.debug("CR30: close failed", exc_info=True)


#: Every reader that has not been closed yet, so quitting the app can let go of
#: the instrument even if a window forgot to. Weak, so a reader nobody holds is
#: not kept alive by this list.
import weakref as _weakref                                   # noqa: E402
_LIVE_READERS: "_weakref.WeakSet[DeviceReader]" = _weakref.WeakSet()


def close_all_readers() -> int:
    """Close every reader still open. Returns how many held an instrument.

    Connected to the application's quit, so the last path out of ChromIQ also
    disconnects: a CR30 still held over Bluetooth stops advertising, and the
    next program to look for it -- ChromIQ started again, or the phone app --
    would not find it.
    """
    n = 0
    for reader in list(_LIVE_READERS):
        if getattr(reader, "_closed", False):
            continue
        if getattr(reader, "_dev", None) is not None:
            n += 1
        try:
            reader.close()
        except Exception:            # noqa: BLE001 — quitting regardless
            log.debug("CR30: closing a reader at quit failed", exc_info=True)
    if n:
        log.info("CR30: let go of the instrument on the way out")
    return n
