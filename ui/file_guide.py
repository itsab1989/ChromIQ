"""The "Where are my files?" folder guide (#125/#126, Knut).

One place that explains every file ChromIQ writes into a project folder: which
feature creates it, when, and what it's for. Shown as its own card in the
Welcome/Help window (rendered as a table — Knut); the same information (in
English) is also dropped into each project folder as ``Where are my files.txt``
(see ``core.file_manager``), rendered as an aligned plain-text table.

Each row's cells are individual ``tr()`` strings so they translate like every
other help text. ``{name}`` stands for the profile's name.
"""
from __future__ import annotations

import html
from pathlib import Path

from core.i18n import tr


def file_guide_card_title() -> str:
    """Tile title in the Welcome/Help window's card grid."""
    return tr("Where are my files? (folder guide)")


def file_guide_card_subtitle() -> str:
    return tr("Every file a ChromIQ project folder can contain: what created "
              "it, when, and what it's for.")


def _intro() -> str:
    return tr(
        "Every ChromIQ project lives in its own folder (inside ~/ChromIQ, or "
        "your custom output folder from Preferences → Paths), named after the profile. "
        "Everything you would print, install or keep sits right at the top of "
        "each run folder; the paperwork is grouped into a few folders whose "
        "names already tell you whether you care about them. Each build is a "
        "“run” (runs/run1, run2 …); a run's profiling work sits in the run "
        "folder, and any later checks of the finished profile (“verification” runs) accrue as dated folders inside verifications/, kept apart so the "
        "two never mix. Below: first the three files that matter, then what each "
        "folder means, then every file in detail. “{name}” stands for your "
        "profile's name.")


def _outro() -> str:
    return tr(
        "Safe to tidy: you can always delete everything inside a cache folder, "
        "because ChromIQ can make it again. The reports folders are safe to "
        "delete too, if you don't need the history of your quality checks. Your "
        "measurements ({name}.ti3, reads/, cal/{name}-cal.ti3) are real ink on "
        "real paper. Keep those: any profile can be rebuilt from them later. "
        "The quickest big tidy-up is deleting whole runN folders you no longer "
        "need.")


#: The connector pieces the tree is drawn from. Box-drawing characters rather
#: than dotted ones: Knut asked for lines showing the hierarchy and suggested
#: dotted, but the dotted variants (┈ ┊) are missing from many monospace faces
#: and fall back to a box glyph of a different width, which is exactly what
#: would break the alignment he asked for. These four are in every monospace
#: font ChromIQ ships or can fall back to, and a test checks that.
_TREE_BRANCH = "├─ "     # an entry with more entries after it
_TREE_LAST = "└─ "       # the last entry at this level
_TREE_PASS = "│  "       # a level that continues past this row
_TREE_GAP = "   "        # a level that has already ended

#: The families the tree column asks for, most-wanted first. Every one of them
#: draws all four connector pieces at the same width; the UI font does not.
#: DejaVu Sans Mono and Liberation Mono are for Linux, which has neither the
#: Mac's faces nor Courier New: Qt's rich text does not resolve the generic
#: `monospace`, so without them the diagram was drawn crooked there (first
#: Linux CI run, 2026-10-04).
_MONO = ("Menlo,Monaco,'Courier New','DejaVu Sans Mono','Liberation Mono',"
         "monospace")


def _structure():
    """The project folder as a hierarchy: ``(depth, name, explanation)`` rows.

    Knut, #130 2026-07-29: *"add before the first section 'Files Relating to
    Features', a new section 'Project File Structure'. In that section, create a
    full hierarchical overview of each folder and a brief explanation what is
    located in each folder. The hierarchy of folders shall be shown with lines
    pointing from higher level to next lower level folders… so that the hierarchy
    becomes clear. Make sure all lines and folders are aligned for the same level
    of the hierarchy."*

    Only the DEPTH is written here. Which rows are last at their level, and
    therefore where a line continues and where it stops, is worked out in
    :func:`tree_rows` — my first attempt carried those flags by hand and drew
    continuation lines under a branch that had already ended, which is exactly
    the misalignment he asked to avoid.

    The names are the real ones; ``test_file_guide_structure`` compares them
    against ``core.file_manager``'s folder constants so this diagram cannot
    drift from the folders ChromIQ actually creates.
    """
    return [
        (0, "{name}/", tr(
            "Your project folder, named after the profile. Make one project "
            "for each printer and paper you profile.")),
        (1, "project.json", tr(
            "ChromIQ's own note of which runs exist and which one you are "
            "working on. Small, and best left alone.")),
        (1, "Where are my files.txt", tr(
            "This guide, as a plain text file, written when the project is made "
            "and again when you rename it. Yours to read, edit or delete; if it "
            "is missing, ChromIQ writes it again when you open the project.")),
        (1, "cal/", tr(
            "The optional printer-calibration target and the curves measured "
            "from it, shared by every run in this project.")),
        (2, "chart/", tr(
            "A copy of the calibration chart exactly as it was printed, kept "
            "from the moment you start measuring it. “Restore Used Chart” puts "
            "it back.")),
        (2, "old/", tr(
            "Earlier measured calibrations, each in a folder named with its "
            "date. Making a new calibration chart moves what was here rather "
            "than deleting it, so you can always go back to one.")),
        (2, "exports/", tr(
            "That calibration chart's hand-off files for other programs.")),
        # #182 beta 39 (Knut 5794078008): a calibration's reports live in
        # its own folder.
        (2, "reports/", tr(
            "The measurement reports of this project's calibration, made "
            "with Run type Calibration. Created by the first one.")),
        (3, "old/", tr(
            "Earlier versions of those reports, moved here by an Update or by "
            "\u201cDelete Selected Report\u201d, never deleted.")),
        (1, "exports/", tr(
            "Files made for other programs from the Tools menu, belonging to "
            "the whole project rather than to one run.")),
        (1, "reports/", tr(
            "Measurement reports that cover the whole profile rather than one "
            "run. See the Measurement Report row in the next section for which "
            "reports folder a report lands in.")),
        # #182 K28 (Knut, 2026-09-23): where "Delete Selected Report" puts a
        # report that covers several runs of this project.
        (1, "old/", tr(
            "Reports that covered several runs of this project and were "
            "removed with \u201cDelete Selected Report\u201d, each in a folder "
            "named with the moment it happened. Moved here, never deleted.")),
        (1, "runs/", tr(
            "One folder per profile build. This is where nearly everything "
            "lives.")),
        (2, "run1/", tr(
            "The first build: its chart, its measurement, its profile. run2, "
            "run3 … follow the same shape. ChromIQ works on the one you choose "
            "under “Profile run”.")),
        (3, "chart/", tr(
            "The copy of the chart this run was measured with, kept the moment "
            "measuring starts. “Restore Used Chart” puts this back.")),
        (3, "reads/", tr(
            "Your individual readings, when you measure one chart several "
            "times to average them.")),
        (3, "reports/", tr(
            "What ChromIQ tells you about this build: quality checks, the "
            "re-measure list, and the dated measurement reports.")),
        (3, "exports/", tr(
            "This chart's files for other programs: the i1Profiler patch set "
            "and the plain colour list.")),
        (3, "cache/", tr(
            "Working files from the tools. Always safe to delete: ChromIQ can "
            "make all of it again.")),
        (3, "old/", tr(
            "Measurements, profiles and reports that something newer replaced. "
            "Kept rather than deleted, so making a chart again can never cost "
            "you a measurement.")),
        (4, "2026-07-15_103000/", tr(
            "One such replacement, in a folder named with the moment it "
            "happened, so that they never overwrite each other.")),
        (3, "verifications/", tr(
            "Checks of the FINISHED profile, over time. The shared "
            "verification chart lives here, and each check gets its own dated "
            "folder, which is what lets a report show how the profile holds "
            "up, or changes, month after month.")),
        (4, "2026-07-15_103000/", tr(
            "One dated check: its measurement, and the folders below.")),
        (5, "chart/", tr(
            "A copy of the chart that check was measured with, so its numbers "
            "stay tied to the sheet they came from.")),
        (5, "reads/", tr(
            "That check's individual readings, when it was averaged.")),
        (5, "reports/", tr(
            "The measurement report for that check, so each date keeps its own "
            "verdict alongside its readings.")),
        # #182 beta 38, F7: nothing is recalculated on an unlock since
        # B8-391, and Update and Delete MOVE a report here (§18.2, §13.11).
        (6, "old/", tr(
            "Earlier versions of that check's report, each in a folder named "
            "with the moment it happened: the report as it read before an "
            "Update rewrote it, and a report removed with \u201cDelete "
            "Selected Report\u201d. The current report keeps its own name.")),
        (5, "cache/", tr(
            "Working files from that check. Safe to delete, like every other "
            "cache folder.")),
        (4, "exports/", tr(
            "The verification chart's hand-off files for other programs.")),
        (4, "reports/", tr(
            "Reports that cover SEVERAL of this run's checks at once: the trend "
            "across dates, rather than any single one of them.")),
        (4, "old/", tr(
            "Earlier verification charts, archived when the chart was "
            "replaced. Your dated results are never moved.")),
        (2, "run2/", tr(
            "The next build, with exactly the same shape inside.")),
        # #182 K28 (Knut, 2026-09-23, 5795087247): *"This outside-of-project
        # folder also needs to be visible in the help card for 'Where are my
        # files?'"*. The folder the projects live in holds two of its own.
        (0, "Your ChromIQ folder/", tr(
            "The folder your project folders live in: ~/ChromIQ, or your "
            "custom output folder from Preferences → Paths. Beside the projects it can "
            "hold two folders of its own, made only when they are needed.")),
        # #182 K30 (Knut, 5798461562): projects kept in different folders
        # share this folder's reports/, *"no matter if one of the projects,
        # or both, are kept is sub folders of ChromIQ default folder"*.
        (1, "reports/", tr(
            "Measurement reports that cover measurements of more than one "
            "project. When those projects are not side by side in one "
            "folder, their report is always kept here, whichever folders the "
            "projects are in.")),
        (1, "old/", tr(
            "Reports across several projects that were removed with "
            "\u201cDelete Selected Report\u201d, each in a folder named with "
            "the moment it happened. Moved here, never deleted.")),
        (0, "ChromIQ's own settings folder/", tr(
            "Not inside any project. It holds what belongs to the APP rather "
            "than to one printer: on macOS ~/Library/Preferences/ChromIQ, on "
            "Windows %APPDATA%\\ChromIQ, on Linux ~/.config/ChromIQ.")),
        (1, "presets/", tr(
            "Your saved presets, one file per preset, in a folder per tab.")),
        (1, "compliance/", tr(
            "The limit values of a paid standard, if you hold a copy and "
            "typed them in. They take the place of any ChromIQ ships.")),
        (2, "iso12647.json", tr(
            "Your own ISO 12647-7 and 12647-8 numbers. A number in it takes "
            "the place of the one ChromIQ ships for that row.")),
        (1, "reference_sets/", tr(
            "Your own copies of printing-condition reference data, which "
            "ChromIQ prefers, set by set, over the copies it ships.")),
        (2, "SUPPLIED.json", tr(
            "ChromIQ's record of every reference file you supplied: where it "
            "came from, when, and its checksum.")),
        (2, "FOGRA61.txt", tr(
            "One supplied reference set, stored under ChromIQ's own name for "
            "it rather than the name of the file you picked.")),
    ]


