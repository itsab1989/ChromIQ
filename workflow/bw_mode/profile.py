# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""THE BLACK AND WHITE PROFILE OF A RUN: made, kept and read again.

Three files in the run's folder, always written together:

* ``greyscale.icc``: a monochrome ICC profile written here, never by colprof.
  It is NOT the run's profile (`Run.built_profile_icc` never answers with it),
  so nothing installs it, prints through it, checks or refines it.
* ``Black and white only.icc``: the same correction for picture programs,
  the only one that can be installed (`workflow.bw_mode.export`).
* ``greyscale.json``: what it was made from: the measurement (its checksum, and
  which of M0, M1 and M2), the paper and the printer settings the person typed,
  and the middle value of every grey. The correction for pictures is worked out
  again from these numbers, exactly (:func:`load`).

AN OLD ONE IS NEVER USED. The record names its measurement by checksum; when no
measurement of the run has it any more, :func:`load` says ``stale``. Names are
not asked: a renamed project keeps its profile.
"""
from __future__ import annotations

import hashlib
import json
import os
import struct
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from core.file_manager import GREYSCALE_ICC, GREYSCALE_RECORD
from core.logger import get_logger
from workflow.bw_mode.correction import (D50, Correction, Greys, Reading,
                                         Refused, l_to_y, xyz_to_lab, y_to_l,
                                         plain_spread)

log = get_logger(__name__)

VERSION = 1
#: What the person types in: the keys of ``settings``, in the window's order.
SETTINGS = ("paper", "tone", "colour_tone", "quality")


# ------------------------------------------------------------- the ICC file
def _u16(a) -> bytes:
    return np.clip(np.round(np.asarray(a, float) * 65535), 0,
                   65535).astype(">u2").tobytes()


def _lut16(n_in, n_out, in_tables, clut, out_tables) -> bytes:
    e = [65536, 0, 0, 0, 65536, 0, 0, 0, 65536]
    return (b"mft2\0\0\0\0" + bytes([n_in, n_out, 2, 0])
            + struct.pack(">9i", *e)
            + struct.pack(">2H", in_tables.shape[1], out_tables.shape[1])
            + _u16(in_tables) + _u16(clut) + _u16(out_tables))


def _desc(s: str) -> bytes:
    a = s.encode("ascii", "replace") + b"\0"
    return b"desc\0\0\0\0" + struct.pack(">I", len(a)) + a + b"\0" * 78


def _text(s: str) -> bytes:
    return b"text\0\0\0\0" + s.encode("ascii", "replace") + b"\0"


def _xyz(v) -> bytes:
    return b"XYZ \0\0\0\0" + struct.pack(
        ">3i", *[int(round(float(a) * 65536)) for a in v])


def _encoded_lab(lab) -> np.ndarray:
    """ICC version 2's 16 bit Lab, one row a channel."""
    return np.stack([lab[:, 0] * 652.8, (lab[:, 1] + 128) * 256,
                     (lab[:, 2] + 128) * 256]) / 65535


def icc_bytes(r: Greys, c: Correction, name: str, when: datetime) -> bytes:
    """A version 2 output profile of the class GRAY, connected through Lab.

    Colorimetric table and grey curve: how the mode prints, with the paper as
    white. Perceptual and saturation table: the correction itself, so that a
    program converting an sRGB picture perceptually gets the same numbers as
    ChromIQ's copies."""
    n = 256
    grey = np.linspace(0, 1, n)
    order = r.greys / 255
    rel = xyz_to_lab(r.mid / r.white * D50)
    lab = np.stack([c.printed_l(grey), np.interp(grey, order, rel[:, 1]),
                    np.interp(grey, order, rel[:, 2])], -1)
    many = np.linspace(0, 1, 4096)
    asked = np.clip(many * 65535 / 652.8, 0, 100)     # the L* of each entry
    exact = np.interp(asked, c.printed, c.sent)
    own_tones = np.interp(
        y_to_l(c.black_y + (1 - c.black_y) * l_to_y(asked)), c.printed, c.sent)
    straight = np.array([[0.0, 1.0]])
    a2b = _lut16(1, 3, straight, np.array([[0, 0, 0], [1, 1, 1]], float),
                 _encoded_lab(lab))

    def b2a(inverse) -> bytes:      # a* and b* are not looked at
        corners = np.repeat([[0.0], [1.0]], 4, axis=0)
        return _lut16(3, 1, np.stack([inverse, many, many]), corners, straight)

    curve = b"curv\0\0\0\0" + struct.pack(">I", n) + _u16(lab[:, 0] / 100)
    own, plain = b2a(own_tones), b2a(exact)
    tags = [(b"desc", _desc(name)), (b"cprt", _text("Made with ChromIQ")),
            (b"wtpt", _xyz(r.white)), (b"bkpt", _xyz(r.mid[0])),
            (b"kTRC", curve), (b"A2B0", a2b), (b"A2B1", a2b), (b"A2B2", a2b),
            (b"B2A0", own), (b"B2A1", plain), (b"B2A2", own)]
    return _file(b"GRAY", tags, when)


