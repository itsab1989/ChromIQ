"""Turn a manufacturer's target reference file into something ``scanin`` can read.

Standard scanner/camera targets ship their reference data in three shapes
(ArgyllCMS "Usage Scenarios"):

* **Ready to use** — a CGATS ``.txt`` / ``.cie`` / ``.ti3`` that already lists
  each patch's XYZ or Lab (Wolf Faust, HutchColor HCT, LaserSoft DCPro, CMP
  DT‑003/‑4). ``scanin`` reads these directly.
* **X‑Rite CxF** (``.cxf``) — LaserSoft's ISO 12641‑2 targets. Convert with
  ``cxf2ti3``.
* **Raw / spectral ``.txt``** — the CMP DT‑7/2019/Studio/Mini targets. Convert
  with ``txt2ti3`` then ``spec2cie`` to add the XYZ ``scanin`` needs.

ChromIQ runs the right Argyll converter for the user so they never have to touch
a command line. The converted file is written to *out_dir* (a scratch folder) so
the user's original download is left untouched. ``scanin`` happily reads a
``.ti3`` reference, so ``cxf2ti3``'s ``.ti3`` output is used as-is.
"""
from __future__ import annotations

import logging
import math
import re
import subprocess
from contextlib import contextmanager
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from core.cgats_row import split_row
from typing import Callable, Iterator

from core.proc_text import run_text
from core.resource_path import argyll_tool_path
from core.stem_paths import artefact
from core.text_io import read_text
from workflow import measurement_messages as M


class ReferenceKind(Enum):
    DIRECT = "direct"          # already has XYZ/Lab — use as-is
    CXF = "cxf"                # X-Rite CxF → cxf2ti3
    SPECTRAL_TXT = "spectral"  # raw/spectral .txt → txt2ti3 + spec2cie


class ReferenceConvertError(RuntimeError):
    """Conversion failed (carries a user-facing message).

    ``str(exc)`` is the message body, already in the user's language: every
    reason raised here is a §M message (``workflow.measurement_messages``,
    M-CONVERT-*), rendered at raise time because the language is fixed for the
    session. Before #209's follow-up it was hard-coded English, and the
    reporter's Russian window showed exactly that one sentence in English.
    :attr:`title` is the message's headline and :attr:`message_id` its ID.
    """

    def __init__(self, message: str = "", *, title: str = "",
                 message_id: str = "") -> None:
        super().__init__(message)
        self.title = title
        self.message_id = message_id


def _failure(msg, **kw) -> ReferenceConvertError:
    """The exception for §M message *msg*, rendered with *kw*."""
    title, body = msg.render(**kw)
    return ReferenceConvertError(body, title=title, message_id=msg.id)


# CGATS colorimetric columns that mean "ready to use".
_COLORIMETRIC = re.compile(r"\b(XYZ_[XYZ]|LAB_[LAB]|LAB_L)\b", re.IGNORECASE)


def classify_reference(path: str | Path) -> ReferenceKind:
    """Decide how *path* must be handled. ``.cxf`` → CxF; a ``.txt`` that already
    carries XYZ/Lab → direct, otherwise raw/spectral; ``.cie``/``.ti3`` → direct."""
    p = Path(path)
    ext = p.suffix.lower()
    if ext == ".cxf":
        return ReferenceKind.CXF
    if ext in (".cie", ".ti3"):
        return ReferenceKind.DIRECT
    # .txt (or anything else): sniff for colorimetric columns.
    try:
        head = read_text(p, lenient=True)[:8000]
    except OSError:
        return ReferenceKind.DIRECT
    return (ReferenceKind.DIRECT if _COLORIMETRIC.search(head)
            else ReferenceKind.SPECTRAL_TXT)


#: Byte-order marks that say "this file is not UTF-8". ArgyllCMS's CGATS reader
#: has no idea what to do with either: a UTF-16 file reaches it as text with a
#: NUL after every character and it reports ``cgats.add_kword(), keyword '"'
#: is illegal`` — which reached the user, before beta 8, as "check the files
#: exist and the folder is writable" (B8-17).
_NOT_UTF8_BOMS = (b"\xff\xfe", b"\xfe\xff", b"\xff\xfe\x00\x00",
                  b"\x00\x00\xfe\xff")


def is_not_utf8_text(path: str | Path) -> bool:
    """True when *path* opens with a UTF-16/UTF-32 byte-order mark.

    Only the BOM, deliberately. A heuristic on NUL bytes would also fire on a
    binary file somebody renamed to ``.txt``, and telling that user their
    reference is "saved in UTF-16" would be a second wrong answer on top of the
    one this fixes. A BOM is the file stating its own encoding.
    """
    try:
        # `read_bytes` rather than `open("rb").read(4)`: a bare open leaks the
        # handle, and a BOM sniff has no encoding to name because the whole
        # point is that the encoding is not yet known.
        head = Path(path).read_bytes()[:4]
    except OSError:
        return False
    return any(head.startswith(b) for b in _NOT_UTF8_BOMS)


def utf8_reference(path: str | Path, out_dir: str | Path) -> "tuple[Path, bool]":
    """(*a file ArgyllCMS can read*, *did we have to rewrite it*).

    A reference exported from a Windows tool as UTF-16 is an ordinary way to
    end up with one — and ChromIQ already knew: ``core.text_io`` logs "byte-order
    mark says UTF-16 or UTF-32, not UTF-8" while reading it, the window then
    said "✓ Ready — 288 patches, reference loaded", and the failure only arrived
    minutes later inside ``scanin``, phrased as a permissions problem. The
    knowledge was in the process the whole time.

    THE COPY IS NEVER NAMED WHAT THE ORIGINAL IS NAMED. ``_execute`` drops the
    reference next to the scan under ``self._std_ref.name``, so a transcoded
    copy keeping the original ``.txt`` name would overwrite the user's own file
    the moment the two sat in one folder. ``-utf8`` on the stem makes that
    impossible.
    """
    p = Path(path)
    if not is_not_utf8_text(p):
        return p, False
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    dst = out_dir / f"{p.stem}-utf8{p.suffix or '.txt'}"
    try:
        # EVERY U+FEFF GOES, NOT JUST THE ONE AT THE FRONT. Found by driving
        # the real window rather than by reading the code: the transcoded file
        # came out byte-identical to a reference that works, except for a
        # single ``\ufeff`` after END_DATA — and ArgyllCMS answered "Input file
        # '…' field XYZ_X is wrong type", which names a column 300 lines
        # earlier and has nothing to do with it. Strip that one character and
        # scanin reads the file. A byte-order mark is a fact about an encoding,
        # never content, so removing it anywhere is safe.
        dst.write_text(read_text(p, lenient=True).replace("\ufeff", ""),
                       encoding="utf-8")
    except (OSError, UnicodeError):
        return p, False        # nothing lost: the old failure path still runs
    return dst, True


def needs_conversion(path: str | Path) -> bool:
    return classify_reference(path) is not ReferenceKind.DIRECT


def is_ti3(path: str | Path) -> bool:
    return Path(path).suffix.lower() == ".ti3"


def convert_i1profiler_measurement(path: str | Path, argyll_bin: str | Path,
                                   out_dir: str | Path,
                                   runner: Callable[..., subprocess.CompletedProcess]
                                   = subprocess.run,
                                   condition: "str | None" = None) -> Path:
    """Turn an i1Profiler **measurement** export into a ``.ti3`` ``scanin_target``
    can use, running ``txt2ti3`` for the user (the same tool as Tools → Convert
    i1Profiler → TI3). A file that is already a ``.ti3`` is returned unchanged.

    ``txt2ti3`` copies the export's ``SampleID`` into ``SAMPLE_LOC`` — the patch
    numbers ``1…N`` — which is exactly what the render-derived geometry is keyed
    on. Writes ``<out_dir>/<stem>.ti3``. Raises :class:`ReferenceConvertError`.
    *condition* is passed to :func:`cxf_measurement_to_ti3` for a CxF file
    (the condition the person chose, 4.3.23) and ignored otherwise.
    """
    p = Path(path)
    if is_ti3(p):
        return p
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    # CxF3 (i1Profiler's native .mxf / .cxf): a pure-Python parse, no txt2ti3 —
    # instrument + date are stamped as part of the write (Basti).
    if is_cxf(p):
        return cxf_measurement_to_ti3(p, out_dir / f"{p.stem}.ti3",
                                      condition=condition)
    # `base` is a STEM built from the imported file's name, which routinely
    # carries a version dot ("Epson P900 v1.2.txt"). txt2ti3 APPENDS ".ti3" to
    # the outbase it is given, so the path we look for must be built the same
    # way — with_suffix() here looked for "Epson P900 v1.ti3" and reported the
    # user's own file as unconvertible. See core/stem_paths.py.
    base = out_dir / p.stem
    # Decimal commas (i1Profiler on a decimal-comma system) are read from a
    # temporary copy with points; the user's file is never written. The
    # finalise step below reads only the header, from the original.
    with decimal_point_source(p) as src:
        # ArgyllCMS names the file it read: the person's, not our copy.
        _run(Path(argyll_bin), "txt2ti3", [str(src), str(base)], runner,
             shown={str(src): str(p)} if src != p else None)
    out = artefact(base, ".ti3")
    if not out.is_file():
        raise _failure(M.M_CONVERT_NO_TI3)
    finalize_converted_ti3(out, p, argyll_bin, runner)
    return out


# i1Profiler / X-Rite CGATS values that mean "no instrument recorded".
_UNKNOWN_INSTRUMENTATION = {
    "", "not specified", "unspecified", "unknown", "n/a", "na", "none",
}
# What an imported measurement shows in the report when the source names no
# instrument — clearer than a blank, and honest that it came from outside.
_IMPORTED_INSTRUMENT_FALLBACK = "i1Profiler (unspecified)"