def tree_rows():
    """``(drawn, name, explanation)`` for every row of :func:`_structure`, with
    the connector column already drawn.

    Standard tree drawing, and the part worth stating: a level contributes a
    continuing ``│`` to the rows below it only while that level still has
    entries to come. Once it has had its last child, it contributes a blank of
    the SAME width instead — which is what keeps every depth aligned under the
    one above rather than drifting.
    """
    rows = _structure()
    # Is row i the last entry at its own depth, within its parent?
    last = [True] * len(rows)
    for i, (depth, _n, _m) in enumerate(rows):
        for j in range(i + 1, len(rows)):
            d = rows[j][0]
            if d < depth:
                break
            if d == depth:
                last[i] = False
                break
    out = []
    for i, (depth, name, meaning) in enumerate(rows):
        pieces = []
        for level in range(1, depth):
            # Does the ancestor at this level still have entries after us?
            cont = False
            for j in range(i + 1, len(rows)):
                d = rows[j][0]
                if d < level:
                    break
                if d == level:
                    cont = True
                    break
            pieces.append(_TREE_PASS if cont else _TREE_GAP)
        if depth:
            pieces.append(_TREE_LAST if last[i] else _TREE_BRANCH)
        out.append(("".join(pieces), name, meaning))
    return out


def tree_text_column() -> int:
    """The column every explanation starts in — the widest drawn folder plus two
    spaces of air. Exposed so a test can check the alignment against the real
    number instead of pattern-matching runs of spaces, which is ambiguous: a
    continuing "│" is itself followed by two spaces."""
    return max(len(prefix + name) for prefix, name, _m in tree_rows()) + 2



def _display_width(text: str) -> int:
    """How many COLUMNS *text* occupies in a monospace font.

    A CJK ideograph is one character and two columns wide. `textwrap` counts
    characters, so the Japanese and Chinese folder guide was wrapped at 94
    characters and rendered 156 columns — 43 % of every long line outside the
    paper, and on the printed card 156 × 1.905 mm is the full width of an A4
    sheet (#164).
    """
    import unicodedata

    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


#: Never START a line with these — a closing bracket or a full stop stranded at
#: the left margin reads as a typo. Never END a line with the openers. This is
#: "kinsoku shori" reduced to the two rules that matter for a folder diagram.
_NO_LINE_START = (
    "。、，．：；！？）」』】〉》〕｝］"      # CJK fullwidth — ，is the comma
    "—…～"                                 # dashes and ellipsis
    "!%),.:;?]}｡､･ﾞﾟ"                      # ASCII / halfwidth
)
_NO_LINE_END = "（「『【〈《〔｛([{"


def _wrap_display(text: str, width: int) -> list:
    """Wrap *text* to *width* COLUMNS, not characters.

    Falls straight through to `textwrap` when every character is narrow, so the
    eleven languages that use no wide characters are byte-identical **by
    construction** rather than by luck — the branch below is never entered for
    them.
    """
    import textwrap

    if _display_width(text) == len(text):
        return textwrap.wrap(text, width) or [""]

    lines: list = []
    line = ""
    for ch in text:
        if ch == " " and not line:
            continue                       # no leading space on a fresh line
        nxt = line + ch
        if _display_width(nxt) <= width:
            line = nxt
            continue
        # The character does not fit. Keep punctuation off the wrong edge:
        # pull the preceding character down with it rather than let this one
        # hang past the budget.
        if ch in _NO_LINE_START and line.strip():
            # Walk back past spaces to a REAL character. Pulling the space
            # down achieved nothing — `carry.lstrip(" ")` below throws it away
            # again and the punctuation still opens the line. Measured on the
            # Japanese guide: "…測定レポートです — どの reports…" wrapped so the
            # line began with the em dash.
            stripped = line.rstrip(" ")
            line, carry = stripped[:-1], stripped[-1] + ch
        elif line and line[-1] in _NO_LINE_END:
            line, carry = line[:-1], line[-1] + ch
        else:
            carry = ch
        if line:
            lines.append(line)
        line = carry.lstrip(" ")
    if line:
        lines.append(line)

    # FINAL PASS: no line may OPEN with punctuation that must not start one.
    # The single-pass rules above cannot always see it coming — when the space
    # before an em dash is the character that overflows, the line is closed on
    # the space and the dash then lands on a fresh, empty line with nothing to
    # pull back. Measured in the Chinese guide: "…就被保存下来" / "—「恢复已用
    # 色卡」…". Repairing afterwards catches every route, however it arose.
    for i in range(1, len(lines)):
        while lines[i] and lines[i][0] in _NO_LINE_START and len(lines[i - 1]) > 1:
            lines[i] = lines[i - 1][-1] + lines[i]
            lines[i - 1] = lines[i - 1][:-1].rstrip(" ")
    return lines or [""]


