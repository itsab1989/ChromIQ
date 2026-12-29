"""Orchestrates colprof for ICC profile creation and installation."""
from __future__ import annotations

import functools
import os

import re
import shlex
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Callable

from core import icc_text
from core.logger import get_logger
from core.platform_paths import icc_install_dir

if TYPE_CHECKING:
    from core.argyll_runner import ArgyllRunner

log = get_logger(__name__)


#: Every letter colprof's ``-a`` accepts, and no other.
#:
#: ChromIQ offered **M**, "Matrix only (forced)", in both the Guided and the
#: Manual algorithm dropdown and in ``data/parameters.yaml``. colprof has no
#: ``M``: ``profile/colprof.c:599-631`` is a ``switch (na[0])`` with cases
#:
#:     l  L  x  X  Y  g  G  s  S  m
#:
#: and a ``default:`` that calls ``usage("Unknown argument '%c' to algorithm
#: flag -a")``. MEASURED against the 3.5.0 binary, one probe per ASCII letter:
#: those ten parse and every other letter, ``M`` included, exits 1.
#:
#: And it failed in SILENCE. ``_build_args`` below appends the letter verbatim,
#: no entry in ``_COLPROF_ERROR_PATTERNS`` matches "Unknown argument 'M' to
#: algorithm flag -a", and the Profile tab only opens a window when a pattern
#: matches or the FWA case fires — so the user got no profile, no dialog and one
#: line in a log. ``tests/test_printtarg_argument_vocabulary.py`` now pins every
#: letter the UI offers against this set.
COLPROF_ALGORITHMS = frozenset("lLxXYgGsSm")
#: colprof -V (dark region emphasis) accepts 1.0 to 3.0 (colprof.c 3.5.0).
COLPROF_DARK_EMPHASIS_MAX = 3.0


#: …and that set is only HALF the rule. The missing half is what beta 11 left
#: behind: `-a` is parsed long before the measurement is read, so every one of
#: those ten letters parses, and the **DEVICE_CLASS in the .ti3** then decides
#: whether it can be used at all. READ-FROM-SOURCE, colprof.c 3.5.0:
#:
#: * ``OUTPUT`` (a printer), ``colprof.c:1244-1246``::
#:
#:       else if (ptype != prof_clutLab && ptype != prof_clutXYZ)
#:           error ("Output profile can only be a cLUT algorithm");
#:
#:   A printer profile is a cLUT or it is nothing.
#: * ``INPUT`` / ``EMISINPUT`` (a scanner or camera), ``colprof.c:1272-1287`` —
#:   every letter is accepted; ``X`` and ``Y`` *warn* ("-aX not applicable to
#:   input profile, using -ax") and fall back to ``x``.
#: * ``DISPLAY``, ``colprof.c:1296-1310`` — every letter, and the only branch
#:   that passes ``mtxtoo`` on to ``make_output_icc``, so it is the only place
#:   ``X`` and ``Y`` mean anything at all. ChromIQ profiles no displays.
#:
#: MEASURED against the 3.5.0 binary on real measurements of both classes
#: (a printer chart, Knut's scanner-measured printer chart, a scanned IT8) and
#: on a synthetic 300-patch chart: exactly the letters below build a profile,
#: and every other letter exits 1 having written nothing.
COLPROF_ALGORITHMS_BY_DEVICE_CLASS: "dict[str, frozenset[str]]" = {
    "OUTPUT":    frozenset("lLxXY"),
    "INPUT":     frozenset("lLxXYgGsSm"),
    "EMISINPUT": frozenset("lLxXYgGsSm"),
    "DISPLAY":   frozenset("lLxXYgGsSm"),
}

#: The ``-a`` letters ChromIQ OFFERS for a printer profile, and the reason the
#: list is two where colprof accepts five.
#:
#: ``X`` and ``Y`` are legal for an OUTPUT profile but inert in one: the OUTPUT
#: call site is ``make_output_icc(ptype, 0, …)`` (``colprof.c:1256``) with
#: ``mtxtoo`` a hard-coded literal ``0``, so the fallback matrix those two
#: letters exist to add is discarded before it is built. MEASURED, byte-comparing
#: three profiles built from one printer .ti3: ``x``, ``X`` and ``Y`` differ only
#: in the header creation time. colprof prints no warning about it either (the
#: INPUT branch does). An entry that silently makes the same file as the one
#: above it is a trap, and ChromIQ's label for ``X``, "XYZ cLUT + matrix",
#: promised a matrix the file does not contain.
OUTPUT_ALGORITHM_CHOICES = ("l", "x")

#: Where a stored letter goes when it is no longer offered for a printer.
#: ``X``/``Y``/``L`` are aliases of a letter that IS offered and produce the
#: identical file, so those projects build exactly what they built before.
#: ``g G s S m`` never built anything at all, so they land on colprof's own
#: default for an output profile, ``l`` (``colprof.c:1243``).
_OUTPUT_ALGORITHM_FALLBACK = {"L": "l", "X": "x", "Y": "x",
                              "g": "l", "G": "l", "s": "l", "S": "l", "m": "l"}


def output_algorithm(letter: "str | None") -> "tuple[str, bool]":
    """Coerce a stored ``-a`` letter to one ChromIQ offers for a PRINTER.

    Returns ``(letter, changed)``. ``changed`` is True only when the stored
    letter was one this app no longer offers, which is the caller's cue to
    SAY SO: a setting that quietly means something else is the failure mode
    this whole change exists to remove.
    """
    # `isinstance`, NOT `letter or ""`. A stored setting is whatever the file
    # holds, and a damaged or hand-edited meta.json / preset .json can hold a
    # number or a list there. `7 or ""` is 7, and `7.strip()` is an
    # AttributeError raised from the FIRST line of `_m_apply_preset_data` —
    # which abandons the other 42 settings in the same dict and leaves the
    # previous target's Build Profile settings on screen. Measured, agent CV.
    # Before this release the same value simply missed `findData` and was
    # ignored, so treating a non-string as "nothing stored" restores that.
    letter = (letter if isinstance(letter, str) else "").strip()
    if letter in OUTPUT_ALGORITHM_CHOICES:
        return letter, False
    if letter in _OUTPUT_ALGORITHM_FALLBACK:
        return _OUTPUT_ALGORITHM_FALLBACK[letter], True
    return OUTPUT_ALGORITHM_CHOICES[0], bool(letter)


