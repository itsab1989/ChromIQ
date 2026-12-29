#!/usr/bin/env python3
"""Build the ONE demo package attached to every ChromIQ release (#182 K29).

Knut, #182, 5795310999 (2026-09-23): *"Create a bigger demo project package
that attacks all thresholds, metrics, requirement, output behaviour and
messages and functionality, from more angles of attack, so that none of these
things are only tested against one way of thinking, but rather multiple ways.
Use these demo projects in tests, but also release for download at release of
app. Try to use available paper data as part of the simulation data to make it
more realistic."*

What it builds, into ``<parent>/ChromIQ-Demo-Projects_v<APP_VERSION>/``:

* every project of `make_report_limit_demos` (its ``PROJECTS``, the
  report-folder, calibration and rename seeds, the demo chart presets), which
  includes the K29 angle projects (Paper-Classes, Border-Values, Second-Route,
  Renamed);
* ``Report-Limits-Evenness`` (`make_evenness_demo`) and
  ``Report-Notes-Every-Reason`` (`make_notes_demo`), which until K29 were in
  no release asset at all;
* ``Report-Limits-Every-Metric`` (`make_every_metric_demo`, K40-3): one FROM
  PROFILE GAMUT chart that answers every metric, the two repeatability
  metrics included, passed on two dates and failed on a third;
* ONE ``README.txt``, and ``COVERAGE.md`` / ``coverage-matrix.json``: every
  rule of the spec index, every metric row, threshold, verdict word, N-A
  reason, report type, run type, report location, message and help-worthy
  behaviour, with the projects that exercise it, COMPUTED from the saved
  reports of the built package (never from the plan).

Run it::

    python scripts/make_release_demo_package.py [PARENT] [--zip]
    python scripts/make_release_demo_package.py --verify <folder or .zip>

``--zip`` writes ``ChromIQ-Demo-Projects_v<APP_VERSION>.zip`` beside the
folder. ``--verify`` checks a built package and changes nothing: every project
present, every design matched, every measurable row exercised from two angles
each way, every spec-index rule mapped, and no path of the build machine left
in any file.

The release step (not done by this script)::

    python scripts/make_release_demo_package.py dist --zip
    python scripts/make_release_demo_package.py --verify dist/ChromIQ-Demo-Projects_v<ver>.zip
    gh release upload v<ver> dist/ChromIQ-Demo-Projects_v<ver>.zip
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import tempfile
import zipfile
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(HERE))

SPEC = REPO / "docs" / "design" / "measurement_report_limits.md"

#: The neutral place every build path is rewritten to. A saved report records
#: the absolute folder of each measurement it covers, so a package built on a
#: developer's Desktop would carry that developer's home folder into a public
#: download. The app matches a report's measurements from the project down
#: (`measurement_report.project_relative`, `_named_coverage_key`), which is
#: exactly what a user who unzips the package anywhere relies on, so every
#: project in the package is a MOVED project for everyone, the builder too.
NEUTRAL_PREFIX = "/ChromIQ-demo-build"

#: Text files the rewrite and the leak check read. Page TIFFs, profiles and
#: PDFs are never scanned; nothing in them records a folder.
TEXT_SUFFIXES = {".json", ".txt", ".md", ".ini", ".ti1", ".ti2", ".ti3",
                 ".cht", ".cie", ".ps", ".eps", ".csv"}


def app_version() -> str:
    from core.version import APP_VERSION
    return APP_VERSION


def root_name(version: "str | None" = None) -> str:
    return f"ChromIQ-Demo-Projects_v{version or app_version()}"


def zip_name(version: "str | None" = None) -> str:
    return root_name(version) + ".zip"


def _gen():
    import make_report_limit_demos as g
    return g


# ---------------------------------------------------------------------------
# The spec index, and what demonstrates each ruling
# ---------------------------------------------------------------------------
def spec_index_rows(spec: Path = SPEC) -> "list[dict]":
    """Every row of the index table at the top of the design record, read from
    the document itself so a ruling added tomorrow is a row this package must
    answer for."""
    rows: "list[dict]" = []
    in_table = False
    for line in spec.read_text(encoding="utf-8").splitlines():
        if line.startswith("| section | subject"):
            in_table = True
            continue
        if in_table:
            if not line.startswith("|"):
                if rows:
                    break
                continue
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) < 4 or set(cells[0]) <= {"-", " "}:
                continue
            rows.append({"section": cells[0], "subject": cells[1],
                         "ruling": cells[2], "status": cells[3]})
    return rows


def is_superseded(row: dict) -> bool:
    return row["status"].lower().startswith("superseded") or (
        "NOT confirmed; superseded" in row["status"])


#: (section, a phrase of the subject, [demonstrations]). A demonstration is
#: "<project>/<run>: what to do there". Hand-written, because which project
#: shows a ruling is a design decision; checked, because `rule_map` fails on
#: any live index row this list does not answer, and on any project named here
#: that the package does not contain.
RULE_DEMOS: "list[tuple[str, str, list[str]]]" = [
    ("§11", "This report covers n of the total", [
        "Report-Limits-Report-Folders/run1: the report of ALL dates covers 3 of 3",
        "Report-Limits-Threshold-Series/run1: tick 4 of the 11 dates and Generate",
    ]),
    ("§13.8", "Generate asks about a selected report even when nothing changed", [
        "Report-Limits-Report-Types/run1: select a saved report, change nothing, Generate (M-REPORT-UNCHANGED-UPDATE-OR-NEW)",
        "Report-Limits-Paper-Classes/run2: the same on a Colour summary",
    ]),
    ("§13.8", "An Update re-creates a report by today's rules", [
        "Report-Limits-Report-Folders/run2: the second date's report saved by an older ChromIQ, Update it",
        "Report-Notes-Every-Reason/run6: the two older report shapes, Update them",
    ]),
    ("§13.9", "A report that judges nothing keeps every ticked measurement", [
        "Report-Limits-Report-Types/run7: Grey and tone check on a chart with no grey ramp",
        "Report-Limits-Border-Conditions/run3: move Report-Limits-Border-Conditions.icc out of runs/run3 and delete both dates' reports/ folders (no profile can be read), then New report…, both dates, ISO 12647-7:2016 values: a raw sheet that judges nothing (K60: under ChromIQ default its repeatability rows are judged, under ISO 12647-7 with its profile its paper and solid rows)",
    ]),
    ("§13.9", "One report, one limit set, applied to every measurement it includes", [
        "Report-Limits-Report-Folders/run1+run2: the report across both runs",
        "Report-Limits-Renamed/run1 + Report-Limits-Paper-Classes/run1: the report across two projects",
        "Report-Limits-Every-Limit-Set/run1 + Report-Limits-Second-Route/run1: one set, two charts",
    ]),
    ("§13.10", "Report types by run type; the automatic report follows", [
        "every run's profiling sheet: a Printing record only",
        "Report-Limits-Report-Types/run1..run7: every verification type",
    ]),
    ("§13.10", "The report type can be chosen with two runs' measurements added", [
        "Report-Limits-Report-Folders/run1: add run2's measurements, change the type",
    ]),
    ("§13.10", "Counts and list hold only the types the run type allows", [
        "Report-Limits-Report-Types/run1: four types saved, the bar decides which are counted",
        "Report-Limits-Report-Folders/run1: three verification types and the profiling record",
    ]),
    ("§13.10", "The profile bar's Run type decides", [
        "Report-Limits-Report-Types/run1: switch the bar between Profiling and Verification",
        "Report-Limits-Report-Folders (Calibration options on): Run type Calibration",
    ]),
    ("§13.11", "Where a report lives, and which folders the list reads", [
        "Report-Limits-Report-Folders: every location (date, run, project, pack reports/, cal/reports)",
        "Report-Limits-Renamed: a report in the pack's reports/ under a former project name",
    ]),
    ("§13.11", "Update moves an older report into the new place", [
        "Report-Limits-Report-Folders/run1: the LEGACY report of two dates",
        "Report-Limits-Report-Folders/run1: the DELETED report (moved to old/, nothing left in the dates)",
    ]),
    ("§13.11", "\"Save report as PDF\" opens the report's own reports/ folder", [
        "Report-Limits-Report-Folders/run1: a one-date and an all-dates report",
        "Report-Limits-Paper-Classes/run1: a one-date report",
    ]),
    ("§13.11", "A new report's PDF name carries that report's own time", [
        "Report-Limits-Report-Folders/run1: the all-dates report of 2026-12-21 09:00",
        "Report-Limits-Border-Values/run1: any of the three dates",
    ]),
    ("§13.12", "\"Report shown\" grouped by run and by project", [
        "Report-Limits-Report-Folders + Report-Limits-Report-Folders-Second",
        "Report-Limits-Renamed + Report-Limits-Paper-Classes",
    ]),
    ("§14", "A ChromIQ set never carries a \"recommended\" note", [
        "Report-Limits-Set-Compare/run1..run3: the three ChromIQ sets on one measurement",
    ]),
    ("§14", "The ISO COND cap is retired", [
        "Report-Limits-Custom-Columns/run1+run2: the two Custom columns and their caveat",
        "Report-Limits-Paper-Classes/run4: Custom ISO 12647-7 on office paper",
    ]),
    ("§16", "Evenness: method, noise guard", [
        "Report-Limits-Evenness/run1: even, a change across the strips, blotch, noisy",
        "Report-Limits-Evenness/run8: the same four through relative colorimetric",
        # K61 (Knut, #182 5851645723): the noise guard's own line
        "Report-Limits-Evenness/run10: the sheet's own noise just over and just under both limits (1.53 / 1.47, 1.03 / 0.97)",
        "Report-Limits-Evenness/run9: Knut's 648-patch page as a typical print, judged against ChromIQ default, too noisy against ISO 12647-7:2016 values",
    ]),
    ("§16", "9 by 9 stays the minimum grid", [
        "Report-Limits-Evenness/run2: 7 strips on the page",
        "Report-Notes-Every-Reason/run1: a 3 by 5 page",
    ]),
    ("§16.5", "E1 a page under 9 by 9 is left out", [
        "Report-Limits-Evenness/run2", "Report-Notes-Every-Reason/run5",
    ]),
    ("§16.5", "E3 all three ChromIQ sets carry 1.5 / 1.0", [
        "Report-Limits-Evenness/run1: the change across the strips crosses 1.5, the blotch crosses 1.0",
    ]),
    ("§16.5", "E4 the evenness rows decide a preset's star (K51, §45.3)", [
        "Create Chart presets (verification demos): the presets window",
    ]),
    ("§16.5", "E5 / E6 Custom columns 1.5 / 1.0", [
        "Report-Limits-Custom-Columns/run1+run2: the evenness rows' limits",
    ]),
    ("§16.5", "E7 1.0 on the from-the-mean row", [
        "Report-Limits-Evenness/run1: the blotch date",
    ]),
    ("§16.6", "E2 page coverage at 60 %", [
        "Report-Limits-Evenness/run4: 68 % covered, judged",
        "Report-Limits-Evenness/run6: 37 % covered, N-A",
    ]),
    # 4.3.10 (Basti, 2026-10-23): the area floor replaced by the block's
    # spread; the same two runs, now read by their width and height.
    ("§16.6", "E2 replaced: the patch block's SPREAD", [
        "Report-Limits-Evenness/run4: 85 % of the width and 81 % of the height, judged",
        "Report-Limits-Evenness/run6: the left half of the page, 46 % of the width, N-A",
    ]),
    ("§16.6", "E4 the i1Pro 3 Plus 11 by 14 presets", [
        "Report-Limits-Evenness/run5: two pages, judged",
        "Report-Limits-Evenness/run7: one page, too noisy",
    ]),
    ("§21.1", "E8 evenness always judged in absolute Lab", [
        "Report-Limits-Evenness/run8: printed relative colorimetric on a real paper",
    ]),
    ("§21.2", "B8-483 the grey ramp's required steps", [
        # K31 (§26.5): a From Profile Gamut run's grey steps are its neutral
        # aims now, so it no longer reads grey_steps_bunched; the device rule
        # is shown on the ordinary charts and the notes demo.
        "Report-Limits-Threshold-Series/run1: an evenly spaced device grey ramp, judged",
        "Report-Notes-Every-Reason/run2: ramps that stop short of white and of black",
    ]),
    ("§21.3", "R2 the pre-flight widened", [
        "Report-Limits-Evenness/run3: nothing measured yet, open the Measure tab as a verification",
    ]),
    ("§21.4", "A report deleted across projects goes to", [
        "the pack's reports/: delete a report across two projects",
        "Report-Limits-Renamed: delete its report across projects",
    ]),
    ("§22", "K28: the judged figures on the one-page summary", [
        "Report-Limits-Report-Types/run1: the one-page summary's judged figures",
        "Report-Limits-Strip-And-Gamut/run4: a split sheet, the within-gamut sentence",
        "Report-Limits-Threshold-Series/run1: a set with \"–\" rows, and the For information heading",
        "Report-Limits-Renamed: a report across projects, the several-projects Run description",
        "Report-Notes-Every-Reason: B8-845's texts",
    ]),
    ("§24", "K30: every loaded report can be generated again", [
        "Report-Limits-Report-Folders, Run type Calibration: opens on All cals; Generate asks; Update renames it Multiple cals",
        "Report-Limits-Report-Folders/run1 + run2: Edit limits… edits the report's own limits",
        "Report-Limits-Report-Folders-Second moved into a sub-folder: a report of both projects goes to the ChromIQ folder's reports/",
        "Report-Limits-Report-Types, Run type Calibration: the calibration title and Scope",
    ]),
    ("§26", "K31 metrics:", [
        "Report-Limits-Evenness/run8: the How evenness was judged line, printed relative",
        "Report-Limits-Threshold-Series/run1: a split sheet, the judged names within gamut, Within and beyond the gamut together",
        "Report-Limits-Profile-Gamut/run2 and the From Profile Gamut runs of Report-Limits-Every-Limit-Set: grey rows judged on the neutral aims",
        "Create Chart presets (verification demos): R15 FAIL (40, 59.4, 60) and PASS (40, 50, 60)",
    ]),
    ("§17", "Trend graphs for the judged metrics", [
        "Report-Limits-Threshold-Series/run1: eleven dates",
        "Report-Limits-Border-Values/run1..run4: three dates hugging the limit line",
    ]),
    ("§17.1", "Every graph explains its lines", [
        "Report-Limits-Threshold-Series/run1", "Report-Limits-Second-Route/run1",
    ]),
    ("§18.1", "Calibration rule: every type but the Printing record", [
        "Report-Limits-Report-Folders: cal/ and its reports",
    ]),
    ("§18.12", "Run type Calibration as built in beta 39", [
        "Report-Limits-Report-Folders, -Report-Folders-Second, -Report-Types: a measured cal/ each",
    ]),
    ("§18.2 to §18.11", "K26:", [
        "Report-Limits-Threshold-Series/run1: Judged against row, within-gamut graph",
        "Report-Limits-Report-Folders: Profiling names Run1, Run2",
        "Report-Limits-Paper-Classes: the demo white is a real paper white",
    ]),
    ("§19.1", "Report text is for a customer", [
        "any saved report, e.g. Report-Limits-Paper-Classes/run1",
    ]),
    ("§19.2", "An N-A note names what the measured chart lacks", [
        "Report-Notes-Every-Reason: every reason",
        "Report-Limits-Strip-And-Gamut/run4 and Report-Limits-Border-Conditions/run1",
    ]),
    ("§19.3", "The one-page summary gives its numbers with their unit", [
        "Report-Limits-Report-Types/run1", "Report-Limits-Paper-Classes/run2",
    ]),
    ("§19.4", "The paper white line prints L\\*, a\\* and b\\*", [
        "Report-Limits-Paper-Classes/run1..run6: five real paper classes",
    ]),
    ("§19.5", "The verification pre-flight", [
        "Report-Limits-Evenness/run3: before the first verification (shown)",
        "Report-Limits-Paper-Classes/run5: after one (not shown)",
    ]),

    ("§19.7", "Before printing, say that a metric the chart cannot answer", [
        "Report-Limits-Strip-And-Gamut/run4: a chart with no surface patch",
        "Create Chart presets (verification demos): the presets window",
    ]),
    ("§19.8", "Sheets with different patch counts", [
        "Report-Notes-Every-Reason/run2: three charts of different sizes",
        "Report-Limits-Threshold-Series/run1 + run2: 210 and 156 patches in one report",
    ]),
    ("§19.9", "A report type says which metrics it judges", [
        "Report-Limits-Report-Types/run1..run7",
    ]),
    ("§19.10", "Restore Used Chart restores the chart's fields only", [
        "Report-Limits-Paper-Classes/run4: an i1Pro layout",
        "Report-Limits-Threshold-Series/run2: an A3 ColorMunki layout",
    ]),
    ("§19.11", "A per-target row a stored block lacks opens on its default", [
        "any run of the pack (the generator stores printtarg and targen rows only)",
    ]),
    ("§19.12", "Knut's eight i1Pro presets built in", [
        "Create Chart presets (verification demos)", "the whole package",
    ]),
    ("§25", "K31", [
        "Report-Limits-Report-Folders/run2: add run1's measurements, pick run1's \"One date\" report, tick only its date, Update: rewritten in run1's own folder",
        "Report-Limits-Report-Folders/run1+run2: a report across both runs writes one file in the project's reports/ and nothing in the dates",
        "Report-Limits-Report-Folders/run1: the K23-ERA report (its verdict records are read-only history)",
        "Report-Limits-Set-Compare/run2: New report starts on the run's own default (ChromIQ tight)",
        "Report-Limits-Threshold-Series/run1: \"Judged against\" and Edit limits change only the report, nothing is written before Generate report",
    ]),
    ("§29", "A row ChromIQ cannot measure reads", [
        "Report-Limits-Threshold-Series/run1: Edit limits, scroll to \"Not evaluated by ChromIQ\": every column reads ✕, ChromIQ's own three included, and the \"This report\" column too",
    ]),
    ("§30", "K33:", [
        "Report-Limits-Every-Limit-Set/run1, Run type Verification: Create Chart > \"Which presets can be used for verification?\" opens on \"Any\" and \"All metrics\"; change either pulldown alone",
        "Report-Limits-Every-Limit-Set/run1: Measurement Report, the Report type pulldown offers Validation print check and Contract proof check; the runs of the two read-only ISO sets are made into them",
        "Report-Limits-Every-Limit-Set/run1: Measurement Report, the (i) beside \"Judged against\": a wide window, and the paragraph on when to use which set",
        "Report-Limits-Custom-Columns/run1: Edit limits, the two Custom columns start from Knut's K33 figures (15 researched, 5 ChromIQ's own, each)",
    ]),
    ("§31", "K34:", [
        "Report-Limits-Report-Folders: Profiling, run1, Delete (the bar); then Verification, run1: the report across both runs, Report Scope names the deleted run",
        "Report-Limits-Report-Folders/run1: Report shown, each heading newest first by the report's own date",
        "Report-Limits-Strip-And-Gamut/run4: a chart with no paper patch, Paper white reads N-A with its note",
        "Report-Limits-Profile-Gamut/run1..run2: Paper white, difference from the reference paper, against the profile's own paper white, PASS and FAIL",
        "a Finder duplicate of any project beside a folder that already has the new name: the rename fails, and the choices come back",
    ]),
    ("§33", "K37:", [
        "Report-Limits-Strip-And-Gamut/run4: add a relative-intent print record to its 2028-11-23 date (see M-REPORT-PAPER-WHITE-FROM-PROFILE below), then New report…, Generate report: judged against the run's profile's paper white, Paper white N-A with that note",
        "the same, with run4's profile renamed away: absolute Lab, M-REPORT-NO-PAPER-PATCH on the line and M-REPORT-JUDGED-ABSOLUTE-NO-PAPER-WHITE on the colour rows",
    ]),
    ("§34", "K37 (i):", [
        "Report-Limits-Second-Route/run2: New report…, every date, Judged against Custom ISO 12647-7: the two control-strip rows carry M-REPORT-STRIP-CORNERS-PREDICTED, the cube-corner table keeps the ideal values",
        # K49, (b2): the solids and the strip share one aim now, so the
        # tight column's FROM PROFILE GAMUT dates bring every row back.
        "Report-Limits-Every-Limit-Set/run4 and Report-Limits-Second-Route/run4 (ChromIQ tight): the dates that bring every other row back bring the strip's largest difference back too",
    ]),
    ("§36", "K40:", [
        "Report-Limits-Every-Metric/run1, Run type Verification: Create Chart > \"Which presets can be used for verification?\": the current chart answers 18 of 18; a printtarg preset of your own reads \"Working…\" until it is laid out",
        "Report-Limits-Every-Metric/run1: New report…, all three dates, Custom ISO 12647-8: every metric PASS, PASS, FAIL; the tone row read on the neutral aims",
    ]),
    ("§39", "K43:", [
        "Report-Limits-Every-Metric/run1: New report…, all three dates, Custom ISO 12647-8: the tone row read on the neutral aims, placed between the chart's paper and its darkest neutral aim (this pack's printers have a black of L* 0, so both scales pick nearly the same aims; the analysis shows where they part)",
        "Create Chart presets (verification demos): \"Which presets can be used for verification?\": R16 FAIL 13 of 18 (page coverage 58.8 %), R16 PASS and L1 15 of 18, the evenness rows answered",
        "every chart of the package that printtarg laid out: -R 182, the same RANDOM_START on every build, and the seed in its stored Create Chart settings",
    ]),
    ("§40", "K45:", [
        "Report-Limits-Threshold-Series/run1, Run type Verification, in German: New report…, the first two dates, Grey and tone check, ChromIQ default: Save report as PDF…, \"So ist dieser Bericht zu lesen\" ends on page 2 (10 pages; 11 without K45), and each \"Zur Information (es gilt kein Grenzwert)\" starts a page",
        "Report-Limits-Every-Metric/run1: New report…, all three dates, Full colour check, ChromIQ default: under the Colour accuracy graph, in the window and the PDF, Avg names three rows and Max two; Contract proof check: a grey P95 line and its sentence",
    ]),
    ("§41", "K47:", [
        "Report-Limits-Every-Metric/run1: New report…, all three dates, Contract proof check judged against ISO 12647-7:2016 values: the Control strip graph plots Avg and Max, each with its dotted line and sentence; the new Solid colours, Hue of the solids and Outer and surface gamut graphs; judged against Custom ISO 12647-7: Avg, P95 and Max",
        "Report-Limits-Threshold-Series/run1: New report…, the first two dates, Grey and tone check: under Colour accuracy, Paper white, Darkest black and Cube corners, a sentence saying the graph has no limit line (worded per graph since K49, §41.8)",
    ]),
    ("§41.6", "K49", [
        "Report-Limits-Every-Metric/run1: New report…, all three dates, Contract proof check, ISO 12647-7:2016 values: the solid rows compared with the profile's prediction, PASS, PASS, FAIL, each with M-REPORT-SOLIDS-PREDICTED; the cube-corner table keeps the ideal values",
        "Report-Limits-Threshold-Series/run1: New report…, the first three dates, Contract proof check: the paper row compared with the run's profile's paper white, with M-REPORT-PAPER-AGAINST-PROFILE; the solid rows N-A, printed through the profile",
        "Report-Limits-Border-Conditions/run3 (printed raw): the paper and solid rows against the profile, shown with no verdict under ChromIQ default (judged under ISO 12647-7 since K51, §45.1)",
        "Report-Limits-Every-Limit-Set/run1 (ordinary chart): the paper row over on the date that designs every row over, back inside after",
    ]),
    ("§42", "Knut on F5", [
        "Report-Limits-Every-Metric/run1, Run type Verification: Measurement Report, Edit limits…: the two Custom columns read 4.50 on \"Maximum ΔE00, all patches\"; the (i) of that row, of the 95th percentile and of the control strip's and the grey ramp's rows: \"How this row relates to the others\"",
        "Report-Limits-Every-Metric/run1: New report…, all three dates, Contract proof check, Custom ISO 12647-7: under Colour accuracy the Max line (4.5) above the P95 line (4.0)",
        "Report-Limits-Custom-Columns/run1..run2: a single patch at 4.7 crosses the 4.50 and comes back",
    ]),
    ("§43", "Challenge 2 of beta 44", [
        "Report-Limits-Evenness/run1, Run type Profiling: New report…, Printing record, all runs: no Paper white difference graph, the three reference rows N-A (needs a reference), as before K49: a profiling measurement is not compared with its own profile (B8-1271)",
        "Report-Limits-Report-Types/run1, Run type Profiling: New report…, Printing record, all runs: the sentence under the results names every graph the record carries (B8-1273)",
        "Report-Limits-Every-Metric/run1: New report…, all three dates, Full colour check, ChromIQ default: under Cube corners \"aim values\" (B8-1275, worded as §45.2 since K51); with one date ticked no graph whose lines are for information is shown (B8-1276)",
        "no demo chart is built with the relative intent, so the relative FROM PROFILE GAMUT case of B8-1270 is shown by the suite and by the proof's FPG-relative project, not by this package",
    ]),
    ("§44", "K50:", [
        "Report-Limits-Every-Metric/run1: New report…, all three dates, Full colour check, ChromIQ default: no sentence names another limit set (B8-1320); since K51 no graph of a \u201c\u2013\u201d row is drawn at all (§45.2)",
        "Report-Limits-Every-Metric/run1, Run type Verification: Create Chart > \"Which presets can be used for verification?\", Judged against ISO 12647-7, any preset not built from the profile's gamut: \"Maximum ΔE00, solid colours\" and \"Maximum ΔH*ab, cyan, magenta and yellow solids\" listed together, their reason and lever once (B8-1321)",
        "M-REPORT-SOLIDS-PREDICTED and M-REPORT-PAPER-AGAINST-PROFILE approved by Knut (B8-1322): as §41.7 shows them",
    ]),
    ("§45", "K51:", [
        "Report-Limits-Border-Conditions/run3, Run type Verification: New report…, both dates, Full colour check, ISO 12647-7:2016 values: the paper and solid rows judged against the profile (the designed change FAILs \u201cMaximum \u0394E00, solid colours\u201d), the Overall word follows the judged rows, and the sentence under the results names the judged rows (B8-1330, B8-1331); since K59 the other cells read INFO with a numbered note (\u00a749)",
        "Report-Limits-Every-Metric/run1: New report…, all three dates, Full colour check, ChromIQ default: no graph for a row whose limit is \u201c\u2013\u201d (Paper white difference, Solid colours, Hue of the solids, Tone ramps, Control strip, Outer and surface gamut are gone); Paper white, Darkest black and Cube corners each carry their own sentence (B8-1332, B8-1333)",
        "Report-Limits-Every-Metric/run1, Run type Profiling: New report…, Printing record, all runs, ISO 12647-7:2016 values: the graphs of the rows the set limits, each with its limit line, and under each the sentence that the lines are shown for information only (B8-1334)",
        "Report-Limits-Every-Metric/run1: New report…, Custom ISO 12647-7 with \u201cMaximum \u0394E00, control strip\u201d switched off in Edit limits…: that row is in neither the table nor the Control strip graph, which keeps Avg and P95 (B8-1332)",
        "Create Chart presets (verification demos): \u201cWhich presets can be used for verification?\u201d: the \u25cf mark (\u2605 until K57) under the new rule, one or two pages, fewer than 900 patches, a paper patch, and the evenness rows answered on the laid-out preset (B8-1340)",
    ]),
    ("\u00a746", "K56:", [
        "Report-Limits-Border-Conditions/run3, Run type Verification: New report\u2026, both dates, Full colour check, ISO 12647-7:2016 values: the report opens \u201cThis report follows the printer behind the profile built in \u2026\u201d with the clause that the paper and the solid colours are judged against the profile (B8-1377); under ChromIQ default the same sentence stops before that clause (B8-1381)",
        "Report-Limits-Profile-Gamut/run1 (printed through the profile): the report keeps the approved opening \u201cIt was verified by printing a chart through that profile\u201d (B8-1377)",
        "Report-Limits-Strip-And-Gamut/run4, Measure tab, Run type Verification, the run set to ISO 12647-7: the pre-flight's FROM PROFILE GAMUT paragraph as Knut accepted it (B8-1374), and M-VERIFY-SOLIDS-REASON, approved (B8-1373), under the two solid rows",
    ]),
    ("\u00a749", "K59:", [
        "Report-Limits-Border-Conditions/run3, Run type Verification: New report\u2026, both dates, Full colour check, ISO 12647-7:2016 values: the paper and solid rows PASS or FAIL against the profile, every other cell INFO with the raised number of M-REPORT-RAW-PRINT-INFO, \u201cJudged against\u201d reads the set \u201c(printed raw)\u201d, the opening with Knut's clause and the Report Scope sentence, and every change called a change (B8-1393, B8-1394, B8-1381, B8-1384)",
        "Report-Limits-Border-Conditions/run3, the same under ChromIQ default: the two repeatability rows PASS or FAIL (K60, D3), every other cell INFO or N-A with its note, Overall the repeatability rows' word, \u201cChromIQ default (printed raw)\u201d, the opening in Knut's conditional form; Detailed data: \u201cChange since the previous raw check\u201d under the second date (B8-1393, B8-1394, B8-1398)",
        "Report-Limits-Border-Conditions/run3: move Report-Limits-Border-Conditions.icc out of runs/run3 and delete both dates' reports/ folders (no profile can be read), then New report…, both dates, ISO 12647-7:2016 values: the paper and solid rows N-A, the opening in Knut's D1 sentence, \u201c\u2026 where the limit set has a limit for them and the measurement can answer them\u201d (K60, B8-1395); under Custom ISO 12647-7 the same opening beside judged repeatability rows",
        "Report-Limits-Border-Conditions/run3 + run1 (run1 printed through the profile), run1 added with \u201cAdd Profile's Measurements\u2026\u201d: M-REPORT-MIXED-OPENING-RUNS (K60, D2, B8-1397); run1's sheets recorded raw instead: the plural raw opening with \u201cjudged against the profiles\u201d under ISO 12647-7, without it under ChromIQ default (K60, D1, B8-1403)",
        "Measure tab, Run type Verification, and Create Chart > \u201cWhich presets can be used for verification?\u201d: the FROM PROFILE GAMUT state line as Knut accepted it (B8-1386)",
    ]),
    ("§47", "K57:", [
        "Create Chart presets (verification demos): “Which presets can be used for verification?”: a chart made for verification is marked ●, and the line under the pulldowns says so (B8-1387)",
        "not a project: Preferences > Chart Layout, ColorMunki, SpectroScan or CR30, Clip border Off: a Content chosen there leaves it Off and is the content it takes when switched On (B8-1388)",
    ]),
    ("§48", "K58:", [
        "not a project: Create Chart > Manual, i1Pro with the clip border, Content ChromIQ branding with a few lines of Text: the wordmark at the end of the band where the Notes box puts its own, for Side Left/Right and Flip 180 Off/On (B8-1390)",
    ]),
    ("§20", "Rulings not built", [
        "listed in the spec, one gap at a time; the package demonstrates the built ones above",
    ]),
    ("§50", "K61:", [
        "Report-Limits-Evenness/run1, Run type Verification: New report…, all four dates, Full colour check, Custom ISO 12647-7: every quoted name under the graphs, in Report Results, How to read, the Overview and the notes is the Report Limits label, and “(within gamut)” follows it (B8-1442)",
        "Report-Limits-Evenness/run9: Knut's 648-patch page as a typical print, judged against every limit set since the filter of §51 (B8-1440, B8-1476)",
        "Report-Limits-Evenness/run10: the measured noise one notch over and under both of ChromIQ default's limits (B8-1446, retargeted by B8-1476)",
        "Create Chart presets (verification demos): “Which presets can be used for verification?”, Full colour check, Custom ISO 12647-7: R04, R06, R07, R11 and R17 as a 16-bit page prints them (B8-1440, B8-1443, B8-1445)",
    ]),
    ("§58", "Beta 12: a verification printed through its profile", [
        "not in the package: a dated verification ChromIQ printed through the run's profile (Print Chart, Colour: through the profile): New report…, detailed data, Generate report: the reference line names the source profile and the intent, the colour-accuracy rows are judged within the gamut tested in that intent, and the Profile accuracy table judges every patch against the profile's prediction. Proved on Basti's ET8550 run1 of 2026-10-06 (tests/data/g_basti_et8550_run1_verify)",
    ]),
    ("§51", "K62:", [
        "Report-Limits-Evenness/run1, Run type Verification: New report…, ChromIQ default: the evenly printed sheet reads close to zero on both evenness rows, the change across the strips fails the pairwise row first and the one lighter area the from-the-mean row, all with the noise's average share taken out (B8-1476)",
        "Report-Limits-Evenness/run10: the measured noise one notch over and under ChromIQ default's 1.8 and 1.2 (B8-1476)",
        "not a project: Report Limits: the raised 4 after the two evenness cells of the ISO 12647-7:2016 and ISO 12647-8:2021 values columns, and its note under the table; the (i) of either evenness row: the description, the three conversion factors and both standards' figures (B8-1476)",
        "Create Chart presets: “Which presets can be used for verification?”, any preset whose pages meet the page rules: “This chart can be judged on these metrics.” under the two evenness rows (B8-1476)",
    ]),
    ("§53", "K64:", [
        "Report-Limits-Evenness/run1 of a package of beta 44 or earlier (its reports were saved before the filter), Run type Verification: the report the window opens on reads the evenness figures its file holds; New report…, all four dates, Generate report: the same rows read this version's working, with the filter (B8-1500)",
        "not a project: Report Limits: the sentence on the two Custom columns under the table names the evenness rows as the standard's figures converted, with note 4 (B8-1503)",
        "not a project: a run bound by beta 39 or earlier to ChromIQ default: a New report starts on 1.8 and 1.2 for evenness, and reads no “(edited)” (B8-1501)",
    ]),
    ("§54", "K65:", [
        "Report-Limits-Evenness/run1, Run type Verification, the report the window opens on: change Report type, Judged against, “Show detailed data”, a tick or a number in Edit limits…: the page, its graphs and its PDF stay as they are and the red line comes up; Deselect all: the red line too, in the words for a greyed Generate report; put the setting back: the line goes; Generate report, Cancel: nothing changes; Update: the report is built again (B8-1591)",
    ]),
]


def rule_map(rows: "list[dict]", present: "set[str] | None" = None) -> "list[dict]":
    """Every index row with its demonstrations, and whether it is answered."""
    out = []
    for row in rows:
        demos: "list[str]" = []
        for sec, needle, ds in RULE_DEMOS:
            if row["section"] == sec and needle.lower().replace("\\", "") in \
                    row["subject"].lower().replace("\\", ""):
                demos = list(ds)
                break
        sup = is_superseded(row)
        missing_projects = []
        if present is not None:
            for d in demos:
                for name in re.findall(r"Report-(?:Limits|Notes)-[A-Za-z-]+", d):
                    name = name.rstrip("-")
                    if name not in present and name + "-Second" not in present:
                        missing_projects.append(name)
        out.append({**row, "superseded": sup, "demos": demos,
                    "answered": sup or bool(demos),
                    "missing_projects": sorted(set(missing_projects))})
    return out


# ---------------------------------------------------------------------------
# Messages and behaviours
# ---------------------------------------------------------------------------
#: §M messages of the report and verification feature, and how to raise each
#: with the package. Read against the catalogue: an id here that the app no
#: longer has fails `--verify`, and a report message the app gains that is not
#: here is listed as not demonstrated.
MESSAGE_DEMOS: "dict[str, list[str]]" = {
    "M-REPORT-CHART-MISMATCH": [
        "Report-Limits-Strip-And-Gamut/run4: its chart cannot supply the surface row the column numbers",
        "Report-Limits-Report-Types/run7: a Grey and tone check with no grey ramp",
    ],
    "M-REPORT-CHART-MISMATCH-LAYOUT": [
        "Report-Limits-Evenness/run2: the evenness rows on a 7-strip page",
    ],
    # B8-942: the strip's closing without the grey-ramp lever, when no grey
    # row is listed for a device grey ramp.
    "M-REPORT-CHART-MISMATCH-NO-GREY": [
        "Report-Limits-Every-Limit-Set/run10: the control strip's 95th percentile and the evenness rows, no grey row",
        "Report-Limits-Custom-Columns/run1: the rows that need a reference file, and the evenness rows",
    ],
    "M-REPORT-DELETE": [
        "Report-Limits-Report-Folders/run1: Delete Selected Report on the all-dates report",
        "the pack's reports/: Delete a report across two projects",
    ],
    "M-REPORT-ONE-PAGE-ONE-DATE": [
        "Report-Limits-Report-Types/run1: Colour summary with both dates ticked",
        "Report-Limits-Paper-Classes/run2: the same on baryta",
    ],
    "M-REPORT-PATCH-COUNTS-DIFFER": [
        "Report-Limits-Threshold-Series: add run2 (156) to run1 (210)",
        "Report-Notes-Every-Reason/run2: three chart sizes in one run",
    ],
    "M-REPORT-UNCHANGED-UPDATE-OR-NEW": [
        "Report-Limits-Report-Types/run1: select a saved report, Generate",
        "Report-Limits-Border-Values/run1: the same",
    ],
    "M-REPORT-UPDATE-OR-NEW": [
        "Report-Limits-Report-Types/run1: select a saved report, change the type, Generate",
        "Report-Limits-Report-Folders/run1: select the all-dates report, untick one date, Generate",
    ],
    "M-REPORT-NOT-SAVED": [
        "not reachable from data: needs a disk that refuses the write",
    ],
    # Challenge C of beta 39 (B8-870, B8-873): each needs one step outside
    # ChromIQ first, which the package cannot ship in that state.
    "M-REPORT-UPDATE-NOT-FOUND": [
        "the pack's reports/: move Report-Limits-Report-Folders-Second out of the folder, then Update the 2027-01-14 09:00 report from Report-Limits-Report-Folders",
    ],
    "M-REPORT-UPDATE-LEAVES-OUT": [
        "the pack's reports/: delete the .ti3 of Report-Limits-Report-Folders-Second's 2027-01-05 date, then Update the 2027-01-14 09:00 report from Report-Limits-Report-Folders",
    ],
    "M-REPORT-SCOPE-RUN-DELETED": [
        "Report-Limits-Report-Folders: Profiling, run1, Delete (the bar), then Verification, run1 (was run2): show the report across both runs; Report Scope names run 1",
    ],
    "M-REPORT-NO-PAPER-PATCH": [
        "Report-Limits-Strip-And-Gamut/run4: a chart with no paper patch; New report…, detailed data: Paper white reads N-A with its note",
    ],
    # K37 (Knut, 5822758830): no demo sheet is a white-mapped print of a
    # chart without a paper patch (Strip-And-Gamut/run4 ships with no print
    # record, on purpose), so each needs one step outside ChromIQ first.
    "M-REPORT-PAPER-WHITE-FROM-PROFILE": [
        "Report-Limits-Strip-And-Gamut/run4: write {\"colour\": \"through-profile\", \"intent\": \"relative\", \"route\": \"chromiq\", \"profile\": \"Report-Limits-Strip-And-Gamut.icc\"} as Report-Limits-Strip-And-Gamut-verify.print.json into the 2028-11-23 date's chart/ folder; New report…, detailed data, Generate report (it reads the print record again; the saved reports need not be deleted): Paper white reads N-A with this note, naming the run's profile",
    ],
    # #210 (4.3.5 beta 8): no demo sheet ships with a misread paper patch, so
    # one step outside ChromIQ first.
    "M-REPORT-PAPER-WHITE-DOUBT": [
        "any run of the pack: in its .ti3, give the paper patch (RGB 100 100 100) the XYZ of a dark patch of the same file, then New report…, detailed data, Generate report: the warning sits under Paper white",
    ],
    # Forum post 149786 (4.3.10): no demo sheet ships with a strip that
    # slipped, so one step outside ChromIQ first.
    "M-REPORT-STRIP-SHIFTED-LATE": [
        "any run of the pack: in its .ti3, give the first patch of one strip the XYZ of the paper patch and each of its next 7 patches the XYZ of the patch before it in that strip (patch 9 on stays), then New report…, detailed data, Generate report: the paragraph sits above Worst patches and under Report Results",
    ],
    # 4.3.10 (Basti, 2026-10-23): the evenness rows ask for the block's
    # spread in each direction.
    "M-REPORT-EVENNESS-SPREAD": [
        "Report-Limits-Evenness/run6: the evenness rows read N-A with this note (the patches reach across 46 % of the page's width)",
    ],
    # No demo sheet is a FROM PROFILE GAMUT chart with bunched neutral aims
    # since 4.3.10 places every reachable grey step, so one step outside
    # ChromIQ first.
    "M-REPORT-NEUTRAL-AIMS-BUNCHED": [
        "Report-Limits-Profile-Gamut/run1: in its chart's colorimetric reference, give every neutral aim (a*, b* within 1 of 0) lighter than L* 30 a* 5, keep the rest, then New report…, Generate report: the grey rows read N-A with this note",
    ],
    "M-REPORT-STRIP-SHIFTED-EARLY": [
        "the same with each of the first 8 patches of a strip given the XYZ of the patch AFTER it in that strip",
    ],
    "M-REPORT-STRIP-REVERSED": [
        "the same with a whole strip: give its first patch the XYZ of the paper patch and every other patch the XYZ of the patch before it, then put the strip's readings in the reverse order (the last patch gets the first patch's new XYZ, and so on), then Generate report",
    ],
    # Short slips (agent 19's study, approved by Basti 2026-10-23): a run of
    # ONE patch next to the patch that read the paper.
    "M-REPORT-PATCH-SHIFTED-LATE": [
        "the same with only the first two patches of a strip: give the first the XYZ of the paper patch and the second the XYZ of the first (patch 3 on stays), then Generate report",
    ],
    "M-REPORT-PATCH-SHIFTED-EARLY": [
        "the same at the end of a strip: give the last patch the XYZ of the paper patch and the patch before it the XYZ of the last one, then Generate report",
    ],
    "M-REPORT-JUDGED-ABSOLUTE-NO-PAPER-WHITE": [
        "the same, then rename run4's Report-Limits-Strip-And-Gamut.icc and Generate report again (New report…): the colour rows of that date carry this note",
    ],
    # K37 (i) (Knut, 5823088098): every FROM PROFILE GAMUT date shows the
    # first where its strip rows carry a verdict.
    "M-REPORT-STRIP-CORNERS-PREDICTED": [
        "Report-Limits-Every-Limit-Set/run12 (Custom ISO 12647-7, a chart built from the profile's gamut): any date, the control-strip rows carry this note",
        "Report-Limits-Profile-Gamut/run1: New report…, Judged against ISO 12647-7, the control-strip rows carry this note",
    ],
    # K49, (b2) (Knut, 5841092535): the notes on the solid rows and on an
    # ordinary chart's paper row, approved by Knut in 5845588201.
    "M-REPORT-SOLIDS-PREDICTED": [
        "Report-Limits-Every-Metric/run1: New report…, Contract proof check, ISO 12647-7:2016 values: the two solid rows carry this note",
    ],
    # Beta 12 (Knut, #182 6045500910): a sheet printed through its profile
    # is judged against its source colours and its profile's prediction.
    "M-REPORT-THROUGH-PROFILE": [
        "any run's dated verification printed by ChromIQ through the profile (Print Chart, Colour: through the profile): New report…, detailed data, Generate report: the reference line, the colour-accuracy heading and the Profile accuracy table; with the run's profile rebuilt after the print, the line that it could not be worked out. Proved on Basti's ET8550 run1 of 2026-10-06 (not in the package)",
    ],
    "M-REPORT-PAPER-AGAINST-PROFILE": [
        "Report-Limits-Threshold-Series/run1: New report…, Contract proof check, ISO 12647-7:2016 values: the paper row carries this note",
    ],
    "M-REPORT-STRIP-CORNERS-IDEAL": [
        "Report-Limits-Profile-Gamut/run1: rename run1's Report-Limits-Profile-Gamut.icc, then New report…, Judged against ISO 12647-7, Generate report",
    ],
    # Challenge 5 of beta 42 (B8-1091): only a report saved by an earlier
    # version shows it, and every report in this package is written by this
    # one.
    "M-REPORT-WORKED-OUT-EARLIER": [
        "not reachable from this package: every report in it is written by this version; open a report saved by beta 41 or earlier on a FROM PROFILE GAMUT date (for example Report-Limits-Second-Route/run2 from the beta 41 package)",
    ],
    # B8-1500: a new report over a date whose measurement is gone.
    "M-REPORT-NOT-WORKED-OUT": [
        "Report-Limits-Evenness/run1: move one dated verification's .ti3 out of its folder, then New report…, all four dates: the foot of Report Scope names that date",
    ],
    "M-REPORT-WORKED-OUT-DIFFERENTLY-UPDATE-OR-NEW": [
        "not reachable from this package: every report in it is written by this version; select a report saved by beta 41 or earlier on a FROM PROFILE GAMUT date (for example Report-Limits-Second-Route/run2, 2029-03-26, from the beta 41 package), change nothing, and press Generate report",
    ],
    "M-REPORT-NEW-REPORT-SETTINGS": [
        "Report-Limits-Report-Types/run1: with a saved report shown, choose “New report…” in “Report shown” (the page stays; the red line comes up)",
    ],
    "M-REPORT-UPDATE-NOTHING-LEFT": [
        "Report-Limits-Report-Folders/run1: delete the .ti3 of the 2026-12-08 date, then Update the 2026-12-08 10:00 One date report",
    ],
    "M-REPORT-DELETE-FAILED": [
        "Report-Limits-Report-Folders/run1: make verifications/reports read-only, then Delete Selected Report on the 2026-12-21 09:30 report",
    ],
    "M-REPORT-NOT-WRITABLE": [
        "Report-Limits-Report-Folders/run1: make verifications/reports read-only, then Update the 2026-12-21 09:30 report",
    ],
    "M-RUN-DELETE-REPORTS-LOCKED": [
        "Report-Limits-Report-Folders: make its reports/ folder read-only, then delete profile run 1 from the bar",
    ],
    "M-VERIFY-PREFLIGHT": [
        "Report-Limits-Evenness/run3: Measure tab, Run type Verification, before the first measurement",
    ],
    "M-VERIFY-UNCHECKED-METRICS": [
        "Report-Limits-Strip-And-Gamut/run4: the pre-flight's paragraph on a chart that cannot answer every metric",
    ],
    "M-VERIFY-SOLIDS-REASON": [
        "Report-Limits-Strip-And-Gamut/run4: the line under the two solid colour metrics in the pre-flight's list (its chart is not built with FROM PROFILE GAMUT)",
    ],
    # #182 UMM §6f: Verification chosen after the profile was replaced.
    "M-VERIFY-EARLIER-PROFILE-KEEP-CHART": [
        "Demo-06-Verification-History/run1: Build Profile, Build here anyway, then Run type Verification (an ordinary chart)",
    ],
    "M-VERIFY-EARLIER-ARCHIVED-HERE": [
        "Demo-06-Verification-History/run1: the Create Chart log after Archive them in the window above",
    ],
    "M-VERIFY-EARLIER-PROFILE": [
        "not reachable from a built project without a rebuild: a run whose FROM PROFILE GAMUT chart and dated measurements predate its profile (Knut's run2 on #182 is one); rebuild a run that has both, then choose Verification",
    ],
    "M-VERIFY-EARLIER-PROFILE-NO-CHART": [
        "not reachable from a built project without a rebuild: a run with dated verification measurements and no verification chart (delete or move the chart by hand); rebuild it, then choose Verification",
    ],
    "M-VERIFY-CHART-EARLIER-PROFILE": [
        "not reachable from a built project without a rebuild: a run whose FROM PROFILE GAMUT chart predates its profile and has no dated measurement; rebuild such a run, then choose Verification",
    ],
    "M-VERIFY-NO-CONTROL-STRIP": [
        "not reachable from a built project: raised when Create Chart files a verification chart that cannot carry a strip (Report-Limits-Strip-And-Gamut/run4 is such a chart, already filed)",
    ],
    "M-LIMIT-RECOMMENDED": [
        "not reachable from data: no set ChromIQ ships marks a row recommended (a licence holder's own file can)",
    ],
    # K59 (Knut #182 5849392788): option C and "change" for "drift".
    "M-REPORT-RAW-PRINT-INFO": [
        "Report-Limits-Border-Conditions/run3: New report…, both dates, Full colour check: every INFO cell compared with the design carries this note",
    ],
    "M-REPORT-RAW-JUDGED-AGAINST": [
        "Report-Limits-Border-Conditions/run3: New report…, ISO 12647-7:2016 values: under \u201cJudged against\u201d",
    ],
    "M-REPORT-RAW-NOT-JUDGED": [
        "Report-Limits-Border-Conditions/run3: move Report-Limits-Border-Conditions.icc out of runs/run3 and delete both dates' reports/ folders (no profile can be read), then New report…, both dates, ISO 12647-7:2016 values: under \u201cJudged against\u201d",
    ],
    "M-REPORT-RAW-OVERALL": [
        "Report-Limits-Border-Conditions/run3: move Report-Limits-Border-Conditions.icc out of runs/run3 and delete both dates' reports/ folders (no profile can be read), then New report…, both dates, ISO 12647-7:2016 values: the Overall word's tooltip",
    ],
    "M-REPORT-RAW-RESULTS-JUDGED": [
        "Report-Limits-Border-Conditions/run3: New report…, ISO 12647-7:2016 values: the sentence under the results",
    ],
    "M-REPORT-RAW-RESULTS-SOME": [
        "Report-Limits-Border-Conditions/run3: New report…, ISO 12647-8:2021 values (the paper row only is limited): the sentence under the results",
    ],
    "M-REPORT-RAW-RESULTS": [
        "Report-Limits-Border-Conditions/run3: move Report-Limits-Border-Conditions.icc out of runs/run3 and delete both dates' reports/ folders (no profile can be read), then New report…, both dates, ISO 12647-7:2016 values: the sentence under the results",
    ],
    "M-REPORT-RAW-GUIDE-JUDGED": [
        "Report-Limits-Border-Conditions/run3: New report…, ISO 12647-7:2016 values: How to read this report",
    ],
    "M-REPORT-RAW-GUIDE": [
        "Report-Limits-Border-Conditions/run3: move Report-Limits-Border-Conditions.icc out of runs/run3 and delete both dates' reports/ folders (no profile can be read), then New report…, both dates, ISO 12647-7:2016 values: How to read this report",
    ],
    "M-REPORT-RAW-BASELINE": [
        "Report-Limits-Border-Conditions/run3: New report…, the first date only, Show detailed data: under its table",
    ],
    "M-REPORT-RAW-CHANGE": [
        "Report-Limits-Border-Conditions/run3: New report…, both dates, Show detailed data: under the second date's table",
    ],
    "M-REPORT-RAW-INCOMPARABLE": [
        "not reachable from this package: its raw sheets of one run share one chart; raised when the previous raw check of a run used a different chart",
    ],
    "M-REPORT-RAW-SHEET": [
        "not reachable from this package: every raw sheet in it has a comparison record; raised for a raw sheet the report has no comparison record for",
    ],
    "M-REPORT-MIXED-OPENING": [
        "Report-Limits-Border-Conditions/run3: write {\"colour\": \"through-profile\", \"intent\": \"relative\", \"route\": \"chromiq\", \"profile\": \"Report-Limits-Border-Conditions.icc\"} as Report-Limits-Border-Conditions-verify.print.json into the 2026-12-17 date's chart/ folder and delete that date's reports/ folder, then New report…, both dates: the opening",
    ],
    "M-REPORT-MIXED-OPENING-RUNS": [
        "Report-Limits-Border-Conditions/run3 + run1: with run3 ticked, \u201cAdd Profile's Measurements\u2026\u201d one of run1's dated measurements (printed through the profile), New report\u2026: the opening",
    ],
    "M-VERIFY-NO-PROFILE": ["not a report message: a run without a profile (none in this package)"],
    "M-VERIFY-NO-CHART": ["not a report message: a run without a verification chart (none in this package)"],
    "M-VERIFY-SAVED": ["raised after a real measurement; needs an instrument"],
    "M-VERIFY-ALL-STRIPS-READ": ["raised when a verification read strip by "
                                 "strip is finished; needs an instrument"],
    "M-VERIFY-ALL-PATCHES-READ": ["raised when a verification read patch by "
                                  "patch is finished; needs an instrument"],
    "M-VERIFY-CHART-NO-COPY": ["not a report message: Create Chart, a verification chart on a run whose profiling chart cannot be copied aside first (for example a full disk)"],
    "M-VERIFY-CREATE-NO-PROFILE": ["not a report message: Create Chart on a run with no profile"],
    "M-VERIFY-REFERENCE-MISMATCH": ["not a report message: Tools > Verify against reference with a reference .ti3 of another chart"],
    "M-VERIFY-REFERENCE-CHART": ["not a report message: Tools > Verify against reference with a chart definition whose patch count differs from the reference"],
    "M-VERIFY-REFERENCE-UNUSABLE": ["not a report message: Tools > Verify against reference with a file that holds no colour values"],
    # 4.3.76 (F1a): the Measure tab's measurement mode line and windows for a
    # verification. Not report messages: they need a profile built by 4.3.76
    # or later (which records its measurement mode) and, for the windows, a
    # measurement mode control the person changes or START.
    "M-VERIFY-MODE-LINE": ["not a report message: Measure tab, a verification of a run whose profile records one measurement mode: the line under the options"],
    "M-VERIFY-MODE-LINE-SET": ["not a report message: Measure tab, a verification whose mode ChromIQ could set to the profile's: the second sentence of the line"],
    "M-VERIFY-MODE-LINE-CANNOT": ["not a report message: Measure tab, a verification whose profile's mode cannot be set here (for example an i1Pro 2 profile in M1 with the dual scan switched off): the line"],
    "M-VERIFY-MODE-LINE-IMPORTED": ["not a report message: Measure tab, a verification whose readings were imported in another mode than the profile's: the line"],
    "M-VERIFY-MODE-LINE-MIXED": ["not a report message: Measure tab, a verification of a run whose profile was built from readings in more than one mode: the line"],
    "M-VERIFY-MODE-LINE-UNKNOWN": ["not a report message: Measure tab, a verification of a run whose profile was built before 4.3.76 (no measurement mode recorded): the line"],
    "M-VERIFY-MODE-INFO": ["not a report message: Measure tab, a verification: the (i) beside the measurement mode line"],
    "M-VERIFY-MODE-DIFFERS": ["not a report message: Measure tab, a verification: change the measurement mode control away from the profile's mode by hand"],
    "M-VERIFY-MODE-DIFFERS-START": ["not a report message: Measure tab, a verification set to another mode than the profile's: press START (needs no instrument; the window comes first)"],
    "M-VERIFY-MODE-START-SET": ["not a report message: the START window of M-VERIFY-MODE-DIFFERS-START when ChromIQ can set the profile's mode: what each button does"],
    "M-VERIFY-MODE-START-GUIDED": ["not a report message: the START window of M-VERIFY-MODE-DIFFERS-START in Guided mode"],
    "M-VERIFY-MODE-START-DUAL-OFF": ["not a report message: the START window of M-VERIFY-MODE-DIFFERS-START for an i1Pro 2 with the dual scan switched off and a profile in M1 or M2"],
    "M-VERIFY-MODE-START-TABLE": ["not a report message: the START window of M-VERIFY-MODE-DIFFERS-START on an i1iO table chart (Beta) when the reading program cannot do the dual scan on the table"],
    "M-VERIFY-MODE-MAYBE-KEPT": ["not a report message: the START window of M-VERIFY-MODE-DIFFERS-START with the option that keeps the other modes from the same scan switched on"],
}

#: Behaviours worth a help page, and where to try each.
BEHAVIOUR_DEMOS: "dict[str, list[str]]" = {
    "Restore Used Chart": [
        "Report-Limits-Paper-Classes/run4 (i1Pro layout)",
        "Report-Limits-Threshold-Series/run2 (A3)",
    ],
    "Delete Selected Report": [
        "Report-Limits-Report-Folders/run1", "the pack's reports/ (across projects)",
    ],
    "Update or New": ["Report-Limits-Report-Types/run1", "Report-Limits-Report-Folders/run1"],
    "A report owns its limit set (K31)": [
        "Report-Limits-Threshold-Series/run1 (choose a set, nothing is written until Generate report)",
        "Report-Limits-Set-Compare/run2 (the run's own default for new reports)",
    ],
    "The verification pre-flight": ["Report-Limits-Evenness/run3"],
    "Trend graphs": ["Report-Limits-Threshold-Series/run1", "Report-Limits-Border-Values/run1"],
    "Report shown grouping": ["Report-Limits-Report-Folders + -Second", "Report-Limits-Renamed + -Paper-Classes"],
    "Paper white line": ["Report-Limits-Paper-Classes/run1..run6"],
    "A renamed project finds its reports": ["Report-Limits-Renamed"],
    "A moved project finds its reports": ["the whole package: every saved report names a folder that is not where the user unzips it"],
    "Where are my files?": ["Report-Limits-Report-Folders"],
}


def message_rows() -> "list[dict]":
    from workflow.measurement_messages import CATALOGUE
    out = []
    for mid in sorted(set(MESSAGE_DEMOS) | {
            k for k in CATALOGUE
            if k.startswith(("M-REPORT-", "M-VERIFY-", "M-LIMIT-"))}):
        msg = CATALOGUE.get(mid)
        withdrawn = msg is None
        out.append({"id": mid,
                    "title": getattr(msg, "title", "") if msg else "",
                    "demos": MESSAGE_DEMOS.get(mid, []),
                    "in_catalogue": not withdrawn})
    return out


# ---------------------------------------------------------------------------
# The saved reports, read back
# ---------------------------------------------------------------------------
def _meta(run_dir: Path) -> dict:
    try:
        return json.loads((run_dir / "meta.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def saved_reports(root: Path) -> "list[dict]":
    """One entry per saved report of one measurement, with its route.

    A document file (role "document") covers several measurements and holds
    no verdict of its own; a report moved to ``old/`` by Delete is not in the
    list. Verdict records of the same measurement are kept once per
    (measurement, set, type).
    """
    out: "list[dict]" = []
    seen: set = set()
    for p in sorted(root.rglob("report_*.json")):
        rel = p.relative_to(root)
        parts = rel.parts
        if "old" in parts or len(parts) < 3:
            continue
        try:
            rep = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(rep, dict) or not isinstance(rep.get("verdict"), dict):
            continue
        if (rep.get("document") or {}).get("role") == "document":
            continue
        project = parts[0]
        run = parts[2] if len(parts) > 2 and parts[1] == "runs" else parts[1]
        kind = ("calibration" if parts[1] == "cal" else
                "verification" if "verifications" in parts else "profiling")
        run_dir = root / project / "runs" / run
        meta = _meta(run_dir) if kind != "calibration" else {}
        comp = rep.get("compliance") or {}
        printing = rep.get("printing") or {}
        chart = (f"{rep.get('patches')} patches, "
                 f"{rep.get('instrument') or '?'}"
                 + (", colorimetric reference"
                    if rep.get("reference_source") == "colorimetric" else ""))
        how = (printing.get("colour") or "not recorded") + \
            f" ({rep.get('yardstick') or '?'})"
        date = parts[-3] if kind == "verification" else kind
        key = (project, run, date, comp.get("set_id"), rep.get("report_type"),
               rep.get("ti3"))
        if key in seen:
            continue
        seen.add(key)
        out.append({
            "path": str(rel), "project": project, "run": run, "kind": kind,
            "date": date,
            "set_id": comp.get("set_id") or "", "edited": bool(comp.get("edited")),
            "type": rep.get("report_type") or "",
            "chart": chart, "print": how,
            "paper": meta.get("paper") or "",
            "rows": {r.get("row_id"): r for r in rep["verdict"].get("rows") or []
                     if isinstance(r, dict)},
            "overall": (rep["verdict"].get("overall") or {}).get("word")
            if isinstance(rep["verdict"].get("overall"), dict)
            else rep["verdict"].get("overall"),
        })
    return out


def angle_of(r: dict) -> tuple:
    """What makes two cases different angles (DESIGN.md, review point 1): the
    chart, the limit set, the report type or how the sheet was printed. The
    paper alone does not: on a media-relative sheet it is divided out."""
    return (r["chart"], r["set_id"], r["type"], r["print"])


def where(r: dict) -> str:
    return f"{r['project']}/{r['run']}/{r['date']}"


# ---------------------------------------------------------------------------
# The matrix
# ---------------------------------------------------------------------------
def coverage_matrix(root: Path) -> dict:
    from workflow.compliance_sets import ROWS, SET_BY_ID
    from workflow import measurement_report as _mr
    g = _gen()
    reps = saved_reports(root)
    selectable = sorted(g._selectable())

    metric: "dict[str, dict]" = {}
    cells: "dict[tuple, dict]" = {}
    words: "dict[str, list]" = defaultdict(list)
    reasons: "dict[str, list]" = defaultdict(list)
    for r in reps:
        for rid, row in r["rows"].items():
            w = row.get("word")
            if w:
                words[w].append(where(r))
            if row.get("reason"):
                reasons[row["reason"]].append(where(r))
            m = metric.setdefault(rid, {"trip": defaultdict(list),
                                        "pass": defaultdict(list),
                                        "valued": 0, "na": defaultdict(int)})
            if row.get("value") is not None:
                m["valued"] += 1
            if w == "N-A" and row.get("reason"):
                m["na"][row["reason"]] += 1
            side = "trip" if w == "FAIL" else "pass" if w == "PASS" else None
            if side is None:
                continue
            m[side][angle_of(r)].append(where(r))
            c = cells.setdefault((rid, r["set_id"]),
                                 {"trip": defaultdict(list),
                                  "pass": defaultdict(list)})
            c[side][angle_of(r)].append(where(r))
        if r["overall"]:
            words[f"overall {r['overall']}"].append(where(r))

    metric_rows = []
    for row in ROWS:
        m = metric.get(row.id)
        trip = dict(m["trip"]) if m else {}
        pas = dict(m["pass"]) if m else {}
        measurable = bool(m and m["valued"])
        metric_rows.append({
            "id": row.id, "label": row.label, "status": row.status,
            "measurable": measurable,
            "trip_angles": len(trip), "pass_angles": len(pas),
            "trip_examples": [v[0] for v in list(trip.values())[:4]],
            "pass_examples": [v[0] for v in list(pas.values())[:4]],
            "trip_routes": [list(k) for k in trip][:6],
            "pass_routes": [list(k) for k in pas][:6],
            "na_reasons": dict(m["na"]) if m else {},
            "why_not": ("" if measurable else
                        g.UNCOVERABLE_ROW_STATUS.get(row.status, "")),
        })

    cell_rows = []
    for row in ROWS:
        for sid in selectable:
            c = cells.get((row.id, sid))
            if c is None:
                continue
            cell_rows.append({
                "row": row.id, "set": sid,
                "set_label": SET_BY_ID[sid].label if sid in SET_BY_ID else sid,
                "trip_angles": len(c["trip"]), "pass_angles": len(c["pass"]),
                "trip_examples": [v[0] for v in list(c["trip"].values())[:3]],
                "pass_examples": [v[0] for v in list(c["pass"].values())[:3]],
            })

    codes = sorted({getattr(_mr, n) for n in dir(_mr) if n.startswith("REASON_")})
    reason_rows = [{"code": c, "count": len(reasons.get(c, [])),
                    "examples": sorted(set(reasons.get(c, [])))[:3],
                    "why_not": "" if reasons.get(c) else
                    g.UNREACHABLE_BY_DATA.get(c, "")} for c in codes]

    type_rows = []
    by_type = defaultdict(list)
    for r in reps:
        by_type[(r["type"], r["kind"])].append(where(r))
    for tid, name, _b, built in _mr.REPORT_TYPE_MENU:
        kinds = {k: len(v) for (t, k), v in by_type.items() if t == tid}
        type_rows.append({"id": tid, "name": name, "built": built,
                          "by_run_type": kinds,
                          "examples": sorted({x for (t, _k), v in by_type.items()
                                              if t == tid for x in v})[:3]})

    run_types = defaultdict(list)
    for r in reps:
        run_types[r["kind"]].append(where(r))

    locations = report_locations(root)
    index = rule_map(spec_index_rows(), {p.name for p in root.iterdir()
                                         if p.is_dir()})
    for row in index:
        for k in ("subject", "status"):
            if isinstance(row.get(k), str):
                row[k] = in_the_words_users_read(row[k])
    paper_rows = paper_facts(reps)
    return {
        "package": root.name,
        "saved_reports": len(reps),
        "projects": sorted(p.name for p in root.iterdir()
                           if p.is_dir() and (p / "project.json").is_file()),
        "spec_index": index,
        "metrics": metric_rows,
        "cells": cell_rows,
        "words": {w: {"count": len(v), "examples": sorted(set(v))[:3]}
                  for w, v in sorted(words.items())},
        "reasons": reason_rows,
        "report_types": type_rows,
        "run_types": {k: {"count": len(v), "examples": sorted(set(v))[:3]}
                      for k, v in sorted(run_types.items())},
        "locations": locations,
        "messages": message_rows(),
        "behaviours": BEHAVIOUR_DEMOS,
        "papers": paper_rows,
    }


def report_locations(root: Path) -> "dict[str, list[str]]":
    """Every kind of place a report lives in the package (K23)."""
    kinds: "dict[str, list[str]]" = defaultdict(list)
    for p in sorted(root.rglob("report_*.json")):
        rel = p.relative_to(root)
        s = str(rel)
        parts = rel.parts
        if parts[0] == "reports":
            kinds["the pack's own reports/ (across projects)"].append(s)
        elif "old" in parts:
            kinds["old/ (moved there by Delete)"].append(s)
        elif len(parts) > 2 and parts[1] == "cal":
            kinds["cal/reports/ (a calibration)"].append(s)
        elif len(parts) > 1 and parts[1] == "reports":
            kinds["<project>/reports/ (across runs)"].append(s)
        elif "verifications" in parts and parts[-3] == "verifications":
            kinds["<run>/verifications/reports/ (several dates of one run)"].append(s)
        elif "verifications" in parts:
            kinds["<date>/reports/ (one measurement)"].append(s)
        else:
            kinds["<run>/reports/ (the profiling sheet)"].append(s)
    return {k: v[:3] + ([f"... {len(v) - 3} more"] if len(v) > 3 else [])
            for k, v in sorted(kinds.items())}


def paper_facts(reps: "list[dict]") -> "list[dict]":
    """Each paper class with its source, its CIE whiteness, and the paper
    white the reports of runs printed on it actually recorded."""
    g = _gen()
    out = []
    for pc in g.PAPER_CLASSES.values():
        name = f"{pc.name} (demo)"
        runs = sorted({f"{r['project']}/{r['run']}" for r in reps
                       if r["paper"] == name})
        out.append({"id": pc.id, "name": pc.name, "lab": list(pc.lab),
                    "oba": pc.oba, "cie_whiteness": round(pc.cie_whiteness, 1),
                    "fact": pc.fact, "source": pc.source, "runs": runs})
    return out


def matrix_faults(m: dict) -> "list[str]":
    """What makes a package not shippable, as sentences."""
    faults = []
    for row in m["spec_index"]:
        if not row["answered"]:
            faults.append(f"spec index {row['section']} '{row['subject']}' is "
                          f"not mapped to any demonstration")
        for name in row["missing_projects"]:
            faults.append(f"spec index {row['section']} names {name}, which "
                          f"the package does not contain")
    for row in m["metrics"]:
        if not row["measurable"]:
            continue
        if row["trip_angles"] < 2 or row["pass_angles"] < 2:
            faults.append(f"metric {row['id']}: {row['trip_angles']} trip and "
                          f"{row['pass_angles']} pass angles (2 and 2 needed)")
    for msg in m["messages"]:
        if not msg["in_catalogue"]:
            faults.append(f"message {msg['id']} is not in the catalogue any "
                          f"more; take it out of MESSAGE_DEMOS")
    for pc in m["papers"]:
        if not pc["runs"]:
            faults.append(f"paper class {pc['id']} is printed on by no run")
    return faults


def cell_shortfalls(m: dict) -> "list[str]":
    """Cells of (row, limit set) with fewer than two angles each way. Listed,
    not fatal: a cell is one limit set's number, and several sets share the
    same rule."""
    return [f"{c['row']} x {c['set']}: {c['trip_angles']} trip, "
            f"{c['pass_angles']} pass"
            for c in m["cells"]
            if c["trip_angles"] < 2 or c["pass_angles"] < 2]


# ---------------------------------------------------------------------------
# Writing it down
# ---------------------------------------------------------------------------
def coverage_md(m: dict) -> str:
    L: "list[str]" = []
    a = L.append
    a(f"# Coverage of {m['package']}")
    a("")
    a("Computed from the saved reports of the built package by "
      "`scripts/make_release_demo_package.py`, never from the plan. "
      f"{m['saved_reports']} saved reports of single measurements were read, "
      f"across {len(m['projects'])} projects.")
    a("")
    a("An ANGLE is a different chart, limit set, report type or way of "
      "printing. The paper class is shown, but on its own it is not a new "
      "angle, because a media-relative sheet divides the paper out.")
    a("")
    a("## 1. The design record's index of rulings")
    a("")
    a("| section | subject | status | demonstrated by |")
    a("|---|---|---|---|")
    for r in m["spec_index"]:
        demos = ("superseded, nothing to show" if r["superseded"] and not r["demos"]
                 else "<br>".join(r["demos"]) or "**NOT MAPPED**")
        a(f"| {r['section']} | {r['subject']} | {r['status']} | {demos} |")
    a("")
    a("## 2. Metric rows: trip and pass angles")
    a("")
    a("| row | trips (angles) | passes (angles) | a trip | a pass | N-A reasons seen |")
    a("|---|---|---|---|---|---|")
    for r in m["metrics"]:
        if not r["measurable"]:
            continue
        flag = "" if r["trip_angles"] >= 2 and r["pass_angles"] >= 2 else " **short**"
        na = ", ".join(f"{k} ({v})" for k, v in sorted(r["na_reasons"].items()))
        a(f"| {r['label']} (`{r['id']}`){flag} | {r['trip_angles']} | "
          f"{r['pass_angles']} | {'<br>'.join(r['trip_examples'][:2])} | "
          f"{'<br>'.join(r['pass_examples'][:2])} | {na} |")
    a("")
    a("Rows no ChromIQ data can put a number on, and why:")
    a("")
    for r in m["metrics"]:
        if not r["measurable"]:
            a(f"* {r['label']} (`{r['id']}`, {r['status']}): {r['why_not']}")
    a("")
    a("## 3. Thresholds: every row against every selectable limit set")
    a("")
    a("| row | limit set | trip angles | pass angles | a trip | a pass |")
    a("|---|---|---|---|---|---|")
    for c in m["cells"]:
        a(f"| `{c['row']}` | {c['set_label']} | {c['trip_angles']} | "
          f"{c['pass_angles']} | {'<br>'.join(c['trip_examples'][:1])} | "
          f"{'<br>'.join(c['pass_examples'][:1])} |")
    short = cell_shortfalls(m)
    a("")
    a(f"Cells with fewer than two angles each way: {len(short)}.")
    for s in short:
        a(f"* {s}")
    a("")
    a("## 4. Verdict words")
    a("")
    for w, v in m["words"].items():
        a(f"* **{w}**: {v['count']} (e.g. {', '.join(v['examples'])})")
    a("")
    a("## 5. N-A reasons")
    a("")
    for r in m["reasons"]:
        a(f"* `{r['code']}`: {r['count']}"
          + (f" (e.g. {', '.join(r['examples'])})" if r["examples"] else
             f": NOT SHOWN. {r['why_not']}"))
    a("")
    a("## 6. Report types, run types, report locations")
    a("")
    for t in m["report_types"]:
        a(f"* {t['name']} (`{t['id']}`, {'built' if t['built'] else 'not built'}): "
          + (", ".join(f"{k} {n}" for k, n in sorted(t["by_run_type"].items()))
             or "no saved report"))
    a("")
    for k, v in m["run_types"].items():
        a(f"* run type {k}: {v['count']} saved reports (e.g. {', '.join(v['examples'])})")
    a("")
    for k, v in m["locations"].items():
        a(f"* {k}: {'; '.join(v)}")
    a("")
    a("## 7. Messages (§M)")
    a("")
    for msg in m["messages"]:
        a(f"* **{msg['id']}** {msg['title']}: "
          + ("; ".join(msg["demos"]) or "NOT DEMONSTRATED"))
    a("")
    a("## 8. Behaviours worth a help page")
    a("")
    for k, v in m["behaviours"].items():
        a(f"* **{k}**: {'; '.join(v)}")
    a("")
    a("## 9. Paper classes")
    a("")
    for p in m["papers"]:
        a(f"* **{p['name']}**, L* {p['lab'][0]}, a* {p['lab'][1]}, "
          f"b* {p['lab'][2]}, CIE whiteness {p['cie_whiteness']} (D50), "
          f"brighteners: {p['oba']}. {p['fact']} Source: {p['source']}. "
          f"Printed on by: {', '.join(p['runs']) or 'nothing'}.")
    a("")
    return "\n".join(L) + "\n"


PROJECT_PURPOSE = {
    "Report-Limits-Threshold-Series": "a dated series: every judged row crosses on one date and recovers on the next",
    "Report-Limits-Isolated-Rows": "rows that cannot cross alone, isolated by a run's own edited column",
    "Report-Limits-Set-Compare": "one measurement judged by ChromIQ default, tight and Quick check",
    "Report-Limits-Report-Types": "one run per report type, and a run holding several",
    "Report-Limits-Report-Folders": "every place a report can live, legacy and deleted reports, a calibration",
    "Report-Limits-Report-Folders-Second": "a second project for reports across projects",
    "Report-Limits-Custom-Columns": "the two Custom ISO columns with numbers",
    "Report-Limits-Border-Conditions": "a sheet under 20 patches, a raw sheet, an unrecorded printing",
    "Report-Limits-Profile-Gamut": "a From Profile Gamut chart: paper white, solids, CMY hue",
    "Report-Limits-Strip-And-Gamut": "the control strip, the surface of the cube, the most saturated quarter",
    "Report-Limits-Every-Limit-Set": "every judgeable row against every selectable limit set, first route",
    "Report-Limits-Paper-Classes": "five real paper classes, each on its own route",
    "Report-Limits-Border-Values": "exactly on a limit, 0.001 over, 0.001 under, on four rows and sets",
    "Report-Limits-Second-Route": "every cell of the limit-set matrix again, on a different chart and paper",
    "Report-Limits-Renamed": "a project renamed after a report across projects was written",
    "Report-Limits-Evenness": "evenness across the sheet: judged, too small, too noisy, too little of the page, and the noise just either side of its limit",
    "Report-Limits-Every-Metric": "one From Profile Gamut chart that answers every metric: all twenty passed, then all twenty failed",
    "Report-Notes-Every-Reason": "every reason a row can read N-A, and older report shapes",
}


def package_readme(m: dict, limit_readme: str, notes_lines: "list[str]",
                   faults: "list[str]") -> str:
    from make_evenness_demo import __doc__ as even_doc
    L: "list[str]" = []
    a = L.append
    ver = m["package"].split("_v", 1)[-1]
    title = f"ChromIQ demo projects, version {ver}"
    a(title)
    a("=" * len(title))
    a("")
    a("Projects to try every part of ChromIQ's Measurement Report without a")
    a("printer or an instrument: every limit, every metric, every verdict word,")
    a("every reason a row can read N-A, every report type and every place a")
    a("report lives, each from more than one side.")
    a("")
    a("HOW TO USE IT")
    a("")
    a("1. Unzip the archive anywhere.")
    a("2. Open ChromIQ Preferences, Paths, and set 'Default output folder'")
    a(f"   to the unzipped folder, {m['package']}.")
    a("   Every project below then appears in the project list.")
    a("3. Open a project, pick a run, and open the Measurement Report.")
    a("")
    a("Every measurement is SIMULATED: real ArgyllCMS charts and profiles, with")
    a("readings designed so each date crosses exactly the limits it says it")
    a("does. It is a picture of the report's behaviour, not a measurement of")
    a("any printer. It holds no Fogra or Idealliance data and nobody's")
    a("private measurements; where a run is judged against ISO 12647-7 or")
    a("ISO 12647-8, the numbers are the values only that ChromIQ ships, with")
    a("no text, table or figure of either standard.")
    a("")
    a("THE PROJECTS")
    a("")
    for p in m["projects"]:
        a(f"  {p}")
        a(f"      {PROJECT_PURPOSE.get(p, '')}")
    a("")
    a("THE PAPERS")
    a("")
    a("Five classes of real paper, each with a typical paper white under D50,")
    a("rounded. The values are ours; the fact each rests on is published, and")
    a("named:")
    a("")
    for p in m["papers"]:
        a(f"  {p['name']}")
        a(f"      L* {p['lab'][0]}  a* {p['lab'][1]}  b* {p['lab'][2]}   "
          f"CIE whiteness {p['cie_whiteness']}   brighteners: {p['oba']}")
        for line in _wrap(p["fact"], 68):
            a(f"      {line}")
        for line in _wrap("Source: " + p["source"], 68):
            a(f"      {line}")
        a(f"      Printed on by: {', '.join(p['runs']) or 'nothing'}")
        a("")
    a("A run's profile is built from a sheet printed on its paper, so the paper")
    a("white its profiling sheet and every sheet printed through the profile")
    a("record is that paper's (for example 96.0 on the glossy paper, 94.5")
    a("on the rag). Two kinds of sheet do NOT show the class, and say so: a")
    a("sheet judged in absolute Lab (its printing not recorded), and a From")
    a("Profile Gamut chart. On both, every patch, the paper included, is put at")
    a("its designed distance from the chart's own aim, because that distance IS")
    a("what the date is designed to show. Runs not named here print on the")
    a("pack's default matte paper, 95.5 / 0.2 / 1.4.")
    a("")
    a("COVERAGE")
    a("")
    measurable = [r for r in m["metrics"] if r["measurable"]]
    ok = [r for r in measurable if r["trip_angles"] >= 2 and r["pass_angles"] >= 2]
    live = [r for r in m["spec_index"] if not r["superseded"]]
    a(f"{len(ok)} of the {len(measurable)} metric rows ChromIQ can measure are")
    a("tripped from at least two angles and passed from at least two.")
    a(f"{sum(1 for r in live if r['demos'])} of the {len(live)} live rulings in the design")
    a("record's index name the projects that demonstrate them.")
    a("COVERAGE.md lists every rule, row, limit, word, reason, type, location")
    a("and message with the projects that exercise it.")
    if faults:
        a("")
        a("NOT YET COVERED:")
        for f in faults:
            a(f"  {f}")
    a("")
    a("")
    a("=" * 72)
    a("THE REPORT-LIMIT PROJECTS IN DETAIL")
    a("=" * 72)
    a("")
    L.append(limit_readme.rstrip())
    a("")
    a("")
    a("=" * 72)
    a("Report-Limits-Evenness")
    a("=" * 72)
    a("")
    doc = (even_doc or "").strip().split("\n    python", 1)[0]
    L.append(doc)
    a("")
    a("")
    a("=" * 72)
    a("Report-Limits-Every-Metric")
    a("=" * 72)
    a("")
    from make_every_metric_demo import __doc__ as every_doc
    L.append((every_doc or "").strip().split("\n    python", 1)[0])
    a("")
    a("")
    a("=" * 72)
    a("Report-Notes-Every-Reason")
    a("=" * 72)
    a("")
    L.extend(notes_lines)
    a("")
    return for_the_reader("\n".join(L) + "\n")


#: Developer references a README handed to users must not carry
#: (re-challenge R2 of beta 39, #21): issue and comment numbers, the design
#: record's ruling codes, and how a driver saw something. The generators'
#: own docstrings keep them; the reader's copy does not.
_REF = (r"(?:#\d+|K\d+|E\d+(?: at 60 %)?|beta \d+|B8-\d+|\d{10}"
        r"|Knut(?:,)?(?: \d{4}-\d\d-\d\d| \d{10})?)")
_DEV_PATTERNS = (
    # a parenthesis that holds nothing but references goes, with its space
    (r"[ \t]*\((?:%s)(?:[ ,]+%s)*\)" % (_REF, _REF), ""),
    # references leading a parenthesis that says more: "(#182 K29, so ..."
    (r"\((?:%s)(?:[ ,]+%s)*,\s*" % (_REF, _REF), "("),
    # references closing one: "... (the drift, #182 K29)"
    (r",\s*(?:%s)(?:[ ,]+%s)*\)" % (_REF, _REF), ")"),
    # a bare ruling code leading a ruling: "Knut's E8 ruling"
    (r"\b(Knut's) E\d+ (ruling)", r"\1 \2"),
    # Python identifiers in backticks are the generator's, not the reader's
    (r"\s*\(`[A-Z0-9_]+`, ", " ("),
    (r"so the rows can be driven on screen", "so the rows can be seen judged"),
)


#: B8-1452 (beta 45 challenge 1, F6): Knut, #182 5849392788, "The word drift
#: is not used at all". The design record's index quotes the word where it
#: records that very ruling, and the package prints the index; these say the
#: same in the words the app uses. `retired_words_in` fails --verify on any
#: the list does not cover, so a new index row cannot bring the word back.
_RETIRED_WORDING = (
    (r'the analysis of "drift"', "the analysis of the word for a change"),
    (r'"drift" not used in the report', 'a change called "change" in the report'),
    (r'the mixed opening without "drift"', 'the mixed opening saying "change"'),
)
_RETIRED = re.compile(r"(?i)\bdrift")


def in_the_words_users_read(text: str) -> str:
    """*text* with the design record's quotations of the retired word said
    as the app says them (`_RETIRED_WORDING`)."""
    for pat, rep in _RETIRED_WORDING:
        text = re.sub(pat, rep, text)
    return text


def retired_words_in(root: Path) -> "list[str]":
    """Every text a user of the package reads that still says drift: the
    README, the coverage files, and each run's description and notes."""
    out = []
    names = [root / n for n in ("README.txt", "COVERAGE.md",
                                "coverage-matrix.json")]
    names += sorted(root.glob("*/runs/*/meta.json"))
    names += sorted(root.glob("*/project.json"))
    for f in names:
        if not f.is_file():
            continue
        text = f.read_text(encoding="utf-8", errors="replace")
        if f.name == "meta.json":
            try:
                doc = json.loads(text)
            except ValueError:
                doc = {}
            text = " ".join(str(doc.get(k) or "")
                            for k in ("description", "notes"))
        for m in _RETIRED.finditer(text):
            out.append(f"{f.relative_to(root)}: ..."
                       f"{text[max(0, m.start() - 40):m.end() + 30]}...")
    return out


