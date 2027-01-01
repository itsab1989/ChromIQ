# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""THE ICC PROFILE A PERSON CAN CHOOSE IN A PICTURE PROGRAM, for the printer's
black and white mode: the same correction as in the corrected copies. It is
kept in the run (`Run.greyscale_print_icc`), and "Install Profile" copies it
to where the system keeps its profiles (`ui.bw_icc`).

It is not the run's ``greyscale.icc`` (`workflow.bw_mode.profile`), which is a
grey profile that picture programs do not offer. This one is of the kind RGB,
whose three colours always come out equal, so the driver gets pure greys.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from core.file_manager import GREYSCALE_PRINT_ICC
from core.icc_text import text_description
from workflow.bw_mode.correction import (D50, Correction, Greys, l_to_y,
                                         xyz_to_lab, y_to_l)
from workflow.bw_mode.profile import (BWProfile, _encoded_lab, _file, _lut16,
                                      _text, _xyz)

#: How its name begins, inside and as a file.
NAME = "Black and white only"
#: The most letters of a name; lists get narrow well before that.
LONGEST = 80
#: Half a number of 255, in 65535ths: less is not worth a reminder.
NOTICED = 128
#: Stands for the letters left out of a long one.
MARK = "\u2026"


def rgb_icc_bytes(r: Greys, c: Correction, name: str, when: datetime) -> bytes:
    """A version 2 output profile of the class RGB, connected through Lab.

    * Relative colorimetric: which number prints the lightness that is asked
      for. A program adds the black point compensation, and that is the
      correction's own aim.
    * Perceptual and saturation: the correction itself, its black fitted
      already. A program that compensates the black here as well changes
      nothing (tested with littleCMS and ColorSync).
    * The way back (all ``A2B``) is the print as measured, with its tint,
      against the paper: the preview on screen.

    Colours count by their lightness; a* and b* are not looked at."""
    grey = np.linspace(0, 1, 1024)
    many = np.linspace(0, 1, 4096)
    asked = np.clip(many * 65535 / 652.8, 0, 100)     # the L* of each entry
    rel = xyz_to_lab(r.mid / r.white * D50)
    tint = [np.interp(grey, r.greys / 255, rel[:, i]) for i in (1, 2)]
    printed = c.printed_l(grey)
    corners = np.array([[(i + j + k) / 3] * 3 for i in (0, 1)
                        for j in (0, 1) for k in (0, 1)])
    straight = np.array([[0.0, 1.0]] * 3)

    def b2a(lightness) -> bytes:
        # The darkest number stands in the grid, not at the start of the
        # curve: ColorSync sends 0 for a pure black when both begin with 0,
        # and on a paper whose black turns back 0 prints LIGHTER.
        share = (np.interp(lightness, c.printed, c.sent) - c.first) / (
            1 - c.first)
        return _lut16(3, 3, np.stack([share, many, many]),
                      np.repeat([[c.first] * 3, [1.0] * 3], 4, axis=0),
                      straight)

    print_ = _lut16(3, 3, straight, corners,
                    _encoded_lab(np.stack([printed, *tint], -1)))
    fitted = b2a(y_to_l(c.black_y + (1 - c.black_y) * l_to_y(asked)))
    tags = [(b"desc", text_description(name)), (b"cprt", _text("Made with ChromIQ")),
            (b"wtpt", _xyz(r.white)), (b"bkpt", _xyz(r.mid[np.argmin(r.mid[:, 1])])),
            (b"A2B0", print_), (b"A2B1", print_), (b"A2B2", print_),
            (b"B2A0", fitted), (b"B2A1", b2a(asked)), (b"B2A2", fitted),
            (b"gamt", _gamut(rel, float(printed[0]), many))]
    return _file(b"RGB ", tags, when)


def _gamut(rel, black: float, many) -> bytes:
    """What cannot be printed: darker than the black, or coloured more than
    5 beyond the tint of the greys. The format asks for this table."""
    L = many * 65535 / 652.8
    ab = many * 65535 / 256 - 128
    out = [L < black - .5] + [
        (ab < rel[:, i].min() - 5) | (ab > rel[:, i].max() + 5) for i in (1, 2)]
    any_of = np.array([[float(i or j or k)] for i in (0, 1) for j in (0, 1)
                       for k in (0, 1)])
    return _lut16(3, 1, np.array(out, float), any_of, np.array([[0.0, 1.0]]))