# Errors that colprof can print when it fails. Each entry pairs a regex that
# captures the dynamic part of the message (filename, value, etc.) with a
# (key, friendly_template) tuple. The key lets the UI choose a bespoke dialog
# (e.g. the FWA-instrument one) instead of the generic failure dialog.
# References point to lines in Argyll 3.5.0 spectro/profile/colprof.c.
_COLPROF_ERROR_PATTERNS: list[tuple[re.Pattern[str], str, str]] = [
    # L673 / L720 — illuminant type mismatch
    (re.compile(r"(?:Target|CIE) illuminant '([^']+)' is wrong measurement type"),
     "illum_type",
     "The illuminant '{0}' isn't compatible with the reference data in your "
     ".ti3 file. Pick a different illuminant in Build Profile → Color Science, "
     "or clear the field to use the default."),
    # L1015 — FWA enabled without viewer/illuminant
    (re.compile(r"FWA compensation only works when viewer and/or illuminant selected"),
     "fwa_needs_illum",
     "FWA compensation requires you to also set a viewing condition and/or "
     "illuminant in Build Profile → Color Science. Either pick one of those, "
     "or disable FWA Compensation."),
    # L1246 — the algorithm is not one an OUTPUT (printer) profile can use.
    # colprof refuses -ag/-aG/-as/-aS/-am for a printer measurement outright,
    # before it reads a single patch, and until now nothing here matched that
    # line: no profile, no window, one line in a log. ChromIQ no longer offers
    # those letters for a printer, so a user should never see this; it is here
    # because the class of failure must never be silent again, and a stored
    # setting, a preset or a hand-typed extra argument can still reach it.
    (re.compile(r"Output profile can only be a cLUT algorithm"),
     "algo_not_clut",
     "A printer profile has to be a lookup table, and the algorithm this "
     "build asked for is not one.\n\nSet Algorithm to \"Lab cLUT\" or "
     "\"XYZ cLUT\" in Build Profile and build again. ArgyllCMS supports the "
     "gamma, shaper and matrix algorithms only for scanners, cameras and "
     "displays, never for a printer."),
    # L1048 — input .ti3 unreadable / corrupt
    (re.compile(r"CGATS file read error\s*:\s*(.+)$"),
     "ti3_read",
     "The measurement file (.ti3) could not be read.\n\nArgyll reported: {0}\n\n"
     "Make sure the file isn't open in another app, hasn't been edited by hand, "
     "and was generated by ChromIQ's Measure step."),
    # L1087 — empty / wrong .ti3
    (re.compile(r"Neither CIE nor spectral data found in file '([^']+)'"),
     "ti3_empty",
     "The measurement file doesn't contain any XYZ/Lab or spectral readings.\n\n"
     "File: {0}\n\nIt looks like the file wasn't fully written by chartread, or "
     "you selected a chart definition (.ti1/.ti2) instead of the measured .ti3."),
    # Emitted from icc/colprof when the .ti3 was measured with a non-UV instrument
    # but FWA was requested. The string is checked verbatim (typo and all) — it
    # matches the Argyll output literally.
    (re.compile(r"doesn't have an FWA illuminent", re.IGNORECASE),
     "fwa_no_uv",
     ""),  # handled by a bespoke dialog (_show_fwa_instrument_error)
]

# Warnings that don't terminate colprof but the user may want to know about.
_COLPROF_WARNING_PATTERNS: list[tuple[re.Pattern[str], str, str]] = [
    # L1018 — intent override only works with srcprof
    (re.compile(r"-t perceptual intent override only works if -s srcprof or -S srcprof is used"),
     "perc_intent_orphan",
     "The perceptual intent override (-t) was ignored because no source profile "
     "(-s / -S) was set."),
    # L1021
    (re.compile(r"-T saturation intent override only works if -S srcprof is used"),
     "sat_intent_orphan",
     "The saturation intent override (-T) was ignored because no source "
     "profile (-S) was set."),
    # L1030
    (re.compile(r"No gamut mapping called for, so -P will produce nothing"),
     "no_gamut_map",
     "Gamut mapping wasn't requested, so -P (gamut preview) produced no output."),
    # L1033
    (re.compile(r"-g srcgam will do nothing without -s srcprof or -S srcprof"),
     "srcgam_orphan",
     "The -g srcgam option was ignored because no source profile was set."),
    # L1066
    (re.compile(r"-i illuminant ignored for emissive reference type"),
     "illum_ignored_emissive",
     "Illuminant setting was ignored — this measurement was made in emissive mode."),
    # L1068
    (re.compile(r"-f FWA compensation ignored for emissive reference type"),
     "fwa_ignored_emissive",
     "FWA compensation was ignored — this measurement was made in emissive mode."),
    # L1150 — over-limit ink budget vs original chart
    (re.compile(r"Ink limit is greater than original chart!\s*\(([\d.]+)%\s*>\s*([\d.]+)%\)"),
     "ink_limit_over",
     "Your ink limit ({0}%) exceeds the maximum measured in the chart ({1}%). "
     "The profile may extrapolate beyond what your printer actually does."),
    # L1168 — black ink limit over chart
    (re.compile(r"Black ink limit greater than original chart!\s*\((\d+)%\s*>\s*(\d+)%\)"),
     "kink_limit_over",
     "Your black ink limit ({0}%) exceeds the maximum measured in the chart ({1}%)."),
    # L1279 / L1281
    (re.compile(r"-a([XY]) not applicable to input profile, using -ax"),
     "input_profile_alg",
     "Algorithm -a{0} isn't applicable to input profiles — colprof fell back to -ax."),
]


# ---------------------------------------------------------------------------
# What `colprof -v` says while it is working
#
# MEASURED against ArgyllCMS 3.5.0 on a real 4,000-patch measurement, output
# timestamped byte by byte (a `\r` counts as the end of a field):
#
#   * WITHOUT `-v`, colprof prints **nothing at all** for the whole build —
#     18.71 s at `-qm`, zero bytes, exit 0. There is nothing to read, nothing
#     buffered and nothing withheld; the tool is simply silent.
#   * WITH `-v` it names each phase on its own line and then ticks a
#     percentage for that phase, `\r`-terminated. The percentage RESTARTS at
#     0 for every phase, so there is no single number for the whole build and
#     any bar claiming one would be inventing it. What the tool does support,
#     and all it supports, is "this phase, this far".
#   * The same measurement at `-qu` (the quality this was reported against)
#     took 457 s: phases for the first 21 s, one silent stretch of 107 s while
#     the B2A tables are set up, then a percentage every ~4 s for the
#     remaining 5.5 minutes. So the readout is honest about being unable to
#     say anything during that stretch — the bar stays indeterminate until a
#     percentage actually arrives.
#
# Both helpers are pure so the parsing can be tested without a subprocess.
# ---------------------------------------------------------------------------