def tree_lines(text_width: int = 62) -> list:
    """The diagram as finished text lines: connectors, folder, explanation.

    Why the explanation is wrapped HERE rather than left to the renderer: in a
    table each row is as tall as its own wrapped text, so the ``│`` glyphs of
    consecutive rows do not meet and the vertical lines come out dashed. Wrapping
    the text ourselves and carrying the row's own connectors onto each
    continuation line keeps every line the same height, so the verticals run
    unbroken from a folder down to its last child — which is what makes it read
    as a diagram (Knut, #130 2026-07-29).
    """
    import textwrap
    rows = tree_rows()
    width = tree_text_column()
    # A continuation line keeps the levels that are still open, and drops this
    # row's own branch mark — the text belongs to the row above it, not to a new
    # entry.
    out = []
    for i, (prefix, name, meaning) in enumerate(rows):
        # THE LEVEL THIS ROW OPENS FOR ITS OWN CHILDREN COUNTS TOO.
        # The line above carried the levels already open ABOVE this row, but
        # not the one starting AT it — so a folder whose explanation ran to two
        # lines had a gap between its own connector and its first child's, and
        # the diagram read as dashed. Knut: *"the vertical lines going down
        # from some folder names… has an empty gap from the parent folder name
        # and down to its child folder name"* (#164), below `run1/` and
        # `verifications/`.
        #
        # Done for EVERY row that has children rather than only for long
        # explanations: a one-line explanation has no continuation line to draw
        # on, so the rule "every continuation carries every open level,
        # including the one this row opens" is total and needs no threshold.
        # A length threshold would make the lines appear and disappear with the
        # length of a TRANSLATION.
        if prefix:
            cont = prefix[:-len(_TREE_BRANCH)]
            cont += _TREE_PASS if prefix.endswith(_TREE_BRANCH) else _TREE_GAP
        else:
            # The root opens no level of its own above it. Appending a gap here
            # (as this used to) put the root's continuation three columns right
            # of where its children sit.
            cont = ""
        nxt = rows[i + 1][0] if i + 1 < len(rows) else ""
        if len(nxt) > len(prefix):          # the next row is this row's child
            cont += _TREE_PASS
        wrapped = _wrap_display(meaning, text_width)
        out.append((prefix + name).ljust(width) + wrapped[0])
        for extra in wrapped[1:]:
            out.append(cont.ljust(width) + extra)
    return out


def _folders():
    """The folder vocabulary: (folder, meaning) rows — the heart of the
    guide since #127. Six short explanations replace thirty file-by-file
    'safe to delete?' judgments."""
    return [
        ("runs/run1, run2 …", tr("One folder per profile build; you choose the "
                                 "current one under “Profile run”. The other "
                                 "runs are your history. Delete a whole runN if "
                                 "you do not need it.")),
        ("runs/runN/reports/", tr("Things ChromIQ tells you about your PROFILING work: quality-check reports, the re-measure list, and the dated measurement reports for the profile build.")),
        ("runs/runN/verifications/", tr("Checks of a FINISHED profile over time. "
                                        "The shared verification chart lives "
                                        "here, and each check gets its own dated "
                                        "sub-folder "
                                        "(verifications/2026-07-15_103000/ …) "
                                        "holding its measurement, its report, and "
                                        "(in a chart/ folder) a copy of the chart "
                                        "that check was measured with, so the "
                                        "results always stay tied to the sheet "
                                        "they came from. Kept apart from your "
                                        "profiling measurement, so the two never "
                                        "mix: this is what lets the Measurement "
                                        "Report trend how a profile holds up, or "
                                        "changes, month after month. Replacing "
                                        "the verification chart archives the old "
                                        "one to verifications/old/; your dated "
                                        "results stay where they are.")),
        ("runs/runN/exports/", tr("Files made for use in other programs: the "
                                  "i1Profiler patch set and the plain colour "
                                  "list.")),
        ("runs/runN/cache/", tr("Temporary working files from the tools. Always "
                                "safe to delete: ChromIQ can recreate "
                                "everything in here.")),
        ("runs/runN/reads/", tr("Your individual readings when you measure a chart more than once to average.")),
        ("cal/", tr("The optional printer-calibration target and its curves, "
                    "shared by every run of this project. A project can contain "
                    "this folder even when calibration options are switched off "
                    "in Preferences. Nothing is using it then: your charts and "
                    "profiles are built without it, and switching calibration "
                    "options back on makes it available again exactly as you "
                    "left it. Nothing needs deleting.")),
        ("cal/chart/", tr("A copy of the calibration chart exactly as it was printed, kept from the moment you start measuring it. “Restore Used Chart” puts this back, so you can reprint the sheet or read it again even after the chart has been regenerated.")),
        ("cal/old/", tr("Earlier calibrations. Once a calibration has been "
                        "measured, making a new calibration chart moves it here "
                        "into a folder named with the date rather than deleting "
                        "it, so an earlier .cal can always be read back. That "
                        "is also what printcal's “Re-calibrate” and “Verify” "
                        "modes compare against. A chart you never measured is "
                        "replaced instead, in the same way a profile run's "
                        "chart is. Each run also records which calibration it "
                        "was built with, so ChromIQ can tell you which of them "
                        "a given profile came from; runs made before ChromIQ "
                        "started recording that simply say it is unknown.")),
        ("cal/reports/", tr("The measurement reports of this project's calibration (Run type Calibration). “Delete Selected Report” moves one to cal/reports/old/<date>/.")),
        ("exports/", tr("Files made for other programs from the Tools menu (project-wide, not tied to one run).")),
        *_bw_folders(),
        ("runs/runN/verifications/<date>/reports/old/", tr("Earlier versions of that dated check's reports, each in a folder named with the moment it happened. An Update keeps the version it replaces here, and \u201cDelete Selected Report\u201d moves a report here rather than deleting it. A report of one date that an Update widened to more dates leaves its old file here too. The current report keeps its own name.")),
        ("compliance/  (in ChromIQ's settings folder, not in a project)", tr(
            "Your own ISO 12647-7 and 12647-8 limit values, if you typed them "
            "in: one file, iso12647.json. The section on standards, limits and "
            "reference data below says how it works.")),
        ("reference_sets/  (in ChromIQ's settings folder, not in a project)", tr(
            "Your own copies of printing-condition reference data. ChromIQ "
            "prefers them, set by set, over the eleven Fogra files it ships. "
            "More about them in the same section below.")),
    ]


def _bw_folders() -> list:
    """The places of the black and white mode, while that Beta is on."""
    from core.file_manager import TO_BE_PRINTED_DIRNAME
    from ui.dialogs.bw_mode_help import (where_the_other_one_is,
                                         where_the_profile_is)
    from workflow.bw_mode import support as bw_mode
    if not bw_mode.enabled():
        return []
    return [
        (TO_BE_PRINTED_DIRNAME + "/", tr(
            "The corrected copies of your pictures, ready to print in your "
            "printer's black and white mode (Tools > Prepare black and white "
            "pictures). They are your files: ChromIQ never changes, overwrites "
            "or deletes them by itself. If you delete the whole project, they "
            "go with it.")),
        ("runs/runN/greyscale.icc, greyscale.json", where_the_profile_is()),
        ("runs/runN/Black and white only.icc", where_the_other_one_is()),
    ]