def for_the_reader(text: str) -> str:
    """*text* with the developer references in `_DEV_PATTERNS` taken out."""
    for pat, rep in _DEV_PATTERNS:
        text = re.sub(pat, rep, text)
    return text


def developer_notes_in(text: str) -> "list[str]":
    """Every line of *text* that still carries a developer reference: an
    issue or comment number, a ruling code, a script path or a driver's
    "seen on screen". Empty for a README fit to ship."""
    bad = re.compile(r"#\d{2,}|\b\d{10}\b|\bK\d{1,2}\b|\bB8-\d+|scripts/"
                     r"|\.py\b|seen on screen|\.venv")
    return [ln for ln in text.splitlines() if bad.search(ln)]


def _wrap(text: str, width: int) -> "list[str]":
    import textwrap
    return textwrap.wrap(text, width) or [""]


# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
def _is_text(p: Path) -> bool:
    return p.suffix.lower() in TEXT_SUFFIXES


def neutralise_paths(root: Path) -> int:
    """Rewrite the build folder in every text file to `NEUTRAL_PREFIX`.

    Returns how many files changed. Every spelling of the folder is replaced
    (`/tmp` is `/private/tmp` on macOS, and a resolved path may differ from
    the one a generator was handed), longest first so no half-replacement is
    left behind."""
    spellings = {str(root), str(root.resolve())}
    for s in list(spellings):
        if s.startswith("/private/"):
            spellings.add(s[len("/private"):])
    target = f"{NEUTRAL_PREFIX}/{root.name}"
    order = sorted(spellings, key=len, reverse=True)
    changed = 0
    for p in root.rglob("*"):
        if not p.is_file() or not _is_text(p):
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        new = text
        for s in order:
            new = new.replace(s, target)
        if new != text:
            st = p.stat()
            p.write_text(new, encoding="utf-8")
            os.utime(p, (st.st_atime, st.st_mtime))
            changed += 1
    return changed