def _file(space: bytes, tags, when: datetime) -> bytes:
    """A version 2 output profile for *space*, connected through Lab, with
    these *tags*; the same contents are stored once."""
    at: dict = {}
    body = table = b""
    off = 128 + 4 + 12 * len(tags)
    for sig, data in tags:
        if data not in at:
            at[data] = (off, len(data))
            padded = data + b"\0" * (-len(data) % 4)
            body += padded
            off += len(padded)
        table += sig + struct.pack(">II", *at[data])
    head = (struct.pack(">I", off) + b"\0" * 4 + bytes([2, 0x20, 0, 0])
            + b"prtr" + space + b"Lab "
            + struct.pack(">6H", when.year, when.month, when.day, when.hour,
                          when.minute, when.second)
            + b"acsp" + b"\0" * 28 + struct.pack(">3i", 63190, 65536, 54061)
            + b"\0" * 48)
    if len(head) != 128:
        raise AssertionError("ICC header")
    return head + struct.pack(">I", len(tags)) + table + body


# ------------------------------------------------------------ made and read
def sha_of(path: "Path | str") -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


@dataclass
class BWProfile:
    """What a run's ``greyscale.json`` says."""
    path: Path                      # greyscale.icc
    record: dict
    greys: Greys
    correction: Correction
    stale: bool = False

    @property
    def settings(self) -> dict:
        return {k: str((self.record.get("settings") or {}).get(k) or "")
                for k in SETTINGS}

    @property
    def facts(self) -> dict:
        return dict(self.record.get("facts") or {})

    @property
    def condition(self) -> str:
        """"M0", "M1", "M2", or "" when the measurement does not say."""
        return str(self.record.get("condition") or "")


def make(reading: Reading, folder: "Path | str", *, measurement: "Path | str",
         condition: str = "", settings: "dict | None" = None,
         left_out=(), project: str = "",
         when: "datetime | None" = None) -> BWProfile:
    """Work the correction out and write both files into *folder*. Raises
    :class:`Refused` before anything is written; the caller has put an earlier
    pair aside. Each file appears complete or not at all."""
    folder, measurement = Path(folder), Path(measurement)
    when = when or datetime.now()
    reading.refuse_if_impossible()
    c = Correction(reading)
    name = (f"{project} - " if project else "") + (
        "ChromIQ black and white mode, not for colour printing")
    icc = icc_bytes(reading, c, name, when.astimezone(timezone.utc))
    record = {
        "version": VERSION, "made": when.isoformat(timespec="seconds"),
        "icc_sha256": hashlib.sha256(icc).hexdigest(),
        "measurement": measurement.name,
        "measurement_sha256": sha_of(measurement),
        "condition": condition or "",
        "settings": {k: str((settings or {}).get(k) or "").strip()
                     for k in SETTINGS},
        "left_out": sorted(left_out),
        "greys": [int(g) for g in reading.greys],
        "xyz": [[float(z) for z in row] for row in reading.mid],
        "count": [int(n) for n in reading.count],
        "equals": reading.equals,       # since 4.3.147; `_equals`
        "facts": c.facts(reading)}
    text = json.dumps(record, indent=1, ensure_ascii=False) + "\n"
    for target, data in ((folder / GREYSCALE_ICC, icc),
                         (folder / GREYSCALE_RECORD, text.encode("utf-8"))):
        part = target.with_name("." + target.name + ".part")
        try:
            part.write_bytes(data)
            os.replace(part, target)
        except OSError:                 # never one file without the other
            (folder / GREYSCALE_ICC).unlink(missing_ok=True)
            raise
        finally:
            part.unlink(missing_ok=True)
    made = BWProfile(folder / GREYSCALE_ICC, record, reading, c)
    try:
        from workflow.bw_mode import export
        export.write(made)
    except OSError as exc:      # made again when it is installed
        log.warning("no profile for picture programs in %s: %s", folder, exc)
    return made


