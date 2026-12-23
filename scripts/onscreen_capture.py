#!/usr/bin/env python3
"""Photograph a real window, or say plainly that it could not be done.

CLAUDE.md: a `widget.grab()` render is not a screenshot, and an on-screen run
that cannot open or photograph a window is a FINDING to report, never a silent
fallback. This module exists because a driver found the opposite failure: it
called ``screencapture -R`` on the window's frame rectangle, got back 4.4 MB of
desktop wallpaper, and its own "a real screenshot was taken" check passed on the
file size. The screen was LOCKED. macOS keeps drawing into the window server
while the session is locked, so the window really was there, and every capture
came back as the desktop picture with no window, no menu bar and no dock.

Two guards, because either alone can be fooled:

* ``session_is_locked()`` asks the window server directly. A locked session
  cannot produce a photograph of anything, so the capture is refused before it
  is taken rather than judged afterwards.
* ``capture_window()`` then proves the picture actually contains the window: it
  photographs the same rectangle with the window hidden and requires the two to
  differ. A permission failure, a window on another Space and a window behind
  another application all fail that test; a real photograph passes it.

``CGPreflightScreenCaptureAccess`` is NOT one of the guards. It answered True on
the locked session that produced the wallpaper.
"""
from __future__ import annotations

import ctypes
import functools
import subprocess
import sys
import time
from pathlib import Path


def session_is_locked() -> bool:
    """Whether the login session's screen is locked, per the window server."""
    try:
        cg = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework"
                         "/CoreGraphics")
        cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework"
                         "/CoreFoundation")
        cg.CGSessionCopyCurrentDictionary.restype = ctypes.c_void_p
        cf.CFDictionaryGetValue.restype = ctypes.c_void_p
        cf.CFDictionaryGetValue.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        cf.CFStringCreateWithCString.restype = ctypes.c_void_p
        cf.CFStringCreateWithCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p,
                                                 ctypes.c_uint32]
        cf.CFNumberGetValue.argtypes = [ctypes.c_void_p, ctypes.c_int,
                                        ctypes.c_void_p]
        d = cg.CGSessionCopyCurrentDictionary()
        if not d:
            return False
        key = cf.CFStringCreateWithCString(None, b"CGSSessionScreenIsLocked",
                                           0x08000100)   # kCFStringEncodingUTF8
        v = cf.CFDictionaryGetValue(d, key)
        if not v:
            return False
        out = ctypes.c_int()
        cf.CFNumberGetValue(v, 9, ctypes.byref(out))       # kCFNumberIntType
        return bool(out.value)
    except Exception:                                      # noqa: BLE001
        return False


def wake_the_screen(timeout: float = 6.0) -> tuple[bool, str]:
    """Try to clear a locked screen, and say what happened.

    **A LOCKED SCREEN IS NOT AUTOMATICALLY A BLOCKER, AND ONE ROUND REPORTED IT
    AS ONE.** Basti, 2026-09-13: *"my screen never needs a password to be
    unlocked"*. On a session with no password on the lock, asserting user
    activity dismisses it, and every capture then works. The round that spent a
    morning writing "the screen is locked, so there are no photographs" had the
    fix available the whole time and never tried it. That is also the honest
    explanation for why earlier rounds "managed to unlock the screen" and this
    one did not: nobody unlocked anything, they woke a display that happened to
    be asleep.

    So the order is: ask, WAKE, ask again, and only then give up. When a
    password IS required the wake changes nothing and the caller gets the same
    refusal it always got, with the difference that it has now been earned.

    ``caffeinate -u`` asserts user activity; it does not type anything and it
    cannot defeat a password.
    """
    if not session_is_locked():
        return True, "the screen was not locked"
    try:
        subprocess.run(["caffeinate", "-u", "-t", "1"], timeout=10,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:                                      # noqa: BLE001
        return False, "caffeinate could not be run"
    end = time.time() + timeout
    while time.time() < end:
        if not session_is_locked():
            return True, "the screen was locked and a wake cleared it"
        time.sleep(0.25)
    return False, ("the screen is locked and a wake did NOT clear it, so this "
                   "session wants a password; unlock it by hand")


def display_is_asleep() -> bool:
    """Whether the main display is asleep, per CoreGraphics.

    Basti, 2026-10-02: *"from now on i will make it so my display goes to sleep
    automatically after a while"*. A sleeping display is not a locked session
    (no password here), but the window server may hand back an empty buffer
    for a window on it, which `capture_window` would then refuse as flat."""
    try:
        cg = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework"
                         "/CoreGraphics")
        cg.CGMainDisplayID.restype = ctypes.c_uint32
        cg.CGDisplayIsAsleep.argtypes = [ctypes.c_uint32]
        cg.CGDisplayIsAsleep.restype = ctypes.c_bool
        return bool(cg.CGDisplayIsAsleep(cg.CGMainDisplayID()))
    except Exception:                                      # noqa: BLE001
        return False


