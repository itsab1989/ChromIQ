"""A small program that gives a colour measuring instrument its USB driver on Windows 11 on ARM,
for people who use ArgyllCMS, or a program that builds on it, without ChromIQ.

One window made by Windows itself (a task dialog), no network, no settings, no log file. Everything
that looks, decides or changes is `core/usb_signed_driver.py`, the very code ChromIQ uses, with the
same table of approved packages and the same refusals. Built by `usb_driver_app.spec` for ARM64.
"""
from __future__ import annotations

import ctypes
import sys
import threading
import time
from pathlib import Path
from typing import NamedTuple

if not getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import usb_signed_driver as signed                     # noqa: E402
from core.usb_signed_driver import Ending as E                   # noqa: E402

signed.no_log_file()

TITLE = "USB driver for measuring instruments"
PAGE = "https://github.com/itsab1989/ChromIQ/blob/master/docs/usb_driver_for_windows_on_arm.md"
INSTALL, REMOVE, AGAIN, CLOSE = 101, 102, 103, 2      # 2 = IDCANCEL: Esc and the X
CHROMIQ = "https://itsab1989.github.io/ChromIQ/"
FOOTER = (f'<a href="{PAGE}">Help and questions</a>. From the makers of '
          f'<a href="{CHROMIQ}">ChromIQ</a>, a free app for making printer profiles with '
          "ArgyllCMS. Not made or checked by the authors of ArgyllCMS, "
          "libusb-win32 or your instrument.")


class Page(NamedTuple):
    """What one showing of the window says."""
    head: str
    text: str
    buttons: "tuple[tuple[int, str], ...]" = ()
    choices: "tuple[str, ...]" = ()


def state_words(look) -> str:
    """The state of one instrument in a few words."""
    if look.ending is E.ALREADY:
        return "driver installed"
    if look.ending is E.READY and look.has is not None:
        return "driver installed, an older version"
    return {E.READY: "no driver yet", E.OTHER_LIBUSB0: "works with another driver",
            E.OTHER_DRIVER: "has another driver", E.OTHER_PACKAGE: "another driver is in the way",
            E.NOT_RUNNING: "driver installed, but it does not run",
            E.SEVERAL: "connected more than once",
            E.NEWER_THERE: "a newer driver is there"}.get(look.ending, "not clear")


def explain(name: str, look) -> str:
    """What the person can do about one instrument."""
    end, other = look.ending, look.other or "libusb0"
    if end is E.ALREADY:
        works = (f"The {name} has the driver. You can use it with ArgyllCMS, or with a program that "
                 "builds on it.\n\n")
        if look.stop is not None:
            return works + _why_kept(look)
        return (f"{works}Remove driver takes the driver away from this instrument again, "
                "for example because you want to use the maker's own software.")
    if end is E.READY and look.has is not None:
        return (f"The {name} has this driver in an older version. If it works, you do not have to "
                "do anything. All instruments with this driver share one driver file, so the "
                "others change with it.")
    if end is E.READY:
        version = signed.APPROVED_PACKAGES[0].version
        blue = ("Before that, Windows may show its blue window (Windows protected your PC) once "
                "more. Click More info in it and then Run anyway. "
                if signed.program_marked_as_downloaded() else "")
        moves = ("\n\nAnother instrument on this computer uses an older version of this driver. It "
                 f"changes to version {version} too, because all instruments with this driver "
                 "share one driver file." if look.moves else "")
        return ("Click Install driver. Windows asks for your permission. It calls the publisher "
                "of this program unknown, because the program is not signed. "
                f"{blue}The driver itself is signed by Microsoft (libusb-win32 {version}): "
                "please leave Secure Boot on, and you do not need Windows' "
                f"test mode.{moves}\n\nWhile the instrument has this "
                "driver, its maker's own software will probably not find it. You can remove the "
                "driver here again.\n\nTested so far, on Windows 11 on ARM in a virtual machine: a real "
                "X-Rite i1Studio with the version of the driver before this one "
                f"({signed.APPROVED_PACKAGES[1].version}), and version {version} with simulated "
                "instruments only. We expect other instruments to work too, but have not tried "
                "them.")
    if end is E.OTHER_LIBUSB0:
        return (f"The {name} already works with another driver that ArgyllCMS can use ({other}). "
                "Please keep it. This program changes nothing here, because Windows on ARM may not "
                "accept that driver a second time once it is gone.")
    if end is E.OTHER_PACKAGE:
        return (f"This computer already has another driver with the same name, libusb0 ({other}). "
                "Windows keeps only one driver file of that name for all instruments, so this "
                "program changes nothing. If one of your instruments works with the other driver, "
                "please keep it. If not, the help page says how to remove it.")
    if end is E.OTHER_DRIVER:
        return (f"The {name} has another driver at the moment ({other}), for example the one of "
                "its maker's software. This program does not replace it, because Windows on ARM may not "
                "accept it a second time once it is gone. The help page says how to remove it "
                "yourself, if you are sure that you do not need it.")
    if end is E.NOT_RUNNING:
        return (f"The {name} has the right driver, but Windows does not run it at the moment. "
                "Unplug the instrument, plug it in again and click Check again. If that does not "
                "help, restart the computer.")
    if end is E.SEVERAL:
        return (f"More than one {name} is connected. Please leave only one of them connected and "
                "click Check again.")
    if end is E.NEWER_THERE:
        return ("This computer already has a newer version of this driver. This program does not "
                "go back to an older one. Please look on the help page for a newer version.")
    return (f"This program could not find out which driver the {name} has, so it changes nothing. "
            "Unplug the instrument, plug it in again and click Check again.")