# ------------------------------------------------------------ name and file
def _shorter(text: str) -> str:
    """One letter less, out of the middle: two papers may differ only in
    their last word."""
    start, end = text.split(MARK, 1) if MARK in text else (
        text[:len(text) // 2], text[len(text) // 2:])
    if len(start) > len(end):
        start = start[:-1]
    else:
        end = end[1:]
    return start.rstrip() + MARK + end.lstrip()


def installed_name(bw: BWProfile) -> str:
    """What every list shows, and the installed file's name: "Black and white
    only - ET-8550 - Run 2 - Rag Smooth 310 - Fine - Dark - Neutral". In
    English, like every name ChromIQ gives a file. Lists show the beginning,
    sort by it and cut the end or the middle, so what must not be missed
    stands first. From the project's second run on the run is named, in full
    at any length: two runs never share a name. A long name loses letters
    from the middle of its longest part. No date: a new build with the same
    texts has the same name and replaces the old one, as with colour
    profiles."""
    folder = bw.path.parent
    in_project = folder.parent.name == "runs"
    project = (folder.parent.parent.name if in_project
               else Path(str(bw.record.get("measurement") or "")).stem)
    n = folder.name.removeprefix("run") if in_project else ""
    run = f"Run {n}" if n.isdecimal() and int(n) > 1 else ""
    # control characters go here, not only in the file's name
    parts = [" ".join("".join(c if c.isprintable() else " " for c in str(t))
                      .split())
             for t in (project, run, *(bw.settings.get(k) or "" for k in (
                 "paper", "quality", "tone", "colour_tone")))]
    parts = [t for t in parts if any(c.isalnum() for c in t)]
    while len(" - ".join((NAME, *parts))) > LONGEST:
        i = max((n for n, t in enumerate(parts) if t != run),
                key=lambda n: len(parts[n]))
        parts[i] = _shorter(parts[i])
    return " - ".join((NAME, *parts))


def name_inside(stem: str) -> str:
    """The name inside a copy that the person installs under another file
    name: it still says what it is for."""
    return stem if stem.casefold().startswith(NAME.casefold()) else (
        f"{NAME} - {stem}")


def _curve(data: bytes) -> "np.ndarray | None":
    """The correction in such a profile, 4096 numbers, or None."""
    for i in range(int.from_bytes(data[128:132], "big")):
        tag = data[132 + 12 * i:144 + 12 * i]
        if tag[:4] == b"B2A0":
            at = int.from_bytes(tag[4:8], "big") + 52
            a = np.frombuffer(data[at:at + 8192], ">u2").astype(int)
            return a if len(a) == 4096 else None
    return None


def difference(bw: BWProfile, icc: Path) -> "int | None":
    """How far the correction in the file *icc* lies from today's, of 65535;
    None when it holds none."""
    try:
        was = _curve(icc.read_bytes())
    except OSError:
        return None
    now = _curve(rgb_icc_bytes(bw.greys, bw.correction, NAME,
                               datetime(2027, 1, 1)))
    return None if was is None else int(np.abs(was - now).max())


def outdated(bw: BWProfile) -> bool:
    """Whether the profile for picture programs in the run was made with a
    calculation that gives other greys than today's (before 4.3.147), by more
    than half a number of 255. A copy of it that was installed is the same.
    "Install Profile" makes it again, and then this is over. Nothing is
    rewritten here."""
    return (difference(bw, bw.path.parent / GREYSCALE_PRINT_ICC) or 0) > NOTICED


def write(bw: BWProfile, folder: "Path | None" = None) -> Path:
    """The profile for picture programs beside its ``greyscale.icc`` (or in
    *folder*), made from the same readings; complete or not at all."""
    target = (folder or bw.path.parent) / GREYSCALE_PRINT_ICC
    try:
        when = datetime.fromisoformat(str(bw.record.get("made")))
    except ValueError:
        when = datetime.now()
    data = rgb_icc_bytes(bw.greys, bw.correction, installed_name(bw),
                         when.astimezone(timezone.utc))
    part = target.with_name("." + target.name + ".part")
    try:
        part.write_bytes(data)
        os.replace(part, target)
    finally:
        part.unlink(missing_ok=True)
    return target
