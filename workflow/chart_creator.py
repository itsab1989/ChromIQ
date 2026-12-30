"""Orchestrates targen + printtarg to create a test chart."""
from __future__ import annotations

import math
import re
import shlex
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Callable, Optional

from core.logger import get_logger
from core.proc_text import run_text
from core.resource_path import argyll_tool_path
from core.text_io import read_text
from data.patch_db import EXTERNAL_INSTRUMENTS, SUPPORTED_PATCH_SCALES, query_patches

if TYPE_CHECKING:
    from core.argyll_runner import ArgyllRunner
    from core.file_manager import FileManager, Run
    from core.settings import AppSettings


log = get_logger(__name__)


#: Settings key for the default "Text distance from edge -> Clip" in mm. There
#: is no control that writes it yet, and that is exactly why the name lives in
#: one place: :meth:`ChartCreator.default_text_edge_clip_mm` is what the paths
#: with no recipe of their own read, so a preference becomes theirs by being
#: stored under this key rather than by anybody remembering three call sites.
TEXT_EDGE_CLIP_SETTING_KEY = "text_edge_clip_mm"


# ---------------------------------------------------------------------------
# Structured error / warning patterns for targen and printtarg.
# Line refs target Argyll 3.5.0 target/targen.c and target/printtarg.c.
# Most error()s in these files are internal asserts (malloc / RSPL / sobol
# failures) — we surface only the ones with a user-actionable fix.
# ---------------------------------------------------------------------------

#: A tool line that ends at Argyll's error marker, with the sentence still to
#: come on the next line ("targen: Error -" + "ofps: assert, ...").
_ERROR_MARKER_ALONE = re.compile(r"(?:Error\s*-|Error:|Diagnostic:)\s*$")

def _argv_has_profile(argv: "list[str]") -> bool:
    """True when a targen argv carries a pre-conditioning profile: ``-c <icc>``
    or the joined ``-c<icc>`` form."""
    for i, tok in enumerate(argv):
        if tok == "-c":
            return i + 1 < len(argv) and bool(argv[i + 1].strip())
        if tok.startswith("-c") and len(tok) > 2:
            return True
    return False


_TARGEN_ERROR_PATTERNS: list[tuple[re.Pattern[str], str, str]] = [
    # L824 / L863 — preconditioning profile mismatched
    (re.compile(r"ICC profile doesn't match device!"),
     "icc_profile_mismatch",
     "The pre-conditioning ICC profile doesn't match the chart's colour space. "
     "Pick a profile that was built for the same printer / colour space (RGB vs "
     "CMYK), or clear the pre-conditioning profile setting."),
    (re.compile(r"MPP profile doesn't match device!"),
     "mpp_profile_mismatch",
     "The MPP profile doesn't match the chart's colour space. Choose an MPP "
     "file generated for the same device."),
    # L659 — cal curve broken
    (re.compile(r"calibration curve is non-invertable"),
     "cal_noninvertable",
     "The calibration file's transfer curve isn't invertible. The .cal file "
     "may be corrupt — regenerate it with printcal."),
    # L1985 — wrong -p flag for the colour space
    (re.compile(r"Composite grey wedges aren't appropriate for (\S+) device"),
     "grey_wedges_wrong_device",
     "Composite grey wedges aren't appropriate for a '{0}' device. Disable "
     "the composite-grey-wedge option for this colour space."),
    # L1497 — Argyll doesn't know the colorant set
    (re.compile(r"Don't know how to deal with inverted colorant combination 0x([0-9a-fA-F]+)"),
     "unknown_inverted_colorants",
     "Argyll doesn't recognise the inverted colorant combination 0x{0}. "
     "Check the printer / colour-space combo in the Chart tab."),
    # L2454
    (re.compile(r"N-channel must be 16 or less than channels"),
     "too_many_channels",
     "Multi-channel charts can request at most 16 channels and must be less "
     "than the device's channel count. Reduce the N-channel setting."),
    # L3209
    (re.compile(r"Write error\s*:\s*(.+)$"),
     "write_error",
     "Could not write the chart file.\n\nArgyll reported: {0}\n\nCheck that the "
     "output folder is writable and has enough free space."),
]

_TARGEN_WARNING_PATTERNS: list[tuple[re.Pattern[str], str, str]] = [
    # L826
    (re.compile(r"Profile '([^']+)' no\. channels match, but colorant types have not been checked"),
     "profile_unchecked_colorants",
     "Profile '{0}' has the right number of channels for this chart, but its "
     "colorant types weren't verified — make sure it really targets this printer."),
]

_PRINTTARG_ERROR_PATTERNS: list[tuple[re.Pattern[str], str, str]] = [
    # L2287 — paper too short for the TID strip
    (re.compile(r"Paper size not long enough for target identification row \(need ([\d.]+) mm, got ([\d.]+) mm\)"),
     "paper_too_short_tid",
     "The paper isn't long enough for the chart's identification row "
     "(need {0} mm, paper is only {1} mm). Use larger paper, or pick a chart "
     "instrument that doesn't require a TID strip."),
    # L2293
    (re.compile(r"Paper size not long enough for a single patch per row"),
     "paper_too_short_row",
     "The paper isn't long enough for even one patch row. Reduce the patch "
     "scale, switch to a smaller instrument, or use larger paper."),
    # L2331
    (re.compile(r"Not enough width for even one row"),
     "paper_too_narrow",
     "The paper isn't wide enough for even one patch row. Rotate to landscape "
     "or use wider paper."),
    # L2247. THIS ENTRY CANNOT MATCH A BAD `-i`, AND THE COMMENT BELOW THE
    # ENGINE_ONLY_INSTRUMENTS SET USED TO SAY IT DOES.
    #
    # "Unsupported instrument type" is raised at `printtarg.c:2247` for an itype
    # that PARSED and then has no layout branch. A `-i` string printtarg has
    # never heard of dies far earlier, in the argument parser at
    # `printtarg.c:3345`, with "Argument to -i wasn't recognised" — which is
    # exactly what Knut saw, and which no pattern in this table matched. Both
    # are kept: this one for the instrument that parses and cannot be laid out,
    # the next one for the string that never parses at all.
    (re.compile(r"Unsupported instrument type"),
     "unsupported_instrument",
     "printtarg doesn't support the selected instrument for chart layout. "
     "Pick a different chart instrument in the Chart tab."),
    # L3345 — the argument parser, reached before any layout logic.
    (re.compile(r"Argument to -i wasn't recognised"),
     "instrument_not_a_printtarg_code",
     "printtarg does not have a code for this instrument, so it cannot lay "
     "this chart out. ChromIQ's own layout engine lays this instrument's "
     "charts out instead."),
    # L3316 — the custom `-p WWWxHHH` sanity check (1 to 4000 mm on each axis).
    (re.compile(r"Argument to -p was of unexpected size"),
     "paper_outside_printtarg_range",
     "printtarg cannot lay out a chart on paper this size. Its largest custom "
     "page is 4000 x 4000 mm."),
    # L3318 — a `-p` name printtarg does not know.
    (re.compile(r"Failed to recognise argument to -p"),
     "paper_not_a_printtarg_size",
     "printtarg does not recognise this paper size, so it cannot lay this "
     "chart out. Pick one of the standard sizes, or a custom width x height."),
    # Knut, #130 2026-08-01: "printtarg error: input file doesn't contain two or
    # three tables". The tool's own words are accurate and tell nobody what to
    # do — a ".ti1 with the wrong number of tables" is not a thing most people
    # have a mental model of. What it means in practice: the patch list is only
    # the colours, without the two extra tables printtarg needs to lay a sheet
    # out, which is what a .ti1 exported by another program usually looks like.
    (re.compile(r"[Ii]nput file doesn't contain two or three tables"),
     "ti1_wrong_tables",
     "This patch set can't be laid out by printtarg because its .ti1 file holds "
     "only the list of colours. printtarg also needs the two extra sections that "
     "describe how the patches are grouped, and a .ti1 exported by another "
     "program often has just the colours.\n\n"
     "Two ways forward:\n\n"
     "•  Turn on “Use the ChromIQ layout engine instead of printtarg” in Manual "
     "mode — the ChromIQ engine lays this patch set out from the colours alone, "
     "so it does not need those sections.\n\n"
     "•  Or generate the patch set in ChromIQ (Create Chart → Generate Chart), "
     "which writes a .ti1 with everything printtarg expects.\n\n"
     "Nothing has been changed or lost: your chart files and any measurement in "
     "this run are exactly as they were."),
    # L347 / L364 / L379 (PostScript path) and L752/L768/L786 (TIFF path) and
    # L971/L987/L1005 (Render2D path)
    (re.compile(r"Device (white|black|CMY) encoding not appropriate"),
     "device_encoding",
     "The selected instrument's '{0}' colour encoding isn't appropriate for "
     "the chart's colour space — change the instrument or colour space."),
]


# printtarg.c, -K and -I alike: a calibration for other inks than the .ti1's.
# Kept out of the table above because its text is translated (tr() at the
# moment it is shown) and the table's are not; the engine refuses the same
# case with `calibration.CalibrationMismatch` and the same words.
_PRINTTARG_CAL_MISMATCH = re.compile(
    r"Calibration colorspace (\S+) doesn't match \.ti1 (\S+)")


# Instruments the ChromIQ layout engine can lay out itself (issue #93).
# ADDING AN INSTRUMENT? Read docs/adding_an_instrument.md and work through
# docs/adding_an_instrument_checklist.md first: they list every place an
# instrument is registered (this is one of them) and how each is tested.
ENGINE_INSTRUMENTS = {"i1", "p3", "CM", "SS", "CR30", "FD9", "IO2", "XRISIS",
                      "B100XY"}

# Instruments the engine is the ONLY route for - printtarg cannot lay them out
# at all, so the printtarg path is not a fallback, it is a fault (#159).
#
# printtarg's -i takes an ArgyllCMS instrument code. "CR30" is not one, and this
# comment used to name the wrong error for it: printtarg answers "Argument to -i
# wasn't recognised", from its argument parser at `printtarg.c:3345`, and never
# reaches the "Unsupported instrument type" branch at all. MEASURED against the
# real 3.5.0 binary; the complete accepted set is
# `workflow.ti2_relayout.PRINTTARG_INSTRUMENTS`, which mirrors the source.
# Before even that, ChromIQ's own patch-capacity binary search would shell out
# to printtarg once per probe. So the CR30 is forced onto the engine in
# _should_use_engine, and _build_printtarg_args REFUSES to build an argv for it
# rather than emitting a flag printtarg will reject.
ENGINE_ONLY_INSTRUMENTS = {"CR30", "FD9", "IO2", "XRISIS", "B100XY"}

# printtarg's ColorMunki triple-density trick (-ii1) uses -a1.3 by default; the
# engine's native extra-high-density (pscale 1.0) reproduces exactly that size,
# so a printtarg -a maps to engine pscale = -a / this. (Converted in
# _engine_build_kwargs; the engine geometry is in instruments.py density>=3.)
CM_TRIPLE_PRINTTARG_SCALE = 1.3


def match_printtarg_error(text: str) -> "tuple[str, str] | None":
    """``(key, ChromIQ's sentence)`` for the first known printtarg error in
    *text*, or None when no pattern in ``_PRINTTARG_ERROR_PATTERNS`` knows it.

    The table above is scanned line by line during a live build by
    ``ChartCreator._scan_line``, which needs a running creator and its
    ``_matched_errors`` list. This is the same table read as a pure function, so
    a failure that arrives in ONE lump — a ``RuntimeError`` carrying a whole
    ``stderr``, which is how ``workflow.ti2_relayout`` reports one — reaches the
    same words. Written for the patch editor, which was the only window in the
    app that put an Argyll tool's raw stderr in a modal.
    """
    for line in (text or "").splitlines():
        for pattern, key, fmt in _PRINTTARG_ERROR_PATTERNS:
            m = pattern.search(line)
            if m:
                return key, fmt.format(*m.groups())
    return None


def printtarg_said(text: str) -> str:
    """The ONE useful line out of printtarg's output, or "" if there is none.

    MEASURED on the real 3.5.0 binary: an argument-parse failure is 51 lines
    (banner, one ``Diagnostic:`` line, then the whole usage text) and a runtime
    failure is one line beginning ``printtarg: Error - ``. There is no failure
    whose usage text helps, so the usage text is what this drops: the log keeps
    the lot, and the window gets the sentence.
    """
    for line in (text or "").splitlines():
        s = line.strip()
        for marker in ("Diagnostic:", "Error -", "Error:"):
            if marker in s:
                return s.split(marker, 1)[1].strip() or s
    for line in (text or "").splitlines():
        if line.strip():
            return line.strip()
    return ""


def _edge_frame_log_lines(result, mode: str = "measured") -> "list[str]":
    """The Create Chart log lines of the frame for camera photos (a Beta,
    #223): what the frame is on this chart, then the build's notes about it
    (a page without a frame, a frame taking a large share of a page). No line at all for a chart without a frame."""
    from core.i18n import tr
    from workflow import measurement_messages as _mm
    out = []
    frame = int(getattr(result, "edge_frame_patches", 0) or 0)
    if frame:
        lay = result.layout
        colours = (int(getattr(result, "edge_frame_own", 0) or 0)
                   or (int(lay.total_patches) - frame
                       - int(getattr(lay, "padding", 0) or 0)))
        out.append("[INFO] " + tr(
            _mm._EDGE_FRAME_LOG_GREYS if mode == "greys"
            else _mm._EDGE_FRAME_LOG_MEASURED).format(
            frame=frame, colours=max(0, colours)))
    cross = int(getattr(result, "centre_cross_patches", 0) or 0)
    if cross:
        out.append("[INFO] " + tr(_mm._CENTRE_CROSS_LOG).format(cross=cross))
    for why in getattr(result, "edge_frame_notes", ()) or ():
        out.append(tr("[WARNING] {why}").format(why=why))
    return out


def _engine_padding_log_line(total: int, padding: int) -> str:
    """The log line explaining strip fill-up padding, or "" when there is none.

    Shown right after the engine's "<total> patches" line so a total that grew
    past the designed count (e.g. 896 designed → 910 printed) is explained at
    the same place the number appears (#124 follow-up, Knut)."""
    if not padding or padding <= 0:
        return ""
    designed = total - padding
    from core.i18n import count_phrase, tr
    fill = count_phrase(padding, tr("1 paper-white fill-up patch"),
                        tr("{n} paper-white fill-up patches"))
    # ONE `tr()` SENTENCE (4.3.19): it was an English f-string, so only the
    # counted fill-up phrase inside it was ever translated.
    return tr("[ChromIQ layout engine] patch count: {designed} designed "
              "+ {fill} completing the last strip = {total} total. "
              "Instruments read whole strips; the fill-up patches are "
              "measured like any others.").format(
                  designed=designed, fill=fill, total=total)


def _i1p_grid_log_lines(result) -> "list[str]":
    """What Create Chart's log says about i1Profiler's i1iO 2 grid
    (Preferences > Beta, `workflow.i1io.i1profiler_grid`): a chart laid out
    on it, so that someone who had the switch on for hand-held charts sees
    why the table chart looks different; or why a chart it was asked for
    keeps ChromIQ's own layout. Nothing for any other chart."""
    from core.i18n import tr
    if getattr(result, "i1io_i1profiler_grid", False) is True:
        return [tr(
            "[ChromIQ layout engine] This i1iO chart is laid out on "
            "i1Profiler's i1iO 2 grid because Preferences > Beta, \"Also "
            "write an i1Profiler chart\", is on, so that i1Profiler can "
            "measure it too. That is why it looks different from an i1iO "
            "chart made with the option off: i1Profiler's gaps between the "
            "patches, rows that touch, and paper white patches spread over "
            "the chart to fill its grid.")]
    code = str(getattr(result, "i1io_i1profiler_grid_refused", "") or "")
    if code:
        from workflow.i1io.i1profiler_export import reason_text
        return [tr("[ChromIQ layout engine] i1Profiler's grid was not used "
                   "for this i1iO chart: {why}.").format(
                       why=reason_text(code))]
    return []