def _why_kept(look) -> str:
    """Why Remove driver is not offered (`Look.stop`)."""
    there = (f"another driver with the same name, libusb0 ({look.other}), is on this computer too"
             if look.stop is E.OTHER_PACKAGE else
             "a newer version of this driver is on this computer too")
    return (f"This program does not offer to remove the driver now, because {there}. After that it "
            "could not install the driver again, and a driver that works would be gone.")


def overview(found, chosen: int = 0) -> Page:
    """The main window for the *found* instruments (`signed.instruments`)."""
    again = (AGAIN, "Check again")
    if not found:
        return Page("No instrument found",
                    "Connect your measuring instrument with its USB cable, close other measuring "
                    "programs and click Check again.\n\nSome instruments need no driver from here "
                    "and are not listed: the i1Display Pro, the ColorMunki Display, the Huey and "
                    "the ColorHug, and instruments with a serial connection.", (again,))
    chosen = min(chosen, len(found) - 1)
    f, names = found[chosen], tuple(f"{x.name}: {state_words(x.look)}" for x in found)
    buttons = [again]
    if f.look.removable:
        buttons.insert(0, (REMOVE, "Remove driver"))
    if f.look.ending is E.READY:
        buttons.insert(0, (INSTALL, "Install driver"))
    return Page(names[0] if len(found) == 1 else "Connected instruments", explain(f.name, f.look),
                tuple(buttons), names if len(found) > 1 else ())


def result(action: int, ending: "E | None", error: int = 0, attempt=None) -> Page:
    """The window after an action. *ending* is None when our own half gave no answer; *attempt* is
    then what was seen (`core.usb_driver_installer.InstallAttempt`)."""
    from core.usb_driver_installer import InstallAttempt as A
    again, code = ((AGAIN, "Back to the overview"),), ""
    if ending is not None and (error or ending.value):
        code = f"\n\nFor a report: {ending.name.lower()}, Windows error 0x{error:08X}."
    if attempt is A.CANCELLED_AT_PROMPT:
        return Page("Nothing was changed", "You said No, and that is fine.", again)
    if attempt in (A.ELEVATION_REFUSED, A.ELEVATION_FAILED):
        return Page("Nothing was changed",
                    "Windows did not let this program ask for your permission. On a computer that "
                    "belongs to a company or a school, please ask the people who look after it.",
                    again)
    if attempt in (A.STILL_RUNNING, A.LOST_TRACK):
        return Page("Windows is still working on it",
                    "Please leave the instrument connected, wait a few minutes and then look again.",
                    again)
    if ending in (E.DONE, E.ALREADY):
        if action == REMOVE:
            return Page("The driver was removed from your instrument",
                        "Unplug the instrument and plug it in again if you want to use it with its "
                        "maker's software now. The driver package itself stays in Windows. It does "
                        "nothing there by itself, and other instruments may use it.", again)
        return Page("It worked", "Your instrument has the driver. You can use it with ArgyllCMS "
                    "now.\n\nThe driver belongs to the instrument at this USB port. At another "
                    "port you may have to install it once more.", again)
    if ending is E.RESTART:
        return Page("Please restart the computer",
                    "Windows finishes the change only then. Afterwards start this program again: "
                    "it shows whether your instrument has the driver.", again)
    if ending in (E.BAD_PACKAGE, E.NOT_ACCEPTED, E.FAILED_UNCHANGED, E.FAILED_RESTORED):
        why = ("The files of this program are damaged. Please download it again and unpack the "
               "whole folder." if ending is E.BAD_PACKAGE else
               "Restart the computer and try once more. If Windows or a security program blocked "
               "something, please do not switch any protection off for it. Tell us on the help "
               "page instead.")
        return Page("That did not work", f"Your instrument is as it was before. {why}{code}", again)
    if ending in (None, E.UNEXPECTED, E.FAILED_NOT_RESTORED):
        return Page("That did not work",
                    "This program cannot say for sure that your instrument is as it was before. "
                    "Unplug it, restart the computer and plug it in again. Then start this program "
                    f"once more: it shows what is there.{code}", again)
    return Page("Nothing was changed",
                "Something was different from a moment ago. Perhaps the instrument was unplugged. "
                f"Check that it is connected and look again.{code}", again)


