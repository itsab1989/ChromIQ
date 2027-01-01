"""Working-folder management for ChromIQ sessions.

The folder layout owned by this module (v2, #127):

    work_dir/                          # one per project (target name)
      project.json                     # manifest (schema_version, current_run, runs[])
      Where are my files.txt           # the folder guide (from ui.file_guide)
      cal/                             # optional, shared across runs
        <name>-cal.ti1/.ti2/.ti3/.cal/.icc/.cht/.ps/_NN.tif
        exports/                       # the cal chart's hand-off sidecars
        meta.json
      exports/                         # Tools-menu exports (project-wide)
      runs/
        run1/                          # one folder per profile build
          <name>.ti1/.ti2/.cht/.cie/.ps/.pdf/.channels.json/.strips.json
          <name>_NN.tif                # NN = page index
          <name>.ti3                   # the measurement (chartread output)
          <name>.icc                   # the profile (colprof output)
          preconditioning.ti3 / .icc   # only when run was promoted from a parent
          merged.ti3 / merged.icc      # only when ti3_merge runs (refinement on)
          calibrated.icc               # applycal output
          reads/                       # only when averaging used
          reports/                     # quality checks, refine lists, measurement reports
          exports/                     # hand-off sidecars (-colours / -i1profiler)
          cache/                       # tool intermediates — always safe to delete
          meta.json
        run2/ ...

Everything a user prints, installs or measures stays at the run root (the
Argyll tools are stem+cwd coupled there); the ChromIQ-only paperwork lives in
reports/ / exports/ / cache/. Projects written before #127 (schema_version 1,
everything flat) are migrated in place by ``Project.load``.

All path construction in the app must go through ``Project`` / ``Run`` /
``Calibration`` (or the ``*_subdir`` helpers for explicit external folders).
String-concatenating paths anywhere else is a code smell.
"""
from __future__ import annotations

import fnmatch
import errno
import json
import math
from contextlib import contextmanager
import os
import re
import shutil
import stat as _stat_module
import time
import unicodedata
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from core.keep_files import (COMPLETE, NOTES, KeptFiles, copy_aside,
                             held_elsewhere, hold, let_go, locked_file,
                             put_back, putting_back_began, set_aside)
from core.logger import get_logger
from core.platform_paths import default_output_root
from core.stem_paths import without_ext

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from core.settings import AppSettings

log = get_logger(__name__)

#: The characters a project-folder name may keep, as a predicate rather than a
#: regular expression. It used to be ``re.compile(r"[^\w\-.]+")``, and ``\w``
#: does not match a COMBINING MARK — so a decomposed "Mu"+U+0308 became
#: "Mu_ller" while the precomposed "Müller" came through untouched, and a
#: trailing accent was deleted outright ("café" -> "cafe"). Python's ``re`` has
#: no ``\p{M}``, so the class is spelled out here instead.
#:
#: ``ch.isalnum() or ch == "_"`` is EXACTLY what ``\w`` matches for a str
#: pattern (CPython's SRE tests ``Py_UNICODE_ISALNUM(ch) || ch == '_'``); that
#: equivalence is proved over every code point in
#: tests/test_project_name_keeps_its_accents.py, so nothing that used to be
#: stripped survives the change.
_MARK_CATEGORIES = ("Mn", "Mc")


def _is_variation_selector(ch: str) -> bool:
    """Variation selectors are category Mn but are not part of anybody's name.

    They only pick a glyph shape — VS16 is the "draw the character before me as
    an emoji" switch. Kept out so an emoji still disappears whole: "🎨1" stays
    "1" rather than becoming an invisible "1️".
    """
    cp = ord(ch)
    return 0xFE00 <= cp <= 0xFE0F or 0xE0100 <= cp <= 0xE01EF


_TRAIL   = re.compile(r"^[._-]+|[._-]+$")   # also a trailing "-" from an empty descriptive-prefix tail

# Extensions ChromIQ itself generates during a session. A user-entered target
# name (or a loaded file's stem) must never carry one of these: the name is
# used verbatim as the working-folder name, so a name ending in e.g. ".icm"
# poisons every derived path.
_WORKFILE_EXTS = frozenset({
    ".icc", ".icm", ".mpp",
    ".ti1", ".ti2", ".ti3",
    ".tif", ".tiff",
    ".cal",
})

# Inside a Run.reads_dir, files are read1.ti3, read2.ti3, …
_NEW_READ_RE = re.compile(r"^read(\d+)$")

# ---------------------------------------------------------------------------
# The v2 sub-folder vocabulary (#127, names settled with Knut):
#   reports/ — things ChromIQ tells the user (quality checks, refine lists,
#              measurement reports)
#   exports/ — files made for use outside ChromIQ (same name and meaning as
#              the project-level exports/ folder)
#   cache/   — intermediates any tool can recreate; deleting never loses data
# The Argyll-coupled chain (.ti1→.ti2→.tif/.ps→.ti3→.icc) and its adjacency
# sidecars (channels/strips.json, .cht/.cie) stay flat at the run root.
# ---------------------------------------------------------------------------
REPORTS_DIRNAME = "reports"
EXPORTS_DIRNAME = "exports"
CACHE_DIRNAME   = "cache"
#: In a project: the corrected copies of pictures for the printer's black and
#: white mode (Beta, `workflow.bw_mode.pictures`). They are the user's own
#: files, so the folder has the name the window calls it by, in every language
#: (like exports/ and reports/): what is read on screen is found on disk.
TO_BE_PRINTED_DIRNAME = "To be printed"
#: Inside a run's cache/: the scanner window's working .cht/.cie (#221).
SCANNER_WINDOW_DIRNAME = "scanner-window"
#: Inside a run's cache/: the linear TIFF the scanner window reads from a raw
#: photo (the DCP camera profiles Beta, #223), never written beside the photo.
RAW_PHOTOS_DIRNAME = "raw-photos"
#: #130 — a profiling run's verification activity lives here: the shared verify
#: chart at the folder root, plus one dated sub-folder per verification run.
VERIFICATIONS_DIRNAME = "verifications"
#: The FD-9 Beta's per-Start session evidence (`Run.fd9_sessions_dir`).
FD9_SESSIONS_DIRNAME = "fd9-sessions"
#: The i1iSis drive (Beta): the raw scans of every page read, one file per
#: page (`I1ioTablePlace.isis_scans_dir`). Not in cache/: no tool can make
#: them again, and every new chart sweeps cache/.
ISIS_SCANS_DIRNAME = "isis-scans"
#: The i1iO table drive (part of the i1iO Beta; written by the table panel's job
#: since 4.3.45): one folder per START under it (`Run.i1io_table_session_dir`). At the run root,
#: not in cache/: raw readings and the pending marker are not recreatable.
I1IO_TABLE_DIRNAME = "i1io-table"
#: The marker the table's scan module leaves when a strip move may still be
#: waiting for the instrument's lamp (`workflow.i1io.table.scan.PENDING_MARKER`;
#: a test pins that the two are the same; not imported, so that nothing here
#: loads the table package).
I1IO_TABLE_PENDING_MARKER = "SCAN_MOVE_MAY_BE_PENDING.txt"
#: Written into a table session folder by Discard (`workflow.i1io.table.
#: measurement.DISCARDED`; a test pins that the two are the same): its readings
#: are never used again, and the folder may be set aside (`Run.
#: i1io_table_discarded_sessions`, `Run.i1io_table_session_archive_dir`).
I1IO_TABLE_DISCARDED = "discarded.json"
#: Written into a table session folder when its measurement was saved.
I1IO_TABLE_SESSION_RESULT = "session_result.json"
_I1IO_TABLE_STAMP = re.compile(r"\d{8}-\d{6}(?:_[1-9]\d*)?", re.ASCII)  # ASCII digits only
#: #130 — the copy of the chart a run (or a dated verification) was measured
#: with. Same name at both levels, so one word means one thing.
CHART_SNAPSHOT_DIRNAME = "chart"

#: EVERY FILE THAT BELONGS TO A CHART, named by what follows the chart's stem
#: (4.3.5 beta 5, Knut #182 6167775557 and 6168612728: *"when restoring the
#: used chart, was something else not restored?"*). It was: the colorimetric
#: reference and the print record. Restore Used Chart put them back, and the
#: page redraw that follows a restore then archived them into ``old/`` with
#: the rest of the chart and put back only the ``.ti1``, ``.ti2`` and
#: ``.channels.json`` it had been told about. The chart came back without the
#: file that says its colours were converted through the profile, and without
#: the record that says when and how the sheet was printed, so the warning
#: before a measurement said "Stored chart differs" of the chart just
#: restored, the hover cards fell back to the limits of a chart with estimated
#: colours, and the report found no reference to judge against.
#:
#: ONE LIST, so the snapshot, the restore and the redraw cannot disagree about
#: what a chart is: ``workflow.chart_slot.PROFILING_CHART_SUFFIXES`` is built
#: from it, and the redraw's guard (``ui/tabs/tab_chart.py::
#: _ChartRebuildGuard``) holds every one of them. A new file written beside a
#: chart goes HERE, and ``tests/test_b5_restore_brings_back_every_companion.py``
#: fails until it does: it asks every writer of a chart companion for the name
#: it writes and checks the name is on this list.
#:
#: * ``.ti1`` / ``.ti2`` / ``.channels.json``: the patches, their layout and the
#:   recipe the pages are drawn from;
#: * ``.strips.json``: the strip map a layout-engine chart is read with;
#: * ``.fd9.json``: the FD-9 physical grid and measurement coordinates;
#: * ``.isis.json``: the i1iSis chart's furniture and grid in millimetres
#:   (`workflow.isis.chart`, a Beta); a name, read by nothing while it is off;
#: * ``.barbieri.json``: the Barbieri Spectro 100xy chart's grid, reading
#:   order, check patches and grid numbers (`workflow.barbieri.chart`, a
#:   Beta); a name, read by nothing while it is off;
#: * ``.i1io.json``: the i1iO table chart's marks, rows and patch positions in
#:   millimetres (`workflow.i1io.chart`);
#: * ``.control-strip.json``: the control-strip declaration (Knut 2026-09-19,
#:   "tied to the chart it is made for");
#: * ``-reference.ti3``: the colours a FROM PROFILE GAMUT chart is supposed to
#:   be, and the marker that its patches were converted through the profile
#:   (``workflow.verification_print.colorimetric_reference_for``);
#: * ``.print.json``: how the sheet was printed (``workflow.verification_print.
#:   print_record_path``). It travels with the chart but never decides WHICH
#:   chart it is (``workflow.chart_slot.defines_the_chart``).
#:
#: Page images are not on it: they are redrawn from the recipe, and kept only
#: where there is none (``ChartSlot.files_to_copy``).
CHART_COMPANION_SUFFIXES: "tuple[str, ...]" = (
    ".ti1", ".ti2", ".channels.json", ".strips.json", ".fd9.json", ".control-strip.json",
    "-reference.ti3", ".print.json", ".i1io.json", ".isis.json",
    ".barbieri.json",
)


def chart_companion_names(stem: str) -> "list[str]":
    """Every file name :data:`CHART_COMPANION_SUFFIXES` gives a chart called
    *stem*, in the list's order."""
    return [f"{stem}{suffix}" for suffix in CHART_COMPANION_SUFFIXES]


def chart_companions(folder: "Path | str", stem: str) -> "list[Path]":
    """The companions of the chart *stem* that exist in *folder*, each spelled
    as the volume has it (:func:`resolve_existing`)."""
    folder = Path(folder)
    out = []
    for name in chart_companion_names(stem):
        p = resolve_existing(folder / name)
        if p.is_file():
            out.append(p)
    return out

#: A dated verification-run folder id: "YYYY-MM-DD_HHMMSS" (+ optional "_N").
_VERIFY_ID_RE = re.compile(r"^\d{4}-\d{2}-\d{2}_\d{6}(?:_\d+)?$")

#: Current on-disk project format. 1 = flat run folders (pre-#127),
#: 2 = reports/exports/cache sub-folders, 3 = verification runs moved into
#: runs/runN/verifications/<date>/ (#130). ``Project.load`` migrates in place;
#: formats newer than this open read-normally with a warning flag (see
#: ``Project.schema_too_new``) — the valuable files sit in the same place in
#: every format, so opening can't damage anything.
SCHEMA_VERSION = 3


def reports_subdir(folder: Path | str) -> Path:
    """``<folder>/reports`` — for callers working on an explicit directory
    (e.g. a browsed external ``.ti3``) where threading a ``Run`` through is
    not worth it. Keeps the folder name defined in exactly one place."""
    return Path(folder) / REPORTS_DIRNAME


def to_be_printed_subdir(project_root: Path | str) -> Path:
    """Where a project's corrected copies of pictures go; made only when the
    first one is saved."""
    return Path(project_root) / TO_BE_PRINTED_DIRNAME


def exports_subdir(folder: Path | str) -> Path:
    """``<folder>/exports`` — see :func:`reports_subdir`."""
    return Path(folder) / EXPORTS_DIRNAME


#: i1Profiler's device families the beta "turned" export writes a ``.txf`` for
#: (``workflow.i1profiler_turned``).
I1P_TURNED_FAMILIES = ("i1Pro 2", "i1Pro 3")
#: The i1iO table's file of the same export (an i1iO chart laid out on
#: i1Profiler's grid, `workflow.i1io.i1profiler_export`): not turned.
I1P_TABLE_FAMILY = "i1iO 2"


@dataclass(frozen=True)
class I1ProfilerTurnedFiles:
    """Where the beta "turned" i1Profiler export of one chart lives: beside
    its other hand-off sidecars, named as an extension of the
    ``<stem>-i1profiler.*`` family so a project rename carries it along."""
    folder: Path
    stem: str

    @property
    def order(self) -> Path:
        """Which chart patch each i1Profiler patch-list entry is, and the
        SHA-256 of the ``.ti2`` it was written for. Read back on import."""
        return self.folder / f"{self.stem}-i1profiler-turned.json"

    @property
    def note(self) -> Path:
        """The plain-language how-to (or why-not) note."""
        return self.folder / f"{self.stem}-i1profiler-turned-how-to.txt"

    def txf(self, family: str) -> Path:
        """The i1Profiler test-chart file for *family* ("i1Pro 2" ...)."""
        tag = family.replace(" ", "")
        return self.folder / f"{self.stem}-i1profiler-turned-{tag}.txf"

    def all(self) -> "list[Path]":
        """Every file of the export. An i1iO chart's export holds the
        table's ``.txf`` (4.3.116) and is listed with it only when it is
        there, so a hand-held chart's list is what it always was."""
        table = self.txf(I1P_TABLE_FAMILY)
        return [self.order, self.note,
                *(self.txf(f) for f in I1P_TURNED_FAMILIES),
                *((table,) if table.is_file() else ())]

    @classmethod
    def for_chart(cls, chart_ti2: "Path | str") -> "list[I1ProfilerTurnedFiles]":
        """Every place a chart's turned export may be: ``exports/`` beside it
        (Create Chart) and the chart's own folder (the TI2 layout editor
        writes its sidecars there)."""
        p = Path(chart_ti2)
        return [cls(exports_subdir(p.parent), p.stem), cls(p.parent, p.stem)]


#: `exports/<stem>-sheet_01.tif`: a printed sheet of an i1iO chart whose pages
#: are pieces of larger sheets (`workflow.i1io.sheets`).
_SHEET_FILE = re.compile(r"(.+)-sheet_(\d{2,})(?:-\d+)?$")


@dataclass(frozen=True)
class I1ioSheetFiles:
    """Where the printed sheets of one i1iO chart live, when its pages are
    pieces of larger sheets: in ``exports/`` beside the chart, built from the
    chart's own page images and rebuilt whenever they do not fit those."""
    folder: Path
    stem: str

    @property
    def record(self) -> Path:
        """Which pieces each sheet holds and the checksums of their pages."""
        return self.folder / f"{self.stem}-sheets.json"

    def sheet(self, number: int, other: int = 0) -> Path:
        """The printed sheet *number* (from 1); with *other* under another
        name, when a file that is not ChromIQ's has the first one."""
        tail = f"-{int(other)}" if other else ""
        return self.folder / f"{self.stem}-sheet_{int(number):02d}{tail}.tif"

    @classmethod
    def for_chart(cls, chart_ti2: "Path | str") -> "I1ioSheetFiles":
        p = Path(chart_ti2)
        return cls(exports_subdir(p.parent), without_ext(p, ".ti2").name)


def sheet_of_chart(path: "Path | str") -> "tuple[Path, int] | None":
    """``(the chart's .ti2, sheet number)`` of a printed sheet image
    (`I1ioSheetFiles`), None for every other file: a page image is told by its
    name alone, and nothing on disk is asked about it."""
    p = Path(path)
    if p.parent.name not in (EXPORTS_DIRNAME, CACHE_DIRNAME):
        return None                 # (cache/: the copy a print converted)
    m = _SHEET_FILE.fullmatch(p.stem)
    if m is None:
        return None
    ti2 = p.parent.parent / f"{m.group(1)}.ti2"
    return (ti2, int(m.group(2))) if ti2.is_file() else None


def beside_the_chart(path: "Path | str") -> Path:
    """The path whose folder and stem the chart's other files are found by
    (``<stem>.channels.json``, ``.ti2``, ``.i1io.json``): a printed sheet's
    chart, any other image itself."""
    got = sheet_of_chart(path)
    return Path(path) if got is None else got[0].with_name(
        without_ext(got[0], ".ti2").name + ".tif")


# Declutter-on-load (#36, Knut): the exact families ChromIQ itself writes, keyed
# to the v2 sub-folder they belong in. Deliberately narrow — only files matching
# these patterns move; anything else (user files, the Argyll-coupled chart chain)
# is left exactly where it is. The chart's OWN <name>.cht / <name>.cie never
# match (the cache patterns all require a -patchbox/-sample/-aligned tail).
_DECLUTTER_MAP = (
    (REPORTS_DIRNAME, (
        re.compile(r"^Quality_Check_\d+_.+\.txt$"),
        re.compile(r"^Refine_Strips_.+\.txt$"),
        re.compile(r"^Verify_Profile_\d+_.+\.txt$"),
        re.compile(r"^Verify_Reference_\d+_.+\.txt$"),
        re.compile(r"^report_.+\.json$"),
    )),
    (EXPORTS_DIRNAME, (
        re.compile(r"^.+-colours\.txt$"),
        re.compile(r"^.+-i1profiler\.(txt|pxf)$"),
    )),
    (CACHE_DIRNAME, (
        re.compile(r"^.+-patchbox\.cht$"),
        re.compile(r"^.+-patchbox-sample\.cht$"),
        re.compile(r"^.+-sample\.cht$"),
        re.compile(r"^.+-aligned\.cht$"),
        re.compile(r"^.+-aligned-patchbox.*\.cht$"),
        re.compile(r"^.+-diag\.tif$", re.IGNORECASE),
    )),
)


def _as_on_disk(paths: "list[Path]") -> "list[Path]":
    """Those of *paths* that exist, each spelled as its folder lists it.

    The turned file names are built from the chart's stem, which may be
    composed while the folder holds the decomposed spelling (a project such
    as "Café" restored from an HFS+ volume, review 4.3.17 r4, NIT-1). The
    folder is listed and compared on the composed spelling, so the path
    returned is the one a glob of that folder returns too."""
    out: list[Path] = []
    by_folder: dict = {}
    for q in paths:
        by_folder.setdefault(q.parent, set()).add(nfc(q.name))
    for folder, wanted in by_folder.items():
        try:
            entries = sorted(folder.iterdir())
        except OSError:
            continue
        for e in entries:
            if nfc(e.name) in wanted and e.is_file():
                out.append(e)
    return out


def maybe_declutter_on_load(path: "Path | str | None", settings) -> int:
    """Declutter the folder holding *path* when the user's ``declutter_on_load``
    preference is on (#36). A no-op when the setting is off, *path* is falsy, or
    nothing matches. Never raises — decluttering must not block a file load."""
    if not path:
        return 0
    try:
        if settings is not None and not settings.get("declutter_on_load", True):
            return 0
    except Exception:  # noqa: BLE001 — a settings hiccup must not block loading
        pass
    try:
        return declutter_folder(Path(path).parent)
    except Exception:  # noqa: BLE001
        return 0


def declutter_folder(folder: "Path | str") -> int:
    """Tidy a legacy flat folder into the v2 sub-folder layout (#36, Knut).

    Moves only the files ChromIQ itself writes — quality/verify reports and
    measurement JSON into ``reports/``, hand-off sidecars into ``exports/``,
    scanner-tool intermediates into ``cache/`` — creating the sub-folders as
    needed. User files and the Argyll-coupled chart chain are never touched,
    nothing is renamed or deleted, and a name clash leaves the file in place.
    Safe on any folder: one with no matching files is left untouched (no empty
    sub-folders created). Returns the number of files moved.

    Called by the file-load flows when Preferences → "Declutter files when
    loading from legacy folders" is on, so opening an old project tidies it.
    """
    folder = Path(folder)
    if not folder.is_dir():
        return 0
    moved = 0
    try:
        entries = sorted(folder.iterdir())
    except OSError:
        return 0
    for f in entries:
        try:
            if not f.is_file():
                continue
        except OSError:
            continue
        for dirname, patterns in _DECLUTTER_MAP:
            if any(rx.match(f.name) for rx in patterns):
                dst_dir = folder / dirname
                try:
                    dst_dir.mkdir(parents=True, exist_ok=True)
                    dst = dst_dir / f.name
                    if dst.exists():
                        log.warning("declutter: %s already exists, leaving %s",
                                    dst, f)
                    else:
                        shutil.move(str(f), str(dst))
                        log.info("declutter: %s -> %s/", f.name, dirname)
                        moved += 1
                except OSError as exc:
                    log.warning("declutter: could not move %s: %s", f, exc)
                break
    return moved


def cache_subdir(folder: Path | str) -> Path:
    """``<folder>/cache`` — see :func:`reports_subdir`."""
    return Path(folder) / CACHE_DIRNAME


#: ``Path.glob`` is case-insensitive on Windows and case-sensitive everywhere
#: else. :func:`files_matching` reproduces that rather than changing it.
#:
#: READ AT CALL TIME, ON PURPOSE. This branch is dead on macOS and Linux, so the
#: whole gate ran past it for as long as it existed; a test that rebinds this
#: name is the only way it is ever executed here.
#: ``tests/test_a_name_is_not_a_pattern.py`` does exactly that.
#:
#: AND IT IS THE *MATCHING* RULE, NOT THE FILESYSTEM'S. Do not read this line
#: as "macOS is case-sensitive": a default APFS volume is **case-insensitive**,
#: measured on the owner's Mac (``mkdir Chart`` then ``mkdir chart`` ->
#: ``FileExistsError``, and ``os.path.samefile`` says True). So macOS gets
#: Windows' filesystem with Linux's matching rule, and a file whose name
#: differs from the stem only by case is invisible to
#: :func:`stem_files` there — while the same file is found on Windows.
#: ChromIQ writes those files itself, from the folder's own name, so it does
#: not reach that state on its own; a file renamed by hand in Finder does.
#: Left as it is deliberately, because lowering both sides everywhere would
#: change matching on the case-SENSITIVE volumes ChromIQ also runs on (an APFS
#: volume formatted case-sensitive, and every ordinary Linux one), where two
#: files that differ by case really are two files.
#: ``tests/test_two_names_differing_only_by_case.py`` measures all of this.
#:
#: It lowercases the PATTERN as well as the name, which would mangle a genuine
#: character range (``[A-Z]`` -> ``[a-z]``). Every literal now arrives escaped —
#: ``[*]``, ``[?]``, ``[[]``, all case-free — so there is nothing left in a
#: ChromIQ pattern for that to damage, and lowering both sides is what
#: case-insensitive matching means.
_NAME_CASEFOLD = os.name == "nt"


def nfc(name: str) -> str:
    """*name* with its accents composed — the one spelling ChromIQ compares on.

    "Müller" is a single character U+00FC when a Mac keyboard types it and two
    ("u" + U+0308) when the same name comes back off a Mac OS Extended (HFS+)
    volume. HFS+ stores every filename decomposed, and ``shutil.copytree`` back
    onto APFS keeps that spelling, so a project restored from a Time Machine
    disk or an older external drive is spelled differently from the one that
    left. See :func:`files_matching` for why that matters.
    """
    return unicodedata.normalize("NFC", name)


def _has_no_other_spelling(name: str) -> bool:
    """Whether *name* is the only string that can name this file.

    A name has an alternative spelling only when it is one member of a Unicode
    canonical-equivalence class with more than one member. Two things put it in
    such a class, and nothing else does: a character that HAS a canonical
    decomposition (``ü`` -> ``u`` + U+0308, and every Hangul syllable), or two
    combining marks that could be written in another order. So a name with no
    combining marks that NFD leaves alone is alone in its class, and a directory
    listing could not possibly turn up another spelling of it.

    THIS REPLACED ``str.isascii()``, WHICH WAS THE WRONG QUESTION. It is the
    right answer for ASCII, but it made every non-ASCII name pay for a listing
    — and Greek, Turkish, Cyrillic, CJK and emoji names have no other spelling
    either, so they paid for a scan that could never match (review round 2).
    ASCII is still checked first because it is a single flag test on the str
    object, and it is the overwhelming majority.
    """
    if name.isascii():
        return True
    if any(unicodedata.combining(ch) for ch in name):
        return False                         # marks: they can be reordered
    return unicodedata.normalize("NFD", name) == name


def resolve_existing(path: Path) -> Path:
    """*path* as this volume really spells it — the accent spelling, and only that.

    WHY A PATH HAS TO BE RESOLVED AT ALL
    ------------------------------------
    ``Path.exists()`` is the filesystem's answer, and the filesystems disagree.
    macOS (APFS/HFS+) is normalisation-INSENSITIVE, so
    ``(run.dir / "Müller.ti2").exists()`` is True whether the name on disk is
    composed or decomposed. **NTFS is normalisation-SENSITIVE, and so is every
    ordinary Linux volume**: the two spellings are two different names, and one
    does not find the other. A project that came home from a Mac OS Extended
    backup therefore holds decomposed file names, and on Windows
    ``chart_ti2.exists()`` answers False with the chart sitting in the folder —
    measured on NTFS, not reasoned (``tests/test_a_decomposed_name_finds_its_files.py``).

    :func:`files_matching` already solves this for LISTINGS. This solves it for
    the single named artefact, which a listing cannot: ``<stem>.ti2`` is one
    file, asked for by name.

    IT RETURNS A PATH THAT OPENS, WHICH IS THE WHOLE POINT. Answering "yes it
    is there" and handing back a spelling that ``open()`` then refuses would
    move the failure rather than fix it, so the *existing* spelling is what
    comes back — ready to be read, copied or written through.

    THE EXACT SPELLING ALWAYS WINS. The first thing this does is ask for the
    path it was given; only when that is not there does it look for a name that
    differs from it by normalisation alone. So when BOTH spellings exist — two
    genuinely different files on a sensitive volume — the caller gets the one it
    named, exactly as before, and nothing is ever silently swapped for a
    neighbour. When neither exists, the path is returned unchanged, so writers
    still create the canonical (composed) spelling on a fresh run; when a
    decomposed file IS there, a writer overwrites *it* rather than laying a
    second, identical-looking chart beside it.

    CASE IS FOLDED EXACTLY WHERE THE FILESYSTEM FOLDS IT, and nowhere else —
    ``_NAME_CASEFOLD``, the same flag :func:`files_matching` uses eighty lines
    above, so the two cannot drift apart. They did, and it mattered: rename a
    restored project's folder to another case and the stem arrives upper-case
    while the file is lower-case AND decomposed. NTFS folds the case but not the
    accents, so ``exists()`` says no; a comparison that folds the accents but
    not the case says no as well; and ``stem_files``, which folds both, went on
    finding the file. The listing saw a chart the accessor did not — this fix
    switched itself off (review round 2, A-1). Folding here can never conflate
    two real files, because on the one platform where it is done the filesystem
    itself refuses to hold two names differing only by case. On Linux, and on a
    case-SENSITIVE APFS volume, ``_NAME_CASEFOLD`` is False and two such names
    stay two files.

    IT COSTS ONE ``stat`` IN EVERY CASE THAT WORKS TODAY. The hit path is the
    ``exists()`` that was already being paid. The directory listing happens only
    when the file is genuinely absent under the given spelling AND the name
    could have another spelling at all — which is decided by
    :func:`_has_no_other_spelling`, not by ``str.isascii()``. That mattered: a
    Greek, Turkish, Cyrillic, CJK or emoji project name is not ASCII and paid
    for a listing that could never match.
    """
    if path.exists():
        return path                          # the spelling asked for is there
    name = path.name
    if _has_no_other_spelling(name):
        return path                          # nothing else could be on disk
    want = nfc(name)
    if _NAME_CASEFOLD:
        want = want.lower()
    try:
        with os.scandir(str(path.parent)) as entries:
            same = sorted(
                e.path for e in entries
                if (nfc(e.name).lower() if _NAME_CASEFOLD else nfc(e.name)) == want)
    except (OSError, ValueError):
        return path                          # unreadable parent: nothing to add
    if not same:
        return path
    if len(same) > 1:
        # Canonically equivalent yet distinct names (combining marks in another
        # order). SORTED, so the answer is the same on every call and on every
        # volume — not "whichever one the directory happened to list first",
        # which is an ordering neither Python nor the filesystem promises.
        # `tests/…::test_which_of_several_spellings_wins_is_not_the_listing_order`
        # feeds the entries in reverse to prove the sort is what decides.
        log.warning("More than one spelling of %s on disk: %s — using %s",
                    name, [Path(p).name for p in same], Path(same[0]).name)
    return Path(same[0])


#: colprof's own profile kept beside a profile the new engine built; see
#: :attr:`Run.colprof_comparison_icc`.
COLPROF_COMPARISON_NAME = "colprof-comparison.icc"

#: The black and white profile of a run whose chart is one for the printer's
#: black and white mode (Beta), and its record: `workflow.bw_mode.profile`.
GREYSCALE_ICC = "greyscale.icc"
GREYSCALE_RECORD = "greyscale.json"
#: The same correction as a profile for picture programs, the one that
#: "Install Profile" copies: `workflow.bw_mode.export`. With spaces, which no
#: project name keeps, so no profile of a run can ever have this name.
GREYSCALE_PRINT_ICC = "Black and white only.icc"


def profile_file(icc: Path, icm: Path) -> Path:
    """The profile colprof wrote: *icc*, or *icm* when only that one exists.

    ArgyllCMS appends its platform's ICC extension to the basename it is
    given, and on Windows that extension is ``.icm``. Asking for ``.icc``
    alone made every built profile on Windows invisible: a verification was
    refused with "This run has no profile to verify yet" beside the profile
    colprof had just written (forum report, issue #210).

    When BOTH exist the newer one wins, because the older is a leftover: a
    profile renamed to ``.icc`` by hand, then rebuilt as ``.icm``, must not
    keep answering for the run. Neither existing gives *icc*, so a writer
    still creates the canonical name.
    """
    if not icm.exists():
        return icc
    if not icc.exists():
        return icm
    try:
        return icm if icm.stat().st_mtime > icc.stat().st_mtime else icc
    except OSError:
        return icc


def is_greyscale_icc(path: "Path | str") -> bool:
    """Whether *path* is a run's black and white profile, ``greyscale.icc``,
    and not the colour profile of a project called "Greyscale", which has the
    same file name (on a disk that ignores the case, or in lower case). What
    is IN it decides: the black and white one is a grey profile, a printer's
    colour profile never is."""
    path = Path(path)
    if path.name.casefold() != GREYSCALE_ICC:
        return False
    try:
        with open(path, "rb") as f:
            return f.read(20)[16:] == b"GRAY"
    except OSError:
        return False


def _existing_folder_spelling(parent: Path, name: str) -> str:
    """The name *parent* really holds for *name*, when the two are one folder.

    A default macOS APFS volume and every Windows volume are case-insensitive
    and case-PRESERVING: ``<parent>/chart`` opens a folder called ``Chart`` and
    keeps calling it ``Chart``. So a name typed in the other case names an
    existing project, and taking the typed spelling as the project's name makes
    the run's file stem disagree with the folder it sits in.

    Returns *name* unchanged when nothing on disk matches, when the exact
    spelling is there, or when the volume is case-sensitive — for which
    ``(parent / name).exists()`` is the filesystem's own answer, rather than a
    guess about the platform.

    CASE ONLY, and ``str.lower`` is what keeps it that way. An accent spelled
    differently — ``Müller`` composed against the decomposed form an HFS+
    volume hands back — is the problem :func:`nfc` and :func:`files_matching`
    already solve, in their own way, and quietly adopting a decomposed name
    here would change what ``tests/test_project_name_keeps_its_accents.py``
    pins. It cannot happen: lowering a combining mark leaves it a combining
    mark, so the two spellings do not compare equal and the loop walks past.
    An explicit NFC guard stood here as well and was removed, because no
    mutation of it could be made to change any outcome.

    AND THE ACCENT CASE IS THEREFORE NOT HANDLED HERE — DELIBERATELY, WITH A
    KNOWN COST. On a normalisation-sensitive volume (NTFS, ext4) a project whose
    folder arrived decomposed is NOT found by the composed name the user types
    into the Create Chart name box, so `working_dir()` points at a folder that
    does not exist and the next `project()` call CREATES it: two project folders,
    side by side, spelled differently and drawn identically by every font on the
    machine. Reproduced on NTFS (review round 2, E-1) and pinned by
    ``tests/test_a_decomposed_name_finds_its_files.py::
    test_a_typed_composed_name_does_not_yet_find_a_decomposed_project_folder``
    so it is a measured fact rather than a surprise.

    Adopting the folder's accent spelling here would fix it and would break
    something load-bearing: `_sanitise` normalises to NFC (
    ``test_the_folder_name_is_always_nfc``) and `working_dir` RE-CLEANS the
    stored target name on every call and compares it to what it stored — so a
    decomposed `_target_name` would not survive its own round trip, the way a
    differently-CASED one does (`_sanitise` preserves case, so case is a fixed
    point and an accent spelling is not). Making it work means changing either
    the NFC invariant or that compare, and both are pinned behaviour with a
    documented reason. That is a decision to be taken and reviewed, not one to
    slip into a bug fix — so it is named here and left.

    Note what this does NOT affect: every route that reaches a project through
    the FOLDER rather than a typed name — the project picker, `open_project_at`,
    session restore — takes the folder's own spelling and works today. It is the
    name box alone.
    """
    if not name:
        return name
    try:
        if not (parent / name).exists():
            return name                     # nothing there, nothing to adopt
        with os.scandir(str(parent)) as entries:
            found = [e.name for e in entries if e.is_dir()]
    except (OSError, ValueError):
        return name
    if name in found:
        return name                         # the exact spelling is on disk
    for other in found:
        if other.lower() == name.lower():
            return other
    return name


#: ``*``, ``?`` and ``[`` are the only characters `fnmatch` treats as syntax.
#: A closing ``]`` with no class open is already a literal, so it is left alone
#: — escaping it would only make the pattern harder to read in a log line.
_GLOB_META = re.compile(r"([*?\[])")


def glob_escape(name: str) -> str:
    """*name* as a pattern that matches *name* and nothing else.

    A PROJECT FOLDER IS NAMED BY A PERSON, NOT BY US. ``_sanitise`` maps ``[``,
    ``]``, ``*`` and ``?`` to ``_``, so ChromIQ can never *create* a folder
    holding one — but ``open_project_at`` opens whatever folder the user picked,
    under the name it has on disk, and Finder will happily rename a project to
    ``Canon-Pro300 [test]``. Interpolated straight into ``f"{stem}*.tif"`` that
    name stops being a name and becomes syntax:

    * ``[`` and ``]`` open a character class, so ``Chart [v2]_01.tif`` does not
      match ``Chart [v2]*.tif`` — ``chart_ti2.exists()`` says True, the chart
      tiffs come back empty, and the Chart tab says there is no chart with four
      page bitmaps sitting in the folder. The identical signature to the HFS+
      decomposed-name fault :func:`files_matching` was written for;
    * ``*`` and ``?`` OVER-match, and pull in a file belonging to a project with
      a different name — which then gets printed, copied or **archived** as if
      it were a page of this chart.

    Escaping wraps each metacharacter in a one-character class (``*`` -> ``[*]``),
    which `fnmatch` reads as the literal. ``glob.escape`` does the same thing but
    splits a Windows drive letter off first; these are single path components,
    where that is meaningless, so this does it without the drive rule and behaves
    identically on all three platforms.

    Prefer :func:`stem_files` to calling this by hand — see its docstring for
    why the escaping belongs on the far side of the call.
    """
    return _GLOB_META.sub(r"[\1]", name)


# printtarg writes ONE page as ``<stem>.tif`` and SEVERAL as ``<stem>_01.tif``,
# ``<stem>_02.tif``, … so a trailing ``_<digits>`` on a page bitmap may be a page
# number or may be the last thing the user typed. See `chart_stem_from_pages`.
_PAGE_TAIL_RE = re.compile(r"(.+?)_\d+$")

# The tables a chart is known by. `.ti2` is printtarg's own output and the file
# every downstream step opens; `.ti1` covers a chart handed to printtarg from a
# prebuilt patch set, and `.cht` a scanner-target build.
_CHART_TABLE_EXTS = (".ti2", ".ti1", ".cht")