def _features():
    """(feature, input files, output files) rows — Knut's "Files Relating to
    Features" table, so it's clear at a glance what each feature reads and
    writes. File names use “{name}” for the profile's name, like the rest of the
    guide."""
    return [
        (tr("Create Chart"),
         tr("Your settings (or a loaded patch set / preset)"),
         tr("{name}.ti1, {name}.ti2, {name}.channels.json, {name}_01.tif …; "
            "optional {name}.pdf; the exports/ sidecars")),
        (tr("Print Chart"),
         tr("{name}_01.tif … (the chart pages)"),
         tr("{name}.print.json, the print record (see below)")),
        (tr("Measure (profiling)"),
         tr("{name}.ti2 (+ {name}.channels.json for the preview)"),
         tr("{name}.ti3; reads/readN.ti3 when averaging; "
            "reports/report_*.json when a measurement report is saved; plus "
            "chart/, a copy of the chart this run was measured with, saved the "
            "moment the measurement starts")),
        (tr("Measure (verification)"),
         tr("{name}-verify.ti2 (the shared verification chart, printed through "
            "the profile)"),
         tr("verifications/<date>/{name}-verify.ti3 and its "
            "verifications/<date>/reports/report_*.json: one dated check, kept "
            "as history and never built into a profile; plus "
            "verifications/<date>/chart/, a copy of the chart that check was "
            "measured with, saved the moment the measurement starts")),
        (tr("Build Profile"),
         tr("{name}.ti3"),
         tr("{name}.icc; merged.ti3 / merged.icc and calibrated.icc when "
            "refinement / calibration are used")),
        (tr("Check & Refine"),
         tr("{name}.ti3 and {name}.icc"),
         # Knut, #182 5944210498 / 5950106034: outside a project the file
         # goes straight beside the measurement, and the cards say so.
         tr("reports/Quality_Check_N_{name}.txt, reports/Refine_Strips_N_{name}.txt")
         + " " + tr("(beside the measurement when it is not in a ChromIQ project)")
         # W review (beta 3): the 3D map is profcheck -w, which is THIS tab's
         # expert option, written beside the .ti3 it checked. Verify a
         # profile never asks for one.
         + "; " + tr("with \u201cCreate X3DOM 3D visualisation (-w)\u201d "
                     "ticked: a 3D difference map, {name}.x3d.html with "
                     "x3dom.css and x3dom.js, beside the measurement")),
        (tr("Create scanner or camera target"),
         tr("A measurement of the chart ({name}.ti3 or a reference .cie/i1Profiler file)"),
         tr("{name}.cht (recognition template) + {name}.cie (reference values)")),
        (tr("Build profile with scanner or camera"),
         tr("Your scan or photo images + the chart's {name}.cht and {name}.cie"),
         tr("The scanner/camera ICC profile; cache/ working copies + a -diag.tif")),
        (tr("Verify a profile (Tools)"),
         # 4.3.100: profcheck needs the chart printed unconverted, like a
         # profiling chart; a sheet printed through the profile is meaningless
         # here (tests/test_4400_verify_help_prints_like_a_profiling_chart.py)
         tr("{name}.icc and the measurement of a separate chart printed the "
            "same way as a profiling chart (with no profile), for example a "
            "verification {name}-verify.ti3 printed with “{raw}”").format(
                name="{name}", raw=tr("Raw — no profile")),
         tr("reports/Verify_Profile_N_{name}.txt")
         + " " + tr("(beside the measurement when it is not in a ChromIQ project)")),
        (tr("Verify against reference (Tools)"),
         tr("A profile / measurement and a reference"),
         tr("reports/Verify_Reference_N_{name}.txt") + " " + tr("(beside the measurement when it is not in a ChromIQ project)")),
        # #182 B1/B2/Q-B3 (4.3.3) and Knut 5950106034: the two Inspect tools
        # save, and where, is on the card.
        (tr("Inspect a measurement (Tools)"),
         tr("A measurement (.ti3), in a ChromIQ project or anywhere else"),
         # SHORT ON PURPOSE (W review, beta 3): the long first version cost
         # the printed card three US Letter sheets against A4 (15 / 18), the
         # A4 = Letter guarantee of tests/test_pdf_page_rules.py. The file
         # catalogue below says the rest.
         tr("Only when you press \u201cSave inspection\u2026\u201d: "
            "\u201cMeasurement inspection - {name} - <date and time>.txt\u201d, "
            "in the reports folder of what the measurement belongs to, or "
            "directly beside it outside a ChromIQ project. A folder you cannot "
            "write to is never offered.")),
        (tr("Inspect a profile (Tools)"),
         tr("A profile (.icc), in a ChromIQ project, in the system's profile "
            "folders or anywhere else"),
         tr("Only when you press \u201cSave inspection\u2026\u201d: "
            "\u201cProfile inspection - {name} - <date and time>.txt\u201d, "
            "filed by the same rule.")),
        (tr("i1Profiler export (Tools)"),
         tr("{name}.ti1 / {name}.ti2"),
         tr("exports/{name}-i1profiler.txt and .pxf")),
        (tr("Create Chart (Run type = Verification)"),
         tr("Your settings, or the run's profile when the chart is built From "
            "Profile Gamut"),
         tr("verifications/{name}-verify.ti1 / .ti2 / .cht / .channels.json / "
            "_01.tif …, the same chart files a profiling chart gets; plus "
            "verifications/{name}-verify.control-strip.json, which names the "
            "patches that stand in for a control strip; plus "
            "verifications/{name}-verify-reference.ti3 when the chart came "
            "From Profile Gamut")),
        (tr("Print Chart (the print record)"),
         tr("The chart's .ti2 and, when you print through a profile, that "
            "profile"),
         tr("{name}.print.json beside the chart, recording how that sheet was "
            "printed: "
            "through the profile or raw, with which rendering intent, by "
            "which route, and which profile file. Written for any chart you "
            "print; on a verification run the Measurement Report reads it so "
            "it can state how a check was produced rather than assuming it")),
        (tr("Measurement report (Tools)"),
         tr("The run's measurements ({name}.ti3, or each "
            "verifications/<date>/{name}-verify.ti3) with the chart's .ti2 "
            "beside them; a report you select, with the limit set and the "
            "other settings it was made with; and the chart's "
            ".control-strip.json where there is one"),
         tr("report_*.json in the reports folder that matches what the report "
            "covers, and a PDF beside it when you save one. Each report "
            "carries its own copy of the limits it was judged against, so it "
            "still reads correctly after the limits change")),
        (tr("Report limits (from the Measurement Report)"),
         tr("The limits of the report shown, and your own ISO values from "
            "compliance/iso12647.json when you have supplied them"),
         tr("Nothing into any report: a change is the report's own and is "
            "written when you press Generate report. Only the run's own "
            "default for new reports, when you choose one, goes into "
            "runs/runN/meta.json")),
        (tr("Reference values (from Report limits)"),
         tr("A file of ISO limit values you filled in, or a Fogra reference "
            "file (.txt or .zip) newer than the ones ChromIQ ships"),
         tr("compliance/iso12647.json, or a copy in reference_sets/ recorded "
            "in SUPPLIED.json. Nothing is written into your project")),
    ]


def turned_export_on() -> bool:
    """Whether the beta "turned" i1Profiler export is switched on
    (Preferences -> Beta). Read lazily, so importing this module stays
    Qt-free; any trouble reading it answers False, the 4.3.16 guide."""
    try:
        from core.settings import AppSettings
        return bool(AppSettings().get("i1profiler_turned_export", False))
    except Exception:  # noqa: BLE001 — the guide must never fail on a setting
        return False


#: Answers the folder of the project open in the app, or None. Set by the
#: main window (`set_open_project_root`); unset (tests, scripts) the guide
#: looks at no project.
_open_project_root = None


def set_open_project_root(resolver) -> None:
    """Tell the guide how to find the open project's folder: a callable
    that returns a Path or None (review 4.3.17 r3, NIT-1).

    A bound method (the main window's) is held WEAKLY (review 4.3.17 r4,
    NIT-5): the guide is a module and outlives every window, and a strong
    reference kept a closed MainWindow alive and still answering for the
    guide. Once its window is gone, or its Qt object deleted, the guide looks
    at no project, as it does when nothing was ever set."""
    global _open_project_root
    if resolver is None or not (hasattr(resolver, "__self__")
                                and hasattr(resolver, "__func__")):
        _open_project_root = resolver
        return
    import weakref
    ref = weakref.WeakMethod(resolver)

    def _resolve():
        method = ref()
        if method is None:
            return None
        try:
            from PyQt6 import sip
            if sip.isdeleted(method.__self__):
                return None
        except (ImportError, TypeError):
            pass
        return method()

    _open_project_root = _resolve


_TURNED_ORDER_TAIL = "-i1profiler-turned.json"
_NOT_A_CHART_FOLDER = {"old", "chart", "cache", "reports", "reads"}


def project_holds_turned_files(root) -> bool:
    """Whether the project folder *root* holds a turned i1Profiler export
    that is valid for its chart: an order file beside a chart, or in that
    chart's exports/, naming that chart's exact bytes (SHA-256). A stale order
    does not count. Archives (old/), stored charts (chart/) and scratch are
    not looked in. Never raises."""
    import os
    try:
        if root is None or not Path(root).is_dir():
            return False
        from workflow.i1profiler_turned import _order_in
        for here, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d not in _NOT_A_CHART_FOLDER
                       and not d.startswith(".")]
            for name in files:
                if not name.endswith(_TURNED_ORDER_TAIL):
                    continue
                stem = name[:-len(_TURNED_ORDER_TAIL)]
                folder = Path(here)
                chart_dir = (folder.parent if folder.name == "exports"
                             else folder)
                if _order_in(folder / name, chart_dir / f"{stem}.ti2"):
                    return True
    except Exception:  # noqa: BLE001 — the guide must never fail on a scan
        return False
    return False