def read_instrumentation(txt_path: str | Path) -> "str | None":
    """The i1Profiler / X-Rite ``INSTRUMENTATION`` header value (e.g.
    ``"i1Pro 2"``), or ``None`` when the file names no real instrument."""
    try:
        text = read_text(Path(txt_path), lenient=True)
    except OSError:
        return None
    m = re.search(r'^\s*INSTRUMENTATION\s+"?(.*?)"?\s*$', text,
                  re.IGNORECASE | re.MULTILINE)
    if not m:
        return None
    val = m.group(1).strip()
    return None if val.lower() in _UNKNOWN_INSTRUMENTATION else val


# The report ('created') and its over-time trend need each measurement's DATE.
# txt2ti3 overwrites CREATED with the conversion time, so read the measurement
# date from the source export's CREATED header and preserve it (i1Profiler writes
# e.g. `CREATED "July 19, 2026"`). Kept as a CHROMIQ_MEASURED keyword the report
# reads, so imported runs trend by when they were measured, not when converted.
# English month names are matched OURSELVES (not via strptime %B, which is
# locale-dependent — under a non-English process locale it silently fails).
_MONTHS = {}
for _i, _name in enumerate(
        ("january", "february", "march", "april", "may", "june", "july",
         "august", "september", "october", "november", "december"), 1):
    _MONTHS[_name] = _i
    _MONTHS[_name[:3]] = _i


def read_measurement_date(txt_path: str | Path) -> "str | None":
    """The measurement date from an i1Profiler export's ``CREATED`` header, as an
    ISO date (``YYYY-MM-DD``), or ``None`` if absent/unparseable. Locale-safe."""
    try:
        text = read_text(Path(txt_path), lenient=True)
    except OSError:
        return None
    m = re.search(r'^\s*CREATED\s+"?(.*?)"?\s*$', text, re.IGNORECASE | re.MULTILINE)
    if not m:
        return None
    raw = m.group(1).strip()
    iso = re.match(r"(\d{4})-(\d{2})-(\d{2})", raw)             # ISO / prefix
    if iso:
        return f"{iso.group(1)}-{iso.group(2)}-{iso.group(3)}"
    us = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})\s*$", raw)      # US m/d/Y
    if us:
        return f"{us.group(3)}-{int(us.group(1)):02d}-{int(us.group(2)):02d}"
    eu = re.match(r"(\d{1,2})\.(\d{1,2})\.(\d{4})\s*$", raw)    # d.m.Y
    if eu:
        return f"{eu.group(3)}-{int(eu.group(2)):02d}-{int(eu.group(1)):02d}"
    # English month name: "January 06, 2026", "Jan 6 2026", ctime "Tue Jul 21
    # 00:44:31 2026". Find the month + day, and the 4-digit year separately (the
    # ctime form puts a time between them).
    mn = re.search(r"([A-Za-z]{3,9})\.?\s+(\d{1,2})\b", raw)
    yr = re.search(r"\b(\d{4})\b", raw)
    if mn and yr and mn.group(1).lower() in _MONTHS:
        return f"{yr.group(1)}-{_MONTHS[mn.group(1).lower()]:02d}-{int(mn.group(2)):02d}"
    # A month in another language: ChromIQ's own exports wrote their CREATED
    # in the user's locale until beta 7 ("Oktober 02, 2026").
    from core.cgats_date import parse_created_date
    day = parse_created_date(raw)
    return day.isoformat() if day is not None else None


def stamp_measurement_date_from_source(ti3_path: str | Path,
                                       source_txt: str | Path) -> "str | None":
    """Copy the source export's measurement date into the converted ``.ti3`` as a
    ``CHROMIQ_MEASURED`` keyword, so the report dates the run by when it was
    measured. No-op when the source has no parseable date or the ``.ti3`` already
    carries one. Returns the ISO date written (or already present), else None."""
    ti3_path = Path(ti3_path)
    try:
        text = read_text(ti3_path, lenient=True)
    except OSError:
        return None
    m = re.search(r'^\s*CHROMIQ_MEASURED\s+"?(.*?)"?\s*$', text,
                  re.IGNORECASE | re.MULTILINE)
    if m:
        return m.group(1).strip()
    date = read_measurement_date(source_txt)
    if not date:
        return None
    lines = text.splitlines()
    at = 1 if lines and lines[0].strip().upper().startswith("CTI3") else 0
    lines[at:at] = ['KEYWORD "CHROMIQ_MEASURED"', f'CHROMIQ_MEASURED "{date}"']
    ti3_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return date


# txt2ti3 hard-codes the Spectrolino as the TARGET_INSTRUMENT of every file it
# writes (profile/txt2ti3.c: `add_kword(…, "TARGET_INSTRUMENT",
# inst_name(instSpectrolino))`, with a source comment noting it *could* read the
# file's INSTRUMENTATION but doesn't). Argyll's inst_name returns the LONG name
# "GretagMacbeth Spectrolino" (not the bare "Spectrolino"), so match on the
# substring — any "…Spectrolino…" tag on a converted .ti3 is that placeholder, not
# the real instrument, and must be replaced.
def _is_txt2ti3_placeholder_instrument(value: "str | None") -> bool:
    return not value or "spectrolino" in value.lower()


def stamp_instrument_from_source(ti3_path: str | Path, source_txt: str | Path,
                                 fallback: str = _IMPORTED_INSTRUMENT_FALLBACK
                                 ) -> str:
    """Give a converted ``.ti3`` a ``TARGET_INSTRUMENT`` the measurement report
    can show. ``txt2ti3`` doesn't carry the real instrument across — it stamps a
    hard-coded ``"Spectrolino"`` placeholder — so read the instrument from the
    source export's ``INSTRUMENTATION`` header and write it in; when the source
    names no real instrument, use *fallback* so imported files still identify
    themselves in Report Scope. A genuine, non-placeholder ``TARGET_INSTRUMENT``
    already on the file is kept. Returns the value the file ends up with.
    """
    ti3_path = Path(ti3_path)
    try:
        text = read_text(ti3_path, lenient=True)
    except OSError:
        return ""
    m = re.search(r'^\s*TARGET_INSTRUMENT\s+"?(.*?)"?\s*$', text,
                  re.IGNORECASE | re.MULTILINE)
    existing = m.group(1).strip() if m else None
    if existing and not _is_txt2ti3_placeholder_instrument(existing):
        return existing                       # a real instrument — leave it
    i1p_name = read_instrumentation(source_txt)
    # THE NAME ARGYLLCMS KNOWS IT BY (4.3.23): "i1Pro 2" stopped colprof -f
    # with "Unrecognised target instrument"; i1Profiler's own name is kept in
    # a declared keyword beside it (see `argyll_instrument_name`).
    name = argyll_instrument_name(i1p_name) or fallback
    if i1p_name and name != i1p_name and I1P_INSTRUMENT_KEYWORD not in text:
        lines = text.splitlines()
        at = 1 if lines and lines[0].strip().upper().startswith("CTI3") else 0
        lines[at:at] = [f'KEYWORD "{I1P_INSTRUMENT_KEYWORD}"',
                        f'{I1P_INSTRUMENT_KEYWORD} "{i1p_name}"']
        text = "\n".join(lines) + "\n"
        m = re.search(r'^\s*TARGET_INSTRUMENT\s+"?(.*?)"?\s*$', text,
                      re.IGNORECASE | re.MULTILINE)
    if m:
        # Replace txt2ti3's placeholder value in place (its KEYWORD line stays).
        text = re.sub(r'^(\s*TARGET_INSTRUMENT\s+).*$', rf'\1"{name}"', text,
                      count=1, flags=re.MULTILINE)
        ti3_path.write_text(text, encoding="utf-8")
    else:
        # No tag at all: insert one, declared with a KEYWORD line so ArgyllCMS
        # tools still parse the file (mirrors ti3_analysis.mark_verification_ti3).
        lines = text.splitlines()
        at = 1 if lines and lines[0].strip().upper().startswith("CTI3") else 0
        lines[at:at] = ['KEYWORD "TARGET_INSTRUMENT"',
                        f'TARGET_INSTRUMENT "{name}"']
        ti3_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return name


_CXF_NS = {"cc": "http://colorexchangeformat.com/CxF3-core"}
#: The header keyword that says how an import's XYZ was computed from its
#: spectra (4.3.24). Imports made before carry none: their XYZ came from the
#: 10 nm sums and is left exactly as it was written.
XYZ_METHOD_KEYWORD = "CHROMIQ_XYZ_METHOD"
#: Fewer bands than this cannot be integrated as ArgyllCMS does
#: (``workflow.argyll_colorimetry.MIN_BANDS``).
MIN_SPECTRAL_BANDS = 4
XYZ_METHOD_ARGYLL = "ArgyllCMS xspect, D50, 1931 2 degree, 1 nm"
#: The measurement conditions (ISO 13655) an i1Profiler CxF can hold, in the
#: order the condition window lists them. Until 4.3.23 the import took the
#: first of M2, M1, M0 the file held, without asking and without saying so
#: (jctay, printerknowledge, 2026-11-03: he compared ChromIQ's import with his
#: M1 readings, and it was M2). Now the person chooses
#: (`ui.dialogs.cxf_condition_dialog`), and the choice is written into the
#: ``.ti3`` (``MEASUREMENT_CONDITION``).
_CXF_CONDITIONS = ("M0", "M1", "M2")
#: The condition preselected when the file does not say, with certainty,
#: which one i1Profiler was set to: M1 is the ISO 13655 standard for papers
#: with brighteners viewed in daylight (Basti, 2026-11-03).
DEFAULT_CXF_CONDITION = "M1"


def is_cxf(path: str | Path) -> bool:
    """True for X-Rite CxF3 files (i1Profiler's native ``.mxf`` measurements and
    ``.cxf``) — as opposed to the CGATS ``.txt`` exports txt2ti3 reads."""
    return Path(path).suffix.lower() in (".mxf", ".cxf")


