# Developer note — the per-run working-folder layout

ChromIQ stores each profiling project as a folder under
`~/ChromIQ/<target-name>/` (or the custom output path). The structure and all
path construction are owned by `core/file_manager.py` via three classes:
`Project`, `Run`, and `Calibration`.

## The layout

```
<target-name>/                       # = sanitised project name (spaces → hyphens)
  project.json                       # manifest (schema_version 2 since #127)
  Where are my files.txt             # folder guide (from ui.file_guide)
  cal/                               # optional; one calibration shared by all runs
    <target-name>-cal.ti1 / .ti2 / .cht / .ps
    <target-name>-cal_NN.tif
    <target-name>-cal.ti3            # calibration measurement
    <target-name>-cal.cal            # printcal output (stem-coupled to -cal.ti3)
    <target-name>-cal.icc
    <target-name>-cal.channels.json
    exports/                         # the cal chart's hand-off sidecars (#127)
    chart/                           # the chart a measurement was taken with
                                     #   (Restore Used Chart reads this)
    .chart-stash-<pid>-<n>/          # transient: the chart being replaced,
                                     #   while the new one is built. Dropped on
                                     #   success, restored on failure, settled
                                     #   by Project.load if the app died.
    old/                             # earlier calibrations — never deleted.
                                     #   ONLY made when something was measured
                                     #   (the owner's ruling, 2026-09-02): an
                                     #   unmeasured chart is an experiment and
                                     #   leaves nothing.
      <YYYY-MM-DD_HHMMSS>/           # one folder per MEASURED rebuild; _2, _3 …
                                     #   if two land in the same second
        <target-name>-cal.ti3 / .cal / .icc    # what cannot be regenerated
        meta.json                    # a COPY; the live one stays in cal/
        chart/                       # the chart that was replaced, whole:
          <target-name>-cal.ti1 / .ti2 / .channels.json / _NN.tif
          exports/                   # …and its hand-off sidecars
    meta.json
  exports/                           # Tools-menu exports (project-wide)
    <target-name>-i1profiler.txt
    <target-name>-i1profiler.pxf
  To be printed/                     # black and white mode Beta (4.3.138): the
    <picture>_ChromIQ-BW_<settings>_<date>.tif   # corrected copies the person
                                     #   prints, from every run of the project
                                     #   (`Project.to_be_printed_dir`). Made when
                                     #   the first copy is saved; the same name on
                                     #   disk and in the texts, in every language.
                                     #   The person's files: ChromIQ never changes,
                                     #   overwrites or removes one by itself
  runs/
    run1/                            # one folder per profile build
      <target-name>.ti1 / .ti2 / .cht / .cie / .ps / .pdf / .channels.json / .strips.json
      <target-name>_NN.tif           # NN = page index (a real ordinal, not state)
      <target-name>.ti3              # the measurement (chartread output)
      <target-name>.confirmed.json   # #182 K4: re-read-confirmed patches, keyed to the .ti3's sha256
      <target-name>.icc              # the profile (colprof output)
      greyscale.icc / greyscale.json # role-named; black and white mode Beta
                                     #   (4.3.138): the black and white profile and
                                     #   what it was made from. An earlier pair goes
                                     #   to old/<date>/
      Black and white only.icc       # role-named; the same Beta (4.3.139): the same
                                     #   correction as an RGB profile for picture
                                     #   programs. "Install Profile" copies this one
      preconditioning.ti3 / .icc     # role-named; seeded from a parent run
      merged.ti3 / merged.icc        # role-named; build-time refinement merge
      calibrated.icc                 # role-named; applycal output
      reads/                         # present only when averaging is used
        read1.ti3 / read2.ti3 / …
      pages/                         # i1iO Beta only: an i1iO chart of several
        page1.ti3 / page2.ti3 / …    #   pages, one Measure Chart file per sheet;
                                     #   <stem>.ti3 is written once all are in
      reports/                       # #127: things ChromIQ tells the user
        Quality_Check_N_<name>.txt / Refine_Strips_<name>.txt / report_*.json
        strip_diagnostics_<stamp>.json  # 4.3.148: the light along refused strips
      exports/                       # #127: hand-off files for other programs
                                     # …and the printed sheets of an i1iO chart in
                                     #   pieces: <stem>-sheet_01.tif, <stem>-sheets.json
                                     #   (derived, rebuilt whenever they do not fit)
        <name>-colours.txt / <name>-i1profiler.txt / .pxf
      cache/                         # #127: tool intermediates — always safe to delete
        *-patchbox.cht / *-sample.cht / *-diag.tif
        fd9-preview-<hash>.png       # FD-9 (Beta): the Measure tab's layout preview
      camera/                        # camera printer Beta (4.3.107): a camera
        <name> camera reference.icc  #   reference made from this run's chart
        <name> camera reference.ti3  #   (camera RGB with the run's XYZ, what
        <name>.camera.json           #   colprof took) and its record
      <name>.camera.json             # camera printer Beta: this run's measurement
                                     #   was made with a camera (the link to the
                                     #   reference, EXIF, checks); its <name>.ti3
                                     #   carries CHROMIQ_MEASURED_WITH "camera"
      cache/camera-measure/          # camera printer Beta: the per-page camera RGB
      <target-name>.fd9.json         # FD-9 (Beta): the physical grid and marks
      fd9-sessions/                  # FD-9 (Beta): one folder per Start (Run.fd9_sessions_dir)
        <session id>/                #   scan.pgm, wire/, progress.json, the
                                     #   staged measurement, metadata; filed.json
                                     #   once its measurement was saved
      isis-scans/                    # i1iSis drive (Beta): Run.isis_scans_dir
        isis-raw-scans-<YYYYMMDD-HHMMSS>[-pageN].json   # what the i1iSis sent, one
                                     #   file per page (-pageN on a chart of several)
      <target-name>.i1io.json        # i1iO (Beta): marks, strips, patches in mm (Run.i1io_side_file)
      i1io-table/                    # i1iO table drive (Beta, since 4.3.45): Run.i1io_table_dir
        <YYYYMMDD-HHMMSS>[_N]/       #   one folder per START (Run.i1io_table_session_dir):
          session.log                #   the session log (Run.i1io_table_log)
          <row>.plan_and_result.json #   per row, named by workflow/i1io/table/scan.py:
          <row>.spec.csv / .cut.ti3 / .cut.json   # raw stream, cut, cut record
          SCAN_MOVE_MAY_BE_PENDING.txt   # only after a strip move that may still wait
                                     #   for the lamp (Run.i1io_table_pending_marker)
          row-<n>/<page_row>.*        #   per spot row (step 7): the reader's row chart and
                                     #   .ti3, the job's .row.json and .readings.csv
          measurement.ti3            #   the readings as one measurement (partial or complete,
                                     #   Run.i1io_table_measurement); measurement_ti3 only on Save
          discarded.json             #   only after Discard: these readings are never used
      meta.json
    run2/ …
```