def turned_rows_wanted(project_root=None) -> bool:
    """List the turned rows? Yes while the option is on, and also when the
    project (*project_root*, else the one open in the app) actually holds
    turned files valid for its chart: switched off later, they are still
    there and still pair a turned measurement (§I.14 point 2). Off and with
    none, no: the guide is exactly 4.3.16's."""
    if turned_export_on():
        return True
    if project_root is None and _open_project_root is not None:
        try:
            project_root = _open_project_root()
        except Exception:  # noqa: BLE001
            project_root = None
    return project_holds_turned_files(project_root)


def _turned_rows():
    """The exports/ rows of the beta turned i1Profiler export (Basti,
    2026-10-27: "let it list it when the option is on"). Listed while the
    option is on, or while the project holds such files (review 4.3.17 r3,
    NIT-1); otherwise the guide is exactly 4.3.16's."""
    return [
        ("{name}-i1profiler-turned-i1Pro2.txf / -i1Pro3.txf", "runs/runN/exports",
         tr("Beta, written only while “Also write an i1Profiler chart "
            "that matches the printed ChromIQ sheet” is on in "
            "Preferences, Beta. Two i1Profiler test-chart files, one for the "
            "i1Pro 2 and one for the i1Pro 3. With one of them, i1Profiler "
            "lays out its chart exactly like ChromIQ's printed sheet turned a "
            "quarter turn, with its clip border at the top, so you can measure "
            "the same print in i1Profiler as well. Load the one for your "
            "instrument on i1Profiler's Test Chart page; the note beside them "
            "says which way to turn the sheet and how, step by step. They are "
            "written only for a chart that qualifies: an RGB chart from "
            "ChromIQ's layout engine for the i1Pro, with every "
            "strip full, on any paper size, with patches 7 to 25 mm long "
            "along the strip (for the i1Pro 2 and the i1Pro 3 alike), and "
            "small enough for one i1Profiler page, which is at "
            "most 1270 mm tall: about 150 strips when they are 8 mm wide, "
            "about 100 when they are 12 mm wide.") + " " + tr(
            "Spacers between the patches may be at most 1 mm wide, and a "
            "strip at most 249 mm long from its first patch to its "
            "last."),
         tr("Create Chart (beta option)")),
        ("{name}-i1profiler-turned-how-to.txt", "runs/runN/exports",
         tr("The note that goes with those files. It says how to turn the "
            "printed sheet, which file to load in i1Profiler, which grid "
            "i1Profiler must then show, which i1Profiler row is which "
            "ChromIQ strip, and how to bring the measurement back into "
            "ChromIQ. For a chart that does not qualify it is the only file "
            "written, and it says why, with the real numbers. Read it before "
            "you measure in i1Profiler."),
         tr("Create Chart (beta option)")),
        ("{name}-i1profiler-turned.json", "runs/runN/exports",
         tr("The order file: which chart patch each entry of the i1Profiler "
            "patch list is, and a checksum of the exact chart it was made "
            "for. ChromIQ reads it when you import the i1Profiler "
            "measurement (the .mxf file, or a CGATS text export that includes "
            "the RGB values) on the Measure tab, to put every reading on its "
            "own patch. Leave it where it is and do not edit it while you "
            "still want to bring that measurement back. While it is there, "
            "ChromIQ accepts a measurement of this chart only if it carries "
            "device values. Duplicating the run, or making a new project from "
            "this chart's folder, copies these files with the chart. Creating "
            "the chart again with the option off removes them."),
         tr("Create Chart (beta option)")),
    ]


def _setting_on(key: str, default: bool = False) -> bool:
    """A Preferences switch, read lazily like `turned_export_on`; any trouble
    reading it answers False, the guide as it was."""
    try:
        from core.settings import AppSettings
        return bool(AppSettings().get(key, default))
    except Exception:  # noqa: BLE001 — the guide must never fail on a setting
        return False


def _dual_scan_on() -> bool:
    try:
        from core.settings import AppSettings
        from workflow.dual_scan.session import switched_on
        return switched_on(AppSettings())
    except Exception:  # noqa: BLE001 — the guide must never fail on a setting
        return False


def _instrument_beta_rows():
    """The files of the measurement conditions and of the instrument Betas,
    each listed only while its switch is on (Knut, 2026-12-01: the help cards
    must say where the files of each measure mode and instrument go). The
    i1Pro 2 dual scan is no Beta since 2026-12-28: its files are listed unless it
    is set to "Off"."""
    rows = []
    if _setting_on("i1pro3_conditions_beta", True) or _dual_scan_on():
        rows += [
            ("conditions/<number>-M1.ti3, <number>-M2.ti3", "runs/runN/conditions",
             tr("The same measurement in the two other conditions, from the "
                "dual scan of an i1Pro 2, or from an i1Pro 3. The number "
                "ties the two files to the readings of {name}.ti3. “Build "
                "from” in Build Profile chooses between them. Verifications "
                "keep theirs in runs/runN/verifications/conditions."),
             tr("Measure tab")),
            ("dual_scan/{name}.passes.json", "runs/runN/dual_scan",
             tr("i1Pro 2 dual scan only: the record of both passes of "
                "every strip, needed to continue the measurement. It holds no "
                "serial number."),
             tr("Measure tab")),
        ]
    from workflow.i1io.support import i1io_enabled
    if i1io_enabled():
        rows += [
            ("{name}.i1io.json", "runs/runN",
             tr("Beta. The side file of a chart for the X-Rite i1iO table: "
                "where every patch and every aiming mark lies on the sheet. "
                "The table cannot measure the chart without it, so keep it "
                "beside the chart."),
             tr("Create Chart (beta option)")),
            ("i1io-table/<date-time>/session.log …", "runs/runN/i1io-table",
             tr("Beta. One folder for every start of the i1iO table, with the "
                "table's raw readings and its session.log, the diagnostics "
                "file ChromIQ asks you to send if anything went wrong. Not "
                "in cache/, because the raw readings cannot be made "
                "again."),
             tr("Measure tab (beta option)")),
        ]
    from workflow.isis.support import isis_enabled
    if isis_enabled():
        rows += [
            ("{name}.isis.json", "runs/runN",
             tr("Beta. The side file of a chart for the X-Rite i1iSis: where "
                "everything lies on each page, the grid and the bar code "
                "text."),
             tr("Create Chart (beta option)")),
            ("{name}-i1profiler-isis.txf, -i1profiler-isis.order.json",
             "runs/runN/exports",
             tr("Beta. The chart for i1Profiler's Test Chart page, and the "
                "order file with which the IMPORT module pairs i1Profiler's "
                "measurement with the chart's patches."),
             tr("Create Chart (beta option)")),
            ("isis-raw-scans-*.json", "runs/runN/isis-scans",
             tr("Beta. What the i1iSis sent when ChromIQ measured with it: "
                "one file for every page, about 8 to 10 MB each. ChromIQ "
                "never deletes these files. If everything was read well, you "
                "may delete them. If something went wrong, please keep them, "
                "they help to find the cause."),
             tr("Measure tab (beta option)")),
        ]
    from workflow.barbieri.support import barbieri_enabled
    if barbieri_enabled():
        rows += [
            ("{name}.barbieri.json", "runs/runN",
             tr("Beta. The side file of a chart for the Barbieri Spectro "
                "100xy: every page's grid, the order in which the patches "
                "are read, and the check patches. The IMPORT module needs it "
                "to pair Spectro32's files with the chart."),
             tr("Create Chart (beta option)")),
        ]
    try:
        from workflow.fd9.support import fd9_enabled
        fd9 = fd9_enabled()
    except Exception:  # noqa: BLE001
        fd9 = False
    if fd9:
        rows += [
            ("fd9-sessions/<session>/", "runs/runN/fd9-sessions",
             tr("Beta. What the FD-9 sent during each start: what a Resume "
                "continues from, and what helps to find the cause if "
                "something went wrong. A session that saved nothing is "
                "removed, except the newest one."),
             tr("Measure tab (beta option)")),
        ]
    if _setting_on("ruler_check_beta"):
        rows += [
            ("ruler_diagnostics_*.json", "runs/runN/reports",
             tr("Beta, with the Ruler Check on. One file for every "
                "measurement session: the ruler data of each strip, to send "
                "to the project. Nothing personal is in it."),
             tr("Measure tab (beta option)")),
        ]
    if _setting_on("profile_engine_beta") and _setting_on(
            "profile_engine_colprof_comparison", default=True):
        rows += [
            ("colprof-comparison.icc", "runs/runN",
             tr("Beta, with the ChromIQ profile engine on. The profile "
                "ArgyllCMS's colprof builds from the same measurement, kept "
                "beside the engine's {name}.icc so you can compare the two. "
                "Nothing installs it by itself."),
             tr("Build Profile (beta option)")),
        ]
    return rows