def _measurements(folder: Path) -> "list[Path]":
    """The measurements of the folder, each with the M0, M1 and M2 files that
    belong to it now (older ones may still lie there)."""
    from workflow.i1pro3_conditions import CONDITIONS, condition_file
    out = []
    for main in folder.glob("*.ti3"):
        out += [main, *(p for c in CONDITIONS
                        if (p := condition_file(main, c)) is not None)]
    return out


def _equals(d: dict, greys: Greys) -> "float | None":
    """How much equal greys of the chart differ. A record from before 4.3.147
    says it with two places among its facts, a few dirty patches included;
    that is enough to smooth its curve (`plain_spread`), so nobody has to
    measure or build again for that."""
    new = "equals" in d
    v = d["equals"] if new else (d.get("facts") or {}).get(
        "spread_of_equal_greys")
    v = None if v is None else float(v)
    if v is None or not np.isfinite(v) or v < 0:
        return None
    return v if new else plain_spread(greys, v)


def load(folder: "Path | str") -> "BWProfile | None":
    """The black and white profile in the run folder *folder*, or None when it
    has none that can be used. ``stale`` = its measurement is not there any
    more (measured again, or a new chart). Never raises."""
    folder = Path(folder)
    icc, rec = folder / GREYSCALE_ICC, folder / GREYSCALE_RECORD
    try:
        if not (icc.is_file() and rec.is_file()):
            return None
        d = json.loads(rec.read_text(encoding="utf-8"))
        if d["version"] != VERSION or sha_of(icc) != d["icc_sha256"]:
            return None
        greys = Greys(d["greys"], d["xyz"], d["count"])
        if not len(greys.greys) == len(greys.mid) == len(greys.count) > 2:
            return None
        greys.equals = _equals(d, greys)
        want = d["measurement_sha256"]
        stale = not any(sha_of(p) == want for p in _measurements(folder))
        return BWProfile(icc, d, greys, Correction(greys), stale)
    except (OSError, ValueError, TypeError, KeyError, IndexError,
            Refused) as exc:
        log.warning("the black and white profile cannot be read: %s: %r",
                    rec, exc)
        return None


def _folders(folder: Path) -> "list[Path]":
    """The folders in *folder*; none when it cannot be looked into."""
    try:
        with os.scandir(folder) as found:
            return sorted(Path(e.path) for e in found
                          if e.name[:1] != "." and e.is_dir())
    except OSError:
        return []


def load_all(paths) -> "list[BWProfile]":
    """Those of the ``greyscale.icc`` *paths* that can be read."""
    return [bw for p in paths if (bw := load(Path(p).parent)) is not None]


def find_all(base: "Path | str", also=(), stop=lambda: False
             ) -> "list[BWProfile]":
    """Every black and white profile of the projects in the folder *base* (and
    one folder deeper, where a project may be kept), and those of the projects
    that *also* names by a ``greyscale.icc``. Only reads: no project is opened,
    so none is migrated or written to. A folder or a file that cannot be read
    is passed over."""
    projects = [Path(p).parents[2] for p in also]
    for one in _folders(Path(base)):
        projects.append(one)
        if not (one / "runs").is_dir():
            projects += _folders(one)
    runs, seen = [], set()
    for project in projects:
        if stop():
            return []
        if project not in seen:
            seen.add(project)
            runs += _folders(project / "runs")
    out = []
    for run in runs:
        if stop():
            return []
        bw = load(run) if (run / GREYSCALE_RECORD).is_file() else None
        if bw is not None:
            out.append(bw)
    return out


def settings_line(settings: dict) -> str:
    """"Rag Smooth · Dark · Neutral · Best": what was typed in, or ""."""
    return " · ".join(v for v in (str(settings.get(k) or "").strip()
                                  for k in SETTINGS) if v)