def chart_stem_from_pages(tiffs: "list[Path] | tuple[Path, ...]",
                          fallback: str = "chart") -> str:
    """The chart's file stem, given its page bitmaps.

    THE NAME ALONE CANNOT ANSWER THIS, AND GUESSING FROM IT LOSES USER WORK.
    A single-page chart is ``<stem>.tif``; a multi-page one is ``<stem>_01.tif``.
    So ``Moab_Satin_240.tif`` is either page 240 of a chart called "Moab_Satin"
    or the whole of a chart called "Moab_Satin_240" — and "Moab Entrada 240" is
    an ordinary thing to call a paper. Stripping the tail unconditionally (which
    is what `_on_generate_finished` did) built every downstream path from
    ``Moab_Satin``: the hand-off sidecars were written off a ``.ti1`` that does
    not exist and vanished into a `log.warning` the user never sees, meta.json
    was never stamped, a phantom ``Moab_Satin.channels.json`` was left behind,
    and a non-existent ``.ti2`` was handed to `chart_finished` and on into the
    Measure tab. The only visible symptom was three missing lines in the log.

    So ask the disk instead of the name: the stem is whichever candidate the
    chart's own tables are actually called. `Path.exists` is used rather than a
    glob because APFS matches accent spellings and `Path.glob` does not (see
    :func:`files_matching`), and because these are exact names, not patterns.

    Falls back to the old name-only reading when no table is on disk yet, so a
    caller in a flow that has not written one is no worse off than before.

    ONE TABLE AT A TIME, FOR BOTH NAMES: ``.ti2`` first, then ``.ti1``, then
    ``.cht``. Asking every table of the page-numbered name first let a
    leftover answer for a chart that has its ``.ti2``: a multi-page scanner
    target writes ``<stem>_01.cht`` (``scanin_target.py``,
    ``layout_engine/chart.py``), and a forum user's run held a ``<stem>_01``
    table that was not the ``.ti2``. Every multi-page build in that run then
    answered ``<stem>_01``: "could not stamp chart meta.json ...
    <stem>_01.ti2" in his log, 89 times over three versions, and a ``.ti2``
    that does not exist went on to the Measure tab. A chart just built always
    has its ``.ti2``, so that decides first.
    """
    if not tiffs:
        return fallback
    first = Path(tiffs[0])
    folder, full = first.parent, first.stem
    m = _PAGE_TAIL_RE.match(full)
    trunc = m.group(1) if m else None
    for ext in _CHART_TABLE_EXTS:
        for cand in ((full, trunc) if trunc else (full,)):
            if (folder / f"{cand}{ext}").exists():
                return cand
    return trunc or full


def stem_files(folder: "Path | str | None", stem: str,
               *tails: str) -> list[Path]:
    """The files in *folder* called *stem* + one of *tails*.

    THE POINT OF THE SEPARATE ARGUMENT. Every caller of :func:`files_matching`
    in ChromIQ wanted the same thing: "the files whose name starts with this
    LITERAL stem". Written as ``files_matching(d, f"{stem}*.tif")`` the literal
    and the wildcard arrive as one string, and by then nothing can tell which
    ``*`` the caller meant and which one came out of somebody's folder name — so
    the fault could only ever be fixed one interpolation at a time, and the next
    interpolation somebody writes brings it back. Passing the stem as its own
    argument means the escaping happens once, here, and a metacharacter in a
    name can no longer reach the matcher at all.

    *tails* are the patterns (``"*.tif"``, ``"_*.tif"``, ``".ti2"``, ``"*"``);
    the stem is never one. ``tests/test_a_name_is_not_a_pattern.py`` fails if an
    f-string is ever handed to ``files_matching`` again.
    """
    esc = glob_escape(nfc(stem))
    return files_matching(folder, *(esc + t for t in tails))


def files_matching(folder: "Path | str | None", *patterns: str) -> list[Path]:
    """The files in *folder* matching any of *patterns*, ACCENT-SPELLING AND ALL.

    WHY THIS EXISTS, AND WHY ``Path.glob`` CANNOT BE USED FOR A STEM
    ---------------------------------------------------------------
    Every *existence* check in ChromIQ asks the filesystem, and APFS is
    normalisation-INSENSITIVE: ``(run.dir / "Müller.ti2").exists()`` is True
    whether the name on disk is composed or decomposed. ``Path.glob`` is not.
    It lists the directory and compares in Python, where the two spellings are
    simply different strings — so on a project restored from an HFS+ volume,
    ``chart_ti2.exists()`` said True while ``glob("Müller*.tif")`` returned
    nothing, and the Chart tab said "No chart for this profile run yet" with
    four page bitmaps sitting in the folder. Measured with a real 20 MB HFS+
    disk image; see ``tests/test_a_decomposed_name_finds_its_files.py``.

    So the comparison is done on the composed spelling of BOTH sides. A name
    that normalisation does not change — every ASCII name, which is the
    overwhelming majority — folds to itself, and takes exactly the path it took
    before: same matches, same order.

    WHAT THIS DELIBERATELY DOES NOT DO
    ----------------------------------
    It does not rename anything. On Linux (and on Windows) the filesystem is
    normalisation-*preserving and sensitive*, so ``Müller.tif`` composed and
    ``Müller.tif`` decomposed are two genuinely different files that can sit in
    one folder. Normalising names on the way in would have to overwrite one
    with the other; matching returns both, which is the truthful answer — they
    are both pages of that chart — and no caller here does anything to a match
    but read, copy or archive it.

    It does not fold case either. ``Path.glob`` is case-sensitive on POSIX and
    case-insensitive on Windows, and callers pass ``*.tif``/``*.TIF`` pairs
    because of it. That behaviour is reproduced exactly, so the only thing this
    helper changes anywhere is the accent spelling.

    *patterns* are single path components: ``"Müller*.tif"``, never
    ``"chart/*"``. A pattern with a separator raises rather than quietly
    matching less than the caller asked for.

    A PATTERN IS SYNTAX, AND A NAME IS NOT. Do not interpolate a stem into a
    pattern here — ``files_matching(d, f"{stem}*.tif")`` is the shape that lost
    a whole chart to a ``[`` in a folder name and adopted a stranger's file into
    another on a ``*``. Call :func:`stem_files` instead, which takes the literal
    as its own argument and escapes it. This function is for patterns that are
    genuinely patterns (``"*.x3d.html"``, ``"report_*.json"``).
    """
    if folder is None:
        return []
    for pat in patterns:
        if "/" in pat or os.sep in pat:
            raise ValueError(
                f"files_matching takes one path component, not {pat!r}")
    folded = [nfc(pat) for pat in patterns]
    out: list[Path] = []
    try:
        with os.scandir(str(folder)) as entries:
            for entry in entries:
                name = nfc(entry.name)
                if _NAME_CASEFOLD:
                    name = name.lower()
                if any(fnmatch.fnmatchcase(
                        name, pat.lower() if _NAME_CASEFOLD else pat)
                       for pat in folded):
                    out.append(Path(entry.path))
    except (OSError, ValueError):
        # A folder that is not there holds no files — the same answer
        # `Path.glob` gives, and every caller here already treats it that way.
        return []
    return sorted(out)


def ensure_subdir(path: Path) -> Path:
    """mkdir -p for a sub-folder; falls back to the parent when the volume
    refuses (e.g. a read-only scan folder) so writers always get a usable
    directory instead of an exception."""
    try:
        path.mkdir(parents=True, exist_ok=True)
        return path
    except OSError as exc:
        log.warning("Could not create %s (%s) — falling back to %s",
                    path, exc, path.parent)
        return path.parent


#: The flag bits that stop a file being renamed over or deleted. Named rather
#: than spelled 0o2 in two places, because "immutable" and "append only" are
#: what they mean and the numbers say nothing. ``stat`` has them on every
#: platform that has ``chflags``; the getattr fallbacks keep this importable on
#: one that does not.
_LOCK_BITS = (getattr(_stat_module, "UF_IMMUTABLE", 0x00000002)
              | getattr(_stat_module, "UF_APPEND", 0x00000004)
              | getattr(_stat_module, "SF_IMMUTABLE", 0x00020000)
              | getattr(_stat_module, "SF_APPEND", 0x00040000))


def _unlock_scratch_file(tmp: Path) -> None:
    """Take the lock bits off the scratch file, so the cleanup can delete it.

    Only ever the SCRATCH file: the user's own file is never touched. A
    platform without ``os.chflags`` (Windows) has nothing to do here, and a
    failure is never fatal - this exists so a cleanup cannot be blocked, and
    refusing to write because the cleanup might be untidy would be worse.

    AND "NEVER TOUCHED" HAS TO MEAN THE LINK TOO. ``stat`` and ``chflags``
    FOLLOW a symlink, so with the scratch NAME standing as a link to the
    user's own manifest this reached through it and cleared the Lock on the
    user's file - the one thing the paragraph above promises it does not do.
    Measured, combined round 11 (`A-result.json`, shape 20): a
    ``project.json`` locked in the Finder came out of a failed write unlocked.
    ``lstat``/``lchflags`` ask about the name in hand, so a scratch name that
    is a link carries no lock bits of its own and this leaves everything
    alone, which is right: a link is not a file this helper created.
    """
    chflags = getattr(os, "lchflags", None) or getattr(os, "chflags", None)
    if chflags is None:
        return
    try:
        st = os.lstat(tmp)
    except OSError:
        return
    flags = getattr(st, "st_flags", 0)
    if not flags & _LOCK_BITS:
        return
    try:
        chflags(tmp, flags & ~_LOCK_BITS)
    except OSError:
        log.debug("could not unlock the scratch file %s", tmp, exc_info=True)


def replace_read_only_too(tmp: Path, dest: Path) -> None:
    """``os.replace(tmp, dest)``, which on Windows also works over a READ-ONLY
    *dest*, as it always has on macOS and Linux.

    POSIX asks for write permission on the folder only, so a profile or a
    measurement the user made read-only is still swapped for its repaired
    copy, and *tmp* (``copystat``/``copymode`` already gave it the 0444) keeps
    it read-only afterwards. Windows refuses to replace a file whose read-only
    attribute is set (WinError 5, found by the first CI run there), so the
    repair was silently skipped. The attribute is cleared just for the swap
    and put back if the swap fails.
    """
    if os.name == "nt" and dest.exists() and not os.access(dest, os.W_OK):
        mode = _stat_module.S_IMODE(os.stat(dest).st_mode)
        os.chmod(dest, mode | _stat_module.S_IWRITE)
        try:
            os.replace(tmp, dest)
        except OSError:
            os.chmod(dest, mode)
            raise
        return
    os.replace(tmp, dest)


def write_json_atomically(path: Path, payload: dict) -> None:
    """Write *payload* to *path* so a crash can never leave it half-written.

    Knut, #130 (2026-08-06), on how the settings files must be handled:

        "Write the updated JSON data to a temporary file in the same directory,
        then rename (replace) the original file with the temporary one. This
        prevents file corruption if the process crashes mid-write."

    ``os.replace`` is atomic on every platform ChromIQ ships on, and the
    temporary file is made in the SAME directory so the rename never crosses a
    filesystem boundary — across one it silently degrades to copy-then-delete,
    which is the non-atomic behaviour being avoided.

    ``fsync`` before the rename, so a power loss cannot leave the rename
    committed while the contents are still sitting in a buffer.

    AND `os.replace` SWAPS THE NAME, NOT THE FILE, so the two things that costs
    are paid for here. Measured on this helper, combined round 9, on a real
    ``project.json``:

    * pointed at a SYMLINK it deleted the link and left a regular file in its
      place; the real file kept the old contents and every other reader went on
      seeing them. ``os.path.realpath`` first, so the write goes THROUGH the
      link the way ``write_text`` did.
    * the new file is a new inode, so it carries the creating process's mode
      and no extended attributes: a manifest that was ``0600`` came back
      ``0644``, a Finder tag on it was destroyed, and a manifest the user had
      made read-only was silently overwritten and left writable.
      ``shutil.copystat`` carries mode, times and flags across.

    TWO LOSSES REMAIN AND ARE STATED RATHER THAN HIDDEN. A hard link cannot
    survive a rename and stops tracking. And extended attributes are NOT
    carried on macOS: ``shutil.copystat`` copies them only where
    ``os.listxattr`` exists, which is Linux - measured here, ``os.listxattr``
    is absent on this platform - so a Finder tag or comment on a manifest is
    still lost. Carrying them would take ``copyfile(3)`` through ctypes, which
    is a lot of machinery for a property nothing in ChromIQ sets and no user
    has been shown missing.

    AND ``copystat`` CARRIES THE LOCK TOO, WHICH IS THE ONE PROPERTY THAT MUST
    NOT REACH THE SCRATCH FILE. ``shutil.copystat`` copies ``st_flags`` on
    macOS, so a ``project.json`` the user had LOCKED in the Finder (Get Info,
    Locked - ``UF_IMMUTABLE``) made the scratch file immutable as well. The
    rename over a locked file fails either way and always did - what changed is
    that the cleanup below could no longer delete what it had just made, and a
    ``project.json.tmp`` was left in the project folder that neither the Finder,
    nor ``unlink``, nor ``rm -f`` would remove. Measured A/B against the helper
    as it stood before that change (combined round 10, `E2-locked-manifest.json`):
    no scratch file before, an undeletable one after. The immutable and
    append-only bits are dropped from the scratch file for that reason - on a
    locked target they can only make this write fail in a worse way, and on an
    unlocked one there is nothing to drop.
    """
    if path.is_symlink():
        # THROUGH the link, the way `write_text` went. Only when there IS one:
        # `Path(...)` built afresh picks its flavour from `os.name`, which a
        # test may legitimately have set to "nt" on this host, and a symlink in
        # a PARENT directory changes nothing for `os.replace` anyway - only the
        # final component is the name being swapped.
        path = type(path)(os.path.realpath(path))
    # A READ-ONLY FILE MUST STILL REFUSE THE WRITE, AND ATOMICITY QUIETLY TOOK
    # THAT AWAY. `write_text` on a file the user had made read-only raised
    # PermissionError and the caller told them so. `os.replace` does not need
    # write permission on the TARGET, only on the directory, so the rename
    # succeeds and the content is replaced without a word -- `copystat` even
    # carries the 0444 back, so the file still looks protected afterwards.
    # Caught by `test_a_set_change_asks_before_it_rewrites_history.py`, which
    # marks one saved report read-only and expects the window to report that it
    # could not be written. The check is here rather than in one caller because
    # this helper also writes `project.json` and `meta.json`, where the same
    # silent overwrite was already possible.
    if path.exists() and not os.access(path, os.W_OK):
        raise PermissionError(
            errno.EACCES, "the file is read-only", str(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    # `finally` AND A FLAG, NOT `except Exception`. The cleanup below used to
    # hang off `except Exception`, which does not catch `KeyboardInterrupt` or
    # `SystemExit` -- and a write interrupted by Ctrl-C is exactly the case
    # this helper exists for. Found while writing the guard for the measurement
    # report: a KeyboardInterrupt during the dump left `report_….json.tmp`
    # sitting in the reports folder.
    done = False
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2)
            fh.flush()
            os.fsync(fh.fileno())
        if path.exists():
            # Never fatal: a volume that cannot carry an xattr must not lose
            # the write. What this protects is a property of a file the user
            # set, not the file itself.
            #
            # **AND NOT THE TIMESTAMPS.** `copystat` carries `st_mtime` too, so
            # a rewrite left the file claiming it had not changed, and anything
            # keyed on the mtime went on serving the old contents. It cost
            # B8-312: the Measurement Report's label cache is keyed on
            # `st_mtime_ns`, so after a recalculation the selector went on
            # reading "Quick check" over a file that now held `chromiq_default`,
            # for the rest of the session. A freshly opened window was right,
            # which is why no test that reopens the dialog could see it.
            #
            # The mtime is restored to what the write really did: NOW. Mode,
            # flags and xattrs still cross, which is what this block is for.
            try:
                _before = os.stat(path)
                shutil.copystat(path, tmp)
                os.utime(tmp, ns=(_before.st_atime_ns, time.time_ns()))
            except OSError:
                log.debug("could not carry %s's properties across", path,
                          exc_info=True)
            _unlock_scratch_file(tmp)
        os.replace(tmp, path)
        done = True
    finally:
        if not done:
            # Never leave the scratch file behind to be mistaken for real data.
            # THE UNLOCK COMES FIRST, because the failure this cleans up after
            # may be the very lock that would stop the delete. See the
            # docstring.
            _unlock_scratch_file(tmp)
            try:
                tmp.unlink()
            except OSError:
                pass


# ---------------------------------------------------------------------------
# Manifest dataclasses
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# A manifest written by a NEWER ChromIQ must survive being read by this one
# ---------------------------------------------------------------------------
#: The field every manifest dataclass carries for the keys THIS build does not
#: recognise. It never reaches disk under this name: :func:`meta_to_json` folds
#: it back out at the top level, where it came from.
UNKNOWN_FIELDS_ATTR = "unknown_fields"


def split_known_fields(cls, d: "dict | None") -> "tuple[dict, dict]":
    """``(the fields *cls* declares, everything else)`` out of a stored dict.

    **A FIELD THIS BUILD HAS NEVER HEARD OF IS NOT A FIELD TO BE DELETED.**
    Every manifest dataclass here filtered a stored dict down to its own field
    names and every ``save_meta`` then wrote ``asdict(meta)`` back over the
    file, so anything a newer ChromIQ had written was silently erased by the
    first ordinary save an older one did.

    MEASURED, 2026-09-22, with both builds' real code: ``SCHEMA_VERSION`` is 3
    in v4.2.7 and 3 in 4.3.0-beta.30 -- it did not move across the whole of
    #182 -- so ``schema_too_new`` cannot fire and nothing warns. v4.2.7 doing
    nothing but ``Run.for_dir(...).load_meta()`` then ``.save_meta(meta)``
    erased all seven of the run's #182 fields: ``compliance_set_id``,
    ``compliance_set_label``, ``compliance_thresholds`` (32 rows),
    ``compliance_bound_at``, ``compliance_unlocked``, ``compliance_columns``
    and ``report_type``. The run's frozen copy of its limits -- the thing
    Knut's D20 exists to protect, *"so a later change to the set in
    Preferences never re-grades a run that was already judged"* -- was gone,
    and the run read ``bound=False`` again.

    The owner ships a stable build and a beta side by side over one
    ``~/ChromIQ`` folder, so opening one project in the older of the two once
    was enough. Nothing can repair a build that has already shipped; this stops
    the class, so that from here on an older ChromIQ CARRIES what it cannot
    read instead of destroying it.
    """
    known = {f.name for f in fields(cls)} - {UNKNOWN_FIELDS_ATTR}
    mine, rest = {}, {}
    for k, v in (d or {}).items():
        (mine if k in known else rest)[k] = v
    return mine, rest


class MergedMeasurementMissing(FileNotFoundError):
    """A run answers with ``merged.icc`` but the ``merged.ti3`` it was built
    from is missing or has changed (`Run.preconditioning_seed_files`)."""


class NewRunNotCreated(OSError):
    """`Project.new_run` could not make or record a seeded run (its folder,
    ``meta.json`` or the manifest); nothing of it was left behind."""


def _plain_os_reason(exc: BaseException) -> str:
    """The reason of *exc* without Python's ``[Errno N]`` prefix or the path:
    ``No space left on device`` rather than ``[Errno 28] No space ...: '/x'``."""
    if isinstance(exc, OSError) and exc.strerror:
        return exc.strerror
    if isinstance(exc, OSError) and len(exc.args) == 1:
        return str(exc.args[0])
    return str(exc) or type(exc).__name__


def _cgats_rows(text: str) -> "list[str]":
    """The data rows of a CGATS text, stripped, in order."""
    lines = text.replace("\0", "").splitlines()
    try:
        i = lines.index("BEGIN_DATA")
    except ValueError:
        return []
    out = []
    for ln in lines[i + 1:]:
        if ln.strip().startswith("END_DATA"):
            break
        if ln.strip():
            out.append(ln.strip())
    return out


def _row_numbers(row: str) -> "tuple":
    """The numbers of a CGATS data row, as floats; names and ids are left
    out, so a re-spelled patch name never makes two readings differ."""
    out = []
    for tok in row.split():
        try:
            v = float(tok)
        except ValueError:
            continue
        if math.isfinite(v):
            out.append(v)
    return tuple(out)


def _embedded_ti3(icc: Path) -> "str | None":
    """The measurement colprof embedded in *icc* (its ``targ`` tag), or None."""
    import struct
    try:
        d = Path(icc).read_bytes()
        n = struct.unpack(">I", d[128:132])[0]
        for i in range(n):
            sig, off, size = struct.unpack(">4sII", d[132 + 12 * i:144 + 12 * i])
            if sig == b"targ":
                return d[off + 8:off + size].decode("latin-1")
    except Exception:      # noqa: BLE001 - unreadable: not known
        return None
    return None


def merged_ti3_matches_profile(merged_ti3: Path, icc: Path) -> bool:
    """True when *merged_ti3* holds exactly the readings *icc* was built from:
    the rows of the measurement colprof embeds in the profile, in order. A
    profile with no embedded measurement is believed when the file holds as
    many patches as the run's measurement and its pre-conditioning data
    together (what the merge wrote)."""
    try:
        rows = _cgats_rows(Path(merged_ti3).read_text(encoding="latin-1"))
    except OSError:
        return False
    embedded = _embedded_ti3(icc)
    if embedded is not None:
        # The PATCH DATA is compared, not the text (review S8): colprof embeds
        # the file verbatim, the profile engine writes it as 7-bit ASCII (an
        # accented patch name comes back transliterated). Measured 2026-12-10
        # on real merged.icc builds by both: the rows are identical.
        return bool(rows) and (list(map(_row_numbers, _cgats_rows(embedded)))
                               == list(map(_row_numbers, rows)))
    run = Run.for_dir(Path(merged_ti3).parent)
    try:
        want = sum(len(_cgats_rows(p.read_text(encoding="latin-1")))
                   for p in (run.measurement_ti3, run.preconditioning_ti3)
                   if p.exists())
    except OSError:
        return False
    return bool(rows) and len(rows) == want


#: Fields left out of the written file while they are None, so adding them
#: changed no existing ``meta.json`` (`RunMeta.merge_preconditioning`).
_WRITTEN_ONLY_WHEN_SET = ("merge_preconditioning",)


def meta_to_json(meta) -> dict:
    """*meta* as the dict to write, with the carried-through fields folded back.

    The build's OWN fields always win: a key it recognises is written from the
    dataclass, never from the carried set, which cannot hold one anyway.
    """
    d = asdict(meta)
    for key in _WRITTEN_ONLY_WHEN_SET:
        if key in d and d[key] is None:
            del d[key]
    extra = d.pop(UNKNOWN_FIELDS_ATTR, None) or {}
    out = {k: v for k, v in extra.items() if k not in d}
    out.update(d)
    return out



def _meta_unreadable(path: Path) -> bool:
    """True when *path* exists but is not a JSON object ChromIQ can read, the
    case :meth:`Run.load_meta` answers with a fresh RunMeta."""
    if not path.exists():
        return False
    try:
        return not isinstance(json.loads(path.read_text(encoding="utf-8")),
                              dict)
    except (OSError, ValueError):
        return True


@contextmanager
def keep_run_uid(run):
    """Put *run*'s :attr:`RunMeta.uid` back after the block replaces its
    ``meta.json`` wholesale (the patch-set editor's Apply copies the editor's
    file over it). Only the ``uid`` key is touched, written atomically, and
    only when the block changed it; a failure is logged and changes nothing
    else (the order then falls back to number order, as for any stale one)."""
    path = Path(run.meta_path)
    before = ""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            before = str(raw.get("uid") or "")
    except (OSError, ValueError):
        before = ""
    yield
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict) or str(raw.get("uid") or "") == before:
            return
        # The run's own value, never one the copied file brought along (it
        # may be another run's).
        if before:
            raw["uid"] = before
        else:
            raw.pop("uid", None)
        write_json_atomically(path, raw)
    except (OSError, ValueError):
        log.warning("could not keep the run uid in %s", path, exc_info=True)


def new_run_uid() -> str:
    """A fresh identity for :attr:`RunMeta.uid`."""
    import uuid
    return uuid.uuid4().hex


def reconcile_run_order(runs, stored, uid_of) -> "tuple[list[str], bool]":
    """The runs in the order they are LISTED, and whether a stored custom
    order had to be dropped: ``(ids, reset)``.

    *runs* is ``runs[]`` (number order), *stored* the manifest's
    ``run_order``, *uid_of(run_id)* the run's :attr:`RunMeta.uid`. Pure: it
    reads only through *uid_of* and writes nothing.

    1. No stored order (absent, None, empty): *runs* as they are, not reset.
    2. ANY entry that does not fit is a reason to drop the whole order:
       not a ``{"id", "uid"}`` pair of strings, not a plain folder name, a
       repeated id, an id ``runs[]`` no longer has, or a uid that is not the
       run's own. Then *runs* as they are, and ``reset`` is True. Dropping
       only the entry that does not fit would be wrong: an older ChromIQ's
       Delete renumbers every run after the deleted one, so the entries that
       still "fit" by id name other runs than the person put there.
    3. Otherwise the stored ids, then every run the order does not name yet
       (runs made since, by this ChromIQ or an older one), in number order.
    """
    runs = [r for r in runs]
    if not stored:
        return runs, False
    if not isinstance(stored, list):
        return runs, True
    present = set(runs)
    seen: "list[str]" = []
    for entry in stored:
        if not isinstance(entry, dict):
            return runs, True
        rid, uid = entry.get("id"), entry.get("uid")
        if not isinstance(rid, str) or not isinstance(uid, str):
            return runs, True
        if not is_a_plain_folder_name(rid) or rid in seen \
                or rid not in present:
            return runs, True
        try:
            actual = uid_of(rid) or ""
        except Exception:      # noqa: BLE001 — an unreadable run: not its own
            return runs, True
        if actual != uid:
            return runs, True
        seen.append(rid)
    named = set(seen)
    return seen + [r for r in runs if r not in named], False


@dataclass
class ProjectManifest:
    """The contents of ``project.json``."""
    schema_version: int = 1          # projects written before #127 carry 1
    created_at: str = ""
    target_name: str = ""
    current_run: str = "run1"
    runs: list[str] = field(default_factory=lambda: ["run1"])
    #: The names this project's files carried before a rename, oldest first
    #: (#182 beta 38, F2). A saved report records its measurements' folders
    #: under the name the project had when it was written; these tell the
    #: report window that such a folder is this project's own.
    former_names: list[str] = field(default_factory=list)
    #: Printing choices that belong to the PROJECT, not to one run (4.3.5
    #: beta 2, Basti 2026-10-13): ``{"postscript": "device" | "macos"}``, how
    #: a PostScript printer gets the chart through the macOS print dialog.
    #: The calibration is the first step and profiling runs follow it, so the
    #: answer to the first print is kept here; the calibration prints with it
    #: and every run inherits it unless the run has its own
    #: (``print_settings["postscript"]`` of its ``meta.json``).
    print_settings: dict = field(default_factory=dict)
    #: The order the person chose for LISTING the runs (Change Order, Knut
    #: 2026-11-30). DISPLAY ONLY: folders, run numbers and ``runs[]`` keep
    #: number order. Each entry is ``{"id": "run3", "uid": "<RunMeta.uid>"}``:
    #: the uid lives in the run's own ``meta.json`` and moves with the folder,
    #: so an order an OLDER ChromIQ has made stale (its Delete renumbers, then
    #: a new run takes a freed number) is recognised, and the list falls back
    #: to number order (:func:`reconcile_run_order`). None = never reordered,
    #: and then the key is not written at all (:meth:`Project.save_manifest`).
    run_order: "list | None" = None

    @classmethod
    def fresh(cls, target_name: str) -> "ProjectManifest":
        return cls(
            schema_version=SCHEMA_VERSION,
            created_at=datetime.now().isoformat(timespec="seconds"),
            target_name=target_name,
            current_run="run1",
            runs=["run1"],
        )

    #: Keys a NEWER ChromIQ wrote that this build does not declare. Carried,
    #: never written under this name — see :func:`split_known_fields`.
    unknown_fields: dict = field(default_factory=dict, repr=False, compare=False)

    @classmethod
    def from_dict(cls, d: dict) -> "ProjectManifest":
        mine, rest = split_known_fields(cls, d)
        return cls(**mine, unknown_fields=rest)


@dataclass
class RunMeta:
    """The contents of ``runs/runN/meta.json``."""
    run_id: str = ""
    created_at: str = ""
    parent_run: str | None = None
    instrument: str = ""
    paper: str = ""
    averaging_enabled: bool = False
    averaging_method: str = "mean"
    averaging_read_count: int = 0
    # Opt-in: keep scanner-recognition files (.cht + .cie) for this chart, rebuilt
    # from the measurement whenever it's finalised (#97). Off unless the user ticks
    # the "All Stripes Read" checkbox; only meaningful for engine charts.
    scanner_target_enabled: bool = False
    # #130: set when a measurement was taken with the chart copy deliberately
    # left alone ("Measure without changing the stored chart"). The stored chart
    # then describes an EARLIER measurement, so the interface must say so rather
    # than let Restore Used Chart put back a chart that does not match.
    chart_snapshot_stale: bool = False
    preconditioning_source_run: str | None = None
    # Set to "merged.ti3" when a refinement merge ran; otherwise the canonical
    # measurement carries the (project-name) chart stem.
    profile_built_from: str = ""
    # #137: which calibration this run's profile was built with, by stem. Absent
    # (empty) means UNKNOWN — the honest state of every run built before ChromIQ
    # recorded it, and of every run built without a calibration at all. Once a
    # calibration is replaced the older one lives on in cal/old/<date>/, so a
    # stored stem stays resolvable rather than dangling.
    calibration_used: str = ""
    # #130 (Knut): what this run is FOR, in the user's own words — "PhotoRag
    # Baryta, gloss, large chart". Optional and empty by default; it names no
    # file and changes no path. It belongs to the RUN, so restoring an earlier
    # chart never touches it.
    description: str = ""
    # #130: the working copy of the chart notes for the chart being edited.
    # The chart's own `.channels.json` is authoritative for a chart that
    # exists — the notes are PRINTED on that sheet, so they describe the paper
    # in your hand — and this is what lets the field survive a run change and
    # exist before any chart has been generated at all.
    chart_notes: str = ""
    # #130 (Knut, beta.150): the VERIFICATION chart's notes, kept apart from the
    # run's own. A run has two charts — the profiling chart and the one
    # verification chart — and they are different sheets of paper, so notes
    # written on one must not appear on the other: *"These fields must be
    # separate for Run type = Verification and Run type = Profiling (this only
    # applies to 'Verification Chart Notes' and 'Run 2 Description'
    # respectively)."* The DESCRIPTION stays shared, by his earlier ruling —
    # a verification belongs to the run it verifies.
    verify_chart_notes: str = ""
    #: Create Chart's settings as this target last had them — the WORKING copy,
    #: written whenever the user leaves the tab or uses them (#130 §3). The
    #: chart's own `<stem>.channels.json` keeps a separate record of what the
    #: chart it sits beside was actually made with, so Restore Used Chart is
    #: unaffected by anything here.
    #:
    #: Two homes because one cannot do the job: a target with no chart yet has
    #: no sidecar to write into, so W6 ("leaving a tab saves the settings")
    #: would lose the work a user does before pressing Generate Chart — the
    #: first thing they do. Knut approved the split (2026-08-06: "Sure, go
    #: ahead").
    #:
    #: Shape: {"<tool><flag>": {"enabled": bool, "value": …}}, or
    #: {"repeats": [ … ]} for a flag that may be given more than once.
    create_chart_settings: dict = field(default_factory=dict)
    #: The Create Chart controls that are not parameter rows (Knut's beta.3
    #: bug-test, 2026-08-11): the active module, Guided's shared settings
    #: (instrument, paper, pages, …), the layout-engine toggle and recipe,
    #: and the FROM PROFILE GAMUT module's options. Stored so they follow
    #: the target BEFORE any chart exists; once a chart is generated its
    #: sidecar still has the last word on what it recorded (Knut's
    #: precedence ruling).
    create_chart_ui: dict = field(default_factory=dict)
    #: The Measure tab's settings as this target last had them (#130 §5).
    #: Separate from create_chart_settings because they are different tabs with
    #: different keys; one dict would make a renamed key on one tab look like a
    #: stale key on the other.
    measure_settings: dict = field(default_factory=dict)
    #: The Build Profile tab's settings as this target last had them (#130 §5).
    #: Its own key for the same reason measure_settings has one: three tabs
    #: sharing a dict would make a renamed key on one look stale on another.
    profile_settings: dict = field(default_factory=dict)
    #: The Print Chart tab's settings for this target: the verification-print
    #: choices (#130 feature A, §11 Q5) ``{"colour", "intent", "route"}``,
    #: the run's own PostScript form (``"postscript"``, §1.3), and since
    #: 4.3.8 the printer and every option row (``"printer"``,
    #: ``"printer_options": {queue: {option: value}}``; Knut, 2026-10-20,
    #: per_target_settings.md §5a). Its own key for the same reason the
    #: others have one. ``CalibrationMeta`` keeps the printer part too.
    print_settings: dict = field(default_factory=dict)

    # #130 (Knut, beta.148): the Profile Description the user typed for THIS
    # run, when they typed one. Empty means "still automatic" — ChromIQ builds
    # it from the project name and the run's own description, and keeps it in
    # step as those change. His rule: *"Every run has its own values … Emptying
    # the Profile Description … will re-enable the automatic generation … for
    # that specific run."* Before this the override was one value for the whole
    # tab, so a description typed for run 3 followed the user into every run.
    profile_description: str = ""
    #: How this run's profile was LAST built (`Run.record_profile_build`):
    #: {"builder": "engine" | "colprof", "at": iso time, ...}; for the new
    #: profile engine also "black_depth", "settings", "switches_on" and
    #: "switches_reported" (with the engine's own lines). {} = not recorded,
    #: which is every profile built before this existed. A record for
    #: diagnosis, with one reader: its "profile" says which of chart.icc and
    #: merged.icc the last build wrote (`Run.built_profile_icc`).
    profile_build: dict = field(default_factory=dict)
    status: str = "in_progress"          # in_progress | complete
    # TI2 layout editor only: the printtarg layout knobs (a LayoutOptions dict)
    # the chart was rendered with + its file basename, so reopening the chart in
    # the editor restores the panel exactly as saved. printtarg discards these
    # once a chart is rendered, and they can't be recovered from the .ti2 alone.
    # The main app never sets or reads these — they stay None / "" for its runs.
    editor_layout: dict | None = None
    editor_basename: str = ""
    # TI2 layout editor only: the "creation recipe" — the New chart / Add window
    # state (_collect_gen_state: source mode, colour-set generators, instrument /
    # paper, layout) that produced the chart. Distinct from editor_layout (the
    # printtarg layout the Create Chart tab can edit): editor_layout is reloaded
    # when the chart reopens in the editor, while editor_recipe is reloaded into
    # the New chart / Add windows so the design can be tweaked / recreated.
    editor_recipe: dict | None = None
    # #130: the run this one was made from with the Duplicate button. A new run
    # in every other respect — its own id, its own timestamp — so this records
    # where its files came from without letting it claim to BE the source run.
    # Knut, 2026-08-01: "meta.json not copied. duplicated_from: runN note added."
    duplicated_from: str | None = None
    # #182 (Knut, D9/D20/D23/K-b): the Measurement Report's LIMIT SET belongs
    # to the profile run, and every dated verification under
    # runs/runN/verifications/ is judged with it. Bound at the run's first
    # verification measurement (or when the user picks a set in the report
    # window before that), the set's limits are COPIED here, so a later change
    # to the set in Preferences never re-grades a run that was already judged.
    # "" / {} mean "not bound yet", which is every run written before this
    # existed; such a run is judged with the Preferences default and bound the
    # first time a report is stamped for it.
    compliance_set_id: str = ""
    #: the set's English label at binding time, shown when the id is no longer
    #: known to a later ChromIQ ("<label> (historical)", D23)
    compliance_set_label: str = ""
    #: {row_id: limit as JSON}: the run's own copy of the limits (D20 "copied
    #: into the report, where they may be edited")
    compliance_thresholds: dict = field(default_factory=dict)
    compliance_bound_at: str = ""
    #: "Unlock this run's limits" was ticked: the copy may differ from any set
    #: and every dated report of the run was recalculated (D23)
    compliance_unlocked: bool = False
    #: K-b: which limit-set columns the Report limits window shows for this
    #: run; [] = all
    compliance_columns: list = field(default_factory=list)
    #: #182 (D9, D28): which of the six Measurement Report TYPES this run's
    #: verifications are reported as. Like the limit set it belongs to the
    #: run, so every dated verification of the run produces the same kind of
    #: document. "" means the user never chose, which is read as
    #: `REPORT_TYPE_DEFAULT` — today's report, so nothing on disk changes
    #: meaning on the day the pulldown arrives.
    report_type: str = ""
    #: This run's identity, made once when the run is created and never
    #: changed: it moves with the folder when a Delete renumbers the runs.
    #: The project's custom run order (``ProjectManifest.run_order``) names
    #: each run by it as well as by its id, so an order that no longer fits
    #: the folders is recognised. Empty for a run made before 4.3.82 until
    #: the first Change Order gives it one. Not set by :meth:`fresh`, which
    #: also stands in for an unreadable ``meta.json``: a new random value on
    #: every read would never match.
    uid: str = ""
    #: ChromIQ-style refinement (Preferences > Beta): whether this run's
    #: profile is built from its own measurement AND the earlier one it was
    #: seeded with (``preconditioning.ti3``), as ticked in the Measure tab's
    #: "Also use measurement data from the pre-conditioning profile". It
    #: belongs to the run, so it survives a restart and a reload (fault F1 of
    #: the 2026-12-09 refinement test). None = never chosen, and then the key
    #: is not written at all (`meta_to_json`), so a run that never had the
    #: choice keeps its meta.json byte for byte.
    merge_preconditioning: "bool | None" = None

    @classmethod
    def fresh(cls, run_id: str, parent: str | None = None) -> "RunMeta":
        return cls(
            run_id=run_id,
            created_at=datetime.now().isoformat(timespec="seconds"),
            parent_run=parent,
        )

    #: Keys a NEWER ChromIQ wrote that this build does not declare. Carried,
    #: never written under this name — see :func:`split_known_fields`.
    unknown_fields: dict = field(default_factory=dict, repr=False, compare=False)

    @classmethod
    def from_dict(cls, d: dict) -> "RunMeta":
        mine, rest = split_known_fields(cls, d)
        return cls(**mine, unknown_fields=rest)