NOT_HERE = Page("This program is only for Windows 11 on ARM",
                "On a computer with an Intel or AMD processor please use the driver that comes with "
                "ArgyllCMS, as its own instructions say. ChromIQ can install it for you too.")
DAMAGED = Page("The files of this program are not complete",
               "Please download it again, unpack the whole folder and start it from there.")


def waiting(action: int) -> Page:
    """The window while Windows asks and works. It closes by itself."""
    what = "installed" if action == INSTALL else "removed"
    return Page(f"The driver is being {what}",
                "Windows asks for your permission now: please click Yes.\n\nIf a blue window "
                "comes first (Windows protected your PC), click More info in it and then Run "
                "anyway. It comes because this program is not signed. Please do so only if you "
                "downloaded the program from our own page.\n\nLeave the instrument connected. This "
                "window closes by itself.")


def act(action: int, vid: str, pid: str) -> Page:
    """Start this program again as administrator for one step, and say how it ended."""
    from core.usb_driver_installer import DEFAULT_INSTALL_TIMEOUT_MS, _run_elevated
    arg = signed.ARGUMENT if action == INSTALL else signed.ARGUMENT_REMOVE
    args = f"{arg} {vid}:{pid}"
    if not getattr(sys, "frozen", False):
        args = f'"{Path(__file__).resolve()}" {args}'
    attempt, code = _run_elevated(sys.executable, args, label="USB driver", progress=None,
                                  timeout_ms=DEFAULT_INSTALL_TIMEOUT_MS, show=1)
    return result(action, *signed.unpack(code), attempt)


# ---- the window -------------------------------------------------------------------------

class _Button(ctypes.Structure):                # TASKDIALOG_BUTTON
    _pack_ = 1
    _layout_ = "ms"
    _fields_ = [("id", ctypes.c_int), ("text", ctypes.c_wchar_p)]


class _Config(ctypes.Structure):                # TASKDIALOGCONFIG
    _pack_ = 1
    _layout_ = "ms"
    _fields_ = [
        ("cbSize", ctypes.c_uint), ("parent", ctypes.c_void_p), ("instance", ctypes.c_void_p),
        ("flags", ctypes.c_int), ("common", ctypes.c_int), ("title", ctypes.c_wchar_p),
        ("icon", ctypes.c_void_p), ("head", ctypes.c_wchar_p), ("content", ctypes.c_wchar_p),
        ("n_buttons", ctypes.c_uint), ("buttons", ctypes.c_void_p), ("default", ctypes.c_int),
        ("n_radio", ctypes.c_uint), ("radio", ctypes.c_void_p), ("default_radio", ctypes.c_int),
        ("verification", ctypes.c_wchar_p), ("more", ctypes.c_wchar_p),
        ("expanded_label", ctypes.c_wchar_p), ("collapsed_label", ctypes.c_wchar_p),
        ("footer_icon", ctypes.c_void_p), ("footer", ctypes.c_wchar_p),
        ("callback", ctypes.c_void_p), ("data", ctypes.c_void_p), ("width", ctypes.c_uint)]


_RADIO = 1000


def _own_icon(user32):
    """The program's own icon, sharp for this screen, or None (then Windows shows a plain one)."""
    icon, px = ctypes.c_void_p(), 32 * (user32.GetDpiForSystem() or 96) // 96
    got = user32.PrivateExtractIconsW(sys.executable, 0, px, px, ctypes.byref(icon), None, 1, 0)
    return icon.value if got == 1 else None