def _rows(turned: "bool | None" = None):
    """Groups of (file, folder, description, origin) rows, grouped by where
    they live (folder-first since #127). Lazily built so the tr() calls run
    after the language is set.

    *turned*: list the beta turned i1Profiler files; ``None`` asks
    `turned_rows_wanted` (the setting, or the open project's files)."""
    if turned is None:
        turned = turned_rows_wanted()
    _exports = [
        ("{name}-colours.txt", "runs/runN/exports", tr("The chart's colours as a plain hex list "
                                                       "(RGB charts). You can paste it into the "
                                                       "“New patch set” window later."), tr("Create Chart (best-effort)")),
        ("{name}-i1profiler.txt / .pxf", "runs/runN/exports", tr(
            "The patch set in i1Profiler's formats, for measuring the chart in "
            "i1Profiler, for example with an i1iSis."), tr("Create Chart (best-effort)")),
    ]
    if turned:
        _exports += _turned_rows()
    from workflow.i1io.support import i1io_enabled
    if i1io_enabled():
        _exports += [
            ("{name}-sheet_01.tif, {name}-sheet_02.tif …", "runs/runN/exports",
             tr("The printable sheets of an i1iO chart whose paper is larger "
                "than the table. Print these, then cut them along the grey "
                "lines: the pieces you get are the pages of the chart. ChromIQ puts "
                "them together again whenever they are missing or do not fit "
                "the pieces. A verification chart keeps its own in "
                "verifications/exports, a calibration chart in cal/exports."),
             tr("Create Chart, Print Chart (beta option)")),
            ("{name}-sheets.json", "runs/runN/exports",
             tr("Which pieces stand on each of those sheets, and the checksums "
                "by which ChromIQ knows that a sheet fits its pieces. Always "
                "safe to delete."),
             tr("Create Chart, Print Chart (beta option)")),
        ]
    from workflow.isis.support import isis_enabled
    if isis_enabled():
        _exports += [
            ("{name}-sheet_01.tif, {name}-sheet_02.tif …", "runs/runN/exports",
             tr("The printable sheets of an i1iSis chart whose paper is wider "
                "or longer than the chosen model takes. Print these, then cut "
                "them along the thin grey lines: the pieces you get are the "
                "pages of the chart, fed into the i1iSis one after the other. "
                "ChromIQ makes these files again whenever they are missing "
                "or do not fit the pieces."),
             tr("Create Chart, Print Chart (beta option)")),
        ]
        if not i1io_enabled():
            _exports += [
                ("{name}-sheets.json", "runs/runN/exports",
                 tr("Which pieces stand on each of those sheets, and the "
                    "checksums by which ChromIQ knows that a sheet fits its "
                    "pieces. Always safe to delete."),
                 tr("Create Chart, Print Chart (beta option)")),
            ]
    beta_rows = _instrument_beta_rows()
    return [
        (tr("The three files that matter"), [
            ("{name}_01.tif, {name}_02.tif …", "runs/runN", tr("The printable chart pages. Print these."), tr("Create Chart")),
            ("{name}.ti3", "runs/runN", tr("Your measurements: the file the profile "
                                           "is built from. Keep it; any profile can "
                                           "be rebuilt later."), tr("Measure tab (on completion)")),
            ("{name}.icc", "runs/runN", tr("Your finished ICC profile: the file you "
                                           "install or share."), tr("Build Profile tab")),
        ]),
        (tr("The working files of a chart (run folder, top level)"), [
            ("{name}.ti1", "runs/runN", tr("The list of patch colours (the recipe, before it's laid out on paper)."), tr("Create Chart (targen / generators)")),
            ("{name}.ti2", "runs/runN", tr("The laid-out chart: which colour sits where. Measuring needs it."), tr("Create Chart")),
            ("{name}.channels.json", "runs/runN", tr("Records the ink channels. For a chart "
                                                     "from ChromIQ's layout engine it also "
                                                     "holds all its settings and the exact "
                                                     "place of every strip and patch, so that "
                                                     "reopening restores everything and the "
                                                     "Measure preview can show the arrow, the "
                                                     "split patches and the strip you click."), tr("Create Chart")),
            ("{name}.pdf", "runs/runN", tr("The chart as a vector PDF, only when "
                                           "“Also export a PDF” is ticked."), tr("Create Chart")),
            ("{name}.strips.json, {name}.ps", "runs/runN", tr("Only in some older projects: the place "
                                          "of every strip and patch (newer charts "
                                          "keep it in {name}.channels.json), and "
                                          "the chart as a PostScript file. ChromIQ "
                                          "prints from the page images and does not "
                                          "need the PostScript file."), tr("Create Chart")),
            ("{name}.cht / .cie", "runs/runN", tr("The recognition template + reference values for reading a scanned or photographed chart. They stay next to the chart so the scanner tool finds them."), tr("Create scanner/camera target")),
        ]),
        (tr("reports/: things ChromIQ tells you"), [
            ("Quality_Check_1_{name}.txt", "runs/runN/reports", tr(
                "A readable quality report: grade, explanation, worst strips, "
                "full output. Numbered so checks don't overwrite each other."), tr("Check & Refine")),
            ("Refine_Strips_N_{name}.txt", "runs/runN/reports", tr("The list of strips to re-measure after a check; the guided refinement reads it back."), tr("Check & Refine")),
            ("Verify_Profile_1_{name}.txt", "runs/runN/reports", tr(
                "A readable report from “Verify a profile”: verdict, scores, "
                "full output. Numbered so repeated checks keep a history."), tr("Verify a profile (Tools)")),
            ("Verify_Reference_1_{name}.txt", "runs/runN/reports", tr(
                "A readable report from “Verify against reference”: result "
                "summary and full output."), tr("Verify against reference (Tools)")),
            ("strip_diagnostics_*.json", "runs/runN/reports", tr(
                "Written when your instrument could not find the patches in a "
                "strip. It holds the brightness along that strip, to send to "
                "the project if strips keep being refused. Nothing personal is "
                "in it."), tr("Measure tab")),
            # #182 B1/B2 and Knut 5950106034 (2026-10-02).
            (tr("Measurement inspection") + " - {name} - <date_time>.txt", "runs/runN/reports", tr("Saved by Tools \u25b8 Inspect a measurement when you press \u201cSave inspection\u2026\u201d."), tr("Inspect a measurement (Tools)")),
            (tr("Profile inspection") + " - {name} - <date_time>.txt", "runs/runN/reports", tr("The text of Tools \u25b8 Inspect a profile, saved the same way. For a profile in the system's profile folders the save window opens in your ChromIQ folder."), tr("Inspect a profile (Tools)")),
            ("report_*.json", "runs/runN/reports", tr("Dated PROFILING measurement reports (accuracy & trends), saved automatically after each measurement (Preferences → Reports). The Measurement Report tool reads these back (it builds its figures from the run's .ti3, needs the chart's .ti2 beside it for the ΔE, and reads the instrument name from the .ti3) and plots how the printer changes over time. Verification checks keep their own report points under verifications/<date>/reports/, gathered separately."), tr("Measure tab")),
            # K25 (Knut, 2026-09-23, Q6): *"Yes"* to rows for the saved
            # reports in the two shared folders, not only their PDFs.
            ("report_*.json", "runs/runN/verifications/reports", tr("A saved measurement report that covers SEVERAL dated checks of this run, made with “Generate report”. This one file is the whole report: which checks it covers, its report type, what it was judged against and each check's result in it. Nothing is written into the dates' own folders; each date's own report there is the one ChromIQ wrote after it was measured. “Delete Selected Report” moves this file to runs/runN/verifications/old/<date>/."), tr("Measurement Report tool")),
            # #182 beta 39 (Knut 5794078008): a calibration's reports.
            ("report_*.json", "cal/reports", tr("A saved report of this project's calibration (Run type Calibration)."), tr("Measure tab, Measurement Report tool")),
            ("report_*.json", "reports (project folder)", tr("A saved measurement report that covers measurements of SEVERAL profile runs of this project, for example checks of run1 and run2, or the profiling sheets of both. “Delete Selected Report” moves this file to old/<date>/ in the project folder. A report across projects is kept in the reports folder beside them, or in your ChromIQ folder's when they are not side by side."), tr("Measurement Report tool")),
            # Knut asked where the four-way rule belongs, and suggested here
            # rather than in the hierarchy — *"maybe under the Measurement
            # Report function's files and folders?"* (#130, 2026-07-30). He is
            # right: the diagram should show the folders, and the rule for
            # choosing between them belongs with the tool that applies it.
            ("<report title> - <date_time>.pdf", "reports/ (the one that matches the "
                                                 "report's scope)", tr("A printable PDF of a measurement report, written when you press “Save report as PDF”. Its name is the report's own title, which you set in Preferences → Reports, followed by the moment it was written. It is filed with whatever the report covers, whichever window it was made in, so a report always sits beside the measurements it describes: ONE PROFILING RUN goes in that run's reports folder (runs/runN/reports/). ONE DATED CHECK goes in that date's own folder (runs/runN/verifications/<date>/reports/). SEVERAL CHECKS OF ONE RUN (the trend across dates) go in runs/runN/verifications/reports/. SEVERAL RUNS, or the whole profile, go in the project's own reports folder next to runs/. A CALIBRATION goes in cal/reports/. SEVERAL PROJECTS go in the reports folder beside them, or in your ChromIQ folder's when they are not side by side. A file from outside a project gets a reports folder beside it."), tr("Measurement Report tool")),
        ]),
        (tr("exports/: files for other programs"), _exports),
        (tr("cache/: temporary tool files (always safe to delete)"), [
            ("*-patchbox.cht, *-sample.cht", "runs/runN/cache", tr("Prepared working copies of the recognition template the scanner tool reads instead of your original."), tr("Scanner/camera profiling")),
            ("*-diag.tif", "runs/runN/cache", tr("A diagnostic image showing where the "
                                                 "tool found each patch, handy if "
                                                 "recognition went wrong."), tr("Scanner/camera profiling")),
        ]),
        (tr("Measuring, refining and verification"), [
            ("reads/read1.ti3, read2.ti3 …", "runs/runN/reads", tr("Individual readings when you use “Measure again to average”; averaged back into {name}.ti3 when you finish."), tr("Measure tab")),
            # #182 K4 (Knut 5959352118, approved by Sebastian 5959447807).
            ("{name}.confirmed.json", "runs/runN", tr("The patches confirmed as real (yellow outlines), so the preview shows them again after the measurement and on resuming. Ignored if the measurement changes."), tr("Measure tab")),
            ("preconditioning.ti3 / .icc", "runs/runN", tr("Copies of a previous run's measurement + profile, used to aim the next chart better."), tr("Refine")),
            ("merged.ti3 / merged.icc", "runs/runN", tr("The build-time merge of your new measurement with the pre-conditioning one. The installed profile still gets the clean {name}.icc name."), tr("Build Profile (refinement)")),
            ("calibrated.icc", "runs/runN", tr("Your profile with the calibration put "
                                               "into it (Apply Calibration), when you "
                                               "work with a calibration."), tr("Build Profile")),
            ("{name}.x3d.html + x3dom.css / x3dom.js", "runs/runN", tr("The 3D difference map Check & Refine writes when \u201cCreate X3DOM 3D visualisation (-w)\u201d is ticked, next to the measurement it checked (the three files reference each other)."), tr("Check & Refine")),
        ]),
        (tr("Verification runs: checking a finished profile over time"), [
            ("{name}-verify.ti1 / .ti2 / .cht …", "runs/runN/verifications", tr(
                "The shared verification chart for this profile, usually "
                "smaller than the profiling chart (one page is plenty). You "
                "make it once on the Create Chart tab with Run type = "
                "Verification, and every future check reuses it, so results "
                "always compare like with like."), tr("Create Chart (Run type = Verification)")),
            ("{name}.ti1 / .ti2 / .channels.json …", "runs/runN/chart", tr(
                "A copy of the chart this profile run was measured with, kept "
                "so the measurement always describes a chart you still have. "
                "ChromIQ saves it automatically the moment a measurement "
                "starts. If you later change or re-create the chart, the "
                "“Restore Used Chart” button beside the Profile run brings this "
                "one back: your measurement is never touched. Only the chart's "
                "own files are copied, never the measurement, the profile or "
                "ChromIQ's own book-keeping."), tr("Measure tab (Run type = Profiling)")),
            ("{name}-verify.ti1 / .ti2 / .channels.json …", "runs/runN/verifications/<date>/chart", tr(
                "A copy of the verification chart this dated check was measured "
                "with, kept so the results always describe a chart you still "
                "have. ChromIQ saves it automatically the moment a verification "
                "measurement starts. If you later change the verification "
                "chart, the “Restore Used Chart” button beside the Verification "
                "date puts this one back: your measurements are never touched. "
                "Page images are rebuilt from these files, and are stored here "
                "as well when the chart carries no layout recipe to rebuild "
                "them from."), tr("Measure tab (Run type = Verification)")),
            ("Quality_Check_N_{name}-verify.txt, Refine_Strips_N_{name}-verify.txt", "runs/runN/verifications/<date>/reports", tr("Check & Refine's report on that dated check (Run type Verification) and its list of strips to re-read. Numbered so checks don't overwrite each other."), tr("Check & Refine (Run type = Verification)")),
            ("{name}-verify.ti3", "runs/runN/verifications/<date>", tr(
                "One dated verification measurement: the "
                "verification chart printed THROUGH the "
                "profile (ChromIQ does this for you) and "
                "measured, to see how accurate the "
                "profile still is. Each check lands in "
                "its own date-stamped folder, so nothing "
                "is overwritten. ChromIQ keeps it apart, "
                "so it never builds a profile and never "
                "mixes with your profiling measurement."), tr("Measure tab (Run type = Verification)")),
            ("{name}-verify.control-strip.json", "runs/runN/verifications", tr("The chart's own declaration of which patches stand in for a printing control strip, written beside the chart the moment a verification chart is generated. It is what lets a report fill the three control-strip rows of its limit set instead of marking them N-A, and it is written ONLY beside a verification chart, never beside a profiling one. It travels into each dated check's chart/ copy, comes back with “Restore Used Chart”, and is archived and deleted with the chart it belongs to."), tr("Create Chart (Run type = Verification)")),
            ("{name}-verify-reference.ti3", "runs/runN/verifications", tr("The colours this chart is SUPPOSED to be, written when the chart was built From Profile Gamut. Its presence is what tells ChromIQ the patches were already converted through the profile at build time, which is why such a chart prints Raw, and it is the yardstick the report measures against."), tr("Create Chart (From Profile Gamut)")),
            ("{name}-verify.print.json", "runs/runN/verifications", tr("How that sheet was printed: through the profile or raw, with which rendering intent, by which route, and which profile file. ChromIQ writes one beside any chart you print, and on a verification run the Measurement Report reads it so that it can state how a check was produced rather than assuming it. A dated check keeps its own copy in that date's chart/ folder."), tr("Print Chart")),
            ("report_*.json", "runs/runN/verifications/<date>/reports", tr("The accuracy report for that one dated check. The Measurement Report tool trends the checks of a verification run over time, entirely separately from the profiling measurement above, so you can watch a profile hold up, or change, month after month."), tr("Measure tab (Run type = Verification)")),
        ]),
        *([(tr("Measurement conditions and instrument Betas"), beta_rows)]
          if beta_rows else []),
        (tr("Standards, limits and reference data, outside your projects"), [
            ("iso12647.json", "compliance/ (ChromIQ's settings folder)", tr("Your own ISO 12647-7 and 12647-8 limit values, if you hold a copy of the standards and typed them in. A number in it takes the place of the value ChromIQ ships for that row; a row that standard puts no limit on reads “–” in the Report limits table, and the file does not change that. Put it in place from the Report limits window, under “Reference values…”, which also writes you an empty template to fill in. Deleting it puts back what ChromIQ ships and changes nothing else."), tr("Reference values window")),
            ("FOGRA39 … FOGRA60, SOURCE.json", "(inside the ChromIQ application)", tr(
                "The eleven Fogra reference sets ChromIQ ships, named "
                "FOGRA39_MW3_Subset.txt through FOGRA60_MW3_Subset.txt: tables "
                "of the colours a named printing condition aims for. "
                "SOURCE.json records where each one came from, the terms it "
                "travels under, and its checksum, with which ChromIQ checks "
                "that the file is unchanged. These are reference data, not "
                "limits: a reference says what a colour should BE, a limit set "
                "says how far off it may be."), tr("Bundled with ChromIQ")),
            ("FOGRAxx.txt, SUPPLIED.json", "reference_sets/ (ChromIQ's settings folder)", tr("Your own copies of reference data, which ChromIQ prefers over the shipped ones, set by set. It stores each file under its own name for the set rather than the name of the file you picked, and SUPPLIED.json records where it came from, when, and its checksum. This is how a set published after your copy of ChromIQ reaches it without waiting for an update. “Stop using it” removes ChromIQ's copy; your original download is never touched."), tr("Reference values window")),
        ]),
        (tr("Project-level files and folders"), [
            ("project.json", "(project root)", tr("ChromIQ's manifest: current run + run history. Please don't edit."), tr("Created on first use")),
            ("meta.json", "runs/runN", tr("Remembers the run's settings so reopening restores them."), tr("Each run")),
            ("cal/{name}-cal.*", "cal", tr("The calibration chart, its measurement (-cal.ti3) and curves (-cal.cal); the chart's own exports live in cal/exports."), tr("Calibration workflow")),
            ("exports/{name}-i1profiler.*", "exports", tr("i1Profiler exports made from the Tools menu."), tr("Tools menu")),
            ("Where are my files.txt", "(project root)", tr("This guide as a text file, written again "
                                                            "when you rename the project. Edit or "
                                                            "delete it freely."), tr("Created on first use")),
            ("scanner-test-targets/", "(output folder)", tr("Next to your projects: every standard "
                                                            "scanner target's layout file (.cht), "
                                                            "yours to inspect or tweak. ChromIQ "
                                                            "prefers the files here over its built-in "
                                                            "copies, puts missing ones back, and "
                                                            "never overwrites your edits. Demo scans "
                                                            "land here too."), tr("Scanner/camera profiling")),
        ]),
    ]