# ---------------------------------------------------------------------------
# The chart stash — ONE mechanism, used by a run and by the calibration
# ---------------------------------------------------------------------------

#: Where a chart waits while its replacement is being built. Dot-prefixed so
#: `live_files()` skips it, so it is never mistaken for the chart itself, and so
#: Finder keeps it out of the way.
CHART_STASH_PREFIX = ".chart-stash-"

#: Written into a stash that has been SUPERSEDED by a chart that really was
#: built, on the rare path where the stash could not be removed afterwards. Its
#: presence is the only thing that stops :meth:`Project.load` putting the old
#: chart back over the new one.
STASH_SUPERSEDED = "SUPERSEDED-by-a-finished-build"


def chart_stash_dirs(folder: Path) -> "list[Path]":
    """Every chart stash left in *folder*, oldest first.

    BY AGE, NOT BY NAME, and the difference is somebody's chart. The name is
    ``.chart-stash-<pid>-<n>``, so a plain `sorted()` orders by the pid AS A
    STRING: ``.chart-stash-10000-0`` comes before ``.chart-stash-9999-0``
    whatever their ages, and the counter is not zero-padded either. That order
    is not cosmetic — :meth:`Project.load` restores them in it, and each restore
    overwrites what the one before put back (:func:`settle_chart_stash` clears a
    name a leftover has taken), so the LAST one processed is the chart the user
    ends up with and the other is dropped, not archived. Ordering by name meant
    which chart survived two orphaned builds depended on two process ids.

    The modification time is the moment the last file was moved in, which is the
    order the stashes were made in; the name is the tie-break so the result is
    still stable when two stashes share a timestamp.
    """
    if not folder.is_dir():
        return []

    def _age(p: Path) -> "tuple[float, str]":
        try:
            return (p.stat().st_mtime, p.name)
        except OSError:            # vanished, or unreadable — sort it first
            return (0.0, p.name)

    return sorted((p for p in folder.iterdir()
                   if p.is_dir() and p.name.startswith(CHART_STASH_PREFIX)),
                  key=_age)


def make_chart_stash(folder: Path) -> "Path | None":
    """A fresh, empty stash inside *folder*, or None when one cannot be made.

    UNIQUE PER BUILD, NOT PER PROCESS. The name used to be the pid alone, so a
    second build in the same session reused the folder a previous one had left
    behind and merged into it — measured: the two charts' files in one stash,
    and the SUPERSEDED marker of the earlier build restored into the run as a
    file. ``exist_ok=False`` makes the collision impossible rather than
    unlikely.
    """
    for _n in range(1000):
        cand = folder / f"{CHART_STASH_PREFIX}{os.getpid()}-{_n}"
        if cand.exists():
            continue
        try:
            cand.mkdir(parents=True, exist_ok=False)
            return cand
        except FileExistsError:
            continue                      # lost the race; take the next name
        except OSError as exc:
            log.warning("Could not make a chart stash in %s: %s", folder, exc)
            return None
    log.warning("Could not find a free chart stash name in %s", folder)
    return None


class LockedChartFile(PermissionError):
    """A file of the old chart is locked; ``strerror`` is all the person needs
    to be told."""


def refuse_a_locked_file(paths: "Iterable[Path]") -> None:
    """Raise :class:`LockedChartFile` when one of *paths* is locked. To be
    asked before anything of a chart is moved.

    A LOCKED FILE WAS COPIED ASIDE AND STAYED WHERE IT WAS (4.3.139): the old
    page then lay beside the pages of the new chart as if it were one of
    them, and the build counted as a success."""
    locked = locked_file(paths)
    if locked is None:
        return
    from core.i18n import tr
    from core.platform_paths import file_manager_name
    raise LockedChartFile(errno.EPERM, tr(
        "The file “{file}” has to make room for the new chart, but it is "
        "locked. ChromIQ cannot move it, so the new chart was not made and "
        "nothing was changed.\n\nTo unlock the file, select it in "
        "{manager}, choose File > Get Info and untick “Locked”. Then try "
        "again.").format(file=locked.name, manager=file_manager_name()),
        str(locked))


def stash_chart(folder: Path, items: "Iterable[Path]") -> "Path | None":
    """Set *items* aside in a new stash in *folder*, all or none (4.3.136).

    A file that could not be set aside used to be DELETED instead, and a build
    that then failed had nothing to put back. Now what went is put back and
    the OSError goes to the caller, before anything is lost."""
    items = [p for p in items if p.exists()]
    if not items:
        return None
    refuse_a_locked_file(items)
    stash = make_chart_stash(folder)
    if stash is None:
        raise PermissionError(errno.EACCES, os.strerror(errno.EACCES),
                              str(folder))
    hold(stash)
    try:
        for p in items:
            set_aside(p, stash)
    except OSError:
        put_back(stash, folder)
        raise
    _COMPLETE_HERE.add(str(stash))
    try:
        (stash / COMPLETE).touch()
    except OSError as exc:      # (a full disk; this process knows it anyway)
        log.warning("could not mark %s complete: %s", stash, exc)
    return stash


#: the stashes this process made completely, whether or not it could note it
_COMPLETE_HERE: "set[str]" = set()


#: ``runs/runN/.profiling-chart-<pid>-<n>/``: the profiling chart, copied
#: aside while a verification chart is made in the run's folder. In the run and
#: not in the system's temp folder: the same drive, so putting a file back
#: needs no room, and nobody else clears it.
PROFILING_ASIDE_PREFIX = ".profiling-chart-"
#: its name until every file is in it: one of this name is never put back
PROFILING_COPY_PREFIX = ".profiling-copy-"


def copy_profiling_aside(folder: Path, paths: "Iterable[Path]") -> Path:
    """That copy of *paths*, complete. Raises OSError, and leaves none then."""
    n = 0
    while True:
        copying = folder / f"{PROFILING_COPY_PREFIX}{os.getpid()}-{n}"
        done = folder / f"{PROFILING_ASIDE_PREFIX}{os.getpid()}-{n}"
        n += 1
        if done.exists():
            continue
        try:
            copying.mkdir()
            break
        except FileExistsError:
            continue
    hold(copying)
    try:
        copy_aside(paths, copying)
        let_go(copying)         # (Windows renames no folder with an open file)
        os.rename(copying, done)
    except OSError:
        let_go(copying)
        shutil.rmtree(copying, ignore_errors=True)
        raise
    hold(done)
    return done


def recover_profiling_asides(folder: Path, *, marked: bool) -> None:
    """Put back what a ChromIQ that ended in the middle of a verification
    build left aside: the copies whose files had begun to go back (*marked*,
    `core.keep_files.PUTTING_BACK`) or the others. One of this very process
    belongs to a build that runs."""
    if not folder.is_dir():
        return
    for d in folder.glob(PROFILING_COPY_PREFIX + "*"):
        # not complete, so its build never started: the files are in the run
        if not d.name.startswith(f"{PROFILING_COPY_PREFIX}{os.getpid()}-") \
                and not held_elsewhere(d):
            shutil.rmtree(d, ignore_errors=True)
    for d in sorted(folder.glob(PROFILING_ASIDE_PREFIX + "*")):
        if d.is_dir() and not held_elsewhere(d) \
                and putting_back_began(d) == marked \
                and not d.name.startswith(
                f"{PROFILING_ASIDE_PREFIX}{os.getpid()}-"):
            log.info("Putting back the profiling chart set aside in %s", d)
            put_back(d, folder)


def settle_chart_stash(folder: Path, stash: "Path | None", *, built: bool,
                       leftovers: "Callable[[], Iterable[Path]]"
                       ) -> "KeptFiles | None":
    """Finish what a stashing reset started, for a run or for ``cal/`` alike.

    *built* True means a new chart was written, so the one that was set aside is
    no longer wanted and the stash goes. False means the build did not happen —
    it failed, it was stopped, or the app was closed while it ran — and every
    file is put back exactly where it was.

    *leftovers* names what a build that produced nothing may have written into
    *folder*. It is a callable, and it is the ONLY part of this that differs
    between a run and a calibration: a run enumerates the chart names it can
    hold, a calibration subtracts its results from what is live. Everything
    else — the empty-stash guard, the restore, the removal, the SUPERSEDED
    marking — is one implementation on purpose, because two would drift and the
    drift would be somebody's chart.

    WHAT "PUT BACK" HAS TO MEAN, and the first version got this wrong: a build
    that produced no chart still leaves rubbish behind, half-written page images
    and a `.ti1` with no `.ti2`. Skipping a stashed file because something of
    that name exists let those leftovers WIN, and the original was then
    destroyed with the stash. Measured on screen twice — Stop pressed during
    printtarg, and the app killed mid-build then reopened: the `.ti2` came back
    and the page image did not, which is round 11's data loss reached through
    the very fix written to prevent it. So on a build that did not finish, the
    leftovers go and every stashed file is restored, with no exceptions.

    Never raises. A file that cannot go back does not stop the others, and is
    not deleted with the stash (4.3.136): it is kept in ``old/<date>/`` and
    named in the answer, so the person can be told.

    ONE EXCEPTION TO THE SWEEP: a stash whose files had begun to go back
    (`core.keep_files.PUTTING_BACK`) and that is found again when the project
    is opened. What lies in *folder* then is the old chart's own files or what
    the person made since, so nothing is taken and nothing is replaced.
    """
    if stash is None:
        return None
    stash = Path(stash)
    if not stash.is_dir():
        # (the project was moved during the build: at its new place the copy
        # must not look as if a running build still needed it)
        let_go(stash)
        return None
    # AN EMPTY STASH REPRESENTS NOTHING, AND MUST THEREFORE TAKE NOTHING.
    #
    # The sweep below removes every chart file that is not in the stash, on the
    # grounds that it belongs to a build which produced no chart. With an empty
    # stash that is EVERY chart file, and there is nothing to put back
    # afterwards. Measured on screen with a real Stop: the chart was restored
    # byte-for-byte, the log said "nothing is lost", and the next time the
    # project was opened the run held `meta.json` and nothing else — the `.ti2`
    # a printed sheet is read against among the casualties.
    #
    # An empty stash is reachable: this function catches a failed `rmtree`, logs
    # it and carries on, so a successful restore can leave the emptied folder
    # behind for the next open to find. Before the sweep existed that leftover
    # was harmless.
    try:
        if not any(q for q in stash.iterdir()
                   if q.name not in (STASH_SUPERSEDED, *NOTES)):
            log.info("An empty chart stash was left in %s; removing it and "
                     "leaving the folder alone", folder)
            let_go(stash)
            shutil.rmtree(stash, ignore_errors=True)
            return None
    except OSError as exc:
        log.warning("Could not read the chart stash %s: %s", stash, exc)
        let_go(stash)
        return None
    if not built:
        # SWEEP WHAT THE FAILED BUILD LEFT, not just the names we are about to
        # restore. Putting a chart back used to walk only the stash, so anything
        # the dead build wrote under a name the OLD chart never had simply
        # stayed — raise the page count, press Generate, press Stop, and the run
        # kept two extra page images for a one-page chart.
        #
        # NOT WHEN CHROMIQ ENDED WHILE IT WAS STILL SETTING THE CHART ASIDE
        # (4.3.139): no build had started, and what is not in the stash is the
        # rest of the old chart. The sweep deleted it, the .ti2 among it.
        began = putting_back_began(stash)
        whole = str(stash) in _COMPLETE_HERE or (stash / COMPLETE).exists()
        try:
            dead = [] if began or not whole else list(leftovers())
        except Exception as exc:      # noqa: BLE001 — a restore must not fail
            log.warning("Could not list what the unfinished build left in "
                        "%s: %s", folder, exc)
            dead = []
        for p in dead:
            if p.exists() and not (stash / p.name).exists():
                try:
                    if p.is_dir():
                        shutil.rmtree(p)
                    else:
                        p.unlink()
                except OSError as exc:
                    log.warning("Could not clear %s: %s", p.name, exc)
        try:
            (stash / STASH_SUPERSEDED).unlink(missing_ok=True)   # bookkeeping
        except OSError:
            log.debug("could not clear the stash's mark", exc_info=True)
        for p in stash.iterdir():
            # a folder comes back whole: what the dead build put there goes
            if not began and p.is_dir() and (folder / p.name).is_dir():
                shutil.rmtree(folder / p.name, ignore_errors=True)
        kept = put_back(stash, folder)
        log.info("Chart build did not finish — the previous chart was put "
                 "back in %s%s", folder,
                 "" if kept is None else f", but not {kept.files}")
        return kept
    let_go(stash)
    try:
        shutil.rmtree(stash)
    except OSError as exc:
        log.warning("Could not remove the chart stash %s: %s", stash, exc)
        # The new chart is in place and this copy is stale. Say so inside
        # it, or the next open would put it back over the chart that really
        # was built.
        try:
            (stash / STASH_SUPERSEDED).write_text("", encoding="utf-8")
        except OSError:
            log.warning("…and could not mark it superseded either")
    return None


# ---------------------------------------------------------------------------
# Calibration — shared across all runs in a project
# ---------------------------------------------------------------------------

#: a row record of the table's job (`workflow.i1io.table.measurement.
#: ROW_RECORD_SUFFIX`; a test pins that the two are the same)
I1IO_TABLE_ROW_RECORD_SUFFIX = ".row.json"


def i1io_table_session_holds_a_reading(sdir: Path) -> bool:
    """True when the table session folder *sdir* holds at least one accepted
    reading (review 12, S-5). Reads the row records only; never raises."""
    import json as _json
    try:
        for f in Path(sdir).glob("*/*" + I1IO_TABLE_ROW_RECORD_SUFFIX):
            try:
                rec = _json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(rec, dict) and rec.get("accepted"):
                return True
    except OSError:
        return False
    return False


class I1ioTablePlace:
    """Where one START of the i1iO table keeps its session folder, for every run
    type (round A, 2026-11-17: the table drives profiling, calibration and
    verification charts alike). A place has a ``dir`` (the folder that holds the
    chart: a run's root, ``cal/``, or ``verifications/``), an ``old_dir``, the
    chart (``chart_ti2``) and the file a reading of that chart is written to
    (``measurement_ti3``, beside the chart, exactly where chartread writes it on
    the hand path; a verification's is then filed on its date by the hand
    path's own `_finalize_verification`). What one START sends and receives
    goes into ``i1io-table/<stamp>/`` beside the chart, never in ``cache/``:
    raw readings and the pending marker are not recreatable."""

    #: the run type this place belongs to ("profile", "calibration", "verification")
    run_type = "profile"
    #: review 12, M-3: what a table session of this place belongs to besides its chart (a
    #: verification's date, `VerificationChart`); None: the place itself
    i1io_table_session_key: "str | None" = None

    @property
    def measurement_old_dir(self) -> Path:
        """Where the §2a guard of a table Save keeps the file it replaces (review 12, S-1):
        this place's ``old_dir``; a resumed verification's is its date's (`VerificationChart`)."""
        return self.old_dir

    def _i1io_table_root(self) -> Path:
        return Path(self.dir)

    def _i1io_project_root(self) -> "Path | None":
        """The project folder (for every table folder of the project)."""
        return None

    @property
    def i1io_table_dir(self) -> Path:         return self._i1io_table_root() / I1IO_TABLE_DIRNAME

    @property
    def isis_scans_dir(self) -> Path:
        """``isis-scans/`` beside the chart, for every run type: what the
        i1iSis sent, page by page (`workflow.isis.drive.job`). Path only."""
        return Path(self.dir) / ISIS_SCANS_DIRNAME

    def i1io_table_session_dir(self, stamp: str) -> Path:
        """``i1io-table/<stamp>/``: one START of the table. *stamp* is
        ``YYYYMMDD-HHMMSS``, with ``_N`` when two starts share a second;
        anything else (a path, an empty name) is refused."""
        if not isinstance(stamp, str) or not _I1IO_TABLE_STAMP.fullmatch(stamp):
            raise ValueError(f"not a table session stamp: {stamp!r}")
        return self.i1io_table_dir / stamp

    def i1io_table_sessions(self) -> "list[Path]":
        """This run's table session folders, oldest first (none: [])."""
        try:
            return sorted(p for p in self.i1io_table_dir.iterdir()
                          if p.is_dir() and _I1IO_TABLE_STAMP.fullmatch(p.name))
        except OSError:
            return []

    def i1io_table_log(self, stamp: str) -> Path:
        """``i1io-table/<stamp>/session.log``: that START's session log."""
        return self.i1io_table_session_dir(stamp) / "session.log"

    def i1io_table_pending_marker(self, stamp: str) -> Path:
        """The marker a strip move that may still be waiting for the lamp
        leaves in its session folder (`I1IO_TABLE_PENDING_MARKER`)."""
        return self.i1io_table_session_dir(stamp) / I1IO_TABLE_PENDING_MARKER

    def i1io_table_session_result(self, stamp: str) -> Path:
        """``i1io-table/<stamp>/session_result.json``: written when that
        START's measurement was saved into the run."""
        return self.i1io_table_session_dir(stamp) / I1IO_TABLE_SESSION_RESULT

    def i1io_table_discarded_sessions(self) -> "list[Path]":
        """This run's table session folders the person discarded (they hold
        `I1IO_TABLE_DISCARDED`), oldest first: kept as diagnostics, never used
        for a measurement, and the ones a later clean-up may set aside."""
        return [s for s in self.i1io_table_sessions()
                if (s / I1IO_TABLE_DISCARDED).is_file()]

    def i1io_table_session_archive_dir(self, stamp: str) -> Path:
        """Where a table session folder is set aside (moved, never deleted):
        ``old/i1io-table/<stamp>/``. Path only; nothing is created."""
        self.i1io_table_session_dir(stamp)          # the stamp is checked
        return self.old_dir / I1IO_TABLE_DIRNAME / stamp

    def i1io_table_measurement(self, stamp: str) -> Path:
        """``i1io-table/<stamp>/measurement.ti3``: the measurement that START's
        readings make (assembled by the table job, partial or complete). It
        becomes `measurement_ti3` only when the person saves it."""
        return self.i1io_table_session_dir(stamp) / "measurement.ti3"

    def i1io_table_pending_markers(self) -> "list[Path]":
        """Every pending marker this run's table sessions hold, oldest first."""
        return [m for m in (s / I1IO_TABLE_PENDING_MARKER
                            for s in self.i1io_table_sessions()) if m.is_file()]

    def i1io_table_project_dirs(self) -> "list[Path]":
        """Every ``i1io-table/`` folder of this place's project: each run's, each
        run's ``verifications/``, and ``cal/`` (a START anywhere in the project
        asks about a marker left anywhere in it). Without a project folder, this
        place's own."""
        root = self._i1io_project_root()
        if root is None:
            return [self.i1io_table_dir]
        out = []
        try:
            runs = sorted(p for p in (Path(root) / "runs").iterdir() if p.is_dir())
        except OSError:
            runs = []
        for r in runs:
            out.append(r / I1IO_TABLE_DIRNAME)
            out.append(r / VERIFICATIONS_DIRNAME / I1IO_TABLE_DIRNAME)
        out.append(Path(root) / "cal" / I1IO_TABLE_DIRNAME)
        if self.i1io_table_dir not in out:
            out.append(self.i1io_table_dir)
        return out

    def i1io_table_sessions_for_a_new_chart(self) -> "list[Path]":
        """The session folders to set aside with a chart that is replaced: their
        readings belong to the old layout, and left here the next START would
        offer an interrupted session of it for completion (#211's harm). A
        folder whose "switch the table off" or "in use" marker nobody has
        answered stays, so the next START still asks, but it is marked
        discarded, so it is never completed into the new chart."""
        import json as _json
        out = []
        for sdir in self.i1io_table_sessions():
            unanswered = False
            for name in (I1IO_TABLE_PENDING_MARKER, "TABLE_IN_USE.json"):
                m = sdir / name
                if m.is_file() and not m.with_suffix(".acknowledged.json").is_file():
                    unanswered = True
            if not unanswered:
                out.append(sdir)
                continue
            mark = sdir / I1IO_TABLE_DISCARDED
            if not mark.is_file():
                try:
                    mark.write_text(_json.dumps({
                        "discarded_by_person": False,
                        "why": "the chart was replaced; its marker is kept"}),
                        encoding="utf-8")
                except OSError:
                    log.warning("could not mark %s discarded", sdir)
        return out


class CalibrationReset(NamedTuple):
    """What :meth:`Calibration.reset` did with the calibration that was there.

    Two fields rather than one path, because there are two outcomes and reading
    one for the other is exactly the confusion this whole thread was about: an
    ARCHIVE is a folder in ``cal/old/`` the user is meant to find and open, a
    STASH is a hidden folder that exists only until the build finishes and is
    then dropped.

    ``__bool__`` is defined on purpose. A tuple of two Nones is truthy, and a
    caller writing ``if cal.reset():`` would be told "yes, something was kept"
    over an empty ``cal/``.
    """
    archive: "Path | None" = None
    stash: "Path | None" = None

    def __bool__(self) -> bool:
        return self.archive is not None or self.stash is not None


@dataclass
class CalibrationMeta:
    """The contents of ``cal/meta.json`` (#130).

    A calibration is not a run, but it IS a printed sheet, and Knut's ruling is
    that a sheet you cannot label is a sheet you cannot tell apart six months
    later. So it gets the same two fields a run has, in its own file — never
    in a run's, because two writable copies is how they come to disagree.

    Unknown keys are dropped on load rather than raising, so a file written by
    a newer build opens in an older one.
    """
    description: str = ""
    chart_notes: str = ""
    #: The Profile Description typed for this calibration, or empty for
    #: "automatic" — the same rule a run follows (see ``RunMeta``).
    profile_description: str = ""
    #: Create Chart's settings as this target last had them — the WORKING copy,
    #: written whenever the user leaves the tab or uses them (#130 §3). The
    #: chart's own `<stem>.channels.json` keeps a separate record of what the
    #: chart it sits beside was actually made with, so Restore Used Chart is
    #: unaffected by anything here.
    #:
    #: Two homes because one cannot do the job: a target with no chart yet has
    #: no sidecar to write into, so W6 ("leaving a tab saves the settings")
    #: would lose the work a user does before pressing Generate Chart — the
    #: first thing they do. Knut approved the split (2026-08-06: "Sure, go
    #: ahead").
    #:
    #: Shape: {"<tool><flag>": {"enabled": bool, "value": …}}, or
    #: {"repeats": [ … ]} for a flag that may be given more than once.
    create_chart_settings: dict = field(default_factory=dict)
    #: The Create Chart controls that are not parameter rows (Knut's beta.3
    #: bug-test, 2026-08-11): the active module, Guided's shared settings
    #: (instrument, paper, pages, …), the layout-engine toggle and recipe,
    #: and the FROM PROFILE GAMUT module's options. Stored so they follow
    #: the target BEFORE any chart exists; once a chart is generated its
    #: sidecar still has the last word on what it recorded (Knut's
    #: precedence ruling).
    create_chart_ui: dict = field(default_factory=dict)
    #: The Measure tab's settings as this target last had them (#130 §5).
    #: Separate from create_chart_settings because they are different tabs with
    #: different keys; one dict would make a renamed key on one tab look like a
    #: stale key on the other.
    measure_settings: dict = field(default_factory=dict)
    #: The Build Profile tab's settings as this target last had them (#130 §5).
    #: Its own key for the same reason measure_settings has one: three tabs
    #: sharing a dict would make a renamed key on one look stale on another.
    profile_settings: dict = field(default_factory=dict)
    #: The Print Chart tab's settings for the calibration chart: the printer
    #: and its option rows (Knut, 2026-10-20: every print setting belongs to
    #: the sheet it prints, per_target_settings.md §5a), the same key a run
    #: keeps them under. The PostScript form is not here: the calibration
    #: follows the project's (§1.3).
    print_settings: dict = field(default_factory=dict)


    #: Keys a NEWER ChromIQ wrote that this build does not declare. Carried,
    #: never written under this name — see :func:`split_known_fields`.
    unknown_fields: dict = field(default_factory=dict, repr=False, compare=False)

    @classmethod
    def from_dict(cls, data: dict) -> "CalibrationMeta":
        mine, rest = split_known_fields(cls, data)
        return cls(**mine, unknown_fields=rest)