def show(page: Page, chosen: int = 0, work=None) -> "tuple[int, int]":
    """Show one page. Returns the button and the chosen instrument. Choosing another instrument
    closes the window with button 0, so that it opens again with that instrument's words. With
    *work* the page has a moving bar, runs it beside the window, cannot be closed before it is
    done, and closes then."""
    # HRESULT CALLBACK (HWND, UINT, WPARAM, LPARAM, LONG_PTR)
    proto = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t,
                               ctypes.c_ssize_t, ctypes.c_ssize_t)
    user32 = ctypes.WinDLL("user32")
    user32.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t,
                                    ctypes.c_ssize_t]
    picked = [chosen, False]
    busy = [work is not None]

    def run(hwnd):
        time.sleep(0.5)            # so that the window is painted before Windows' own covers it
        try:
            work()
        finally:
            busy[0] = False
            user32.PostMessageW(hwnd, 0x400 + 111, CLOSE, 1)   # TDM_ENABLE_BUTTON
            user32.PostMessageW(hwnd, 0x400 + 102, CLOSE, 0)   # TDM_CLICK_BUTTON

    def on_event(hwnd, what, wparam, lparam, _data):
        if what == 0 and busy[0]:                              # TDN_CREATED
            user32.PostMessageW(hwnd, 0x400 + 107, 1, 0)       # TDM_SET_PROGRESS_BAR_MARQUEE
            user32.PostMessageW(hwnd, 0x400 + 111, CLOSE, 0)
            threading.Thread(target=run, args=(hwnd,), daemon=True).start()
        elif what == 2 and busy[0]:                            # TDN_BUTTON_CLICKED
            return 1                                           # S_FALSE: stay open
        elif what == 3:                                          # TDN_HYPERLINK_CLICKED
            import webbrowser
            url = ctypes.wstring_at(lparam)
            if url in (PAGE, CHROMIQ):
                webbrowser.open(url)
        elif what == 6 and wparam - _RADIO != picked[0]:       # TDN_RADIO_BUTTON_CLICKED
            picked[0], picked[1] = wparam - _RADIO, True
            user32.PostMessageW(hwnd, 0x400 + 102, CLOSE, 0)   # TDM_CLICK_BUTTON
        return 0

    callback = proto(on_event)
    buttons = (_Button * (len(page.buttons) + 1))(*page.buttons, (CLOSE, "Close"))
    radios = (_Button * max(1, len(page.choices)))(
        *((_RADIO + i, t) for i, t in enumerate(page.choices)))
    c = _Config()
    c.cbSize = ctypes.sizeof(_Config)
    c.flags = 0x0001 | 0x0008 | 0x01000000      # hyperlinks, Esc closes, size to content
    c.icon = _own_icon(user32)
    if c.icon:
        c.flags |= 0x0002                       # TDF_USE_HICON_MAIN
    if work is not None:
        c.flags |= 0x0400                       # TDF_SHOW_MARQUEE_PROGRESS_BAR
    c.title, c.head, c.content, c.footer = TITLE, page.head, page.text, FOOTER
    c.n_buttons, c.buttons = len(buttons), ctypes.addressof(buttons)
    c.default = page.buttons[0][0] if page.buttons else CLOSE
    if page.choices:
        c.n_radio, c.radio = len(page.choices), ctypes.addressof(radios)
        c.default_radio = _RADIO + chosen
    c.callback, c.width = ctypes.cast(callback, ctypes.c_void_p).value, 320
    pressed = ctypes.c_int(0)
    dialog = ctypes.WinDLL("comctl32").TaskDialogIndirect
    dialog.argtypes = [ctypes.c_void_p] * 4
    dialog.restype = ctypes.c_long
    failed = dialog(ctypes.byref(c), ctypes.byref(pressed), None, None)
    if failed:
        raise OSError(f"TaskDialogIndirect: 0x{failed & 0xFFFFFFFF:08X}")
    return (0 if picked[1] else pressed.value), picked[0]


def main(show=show, act=act, windows=None) -> int:
    win = (windows or signed.Windows)()
    if not win.fits():
        show(NOT_HERE)
        return 1
    if signed.package_problem(signed.package_dir()):
        show(DAMAGED)
        return 1
    chosen = 0
    while True:
        found = signed.instruments(win)
        button, chosen = show(overview(found, chosen), chosen if len(found) > chosen else 0)
        if button in (INSTALL, REMOVE):
            f = found[min(chosen, len(found) - 1)]
            end = [result(button, None)]        # what is said if our own half breaks

            def work(button=button, f=f, end=end):
                end[0] = act(button, f.vid, f.pid)
            show(waiting(button), work=work)
            if show(end[0])[0] != AGAIN:
                return 0
        elif button not in (AGAIN, 0):
            return 0


if __name__ == "__main__":
    if sys.platform != "win32":
        sys.exit("This program is only for Windows 11 on ARM.")
    signed.run_if_asked()          # started as administrator for one step: does it and ends
    if sys.argv[1:] == ["--check"]:         # the build's own test: no window
        w = signed.Windows()
        w_ok = w.fits() and signed.instruments(w) is not None
        sys.exit(0 if w_ok and not signed.package_problem(signed.package_dir()) else 1)
    sys.exit(main())
