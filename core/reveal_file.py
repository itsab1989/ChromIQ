# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""Show a file in the system's file manager, selected (4.3.50, A9: Help > Show the log file).

macOS: ``open -R <file>`` (Finder, the file selected). Windows: ``explorer /select,<file>``.
Linux and others: the folder, through ``xdg-open`` (no common way to select a file). A
missing file falls back to its folder, made if needed. Started detached, never waited
for; never raises (a failure is logged and False returned).

:func:`open_folder` opens a folder itself and never makes one (the location line under the
Profile-run bar).

A folder can be a program or a document to macOS ("Canon.app", "Scan.rtfd"): opening it
would START it. Such a folder is shown selected instead (:func:`is_package`)."""
from __future__ import annotations

import logging
import os
import subprocess
import sys
from pathlib import Path

log = logging.getLogger(__name__)


def is_package(folder) -> bool:
    """Is *folder* a program or a document in macOS's eyes? Never raises.

    macOS is asked, not a list of endings: it knows every program installed,
    and "Epson.2026" stays an ordinary folder. A link counts when the link or
    the folder behind it is one."""
    if sys.platform != "darwin":
        return False
    try:
        import ctypes
        cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/"
                         "CoreFoundation")
        ref = ctypes.c_void_p
        make, ask = (cf.CFURLCreateFromFileSystemRepresentation,
                     cf.CFURLCopyResourcePropertyForKey)
        make.restype = ref
        make.argtypes = [ref, ctypes.c_char_p, ctypes.c_long, ctypes.c_bool]
        ask.restype = ctypes.c_bool
        ask.argtypes = [ref, ref, ctypes.POINTER(ref), ref]
        cf.CFBooleanGetValue.restype = ctypes.c_bool
        cf.CFBooleanGetValue.argtypes = cf.CFRelease.argtypes = [ref]
        key = ref.in_dll(cf, "kCFURLIsPackageKey")
        for path in {str(folder), os.path.realpath(str(folder))}:
            raw, value = os.fsencode(path), ref()
            url = make(None, raw, len(raw), True)
            if not url:
                continue
            ask(url, key, ctypes.byref(value), None)
            yes = bool(value) and cf.CFBooleanGetValue(value)
            if value:
                cf.CFRelease(value)
            cf.CFRelease(url)
            if yes:
                return True
        return False
    except Exception as exc:      # noqa: BLE001
        log.warning("macOS did not say whether %s is a package: %s", folder, exc)
        # A dot in the name may make it one; showing it selected is safe.
        return bool(Path(folder).suffix)


def reveal_command(path: Path, platform: "str | None" = None) -> "list[str] | str":
    """The command that shows *path* (the file selected where the system can).

    Windows (S7 of the review of 20 Nov): a STRING, ``explorer /select,"<path>"``.
    Given a list, Python quotes the whole argument when the path has a space
    (``explorer "/select,C:\\Users\\Ann Lee\\..."``), a form Explorer
    ignores (it opens Documents). Explorer parses its own command line, so the
    quotes go round the path only. A path cannot contain a quote on Windows."""
    plat = platform or sys.platform
    p = Path(path)
    if plat == "darwin":
        return ["open", "-R", str(p)] if p.is_file() \
            else open_command(p.parent, plat)
    if plat == "win32":
        return (f'explorer /select,"{p}"' if p.is_file()
                else f'explorer "{p.parent}"')
    return ["xdg-open", str(p.parent)]


def reveal_file(path, platform: "str | None" = None, runner=None) -> bool:
    """Show *path* in the file manager. Returns True when the command was started."""
    try:
        p = Path(path)
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
        cmd = reveal_command(p, platform)
        (runner or subprocess.Popen)(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     stdin=subprocess.DEVNULL)
        log.info("log file shown: %s", p)
        return True
    except Exception as exc:      # noqa: BLE001
        log.warning("could not show %s in the file manager: %s", path, exc)
        return False


def open_command(folder: Path, platform: "str | None" = None) -> "list[str] | str":
    """The command that opens *folder* itself (not its parent with it selected;
    only a macOS package is shown that way, see :func:`is_package`).

    Windows: a string with the quotes round the path only, see
    :func:`reveal_command`."""
    plat = platform or sys.platform
    if plat == "darwin":
        return ["open", *(["-R"] if is_package(folder) else []), str(folder)]
    if plat == "win32":
        return f'explorer "{folder}"'
    return ["xdg-open", str(folder)]


def open_folder(folder, platform: "str | None" = None, runner=None) -> bool:
    """Open *folder* in the file manager. Returns True when the command was started.

    A folder that is not there is NOT made, unlike :func:`reveal_file`: False."""
    try:
        p = Path(folder)
        if not os.path.isdir(str(p)):
            log.info("folder not opened, it is not there: %s", p)
            return False
        (runner or subprocess.Popen)(open_command(p, platform), stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
        log.info("folder opened: %s", p)
        return True
    except Exception as exc:      # noqa: BLE001
        log.warning("could not open %s in the file manager: %s", folder, exc)
        return False