**FD-9 session folders** (PR #213, the Konica Minolta FD-9 Beta written and
contributed by lessbones). Every Start on an FD-9 chart records what the
instrument sent in `fd9-sessions/<session id>/` beside the chart: for a
profiling chart the run folder, for a verification chart the run's
`verifications/` folder. That is what a Resume continues from and what a fault
is looked into with. The retention rule (`workflow/fd9/sessions.py`,
applied whenever an FD-9 read ends): **kept** are every session that filed
data (it carries `filed.json`, or the `.ti3` beside the chart or one in
`old/` names it in `FD9_SOURCE_SESSIONS` / `CHROMIQ_FD9_SESSION`) and every
session that can still be resumed or is running; **deleted** is a session that
ended without filing anything and cannot be resumed, **except the newest such
one**, which stays for diagnosis. The layout preview goes to the run's
`cache/`, also for a verification chart. None of this is under the system temp
folder, so `scripts/session_cleanup.py` and the suite's temp sweep never touch
it (and must not: it is the user's project).

**i1iSis raw scans** (the i1iSis Beta's drive). Every START keeps what the
i1iSis sent in `isis-scans/` beside the chart: the run folder, the run's
`verifications/` folder or `cal/`. One file per page, written when the page has
been read and its sheet fed out, or when the measurement ended early; it names
the chart by its checksum and says how the page ended. ChromIQ only writes these
files, and never deletes them. Until 4.3.147 they were written to `cache/`, all
pages in one file at the end, and the next chart made in the run swept them;
those files have the same form and may be deleted.

**i1iO table sessions** (the i1iO Beta's table drive; the paths exist since
2026-11-17, and the Measure tab's table panel writes them since 4.3.45, for a
profiling run, the calibration chart and a run's verification chart alike).
The measurement itself is the run's own
`<target-name>.ti3`, as for every instrument. What the table and the i1Pro 2
sent during one START (row plans, raw reading streams, the cut of each row,
the session log, and the marker a strip move that may still be waiting for the
lamp leaves) goes into `i1io-table/<stamp>/` at the run root. Not into
`cache/`: those are readings and a safety marker, which no tool can recreate,
and `cache/` is the folder whose deletion never loses data. Inside a session
folder the table modules (moved unchanged from the tester program) name their
own files; every folder and the log come from `Run`. Session folders stay in
the run's folder: a discarded one may be moved to `old/i1io-table/<stamp>/`
(`session_end.set_aside`), never deleted, and a session read from another
chart (replaced, made again or restored) or for another dated verification is
never completed into this one (the session records its chart's checksum and
the verification's date, review 12).

**The v2 rule (#127):** everything a user prints, installs or measures stays
at the run root (the Argyll tools are stem+cwd coupled there — chartread runs
with `cwd = ti1.parent`, colprof with `cwd = ti3.parent`, printtarg writes next
to the `.ti1`); the ChromIQ-only paperwork lives in three sub-folders with a
fixed vocabulary: `reports/` (quality checks, refine lists, measurement
reports), `exports/` (hand-off files, same name and meaning as the
project-level folder), `cache/` (intermediates any tool can recreate —
deleting never loses data). External folders (a browsed `.ti3`, a scan
directory) get the same sub-folders via the module-level helpers
`reports_subdir()` / `exports_subdir()` / `cache_subdir()` +
`ensure_subdir()` (which falls back to the parent on read-only volumes).

The **chart's own files** (`.ti1`/`.ti2`/`.ti3`/`.icc`/page TIFFs/`.cht`/`.ps`/
`.channels.json`) carry the sanitised project name as their stem — so
printtarg stamps it on the printed sheet, the built ICC is self-identifying in
ColorSync and Finder, and the install path in the Check tab copies it to the
system folder as `<target-name>.icc`. The **derived/intermediate files** stay
role-named (`reads/readN.ti3`, `preconditioning.*`, `merged.*`,
`calibrated.icc`) — they never go on a printed sheet and the role name is
clearer at a glance than `<target-name>_merged.ti3` would be.

Calibration uses `<target-name>-cal` so its printed sheet shows the project
name (you can tell which project the cal target belongs to) AND is
distinguishable from the profiling chart, which lives in `runs/<id>/` under
the bare project name.

## The one rule

**Role is encoded in the filename within a folder; the folder disambiguates
context.** `runs/run1/chart.ti3` and `runs/run2/chart.ti3` are the same role in
different runs. There are no `pre_`/`cal_` prefixes and no
`_readN`/`_average`/`_merged` suffixes — the folder boundary does that work.

This kills several whole bug classes that the old flat-folder + prefix/suffix
scheme allowed:

- **Cross-run averaging collision** — run 2's `reads/` cannot see run 1's, so
  averaged reads can never be double-counted into a refinement merge.
- **Suffix-stem collisions** — no `set_ti3_path` stripping of `_average`/`_readN`
  to recover a `.ti2`; `chart.ti3` sits next to `chart.ti2`.
- **`.json`-as-CGATS confusion** — pre-conditioning data is a real
  `preconditioning.ti3`, not CGATS hidden under a `.json` name.

## Why Argyll-natural stems (`chart.ti3`, `chart.icc`)

chartread and colprof are **stem-coupled**: reading `chart.ti2` writes
`chart.ti3`; reading `chart.ti3` writes `chart.icc`. Naming the measurement
`measurement.ti3` or the profile `profile.icc` would force a rename after every
tool — reintroducing exactly the stem fragility this layout removes. So the
canonical measurement is `chart.ti3` and the profile is `chart.icc`. The
per-run folder supplies the role context the generic stem lacks.

A refinement merge is the exception that proves the rule: `average -m` writes a
throwaway `merged.ti3`, colprof builds `merged.icc` from it, and
`Run.built_profile_icc()` returns `merged.icc` when present (else `chart.icc`).
Check & Refine always works from the clean `chart.ti3` (Architecture D).

## The API

| Class | Responsibility |
|-------|----------------|
| `Project` | `project.json` manifest; `create` / `load` / `create_or_load`; `current_run()`, `new_run(preconditioning_from=…)`, `all_runs()` (number order), `ordered_run_ids()` (the order the person chose with Change Order, stored as the optional `run_order` key: `[{"id", "uid"}]`, display only, written only when it differs from number order); `calibration`, `exports_dir` |
| `Run` | every path in a run folder (`chart_ti1`, `measurement_ti3` → `chart.ti3`, `profile_icc` → `chart.icc`, `merged_ti3/_icc`, `calibrated_icc`, `preconditioning_ti3/_icc`); `reads()`, `next_read_path()`, `promote_measurement_to_read()`, `clear_reads()`, `reset_chart_artefacts()`, `built_profile_icc()` |
| `Calibration` | the `cal/` folder (`cal_path`, `ti1/.ti2/.ti3/.icc`, `chart_tiffs()`, `exists()`, `live_files()`, `result_files()`, `chart_files()`, `archive_to_old()`, `reset()`) |

`Calibration.reset()` has two branches and `result_files()` picks between them.

**Something was measured** — a `.ti3`, a `.ti3.engine-partial`, a `.cal` or a
profile built from them — and the calibration is **archived, not deleted**.
Results go to the top of `cal/old/<date_time>/` and the whole chart goes to
`cal/old/<date_time>/chart/`; see the method's own docstring for why the chart
is one level down.

**Nothing was measured** and the chart is an **experiment**: `reset(stash=True)`
sets it aside in a hidden `.chart-stash-*` folder and the build's one exit,
`ChartCreator._finish`, calls `settle_chart_stash(built=…)` — dropping it when a
replacement was really written, putting every byte back when the build failed,
was stopped, or was killed with the app (`Project.load` settles one a dead
process left). No `cal/old/` folder is made. The owner ruled this on 2026-09-02;
it is what a profile run has done since `93ba45ee`, and what K6 asked for.

Two notes lie in such a folder (`core/keep_files.py`, 4.3.139). `.complete` is
written after the last file has been moved in: without it ChromIQ ended in the
middle, so `Project.load` puts back what is there and removes nothing from the
folder. `.in-use` is kept locked by the ChromIQ that builds, so a second one
that opens the project leaves the folder alone; the system drops the lock when
a process ends, so what a crash left is settled at the next start as before. On
a disk that cannot lock files the second ChromIQ cannot know. A project moved
while a build runs is settled when it is opened at its new place. The copy of the
profiling chart (`.profiling-chart-*`) is locked the same way.

`chart_files()` is defined by subtraction (live, minus results) so a sidecar
nobody has added yet is covered by construction — and it is what the calibration
hands to `settle_chart_stash` as "what a failed build may have left behind",
which is the only part of the stash mechanism a run and a calibration do
differently.

Two entry points:

- `FileManager.project()` — the current target's `Project` (created on first
  access, cached until `set_target_name` changes).
- `Run.for_dir(run_dir)` — a project-less `Run` bound to an explicit folder, for
  path operations where threading the whole `Project` through isn't worth it
  (e.g. the Measure tab deriving the run from the chart's `.ti1` parent).

**Never build a working-folder path by string concatenation outside these
classes.** Adding a new artefact means adding a property to `Run` (and, if it
should be wiped on chart regeneration, listing it in `reset_chart_artefacts`).

## Key flows

- **First profile** — `Project.create` makes `run1`; chart_creator runs in
  `runs/run1/` with stem `chart`; chartread writes `chart.ti3`; colprof writes
  `chart.icc`.
- **Calibration target** — `cal_target=True` routes chart_creator to `cal/`
  with stem `calibration`; detection elsewhere is "ti3 lives in `cal/`".
- **Averaging** — "Measure again" moves `chart.ti3` → `reads/readN.ti3`;
  "Average all reads" runs `average reads/*.ti3` back into `chart.ti3`.
- **Pre-conditioning refinement** — "Use as pre-conditioning profile" makes
  tab_chart capture the parent run id; at Generate-click,
  `Project.new_run(preconditioning_from=parent)` copies the parent's
  `chart.ti3`/`chart.icc` into the new run as `preconditioning.ti3`/`.icc` and
  makes it current. Build-time merge → `merged.ti3` → `merged.icc`.
- **External `-c` profile** — `chart_creator._import_external_preconditioning`
  copies a vendor `.icc` (and sibling `.ti3` when refinement is on) into the
  run as `preconditioning.*`.
- **Session restore** — only `session_target_name` is persisted; every artefact
  path is re-derived from `project.current_run()`.

## Migration

`project.json` carries a `schema_version`; the current format is **2**
(`SCHEMA_VERSION` in `core/file_manager.py`).

- **1 → 2** (#127): `Project.load` migrates in place — creates the
  `reports/` / `exports/` / `cache/` sub-folders per run (and `cal/exports/`)
  and moves only files matching the exact patterns ChromIQ itself writes
  (`_MIG_REPORTS` / `_MIG_CACHE` + the exact sidecar names). User files are
  never touched, nothing is renamed or deleted, the chart chain is explicitly
  protected (even for project names ending in a pattern tail, e.g.
  "X-sample"). Idempotent: a crash mid-migration is healed by loading again.
  The README is regenerated (the one deliberate overwrite). In-place loads
  from a `.ti2`/`.txt` also migrate — `_handle_inside`'s Continue branch runs
  `Project.load`.
- **Too-new schema**: the project opens normally with
  `Project.schema_too_new = True` (valuables sit in the same place in every
  format), and the main window shows a "please update ChromIQ" note at
  session restore. Never downgrade `schema_version`.
- **Pre-project-json folders** (the pre-redesign flat layout): still no
  migration — session restore skips them (the `project.json` existence check
  bails); the user starts fresh.

The full migration matrix is tested in `tests/test_folder_layout_v2.py`
against the frozen schema-1 fixture in `tests/golden/project_v1/` (generated
by `make_v1_fixture.py` against the pre-#127 code — do not regenerate it with
current code). The golden folder-manifest tests in
`tests/test_folder_layout_e2e.py` pin the complete v2 tree per workflow
stage.

## Known edge cases (deferred, not bugs yet)

1. ~~README backfill doesn't run on in-place loads.~~ **Fixed in #127** —
   the "Continue" branch of `_handle_inside` (both loaders) now calls
   `Project.load` on the discovered root, which also runs the v1→v2
   migration for in-place loads.

2. **`.txt` saved into a project's `exports/` folder.** If a user saves
   an i1Profiler measurement `.txt` directly into `<project>/exports/`
   (instead of somewhere outside that ChromIQ then imports), `resolve_txt`
   sees it as "inside the project" and "Continue" runs `txt2ti3` in
   `exports/` — producing `<stem>.ti3` and (via Build Profile) `<stem>.icc`
   in `exports/`, *outside* the runs structure. Unlikely workflow
   (i1Profiler doesn't default to writing into ChromIQ's `exports/`), but
   if it ever bites, the fix is to special-case `parent.name == "exports"`
   in `_handle_inside` and route to the import flow instead.


FD-9 multi-page measurements retain one `fd9-sessions/<id>/` per Start. Its
`page-NNN/` folders hold the physical page definition, chart subset and the
existing acquisition evidence under `capture/`; the parent staged TI3 and
metadata bind the pages into one result. Retention acts on the parent session,
so it cannot delete an earlier sheet of a filed or resumable measurement.