LEAK_RE = re.compile(r"(/Users/[^/\s\"']+|/private/(?:tmp|var)/|/home/[^/\s\"']+|"
                     r"[A-Z]:\\\\Users\\\\)")


def path_leaks(root: Path) -> "list[str]":
    """Any text file that still names a home folder or a temp folder."""
    out = []
    for p in sorted(root.rglob("*")):
        if not p.is_file() or not _is_text(p):
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        m = LEAK_RE.search(text)
        if m:
            out.append(f"{p.relative_to(root)}: {m.group(0)}")
    return out


# ---------------------------------------------------------------------------
# Build, zip, verify
# ---------------------------------------------------------------------------
def build(parent: Path) -> "tuple[Path, int, list[str]]":
    """Build the package into *parent*. Returns (folder, the limit
    generator's exit code, the matrix faults)."""
    import make_evenness_demo as even
    import make_every_metric_demo as every
    import make_notes_demo as notes
    g = _gen()
    parent = Path(parent).resolve()
    root = parent / root_name()
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    # THE TWO SMALLER GENERATORS FIRST, so the limit generator's own coverage
    # (which reads every Report-Limits-* folder) sees the evenness rows judged.
    even.build(root)
    every.build(root)
    _nroot, notes_lines = notes.build(root)
    rc = g.main([str(root)])
    limit_readme = (root / "README.txt").read_text(encoding="utf-8")
    m = coverage_matrix(root)
    faults = matrix_faults(m)
    (root / "coverage-matrix.json").write_text(json.dumps(m, indent=2),
                                               encoding="utf-8")
    (root / "COVERAGE.md").write_text(coverage_md(m), encoding="utf-8")
    (root / "README.txt").write_text(
        package_readme(m, limit_readme, notes_lines, faults), encoding="utf-8")
    n = neutralise_paths(root)
    print(f"\npaths: {n} files rewritten to {NEUTRAL_PREFIX}/{root.name}")
    for f in faults:
        print(f"  MATRIX: {f}")
    short = cell_shortfalls(m)
    print(f"matrix: {len(m['metrics'])} rows, {len(m['cells'])} cells, "
          f"{len(short)} cells short of 2+2, {len(faults)} faults")
    return root, rc, faults