@dataclass(frozen=True)
class CxfConditions:
    """What a CxF measurement says about its measurement conditions.

    *available* are the conditions the file holds readings for, in
    :data:`_CXF_CONDITIONS` order. *selected_raw* is i1Profiler's own
    ``SelectedMeasurementCondition`` as the file writes it (None when absent),
    and *selected* the condition that value names WITH CERTAINTY, else None.
    A text label is certain: X-Rite's i1iSis sample writes
    ``"UV excluded [M2]"``. i1Profiler writes a number, and since 4.3.24 the
    numbers 0, 1 and 2 are mapped to M0, M1 and M2: jctay saved one
    measurement three times in i1Profiler 3.8.5 with M0, M1 and M2 chosen,
    and the files differ only in ``SelectedMeasurementCondition="0"``,
    ``"1"`` and ``"2"`` (printerknowledge, 2026-11-04); his files that hold
    only some conditions agree (an M2-only file says "2", an M1+M2 file
    "1"), so the number names the condition itself, not its place among the
    ones the file holds. Any other number names nothing.
    *preselect* is what the window offers first: *selected* when the file
    holds it, else M1 when it holds M1, else the first it holds."""
    available: tuple
    selected_raw: "str | None"
    selected: "str | None"

    @property
    def preselect(self) -> str:
        if self.selected in self.available:
            return self.selected
        if DEFAULT_CXF_CONDITION in self.available:
            return DEFAULT_CXF_CONDITION
        return self.available[0] if self.available else ""

    @property
    def needs_choice(self) -> bool:
        return len(self.available) > 1


_CONDITION_LABEL_RE = re.compile(r"(?<![A-Za-z0-9])M([0-3])(?![0-9])",
                                 re.IGNORECASE)


#: i1Profiler's numbers for its measurement conditions (4.3.24, proved on
#: jctay's files, see :class:`CxfConditions`).
_CXF_CONDITION_NUMBERS = {0: "M0", 1: "M1", 2: "M2"}


def condition_from_label(raw: "str | None") -> "str | None":
    """The condition a ``SelectedMeasurementCondition`` value names with
    certainty, or None. A label that carries one condition token ("UV
    excluded [M2]", "M1", "M0 - No Filter") names it; so does i1Profiler's
    number 0, 1 or 2 (M0, M1, M2; see :class:`CxfConditions`). Any other
    number names nothing, and neither does a label naming two conditions."""
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    if re.fullmatch(r"[-+]?\d+", text):
        # Only i1Profiler's own spellings: "0", "1", "2". "-0", "00" or "+1"
        # are no value it writes, so they name nothing (review r1, L6).
        return {str(k): v for k, v in _CXF_CONDITION_NUMBERS.items()}.get(text)
    found = {f"M{d}" for d in _CONDITION_LABEL_RE.findall(text)}
    return found.pop() if len(found) == 1 else None


def _cxf_root(cxf_path: Path):
    import xml.etree.ElementTree as ET
    try:
        return ET.parse(cxf_path).getroot()
    except ET.ParseError as exc:
        raise _failure(M.M_CONVERT_CXF_UNREADABLE, name=cxf_path.name,
                       detail=str(exc)) from exc


def _cxf_selected_raw(root) -> "str | None":
    """i1Profiler's ``SelectedMeasurementCondition``: an attribute (Prism's
    CustomAttributes) or a ``Tag Name=... Value=...`` (other writers)."""
    for el in root.iter():
        v = el.get("SelectedMeasurementCondition")
        if v is not None:
            return v.strip()
        if (el.get("Name") or "") == "SelectedMeasurementCondition" \
                and el.get("Value") is not None:
            return el.get("Value").strip()
    return None


def _cxf_conditions_of(root) -> CxfConditions:
    kinds = {o.get("ObjectType") for o in root.findall(".//cc:Object", _CXF_NS)}
    available = tuple(c for c in _CXF_CONDITIONS
                      if f"{c}_Measurement" in kinds)
    raw = _cxf_selected_raw(root)
    return CxfConditions(available, raw, condition_from_label(raw))


def cxf_conditions(cxf_path: str | Path) -> CxfConditions:
    """The measurement conditions of the CxF file at *cxf_path*. Raises
    :class:`ReferenceConvertError` when it is not readable XML."""
    return _cxf_conditions_of(_cxf_root(Path(cxf_path)))


#: i1Profiler's instrument names (``MeasurementDevice``) and the names
#: ArgyllCMS knows the same instruments by (``inst_name`` in
#: ``spectro/insttypes.c``; checked against the strings of colprof and
#: spec2cie 3.5.0, 2026-11-03). ArgyllCMS looks the instrument up by this name
#: for FWA compensation, and stopped with "Unrecognised target instrument
#: 'i1Pro 3'" on every import (jctay, 2026-11-03). Keys are lower case with
#: spaces, hyphens and the maker's name removed. The i1iO tables carry an
#: i1Pro of the same generation, and ArgyllCMS drives the i1Pro 3 Plus as an
#: i1Pro 3. The i1iSis is not an ArgyllCMS instrument, so it keeps its name.
_ARGYLL_INSTRUMENT_NAMES = {
    "i1pro": "GretagMacbeth i1 Pro",
    "i1pro1": "GretagMacbeth i1 Pro",
    "i1pro2": "X-Rite i1 Pro 2",
    "i1pro3": "X-Rite i1 Pro 3",
    "i1pro3plus": "X-Rite i1 Pro 3",
    "i1io": "GretagMacbeth i1 Pro",
    "i1io1": "GretagMacbeth i1 Pro",
    "i1io2": "X-Rite i1 Pro 2",
    "i1io3": "X-Rite i1 Pro 3",
    "i1io3plus": "X-Rite i1 Pro 3",
}

#: The header keyword that keeps i1Profiler's own name for the instrument
#: beside the ArgyllCMS name in ``TARGET_INSTRUMENT`` (4.3.23).
I1P_INSTRUMENT_KEYWORD = "CHROMIQ_I1P_INSTRUMENT"


def _instrument_key(name: str) -> str:
    key = re.sub(r"[\s_\-]+", "", str(name).lower())
    for maker in ("x-rite", "xrite", "gretagmacbeth"):
        if key.startswith(maker.replace("-", "")):
            key = key[len(maker.replace("-", "")):]
    return key


def argyll_instrument_name(name: "str | None") -> "str | None":
    """The name ArgyllCMS knows the instrument *name* by, when *name* is one
    of i1Profiler's for an instrument ArgyllCMS supports ("i1Pro 3" ->
    "X-Rite i1 Pro 3"); otherwise *name* unchanged (an ArgyllCMS name, the
    i1iSis, an unknown device, None)."""
    if not name:
        return name
    return _ARGYLL_INSTRUMENT_NAMES.get(_instrument_key(name), name)


def same_instrument(a: "str | None", b: "str | None") -> bool:
    """Whether two ``TARGET_INSTRUMENT`` values name the same instrument,
    counting an import's i1Profiler name ("i1Pro 3", written by 4.3.22 and
    earlier) and its ArgyllCMS name ("X-Rite i1 Pro 3") as one."""
    return argyll_instrument_name(a) == argyll_instrument_name(b)


def _cxf_wavelengths(root, spectrum_el, bands: int):
    """The wavelengths of a CxF reflectance spectrum: its own ``StartWL``, and
    the ``WavelengthRange`` (``StartWL``, ``Increment``) of the
    ColorSpecification it names. 380 nm and 10 nm only where the file says
    nothing (every i1Profiler file seen says both)."""
    import numpy as np
    start = spectrum_el.get("StartWL")
    step = None
    spec_id = spectrum_el.get("ColorSpecification")
    if spec_id:
        for cs in root.findall(".//cc:ColorSpecification", _CXF_NS):
            if cs.get("Id") != spec_id:
                continue
            wr = cs.find(".//cc:WavelengthRange", _CXF_NS)
            if wr is not None:
                step = wr.get("Increment")
                start = start or wr.get("StartWL")
            break
    # The same number format as the spectra (4.3.29): "380" and "10" in
    # every file seen, but a "10,0" must not fall back in silence.
    start = cxf_number_group([start])[0][0] if start is not None else 380.0
    step = cxf_number_group([step])[0][0] if step is not None else 10.0
    if not math.isfinite(start):
        start = 380.0
    if not math.isfinite(step) or step <= 0:
        step = 10.0
    return start + step * np.arange(bands)


def _cxf_patch_label(obj, index: int, count: int) -> str:
    """Which patch the reading *obj* is, in words a person finds on the
    sheet (review r3, R1): its ``SampleName`` tag when it has one (the name
    the chart carries); else its page, row and column from its ``Location``
    tags (i1Profiler counts rows and columns from 0, so 1 is added); else
    its ``Name`` attribute, i1Profiler's internal one ("M1_Measurement137"),
    as a last resort; else only its place among the readings."""
    tags = {}
    for tc in obj.iter():
        if tc.get("Name") is not None and tc.get("Value") is not None:
            tags.setdefault(tc.get("Name"), tc.get("Value").strip())
    if tags.get("SampleName"):
        return M.cxf_nan_patch(index, count, label=tags["SampleName"])
    try:
        return M.cxf_nan_patch(index, count, page=int(tags["Page"]),
                               row=int(tags["Row"]) + 1,
                               column=int(tags["Column"]) + 1)
    except (KeyError, TypeError, ValueError):
        pass
    return M.cxf_nan_patch(index, count,
                           label=(obj.get("Name") or "").strip() or None)


def _nm(v: float) -> str:
    return f"{int(round(v))}" if abs(v - round(v)) < 1e-6 else f"{v:g}"


#: One number written with a DECIMAL COMMA: digits, exactly one comma, digits
#: (an exponent allowed), and no dot.
_DECIMAL_COMMA_RE = re.compile(r"^[+-]?\d+,\d+(?:[eE][+-]?\d+)?$")