#: The openings colprof uses to announce a phase (3.5.0, `profile/profout.c`).
_COLPROF_PHASE_OPENERS = (
    "About to ", "Creating ", "Create ", "Setting up ", "Doing ",
    "Estimating ", "Find ",
)

#: A percentage field on its own, e.g. `"  0"`, `" 17"`, `"100"` + `"%"`.
_COLPROF_PCT_RE = re.compile(r"^\s*(\d{1,3})\s*%$")


#: Every phase `colprof -v` 3.5.0 announces, by the opening of its line, and
#: what the bar calls it (4.3.135; the tool's own English stood there in every
#: language). From the source: `profile/profout.c`, `xicc/xfit.c`, `xlut.c`,
#: `xmatrix.c`, `gamut/gammap.c`, `nearsmth.c`, `rspl/scat.c`. First hit wins.
#: Its error messages ("Creating smoothed near points failed") are no phases.
_COLPROF_STEPS = (
    ("About to optimise", "curves"), ("About to adjust", "curves"),
    ("About to create grid position", "curves"),
    ("Creating optimised per channel curves", "curves"),
    ("Doing automatic local smoothing", "smooth"),
    ("Create final clut", "table"),
    ("Estimating white point", "white"), ("Doing White point", "white"),
    ("Find black point", "black"), ("Find white & black", "white_black"),
    ("Creating matrix", "matrix"),
    ("Creating Gamut", "gamut"), ("Creating fake source gamut", "gamut"),
    ("Creating rspl..", "gamut"),
    ("Fine tuning white and black point mapping", "gamut"),
    ("Optimizing source to destination", "gamut"),
    ("Setting up B to A", "print"), ("Creating B to A", "print"),
    ("Creating inverse gamut mapped", "print"),
    ("Creating gamut boundary table", "boundary"),
)


def colprof_step_name(step: str) -> str:
    """The bar's name for a step of ``_COLPROF_STEPS``, in the user's language."""
    from core.i18n import tr
    return {
        "curves": tr("Fitting the curves"),
        "smooth": tr("Smoothing the readings"),
        "table": tr("Building the colour table"),
        "white": tr("Finding the white point"),
        "black": tr("Finding the black point"),
        "white_black": tr("Finding white and black"),
        "matrix": tr("Building the colour matrix"),
        "gamut": tr("Fitting colours to the printer"),
        "print": tr("Building the printing tables"),
        "boundary": tr("Marking the printable colours"),
    }.get(step, "")


def colprof_phase(line: str) -> "str | None":
    """What the bar calls the phase *line* announces: "" for a phase of a
    colprof this list does not know, None when the line announces none."""
    text = line.strip()
    for opening, step in _COLPROF_STEPS:
        if text.startswith(opening):
            return None if text.endswith("failed") else colprof_step_name(step)
    if text.startswith(_COLPROF_PHASE_OPENERS) and not re.search(
            r"fail|not supported|error|illegal", text, re.I):
        return ""
    return None


def colprof_percent(line: str) -> "float | None":
    """*line* as a 0.0-1.0 fraction when it is a bare percentage field, else
    None. Anything above 100 % is a misread, not progress, and is refused."""
    m = _COLPROF_PCT_RE.match(line)
    if m is None:
        return None
    pct = int(m.group(1))
    if pct > 100:
        return None
    return pct / 100.0


def _profile_dir() -> Path:
    return icc_install_dir()


#: Names Windows refuses for a file whatever extension follows them, so
#: "CON.icc" is as unusable there as "CON". ChromIQ ships on Windows and the
#: description is free text, so a user may type any of these.
_WINDOWS_RESERVED_STEMS = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{i}" for i in range(1, 10)}
    | {f"LPT{i}" for i in range(1, 10)})

#: A generous cap on the installed copy's stem. The system profile folder's own
#: path eats into Windows' 260-character limit, and a name past this is not a
#: name anybody reads anyway.
MAX_INSTALL_STEM = 100


def sanitise_install_stem(text: str) -> "str | None":
    """A file name (no extension) for the installed copy, or None.

    One sanitiser for BOTH Install buttons, so the two cannot drift.

    Beyond the characters Windows forbids it handles three more things a plain
    character filter keeps and Windows still refuses: a **reserved device
    name** ("CON", "nul", "COM1" — matched whatever the case, and repaired
    with a trailing underscore rather than thrown away), a name far too
    **long**, and **control characters**. Returns None when nothing usable is
    left, which the caller reads as "keep the project's own name".
    """
    import unicodedata
    if not text:
        return None
    # Control characters are illegal in a Windows file name and invisible in a
    # dialog, so a pasted description can carry one with nothing to see.
    cleaned = "".join(ch for ch in text
                      if unicodedata.category(ch) != "Cc")
    safe = re.sub(r'[\\/:*?"<>|]+', "_", cleaned).strip(" .")
    if not safe:
        return None
    if len(safe) > MAX_INSTALL_STEM:
        # Trim, then strip again: the cut can land on a space or a dot, and
        # Windows refuses a name ending in either.
        safe = safe[:MAX_INSTALL_STEM].strip(" .")
        if not safe:
            return None
    if safe.upper() in _WINDOWS_RESERVED_STEMS:
        safe = f"{safe}_"
    return safe


def installed_profile_name(description: "str | None", settings) -> "str | None":
    """The stem the INSTALLED COPY should carry, or None for a plain copy.

    THE ONE PLACE that decides, because ChromIQ has two Install buttons and
    they disagreed: Build ICC profile honoured Knut's "Name the installed copy
    after the description" tick and Check and Refine did not, so the same
    profile, the same tick and the same description installed under two
    different names depending on which button was pressed.

    The project's own file is never touched, which is the deliberate half of
    the rule (:meth:`ProfileBuilder.install_profile`).
    """
    try:
        if not settings.get("install_named_by_description", True):
            return None
    except Exception:      # noqa: BLE001 — a name must never break an install
        return None
    return sanitise_install_stem((description or "").strip())


