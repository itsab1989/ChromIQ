# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""THE ICC PROFILE A PERSON CAN CHOOSE IN A PICTURE PROGRAM, for the printer's
black and white mode: the same correction as in the corrected copies, as a
file of its own ("Save ICC profile...").

It is not the run's ``greyscale.icc`` (`workflow.bw_mode.profile`), which is a
grey profile that picture programs do not offer. This one is of the kind RGB,
whose three colours always come out equal, so the driver gets pure greys.
"""
from __future__ import annotations

import os
import struct
import unicodedata
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np

from core.file_manager import exports_subdir
from workflow.bw_mode.correction import (D50, Correction, Greys, l_to_y,
                                         xyz_to_lab, y_to_l)
from workflow.bw_mode.pictures import copy_name
from workflow.bw_mode.profile import (BWProfile, _encoded_lab, _file, _lut16,
                                      _text, _xyz)

#: What the profile is called inside, before the paper and the settings.
NAME = "Black and white mode, not for colour printing"


class InARun(Exception):
    """The chosen folder belongs to a run or a calibration of a project."""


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
    tags = [(b"desc", _name(name)), (b"cprt", _text("Made with ChromIQ")),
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


def _name(text: str) -> bytes:
    """The name programs show. Version 2 wants it in ASCII and may hold it
    in Unicode as well: "Büttenpapier" is "Buttenpapier" there."""
    plain = "".join(c for c in unicodedata.normalize("NFKD", text)
                    if c.isascii() and c.isprintable())
    a = " ".join(plain.split()).encode("ascii") + b"\0"
    u = (text + "\0").encode("utf-16-be") if text != plain else b""
    return (b"desc\0\0\0\0" + struct.pack(">I", len(a)) + a
            + struct.pack(">II", 0, len(u) // 2) + u + b"\0" * 70)


# ------------------------------------------------------------- the saved file
def _made(bw: BWProfile) -> datetime:
    try:
        return datetime.fromisoformat(str(bw.record.get("made")))
    except ValueError:
        return datetime.now()


def inner_name(bw: BWProfile) -> str:
    """"Black and white mode, not for colour printing: Rag Smooth 310, Dark,
    Neutral, 2026-12-30". The date of the build tells two profiles for the same
    paper apart: some programs list only one of each name."""
    said = [bw.settings[k] for k in ("paper", "tone", "colour_tone")]
    return f"{NAME}: " + ", ".join(
        [*(x for x in said if x), _made(bw).date().isoformat()])


def suggested_path(bw: BWProfile) -> Path:
    """In the project's own ``exports/`` folder, not the run's: that one goes
    away with the run's chart, and this file may be in use for long. Named
    like the corrected copies, with the day the profile was built."""
    project = bw.path.parents[2]
    day: date = _made(bw).date()
    return exports_subdir(project) / (
        copy_name(project.name, bw.settings, day) + ".icc")


def _is_a_runs_folder(folder: Path) -> bool:
    folder = folder.resolve()
    return any(p.name in ("runs", "cal") and (p.parent / "project.json").is_file()
               for p in (folder, *folder.parents))


def save(bw: BWProfile, target: "Path | str") -> Path:
    """Write the ICC profile as *target*; complete or not at all. Never into
    the folder of a run (:class:`InARun`): under the run's name it would be
    taken for its colour profile. The project's record is not touched."""
    from core.platform_paths import refuse_real_install
    target = Path(target)
    if target.suffix.lower() not in (".icc", ".icm"):
        name, i = target.name, 1
        target = target.with_name(name + ".icc")
        while target.exists():      # the save window did not ask about it
            i += 1
            target = target.with_name(f"{name}-{i}.icc")
    if _is_a_runs_folder(target.parent):
        raise InARun(str(target.parent))
    refuse_real_install(target)
    data = rgb_icc_bytes(bw.greys, bw.correction, inner_name(bw),
                         _made(bw).astimezone(timezone.utc))
    part = target.with_name(f".{target.stem[:60]}.{os.getpid()}.part")
    try:
        part.write_bytes(data)
        os.replace(part, target)
    finally:
        part.unlink(missing_ok=True)
    return target