def cxf_number_group(texts) -> "tuple[list[float], bool]":
    """The numbers of one CxF value group (one spectrum, or one patch's device
    channels), and whether they were written with decimal commas.

    I1PROFILER WRITES ITS NUMBERS IN THE COMPUTER'S NUMBER FORMAT (4.3.29,
    found while studying jctay's files: an ``.mxf`` saved by i1Profiler on a
    German macOS, ``ChromIQ-work/2026-11-09_jctay/i1p_out``): on a
    decimal-comma locale every reflectance comes out as ``0,056192``,
    which ``float`` refuses, and the whole file was turned away as "not a
    number". A value is read as a decimal comma only when it is digits, ONE
    comma and digits, and only when the whole group agrees: no value in it
    carries a dot. Values with no separator at all ("0", "255") fit either
    form. A group that mixes the two forms, or a value that is no number in
    either, is left for the caller to refuse: such a value comes back as NaN,
    exactly as ``float`` would have failed on it. Never guessed further than
    that (a thousands separator, "1.234,5", is not a CxF number)."""
    vals = [str(t).strip() for t in texts]
    comma = (any(_DECIMAL_COMMA_RE.match(v) for v in vals)
             and not any("." in v for v in vals))
    out = []
    for v in vals:
        if comma and _DECIMAL_COMMA_RE.match(v):
            v = v.replace(",", ".")
        try:
            out.append(float(v))
        except ValueError:
            out.append(float("nan"))
    return out, comma


#: One CGATS token: a quoted string (kept whole, never touched) or a run of
#: characters up to the next space, tab or quote.
_CGATS_TOKEN_RE = re.compile(r'"[^"]*"|[^\s"]+')
#: Data columns that hold names and labels, never measured numbers: their
#: values are text even when they look like "1,5" (SAMPLE_ID, SampleID,
#: SAMPLE_NAME, SAMPLE_LOC, ...).
_TEXT_FIELD_RE = re.compile(r"(ID|NAME|LOC|LABEL|STRING|DATE|TIME)$",
                            re.IGNORECASE)
#: Header keywords whose value CGATS defines as a number (written quoted or
#: not); every other keyword is text and stays exactly as it is.
_NUMERIC_KEYWORD_RE = re.compile(
    r'^(\s*(?:SPECTRAL_START_NM|SPECTRAL_END_NM|SPECTRAL_NORM)\s+"?)'
    r'([+-]?\d+,\d+(?:[eE][+-]?\d+)?)("?\s*)$', re.IGNORECASE)


def cgats_decimal_points(text: str) -> "str | None":
    """*text* (a CGATS text file) with its decimal commas made points, or
    None when there is nothing to do or the file does not say clearly how it
    writes its numbers.

    THE SAME RULE AS THE CxF IMPORT (:func:`cxf_number_group`, 4.3.29),
    applied to i1Profiler's CGATS text export: on a decimal-comma system it
    writes every value as ``0,056192``, and ArgyllCMS ``txt2ti3`` refuses the
    file ("Field 'RGB_R' has unexpected type"). A value is read as a decimal
    comma only when it is digits, ONE comma and digits, and only when the
    whole data block agrees: no value in a number column carries a point.
    Values with no separator at all ("0", "255") fit either form.

    Only numbers are touched, and only where the format defines a number:
    the unquoted values of the number columns between ``BEGIN_DATA`` and
    ``END_DATA``, and ``SPECTRAL_START_NM`` / ``SPECTRAL_END_NM`` /
    ``SPECTRAL_NORM`` in the header. Quoted strings, name and location
    columns (``SAMPLE_NAME`` "1,5" stays "1,5"), the field list and every
    other header line ("ILLUMINANT, D50") are left exactly as they are.

    Nothing is guessed: a file that mixes the two forms ("0,5" beside
    "0.5", or "1.234,5", a thousands separator), a row that does not hold
    one value per field, or a value that is no number in either form, is
    left as it is, so ``txt2ti3`` refuses it with the message it always gave.
    """
    lines = text.splitlines(keepends=True)
    fields: "list[str]" = []
    in_format = in_data = False
    cells = []          # (line index, start, end, column) of number cells
    comma = point = False
    for i, ln in enumerate(lines):
        s = ln.strip()
        if s == "BEGIN_DATA_FORMAT":
            in_format, fields = True, []
            continue
        if s == "END_DATA_FORMAT":
            in_format = False
            continue
        if s == "BEGIN_DATA":
            in_data = True
            continue
        if s == "END_DATA":
            in_data = False
            continue
        if in_format:
            fields += s.split()
            continue
        if not in_data or not s:
            continue
        toks = list(_CGATS_TOKEN_RE.finditer(ln))
        if len(toks) != len(fields):
            return None             # ragged: txt2ti3 decides, as before
        for col, m in enumerate(toks):
            v = m.group(0)
            if v.startswith('"') or _TEXT_FIELD_RE.search(fields[col]):
                continue
            if _DECIMAL_COMMA_RE.match(v):
                comma = True
                cells.append((i, m.start(), m.end()))
            elif "." in v:
                point = True
    if not comma or point:
        return None
    for i, a, b in reversed(cells):
        ln = lines[i]
        lines[i] = ln[:a] + ln[a:b].replace(",", ".") + ln[b:]
    for i, ln in enumerate(lines):
        if ln.strip() == "BEGIN_DATA_FORMAT":
            break
        body = ln.rstrip("\r\n")
        m = _NUMERIC_KEYWORD_RE.match(body)
        if m:
            lines[i] = (m.group(1) + m.group(2).replace(",", ".") + m.group(3)
                        + ln[len(body):])
    return "".join(lines)


@contextmanager
def decimal_point_source(path: str | Path) -> "Iterator[Path]":
    """The file ``txt2ti3`` should read for the CGATS text file *path*:
    *path* itself, or, when it writes decimal commas
    (:func:`cgats_decimal_points`), a copy with decimal points in a
    temporary folder that is removed again when the block ends, however it
    ends. The copy keeps the file's name. THE USER'S FILE IS NEVER WRITTEN.

    The one place every door that hands an i1Profiler CGATS export to
    ``txt2ti3`` gets its numbers read: :func:`convert_i1profiler_measurement`
    (the Measure tab, Build Profile, the calibration and scanner-target
    imports, the Measurement Report, Another reading) and the two doors that
    run ``txt2ti3`` themselves (Tools > Convert i1Profiler > TI3, the Build
    Profile .txt import)."""
    import tempfile
    p = Path(path)
    try:
        fixed = cgats_decimal_points(read_text(p, lenient=True))
    except (OSError, UnicodeError):
        fixed = None
    if fixed is None:
        yield p
        return
    with tempfile.TemporaryDirectory(prefix="chromiq-decimal-points-") as tmp:
        dst = Path(tmp) / p.name
        dst.write_text(fixed.replace("﻿", ""), encoding="utf-8")
        logging.getLogger(__name__).info(
            "i1Profiler import: %s writes its numbers with decimal commas "
            "(a decimal-comma system); read as decimals", p.name)
        yield dst