def install_destination(icc_path: Path,
                        install_name: "str | None" = None,
                        *, fallback_stem: "str | None" = None,
                        dest_name: "str | None" = None) -> Path:
    """Where :func:`install_profile_file` would put *icc_path*, without
    copying anything: the Install buttons ask it first, so they can say when
    a profile of that name is installed already (Knut, #182 6102031563).

    *dest_name* (a file name with its extension) is the name the person
    typed in the install window (``ui.install_profile``): it wins over every
    other rule."""
    if dest_name:
        return _profile_dir() / Path(dest_name).name
    if install_name:
        # THE SOURCE'S OWN EXTENSION, .icc or .icm (K2, Knut 2026-10-20). It
        # was always ".icc", so an .icm profile installed under the
        # description became an .icc file, unlike the plain copy and the
        # install window (which keeps the extension it is shown).
        ext = icc_path.suffix if icc_path.suffix.lower() in (".icc", ".icm") \
            else ".icc"
        name = f"{install_name}{ext}"
    elif fallback_stem:
        name = f"{fallback_stem}{icc_path.suffix}"
    else:
        name = icc_path.name
    return _profile_dir() / name


def install_profile_file(icc_path: Path,
                         install_name: "str | None" = None,
                         *, fallback_stem: "str | None" = None,
                         description: "str | None" = None,
                         dest_name: "str | None" = None) -> Path:
    """Copy *icc_path* into the system ICC profile folder; return where it went.

    **THE ONE DOOR.** ChromIQ has two Install buttons — Build ICC profile's and
    Check and Refine's "Install Profile Anyway" — and they used to be two
    separate copies with two different naming rules, so the same profile, the
    same tick and the same description installed under two different names
    depending on which one was pressed. Both come through here now.

    ``install_name`` (no extension) names the INSTALLED COPY only. The
    project's own file always keeps its stem: that is the deliberate half of
    Knut's rule, and nothing here writes to the source.

    ``fallback_stem`` is what to call the copy when there is no
    ``install_name``, for a profile whose file on disk is ROLE-named: Check and
    Refine can be handed ``merged.icc`` or ``calibrated.icc``, and a system
    profile folder full of files called "merged" names nothing. Without it the
    source file's own name is kept, which is the long-standing behaviour for a
    normal ``<project>.icc``.

    ``description``, when given, is what the INSTALLED COPY's ``desc`` tag
    says: a profile renamed after it was built is installed with its new
    name inside as well as on the file (Knut, #182 6102031563: "Giving a new
    name to the profile, after a profile is built, should still rename that
    profile file name (and the profile description field inside the ICC
    profile (if selected the option that the description is same as file
    name), when clicking the install button"). Given only with "Name the
    installed copy after the description" ticked, so it always matches the
    file name; the project's own file is never touched.

    An installed profile of the same name is replaced, which is the normal way
    to update one. The Install buttons ask before that happens, and the
    person may give the installed copy another name there
    (``ui.install_profile.ask_install_path``, *dest_name*).
    """
    profile_dir = _profile_dir()
    dest = install_destination(icc_path, install_name,
                               fallback_stem=fallback_stem, dest_name=dest_name)
    # A driven app never writes into the real profile folder (2026-12-13).
    from core.platform_paths import refuse_real_install
    refuse_real_install(dest)
    try:
        profile_dir.mkdir(parents=True, exist_ok=True)
    except PermissionError:
        log.warning("Cannot create profile dir %s — elevation may be required",
                    profile_dir)
        raise
    shutil.copy2(icc_path, dest)
    if description:
        from core.icc_text import set_description
        data = dest.read_bytes()
        renamed = set_description(data, description)
        if renamed is not data:
            dest.write_bytes(renamed)
            log.info("Installed copy's description set to %r", description)
    remove_installed_twins(dest)
    log.info("Profile installed: %s", dest)
    return dest


#: The two extensions an ICC profile is installed under. A profile folder
#: lists "X.icc" and "X.icm" as two profiles of the same name.
PROFILE_SUFFIXES = (".icc", ".icm")


def installed_twins(dest: Path) -> "list[Path]":
    """The OTHER installed files that carry *dest*'s name: the same stem
    with .icc or .icm, case not counted (Basti, 2026-10-21, K2: "X.icm" and
    "X.icc" are the same name). *dest* itself is never in the list, even when
    the folder spells it in another case; a missing folder gives [].

    On Linux the name's case DOES count: its profile folders are
    case-sensitive, so "myprofile.icm" is another profile than "MyProfile.icc"
    and Replace must never remove it (review of K2). The extension's case
    never counts."""
    dest = Path(dest)
    _fold = (lambda t: t) if sys.platform.startswith("linux") else str.casefold
    stem = _fold(dest.stem)
    try:
        entries = list(dest.parent.iterdir())
    except OSError:
        return []
    out = []
    for e in entries:
        if _fold(e.stem) != stem or e.suffix.casefold() not in PROFILE_SUFFIXES:
            continue
        try:
            if dest.exists() and os.path.samefile(e, dest):
                continue        # the very file, perhaps spelt in another case
        except OSError:
            continue
        if e.name == dest.name:
            continue
        out.append(e)
    return sorted(out)


def remove_installed_twins(dest: Path) -> "list[Path]":
    """After *dest* was installed, remove the other files of its name
    (`installed_twins`), so Replace leaves ONE profile of that name and not an
    .icc beside an .icm (K2). Returns what was removed; a file that cannot be
    removed is logged and left, and never fails an install that succeeded."""
    removed = []
    for twin in installed_twins(dest):
        try:
            twin.unlink()
        except OSError as exc:
            log.warning("Installed %s, but the earlier %s of the same name "
                        "could not be removed: %s", dest.name, twin.name, exc)
            continue
        log.info("installed profile %s replaced by %s", twin.name, dest.name)
        removed.append(twin)
    return removed