def wake_the_display(timeout: float = 6.0) -> tuple[bool, str]:
    """Wake a sleeping display (``caffeinate -u``: asserts user activity, types
    nothing, moves no focus) and wait until CoreGraphics says it is awake."""
    if not display_is_asleep():
        return True, "the display was awake"
    try:
        subprocess.run(["caffeinate", "-u", "-t", "1"], timeout=10,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:                                      # noqa: BLE001
        return False, "caffeinate could not be run"
    end = time.time() + timeout
    while time.time() < end:
        if not display_is_asleep():
            time.sleep(0.5)            # let it draw a frame before we look
            return True, "the display was asleep and a wake cleared it"
        time.sleep(0.25)
    return False, "the display is asleep and a wake did not wake it"


_KEEP_AWAKE = None


def stop_children() -> None:
    """End every process this one started and is still running.

    A driver's real MainWindow starts ``chromiq-chartread`` (on the replay
    instrument, it waits on stdin for the next "swipe" for good). Drivers end
    with ``os._exit`` so a hung event loop cannot keep them alive, and that
    skips every Qt and Python clean-up: the helper was left behind as an
    orphan. Found 2026-10-03, eleven of them alive from five driver runs.
    """
    import os as _os
    me = str(_os.getpid())
    for sig in ("-TERM", "-KILL"):
        try:
            subprocess.run(["pkill", sig, "-P", me], timeout=5,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:                                  # noqa: BLE001
            return
        if sig == "-TERM":
            time.sleep(0.3)


def stop_children_at_exit() -> None:
    """Make this process's ``os._exit`` stop its children first (idempotent).

    Installed by ``capture_screens.build_app``, so every driver that builds its
    app there leaves no helper running, however it ends."""
    import os as _os
    real = _os._exit
    if getattr(real, "_chromiq_stops_children", False):
        return

    def _exit(code=0):
        try:
            stop_children()
        finally:
            real(code)

    _exit._chromiq_stops_children = True
    _os._exit = _exit


def keep_display_awake():
    """Hold macOS's keep-the-display-awake assertion for as long as THIS process
    lives (``caffeinate -d -w <pid>`` ends by itself when the driver exits), so
    Basti's display-sleep setting cannot blank the screen in the middle of a
    driver run, and works as he set it the rest of the time. Idempotent."""
    global _KEEP_AWAKE
    import os as _os
    import sys as _sys
    if _sys.platform != "darwin":
        return None
    if _KEEP_AWAKE is not None and _KEEP_AWAKE.poll() is None:
        return _KEEP_AWAKE
    try:
        _KEEP_AWAKE = subprocess.Popen(["caffeinate", "-d", "-w", str(_os.getpid())],
                                       stdout=subprocess.DEVNULL,
                                       stderr=subprocess.DEVNULL)
    except Exception:                                      # noqa: BLE001
        _KEEP_AWAKE = None
    return _KEEP_AWAKE


def _by_geometry(win, cands: list, slack: float = 24.0):
    """The candidate whose bounds are where *win* says it is, or None.

    Separate from :func:`window_id_for` so a test can drive it with plain
    dictionaries and no window server at all: the fault it fixes is a CHOICE
    between two windows, and a choice can be proved without photographing
    anything.

    ``slack`` is in points and covers the frame shadow and a window the server
    has just finished moving. A match must be the closest candidate AND within
    the slack, so two windows genuinely stacked on the same rectangle still
    fall through to the caller's size rule rather than being guessed at.
    """
    try:
        g = win.frameGeometry()
        want = (float(g.x()), float(g.y()), float(g.width()), float(g.height()))
    except Exception:                                      # noqa: BLE001
        return None
    if want[2] <= 0 or want[3] <= 0:
        return None

    def _off(w) -> float:
        b = w.get("kCGWindowBounds") or {}
        try:
            got = (float(b["X"]), float(b["Y"]),
                   float(b["Width"]), float(b["Height"]))
        except (KeyError, TypeError, ValueError):
            return float("inf")
        return max(abs(a - c) for a, c in zip(want, got))

    best = min(cands, key=_off, default=None)
    return best if best is not None and _off(best) <= slack else None


def window_id_for(win) -> "int | None":
    """The CGWindowID of *win*, found by this process's pid and the title.

    **A WINDOW DOES NOT HAVE TO BE IN FRONT TO BE PHOTOGRAPHED, and requiring
    it to be cost this round its pictures too.** `screencapture -R` copies a
    RECTANGLE of the screen, so anything stacked above the window is what comes
    out, and the guard below correctly refused it: the app's window sat behind
    the terminal that launched it, and the capture was 0 % different from the
    same rectangle with the window hidden. `win.raise_()` cannot fix that on
    macOS, because a process that was never activated cannot bring itself to
    the front.

    `screencapture -l <id>` copies the WINDOW's own buffer instead, so the
    stacking order stops mattering. Returns None when pyobjc is not installed
    or the window cannot be matched, and the caller falls back to the rectangle.
    """
    try:
        import Quartz
    except ImportError:
        return None
    import os as _os
    try:
        title = win.windowTitle()
        pid = _os.getpid()

        def _own(option) -> list:
            infos = Quartz.CGWindowListCopyWindowInfo(
                option | Quartz.kCGWindowListExcludeDesktopElements,
                Quartz.kCGNullWindowID) or []
            return [w for w in infos
                    if int(w.get("kCGWindowOwnerPID", -1)) == pid]

        # ON SCREEN FIRST, THEN ALL, AND THE SECOND HALF IS NOT OPTIONAL.
        # `kCGWindowListOptionOnScreenOnly` lists what the window server is
        # currently compositing, so a window on another Space, or one the
        # display dropped while it slept, is simply absent and this returned
        # None. The caller then fell through to the rectangle route, which
        # cannot photograph an unfocused window and correctly refused: measured
        # 2026-09-13, two of five captures in one run were lost that way, the
        # same two on a re-run. `CGWindowListCreateImage` does not need the
        # window to be composited, so the id is worth having either way.
        import time as _time
        # **A WINDOW JUST SHOWN IS NOT YET WHERE QT SAYS IT IS.** Measured on
        # K2's driver, 2026-09-22: a message box `show()`n 900 ms earlier had
        # no title the window server knew and bounds that did not yet match
        # its `frameGeometry`, so the old fallback took the biggest window this
        # process owns and filed a photograph of the MAIN WINDOW under the
        # popup's name, 3 of 4 times on one run and 0 of 4 on the next. So ask
        # again for up to a second, and then give up rather than guess.
        pick = None
        for _attempt in range(10):
            cands = _own(Quartz.kCGWindowListOptionOnScreenOnly) \
                or _own(Quartz.kCGWindowListOptionAll)
            pick = _pick_window(win, cands, title)
            if pick is not None:
                break
            _time.sleep(0.1)
        return None if pick is None else int(pick["kCGWindowNumber"])
    except Exception:                                      # noqa: BLE001
        return None


def _pick_window(win, cands: list, title: str):
    """Which of this process's windows is *win*, or None when it cannot tell.

    A title the window server knows is trusted, and among several windows
    carrying it the geometry decides, then the size. **With no title match,
    only the geometry may answer.** The old rule fell back to the biggest
    window, which is right for a main window and wrong for every popup whose
    title the server has not been told (macOS gives a `QMessageBox` none), and
    a wrong id photographs a real window, so nothing downstream can see it.
    """
    if not cands:
        return None
    # A Qt app also owns tiny helper windows (tooltips, shadows), so a title
    # match is preferred over the whole list.
    # **AN EMPTY TITLE MATCHES NOTHING (adversary round on 528b7cfc).** On
    # macOS Qt compiles `QMessageBox::setWindowTitle` out, so every message
    # box asks for title "", and "every window whose name is empty" is then
    # every untitled window of the process: a message box behind the one
    # asked for, a sheet, a helper. The size rule then answered for the wrong
    # box, measured on screen. With no title only the geometry may answer.
    named = [w for w in cands
             if title and str(w.get("kCGWindowName") or "") == title]
    # THE GEOMETRY DECIDES BEFORE THE SIZE DOES, AND "biggest" ALONE
    # PHOTOGRAPHED THE WRONG WINDOW FOR AS LONG AS THIS HELPER HAS EXISTED.
    #
    # `ui.tooltip_button.InfoDialog` takes its PARENT's title, so a message
    # box over the Reference values window is also called "Reference
    # values". Both then land in `named`, `max(..., area)` picks the parent
    # because a message box is smaller than the window it covers, and the
    # capture comes back as the window BEHIND the thing it is filed as.
    # Measured on challenge round 31 against the pictures of round 30:
    # `C-said-en-1.png`, `E-stop-said-en-1.png` and `G-zip-said-en-1.png`
    # are all photographs of the parent, greyed out, with the sentence they
    # are named for nowhere in them. Nothing was faked; the helper simply
    # answered a different question.
    #
    # A widget knows where it is, so ask. `frameGeometry` is in logical
    # points and `kCGWindowBounds` is too (both are in the display's
    # points, not device pixels), so they compare directly, with a few
    # points of slack for the shadow and for a window the server has just
    # moved. Only a TITLE match may fall back to the size rule; see the
    # docstring for why no title and no geometry is None.
    exact = _by_geometry(win, named or cands)
    if exact is not None or not named:
        return exact
    return max(named, key=lambda w: (w["kCGWindowBounds"]["Width"]
                                     * w["kCGWindowBounds"]["Height"]))


def _grab_window_id(wid: int, path: Path) -> bool:
    """Photograph one window by id, through Quartz rather than the CLI.

    **`screencapture -l` DOES NOT WORK ON THIS MACHINE AND THE API BEHIND IT
    DOES.** Measured 2026-09-13 on macOS 15.6 (Darwin 24.6.0), Screen Recording
    granted, screen unlocked, on a plain Qt window this process had just
    opened:

    | route | result |
    |---|---|
    | `screencapture -R <the window's rect>` | the DESKTOP PICTURE. The window is not composited on the Space being captured, so the rectangle contains wallpaper, and `capture_window`'s hide/show guard correctly called it 0 % different |
    | `screencapture -l <window id>` | exit 1, *"could not create image from window"* |
    | `CGWindowListCreateImage(..., kCGWindowListOptionIncludingWindow, wid, ...)` | **a 700x528 picture of the window, title bar and all** |

    The CLI is the one thing that fails. CLAUDE.md recorded *"could not create
    image from window"* as a symptom of the missing Screen Recording grant; it
    survives the grant, so it is not that.

    The Quartz route also does not care about stacking or Spaces, which is what
    makes it usable from a driver: the app never has to steal focus, and on
    macOS 15 it cannot anyway (`NSRunningApplication.activateWithOptions_`
    returns True and `isActive` stays False).
    """
    try:
        import Quartz
        from CoreFoundation import (CFURLCreateWithFileSystemPath,
                                    kCFURLPOSIXPathStyle)
    except ImportError:
        return False
    try:
        img = Quartz.CGWindowListCreateImage(
            Quartz.CGRectNull,
            Quartz.kCGWindowListOptionIncludingWindow,
            wid,
            Quartz.kCGWindowImageBoundsIgnoreFraming
            # BEST, NOT NOMINAL. `kCGWindowImageNominalResolution` hands back a
            # 1x picture of a 2x window, so every device pixel in the window is
            # averaged with its neighbour before anyone can look at it. A
            # tester found a one-device-pixel gap along the bottom of a split
            # patch (2026-09-17) that this helper physically could not show:
            # measured on the same window, nominal 560x1028, best 1120x2056,
            # and the offending row is only in the second. Proof of a pixel
            # must be taken at the resolution the pixel exists at.
            | Quartz.kCGWindowImageBestResolution)
        if img is None or Quartz.CGImageGetWidth(img) < 1:
            return False
        url = CFURLCreateWithFileSystemPath(None, str(path),
                                            kCFURLPOSIXPathStyle, False)
        dest = Quartz.CGImageDestinationCreateWithURL(url, "public.png", 1, None)
        if dest is None:
            return False
        Quartz.CGImageDestinationAddImage(dest, img, None)
        if not Quartz.CGImageDestinationFinalize(dest):
            return False
    except Exception:                                      # noqa: BLE001
        return False
    return path.exists() and path.stat().st_size > 0


def _grab_region(rect: str, path: Path) -> bool:
    # AN OFFSCREEN APP HAS NO WINDOW ON ANY SCREEN (4.3.11): the rectangle
    # would be a picture of whatever really is on Basti's screen there.
    try:
        from PyQt6.QtWidgets import QApplication
        if QApplication.platformName() == "offscreen":
            return False
    except Exception:                                      # noqa: BLE001
        pass
    try:
        subprocess.run(["screencapture", "-x", "-R", rect, str(path)],
                       check=True, timeout=30,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:                                      # noqa: BLE001
        return False
    return path.exists() and path.stat().st_size > 0


def _is_one_flat_colour(path: Path) -> bool:
    """True when every sampled pixel of *path* is the same colour.

    **A WINDOW IS NEVER ONE COLOUR, AND A FAILED BUFFER OFTEN IS.** Measured
    2026-09-13: `CGWindowListCreateImage` returned a 960x717 image of pure
    black (mean 0.0) for a real, visible, correctly sized dialog, and the size
    check below waved it through because 960x717 is a plausible window. The
    round that produced it then compared that black rectangle against a good
    capture, got "34.75 % of pixels differ", and filed the pair as proof that
    two scans behaved differently. They did, but not one pixel of that picture
    showed it.

    The same shape as the wallpaper trap the region route already guards, and
    it needs its own guard because the window-id route skips that one: a window
    id cannot return the desktop, so nothing was checking what it DID return.
    """
    from PyQt6.QtGui import QImage
    im = QImage(str(path))
    if im.isNull():
        return True
    first = im.pixel(0, 0)
    for y in range(0, im.height(), 7):
        for x in range(0, im.width(), 7):
            if im.pixel(x, y) != first:
                return False
    return True


def _difference(a: Path, b: Path) -> float:
    """Share of sampled pixels that differ between two captures, 0..1."""
    from PyQt6.QtGui import QImage
    ia, ib = QImage(str(a)), QImage(str(b))
    if ia.isNull() or ib.isNull() or ia.size() != ib.size():
        return 1.0 if not (ia.isNull() or ib.isNull()) else 0.0
    n = diff = 0
    for y in range(0, ia.height(), 4):
        for x in range(0, ia.width(), 4):
            n += 1
            ca, cb = ia.pixel(x, y), ib.pixel(x, y)
            if ca != cb:
                diff += 1
    return diff / n if n else 0.0


def capture_window(win, path: Path, settle: float = 0.6,
                   min_difference: float = 0.25,
                   allow_hide: bool = False) -> tuple[bool, str]:
    """Photograph *win* into *path*. Returns (ok, why-not).

    BY ITS WINDOW ID ONLY, UNLESS *allow_hide* (4.3.11). The screen-rectangle
    fallback needs the window to be the frontmost thing in that rectangle and
    proves the picture by hiding and showing it again; it used to call
    raise_() and activateWindow() first, which took Basti's keyboard. It now
    never raises or activates anything, and runs only when a caller asks for
    it; otherwise a failed window-id capture is reported as a failed capture.

    The caller is expected to REPORT a False at the top of its result. The file
    is not left behind when the capture could not be proved, so a later reader
    cannot mistake wallpaper for evidence.
    """
    from PyQt6.QtWidgets import QApplication
    # ASK, WAKE, ASK AGAIN. See `wake_the_screen`: a lock with no password on
    # it is cleared by asserting user activity, and refusing before trying is
    # what turned one round's proof into a paragraph of excuses.
    if session_is_locked():
        woke, why = wake_the_screen()
        if not woke:
            return False, ("the login session's screen is LOCKED and a wake "
                           f"did not clear it ({why}), so the window server "
                           "hands every capture the desktop picture instead "
                           "of the window; unlock the screen and run again")
    # …AND A SLEEPING DISPLAY IS WOKEN TOO (Basti lets it sleep after a while),
    # and kept awake for the rest of this driver run.
    keep_display_awake()
    if display_is_asleep():
        woke, why = wake_the_display()
        if not woke:
            return False, f"the display is asleep and could not be woken ({why})"
    path.parent.mkdir(parents=True, exist_ok=True)
    # NO raise_() / activateWindow() HERE ANY MORE. Basti, 2026-10-02: *"when
    # i am typing here and you bring the chromiq windows to the front i am
    # sometimes still typing while you make another window get focus"*. The
    # window-id capture below reads the window's own buffer and does not care
    # what is in front of it; only the rectangle fallback needs the window on
    # top, so only that path raises it.
    QApplication.processEvents()
    time.sleep(settle)

    # THE WINDOW'S OWN BUFFER FIRST. `-l` does not care what is stacked above
    # it, so the app does not have to steal focus from whatever launched it,
    # and the hide/show proof below is unnecessary: a window id cannot return
    # the desktop. The size is checked instead, because a minimised or
    # zero-sized window would give a picture of nothing.
    wid = window_id_for(win)
    if wid is not None:
        # THREE TRIES, BECAUSE AN EMPTY BUFFER IS OFTEN JUST AN EARLY ONE.
        # Measured 2026-09-13: on a run that began with the screen locked, two
        # of five captures came back as one flat colour and both succeeded on
        # the next attempt a moment later. The window server has the window;
        # it has not finished painting into the buffer this call reads. So the
        # flat-colour refusal below is a LAST word, not a first one.
        from PyQt6.QtGui import QImage
        for attempt in range(3):
            if attempt:
                QApplication.processEvents()
                time.sleep(0.5)
                # ASK AGAIN WHICH WINDOW IT IS. A native window can be
                # recreated under the same QWidget, and an id that was right
                # a second ago photographs nothing.
                wid = window_id_for(win) or wid
            if not _grab_window_id(wid, path):
                continue
            im = QImage(str(path))
            big = not im.isNull() and im.width() > 200 and im.height() > 200
            # ...AND IT HAS TO HAVE SOMETHING IN IT. See `_is_one_flat_colour`:
            # a plausible size is not a picture, and an empty buffer of the
            # right size was filed as evidence once.
            if big and not _is_one_flat_colour(path):
                return True, ""
            path.unlink(missing_ok=True)

    if not allow_hide:
        # The rectangle fallback proves itself by HIDING the window, and hiding
        # a dialog that is inside exec() ends that exec() as Rejected: the
        # photograph would answer the question; and it only works with the
        # window in front, which no driver may bring about (Basti's keyboard).
        # Off unless asked for: a failed capture is reported as one.
        return False, ("the window could not be captured by its id; the "
                       "screen-rectangle fallback is off (it would have to "
                       "hide the window, and it only works with the window in "
                       "front, which a driver may not bring about)")
    # NEVER raise_() OR activateWindow() HERE (4.3.11): that takes Basti's
    # keyboard. A window that is not in front comes out as what covers it,
    # and the hide/show proof below refuses that picture.
    QApplication.processEvents()
    time.sleep(settle)
    g = win.frameGeometry()
    rect = f"{g.x()},{g.y()},{g.width()},{g.height()}"
    if not _grab_region(rect, path):
        return False, "screencapture refused the window's rectangle"

    # Prove the picture contains the WINDOW and not what is behind it.
    empty = path.with_name(path.stem + "__behind.png")
    win.hide()
    QApplication.processEvents()
    time.sleep(0.35)
    got_empty = _grab_region(rect, empty)
    win.show()
    QApplication.processEvents()
    time.sleep(settle)
    if not got_empty:
        empty.unlink(missing_ok=True)
        return True, ""            # cannot prove it either way; keep the file
    d = _difference(path, empty)
    empty.unlink(missing_ok=True)
    if d < min_difference:
        path.unlink(missing_ok=True)
        return False, (f"the capture is {d:.0%} different from the same "
                       "rectangle with the window HIDDEN, so it is a picture "
                       "of what is behind the window, not of the window")
    return True, ""


class FocusGiveBack:
    """Hand the keyboard back to whoever had it before the driver started.

    Basti, 2026-10-02: while he typed in the terminal, a driver brought a
    ChromIQ window to the front and his keystrokes went into the app. Measured
    the same night on macOS 27.0.1 (J_focus/ in that session's reports):

    * a Qt app started from a terminal becomes the active application as soon
      as its first window shows, whatever the flags: WA_ShowWithoutActivating,
      AA_PluginApplication and the Accessory policy all still took focus;
    * the Prohibited policy keeps focus but the window is then never put on
      screen at all, which breaks the on-screen rule;
    * re-activating the previous app from a background THREAD is refused, and
      macOS handed focus to Finder instead;
    * what works is the cooperative hand-over on the MAIN thread while this
      process is the active one: ``yieldActivationToApplication_`` and then
      ``activateWithOptions_`` on the previous app, back within about 0.3 s.

    Call :meth:`remember` BEFORE the QApplication exists (afterwards the
    frontmost app may already be the driver itself), :meth:`install` once it
    does, and :meth:`give_back` right after showing a window. Every later
    activation (application state goes Active) is handed back too, so a click
    by the user INTO a driven window is bounced as well, which is the point:
    nobody should type into a window a driver is using. Does nothing off
    macOS or without pyobjc.
    """

    def __init__(self):
        self.previous = None
        self.handed_back = 0

    def remember(self) -> "FocusGiveBack":
        try:
            import AppKit
            import os as _os
            front = AppKit.NSWorkspace.sharedWorkspace().frontmostApplication()
            if front is not None and int(front.processIdentifier()) != _os.getpid():
                self.previous = front
        except Exception:          # noqa: BLE001 - no pyobjc / not macOS
            self.previous = None
        return self

    def install(self, app) -> "FocusGiveBack":
        if self.previous is not None:
            from PyQt6.QtCore import QTimer
            app.applicationStateChanged.connect(self._state_changed)
            # …AND A POLL, because Qt does not always say so: macOS can make
            # the app active a second or two after its window shows, while
            # Qt's own state already reads Active, so no signal comes. Measured:
            # focus stayed with ChromIQ for 2 s with only the signal. The poll
            # runs on the main thread (the hand-over only works there) and does
            # nothing while another app is in front.
            self._poll = QTimer(app)
            self._poll.setInterval(50)
            self._poll.timeout.connect(self.give_back)
            self._poll.start()
        return self

    def _state_changed(self, state) -> None:
        from PyQt6.QtCore import Qt
        if state == Qt.ApplicationState.ApplicationActive:
            self.give_back()

    def give_back(self) -> bool:
        if self.previous is None:
            return False
        try:
            import AppKit
            import os as _os
            front = AppKit.NSWorkspace.sharedWorkspace().frontmostApplication()
            if front is None or int(front.processIdentifier()) != _os.getpid():
                return False             # not ours to hand over
            try:
                AppKit.NSApp.yieldActivationToApplication_(self.previous)
            except Exception:      # noqa: BLE001 - before macOS 14
                pass
            ok = bool(self.previous.activateWithOptions_(0))
            self.handed_back += ok
            return ok
        except Exception:          # noqa: BLE001
            return False


# -- buttons in every language ------------------------------------------------
def _norm_label(text: str) -> str:
    """A button's text as a user reads it: no mnemonic '&', no trailing
    ellipsis, no surrounding blanks, case-blind, and a label wrapped onto
    two lines (`rewrap_button_label`) read as one line."""
    t = " ".join((text or "").replace("&", "").split())
    for tail in ("…", "..."):
        if t.endswith(tail):
            t = t[: -len(tail)].rstrip()
    return t.casefold()


def label_variants(english: str) -> set[str]:
    """Every way the button labelled *english* can read in the running app.

    A driver names a button in English; in a German drive the same button says
    ``tr("Cancel")`` = "Abbrechen", and a Qt standard button is translated by
    Qt's own translator. The first German drives clicked nothing because they
    looked for "Cancel" (round B, 2026-09-22). Returned normalised (see
    :func:`_norm_label`)."""
    out = {_norm_label(english)}
    try:
        from core.i18n import tr
        out.add(_norm_label(tr(english)))
    except Exception:              # noqa: BLE001 - no catalogue: English only
        pass
    try:
        from PyQt6.QtCore import QCoreApplication
        for ctx in ("QPlatformTheme", "QDialogButtonBox", "QMessageBox",
                    "QFileDialog"):
            out.add(_norm_label(QCoreApplication.translate(ctx, english)))
    except Exception:              # noqa: BLE001
        pass
    out.discard("")
    return out


def label_matches(text: str, english: str, *, exact: bool = True) -> bool:
    """Does a button reading *text* carry the label *english* in the language
    the app is running in? ``exact=False`` accepts the label as a part of the
    text ("Save" finds "Save report as PDF")."""
    have = _norm_label(text)
    if not have:
        return False
    for want in label_variants(english):
        if have == want or (not exact and want in have):
            return True
    return False


def find_button(widget, english: str, *, exact: bool = True):
    """The visible button in *widget* labelled *english*, in any language.
    Exact matches win over partial ones; None when there is none."""
    from PyQt6.QtWidgets import QAbstractButton
    buttons = [b for b in widget.findChildren(QAbstractButton)
               if b.isVisible() and b.text().strip()]
    for b in buttons:
        if label_matches(b.text(), english, exact=True):
            return b
    if not exact:
        for b in buttons:
            if label_matches(b.text(), english, exact=False):
                return b
    return None


# -- no other application is ever started by a driver -------------------------
#: Every URL or path a driver's app tried to hand to another application,
#: in order. ``block_external_apps`` fills it; a drive writes it to its folder.
EXTERNAL_OPENS: list[str] = []
_EXTERNAL_LOG = None


def _record_external(what: str) -> None:
    EXTERNAL_OPENS.append(what)
    try:
        from core.logger import get_logger
        get_logger("driver").info("driver: NOT opened in another app: %s", what)
    except Exception:              # noqa: BLE001
        pass
    if _EXTERNAL_LOG is not None:
        try:
            with open(_EXTERNAL_LOG, "a", encoding="utf-8") as f:
                f.write(time.strftime("%H:%M:%S ") + what + "\n")
        except OSError:
            pass


#: The programs that only bring another application (or a folder window) to
#: the screen. `core/reveal_file.py` and `ui/licences.py` start them as a
#: subprocess, `core/preset_store.py` through ``os.system``; Zadig is the
#: Windows driver tool `core/usb_driver_installer.py` starts. ArgyllCMS and
#: ChromIQ's helpers are never in this list.
OPENER_PROGRAMS = frozenset({"open", "xdg-open", "explorer", "zadig"})


def opener_program(cmd) -> str:
    """The name of the opener *cmd* (a list or a command line) starts, or ""."""
    if isinstance(cmd, (list, tuple)):
        first = str(cmd[0]) if cmd else ""
    elif isinstance(cmd, bytes):
        first = cmd.decode("utf-8", "replace")
    else:
        first = str(cmd or "")
    if not isinstance(cmd, (list, tuple, Path)):
        first = first.lstrip()              # a command line: its first word
        if first[:1] in ("'", '"'):
            first = first[1:].split(first[0], 1)[0]
        else:
            first = first.split(None, 1)[0] if first else ""
    name = first.replace("\\", "/").rsplit("/", 1)[-1].lower()
    if name.endswith(".exe"):
        name = name[:-4]
    return name if name in OPENER_PROGRAMS else ""


#: What `block_external_apps` replaced, for `unblock_external_apps`.
_REAL_OPENERS: dict = {}


def unblock_external_apps() -> bool:
    """Put back every opener `block_external_apps` replaced. A driver
    process never needs it (the block lasts until it exits); the suite does,
    so one test's block cannot reach the rest of the worker. Returns True
    when something was restored."""
    if not _REAL_OPENERS:
        return False
    import os as _os
    import webbrowser
    from PyQt6.QtGui import QDesktopServices
    real = dict(_REAL_OPENERS)
    _REAL_OPENERS.clear()
    if real["openUrl"] is not None:
        QDesktopServices.openUrl = real["openUrl"]
    else:
        del QDesktopServices.openUrl
    webbrowser.open = real["open"]
    webbrowser.open_new = real["open_new"]
    webbrowser.open_new_tab = real["open_new_tab"]
    _os.system = real["system"]
    subprocess.Popen.__init__ = real["popen_init"]
    if real["startfile"] is not None:
        _os.startfile = real["startfile"]
    return True


def block_external_apps(log_file: "Path | None" = None) -> bool:
    """Stop the app under a driver from opening anything in ANOTHER app.

    "Open report", "Reveal folder", the release page, the bug-report link:
    each hands a URL or a folder to Preview, Finder or the browser, which then
    comes up on Basti's screen, takes his keyboard and stays behind after the
    drive (agent 22, 2026-10-22, patched it per script). Every opener the app
    uses is replaced by a recorder: ``QDesktopServices.openUrl``,
    ``webbrowser.open``/``open_new``/``open_new_tab``, ``os.startfile``, and
    ``os.system`` and ``subprocess`` where they start one of
    :data:`OPENER_PROGRAMS` (4.3.123: "Show the log file" runs ``open -R`` as a
    subprocess and put Finder windows on his screen). Every other program,
    ArgyllCMS included, starts as before. The URL or path is kept in
    :data:`EXTERNAL_OPENS`, written to the log and, with *log_file*, to that
    file; the call answers "done", as the real one would. Idempotent; returns
    True when it installed the block this time."""
    global _EXTERNAL_LOG
    if log_file is not None:
        _EXTERNAL_LOG = Path(log_file)
    import os as _os
    import webbrowser
    from PyQt6.QtGui import QDesktopServices
    if getattr(QDesktopServices.openUrl, "_chromiq_blocked", False):
        return False

    def _open_url(url, *a, **k):
        try:
            text = url.toString()
        except Exception:          # noqa: BLE001
            text = str(url)
        _record_external(f"QDesktopServices.openUrl {text}")
        return True

    def _web(url, *a, **k):
        _record_external(f"webbrowser.open {url}")
        return True

    real_system = _os.system

    def _system(cmd):
        if opener_program(cmd):
            _record_external(f"os.system {cmd}")
            return 0
        return real_system(cmd)

    def _startfile(path, *a, **k):
        _record_external(f"os.startfile {path}")

    real_init = subprocess.Popen.__init__

    # The class's own __init__, not a subclass in its place: it also covers
    # `subprocess.run` and a module that imported `Popen` by name.
    @functools.wraps(real_init)
    def _popen_init(self, args, *a, **k):
        if opener_program(args) or opener_program(k.get("executable")):
            _record_external("subprocess " + (
                args if isinstance(args, str) else
                " ".join(str(x) for x in args)
                if isinstance(args, (list, tuple)) else str(args)))
            # a program that ends at once and well stands in for it, so the
            # caller gets a real process object
            args = [sys.executable, "-I", "-S", "-c", ""]
            k.pop("shell", None)
            k.pop("executable", None)
        return real_init(self, args, *a, **k)

    for fn in (_open_url, _web, _system, _startfile, _popen_init):
        fn._chromiq_blocked = True
    _REAL_OPENERS.update(
        # the raw class attribute, not `QDesktopServices.openUrl`: that is
        # a new bound object on every access, and the class's own entry is
        # what the block below overwrites
        openUrl=QDesktopServices.__dict__.get("openUrl"),
        open=webbrowser.open,
        open_new=webbrowser.open_new, open_new_tab=webbrowser.open_new_tab,
        system=_os.system, startfile=getattr(_os, "startfile", None),
        popen_init=real_init)
    QDesktopServices.openUrl = _open_url
    webbrowser.open = webbrowser.open_new = webbrowser.open_new_tab = _web
    _os.system = _system
    subprocess.Popen.__init__ = _popen_init
    if hasattr(_os, "startfile"):          # Windows only
        _os.startfile = _startfile
    return True


class PopupWatchdog:
    """Notice every pop-up a driver runs into, record it, and keep the run moving.

    Basti, 2026-10-02: *"the drivers that either you or your agents are
    creating get stuck at some pop ups. would be nice if they could recognize
    this"*. A driver clicks something, the app answers with a question nobody
    scripted (a confirmation, a warning, a file dialog), and ``exec()`` sits
    there for ever with the driver's own code waiting behind it.

    A timer in the driver's process looks every ``interval_ms`` for a MODAL
    window: ``QApplication.activeModalWidget()`` plus any visible top-level
    ``QMessageBox``. Qt keeps delivering timer events inside a dialog's
    ``exec()``, so this runs even while the driver is blocked.

    **QUESTIONS ARE ANSWERED AT ONCE, AND NOTHING STAYS UP FOR EVER.** A
    message box, an input box and a file dialog are questions, dismissed after
    ``grace_s``. Any other modal window (the Measurement Report window,
    Preferences, the patch-set editor) is a WORKING window, which a driver
    usually opened on purpose: the first version closed the Measurement Report
    window two seconds after a driver opened it (challenge of 2026-10-02,
    F_challenge_182), so a working window gets ``window_grace_s`` (20 s) for
    the driver to :meth:`claim` it (``userdrive.Drive.top_dialog`` does) or to
    match an :meth:`expect_window` rule. An unclaimed one is then closed the
    same safe way as a question. Before 4.3.11 it was left open for good, and
    four drivers in one day (2026-10-23) left a window hanging on Basti's
    screen. ``dismiss_windows=True`` closes working windows after ``grace_s``
    like questions.

    **HOW A WINDOW IS CLOSED.** Escape first, which is a QMessageBox's own
    Escape answer (Cancel, Stop, Keep) or a dialog's reject(); a box with no
    Escape answer, or whose Escape answer is an Accept, Apply, Yes or
    Destructive button (Qt makes a lone button the Escape answer whatever it
    says), gets reject(), which every question in the app reads as "do
    nothing". No button with one of those roles is ever pressed. If the
    window is still up ``retry_s`` later (a window whose reject() asks a
    question of its own, such as the spot-read window with readings, keeps
    itself open when that question is answered Cancel) it is ended with
    ``QDialog.done(Rejected)``, which hides it WITHOUT running its own
    reject() or closeEvent(): the question is never asked, so **the driven
    app may discard unsaved readings, and whatever that reject() would have
    released stays held (the spot-read window leaves the replay instrument
    held; Preferences keeps a previewed theme)**. That is acceptable only
    because everything under a driver is sandboxed; the watchdog is never
    imported by the app. All of this is logged.

    **ONE WATCHDOG AT A TIME.** ``userdrive.Drive`` starts one; a driver that
    starts its own as well (most did before 4.3.11) takes over, and the older
    one waits until the newer one is stopped.

    For each pop-up it writes title, text and buttons to ``popups.log`` in
    ``report_dir`` and, with ``photograph=True``, a picture of it. Then:

    * a matching ``expect(pattern, button)`` rule answers it at once, which is
      how a driver says "this question is part of the scenario";
    * otherwise, after ``grace_s`` seconds, the policy decides: ``"dismiss"``
      (the default) presses the dialog's own Escape/Cancel answer, ``"report"``
      (an explicit opt-in: it can leave a window on screen) leaves it open and
      logs ``STUCK`` every 10 s, ``"fail"`` dismisses it and sets
      :attr:`unexpected`, so the driver can refuse to call its run a pass.

    Dismissing is never the same as passing: every unscripted pop-up is in
    :attr:`events` with ``"unexpected": True`` and belongs in the round's
    report. A native file dialog on macOS is a ``QFileDialog`` to Qt, so it is
    caught and rejected the same way.

    Usage::

        dog = PopupWatchdog(report_dir, photograph=True)
        dog.expect(r"Create a new report or update", "Create new")
        dog.start()
        ... drive the app ...
        dog.stop()
        if dog.unexpected_events(): report them at the top of REPORT.md
    """

    #: Watchdogs that are running, oldest first. Only the newest acts.
    _live: list = []

    def __init__(self, report_dir: "Path | None" = None, *,
                 policy: str = "dismiss", grace_s: float = 1.5,
                 interval_ms: int = 400, photograph: bool = False,
                 dismiss_windows: bool = False, window_grace_s: float = 20.0,
                 retry_s: float = 5.0, log=print):
        if policy not in ("dismiss", "report", "fail"):
            raise ValueError(f"unknown policy {policy!r}")
        self.report_dir = Path(report_dir) if report_dir else None
        self.policy, self.grace_s = policy, grace_s
        self.interval_ms, self.photograph, self._log = interval_ms, photograph, log
        self.dismiss_windows = dismiss_windows
        self.window_grace_s, self.retry_s = window_grace_s, retry_s
        self.rules: list[tuple] = []
        #: Regular expressions naming working windows the driver uses.
        self.window_rules: list = []
        #: id(widget) -> widget, for working windows the driver claimed. The
        #: widget is held so its id cannot be reused by another window.
        self._claimed: dict[int, object] = {}
        #: id(widget) -> when its dismissal was scheduled.
        self._dismissed_at: dict[int, float] = {}
        self._escalated: set[int] = set()
        self.events: list[dict] = []
        self.unexpected = False
        #: id(widget) -> (widget, first seen). Holding the widget keeps its id
        #: from being reused by a NEW box while this one is remembered.
        self._first_seen: dict[int, tuple] = {}
        self._last_stuck_note: dict[int, float] = {}
        self._event_for: dict[int, dict] = {}
        self._rule_for: dict[int, tuple] = {}
        self._answered: set[int] = set()
        #: Pop-ups a dismissal is already scheduled for. Once is enough: while
        #: the dismissal's own handler runs (it may ask a second question) the
        #: first pop-up is still visible, and dismissing it again every tick
        #: pressed Cancel over and over, each press asking again.
        self._dismissed: set[int] = set()
        self._timer = None
        #: Deferred answers and dismissals not yet run; `stop` cancels them.
        self._pending: list = []

    # -- the driver's side ----------------------------------------------------
    def expect(self, pattern: str, button: str) -> "PopupWatchdog":
        """Answer a pop-up whose title or text matches *pattern* (a regular
        expression, case-insensitive) by pressing the button labelled
        *button* (ampersands ignored, case-insensitive)."""
        import re
        self.rules.append((re.compile(pattern, re.I | re.S), button))
        return self

    def expect_window(self, pattern: str) -> "PopupWatchdog":
        """A WORKING window whose title or class name matches *pattern* is the
        driver's: it is never closed by this watchdog (the drive's own time
        limit still ends a run that hangs in it)."""
        import re
        self.window_rules.append(re.compile(pattern, re.I | re.S))
        return self

    def claim(self, w) -> None:
        """*w* is a window the driver is working in: leave it open."""
        if w is not None:
            self._claimed[id(w)] = w

    def is_claimed(self, w) -> bool:
        if self._claimed.get(id(w)) is w:
            return True
        return any(r.search(w.windowTitle()) or r.search(type(w).__name__)
                   for r in self.window_rules)

    def start(self) -> "PopupWatchdog":
        from PyQt6.QtCore import QTimer
        self._timer = QTimer()
        self._timer.setInterval(self.interval_ms)
        self._timer.timeout.connect(self._tick)       # a bound method, never a lambda
        self._timer.start()
        PopupWatchdog._live.append(self)
        return self

    def stop(self) -> None:
        """Stop looking and cancel every answer still queued. Safe to call
        twice; a stopped watchdog does nothing more, ever."""
        while self in PopupWatchdog._live:
            PopupWatchdog._live.remove(self)
        if self._timer is not None:
            self._timer.stop()
            self._timer.deleteLater()
            self._timer = None
        for t in self._pending:
            t.stop()
        self._pending = []

    @classmethod
    def stop_all(cls) -> list:
        """Stop every watchdog still running; returns them. For a harness
        that must leave nothing behind (the suite's guard after each test):
        a watchdog nobody stopped keeps acting on the windows that come
        after it, in whatever runs next in the same process."""
        stopped = list(cls._live)
        for dog in stopped:
            dog.stop()
        return stopped

    def _defer(self, ms: int, fn) -> None:
        """Run *fn* after *ms* on a timer `stop` can cancel."""
        from PyQt6.QtCore import QTimer
        self._pending = [t for t in self._pending if t.isActive()]
        t = QTimer()
        t.setSingleShot(True)
        t.timeout.connect(fn)
        t.start(int(ms))
        self._pending.append(t)

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.stop()
        return False

    def unexpected_events(self) -> list[dict]:
        return [e for e in self.events if e["unexpected"]]

    # -- what it looks at -----------------------------------------------------
    @staticmethod
    def _popups() -> list:
        from PyQt6.QtCore import Qt
        from PyQt6.QtWidgets import QApplication, QDialog, QMessageBox
        found = []
        modal = QApplication.activeModalWidget()
        if modal is not None and modal.isVisible():
            found.append(modal)
        for w in QApplication.topLevelWidgets():
            if w in found or not w.isVisible():
                continue
            # A modal UNDER the active one is still remembered (with its
            # age and its dismissal), or it would be forgotten whenever its
            # own question is in front and dismissed again each time.
            if isinstance(w, QMessageBox) or (
                    isinstance(w, QDialog) and w.windowModality()
                    != Qt.WindowModality.NonModal):
                found.append(w)
        return found

    @staticmethod
    def _under_another_modal(w) -> bool:
        from PyQt6.QtCore import Qt
        from PyQt6.QtWidgets import QApplication
        top = QApplication.activeModalWidget()
        return (top is not None and top is not w and top.isVisible()
                and w.windowModality() != Qt.WindowModality.NonModal)

    @staticmethod
    def _buttons(w) -> list:
        from PyQt6.QtWidgets import QAbstractButton
        return [b for b in w.findChildren(QAbstractButton)
                if b.isVisible() and b.text().strip()]

    @classmethod
    def describe(cls, w) -> dict:
        from PyQt6.QtWidgets import QLabel, QMessageBox
        if isinstance(w, QMessageBox):
            text = "\n".join(t for t in (w.text(), w.informativeText()) if t)
        else:
            text = "\n".join(l.text() for l in w.findChildren(QLabel)
                             if l.isVisible() and l.text().strip())
        return {"class": type(w).__name__, "title": w.windowTitle(),
                "text": text[:1200],
                "buttons": [b.text().replace("&", "") for b in cls._buttons(w)]}

    #: Widgets that make a dialog a WORKING window rather than a question.
    _WORKING_WIDGETS = ("QTabWidget", "QAbstractItemView", "QComboBox",
                        "QLineEdit", "QAbstractSpinBox", "QTextEdit",
                        "QPlainTextEdit", "QWebEngineView", "QGraphicsView")

    @classmethod
    def is_question(cls, w) -> bool:
        """A pop-up that asks something, as opposed to a working window.

        Message, input and file dialogs always are. A plain modal QDialog is
        one too when it holds nothing to work with (no tabs, lists, tables,
        combo boxes, input fields, editors or web views) and at most four
        buttons: ChromIQ's own "Strip Read Quickly" is a QDialog, and the first
        watchdog left it hanging (review K_review_beta1). The Measurement Report
        window, Preferences and the patch-set editor all hold working widgets."""
        from PyQt6.QtWidgets import (QDialog, QFileDialog, QInputDialog,
                                     QMessageBox, QPushButton, QWidget)
        if isinstance(w, (QMessageBox, QInputDialog, QFileDialog)):
            return True
        if not isinstance(w, QDialog):
            return False
        for child in w.findChildren(QWidget):
            if not child.isVisible():
                continue
            names = {k.__name__ for k in type(child).__mro__}
            if names & set(cls._WORKING_WIDGETS):
                return False
        buttons = [b for b in w.findChildren(QPushButton) if b.isVisible()]
        return 0 < len(buttons) <= 4

    # -- what it does ---------------------------------------------------------
    def _find_button(self, w, label: str):
        """The button labelled *label* (English) in whatever language the app
        runs in: "Cancel" finds "Abbrechen" in a German drive."""
        for b in self._buttons(w):
            if label_matches(b.text(), label):
                return b
        return None

    @staticmethod
    def _escape_target(box):
        """The button the Escape key presses in the QMessageBox *box*, as Qt
        decides it (QMessageBoxPrivate::detectEscapeButton): the one set with
        setEscapeButton, else Cancel, else the ONLY button, else the one
        RejectRole button, else the one NoRole button. None when Escape
        presses nothing."""
        from PyQt6.QtWidgets import QMessageBox
        if box.escapeButton() is not None:
            return box.escapeButton()
        cancel = box.button(QMessageBox.StandardButton.Cancel)
        if cancel is not None:
            return cancel
        buttons = list(box.buttons())
        if len(buttons) == 1:
            return buttons[0]
        for role in (QMessageBox.ButtonRole.RejectRole,
                     QMessageBox.ButtonRole.NoRole):
            hits = [b for b in buttons if box.buttonRole(b) == role]
            if len(hits) == 1:
                return hits[0]
        return None

    def _dismiss(self, w) -> str:
        """Dismiss *w* from a ZERO-DELAY timer, never inside this tick: a
        dismissal that opens another question would otherwise run that
        question's exec() inside the watchdog's own timer slot, and nothing
        could look at it until it closed (review K_review_beta1)."""
        from PyQt6.QtCore import QEvent, Qt, QTimer
        from PyQt6.QtGui import QKeyEvent
        from PyQt6.QtWidgets import QApplication, QDialog, QMessageBox
        if isinstance(w, QMessageBox):
            # NEVER A YES, ACCEPT, APPLY OR DESTRUCTIVE ANSWER (review 36).
            # Escape presses the box's Escape answer, and Qt makes a box's
            # ONLY button its Escape answer whatever it says: a lone "Delete
            # everything" was pressed by the Escape below. Such a box is
            # closed with reject() instead: no answer at all.
            target = PopupWatchdog._escape_target(w)
            if target is not None and w.buttonRole(target) in (
                    QMessageBox.ButtonRole.AcceptRole,
                    QMessageBox.ButtonRole.YesRole,
                    QMessageBox.ButtonRole.ApplyRole,
                    QMessageBox.ButtonRole.DestructiveRole):
                label = target.text().replace("&", "")

                def _no_answer(w=w):
                    from PyQt6 import sip
                    if not sip.isdeleted(w) and w.isVisible():
                        w.reject()
                self._defer(0, _no_answer)
                return (f"closed it with no answer (its Escape answer "
                        f"'{label}' is not a safe one)")
        if isinstance(w, QMessageBox) and w.escapeButton() is not None:
            label = w.escapeButton().text().replace("&", "")
            self._defer(0, w.escapeButton().click)
            return f"pressed its Escape answer '{label}'"
        if isinstance(w, QDialog):
            # A REAL Escape key, never reject(): a QMessageBox finds its own
            # Escape answer (Cancel, Stop) only when the key arrives, and
            # reject() from code leaves it with no answer at all, which
            # "Stuck Print Jobs" once read as "print" (review P_review2_beta1
            # W-1). A plain QDialog's Escape is its reject(), as for a user.
            #
            # A QMessageBox with NO Escape answer (only Accept/Destructive
            # buttons, say "Save" + "Discard") ignores the key and stays open,
            # and the watchdog dismisses a pop-up only once, so the driver
            # hung behind it (review T_review_beta2). Such a box is closed
            # with reject() after a grace period: no answer, which every
            # question in the app reads as "do nothing".
            def _fallback(w=w):
                from PyQt6 import sip
                if not sip.isdeleted(w) and w.isVisible():
                    w.reject()

            def _press(w=w):
                for kind in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
                    QApplication.sendEvent(w, QKeyEvent(
                        kind, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier))
                if isinstance(w, QMessageBox):
                    self._defer(1000, _fallback)
            self._defer(0, _press)
            return "pressed Escape"
        self._defer(0, w.close)
        return "closed it"

    def _note(self, line: str) -> None:
        self._log(f"[popup] {line}")
        if self.report_dir is not None:
            self.report_dir.mkdir(parents=True, exist_ok=True)
            with open(self.report_dir / "popups.log", "a", encoding="utf-8") as f:
                f.write(time.strftime("%H:%M:%S ") + line + "\n")

    def _tick(self) -> None:
        if PopupWatchdog._live and PopupWatchdog._live[-1] is not self:
            return                    # a newer watchdog is in charge
        now = time.monotonic()
        live = self._popups()
        alive_ids = {id(w) for w in live}
        for gone in [k for k, (held, _t) in self._first_seen.items()
                     if k not in alive_ids or not any(w is held for w in live)]:
            self._first_seen.pop(gone, None)
            self._last_stuck_note.pop(gone, None)
            self._event_for.pop(gone, None)
            self._rule_for.pop(gone, None)
            self._answered.discard(gone)
            self._dismissed.discard(gone)
            self._dismissed_at.pop(gone, None)
            self._escalated.discard(gone)
        for w in live:
            try:
                self._look_at(w, now)
            except RuntimeError as exc:     # deleted under us between ticks
                self._note(f"  a pop-up went away while being looked at ({exc})")

    def _look_at(self, w, now: float) -> None:
        from PyQt6.QtCore import QTimer
        key = id(w)
        if key not in self._first_seen:
            self._first_sight(w, key, now)
        event = self._event_for[key]
        age = now - self._first_seen[key][1]
        if self._under_another_modal(w):
            return            # the window in front of it gets its turn first
        rule = self._rule_for.get(key)
        if rule is not None and key not in self._answered:
            button = self._find_button(w, rule[1])
            if button is not None:
                # DEFERRED, not clicked inside this tick: an answer that opens
                # a second question would otherwise run that question's exec()
                # inside this timer slot, and the watchdog could not look at
                # it until it closed (challenge G, 2026-10-02).
                self._answered.add(key)
                self._defer(0, button.click)
                event["action"] = f"answered '{rule[1]}'"
                self._note(f"  {event['action']}")
                return
            if age < self.grace_s:
                return            # a button may still be added; look again
            self._answered.add(key)
            event["action"] = f"EXPECTED BUTTON '{rule[1]}' NOT FOUND"
            event["unexpected"] = True
            self._note(f"  {event['action']}")
        if key in self._answered and rule is not None and event["action"].startswith("answered"):
            return
        if age < self.grace_s:
            return
        if not self.is_question(w) and not self.dismiss_windows:
            # A WORKING WINDOW: the driver's if it says so, else given
            # window_grace_s before it is closed like a question.
            if self.is_claimed(w):
                return
            if age < self.window_grace_s:
                return
            if not event.get("unexpected"):
                event["unexpected"] = True
                self._note(f"  working window '{w.windowTitle()}' "
                           f"({type(w).__name__}) unclaimed for {age:.0f} s")
        if self.policy == "report":
            if now - self._last_stuck_note.get(key, 0) >= 10:
                self._last_stuck_note[key] = now
                self._note(f"STUCK on '{w.windowTitle()}' for {age:.0f} s")
            return
        if key in self._dismissed:
            self._escalate(w, key, event, now)
            return
        self._dismissed.add(key)
        self._dismissed_at[key] = now
        action = self._dismiss(w)
        event["action"] = "; ".join(a for a in (event["action"], action) if a)
        if self.policy == "fail":
            self.unexpected = True
        self._note(f"  unscripted, {action}")

    def _escalate(self, w, key: int, event: dict, now: float) -> None:
        """Still up ``retry_s`` after its dismissal, and nothing above it: end
        it with ``done(Rejected)``, once. A pop-up the dismissal itself raised
        is in front and gets its own turn first."""
        from PyQt6.QtCore import QTimer
        from PyQt6.QtWidgets import QApplication, QDialog
        if key in self._escalated:
            return
        if now - self._dismissed_at.get(key, now) < self.retry_s:
            return
        if self._under_another_modal(w):
            return
        self._escalated.add(key)
        if isinstance(w, QDialog):
            def _end(w=w):
                from PyQt6 import sip
                if not sip.isdeleted(w) and w.isVisible():
                    w.done(QDialog.DialogCode.Rejected.value)
            self._defer(0, _end)
            action = "still open, ended with done(Rejected)"
        else:
            self._defer(0, w.hide)
            action = "still open, hidden"
        event["action"] = "; ".join(a for a in (event["action"], action) if a)
        self._note(f"  '{w.windowTitle()}' {action}")

    def _first_sight(self, w, key: int, now: float) -> None:
        info = self.describe(w)
        haystack = f"{info['title']}\n{info['text']}"
        self._first_seen[key] = (w, now)
        rule = next(((p, b) for p, b in self.rules if p.search(haystack)), None)
        if rule is not None:
            self._rule_for[key] = rule
        question = self.is_question(w)
        event = dict(info, kind="question" if question else "window",
                     unexpected=rule is None and question, action="")
        if not question and self.is_claimed(w):
            event["claimed"] = True
        self.events.append(event)
        self._event_for[key] = event
        self._note(f"SEEN {info['class']} '{info['title']}' "
                   f"buttons={info['buttons']} text={info['text'][:300]!r}")
        if self.photograph and self.report_dir is not None:
            shot = self.report_dir / f"popup_{len(self.events):03d}.png"
            ok, why = capture_window(w, shot, allow_hide=False)
            self._note(f"  photo {shot.name}" if ok else f"  NO PHOTO: {why}")