def file_guide_html(tree_text_width: int = 62, *,
                    turned: "bool | None" = None) -> str:
    """Rich-text (HTML) table for the Welcome/Help card (Knut).

    *tree_text_width* is how many characters of explanation each row of the
    folder diagram carries before it wraps. The default suits the Help card and
    an A4 page alike; a page NARROWER than that (A5, A6) asks for fewer, because
    the diagram is a ``<pre>`` and cannot reflow — past the page edge it is
    simply cut off, which is what happened to the right-hand column of every row
    before the printed document was paginated properly (#164, Knut).
    """
    def esc(s: str) -> str:
        return html.escape(s)

    parts = [f"<p>{esc(_intro())}</p>"]
    # An empty line of air after every section headline (Basti). Qt's rich-text
    # engine collapses a <p> bottom margin against a following <table>, so the
    # blank line is an explicit small spacer paragraph instead.
    spacer = "<p style='font-size:5px; margin:0'>&nbsp;</p>"

    # Section 1 — "Project File Structure": the folder hierarchy as a diagram
    # (Knut, #130 2026-07-29). The connector column is monospace and
    # pre-formatted, which is what keeps every level aligned under the one
    # above; a proportional font would stagger them.
    parts.append(f"<p style='margin:16px 0 0; font-size:15px'><b>"
                 f"{esc(tr('Project File Structure'))}</b></p>")
    parts.append(spacer)
    _lead = tr("Every folder a project can contain, and what lives in it. "
               "“{name}” stands for your profile's name.")
    parts.append(f"<p style='margin:0 0 6px'>{esc(_lead)}</p>")
    parts.append(
        f"<pre style=\"font-family:{_MONO}; font-size:12px; margin:2px 0 0; "
        f"line-height:100%\">"
        + esc("\n".join(tree_lines(tree_text_width)))
        + "</pre>")

    # Section 2 — "Files Relating to Features": what each feature reads/writes.
    parts.append(f"<p style='margin:20px 0 0; font-size:15px'><b>"
                 f"{esc(tr('Files Relating to Features'))}</b></p>")
    parts.append(spacer)
    parts.append("<table cellspacing='0' cellpadding='4' width='100%' "
                 "style='border-collapse:collapse'>")
    parts.append(
        "<tr style='color:#888'>"
        f"<th align='left'>{esc(tr('Feature'))}</th>"
        f"<th align='left'>{esc(tr('Input Files'))}</th>"
        f"<th align='left'>{esc(tr('Output Files'))}</th></tr>")
    for feat, ins, outs in _features():
        parts.append(
            "<tr>"
            f"<td valign='top'>{esc(feat)}</td>"
            f"<td valign='top'>{esc(ins)}</td>"
            f"<td valign='top'>{esc(outs)}</td></tr>")
    parts.append("</table>")

    # Section 2 — "All File Types and Their Use": the folder map + file detail.
    parts.append(f"<p style='margin:20px 0 0; font-size:15px'><b>"
                 f"{esc(tr('All File Types and Their Use'))}</b></p>")
    parts.append(spacer)
    parts.append(f"<p style='margin:14px 0 0'><b>{esc(tr('What the folders mean'))}</b></p>")
    parts.append(spacer)
    parts.append("<table cellspacing='0' cellpadding='4' width='100%' "
                 "style='border-collapse:collapse'>")
    parts.append(
        "<tr style='color:#888'>"
        f"<th align='left'>{esc(tr('Folder'))}</th>"
        f"<th align='left'>{esc(tr('What it is'))}</th></tr>")
    for folder, meaning in _folders():
        parts.append(
            "<tr>"
            f"<td valign='top'><code>{esc(folder)}</code></td>"
            f"<td valign='top'>{esc(meaning)}</td></tr>")
    parts.append("</table>")
    for title, rows in _rows(turned):
        parts.append(f"<p style='margin:14px 0 0'><b>{esc(title)}</b></p>")
        parts.append(spacer)
        parts.append("<table cellspacing='0' cellpadding='4' width='100%' "
                     "style='border-collapse:collapse'>")
        parts.append(
            "<tr style='color:#888'>"
            f"<th align='left'>{esc(tr('File'))}</th>"
            f"<th align='left'>{esc(tr('Folder'))}</th>"
            f"<th align='left'>{esc(tr('What it is'))}</th>"
            f"<th align='left'>{esc(tr('Created by'))}</th></tr>")
        for f, folder, desc, origin in rows:
            parts.append(
                "<tr>"
                f"<td valign='top'><code>{esc(f)}</code></td>"
                f"<td valign='top'>{esc(folder)}</td>"
                f"<td valign='top'>{esc(desc)}</td>"
                f"<td valign='top'>{esc(origin)}</td></tr>")
        parts.append("</table>")
    parts.append(f"<p style='margin-top:14px'>{esc(_outro())}</p>")
    return "".join(parts)