def cxf_measurement_to_ti3(cxf_path: str | Path, out_ti3: str | Path,
                           condition: "str | None" = None) -> Path:
    """Convert an i1Profiler CxF3 measurement (``.mxf`` / ``.cxf``) straight to an
    Argyll ``.ti3`` — txt2ti3 can't read CxF, and this needs no export step.

    The CxF3 file holds device patches (``Target`` objects, ``ColorRGB``) and the
    readings (``M0/M1/M2_Measurement`` objects, a ``ReflectanceSpectrum`` each) as
    two PARALLEL, index-aligned object lists; we pair them by order, convert the
    reflectance to XYZ under D50 / CIE 1931 2° by ArgyllCMS's own method
    (:mod:`workflow.argyll_colorimetry`, since 4.3.24; the same numbers
    ``spec2cie`` gives, where the 10 nm sums before were 0.05 dE76 away),
    rescale device RGB to Argyll's 0..100, and stamp the instrument + measurement
    date. RGB or CMYK (beta 7); extended inks raise.

    *condition* ("M0", "M1", "M2") names the readings to take; None takes
    :attr:`CxfConditions.preselect` (the file's own setting when it is
    certain, else M1, else the only one there is). Since 4.3.23 the result
    also keeps the chosen readings' spectra (``SPEC_`` columns in percent, the
    wavelengths the file gives), names the condition
    (``MEASUREMENT_CONDITION``) and gives ``TARGET_INSTRUMENT`` the name
    ArgyllCMS knows the instrument by, i1Profiler's own name kept in
    ``CHROMIQ_I1P_INSTRUMENT``.
    """
    import numpy as np
    from workflow.argyll_colorimetry import spectra_to_xyz_like_argyll

    cxf_path = Path(cxf_path)
    root = _cxf_root(cxf_path)
    objs = root.findall(".//cc:Object", _CXF_NS)

    targets = [o for o in objs if o.get("ObjectType") == "Target"]
    # RGB OR CMYK, AND ONE OF THE TWO FOR EVERY PATCH (beta 7, the CMYK/CR30
    # forum report: "allow importing cmyk into a cmyk run"). i1Profiler writes
    # `ColorRGB` on its 0..255 scale and `ColorCMYK` in percent (its own
    # ColorSpaceCMYK/Measurements files: Magenta 100 for a solid), which is
    # already Argyll's 0..100. Extended inks (`ColorCMYKPlusN`) are refused as
    # before: their channel names cannot be told from the file.
    rgb = []
    space = None
    commas = 0          # value groups read with decimal commas (logged once)
    for o in targets:
        c = o.find("cc:DeviceColorValues/cc:ColorRGB", _CXF_NS)
        k = o.find("cc:DeviceColorValues/cc:ColorCMYK", _CXF_NS)
        this = "RGB" if c is not None else "CMYK" if k is not None else None
        if this is None or (space is not None and this != space):
            raise _failure(M.M_CONVERT_CXF_NO_DEVICE_VALUES,
                           name=cxf_path.name)
        space = this
        el, chans = ((c, "RGB") if this == "RGB"
                     else (k, ("Cyan", "Magenta", "Yellow", "Black")))
        texts = [getattr(el.find(f"cc:{ch}", _CXF_NS), "text", None) or ""
                 for ch in chans]
        values, comma = cxf_number_group(texts)
        commas += comma
        if not all(math.isfinite(v) for v in values):
            # A channel that is missing or no number in either form: the
            # file does not give this patch's device values (until 4.3.29 an
            # unhandled ValueError, and a decimal comma was one).
            raise _failure(M.M_CONVERT_CXF_NO_DEVICE_VALUES,
                           name=cxf_path.name)
        rgb.append(values)
    if not rgb:
        raise _failure(M.M_CONVERT_CXF_NO_PATCHES, name=cxf_path.name)

    conds = _cxf_conditions_of(root)
    chosen = (str(condition).strip().upper() if condition
              else conds.preselect)
    if conds.available and chosen not in conds.available:
        # A condition the file does not hold (a stale choice, a caller's
        # mistake): never another condition in silence, and say what is
        # wrong (4.3.24; it used to read "not as many readings as patches").
        raise _failure(M.M_CONVERT_CXF_CONDITION_ABSENT, name=cxf_path.name,
                       condition=chosen,
                       conditions=M.cxf_condition_list(conds.available))
    # (A file with no M0/M1/M2 readings at all says so below: no readings
    # for its patches.)
    meas = [o for o in objs
            if o.get("ObjectType") == f"{chosen}_Measurement"] if chosen else []
    if len(meas) != len(targets):
        raise _failure(M.M_CONVERT_CXF_COUNTS_DIFFER, name=cxf_path.name,
                       patches=len(targets), readings=len(meas))

    refl, first_sp = [], None
    for o in meas:
        sp = o.find("cc:ColorValues/cc:ReflectanceSpectrum", _CXF_NS)
        if sp is None or not sp.text:
            raise _failure(M.M_CONVERT_CXF_NO_SPECTRUM, name=cxf_path.name)
        first_sp = first_sp if first_sp is not None else sp
        texts = sp.text.split()
        numbers, comma = cxf_number_group(texts)
        commas += comma
        values = []
        for v, f in zip(texts, numbers):
            if not math.isfinite(f):
                # "nan" in a .ti3 is no measurement (review r1, L6): refuse
                # the import and name the patch, never write it.
                raise _failure(M.M_CONVERT_CXF_SPECTRUM_NOT_A_NUMBER,
                               name=cxf_path.name,
                               patch=_cxf_patch_label(o, len(refl) + 1,
                                                      len(meas)),
                               value=v)
            values.append(f)
        refl.append(values)
    bands = len(refl[0])
    if any(len(r) != bands for r in refl):
        raise _failure(M.M_CONVERT_CXF_UNEQUAL_SPECTRA, name=cxf_path.name)
    if bands < MIN_SPECTRAL_BANDS:
        raise _failure(M.M_CONVERT_CXF_TOO_FEW_BANDS, name=cxf_path.name,
                       bands=bands)

    lam = _cxf_wavelengths(root, first_sp, bands)
    refl = np.asarray(refl, dtype=float)
    # CxF ColorRGB is 0..255; ColorCMYK is already percent.
    rgb100 = np.asarray(rgb) * ((100.0 / 255.0) if space == "RGB" else 1.0)
    # CxF reflectance is 0..1; an ArgyllCMS .ti3 carries it in percent
    # (chartread's SPEC_ columns), so a value above 2 is already percent.
    spec100 = refl * (1.0 if float(np.nanmax(refl)) > 2.0 else 100.0)
    # D50, 2 degree, Y = 100, computed as ArgyllCMS computes it (1 nm steps
    # over 360-830 nm, its interpolation, end values held): what spec2cie
    # and colprof would make of these spectra (4.3.24, jctay's files).
    xyz = spectra_to_xyz_like_argyll(spec100, lam, illuminant="D50",
                                     observer="1931_2", percent=True)

    i1p_name = _cxf_instrument(root)
    instrument = argyll_instrument_name(i1p_name)
    date = _cxf_measured_date(root, meas)
    lines = ["CTI3", "", 'DESCRIPTOR "Measurement data converted from i1Profiler CxF"',
             'ORIGINATOR "ChromIQ"',
             'KEYWORD "TARGET_INSTRUMENT"', f'TARGET_INSTRUMENT "{instrument}"']
    if i1p_name != _IMPORTED_INSTRUMENT_FALLBACK:
        lines += [f'KEYWORD "{I1P_INSTRUMENT_KEYWORD}"',
                  f'{I1P_INSTRUMENT_KEYWORD} "{i1p_name}"']
    lines += ['KEYWORD "MEASUREMENT_CONDITION"',
              f'MEASUREMENT_CONDITION "{chosen}"',
              f'KEYWORD "{XYZ_METHOD_KEYWORD}"',
              f'{XYZ_METHOD_KEYWORD} "{XYZ_METHOD_ARGYLL}"']
    if date:
        lines += ['KEYWORD "CHROMIQ_MEASURED"', f'CHROMIQ_MEASURED "{date}"']
    grid = _cxf_i1p_grid(root, targets)
    if grid is not None:
        lines += [f'KEYWORD "{I1P_GRID_KEYWORD}"',
                  f'{I1P_GRID_KEYWORD} "{grid.as_keyword()}"']
    if space == "RGB":
        dev_fields, rep = "RGB_R RGB_G RGB_B", "iRGB_XYZ"
    else:
        dev_fields, rep = "CMYK_C CMYK_M CMYK_Y CMYK_K", "CMYK_XYZ"
    spec_fields = " ".join(f"SPEC_{_nm(w)}" for w in lam)
    lines += ['DEVICE_CLASS "OUTPUT"', f'COLOR_REP "{rep}"',
              f'SPECTRAL_BANDS "{bands}"',
              f'SPECTRAL_START_NM "{lam[0]:.6f}"',
              f'SPECTRAL_END_NM "{lam[-1]:.6f}"', "",
              f"NUMBER_OF_FIELDS {5 + len(dev_fields.split()) + bands}",
              "BEGIN_DATA_FORMAT",
              f"SAMPLE_ID SAMPLE_LOC {dev_fields} XYZ_X XYZ_Y XYZ_Z {spec_fields}",
              "END_DATA_FORMAT", "", f"NUMBER_OF_SETS {len(rgb100)}", "BEGIN_DATA"]
    for i, (dev, (x, y, z), sp) in enumerate(zip(rgb100, xyz, spec100), 1):
        d = " ".join(f"{v:.4f}" for v in dev)
        s = " ".join(f"{v:.5f}" for v in sp)
        lines.append(f'{i} "{i}" {d} {x:.6f} {y:.6f} {z:.6f} {s}')
    lines += ["END_DATA", ""]
    out_ti3 = Path(out_ti3)
    if not out_ti3.name.lower().endswith(".ti3"):
        # By name, not by suffix: a stem like "Epson P900 v1.2" has a "suffix"
        # of ".2", and with_suffix() would REPLACE it (core/stem_paths.py).
        out_ti3 = artefact(out_ti3, ".ti3")
    out_ti3.write_text("\n".join(lines), encoding="utf-8")
    if commas:
        logging.getLogger(__name__).info(
            "cxf import: %s writes its numbers with decimal commas (%d value "
            "groups, i1Profiler on a decimal-comma locale); read as decimals",
            cxf_path.name, commas)
    logging.getLogger(__name__).info(
        "cxf import: %s -> %s, condition %s of %s (i1Profiler's setting %r), "
        "%d bands from %s nm, instrument %r (i1Profiler %r)",
        cxf_path.name, out_ti3.name, chosen, "/".join(conds.available),
        conds.selected_raw, bands, _nm(lam[0]), instrument, i1p_name)
    return out_ti3


#: The header keyword that carries i1Profiler's grid from a CxF measurement
#: into the converted ``.ti3`` (4.3.19, §I.14): the ``.ti3`` is all the import
#: judges, and it is the only trace of where i1Profiler put each patch.
I1P_GRID_KEYWORD = "CHROMIQ_I1P_GRID"


@dataclass(frozen=True)
class I1pGrid:
    """The grid i1Profiler laid a measured chart out on, as its file says.

    *columns*, *rows* and *pages* are ``NumberPatchColumns``,
    ``NumberPatchRows`` (the rows of the first page) and ``NumberPatchPages``
    (1 when absent). *patches* is the number of Target objects, *located*
    how many of them carry a whole Location tag (Page, Row, Column), and
    *misplaced* how many of THOSE are not in the cell i1Profiler's own fill
    rule gives that entry on this grid (``i1profiler_export.i1p_location``);
    on more than one page, with the rows of each page taken from the file's
    own Locations and counted on over the pages (4.3.21).
    A file with every Target located and none misplaced is a file whose
    every patch sits where the grid says; comparing the grid with another
    one then compares every cell."""
    columns: int
    rows: int
    pages: int
    patches: int
    located: int
    misplaced: int
    #: An i1iO measurement on several pages only (4.3.116, i1Profiler's i1iO
    #: 2 grid): how many located patches are NOT in their cell, the columns
    #: dealt over the pages in turn (`workflow.i1io.i1profiler_grid.
    #: cell_of`), under the way of numbering the Locations that fits the
    #: file best (*dealt_scheme*, one of `i1profiler_grid.LOCATION_SCHEMES`);
    #: -1 (never written) for every other file, whose keyword therefore
    #: stays as it was.
    dealt_misplaced: int = -1
    dealt_scheme: str = ""

    def as_keyword(self) -> str:
        return (f"columns={self.columns} rows={self.rows} pages={self.pages} "
                f"patches={self.patches} located={self.located} "
                f"misplaced={self.misplaced}"
                + (f" dealt_misplaced={self.dealt_misplaced}"
                   + (f" dealt_scheme={self.dealt_scheme}"
                      if self.dealt_scheme else "")
                   if self.dealt_misplaced >= 0 else ""))

    @classmethod
    def from_keyword(cls, value: str) -> "I1pGrid | None":
        try:
            kv = dict(part.split("=", 1) for part in str(value).split())
            return cls(*(int(kv[k]) for k in (
                "columns", "rows", "pages", "patches", "located",
                "misplaced")), int(kv.get("dealt_misplaced", -1)),
                str(kv.get("dealt_scheme", "")))
        except (KeyError, ValueError, TypeError):
            return None


