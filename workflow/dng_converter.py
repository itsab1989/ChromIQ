# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""Adobe DNG Converter as a helper (part of the DCP camera profiles Beta, #223).

Basti, 2026-12-11: users must be able to keep raw support current without a
ChromIQ release. Adobe adds new cameras to its free DNG Converter several times
a year; when ChromIQ's own LibRaw cannot read a photo (or the user asks for it
first), ChromIQ starts the copy of DNG Converter the user installed, in the
background, turns the photo into a DNG and reads that.

ChromIQ does not include DNG Converter and never downloads anything. Adobe
documents the command line for exactly this use ("Command Line Support in Adobe
DNG Converter 16": *"supports invocation from the command line, which allows it
to be run by automation systems ... without displaying a user interface"*).
The options used, from that document:

* ``-c``: lossless compressed DNG (also keeps Windows from showing the window);
* ``-p0``: no JPEG preview (nothing ChromIQ needs);
* ``-dng1.4``: DNG 1.4, so the data is lossless JPEG, which every LibRaw reads
  (1.7 may choose JPEG XL);
* ``-d <dir>`` and ``-o <name>``: where the DNG goes.

Adobe makes DNG Converter for macOS and Windows only.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

APP_NAME = "Adobe DNG Converter"
#: Where Adobe's installer puts it (the document's own examples, and the
#: installer's default folder on Windows).
MAC_LOCATIONS = ("/Applications/Adobe DNG Converter.app",
                 "~/Applications/Adobe DNG Converter.app")
WIN_LOCATIONS = (r"{pf}\Adobe\Adobe DNG Converter\Adobe DNG Converter.exe",
                 r"{pf}\Adobe DNG Converter.exe",
                 r"{pf86}\Adobe\Adobe DNG Converter\Adobe DNG Converter.exe")
OPTIONS = ("-c", "-p0", "-dng1.4")
TIMEOUT_S = 300


class DngConverterError(Exception):
    """``code``: "not-found", "failed"."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


def platform_supported() -> bool:
    return sys.platform in ("darwin", "win32")


def default_locations() -> "list[Path]":
    if sys.platform == "darwin":
        return [Path(p).expanduser() for p in MAC_LOCATIONS]
    if sys.platform == "win32":
        pf = os.environ.get("ProgramFiles", r"C:\Program Files")
        pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
        return [Path(p.format(pf=pf, pf86=pf86)) for p in WIN_LOCATIONS]
    return []


def executable(entry) -> "Path | None":
    """The program to start for ``entry``: the .app bundle, its folder or the
    executable itself. None when there is nothing runnable there."""
    p = Path(str(entry)).expanduser()
    if p.suffix.lower() == ".app" or (p / "Contents" / "MacOS").is_dir():
        exe = p / "Contents" / "MacOS" / APP_NAME
        return exe if exe.is_file() else None
    if p.is_dir():
        for cand in (p / f"{APP_NAME}.app", p / f"{APP_NAME}.exe",
                     p / "Adobe" / APP_NAME / f"{APP_NAME}.exe"):
            found = executable(cand) if cand.suffix == ".app" else (
                cand if cand.is_file() else None)
            if found:
                return found
        return None
    return p if p.is_file() else None


def find(user_text: str = "") -> "Path | None":
    """The user's choice when it is runnable, else the usual places."""
    if (user_text or "").strip():
        exe = executable(user_text.strip())
        if exe:
            return exe
    for p in default_locations():
        exe = executable(p)
        if exe:
            return exe
    return None


def display_location() -> str:
    """Where ChromIQ looks by itself, for the ⓘ text."""
    locs = default_locations()
    return str(locs[0]) if locs else ""


def convert(exe, photo, out_dir, timeout_s: float = TIMEOUT_S,
            keep_going=None) -> Path:
    """Turn ``photo`` into ``<out_dir>/<stem>-chromiq.dng``; return its path.

    ``keep_going()`` is asked twice a second; False ends the converter (the
    Stop of the scanner and camera window, or ChromIQ gone)."""
    photo, out_dir = Path(photo), Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    name = photo.stem + "-chromiq.dng"
    out = out_dir / name
    out.unlink(missing_ok=True)
    cmd = [str(exe), *OPTIONS, "-d", str(out_dir), "-o", name, str(photo)]
    kw = {}
    if sys.platform == "win32":
        kw["creationflags"] = 0x08000000             # CREATE_NO_WINDOW
    import tempfile
    import time
    said_file = tempfile.TemporaryFile()     # never a pipe nobody reads yet
    try:
        proc = subprocess.Popen(cmd, stdout=said_file,
                                stderr=subprocess.STDOUT, **kw)
    except OSError as exc:
        said_file.close()
        raise DngConverterError("failed", str(exc)) from exc
    end = time.monotonic() + timeout_s
    with proc, said_file:
        while True:
            try:
                proc.wait(timeout=0.5)
                break
            except subprocess.TimeoutExpired:
                pass
            stopped = keep_going is not None and not keep_going()
            if stopped or time.monotonic() > end:
                proc.kill()
                proc.wait()
                out.unlink(missing_ok=True)
                raise DngConverterError(
                    "stopped" if stopped else "failed",
                    "stopped" if stopped else f"did not finish in {timeout_s:.0f} s")
        said_file.seek(0)
        said = said_file.read()[-2000:].decode("utf-8", "replace")
    # Adobe's converter says nothing on failure (a forum-known trait): the
    # file is the only evidence.
    if not out.is_file() or out.stat().st_size == 0:
        out.unlink(missing_ok=True)
        raise DngConverterError("failed", f"exit {proc.returncode}, no DNG written "
                                          f"{said[-300:]!r}")
    return out