class Calibration(I1ioTablePlace):
    """The ``cal/`` folder. One calibration set is shared by every run."""

    run_type = "calibration"

    def __init__(self, project_root: Path) -> None:
        self._root = project_root

    @property
    def stem(self) -> str:
        """File stem for calibration artefacts: ``<project>-cal``.

        Named after the project (so printtarg stamps it on the printed sheet)
        with a ``-cal`` marker so a printed calibration target is
        distinguishable from the profiling chart, which shares the project name.
        """
        return f"{self._root.name}-cal"

    @property
    def dir(self) -> Path:                    return self._root / "cal"
    @property
    def reports_dir(self) -> Path:            return self.dir / REPORTS_DIRNAME

    def artefact(self, ext: str) -> Path:
        """``cal/<stem><ext>`` as the volume spells it — see
        :func:`resolve_existing`. A calibration restored from a Mac OS Extended
        backup has decomposed file names, and on NTFS a composed path does not
        find them."""
        return resolve_existing(self.dir / f"{self.stem}{ext}")

    @property
    def cal_path(self) -> Path:               return self.artefact(".cal")
    @property
    def ti1(self) -> Path:                    return self.artefact(".ti1")
    @property
    def ti2(self) -> Path:                    return self.artefact(".ti2")
    @property
    def ti3(self) -> Path:                    return self.artefact(".ti3")

    def chart_companions(self) -> "list[Path]":
        """The calibration chart's companion files that exist in ``cal/``
        (:data:`CHART_COMPANION_SUFFIXES`), page images apart."""
        return chart_companions(self.dir, self.stem)

    @property
    def icc(self) -> Path:                    return self.artefact(".icc")
    # the i1iO table drive (round A): the chart and the measurement under the
    # names the table job asks for, and the chart's side file
    @property
    def chart_ti2(self) -> Path:              return self.ti2
    @property
    def measurement_ti3(self) -> Path:        return self.ti3
    @property
    def i1io_side_file(self) -> Path:         return self.artefact(".i1io.json")

    def _i1io_project_root(self) -> "Path | None":
        return Path(self._root)

    @property
    def cht(self) -> Path:                    return self.artefact(".cht")
    @property
    def ps(self) -> Path:                     return self.artefact(".ps")
    @property
    def channels_json(self) -> Path:          return self.artefact(".channels.json")
    @property
    def meta_path(self) -> Path:              return self.dir / "meta.json"

    # ---- meta (#130): the calibration's own description and chart notes
    def load_meta(self) -> "CalibrationMeta":
        """``cal/meta.json``, or an empty one when there is none yet."""
        if not self.meta_path.exists():
            return CalibrationMeta()
        try:
            raw = json.loads(self.meta_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return CalibrationMeta()      # unreadable is the same as absent here
        return CalibrationMeta.from_dict(raw)

    def save_meta(self, meta: "CalibrationMeta") -> None:
        write_json_atomically(self.meta_path, meta_to_json(meta))

    # ---- v2 sub-folders (#127)
    @property
    def exports_dir(self) -> Path:            return self.dir / EXPORTS_DIRNAME

    def ensure_exports_dir(self) -> Path:
        return ensure_subdir(self.exports_dir)

    def chart_tiffs(self) -> list[Path]:
        # `<stem>*.tif` matches both single-page <stem>.tif and multi-page
        # <stem>_NN.tif (see Run.chart_tiffs for the rationale).
        return self.stem_files(self.stem, "*.tif", "*.TIF", "*.tiff")

    def files_matching(self, *patterns: str) -> list[Path]:
        """The calibration folder's files matching *patterns*, accent spelling
        and all. See :func:`files_matching`."""
        return files_matching(self.dir, *patterns)

    def stem_files(self, stem: str, *tails: str) -> list[Path]:
        """The calibration folder's files called *stem* + one of *tails*, with
        *stem* taken as a literal name. See :func:`stem_files`."""
        return stem_files(self.dir, stem, *tails)

    def exists(self) -> bool:
        """True when at least one calibration artefact is on disk."""
        return self.cal_path.exists() or self.ti3.exists()

    def ensure_dir(self) -> Path:
        self.dir.mkdir(parents=True, exist_ok=True)
        return self.dir

    # ---- the archive (#137 D1) -------------------------------------------
    @property
    def old_dir(self) -> Path:                return self.dir / "old"

    @property
    def snapshot_dir(self) -> Path:
        """Where the calibration chart's stored copy lives (#137 decision 3).

        The same idea as a run's ``chart/``: a copy of the chart exactly as it
        was printed, so "Restore Used Chart" can put it back after the chart has
        been regenerated. See :func:`workflow.chart_slot.slot_for_calibration`.
        """
        return self.dir / "chart"

    #: ``cal/meta.json`` holds the user's own words about this calibration —
    #: its description and its chart notes. It is COPIED into an archive and
    #: never moved there, because it describes the calibration slot, which
    #: survives a rebuild. Moving it emptied both fields the moment a new
    #: calibration chart was generated (Knut, beta.147): *"adding text in
    #: Calibration Description and Calibration Chart Notes, then Generate
    #: Chart. The chart was made, but the text in the two fields
    #: dissappeared."* Runs have always kept their ``meta.json`` across a chart
    #: rebuild; this is the same rule for ``cal/``.
    KEPT_ACROSS_ARCHIVE = ("meta.json",)

    def live_files(self) -> "list[Path]":
        """Everything in ``cal/`` that is the calibration itself.

        Files only, so ``old/``, ``chart/`` and ``exports/`` are never swept
        into an archive of themselves — which would nest a previous archive
        inside the next one and make "go back to it" a dig rather than a look.

        ``meta.json`` is NOT one of them. It is the slot's own description, it
        exists as soon as the user types a Calibration Description, and it must
        not answer "is there a calibration here?" — that is what made Generate
        Chart claim *"You already made a calibration chart for this project"*
        over an empty ``cal/`` folder (Knut, beta.148). Same rule as
        ``ChartSlot.side_files``.
        """
        if not self.dir.exists():
            return []
        return sorted(p for p in self.dir.iterdir()
                      if p.is_file() and not p.name.startswith(".")
                      and p.name not in self.KEPT_ACROSS_ARCHIVE)

    def copied_to_archive(self) -> "list[Path]":
        """Files an archive gets a COPY of, while the live one stays put."""
        return [self.dir / name for name in self.KEPT_ACROSS_ARCHIVE
                if (self.dir / name).is_file()]

    #: What goes into the TOP LEVEL of an archive — the things that cannot be
    #: regenerated at all. Knut, beta.148: *"Only measurement ti3 files shall be
    #: copied to cal/old/<date_time>/ folder, similar to how it is done for a
    #: run."* The chart is kept too, one level down in ``chart/``, because the
    #: window shown before a rebuild promises it — see :meth:`reset`.
    RESULT_SUFFIXES = (".ti3", ".cal", ".icc", ".icm")

    #: The sub-folder of an archive that holds the chart the calibration was
    #: made with — the same name ``cal/chart/`` uses live, and the same place
    #: the whole-calibration archive already puts the stored chart copy.
    ARCHIVE_CHART_DIRNAME = "chart"

    def is_ours(self, name: str) -> bool:
        """Whether *name* is a file ChromIQ made for THIS calibration.

        Every file ChromIQ writes flat into ``cal/`` is named after the
        calibration — measured, not assumed: a real targen + printtarg build
        produces ``<stem>.ti1``, ``<stem>.ti2`` and ``<stem>*.tif`` and nothing
        else (``review2/R4-data/p8_what_lands_in_cal.py``), the layout engine
        adds ``<stem>.channels.json`` / ``<stem>.strips.json``, chartread writes
        ``<stem>.ti3``, printcal ``<stem>.cal`` and colprof ``<stem>.icc``.
        Every other thing this class knows how to write is a FOLDER
        (``exports/``, ``chart/``, ``old/``, ``cache/``), and the one flat file
        that is not stem-named is ``meta.json``, which ``live_files`` already
        keeps out.

        NFC ON BOTH SIDES, the same rule :func:`files_matching`,
        :meth:`Project.rename` and the v1 migration's ``_protected`` all follow:
        the stem is the FOLDER's spelling and the name is the FILE's, and a
        project restored from a Mac OS Extended volume has them spelled
        differently. Compared raw, a calibration whose chart came off such a
        volume would not recognise a single one of its own files — and would
        then treat the whole chart as somebody else's and leave it behind.

        A plain ``startswith`` and never a pattern. A project called
        ``Canon-Pro300 [test]`` or ``Chart*A`` is a name, not syntax; this is
        the comparison :func:`stem_files` exists to keep away from `fnmatch`.
        """
        return nfc(name).startswith(nfc(self.stem))

    def _not_a_result(self) -> "list[Path]":
        """Everything live that is not a result — ours and strangers together.

        The measured branch of :meth:`reset` archives exactly this, which is
        what it archived before strangers were told apart from the chart, so
        that branch is unchanged by construction.
        """
        results = set(self.result_files())
        return [p for p in self.live_files() if p not in results]

    def chart_files(self) -> "list[Path]":
        """The live files that ARE the chart: what is not a result, not the
        calibration's own words, and IS named after this calibration.

        Still defined by subtraction, which is what makes it safe: a list of
        stems and suffixes would go stale the first time a new sidecar is added
        - ``.strips.json`` and ``.print.json`` were both forgotten by such a
        list (``Run.chart_artefact_names``), and this note named the second one
        for weeks while the list two hundred lines below still had the hole:
        naming a bug is not fixing it - whereas "live, not a
        measurement, and named after this calibration" covers a sidecar nobody
        has invented yet, because ChromIQ names it after the calibration like
        everything else it writes there.

        WHAT THE STEM TEST ADDS, AND WHY IT HAD TO. Subtraction alone had no
        third category, so a file that was neither chart nor result — a note
        the person typed, a photograph of the printed sheet, a ``.bak`` of a
        measurement — was classed as CHART, and the unmeasured branch drops the
        chart. Pressing Generate Chart on a calibration you had not measured
        therefore deleted it: not archived, not in the Trash, nowhere, with a
        window on screen that spoke only about the chart. The owner's ruling of
        2026-09-02 (option 3) is about THE CHART; the code was applying it to
        everything it did not recognise. Found by the second critical review,
        2026-09-02.

        So the rule for this folder, in one sentence: **only the files ChromIQ
        named after this calibration are the chart, and nothing else in ``cal/``
        is ever moved or discarded.** That answer does not depend on the shape
        of the thing — a stranger file, a stranger sub-folder and a
        ``.DS_Store`` are all simply left where the person put them, where
        before a stranger FILE was destroyed while a stranger FOLDER survived
        merely because ``live_files`` lists files only.
        """
        return [p for p in self._not_a_result() if self.is_ours(p.name)]

    def stranger_files(self) -> "list[Path]":
        """The live files in ``cal/`` that are nobody's business but the
        person's: not a result, and not named after this calibration.

        Never dropped and never stashed. See :meth:`chart_files`.
        """
        return [p for p in self._not_a_result() if not self.is_ours(p.name)]

    def result_files(self) -> "list[Path]":
        """The live files that cannot be regenerated — the measurement, the
        ``.cal``, any profile built from them, and the partial a measurement
        that stopped part way through leaves behind."""
        return [p for p in self.live_files()
                if p.suffix.lower() in self.RESULT_SUFFIXES
                or p.name.endswith(".ti3.engine-partial")]

    def files_a_new_chart_moves(self) -> "list[Path]":
        """The files :meth:`reset` takes out of ``cal/`` for a new chart:
        everything when something was measured, else the chart alone."""
        results = self.result_files()
        return (results + self._not_a_result() if results
                else self.chart_files())

    def archive_to_old(self, when: "datetime | None" = None,
                       *, only: "list[Path] | None" = None,
                       chart: "list[Path] | None" = None) -> "Path | None":
        """Move a calibration into ``cal/old/<date>/`` — never delete.

        A calibration is a whole printed and measured chart's worth of work, and
        it is what ``printcal``'s Re-calibrate and Verify modes read back
        (``printcal.c:110``); deleting it makes both impossible. Runs have had
        this protection since #130 §2a; ``cal/`` never did, and rebuilding a
        calibration chart called :meth:`reset`, which was ``rmtree``.

        ``only`` names what goes into the archive's TOP LEVEL; without it,
        everything live goes. The chart snapshot travels along ONLY in the
        everything case — a rebuild keeps ``chart/`` where it is, because it is
        the copy Restore Used Chart reads.

        ``chart`` names what goes into ``<archive>/chart/``. Two reasons it is
        a sub-folder rather than the top level, and they pull the same way:

        * The window the user reads before this happens promises the chart moves
          here and can be gone back to (M-CAL-REPLACE-CHART, and the first
          bullet of M-CAL-REPLACE-MEASURED). It has to be IN the archive.
        * Knut ruled at beta.148 that only what cannot be regenerated belongs in
          a dated folder, because a folder holding a bare ``.ti1``/``.ti2``
          "reads like a kept calibration and is not one". Putting the chart one
          level down, in a folder that says ``chart``, keeps the dated folder's
          own listing exactly as he asked for it and still keeps the chart.

        Returns the archive folder, or None when there was nothing to keep.
        """
        copied = self.copied_to_archive()
        if only is not None:
            existing = [p for p in only if p.is_file()]
        else:
            existing = [p for p in self.live_files() if p not in copied]
            # The stored chart copy travels with it: restoring a calibration you
            # have archived should give you the chart it was measured with, not
            # the chart that replaced it.
            if self.snapshot_dir.is_dir():
                existing.append(self.snapshot_dir)
        sub = [p for p in (chart or []) if p.exists()]
        if not existing and not sub:
            return None
        when = when or datetime.now()
        # ONE FOLDER PER ARCHIVE, always. Two rebuilds inside the same second
        # would otherwise share a dated folder and merge, and the user could no
        # longer tell which calibration was which — the whole point of keeping
        # them is being able to go back to a particular one.
        stamp = when.strftime("%Y-%m-%d_%H%M%S")
        dest = self.old_dir / stamp
        n = 2
        while dest.exists():
            dest = self.old_dir / f"{stamp}_{n}"
            n += 1
        dest.mkdir(parents=True, exist_ok=True)

        def _move_into(folder: Path, paths: "list[Path]") -> None:
            for p in paths:
                target = folder / p.name
                k = 1
                while target.exists():
                    target = folder / f"{p.stem}_{k}{p.suffix}"
                    k += 1
                try:
                    shutil.move(str(p), str(target))
                except OSError as exc:
                    # ONE PLACE OR THE OTHER, NEVER BOTH. `shutil.move` falls
                    # back to copy-then-unlink when the rename fails, so a file
                    # the OS will not let go of (a `uchg` flag, a lock) ends up
                    # copied into the archive AND still live — and the archive
                    # is then a chart with a hole in it while the window said it
                    # was whole. Measured by the adversarial round, 2026-09-02.
                    # The live file is the user's; the half-made copy is ours,
                    # so the copy goes.
                    log.warning("Could not archive calibration %s: %s — it is "
                                "left where it is", p.name, exc)
                    if target.exists() and p.exists():
                        try:
                            if target.is_dir():
                                shutil.rmtree(target, ignore_errors=True)
                            else:
                                target.unlink()
                        except OSError as exc2:
                            log.warning("…and the half-made copy at %s could "
                                        "not be removed either: %s",
                                        target, exc2)
                    continue
                log.info("archived calibration %s -> cal/old/%s/%s",
                         p.name, dest.name,
                         "" if folder == dest else f"{folder.name}/")

        _move_into(dest, existing)
        if sub:
            chart_dir = dest / self.ARCHIVE_CHART_DIRNAME
            chart_dir.mkdir(parents=True, exist_ok=True)
            _move_into(chart_dir, sub)
        # …and the calibration's own words go in as a COPY, so the archive
        # documents itself while the live fields keep what the user typed.
        for p in copied:
            shutil.copy2(str(p), str(dest / p.name))
            log.info("copied calibration %s into cal/old/%s/ (the live one "
                     "stays)", p.name, dest.name)
        return dest

    def chart_stash_dirs(self) -> "list[Path]":
        """Every chart stash left in ``cal/``, oldest first.

        Same folder-naming convention as a run's, from the same module-level
        helper — so :meth:`Project.load` settles a calibration stash left by a
        process that died exactly as it settles a run's.
        """
        return chart_stash_dirs(self.dir)

    def settle_chart_stash(self, stash: "Path | None", *, built: bool
                           ) -> "KeptFiles | None":
        """Finish what :meth:`reset` started when it set a chart aside.

        *built* True: the replacement chart was really written, so the one that
        was set aside goes — that is the owner's ruling (option 3, 2026-09-02),
        an unmeasured chart is an experiment and leaves nothing. False: the
        build failed, was stopped, or the app was closed while it ran, and every
        file goes back exactly where it was.

        THE DIFFERENCE FROM A RUN IS ONE CALLBACK, and it is the subtraction
        this class is built on: what a dead build may have left in ``cal/`` is
        "everything live that is not a result", not a list of names that could
        go stale. :func:`settle_chart_stash` is the rest.
        """
        def _leftovers():
            out = list(self.chart_files())
            if self.exports_dir.is_dir():
                out.append(self.exports_dir)
            return out
        return settle_chart_stash(self.dir, stash, built=built,
                                  leftovers=_leftovers)

    def _archive_without_raising(self, results: "list[Path]",
                                 chart: "list[Path]") -> "Path | None":
        """:meth:`archive_to_old`, with the one thing a Qt slot cannot take.

        `reset()` is called from `ChartCreator.generate`, which runs inside a Qt
        slot with no `except` above it. A `cal/` the user cannot write to — a
        read-only volume, a locked folder, a permission the OS revoked — made
        `mkdir(cal/old)` raise `PermissionError` straight out of that slot, with
        the slow-chart watchdog already armed two lines earlier. Found by the
        adversarial round, 2026-09-02.

        Failing here leaves ``cal/`` exactly as it was, which is the safe end
        state: nothing archived, nothing removed, and the build that follows
        cannot write to that folder either, so it reports its own failure in the
        log the user is watching.

        **The user is not told which of the two happened, and that is an open
        item, not a decision** — a window saying so would be new text and is the
        owner's to approve. It is named in the hand-back report.
        """
        try:
            return self.archive_to_old(only=results, chart=chart)
        except OSError as exc:
            log.error("Could not archive the calibration in %s: %s — nothing "
                      "has been moved and cal/ is untouched", self.dir, exc)
            return None

    def _table_sessions_with_a_reading(self, sessions: "list[Path]") -> "list[Path]":
        """The *sessions* that hold an accepted reading (a row record of the
        table's job with readings in it); every other one is marked discarded
        where it is (review 12, S-5)."""
        import json as _json
        keep = []
        for sdir in sessions:
            if i1io_table_session_holds_a_reading(sdir):
                keep.append(sdir)
                continue
            mark = sdir / I1IO_TABLE_DISCARDED
            if not mark.is_file():
                try:
                    mark.write_text(_json.dumps({
                        "discarded_by_person": False,
                        "why": "the chart was replaced; nothing had been read"}),
                        encoding="utf-8")
                except OSError:
                    log.warning("could not mark %s discarded", sdir)
        return keep

    def _set_aside_table_sessions(self, sessions: "list[Path]",
                                  dest: "Path | None") -> None:
        """Move the table's session folders into ``<archive>/i1io-table/``
        (*dest*, the archive of a measured calibration), or into a dated
        ``cal/old/<date>/i1io-table/`` of their own. Never deleted; a folder
        that cannot move is left where it is, marked discarded, so it is never
        completed into the new chart."""
        import json as _json
        sessions = [p for p in sessions if p.is_dir()]
        if not sessions:
            return
        try:
            if dest is None:
                stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
                dest = self.old_dir / stamp
                n = 2
                while dest.exists():
                    dest = self.old_dir / f"{stamp}_{n}"
                    n += 1
            box = Path(dest) / I1IO_TABLE_DIRNAME
            box.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            log.warning("Could not make room for the table sessions: %s", exc)
            box = None
        for sdir in sessions:
            try:
                if box is None:
                    raise OSError("no archive folder")
                shutil.move(str(sdir), str(box / sdir.name))
                log.info("set aside table session %s -> %s", sdir.name, box)
            except OSError as exc:
                log.warning("Could not set table session %s aside: %s", sdir, exc)
                try:
                    (sdir / I1IO_TABLE_DISCARDED).write_text(_json.dumps({
                        "discarded_by_person": False,
                        "why": "the chart was replaced"}), encoding="utf-8")
                except OSError:
                    pass

    def reset(self, *, stash: bool = False) -> "CalibrationReset":
        """Make room for a new calibration chart.

        Two branches, and which one runs is decided by :meth:`result_files`.

        **Something was measured** — the calibration is KEPT, whole. The
        measurement, the ``.cal`` and any profile built from them go to the top
        of ``cal/old/<date_time>/``; the chart that made them — the ``.ti1``,
        the ``.ti2``, the ``.channels.json``, every page image and any sidecar
        beside them — goes to ``cal/old/<date_time>/chart/``, and
        ``cal/exports/`` goes with it. Nothing is deleted. This branch is
        unchanged.

        **Nothing was measured** — the CHART is an EXPERIMENT and leaves
        nothing, which is what the owner ruled on 2026-09-02 (option 3 of
        `RULING-calibration-old-charts.txt`, chosen against the recommendation
        of keeping the last one) and what K6 had already asked for:
        `docs/design/per_run_description.md:400`, *"The chart is replaced, as a
        run's is."* A profile run has answered this question that way since
        `93ba45ee`: iterating on a layout ten times must not leave ten dated
        folders holding charts their owner had already decided against.

        **``stash`` IS NOT ABOUT KEEPING THE CHART. It is about the build.**
        The chart is set aside rather than unlinked, and dropped only once a
        replacement really exists — because nothing here is "regenerated"
        unless the build finishes, and a build can fail, be stopped, or be
        killed with the app. Without it, pressing Generate and then Stop would
        leave ``cal/`` with no chart at all: the ``.ti2`` is the file a printed
        sheet is read against, and the layout seed lives only inside it, so
        pages already on the desk would become waste paper. The caller settles
        the stash through :meth:`settle_chart_stash` with whether a chart was
        written; :meth:`Project.load` settles one left behind by a process that
        died. Without ``stash`` the chart is unlinked outright, which is what a
        caller that is not running a build should get.

        **``cal/exports/`` goes wherever the chart goes.** The hand-off
        sidecars (``-colours.txt``, ``-i1profiler.txt/.pxf``) describe one
        particular chart and are rebuilt from it. On the measured branch they
        travel into the archive beside it; on the unmeasured branch they go into
        the stash with it, and are dropped or restored with it. They must not
        outlive the chart they describe — a ``-colours.txt`` for a chart nobody
        can produce again is exactly the "reads like something usable and is
        not" fault Knut objected to at beta.148 — and they must not die BEFORE
        it either, which is what the run path's outright ``rmtree`` would do to
        a build that then failed.

        **ANYTHING IN ``cal/`` THAT IS NOT THIS CALIBRATION'S IS LEFT ALONE.**
        A note the person typed, a photograph of the printed sheet, a folder of
        their own — none of it is a chart, so none of it is dropped, stashed or
        archived on this branch. It stays exactly where they put it. Before the
        second critical review (2026-09-02) the subtraction had no third
        category and every one of those files was destroyed by a rebuild; see
        :meth:`chart_files` for the rule and why it is a stem test.

        ``meta.json`` stays (it describes the calibration, not the chart) and is
        copied into an archive, and ``cal/chart/`` stays where it is — it is the
        copy Restore Used Chart reads. Anything already in ``cal/old/`` is left
        alone: an archive of archives helps nobody.

        Returns what happened: the archive folder, the stash folder, or neither.
        """
        # THE ENGINE PARTIAL IS SOMEBODY'S MEASUREMENT TOO, and it is why
        # "measured" is `result_files()` and not `ti3.exists()`.
        # `<stem>.ti3.engine-partial` is what a measurement that stopped part
        # way through leaves behind — an abandoned reading is still an
        # afternoon — and `Run.reset_chart_artefacts` names it explicitly as
        # something to preserve. A calibration had no such mercy: measured, it
        # survived nowhere. `result_files()` counts it, so a calibration holding
        # one takes the KEEP branch.
        results = self.result_files()
        chart = self.chart_files()
        # THE MEASURED BRANCH ARCHIVES WHAT IT ALWAYS ARCHIVED. `_not_a_result()`
        # IS the expression `chart_files()` used to be, character for character,
        # so telling the person's files apart from the chart changes nothing
        # about that branch: the same files reach the same places in the same
        # order, and the window the owner approved for it still describes it
        # exactly. Only the UNMEASURED branch — the one that DROPS what it is
        # given — is narrowed to the chart. See `chart_files`.
        everything_but_results = self._not_a_result()
        # AN EMPTY `cal/exports/` IS NOT WORK, AND `cal/exports/` ON ITS OWN IS
        # NOT THE USER'S TO MOVE. `exports/` used to be appended whenever the
        # folder merely existed, so a `cal/` holding nothing but the empty
        # directory the app itself creates produced a whole dated archive of
        # nothing — and `reset()`'s "None when cal/ held nothing" was false.
        # Found by the adversarial round, 2026-09-02, with a one-line mutation.
        # The sidecars describe a chart: if there is no chart and no result,
        # there is nothing being replaced, so they are left exactly where they
        # are rather than moved or dropped.
        #
        # A `cal/` HOLDING ONLY THE PERSON'S OWN THINGS IS NOT A CALIBRATION.
        # `chart` is now the chart alone, so a folder with a note in it and no
        # chart and no measurement falls out here untouched, instead of the
        # note being stashed and dropped as though it were a chart.
        if not results and not chart:
            return CalibrationReset()
        if self.exports_dir.is_dir():
            chart.append(self.exports_dir)
            everything_but_results.append(self.exports_dir)
        # before anything is moved or marked, on both branches
        refuse_a_locked_file([*chart, *results])
        # (what is locked now is the person's own: it stays where it is)
        everything_but_results = [p for p in everything_but_results
                                  if locked_file([p]) is None]
        # THE i1iO TABLE'S SESSION FOLDERS GO WITH THE CHART THEY READ (round A):
        # left here, the next START would offer an interrupted session of the
        # old chart for completion into the new one. Set aside, never dropped,
        # on both branches: raw readings cannot be made again.
        sessions = self.i1io_table_sessions_for_a_new_chart()
        # …BUT ONLY THOSE THAT HOLD A READING (review 12, S-5, awaiting the
        # owner's confirmation): a session that read nothing carries nothing
        # worth keeping, so it stays where it is, marked discarded and never
        # offered, and an unmeasured chart whose STARTs read nothing leaves no
        # `cal/old/` folder, as the ruling of 2026-09-02 says.
        sessions = self._table_sessions_with_a_reading(sessions)
        if results:
            dest = self._archive_without_raising(results,
                                                 everything_but_results)
            self._set_aside_table_sessions(sessions, dest)
            # Whatever the move could not take (a permission error, a file that
            # appeared in between) is left where it is rather than unlinked. An
            # unarchivable file is still the user's; the build that follows will
            # overwrite what it needs to and no more.
            for p in self.live_files():
                log.warning("calibration file %s could not be archived and has "
                            "been left in cal/", p.name)
            return CalibrationReset(archive=dest, stash=None)
        if stash:
            # (first: it raises when a file cannot be set aside, and then
            # nothing has moved)
            stash_dir = stash_chart(self.dir, chart)
            self._set_aside_table_sessions(sessions, None)
            return CalibrationReset(archive=None, stash=stash_dir)
        self._set_aside_table_sessions(sessions, None)
        for p in chart:
            try:
                if p.is_dir():
                    shutil.rmtree(p)
                else:
                    p.unlink()
            except OSError as exc:
                log.warning("Could not remove %s: %s", p.name, exc)
        return CalibrationReset(archive=None, stash=None)


# ---------------------------------------------------------------------------
# Run — one profile build
# ---------------------------------------------------------------------------

class Run(I1ioTablePlace):
    """A single profile-build attempt under ``runs/<id>/``.

    Holds chart artefacts, measurement(s), optional pre-conditioning seed, and
    the built profile. All path construction lives here — callers never build
    filenames by string concatenation.
    """

    def __init__(self, project: "Project | None", run_id: str,
                 dir_override: Path | None = None) -> None:
        self._project = project
        self._run_id = run_id
        self._dir_override = dir_override

    @classmethod
    def for_dir(cls, run_dir: Path) -> "Run":
        """A project-less Run bound to an explicit folder.

        Useful where only path operations on a known run directory are needed
        (e.g. the Measure tab deriving the run from the chart's .ti1 parent)
        without threading the whole Project through. Project-dependent
        operations (new_run seeding) aren't available on such a Run.
        """
        return cls(None, run_dir.name, dir_override=run_dir)

    # ---- identity & dir
    @property
    def id(self) -> str:                      return self._run_id
    @property
    def dir(self) -> Path:
        if self._dir_override is not None:
            return self._dir_override
        return self._project.runs_root / self._run_id

    @property
    def stem(self) -> str:
        """Chart file stem = the (sanitised) project folder name.

        The run dir is ``<project>/runs/<id>``, so the project folder is
        ``dir.parents[1]``. Using the project name as the stem means printtarg
        stamps it on the printed sheet, the built ICC is self-identifying, and
        Finder shows it — while the per-run folder still removes the need for
        any state-encoding prefix/suffix. Derived from the folder so it works
        for both project-backed and Run.for_dir instances.
        """
        return self.dir.parents[1].name

    # ---- chart artefacts (regenerated by chart_creator)
    # chartread/colprof are stem-coupled (reading <stem>.ti2 → <stem>.ti3 →
    # <stem>.icc), so the whole chart chain shares the project-name stem. The
    # per-run folder removes the need for prefixes/suffixes; reads/ and the
    # role files (merged/preconditioning/calibrated) stay role-named.
    def artefact(self, ext: str) -> Path:
        """``<run dir>/<stem><ext>`` AS THE VOLUME SPELLS IT.

        PUBLIC, because the fix was incomplete while it was not. A guard that
        learned to resolve in front of work that still built its own names with
        an f-string is worse than a guard that stayed shut: it ACTIVATES a code
        path that was dead, and the path then acts on files that are not there.
        Two of those shipped in round 1 — `adopt_run_chart_as_verify` orphaned a
        single-page TIFF, and `workflow.chart_import.archive_run_for_replace`
        left a whole chart chain unarchived so `chart_cht` answered with the OLD
        chart's recognition file for the NEW `.ti2`. Anything outside this class
        that needs `<stem><ext>` asks for it here.

        Every named artefact this run owns goes through here, so the accent
        spelling is dealt with once rather than at each of the ~155 places that
        ask a ``Run`` for a file. See :func:`resolve_existing`: the exact
        spelling always wins, an absent file comes back unchanged (so a writer
        still creates the composed name), and a name normalisation cannot
        change — every ASCII one — costs a single ``str.isascii()``.

        WHY HERE AND NOT AT THE CALL SITE. ``if run.chart_ti2.exists()`` reads
        as a question about a file and is one; making every caller ask it a
        longer way fixes the call sites that exist and not the next one somebody
        writes — the same argument this module already makes for patterns (see
        :func:`stem_files`). ``ui/main_window.py:2238`` is why it matters: it
        did not refuse, it quietly used the ``.ti1`` instead.
        """
        return resolve_existing(self.dir / f"{self.stem}{ext}")

    @property
    def chart_ti1(self) -> Path:              return self.artefact(".ti1")
    @property
    def chart_ti2(self) -> Path:              return self.artefact(".ti2")
    @property
    def chart_cht(self) -> Path:              return self.artefact(".cht")
    @property
    def chart_ps(self) -> Path:               return self.artefact(".ps")
    @property
    def chart_channels_json(self) -> Path:    return self.artefact(".channels.json")

    def chart_tiffs(self) -> list[Path]:
        """All chart page bitmaps in this run, sorted.

        Matches both single-page `<stem>.tif` (printtarg's output for one page)
        and multi-page `<stem>_NN.tif` — the glob is `<stem>*.tif`, mirroring
        chart_creator._printtarg_done. Using `<stem>_*.tif` (underscore) would
        silently miss single-page charts.
        """
        return self.stem_files(self.stem, "*.tif", "*.TIF", "*.tiff")

    def files_matching(self, *patterns: str) -> list[Path]:
        """This run's files matching *patterns*, accent spelling and all.

        For "which files in this run are called <stem>-something" use
        :meth:`stem_files`, which takes the name as a literal. This one is for
        a pattern that is genuinely a pattern — see :func:`files_matching`.
        """
        return files_matching(self.dir, *patterns)

    def stem_files(self, stem: str, *tails: str) -> list[Path]:
        """This run's files called *stem* + one of *tails*.

        The one way anything in ChromIQ asks "which files in this run are
        called <stem>-something". `Path.glob` is not, because it compares
        spellings rather than names; and an f-string is not, because a folder
        somebody renamed to ``Chart [v2]`` in Finder stops being a name the
        moment it is pasted into a pattern — see :func:`stem_files`.
        """
        return stem_files(self.dir, stem, *tails)

    # ---- measurements
    # The canonical measurement is ``<stem>.ti3`` — chartread is stem-coupled
    # (reading ``<stem>.ti2`` produces ``<stem>.ti3``). Per-read averaging
    # snapshots live in reads/readN.ti3 and are averaged back into <stem>.ti3.
    @property
    def measurement_ti3(self) -> Path:        return self.artefact(".ti3")
    @property
    def reads_dir(self) -> Path:              return self.dir / "reads"

    # ---- an i1iO chart of several pages, imported one sheet at a time (the
    # i1iO Beta, `workflow.i1io.pages`): each page's filed readings wait
    # here until every page is in; only then is `measurement_ti3` written.
    @property
    def i1io_pages_dir(self) -> Path:         return self.dir / "pages"

    def i1io_page_ti3(self, page: int) -> Path:
        """``pages/pageK.ti3``: the filed readings of page *page* (1-based)."""
        return self.i1io_pages_dir / f"page{int(page)}.ti3"

    # ---- the i1iO table drive (part of the i1iO Beta, build step 3 of
    # 2026-11-17; written by the table panel's job since 4.3.45, every run
    # type: profile, calibration and verification). The measurement itself is
    # `measurement_ti3`, as for every instrument. What one START of the table
    # sends and receives (row plans, raw reading streams, cuts, the session
    # log, the pending marker) goes into its own session folder at the run
    # root (docs/dev_folder_layout.md); inside it the table modules
    # (`workflow/i1io/table/`, moved unchanged) name their own row files.
    @property
    def i1io_side_file(self) -> Path:         return self.artefact(".i1io.json")

    def _i1io_project_root(self) -> "Path | None":
        # runs/<id>/ under the project folder (a project-less Run too)
        d = Path(self.dir)
        return d.parent.parent if d.parent.name == "runs" else None

    def verification_chart(self, verification_id: "str | None" = None,
                           staged_from: "Path | None" = None) -> "VerificationChart":
        """This run's shared verification chart as a place the i1iO table
        measures into (round A); for the dated verification *verification_id*
        (None: "New verification"), resumed from *staged_from* (review 12)."""
        return VerificationChart(self, verification_id, staged_from)
    # (the session members are `I1ioTablePlace`'s, shared with `Calibration`
    # and `VerificationChart`: round A, every run type is driven)

    def reads(self) -> list[Path]:
        """Sorted list of reads/readN.ti3 files."""
        if not self.reads_dir.exists():
            return []
        found: list[tuple[int, Path]] = []
        for f in self.reads_dir.glob("read*.ti3"):
            m = _NEW_READ_RE.match(f.stem)
            if m:
                found.append((int(m.group(1)), f))
        found.sort(key=lambda t: t[0])
        return [f for _, f in found]

    def next_read_index(self) -> int:
        reads = self.reads()
        if not reads:
            return 1
        nums = [int(_NEW_READ_RE.match(f.stem).group(1)) for f in reads]
        return max(nums) + 1

    def next_read_path(self) -> Path:
        return self.reads_dir / f"read{self.next_read_index()}.ti3"

    def clear_reads(self) -> None:
        """Clear the averaging inputs — by ARCHIVING them, never destroying.

        `reads/readN.ti3` are measurements somebody stood at an instrument to
        make. This called `shutil.rmtree` on the whole folder with no archive
        and nothing in the Trash, and it is reachable from a button: "Measure
        again to average" (`ui/tabs/tab_measure.py`). The standing rule is that
        user work is archived, never deleted, and a report predicted this caller
        before anyone checked that it already existed.
        """
        if not self.reads_dir.exists():
            return
        keep = [p for p in self.reads_dir.rglob("*") if p.is_file()]
        if keep:
            from workflow.chart_import import _archive_project_contents
            try:
                dest = _archive_project_contents(self.reads_dir)
                log.info("cleared %d read(s); they are kept at %s",
                         len(keep), dest)
                return
            except OSError as exc:
                # NEVER fall back to destroying them — that is the behaviour
                # this exists to remove. Leave them and say why.
                log.error("the previous reads could not be archived (%s); they "
                          "are left in place at %s", exc, self.reads_dir)
                return
        shutil.rmtree(self.reads_dir)

    def promote_measurement_to_read(self) -> Path:
        """Move ``chart.ti3`` to the next ``reads/readN.ti3`` slot.

        Used when the user clicks "Measure again to average" — the just-finished
        measurement becomes the first (or next) input to averaging.
        Returns the new path.
        """
        if not self.measurement_ti3.exists():
            raise FileNotFoundError(
                f"Nothing to promote: {self.measurement_ti3} does not exist"
            )
        self.reads_dir.mkdir(parents=True, exist_ok=True)
        dst = self.next_read_path()
        shutil.move(str(self.measurement_ti3), str(dst))
        log.info("Promoted measurement to %s", dst.name)
        return dst

    # ---- the other measurement conditions (Preferences > Beta, 2026-11-15)
    # "X-Rite i1Pro 3 and i1Pro 2: keep M0, M1 and M2 from every scan": the chart-reading
    # engine writes the two conditions -F did not choose into conditions/,
    # NAMED BY the hash of the main measurement's readings, so they follow
    # those readings wherever they go (workflow/i1pro3_conditions.py).
    @property
    def condition_dir(self) -> Path:
        from workflow.i1pro3_conditions import CONDITION_DIRNAME
        return self.dir / CONDITION_DIRNAME

    def condition_ti3(self, cond: str, measurement: "Path | None" = None
                      ) -> "Path | None":
        """The file of *measurement*'s readings (default: this run's) under
        condition *cond* ("M0"/"M1"/"M2"): ``conditions/<hash>-<cond>.ti3``,
        or None when the measurement has no readings to name it by. Whether
        it exists, and is in step, is for the caller to ask."""
        from workflow.i1pro3_conditions import data_block_hash
        m = Path(measurement) if measurement else self.measurement_ti3
        key = data_block_hash(m)
        if key is None:
            return None
        return (self.condition_dir_of(m)
                / f"{key}-{str(cond).upper()}.ti3")

    @staticmethod
    def dual_pass_record(measurement: Path) -> Path:
        """The i1Pro 2 dual scan's per-strip pass record of *measurement*
        (``workflow/dual_scan/record.py``): ``dual_scan/<stem>.passes.json``
        beside the measurement's ``conditions/`` folder. Kept in the run,
        never in a shared file; it holds no serial number."""
        m = Path(measurement)
        return (Run.condition_dir_of(m).parent / "dual_scan"
                / f"{m.stem}.passes.json")

    @property
    def verification_condition_dir(self) -> Path:
        """``verifications/conditions/``: ONE folder for the condition files
        of every verification of this run (Basti, 2026-11-15: verifications
        keep all three too). Named by the hash of the readings, so a dated
        folder's move, Replace or restore needs no code of its own."""
        from workflow.i1pro3_conditions import CONDITION_DIRNAME
        return self.verifications_dir / CONDITION_DIRNAME

    @staticmethod
    def condition_dir_of(measurement: Path) -> Path:
        """The ``conditions/`` folder a measurement file's pair lives in: the
        run's own for the run's measurement and for a copy of it in
        ``reads/`` or ``old/<when>/``; the run's ``verifications/conditions/``
        for a verification wherever it sits under ``verifications/``; the
        file's own folder's otherwise (a loose measurement)."""
        from workflow.i1pro3_conditions import CONDITION_DIRNAME
        d = Path(measurement).parent
        for anc in (d, *list(d.parents)[:3]):
            if anc.name == VERIFICATIONS_DIRNAME:
                return anc / CONDITION_DIRNAME
        if d.name == "reads":
            return d.parent / CONDITION_DIRNAME
        if d.parent.name == "old":
            return d.parent.parent / CONDITION_DIRNAME
        if d.name == "old":
            return d.parent / CONDITION_DIRNAME
        return d / CONDITION_DIRNAME

    # ---- the engine's partial-measurement backup
    @property
    def partial_ti3(self) -> Path:
        """The engine's partial measurement, copied aside before stock chartread
        resumes from it (#134). Named here rather than rebuilt from a string at
        each site, so it can never be forgotten by one of them — which is how it
        came to be left behind when a re-generation archived the .ti3 it belongs
        to (Knut, #130 2026-07-30)."""
        return self.artefact(".ti3.engine-partial")

    def recoverable_partial_ti3(self) -> "Path | None":
        """The partial measurement when it is the ONLY record of those readings —
        i.e. the backup is there and the measurement it was taken from is not.

        Real ink on real paper that nothing in the app would otherwise offer
        back: Knut loaded a run holding just such a file and the Measure tab
        showed no resume, no overlay and no warning (#130, 2026-07-30)."""
        p = self.partial_ti3
        return p if p.is_file() and not self.measurement_ti3.exists() else None

    # ---- pre-conditioning (set when this run was created from a parent)
    @property
    def preconditioning_ti3(self) -> Path:    return self.dir / "preconditioning.ti3"
    @property
    def preconditioning_icc(self) -> Path:    return self.dir / "preconditioning.icc"

    def has_preconditioning(self) -> bool:
        return self.preconditioning_ti3.exists() and self.preconditioning_icc.exists()

    # ---- build-time merge output (only when chromiq_refinement is on)
    # merged.ti3 = average -m of chart.ti3 + preconditioning.ti3, fed to
    # colprof to build merged.icc. The clean chart.ti3 stays untouched for
    # Check/Refine (Architecture D).
    @property
    def merged_ti3(self) -> Path:             return self.dir / "merged.ti3"
    @property
    def merged_icc(self) -> Path:
        return profile_file(self.dir / "merged.icc", self.dir / "merged.icm")

    # ---- profile output
    # colprof reading <stem>.ti3 writes <stem>.icc (stem-coupled) on macOS and
    # Linux, and <stem>.icm on Windows. When a merge ran, the deliverable is
    # merged.icc / merged.icm instead — see built_profile_icc().
    @property
    def profile_icc(self) -> Path:
        icc, icm = self.artefact(".icc"), self.artefact(".icm")
        # in a project called "Greyscale" the black and white profile has
        # this name; it is never the run's profile
        return icm if is_greyscale_icc(icc) else profile_file(icc, icm)

    def built_profile_icc(self) -> Path:
        """The profile a user should treat as the run's output.

        ``merged.icc`` when a pre-conditioning merge produced one, else the
        plain ``chart.icc`` (either one spelled ``.icm`` when that is what
        colprof wrote, see :func:`profile_file`).

        THE ONE THE LAST BUILD WROTE (fault F2 of the 2026-12-09 refinement
        test). A build that did not merge writes ``chart.icc`` and leaves an
        earlier ``merged.icc`` where it was, so "merged when it exists" handed
        Print, verification and Check & Refine a stale profile. When both
        exist, the run's build record (`record_profile_build`, ``profile``)
        decides; without a record the old answer stands. A run with no
        ``merged.icc`` (every run built with ChromIQ-style refinement off) is
        answered exactly as before, without reading ``meta.json``.
        """
        merged = self.merged_icc
        if not merged.exists():
            return self.profile_icc
        plain = self.profile_icc
        if plain.exists():
            try:
                built = (self.load_meta().profile_build or {}).get("profile")
            except Exception:      # noqa: BLE001 - then the old answer
                built = None
            if built and built == plain.name:
                return plain
        return merged

    def has_build_record(self) -> bool:
        """True when ``meta.json`` records which profile the last build
        wrote (`record_profile_build`, ``profile``)."""
        try:
            return bool((self.load_meta().profile_build or {}).get("profile"))
        except Exception:      # noqa: BLE001
            return False

    def preconditioning_seed_files(self) -> "tuple[Path, Path]":
        """``(profile, measurement)`` a refined run is seeded with from this
        run: the profile the run's last build wrote (`built_profile_icc`,
        merged or not) when the run records it, else ``chart.icc`` as before
        (review S1: a run without a build record is seeded exactly as 4.3.98
        seeded it). Raises FileNotFoundError naming what is missing, before
        anything is created anywhere.

        A CHAIN KEEPS ALL ITS PATCHES (Basti, 2026-12-10, review S4): when the
        profile is ``merged.icc``, the measurement is ``merged.ti3``, every
        patch that profile was built from (the run's own and its
        pre-conditioning ones), so run1 -> run2 -> run3 merges all three. It
        must be the very file the profile was built from
        (`merged_ti3_matches_profile`); missing or stale is refused
        (MergedMeasurementMissing) rather than seeding fewer patches."""
        icc = (self.built_profile_icc() if self.has_build_record()
               else self.profile_icc)
        if not icc.exists():
            raise FileNotFoundError(f"Parent run {self.id} has no profile.icc")
        if not self.measurement_ti3.exists():
            raise FileNotFoundError(
                f"Parent run {self.id} has no measurement.ti3")
        if icc == self.merged_icc:
            if not self.merged_ti3.exists() \
                    or not merged_ti3_matches_profile(self.merged_ti3, icc):
                raise MergedMeasurementMissing(
                    f"Parent run {self.id}: merged.ti3 is missing or is not "
                    f"the file merged.icc was built from")
            return icc, self.merged_ti3
        return icc, self.measurement_ti3

    # ---- applycal output (calibration baked into a built profile)
    @property
    def calibrated_icc(self) -> Path:         return self.dir / "calibrated.icc"

    # ---- the stock colprof profile kept beside a new-engine profile
    @property
    def colprof_comparison_icc(self) -> Path:
        """The profile ArgyllCMS colprof builds from the same measurement and
        settings, kept beside a profile the new profile engine built
        (Preferences > Beta), so a tester can compare the two or go back.

        Role-named, like ``merged.icc`` and ``calibrated.icc``: it never
        answers for the run. ``profile_icc`` / ``built_profile_icc`` do not
        return it, a run holding only this file has no profile
        (:func:`peek_project`), and nothing installs it by itself. It is
        replaced, archived and duplicated together with the profile it
        belongs to."""
        return self.dir / COLPROF_COMPARISON_NAME

    # ---- the printer's black and white mode (Beta)
    @property
    def greyscale_files(self) -> "list[Path]":
        """The black and white profile, its record and the one for picture
        programs, there or not. Never an answer to "the run's profile": they
        are no colour profiles (`workflow.bw_mode.profile`)."""
        return [self.dir / GREYSCALE_ICC, self.dir / GREYSCALE_RECORD,
                self.greyscale_print_icc]

    @property
    def has_greyscale(self) -> bool:
        """A black and white profile was built in this run."""
        return is_greyscale_icc(self.dir / GREYSCALE_ICC)

    @property
    def greyscale_print_icc(self) -> Path:
        """What "Install Profile" installs for a black and white chart."""
        return self.dir / GREYSCALE_PRINT_ICC

    def record_profile_build(self, info: dict) -> None:
        """Store how this run's profile was last built in ``meta.json``
        (``RunMeta.profile_build``): which builder, and for the new profile
        engine its settings and the switches that were on and that reported
        acting, so a profile somebody reports can be built again exactly.
        Never raises: a build that succeeded must not fail on its record."""
        try:
            meta = self.load_meta()
            meta.profile_build = dict(info)
            self.save_meta(meta)
        except Exception:      # noqa: BLE001
            log.warning("could not record the profile build in %s",
                        self.meta_path, exc_info=True)

    # ---- v2 sub-folders (#127)
    # reports/ — quality checks, refine lists, measurement reports.
    # exports/ — the chart's hand-off files for other programs.
    # cache/   — tool intermediates; always safe to delete.
    @property
    def reports_dir(self) -> Path:            return self.dir / REPORTS_DIRNAME
    @property
    def exports_dir(self) -> Path:            return self.dir / EXPORTS_DIRNAME
    @property
    def cache_dir(self) -> Path:              return self.dir / CACHE_DIRNAME
    # cache/scanner-window/ — the .cht/.cie the scanner window reads a scan
    # against, built there when a chart is picked (#221): the window no longer
    # writes the run's own <stem>.cht/.cie, which belong to Tools > Create
    # scanner or camera target and the run's "save scanner files" option.
    @property
    def scanner_window_dir(self) -> Path:
        return self.cache_dir / SCANNER_WINDOW_DIRNAME
    # cache/raw-photos/ — the linear TIFF read from a raw photo for the
    # scanner window (DCP Beta, #223), up to 270 MB each: written here, not
    # into the user's photo folder or memory card, and removed when the
    # window closes (the .ti3 it was read into holds everything a build uses).
    @property
    def raw_photos_dir(self) -> Path:
        return self.cache_dir / RAW_PHOTOS_DIRNAME
    # fd9-sessions/ — the Konica Minolta FD-9's session evidence (Beta, PR
    # #213): one folder per Start, kept while it filed data or can resume,
    # pruned otherwise (`workflow.fd9.sessions`, docs/dev_folder_layout.md).
    @property
    def fd9_sessions_dir(self) -> Path:       return self.dir / FD9_SESSIONS_DIRNAME

    def ensure_reports_dir(self) -> Path:     return ensure_subdir(self.reports_dir)
    def ensure_exports_dir(self) -> Path:     return ensure_subdir(self.exports_dir)
    def ensure_cache_dir(self) -> Path:       return ensure_subdir(self.cache_dir)

    # The ruler check (Preferences > Beta, 2026-11-14): one diagnostics file
    # per measurement session in reports/ (not cache/: it is evidence a
    # tester sends, and cache/ is "always safe to delete").
    RULER_DIAGNOSTICS_GLOB = "ruler_diagnostics_*.json"

    def ruler_diagnostics_path(self, stamp: str) -> Path:
        """``reports/ruler_diagnostics_<stamp>.json`` (stamp YYYYMMDD-HHMMSS)."""
        return self.reports_dir / f"ruler_diagnostics_{stamp}.json"

    def strip_diagnostics_path(self, stamp: str) -> Path:
        """``reports/strip_diagnostics_<stamp>.json``: the light along the strips
        that were refused (4.3.148, `workflow.strip_light`)."""
        return self.reports_dir / f"strip_diagnostics_{stamp}.json"

    def ruler_diagnostics_files(self) -> "list[Path]":
        """This run's ruler diagnostics files, oldest first."""
        try:
            return sorted(self.reports_dir.glob(self.RULER_DIAGNOSTICS_GLOB))
        except OSError:
            return []

    @property
    def i1profiler_turned(self) -> I1ProfilerTurnedFiles:
        """The run chart's beta "turned" i1Profiler export, in ``exports/``."""
        return I1ProfilerTurnedFiles(self.exports_dir, self.stem)

    # ---- verification runs (#130)
    # runs/runN/verifications/ holds ONE shared verify chart (a smaller chart
    # printed through this run's profile) at its root, plus one dated sub-folder
    # per verification measurement. Profiling reports and verification reports
    # therefore live in physically separate folders and never mix.
    @property
    def verifications_dir(self) -> Path:      return self.dir / VERIFICATIONS_DIRNAME
    @property
    def verify_stem(self) -> str:             return f"{self.stem}-verify"

    def _verify_artefact(self, ext: str) -> Path:
        """``verifications/<verify stem><ext>``, spelled as the volume has it —
        the same rule as :meth:`artefact`, for the other folder and stem."""
        return resolve_existing(
            self.verifications_dir / f"{self.verify_stem}{ext}")

    @property
    def verify_chart_ti1(self) -> Path:       return self._verify_artefact(".ti1")
    @property
    def verify_chart_ti2(self) -> Path:       return self._verify_artefact(".ti2")
    @property
    def verify_chart_cht(self) -> Path:       return self._verify_artefact(".cht")
    @property
    def verify_chart_ps(self) -> Path:        return self._verify_artefact(".ps")
    @property
    def verify_chart_channels_json(self) -> Path:
        return self._verify_artefact(".channels.json")

    def verify_chart_tiffs(self) -> list[Path]:
        return stem_files(self.verifications_dir, self.verify_stem, "*.tif")

    def has_verify_chart(self) -> bool:       return self.verify_chart_ti2.exists()

    def chart_companions(self) -> "list[Path]":
        """The profiling chart's companion files that exist at the run root
        (:data:`CHART_COMPANION_SUFFIXES`), page images apart."""
        return chart_companions(self.dir, self.stem)

    def verify_chart_companions(self) -> "list[Path]":
        """The verification chart's companion files that exist at the
        ``verifications/`` root (:data:`CHART_COMPANION_SUFFIXES`), page
        images apart."""
        return chart_companions(self.verifications_dir, self.verify_stem)

    def verifications(self) -> "list[Verification]":
        """Dated verification runs, oldest-first (folder id = timestamp)."""
        vdir = self.verifications_dir
        if not vdir.exists():
            return []
        ids = sorted(d.name for d in vdir.iterdir()
                     if d.is_dir() and _VERIFY_ID_RE.match(d.name))
        return [Verification(self, vid) for vid in ids]

    def verification(self, vid: str) -> "Verification":
        return Verification(self, vid)

    def new_verification(self, when: "datetime | None" = None) -> "Verification":
        """A fresh dated verification folder (not yet created on disk)."""
        when = when or datetime.now()
        base = when.strftime("%Y-%m-%d_%H%M%S")
        v = Verification(self, base)
        n = 1
        while v.dir.exists():          # same-second collision → suffix
            v = Verification(self, f"{base}_{n}")
            n += 1
        return v

    #: Chart-file extensions moved when a generated chart becomes a verify chart.
    #: `.print.json` travels with the chart here for the same reason it does in
    #: DUPLICATE_GROUPS: it describes how THIS chart was printed, so a chart
    #: that moves and a record that stays behind is a record filed against
    #: whatever chart lands on that stem next.
    _CHART_EXTS = (".ti1", ".ti2", ".cht", ".ps", ".channels.json",
                   ".strips.json", ".cie", ".pdf", ".print.json", ".fd9.json",
                   ".i1io.json", ".isis.json", ".barbieri.json")

    def adopt_run_chart_as_verify(self) -> "Path | None":
        """Move a just-generated chart from the run root into ``verifications/``
        as this run's shared verify chart, renaming ``<stem>.*`` → ``<stem>-
        verify.*`` (#130). Only the chart files + page TIFFs move — never the
        measurement (``.ti3``) or profile (``.icc``). Returns the moved verify
        ``.ti2``, or None when there's no chart at the run root to adopt.

        Guarded by construction: nothing calls this unless the user chose Run
        type = Verification, so the normal profiling flow is untouched."""
        if not self.chart_ti2.exists():
            return None
        self.verifications_dir.mkdir(parents=True, exist_ok=True)
        # Clear any previous verification chart first. Regenerating a smaller
        # verify chart (fewer pages) would otherwise leave the old higher-numbered
        # page TIFFs behind, and verify_chart_tiffs() globs the folder — so the
        # preview kept showing a phantom extra page (Knut #130 beta-2 test #2).
        self._clear_verify_chart_files()
        old, new = self.stem, self.verify_stem
        moved_ti2: "Path | None" = None
        for ext in self._CHART_EXTS:
            # `_artefact`, not an f-string: the guard above now passes for a
            # chart whose files came off an HFS+ volume, and a raw composed
            # path would find none of them — so the chart would be cleared for
            # a move that then moved nothing. The DESTINATION stays composed;
            # it is a name being written, and composed is ChromIQ's spelling.
            src = self.artefact(ext)
            if src.exists():
                dst = self.verifications_dir / f"{new}{ext}"
                shutil.move(str(src), str(dst))
                if ext == ".ti2":
                    moved_ti2 = dst
        # NFC on both sides of the rename as well as the match: a page whose
        # name came off an HFS+ volume is spelled differently from `old`, so
        # `str.replace` would find nothing and move the page to verifications/
        # still carrying the PROFILING stem — a verify chart with a page the
        # verify glob cannot see.
        #
        # BOTH TAILS IN ONE LOOP, AND BOTH THROUGH `stem_files`. A single-page
        # chart's TIFF has no "_NN" — it is just "<stem>.tif" — and that case
        # used to be a second block built from a raw f-string. Once the guard at
        # the top of this method learned to resolve, that block was reached for
        # the first time on a restored project and could not see the file: the
        # chart moved into verifications/ and its only page stayed ORPHANED in
        # the run root, leaving exactly the "pages but no .ti2" contradiction
        # this change removes everywhere else, and a verify chart that never
        # previews (Knut #130: "Run type = Verification shows no preview").
        # Measured, review round 2, defect 1.
        for tif in self.stem_files(old, "_*.tif", ".tif", ".TIF"):
            dst = self.verifications_dir / nfc(tif.name).replace(nfc(old),
                                                                nfc(new), 1)
            shutil.move(str(tif), str(dst))
        # The chart's hand-off sidecars (exports/) belong with the verify chart.
        exp = self.exports_dir
        if exp.exists():
            vexp = self.verifications_dir / EXPORTS_DIRNAME
            vexp.mkdir(parents=True, exist_ok=True)
            for f in list(exp.iterdir()):
                if f.is_file() and nfc(f.name).startswith(nfc(old)):
                    shutil.move(str(f), str(
                        vexp / nfc(f.name).replace(nfc(old), nfc(new), 1)))
        return moved_ti2

    def verify_chart_files(self) -> "list[Path]":
        """The files of the verification chart that is here now, with its
        exports: what a new one moves to ``verifications/old/``."""
        return [p for d in (self.verifications_dir,
                            self.verifications_dir / EXPORTS_DIRNAME)
                if d.is_dir()
                for p in stem_files(d, self.verify_stem, "*") if p.is_file()]

    def _clear_verify_chart_files(self) -> None:
        """**Archive** the shared verification CHART files at the
        ``verifications/`` root (``<verify_stem>.*`` + ``<verify_stem>_NN.tif``
        + the exports sidecars) into ``verifications/old/<date>/`` — never
        delete them. Found on hardware (Sebastian, 2026-08-10): a regenerate
        deleted the gamut chart and its colorimetric reference outright while
        the replace window promised "moved to the 'old' folder … nothing is
        deleted"; only the measured date's snapshot preserved the chart. The
        dated ``verifications/<date>/`` measurement folders are named by
        timestamp, not by the verify stem, so they are never matched — the
        verification HISTORY is untouched, only the reusable chart is
        replaced (#130)."""
        vdir = self.verifications_dir
        if not vdir.exists():
            return
        targets = self.verify_chart_files()
        # …AND THE i1iO TABLE'S SESSION FOLDERS OF THAT CHART (round A): their
        # readings belong to the chart being replaced, as for a run's chart.
        # Also when the chart's files were archived first (review 12, M-2: a
        # Replace through the chart import or Create Chart moves them before
        # this runs): sessions with no chart beside them belong to no chart.
        targets += self.verification_chart().i1io_table_sessions_for_a_new_chart()
        try:
            self.archive_to_old(targets, into=self.verifications_old_dir)
        except OSError as exc:
            # Archiving must never abort the adopt — but deleting is not an
            # acceptable fallback either, so leave what could not move.
            log.warning("Could not archive the displaced verify chart: %s", exc)

    # ---- overwrite safety: "start fresh" archive (#130)
    @property
    def old_dir(self) -> Path:                return self.dir / "old"
    @property
    def chart_snapshot_dir(self) -> Path:
        """``runs/runN/chart/`` — a copy of the chart this run was measured
        with (#130). Taken when a measurement starts, and what
        **Restore Used Chart** puts back for a profiling run."""
        return self.dir / CHART_SNAPSHOT_DIRNAME

    @property
    def verifications_old_dir(self) -> Path:
        """``runs/runN/verifications/old/`` — where a **verification** Replace
        archives what it displaces (#130, Knut). A verification only ever acts
        on the files inside ``verifications/``, so its history stays inside that
        folder rather than landing in the run's own ``old/``."""
        return self.verifications_dir / "old"

    def archive_to_old(self, paths: "list[Path]",
                       when: "datetime | None" = None,
                       *, into: "Path | None" = None,
                       moved: "dict[Path, Path] | None" = None
                       ) -> "Path | None":
        """Move existing *paths* (files or folders) into a timestamped
        ``runs/runN/old/<date>/`` folder before an overwrite, so "start fresh"
        never silently destroys the previous measurement / profile / reports
        (#130, Knut). Missing paths are skipped; name clashes get a numeric
        suffix. Returns the archive folder, or None when nothing existed.

        *into* overrides the base folder — used by a verification Replace, which
        archives into ``verifications/old/`` instead (see
        :attr:`verifications_old_dir`).

        *moved*, when given, is filled with ``{source: archived path}`` as each
        move succeeds, so a caller that must undo the archive can find every
        file under the name it really got, even when this raises part way or a
        clash renamed it (two archives in the same second share a folder)."""
        existing = [p for p in paths if p.exists()]
        if not existing:
            return None
        when = when or datetime.now()
        dest = (into or self.old_dir) / when.strftime("%Y-%m-%d_%H%M%S")
        dest.mkdir(parents=True, exist_ok=True)
        for p in existing:
            if not p.exists():
                continue        # listed twice, and moved under its other
                                # spelling (a project called "Greyscale")
            target = dest / p.name
            n = 1
            while target.exists():
                target = dest / f"{p.stem}_{n}{p.suffix}"
                n += 1
            shutil.move(str(p), str(target))
            if moved is not None:
                moved[p] = target
            log.info("archived %s -> old/%s/", p.name, dest.name)
        return dest

    # ---- meta
    @property
    def meta_path(self) -> Path:              return self.dir / "meta.json"

    def load_meta(self) -> RunMeta:
        """``runs/runN/meta.json``, or a fresh one when it cannot be read.

        A truncated or half-written file used to raise here, while the very
        same corruption in ``cal/meta.json`` was survived — ``Calibration``
        has treated "unreadable" as "absent" all along. The inconsistency was
        not academic: every caller of this is wrapped in a broad ``except``, so
        the run simply stopped storing anything, silently and for good.

        Knut's D2 case (*"some cases can occur if user deletes a file"*).
        Atomic writes make ChromIQ unlikely to produce one, but a crashed
        editor, a full disk or a sync client still can.
        """
        if not self.meta_path.exists():
            return RunMeta.fresh(self._run_id)
        try:
            raw = json.loads(self.meta_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            log.warning("%s is unreadable — treating it as a fresh run",
                        self.meta_path)
            return RunMeta.fresh(self._run_id)
        return RunMeta.from_dict(raw)

    def save_meta(self, meta: RunMeta) -> None:
        write_json_atomically(self.meta_path, meta_to_json(meta))

    # ---- lifecycle
    def ensure_dir(self) -> Path:
        self.dir.mkdir(parents=True, exist_ok=True)
        return self.dir

    #: The module-level names, kept as attributes because callers and tests use
    #: them through the class. ONE prefix and ONE marker for a run and for the
    #: calibration alike — see :func:`settle_chart_stash`.
    CHART_STASH_PREFIX = CHART_STASH_PREFIX
    STASH_SUPERSEDED = STASH_SUPERSEDED

    def chart_stash_dirs(self) -> list[Path]:
        """Every chart stash left in this run, oldest first."""
        return chart_stash_dirs(self.dir)

    def chart_artefact_names(self) -> list:
        """Every chart file name this run can hold, page images aside.

        Shared so the wipe and the restore agree about what a chart IS. They
        did not: a build stopped after the page count had been raised left
        `_02.tif` and `_03.tif` behind, because putting a chart back only walks
        the STASH, and a page the old chart never had is not in it. The run then
        showed three pages for a one-page `.ti2`.

        `.print.json` is on this list because it is the record of how THIS
        chart was printed - the colour handling, the intent, the queue. Left
        behind by a regenerate it becomes the old chart's record sitting beside
        the new chart, and the measurement report reads it
        (`workflow/measurement_report.py`, via `read_print_record`) and states
        a provenance for a sheet that was never printed that way. Same class of
        fault as a print record written for a job that was refused. The comment
        at `Calibration.chart_files` has named this list and this omission by
        name since the sidecar was added; the list is what needed changing.
        """
        s = self.stem
        return [f"{s}.ti1", f"{s}.ti2", f"{s}.cht", f"{s}.cie", f"{s}.ps",
                f"{s}.pdf", f"{s}.channels.json", f"{s}.strips.json",
                f"{s}.print.json", f"{s}.fd9.json", f"{s}.i1io.json",
                f"{s}.isis.json", f"{s}.barbieri.json"]

    def chart_files_a_build_moves(self) -> "list[Path]":
        """The chart at the run's root, with its pages and exports: what
        :meth:`reset_chart_artefacts` sets aside before a build."""
        return [*(resolve_existing(self.dir / n)
                  for n in self.chart_artefact_names()),
                *self.chart_tiffs(),
                *([self.exports_dir] if self.exports_dir.is_dir()
                  and any(self.exports_dir.iterdir()) else [])]

    def settle_chart_stash(self, stash: "Path | None", *, built: bool
                           ) -> "KeptFiles | None":
        """Finish what :meth:`reset_chart_artefacts` started.

        The whole of it lives in :func:`settle_chart_stash`, which the
        calibration slot uses too. All this adds is the run's own answer to the
        one question that differs: what a build which produced no chart may have
        left behind in the folder. For a run that is every name a chart can have
        plus every page image, because putting a chart back used to walk only
        the STASH — so a build stopped after the page count had been raised left
        `_02.tif` and `_03.tif` behind, and the run showed three pages for a
        one-page `.ti2`.
        """
        def _leftovers():
            # `resolve_existing`, for the same reason as the drop loop in
            # `reset_chart_artefacts`: a leftover spelled the other way is a
            # leftover, and this is the sweep that is supposed to catch it.
            return ([resolve_existing(self.dir / n)
                     for n in self.chart_artefact_names()]
                    + list(self.chart_tiffs()))
        return settle_chart_stash(self.dir, stash, built=built,
                                  leftovers=_leftovers)

    def _table_sessions_for_a_new_chart(self) -> "list[Path]":
        """See `I1ioTablePlace.i1io_table_sessions_for_a_new_chart`."""
        return self.i1io_table_sessions_for_a_new_chart()

    def _finished_results(self) -> "list[Path]":
        """The measurement and every profile, there or not."""
        return [self.artefact(".ti3"), self.partial_ti3,
                self.artefact(".icc"),
                self.artefact(".icm"), self.dir / "merged.ti3",
                self.dir / "merged.icc", self.dir / "merged.icm",
                self.dir / "calibrated.icc",
                self.colprof_comparison_icc, *self.greyscale_files]

    def files_a_new_chart_moves(self, *, keep_results: bool = False
                                ) -> "list[Path]":
        """What :meth:`reset_chart_artefacts` takes away that an option can
        name: the pages, and the measurement and profiles unless kept."""
        return self.chart_tiffs() + (
            [] if keep_results else self._finished_results())

    def reset_chart_artefacts(self, *, keep_results: bool = False,
                              stash: bool = False) -> "Path | None":
        """Wipe chart files + reads + measurement + merged + profile.

        ``keep_results`` redraws the pages of the chart that is already there
        without touching the measurement or the profile — the case of **Restore
        Used Chart**, which puts back the very chart a result was measured with
        (Knut, #130 2026-07-27). Everything else still goes: the page images and
        sidecars are about to be rebuilt from the same recipe.

        Preserves ``preconditioning.*`` and ``meta.json`` so the run's identity
        and pre-conditioning seed survive a chart re-generation, and
        ``reports/`` — past quality checks document history. ``reads/`` is
        archived beside the measurement it belongs to; ``exports/`` and
        ``cache/`` are derived from the chart and go with it.

        ``stash`` MOVES THE CHART ASIDE INSTEAD OF DELETING IT, and returns the
        folder it moved it to; the caller then calls :meth:`settle_chart_stash`
        with whether a new chart was really written. This method runs BEFORE
        targen, and the chart it clears is only "regenerated" if the build
        finishes — so a build that failed, was stopped, or was interrupted by
        the app closing used to leave the run with no chart at all. The `.ti2`
        went with it, which is the file a printed sheet is read against, and the
        layout seed lives only in that `.ti2` — so pages already on the desk
        became waste paper, and rebuilding from the same settings produced a
        chart that no longer matched them. Measured on screen, 2026-08-28: seven
        files gone from an unmeasured run, none archived, no window shown.

        NOT archived to ``old/``, though that would also have worked: Knut ruled
        the other way for the calibration chart at beta.148 — only measurements
        belong in ``old/``, or it stops being readable — and a run with nothing
        to lose must not spawn an ``old/`` folder at all. A stash costs neither.
        """
        # The measurement and the profiles are moved after the chart; a locked
        # one must be refused before that.
        if stash and not keep_results:
            refuse_a_locked_file([*self._finished_results(), self.reads_dir,
                                  self.i1io_pages_dir])
        # exports/ goes with the chart it describes, and comes back with it:
        # the order file of the turned i1Profiler export (review 4.3.17 r2,
        # SF-1) is not rebuilt with the option off. Before anything else
        # moves: when a file cannot be set aside this raises, and the run is
        # as it was.
        stash_dir = stash_chart(
            self.dir, self.chart_files_a_build_moves()) if stash else None
        s = self.stem
        # #130 (Knut, critical): a chart re-generation must NEVER delete the
        # run's finished MEASUREMENT / PROFILE — they can't be regenerated. If
        # this run already has results, archive them (and the reports that
        # document them) to old/<timestamp>/ first. Chart files (below) are
        # regenerated, so they may be dropped. Only archives when results exist,
        # so iterating on a not-yet-measured chart doesn't spawn old/ folders.
        # THROUGH `artefact`, not an f-string. `partial_ti3` beside these
        # already resolved, so a restored project archived the engine partial
        # and left the measurement it belongs to unarchived — and then the drop
        # loop below could not see it either, so the next build wrote a second
        # `.ti3` beside it. Same shape as review round 2's two defects.
        results = [] if keep_results else self._finished_results()
        # reads/ IS ARCHIVED, NOT DELETED. `clear_reads()` used to `rmtree` it
        # at the end of this method — while §4 W4 of the model says, in as many
        # words, *"Everything is kept in old/ and nothing is deleted"*, and this
        # method's own comment repeated it. Measured on a finished run: 26 files
        # in, 5 archived, 6 left alone and 15 destroyed, among them
        # `reads/read1..3.ti3` — the individual instrument readings someone took
        # by hand, which cannot be regenerated from anything on disk, while the
        # averaged .ti3 built FROM them was carefully archived.
        #
        # An EMPTY reads/ folder is not work, though, and archiving it would
        # break the rule one line above: a run with nothing to lose spawns no
        # old/ folder.
        archive = [p for p in results if p.exists()]
        if not keep_results and any(self.reads_dir.glob("*")):
            archive.append(self.reads_dir)
        # …AND SO ARE THE PAGES OF AN i1iO CHART OF SEVERAL PAGES imported so
        # far (the i1iO Beta): readings of real sheets, which belong to the
        # chart being replaced. The folder exists only for such a chart.
        if not keep_results and any(self.i1io_pages_dir.glob("*")):
            archive.append(self.i1io_pages_dir)
        # …AND THE i1iO TABLE'S SESSION FOLDERS (Beta; fix round 10). Their
        # readings belong to the chart being replaced: left here, the next
        # START would offer an interrupted session of the OLD layout for
        # completion, and it would be filed by location onto the new one
        # (#211's harm). A folder whose "switch the table off" marker nobody
        # has answered yet stays, so the next START still asks, but it is
        # marked discarded, so it is never completed into the new chart. The
        # folder exists only while the Beta was on.
        if not keep_results:
            archive += self._table_sessions_for_a_new_chart()
        if archive:
            try:
                self.archive_to_old(archive)
            except OSError:
                if stash_dir is not None:
                    put_back(stash_dir, self.dir)
                raise
        # exports/ AND cache/ ARE DERIVED, and go with the chart they describe.
        # Archiving exports/ as well looked like the same kindness and was not:
        # the sidecars are rebuilt from the chart on every build, so it broke
        # the rule that a run with no results spawns no `old/` folder — every
        # live-preview render started leaving one behind.
        # …BUT THE NEW-RUN BLOCK IS NOT DERIVED, AND IT LIVES IN cache/.
        # §4a N-4 puts the settings a user typed for a run that does not exist
        # yet in `cache/new_run.json`, and every live-preview render came
        # through here and deleted the folder, so the block was destroyed by
        # the act of watching the preview redraw. Sweep the CONTENTS of cache/
        # and leave that one file, rather than the folder.
        from workflow.per_target_settings import (
            NEW_RUN_FILENAME as _NEW_RUN_FILENAME)
        for sub in (self.exports_dir, self.cache_dir):
            if not sub.exists():
                continue
            # EQUALITY, NOT IDENTITY. `cache_dir` is a property that builds a
            # fresh Path on every call, so `is` was never true and the branch
            # below never ran: the block was still being deleted while the test
            # for it read as if it passed.
            if sub == self.cache_dir:
                for item in sub.iterdir():
                    if item.name == _NEW_RUN_FILENAME:
                        continue
                    try:
                        shutil.rmtree(item) if item.is_dir() else item.unlink()
                    except OSError as exc:
                        log.warning("Could not delete %s: %s", item, exc)
                # …and if nothing was worth keeping, the folder goes too, so a
                # run with no New-run block is left exactly as it was before:
                # `cache/` is derived and a run that has none should show none.
                try:
                    if not any(sub.iterdir()):
                        sub.rmdir()
                except OSError as exc:
                    log.warning("Could not delete %s: %s", sub, exc)
                continue
            try:
                shutil.rmtree(sub)
            except OSError as exc:
                log.warning("Could not delete %s: %s", sub, exc)
        def _drop(p: Path) -> None:
            """Delete, or set aside in the stash when the caller asked for one."""
            nonlocal stash_dir
            if stash:
                try:
                    if stash_dir is None:
                        stash_dir = stash_chart(self.dir, [p])
                    else:
                        set_aside(p, stash_dir)
                except OSError as exc:
                    log.warning("Could not set %s aside, left: %s", p, exc)
                return
            try:
                p.unlink()
            except OSError as exc:
                log.warning("Could not delete %s: %s", p, exc)

        # STEM-NAMED ONES THROUGH `artefact`, ROLE-NAMED ONES AS THEY ARE. The
        # stem side has to resolve or a regenerate leaves the restored chart in
        # the folder and writes a second one beside it under a name that looks
        # identical on screen — "two charts under one name", which is the state
        # `files_matching`'s docstring was written about.
        stem_exts = (
            ".ti1", ".ti2", ".cht", ".cie", ".ps",
            ".pdf",                      # vector-PDF export (was left stale, Basti)
            ".channels.json", ".strips.json", ".fd9.json", ".i1io.json",
            ".isis.json", ".barbieri.json",
            ".print.json",               # how the chart that is GOING was printed
        ) + ((
            ".ti3",                      # the measurement (chartread output)
            ".ti3.engine-partial",       # …and the engine partial beside it
            ".icc", ".icm",              # the profile (colprof output)
        ) if not keep_results else ())
        role_named = () if keep_results else (
            "merged.ti3", "merged.icc",  # build-time refinement merge outputs
            "merged.icm",                # …as colprof spells it on Windows
            "calibrated.icc",            # applycal output
            COLPROF_COMPARISON_NAME,     # colprof's profile beside the engine's
            GREYSCALE_ICC, GREYSCALE_RECORD,    # the black and white profile
            GREYSCALE_PRINT_ICC,                # …and the one to install
        )
        for p in ([self.artefact(ext) for ext in stem_exts]
                  + [self.dir / n for n in role_named]):
            if p.exists():
                _drop(p)
        for tiff in self.chart_tiffs():
            _drop(tiff)
        # The reads went with the measurement, into old/ — see above. Anything
        # left behind (an empty reads/ folder, or one that appeared between the
        # archive and here) is swept so the run starts clean.
        if not keep_results and self.reads_dir.exists():
            self.clear_reads()
        return stash_dir


# ---------------------------------------------------------------------------
# Verification — one dated verification run under a Run (#130)
# ---------------------------------------------------------------------------

class VerificationChart(I1ioTablePlace):
    """A run's shared verification chart (``verifications/<verify stem>.*``) as
    the place a table measurement of it is written to (round A, the i1iO
    table drive). ``measurement_ti3`` is the file beside the chart, where
    chartread writes a hand reading of it; the hand path's
    `_finalize_verification` then marks it ``-verify`` and files it in its
    dated folder, for the table exactly as for a hand reading."""

    run_type = "verification"

    def __init__(self, run: "Run", verification_id: "str | None" = None,
                 staged_from: "Path | None" = None) -> None:
        self._run = run
        #: review 12, M-3: the dated verification a START measures for (the target bar's
        #: date; None: "New verification"). A table session belongs to it: an interrupted
        #: session of one date is never completed into another date's measurement, as the
        #: hand path keeps them apart (`_drop_unused_verification_stage`).
        self.verification_id = verification_id or None
        #: review 12, S-1: the dated file a resumed verification was staged from
        self.staged_from = Path(staged_from) if staged_from is not None else None

    @property
    def i1io_table_session_key(self) -> str:
        """``verification:<date>``, or ``verification:new`` for "New verification"."""
        return f"verification:{self.verification_id or 'new'}"

    @property
    def measurement_old_dir(self) -> Path:
        """§2a, as the hand path (`_begin_session_guard`): a resumed verification works on a
        copy beside the shared chart, but the measurement it protects belongs to its date, so
        the copy is kept in ``verifications/<date>/old/``, not in the chart's ``old/``."""
        if self.staged_from is not None:
            return self.staged_from.parent / "old"
        return self.old_dir

    @property
    def run(self) -> "Run":                   return self._run
    @property
    def dir(self) -> Path:                    return self._run.verifications_dir
    @property
    def stem(self) -> str:                    return self._run.verify_stem
    @property
    def chart_ti2(self) -> Path:              return self._run.verify_chart_ti2
    @property
    def measurement_ti3(self) -> Path:        return self._run._verify_artefact(".ti3")
    @property
    def i1io_side_file(self) -> Path:         return self._run._verify_artefact(".i1io.json")
    @property
    def old_dir(self) -> Path:                return self._run.verifications_old_dir

    def _i1io_project_root(self) -> "Path | None":
        return self._run._i1io_project_root()


class Verification:
    """One dated verification measurement: ``runs/runN/verifications/<id>/``.

    Holds only the measurement (``<stem>-verify.ti3``) + its own ``reads/`` and
    ``reports/``; the (shared, smaller) verify chart lives one level up, at the
    ``verifications/`` root, owned by the :class:`Run`. A verification grades the
    run's built profile — never overwrites the profiling measurement, and never
    produces a profile itself."""

    def __init__(self, run: "Run", vid: str) -> None:
        self._run = run
        self._vid = vid

    @classmethod
    def for_dir(cls, vdir: Path) -> "Verification":
        """A project-less Verification for path ops on a known dated folder
        (``…/runs/runN/verifications/<id>``)."""
        run = Run.for_dir(vdir.parents[1])
        return cls(run, vdir.name)

    @property
    def id(self) -> str:                      return self._vid
    @property
    def run(self) -> "Run":                   return self._run
    @property
    def dir(self) -> Path:                    return self._run.verifications_dir / self._vid
    @property
    def stem(self) -> str:                    return self._run.verify_stem
    @property
    def measurement_ti3(self) -> Path:        return resolve_existing(self.dir / f"{self.stem}.ti3")
    @property
    def reads_dir(self) -> Path:              return self.dir / "reads"
    @property
    def reports_dir(self) -> Path:            return self.dir / REPORTS_DIRNAME
    @property
    def cache_dir(self) -> Path:              return self.dir / CACHE_DIRNAME

    def ensure_dir(self) -> Path:
        self.dir.mkdir(parents=True, exist_ok=True)
        return self.dir

    def exists(self) -> bool:                 return self.measurement_ti3.exists()

    def archive_reports(self, when: "datetime | None" = None) -> "Path | None":
        """**Copy** every saved report of this dated verification into
        ``reports/old/<timestamp>/`` and return that folder, or None when
        there was nothing to archive.

        #182 (D23, R4): unlocking a run's limits recalculates every dated
        report of the run, and a record that is about to be rewritten is kept
        first, never deleted. A COPY, not a move, because the live file is
        rewritten in place under its own name so the history keeps one report
        per date (CH-29/CH-30). ``list_reports`` looks only one level deep, so
        nothing under ``old/`` is ever listed as a run.
        """
        live = sorted(self.reports_dir.glob("report_*.json")) \
            if self.reports_dir.is_dir() else []
        done, _failed = archive_report_files(live, when, raise_errors=True)
        return done.get(self.reports_dir.resolve())


def archive_report_files(paths, when: "datetime | None" = None, *,
                         raise_errors: bool = False
                         ) -> "tuple[dict[Path, Path], set[Path]]":
    """**Copy** saved report files into ``<their reports dir>/old/<stamp>/``
    before something rewrites them, and say where each folder went.

    Returns ``({reports_dir: archive_folder}, {reports_dir that failed})``.
    A folder appears in neither when every one of its files already has an
    identical copy under ``old/`` (the content is kept; nothing new to keep).

    **ONE RULE FOR EVERY REWRITE (D23, "nothing is deleted").** This began as
    `Verification.archive_reports`, used by the recalculation that unlocking a
    run's limits triggers. The Measurement Report's Update rewrote the same
    files in place with no archive at all (critic round, 2026-09-22: 11 files
    rewritten, 0 copies in ``old/``), and a profiling run's own
    ``runs/runN/reports/`` had no archive helper to call. So the rule lives
    here, keyed on the files' own folder, and both callers use it.

    A COPY, not a move: the live file is rewritten in place under its own name
    so the history keeps one report per date (CH-29/CH-30). ``list_reports``
    looks only one level deep, so nothing under ``old/`` is listed as a run.
    Only content that has no copy yet is copied (review F11, N2), so a second
    press does not duplicate an identical archive.
    """
    import hashlib
    import shutil
    by_dir: "dict[Path, list[Path]]" = {}
    spelled: "dict[Path, Path]" = {}     # resolved -> the caller's own spelling
    for p in paths:
        p = Path(p)
        if p.is_file():
            key = p.parent.resolve()
            spelled.setdefault(key, p.parent)
            by_dir.setdefault(key, []).append(p)
    done: "dict[Path, Path]" = {}
    failed: "set[Path]" = set()
    stamp = (when or datetime.now()).strftime("%Y-%m-%d_%H%M%S")
    for rdir, files in by_dir.items():
        try:
            old_root = spelled[rdir] / "old"
            have: set = set()
            if old_root.is_dir():
                for c in old_root.glob("*/report_*.json"):
                    try:
                        have.add(hashlib.sha256(c.read_bytes()).hexdigest())
                    except OSError:
                        continue
            todo = [p for p in files
                    if hashlib.sha256(p.read_bytes()).hexdigest() not in have]
            if not todo:
                continue
            target = old_root / stamp
            n = 1
            while target.exists():
                n += 1
                target = old_root / f"{stamp}_{n}"
            target.mkdir(parents=True, exist_ok=True)
            for p in todo:
                shutil.copy2(p, target / p.name)
            done[rdir] = target
        except OSError:
            if raise_errors:
                raise
            failed.add(rdir)
    return done, failed


def move_report_files(paths, dest: Path) -> "tuple[list[Path], Path | None]":
    """Move saved report files into *dest*, ALL OR NOTHING (challenge C,
    beta 39, #7): ``([where each went], None)``, or ``([], folder)`` with
    the folder that stopped it and every file where it was.

    `shutil.move` out of a read-only folder cannot rename, so it COPIES and
    then fails to delete: the report was in ``old/`` and still in the list,
    twice on disk. So every source folder and the destination are asked
    first, each file then moves by `os.rename` (or copy and unlink across
    volumes), and a step that fails anyway puts back every file already
    moved and removes the folders this made.
    """
    import shutil
    srcs = [Path(p) for p in paths]
    dest = Path(dest)
    for p in srcs:
        if not os.access(p.parent, os.W_OK | os.X_OK):
            return [], p.parent
    probe = dest
    while not probe.exists() and probe.parent != probe:
        probe = probe.parent
    if not os.access(probe, os.W_OK | os.X_OK):
        return [], probe
    made: "list[Path]" = []
    up = dest
    while not up.exists() and up.parent != up:
        made.append(up)
        up = up.parent
    done: "list[tuple[Path, Path]]" = []
    try:
        dest.mkdir(parents=True, exist_ok=True)
        for p in srcs:
            target = dest / p.name
            n = 1
            while target.exists():
                target = dest / f"{p.stem}_{n}{p.suffix}"
                n += 1
            try:
                os.rename(p, target)
            except OSError as exc:
                if exc.errno != errno.EXDEV:
                    raise
                shutil.copy2(p, target)
                try:
                    p.unlink()
                except OSError:
                    target.unlink()
                    raise
            done.append((p, target))
    except OSError as exc:
        log.warning("could not move the report files into %s (%s); putting "
                    "back the %d already moved", dest, exc, len(done))
        for src, target in reversed(done):
            try:
                os.rename(target, src)
            except OSError:
                try:
                    shutil.copy2(target, src)
                    target.unlink()
                except OSError:
                    log.error("could not put %s back to %s", target, src)
        for d in made:                     # innermost first
            try:
                d.rmdir()
            except OSError:
                pass
        failed = Path(getattr(exc, "filename", "") or dest)
        return [], (failed.parent if failed.suffix == ".json" else failed)
    return [t for _s, t in done], None


# ---------------------------------------------------------------------------
# Project — the work_dir root
# ---------------------------------------------------------------------------

# Emergency fallback only — the real guide comes from ui.file_guide (one
# source for the Welcome/Help card and this file); see Project.write_readme.
_PROJECT_README_FALLBACK = """\
ChromIQ project: {name}

  runs/runN/{name}_01.tif        <- the printable chart pages
  runs/runN/{name}.ti3           <- your measurements (keep!)
  runs/runN/{name}.icc           <- your finished ICC profile
  runs/runN/reports/             <- quality checks & measurement reports
  runs/runN/exports/             <- files for other programs (i1Profiler ...)
  runs/runN/cache/               <- temporary tool files, always safe to delete
  runs/runN/reads/               <- individual readings when averaging
  cal/                           <- optional printer calibration (shared)
  exports/                       <- Tools-menu exports (project-wide)

Keep your measurements ({name}.ti3, reads/, cal/{name}-cal.ti3) — they are
real ink on real paper. Everything in cache/ is always safe to delete.
"""



#: Marker added to a file that already occupies the name a rename needs
#: (#130, Knut 2026-07-27). Underscores rather than parentheses, which some
#: tools and shells treat specially on one platform or another.
CONFLICT_MARKER = "_conflicted_at_renaming_procedure"


def same_entry(a: "Path | str", b: "Path | str") -> bool:
    """Whether *a* and *b* name ONE entry on disk (#182 beta 38, F1).

    **ON A CASE-INSENSITIVE VOLUME, "report-limits.icc" EXISTS WHEN ONLY
    "Report-Limits.icc" IS THERE.** macOS formats APFS case-insensitive by
    default, so ``dst.exists()`` on a name that differs from the file's own
    only in case (or only in its Unicode normalisation) answers True about the
    file itself. `Project.rename` took that for a stranger, moved the project's
    built profile aside as ``…_conflicted_at_renaming_procedure.icc``, and then
    failed to rename the file that was no longer there; the message said the
    project was open as it was.

    Asked of the disk (`os.path.samefile`), so it is right on every kind of
    volume; False when either side is missing or cannot be asked.
    """
    try:
        return os.path.samefile(str(a), str(b))
    except OSError:
        return False


def same_spelling(a: "Path | str", b: "Path | str") -> bool:
    """Whether *a* and *b* are spelled the same, letter for letter.

    **ON WINDOWS ``Path ==`` IGNORES CASE.** ``WindowsPath`` compares paths
    case-folded, so "Demo-Proj" and "demo-proj" are EQUAL there, while on
    macOS and Linux (``PosixPath``) they are not. A rename that asks
    ``new_root == old_root`` to mean "the user typed the same name" took a
    case-only rename for no rename at all on Windows only: the folder kept
    its old case. This compares the spelling on every platform, which is
    what ``==`` already does on POSIX, so macOS and Linux are unchanged.
    """
    return str(a) == str(b)


class ProjectRenameRefused(OSError):
    """A rename refused BEFORE anything was touched, or undone after a step
    failed (#182 beta 38, F1).

    ``reason`` is a plain sentence for the person (§M-PROPOSED,
    M-PROJECT-FOLDER-RENAME-FAILED's ``{error}``), never a bare path.
    """

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason

    def __str__(self) -> str:                        # noqa: D105
        return self.reason


class ProjectRenameHalfDone(OSError):
    """A rename that failed and could not be taken back in full.

    ``folder`` is where the project is now, ``files`` the files in it that
    kept the new name, ``why`` the failure that started it."""

    def __init__(self, folder: Path, files: "list[Path]",
                 why: BaseException) -> None:
        super().__init__(str(why))
        self.folder, self.files, self.why = Path(folder), list(files), why


#: What ChromIQ writes after the project's name in a file name, see
#: :meth:`Project.rename`.
_PROJECT_FILE_TAIL = re.compile(
    r"(-cal|-verify)?(-i1profiler(-turned(-i1Pro[23]|-how-to)?)?"
    r"|-colours|-sheets)?(_\d+)?(\.control-strip)?\.[\w.]+$"
    # an i1iO chart's printed sheets, the one name that has a second number
    r"|(-cal|-verify)?-sheet_\d+(-\d+)?\.[\w.]+$")


def project_file_tail(name: str, stem: str) -> "str | None":
    """What follows the project name *stem* in the file name *name*, when
    ChromIQ gave it that name; None for any other file."""
    name, stem = nfc(name), nfc(stem)
    if not stem or not name.startswith(stem):
        return None
    tail = name[len(stem):]
    return tail if _PROJECT_FILE_TAIL.fullmatch(tail) else None


def _rename_via_temporary(src: Path, dst: Path) -> "list[tuple[Path, Path]]":
    """Rename *src* to *dst* in two steps, through a temporary name beside it;
    the steps done, as ``[(from, to)]``, so a caller can undo them.

    A rename that changes only the CASE (or the normalisation) of a name is a
    rename onto itself on a case-insensitive volume; some file systems and
    network shares ignore it or refuse it. Through a name nothing else holds
    it is two ordinary renames on every volume (#182 beta 38, F1).
    """
    import uuid
    tmp = src.with_name(f".{src.name}.chromiq-renaming-{uuid.uuid4().hex[:8]}")
    done: "list[tuple[Path, Path]]" = []
    src.rename(tmp)
    done.append((src, tmp))
    try:
        tmp.rename(dst)
    except OSError:
        tmp.rename(src)
        raise
    done.append((tmp, dst))
    return done


def _move_aside_conflict(path: Path) -> "Path | None":
    """Move *path* out of the way so a rename can take its name.

    Returns where it went, or None when it could not be moved — in which case
    the caller leaves everything as it was rather than risk losing a file. A
    number is appended if the marked name is taken too, so renaming twice
    cannot overwrite the first file moved aside.
    """
    stem, suffix = path.stem, path.suffix
    candidate = path.with_name(f"{stem}{CONFLICT_MARKER}{suffix}")
    n = 2
    while candidate.exists():
        candidate = path.with_name(f"{stem}{CONFLICT_MARKER}_{n}{suffix}")
        n += 1
    try:
        path.rename(candidate)
    except OSError as exc:
        log.warning("Could not move the conflicting file aside: %s (%s)",
                    path, exc)
        return None
    log.warning("A file was already called %s; moved it aside to %s",
                path.name, candidate.name)
    return candidate


#: What a duplicated run inherits from its source, and what it must not.
#:
#: These two sets partition `RunMeta` EXHAUSTIVELY — `tests/
#: test_a_duplicate_carries_its_settings.py` asserts they are disjoint and
#: together name every field. That is deliberate: a deny-list alone would make a
#: newly added field carried by accident, and an allow-list alone would make it
#: dropped by accident. With a partition, adding a field to `RunMeta` fails a
#: test until somebody decides which side it belongs on.
DUPLICATE_META_FRESH: frozenset = frozenset({
    # Identity — the copy is its own run, made now.
    "run_id", "created_at",
    # The copy's own identity for the custom run order, given by `new_run`.
    "uid",
    # Set explicitly to the source; inherited, a chain of copies would all
    # point at the first run instead of at the one they came from.
    "duplicated_from",
    # Rewritten as "(copy) <source>" below, so two runs cannot read as the
    # same work.
    "description",
    # `verifications/` is deliberately NOT copied, so notes about a
    # verification sheet would describe a sheet the copy does not have.
    "verify_chart_notes",
    # Becomes the ICC's Description tag: copied verbatim, two different
    # profiles would ship under one name. Empty means "automatic", which
    # regenerates from the project name and the copy's own "(copy) …".
    "profile_description",
    # Lifecycle, and nothing in the app reads or writes it — leave it at the
    # fresh default rather than propagate a state nothing maintains.
    "status",
    # How the SOURCE run's profile was last built. The profile itself is an
    # optional part of a duplicate, and the record is only true beside the
    # very file it was written for, so it is not carried HERE but by
    # `duplicate_run` itself, and only when that file came across.
    "profile_build",
    # #182: the copy has no verifications/, so nothing has been judged with
    # its limits yet: the binding moment is fresh and the copy starts locked
    # ("duplicating a run carries the chosen set and clears the binding").
    "compliance_bound_at", "compliance_unlocked",
    # …and the COPY of the limits: the duplicate is bound afresh, to the set
    # it carries, at its own first verification (review F13).
    "compliance_thresholds",
    # The fields a NEWER ChromIQ wrote that this build cannot read. Carried
    # through a save so they are never destroyed (`split_known_fields`), and
    # deliberately NOT carried into a DUPLICATE: this build cannot tell whether
    # any of them is an identity, a binding moment or a signature, and those are
    # exactly the kinds of value already listed above as fresh. The source run
    # keeps every one of them; the copy simply starts without them, and the
    # ChromIQ that understands them fills in what it wants.
    "unknown_fields",
})

DUPLICATE_META_CARRY: frozenset = frozenset({
    # The five settings groups — the whole point. `create_chart_ui` carries
    # Guided's instrument/paper/pages, the engine toggle and the layout recipe;
    # without it "the same settings" would still build a different sheet.
    "create_chart_settings", "create_chart_ui", "measure_settings",
    "profile_settings", "print_settings",
    # Describes the copied measurement (`reads/**/*` come across).
    "averaging_enabled", "averaging_method", "averaging_read_count",
    # Describes the copied chart.
    "instrument", "paper", "chart_notes", "scanner_target_enabled",
    "chart_snapshot_stale",
    # Describes the copied profile.
    "profile_built_from", "calibration_used",
    # Describes the copied preconditioning (`preconditioning.ti3`/`.icc`).
    # `run_delete._rewrite_metas` renumbers both, so the reference stays live.
    "parent_run", "preconditioning_source_run",
    # …and whether the run's profile is built with it (ChromIQ-style
    # refinement, the Measure tab's tick): it belongs with those files.
    "merge_preconditioning",
    # TI2-editor state, which cannot be recovered from the .ti2 alone.
    "editor_layout", "editor_basename", "editor_recipe",
    # #182: the chosen limit set, its copied limits and the column choice
    # travel with the run they describe.
    "compliance_set_id", "compliance_set_label", "compliance_columns",
    # …and the kind of report the run is verified with: a duplicate made to
    # repeat a job is verified the same way or the two cannot be compared.
    "report_type",
})


class Project:
    """A working-folder project. Owns ``project.json`` and all runs."""

    MANIFEST = "project.json"
    README   = "Where are my files.txt"

    def __init__(self, root: Path, manifest: ProjectManifest) -> None:
        self._root = root
        self._manifest = manifest
        #: True when project.json carries a schema newer than this build knows.
        #: The project still opens (no format ever moves the valuable files),
        #: but the UI should tell the user to update ChromIQ (#127).
        self.schema_too_new: bool = manifest.schema_version > SCHEMA_VERSION
        #: How many files the truncated-stem repair renamed on THIS load (0 for
        #: every project that was never affected). NOTHING READS THIS YET. The
        #: comment here used to claim "the window uses it for one statusbar
        #: line", and no such line exists: a repair renames files in a user's
        #: project and tells them nothing but a log line. Surfacing it needs new
        #: user-facing text, which per CLAUDE.md goes to §M-PROPOSED first — so
        #: until that lands, this is a hook, and it is labelled as one.
        self.repaired_names: int = 0
        #: What `core.renumber_journal.inspect` found on load (an unfinished
        #: run delete, logged and left alone), or None.
        self.unfinished_delete = None

    # ---- identity
    @property
    def root(self) -> Path:                   return self._root
    @property
    def target_name(self) -> str:             return self._manifest.target_name
    @property
    def runs_root(self) -> Path:              return self._root / "runs"
    @property
    def exports_dir(self) -> Path:            return self._root / "exports"
    @property
    def to_be_printed_dir(self) -> Path:
        return to_be_printed_subdir(self._root)
    @property
    def calibration(self) -> Calibration:    return Calibration(self._root)
    @property
    def manifest_path(self) -> Path:          return self._root / self.MANIFEST
    @property
    def readme_path(self) -> Path:            return self._root / self.README

    # ---- manifest I/O
    @classmethod
    def create(cls, root: Path, target_name: str) -> "Project":
        """Create a fresh project at ``root`` with ``run1`` prepared."""
        manifest = ProjectManifest.fresh(target_name)
        proj = cls(root, manifest)
        proj._root.mkdir(parents=True, exist_ok=True)
        proj.runs_root.mkdir(parents=True, exist_ok=True)
        run = proj.current_run()
        run.ensure_dir()
        run.save_meta(RunMeta.fresh("run1"))
        proj.save_manifest()
        proj.write_readme()
        log.info("Created project at %s", root)
        return proj

    @classmethod
    def load(cls, root: Path) -> "Project":
        mp = root / cls.MANIFEST
        if not mp.exists():
            raise FileNotFoundError(f"No project manifest at {mp}")
        data = json.loads(mp.read_text(encoding="utf-8"))
        proj = cls(root, ProjectManifest.from_dict(data))
        # A RUN DELETE THAT A CRASH INTERRUPTED IS REPORTED, NEVER REPAIRED
        # (2026-11-30, data-safety review). Its journal or a temporary rename
        # in `runs/` is logged with what it says, NOTHING on disk is changed,
        # and Delete is refused in the project with a reason
        # (`core.run_delete.BLOCK_UNFINISHED`). One `is_file` and one listing
        # of `runs/` when there is nothing to find. Not for a project of a
        # newer ChromIQ, whose files this one does not claim to understand.
        if not proj.schema_too_new:
            from core.renumber_journal import inspect as _unfinished_delete
            proj.unfinished_delete = _unfinished_delete(root)
        if proj.schema_too_new:
            log.warning(
                "Project %s has schema_version %s (this build knows %s) — "
                "opening without migration; update ChromIQ.",
                root, proj._manifest.schema_version, SCHEMA_VERSION)
        else:
            # THE SCHEMA NUMBER CANNOT BE THE GATE, BECAUSE THE NUMBER ALREADY
            # LIED. A pre-redesign project has its chart, measurement and
            # profile loose in the project folder, and the migration below only
            # ever looked INSIDE `runs/runN` — so it moved nothing, stamped the
            # manifest with the current schema and reported success. The next
            # load then read that stamp, decided there was nothing to do, and
            # said nothing at all. A tester saw both halves and described them
            # exactly: a first load that announced a conversion that did not
            # happen, and later loads that announced nothing.
            #
            # So this asks the DISK, every time, and is therefore also the
            # repair for every project already stamped by the broken version.
            # It is free on a project that is already laid out properly.
            proj._adopt_flat_layout()
            if proj._manifest.schema_version < SCHEMA_VERSION:
                # Cumulative, idempotent migrations. Capture the ORIGINAL
                # version first — _migrate_v1_to_v2 bumps schema_version to
                # SCHEMA_VERSION, which would otherwise make the v2→v3 check
                # skip itself.
                orig = proj._manifest.schema_version
                if orig < 2:
                    proj._migrate_v1_to_v2()
                if orig < 3:
                    proj._migrate_v2_to_v3()
                proj._manifest.schema_version = SCHEMA_VERSION
                proj.save_manifest()
        # Backfill the README for projects created before it shipped — and
        # rewrite a 0-byte file, which is exactly the artefact a pre-fix Windows
        # build left behind: write_readme crashed mid-write (UnicodeEncodeError
        # encoding the template's arrows under the cp1252 default), leaving the
        # file created but empty. Never touch a non-empty file — the user is
        # free to edit theirs (the v1→v2 migration is the one deliberate
        # exception: it regenerates the guide so it describes the new layout).
        rp = proj.readme_path
        if not rp.exists() or rp.stat().st_size == 0:
            proj.write_readme()
        # PUT BACK A CHART WHOSE BUILD NEVER FINISHED. `reset_chart_artefacts`
        # sets the old chart aside before targen runs and the build settles it
        # afterwards — but a build interrupted by the app CLOSING never reaches
        # that point, and closing the window is exactly what a person does when
        # a build is taking too long, because there is no Stop button. So the
        # stash is settled here instead, on the next open.
        #
        # Which way it ended is decided from what is on disk — see below.
        #
        # A copy whose files had begun to go back comes after the others: the
        # chart of the build that died is the newer one, and the run is empty
        # while that build runs, so an older copy would take its place.
        try:
            for _run, _marked in [(r, m) for r in proj.all_runs()
                                  for m in (False, True)]:
                for _stash in _run.chart_stash_dirs():
                    if putting_back_began(_stash) != _marked:
                        continue
                    if held_elsewhere(_stash):
                        log.info("A chart build of another ChromIQ is running "
                                 "in %s; its copy is left alone", _run.dir)
                        continue
                    # A STASH THAT IS STILL HERE MEANS THE BUILD NEVER FINISHED.
                    # That is exact, not a guess: every ending a build can have
                    # goes through `_finish`, which settles the stash and removes
                    # it, so one that survives belongs to a process that died.
                    #
                    # The guess this replaces asked whether the run held a
                    # `.ti2` and a page image — and printtarg writes the page at
                    # 0.28 s and the `.ti2` at 0.49 s of a 1.4 s build, so that
                    # was true for most of every build. Measured on screen: the
                    # complete original was dropped and the interrupted build's
                    # half a chart kept.
                    #
                    # The one exception is marked inside the stash itself.
                    _built = (_stash / Run.STASH_SUPERSEDED).exists()
                    log.info("Found a chart set aside in %s by a build that "
                             "never finished — %s", _run.dir,
                             "it was superseded, so the copy is dropped"
                             if _built else "putting it back")
                    _run.settle_chart_stash(_stash, built=_built)
                recover_profiling_asides(_run.dir, marked=_marked)
            # …AND THE CALIBRATION'S, which is set aside the same way and by the
            # same code since the owner ruled that an unmeasured calibration
            # chart is an experiment (2026-09-02). A stash left in `cal/` by a
            # process that died is the one case where the user would otherwise
            # be left with neither chart: the old one hidden in a dot-folder and
            # no new one built.
            _cal = proj.calibration
            for _stash in sorted(_cal.chart_stash_dirs(),
                                 key=putting_back_began):
                if held_elsewhere(_stash):
                    log.info("A chart build of another ChromIQ is running in "
                             "%s; its copy is left alone", _cal.dir)
                    continue
                _built = (_stash / STASH_SUPERSEDED).exists()
                log.info("Found a calibration chart set aside in %s by a build "
                         "that never finished — %s", _cal.dir,
                         "it was superseded, so the copy is dropped"
                         if _built else "putting it back")
                _cal.settle_chart_stash(_stash, built=_built)
        except Exception as exc:      # noqa: BLE001 — opening must never fail
            log.warning("Could not settle a leftover chart stash: %s", exc)
        # Repair file stems truncated by the pre-4.1.3-beta.16 layout-engine
        # bug. Deliberately NOT gated on schema_version: being affected depends
        # on the project's NAME and on which build made its chart, not on the
        # manifest format, and a schema bump would run once and then never
        # again on a project an older ChromIQ had re-broken. It is free for an
        # undotted project (one string operation) and one stat() for a project
        # already repaired. See core/name_repair.py for why it cannot touch the
        # wrong file, and CHROMIQ_NAME_REPAIR=dry to see what it would do.
        try:
            from core.name_repair import repair_project
            from core.version import APP_VERSION
            proj.repaired_names = repair_project(proj, app_version=APP_VERSION)
        except Exception as exc:      # noqa: BLE001 — opening must never fail
            log.warning("name repair skipped for %s: %s", root, exc)
        return proj

    @classmethod
    def create_or_load(cls, root: Path, target_name: str) -> "Project":
        """Open the project at *root*, creating it if it is not there yet.

        SAY WHICH OF THE TWO HAPPENED. Adopting a project that already exists
        and creating a brand-new one are very different events for the person
        reading a log afterwards — the first means the work about to be done
        lands on somebody's existing chart, measurement and profile. Knut's
        2026-08-27 log has this moment in it (he typed the name of a project he
        already had) and there is no line anywhere that says so; only
        "Target name set to: test", which reads identically either way.
        """
        if (root / cls.MANIFEST).exists():
            proj = cls.load(root)
            try:
                runs = len(proj.all_runs())
            except Exception:      # noqa: BLE001 — a log line is never worth a crash
                runs = -1
            log.info("opened the EXISTING project at %s (%s run(s) on disk)",
                     root, runs if runs >= 0 else "?")
            return proj
        # A FOLDER FULL OF SOMEBODY'S WORK IS NOT A NEW PROJECT. Without this,
        # a pre-redesign project (no manifest, chart + measurement + profile
        # loose in the folder) got a fresh manifest and an EMPTY `runs/run1`
        # built around it, and `peek_project` then read the whole thing as
        # holding nothing — so the "this project already exists" guard never
        # fired and a build could land on top of it in silence.
        moved = migrate_flat_project(root, "run1")
        if moved:
            log.info("adopted a pre-runs project at %s (%d file(s) into runs/run1)",
                     root, moved)
        else:
            log.info("created a NEW project '%s' at %s", target_name, root)
        return cls.create(root, target_name)

    # ---- v1 → v2 migration (#127)
    #
    # v1 kept everything flat in each run folder; v2 groups the ChromIQ-only
    # files into reports/ (quality checks, refine lists), exports/ (hand-off
    # sidecars) and cache/ (tool intermediates). Only files matching the exact
    # patterns ChromIQ itself writes are moved — user files are never touched,
    # nothing is renamed or deleted, and the Argyll-coupled chain stays put.
    # Idempotent: a re-run (e.g. after a crash mid-migration) finds nothing
    # left to move and simply bumps the schema again.

    # Quality_Check_<n>_<stem>.txt / Refine_Strips_<stem>.txt → reports/
    _MIG_REPORTS = (
        re.compile(r"^Quality_Check_\d+_.+\.txt$"),
        re.compile(r"^Refine_Strips_.+\.txt$"),
    )
    # scanner-tool intermediates (current and legacy naming) → cache/
    _MIG_CACHE = (
        re.compile(r"^.+-patchbox\.cht$"),
        re.compile(r"^.+-patchbox-sample\.cht$"),
        re.compile(r"^.+-sample\.cht$"),
        re.compile(r"^.+-aligned\.cht$"),
        re.compile(r"^.+-aligned-patchbox.*\.cht$"),
        re.compile(r"^.+-diag\.tif$", re.IGNORECASE),
    )

    @staticmethod
    def _migrate_move(src: Path, dst_dir: Path) -> None:
        """Move one file into ``dst_dir``; skip (with a warning) on conflict,
        never raise — a single stubborn file must not abort the migration."""
        try:
            dst_dir.mkdir(parents=True, exist_ok=True)
            dst = dst_dir / src.name
            if dst.exists():
                log.warning("migration: %s already exists, leaving %s in place",
                            dst, src)
                return
            shutil.move(str(src), str(dst))
            log.info("migration: %s -> %s/", src.name, dst_dir.name)
        except OSError as exc:
            log.warning("migration: could not move %s: %s", src, exc)

    def _adopt_flat_layout(self) -> int:
        """Bring a pre-``runs/`` project into ``runs/<current_run>/``.

        The step that was missing entirely. Returns how many files moved; 0
        leaves the project bit-for-bit as it was found. Only after a real move
        is the manifest touched, so a refusal cannot leave a folder claiming a
        layout it does not have — which is the exact state this fixes.
        """
        run_id = self._manifest.current_run or "run1"
        moved = migrate_flat_project(self._root, run_id)
        if not moved:
            return 0
        if run_id not in self._manifest.runs:
            self._manifest.runs.append(run_id)
        self._manifest.current_run = run_id
        self.save_manifest()
        # The other door into this (`create_or_load` on a folder with no
        # manifest) goes on to `create`, which writes a run meta. Write one
        # here too, or the same project ends up shaped differently depending
        # on which door it came through.
        run = self.run(run_id)
        if not run.meta_path.exists():
            run.save_meta(RunMeta.fresh(run_id))
        # The guide describes the layout the user now actually has.
        self.write_readme()
        log.info("Adopted the pre-runs layout at %s into runs/%s (%d file(s))",
                 self._root, run_id, moved)
        return moved

    def _migrate_v1_to_v2(self) -> None:
        """Tidy a flat (schema 1) project into the v2 sub-folder layout."""
        log.info("Migrating project %s to folder-layout v2", self._root)
        stem = self._root.name

        # every run folder — the manifest list plus a defensive glob, so a
        # run folder missing from a hand-edited manifest is still tidied
        run_dirs = {self.runs_root / rid for rid in self._manifest.runs}
        if self.runs_root.exists():
            run_dirs.update(d for d in self.runs_root.glob("run*") if d.is_dir())

        # The chart chain itself (<stem>.ext / <stem>_NN.ext) must never move,
        # even when the project NAME happens to end in a pattern tail (a
        # project called "X-sample" owns a chart "X-sample.cht" that would
        # otherwise match the cache pattern).
        #
        # NFC ON BOTH SIDES, for the same reason `rename` and `files_matching`
        # compare that way: `stem` is the FOLDER's spelling and `f.name` is the
        # FILE's, and a project whose chart came off a Mac OS Extended volume
        # has them spelled differently. Compared raw, `_protected` did not
        # recognise its own chart — so a project called "Müller-diag" had its
        # single page bitmap "Müller-diag.tif" swept into `cache/`, the one
        # folder the guide tells the user is always safe to delete. Measured;
        # tests/test_migration_protects_an_accented_chart.py.
        def _protected(name: str, chain_stem: str) -> bool:
            return re.fullmatch(
                rf"{re.escape(nfc(chain_stem))}(_\d+)?\.[\w.]+",
                nfc(name)) is not None

        stem_nfc = nfc(stem)
        for rd in sorted(run_dirs):
            if not rd.is_dir():
                continue
            for f in sorted(rd.iterdir()):
                if not f.is_file() or _protected(f.name, stem):
                    continue
                name_nfc = nfc(f.name)
                if any(rx.match(name_nfc) for rx in self._MIG_REPORTS):
                    self._migrate_move(f, rd / REPORTS_DIRNAME)
                elif name_nfc in (f"{stem_nfc}-colours.txt",
                                  f"{stem_nfc}-i1profiler.txt",
                                  f"{stem_nfc}-i1profiler.pxf"):
                    self._migrate_move(f, rd / EXPORTS_DIRNAME)
                elif any(rx.match(name_nfc) for rx in self._MIG_CACHE):
                    self._migrate_move(f, rd / CACHE_DIRNAME)

        cal_dir = self.calibration.dir
        cal_stem = nfc(self.calibration.stem)
        if cal_dir.is_dir():
            for f in sorted(cal_dir.iterdir()):
                if not f.is_file() or _protected(f.name, cal_stem):
                    continue
                name_nfc = nfc(f.name)
                if name_nfc in (f"{cal_stem}-colours.txt",
                                f"{cal_stem}-i1profiler.txt",
                                f"{cal_stem}-i1profiler.pxf"):
                    self._migrate_move(f, cal_dir / EXPORTS_DIRNAME)
                elif any(rx.match(name_nfc) for rx in self._MIG_CACHE):
                    self._migrate_move(f, cal_dir / CACHE_DIRNAME)

        self._manifest.schema_version = SCHEMA_VERSION
        self.save_manifest()
        # Regenerate the folder guide so it describes the layout the user now
        # actually has — the one deliberate overwrite of this file.
        self.write_readme()
        log.info("Migration to v2 complete: %s", self._root)

    def _migrate_v2_to_v3(self) -> None:
        """#130: fold a legacy single ``<stem>-verify.ti3`` (written flat in the
        run root by the old one-slot verification) into a dated
        ``verifications/<date>/`` folder, so verification history can accrue.
        The date comes from the file's modification time. Idempotent — runs
        already on the new layout have nothing to move; the profiling chain is
        never touched."""
        log.info("Migrating project %s verification files to layout v3", self._root)
        rids = list(self._manifest.runs) or [
            d.name for d in self.runs_root.glob("run*") if d.is_dir()]
        for rid in rids:
            run = Run(self, rid)
            legacy = run.artefact("-verify.ti3")
            if not legacy.is_file():
                continue
            when = datetime.fromtimestamp(legacy.stat().st_mtime)
            v = run.new_verification(when)
            v.ensure_dir()
            self._migrate_move(legacy, v.dir)
            legacy_ti2 = run.artefact("-verify.ti2")
            if legacy_ti2.is_file():
                self._migrate_move(legacy_ti2, run.verifications_dir)

    # ---- printing choices of the whole project (4.3.5 beta 2) -------------
    def print_setting(self, key: str):
        """A printing choice kept for the whole project
        (``ProjectManifest.print_settings``), or None."""
        return (self._manifest.print_settings or {}).get(key)

    def set_print_setting(self, key: str, value) -> bool:
        """Keep *value* as the project's printing choice *key* in
        ``project.json``; False when it was already that. Never writes a
        project this build cannot read in full (``schema_too_new``)."""
        if self.schema_too_new:
            return False
        stored = dict(self._manifest.print_settings or {})
        if stored.get(key) == value:
            return False
        stored[key] = value
        self._manifest.print_settings = stored
        self.save_manifest()
        return True

    def save_manifest(self) -> None:
        """``project.json``, written so a crash cannot leave it half-written.

        This was the ONE manifest in the project still written with a plain
        ``write_text``, while ``Run.save_meta`` and ``Calibration``'s own meta
        have gone through :func:`write_json_atomically` all along. It is also
        the one that decides whether a project opens at all: a truncated
        ``project.json`` is not survived the way ``meta.json`` is (see
        :meth:`Run.load_meta`, which treats "unreadable" as "absent") — it
        names ``current_run`` and every run the project has.

        Knut, #130 (2026-08-06), asking for exactly this: *"Write the updated
        JSON data to a temporary file in the same directory, then rename
        (replace) the original file with the temporary one. This prevents file
        corruption if the process crashes mid-write."*

        Recorded as a lead by combined round 7 and closed here. Graded
        honestly: it is a consistency fix against a rule already written down,
        NOT a fault anybody has been shown — a power loss inside one
        ``write_text`` is not something this round could drive.
        """
        self._root.mkdir(parents=True, exist_ok=True)
        data = meta_to_json(self._manifest)
        # A project nobody reordered writes exactly the file it always wrote.
        if data.get("run_order") is None:
            data.pop("run_order", None)
        write_json_atomically(self.manifest_path, data)

    def write_readme(self) -> None:
        """Write a user-facing "Where are my files.txt" at the project root.

        Written by ``create`` for new projects, backfilled by ``load`` if
        absent, and regenerated by the v1→v2 migration. The content is the
        same folder guide the Welcome/Help card shows (``ui.file_guide`` —
        one source, no drift), with the ``{name}`` placeholder resolved to
        the real project name. ``ui.file_guide`` is Qt-free (it imports only
        ``core.i18n``), so the lazy import is safe in headless contexts; the
        static template remains as a fallback should it ever fail.
        """
        self._root.mkdir(parents=True, exist_ok=True)
        try:
            from ui.file_guide import file_guide_body, turned_rows_wanted
            body = file_guide_body(
                turned=turned_rows_wanted(self._root)).replace(
                    "{name}", self.target_name)
        except Exception:  # noqa: BLE001 — the guide must never block a project
            log.warning("file_guide unavailable — falling back to the static "
                        "README template", exc_info=True)
            body = _PROJECT_README_FALLBACK.format(name=self.target_name)
        self.readme_path.write_text(body, encoding="utf-8")

    def rename(self, new_stem: str) -> None:
        """Relabel an in-place project from its current stem to ``new_stem``.

        Chart artefacts carry the project name as their file stem (see
        ``Run.stem`` / ``Calibration.stem``), so simply moving the project
        folder is not enough — the files inside would keep the old stem while
        every ``Run``/``Calibration`` path property now resolves to the new one,
        silently breaking the project. This renames every ChromIQ-generated file
        whose stem is the old name (across ``runs/``, ``cal/`` and ``exports/``),
        updates ``project.json`` and rewrites the README.

        ``self._root`` must already be at the new location (the folder move is
        the caller's job) — this fixes up the contents and the manifest. A
        no-op when ``new_stem`` equals the current name.
        """
        old_stem = self._manifest.target_name
        if not old_stem or not new_stem or new_stem == old_stem:
            return

        # Only rename files shaped like a ChromIQ artefact for this stem:
        #   <stem>[-cal][-i1profiler|-colours][_NN].<ext...>
        # so a user's own "<stem>-notes.txt" is left untouched, and structural
        # files (project.json, meta.json, the README) never match. The bare
        # extensions (.ti1/.ti2/.cht/.cie/…) match via the trailing \.[\w.]+$.
        # -cal / -verify may combine with a sidecar marker: a calibration chart's
        # exports are "<stem>-cal-colours.txt" etc. (#127 — the old single-marker
        # pattern silently skipped those on rename). -verify covers the shared
        # verification chart (verifications/<stem>-verify.*) and the dated
        # verification measurements (verifications/<date>/<stem>-verify.ti3), so a
        # project rename carries them along too (#130, Hole 8).
        protected = {self.MANIFEST, self.README, "meta.json"}
        # **AND A HYPHEN BEFORE THE EXTENSION (#182 beta 38, F3).** The
        # extension part was `\.[\w.]+`, which cannot hold the hyphen in
        # ``.control-strip.json``: every rename, the ordinary one and the
        # folder chooser's, left each ``<stem>-verify.control-strip.json``
        # under the old name, and the renamed chart had no control-strip
        # declaration, so the control-strip rows could not be answered.
        # The beta "turned" i1Profiler export extends the -i1profiler family
        # (`I1ProfilerTurnedFiles`), so it is renamed with the rest.
        # The rule itself: `project_file_tail`.
        # NFC ON BOTH SIDES. `old_stem` comes from a name ChromIQ composed;
        # the names on disk may be decomposed, because a project restored from
        # a Mac OS Extended volume is spelled that way. Compared raw, a rename
        # skipped every accented artefact and left the whole chart behind under
        # the old name while the project moved on.
        from core.i18n import tr
        plan: "list[tuple[Path, Path, str]]" = []   # (file, new name, how)
        for f in sorted(self._root.rglob("*")):
            if not f.is_file() or f.name in protected:
                continue
            tail = project_file_tail(f.name, old_stem)
            if (tail is None or f.name == GREYSCALE_RECORD
                    or is_greyscale_icc(f)):
                continue        # not named after the project, only alike
            dst = f.with_name(new_stem + tail)
            if is_greyscale_icc(dst) and not same_entry(f, dst):
                # moved aside, the black and white profile would be lost
                raise ProjectRenameRefused(tr(
                    "A file called \u201c{name}\u201d is already there "
                    "and could not be moved out of the way.").format(
                        name=dst.name))
            if same_entry(f, dst):
                # **THE FILE ITSELF, UNDER ANOTHER SPELLING (F1).** A
                # case-only (or normalisation-only) rename on a
                # case-insensitive volume: nothing is in the way, so nothing
                # is moved aside; two steps, through a temporary name.
                plan.append((f, dst, "self"))
            elif dst.exists():
                # Something in the folder is already called what this file is
                # about to be called. ChromIQ never generates such a pair —
                # its own artefacts all carry the project stem — so this can
                # only come from a file put there or renamed by hand (Knut,
                # #130 2026-07-27).
                #
                # Skipping used to leave the REAL file behind under the old
                # name while the project silently used the stranger, and no
                # later rename ever repaired it. The stranger is moved aside
                # instead, so the rename can finish correctly and nothing is
                # lost.
                plan.append((f, dst, "aside"))
            else:
                plan.append((f, dst, "plain"))

        # **NOTHING IS MOVED ASIDE UNLESS THE RENAME CAN THEN FINISH (F1).**
        # Asked of the whole plan before the first file is touched: two files
        # that would take one name, and a folder ChromIQ may not write in, are
        # refused here, with nothing changed.
        taken: "dict[str, Path]" = {}
        for f, dst, _how in plan:
            k = nfc(str(dst)).casefold()
            if k in taken and not same_entry(taken[k], f):
                raise ProjectRenameRefused(tr(
                    "Two of its files would both be called \u201c{name}\u201d "
                    "after the rename.").format(name=dst.name))
            taken[k] = f
            if not os.access(f.parent, os.W_OK | os.X_OK):
                raise ProjectRenameRefused(tr(
                    "ChromIQ is not allowed to change the files in the folder "
                    "\u201c{folder}\u201d.").format(folder=f.parent.name))

        # **AND WHAT WAS DONE IS UNDONE WHEN A STEP FAILS ANYWAY**, so the
        # failure message's "The project is open as it was" is true: every
        # rename and every move aside is recorded and reversed, newest first.
        done: "list[tuple[Path, Path]]" = []
        try:
            for f, dst, how in plan:
                if how == "self":
                    done.extend(_rename_via_temporary(f, dst))
                    continue
                if how == "aside":
                    aside = _move_aside_conflict(dst)
                    if aside is None or dst.exists():
                        raise ProjectRenameRefused(tr(
                            "A file called \u201c{name}\u201d is already there "
                            "and could not be moved out of the way.").format(
                                name=dst.name))
                    done.append((dst, aside))
                f.rename(dst)
                done.append((f, dst))
            _was_name = self._manifest.target_name
            _was_former = list(self._manifest.former_names)
            # **THE NAME IT HAD IS KEPT (F2).** A report written before the
            # rename records its measurements' folders under the project's
            # old name. With the old name recorded here, the report window
            # knows those are THIS project's, and never reaches into another
            # folder that merely shares the old name (a Finder duplicate's
            # original, beside it).
            if old_stem not in self._manifest.former_names:
                self._manifest.former_names.append(old_stem)
            self._manifest.target_name = new_stem
            try:
                self.save_manifest()
            except OSError:
                self._manifest.target_name = _was_name
                self._manifest.former_names = _was_former
                raise
        except Exception as why:
            stuck = []
            for a, b in reversed(done):
                try:
                    b.rename(a)
                except OSError as exc:
                    log.error("could not undo %s -> %s after a failed rename: "
                              "%s", a, b, exc)
                    stuck.append(b)
            if stuck:
                raise ProjectRenameHalfDone(self._root, stuck, why) from why
            raise

        # The rename is done. A guide that cannot be written is no failure of
        # it: raising here made the caller move the folder back, with its
        # files and project.json already under the new name (4.3.136).
        try:
            self.write_readme()
        except OSError:
            log.warning("could not write %s after the rename",
                        self.readme_path, exc_info=True)
        log.info("Renamed project stem %s -> %s at %s", old_stem, new_stem, self._root)
        self._rename_report_references([old_stem, *_was_former], new_stem)

    def _rename_report_references(self, olds: "list[str]",
                                  new_stem: str) -> None:
        """**THE REPORTS THAT NAME THE PROJECT GET ITS NEW NAME (challenge C,
        beta 39, #2).** A saved report records its measurements by folder,
        and a report across projects lives OUTSIDE the project, in
        ``<ChromIQ folder>/reports/``: after a rename it went on naming the
        old folder, the other project's window found "1 of the 3", and an
        Update from that side narrowed the report to what it found.

        `core.report_refs` rewrites only those references (the recorded
        folders and the stems), in the project's reports, the folder across
        projects and the projects beside it, all or nothing and archiving
        nothing. Never fatal: the rename has already succeeded, and a report
        that could not be rewritten is still found through ``former_names``
        (`workflow.measurement_report.resolve_recorded_folder`)."""
        try:
            from core.report_refs import (apply_plan, plan_is_writable,
                                          rename_references_plan)
            plan = rename_references_plan(self._root, olds, new_stem)
            if not plan:
                return
            stuck = plan_is_writable(plan)
            if stuck:
                log.warning("the reports that name %s were left as they are: "
                            "ChromIQ may not write in %s; they are still "
                            "found by the project's former name", new_stem,
                            ", ".join(str(s) for s in stuck))
                return
            if apply_plan(plan):
                log.info("renamed %s in %d report(s) that name the project",
                         new_stem, len(plan.changes))
        except Exception:                             # noqa: BLE001
            log.warning("could not rewrite the reports that name %s",
                        new_stem, exc_info=True)

    # ---- run access
    def current_run(self) -> Run:
        return Run(self, self._manifest.current_run)

    def all_runs(self) -> list[Run]:
        return [Run(self, rid) for rid in self._manifest.runs]

    def run(self, run_id: str) -> Run:
        """The Run with this id (not validated against the manifest — callers
        that need existence use :meth:`has_run`)."""
        return Run(self, run_id)

    def has_run(self, run_id: str) -> bool:
        return run_id in self._manifest.runs

    def set_current_run(self, run_id: str) -> None:
        if run_id not in self._manifest.runs:
            raise ValueError(f"Unknown run: {run_id}")
        self._manifest.current_run = run_id
        self.save_manifest()

    # ---- the order the runs are LISTED in (Change Order, Knut 2026-11-30)
    def _run_uid(self, run_id: str) -> str:
        """The run's :attr:`RunMeta.uid` as stored, "" when it has none."""
        run = Run(self, run_id)
        if not run.meta_path.exists():
            return ""
        return str(getattr(run.load_meta(), "uid", "") or "")

    def run_order_state(self) -> "tuple[list[str], bool]":
        """``(the run ids as listed, whether a stored order no longer fits)``,
        see :func:`reconcile_run_order`. Writes nothing."""
        return reconcile_run_order(self._manifest.runs,
                                   self._manifest.run_order, self._run_uid)

    def ordered_run_ids(self) -> "list[str]":
        """The run ids in the order the person chose to list them. Number
        order when they never chose one, or when their order no longer fits.
        :meth:`all_runs` stays in number order for everything else."""
        return self.run_order_state()[0]

    def ordered_runs(self) -> "list[Run]":
        return [Run(self, rid) for rid in self.ordered_run_ids()]

    def run_positions(self) -> "dict[str, int]":
        """``{run id: its place in the list, from 1}`` while the project has a
        custom order that fits, else ``{}``. The "#" of "#2 (run 3)": shown
        only for a project somebody reordered, so a project that was never
        reordered looks exactly as it always did."""
        ids, reset = self.run_order_state()
        if reset or not self._manifest.run_order \
                or ids == list(self._manifest.runs):
            return {}
        return {rid: i for i, rid in enumerate(ids, start=1)}

    def has_custom_run_order(self) -> bool:
        return bool(self.run_positions())

    def stored_run_order_ids(self) -> "list[str] | None":
        """The ids the stored order names, as stored, or None without one.
        For :mod:`core.run_delete`, which remaps them in its own save."""
        stored = self._manifest.run_order
        if not stored or not isinstance(stored, list):
            return None
        return [e.get("id") for e in stored if isinstance(e, dict)]

    def set_run_order(self, ids: "list[str]") -> None:
        """Store the order the person chose (Apply in Change Order).

        *ids* must be ``runs[]`` rearranged: every run once, nothing else, or
        ``ValueError`` and nothing is written. An order equal to number order
        removes the key. A run without a uid yet (made before 4.3.82) gets one
        in its ``meta.json`` first, as does a uid two runs share (an older
        ChromIQ's duplicate copies it). On ``OSError`` the previous order is
        put back in memory and the error raised.
        """
        ids = [str(i) for i in ids]
        runs = list(self._manifest.runs)
        if len(ids) != len(set(ids)) or sorted(ids) != sorted(runs):
            raise ValueError(f"not an order of this project's runs: {ids}")
        previous = self._manifest.run_order
        if ids == runs:
            self._manifest.run_order = None
        else:
            entries, taken = [], set()
            for rid in ids:
                run = Run(self, rid)
                uid = ""
                if run.dir.is_dir() and not _meta_unreadable(run.meta_path):
                    # An UNREADABLE meta.json is never written over: load_meta
                    # stands in a fresh RunMeta for it, and saving that would
                    # replace whatever the file still holds (its description,
                    # its limits) for a display-only order. The run keeps no
                    # uid; "" is what it reads as, so the order still fits.
                    meta = run.load_meta()
                    uid = str(getattr(meta, "uid", "") or "")
                    if not uid or uid in taken:
                        meta.uid = uid = new_run_uid()
                        run.save_meta(meta)
                if uid:
                    taken.add(uid)
                entries.append({"id": rid, "uid": uid})
            self._manifest.run_order = entries
        try:
            self.save_manifest()
        except OSError:
            self._manifest.run_order = previous
            raise

    def run_order_after_delete(self, deleted: str, mapping: dict,
                               survivors: "list[str]") -> "list | None":
        """The stored order as it must read once *deleted* is gone and the
        runs after it renumbered by *mapping* (old id -> new id), for the
        same save that rewrites ``runs[]``. Each run keeps its uid (it moves
        with the folder). None when the project has no custom order that
        fits, or when what is left is plain number order."""
        if not self.has_custom_run_order():
            return None
        out = [{"id": mapping.get(e["id"], e["id"]), "uid": e["uid"]}
               for e in self._manifest.run_order if e["id"] != deleted]
        ids = [e["id"] for e in out]
        if ids + [r for r in survivors if r not in ids] == list(survivors):
            return None
        return out

    def forget_stale_run_order(self) -> bool:
        """Drop a stored order that no longer fits the runs, and say so once:
        True only on the call that dropped it. The list is in number order
        either way; this makes the file say so too, so the person is told
        once (M-RUN-ORDER-RESET) and not on every refresh. A file that cannot
        be written changes nothing (the list still falls back) and is tried
        again next time."""
        if not self._manifest.run_order:
            return False
        _ids, reset = self.run_order_state()
        if not reset:
            return False
        if self.schema_too_new:
            # A project a NEWER ChromIQ wrote is never rewritten by a refresh
            # (as `set_print_setting`): its order may be in a form this build
            # does not know. The list falls back anyway.
            return False
        if getattr(self, "unfinished_delete", None) is not None:
            # A delete a crash left unfinished: opening the project writes
            # nothing (core.renumber_journal); the list falls back anyway.
            return False
        log.warning("%s: the custom run order no longer fits the runs (an "
                    "older ChromIQ changed them?); back to number order",
                    self.manifest_path)
        previous = self._manifest.run_order
        self._manifest.run_order = None
        try:
            self.save_manifest()
        except OSError:
            self._manifest.run_order = previous
            log.warning("could not write %s", self.manifest_path,
                        exc_info=True)
            return False
        return True

    def set_runs(self, run_ids: "list[str]", *, current: str,
                 order: "list | None | object" = ...) -> None:
        """Replace the manifest's run list wholesale (#130, Knut 2026-07-28).

        Only :mod:`core.run_delete` uses this: after a run is deleted the
        survivors are renumbered, so ``runs[]`` is rebuilt rather than edited,
        and ``current_run`` moves to the run the bar will select. Deliberately
        does **not** validate ``current`` against the old list — the whole point
        is that the old list no longer describes the folders on disk.
        """
        self._manifest.runs = list(run_ids)
        self._manifest.current_run = current
        if order is not ...:
            # The custom run order, remapped by the caller, in the SAME save
            # as `runs[]`, so the two never disagree on disk.
            self._manifest.run_order = order or None
        self.save_manifest()

    def new_run(self, *, preconditioning_from: Run | None = None) -> Run:
        """Create a new ``runN`` folder; if seeded with ``preconditioning_from``,
        copy the parent's ``profile.icc`` and ``measurement.ti3`` into the new
        run as ``preconditioning.icc`` / ``preconditioning.ti3``.

        Updates the manifest to make the new run current. Returns it.
        """
        run_id = f"run{self._next_run_index()}"
        new_run = Run(self, run_id)
        # SEED FILES FIRST, THE FOLDER AFTER (fault F3 of the 2026-12-09
        # refinement test): a parent that cannot seed left an empty runN
        # behind, which every later run number then skipped. The parent's
        # profile is the one it answers with, merged or not.
        seed = (preconditioning_from.preconditioning_seed_files()
                if preconditioning_from is not None else None)
        if preconditioning_from is None:
            new_run.ensure_dir()
        else:
            # ONLY A FOLDER MADE HERE MAY BE REMOVED HERE (review S6): made
            # with exist_ok=False, so a runN that is already on disk is never
            # taken for ours and removed.
            try:
                new_run.dir.parent.mkdir(parents=True, exist_ok=True)
                new_run.dir.mkdir(exist_ok=False)
            except OSError as exc:
                raise NewRunNotCreated(
                    f"The folder {new_run.dir.name} could not be made "
                    f"({_plain_os_reason(exc)}).") from exc

        meta = RunMeta.fresh(run_id)
        meta.uid = new_run_uid()
        if preconditioning_from is None:
            new_run.save_meta(meta)
            self._manifest.runs.append(run_id)
            self._manifest.current_run = run_id
            self.save_manifest()
            return new_run
        # A SEEDED RUN IS MADE WHOLE OR NOT AT ALL (review S2): a copy, the
        # meta.json or the manifest that fails takes the new folder with it
        # and puts the manifest back, so no seeded run is left outside it.
        runs_before = list(self._manifest.runs)
        current_before = self._manifest.current_run
        try:
            shutil.copy2(seed[0], new_run.preconditioning_icc)
            # A PLAIN BYTE COPY, ALSO OF A MERGED PARENT'S merged.ti3 (review
            # S7/S8): a chain repeats no patch by construction (each merge
            # adds only the new run's chart), and two equal readings in it
            # are real readings its profile was built from. Leaving them out
            # dropped 20 of 100 real fakeread readings in the S8 test.
            shutil.copy2(seed[1], new_run.preconditioning_ti3)
        except Exception:
            shutil.rmtree(new_run.dir, ignore_errors=True)
            raise
        try:
            meta.parent_run = preconditioning_from.id
            meta.preconditioning_source_run = preconditioning_from.id
            log.info(
                "New run %s seeded with preconditioning from %s",
                run_id, preconditioning_from.id,
            )

            new_run.save_meta(meta)
            self._manifest.runs.append(run_id)
            self._manifest.current_run = run_id
            self.save_manifest()
        except Exception as exc:
            self._manifest.runs = runs_before
            self._manifest.current_run = current_before
            shutil.rmtree(new_run.dir, ignore_errors=True)
            try:
                self.save_manifest()
            except Exception:      # noqa: BLE001 - the first error is the one
                log.warning("could not put the manifest back", exc_info=True)
            raise NewRunNotCreated(
                f"{run_id} could not be recorded ({_plain_os_reason(exc)}).") from exc
        return new_run

    #: A profile whatever it is called, its suffix in capitals or not.
    ANY_PROFILE: tuple = ("*.[iI][cC][cC]", "*.[iI][cC][mM]")
    #: The profile the run was refined with, in capitals or not, .icc or .icm.
    PRECONDITIONING_PROFILE = "".join(
        f"[{c}{c.upper()}]" for c in "preconditioning") + ".[iI][cC][cCmM]"

    #: What Duplicate copies, as ``(group key, [glob relative to the run])``.
    #: Order is the order the confirmation window lists them in.
    #:
    #: Knut's specification (#130, 2026-08-01), settled over three exchanges:
    #: the chart, the measurement and the profile built from it — everything
    #: that describes the work — plus the reports and export sidecars that
    #: describe *those*. ``{stem}`` is filled in with the run's own stem.
    DUPLICATE_GROUPS: tuple = (
        # `.print.json` travels WITH the chart, like `.channels.json` beside
        # it. It was in no group at all, so every duplication dropped it — and
        # the guard that asks "was this sheet converted when it was printed?"
        # then stops firing on the copy, silently, because its record is the
        # thing that went missing (found by a challenge round, 2026-09-01).
        ("chart", ("{stem}.ti1", "{stem}.ti2", "{stem}.cht", "{stem}.cie",
                   "{stem}.ps", "{stem}.pdf", "{stem}.channels.json",
                   "{stem}.strips.json", "{stem}.print.json", "{stem}.fd9.json",
                   "{stem}.i1io.json", "{stem}.isis.json",
                   "{stem}.barbieri.json",
                   "{stem}_*.tif", "{stem}.tif",
                   "chart/**/*")),
                   # The chart's turned i1Profiler export (beta) is the
                   # chart's too, but it is NOT a pattern here: it is carried
                   # only while its order names this very chart, and into
                   # exports/ wherever it sat (`_turned_files_to_carry`).
        # `.confirmed.json` is the measurement's yellow memory (#182 K4): which
        # patches a re-read confirmed. It is only believed while the .ti3 it
        # names by hash is unchanged, and the copy is byte for byte.
        # conditions/ (the M0/M1/M2 Beta) holds the same readings under the
        # other two measurement conditions, named by the hash of the readings
        # they belong to, so a byte-for-byte copy stays paired. No folder, no
        # copy: a run measured without the Beta duplicates as before.
        # pages/ (the i1iO Beta): the sheets of an i1iO chart of several pages
        # imported so far; tied to the chart by its checksum, so a copy beside
        # a copy of the chart stays theirs. No folder, no copy.
        ("measurement", ("{stem}.ti3", "{stem}.confirmed.json", "reads/**/*",
                         "conditions/**/*", "pages/**/*")),
        # EVERY profile in the run's own folder (Sebastian, 2026-12-28): also
        # the ICC version 4 twin ("<name>-v4.icc"), a renamed one and one
        # built elsewhere and kept here; only the first names were copied, and
        # the rest was left behind without a word. The known names stay first.
        # The profile the run was refined with belongs to "refinement"
        # (`DUPLICATE_NOT_THE_PROFILE`); old/ is history and stays out.
        ("profile", ("{stem}.icc", "{stem}.icm", "merged.ti3", "merged.icc",
                     "merged.icm", "calibrated.icc", "calibrated.icm",
                     COLPROF_COMPARISON_NAME, GREYSCALE_ICC, GREYSCALE_RECORD,
                     GREYSCALE_PRINT_ICC, *ANY_PROFILE,
                     "*.x3d.html", "x3dom.css", "x3dom.js")),
        ("refinement", ("preconditioning.ti3", "preconditioning.icc",
                        PRECONDITIONING_PROFILE)),
        # Knut named these three exactly (2026-08-01): the quality report, the
        # re-measure list and the report JSONs belong with the measurement and
        # profile they describe. Anything else under reports/ does not.
        ("reports", ("reports/Quality_Check_*", "reports/Refine_Strips_*",
                     "reports/report_*.json")),
        ("exports", ("exports/**/*",)),
    )

    #: Profiles in the run's folder that are not a profile OF the run: what
    #: "*.icc" must not list a second time (it is copied with "refinement").
    DUPLICATE_NOT_THE_PROFILE: tuple = ("preconditioning.icc",
                                        "preconditioning.icm")

    #: Never duplicated. ``meta.json`` is written fresh (a copy would make the
    #: new run claim to BE the old one); ``verifications/`` is excluded because
    #: use case 3 is precisely "carry on with a DIFFERENT verification chart";
    #: ``old/`` and ``cache/`` are history and scratch.
    DUPLICATE_NEVER: tuple = ("meta.json", "verifications", "old", "cache")

    def duplicate_run_plan(self, source: Run,
                           groups: "tuple[str, ...] | None" = None
                           ) -> "list[tuple[str, list[Path], int]]":
        """What :meth:`duplicate_run` would copy: ``[(group, files, bytes)]``.

        Built from what is actually on disk, so the confirmation window states
        the real thing rather than the specification's wish list (Knut,
        2026-08-01: *"it is ok to show what is being copied (based on what is
        actually found) in selected run"*). Groups with nothing in them are
        left out entirely — a row reading "Profile — 0 files" would suggest
        something is missing rather than simply absent.
        """
        plan = []
        # THE TURNED i1PROFILER EXPORT IS NEVER COPIED BY NAME (beta, review
        # 4.3.17 r3, SF-2). Its exact files, beside the chart or in exports/,
        # are taken out of every pattern; the chart group then carries them
        # only when their order names the chart being copied, by its SHA-256,
        # the rule `ti2_loader._copy_files` follows. A stale order (an
        # earlier chart of this name) is not carried at all.
        #
        # ONLY THOSE FILES ARE TAKEN OUT, AND NOTHING ELSE (review 4.3.17 r4,
        # SF-1). A file two groups' patterns both match (`merged.ti3` in a
        # project called "merged") is listed under both, as 4.3.16 listed it:
        # the confirmation window's rows and sizes are 4.3.16's to the byte.
        # The comparison is on the composed spelling (r4, NIT-1), so a stale
        # order stored decomposed, off an HFS+ volume, is still recognised.
        turned_every, carry = self._turned_files_to_carry(source)
        turned_keys = {nfc(str(q)) for q in turned_every}
        for group, patterns in self.DUPLICATE_GROUPS:
            if groups is not None and group not in groups:
                continue
            found: list[Path] = []
            for pat in patterns:
                # THE STEM GOES IN ESCAPED. These are templates, so the folder
                # name lands inside a pattern whatever the call looks like — and
                # a project called `Chart [v2]` then copied its `.ti1` and none
                # of its pages, while one called `Chart*A` would have copied a
                # different project's. `{stem}` never appears in the
                # multi-segment patterns, so escaping is a no-op for those.
                filled = pat.format(stem=glob_escape(nfc(source.stem)))
                # `chart/**/*` and friends are multi-segment and carry no stem,
                # so `Path.glob` is still right for them; the stem patterns are
                # all single names and go through the accent-blind matcher, or
                # a duplicate of a project restored from an HFS+ volume copies
                # the chart's metadata and none of its pages.
                hits = (sorted(source.dir.glob(filled)) if "/" in filled
                        else files_matching(source.dir, filled))
                for p in hits:
                    if (pat in self.ANY_PROFILE
                            and p.name.lower() in self.DUPLICATE_NOT_THE_PROFILE):
                        continue
                    if (p.is_file() and p not in found
                            and nfc(str(p)) not in turned_keys):
                        found.append(p)
            if group == "chart":
                found.extend(carry)
            if found:
                total = 0
                for p in found:
                    try:
                        total += p.stat().st_size
                    except OSError:      # vanished between glob and stat
                        pass
                plan.append((group, found, total))
        return plan

    @staticmethod
    def _turned_files_to_carry(source: Run) -> "tuple[set, list[Path]]":
        """``(every turned file of the run, the ones a duplicate carries)``.

        The second list is empty unless an order beside the chart or in
        ``exports/`` names *source*'s chart by its SHA-256 (``turned_order_
        for``), and then holds that order's own files. With no turned files
        nothing is hashed: whether one exists is asked first."""
        every = {q for f in I1ProfilerTurnedFiles.for_chart(source.chart_ti2)
                 for q in _as_on_disk(f.all())}
        if not every:
            return set(), []
        from workflow.i1profiler_turned import turned_order_for
        order = turned_order_for(source.chart_ti2)
        if order is None:
            return every, []
        files = I1ProfilerTurnedFiles(order.path.parent, source.chart_ti2.stem)
        return every, _as_on_disk(files.all())

    @staticmethod
    def _carry_merged_turned_order(source: Run, new_run: Run) -> None:
        from workflow.i1profiler_turned import (turned_order_for,
                                                write_merged_order)
        if not I1ProfilerTurnedFiles(new_run.exports_dir,
                                     source.chart_ti2.stem).order.is_file():
            return
        order = turned_order_for(source.chart_ti2)
        if order is not None:
            write_merged_order(order, I1ProfilerTurnedFiles(
                new_run.exports_dir, source.chart_ti2.stem).order)

    def _extra_profiles(self, source: Run) -> "set[Path]":
        """The profiles :meth:`duplicate_run` copies only because they lie in
        the run's folder (:data:`ANY_PROFILE`): ChromIQ does not work with them,
        though it may have made one (the ICC version 4 twin)."""
        named = [pat.format(stem=glob_escape(nfc(source.stem)))
                 for pat in dict(self.DUPLICATE_GROUPS)["profile"]
                 if pat not in self.ANY_PROFILE]
        return (set(files_matching(source.dir, *self.ANY_PROFILE))
                - set(files_matching(source.dir, *named)))

    @staticmethod
    def _can_be_read(path: Path) -> bool:
        """Every byte of *path*, not only its first."""
        try:
            with open(path, "rb") as fh:
                while fh.read(1 << 20):
                    pass
            return True
        except OSError:
            return False

    def duplicate_run(self, source: Run,
                      groups: "tuple[str, ...] | None" = None, *,
                      left_out: "list[str] | None" = None) -> Run:
        """Copy *source*'s work into a brand-new run and make it current.

        Knut and Sebastian chose this over archiving a run's files whenever its
        chart was regenerated (#130, 2026-08-01, "course B"). His reasoning:
        moving everything into ``old/`` "basically means to start fresh, and
        that is better done by making a new run". So nothing is ever moved or
        overwritten — the source run is untouched, and the copy is somewhere
        new to carry on from.

        The new run gets a **fresh** ``meta.json`` recording ``duplicated_from``.
        Copying the old one would have given the new folder a manifest naming
        the old run — the exact kind of silent mismatch this model exists to
        prevent.

        *left_out* receives the names of extra profiles that could not be
        read and are missing in the copy (4.3.134); the caller tells the
        person. A file of the run's own that cannot be copied still ends the
        whole duplicate, and so does an extra one when the fault is not its
        own (a full disk).
        """
        # *groups* limits WHAT is copied, to the names in `DUPLICATE_GROUPS`.
        # None keeps the whole run, which is what the Duplicate button means.
        # `("chart",)` is what an IMPORT needs (§I.9): the copy gets the chart
        # the incoming measurement belongs to and nothing else. Copying the
        # whole run there was driven on a real project and made a run that
        # contradicted itself — the copy carried a measurement, a profile,
        # `reads/`, `reports/` and a 153 KB export, every one of them orphaned
        # the moment the import wrote its own `.ti3` over the top.
        plan = self.duplicate_run_plan(source, groups)
        # A carried turned file goes into the new run's exports/, wherever it
        # sat (the TI2 layout editor writes it beside the chart), as
        # Create Chart and `ti2_loader._copy_files` place it.
        turned_names = {nfc(q.name) for q in I1ProfilerTurnedFiles(
            source.dir, source.chart_ti2.stem).all()}
        extra = self._extra_profiles(source)
        new_run = self.new_run()
        try:
            for _group, files, _size in plan:
                for src in files:
                    if (_group == "profile" and src in extra
                            and not self._can_be_read(src)):
                        log.warning("Duplicate: %s cannot be read and is left "
                                    "out of the copy", src.name)
                        if left_out is not None:
                            left_out.append(src.name)
                        continue
                    rel = src.relative_to(source.dir)
                    dst = new_run.dir / rel
                    if (_group == "chart" and nfc(src.name) in turned_names
                            and src.parent in (source.dir, source.exports_dir)):
                        dst = new_run.exports_dir / src.name
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, dst)
            # The copy's order file holds every order the source's chart has,
            # from both places, so the copy pairs and refuses a turned
            # measurement exactly as the source does (review 4.3.18 r2, NIT5).
            if groups is None or "chart" in groups:
                self._carry_merged_turned_order(source, new_run)
        except OSError:
            # A half-copied run is worse than none: it would look like a real
            # run and measure into a chart that is missing pages. Undone here
            # directly rather than through run_delete, whose delete also
            # RENUMBERS the remaining runs — this run never existed as far as
            # the user is concerned, so nothing else may move.
            log.exception("Duplicating %s failed — removing the partial run",
                          source.id)
            self._discard_run(new_run, just_created=True)
            raise
        self._copied_reports_name_the_new_run(source, new_run, plan)
        meta = new_run.load_meta()
        src_meta = source.load_meta()
        meta.duplicated_from = source.id
        # EVERYTHING THE COPIED FILES ARE DESCRIBED BY COMES ACROSS WITH THEM.
        # `per_target_settings.md` §6.3: *"Duplicate run — the copy takes the
        # source's settings, since it takes the source's chart."* Carried by
        # exhaustive partition rather than an allow-list, so a NEW RunMeta field
        # cannot be silently forgotten: `DUPLICATE_META_CARRY | _FRESH` must
        # equal every field, and a test fails the day it does not.
        #
        # Safe in this direction because every carried value already describes a
        # file the copy has: a duplicate can only reach a state its source was
        # already in, never invent one. Each of the seven exceptions in _FRESH
        # names either an identity the copy must not claim or a file it does not
        # have.
        for _field in DUPLICATE_META_CARRY:
            setattr(meta, _field, getattr(src_meta, _field))
        # THE COPY ANSWERS WITH THE PROFILE ITS SOURCE ANSWERS WITH (review
        # S5): when both chart.icc and merged.icc came across, the build record
        # is what says which one the last build wrote (`built_profile_icc`).
        # And since 4.3.134 (Sebastian, 2026-12-28) whenever the profile it
        # answers with came across: the record also says from which readings
        # (M0, M1 or M2) and with which colorimetry that profile was built, and
        # without it Check & Refine, the report and the live colour check
        # judged the copy's M1 profile as if nothing were known about it.
        if src_meta.profile_build and self._profile_came_along(source, new_run):
            meta.profile_build = dict(src_meta.profile_build)
        # …and so does what the user wrote about it. The description is marked
        # as a copy so two runs cannot read as the same work, and the marker
        # goes at the START where it can be seen without scrolling the field —
        # Sebastian's point, and the specification's §5 T5.2. An empty
        # description stays empty: this feature never invents text, and
        # "(copy) " on its own would describe nothing. Knut, beta.148: *"The
        # new run 4 created gets the 'Run 4 Description' cleared."*
        meta.description = (f"(copy) {src_meta.description}"
                            if src_meta.description else "")
        new_run.save_meta(meta)
        log.info("Duplicated %s into %s (%d files)", source.id, new_run.id,
                 sum(len(f) for _g, f, _s in plan))
        return new_run

    @staticmethod
    def _profile_came_along(source: Run, new_run: Run) -> bool:
        """Is the profile *source* answers with in *new_run* too, under the
        same name? Then its build record is as true there."""
        built = source.built_profile_icc()
        return built.is_file() and (new_run.dir / built.name).is_file()

    def _copied_reports_name_the_new_run(self, source: Run, new_run: Run,
                                         plan) -> None:
        """The reports :meth:`duplicate_run` copied now name *new_run*, not
        *source* (Knut, #182 C4: a report in a run is only related to that
        run; `core.report_refs.duplicate_references_plan`). The copy is made
        by then, so a failure is logged, never raised: the run is real."""
        copied = [new_run.dir / src.relative_to(source.dir)
                  for _g, files, _s in plan for src in files
                  if src.suffix.lower() == ".json"
                  and src.name.startswith("report_")]
        if not copied:
            return
        try:
            from core.report_refs import (apply_plan,
                                          duplicate_references_plan,
                                          project_names)
            refs = duplicate_references_plan(
                self.root, project_names(self.root, self.target_name),
                copied, source.id, new_run.id)
            if refs and not apply_plan(refs):
                log.error("the reports copied into %s could not be pointed "
                          "at it; they still name %s", new_run.id, source.id)
        except Exception:                            # noqa: BLE001
            log.warning("could not point the reports copied into %s at it",
                        new_run.id, exc_info=True)

    def _discard_run(self, run: Run, *, just_created: bool = False) -> None:
        """Remove a run that was created but never became real.

        Only for undoing a failed :meth:`duplicate_run`. Deliberately NOT the
        Delete button's path: that one renumbers the runs after it, which is
        right when a user deletes a run they have seen and wrong for one that
        existed for a fraction of a second.
        """
        # ONLY IF IT REALLY NEVER BECAME REAL.
        #
        # This is an undo for a duplicate that failed, and it assumed the folder
        # it is about to remove was made moments ago and holds nothing. That is
        # not guaranteed: `new_run()` allocates from the MANIFEST, `ensure_dir()`
        # is `exist_ok=True`, and `Project.load` never reconciles the two — so a
        # manifest that has lost track of a run hands back a folder that already
        # holds somebody's `.ti3` and `.icc`, and this then destroyed it with no
        # archive and nothing in the Trash. Measured, 2026-08-31.
        #
        # A folder holding results is not "a run that never became real", so it
        # is kept and the manifest is left pointing at it. Loud, because the
        # duplicate still failed and somebody has to know why the tidy-up did
        # not happen.
        # RECURSIVELY, AND NOT ONLY THE RESULT SUFFIXES.
        # A first attempt filtered top-level files by suffix, which still
        # destroyed a printed but unmeasured chart (real ink and paper), the
        # `reads/`, `verifications/` and `reports/` folders, the run's OWN
        # `old/` archive, its `meta.json`, and an unconverted `.txt` — measured,
        # with nothing in the Trash. The honest question is not "does this look
        # like a result?" but "did somebody make anything in here?", and the
        # only safe answer scans the whole folder.
        #
        # `_next_run_index` now refuses to hand out an occupied folder at all,
        # so this should never fire. It stays because it is the last thing
        # between a bug of ours and somebody's work, and because that is exactly
        # what the previous version was assumed to be.
        # *just_created* is the ONE caller that made this folder moments ago and
        # knows every file in it is a copy it made itself: `duplicate_run`'s own
        # rollback. Without it the guard below fired on every failed duplicate —
        # the copied files looked exactly like somebody's work — so the undo
        # NEVER ran and a half-copied run was left in the manifest, which this
        # method's own docstring calls worse than none. The guard was written to
        # stop a folder that PRE-EXISTED being destroyed; it must not stop a
        # folder being cleaned up by the code that created it.
        _skip = {"meta.json"}
        _keep = [] if just_created else [
            q for q in run.dir.rglob("*")
            if q.is_file() and q.name not in _skip]
        if _keep:
            log.error("run %s was not discarded: it holds %d file(s) somebody "
                      "made (%s). The failed duplicate is left in place rather "
                      "than destroying them.", run.id, len(_keep),
                      ", ".join(p.name for p in _keep[:4]))
            return
        shutil.rmtree(run.dir, ignore_errors=True)
        if run.id in self._manifest.runs:
            self._manifest.runs.remove(run.id)
        if self._manifest.current_run == run.id:
            self._manifest.current_run = (self._manifest.runs[-1]
                                          if self._manifest.runs else "")
        self.save_manifest()

    def _next_run_index(self) -> int:
        """The next free run number — free ON DISK as well as in the manifest.

        THE MANIFEST IS NOT THE ONLY TRUTH. This counted only the runs the
        manifest lists, while `ensure_dir()` is `exist_ok=True` and
        `Project.load` never reconciles the two. So a manifest that has lost
        track of a run — a hand-edited file, a restore, a crash between the
        folder being made and the manifest being saved — handed the NEXT caller
        a folder that already held somebody's chart, measurement and profile.
        `duplicate_run` then copied straight over them: measured, with the
        operation reporting success and nothing in the Trash.

        Skipping numbers whose folder exists costs a directory listing once per
        new run, and no caller can then be handed occupied ground. A gap in the
        numbering is not a fault: run folders are named, not counted.
        """
        n = 0
        for rid in self._manifest.runs:
            m = re.match(r"run(\d+)$", rid)
            if m:
                n = max(n, int(m.group(1)))
        n += 1
        try:
            while (self.runs_root / f"run{n}").exists():
                log.warning("run%d exists on disk but not in the manifest — "
                            "skipping it rather than building on top of "
                            "somebody's work", n)
                n += 1
        except OSError:          # unreadable runs/ — the caller will fail louder
            pass
        return n

    # ---- exports
    def ensure_exports_dir(self) -> Path:
        self.exports_dir.mkdir(parents=True, exist_ok=True)
        return self.exports_dir


# ---------------------------------------------------------------------------
# FileManager — thin wrapper holding target_name + settings, exposing a
# Project for the current working folder.
# ---------------------------------------------------------------------------

class FileManager:
    def __init__(self, settings: "AppSettings") -> None:
        self._settings = settings
        self._target_name: str = ""
        self._project: Project | None = None
        # Told whenever a project starts or stops being NAMED. The UI's
        # "is a project open?" state used to be refreshed off the Profile-run
        # bar's `changed` signal — a signal about the BAR, while the state it
        # reads lives here. Every route that named a project without moving the
        # bar therefore left the masthead stale, which is how Close Project
        # stayed greyed after Generate and after Open Chart File (#164).
        # A plain callback list, not a Qt signal: FileManager is not a QObject
        # and the test doubles that stand in for it are not either.
        self._named_state_listeners: list = []
        # #130 (Knut): projects may be organised in SUB-folders of the ChromIQ
        # folder. When a nested project is opened, this holds its actual root so
        # working_dir() resolves there instead of <ChromIQ>/<name>. Dropped by
        # set_target_name only when the name names a DIFFERENT project (a fresh
        # project always lives directly under the ChromIQ folder).
        self._project_root_override: "Path | None" = None

    # ---- target name
    @staticmethod
    def strip_workfile_ext(name: str) -> str:
        """Strip any trailing ChromIQ work-file extension(s) from a target name.

        Handles stacked extensions ("chart.icm.ti3" -> "chart") so a name
        pasted from an existing generated file can't poison a new session.
        Dots that are not a known extension (e.g. "Pro.1000") are preserved.
        """
        s = name.strip()
        while True:
            stem, dot, ext = s.rpartition(".")
            if dot and ("." + ext.lower()) in _WORKFILE_EXTS:
                s = stem.rstrip()
                continue
            return s

    @staticmethod
    def _sanitise(name: str) -> str:
        """The folder name ChromIQ makes from a typed (or on-disk) project name.

        AN ACCENT IS PART OF THE NAME. "Müller" is one character on a Mac
        keyboard (U+00FC) and two — "u" plus a combining diaeresis — when the
        same name arrives from a zip, a backup, a sync client or an HFS+
        volume. Composing to NFC first means one spelling reaches the folder
        name, the manifest, the chart stems and the name box, so the box can no
        longer read "Mu_ller" for a project called "Müller" on disk.

        NFC ALONE IS NOT ENOUGH. Thai, Devanagari, Hebrew niqqud and Arabic
        harakat have marks with no composed form to normalise to, so the
        character class has to admit combining marks as well — see
        ``_MARK_CATEGORIES`` above.

        A NAME ALREADY ON DISK IS A FIXED POINT, and that is why this function
        does NOT cap the length or refuse the Windows device names. It is also
        the function that RESOLVES an existing folder: ``open_project_at``
        cleans a folder's own name to derive the target name, and
        ``working_dir`` re-cleans it to decide whether the project is where it
        says it is — so a rule that shortened a long name or turned ``CON`` into
        something else would move somebody's existing project (Basti's ruling;
        ``tests/test_project_name_keeps_its_accents.py`` pins it name by name).

        Those two rules belong at the door instead, where the name is still
        somebody's typing rather than a folder that exists:
        ``ui.dialogs.name_prompt.validate`` caps at 120 UTF-8 bytes and refuses
        the device names, and every route that accepts a NEW name goes through
        it — see ``tests/test_a_new_project_name_goes_through_one_door.py``.
        """
        s = unicodedata.normalize("NFC", name).strip().replace(" ", "-")
        out: list[str] = []
        run_of_illegal = False
        for ch in s:
            if ch.isalnum() or ch in "_-.":
                out.append(ch)
                run_of_illegal = False
            elif (unicodedata.category(ch) in _MARK_CATEGORIES
                    and not _is_variation_selector(ch)
                    and out
                    and (out[-1].isalnum()
                         or unicodedata.category(out[-1]) in _MARK_CATEGORIES)):
                # A COMBINING MARK IS PART OF THE LETTER IT SITS ON — but only
                # when there is a letter under it. An orphan mark (nothing
                # before it, or a base that was itself illegal) is dropped with
                # the run it belongs to.
                out.append(ch)
                run_of_illegal = False
            elif not run_of_illegal:
                out.append("_")
                run_of_illegal = True
        s = _TRAIL.sub("", "".join(out))
        # A FOLDER WHOSE NAME IS A COMBINING MARK HAS NO VISIBLE NAME AT ALL,
        # and that stays impossible without a second guard: the FIRST mark in a
        # name has nothing under it, so it is dropped with the illegal run, and
        # every mark that survives therefore sits behind an alphanumeric base.
        # A marks-only name still cleans down to the same "session" an empty
        # one does. Asserted over 20,000 random names in
        # tests/test_project_name_keeps_its_accents.py.
        return s or "session"

    def set_target_name(self, name: str) -> None:
        _was = self._project_identity()
        cleaned = self.strip_workfile_ext(name)
        new_name = self._auto_name() if not cleaned.strip() else self._sanitise(cleaned)
        # #130 (Knut): a nested project keeps its real location as long as the
        # name still names THAT project. Re-applying the unchanged name is
        # routine — the Create Chart name field, every preset and Generate all
        # do it — and used to drop the override, so working_dir() silently
        # jumped to <ChromIQ>/<name> and the next project() call CREATED an
        # empty duplicate there. Everything the user did afterwards (importing a
        # chart, replacing a verification, adding a run) then landed in that
        # phantom project instead of the one on screen. A genuinely different
        # name means a different, fresh project, which always lives directly
        # under the ChromIQ folder — so the override is dropped in that case.
        # THE FOLDER'S OWN SPELLING WINS OVER THE TYPED ONE. On a filesystem
        # that does not distinguish `Chart` from `chart` — Windows, and a
        # DEFAULT macOS APFS volume, which is the half everyone forgets —
        # typing the other case opens the same folder while leaving the typed
        # spelling as the target name. `Run.stem` is the project folder's name,
        # so the run then built `chart.ti2` beside the `Chart.ti2` already
        # there: two chart chains in one run, each invisible to the other,
        # because `stem_files` compares spellings. Measured on macOS, not
        # reasoned (`tests/test_two_names_differing_only_by_case.py`).
        #
        # `(parent / new_name).exists()` is the FILESYSTEM's own answer to "are
        # these two the same folder", so nothing is adopted on a case-sensitive
        # volume, where `Chart` and `chart` really are two projects.
        new_name = _existing_folder_spelling(self.root_dir(), new_name)
        ov = self._project_root_override
        if ov is None or self._sanitise(ov.name) != new_name:
            self._project_root_override = None
        self._target_name = new_name
        # Invalidate cached Project — new name = different folder.
        self._project = None
        log.debug("Target name set to: %s (root %s)", self._target_name,
                  self.working_dir())
        self._notify_named_state(_was)

    def start_new_project(self, name: str) -> None:
        """Point at a BRAND-NEW project called *name*, directly under the ChromIQ
        folder — even when a project of the same name is currently open from a
        sub-folder.

        ``set_target_name`` deliberately keeps a nested project's location when
        the name still refers to it (#130), so the "start a new project" flows
        say what they mean here instead of relying on that side effect.
        """
        self._project_root_override = None
        self.set_target_name(name)

    def close_project(self) -> None:
        """Forget the current project entirely, leaving this file manager in the
        state a freshly started ChromIQ has.

        #130 (Knut, 2026-07-29): after "Delete the whole project" the name was
        still set here, so the very next thing that asked for the project —
        switching to another tab was enough — CREATED the folder again, and the
        location line proudly showed a project the user had just deleted and
        never asked to have back.

        Clearing the name is what makes that impossible: with no name there is
        nothing for :meth:`project` to be called about, exactly as at launch.
        """
        _was = self._project_identity()
        self._target_name = ""
        self._project_root_override = None
        self._project = None
        log.info("Project closed — back to the state a fresh start has")
        self._notify_named_state(_was)

    def add_named_state_listener(self, callback) -> None:
        """Call *callback* whenever the project that is open CHANGES — including
        one project being swapped for another, not only opened or closed."""
        if callback not in self._named_state_listeners:
            self._named_state_listeners.append(callback)

    def _project_identity(self) -> "tuple[bool, str]":
        """What "which project is open" means, for change detection.

        The FOLDER, not the name: a project opened from a sub-folder has the
        same name as a different one at the top level, and swapping between them
        changes everything about where a build goes. Asking never creates
        anything — `working_dir()` is only consulted when something is named.
        """
        if not self.is_named():
            return (False, "")
        try:
            return (True, str(self.working_dir()))
        except OSError:
            return (True, self._target_name)

    def _notify_named_state(self, was) -> None:
        """Fire the listeners, but only on an actual change.

        WAS NAMED↔UNNAMED ONLY, AND THAT WAS TOO NARROW. `set_target_name` runs
        on every keystroke path, every preset and every Generate, so re-notifying
        on each would be churn — but a build that adopts a DIFFERENT project
        while one is already open changed nothing this could see, and the Create
        Chart hint that says "you already have a project with this name" went on
        showing after the app had opened exactly that project. Compare the folder
        instead: churn is still avoided, and a swap is no longer invisible.

        *was* is what :meth:`_project_identity` returned before the change. A
        bare ``bool`` is still accepted, because that is what this took for a
        year and a caller elsewhere may still pass one.
        """
        if isinstance(was, bool):
            was = (was, "" if not was else "?")
        if tuple(was) == self._project_identity():
            return
        for cb in list(self._named_state_listeners):
            try:
                cb()
            except Exception:      # noqa: BLE001 — a listener must never
                log.exception("project-change listener failed")   # break a rename

    def is_named(self) -> bool:
        """Whether a project has a NAME yet — without inventing one.

        Weaker than :meth:`has_project`, which also wants the manifest on disk.
        Use this where the question is "may I write into the project folder?"
        during the moments when a project is being created and its
        ``project.json`` does not exist yet. Like `has_project`, asking never
        creates anything — which is the whole point, since `get_target_name()`
        does (#164).
        """
        return bool(self._target_name) or self._project_root_override is not None

    def has_project(self) -> bool:
        """Whether a project is open at all — i.e. something is named AND its
        folder holds a manifest. Asking this never creates anything, which is
        what makes it safe to call from a UI refresh."""
        if not self._target_name and self._project_root_override is None:
            return False
        try:
            return (self.working_dir() / "project.json").exists()
        except OSError:
            return False

    def open_project_at(self, root: "Path") -> None:
        """Open a project at its ACTUAL folder *root*, which may be nested in a
        sub-folder of the ChromIQ folder (#130, Knut). working_dir() then
        resolves there rather than <ChromIQ>/<name>."""
        _was = self._project_identity()
        root = Path(root)
        self._target_name = self._sanitise(root.name)
        self._project_root_override = root
        self._project = None
        log.debug("Opened nested project at: %s", root)
        self._notify_named_state(_was)

    def project_root_override(self) -> "Path | None":
        return self._project_root_override

    def get_target_name(self) -> str:
        if not self._target_name:
            self._target_name = self._auto_name()
        return self._target_name

    @classmethod
    def default_target_name(
        cls,
        printer: str = "Printer",
        paper: str = "Paper",
        papertype: str = "Type",
        instrument: str = "Instr",
    ) -> str:
        """The name ChromIQ suggests when nobody has typed one.

        THE APP MUST NOT PROPOSE A NAME IT WOULD THEN REFUSE. Four real
        descriptions joined together get long — "Canon PIXMA PRO-300 series",
        "Hahnemuehle Photo Rag 308", "Matte Fine Art" and "i1Pro 3 Plus" make
        **97 characters**, against a cap of 80 (`core.path_budget`). Before that
        cap existed the 120-byte one hid it; with the Windows path budget in
        place, the suggestion would have been rejected by the door the moment
        Generate was pressed, and the person would have been told to shorten a
        name they never wrote.

        So the DESCRIPTION is trimmed and the timestamp is kept whole: the
        stamp is what makes two suggestions different from each other, and a
        truncated one would make two builds a minute apart collide.
        """
        ts = datetime.now().strftime("%Y-%m-%d_%H-%M")
        head = "_".join(cls._sanitise(p)
                        for p in (printer, paper, papertype, instrument))
        try:
            from core.path_budget import name_budget
            room = name_budget() - len(ts) - 1
        except Exception:                # noqa: BLE001 — never fail to name
            room = len(head)
        if room > 0 and len(head) > room:
            head = _TRAIL.sub("", head[:room].rstrip("-_."))
        return f"{head}_{ts}"

    def _auto_name(self) -> str:
        return self.default_target_name()

    # ---- folder resolution
    def root_dir(self) -> Path:
        custom = self._settings.get("custom_output_path", "")
        return Path(custom) if custom else default_output_root()

    def working_dir(self) -> Path:
        # A nested project (opened from a sub-folder) resolves at its actual
        # location; every other project lives directly under the ChromIQ folder.
        ov = self._project_root_override
        if ov is not None and self._sanitise(ov.name) == self.get_target_name():
            return ov
        return self.root_dir() / self.get_target_name()

    def preview_project_root(self, raw_name: str) -> Path | None:
        """Compute the project root for a not-yet-set target name.

        Used by UI live-validation (e.g. tab_chart's "is there a calibration
        file for this project?" check). Returns None if the cleaned name is
        empty.
        """
        cleaned = self.strip_workfile_ext(raw_name)
        if not cleaned.strip():
            return None
        return self.root_dir() / self._sanitise(cleaned)

    def resolved_root_for_name(self, raw_name: str) -> "Path | None":
        """Where a build under *raw_name* would ACTUALLY land.

        :meth:`preview_project_root` answers ``<ChromIQ>/<name>`` and nothing
        else. That is right for a fresh name and wrong for the name of a NESTED
        project that is already open: :meth:`set_target_name` deliberately keeps
        such a project where it is, so the build goes to the sub-folder while
        the preview pointed at the top level. Asking the wrong one is not
        academic — a window offered to replace ``<ChromIQ>/test`` while the
        build wrote to ``<ChromIQ>/Group-A/test``, so one click emptied a
        project the build never touched.

        This mirrors ``set_target_name`` + ``working_dir()`` exactly, and
        creates nothing.
        """
        cleaned = self.strip_workfile_ext(raw_name)
        if not cleaned.strip():
            return None
        name = self._sanitise(cleaned)
        ov = self._project_root_override
        if ov is not None and self._sanitise(ov.name) == name:
            return ov
        return self.root_dir() / name

    def ensure_folder(self) -> Path:
        d = self.working_dir()
        d.mkdir(parents=True, exist_ok=True)
        log.debug("Working dir: %s", d)
        return d

    # ---- project access (the new API)
    def project(self) -> Project:
        """Return the Project for the current target.

        Creates ``project.json`` + ``runs/run1/`` on first call for a target.
        Subsequent calls return the cached project (invalidated by
        ``set_target_name``).
        """
        if self._project is None:
            root = self.working_dir()
            self._project = Project.create_or_load(root, self.get_target_name())
        return self._project

    def target_snapshot(self) -> tuple:
        """What is open right now, so a caller can put it back.

        Used where a question is asked AFTER the project has been switched — the
        question has to be about the right run, and its "no" has to leave the
        app where it found it.
        """
        return (self._target_name, self._project_root_override)

    def restore_target(self, snapshot: tuple) -> None:
        """Put back what :meth:`target_snapshot` recorded."""
        _was = self._project_identity()
        self._target_name, self._project_root_override = snapshot
        self._project = None
        log.info("target restored to %r", self._target_name or "(nothing open)")
        self._notify_named_state(_was)

    def forget_cached_project(self) -> None:
        """Drop the cached :class:`Project` so the next call re-reads the disk.

        The UI needs this after it has changed a project folder underneath the
        file manager (a Replace empties it), and was reaching into
        ``_project`` to do it.
        """
        self._project = None

    def rename_existing_project(self, old: "str | Path", new_name_raw: str) -> Path:
        """Move the project folder ``old_name`` to the sanitised ``new_name`` and
        fix every artefact stem + the manifest inside it.

        Used when the user changes the Output name after a first generate and
        chooses "rename". Makes the renamed project the current target. Returns
        the new root.

        Raises ``FileExistsError`` if a project already occupies the new name,
        and ``FileNotFoundError`` if ``old_name`` is not a project on disk.
        """
        # A NESTED PROJECT IS RENAMED WHERE IT LIVES. Both sides used to be
        # derived from `root_dir()`, so for a project opened from a sub-folder
        # this raised `FileNotFoundError` — and the one caller answers that by
        # "creating fresh instead", which leaves an empty project at the new
        # name and abandons the real one in its sub-folder. Measured.
        #
        # A PATH MAY BE PASSED, and the UI does. Resolving a NAME here while the
        # caller shows the user a folder it resolved differently is how the
        # window came to name one project and the delete to take another; the
        # caller now hands in the folder it displayed.
        old_root = (Path(old) if isinstance(old, Path)
                    else self.resolved_root_for_name(old))
        if old_root is None:
            raise ValueError("Empty target name")
        cleaned = self.strip_workfile_ext(new_name_raw)
        if not cleaned.strip():
            raise ValueError("Empty target name")
        # The NEW name goes beside the old project, not at the top level: a
        # rename must not also move a project out of the group it is filed in.
        new_root = old_root.parent / self._sanitise(cleaned)
        if not (old_root / Project.MANIFEST).exists():
            raise FileNotFoundError(old_root)
        if same_spelling(new_root, old_root):
            # **THE FOLDER ALREADY HAS THE NAME; ITS FILES MAY NOT (#182
            # K26).** A project duplicated or renamed outside ChromIQ ("X
            # copy", or "X-2") is opened from a folder whose name is not
            # the name its files and project.json carry, and every run then
            # looks for files that are not there (`Run.stem` is the folder's
            # name). This returned here and renamed nothing, so it could not
            # repair that case; the files are renamed in place instead.
            proj = Project.load(old_root)
            if nfc(proj.target_name) != nfc(new_root.name):
                _was = self._project_identity()
                proj.rename(new_root.name)
                self._target_name = new_root.name
                self._project_root_override = (
                    new_root if new_root.parent != self.root_dir() else None)
                self._project = proj
                self._notify_named_state(_was)
            return old_root
        # **A NAME THAT DIFFERS ONLY IN CASE IS THIS FOLDER, NOT ANOTHER ONE
        # (#182 beta 38, F1).** On a case-insensitive volume `new_root.exists()`
        # is True about the project itself; it is renamed in two steps,
        # through a temporary name, instead of refused as taken.
        case_only = same_entry(old_root, new_root)
        if new_root.exists() and not case_only:
            raise FileExistsError(errno.EEXIST, "already exists", str(new_root))

        _was = self._project_identity()
        if case_only:
            moved = _rename_via_temporary(old_root, new_root)
        else:
            # NOT `shutil.move`: where the system refuses the rename (on
            # Windows any file open in another program), it copies the folder
            # and deletes the original as far as it can, which leaves two
            # halves. Beside itself a folder is renamed, or it is not.
            old_root.rename(new_root)
            moved = [(old_root, new_root)]
        try:
            proj = Project.load(new_root)
            proj.rename(new_root.name)
        except Exception as why:
            # The files are as they were (`Project.rename` undoes its own
            # steps); the folder goes back too, so nothing has moved.
            half = why if isinstance(why, ProjectRenameHalfDone) else None
            at = new_root
            for a, b in reversed(moved):
                try:
                    Path(b).rename(a)
                    at = Path(a)
                except OSError as exc:
                    log.error("could not move %s back to %s: %s", b, a, exc)
                    raise ProjectRenameHalfDone(
                        at, half.files if half else [],
                        half.why if half else why) from why
            if half is not None:
                half.folder = at
                half.files = [at / f.relative_to(new_root) for f in half.files]
            raise
        from core.stored_paths import follow_rename, follow_rename_in_settings
        follow_rename(old_root, new_root)
        follow_rename_in_settings(self._settings, old_root, new_root)
        self._target_name = new_root.name
        # Keep the override pointing at where the project now is, or a nested
        # one silently detaches the moment it is renamed.
        self._project_root_override = (
            new_root if new_root.parent != self.root_dir() else None)
        self._project = proj
        # A rename changes which folder is open and told nobody at all.
        self._notify_named_state(_was)
        return new_root

    @staticmethod
    def name_its_files_carry(root: "Path") -> "str | None":
        """The name a project's files and ``project.json`` carry, when it is
        NOT its folder's name; None when they agree or cannot be read (#182
        K26, Knut 5792484060, Q5).

        A project copied or renamed outside ChromIQ (a duplicate "X copy") keeps
        the old name inside, and `Run.stem` is the folder's name, so such a
        project finds none of its charts, measurements or reports. Compared in
        NFC, as `Project.rename` compares names. Reads only."""
        root = Path(root)
        try:
            import json as _json
            data = _json.loads((root / Project.MANIFEST).read_text(
                encoding="utf-8"))
        except Exception:                         # noqa: BLE001
            return None
        stored = str((data or {}).get("target_name") or "")
        if not stored or nfc(stored) == nfc(root.name):
            return None
        return stored

    def project_has_built_profile(self, name: str) -> bool:
        """True if a project ``name`` exists on disk and any run holds a built
        ICC profile (the deliverable). Used to block renaming a profile once it
        has been created — at that point the embedded ICC description is baked
        in, so the user copies it to a new name instead (#70, Knut).
        """
        # `resolved_root_for_name`, not `preview_project_root`: for a project
        # open from a sub-folder the latter answers `<ChromIQ>/<name>`, which
        # does not exist — so this returned False for a project with an ICC
        # sitting in it, and the "you cannot rename a built profile" guard
        # never fired. Measured.
        root = self.resolved_root_for_name(name)
        if root is None or not (root / Project.MANIFEST).exists():
            return False
        try:
            proj = Project.load(root)
        except Exception as exc:  # noqa: BLE001 — a corrupt manifest isn't fatal here
            log.warning("Could not inspect project '%s' for a built profile: %s",
                        name, exc)
            return False
        return any(r.built_profile_icc().exists() for r in proj.all_runs())

    def delete_project_folder(self, name: "str | Path") -> bool:
        """Move a ChromIQ project folder to the system Trash.

        NOT `shutil.rmtree`, which is what this used to be. It removes
        everything it can reach and raises only at the end, so one unwritable
        sub-folder left a project half destroyed — measured through the target
        bar's own Delete, ten of twenty-nine files gone with `project.json`
        among them. This path is reached from the rename chooser instead of the
        bar, which is why it was missed when the others were fixed.

        Returns whether the folder went. False means nothing was touched.

        Guarded so a stray/empty name can never remove something unexpected: the
        folder must be INSIDE :meth:`root_dir` and contain a ``project.json``.
        Anything else is refused with a warning.

        "Inside", not "directly under": a project opened from a sub-folder of
        the ChromIQ folder is a real project, and this refused to delete it with
        nothing but a log line — so the rename chooser's Delete branch appeared
        to do nothing at all. The safety this guard exists for is unchanged:
        the target must still be under the ChromIQ folder, must not BE it, and
        must carry a manifest.
        """
        root = self.root_dir()
        self.delete_refused = ""
        # A PATH MAY BE PASSED, and the UI does — so that the folder the window
        # named is the folder that goes. See `rename_existing_project`.
        target = (Path(name) if isinstance(name, Path)
                  else self.resolved_root_for_name(name))
        if target is None:
            log.warning("Refusing to delete an empty project name")
            return
        try:
            inside = (target != root
                      and root.resolve() in target.resolve().parents)
        except OSError:
            inside = False
        if not inside:
            log.warning("Refusing to delete unsafe path: %s", target)
            return
        if not (target / Project.MANIFEST).exists():
            log.warning("Refusing to delete non-project folder: %s", target)
            return
        from core.trash import move_to_trash
        res = move_to_trash(target)
        if not res.ok:
            #: why, for the window that asked
            self.delete_refused = str(getattr(res, "reason", "") or "")
            log.warning("Could not move project folder %s to the Trash", target)
            return False
        log.info("Moved project folder %s to the Trash", target)
        return True

    def cwd_for_chart(self, *, cal_target: bool) -> Path:
        """Folder chart_creator must run targen/printtarg in.

        Calibration targets go to ``cal/`` (one calibration per project,
        shared across all runs). Normal chart generation goes to the
        current run's folder.
        """
        proj = self.project()
        return proj.calibration.ensure_dir() if cal_target else proj.current_run().ensure_dir()

    def chart_stem(self, *, cal_target: bool) -> str:
        """File stem chart_creator passes to targen/printtarg.

        Calibration targets resolve to ``<project>-cal``; profiling charts to
        the bare (sanitised) project name. printtarg prints this as the chart
        identifier on the page, so it must be descriptive (not the generic
        ``chart``/``calibration`` placeholders from the early redesign).
        """
        proj = self.project()
        return proj.calibration.stem if cal_target else proj.current_run().stem



# ---------------------------------------------------------------------------
# Looking at a project WITHOUT opening it (#: the typed-name gate, 2026-08-27)
# ---------------------------------------------------------------------------

def is_a_project(folder: "Path | None") -> bool:
    """True when *folder* is a ChromIQ project, and not merely a folder.

    ONE PLACE, BECAUSE BOTH LOADERS ANSWERED IT WITH `.exists()`. That is true
    of any folder at all, so the import door's collision line told a person, in
    red, that their plain folder of notes was "already a project" — about the
    folder whose NOT being one is the only reason that window opens (round 2,
    T1-D, driven 2026-09-02: `ROUND2/shots/repro-folder-win03.png`). The
    difference matters twice over: what is safe to say, and what "Replace it"
    is about to move aside.

    `is_file()` rather than `exists()`, because a `project.json` that is a
    directory is not a manifest either.
    """
    if folder is None:
        return False
    try:
        return (Path(folder) / Project.MANIFEST).is_file()
    except OSError:
        return False


#: The chart chain's own spelling: ``<stem>.<ext>`` and ``<stem>_NN.<ext>``.
#: The same predicate `_migrate_v1_to_v2._protected` uses to decide what must
#: never be swept into `cache/` — there it names the files that must STAY, here
#: the files that must MOVE, and it is one rule either way: these are the files
#: Argyll couples by stem, so they travel together or not at all.
def _chain_re(stem: str) -> "re.Pattern":
    return re.compile(rf"{re.escape(nfc(stem))}(_\d+)?\.[\w.]+\Z")


#: Characters that stop a string being the name of a CHILD of the folder it is
#: joined to. The three separators are obvious; ``:`` is the one that is not.
#: Windows resolves a bare drive spec against that drive's own current
#: directory, so ``Path(root) / "runs" / "D:"`` is ``D:`` — the other drive,
#: outside the project altogether — and ``"C:"`` collapses to the ``runs``
#: folder itself rather than a run inside it. The Windows spellings are refused
#: on every platform on purpose: a manifest travels with the project, so the
#: value being judged here may have been written on a different one.
_NOT_IN_A_FOLDER_NAME = ("/", "\\", "\0", ":")


def is_a_plain_folder_name(value: object) -> bool:
    """True when *value* can only ever name a child of the folder it joins.

    A MANIFEST IS A FILE PEOPLE CAN EDIT, AND PROJECTS GET MAILED AROUND.
    ``current_run`` reaches both the reader (`peek_project`) and the mover
    (`migrate_flat_project`) straight out of ``project.json``, and neither
    ``ProjectManifest.from_dict`` nor anything on the load path sanitises it.
    ONE rule in ONE place, because the two had their own and only one of them
    was strict enough: the mover's own check listed the three separators and
    missed the drive letter, which is the spelling that carries files out of a
    project on the platform where it matters.

    Leading or trailing blanks are refused as well. A run folder is named by
    ChromIQ (``run1``, ``run2``, …), never by a person, so a value that is not
    already clean is a value that has been tampered with or corrupted, and the
    honest response from something that MOVES somebody's measurements is to do
    nothing at all.
    """
    v = str(value or "")
    if not v or v != v.strip() or v.strip(".") == "":
        return False
    return not any(c in v for c in _NOT_IN_A_FOLDER_NAME)


def flat_legacy_chain(root: "Path | None") -> "list[Path]":
    """Every run-owned file sitting loose in the project folder *root*.

    THE LAYOUT THIS FINDS IS OLDER THAN THE ONE THE MIGRATION KNEW ABOUT, and
    that gap is the whole fault. `tests/golden/project_v1` — the fixture the
    v1→v2 matrix is tested against — already has `runs/`, so every test passed
    while `_migrate_v1_to_v2` iterated `runs/runN` and found nothing to do. But
    ChromIQ shipped a flatter layout before the folder redesign (`c1fe7a0b`,
    2026-05-27): the chart, the measurement and the profile sat directly in the
    project folder, with no `runs/` anywhere. A tester's three projects from
    2026-02 are exactly that, and loading them moved nothing while announcing
    that it had.

    Empty for a project already laid out in `runs/` — a v2 project keeps
    nothing matching the chain at its root, so asking is free and never
    misfires. Read-only: this never creates, moves or migrates anything.

    THE PROJECT'S OWN BOOKKEEPING IS NOT A RUN'S CHART, whatever it is called.
    The stem this matches on is the FOLDER's name, so a project a person names
    ``project`` makes ``project.json`` — its own manifest — match the chain
    exactly, and the mover then carried the manifest into ``runs/run1``. The
    manifest was written back at the root a moment later by `save_manifest`, so
    nothing was lost; what was left was a stray copy of it inside the run
    folder and, from the next open onwards, a warning on every single load
    saying the run "already holds 1 chart file(s) of its own". ``Where are my
    files.txt`` is the same trap for a folder hand-named ``Where are my files``.
    `_migrate_v1_to_v2` already protects these two names from being swept into
    `cache/` from INSIDE a run; they must equally never be picked UP from the
    project folder, and it is the same list either way.
    """
    if root is None:
        return []
    root = Path(root)
    rx = _chain_re(root.name)
    own = {nfc(Project.MANIFEST), nfc(Project.README)}
    try:
        return sorted(f for f in root.iterdir()
                      if f.is_file() and nfc(f.name) not in own
                      and rx.fullmatch(nfc(f.name)))
    except OSError:
        return []


def migrate_flat_project(root: "Path", run_id: str = "run1") -> int:
    """Move a pre-``runs/`` project's loose chain into ``runs/<run_id>/``.

    Returns how many files moved. **0 means the folder is exactly as it was
    found** — either there was nothing loose, or the move was refused. There is
    no third outcome: this never leaves a project half moved, which is the one
    failure a migration of somebody's measurements is not allowed to have.

    HOW IT REFUSES. If the run folder already holds a chain of its own, the
    loose files are not the same work and merging them would silently pick a
    winner per filename; if any single destination already exists, likewise.
    Both cases log and change nothing.

    HOW IT CANNOT HALF-FINISH. ``runs/`` is inside *root*, so every move is a
    same-volume ``os.replace`` — atomic per file, so no file is ever truncated
    or duplicated. Should one still fail (a permission change mid-run, a file
    locked by another program), the moves already made are put back before
    returning 0.
    """
    loose = flat_legacy_chain(root)
    if not loose:
        return 0
    root = Path(root)

    # A MANIFEST IS A FILE PEOPLE CAN EDIT, AND PROJECTS GET MAILED AROUND.
    # `run_id` reaches here from `project.json`'s `current_run`, and
    # `ProjectManifest.from_dict` does not sanitise it - only `peek_project`
    # does, for exactly this reason. Everything else that builds a path from it
    # only READS; this MOVES somebody's measurements, so a `current_run` of
    # "../.." would carry them out of the project altogether. Anything that is
    # not a plain folder name is refused, which here means the folder is left
    # exactly as it was found.
    #
    # THE CHECK USED TO BE WRITTEN OUT HERE AND IT WAS NOT THE SAME CHECK the
    # reader used. It listed the three separators and missed `:`, so a
    # `current_run` of "D:" was accepted and, on Windows, named the OTHER DRIVE
    # rather than a folder in this project - the one spelling that defeats a
    # traversal guard on the platform ChromIQ also ships to. `peek_project`
    # shares the rule now, so there is one of it.
    if not is_a_plain_folder_name(run_id):
        log.warning("flat migration: %r is not a usable run folder name - "
                    "leaving %s alone", run_id, root)
        return 0

    run_dir = root / "runs" / run_id
    rx = _chain_re(root.name)

    if run_dir.is_dir():
        try:
            held = [f for f in run_dir.iterdir()
                    if f.is_file() and rx.fullmatch(nfc(f.name))]
        except OSError as exc:
            log.warning("flat migration: cannot read %s (%s) — leaving %s alone",
                        run_dir, exc, root)
            return 0
        if held:
            log.warning(
                "flat migration: %s already holds %d chart file(s) of its own — "
                "leaving the %d loose file(s) in %s untouched",
                run_dir, len(held), len(loose), root)
            return 0

    plan = [(f, run_dir / f.name) for f in loose]
    clash = [d.name for _, d in plan if d.exists()]
    if clash:
        log.warning("flat migration: %s already exists in %s — leaving %s alone",
                    ", ".join(sorted(clash)[:3]), run_dir, root)
        return 0

    try:
        run_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        log.warning("flat migration: cannot create %s (%s) — leaving %s alone",
                    run_dir, exc, root)
        return 0

    done: "list[tuple[Path, Path]]" = []
    for srcf, dstf in plan:
        try:
            os.replace(srcf, dstf)
        except OSError as exc:
            log.error("flat migration: %s failed (%s) — putting %d file(s) back",
                      srcf.name, exc, len(done))
            for back_src, back_dst in reversed(done):
                try:
                    os.replace(back_dst, back_src)
                except OSError as undo_exc:      # pragma: no cover - disk gone
                    log.error("flat migration: could NOT put %s back: %s",
                              back_dst, undo_exc)
            return 0
        done.append((srcf, dstf))

    log.info("flat migration: moved %d file(s) from %s into runs/%s",
             len(done), root, run_id)
    return len(done)


def dir_holds(folder: "Path | None", path: "Path | None") -> bool:
    """True when *folder* is *path* or contains it, at any depth.

    The question every importer must ask before replacing a folder: "does the
    thing I am about to replace hold the file I am importing?" Both loaders
    asked it themselves, and both asked it wrong — comparing *folder* with the
    file's IMMEDIATE PARENT, so a measurement at `<work>/Canon/runs/run1/x.txt`
    did not match the name "Canon", and replacing that project destroyed the
    project, the profile and the file being imported. Measured: 8 files to 5,
    ending in FileNotFoundError.

    One copy, so the two loaders cannot drift again, and `same_dir` throughout
    because `==` and `.resolve()` both miss that APFS and Windows fold case and
    that a name typed in NFC never equals a folder created in NFD.
    """
    if folder is None or path is None:
        return False
    try:
        return same_dir(folder, path) or any(same_dir(folder, p)
                                             for p in Path(path).parents)
    except OSError:
        return False


def same_dir(a: "Path | None", b: "Path | None") -> bool:
    """True when *a* and *b* are the same directory on THIS filesystem.

    ``==`` on two Paths is a string comparison, and every interesting case
    defeats it: macOS and Windows treat ``REAL`` and ``real`` as one folder, a
    project opened through a symlink resolves elsewhere, and a name typed in NFC
    never equals a folder created in NFD. Each of those made ChromIQ call the
    project on screen "a different project" — and then offer to replace it.
    """
    if a is None or b is None:
        return False
    try:
        return Path(a).samefile(Path(b))
    except OSError:
        # samefile needs both to exist; before a project is created one does
        # not. Fall back to the strongest comparison that works on paths alone.
        return (os.path.normcase(os.path.realpath(a))
                == os.path.normcase(os.path.realpath(b)))


@dataclass(frozen=True)
class RunPeek:
    """One run of a project, read without opening it. See :func:`peek_project`."""

    id: str
    chart: bool = False
    measurement: bool = False
    profile: bool = False
    verifications: int = 0

    @property
    def holds_anything(self) -> bool:
        return bool(self.chart or self.measurement or self.profile
                    or self.verifications)

    @property
    def number(self) -> str:
        """"1" for ``run1`` — the number a message puts into "Run {n}"."""
        if self.id.startswith("run") and self.id[3:].isdigit():
            return self.id[3:]
        return self.id or "1"


@dataclass(frozen=True)
class ProjectPeek:
    """What a project holds, read without opening it.

    WHY NOT `Project.load`. Loading MIGRATES the folder in place — that is what
    brings a pre-#127 project up to the current layout — and this is asked while
    the user is merely *considering* a name. A question that rearranges someone
    else's project before they have answered it is not a question. So this reads
    ``project.json`` as plain JSON and looks at the run folder with `glob`, and
    it writes nothing, creates nothing and migrates nothing.

    ``exists`` False means "no project of that name" — every other field is then
    meaningless. ``run_id`` is the run a build would land in: the manifest's
    ``current_run``.
    """

    root: Path
    exists: bool = False
    run_id: str = ""
    chart: bool = False
    measurement: bool = False
    profile: bool = False
    verifications: int = 0
    calibration: bool = False
    #: EVERY run, oldest first — not only the current one. A project whose
    #: current run is empty can still hold four finished ones, and joining it
    #: unannounced is what Basti asked to be told about (2026-08-27).
    runs: tuple = ()
    #: ``((run id, its "#" place), …)`` while the project lists its runs in an
    #: order the person chose (Change Order), worked out by the SAME rule as
    #: the bar's list (:func:`reconcile_run_order`), so one run has one "#"
    #: everywhere. Empty without a custom order. A folder the manifest does
    #: not list has no place.
    run_positions: tuple = ()

    @property
    def holds_anything(self) -> bool:
        """Whether there is anything in there a person would mind losing."""
        return bool(self.chart or self.measurement or self.profile
                    or self.verifications or self.calibration
                    or self.other_runs_hold)

    @property
    def other_runs_hold(self) -> bool:
        """Whether a run OTHER than the current one holds work."""
        return any(r.holds_anything for r in self.runs if r.id != self.run_id)

    @property
    def finished_runs(self) -> int:
        """How many runs hold anything at all."""
        return sum(1 for r in self.runs if r.holds_anything)

    @property
    def run_number(self) -> str:
        """"1" for ``run1`` — the number a message puts into "Run {n}".

        The LABEL is built by the caller, not here: this module has no `tr()`
        and an English "Run 1" baked in would have walked straight into twelve
        translated messages.
        """
        if self.run_id.startswith("run") and self.run_id[3:].isdigit():
            return self.run_id[3:]
        return self.run_id or "1"


def _loose_run_peek(loose: "list[Path]", rid: str = "run1") -> "RunPeek":
    """What a pre-redesign project's loose chain amounts to, as one run."""
    sfx = {f.suffix.lower() for f in loose}
    return RunPeek(rid,
                   chart=bool(sfx & {".ti1", ".ti2"}),
                   measurement=".ti3" in sfx,
                   profile=bool(sfx & {".icc", ".icm"}))


def peek_project(root: "Path | None") -> ProjectPeek:
    """Read-only: what is in the project at *root*? Never creates or migrates."""
    if root is None:
        return ProjectPeek(Path(""), exists=False)
    root = Path(root)
    manifest = root / Project.MANIFEST
    # A PRE-REDESIGN PROJECT IS STILL SOMEBODY'S WORK. It has no manifest and
    # no `runs/` - the chart, the measurement and the profile lie loose in the
    # folder - and answering "nothing of that name" for it is how a build came
    # to land on top of one in silence. `Project.create_or_load` now adopts
    # such a folder into `runs/run1` rather than building an empty project
    # around it, so "it exists and it holds work" is also the true answer.
    # Still read-only: asking never moves anything.
    #
    # LOOKED UP LAZILY, because this function is asked ON EVERY KEYSTROKE while
    # somebody types a project name (see `tab_chart`'s name field). An
    # unconditional `iterdir` here would put a directory read on every
    # character typed, in a folder that can hold hundreds of page bitmaps.
    # Both call sites below are cold paths.
    _loose: "list[Path] | None" = None

    def loose_chain() -> "list[Path]":
        nonlocal _loose
        if _loose is None:
            _loose = flat_legacy_chain(root)
        return _loose

    try:
        if not manifest.is_file():
            if loose_chain():
                lr = _loose_run_peek(loose_chain())
                return ProjectPeek(root, exists=True, run_id="run1",
                                   chart=lr.chart, measurement=lr.measurement,
                                   profile=lr.profile, runs=(lr,))
            return ProjectPeek(root, exists=False)
        data = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        # A manifest we cannot read still means a project folder is sitting
        # there, and the honest answer is "something is here" rather than
        # "nothing is here" — the latter would let a build walk into it.
        log.warning("could not read %s: %s", manifest, exc)
        return ProjectPeek(root, exists=True, chart=True)

    if not isinstance(data, dict):
        # Valid JSON, but a list or a number. `data.get` then raises
        # AttributeError out of a method whose whole promise is that asking is
        # safe — and takes Generate Chart down with it.
        log.warning("%s is not a project manifest (%s)", manifest, type(data).__name__)
        return ProjectPeek(root, exists=True, chart=True)

    schema = 1
    try:
        schema = int(data.get("schema_version", 1))
    except (TypeError, ValueError):
        pass
    # A MANIFEST IS A FILE PEOPLE CAN EDIT, AND PROJECTS GET MAILED AROUND.
    # These ids become path components below, so a `current_run` of "../.." or
    # "/etc" would walk this read straight out of the project — the same shape
    # as the journal traversal fixed in 4.1.3-beta.18. Anything that is not a
    # plain folder name is dropped, by the SAME rule the mover applies: this
    # one only reads, so it also tolerates the blanks a hand-edited value picks
    # up, and judges what is left.
    def _safe_id(value) -> str:
        v = str(value or "").strip()
        return v if is_a_plain_folder_name(v) else ""

    run_id = _safe_id(data.get("current_run"))
    runs = [r for r in (_safe_id(x) for x in (data.get("runs") or [])) if r]
    if not run_id:
        run_id = runs[0] if runs else "run1"

    # THE ORDER THE PERSON CHOSE (Change Order), by the bar's own rule, so the
    # chart-load picker lists the runs and numbers them as the bar does.
    # After the fallback above: `run_id` is the manifest's, never "#1".
    positions: "tuple" = ()
    if data.get("run_order"):
        def _uid_of(rid: str) -> str:
            try:
                meta = json.loads((root / "runs" / rid / "meta.json")
                                  .read_text(encoding="utf-8"))
            except (OSError, ValueError):
                # Missing or unreadable reads as no uid, as `Run.load_meta`
                # makes it read for the bar, so the two lists agree.
                return ""
            return str(meta.get("uid") or "") if isinstance(meta, dict) else ""
        ordered, reset = reconcile_run_order(runs, data.get("run_order"),
                                             _uid_of)
        if not reset and ordered != runs:
            runs = ordered
            positions = tuple((rid, i) for i, rid in enumerate(ordered, 1))

    # v1 kept everything flat in the project folder; v2+ put it in runs/runN/.
    # A CALIBRATION IS WORK TOO. It lives in the project's own `cal/`, shared
    # by every run, and a project that holds only a calibration used to read as
    # empty here — so no window appeared and a build could replace it in
    # silence. Looked for before the run, because it does not belong to one.
    cal_dir = root / "cal"
    calibration = False
    if cal_dir.is_dir():
        calibration = any(cal_dir.glob("*.cal")) or any(cal_dir.glob("*.ti3"))

    # EVERY run on disk, not only the ones the manifest lists — a folder the
    # manifest has lost still holds somebody's work.
    #
    # AND `runs/` IS RIGHT FOR SCHEMA 1 TOO. This used to look for a v1
    # project's files flat in the project folder, on the assumption that
    # per-run folders arrived with #127. They did not:
    # `tests/test_legacy_migration.py` says so in as many words — v1 HAD
    # `runs/`, it was the `reports/`, `exports/` and `cache/` sub-folders
    # inside each run that did not exist, and that is all `_migrate_v1_to_v2`
    # moves. The consequence of getting it wrong was total: every project made
    # before #127 read as EMPTY, so no window appeared and the project was
    # adopted in silence — which is Knut's original report, unfixed for every
    # 3.13-era project.
    runs_root = root / "runs"
    ids = list(runs)
    if runs_root.is_dir():
        try:
            for d in sorted(runs_root.glob("run*")):
                if d.is_dir() and d.name not in ids:
                    ids.append(d.name)
        except OSError:
            pass

    def _peek_run(rid: str) -> "RunPeek | None":
        run_dir = runs_root / rid
        if not run_dir.is_dir():
            return None

        def _any(*patterns: str, skip: "tuple[str, ...]" = ()) -> bool:
            for pat in patterns:
                for f in run_dir.glob(pat):
                    if f.name not in skip and not is_greyscale_icc(f):
                        return True
            return False

        # `preconditioning.*` is a COPY seeded from the parent run, not this
        # run's own work, so it must not make an untouched run look finished.
        vdir = run_dir / VERIFICATIONS_DIRNAME
        n_ver = 0
        if vdir.is_dir():
            try:
                n_ver = sum(1 for d in vdir.iterdir()
                            if d.is_dir() and _VERIFY_ID_RE.match(d.name))
            except OSError:
                n_ver = 0
        return RunPeek(
            rid,
            chart=_any("*.ti1", "*.ti2"),
            measurement=_any("*.ti3", skip=("preconditioning.ti3",)),
            profile=_any("*.icc", "*.icm", skip=("preconditioning.icc",
                                                 COLPROF_COMPARISON_NAME,
                                                 GREYSCALE_PRINT_ICC)),
            verifications=n_ver,
        )

    peeked = tuple(r for r in (_peek_run(i) for i in ids) if r is not None)
    # ...and the same for a project the broken migration already stamped: a
    # manifest saying schema 3, `runs: ["run1"]`, and every file still loose in
    # the project folder. Only counted when the run itself holds nothing, so a
    # properly laid-out project is unaffected.
    if not any(r.holds_anything for r in peeked) and loose_chain():
        lr = _loose_run_peek(loose_chain(), rid=run_id)
        return ProjectPeek(root, exists=True, run_id=run_id,
                           chart=lr.chart, measurement=lr.measurement,
                           profile=lr.profile, calibration=calibration,
                           runs=(lr,))
    current = next((r for r in peeked if r.id == run_id), None)
    if current is None:
        return ProjectPeek(root, exists=True, run_id=run_id,
                           calibration=calibration, runs=peeked,
                           run_positions=positions)

    return ProjectPeek(root, exists=True, run_id=run_id, chart=current.chart,
                       measurement=current.measurement, profile=current.profile,
                       verifications=current.verifications,
                       calibration=calibration, runs=peeked,
                       run_positions=positions)