def make_zip(root: Path) -> Path:
    out = root.parent / (root.name + ".zip")
    if out.exists():
        out.unlink()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(root.rglob("*")):
            if p.name == ".DS_Store" or p.is_dir():
                continue
            zf.write(p, str(Path(root.name) / p.relative_to(root)))
    return out


def verify(path: Path) -> "list[str]":
    """Why a built package (folder or zip) is not shippable. Empty = ship."""
    path = Path(path)
    tmp = None
    try:
        if path.suffix.lower() == ".zip":
            if not path.is_file():
                return [f"no such archive: {path}"]
            tmp = Path(tempfile.mkdtemp(prefix="chromiq-demo-verify-"))
            with zipfile.ZipFile(path) as zf:
                zf.extractall(tmp)
            tops = [p for p in tmp.iterdir() if p.is_dir()]
            if len(tops) != 1:
                return [f"the archive holds {len(tops)} top folders, not one"]
            root = tops[0]
        else:
            root = path
        if not root.is_dir():
            return [f"no such folder: {root}"]
        g = _gen()
        gaps = list(g.verify_pack(root))
        for name in ("Report-Limits-Evenness", "Report-Notes-Every-Reason",
                     "Report-Limits-Every-Metric"):
            if not (root / name / "project.json").is_file():
                gaps.append(f"project missing: {name}")
        for name in ("README.txt", "COVERAGE.md", "coverage-matrix.json",
                     "intended-vs-actual.json"):
            if not (root / name).is_file():
                gaps.append(f"file missing: {name}")
        if not re.fullmatch(r"ChromIQ-Demo-Projects_v.+", root.name):
            gaps.append(f"the package folder is called {root.name}")
        try:
            results = json.loads((root / "intended-vs-actual.json")
                                 .read_text(encoding="utf-8"))
            for r in results:
                if g._misses(r):
                    gaps.append(f"design missed: {r['project']}/{r['run']}/"
                                f"{r['date']}")
        except (OSError, ValueError):
            pass
        # THE MATRIX IS RECOMPUTED FROM THE FILES, not read from the json the
        # build wrote: a package edited after it was built must not verify on
        # the strength of its own old claim.
        gaps += matrix_faults(coverage_matrix(root))
        gaps += [f"path of the build machine left in {x}"
                 for x in path_leaks(root)]
        gaps += [f"the retired word in {x}" for x in retired_words_in(root)]
        return gaps
    finally:
        if tmp is not None:
            shutil.rmtree(tmp, ignore_errors=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("parent", nargs="?", default=str(REPO / "dist"),
                    help="folder to build the package in (default: dist/)")
    ap.add_argument("--zip", action="store_true",
                    help=f"also write {zip_name()} beside the folder")
    ap.add_argument("--verify", default="",
                    help="check a built package (folder or .zip) and exit")
    args = ap.parse_args(argv)
    if args.verify:
        gaps = verify(Path(args.verify))
        for x in gaps:
            print(f"  {x}")
        print(f"{'NOT SHIPPABLE' if gaps else 'complete'}: {args.verify}")
        return 2 if gaps else 0
    root, rc, faults = build(Path(args.parent))
    if args.zip:
        z = make_zip(root)
        print(f"archive: {z}  ({z.stat().st_size / 1e6:.1f} MB)")
    print(f"written to {root}")
    return 1 if (rc or faults) else 0


if __name__ == "__main__":
    # A FILE GENERATOR, NOT A DRIVER: nothing here opens a window. The two
    # smaller generators import Qt-backed layout code, and without this they
    # would try to reach the window server for no reason.
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    sys.exit(main())