def i1p_grid_of(ti3_path: "str | Path") -> "I1pGrid | None":
    """The i1Profiler grid a converted ``.ti3`` carries (see
    :data:`I1P_GRID_KEYWORD`), or ``None``: a file converted from a CGATS
    export, from a CxF without the grid attributes, or written by any other
    tool. Reads the header only."""
    try:
        with open(ti3_path, "r", encoding="utf-8", errors="replace") as fh:
            for n, line in enumerate(fh):
                s = line.strip()
                if s == "BEGIN_DATA" or n > 400:
                    break
                m = re.match(rf'^{I1P_GRID_KEYWORD}\s+"([^"]*)"\s*$', s)
                if m:
                    return I1pGrid.from_keyword(m.group(1))
    except OSError:
        return None
    return None


def _cxf_i1p_grid(root, targets) -> "I1pGrid | None":
    """The grid of a CxF measurement, when it carries i1Profiler's
    ``NumberPatchColumns`` and ``NumberPatchRows``; ``None`` otherwise.

    Read only, never used to pair: the readings are paired by their order
    (and, for the turned chart, checked by their device values), exactly as
    before. The Location tags are checked against i1Profiler's own fill rule
    for the grid the file names (measured on every Target of three genuine
    files, ``docs/dev_pxwf_format.md``)."""
    from workflow.i1profiler_export import i1p_location, i1p_page_rows
    attrs = None
    for el in root.iter():
        if el.tag.rsplit("}", 1)[-1] == "CustomAttributes" and (
                el.get("NumberPatchColumns") is not None):
            attrs = el
            break
    if attrs is None:
        return None
    try:
        cols = int(str(attrs.get("NumberPatchColumns")).strip())
        rows = int(str(attrs.get("NumberPatchRows")).strip())
        pages = int(str(attrs.get("NumberPatchPages") or "1").strip())
    except (TypeError, ValueError):
        return None
    if cols <= 0 or rows <= 0 or pages <= 0:
        return None
    n = len(targets)
    rows_total = -(-n // cols)
    cells = []
    for o in targets:
        tags = {}
        for tc in o.findall("cc:TagCollection", _CXF_NS):
            if tc.get("Name") != "Location":
                continue
            for t in tc.findall("cc:Tag", _CXF_NS):
                tags[t.get("Name")] = t.get("Value")
        try:
            cells.append((int(tags["Page"]), int(tags["Row"]),
                          int(tags["Column"])))
        except (KeyError, TypeError, ValueError):
            cells.append(None)
    per_page = i1p_page_rows(rows_total, pages)
    if pages > 1:
        # THE SPLIT IS THE FILE'S OWN (4.3.21, review r1). How i1Profiler
        # shares rows out over pages has been seen only where both readings
        # agree (23 + 23 + 22, 13 + 13 + 13, 10 x 5): "even, larger pages
        # first" and "fill each page, the rest last" fit them alike. So the
        # rows on page k are read from the Locations themselves (the highest
        # row on that page, plus one), and every cell is then checked against
        # the rows counted on over the pages. A file whose pages are not one
        # grid cut into consecutive blocks of rows (a gap, a page missing its
        # top rows, rows that do not add up) puts patches outside their cell
        # and is counted so; it is never fitted to make it agree.
        tops: dict = {}
        for c in cells:
            if c is not None and c[0] >= 1 and c[1] >= 0:
                tops[c[0]] = max(tops.get(c[0], -1), c[1])
        if tops:
            per_page = [tops.get(k, -1) + 1 for k in range(1, max(tops) + 1)]
    located = misplaced = 0
    for j, cell in enumerate(cells):
        if cell is None:
            continue
        located += 1
        try:
            want = i1p_location(j, rows_total, per_page)
        except ValueError:
            want = None
        misplaced += cell != want
    dealt, scheme = -1, ""
    if pages > 1 and "i1io" in str(
            attrs.get("MeasurementDevice") or "").replace(" ", "").lower():
        # AN i1iO MEASUREMENT ON SEVERAL PAGES (4.3.116): i1Profiler deals
        # its columns over the pages in turn, every page holding *rows*
        # rows; each located patch is checked against that cell too, under
        # each way the Locations may be numbered (within the page, or the
        # columns or the rows counted on over the pages: second review of
        # 4.3.116, item 2), and the one that fits best is kept. X-Rite's
        # own i1iO measurement shipped with i1Profiler numbers them within
        # the page ("dealt", 2033 of 2033). Only here, so every other
        # file's keyword is what it always was.
        from workflow.i1io.i1profiler_grid import best_scheme
        scheme, dealt = best_scheme(cells, rows, pages)
    return I1pGrid(cols, rows, pages, n, located, misplaced, dealt, scheme)


def _cxf_instrument(root) -> str:
    """Instrument name from a CxF3 tree. i1Profiler records it as a
    ``MeasurementDevice`` attribute (e.g. ``"i1Pro 2"``) on its measurement spec;
    fall back to the imported-file label when it's absent."""
    for tag in root.iter():
        dev = tag.get("MeasurementDevice")
        if dev and dev.strip():
            return dev.strip()
        name = (tag.get("Name") or "").lower()      # some writers use a Tag
        if name in ("measurementdevice", "devicemodel", "instrument") and tag.get("Value"):
            return tag.get("Value").strip()
    return _IMPORTED_INSTRUMENT_FALLBACK


def _cxf_measured_date(root, meas) -> "str | None":
    """ISO measurement date from a CxF3 tree (a measurement's CreationDate, else
    the file's), or None."""
    for src in (meas[0] if meas else None, root):
        if src is None:
            continue
        cd = src.find("cc:CreationDate", _CXF_NS) if src is not root \
            else root.find(".//cc:FileInformation/cc:CreationDate", _CXF_NS)
        if cd is not None and cd.text:
            m = re.match(r"(\d{4}-\d{2}-\d{2})", cd.text.strip())
            if m:
                return m.group(1)
    return None


# ---------------------------------------------------------------------------
# Which scale are a .ti3's XYZ columns on?
#
# THE MAGNITUDE OF A NUMBER IS NOT AN ANSWER, IT IS ONLY A QUESTION. An XYZ
# column on i1Profiler's 0..1 reflectance-factor scale and one on ArgyllCMS's
# 0..100 scale are two orders of magnitude apart, and the first version of this
# read that apart on the peak alone: "peak at or below 1.5 means a hundredfold
# small". Measured with the real txt2ti3 on 2026-09-11, that RUINS a correct
# measurement of a chart with no light patch in it — a rich-black / Dmax set,
# which ChromIQ's own generators build (patch_generators_nd.rich_black_ramp):
# its peak is 1.3068 on the scale ArgyllCMS means, the rescale multiplies every
# correct number by 100, and the file is destroyed in place.
#
# So a verdict now needs a WITNESS, and a file that carries none is left
# exactly as it is. Two witnesses exist, and the first that applies decides:
#
#   1. THE BARE PAPER. A patch printed with no ink is the medium itself, and no
#      printable medium is black: its Y cannot sit below L* 12.6 (Y 1.5). So a
#      file whose no-ink patch is also its lightest patch, and reads at or below
#      1.5, is on the wrong scale and there is nothing else it could be. This is
#      the whole of the reporting user's case — her 4,000-patch chart's paper
#      white came through as XYZ 0.87254 0.88577 0.86923.
#
#   2. THE SPECTRAL COLUMNS, WHEN THEY CAN BE TRUSTED, for a partial
#      measurement that holds no paper patch at all. See _SPECTRAL_TRUSTED_MAX.
#
# Emissive and input measurements are outside both arguments (a display really
# can be dim, and "no ink" means nothing), so only DEVICE_CLASS "OUTPUT" is
# judged at all.
# ---------------------------------------------------------------------------

#: The band a 0..1-scale XYZ column lives in. A reflectance factor cannot
#: exceed ~1.1, so nothing on that scale is above this; it is the outer gate,
#: never the verdict.
_CIE_UNSCALED_CEILING = 1.5

#: How far below the file's lightest patch the no-ink patch may read and still
#: be believed to BE the lightest one. Instrument noise between bare paper and
#: a 99-%-white ink patch is far inside 3 %; a chart with no paper in it misses
#: by orders of magnitude, not by this.
_PAPER_IS_THE_LIGHTEST = 0.97

#: A spectral column above this (percent reflectance) did not come off an
#: instrument. txt2ti3 guesses the spectral scale the same way this module used
#: to guess the CIE one (``profile/txt2ti3.c`` ~L714: ``if (maxv < 10.0)
#: spec_scale = 100.0``), so on a dark chart whose export was already in percent
#: it multiplies a correct 1.2 % into 120 %. Everything txt2ti3 can write is
#: either at or below ~110 (a genuine percent file, or a 0..1 file correctly
#: lifted) or the product of that misfire. At or below this the spectral columns
#: ARE on the percent scale and can arbitrate; above it they cannot, and the
#: silence is the point — that is the one case where a spectral consistency
#: check is not merely no better than a threshold but wrong in the same
#: direction, and it is why the paper is asked first.
_SPECTRAL_TRUSTED_MAX = 110.0

#: The ratio between a patch's spectral reading and its XYZ_Y that says the two
#: are a hundred apart rather than the same number. Nothing in between is read
#: as anything: a neutral patch's mean reflectance and its Y differ by a few
#: per cent, a saturated one by a factor of a few, never by twenty.
_SPECTRAL_RATIO_BAND = (20.0, 500.0)


def _keyword(lines: "list[str]", name: str) -> str:
    """A CGATS keyword's value, unquoted, or ``""``."""
    pat = re.compile(rf'^\s*{name}\s+"?(.*?)"?\s*$', re.IGNORECASE)
    for ln in lines:
        m = pat.match(ln)
        if m:
            return m.group(1).strip()
        if ln.strip() == "BEGIN_DATA_FORMAT":
            break
    return ""


def _no_ink_columns(fields: "list[str]") -> "tuple[list[int], bool]":
    """(*device column indexes*, *no-ink is the MAXIMUM*) or ``([], False)``.

    ``txt2ti3`` writes either ``RGB_*`` or ``CMYK_*`` on the 0..100 scale
    (``profile/txt2ti3.c`` L624/L644). Bare paper is RGB 100/100/100 and CMYK
    0/0/0/0 — the same patch, spelled at opposite ends.
    """
    for names, at_max in ((("RGB_R", "RGB_G", "RGB_B"), True),
                          (("CMYK_C", "CMYK_M", "CMYK_Y", "CMYK_K"), False)):
        if all(n in fields for n in names):
            return [fields.index(n) for n in names], at_max
    return [], False


def _spectral_columns(fields: "list[str]") -> "list[int]":
    return [i for i, f in enumerate(fields) if f.upper().startswith("SPEC_")]


def _xyz_scale_verdict(lines: "list[str]", fields: "list[str]",
                       body: "list[int]") -> "tuple[bool | None, float]":
    """(*are the XYZ columns on the 0..1 scale?*, *the peak that was seen*).

    ``None`` means NO VERDICT: unreadable, ragged, or a file that carries
    neither witness. The single place the question is answered, so the reading
    that warns and the rewrite that repairs can never disagree about a file.
    """
    if not all(f"XYZ_{c}" in fields for c in "XYZ"):
        return None, 0.0
    cols = [fields.index(f"XYZ_{c}") for c in "XYZ"]
    y_col = cols[1]
    dev_cols, no_ink_at_max = _no_ink_columns(fields)

    peak = 0.0                 # largest |XYZ| anywhere — the outer gate
    y_max = None               # the lightest patch
    paper_y = None             # the lightest NO-INK patch
    seen = False
    for i in body:
        parts = split_row(lines[i])
        # ONE TOKEN PER FIELD, OR NOTHING IS DECIDED. Everything below works by
        # column POSITION, so a row that does not hold every column must stop
        # this dead rather than be indexed into (a short row) or have its
        # columns silently read one place along (a long one).
        if len(parts) != len(fields):
            return None, 0.0
        try:
            peak = max(peak, *(abs(float(parts[c])) for c in cols))
            y = float(parts[y_col])
            dev = [float(parts[c]) for c in dev_cols]
        except ValueError:
            return None, 0.0   # not numbers: nothing can be said about them
        y_max = y if y_max is None else max(y_max, y)
        if dev_cols and (all(v >= 99.5 for v in dev) if no_ink_at_max
                         else all(v <= 0.5 for v in dev)):
            paper_y = y if paper_y is None else max(paper_y, y)
        seen = True
    if not seen:
        return None, 0.0
    if not 0.0 < peak <= _CIE_UNSCALED_CEILING:
        return False, peak     # squarely on ArgyllCMS's scale
    # In the band. Only a witness may turn that into an accusation.
    if _keyword(lines, "DEVICE_CLASS").upper() != "OUTPUT":
        return None, peak      # a display really can be this dim
    if paper_y is not None:
        return bool(y_max and paper_y >= y_max * _PAPER_IS_THE_LIGHTEST), peak
    return _spectral_verdict(lines, fields, body, y_col), peak


def _spectral_verdict(lines: "list[str]", fields: "list[str]",
                      body: "list[int]", y_col: int) -> "bool | None":
    """The second witness: the same patch's own reflectance curve.

    Deliberately NOT a colorimetric integration. The question is whether two
    numbers are the same or a hundred apart, and a row's mean reflectance
    answers it without CIE weighting, numpy, or a second pass over the file's
    illuminant. A full integration would be more precise about a number that
    does not need precision, and this runs on every load of every measurement.
    """
    spec = _spectral_columns(fields)
    if not spec:
        return None
    best_mean = -1.0
    best_y = 0.0
    spec_peak = 0.0
    for i in body:
        parts = split_row(lines[i])
        try:
            vals = [float(parts[c]) for c in spec]
            y = float(parts[y_col])
        except (ValueError, IndexError):
            return None
        spec_peak = max(spec_peak, max(vals))
        mean = sum(vals) / len(vals)
        if mean > best_mean:
            best_mean, best_y = mean, y
    if spec_peak > _SPECTRAL_TRUSTED_MAX:
        return None            # txt2ti3 inflated them; they cannot arbitrate
    if best_y <= 0.0 or best_mean <= 0.0:
        return None
    lo, hi = _SPECTRAL_RATIO_BAND
    ratio = best_mean / best_y
    return True if lo <= ratio <= hi else (False if ratio < lo else None)


def _table(text: str) -> "tuple[list[str], list[str], list[int]] | None":
    """(*lines*, *field names*, *row indexes*) of a CGATS file's first table."""
    lines = text.splitlines()
    try:
        fmt_at = next(i for i, ln in enumerate(lines)
                      if ln.strip() == "BEGIN_DATA_FORMAT")
        fields = lines[fmt_at + 1].split()
        data_at = next(i for i, ln in enumerate(lines)
                       if ln.strip() == "BEGIN_DATA")
        end_at = next(i for i, ln in enumerate(lines) if ln.strip() == "END_DATA")
    except (StopIteration, IndexError):
        return None
    return lines, fields, [i for i in range(data_at + 1, end_at)
                           if lines[i].strip()]


def cie_columns_are_unscaled(ti3_path: "str | Path | None") -> bool:
    """Whether a ``.ti3`` ALREADY ON DISK carries CIE on the 0..1 scale.

    THE REPAIR BELOW GUARDS THE IMPORT, AND EVERY IMPORT ONLY. A measurement
    converted before it existed is still sitting in the run folder, and nothing
    on the way from there to ``colprof`` looks at it again: reproduced on screen
    2026-09-11 with the reporting user's own export, converted the old way and
    opened in her project. Build Profile armed its button, said nothing, and the
    Measurement Report generated and filed a report whose paper white reads
    ``L* 8.0`` and whose every ΔE is meaningless.

    So this is the reading half of the same fact, and it is only a reading: it
    never touches the file. What to do about the answer belongs to the window
    that asks. Nothing is repaired behind the user's back, and nothing is
    refused, because a file the user has not asked us to change is theirs.

    A text scan, not a parse, because this runs on every load of every
    measurement. False for anything it cannot read, for Lab-only and
    spectral-only files (neither can carry this fault), for an empty table, and
    — the point of :func:`_xyz_scale_verdict` — for every file whose numbers
    are small but which carries no witness that they are the wrong ones.
    """
    if ti3_path is None:
        return False
    try:
        text = read_text(Path(ti3_path), lenient=True)
    except OSError:
        return False
    t = _table(text)
    if t is None:
        return False
    return _xyz_scale_verdict(*t)[0] is True


def repair_converted_cie(ti3_path: str | Path,
                         argyll_bin: "str | Path | None" = None,
                         runner: Callable[..., subprocess.CompletedProcess]
                         = subprocess.run) -> str:
    """Make a just-converted ``.ti3``'s CIE columns usable. Returns a note for
    the log, or ``""`` when nothing needed doing.

    ``txt2ti3`` SCALES THE DEVICE AND SPECTRAL COLUMNS AND PASSES CIE STRAIGHT
    THROUGH (``profile/txt2ti3.c`` ~L812: ``setel[k++].d = *((double *)ncie->…``,
    with no factor, where the device and spectral lines either side of it both
    carry one). i1Profiler can export XYZ on the 0..1 reflectance-factor scale
    ArgyllCMS never uses, and then the conversion is silently a hundredfold out:
    measured on a user's own 4,000-patch export, 2026-09-11, paper white came
    through as ``XYZ 0.872540 0.885770 0.869230`` where ``spec2cie`` on the same
    file's spectral gives ``87.25821 88.57786 86.92455``.

    Nothing downstream catches it. ``colprof`` prefers the CIE columns when they
    are there, normalises the A2B tables to the white point and builds a profile
    whose relative tables look ordinary, while the media white it records is
    ``L* 8.0`` instead of ``L* 95`` — so absolute-colorimetric work, paper
    simulation and every number in the measurement report are wrong, and nothing
    says so. The repair is a pure change of scale: the file's own measured
    values, on the scale ArgyllCMS means.

    AND IT ONLY HAPPENS WHEN THE FILE ITSELF SAYS SO. Which scale the numbers
    are on is decided by :func:`_xyz_scale_verdict`, on the bare-paper patch or
    the spectral columns and never on the magnitude alone: a correct
    measurement of a chart with no light patch in it lives in the same band as
    a hundredfold-small one, and the first version of this rewrote such a file
    and destroyed it. A file that carries no witness is left exactly as it is.

    AND WHERE THE EXPORT CARRIED NO CIE AT ALL, ``spec2cie`` IS RUN. An
    i1Profiler CGATS export of RGB + spectral is a complete measurement — it is
    the file the user offered as the one ``txt2ti3`` handles — and txt2ti3
    converts it happily, but into a ``.ti3`` that declares ``COLOR_REP
    "iRGB_XYZ"`` and then carries no ``XYZ_*`` columns at all. ``colprof`` copes
    (it falls back to the spectral); ChromIQ's own reader, its profile engine
    and ``profcheck`` do not.

    ARGYLL'S OWN INTEGRATION, NOT OURS. ChromIQ can compute XYZ from a spectrum
    — ``ti3_analysis`` does, and that is what lets the reader read such a file
    at all — but writing OUR numbers into the file would hand ``colprof`` worse
    input than it would have derived for itself: measured over her 4,011
    patches, the two integrations differ by a mean of **0.17** and a peak of
    **0.55 ΔE76**, because ours resamples a 10 nm spectrum linearly and Argyll's
    does not. ``spec2cie`` is the same tool ``convert_reference`` already uses
    for exactly this, and its numbers ARE the numbers colprof would have used.
    With no ArgyllCMS to run it, nothing is written: a spectral-only ``.ti3`` is
    a file ``colprof`` reads correctly, and making it worse is not a repair.

    Never raises: a file this cannot make sense of is left exactly as it is, and
    the old failure path still runs.
    """
    p = Path(ti3_path)
    try:
        text = read_text(p, lenient=True)
    except OSError:
        return ""
    t = _table(text)
    if t is None:
        return ""
    lines, fields, body = t
    if not body:
        return ""
    if all(f"XYZ_{c}" in fields for c in "XYZ"):
        return _rescale_xyz_columns(p, lines, fields, body)
    if any(f.upper().startswith("LAB_") for f in fields):
        return ""                      # Lab is on its own scale and is fine
    return _add_cie_with_spec2cie(p, fields, argyll_bin, runner)


def _rescale_xyz_columns(p: Path, lines: list, fields: list,
                         body: "list[int]") -> str:
    """The rewrite, on EXACTLY the files :func:`cie_columns_are_unscaled` names.

    One verdict, asked once, so the warning a user reads on a file and the
    rewrite that lands on it can never be about different files.
    """
    unscaled, peak = _xyz_scale_verdict(lines, fields, body)
    if unscaled is not True:
        return ""
    cols = [fields.index(f"XYZ_{c}") for c in "XYZ"]
    for i in body:
        parts = split_row(lines[i])
        for c in cols:
            parts[c] = f"{float(parts[c]) * 100.0:.6f}"
        lines[i] = " ".join(parts)
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return (f"XYZ columns were on the 0..1 scale (peak {peak:g}); "
            f"rescaled to ArgyllCMS's 0..100")


def _add_cie_with_spec2cie(p: Path, fields: list,
                           argyll_bin: "str | Path | None",
                           runner: Callable[..., subprocess.CompletedProcess]
                           ) -> str:
    """Add XYZ (and Lab) to a spectral-only ``.ti3``, IN PLACE, via spec2cie.

    ``spec2cie`` writes a second file, so the result is moved over the original
    only once it exists and still holds the patches — an ArgyllCMS that is not
    installed, or a file it will not read, must leave the input untouched.
    ``COLOR_REP`` keeps saying ``…_XYZ``, so the Lab columns spec2cie adds
    alongside are never the ones ``colprof`` reads (``profout.c`` picks by
    ``COLOR_REP``, ~L985).
    """
    if not argyll_bin or not any(f.upper().startswith("SPEC_") for f in fields):
        return ""
    out = p.with_name(p.stem + "-cie" + p.suffix)
    try:
        _run(Path(argyll_bin), "spec2cie", [str(p), str(out)], runner)
    except (ReferenceConvertError, OSError, subprocess.SubprocessError):
        # A repair that cannot run is not a failure of the import: the file
        # `colprof` can already read is still there, untouched.
        out.unlink(missing_ok=True)
        return ""
    if not out.is_file():
        return ""
    try:
        got = read_text(out, lenient=True)
    except OSError:
        out.unlink(missing_ok=True)
        return ""
    if "XYZ_X" not in got:
        out.unlink(missing_ok=True)
        return ""
    n = sum(1 for ln in _first_table_rows(got))
    p.write_text(got, encoding="utf-8")
    out.unlink(missing_ok=True)
    return (f"the conversion carried no CIE columns; XYZ for {n} patches "
            f"added from the spectral readings with ArgyllCMS spec2cie")


def _first_table_rows(text: str):
    started = False
    for ln in text.splitlines():
        s = ln.strip()
        if s == "BEGIN_DATA":
            started = True
        elif s == "END_DATA":
            return
        elif started and s:
            yield s


def finalize_converted_ti3(ti3_path: str | Path,
                           source_txt: str | Path,
                           argyll_bin: "str | Path | None" = None,
                           runner: Callable[..., subprocess.CompletedProcess]
                           = subprocess.run) -> "tuple[str, str | None]":
    """Finalise a just-converted (txt2ti3) ``.ti3`` from its i1Profiler source:
    stamp the real instrument (over txt2ti3's Spectrolino placeholder) and the
    measurement date, so the measurement report shows the right instrument and
    trends by when the chart was measured, not when it was converted, and put
    right the CIE scale txt2ti3 leaves alone (:func:`repair_converted_cie`).
    Returns ``(instrument, iso_date_or_None)``. THE single place all three
    convert paths call — the Convert i1Profiler → TI3 tool,
    convert_i1profiler_measurement (the scanner-target import), and the Build
    Profile .txt import — so they behave identically (Knut).

    *argyll_bin* is what lets the CIE repair reach ``spec2cie``; without it a
    spectral-only conversion is left as it is, which ``colprof`` still reads."""
    note = repair_converted_cie(ti3_path, argyll_bin, runner)
    if note:
        logging.getLogger(__name__).warning("%s: %s", Path(ti3_path).name, note)
    instrument = stamp_instrument_from_source(ti3_path, source_txt)
    date = stamp_measurement_date_from_source(ti3_path, source_txt)
    # THE CONDITION, WHEN THE EXPORT SAYS IT (review round 1, S4). Not
    # stated: nothing is recorded, and the FWA gate refuses -f for an
    # i1Profiler import of unknown condition.
    condition = read_txt_condition(source_txt)
    if condition:
        from workflow.measurement_condition import record_condition
        record_condition(ti3_path, condition)
    from workflow.ti3_provenance import stamp
    stamp(ti3_path)                         # A10 (4.3.50): the ChromIQ that converted it
    return instrument, date


#: i1Profiler's CGATS export names the condition it was asked to export in
#: ``MEASUREMENT_SOURCE``: "Illumination=D50 ObserverAngle=2 WhiteBase=Abs
#: Filter=No". The four values are i1Profiler's own strings (``strings`` of
#: i1Profiler 3.8, 2026-10-04 work folder ``i203/jctay/i1p_strings.txt``):
#: no filter M0, D50 M1, UVcut M2, Polarized M3. One condition per file.
_TXT_FILTER_CONDITIONS = {"no": "M0", "none": "M0", "d50": "M1",
                          "uvcut": "M2", "polarized": "M3"}


def read_txt_condition(txt_path: str | Path) -> "str | None":
    """The measurement condition an i1Profiler CGATS export names in its
    ``MEASUREMENT_SOURCE`` (``Filter=...``), or None when it names none
    ("Not specified", no ``Filter=``, a value not known)."""
    try:
        text = read_text(Path(txt_path), lenient=True)
    except (OSError, UnicodeDecodeError):
        return None
    head = text.split("BEGIN_DATA_FORMAT", 1)[0]
    m = re.search(r'^\s*MEASUREMENT_SOURCE\s+"?(.*?)"?\s*$', head,
                  re.IGNORECASE | re.MULTILINE)
    if not m:
        return None
    f = re.search(r"\bFilter\s*=\s*([A-Za-z0-9]+)", m.group(1), re.IGNORECASE)
    if not f:
        return None
    return _TXT_FILTER_CONDITIONS.get(f.group(1).lower())


def _run(argyll_bin: Path, tool: str, args: list[str],
         runner: Callable[..., subprocess.CompletedProcess],
         shown: "dict[str, str] | None" = None) -> None:
    """Run ArgyllCMS *tool*; a failure raises M-CONVERT-TOOL-FAILED with the
    tool's own last line, in which each key of *shown* (a temporary copy's
    path) reads as its value (the file the person chose)."""
    exe = argyll_tool_path(argyll_bin, tool)
    if not exe.exists():
        raise _failure(M.M_CONVERT_TOOL_MISSING, tool=exe.name)
    r = run_text([str(exe), *args], runner=runner, capture_output=True)
    if r.returncode != 0:
        tail = (r.stderr or r.stdout or "").strip().splitlines()[-1:]
        # The tool's own line is technical and stays as the tool wrote it;
        # with none, the exit code is the only detail there is, and that one
        # is ours, so it is said in the user's language (4.3.5 beta 7).
        from core.i18n import tr
        detail = tail[0].strip() if tail and tail[0].strip() else \
            tr("{tool}: exit code {code}").format(tool=exe.name,
                                                  code=r.returncode)
        for read_as, shown_as in (shown or {}).items():
            detail = detail.replace(read_as, shown_as)
        raise _failure(M.M_CONVERT_TOOL_FAILED, tool=exe.name, detail=detail)


def convert_reference(
    path: str | Path,
    argyll_bin: str | Path,
    out_dir: str | Path,
    runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
) -> Path:
    """Return a reference file ``scanin`` can read. Ready-to-use files are
    returned unchanged; ``.cxf`` and raw/spectral ``.txt`` are converted into
    *out_dir* via Argyll. Raises :class:`ReferenceConvertError` on failure."""
    p = Path(path)
    kind = classify_reference(p)
    if kind is ReferenceKind.DIRECT:
        return p

    argyll_bin = Path(argyll_bin)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    base = out_dir / p.stem

    if kind is ReferenceKind.CXF:
        # cxf2ti3 <in.cxf> <outbase>  ->  <outbase>.ti3
        _run(argyll_bin, "cxf2ti3", [str(p), str(base)], runner)
        out = artefact(base, ".ti3")
    else:
        # txt2ti3 <in.txt> <tmpbase>  ->  <tmpbase>.ti3   (raw/spectral)
        # spec2cie <tmpbase>.ti3 <out>.cie  ->  adds the XYZ scanin needs
        tmp = out_dir / (p.stem + "_spec")
        _run(argyll_bin, "txt2ti3", [str(p), str(tmp)], runner)
        out = artefact(base, ".cie")
        _run(argyll_bin, "spec2cie", [str(artefact(tmp, ".ti3")), str(out)], runner)

    if not out.is_file():
        raise _failure(M.M_CONVERT_NO_REFERENCE)
    return out