@dataclass
class ProfileParams:
    ti3_path: Path
    #: "X-Rite i1Pro 3 and i1Pro 2: keep M0, M1 and M2" (Preferences > Beta): the file
    #: holding the SAME readings under another measurement condition, which
    #: colprof / the engine read INSTEAD of ``ti3_path``. Everything else
    #: (the profile's name and path, archiving, merges, signals) stays on
    #: ``ti3_path``. None = today.
    readings_from: "Path | None" = None
    description: str = ""
    algorithm: str = "l"
    quality: str = "m"
    b2a_quality: str = ""
    smoothing: float = 0.5
    dark_emphasis: float = 1.0
    gamut_src: str = ""
    manufacturer: str = ""
    model: str = ""
    copyright: str = ""
    no_input_shaper: bool = False
    no_output_shaper: bool = False
    verbose: bool = False        # pass colprof -v (progress + errors visible)
    extra_args: str = ""
    # Color science
    illuminant: str = ""
    observer: str = ""
    fwa_enabled: bool = False
    fwa_illum: str = ""
    src_viewing_cond: str = ""
    dst_viewing_cond: str = ""
    # ICC media attributes & default intent (-Z)
    z_surface: str = ""        # "" = glossy (default), "m" = matte
    z_media_type: str = ""     # "" = reflective (default), "t" = transparent
    z_polarity: str = ""       # "" = positive (default), "n" = negative
    z_color_mode: str = ""     # "" = color (default), "b" = black & white
    z_default_intent: str = "" # "" = not set, "p"/"r"/"s"/"a"
    # Gamut mapping extended
    gamut_sat_src: str = ""
    no_perc_gamut: bool = False
    no_sat_gamut: bool = False
    inv_gamut_map: bool = False
    perc_intent: str = ""
    sat_intent: str = ""
    # Curve / embedding flags
    no_grid_pos: bool = False
    no_embedded_data: bool = False
    # Input-profile white-point handling (#121): wp_mode ∈ {"", "u", "uR", "ua",
    # "uc", "scale"} → nothing / -u / -u -R / -ua / -uc / -u <wp_scale>;
    # clip_primaries → -R on its own.
    #
    # "" stays "no flag" here, and stays this dataclass's default, because every
    # caller that is not the scanner window builds an OUTPUT profile, where the
    # -u family is not applicable at all. The scanner window's own default is
    # "uR" and lives in `ui/dialogs/scanner_colprof.WP_MODE_DEFAULT`.
    wp_mode: str = ""
    wp_scale: float = 0.0
    clip_primaries: bool = False
    # Black generation (-k/-K): rule ∈ {"", "z", "h", "x", "r", "p"} ("" =
    # colprof's default ramp, flag not passed). k_locus True = uppercase -K
    # (curve is the proportion of the possible black range, not the K value).
    # The five curve parameters are used only with rule "p".
    k_rule: str = ""
    k_locus: bool = False
    k_stle: float = 0.0
    k_stpo: float = 0.1
    k_enpo: float = 0.9
    k_enle: float = 1.0
    k_shape: float = 1.0
    # Engine-only options (#123) — no colprof flags exist for these; the
    # UI only offers them when the engine's maximum-accuracy mode is
    # active, so the colprof path never sees them set.
    spectral_physics: bool = False
    icc_version: str = "2"
    noise_model: bool = False
    render_style: str = "argyll"
    # "Keep the original hue" (2026-11-11): "argyll" (off, the default) or
    # "kept" (BuildSettings.hue_rendering; workflow/profile_engine/hue_keep.py)
    hue_rendering: str = "argyll"
    # "Darkest black" (2026-11-12, an engine-only Build Profile row since
    # then): "neutral" (the default) or "deepest" (BuildSettings.black_depth)
    black_depth: str = "neutral"


#: colprof's own words when it stops in the optional B2A table's CAM-space
#: clip (Argyll 3.5.0 xicc/xlut.c:1386, an internal consistency check, "This
#: would be unexpected"). On Apple Silicon about one scanner / camera build in
#: 200 with -ax -qh -u -R hits it, depending on floating-point rounding
#: (~/Desktop/ChromIQ-work/2026-12-12_colprof_camclip/FINDINGS.md). The
#: printer path (profout.c) sets the same CAM clip and could in principle hit
#: it too; it was never seen there and is NOT retried.
CAMCLIP_FAILURE = ("Unexpected failure to return 1 solution on CAM clip for "
                   "input to output table")


def with_no_b2a(args: "list[str]") -> "list[str]":
    """*args* with ``-bn`` (no B2A table) added just before the final file
    argument. Always added: a ``"-bn"`` already in *args* may be the VALUE of
    -D or -M, and colprof takes a repeated -b, the last one winning."""
    return list(args[:-1]) + ["-bn"] + list(args[-1:])