def _engine_summary_log_line(total: int, steps: int, passes: int,
                             pages: int, seed, randomized: bool = True) -> str:
    """The engine's "what was built" line: patches, grid, pages and seed.

    4.3.19: it was an English f-string ("441 patches (21×21), 1 page, random
    start 1007764308") with only the page count translated, and "random
    start" is not what the panel calls it. The seed is named by the
    Randomisation group's own `tr("Seed:")` label, so the log and the control
    read the same in every language. Both counts go through `count_phrase`,
    so Russian, Ukrainian and Polish get the form each number needs.

    4.3.42 (review 2): a chart in FIXED order names no seed, as its sheet
    no longer does: the number decides nothing there, and "Seed: N" beside
    a fixed-order chart read as if it did.
    """
    from core.i18n import count_phrase, tr
    # 4.3.138: the layout names the strips of its LAST page; the line speaks of
    # the whole chart ("240 patches (15×2), 3 pages" had 16 strips)
    if int(pages) > 1 and int(steps) > 0:
        passes = -(-int(total) // int(steps))
    patches = count_phrase(int(total), tr("1 patch"), tr("{n} patches"))
    page_text = count_phrase(int(pages), tr("1 page"), tr("{n} pages"))
    if not randomized:
        return tr("[ChromIQ layout engine] {patches} ({steps}×{passes}), "
                  "{pages}").format(patches=patches, steps=steps,
                                    passes=passes, pages=page_text)
    return tr("[ChromIQ layout engine] {patches} ({steps}×{passes}), "
              "{pages}, {seed_label} {seed}").format(
                  patches=patches, steps=steps, passes=passes,
                  pages=page_text, seed_label=tr("Seed:"), seed=seed)


def _neighbour_log_lines(moves, left: int, randomized: bool,
                         moved: int = 0) -> "list[str]":
    """R7: M-CHART-NEIGHBOURS-MOVED for the swaps the layout engine made on
    a chart in fixed order, and M-CHART-NEIGHBOURS-LEFT when pairs are left
    that no swap could clear; nothing for a randomised chart."""
    if randomized:
        return []
    from core.i18n import tr
    from workflow import measurement_messages as M
    out = []
    if moves:
        pairs = ", ".join(tr("{a} and {b}").format(a=a, b=b)
                          for a, b in moves)
        title, body = M.M_CHART_NEIGHBOURS_MOVED.render(
            pairs=pairs, n=int(moved or 2 * len(moves)))
        out.append(f"[{title}] {body}")
    if left:
        title, body = M.M_CHART_NEIGHBOURS_LEFT.render()
        out.append(f"[{title}] {body}")
    return out


def _ramp_whites_log_line(added: int,
                          tool: str = "[ChromIQ layout engine]") -> str:
    """The log line for a calibration chart whose ramps were put on strips of
    their own, or "" when nothing was added (#182, Knut 5965186237)."""
    if added <= 0:
        return ""
    from core.i18n import count_phrase, tr
    whites = count_phrase(added, tr("1 paper-white patch"),
                          tr("{n} paper-white patches"))
    return tool + " " + tr(
        "Each ink's ramp starts its own strip with its own paper white: "
        "{whites} added. printcal averages every paper white.").format(
            whites=whites)


def _low_contrast_log_line(labels: "list[str]", randomized: bool) -> str:
    """The engine's note about strips with a very dark patch beside a very
    light one under "Black & white" spacers, or "" when there are none.

    The layout engine only names a strip when black and white spacers are
    really drawn (`contrast.drawn_low_contrast_passes`, 4.3.19), so the text
    can say what the bar between those two patches looks like. The strips are
    named by their strip names, the letters ChromIQ prints above them when
    strip letters are on; the Measure tab and chartread call them by the same
    names whether the letters are printed or not (review 4.3.19 r1, N6). The control names are the Create Chart
    panel's own `tr()` labels, filled in, so they always read as on screen. The
    "New seed" advice is left out for a chart whose order is fixed, where that
    button does nothing.
    """
    labels = [str(x) for x in labels or []]
    if not labels:
        return ""
    from core.i18n import tr
    names = dict(spacers=tr("Spacers"), coloured=tr("Coloured"),
                 layout=tr("ChromIQ layout"), expert=tr("Expert Options"),
                 randomisation=tr("Randomisation"), new_seed=tr("New seed"))
    if len(labels) == 1:
        if randomized:
            text = tr(
                "[ChromIQ layout engine] Note about strip {label}: a very dark "
                "patch sits right next to a very light one. A black spacer "
                "between the two looks almost like the dark patch, and a white "
                "one almost like the light patch, so the instrument may find "
                "that patch edge less easily. Most charts read fine anyway. If "
                "this strip does not read cleanly, set “{spacers}” "
                "to “{coloured}” ({layout}, {expert}), which picks "
                "for every gap the colour that stands out most from both of "
                "its neighbours, or press “{new_seed}” ({layout}, "
                "{randomisation}) and build the chart again, so the patches "
                "land in a different order.")
        else:
            text = tr(
                "[ChromIQ layout engine] Note about strip {label}: a very dark "
                "patch sits right next to a very light one. A black spacer "
                "between the two looks almost like the dark patch, and a white "
                "one almost like the light patch, so the instrument may find "
                "that patch edge less easily. Most charts read fine anyway. If "
                "this strip does not read cleanly, set “{spacers}” "
                "to “{coloured}” ({layout}, {expert}), which picks "
                "for every gap the colour that stands out most from both of "
                "its neighbours.")
        return text.format(label=labels[0], **names)
    if randomized:
        text = tr(
            "[ChromIQ layout engine] Note about strips {labels}: in each of "
            "them a very dark patch sits right next to a very light one. A "
            "black spacer between the two looks almost like the dark patch, and "
            "a white one almost like the light patch, so the instrument may "
            "find that patch edge less easily. Most charts read fine anyway. "
            "If one of these strips does not read cleanly, set "
            "“{spacers}” to “{coloured}” ({layout}, "
            "{expert}), which picks for every gap the colour that stands out "
            "most from both of its neighbours, or press “{new_seed}” "
            "({layout}, {randomisation}) and build the chart again, so the "
            "patches land in a different order.")
    else:
        text = tr(
            "[ChromIQ layout engine] Note about strips {labels}: in each of "
            "them a very dark patch sits right next to a very light one. A "
            "black spacer between the two looks almost like the dark patch, and "
            "a white one almost like the light patch, so the instrument may "
            "find that patch edge less easily. Most charts read fine anyway. "
            "If one of these strips does not read cleanly, set "
            "“{spacers}” to “{coloured}” ({layout}, "
            "{expert}), which picks for every gap the colour that stands out "
            "most from both of its neighbours.")
    return text.format(labels=", ".join(labels), **names)


def _chromiq_clip_active(p: "ChartParams") -> bool:
    """True when ChromIQ-style clipping border applies to this chart.

    Gating: setting enabled AND the user did NOT suppress the left clip border
    AND instrument is i1Pro family AND paper is large enough for the rotated
    text to be legible.

    The suppress toggle stays meaningful even with the setting on: leaving it
    unchecked yields the ChromIQ branded strip (we force -L internally and
    shift the patches to make room); checking it suppresses the border
    entirely (-L, no shift, no strip) and routes commands/notes to the right
    margin as usual.
    """
    from workflow.tiff_metadata import ALLOWED_LEFT_CLIP_PAPERS
    return (
        p.chromiq_clip_style
        and not p.disable_left_border
        and p.instrument in {"i1", "p3"}
        and p.paper in ALLOWED_LEFT_CLIP_PAPERS
    )


def _effective_suppress_lb(p: "ChartParams") -> bool:
    """The -L state used for patch-capacity lookups.

    ChromIQ-style forces -L, so the page is laid out at full (-L-enabled)
    capacity even when the user left "Suppress left clip border" unchecked.
    Triple-density also forces -L: the i1Pro layout has no useful clip border
    on a ColorMunki workflow, and the patch tables for that mode assume -L.
    """
    triple = p.triple_density and p.instrument == "CM"
    return p.disable_left_border or _chromiq_clip_active(p) or triple


def _extra_printtarg_affects_layout(extra: str) -> bool:
    """True when extra_printtarg_args contains a flag that changes capacity.

    -A <scale != 1.0>  → spacer-bar width changes, capacity shifts.
    -n                 → no spacers at all, more room per patch.
    Other printtarg extras the manual mode collects (-Q, -N, -K, -I, -R, -D,
    -U, -C, -c) leave the layout untouched and are safe for the fast
    patch_db lookup. When this returns True the caller routes to the binary
    search so the override actually participates in the patch count.
    """
    if not extra:
        return False
    try:
        toks = shlex.split(extra)
    except ValueError:
        return False
    i = 0
    while i < len(toks):
        tok = toks[i]
        if tok == "-n":
            return True
        scale_val: str | None = None
        consumed = 1
        if tok == "-A" and i + 1 < len(toks):
            scale_val = toks[i + 1]
            consumed = 2
        elif tok.startswith("-A") and len(tok) > 2:
            scale_val = tok[2:]
        if scale_val is not None:
            try:
                if abs(float(scale_val) - 1.0) > 0.01:
                    return True
            except ValueError:
                pass
        i += consumed
    return False


# Stamped-text shortening: long target names and -c/-K filenames blow out the
# right-margin command lines on the TIFF, so we truncate them for display only.
# The argv handed to ArgyllRunner is unchanged — only the strings rendered by
# the stamper see the shortened form.
_STAMP_NAME_CAP = 16
_STAMP_ELLIPSIS = "(…)"
_STAMP_PATH_FLAGS = frozenset({"-c", "-K", "-k"})


def _shorten_for_stamp(token: str) -> str:
    """Path → basename → truncate at _STAMP_NAME_CAP, append `(…)` if cut."""
    base = Path(token).name if ("/" in token or "\\" in token) else token
    if len(base) <= _STAMP_NAME_CAP:
        return base
    return base[:_STAMP_NAME_CAP] + _STAMP_ELLIPSIS


def _shorten_argv_for_stamp(args: list[str]) -> list[str]:
    """Return a copy of argv with long names shortened for the printed stamp.

    Affects the trailing positional (target name) and the value following any
    path-bearing short flag (-c preconditioning profile, -K/-k calibration).
    """
    out = list(args)
    i = 0
    while i < len(out) - 1:
        if out[i] in _STAMP_PATH_FLAGS:
            out[i + 1] = _shorten_for_stamp(out[i + 1])
            i += 2
            continue
        i += 1
    if out and not out[-1].startswith("-"):
        out[-1] = _shorten_for_stamp(out[-1])
    return out


# Auto neutrals: -g, -e, -B targets. Shared between Guided Mode (always
# auto-computed from instrument+paper+pages) and Manual Mode (opt-in per
# row via Auto checkboxes).
#
# Anchor: 560 total patches → -g32 -e4 -B4. 560 matches i1Pro+A4 landscape
# at the m10_a0.95 -L reference layout and gives a clean "A3 landscape =
# 2× A4 landscape" ratio in Guided Mode. This is the *default* anchor; the
# user can override it via the "Grey ramp reference" setting, which is passed
# in as ref_budget to manual_neutrals() / guided_neutrals() (lower = denser
# neutrals, higher = sparser). The floors/caps below are unaffected.
#
# Scaling: "effective sheets" = total_patches / ref_budget (default 560).
#   -g  scales linearly: 32 × eff_sheets, capped at 128.
#   -e/-B compound ×1.5 per doubling of eff_sheets, capped at 8.
#   floors: -g ≥ 8, -e/-B ≥ 2.
#
# For Guided Mode the total_patches is the patch_db nominal × pages, with
# layout knobs (margin, patch_scale) pinned to reference values and
# suppress_lb / density flags following the chart's actual state. For
# Manual Mode the user supplies total_patches directly (or it's the auto-
# estimated patch count from -f Auto).
REF_BUDGET                = 560   # query_patches("i1","A4R", suppress_lb=True,
                                  #                margin_mm=10, patch_scale=0.95)
GUIDED_REF_MARGIN_MM      = 10
GUIDED_REF_PATCH_SCALE    = 0.95
GUIDED_GREY_REF_STEPS     = 32    # "1 effective sheet → 32 grey steps"
GUIDED_GREY_MAX           = 128
GUIDED_GREY_MIN           = 8
GUIDED_NEUTRAL_BASE       = 4     # -e/-B reference at eff_sheets = 1
GUIDED_NEUTRAL_DOUBLE_X   = 1.5   # multiplier per doubling of eff_sheets
GUIDED_NEUTRAL_MAX        = 8
GUIDED_NEUTRAL_MIN        = 2
GUIDED_NEUTRAL_BUDGET_FRC = 0.50  # Guided-only: neutrals ≤ 50 % of nominal
GUIDED_LOW_CAPACITY_PS    = 200   # Guided-only: drop -e/-B base by 1 here

# Back-compat alias (older import sites).
GUIDED_REF_BUDGET         = REF_BUDGET

# Sanity check: keep REF_BUDGET in sync with patch_db.
assert query_patches("i1", "A4R", suppress_lb=True,
                     margin_mm=GUIDED_REF_MARGIN_MM,
                     patch_scale=GUIDED_REF_PATCH_SCALE) == REF_BUDGET, (
    "REF_BUDGET out of sync with patch_db — update the constant or the "
    "patch_db entry."
)


def _neutrals_from_eff_sheets(eff_sheets: float,
                              base_white: int,
                              base_black: int) -> tuple[int, int, int]:
    """Core math shared by Guided and Manual neutrals.

    grey scales linearly (32 × eff_sheets); -e/-B compound by ×1.5 per
    doubling. Floors and caps applied at the boundaries.
    """
    grey  = max(GUIDED_GREY_MIN,
                min(GUIDED_GREY_MAX,
                    round(GUIDED_GREY_REF_STEPS * eff_sheets)))
    if eff_sheets > 0:
        # 1.5^log2(eff) — equivalent to eff^log2(1.5). At eff=1 → 1×,
        # at eff=2 → 1.5×, at eff=0.5 → 1/1.5×.
        factor = GUIDED_NEUTRAL_DOUBLE_X ** math.log2(eff_sheets)
    else:
        factor = 0.0
    white = max(GUIDED_NEUTRAL_MIN,
                min(GUIDED_NEUTRAL_MAX, round(base_white * factor)))
    black = max(GUIDED_NEUTRAL_MIN,
                min(GUIDED_NEUTRAL_MAX, round(base_black * factor)))
    return grey, white, black


def manual_neutrals(total_patches: int,
                    base_white: int = GUIDED_NEUTRAL_BASE,
                    base_black: int = GUIDED_NEUTRAL_BASE,
                    ref_budget: int = REF_BUDGET) -> tuple[int, int, int]:
    """Return (grey_steps, white_patches, black_patches) for Manual Mode.

    Drives the per-row Auto checkboxes on -g / -e / -B. Total patches is
    whatever the user (or the -f Auto estimator) currently has set. At the
    anchor (ref_budget, default 560) the result is the original suggester's
    -g32 -e4 -B4. ref_budget is the user-configurable "Grey ramp reference".
    """
    if total_patches <= 0:
        # Sentinel for the live preview when -f itself is still being
        # auto-estimated and we don't have a real total to work from.
        return GUIDED_GREY_MIN, base_white, base_black
    eff = total_patches / max(1, ref_budget)
    return _neutrals_from_eff_sheets(eff, base_white, base_black)


def guided_neutrals(instrument: str,
                    paper: str,
                    pages: int,
                    base_white: int,
                    base_black: int,
                    suppress_lb: bool,
                    double_density: bool = False,
                    triple_density: bool = False,
                    no_strip_limit: bool = False,
                    ref_budget: int = REF_BUDGET) -> tuple[int, int, int]:
    """Return (grey_steps, white_patches, black_patches) for Guided Mode.

    All three values are driven by a single number — "effective sheets" —
    so they scale together with the instrument+paper+pages combo. The
    nominal lookup uses the chart's actual suppress_lb (clip strip eats
    real space on i1Pro/p3) plus density flags (ColorMunki rig modes
    multiply the budget significantly), but otherwise pins margin and
    patch_scale to the reference values so layout knobs don't perturb
    neutrals.

    A final proportional-scale guardrail kicks in only for degenerate
    tiny-budget combos where the trio would still crowd out colour patches.
    """
    nominal = query_patches(instrument, paper,
                            double_density=double_density,
                            suppress_lb=suppress_lb,
                            margin_mm=GUIDED_REF_MARGIN_MM,
                            patch_scale=GUIDED_REF_PATCH_SCALE,
                            triple_density=triple_density,
                            no_strip_limit=no_strip_limit)
    if nominal is None:
        # ColorMunki and SpectroScan have fixed layouts in patch_db —
        # margin/patch_scale aren't honored, so the reference kwargs miss.
        # Retry with patch_db's default layout (those instruments ignore
        # the layout knobs internally anyway).
        nominal = query_patches(instrument, paper,
                                double_density=double_density,
                                suppress_lb=suppress_lb,
                                triple_density=triple_density,
                                no_strip_limit=no_strip_limit)
    if nominal is None and triple_density and instrument == "CM":
        # Triple table was measured at -a 1.3 -m 5 -P; the reference and
        # default kwargs above don't match those values, so query_patches
        # now returns None on a non-preset call. Guided mode always uses
        # the preset, so retry with it explicitly.
        nominal = query_patches(instrument, paper,
                                double_density=False,
                                suppress_lb=suppress_lb,
                                margin_mm=5, patch_scale=1.3,
                                triple_density=True, no_strip_limit=True)
    if nominal is None:
        # Genuinely unknown combo — fall back to a page-based ladder so
        # the chart still gets sensible neutrals.
        eff_sheets = float(pages)
    else:
        eff_sheets = (nominal * pages) / max(1, ref_budget)

    if nominal is not None and nominal < GUIDED_LOW_CAPACITY_PS:
        eff_white = max(base_white - 1, GUIDED_NEUTRAL_MIN)
        eff_black = max(base_black - 1, GUIDED_NEUTRAL_MIN)
    else:
        eff_white = base_white
        eff_black = base_black

    grey_ideal, white_ideal, black_ideal = _neutrals_from_eff_sheets(
        eff_sheets, eff_white, eff_black
    )

    if nominal is None:
        return grey_ideal, white_ideal, black_ideal

    total_budget = nominal * pages
    neutrals     = grey_ideal + white_ideal + black_ideal
    cap          = int(total_budget * GUIDED_NEUTRAL_BUDGET_FRC)
    if neutrals <= cap or neutrals == 0:
        return grey_ideal, white_ideal, black_ideal

    scale = cap / neutrals
    return (max(GUIDED_GREY_MIN,    int(grey_ideal  * scale)),
            max(GUIDED_NEUTRAL_MIN, int(white_ideal * scale)),
            max(GUIDED_NEUTRAL_MIN, int(black_ideal * scale)))


def _target_info_record(params) -> dict:
    """The sidecar's ``target_info`` for *params*: the four fields, or {}
    when none is filled (4.3.94)."""
    from workflow import target_info as _ti
    info = getattr(params, "target_info", None)
    return {} if _ti.is_empty(info) else _ti.clean(info)


@dataclass
class ChartParams:
    # Guided-mode selections
    instrument: str = "i1"
    paper: str = "A4"
    pages: int = 1
    double_density: bool = False
    disable_left_border: bool = True

    # targen params
    device_type: str = "2"
    patches: int = 0            # 0 = auto-compute from DB / binary search (guided); pass -f0 to targen (manual)
    is_manual: bool = False     # True = manual mode; skip patch DB lookup, pass patches directly to targen
    white_patches: int = 4
    black_patches: int = 4
    good_mode: bool = True
    grey_steps: int = 0
    single_channel_steps: int = 0
    # When True, emit the neutral ramp as targen -n (profile-derived neutral
    # axis) instead of -g (device-space grey). Set by Guided Mode when a
    # refinement / pre-conditioning profile (-c) is supplied; -n requires it.
    neutral_axis_from_profile: bool = False
    extra_targen_args: str = ""
    # When True, build the full-spread patches with targen's perceptual
    # quasi-random sampler (-Q) instead of the default Optimised Farthest
    # Point Sampling (OFPS). OFPS gives the best spread but degenerates into
    # an effective hang for certain preconditioning profiles at high patch
    # counts; -Q keeps the perceptual distribution but is always fast. Set by
    # the "rebuild faster" escape hatch when the slow-chart watchdog fires.
    # See docs / the targen OFPS-cliff investigation.
    fast_sampler: bool = False

    # printtarg params
    tiff_dpi: int = 300
    tiff_16bit: bool = False
    patch_scale: float = 1.0
    # printtarg -A (spacer-only scale). Carried for metadata (the editor's
    # LayoutOptions) only — the printtarg command itself still gets -A via the
    # manual ParameterWidget build_args path, so this field must NOT be re-emitted
    # there or -A would appear twice.
    spacer_scale: float = 1.0
    margin_mm: int = 6
    no_randomise: bool = False
    bw_spacers: bool = False
    # printtarg -n (no spacers at all). Like spacer_scale, carried for metadata
    # (the editor's LayoutOptions spacer_mode="none") only — manual mode emits
    # -n via the widget build_args path, so this field must NOT be re-emitted.
    no_spacers: bool = False
    no_strip_limit: bool = False
    #: i1Pro 3+: `LayoutRecipe.auto_strip_mm` for a chart without a recipe
    #: (Guided). 0 = 220 mm, as every chart before 4.3.131: a built-in preset
    #: without a recipe and every caller that does not say so keep it.
    auto_strip_mm: float = 0.0
    extra_printtarg_args: str = ""

    # ChromIQ-only synthetic option (ColorMunki + rig only). When True we
    # generate the chart with -ii1 (i1Pro strip geometry) plus -a 1.3 / -m 5 /
    # -P so a ColorMunki + rig can read the tighter layout, then rewrite the
    # produced .ti2 so TARGET_INSTRUMENT references the ColorMunki again.
    triple_density: bool = False

    target_name: str = "chart"
    chart_notes: str = ""             # free-text user notes stamped onto the TIFF
    # #130: the RUN's description, carried so the chart can stamp it and record
    # it. Written into the sidecar as provenance and never read back from
    # there — the run's own meta.json is the only copy that decides, and a
    # second readable copy is how the two come to disagree (Knut, §2).
    run_description: str = ""
    # 4.3.94: the run's target information (`workflow.target_info`): the
    # printer, inks, paper and media the chart is printed with. Fills the
    # Notes box's lines and `{printer}` / `{ink}` / `{paper_type}` /
    # `{media}`; recorded in the sidecar only when any of it is filled, so a
    # chart without it is written exactly as before.
    target_info: dict = field(default_factory=dict)
    stamp_commands: bool = True       # also stamp the targen + printtarg commands used
    # The Create Chart registry (every targen + printtarg row) as it was at
    # Generate. Recorded into the chart's channels.json so loading the chart
    # brings back the exact settings that made it — Knut's sidecar-precedence
    # ruling, extended to the targen rows (beta.4: "Targen parameters are not
    # loaded with charts json file"). Empty for charts made by paths that
    # never ran the tab (the editor, built-ins), which restore their own way.
    settings_snapshot: dict = field(default_factory=dict)
    # Whether Manual's "Auto patch count" box was ticked at Generate (B8-1363).
    # The registry above records -f as 0 whenever it is, so without this a
    # chart built with Auto on reopened with the box off and -f 0, and the
    # next Generate built the fixed patches alone (528 became 22). None for a
    # build that never ran Create Chart's collector (the editor, for one),
    # which records nothing.
    auto_patches: "bool | None" = None
    # True when this chart lays out a patch set it was GIVEN (a built-in's
    # bundled .ti1, a preset's attached one, a loaded patch set), so targen was
    # not run and cannot make it again from the settings on screen (B8-1363).
    # Recorded in the sidecar; reopening the chart binds its own .ti1 again,
    # as a patch set not written by targen always was.
    patch_set_given: "bool | None" = False
    # Whether the printed sheets of an i1iO chart whose pages are pieces are
    # built with it (`workflow.i1io.sheets`). Off for the live preview, which
    # draws on every turn of a knob; the Print tab builds them then.
    compose_sheets: bool = True
    # When the chart was laid out from an existing patch set (a preset, a loaded
    # .ti1, a prebuilt chart, or one applied from the editor), targen was NOT run
    # — so the command stamp shows the chart-LAYOUT name instead of a misleading
    # targen line, keeping only the printtarg command (#70, Knut's model).
    chart_layout_name: str | None = None
    # When True (and gating holds: instrument in {i1, p3}, -L off, paper in
    # ALLOWED_LEFT_CLIP_PAPERS), fill the left clip strip with two rotated
    # info columns: chart context + archival form fields + jig-orientation note.
    left_clip_info: bool = False
    # ChromIQ-style clipping border (Preferences → i1Pro). When True and gating
    # holds (instrument in {i1, p3} + paper in ALLOWED_LEFT_CLIP_PAPERS), the
    # workflow forces -L, shifts patches right by ~28 mm to create a fresh
    # left strip, and always stamps the ChromIQ left-clip content there. The
    # right-margin command/notes stamp is skipped because its target area
    # gets pushed off the page by the shift.
    chromiq_clip_style: bool = False
    # The date the chart's record strip should carry, ``YYYY-MM-DD``. Empty for
    # a new chart, which is stamped with today. A chart being REBUILT from its
    # stored copy sets this to the date it was originally made, so the sheet
    # that comes back matches the one that was measured (Knut, #130).
    chart_date: str = ""
    #: How the ChromIQ layout engine makes the strip and patch labels.
    #: "argyll" (every new layout) labels exactly as ArgyllCMS does and refuses
    #: a pattern pair the readers could not read back (forum report and Knut's
    #: ruling, #182 5965589190, 2026-10-03). "legacy" is ChromIQ's rule before
    #: 4.3.3-beta.7, set ONLY by Restore Used Chart for a chart printed with it,
    #: so the redrawn sheet carries the labels it was measured with.
    label_rule: str = "argyll"
    # When True, this run targets the calibration chart (writes to ``cal/``
    # with stem ``calibration``). When False, writes to the project's current
    # run folder with stem ``chart``. See ``FileManager.cwd_for_chart``.
    cal_target: bool = False

    # ChromIQ layout engine (issue #93): the full per-chart layout recipe from
    # the Manual/editor LayoutOptionsPanel. When set (engine on), the engine
    # builds from this (instrument/paper taken from the fields above) instead of
    # the ChartParams-derived basics. engine_cal_* attach a printer .cal (-K/-I).
    layout_recipe: "object | None" = None
    engine_cal_path: str | None = None
    engine_apply_cal: bool = False
    fd9_patch_mm: float = 8.0
    fd9_patch_h_mm: float | None = None
    fd9_gap_mm: float = 1.0
    #: The FD-9's gap across the feed when it differs from ``fd9_gap_mm``
    #: (the gap along it); None = the same (4.3.22/4.3.23 charts).
    fd9_strip_gap_mm: float | None = None
    #: Guided's FD-9 clip border (4.3.26, review r1 M1): Guided carries no
    #: layout recipe and has no clip-border setting, so it passes the FD-9's
    #: default and the Notes box here (`TabChart._fd9_guided_clip`). None
    #: leaves the FD-9's own default; Manual's recipe is used instead when
    #: there is one.
    fd9_clip_border: "bool | None" = None
    #: Guided's i1iO "Aiming crosses" (a Beta): Guided carries no layout
    #: recipe, so its choice rides here; Manual's recipe holds its own.
    i1io_crosses: bool = True
    #: …and its "Clip border" (off by default): the notes band down the
    #: sheet's left edge (`workflow.i1io.chart.CLIP_KEY`).
    i1io_clip_border: bool = False
    # Guided's i1iO chart layout ("" / "standard" or "compact",
    # `workflow.i1io.chart.LAYOUTS`, a Beta); Manual sets the sizes themselves
    i1io_layout: str = ""
    #: Guided's i1iSis choices (a Beta, `workflow.isis.chart`): the model
    #: width ("standard" or "xl") and the notes band in the header (off by
    #: default). Manual's recipe holds its own.
    isis_model: str = ""
    isis_notes_band: bool = False
    #: Guided's Barbieri "Measuring opening" (a Beta, `workflow.barbieri.
    #: chart`): "" = the 3 mm reflection opening. Manual's recipe holds its
    #: own.
    barbieri_head: str = ""
    fd9_clip_options: "dict | None" = None
    # When True, the .icc/.ti3 from a prior session in the same working folder
    # are renamed to pre_*.icc/pre_*.ti3 instead of being overwritten on the
    # following measure / colprof runs. Set by the guided tab when the user
    # arrived via "Use as pre-conditioning profile" in a result dialog.


def _fd9_run_label(file_mgr, params) -> str:
    """The run an FD-9 sheet's label names: its number, or "calibration"
    for a calibration chart. Empty when there is no project to ask (an
    estimate before any project exists)."""
    if getattr(params, "cal_target", False):
        return "calibration"
    try:
        rid = str(file_mgr.project().current_run().id or "")
    except Exception:      # noqa: BLE001 — no project yet: no run named
        return ""
    # "run2" -> "2"; any other id as it is
    return rid[3:] if rid.startswith("run") and rid[3:].isdigit() else rid


class ChartCreator:
    def __init__(
        self,
        runner: "ArgyllRunner",
        file_mgr: "FileManager",
        settings: "AppSettings",
    ) -> None:
        self._runner = runner
        self._file_mgr = file_mgr
        self._settings = settings
        #: What the last printtarg-only build set inside 0..100 in the run's
        #: copy of its patch set (`workflow.device_range.Change`), 4.3.26.
        self.last_clamped: list = []

        self._pending_on_finish: Callable[[list[Path]], None] | None = None
        #: The ink limit the user chose, when targen was handed a nudged one
        #: (F-10, see workflow/targen_ink_limit.py); put back into the .ti1.
        self._ink_limit_restore: float | None = None
        #: The chart that was set aside for the build now running, and the run
        #: it belongs to. Settled on every way out — see :meth:`_finish`.
        self._chart_stash: "Path | None" = None
        #: Whoever owns the set-aside chart — a ``Run`` or the project's
        #: ``Calibration``. Both answer ``settle_chart_stash``, so `_finish`
        #: needs no branch: one mechanism, two slots.
        self._chart_stash_owner = None
        #: `core.keep_files.KeptFiles` of the last build that did not finish,
        #: when a file of the old chart could not go back; the tab says so.
        self.not_put_back = None
        self._pending_params: ChartParams | None = None
        # State for the slow-chart watchdog escape hatch (see generate /
        # restart_with_fast_sampler / cancel). The on_line callback, work dir
        # and patch count are stashed so a running targen can be killed and
        # re-launched with the fast sampler without re-deriving anything.
        self._pending_on_line: Callable[[str], None] | None = None
        self._pending_work_dir: Path | None = None
        self._pending_patch_count: int = 0
        self._restart_fast = False   # next targen-finish should relaunch with -Q
        self._cancelling = False     # next targen-finish is a deliberate cancel
        # Captured structured errors/warnings from the most-recent run.
        # Tagged with the tool name so the dispatcher knows which dialog to show.
        self._matched_errors: list[tuple[str, str, str]] = []   # (tool, key, friendly)
        #: Every line a tool called an error, in order, whether or not a friendly
        #: pattern matched it — so a build can never fail without a word.
        self._raw_errors: list[tuple[str, str]] = []
        self._matched_warnings: list[tuple[str, str, str]] = []

    def default_text_edge_clip_mm(self) -> float:
        """The default "Text distance from edge -> Clip", in millimetres.

        THE ONE PLACE A PATH WITHOUT A CONTROL OF ITS OWN ASKS. Guided mode and
        a printtarg chart carry no :class:`LayoutRecipe`, so they take the
        DEFAULT of the setting rather than a number typed into the code. Knut,
        2026-09-10: *"the text needs to stay within the default 'Text distance
        from edge' settings in preferences chart layout ... Not a hardwired
        margin."*

        Both paths used to read ``LayoutRecipe().text_edge_clip_mm`` directly,
        which is the dataclass default and nothing else. That is right only for
        as long as nobody can change it: the moment a preference exists, a
        direct read of the dataclass ignores it in silence and the sheets go
        back to disagreeing with the box. Asking here instead means a stored
        preference reaches every such path, and the fallback is still the
        dataclass default, so nothing moves until one is stored.
        """
        from workflow.layout_engine.presets import LayoutRecipe
        fallback = float(LayoutRecipe().text_edge_clip_mm or 0.0)
        try:
            stored = self._settings.get(TEXT_EDGE_CLIP_SETTING_KEY, None)
        except Exception:            # a settings store that cannot be read is
            return fallback          # not a reason to misplace the note
        if stored is None or stored == "":
            return fallback
        try:
            value = float(stored)
        except (TypeError, ValueError):
            return fallback
        return value if value >= 0.0 else fallback

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def generate(
        self,
        params: ChartParams,
        on_line: Callable[[str], None],
        on_finish: Callable[[list[Path]], None],
        *,
        keep_results: bool = False,
    ) -> None:
        """Run targen then printtarg; call on_finish(tiff_paths) on completion.

        ``keep_results`` leaves the run's measurement and profile where they
        are. The tab passes it for Run type = Verification, whose chart is laid
        down at the run root and then filed into ``verifications/``: the run's
        profiling work is not what is being replaced, so it has no business in
        ``old/`` (M-CHART-VERIFY: "no measurement is touched"). B8-860.

        Folder routing:
          * ``cal_target=True``  → writes to ``project.calibration.dir/`` with
            stem ``calibration``.
          * ``cal_target=False`` → writes to ``project.current_run().dir/`` with
            stem ``chart``.

        Cleanup is folder-scoped: a calibration regen resets ``cal/``; a normal
        chart regen resets only the current run's chart artefacts (preserving
        any ``preconditioning.*`` already seeded). Other runs and the cal
        folder are untouched by definition — they live in different folders.
        """
        self._pending_on_finish = on_finish
        self._pending_params = params
        self._pending_on_line = on_line
        self._restart_fast = False
        self._cancelling = False

        proj = self._file_mgr.project()
        if params.cal_target:
            cal = proj.calibration
            # SET THE OLD CHART ASIDE RATHER THAN DELETING IT — for the same
            # reason the run below does, and it is NOT about keeping it. An
            # unmeasured calibration chart is dropped once the new one exists
            # (the owner's ruling, 2026-09-02), but it must not be dropped
            # before that: a build can fail, be stopped, or be killed with the
            # app, and `cal/` would then hold no chart at all. A measured
            # calibration takes the archive branch inside `reset()` and no
            # stash is made.
            self._chart_stash_owner = cal
            done = cal.reset(stash=True)
            self._chart_stash = done.stash
            self._announce_calibration_archive(done.archive, on_line)
            work_dir = cal.ensure_dir()
        else:
            run = proj.current_run()
            self._announce_result_archive(run, on_line, keep_results)
            # SET THE OLD CHART ASIDE RATHER THAN DELETING IT. Nothing here is
            # "regenerated" unless the build finishes, and every way it can fail
            # now puts the chart back — see `_finish`.
            self._chart_stash_owner = run
            self._chart_stash = run.reset_chart_artefacts(
                keep_results=keep_results, stash=True)
            work_dir = run.ensure_dir()
            # External -c preconditioning: copy ICC (and sibling .ti3 if
            # refinement is on) into the current run so the chart and the
            # snapshot live together.
            params.extra_targen_args = self._import_external_preconditioning(
                params.extra_targen_args, run,
            )

        if params.is_manual:
            patch_count = params.patches  # pass value as-is; 0 lets targen decide
        else:
            patch_count = params.patches if params.patches > 0 else self._lookup_patches(params)
        log.info("Chart generation: %d patches, instrument=%s paper=%s disable_lb=%s",
                 patch_count, params.instrument, params.paper, params.disable_left_border)

        self._pending_work_dir = work_dir
        self._pending_patch_count = patch_count
        self._matched_errors = []
        self._raw_errors = []
        self._error_stem = None
        self._matched_warnings = []
        self._start_targen(params, patch_count, on_line, work_dir)

    def _start_targen(
        self,
        params: ChartParams,
        patch_count: int,
        on_line: Callable[[str], None],
        work_dir: Path,
    ) -> None:
        """Launch targen for the given params. Shared by the first run and the
        fast-sampler relaunch so both stream progress and share the finish
        handler."""
        # -v makes targen stream its "Added N/M" progress so the UI can show
        # it's working (and the slow-chart watchdog has something to watch).
        # It's prepended only to the live argv; the stamped command rebuilt in
        # _stamp_tiff_metadata uses _build_targen_args directly, so the TIFF
        # metadata stays clean.
        targen_args = ["-v"] + self._build_targen_args(params, patch_count)
        # F-10 (#182): an ink limit on a cube corner that a fixed patch also
        # sits on aborts targen 3.5.0's OFPS. Only the live argv is nudged; the
        # stamp above, the recorded settings and (after the run) the .ti1 keep
        # the limit the user chose.
        from workflow.targen_ink_limit import corner_safe_argv
        targen_args, self._ink_limit_restore = corner_safe_argv(targen_args)
        log.info("targen args: %s", targen_args)
        # The slow-chart window speaks of pre-conditioning profiles only when
        # this build really passes one (beta 12).
        self._targen_uses_profile = _argv_has_profile(targen_args)

        def _targen_scan(line: str) -> None:
            self._scan_line("targen", line)
            on_line(line)

        self._runner.run(
            "targen",
            targen_args,
            work_dir,
            on_line=_targen_scan,
            on_finish=lambda code: self._targen_done(code, params, on_line, work_dir),
        )

    def targen_uses_profile(self) -> bool:
        """Whether the targen running now was given a pre-conditioning
        profile (-c). False before any targen ran."""
        return bool(getattr(self, "_targen_uses_profile", False))

    def restart_with_fast_sampler(self) -> bool:
        """Kill the running targen and relaunch the same chart with the fast
        (-Q) sampler. Returns False if there's nothing to restart.

        The kill triggers the normal targen-finished path; ``_restart_fast``
        diverts it into the relaunch instead of reporting failure."""
        if (self._pending_params is None or self._pending_work_dir is None
                or not self._runner.is_running):
            return False
        log.info("Slow-chart: restarting targen with fast sampler (-Q)")
        self._restart_fast = True
        self._runner.abort()
        return True

    def _finish(self, tiffs: list) -> None:
        """The ONE way a build ends, whatever ended it.

        Every exit — success, a non-zero exit code, an engine exception, a
        deliberate cancel — used to call `_pending_on_finish` directly, and the
        chart that had been cleared to make room was already gone by then. So a
        build that did not finish left the run with no chart at all, `.ti2`
        included, which is the file a printed sheet is read against. Routing all
        of them through here means the set-aside chart is put back on exactly
        the paths that do not produce a new one.

        An empty result IS the failure signal: `_printtarg_done` reports `[]`
        when printtarg wrote nothing, and the engine and targen paths report
        `[]` on every error and on a cancel.
        """
        # A CANCEL IS NOT A SUCCESS, however many files the phase produced
        # before it was told to stop. The engine cannot be interrupted mid-page,
        # so it returns a complete-looking result even when the person pressed
        # Stop; without this, that result would be taken as a finished build and
        # the chart they were promised back would be dropped instead.
        if self._cancelling:
            self._cancelling = False
            tiffs = []
        owner, stash = self._chart_stash_owner, self._chart_stash
        self._chart_stash_owner = self._chart_stash = None
        self.not_put_back = None
        if owner is not None and stash is not None:
            try:
                self.not_put_back = \
                    owner.settle_chart_stash(stash, built=bool(tiffs))
            except Exception:      # noqa: BLE001 — never lose the callback
                log.warning("Could not settle the chart stash", exc_info=True)
        if self._pending_on_finish:
            self._pending_on_finish(tiffs)

    def cancel(self) -> None:
        """Stop the build as a deliberate user cancel.

        Sets ``_cancelling`` so the finish handler reports an empty result
        (re-enabling the UI) without logging a scary targen error line.

        THE FLAG IS SET WHETHER OR NOT A PROCESS IS RUNNING, and that is the
        whole of this fix. It used to return early when the runner was idle —
        which is exactly what the ChromIQ layout engine is: an in-process call
        on the GUI thread, with no subprocess to kill. So Stop pressed during
        the engine phase did nothing at all, while the log said "the chart that
        was here before is being put back, so nothing is lost" and the chart was
        replaced anyway. Measured on screen.

        Setting the flag makes the promise true without pretending the drawing
        can be interrupted: the engine finishes the page it is on, `_finish`
        sees the cancel, reports an empty result and puts the previous chart
        back — which is what the button's own tooltip says will happen.
        """
        log.info("User stopped the chart build")
        self._cancelling = True
        if self._runner.is_running:
            self._runner.abort()

    def estimate_patches(
        self,
        params: ChartParams,
        progress_cb: Callable[[str], None] | None = None,
    ) -> int:
        """Return max patches for the given params (fast lookup or binary search)."""
        # ChromIQ layout engine: when active it owns the packing, so the auto
        # count is its own capacity × pages (not the printtarg DB / binary search).
        eng = self._engine_total_patches(params)
        if eng is not None:
            if progress_cb:
                from core.i18n import count_phrase, tr
                _pg = count_phrase(params.pages, tr("1 page"), tr("{n} pages"))
                progress_cb(f"ChromIQ layout engine: {eng} patches ({_pg})")
            return eng

        triple = params.triple_density and params.instrument == "CM"
        # The patch_db only covers the headline layout knobs (-a, -m, -L, -P,
        # -h). Anything else that influences capacity (-A spacer scale, -n
        # no-spacers, custom paper dimensions) lives in extra_printtarg_args
        # and would be silently ignored by the fast lookup, so detect it
        # here and route to the binary search instead.
        layout_extras = _extra_printtarg_affects_layout(params.extra_printtarg_args)
        if (not layout_extras
                and (triple or any(abs(params.patch_scale - s) <= 0.01
                                   for s in SUPPORTED_PATCH_SCALES))):
            per_sheet = query_patches(params.instrument, params.paper, params.double_density,
                                      suppress_lb=_effective_suppress_lb(params),
                                      margin_mm=params.margin_mm,
                                      patch_scale=params.patch_scale,
                                      triple_density=triple,
                                      no_strip_limit=params.no_strip_limit)
            if per_sheet is not None:
                n = per_sheet * params.pages
                if progress_cb:
                    progress_cb(
                        f"Lookup: {per_sheet} patches/sheet × {params.pages} = {n}"
                    )
                return n

        # Binary search for unsupported patch_scale / margin_mm, or whenever
        # extra_printtarg_args contains a layout-affecting flag.
        if progress_cb:
            progress_cb("Custom layout detected — running binary search…")
        per_sheet = self._binary_search(params, progress_cb)
        return per_sheet * params.pages

    def _announce_calibration_archive(self, dest, on_line) -> None:
        """Put the archive's folder into the log the user is watching.

        THE RETURN VALUE OF `Calibration.reset()` USED TO BE DISCARDED, so the
        window promised "a folder named with today's date" and the app then
        never named it anywhere — true and unfindable, which fails "the user
        must always be able to answer where are my files". The run branch has
        said so since #130 (`_announce_result_archive` above); the calibration
        branch said nothing, before or after. Found by the adversarial round,
        2026-09-02.

        M-CAL-ARCHIVED-HERE, approved by Basti on 2026-09-02 and rendered from
        the catalogue like every other message. It shipped for one commit as the
        bare folder path, with no sentence, because the sentence was not yet
        approved and a path beside the tool output invents no wording; the
        sentence is here now.

        Only the ARCHIVE is announced. An unmeasured chart is dropped rather
        than kept (the same ruling), so there is no folder to name and this says
        nothing at all — announcing one would be the old fault upside down.
        """
        if dest is None or on_line is None:
            return
        from workflow import measurement_messages as M
        try:
            title, body = M.M_CAL_ARCHIVED_HERE.render(folder=str(dest))
            on_line(title)
            on_line(body)
        except Exception:      # noqa: BLE001 — never fail a build over a log line
            log.debug("could not announce the calibration archive",
                      exc_info=True)

    def _announce_result_archive(self, run, on_line, keep_results: bool) -> None:
        """Say — in the log the user is watching — that a run's finished work is
        being set aside before a new chart replaces it (Knut, #130 2026-07-27:
        "Generate Chart silently moved the .ti3 to old/").

        The move itself is deliberate and long-standing: a new chart no longer
        matches the measurement or the profile made from the old one, so they are
        archived rather than deleted. What was missing is that nobody said so.
        """
        if keep_results or on_line is None:
            return
        from core.i18n import tr
        s = run.stem
        results = [run.dir / f"{s}.ti3", run.dir / f"{s}.icc",
                   run.dir / f"{s}.icm", run.dir / "merged.ti3",
                   run.dir / "merged.icc", run.dir / "merged.icm",
                   run.dir / "calibrated.icc", run.colprof_comparison_icc,
                   *run.greyscale_files]
        if not any(p.exists() for p in results):
            return
        on_line(tr(
            "This run already holds a measurement or a printer profile. A new "
            "chart no longer matches them, so they are moved into the run's "
            "“old” folder before the new chart is written. Nothing is deleted — "
            "you can open that folder and take them back at any time."))

    def load_ti1_and_generate_preview(
        self,
        ti1_path: Path,
        params: ChartParams,
        on_line: Callable[[str], None],
        on_finish: Callable[[list[Path]], None],
        *,
        keep_results: bool = False,
        clamp_device_values: bool = True,
    ) -> None:
        """Run printtarg only on an existing .ti1 file.

        Always targets the current run's chart slot (preview is never a
        calibration target). Copies the input .ti1 into ``chart.ti1``, wipes
        prior chart artefacts in that run, then runs printtarg.

        ``keep_results`` is for redrawing the pages of the chart that is already
        in the run — **Restore Used Chart** — where the measurement and profile
        belong to exactly this chart and must be left alone (Knut, #130).

        ``clamp_device_values`` (4.3.26): the RUN'S COPY of the patch set is
        held inside 0..100 (`workflow.device_range`), so printtarg, the
        engine, the .ti2, the exports and colprof agree on what each patch is;
        the file at *ti1_path* is never changed. Off only for redrawing the
        pages of a chart a run already holds, which must stay the chart its
        measurement was taken with.
        """
        # _printtarg_done writes the <stem>.channels.json sidecar only when
        # _pending_params is set; otherwise the preview can't identify inks
        # in a future session. Mirror the generate() path so this entry point
        # produces the same artifacts.
        self._pending_params = params
        # THE CALLBACKS ARE THIS BUILD'S, AND THEY ARE SET BEFORE ANYTHING RUNS.
        # Since 93ba45ee every ending goes through `_finish`, which calls
        # `_pending_on_finish` and not the `on_finish` handed in here, but only
        # the engine branch below and `generate()` ever stored it. So the
        # printtarg branch finished into NOTHING on a first build of a session
        # (the tab never heard the chart was done: Generate greyed, Stop up, no
        # preview, and under Run type = Verification the chart was never filed
        # into verifications/, so it stayed in the run root as the PROFILING
        # chart), and on a later build it called whatever the PREVIOUS build
        # had left there. Tester A, beta 39, FROM PROFILE GAMUT: B8-860.
        self._pending_on_finish = on_finish
        self._pending_on_line = on_line
        # …and nothing a previous targen build armed may act on this one: a
        # printtarg-only build has no targen to relaunch, and a Stop pressed
        # after the last build ended must not turn this one into a cancel.
        self._pending_work_dir = None
        self._restart_fast = False
        self._cancelling = False
        # Capture the input patch set BEFORE wiping the run: when ti1_path lives
        # inside this very run folder (e.g. a re-layout of the run's own chart),
        # reset_chart_artefacts() would delete it and the copy below would have
        # nothing to read — printtarg then exits 0 having written no TIFFs
        # (the "0 TIFFs" generation failure, #68). Reading the bytes first makes
        # the input survive the reset no matter where it lives.
        ti1_bytes = Path(ti1_path).read_bytes()
        self.last_clamped = []
        if clamp_device_values:
            # VALUES OUTSIDE 0..100, IN THE RUN'S COPY ONLY (4.3.26, jctay).
            # printtarg wraps -23.14 % round to 196 of 255 (104 % to 10)
            # while colprof takes it as it is; the copy is what everything
            # after this reads.
            from workflow.device_range import (UnreadablePatchLine,
                                               clamp_bytes, log_line)
            try:
                ti1_bytes, self.last_clamped = clamp_bytes(ti1_bytes)
            except UnreadablePatchLine as exc:
                # The tab refuses such a file before it gets here; a caller
                # that did not ask is told in the log, and the file goes on
                # unchanged for printtarg's own check to refuse.
                on_line(str(exc))
            if self.last_clamped:
                on_line(log_line(self.last_clamped))
        run = self._file_mgr.project().current_run()
        self._announce_result_archive(run, on_line, keep_results)
        # Set aside, not deleted — see the note at the other call site.
        self._chart_stash_owner = run
        self._chart_stash = run.reset_chart_artefacts(
            keep_results=keep_results, stash=True)
        work_dir = run.ensure_dir()
        stem = run.stem
        dest = run.chart_ti1
        dest.write_bytes(ti1_bytes)

        # ChromIQ layout engine: when enabled, lay the loaded patches out with the
        # engine instead of printtarg — otherwise a loaded preset / built-in chart
        # silently ignored the engine (columns / patch width / notes box did
        # nothing) because this path always ran printtarg (#93). The .ti1 is
        # already in place, so the engine builds from it just like the targen path.
        if self._should_use_engine(params):
            self._matched_errors = []
            self._raw_errors = []
            self._error_stem = None
            self._matched_warnings = []
            self._run_engine(params, work_dir, on_line)
            return

        pt_args = self._build_printtarg_args(params)
        log.debug("printtarg args (from ti1): %s", pt_args)
        self._matched_errors = []
        self._raw_errors = []
        self._error_stem = None
        self._matched_warnings = []

        def _printtarg_scan(line: str) -> None:
            self._scan_line("printtarg", line)
            on_line(line)

        self._runner.run(
            "printtarg",
            pt_args,
            work_dir,
            on_line=_printtarg_scan,
            on_finish=lambda code: self._printtarg_done(code, work_dir,
                                                        self._finish, stem),
        )

    def _import_external_preconditioning(self, extra_args: str, run: "Run") -> str:
        """Copy an external ``-c <icc>`` into the run as ``preconditioning.icc``.

        Triggered when the user picks a profile from outside the project (e.g.
        a profile shipped with a colour-managed printer) as the targen
        ``-c`` argument. Local picks (e.g. ``runs/runN-1/profile.icc``) are
        handled upstream by ``Project.new_run(preconditioning_from=...)``
        and won't reach this code.

        When ``chromiq_refinement`` is enabled and the source profile has a
        sibling ``.ti3``, that measurement file is copied alongside as
        ``preconditioning.ti3`` so ``workflow/ti3_merge.py`` can fold its
        patches in at colprof time.

        Rewrites the ``-c`` arg to point at the local copy so the targen
        command line is self-contained within the run folder.
        """
        if not extra_args:
            return extra_args
        parts = shlex.split(extra_args)
        try:
            idx = parts.index("-c")
        except ValueError:
            return extra_args
        if idx + 1 >= len(parts):
            return extra_args

        src = Path(parts[idx + 1])
        if not src.is_file():
            return extra_args

        # If the picked profile is ALREADY the current run's preconditioning
        # ICC (e.g. seeded by Project.new_run), there's nothing to do.
        try:
            if src.resolve() == run.preconditioning_icc.resolve():
                return extra_args
        except OSError:
            pass

        import shutil
        try:
            shutil.copy2(src, run.preconditioning_icc)
            log.info(
                "Imported external preconditioning profile to %s",
                run.preconditioning_icc.name,
            )
        except OSError as exc:
            log.warning(
                "Could not import preconditioning %s -> %s: %s",
                src, run.preconditioning_icc, exc,
            )
            return extra_args

        # Sibling .ti3 → preconditioning.ti3 (only when refinement is on,
        # otherwise the merge step won't run anyway).
        if bool(self._settings.get("chromiq_refinement", False)):
            ti3_src = src.with_suffix(".ti3")
            if ti3_src.is_file():
                try:
                    shutil.copy2(ti3_src, run.preconditioning_ti3)
                    log.info(
                        "Imported external preconditioning measurements to %s",
                        run.preconditioning_ti3.name,
                    )
                except OSError as exc:
                    log.warning(
                        "Could not import preconditioning ti3 %s -> %s: %s",
                        ti3_src, run.preconditioning_ti3, exc,
                    )

        parts[idx + 1] = str(run.preconditioning_icc)
        return shlex.join(parts)

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _scan_line(self, tool: str, line: str) -> None:
        # Remember ANY line the tool itself calls an error, matched or not.
        # Knut, #130 2026-07-30: printtarg refused his chart with "Input file
        # doesn't contain two or three tables" — a message no pattern here knows,
        # so `primary_failure()` returned None and the window that reports a
        # failed build never appeared. He was left with an empty preview and two
        # lines in the log. An unrecognised error is still an error, and the user
        # is still owed the tool's own words.
        #
        # AN ARGYLL ERROR CAN ARRIVE IN TWO PIECES. Argyll's error() writes
        # "targen: Error - " and the sentence as separate writes to an
        # unbuffered stderr, and the runner emits a read that ends without a
        # newline at once (its prompts need that), so the failure window
        # quoted "targen: Error -" and nothing else (beta-11 targen review).
        # A line that stops right after the marker is held, and the next line
        # from the same tool is joined onto it before anything is matched.
        stem = getattr(self, "_error_stem", None)
        self._error_stem = None
        if stem is not None and stem[0] == tool and line.strip():
            if self._raw_errors and self._raw_errors[-1] == stem:
                self._raw_errors.pop()
            line = f"{stem[1]} {line.strip()}"
        if _ERROR_MARKER_ALONE.search(line):
            self._error_stem = (tool, line.strip())
        low = line.lower()
        if ("error" in low or "failed" in low) and line.strip():
            self._raw_errors.append((tool, line.strip()))
        if tool == "targen":
            for pattern, key, fmt in _TARGEN_ERROR_PATTERNS:
                m = pattern.search(line)
                if m:
                    self._matched_errors.append((tool, key, fmt.format(*m.groups())))
            for pattern, key, fmt in _TARGEN_WARNING_PATTERNS:
                m = pattern.search(line)
                if m:
                    self._matched_warnings.append((tool, key, fmt.format(*m.groups())))
        elif tool == "printtarg":
            m = _PRINTTARG_CAL_MISMATCH.search(line)
            if m:
                from workflow.layout_engine.calibration import (
                    calibration_mismatch_message)
                self._matched_errors.append(
                    (tool, "cal_colorspace_mismatch",
                     calibration_mismatch_message(m.group(1), m.group(2))))
            for pattern, key, fmt in _PRINTTARG_ERROR_PATTERNS:
                m = pattern.search(line)
                if m:
                    self._matched_errors.append((tool, key, fmt.format(*m.groups())))

    def primary_failure(self) -> tuple[str, str, str] | None:
        """Return (tool, key, friendly_message) of the first structured error,
        or None if no known pattern matched."""
        return self._matched_errors[0] if self._matched_errors else None

    def unmatched_failure(self) -> tuple[str, str] | None:
        """``(tool, the tool's own line)`` for a failure no pattern recognised.

        The fallback that makes a silent failure impossible: when nothing here
        knows the message, the user still gets the tool's own words rather than
        an empty preview and a log entry (#130, Knut 2026-07-30)."""
        if self._matched_errors or not self._raw_errors:
            return None
        return self._raw_errors[0]

    def captured_warnings(self) -> list[tuple[str, str, str]]:
        return list(self._matched_warnings)

    def _targen_done(
        self,
        exit_code: int,
        params: ChartParams,
        on_line: Callable[[str], None],
        work_dir: Path,
    ) -> None:
        # Watchdog escape hatch: the previous targen was killed so we could
        # relaunch the identical chart with the fast (-Q) sampler.
        if self._restart_fast:
            self._restart_fast = False
            params.fast_sampler = True
            self._start_targen(params, self._pending_patch_count, on_line, work_dir)
            return
        # Deliberate user cancel: report an empty result without the error line.
        if self._cancelling:
            self._cancelling = False
            log.info("targen cancelled by user (exit code %d)", exit_code)
            self._finish([])
            return
        if exit_code != 0:
            log.error("targen failed with code %d", exit_code)
            on_line(f"[ERROR] targen exited with code {exit_code}")
            self._finish([])
            return
        restore = self._ink_limit_restore
        if restore is not None:
            from workflow.targen_ink_limit import restore_recorded_ink_limit
            stem = self._file_mgr.chart_stem(cal_target=params.cal_target)
            restore_recorded_ink_limit(work_dir / f"{stem}.ti1", restore)
            self._ink_limit_restore = None

        # ChromIQ layout engine (issue #93): when enabled (and the chart isn't
        # using a printtarg-only clip-content feature), build the chart in-process
        # instead of running printtarg. targen has already produced the .ti1.
        if self._should_use_engine(params):
            self._run_engine(params, work_dir, on_line)
            return

        pt_args = self._build_printtarg_args(params)
        log.info("printtarg args: %s", pt_args)

        def _printtarg_scan(line: str) -> None:
            self._scan_line("printtarg", line)
            on_line(line)

        stem = self._file_mgr.chart_stem(cal_target=params.cal_target)
        # A CALIBRATION CHART'S RAMPS GO ON STRIPS OF THEIR OWN HERE TOO
        # (#182, Knut 5965186237). Only printtarg knows its strip length, and
        # it writes it into the .ti2 (STEPS_IN_PASS), so the first run is
        # asked and, when the .ti1 is targen's pure ramp set laid out in
        # order (-r), the .ti1 is rearranged and printtarg run once more on
        # it. printtarg's pass length comes from the paper and the instrument,
        # never from the patch count, so the second run uses the same one.
        second = {"done": False}

        def _after_printtarg(code: int) -> None:
            if (not second["done"] and code == 0 and not self._cancelling
                    and params.cal_target and _printtarg_keeps_order(params)):
                added = self._arrange_ramps_for_printtarg(work_dir, stem)
                if added:
                    second["done"] = True
                    # The first run's pages go: the second may make fewer,
                    # and a stale `_02.tif` would be shown and printed.
                    from core.file_manager import stem_files
                    for f in set(stem_files(work_dir, stem, "*.tif", "*.TIF",
                                            "*.tiff")):
                        try:
                            f.unlink()
                        except OSError:
                            pass
                    on_line(_ramp_whites_log_line(added, "[printtarg]"))
                    self._runner.run(
                        "printtarg", pt_args, work_dir,
                        on_line=_printtarg_scan,
                        on_finish=_after_printtarg)
                    return
            self._printtarg_done(code, work_dir, self._finish, stem)

        self._runner.run(
            "printtarg",
            pt_args,
            work_dir,
            on_line=_printtarg_scan,
            on_finish=_after_printtarg,
        )

    @staticmethod
    def _arrange_ramps_for_printtarg(work_dir: Path, stem: str) -> int:
        """Rearrange ``<stem>.ti1`` for the strip length printtarg just wrote
        into ``<stem>.ti2``; the number of paper whites added, 0 when nothing
        changed (not a pure ramp set, or no strip length to read)."""
        from workflow.layout_engine import calibration_ramps
        try:
            ti2 = (work_dir / f"{stem}.ti2").read_text(encoding="latin-1")
            m = re.search(r'^STEPS_IN_PASS\s+"?(\d+)"?', ti2, re.M)
            if not m:
                return 0
            ti1 = work_dir / f"{stem}.ti1"
            before = ChartCreator._count_patches_in_ti1(ti1) or 0
            after = calibration_ramps.arrange_ti1(ti1, int(m.group(1)))
            return max(0, (after or before) - before)
        except (OSError, ValueError) as exc:
            log.warning("calibration ramps not arranged for printtarg: %s",
                        exc)
            return 0

    # ------------------------------------------------------------------
    # ChromIQ layout engine path (issue #93)
    # ------------------------------------------------------------------
    def _should_use_engine(self, params: "ChartParams") -> bool:
        if params.instrument not in ENGINE_INSTRUMENTS:
            return False
        # ENGINE-ONLY (CR30, #159): the engine is not a preference here, it is
        # the only thing that can lay this chart out. Decided ahead of every
        # test below - including the Manual "use the ChromIQ layout engine"
        # setting and the two legacy printtarg clip flags - because each of
        # those can otherwise route a chart to printtarg, which cannot lay out
        # a CR30 at all. Forcing the engine (rather than filing the CR30 under
        # EXTERNAL_INSTRUMENTS, the other precedent) keeps it visible in the
        # Guided instrument list: EXTERNAL_INSTRUMENTS is for devices whose
        # layout an external tool recomputes, where Guided has nothing to
        # optimise, and it HIDES its members from that combo
        # (tab_chart.py:3406-3408). A CR30 chart is ours to lay out, and Guided
        # is exactly where a first-time user picks the device.
        if params.instrument in ENGINE_ONLY_INSTRUMENTS:
            return True
        # Guided mode always uses the engine: it reproduces printtarg's Guided
        # geometry for every instrument/paper/option (verified 161/161, #93).
        #
        # THIS TEST COMES FIRST, and the two legacy printtarg clip flags below
        # can never overrule it — Sebastian, #170: *"guided ... at least should
        # never use printtarg"*. Guided has no control for either flag: it reads
        # them from global settings only the MANUAL tab writes, so ticking
        # "Print info in left clip area" once in Manual and pressing "Save as
        # defaults" routed every future Guided chart through printtarg,
        # invisibly — while the Guided screen still said "ChromIQ layout engine"
        # and predicted the engine's patch count. Shipped that way since
        # be85d7e5 (2026-06-30), whose own message promised the opposite.
        if not params.is_manual:
            return True
        # Clip-border *content* (ChromIQ clip style / left-clip info) is a later
        # engine phase — fall back to the printtarg path for those MANUAL charts.
        #
        # NOT WHEN THE PARAMS CARRY AN ENGINE RECIPE. `_collect_manual` attaches
        # a `layout_recipe` only when the engine is on, so a recipe IS the user's
        # explicit ask, and one of these two legacy printtarg flags left standing
        # must not silently overrule it. `_on_manual_engine_toggled` clears them
        # when the toggle MOVES — but "Presets → Default" re-checks
        # "Print info in left clip area" from `chart_left_clip_info` with the
        # engine already on, so the toggle never moves and nothing clears it.
        # Picking a built-in engine preset from there then built a printtarg
        # chart under the preset's name: 6 strips instead of 7, no clip band, no
        # helper markers, none of the preset's margins (#167 follow-up).
        if (params.chromiq_clip_style or params.left_clip_info) \
                and params.layout_recipe is None:
            return False
        return bool(self._settings.get("use_chromiq_layout_engine", False))

    def _engine_build_kwargs(self, params: "ChartParams") -> dict:
        if params.instrument == "FD9":
            return self._engine_kwargs(params)
        spacer_mode = ("none" if params.no_spacers
                       else "bw" if params.bw_spacers else "colored")
        kw: dict = dict(
            instrument=params.instrument,
            paper=params.paper,
            dpi=int(params.tiff_dpi or 300),
            randomize=not params.no_randomise,
            spacer_on=not params.no_spacers,
            spacer_mode=spacer_mode,
            bit16=bool(params.tiff_16bit),
            pscale=float(params.patch_scale or 1.0),
            sscale=float(params.spacer_scale or 1.0),
            border=float(params.margin_mm),
            nolimit=bool(params.no_strip_limit),
            # WILL ANYTHING BE STAMPED DOWN THE RIGHT EDGE? The layout has to
            # know, because it leaves the strip clear (§R9,
            # `raster._clear_the_side_stamp`). Exactly the test `stamp_lines`
            # makes: notes, or the settings line, or both. Guided has no stamp
            # control and sets `stamp_commands` False since beta 15 (k42), so
            # a Guided chart stamps only notes it is given.
            side_stamp=bool(params.stamp_commands
                            or (params.chart_notes or "").strip()),
            # Empty for a new chart (the engine stamps today); set only when a
            # stored chart is being rebuilt and must keep its original date.
            chart_date=str(params.chart_date or ""),
        )
        # Guided/basic path: bracket each strip with a leading + trailing spacer
        # for the strip-reader instruments (i1Pro / i1Pro 3+ / ColorMunki), so the
        # instrument always starts and ends a strip on a spacer (#93).
        if params.instrument in ("i1", "p3", "CM"):
            kw["edge_spacers"] = True
        if params.instrument in ("i1", "p3"):
            # NOT `_effective_suppress_lb`: that folds in the printtarg-era
            # ChromIQ clip style, which forces -L so the post-render stamper can
            # shift the patches and paint its own strip. The engine draws the
            # clip band natively (`clip_content_mode` below) and the stamper is
            # now inert on an engine chart, so honouring that flag here would
            # leave the band suppressed and nothing drawn in its place (#170).
            suppress = bool(params.disable_left_border)
            kw["nolpcbord"] = suppress
            # Guided/basic path (no layout recipe): when the i1/p3 clip border is
            # kept, fill it with the ChromIQ notes record instead of leaving it
            # blank (Manual already defaults to this via the recipe) (#93).
            kw["clip_content_mode"] = "off" if suppress else "notes"
            if params.instrument == "p3" and params.auto_strip_mm:
                kw["auto_strip"] = float(params.auto_strip_mm)
        elif params.instrument == "CM":
            density = 3 if params.triple_density else (
                2 if params.double_density else 1)
            kw["density"] = density
            if density == 3:
                # patch_scale carries printtarg's -ii1 triple-density -a value
                # (1.3 = the default). The engine's extra-high-density native
                # size (pscale 1.0) reproduces printtarg's -a1.3, so a -a maps to
                # engine scale = -a / 1.3. Guided's 1.3 → 1.0 (unchanged 10.4 mm);
                # a preset's -a1.08 → 0.83 (8.6 mm, matching printtarg exactly).
                kw["pscale"] = float(params.patch_scale or CM_TRIPLE_PRINTTARG_SCALE) \
                    / CM_TRIPLE_PRINTTARG_SCALE
            elif density == 2:
                # printtarg's ColorMunki double density (-h) inseparably couples
                # the 13.7 mm rows with a half-patch row stagger; reproduce it so
                # Guided matches printtarg. (The decoupled cm_stagger toggle stays
                # a Manual-only extra.) (#93)
                kw["cm_stagger"] = True
        elif params.instrument == "SS":
            kw["hflag"] = bool(params.double_density)   # hexagon patches
            if not params.is_manual:
                # GUIDED KEEPS EVERY LETTER OFF THE PATCHES, the Q's tail
                # included (4.3.96, `LayoutRecipe.letters_clear_patches`)
                kw["letters_clear_patches"] = True
        elif params.instrument == "CR30":
            # A CR30 grid takes no density levels, no stagger, no clip border
            # and no edge spacers (there is no strip to bracket - see the tuple
            # above, which the CR30 is deliberately not in). Its patch size is
            # fixed by the geometry branch and must NOT float, so pin
            # patch-first here as well as in presets.default_recipe: this
            # basics path (Guided, and Manual without a recipe) never passes
            # layout_mode, and if the engine default ever flips to area_first
            # the ruled 10 mm patch would silently become "whatever fills the
            # page" (#159).
            kw["layout_mode"] = "patch_first"
            # Hexagons, from the same checkbox the SpectroScan uses (Basti,
            # 2026-08-28). Guided relabels it "Hexagon patches" for both.
            kw["hflag"] = bool(params.double_density)
            # GUIDED HAS NO SPACERS AT ALL for a CR30 (Basti's ruling). Manual
            # keeps its own control - `no_spacers` above is the Manual "-n"
            # checkbox, and a Manual chart with a layout recipe never reaches
            # this branch at all (see _engine_kwargs). Forced only for Guided so
            # a Manual user who deliberately turns spacers on still gets them.
            if not params.is_manual:
                kw["spacer_on"] = False
                kw["spacer_mode"] = "none"
                # GUIDED TURNS THE HONEYCOMB, so every Guided user gets the
                # straight strips without having to know the option exists.
                # Measured on the rendered sheets: side-to-side wander within a
                # strip goes from 6.01 mm to 0.00 mm at identical patch size and
                # ink, and a strip shortens from 26 patches to 22.
                #
                # THIS LINE IS GUIDED'S SINGLE WRITER for the flag. Manual keeps
                # its own tick in Expert Options and never reaches this branch
                # with a recipe; a Manual chart WITHOUT one is left alone by the
                # `not params.is_manual` guard above, so nothing a Manual user
                # chose is overwritten here.
                #
                # An existing project rebuilds from its own stored recipe, where
                # an absent key still reads False, so reprinting a lost sheet
                # reproduces the sheet that was printed.
                kw["hex_flat_top"] = bool(kw.get("hflag"))
                # GUIDED KEEPS EVERY LETTER OFF THE PATCHES, the Q's tail
                # included (Basti, 2026-12-06): the patch area starts below the
                # letters' real ink, which can cost a row. A Manual chart, a
                # preset and a stored chart without the key are laid out as
                # before (`LayoutRecipe.letters_clear_patches`).
                kw["letters_clear_patches"] = True
        elif params.instrument == "IO2":
            # Guided's "Aiming crosses" for the i1iO (a Beta), only when off,
            # and its "Clip border" only when on (with the Notes box, as
            # Guided's i1Pro clip band), so every other chart's kwargs are
            # the ones they were.
            from workflow.i1io.chart import (LIMITS_KEY, LIMITS_NOW,
                                             layout_kwargs)
            kw[LIMITS_KEY] = LIMITS_NOW
            kw.update(layout_kwargs(getattr(params, "i1io_layout", "")))
            if not getattr(params, "i1io_crosses", True):
                kw["i1io_crosses"] = False
            if getattr(params, "i1io_clip_border", False):
                kw["i1io_clip_border"] = True
                kw["clip_content_mode"] = "notes"
        elif params.instrument == "XRISIS":
            # Guided's i1iSis choices (a Beta): the XL models' width and the
            # notes band, only when chosen, so the kwargs are i1Profiler's
            # own default chart otherwise. No spacers ever: the i1iSis reads
            # patches side by side without gaps.
            kw["spacer_on"], kw["spacer_mode"] = False, "none"
            kw["layout_mode"] = "patch_first"
            # no strip letters in Guided, as i1Profiler prints none
            kw["draw_indicators"] = False
            if str(getattr(params, "isis_model", "") or "") == "xl":
                kw["isis_model"] = "xl"
            # A SHORT GUIDED SHEET STILL HOLDS THE 171 mm CHART. On 5 x 7 in
            # (177.8 mm) the usual 5 mm page margins leave 167.8 mm and
            # every Guided chart was refused; the top and bottom margins
            # shrink to what the paper leaves (3.4 mm there), the sides
            # keep 5 mm. Only Guided: Manual's margins are the person's.
            from workflow.isis.chart import guided_margins
            m = guided_margins(params.paper,
                               str(getattr(params, "isis_model", "") or ""))
            if m is not None:
                kw["margins"] = m
            if getattr(params, "isis_notes_band", False):
                kw["isis_notes_band"] = True
                kw["clip_content_mode"] = "notes"
        elif params.instrument == "B100XY":
            # Guided's Barbieri chart (a Beta): the opening's own patch size,
            # no spacers or gaps, no labels, and the default margins (15 mm
            # left, the patch area inside the datasheet reading area).
            from workflow.barbieri.chart import guided_kwargs
            kw.update(guided_kwargs(params.paper,
                                    getattr(params, "barbieri_head", "")))
        return kw

    def _engine_total_patches(self, params: "ChartParams") -> int | None:
        """Patches the engine fits across all pages (capacity × pages), or None.

        Used to drive the targen ``-f`` count in Guided and Manual-auto so the
        chart fills the page(s) under the engine's own packing.
        """
        from workflow.fd9.support import fd9_enabled
        if params.instrument == "FD9" and fd9_enabled():
            from workflow.fd9.chart import capacity
            kw = self._engine_kwargs(params)
            _cap = capacity(params.paper, kw["patch_w"], kw["patch_h"],
                            kw.get("fd9_gap", kw.get("inter_patch", 1.0)), kw["dpi"],
                            strip_gap_mm=kw.get("strip_gap"))
            if kw.get("edge_frame") or kw.get("centre_cross"):
                # the frame for camera photos and the centre cross (a Beta):
                # their patches take their places on every sheet, so the
                # count of the person's own patches is the capacity without
                _cap -= self._fd9_frame_per_sheet(params, kw)
            return _cap * max(1, int(params.pages))
        if not self._should_use_engine(params):
            return None
        try:
            from workflow.layout_engine import geometry, instruments, papers
            kw = self._engine_kwargs(params)
            geom = instruments.geom_from_build_kwargs(kw)
            w_mm, h_mm = papers.piece_mm_of(kw)
            _per = geometry.patches_per_sheet(geom, w_mm, h_mm)
            per_sheet = papers.patches_on_a_sheet(_per, kw)
            if (kw.get("edge_frame") in ("measured", "greys")
                    or kw.get("centre_cross") is True):
                # the frame for camera photos and the centre cross (a Beta):
                # their patches take their places on every full page, so
                # Auto counts the person's own patches as the room without
                from workflow.layout_engine import edge_frame as _ef
                _pages = max(1, per_sheet // _per) if _per else 1
                per_sheet -= _pages * _ef.frame_per_full_page(
                    geometry.compute(geom, w_mm, h_mm, _per),
                    kw.get("edge_frame") in ("measured", "greys"),
                    kw.get("centre_cross") is True)
            return max(0, per_sheet) * max(1, int(params.pages))
        except Exception as exc:  # noqa: BLE001
            log.warning("engine patch estimate failed: %s", exc)
            # For an ENGINE-ONLY instrument there is no printtarg to fall back
            # to, so swallowing this can only produce a wrong number or bury the
            # real reason under printtarg's refusal. Let it out: the Create
            # Chart tab already catches it and shows it to the user (#159).
            if params.instrument in ENGINE_ONLY_INSTRUMENTS:
                raise
            return None

    @staticmethod
    def _fd9_frame_per_sheet(params, kw) -> int:
        """Measured edge patches on one full FD-9 sheet (the camera-frame
        Beta); 0 without them."""
        from workflow.layout_engine import edge_frame as _ef
        ring = _ef.is_measured(kw.get("edge_frame"))
        cross = kw.get("centre_cross") is True
        if not ring and not cross:
            return 0
        from workflow.fd9.chart import grid_shape
        cols, rows = grid_shape(
            params.paper, kw["patch_w"], kw["patch_h"],
            kw.get("fd9_gap", kw.get("inter_patch", 1.0)), kw["dpi"],
            strip_gap_mm=kw.get("strip_gap"))
        return len(_ef.places(cols, rows, ring, cross))

    def _engine_kwargs(self, params: "ChartParams") -> dict:
        """build_chart kwargs: the full layout recipe when set, else the basics.

        With a recipe (Manual/editor LayoutOptionsPanel) every layout option
        takes effect; instrument/paper come from the ChartParams, and a printer
        calibration (-K/-I) is attached when chosen.

        A CALIBRATION CHART IS PRINTED IN ORDER, on both branches.
        calibration_run_type §4.2 has the calibration knobs switch printtarg's
        ``-r`` (no randomising) on, but with a layout recipe the engine takes
        ``randomize`` from the recipe, not from ``-r``, so the ramps came out
        scattered over the sheet (patch 77 at D8, 78 at C2, 79 at B8; #182
        diagnosis 2026-10-03), and the help card's "a plain ramp of one ink
        channel at a time" was false.
        """
        if params.instrument == "FD9":
            recipe = params.layout_recipe
            recipe_kw = recipe.build_kwargs() if recipe is not None else {}
            return dict(
                instrument="FD9", paper=params.paper,
                patch_w=float(getattr(recipe, "patch_w_mm", 0) or getattr(params, "fd9_patch_mm", 8.0)),
                patch_h=float(getattr(recipe, "patch_h_mm", 0) or getattr(params, "fd9_patch_h_mm", None) or getattr(recipe, "patch_w_mm", 0) or params.fd9_patch_mm),
                **(({"fd9_gap": params.fd9_gap_mm}
                    if getattr(params, "fd9_strip_gap_mm", None) is None else
                    {"inter_patch": params.fd9_gap_mm,
                     "strip_gap": params.fd9_strip_gap_mm})
                   if recipe is None else
                   {k: recipe_kw[k] for k in ("fd9_gap", "inter_patch", "strip_gap") if k in recipe_kw}),
                dpi=int(recipe_kw.get("dpi", params.tiff_dpi) or 300),
                bit16=bool(recipe_kw.get("bit16", params.tiff_16bit)),
                randomize=(bool(recipe_kw.get("randomize", not params.no_randomise))
                           and not params.cal_target),
                seed=recipe_kw.get("seed"),
                cal_path=params.engine_cal_path or None,
                apply_cal=bool(params.engine_apply_cal),
                export_pdf=bool(recipe_kw.get("export_pdf", False)),
                # Honoured, like for every engine chart (Output > Compression).
                compression=str(recipe_kw.get("compression", "lzw") or "lzw"),
                # What the sheet's label and its clip border name (4.3.25,
                # F5/F12): the project, the run, and the clip border On/Off
                # with its text. None leaves the FD-9's own default.
                project=str(getattr(params, "target_name", "") or ""),
                rundescription=str(getattr(params, "run_description", "") or ""),
                fd9_run=_fd9_run_label(getattr(self, "_file_mgr", None), params),
                fd9_clip_border=(getattr(recipe, "fd9_clip_border", None)
                                 if recipe is not None else
                                 getattr(params, "fd9_clip_border", None)),
                **(dict(getattr(params, "fd9_clip_options", None) or {})
                   if recipe is None else {}),
                **({k: recipe_kw[k] for k in (
                    "clip_content_mode", "clip_text", "clip_text_font",
                    "clip_text_size_mm", "clip_image_path",
                    "clip_image_rotation", "clip_image_scale",
                    "clip_image_offset_x", "clip_image_offset_y")
                    if k in recipe_kw}),
                # the frame for camera photos (a Beta): only when chosen, so
                # every other FD-9 chart is built with the kwargs it always was
                **({"edge_frame": recipe_kw["edge_frame"]}
                   if "edge_frame" in recipe_kw else {}),
                **({"centre_cross": True}
                   if recipe_kw.get("centre_cross") is True else {}),
                # the mark of the black and white mode (a Beta)
                **({"bw_mode": True}
                   if recipe_kw.get("bw_mode") is True else {}))
        _in_order = bool(getattr(params, "cal_target", False))
        if params.layout_recipe is not None and hasattr(params.layout_recipe, "build_kwargs"):
            kw = params.layout_recipe.build_kwargs()
            kw["instrument"] = params.instrument
            kw["paper"] = params.paper
            # THE SAME QUESTION THE GUIDED BRANCH ANSWERS, AND IT IS NOT ON THE
            # RECIPE. The right-edge stamp is the "Stamp settings down the
            # right edge" tick plus the run's chart notes, neither of which is
            # a layout option; the recipe's own `stamp_command` is the BOTTOM
            # summary line and a different control. Without this the layout
            # would reserve the strip for a Manual chart that stamps nothing.
            kw["side_stamp"] = bool(params.stamp_commands
                                    or (params.chart_notes or "").strip())
            kw["project"] = params.target_name   # {project} → profile name
            # {rundescription} → the run's own description, or the
            # calibration's when this is a calibration chart (Knut, R2: it must
            # NOT be empty there — a calibration chart is a printed sheet like
            # any other and deserves a label). Empty renders as nothing, the
            # way {seed} does on a chart with no seed.
            kw["rundescription"] = params.run_description
            # Empty unless a stored chart is being rebuilt, in which case it is
            # the date that chart was made — the record strip must not claim
            # the sheet was produced on the day it was restored (Knut, #130).
            kw["chart_date"] = str(params.chart_date or "")
            if params.engine_cal_path:
                kw["cal_path"] = params.engine_cal_path
                kw["apply_cal"] = bool(params.engine_apply_cal)
            # The per-edge margin boxes are ALWAYS the law (Knut, new model): the
            # engine never silently raises them to meet instrument-margin minimums.
            # "Use instrument margins" only pre-fills the boxes once in the UI;
            # going below an instrument minimum is allowed and merely flagged as a
            # violation in the Measured-from-Preview panel. So no build-time clamp
            # (the clamp that once did it, `_apply_margin_thresholds` and
            # `layout_engine.margins_fit`, had no caller and was removed in
            # 4.3.19, review r1 N8).
            if _in_order:
                kw["randomize"] = False
            if params.instrument == "XRISIS":
                kw["isis_trailer_lines"] = self._isis_trailer_lines(params)
            self._add_i1io_notes(kw, params)
            self._add_i1io_i1profiler_grid(kw, params)
            return kw
        # Guided mode has no editable margin boxes and no "Use instrument
        # margins" toggle, so the jig-safety threshold clamp is intentionally
        # NOT applied here. Clamping pinned the patch count regardless of the
        # clip-border / strip-cap toggles (the thresholds dominated), which the
        # user asked to revert: Guided behaves like before the #93 threshold
        # feature. Mirrors the Guided capacity estimate in
        # tab_chart._engine_geom so count and chart agree.
        kw = self._engine_build_kwargs(params)
        if _in_order:
            kw["randomize"] = False
        if params.instrument == "XRISIS":
            kw["isis_trailer_lines"] = self._isis_trailer_lines(params)
        self._add_i1io_notes(kw, params)
        self._add_i1io_i1profiler_grid(kw, params)
        return kw

    @staticmethod
    def _add_i1io_i1profiler_grid(kw: dict, params: "ChartParams") -> None:
        """An i1iO chart is laid out on i1Profiler's i1iO 2 grid when
        Preferences > Beta asks for i1Profiler's chart and the chart can be
        (`workflow.i1io.i1profiler_grid`). A NEW chart asks the switch; a
        stored chart drawn again (it keeps its date) is drawn as it was made,
        from its own record, whatever the switch says now."""
        if params.instrument != "IO2":
            return
        from workflow.i1io.i1profiler_grid import ask_for_new_chart
        # (a calibration chart asks too: the build keeps ChromIQ's own
        # layout for it and says why)
        ask_for_new_chart(
            kw, instrument="IO2",
            redraw=bool(str(getattr(params, "chart_date", "") or "")))

    @staticmethod
    def _add_i1io_notes(kw: dict, params: "ChartParams") -> None:
        """An i1iO chart (a Beta) prints the run's chart notes as the last
        part of its name line, on every piece (its right edge holds the
        crosses, so nothing is stamped there). As typed: `build_chart` fills
        their placeholders in, page by page."""
        if params.instrument == "IO2" and (params.chart_notes or "").strip():
            kw["i1io_notes"] = params.chart_notes.strip()

    def _isis_trailer_lines(self, params: "ChartParams") -> list:
        """An i1iSis chart's notes and settings line (a Beta): nothing is
        stamped down the right edge of an i1iSis sheet, where it would sit
        outside the dashed outline, so the run's chart notes and the
        "Stamp settings" line are printed in the chart's trailer instead
        (`workflow.isis.chart`), one line each, the same lines the right
        edge carries on every other chart (`stamp_lines`)."""
        try:
            return self.stamp_lines(params,
                                    int(self._pending_patch_count or 0))
        except Exception:  # noqa: BLE001 - notes, never a failed build
            log.debug("i1iSis trailer lines unavailable", exc_info=True)
            return []

    def _run_engine(
        self,
        params: "ChartParams",
        work_dir: Path,
        on_line: Callable[[str], None],
    ) -> None:
        from workflow.layout_engine import chart as le_chart

        stem = self._file_mgr.chart_stem(cal_target=params.cal_target)
        ti1 = work_dir / f"{stem}.ti1"
        from core.i18n import tr
        on_line(tr("[ChromIQ layout engine] building chart from the "
                   "targen .ti1…"))
        engine_kwargs = self._engine_kwargs(params)
        from workflow import target_info as _ti
        if params.instrument != "FD9" and not _ti.is_empty(
                getattr(params, "target_info", None)):
            # only when filled: an empty one builds as before 4.3.94
            engine_kwargs["target_info"] = _ti.clean(params.target_info)
        try:
            # No .cht at build time: a scan-recognition template is only useful
            # paired with a *measured* .cie, so both are produced together after
            # measurement (workflow.scanin_target, #97) — an aim-value .cht here
            # would just be an orphaned half-target (its aim .cie was dropped in
            # beta.59). The engine keeps the capability (emit_cht) for that flow.
            # SAY IT BEFORE IT HAPPENS, in the log the person is watching.
            # `build_chart` is a synchronous call on the GUI thread: the window
            # stops responding for its duration, so a Stop clicked during it is
            # not merely late — the click is never delivered to the handler at
            # all, and the button sits there looking pressable. Measured on
            # screen. Until the engine runs off the GUI thread this is the
            # honest thing to do, and it is better than a button that appears
            # to be ignored.
            # `tr` BY NAME: as `_t` the extractor never saw this key, so the
            # line stayed English in every language until 4.3.19.
            from core.i18n import tr
            on_line(tr("[ChromIQ layout engine] Drawing the pages. This part "
                       "runs in one go and cannot be stopped, so the window "
                       "will not respond until it is finished."))
            # EACH INK'S RAMP ON ITS OWN STRIP, for a calibration chart only
            # (#182, Knut 5965186237). The engine knows the strip length, so it
            # rearranges targen's ramps itself; a .ti1 that is not targen's
            # pure ramp set is laid out as it is.
            result = le_chart.build_chart(
                ti1, work_dir / stem,
                label_rule=str(getattr(params, "label_rule", "argyll")
                               or "argyll"),
                ramps_per_strip=bool(getattr(params, "cal_target", False)),
                # an i1iO chart is a landscape chart (the i1iO redesign);
                # every other instrument ignores it
                i1io_landscape=True,
                **engine_kwargs)
        except Exception as exc:  # noqa: BLE001 — surface any engine failure
            log.exception("ChromIQ layout engine failed")
            on_line(tr("[ERROR] ChromIQ layout engine: {error}").format(
                error=exc))
            # A calibration for other inks is the user's to fix, so it gets
            # the window a recognised printtarg error gets, in their words
            # rather than the engine's (#182 5956560815: the log line alone
            # said "calibration has 4 channels, target has 3").
            from workflow.layout_engine.calibration import CalibrationMismatch
            if isinstance(exc, CalibrationMismatch):
                self._matched_errors.append(
                    ("engine", "cal_colorspace_mismatch", exc.friendly()))
            elif getattr(exc, "fd9_page", None) is not None:
                # The FD-9 would not find a page (4.3.25, F4): its own words.
                # Which of the two ChromIQ prints is in the way (review M3).
                from workflow import measurement_messages as M
                msg = {"label": M.M_FD9_CHART_UNDETECTABLE_LABEL,
                       "both": M.M_FD9_CHART_UNDETECTABLE_BOTH,
                       "each": M.M_FD9_CHART_UNDETECTABLE_EACH}.get(
                    getattr(exc, "cause", None), M.M_FD9_CHART_UNDETECTABLE)
                self._matched_errors.append(
                    ("engine", "fd9_undetectable",
                     msg.render(page=exc.fd9_page, pages=exc.fd9_pages,
                                reason=str(exc))[1]))
            else:
                # ANY OTHER REFUSAL REACHES A WINDOW TOO (review of #214, Q4):
                # it used to end here with one log line and an empty preview.
                from workflow import measurement_messages as M
                # A chart that already exists being drawn again (restored or
                # stored: it keeps its own date) gets the words for that.
                redraw = bool(str(getattr(params, "chart_date", "") or ""))
                msg = (M.M_CHART_ENGINE_REDRAW_FAILED if redraw
                       else M.M_CHART_ENGINE_FAILED)
                reason = str(exc)
                # A page with no room for the chart (4.3.57: the margins have
                # no cap any more): the engine's refusal in plain words, the
                # engine's own sentence stays in the log line above.
                if getattr(exc, "plain", None):
                    reason = str(exc.plain)
                from workflow.i1io.support import i1io_enabled, is_i1io_code
                if is_i1io_code(params.instrument):
                    # An i1iO chart drawn again with i1iO support off, or a
                    # sheet the table cannot take: said in words, never as
                    # "unknown instrument 'IO2'".
                    if not i1io_enabled():
                        reason = tr(
                            "This chart was made for the X-Rite i1iO table, "
                            "and i1iO support is switched off in Preferences "
                            "→ Beta. Turn it on and restart ChromIQ to draw "
                            "this chart again.")
                    elif type(exc).__name__ == "I1ioSheetRefused":
                        reason = tr(
                            "The i1iO table cannot read this layout: {why}"
                        ).format(why=reason)
                from workflow.isis.support import isis_enabled, is_isis_code
                if is_isis_code(params.instrument):
                    # An i1iSis chart drawn again with the Beta off, or a
                    # layout no i1iSis can read (M-ISIS-SHEET-CHECK).
                    if not isis_enabled():
                        reason = tr(M._ISIS_SUPPORT_OFF_TEXT)
                    elif type(exc).__name__ == "IsisSheetRefused" and \
                            getattr(exc, "kind", "") in ("record", "pixels"):
                        # the chart's own record, or a size typed in pixels:
                        # its own words (M-ISIS-PIECES-REFUSED), no advice
                        # about the layout
                        reason = str(exc)
                    elif type(exc).__name__ == "IsisSheetRefused":
                        reason = M.isis_sheet_check_text(
                            str(exc), getattr(params, "layout_recipe", None))
                from workflow.barbieri.support import (barbieri_enabled,
                                                       is_barbieri_code)
                if is_barbieri_code(params.instrument) and not barbieri_enabled():
                    # A Barbieri chart drawn again with its Beta off: said in
                    # words, never as "unknown instrument 'B100XY'".
                    reason = tr(M._BARBIERI_SUPPORT_OFF_TEXT)
                self._matched_errors.append(
                    ("engine", "engine_redraw_failed" if redraw
                     else "engine_failed",
                     msg.render(reason=reason)[1]))
            self._finish([])
            return

        on_line(_engine_summary_log_line(
            result.layout.total_patches, result.layout.steps_in_pass,
            result.layout.passes, result.layout.pages, result.seed,
            bool(getattr(result, "randomize", True))))
        # The frame for camera photos (a Beta): what it is on this chart, and
        # what the build had to say about it; nothing on any other chart
        for _ef_line in _edge_frame_log_lines(
                result, str(engine_kwargs.get("edge_frame") or "")):
            on_line(_ef_line)
        # i1Profiler's grid (Preferences > Beta): why this i1iO chart looks
        # as it does (review of 4.3.116, item 9); nothing on any other chart
        for _gl in _i1p_grid_log_lines(result):
            on_line(_gl)
        # An i1iO chart built with a risky option (Job D: allowed, and
        # said, as other instruments' charts are)
        from workflow.isis.support import is_isis_code as _is_isis
        from workflow.barbieri.support import is_barbieri_code as _is_barb
        if _is_barb(params.instrument):
            # A Barbieri chart (a Beta): its warnings as they are, then the
            # grid numbers, the aim patch and the reading time for the log
            # (the app log carries the Beta's chart data)
            for why in list(getattr(result, "warnings", None) or []):
                on_line(tr("[WARNING] {why}").format(why=why))
            try:
                from workflow.barbieri.support import read_side_file
                from workflow.barbieri.chart import summary_lines
                for _bl in summary_lines(
                        read_side_file(result.ti2_path) or {}):
                    on_line(_bl)
            except Exception:  # noqa: BLE001 - a line, never a failure
                log.debug("Barbieri summary lines unavailable", exc_info=True)
        elif not _is_isis(params.instrument):
            for why in getattr(result, "notes", ()) or ():
                on_line("[INFO] " + why)
            for why in getattr(result, "warnings", ()) or ():
                on_line(tr("[WARNING] The i1iO table may not read this layout "
                           "well: {why}").format(why=why))
        if _is_isis(params.instrument):
            # M-ISIS-KEEP-OUT, said as it is
            for why in list(getattr(result, "warnings", None) or []):
                on_line(tr("[WARNING] {why}").format(why=why))
            # Feed as printed, or cut along the outline (M-ISIS-CUT)
            try:
                from workflow.isis.support import read_side_file
                from workflow.isis.chart import cut_instruction_of
                _side = read_side_file(result.ti2_path) or {}
                if isinstance(_side.get("sheet"), dict):
                    # the pieces, said as plain numbers (the (i) explains)
                    from workflow.isis import pieces as _ip
                    _got = _ip.from_token(_side["sheet"].get("token"))
                    if _got is not None:
                        on_line(_ip.summary_line(_got[1],
                                                 int(_side.get("pages") or 1)))
                on_line(cut_instruction_of(_side))
            except Exception:  # noqa: BLE001 - a line, never a failure
                log.debug("i1iSis cut line unavailable", exc_info=True)
        # Explain a total that grew past the designed count: a partial last
        # strip is topped up with paper-white patches so the instrument reads
        # whole strips (printtarg behaviour, mirrored by the engine). Knut
        # missed this on the ENGINE build path (#124 follow-up) — the note was
        # only on the editor-save and applied-chart copy paths before.
        _ramp_line = _ramp_whites_log_line(
            int(getattr(result, "ramp_whites_added", 0) or 0))
        if _ramp_line:
            on_line(_ramp_line)
        # R7 (4.3.39): which patches changed places, and what was left.
        for _nb_line in _neighbour_log_lines(
                list(getattr(result, "neighbour_moves", None) or []),
                int(getattr(result, "neighbour_pairs_left", 0) or 0),
                bool(getattr(result, "randomize", True)),
                int(getattr(result, "neighbour_patches_moved", 0) or 0)):
            on_line(_nb_line)
        pad_line = _engine_padding_log_line(result.layout.total_patches,
                                            getattr(result.layout, "padding", 0))
        if pad_line:
            on_line(pad_line)
        _contrast_line = _low_contrast_log_line(
            list(getattr(result, "low_contrast_labels", None) or []),
            bool(getattr(result, "randomize", True)))
        if _contrast_line:
            on_line(_contrast_line)

        tiffs = sorted(result.tiff_paths or [])
        if tiffs and self._pending_params is not None:
            self._write_channel_sidecar(work_dir, stem, self._pending_params,
                                        engine="chromiq")
            self._embed_layout_geometry(work_dir, stem, result, params)
            # Not on an FD-9, i1iO or i1iSis sheet: their corners and edges
            # hold the marks the instrument or the person aims at.
            if params.instrument not in ("FD9", "IO2", "XRISIS"):
                # what the chart notes' placeholders are filled from (4.3.44)
                self._notes_build = {
                    "seed": result.seed,
                    "randomize": bool(getattr(result, "randomize", True)),
                    "date": str(getattr(result, "chart_date", "") or ""),
                    "pages": int(result.layout.pages),
                    "patches": int(result.layout.total_patches),
                    # `{patchsize}` (4.3.45): as laid out
                    "patch_size_mm": getattr(result, "patch_size_mm", None)}
                try:
                    self._stamp_tiff_metadata(tiffs, self._pending_params)
                finally:
                    self._notes_build = None
            self._compose_i1io_sheets(result, params, on_line)

        self._finish(tiffs)

    def _compose_i1io_sheets(self, result, params: "ChartParams",
                             on_line=None) -> None:
        """The printed sheets of an i1iO chart whose pages are pieces, from
        the pages just written. Derived files: what goes wrong here is logged
        and built (or said) when the chart is printed, never a failed chart."""
        from workflow.isis.support import is_isis_code
        if is_isis_code(params.instrument):
            # an i1iSis chart (a Beta): in pieces, the same composer with that
            # Beta's record (`workflow.isis.sheets`); else no sheets of an
            # earlier build of this name are left
            try:
                from workflow.isis import sheets as _isis_sheets
                if getattr(result, "isis_pieces", "") and \
                        params.compose_sheets:
                    from core.i18n import tr
                    from workflow import measurement_messages as _mm
                    if on_line is not None:
                        on_line(tr(_mm._I1IO_PIECES_BUILDING))
                    _isis_sheets.ensure(result.ti2_path)
                else:
                    _isis_sheets.forget_of(result.ti2_path)
            except Exception:  # noqa: BLE001 - derived files, built at Print
                log.warning("i1iSis: the printed sheets were not built",
                            exc_info=True)
            return
        try:
            from workflow.i1io.support import i1io_enabled
            if not i1io_enabled():
                return
            from workflow.i1io import sheets
            if getattr(result, "i1io_pieces", "") and params.compose_sheets:
                from core.i18n import tr
                from workflow import measurement_messages as _mm
                if on_line is not None:
                    on_line(tr(_mm._I1IO_PIECES_BUILDING))
                sheets.ensure(result.ti2_path)
            else:
                sheets.forget_of(result.ti2_path)
        except Exception:  # noqa: BLE001 - derived files, built again at Print
            log.warning("i1iO: the printed sheets were not built",
                        exc_info=True)

    def _embed_layout_geometry(self, work_dir: Path, stem: str, result,
                               params: "ChartParams") -> None:
        """Fold the engine's strip/patch geometry + recipe into channels.json.

        The Measure-tab highlighter reads this for exact, guess-free strip
        recognition; the recipe enables the Create Chart ⇄ editor round-trip.
        """
        import json
        sidecar = work_dir / f"{stem}.channels.json"
        strips = work_dir / f"{stem}.strips.json"
        try:
            doc = json.loads(read_text(sidecar)) if sidecar.exists() else {}
            layout = json.loads(read_text(strips)) if strips.exists() else {}
            layout["engine"] = "chromiq"      # explicit marker: a ChromIQ-engine chart
            layout["engine_version"] = 1
            layout["seed"] = result.seed
            layout["color_rep"] = result.color_rep
            # The date printed on the sheet's record strip. Saved so Restore
            # Used Chart can redraw the SAME date rather than the day it ran —
            # without it a restored chart claims to have been made today
            # (Knut, #130 2026-08-01).
            if getattr(result, "chart_date", ""):
                layout["date"] = result.chart_date
            # Persist the FULL recipe so loading / preset-creation / built-in
            # presets can reconstruct the exact engine layout (round-trip).
            if params.layout_recipe is not None and hasattr(params.layout_recipe, "to_dict"):
                # PINNED. The recipe stored with a chart is the record of the
                # sheet that came off the printer, so its label style is that
                # sheet's, not "whatever Preferences says next week" (Knut,
                # 4.1.5-beta.6: *"every saved chart should have the same label
                # settings in the Create Chart Manual tab (expert options) in
                # order for a chart to be rendered correctly"*). The values are
                # already resolved — `TabChart._current_layout_recipe` has
                # applied Preferences to a recipe that carried no style of its
                # own — so this changes what a REBUILD does, never this build.
                from dataclasses import replace as _replace
                from workflow.layout_engine.presets import stored_recipe
                layout["recipe"] = stored_recipe(_replace(
                    params.layout_recipe, label_style_explicit=True), result)
            else:
                # Store a real recipe (not raw build kwargs) so reloading doesn't
                # lose fields like clip_border (which kwargs spell as nolpcbord)
                # and the editor reproduces the exact layout (#93).
                from dataclasses import replace as _replace
                from workflow.layout_engine.presets import (
                    LayoutRecipe, guided_margin_fields, stored_recipe)
                _gkw = self._engine_build_kwargs(params)
                _grec = LayoutRecipe.from_build_kwargs(_gkw)
                if _grec.instrument == "IO2":
                    # the size Guided really used, recorded as such, so
                    # Manual opens on it (review 5, item 6)
                    from workflow.i1io.chart import with_guided_size
                    _grec = with_guided_size(_grec, _gkw)
                if _grec.instrument == "XRISIS":
                    # what Guided's i1iSis chart really used (a Beta)
                    from workflow.isis.chart import with_guided_values
                    _grec = with_guided_values(_grec)
                # The margins the engine really laid the sheet out to, not the
                # 6 mm `from_build_kwargs` fills in (item 60): a rebuild from
                # the recipe is then the same sheet.
                _grec = _replace(_grec, **guided_margin_fields(
                    stored_recipe(_grec, result)))
                layout["recipe"] = stored_recipe(_grec, result)
                # NOBODY CHOSE A GUIDED CHART'S MARGINS.
                #
                # Guided has no margin boxes: the engine is handed the
                # instrument's base margin (`INSTRUMENT_DEFAULT_MARGIN`), and
                # the margins the sheet ends up WITH are an output of the whole
                # layout: i1Pro/A4 realises 10.0 / 10.0 / 41.58 / 24.57.
                #
                # The field that does the damage is `use_instrument_margins:
                # false` beside them. On disk it is indistinguishable from a
                # MANUAL user who looked at the instrument guideline and declined
                # it. `_chart_own_margins` read it the second way and judged the
                # sheet against the recipe's 6 mm instead of the jig's minimums,
                # so the warning that a chart will not fit the instrument stopped
                # appearing: 112 of 384 Guided combinations sit below their
                # instrument's minimum and reported "Margins: OK" in green — an
                # i1Pro/LetterR sheet with a 27.2 mm top margin against a 38 mm
                # requirement said nothing at all. Before #170 those charts went
                # through printtarg, recorded no recipe, and were judged against
                # the jig; that is the behaviour this restores.
                #
                # Record the PROVENANCE and let the reader decide.
                # (`use_instrument_margins` true would change the geometry
                # itself. The realised margins written as the recipe's broke
                # the rebuild in 2026-08; the base margin does not: every
                # Guided combination of instrument and paper rebuilds pixel
                # for pixel, `tests/test_a_guided_recipe_rebuilds_its_sheet.py`.)
                layout["margins_chosen_by_user"] = False
            doc["layout"] = layout
            sidecar.write_text(json.dumps(doc), encoding="utf-8")
            if strips.exists():
                strips.unlink()   # geometry now lives in channels.json
        except Exception as exc:  # noqa: BLE001
            log.warning("Could not embed layout geometry: %s", exc)

    def _printtarg_done(
        self,
        exit_code: int,
        work_dir: Path,
        on_finish: Callable[[list[Path]], None] | None,
        stem: str = "chart",
    ) -> None:
        if exit_code != 0:
            # A DELIBERATE STOP IS NOT A FAILURE, and printtarg is the phase
            # that writes the pages, so it is the likeliest one to be stopped.
            # `_cancelling` was only ever checked in `_targen_done`, so a person
            # who pressed Stop here was shown "Chart Generation Failed
            # (printtarg)" for something they had just asked for.
            if self._cancelling:
                self._cancelling = False
                log.info("printtarg cancelled by user (exit code %d)", exit_code)
                if on_finish:
                    on_finish([])
                return
            log.error("printtarg failed with code %d", exit_code)
            if on_finish:
                on_finish([])
            return

        # Set-comprehension dedupes Windows' case-insensitive glob matches
        # (chart.tif matches both *.tif and *.TIF), which otherwise made the
        # preview display "Page 1/2" for a single-file chart (forum #148124).
        from core.file_manager import stem_files
        tiffs = sorted({
            *stem_files(work_dir, stem, "*.tif", "*.TIF", "*.tiff"),
        })
        log.info("printtarg produced %d TIFF(s) in %s", len(tiffs), work_dir)
        if not tiffs:
            log.warning("No TIFFs found; searched %s for %s*.tif "
                        "(printtarg exited 0 but wrote nothing — usually a "
                        "missing/empty input %s.ti1)", work_dir, stem, stem)

        if tiffs and self._pending_params is not None:
            # Triple-density: printtarg saw -ii1 so it wrote TARGET_INSTRUMENT
            # "GretagMacbeth i1 Pro" into the .ti2 — rewrite it so chartread
            # opens the ColorMunki the user actually owns.
            if self._pending_params.triple_density:
                self._patch_ti2_instrument(work_dir, stem)
            self._write_channel_sidecar(work_dir, stem, self._pending_params)
            self._capture_scanner_cht(work_dir, stem, self._pending_params)
            # `{patchsize}` in the chart notes (4.3.45): read back from the
            # .cht just captured; only the notes' placeholders read it
            self._notes_build = None
            if self.notes_have_placeholders(self._pending_params):
                self._notes_build = {
                    "patch_size_mm": self._printtarg_patch_size_mm(
                        work_dir, stem, self._pending_params)}
            try:
                self._stamp_tiff_metadata(tiffs, self._pending_params)
            finally:
                self._notes_build = None

        if on_finish:
            on_finish(tiffs)

    def _patch_ti2_instrument(self, work_dir: Path, stem: str) -> None:
        """Rewrite TARGET_INSTRUMENT from i1 Pro to ColorMunki for triple density."""
        ti2 = work_dir / f"{stem}.ti2"
        if not ti2.is_file():
            log.warning("ti2 not found for triple-density patch: %s", ti2)
            return
        try:
            text = ti2.read_text(encoding="utf-8", errors="ignore")
            new = text.replace(
                'TARGET_INSTRUMENT "GretagMacbeth i1 Pro"',
                'TARGET_INSTRUMENT "X-Rite ColorMunki"',
            )
            if new != text:
                ti2.write_text(new, encoding="utf-8")
                log.info("Patched %s: i1 Pro → ColorMunki (triple density)", ti2.name)
            else:
                log.warning("ti2 had no i1 Pro line to patch: %s", ti2)
        except OSError as exc:
            log.error("Could not patch ti2 %s: %s", ti2, exc)

    @staticmethod
    def notes_have_placeholders(params: "ChartParams") -> bool:
        """True when the run's chart notes hold a `{...}` to fill in."""
        return "{" in str(getattr(params, "chart_notes", "") or "")

    def notes_context(self, params: "ChartParams", page: int, pages: int,
                      patch_count: int = 0) -> dict:
        """The placeholder values for page *page* (1-based) of *pages*: the
        Sheet text's own (`chart.text_placeholder_context`), from the build
        just made. An engine chart gives its seed, order, date and patch
        count (:attr:`_notes_build`); a printtarg chart has no seed of ours,
        so its `{seed}` is dropped as on a chart in fixed order."""
        from workflow.layout_engine.chart import text_placeholder_context
        built = dict(getattr(self, "_notes_build", None) or {})
        rec = getattr(params, "layout_recipe", None)
        dpi = int(built.get("dpi") or getattr(rec, "dpi", 0)
                  or params.tiff_dpi or 300)
        ctx = text_placeholder_context(
            project=str(params.target_name or ""),
            rundescription=str(getattr(params, "run_description", "") or ""),
            instrument=str(params.instrument or ""),
            paper=str(params.paper or ""), dpi=dpi,
            patches=int(built.get("patches") or patch_count or 0),
            pages=int(built.get("pages") or pages or 1),
            seed=int(built.get("seed") or 0),
            chart_date=str(built.get("date") or params.chart_date or ""),
            randomize=bool(built.get("randomize", False)),
            # `{patchsize}` (4.3.45): the engine's laid-out patch, or a
            # printtarg chart's read back from its .cht; None = unknown
            patch_size_mm=built.get("patch_size_mm"),
            # not on an FD-9 chart, whose own builder does not fill them
            # either (T7.21)
            target_info=(None if params.instrument == "FD9"
                         else getattr(params, "target_info", None)))
        ctx["page"] = f"page {page}/{int(built.get('pages') or pages or 1)}"
        return ctx

    #: printtarg instruments whose `-s` .cht boxes were measured against the
    #: printed patch (4.3.45: i1Pro, i1Pro 3, ColorMunki with and without
    #: double density, SpectroScan without hexagons, ArgyllCMS 3.5.0).
    _PRINTTARG_SIZE_KNOWN = ("i1", "p3", "CM", "SS")

    def _printtarg_patch_size_mm(self, work_dir: Path, stem: str,
                                 params: "ChartParams"
                                 ) -> "tuple[float, float] | None":
        """The patch of a printtarg chart, ``(across the strip, along it)`` in
        mm, for `{patchsize}`; None when it cannot be known.

        Read from printtarg's own `-s` .cht that `_capture_printtarg_cht`
        stores in channels.json (its boxes are millimetres in the page's own
        frame, strips running down the page, as the engine's). Measured on
        the printed TIFFs (4.3.45, 10 cases, the probe in the work folder of
        that day): every box is the printed patch, except that the FIRST
        strip of each `-s` page is drawn half a patch wider for scanners
        (printtarg.c `sxwi = pwid/2`), which the chart that is printed,
        made without `-s`, does not have. So the narrower width is the
        patch, and the wider one must be exactly 1.5 times it or nothing is
        claimed. Unknown: no capture (a chart that is not RGB, a capture
        refused), only one strip on every page (nothing to tell the widths
        apart),
        hexagons (the box is not the hexagon), any instrument not measured."""
        import json
        try:
            if params.instrument not in self._PRINTTARG_SIZE_KNOWN:
                return None
            if params.instrument == "SS" and params.double_density:
                return None                       # hexagons
            sidecar = work_dir / f"{stem}.channels.json"
            if not sidecar.is_file():
                return None
            layout = (json.loads(read_text(sidecar)) or {}).get("layout") or {}
            if layout.get("engine") != "printtarg":
                return None
            widths: set[float] = set()
            heights: set[float] = set()
            several = False
            for text in layout.get("cht_pages") or []:
                xs: set[float] = set()
                for line in str(text).splitlines():
                    f = line.split()
                    if len(f) == 11 and f[0] in ("X", "Y"):
                        widths.add(round(float(f[5]), 3))
                        heights.add(round(float(f[6]), 3))
                        xs.add(round(float(f[7]), 3))
                several = several or len(xs) >= 2
            if not several:
                return None                       # only one strip a page
            if len(heights) != 1 or len(widths) != 2:
                return None
            narrow, wide = sorted(widths)
            if narrow <= 0 or abs(wide - 1.5 * narrow) > 0.01:
                return None
            return (narrow, next(iter(heights)))
        except Exception:      # noqa: BLE001 - unknown, never a failure
            log.debug("printtarg patch size unavailable", exc_info=True)
            return None

    def stamp_lines(self, params: "ChartParams",
                    patch_count: int = 0,
                    ctx: "dict | None" = None) -> list[str]:
        """Every line that goes down the right edge of the sheet, in order.

        *ctx* (4.3.44): the placeholder values of the page being stamped
        (:meth:`notes_context`). Given, the run's chart notes are printed
        with their placeholders filled in, by the Sheet text's own rule
        (`raster.resolve_placeholders`, `{seed}` dropped on a chart in fixed
        order) and `{logo}` left for the stamper to draw. Only the PRINTED
        line changes: the notes are stored, recorded and reported exactly as
        typed (`docs/design/per_run_description.md`, awaiting confirmation).
        Without *ctx* the notes are the line as typed, as they always were.

        **PUBLIC BECAUSE THE PANEL HAS TO ASK THE SAME QUESTION.** Create
        Chart's "Measured from Preview" warns when the note is too long for the
        sheet, and it measured the notes box alone while the stamper printed
        this whole list joined together. Knut, 2026-09-13:

            "If 'Stamp settings down the right edge' is ON and a chart notes
             text is added, where the two together become too long for the page
             height and set limits, then the ending is replaced by '...' but
             there is no warning at all"

        Measured on his own testHex chart: a 177-character note with the stamp
        on makes a 285-character line, 37 characters of which are cut, and what
        is lost is `"t engine    |    ChromIQ 4.3.0-beta.7"` -- the ChromIQ
        version, which is one of the two things the stamp exists to record. The
        panel said nothing, because 177 characters do fit on their own.

        A second copy of this list in the panel would have drifted the way the
        margin inspector's copy did, so there is one list and two callers.
        """
        from core.version import APP_VERSION
        lines: list[str] = []
        # STRIPPED, LIKE THE LAYOUT NAME BELOW. A notes box holding only spaces
        # is not a note: it used to be appended and then dropped again by the
        # stamper's own filter, which is a safety net doing the design's job.
        # Knut, 2026-09-13: *"make sure that the empty space between two bars
        # is not due to a missing parameter, or a setting that is empty."*
        # Nothing should hand the joiner a field with nothing in it.
        if (params.chart_notes or "").strip():
            from workflow.layout_engine.raster import notes_line
            # (without *ctx* printed where no logo is drawn, an i1iSis chart's
            # trailer: a `{logo}` is left out cleanly, never the word)
            note = notes_line(params.chart_notes, ctx)
            if note:
                lines.append(note)
        if params.stamp_commands:
            # Display-only shortening of long target names / -c profile paths /
            # -K calibration paths. The argv actually handed to ArgyllRunner
            # stays full-length; this only rewrites the string that gets
            # rendered onto the TIFF. " ".join (not shlex.join) so the "(…)"
            # marker doesn't trigger shell quoting in the rendered line.
            # STRIPPED, so a name that is only whitespace is no name. Knut,
            # 2026-09-13, on the doubled bar: *"Also make sure that the empty
            # space between two bars is not due to a missing parameter, or a
            # setting that is empty etc."* It was not, every `_JOIN` site drops
            # empty pieces, but a blank-but-present name did stamp the bare
            # label "Chart layout" with nothing after it. A field with no value
            # is not a field: targen names the chart instead, as it does when
            # there is no name at all.
            if (params.chart_layout_name or "").strip():
                # Built from an existing patch set — targen wasn't run, so name
                # the chart layout instead of stamping a misleading targen line.
                # NO TRAILING BAR OF ITS OWN. `tiff_metadata._JOIN` already
                # puts "    |    " between every line, so the extra one here
                # stamped "... w10.0mm |    |    ChromIQ layout engine" on
                # every chart built from an armed patch set. Found while
                # measuring Knut's beta 9 batch, raised with him rather than
                # changed unasked, and approved: *"Yes, make sure only one
                # 'bar' is used to separate the layout-name and other
                # text-fields coming after."* (2026-09-13)
                lines.append(f"Chart layout {params.chart_layout_name.strip()}")
            else:
                lines.append("targen " + " ".join(
                    _shorten_argv_for_stamp(
                        self._build_targen_args(params, patch_count))))
            if self._should_use_engine(params):
                # The ChromIQ layout engine replaces printtarg, so stamping a
                # printtarg command would be a lie — name the engine instead.
                lines.append("ChromIQ layout engine")
            else:
                lines.append("printtarg " + " ".join(
                    _shorten_argv_for_stamp(self._build_printtarg_args(params))))
            lines.append(f"ChromIQ {APP_VERSION}")
        return lines

    def _engine_page_patch_boxes_mm(self, tiffs: "list[Path]",
                                    params: "ChartParams") -> "dict | None":
        """``{str(tiff): (top_mm, bottom_mm, right_mm)}``: where each page's
        patch area begins and ends, and where its patch block ENDS on the
        right, from the engine's strip map beside the pages (its patch
        rectangles, else its strip rectangles). None when there is no map to
        read.

        THE MAP IS IN ``channels.json`` BY THE TIME THE STAMP RUNS.
        `_embed_layout_geometry` folds ``<stem>.strips.json`` into the
        sidecar's "layout" and deletes it, before `_stamp_tiff_metadata` is
        called; a ``.strips.json`` is read only where it still exists (a
        build that stamps without embedding). Found on screen: reading only
        the ``.strips.json`` centred nothing in the real app.

        A PAGE IS ITS PLACE IN THE LIST, NOT ITS FILE NAME (review 2,
        2026-11-16). The engine writes page *i* of the map to
        ``result.tiff_paths[i]`` and the caller hands them over in that
        order; reading a ``_N`` at the end of the stem took a one-page chart
        of a project named "Baryta_2" for page 2, found no rectangles and
        quietly fell back. A list shorter than the map's pages is not
        trusted at all.

        THE RIGHT EDGE IS THE MAP'S, NEVER THE RASTER'S (review 2, 4.3.41
        and older): a page whose last strip ends in pure-white fill-up
        patches looks like paper to `_detect_writable_band`, and the line
        was stamped over 17 measured patches of a Red River A4 sheet."""
        import json
        if not tiffs:
            return None
        try:
            stem = self._file_mgr.chart_stem(
                cal_target=bool(getattr(params, "cal_target", False)))
            folder = Path(tiffs[0]).parent
            doc = None
            for name, key in ((f"{stem}.channels.json", "layout"),
                              (f"{stem}.strips.json", None)):
                path = folder / name
                if not path.exists():
                    cands = sorted(folder.glob("*" + name[len(stem):]))
                    if len(cands) != 1:
                        continue
                    path = cands[0]
                got = json.loads(read_text(path))
                got = got.get(key) if key else got
                if isinstance(got, dict) and (got.get("patches")
                                              or got.get("strips")):
                    doc = got
                    break
            if doc is None:
                return None
            dpi = float(doc.get("dpi") or 0)
            if dpi <= 0:
                return None
            patches = list(doc.get("patches") or [])
            rects = patches + list(doc.get("strips") or [])
            if not rects:
                return None
            n_map = max(int(r.get("page", 0)) for r in rects) + 1
            if len(tiffs) < n_map:
                return None
            boxes: dict = {}
            for page, t in enumerate(tiffs):
                mine = [r for r in (patches or rects)
                        if int(r.get("page", 0)) == page]
                if not mine:
                    continue
                top = min(float(r["y"]) for r in mine)
                bottom = max(float(r["y"]) + float(r["h"]) for r in mine)
                right = max(float(r["x"]) + float(r["w"]) for r in mine)
                # written as before (``v * 25.4 / dpi``, not ``v * k``): the
                # line is centred on these to the pixel, and the other order
                # of the same arithmetic moved it by one on 20 sheets
                boxes[str(t)] = (top * 25.4 / dpi, bottom * 25.4 / dpi,
                                 right * 25.4 / dpi)
            return boxes or None
        except Exception as exc:  # noqa: BLE001 — never block the stamp
            log.debug("patch area for the note unavailable: %s", exc)
            return None

    def _engine_patch_spans_mm(self, tiffs: "list[Path]",
                               params: "ChartParams") -> "dict | None":
        """``{str(tiff): (top_mm, bottom_mm)}`` of each page's patch area
        (see `_engine_page_patch_boxes_mm`), or None."""
        boxes = self._engine_page_patch_boxes_mm(tiffs, params)
        return ({t: (b[0], b[1]) for t, b in boxes.items()}
                if boxes else None)

    def _stamp_tiff_metadata(self, tiffs: list[Path], params: "ChartParams") -> None:
        """Stamp the actual targen/printtarg commands (and optional notes) into each TIFF."""
        try:
            from core.version import APP_VERSION
            from workflow.tiff_metadata import (
                ALLOWED_LEFT_CLIP_PAPERS,
                shift_patches_for_chromiq_clip,
                stamp_chart_metadata,
                stamp_left_clip_info,
            )
        except Exception as exc:
            log.warning("Could not import metadata stamper: %s", exc)
            return

        patch_count = self._count_patches_in_ti1(
            tiffs[0].parent / f"{self._file_mgr.chart_stem(cal_target=params.cal_target)}.ti1"
        ) or params.patches or 0

        # IS THIS AN ENGINE CHART? Everything below is printtarg-era
        # post-processing: it was written for printtarg's blank 26 mm clip
        # strip. The engine draws its own clip-border content there
        # (`clip_content_mode`), so stamping over it destroys the band.
        #
        # ASK ABOUT THE ENGINE, NOT ABOUT A RECIPE. The earlier guard here was
        # `params.layout_recipe is None`, which a GUIDED chart also satisfies —
        # it carries no recipe — so once Guided became engine-only (#170) that
        # guard protected nothing. Measured on one Guided sheet before this
        # changed: 5,942,676 px rewritten, 5,529,055 inked px destroyed, and
        # `strips.json` 7.1 mm out against the raster.
        engine_chart = self._should_use_engine(params)
        chromiq_clip = _chromiq_clip_active(params) and not engine_chart

        # Build the command/notes lines once. They go to the right margin in
        # normal mode, or into a clip-border column under ChromIQ-style.
        cmd_lines = self.stamp_lines(params, patch_count)

        if not chromiq_clip:
            # Normal mode: commands/notes go to the right margin.
            if cmd_lines:
                # THE USER'S OWN "TEXT DISTANCE FROM EDGE" TRAVELS WITH IT. The
                # stamper had no way of knowing the setting existed, so the note
                # sat 0.5 mm from the paper edge whatever the box said.
                #
                # AND A PRINTTARG CHART GETS THE SETTING'S DEFAULT, NOT A
                # CONSTANT. Knut, 2026-09-10: *"there shall not be any
                # hard-coded values in the code"*. This branch used to leave
                # 0.0 here so that the stamper fell back to its own 4 px floor,
                # which is a number typed into the stamper and 0.5 mm at 200
                # dpi. A path with no control of its own takes the DEFAULT OF
                # THE SETTING, which is what Guided below already does. One
                # number, in one place, and it is the one the box shows a user
                # who has one. `default_text_edge_clip_mm` IS that one place:
                # constructing a recipe here to read its default would be right
                # only until a preference existed, and would then ignore it.
                _edge = self.default_text_edge_clip_mm()
                _rec = getattr(params, "layout_recipe", None)
                if _rec is not None:
                    try:
                        # THE CLIP/NOTES SETTING, NOT THE BOTTOM SHEET TEXT'S.
                        # `text_edge_mm` is the distance for the sheet text
                        # along the BOTTOM; the run's notes live in the side
                        # margin, which is what `text_edge_clip_mm` is for.
                        #
                        # …AND A TYPED 0 IS 4.0, WHICH THIS READ AS 0.0. The
                        # engine takes the boxes through
                        # `LayoutRecipe.build_kwargs()`, where an empty box
                        # becomes `TEXT_EDGE_DEFAULT_MM`; the panel promises it
                        # in black ("A distance of 0.0 mm is not used. ChromIQ
                        # prints at 4.0 mm instead, so no text is set hard
                        # against the paper edge"). Reading the field raw made
                        # the note the one piece of text on the sheet that DID
                        # go hard against the edge: measured on screen, with
                        # all three boxes typed to 0, its ink ran from 1.40 mm
                        # of the top and 1.14 mm of the bottom while nothing
                        # else on the page moved. `effective_text_edge_clip_mm`
                        # is that substitution asked for rather than repeated.
                        _edge = float(_rec.effective_text_edge_clip_mm)
                    except (AttributeError, TypeError, ValueError):
                        # A recipe-shaped object that is not a `LayoutRecipe`
                        # has no property to ask, so fall back to the setting's
                        # default rather than to a raw field that may be 0.
                        _edge = self.default_text_edge_clip_mm()
                    # …AND THE RULER HELPER MARKERS PUSH IT FURTHER IN (#182).
                    # The note is text against a side page edge like any other,
                    # so it takes whichever of the two goes furthest in; without
                    # this it is stamped straight through the side dashes.
                    from workflow import text_edge_fit as _tef_edge
                    _edge = _tef_edge.side_text_edge_mm(
                        _edge,
                        helper_markers=bool(getattr(_rec, "helper_markers", False)),
                        marker_edge_mm=float(
                            getattr(_rec, "helper_marker_edge_mm", 0.0) or 0.0),
                        marker_len_mm=float(
                            getattr(_rec, "helper_marker_len_mm", 0.0) or 0.0),
                        marker_sides=bool(
                            getattr(_rec, "helper_markers_sides", True)))
                elif self._should_use_engine(params):
                    # GUIDED CARRIES NO RECIPE, AND THAT IS WHY THE FIX MISSED
                    # THE MODE IT WAS REPORTED IN. `_collect_manual` attaches
                    # `layout_recipe` (ui/tabs/tab_chart.py:19991);
                    # `_collect_guided` never has. So every Guided chart read
                    # zero here and the note went back to sitting half a
                    # millimetre from the paper edge, which is exactly the
                    # hexagon sheet Knut reported: measured 3.89 mm against a
                    # 4.00 mm setting while Manual passed 7.5 mm correctly.
                    #
                    # Guided has no control for this, so it gets the DEFAULT of
                    # the setting, which is what Knut asked for: "the text needs
                    # to stay within the default 'Text distance from edge'
                    # settings ... for all sides, for Guided mode. Not a
                    # hardwired margin." A printtarg chart now reads the same
                    # default for the same reason, at the top of this block.
                    #
                    # IT IS READ THROUGH `default_text_edge_clip_mm`, NOT OFF
                    # THE DATACLASS. A dataclass default is right by accident:
                    # it happens to equal the preference because there is no
                    # preference. The accessor is where one plugs in, so Guided
                    # follows it the day it exists instead of quietly ignoring
                    # it, which is the fault this line was reported for once
                    # already.
                    _edge = self.default_text_edge_clip_mm()
                # THE USER'S OWN CLIP BAND IS NOT A PLACE FOR THE NOTE. Only
                # when it is on the RIGHT, which is the side the note uses.
                _band = 0.0
                if (_rec is not None
                        and str(getattr(_rec, "clip_side", "left")) == "right"
                        and bool(getattr(_rec, "clip_border", False))):
                    try:
                        _band = float(getattr(_rec, "clip_border_width_mm", 0.0) or 0.0)
                    except (TypeError, ValueError):
                        _band = 0.0
                # THE SHEET TEXT FRAME'S OWN FONT AND SIZE, because the note is
                # the user's text and they must be able to control it. Knut,
                # 2026-09-11: *"The Sheet text frame Font and Size should be
                # used for the Run Chart Notes text and the 'Stamp settings
                # used on the chart' checkbox, so that the text is
                # controllable."* Guided carries no recipe, so it keeps the
                # stamper's own face and "auto".
                _font_family = ""
                _size_pt = 0.0
                if _rec is not None:
                    _font_family = str(getattr(_rec, "chart_text_font", "") or "")
                    try:
                        _size_pt = float(getattr(_rec, "chart_text_size_mm", 0.0)
                                         or 0.0) * 72.0 / 25.4
                    except (TypeError, ValueError):
                        _size_pt = 0.0
                # WHERE THE CLIP CONTENT'S OWN TEXT REALLY ENDS, and the gap
                # the note keeps from it (#182, Knut, 2026-09-12). The note
                # belongs beside that text, not outside the whole band: on the
                # ColorMunki A4-306p preset the band is 24.0 mm and its four
                # lines reach 18.99 mm, so 5.01 mm of it was blank paper the
                # note was never allowed to use.
                #
                # The gap is "the normal distance between two lines of text for
                # the largest font size specified among the text fields that
                # are part of the text-box content", so both sizes are asked
                # and the larger wins. Only the clip content's own text counts
                # as a reach: an image or the notes design is drawn to the
                # band, and the band is then the right answer.
                _reach = -1.0
                _gap = 0.0
                if _rec is not None and _band > 0.0:
                    from workflow import text_edge_fit as _tef
                    from workflow.layout_engine.raster import clip_text_lines
                    _lines = (clip_text_lines(getattr(_rec, "clip_text", ""))
                              if str(getattr(_rec, "clip_content_mode", "")) == "text"
                              else [])
                    _clip_pt = 0.0
                    try:
                        _clip_pt = float(getattr(_rec, "clip_text_size_mm", 0.0)
                                         or 0.0) * 72.0 / 25.4
                    except (TypeError, ValueError):
                        _clip_pt = 0.0
                    if _lines:
                        _reach = _tef.clip_text_reach_mm(
                            _band, _edge, len(_lines), _clip_pt)
                        _gap = (_tef.CLIP_LINE_SPACING * _tef.pt_to_mm(
                            max(_tef.text_floor_pt(_clip_pt),
                                _tef.text_floor_pt(_size_pt))))
                # THE NOTE'S TWO ENDS RUN INTO THE TOP AND THE BOTTOM, so they
                # take those edges' reserves and not the side one (#182,
                # Knut, 2026-09-12: the reserve on each edge is that edge's
                # "Text distance from edge" box or the ruler helper markers'
                # own room, whichever goes furthest in). Measured before this,
                # on screen: "T" and "B" moved the note by nothing at all, and
                # with the markers on for "Top/bottom" only its ink landed
                # inside both dash bands. `_stamp_one` carries the numbers.
                #
                # A path with no layout recipe has no boxes of its own, so it
                # takes the DEFAULT of the setting, exactly as `_edge` does
                # above, and it has no markers either.
                from workflow import text_edge_fit as _tef_ends
                _edge_t = _edge_b = self.default_text_edge_clip_mm()
                if _rec is not None:
                    _m_on = bool(getattr(_rec, "helper_markers", False))
                    _m_e = float(getattr(_rec, "helper_marker_edge_mm", 0.0) or 0.0)
                    _m_l = float(getattr(_rec, "helper_marker_len_mm", 0.0) or 0.0)
                    _m_tb = bool(getattr(_rec, "helper_markers_top_bottom", True))
                    # A TYPED 0 IS 4.0 ON THESE TWO EDGES AS WELL, and reading
                    # the fields raw put the note's two ends 1.40 mm and
                    # 1.14 mm from the paper while the strip letters and the
                    # bottom sheet text kept the 4.0 mm the same boxes gave
                    # them. Asked through the recipe's own properties, which is
                    # where `build_kwargs()` gets it.
                    _edge_t = _tef_ends.edge_reserve_mm(
                        float(getattr(_rec, "effective_text_edge_top_mm",
                                      getattr(_rec, "text_edge_top_mm", 0.0))
                              or 0.0),
                        _m_on, _m_e, _m_l, _m_tb)
                    # "B" IS `text_edge_mm` ON THE RECIPE. There is no
                    # `text_edge_bottom_mm` field: the bottom sheet text's own
                    # distance is the bottom edge's reserve, which is what
                    # `instruments.geom_from_build_kwargs` copies into
                    # `Geom.text_edge_bottom_mm` for the same reason.
                    _edge_b = _tef_ends.edge_reserve_mm(
                        float(getattr(_rec, "effective_text_edge_mm",
                                      getattr(_rec, "text_edge_mm", 0.0))
                              or 0.0),
                        _m_on, _m_e, _m_l, _m_tb)
                # THE PAPER §R9 FREED FOR THIS NOTE, SO THE NOTE SPENDS IT AS
                # WHITE INSTEAD OF AS TYPE. `raster._clear_the_side_stamp`
                # shrinks a chart's automatic row labels to move the patch
                # block clear of this line; the line is then auto-sized from
                # the paper beside it, so the freed millimetre went straight
                # into the font and the clearance stayed at nothing --
                # measured, 7.20 pt to 8.88 pt on the reported chart.
                # Sebastian, 2026-09-21: *"I'd rather have the stamp size the
                # same as before (so little smaller than now) but with a tiny
                # gap to the patches."*
                #
                # It is 0.0 on every chart the walk did not touch, so this
                # changes nothing anywhere else. Asked of the geometry rather
                # than recomputed here, because the walk is the only thing that
                # knows what it gave up and a second derivation of that number
                # is how two of them come to disagree.
                #
                # ONLY FOR AN ENGINE CHART. A printtarg sheet is laid out by
                # ArgyllCMS and the walk never ran on it, so asking OUR
                # geometry what it freed would hand the stamper a number about
                # a page that was never drawn.
                _patch_gap = 0.0
                if engine_chart:
                    try:
                        from workflow.layout_engine import instruments as _inst
                        _patch_gap = float(getattr(
                            _inst.geom_from_build_kwargs(
                                self._engine_kwargs(params)),
                            "side_stamp_freed_mm", 0.0) or 0.0)
                    except Exception as exc:  # noqa: BLE001 — never block it
                        log.debug("side-stamp gap unavailable: %s", exc)
                # 4.3.42: the line is centred on each page's PATCH AREA
                # (a tester's sheet: 8 mm off it on a 10 x 15 cm i1Pro 3
                # chart), read from the engine's own strip map, never guessed
                # from the raster. A printtarg chart has no map and keeps its
                # place.
                # …AND IT NEVER STARTS LEFT OF THE PATCH BLOCK'S TRUE RIGHT
                # EDGE, read from the same map (review 2): white fill-up
                # patches are measured patches, not paper.
                _boxes = (self._engine_page_patch_boxes_mm(tiffs, params)
                          if engine_chart else None)
                _kw = {}
                if _boxes:
                    _kw["patch_spans_mm"] = {t: (b[0], b[1])
                                             for t, b in _boxes.items()}
                    _kw["patch_right_mm"] = {t: b[2]
                                             for t, b in _boxes.items()}
                if self.notes_have_placeholders(params):
                    # PLACEHOLDERS IN THE CHART NOTES (4.3.44): filled in per
                    # page, so `{page}` is each sheet's own. Notes without
                    # one take the call below, exactly as before.
                    for _i, _t in enumerate(tiffs):
                        _lines = self.stamp_lines(
                            params, patch_count, ctx=self.notes_context(
                                params, _i + 1, len(tiffs), patch_count))
                        if _lines:
                            stamp_chart_metadata(
                                [_t], _lines, _edge, _band, _font_family,
                                _size_pt, _reach, _gap, _edge_t, _edge_b,
                                _patch_gap, **_kw)
                else:
                    stamp_chart_metadata(tiffs, cmd_lines, _edge, _band,
                                         _font_family, _size_pt, _reach, _gap,
                                         _edge_t, _edge_b, _patch_gap, **_kw)
        else:
            # ChromIQ-style: shift the patch block right by ~28 mm so the left
            # side becomes a fresh white strip ready for the left-clip stamp.
            shift_patches_for_chromiq_clip(tiffs)

        # Left clip info stamp. Active when:
        #   • ChromIQ-style clipping border is on (always stamp the branded
        #     content into the freshly-shifted white strip), OR
        #   • the user opted in via the per-chart "Print info in left clip
        #     area" toggle AND -L is off (the native i1Pro clip strip exists).
        instrument_ok = params.instrument in {"i1", "p3"}
        paper_ok = params.paper in ALLOWED_LEFT_CLIP_PAPERS
        plain_left_clip = (
            params.left_clip_info
            and not engine_chart          # see `engine_chart` above
            and instrument_ok
            and not params.disable_left_border
            and paper_ok
        )
        if chromiq_clip or plain_left_clip:
            from data.patch_db import PAPER_LABELS
            paper_label = PAPER_LABELS.get(params.paper, params.paper)
            patches_label = f"{patch_count}-patch" if patch_count else "RGB"
            header_lines = [
                f"ArgyllCMS {patches_label} RGB target on {paper_label}",
                "PRINT: borderless, 100% size (no scaling), color management OFF",
            ]
            # Each field gets its own ": ___" with the underscore length
            # sized to the paper inside stamp_left_clip_info().
            form_fields = [
                "date",
                "printer",
                "ink set",
                "profile name",
                "paper type",
                "driver/resolution",
            ]
            # Under ChromIQ-style the commands/notes become a clip-border
            # column instead of the (now off-page) right margin.
            command_lines = cmd_lines if chromiq_clip else None
            if command_lines and self.notes_have_placeholders(params):
                # the chart notes' placeholders, per page (4.3.44)
                for _i, _t in enumerate(tiffs):
                    stamp_left_clip_info(
                        [_t], header_lines, form_fields, inner_lines=[],
                        command_lines=self.stamp_lines(
                            params, patch_count, ctx=self.notes_context(
                                params, _i + 1, len(tiffs), patch_count)),
                    )
            else:
                stamp_left_clip_info(
                    tiffs, header_lines, form_fields, inner_lines=[],
                    command_lines=command_lines,
                )

    @staticmethod
    def _count_patches_in_ti1(ti1_path: Path) -> int | None:
        """Best-effort patch-count parse from a targen .ti1 file (NUMBER_OF_SETS)."""
        if not ti1_path.is_file():
            return None
        try:
            for line in ti1_path.read_text(encoding="utf-8", errors="ignore").splitlines():
                if line.strip().startswith("NUMBER_OF_SETS"):
                    return int(line.split()[-1])
        except Exception as exc:
            log.debug("Could not parse patch count from %s: %s", ti1_path, exc)
        return None

    def _write_channel_sidecar(
        self, work_dir: Path, stem: str, params: "ChartParams",
        engine: str = "printtarg",
    ) -> None:
        """Write <stem>.channels.json so the preview can identify inks in future sessions."""
        import json
        from ui.tiff_preview import resolve_ink_channels
        from workflow.printer_calibration import record_for_params
        channels = resolve_ink_channels(params.device_type, params.extra_targen_args)
        sidecar = work_dir / f"{stem}.channels.json"
        extra = {}
        if params.auto_patches is not None:
            # B8-1363: the tick that decided the count, so reopening the chart
            # puts it back (see ChartParams.auto_patches).
            extra["auto_patches"] = bool(params.auto_patches)
        # ALWAYS WRITTEN, true or false (B8-1460): a sidecar without the key
        # is an older chart's, whose patch set the reopen has to judge from
        # its files. Written only when true, a false said nothing either.
        # …EXCEPT None (B8-1470): a redraw of an older chart whose origin is
        # not yet known keeps saying nothing, so the reopen still asks.
        if params.patch_set_given is not None:
            extra["patch_set_given"] = bool(params.patch_set_given)
        try:
            sidecar.write_text(json.dumps({
                **extra,
                "ink_channels": channels,
                # Create Chart restores these two when the chart is loaded
                # again — the TIFF stamp itself can't be read back (mavtop,
                # forum). Recorded for engine and printtarg charts alike.
                "chart_notes": params.chart_notes,
                # A record only — see ChartParams.run_description. It travels
                # with a chart that is exported or sent to somebody, and it is
                # what {rundescription} stamps; nothing ever reads it back.
                "run_description": params.run_description,
                # 4.3.94: what the Notes box and the placeholders printed
                # (`workflow.target_info`), only when any is filled, so a
                # chart without it writes the sidecar it always did.
                **({"target_info": _target_info_record(params)}
                   if _target_info_record(params) else {}),
                "stamp_commands": bool(params.stamp_commands),
                # K2 (Knut's sidecar-precedence ruling, beta.4): the exact
                # targen + printtarg registry at Generate, restored when the
                # chart is loaded again.
                "create_chart_settings": dict(params.settings_snapshot or {}),
                # HOW THE PRINTER CALIBRATION WAS USED (#182 5959070209).
                # printtarg writes the same .ti2 for -K and -I (printtarg.c
                # 3348-3352 / 3791-3795); only the pixels differ, so the
                # choice is recorded here, by the engine that made it, or
                # nothing can tell later whether the verification print
                # must be calibrated too. See workflow.printer_calibration.
                "printer_calibration": record_for_params(params, engine),
            }), encoding="utf-8")
            log.debug("Wrote channel sidecar %s: %s", sidecar.name, channels)
        except Exception as exc:
            log.warning("Could not write channel sidecar: %s", exc)

    def _capture_scanner_cht(self, work_dir: Path, stem: str,
                             params: "ChartParams") -> None:
        """Best-effort: store this chart's exact scan-recognition geometry in
        ``channels.json`` so a scanner target can be built later (#8).

        First choice is printtarg's own ``.cht`` (:meth:`_capture_printtarg_cht`
        re-runs it with ``-s``); when that capture is impossible — scan mode
        paginates a few tightly-packed layouts differently (e.g. ColorMunki
        double density at -a0.91–0.93, #108) — fall back to deriving the
        geometry from the rendered TIFF itself, colour-verified patch by patch
        against the ``.ti2`` (:mod:`workflow.layout_from_render`). Both paths
        are correct-or-absent; never raises into the caller.

        Skipped for non-RGB charts: scan geometry is colour-matched in RGB and a
        CMYK / CMYK+N printer target is measured with a spectro, never scanned —
        so there is nothing to capture (and the RGB matchers would only warn)."""
        if params.device_type not in ("2", "3"):     # 2=Print RGB, 3=Video RGB
            log.debug("Scanner .cht capture skipped for %s (device -d%s is not RGB)",
                      stem, params.device_type)
            return
        if not self._capture_printtarg_cht(work_dir, stem, params):
            self._derive_geometry_from_render(work_dir, stem)

    def _capture_printtarg_cht(self, work_dir: Path, stem: str,
                               params: "ChartParams") -> bool:
        """Capture printtarg's exact ``.cht`` geometry into ``channels.json``,
        returning True when stored.

        Re-runs printtarg with ``-s`` on the chart's own ``.ti1`` in a temp dir.
        printtarg's ``.cht`` is **seed-independent** (it encodes loc→position,
        which the random patch assignment doesn't touch — verified), so it matches
        the printed sheet regardless of randomisation; a low render DPI keeps it
        fast. We only persist it after checking its patch locs against the chart's
        own ``.ti2`` — correct-or-absent, never silently wrong."""
        import json
        import shutil
        import subprocess
        import tempfile

        try:
            ti1 = work_dir / f"{stem}.ti1"
            if not ti1.is_file():
                return False
            from core.resource_path import argyll_binary
            bin_dir = Path(self._settings.get("argyll_bin_path",
                                              "/Applications/Argyll/bin"))
            pt = bin_dir / argyll_binary("printtarg")
            if not pt.exists():
                return False
            # Same layout args, but a temp basename, a fast low render DPI (the
            # .cht is in device-independent points), and -s to emit the .cht.
            args = [a for a in self._build_printtarg_args(params)
                    if not (a.startswith("-t") or a.startswith("-T"))]
            args[-1] = "cap"                       # swap the chart stem
            cmd = [str(pt), "-s", "-t72", *args]
            with tempfile.TemporaryDirectory(prefix="chromiq_cht_") as td:
                tdp = Path(td)
                shutil.copy(ti1, tdp / "cap.ti1")
                # flk1: printtarg in the environment Generate's run had
                # (core/printtarg_env); the .cht is seed-independent, so this
                # is consistency, not a fix
                from core.printtarg_env import printtarg_env
                run_text(cmd, cwd=td, capture_output=True, timeout=120,
                         env=printtarg_env())
                pages = [c.read_text(encoding="utf-8")
                         for c in sorted(tdp.glob("cap*.cht"))]
            if not pages:
                log.warning("Scanner .cht capture produced no file for %s", stem)
                return False
            # printtarg's scan mode (-s) needs slightly more room per page,
            # so a chart packed to the last few percent of capacity paginates
            # differently with -s (verified: CM double density at -a0.91–0.93
            # spills 2→3 pages; ≤0.90 matches again; i1/CM-plain never diverge
            # — #108, Knut). A capture whose page count differs from the
            # printed chart is wrong by construction: discard it
            # (correct-or-absent, never silently off).
            from core.file_manager import stem_files
            printed = len(stem_files(work_dir, stem, "_*.tif"))
            if printed == 0 and (work_dir / f"{stem}.tif").is_file():
                printed = 1
            if printed and len(pages) != printed:
                log.warning(
                    "Scanner .cht capture discarded for %s: printtarg -s laid "
                    "out %d page(s) but the printed chart has %d — this chart "
                    "type can't carry scan-recognition geometry.",
                    stem, len(pages), printed)
                return False
            # Verify the captured geometry against the chart's own .ti2.
            from workflow.scanin_target import _cht_x_box_locs
            from workflow.ti3_analysis import parse_ti3
            ti2 = work_dir / f"{stem}.ti2"
            ti2_locs = set(parse_ti3(ti2).sample_locs) if ti2.is_file() else set()
            cht_locs: set[str] = set()
            for text in pages:
                cht_locs |= set(_cht_x_box_locs(text))
            if ti2_locs and cht_locs != ti2_locs:
                log.warning("Scanner .cht capture loc mismatch for %s (%d vs %d) "
                            "— not stored", stem, len(cht_locs), len(ti2_locs))
                return False
            sidecar = work_dir / f"{stem}.channels.json"
            doc = json.loads(read_text(sidecar)) if sidecar.exists() else {}
            doc["layout"] = {"engine": "printtarg", "cht_pages": pages,
                             "locs": sorted(cht_locs)}
            sidecar.write_text(json.dumps(doc), encoding="utf-8")
            log.info("Captured scanner .cht geometry for %s: %d page(s), %d patches",
                     stem, len(pages), len(cht_locs))
            return True
        except Exception as exc:  # noqa: BLE001 — best-effort, never break creation
            log.warning("Scanner .cht capture failed for %s (non-fatal): %s",
                        stem, exc)
        return False

    def _derive_geometry_from_render(self, work_dir: Path, stem: str) -> None:
        """Fallback scan geometry: derive the exact patch grid from the chart's
        own rendered TIFF(s), colour-verified against the .ti2 patch by patch
        (workflow.layout_from_render). Correct-or-absent; never raises."""
        import json
        try:
            ti2 = work_dir / f"{stem}.ti2"
            from core.file_manager import stem_files
            tiffs = stem_files(work_dir, stem, "_*.tif")
            if not tiffs and (work_dir / f"{stem}.tif").is_file():
                tiffs = [work_dir / f"{stem}.tif"]
            if not ti2.is_file() or not tiffs:
                return
            from workflow.layout_from_render import derive_layout_from_render
            layout = derive_layout_from_render(tiffs, ti2)
            sidecar = work_dir / f"{stem}.channels.json"
            doc = json.loads(read_text(sidecar)) if sidecar.exists() else {}
            doc["layout"] = layout
            sidecar.write_text(json.dumps(doc), encoding="utf-8")
            log.info("Derived scanner geometry from the render for %s: "
                     "%d patches, %d page(s)", stem,
                     len(layout["patches"]), len(tiffs))
        except Exception as exc:  # noqa: BLE001 — best-effort, never break creation
            log.warning("Render-derived geometry failed for %s (non-fatal): %s",
                        stem, exc)

    # ------------------------------------------------------------------
    # Arg builders
    # ------------------------------------------------------------------

    def _build_targen_args(self, p: ChartParams, patches: int) -> list[str]:
        args: list[str] = [f"-d{p.device_type}"]
        args += [f"-f{patches}"]
        args += [f"-e{p.white_patches}"]
        args += [f"-B{p.black_patches}"]
        if p.fast_sampler:
            # Perceptual quasi-random full-spread: keeps the preconditioning
            # distribution but skips OFPS (which can hang on some profiles).
            # -G only tunes OFPS, so it's mutually exclusive with -Q here.
            args.append("-Q")
        elif p.good_mode:
            args.append("-G")
        if p.grey_steps > 0:
            # -n samples the profile-defined neutral axis; only valid with -c,
            # which Guided Mode pairs it with. Otherwise the naïve device grey -g.
            flag = "-n" if p.neutral_axis_from_profile else "-g"
            args += [f"{flag}{p.grey_steps}"]
        if p.single_channel_steps > 0:
            args += [f"-s{p.single_channel_steps}"]
        if p.extra_targen_args:
            args += shlex.split(p.extra_targen_args)
        args.append(self._file_mgr.chart_stem(cal_target=p.cal_target))
        return args

    def _build_printtarg_args(self, p: ChartParams) -> list[str]:
        args: list[str] = []
        # Triple-density (CM + rig) emulates the i1Pro layout by swapping the
        # instrument to -ii1 and forcing -L; the matching -a / -m / -P preset
        # (1.3 / 5 / on) is seeded into the manual widgets when the user
        # toggles Triple density on but the user can override those values
        # afterwards, so we pass p.patch_scale / p.margin_mm / p.no_strip_limit
        # through verbatim. Guided mode sets the same preset values directly
        # on ChartParams.
        # ENGINE-ONLY instruments never reach printtarg (#159). Every caller
        # of this method is behind a `_should_use_engine` check that is
        # unconditionally True for these keys, so arriving here means one of
        # those guards has been lost. Fail loudly rather than emit "-iCR30",
        # which printtarg rejects with a message about an unsupported instrument
        # type that tells the user nothing about what actually went wrong.
        if p.instrument in ENGINE_ONLY_INSTRUMENTS:
            raise ValueError(
                f"{p.instrument} charts are laid out by the ChromIQ layout "
                f"engine only; printtarg cannot lay out this instrument")
        triple = p.triple_density and p.instrument == "CM"
        if triple:
            pt_instr = "i1"
        elif p.instrument in EXTERNAL_INSTRUMENTS:
            # An instrument another program lays out (none since the i1iSis
            # printtarg entry was removed, 2026-11-14): a generic strip
            # layout for the preview.
            pt_instr = "i1"
        else:
            # printtarg uses "3p" for i1Pro 3 Plus; help text lists "p3" but that's a typo
            pt_instr = "3p" if p.instrument == "p3" else p.instrument
        args.append(f"-i{pt_instr}")
        # a named photo paper's code is not printtarg's (10x15cm -> 100x150)
        from data.patch_db import PAPER_PRINTTARG_ARG
        args.append(f"-p{PAPER_PRINTTARG_ARG.get(p.paper, p.paper)}")
        dpi_flag = "-T" if p.tiff_16bit else "-t"
        args.append(f"{dpi_flag}{p.tiff_dpi}")
        # -h is only meaningful for CM (double density) and SS (hexagon
        # patches). -L only affects strip instruments (i1, p3). Filter
        # so leftover UI state can't append no-op flags to the recorded
        # command in stamped TIFF metadata.
        if not triple and p.double_density and p.instrument in {"CM", "SS"}:
            args.append("-h")
        # ChromIQ-style clipping border forces -L regardless of the per-chart
        # toggle so printtarg fills the page with patches; we manufacture the
        # clip strip post-process in _stamp_tiff_metadata. Triple density
        # uses the i1 strip layout and the suppress-LB widget is hidden in
        # that mode, so -L is forced unconditionally too.
        force_l = _chromiq_clip_active(p) or triple
        l_applies = p.instrument in {"i1", "p3"} or triple
        if (p.disable_left_border or force_l) and l_applies:
            args.append("-L")
        if abs(p.patch_scale - 1.0) > 0.01:
            # 2 decimals normally (so -a1.30 / -a0.95 read as before), but keep a
            # 3rd place when the value actually needs it — the TC9.18+Spyderprint
            # presets are tuned to 3 decimals (0.929, 1.125, 1.013, …) to land on
            # an exact page count.
            scale = (f"{p.patch_scale:.2f}"
                     if round(p.patch_scale, 2) == round(p.patch_scale, 3)
                     else f"{p.patch_scale:.3f}")
            args += [f"-a{scale}"]
        if p.margin_mm != 6:
            args += [f"-m{p.margin_mm}"]
        args.append(f"-M{p.margin_mm}")
        if _printtarg_keeps_order(p):
            args.append("-r")
        if p.bw_spacers:
            args.append("-b")
        if p.no_strip_limit:
            args.append("-P")
        if p.extra_printtarg_args:
            args += shlex.split(p.extra_printtarg_args)
        args.append(self._file_mgr.chart_stem(cal_target=p.cal_target))
        return args

    # ------------------------------------------------------------------
    # Patch count helpers
    # ------------------------------------------------------------------

    def _lookup_patches(self, p: ChartParams) -> int:
        eng = self._engine_total_patches(p)
        if eng is not None:
            return eng
        eff_lb = _effective_suppress_lb(p)
        triple = p.triple_density and p.instrument == "CM"
        layout_extras = _extra_printtarg_affects_layout(p.extra_printtarg_args)
        if (not layout_extras
                and (triple or any(abs(p.patch_scale - s) <= 0.01
                                   for s in SUPPORTED_PATCH_SCALES))):
            per_sheet = query_patches(p.instrument, p.paper, p.double_density,
                                      suppress_lb=eff_lb,
                                      margin_mm=p.margin_mm,
                                      patch_scale=p.patch_scale,
                                      triple_density=triple,
                                      no_strip_limit=p.no_strip_limit)
            if per_sheet is not None:
                return per_sheet * p.pages
        return self._binary_search(p) * p.pages

    def _binary_search(
        self,
        p: ChartParams,
        progress_cb: Callable[[str], None] | None = None,
    ) -> int:
        bin_dir = Path(self._settings.get("argyll_bin_path", "/Applications/Argyll/bin"))
        targen_bin    = argyll_tool_path(bin_dir, "targen")
        printtarg_bin = argyll_tool_path(bin_dir, "printtarg")

        eff_lb = _effective_suppress_lb(p)
        triple = p.triple_density and p.instrument == "CM"
        if not targen_bin.exists():
            log.warning("targen not found for binary search, returning estimate")
            return (query_patches(p.instrument, p.paper, p.double_density,
                                  suppress_lb=eff_lb,
                                  margin_mm=p.margin_mm,
                                  patch_scale=p.patch_scale,
                                  triple_density=triple,
                                  no_strip_limit=p.no_strip_limit)
                    or query_patches(p.instrument, p.paper, p.double_density,
                                     suppress_lb=eff_lb,
                                     triple_density=triple,
                                     no_strip_limit=p.no_strip_limit)
                    or 500)

        pt_args_base = self._build_printtarg_args(p)[:-1]  # strip trailing target name

        est_raw = (query_patches(p.instrument, p.paper, p.double_density,
                                 suppress_lb=eff_lb,
                                 margin_mm=p.margin_mm,
                                 patch_scale=p.patch_scale,
                                 triple_density=triple,
                                 no_strip_limit=p.no_strip_limit)
                   or query_patches(p.instrument, p.paper, p.double_density,
                                    suppress_lb=eff_lb,
                                    triple_density=triple,
                                    no_strip_limit=p.no_strip_limit)
                   or 400)
        # Per-sheet capacity scales roughly as 1/patch_scale² — each patch
        # occupies patch_scale² of the standard cell area. Without this
        # adjustment the [0.5×, 2.5×] window misses the real value for
        # patch_scale > ~1.4, the loop never sees pages==1, and `best`
        # stays at its initial sentinel.
        scale_sq = max(p.patch_scale ** 2, 0.01)
        est = max(20, int(est_raw / scale_sq))

        # THE SEARCH STARTS AT ONE PATCH, NOT AT HALF THE ESTIMATE, AND THAT IS
        # THE WHOLE POINT OF THIS LINE.
        #
        # `est` comes from the same lookup that just failed. For a paper with no
        # capacity row it is the bare 400 fallback above, so a sheet SMALLER
        # than half of that had no probe below its real capacity: every probe
        # returned more than one page, `hi` walked down past `lo`, `best` stayed
        # 0, and the function returned the estimate that was never measured.
        # Measured on this checkout with the app's own i1 default (-a0.95 -m10):
        # a 100 x 150 mm card holds 90 patches and this answered 443; a
        # 130 x 180 mm one holds 169 and it answered 443 as well. Both logged a
        # warning nobody sees and put a five-fold over-estimate on screen.
        # It was reachable before any preset needed it, through the `-p`
        # "Custom (enter dimensions)" row.
        #
        # ONE, NOT TWENTY, AND THE DIFFERENCE IS A REAL PAPER SIZE. A first
        # attempt at this moved the floor from `est*0.5` to 20 — enough for the
        # two sheets that prompted it, and still wrong below that. Measured: a
        # 60 x 90 mm sheet (2.4 x 3.5", the wallet print) holds 16 patches, and
        # a floor of 20 answered 443 for it, exactly the fault this comment
        # describes. `_probe` is happy all the way down (1, 2, 3 … all return
        # one page on that sheet), so there is no reason to stop above it.
        #
        # It cannot miss: the search is over a monotonic function, so a wider
        # window can only find the same answer or an answer the narrow one could
        # not reach. Measured cost against the old window, real Argyll, ten
        # instrument/paper/scale combinations: the probe count grows by at most
        # ONE, and every paper with a measured capacity row returns the same
        # number it always did.
        lo = 1
        hi = max(lo + 50, int(est * 2.5))
        lo_init, hi_init = lo, hi
        best = 0

        with tempfile.TemporaryDirectory() as tmp_str:
            tmpdir = Path(tmp_str)
            total_steps = max(1, (hi - lo).bit_length())
            step = 0

            while lo <= hi:
                mid = (lo + hi) // 2
                step += 1
                if progress_cb:
                    progress_cb(f"Step {step}/{total_steps} — probing {mid} patches…")

                pages = self._probe(targen_bin, printtarg_bin, mid, p.device_type,
                                    pt_args_base + ["calc"], tmpdir)
                self._cleanup_probe(tmpdir)

                if pages == 0:
                    hi = mid - 1
                elif pages == 1:
                    best = mid
                    lo = mid + 1
                else:
                    hi = mid - 1

        if best == 0:
            # WITH A FLOOR OF ONE PATCH, REACHING HERE MEANS SOMETHING ELSE NOW.
            # It is no longer "the window started too high"; it is that not even
            # a SINGLE patch fits on one page, i.e. the sheet is too small for
            # this instrument's layout at all. Measured: `-ii1 -p50x50` spills
            # one patch across three pages, because an i1Pro strip needs a 23 mm
            # leader, a 10 mm run-off and the clip border before any colour.
            #
            # `est` is still returned, because every caller assigns this straight
            # to `params.patches` and needs a number. That is the one thing this
            # function still cannot say honestly, and it is a different problem
            # from the one fixed here: telling somebody their paper is too small
            # for their instrument is a message, not a number. The log at least
            # no longer blames the search.
            log.warning("_binary_search: not even one patch fits on a single "
                        "page of %s for instrument %s (probed [%d, %d]) — the "
                        "sheet is too small for this layout. Returning the "
                        "UNVERIFIED estimate %d",
                        p.paper, p.instrument, lo_init, hi_init, est)
            return est
        return best

    @staticmethod
    def _probe(
        targen_bin: Path,
        printtarg_bin: Path,
        patches: int,
        device_type: str,
        pt_args: list[str],
        tmpdir: Path,
    ) -> int:
        tg_args = [f"-d{device_type}", f"-f{patches}", "calc"]
        r = subprocess.run(
            [str(targen_bin)] + tg_args,
            capture_output=True, timeout=60, cwd=str(tmpdir),
            stdin=subprocess.DEVNULL,
        )
        if r.returncode != 0 or not (tmpdir / "calc.ti1").exists():
            return 0
        pt = subprocess.run(
            [str(printtarg_bin)] + pt_args,
            capture_output=True, timeout=60, cwd=str(tmpdir),
            stdin=subprocess.DEVNULL,
        )
        if pt.returncode != 0:
            return 0
        return len(list(tmpdir.glob("calc*.tif")))

    @staticmethod
    def _cleanup_probe(tmpdir: Path) -> None:
        for f in tmpdir.glob("calc*"):
            try:
                f.unlink()
            except OSError:
                pass


def _printtarg_keeps_order(p: "ChartParams") -> bool:
    """Whether printtarg gets ``-r`` (lay the patches out in ``.ti1`` order).

    **A CALIBRATION CHART ALWAYS DOES** (calibration_run_type §4.2: the
    calibration knobs switch ``-r`` on), whatever the layout recipe says.
    Unticking "Use the ChromIQ layout engine" copies the recipe's
    "Randomise" onto printtarg's ``-r`` (68742ca1c), which dropped the knob's
    ``-r``: the printtarg calibration chart came out shuffled, and the
    one-ramp-per-strip arrangement was (correctly) skipped for it. The engine
    branch already forces ``randomize=False`` (``_engine_kwargs``); this is
    the same rule for printtarg. Profiling charts keep the user's choice.
    """
    return bool(p.no_randomise or getattr(p, "cal_target", False))


# ---------------------------------------------------------------------------
# The two layout builders, asked without a run (#182 K40-1)
# ---------------------------------------------------------------------------
class _NoRun:
    """What :meth:`ChartCreator._build_printtarg_args` and
    :meth:`ChartCreator._engine_build_kwargs` need of a creator, and nothing
    more: a chart stem, which the caller throws away. The binary search above
    already asks the printtarg builder this way (``[:-1]``)."""

    class _Stem:
        @staticmethod
        def chart_stem(cal_target: bool = False) -> str:   # noqa: ARG004
            return "chart"

    _file_mgr = _Stem()


def printtarg_layout_argv(params: ChartParams) -> "list[str]":
    """printtarg's argument list for *params*, without the chart stem.

    **THE SAME BUILDER A GENERATE CLICK RUNS**, not a copy of it: the presets
    window lays a printtarg preset out behind the scenes (Knut, #182
    5832026677: *"the window must layout that preset behind the scenes, if
    needed, so that the window can judge it"*), and a second argument builder
    would be a second opinion about the page the chart is printed on.
    """
    return ChartCreator._build_printtarg_args(_NoRun(), params)[:-1]


def engine_build_kwargs(params: ChartParams) -> dict:
    """The layout engine's build arguments for *params*, asked without a run:
    :meth:`ChartCreator._engine_build_kwargs`, which reads nothing of the
    creator itself."""
    return ChartCreator._engine_build_kwargs(_NoRun(), params)