def file_guide_body(*, turned: "bool | None" = None) -> str:
    """Plain-text version for the ``Where are my files.txt`` sidecar.
    *turned* as in `_rows`."""
    lines = [_intro(), ""]
    # The same hierarchy as the card, and here it is even simpler: a text file
    # is already monospace, so the tree needs no markup at all (#130, Knut).
    lines.append("=== " + tr("Project File Structure").upper() + " ===")
    lines.append("")
    # Exactly the same drawn lines as the card — one source, so the two can
    # never disagree about the folder layout.
    lines.extend(tree_lines())
    lines.append("")
    lines.append("=== " + tr("Files Relating to Features").upper() + " ===")
    lines.append("")
    for feat, ins, outs in _features():
        lines.append(f"  • {feat}")
        lines.append(f"      {tr('Input Files')}:  {ins}")
        lines.append(f"      {tr('Output Files')}: {outs}")
    lines.append("")
    lines.append("=== " + tr("All File Types and Their Use").upper() + " ===")
    lines.append("")
    lines.append(tr("What the folders mean").upper())
    lines.append("")
    for folder, meaning in _folders():
        lines.append(f"  • {folder}")
        lines.append(f"      {meaning}")
    lines.append("")
    for title, rows in _rows(turned):
        lines.append(title.upper())
        lines.append("")
        for f, folder, desc, origin in rows:
            lines.append(f"  • {f}  [{folder}]")
            lines.append(f"      {desc}")
            lines.append(f"      Created by: {origin}")
        lines.append("")
    lines.append(_outro())
    return "\n".join(lines)