class ProfileBuilder:
    def __init__(self, runner: "ArgyllRunner") -> None:
        self._runner = runner
        self._last_log: str = ""
        # Captured (key, friendly_text) pairs as the tool runs.
        self._matched_errors: list[tuple[str, str]] = []
        self._matched_warnings: list[tuple[str, str]] = []
        self._ti3_path: "Path | None" = None
        #: What the last build did about colprof's rare "CAM clip" stop
        #: (`CAMCLIP_FAILURE`): "" nothing, "retried" built once more with
        #: -bn and that build succeeded, "failed" the -bn build failed too.
        self.no_b2a_retry: str = ""

    # ------------------------------------------------------------------

    def build(
        self,
        params: ProfileParams,
        on_line: Callable[[str], None],
        on_finish: Callable[[int], None],
        *,
        retry_camclip_without_b2a: bool = False,
    ) -> None:
        """Run colprof for *params*.

        *retry_camclip_without_b2a* is for the scanner / camera window only:
        when, and only when, colprof ends with `CAMCLIP_FAILURE`, it is run
        once more with the same arguments and ``-bn`` (no B2A table), and the
        log says so (M-SCAN-COLPROF-NO-B2A-RETRY). Every other failure, and
        every printer build, is untouched."""
        # A measurement whose copy of the printer calibration an earlier
        # engine wrote damaged is put right first (workflow/cal_repair.py).
        from workflow.cal_repair import repair_embedded_cal
        repair_embedded_cal(params.ti3_path)
        self._ti3_path = params.ti3_path
        # THE FWA GATE (`workflow.fwa_gate`): -f on a measurement it refuses
        # ends colprof or builds the wrong thing, whichever door the switch
        # came through: a saved setting, a preset, the extra arguments, a
        # caller that is not the Build Profile tab. Left out with a line in
        # the log, never a crash. The tab normally drops it first (and says
        # so); this is the floor.
        from workflow.fwa_gate import without_refused_fwa
        params, refusal = without_refused_fwa(params)
        if refusal is not None:
            log.info("colprof: -f left out for %s (FWA gate: %s)",
                     params.ti3_path, refusal.kind)
            on_line(refusal.log_line)
        args = self._build_args(params)
        cwd  = params.ti3_path.parent
        log.info("colprof: %s  [cwd=%s]", " ".join(args), cwd)
        self._last_log = ""
        self._matched_errors = []
        self._matched_warnings = []
        self.no_b2a_retry = ""

        def _accumulate(line: str) -> None:
            self._last_log += line + "\n"
            self._scan_line(line)
            on_line(line)

        def _finished(code: int) -> None:
            # never when the build already had no B2A (-bn, the scanner and
            # camera default since 4.3.107): there is nothing to leave out
            if (code != 0 and retry_camclip_without_b2a
                    and not self.no_b2a_retry
                    and params.b2a_quality != "n"
                    and CAMCLIP_FAILURE in self._last_log):
                self._retry_without_b2a(args, cwd, _accumulate, _finished,
                                        on_line)
                return
            if self.no_b2a_retry == "retried" and code != 0:
                self.no_b2a_retry = "failed"
            # The result into chromiq.log too, not only the command line: the
            # Build Profile tab's own box is gone with the session.
            if code == 0:
                self._restore_accents(params)
                log.info("colprof finished: %s",
                         self.expected_icc_path(params))
            else:
                log.warning("colprof failed with exit code %d: %s", code,
                            " | ".join(self.last_output(4).splitlines()))
            on_finish(code)

        self._runner.run(
            "colprof",
            args,
            cwd,
            on_line=_accumulate,
            on_finish=_finished,
        )

    def _retry_without_b2a(self, args: "list[str]", cwd: Path,
                           on_line_acc: Callable[[str], None],
                           on_finish: Callable[[int], None],
                           on_line: Callable[[str], None]) -> None:
        """colprof stopped with `CAMCLIP_FAILURE` while building the optional
        B2A table: say so, then run it once more with ``-bn`` added in front
        of the file name (colprof reads its options before the file)."""
        from workflow import measurement_messages as M
        log.warning("colprof stopped with the CAM clip error while building "
                    "the optional B2A table; building once more with -bn")
        title, body = M.M_SCAN_COLPROF_NO_B2A_RETRY.render()
        on_line(title)
        on_line(body)
        self.no_b2a_retry = "retried"
        retry = with_no_b2a(args)
        log.info("colprof: %s  [cwd=%s]", " ".join(retry), cwd)
        self._last_log = ""
        self._matched_errors = []
        self._matched_warnings = []
        self._runner.run("colprof", retry, cwd,
                         on_line=on_line_acc, on_finish=on_finish)

    def _restore_accents(self, params: ProfileParams) -> None:
        """Put the accents colprof dropped back into the finished profile.

        AN ACCENT IS PART OF THE NAME, and colprof throws it away: its ASCII
        converter substitutes ``'?'`` for every non-ASCII character
        (Argyll 3.5.0, ``icc/icc_util.c::icmUTF8toASCIIZSn``) and it never
        fills the Unicode field that the same tag provides
        (``profile/profout.c:1293`` sets only ``wo->desc``). A project called
        ``Müller-Prüfdruck`` therefore reaches the file as the literal bytes
        ``M?ller-Pr?fdruck``, which is what Windows — and macOS — then show.

        THIS TOUCHES THE FILE ARGYLL WROTE, so it is deliberately inert
        unless it is needed: when every name is already ASCII the profile is
        not even opened, and :func:`core.icc_text.repair_descriptions` only
        rewrites a tag whose stored ASCII is exactly Argyll's ``'?'`` spelling
        of the name we asked for. A failure here is logged and swallowed —
        a profile with a ``?`` in its name is a blemish; a profile that
        failed to build is not.
        """
        desc = params.description or params.ti3_path.stem
        names = {
            b"desc": desc,
            b"dmdd": params.model or desc,
            b"dmnd": params.manufacturer or "ChromIQ",
        }
        if all(name.isascii() for name in names.values()):
            return
        try:
            # THROUGH THE SYMLINK, NOT OVER IT. `os.replace` swaps the NAME it
            # is given, so pointed at a symlink it deletes the link and leaves
            # a regular file in its place: the real profile keeps `M?ller`,
            # every other consumer of it silently sees the old spelling, and
            # the user's link into ~/Library/ColorSync/Profiles or a shared
            # job folder is gone with no message. `write_bytes` wrote through
            # the link, so this was a regression the atomic fix introduced.
            path = Path(os.path.realpath(self.expected_icc_path(params)))
            data = path.read_bytes()
            repaired = icc_text.repair_descriptions(data, names)
            if repaired != data:
                # WRITTEN BESIDE IT, THEN SWAPPED IN. `write_bytes` truncates
                # the file and then fills it, so a crash, a power cut or a full
                # disk between those two moments leaves the person with a
                # truncated ICC — their finished profile, destroyed by a change
                # that only fixes how its NAME is spelled. `os.replace` is
                # atomic on POSIX and on Windows: either the old file or the
                # new one is there, never half of either. The temp file is a
                # sibling so the replace cannot cross a filesystem boundary,
                # and it is removed if anything goes wrong.
                #
                # A stale sibling from an earlier hard kill is overwritten
                # rather than tripping us up: nothing reads it, and its only
                # other outcome is to litter the run folder for ever.
                tmp = path.with_name(path.name + ".name-fix")
                try:
                    with open(tmp, "wb") as fh:
                        fh.write(repaired)
                        fh.flush()
                        # THE RENAME IS ATOMIC, THE DATA IS NOT YET THERE.
                        # `os.replace` orders the directory entry, not the
                        # blocks behind it; without this a power cut can land
                        # the new name on top of unwritten content, which is
                        # the exact scenario the swap exists to prevent.
                        os.fsync(fh.fileno())
                    # Mode, times, Finder flags and extended attributes belong
                    # to the user's file, not to our temp copy. A profile they
                    # made read-only must not come back writable, and a Finder
                    # comment or tag must survive a change to its name.
                    shutil.copystat(path, tmp)
                    from core.file_manager import replace_read_only_too
                    replace_read_only_too(tmp, path)
                finally:
                    try:
                        tmp.unlink()
                    except OSError:
                        pass          # already replaced, which is the good case
                log.info("Restored non-ASCII profile name in %s", path.name)
        except Exception:                     # noqa: BLE001 — cosmetic only
            log.warning("Could not restore the profile's accented name",
                        exc_info=True)

    def _scan_line(self, line: str) -> None:
        for pattern, key, fmt in _COLPROF_ERROR_PATTERNS:
            m = pattern.search(line)
            if m:
                self._matched_errors.append((key, fmt.format(*m.groups()) if fmt else ""))
        for pattern, key, fmt in _COLPROF_WARNING_PATTERNS:
            m = pattern.search(line)
            if m:
                self._matched_warnings.append((key, fmt.format(*m.groups())))

    def primary_failure(self) -> tuple[str, str] | None:
        """Return (key, friendly_message) of the first structured error, or
        None if no known error pattern was matched. The UI can pick a bespoke
        dialog by key (e.g. "fwa_no_uv") or fall back to a generic dialog.

        "The file could not be read" told the user to check that they had not
        edited it by hand. When what colprof refused is the measurement's copy
        of the printer calibration, ChromIQ wrote that file, so the window says
        so instead (M-CAL-TABLE-DAMAGED); every other read error keeps its
        text."""
        if not self._matched_errors:
            return None
        first = self._matched_errors[0]
        if first[0] == "ti3_read" and self._ti3_path is not None:
            from workflow.cal_repair import cal_table_damaged
            if cal_table_damaged(self._ti3_path):
                from workflow import measurement_messages as M
                _title, body = M.M_CAL_TABLE_DAMAGED.render(
                    file=Path(self._ti3_path).name)
                return ("cal_table_damaged", body)
        return first

    def last_output(self, n: int = 12) -> str:
        """The last *n* non-blank, non-progress lines colprof printed — shown when
        a build fails without a recognised error pattern, so the real reason
        (whatever colprof actually said) is never swallowed."""
        lines = [ln.rstrip() for ln in self._last_log.splitlines()
                 if ln.strip() and not ln.rstrip().endswith("%")]
        return "\n".join(lines[-n:])

    def captured_warnings(self) -> list[tuple[str, str]]:
        """Structured warnings captured during the most recent run."""
        return list(self._matched_warnings)

    def install_profile(self, icc_path: Path,
                        install_name: "str | None" = None,
                        *, fallback_stem: "str | None" = None,
                        description: "str | None" = None,
                        dest_name: "str | None" = None) -> Path:
        """Copy .icc file to the system ICC profile folder. Returns the installed path.

        **THE ONE DOOR.** Both Install buttons come through here, so the name
        they give the installed copy cannot drift apart again.

        ``install_name`` (no extension) names the INSTALLED COPY only — Knut's
        "Profile file name same as description for installed copy" checkbox.
        The project's own file always keeps its name; an installed profile of
        the same name is replaced, which is the normal way to update one.

        ``fallback_stem`` is what to call the copy when there is no
        ``install_name``, for a profile whose file on disk is ROLE-named:
        Check and Refine can be handed ``merged.icc`` or ``calibrated.icc``,
        and a system profile folder full of files called "merged" names
        nothing. Without it the source file's own name is kept, which is the
        long-standing behaviour for a normal ``<project>.icc``.

        The work is :func:`install_profile_file`; this stays because the Build
        tab holds a builder and reads better for it.
        """
        return install_profile_file(icc_path, install_name,
                                    fallback_stem=fallback_stem,
                                    description=description,
                                    dest_name=dest_name)

    def sanity_check(self, icc_path: Path, log_output: str = "") -> list[str]:
        """Return list of warning strings; empty = pass."""
        issues: list[str] = []

        if not icc_path.exists():
            issues.append("Profile file not found.")
            return issues

        size = icc_path.stat().st_size
        if size < 1000:
            issues.append(f"Profile is suspiciously small ({size} bytes).")
        if size > 20_000_000:
            issues.append(f"Profile is very large ({size / 1e6:.1f} MB). Check quality setting.")

        combined = log_output or self._last_log
        for pattern, msg in [
            (r"Warning.*out of gamut",    "Out-of-gamut warnings in measurements."),
            (r"Profile creation failed", "colprof reported a failure."),
        ]:
            if re.search(pattern, combined, re.IGNORECASE):
                issues.append(msg)

        # Surface the structured warnings captured live during the run too.
        for _key, friendly in self._matched_warnings:
            if friendly and friendly not in issues:
                issues.append(friendly)

        return issues

    def expected_icc_path(self, params: ProfileParams) -> Path:
        # colprof APPENDS the ICC extension to the basename it is handed (the
        # same basename _build_args passes in). For a normal name that equals
        # base.with_suffix(ext); but when the basename itself still carries a
        # dotted token — e.g. a stray ".icm" left in the target name, giving a
        # "<name>.icm.ti3" measurement file — colprof writes "<name>.icm.icc",
        # whereas with_suffix() would instead look for "<name>.icc". Check the
        # literal appended form first so such a profile is still found, then the
        # legacy replace form for plain names.
        #
        # Within each form, `profile_file` decides between .icc and .icm the
        # way `Run.profile_icc` does (the newer wins, #210). Preferring .icc
        # here while the run preferred .icm let a rebuild archive a stale .icc
        # and then let colprof overwrite the newer .icm unarchived.
        from core.file_manager import profile_file
        base = params.ti3_path.with_suffix("")
        for icc, icm in (
                # what colprof actually writes
                (Path(str(base) + ".icc"), Path(str(base) + ".icm")),
                # legacy / extension-free names
                (base.with_suffix(".icc"), base.with_suffix(".icm"))):
            found = profile_file(icc, icm)
            if found.exists():
                return found
        return Path(str(base) + ".icc")

    # ------------------------------------------------------------------

    def _build_args(self, p: ProfileParams,
                    ink_limit_from: "Path | None" = None) -> list[str]:
        """colprof's arguments for *p*.

        *ink_limit_from* names the measurement whose ``TOTAL_INK_LIMIT``
        becomes ``-l`` when it is not *p*'s own file. The Build Profile
        command box passes the FRESH measurement while the build will run on
        a ``merged.ti3`` that does not exist yet: ``average -m`` keeps the
        first file's keywords, so the merge carries the fresh measurement's
        limit and no other (measured with Argyll 3.5.0 on 2026-11-02: a limit
        only in the second file did not reach the result)."""
        # Never a -f the FWA gate refuses (see `build`); asked of the file
        # that carries the keywords (a merge keeps the first file's).
        from workflow.fwa_gate import without_refused_fwa
        p, _ = without_refused_fwa(p, ink_limit_from)
        args: list[str] = []
        if p.verbose:
            args.append("-v")        # colprof prints progress + any error
        desc = p.description or p.ti3_path.stem
        args += ["-D", desc]
        args.append(f"-a{p.algorithm}")
        args.append(f"-q{p.quality}")
        if p.b2a_quality:
            args.append(f"-b{p.b2a_quality}")
        if abs(p.smoothing - 0.5) > 0.01:
            args += [f"-r{p.smoothing:.2f}"]
        # colprof takes -V 1.0 to 3.0 and stops with its usage text outside
        # it (colprof.c 3.5.0, D-10); a value stored when a spinner allowed
        # 4.0 (targen's range) is clamped here, the one place every colprof
        # build passes.
        dark = min(max(float(p.dark_emphasis), 1.0), COLPROF_DARK_EMPHASIS_MAX)
        if abs(dark - 1.0) > 0.01:
            args += [f"-V{dark:.1f}"]
        if p.gamut_src:
            args += ["-s", p.gamut_src]
        if p.k_rule:
            # -kz/-kh/-kx/-kr/-kp … (uppercase -K = locus variant); the five
            # curve values follow a "p" rule as separate arguments.
            args.append(("-K" if p.k_locus else "-k") + p.k_rule)
            if p.k_rule == "p":
                args += [f"{p.k_stle:g}", f"{p.k_stpo:g}", f"{p.k_enpo:g}",
                         f"{p.k_enle:g}", f"{p.k_shape:g}"]
        # Always stamp a manufacturer + model description so the profile is
        # self-identifying: colprof writes these as the 'dmnd'/'dmdd' device-ID
        # tags, which a device-link then copies into its profile-sequence ('pseq')
        # — otherwise that entry is left blank ("placeholder"). Falls back to
        # "ChromIQ" / the profile description when the caller hasn't set them.
        args += ["-A", p.manufacturer or "ChromIQ"]
        args += ["-M", p.model or desc]
        if p.copyright:
            # TRANSLITERATED, NOT LEFT TO COLPROF. The copyright goes into a
            # v2 `text` tag, which is ASCII by definition and has no Unicode
            # field to repair afterwards the way `desc` has — so this is the
            # only moment the accents can survive in any readable form.
            # "© 2026 Müller Druckerei" reaches the profile as
            # "(c) 2026 Mueller Druckerei" instead of "? 2026 M?ller Druckerei".
            # The engine path already did this; the two disagreed.
            args += ["-C", icc_text.ascii_fallback(p.copyright)]
        if p.illuminant:
            args += ["-i", p.illuminant]
        if p.observer:
            args += ["-o", p.observer]
        if p.src_viewing_cond:
            args.append(f"-c{p.src_viewing_cond}")
        if p.dst_viewing_cond:
            args.append(f"-d{p.dst_viewing_cond}")
        if p.fwa_enabled:
            args.append(f"-f{p.fwa_illum}" if p.fwa_illum else "-f")
        z_attrs = "".join(filter(None, [p.z_surface, p.z_media_type, p.z_polarity, p.z_color_mode]))
        if z_attrs:
            args += ["-Z", z_attrs]
        if p.z_default_intent:
            args += ["-Z", p.z_default_intent]
        if p.gamut_sat_src:
            args += ["-S", p.gamut_sat_src]
        if p.no_perc_gamut:
            args.append("-nP")
        if p.no_sat_gamut:
            args.append("-nS")
        if p.inv_gamut_map:
            args.append("-nI")
        if p.perc_intent:
            args.append(f"-t{p.perc_intent}")
        if p.sat_intent:
            args.append(f"-T{p.sat_intent}")
        if p.no_grid_pos:
            args.append("-np")
        if p.no_embedded_data:
            args.append("-nc")
        if p.no_input_shaper:
            args.append("-ni")
        if p.no_output_shaper:
            args.append("-no")
        # Input-profile white-point handling (-u / -ua / -uc / -u <scale>) and the
        # general primary clamp (-R). Mutually-exclusive -u modes (#121, Knut).
        if p.wp_mode in ("u", "uR"):
            args.append("-u")
        elif p.wp_mode == "ua":
            args.append("-ua")
        elif p.wp_mode == "uc":
            args.append("-uc")
        elif p.wp_mode == "scale" and p.wp_scale > 0:
            args += ["-u", f"{p.wp_scale:g}"]
        # -R, from either the "uR" white-point mode (which IS -u -R) or the
        # switch on its own — ONCE, however both arrive. colprof takes the flag
        # twice without complaining, but the command ChromIQ shows the user is
        # the command it runs, and "-u -R -R" is not a command anybody wrote.
        if p.clip_primaries or p.wp_mode == "uR":
            args.append("-R")
        if p.extra_args:
            args += shlex.split(p.extra_args)
        # Multi-ink charts (#72): the chart's TOTAL_INK_LIMIT rides the
        # .ti1 → .ti2 → .ti3 chain; prefill colprof's -l from it so the
        # finished profile never asks the printer for more ink than the chart
        # tested — unless the user already set -l/-L themselves. RGB
        # measurements never carry the keyword, so this is a no-op for them.
        if not any(a.startswith(("-l", "-L")) for a in args):
            limit = self._ti3_ink_limit(ink_limit_from or p.ti3_path)
            if limit is not None:
                args.append(f"-l{int(limit)}")
        # Base name without extension
        if p.readings_from is not None:
            # The readings come from another file (the M0/M1/M2 Beta); the
            # profile is still this run's own, beside its measurement.
            import sys as _sys
            ext = ".icm" if _sys.platform == "win32" else ".icc"
            args += ["-O", str(p.ti3_path.with_suffix("")) + ext]
            args.append(str(Path(p.readings_from).with_suffix("")))
            return args
        args.append(str(p.ti3_path.with_suffix("")))
        return args

    @staticmethod
    def _ti3_ink_limit(ti3_path: Path) -> float | None:
        """The measurement's ``TOTAL_INK_LIMIT`` (percent), or None (#72).

        Remembered per file, size and modification time: the command box asks
        on every change of a setting, and a measurement is read once until it
        changes."""
        try:
            st = Path(ti3_path).stat()
        except OSError:
            return None
        return _ink_limit_of(str(ti3_path), st.st_size, st.st_mtime_ns)


@functools.lru_cache(maxsize=32)
def _ink_limit_of(ti3_path: str, _size: int, _mtime_ns: int) -> "float | None":
    """`ProfileBuilder._ti3_ink_limit`'s read, keyed so a changed file is
    read again."""
    try:
        text = Path(ti3_path).read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return None
    m = re.search(r'^TOTAL_INK_LIMIT\s+"([\d.]+)"', text, re.MULTILINE)
    try:
        return float(m.group(1)) if m else None
    except ValueError:
        return None
