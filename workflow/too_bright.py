# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""Is a measurement brighter than paper can be? (4.3.131)

A tester's i1Pro 2 filed a whole chart about one and a half times too bright:
every patch, every wavelength, the same factor. The likely reason is a white
calibration taken while the instrument was not fully on its white tile, so the
tile read too dark and everything after it too bright. ArgyllCMS checks the
shape of the tile's spectrum at the calibration, not its brightness, so
nothing said a word.

THE FIRST REQUIREMENT IS NO FALSE ALARM (Basti, 2026-12-26: "just make sure
this cannot give false positives"). In doubt this module answers None. A
wrong calibration that is only a little off is missed, on purpose.

THE RULE looks at nothing but the patches printed with NO INK, so no ink can
set it off, however fluorescent or metallic. All of these must hold:

1. At least :data:`MIN_PATCHES` such patches were read, and EVERY one of them
   is too bright. One damaged patch, or a fold across the sheet, leaves the
   others normal.
2. "Too bright" is the SMALLEST value of the patch between 430 and 700 nm,
   and it must reach :data:`LIMIT`. Brightener lifts only the blue end, and a
   neon paper lifts one part of the spectrum with light it takes from another.
   Over the whole range neither can gain: a fluorescent surface sends out at
   most one particle of light for each one it takes in. So the smallest value
   cannot exceed (all light from 300 to 700 nm) / (the light from 430 to
   700 nm): 1.02 under the lamp of M0, 1.09 under D50 (M1). That is the
   ideal surface that swallows nothing and turns all ultraviolet into evenly
   spread visible light; the brightest ordinary paper found: 0.96.
   ``LIMIT`` is the larger bound plus 5 % for differences between instruments
   and for a surface that does not scatter quite evenly.
3. The patches agree with each other (:data:`SAME`) and each is even between
   500 and 700 nm (:data:`EVEN`): a calibration error is ONE factor on white
   paper. Foil and glitter paper sparkle differently from place to place and
   from colour to colour.
4. The file's own Y, when it has one, says the same, so a file with an
   unusual scale is not taken for a bright one.

Only a reflection measurement of a printed chart with spectra is judged.
Without spectra there is no safe rule (Y alone can pass 100 on a neon paper);
a display, a scanned or photographed chart, and film have no such 100 %.

WHAT IT CANNOT RULE OUT: a surface that throws light one way, like a mirror or
a grating: holographic foil, and brushed or grained metal under an instrument
that lights it from one side only. It would have to read evenly 15 % brighter
than a perfect white all over the spectrum and at every bare patch. No
measured example is known to us; metallic and pearl PAPERS are darker than
plain white at the angle these instruments look from. The limit and its
evidence: ``docs/design/unified_measurement_management.md`` §3d.

Pure functions on files; no Qt. Nothing here changes a file. Never raises.
"""
from __future__ import annotations

import hashlib
import re
from collections.abc import Collection
from dataclasses import dataclass, field
from pathlib import Path

from core.logger import get_logger

log = get_logger(__name__)

#: Percent of a perfect white. See point 2 above: 109 % x 1.05.
LIMIT = 115.0
#: Where the smallest value is taken, nm.
BAND = (430.0, 700.0)
#: The bare patches this needs, and all of them must be too bright.
MIN_PATCHES = 2
#: Largest / smallest of a patch between 500 and 700 nm.
EVEN_BAND = (500.0, 700.0)
EVEN = 1.25
#: Largest / smallest smallest-value of the bare patches.
SAME = 1.10
#: Above this the numbers are on another scale (0..255, for one), not bright.
MAX_PERCENT = 200.0
#: At least this many bands inside :data:`BAND` (10 nm steps give 28).
MIN_BANDS_IN_RANGE = 14

_SPEC = re.compile(r"^SPEC_(\d+(?:\.\d+)?)$")
_TOKEN = re.compile(r'"[^"]*"|\S+')


@dataclass(frozen=True)
class TooBright:
    """What was seen. *lowest* is the smallest 430-700 nm value of the least
    bright bare patch, *highest* that of the brightest one, in percent."""
    patches: int
    lowest: float
    highest: float
    locs: "tuple[str, ...]" = ()
    marks: "tuple[str, ...]" = field(default=(), repr=False)

    def log_pairs(self) -> dict:
        """The rule's numbers, for the app log."""
        return {"bare_patches": self.patches, "lowest": f"{self.lowest:.1f}",
                "highest": f"{self.highest:.1f}", "limit": f"{LIMIT:.0f}",
                "band_nm": f"{BAND[0]:.0f}-{BAND[1]:.0f}",
                "locs": " ".join(self.locs[:12])}


def _keyword(head: str, name: str) -> "str | None":
    m = re.search(rf'^[ \t]*{name}[ \t]+"?([^"\r\n]*)', head, re.M)
    return m.group(1).strip() if m else None


def _no_ink_value(fields: "list[str]") -> "tuple[list[int], float] | None":
    """The device columns and the value that means "no ink", or None when the
    file does not say clearly which inks it has."""
    from workflow.ti3_analysis import device_columns
    dev = device_columns(fields)
    spaces = {f.rsplit("_", 1)[0] for f in dev if "_" in f}
    if len(dev) < 3 or len(spaces) != 1 or any("_" not in f for f in dev):
        return None
    space = spaces.pop().upper()
    idx = [fields.index(f) for f in dev]
    if space == "RGB":
        return idx, 100.0
    if space.startswith("CMY"):
        return idx, 0.0
    return None


def _bare_patches(text: str):
    """``[(loc, {nm: percent}, Y or None)]`` of the patches with no ink in the
    first table, or None when this file is not one the rule may judge."""
    from workflow.measurement_report import PAPER_PATCH_TOL
    fm = re.search(r"BEGIN_DATA_FORMAT\s*\n(.*?)\n\s*END_DATA_FORMAT", text, re.S)
    if fm is None:
        return None
    dm = re.compile(r"BEGIN_DATA[ \t]*\r?\n(.*?)\n\s*END_DATA\b", re.S).search(
        text, fm.end())
    if dm is None:
        return None
    head, fields = text[:fm.start()], fm.group(1).split()
    if (_keyword(head, "DEVICE_CLASS") or "").upper() != "OUTPUT":
        return None
    if (_keyword(head, "INSTRUMENT_FILTER") or "").upper() == "D65":
        return None         # its light has more ultraviolet: ceiling 115.8 %
    norm = _keyword(head, "SPECTRAL_NORM")
    try:
        if norm is not None and abs(float(norm) - 100.0) > 0.01:
            return None
    except ValueError:
        return None
    bands = [(i, float(m.group(1))) for i, f in enumerate(fields)
             if (m := _SPEC.match(f))]
    used = [(i, w) for i, w in bands if BAND[0] <= w <= BAND[1]]
    if (len(used) < MIN_BANDS_IN_RANGE or used[0][1] > BAND[0] + 10.0
            or used[-1][1] < BAND[1] - 10.0):
        return None
    ink = _no_ink_value(fields)
    if ink is None:
        return None
    dev, bare = ink
    loc_i = fields.index("SAMPLE_LOC") if "SAMPLE_LOC" in fields else None
    id_i = fields.index("SAMPLE_ID") if "SAMPLE_ID" in fields else None
    y_i = fields.index("XYZ_Y") if "XYZ_Y" in fields else None
    out = []
    for n, row in enumerate(dm.group(1).splitlines()):
        t = _TOKEN.findall(row)
        if len(t) != len(fields):
            continue
        if any(abs(float(t[i]) - bare) > PAPER_PATCH_TOL for i in dev):
            continue
        at = loc_i if loc_i is not None else id_i
        name = t[at].strip('"') if at is not None else str(n + 1)
        out.append((name, {w: float(t[i]) for i, w in used},
                    float(t[y_i]) if y_i is not None else None))
    return out


def mark_of(loc: str, spectrum: "dict[float, float]") -> str:
    """A short mark of one reading, to know it again: its place and its values
    from 600 nm up, where M0, M1 and M2 of one reading are the same."""
    red = " ".join(f"{spectrum[w]:.1f}" for w in sorted(spectrum) if w >= 600.0)
    return hashlib.sha256(f"{loc}|{red}".encode()).hexdigest()[:12]


def judge(patches) -> "TooBright | None":
    """The rule on ``[(loc, {nm: percent}, Y or None)]`` of bare patches."""
    if not patches or len(patches) < MIN_PATCHES:
        return None
    low = []
    for _loc, spec, y in patches:
        vals = list(spec.values())
        if not all(v == v and abs(v) != float("inf") for v in vals):
            return None
        if min(vals) < LIMIT or max(vals) > MAX_PERCENT:
            return None
        if y is not None and not LIMIT <= y <= MAX_PERCENT:
            return None
        even = [v for w, v in spec.items() if EVEN_BAND[0] <= w <= EVEN_BAND[1]]
        if not even or max(even) > EVEN * min(even):
            return None
        low.append(min(vals))
    if max(low) > SAME * min(low):
        return None
    return TooBright(len(patches), min(low), max(low),
                     tuple(p[0] for p in patches),
                     tuple(mark_of(p[0], p[1]) for p in patches))


def _patches_of(ti3: "Path | str | None"):
    """:func:`_bare_patches` of a file, or None. Never raises."""
    try:
        if ti3 is None:
            return None
        from core.text_io import read_text
        p = Path(ti3)
        if p.suffix.lower() != ".ti3" or not p.is_file():
            return None
        from workflow.barbieri.spectro32_import import measured_in_transmission
        if measured_in_transmission(p):
            return None
        return _bare_patches(read_text(p, lenient=True))
    except Exception:      # noqa: BLE001 - a check never stops a measurement
        log.debug("could not check the brightness of %s", ti3, exc_info=True)
        return None


def check_file(ti3: "Path | str | None",
               only: "Collection[str] | None" = None) -> "TooBright | None":
    """Whether the measurement *ti3* is brighter than paper can be; None when
    it is not, and whenever that cannot be told for certain.

    *only* limits it to the patches read at these places, for the readings
    taken since the last calibration of a measurement that is still running."""
    patches = _patches_of(ti3)
    if patches is not None and only is not None:
        patches = [x for x in patches if x[0] in only]
    return judge(patches)


# --- WHAT WAS ASKED AND ANSWERED BEFORE -------------------------------------
#
# In the preferences, as marks of single readings (`mark_of`), so nothing is
# written into a measurement or its folder, and the answer is known again
# after a quit, after more strips were read, and in a copy of the project.

#: the preferences key; "k:<mark>" kept on the person's word, "s:<mark>" seen
SETTINGS_KEY = "too_bright_marks"
_KEPT, _SEEN = "k:", "s:"
_MOST = 400


def _marks(settings) -> "list[str]":
    try:
        return str(settings.get(SETTINGS_KEY, "") or "").split()
    except Exception:      # noqa: BLE001
        return []


def was_seen(settings, found: TooBright) -> bool:
    """Has the person been told about these readings before?"""
    held = set(_marks(settings))
    return any(k + m in held for k in (_KEPT, _SEEN) for m in found.marks)


def remember(settings, found: TooBright, kept: bool) -> None:
    """Note *found*'s readings as seen, or as kept ("anyway"). Never raises."""
    try:
        new = [(_KEPT if kept else _SEEN) + m for m in found.marks]
        gone = set(new) | ({_SEEN + m for m in found.marks} if kept else set())
        if not kept:
            new = [m for m in new if _KEPT + m[len(_SEEN):] not in _marks(settings)]
        held = [m for m in _marks(settings) if m not in gone]
        settings.set(SETTINGS_KEY, " ".join((held + new)[-_MOST:]))
    except Exception:      # noqa: BLE001
        log.debug("could not note the answer", exc_info=True)


def question(ti3: "Path | str | None", settings,
             only: "Collection[str] | None" = None) -> "TooBright | None":
    """What to ask about *ti3*, or None: :func:`check_file`, but never about a
    measurement the person has already kept.

    Without *only* (before something is built) it also finds readings that
    were seen as too bright while they were taken and are now in a file
    together with good ones, which the rule alone cannot tell any more: they
    are known by their marks, not guessed."""
    patches = _patches_of(ti3)
    if not patches:
        return None
    held = set(_marks(settings))
    marks = [mark_of(p[0], p[1]) for p in patches]
    if any(_KEPT + m in held for m in marks):
        return None
    if only is not None:
        return judge([p for p in patches if p[0] in only])
    found = judge(patches) or judge(
        [p for p, m in zip(patches, marks) if _SEEN + m in held])
    if found is not None and _average_of_kept(Path(ti3), patches, held):
        return None
    return found


def _average_of_kept(ti3: Path, patches, held: "set[str]") -> bool:
    """An average has values of its own: is *ti3* the average of the reads
    beside it, and was one of them kept? It is when every bare patch lies
    between them in every band; a new measurement next to old reads does not."""
    try:
        reads = [_patches_of(r) or []
                 for r in sorted((ti3.parent / "reads").glob("*.ti3"))]
    except OSError:
        return False
    if not any(_KEPT + mark_of(p[0], p[1]) in held for r in reads for p in r):
        return False
    for loc, spec, _y in patches:
        same = [p[1] for r in reads for p in r if p[0] == loc]
        for w, v in spec.items():
            vals = [s[w] for s in same if w in s]
            if not vals or not min(vals) - 0.06 <= v <= max(vals) + 0.06:
                return False
    return True
