"""Bar-aware import of an external chart into a project, per the shared
Profile-run / Run-type target (#130, unified file-handling model).

Pure file logic — **no Qt** — so the whole combination matrix is unit-tested
headless. The dialogs in ``ui/ti2_loader.py`` gather the user's choices (which
run, Replace vs new run, whole-project vs this-chart) and call these functions.

Destination rules (Model A of the design):
  • Run type = Profiling    → the run root ``runs/runN/`` gets the chart AND, if
    present beside the source, its measurement (``.ti3``) and profile
    (``.icc/.icm``).
  • Run type = Verification → only the chart files go to
    ``runs/runN/verifications/`` as the shared verify chart; any ``.icc/.icm``
    and ``.ti3`` beside the source are ignored.
  • Profile run = New run   → a fresh ``runs/runN+1/``.
  • Profile run = Overwrite → that run; a **Replace** first archives everything
    it displaces (including the verifications) to ``runs/runN/old/<timestamp>/``
    — never deletes (§5a/§5b).
"""
from __future__ import annotations

import os
import shutil
import time
from pathlib import Path

from core.file_manager import (FileManager, Project, Run, is_greyscale_icc,
                               refuse_a_locked_file)
from core.logger import get_logger
from workflow.overhang import writes_chart_pages

log = get_logger(__name__)

# Chart-file extensions that travel WITH a chart (never the measurement/profile).
# `.control-strip.json` travels too (#182, beta 22): it is the chart's own
# declaration of which patches make up its control strip, and leaving it behind
# would silently discard a declaration the user or another tool wrote.
#
# THE ONE LIST BOTH IMPORT ROUTES COPY (4.3.47): this function's (a chart into
# the OPEN project) and `ui.ti2_loader._copy_files` (a chart with no project
# open, into a new one). The second used to copy only `.cht` and
# `.channels.json`, so an i1iO chart lost its `.i1io.json` and with it the
# table drive, an i1iSis chart its `.isis.json`, a layout-engine chart its
# strip map. `tests/test_both_import_routes_carry_the_same_side_files.py`.
CHART_IMPORT_SIDE_FILES = (".cht", ".channels.json", ".strips.json", ".cie",
                           ".pdf", ".control-strip.json", ".fd9.json",
                           ".i1io.json", ".isis.json", ".barbieri.json")
_CHART_EXTS = CHART_IMPORT_SIDE_FILES


def resolve_import_run(project: Project, target) -> Run:
    """The run an import writes into, per the bar's *target*: **New run** (empty
    ``profile_run``) → create ``runN+1`` and make it current; **Overwrite run N**
    → that run, made current. Never archives — that's the caller's Replace step."""
    rid = getattr(target, "profile_run", "") or ""
    if rid and project.has_run(rid):
        if project.current_run().id != rid:
            project.set_current_run(rid)
        return project.run(rid)
    return project.new_run()


def import_external_chart(ti2_path: Path, ti1: "Path | None", tiffs: "list[Path]",
                          project: Project, target, *, replace: bool = False,
                          bin_dir: "Path | str | None" = None) -> Path:
    """Copy an external chart into the target run per Run type. Returns the
    imported ``.ti2`` inside the project.

    *target* is a :class:`core.measurement_target.MeasurementTarget`; for the
    "Create a new run instead" choice the caller passes a target whose
    ``profile_run`` is empty. *replace* is only meaningful for an Overwrite target.

    *bin_dir* is the ArgyllCMS binaries. Given, and with no page bitmaps beside
    the imported file, the pages are drawn from what the chart itself records
    (:func:`rebuild_missing_pages`, Knut 2026-09-11). Omitted, the import copies
    and nothing else, exactly as it always did.
    """
    run = resolve_import_run(project, target)
    run.ensure_dir()
    verification = target.is_verification()
    if replace:
        archive_run_for_replace(run, verification=verification)
    if verification:
        run.verifications_dir.mkdir(parents=True, exist_ok=True)
        run._clear_verify_chart_files()          # drop any previous verify chart
        _copy_chart_set(ti2_path, ti1, tiffs, run.verifications_dir,
                        run.verify_stem, include_measurement=False)
        if bin_dir:
            # ONE CONDITION, IN ONE PLACE. `rebuild_missing_pages` asks the
            # destination whether it has pages, which is the same question as
            # "did any come with the file" once the copy has run, and it is the
            # one a test can reach.
            rebuild_missing_pages(run.verify_chart_ti2, bin_dir)
        # #182, beta 22: a chart placed in verifications/ declares its control
        # strip, whichever door it came through. This is the door the Create
        # Chart funnel does not cover. A declaration that came WITH the file is
        # left alone (`declare_for_chart` checks first), so importing a chart
        # that already names its own strip keeps that strip.
        from workflow.control_strip import declare_for_chart
        declare_for_chart(run.verify_chart_ti2)
        return run.verify_chart_ti2
    # Profiling → run root. Clear any stale page TIFFs first (a Replace already
    # archived the rest; a fresh New run is empty).
    for t in run.chart_tiffs():
        t.unlink(missing_ok=True)
    _copy_chart_set(ti2_path, ti1, tiffs, run.dir, run.stem, include_measurement=True)
    if bin_dir:
        rebuild_missing_pages(run.chart_ti2, bin_dir)
    return run.chart_ti2


def archive_run_for_replace(run: Run, *, verification: bool) -> "Path | None":
    """Move what a Replace displaces into a timestamped ``old/`` folder (never
    delete). Returns the archive folder, or None when nothing existed.

    The two Run types archive to **different places**, because they act on
    different parts of the run (#130, Knut's ruling of 2026-07-25):

    • **Verification replace** → only the files at the root of
      ``verifications/`` (the shared verify chart), archived into
      ``runs/runN/verifications/old/<timestamp>/``. The dated verification
      folders and everything at the run root are left completely alone: a
      verification never touches the profiling side, and its dated results stay
      where the user expects to find them.
    • **Profiling replace** → the run-root chart, measurement and profile, plus
      **every folder inside the run** (reports, exports, cache, verifications,
      …), archived into ``runs/runN/old/<timestamp>/``. Once the chart is
      replaced, none of that material describes the run any more, so it travels
      with the chart it belonged to.
    """
    if verification:
        # The settings store (meta.json, a chart SIDE file) stays live: it
        # describes the verification target, not one chart — exactly as a
        # profiling replace leaves runs/runN/meta.json alone. Archiving it
        # here would wipe the verification's settings on every regenerate.
        from workflow.chart_slot import CHART_SIDE_FILES
        paths: list[Path] = [p for p in run.verifications_dir.glob("*")
                             if p.is_file()
                             and p.name not in CHART_SIDE_FILES]
        # …and the i1iO table's session folders of that chart (review 12,
        # M-2): they go with the chart they read, into the same archive
        paths += run.verification_chart().i1io_table_sessions_for_a_new_chart()
        # before the first one has moved; with the chart's exports, which an
        # import moves right after (`Run._clear_verify_chart_files`)
        refuse_a_locked_file([*paths, *run.verify_chart_files()])
        return run.archive_to_old(paths, into=run.verifications_old_dir)
    # `run.artefact`, NOT an f-string. A Replace archives what it displaces and
    # then the new chart is written beside it — so a chain this list cannot see
    # is a chain that stays. On a project restored from a Mac OS Extended
    # backup the whole old chart survived the Replace: the new `.ti2` landed
    # next to the old `.cht`, and `run.chart_cht` — which resolves — then handed
    # the scanner the OLD chart's recognition file for the NEW chart. A silent
    # wrong result, and "two charts under one name", which this change is
    # supposed to make impossible. `chart_tiffs`, `measurement_ti3` and
    # `profile_icc` already resolved; these did not, which is what made the two
    # halves disagree (review round 2, defect 2).
    paths = [run.artefact(".ti1"), run.artefact(".ti2")]
    paths += [run.artefact(ext) for ext in _CHART_EXTS]
    paths += run.chart_tiffs()
    paths += [run.measurement_ti3, run.profile_icc, run.artefact(".icm"),
              *(run.greyscale_files if run.has_greyscale else ())]
    # Every sub-folder except old/ itself — the chart they belonged to is going.
    paths += [d for d in run.dir.iterdir() if d.is_dir() and d.name != "old"] \
        if run.dir.exists() else []
    # dict.fromkeys: `profile_icc` IS the `.icm` on a Windows-built run, and
    # the same file archived twice fails the second move.
    paths = [p for p in dict.fromkeys(paths) if p.exists()]
    refuse_a_locked_file(paths)         # before the first one has moved
    return run.archive_to_old(paths)


@writes_chart_pages
def _copy_chart_set(src_ti2: Path, src_ti1: "Path | None", tiffs: "list[Path]",
                    dst_dir: Path, dst_stem: str, *, include_measurement: bool) -> None:
    """Copy a chart's files from beside *src_ti2* into *dst_dir* under *dst_stem*.
    Page TIFFs are renumbered ``<stem>_01.tif``…; measurement/profile only when
    *include_measurement* (Profiling)."""
    old = src_ti2.stem
    dst_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src_ti2, dst_dir / f"{dst_stem}.ti2")
    if src_ti1 and Path(src_ti1).exists():
        shutil.copy2(src_ti1, dst_dir / f"{dst_stem}.ti1")
    for ext in _CHART_EXTS:
        sib = src_ti2.with_name(f"{old}{ext}")
        if sib.exists():
            shutil.copy2(sib, dst_dir / f"{dst_stem}{ext}")
    for i, tif in enumerate(sorted(tiffs), start=1):
        shutil.copy2(tif, dst_dir / f"{dst_stem}_{i:02d}.tif")
    if include_measurement:
        ti3 = src_ti2.with_suffix(".ti3")
        if ti3.exists():
            shutil.copy2(ti3, dst_dir / f"{dst_stem}.ti3")
        for ext in (".icc", ".icm"):
            icc = src_ti2.with_suffix(ext)
            if icc.exists() and not is_greyscale_icc(icc):
                shutil.copy2(icc, dst_dir / f"{dst_stem}.icc")
                break


def holds_a_chart(path: Path) -> bool:
    """Whether *path* really is a chart file, judged by reading it.

    THE CHOOSER IS NOT THE GUARD, AND NEVER WAS. "Open chart file" filters on
    ``*.ti2`` and its file list hides everything else (measured: a folder of
    one ``.ti2`` and two ``.tif`` lists only the ``.ti2``), but a file dialog
    also has a NAME BOX, and a name typed, pasted or dragged into it is
    accepted whatever its extension. The import then copied whatever it was
    handed straight into a new project as that project's chart, so picking a
    page bitmap produced ``<project>.ti2`` whose first two bytes are ``II`` —
    a TIFF wearing a chart's name, in a project that cannot be printed,
    measured or built from, with nothing said to anybody. Measured 2026-09-11
    while reproducing Knut's #182 import route.

    A chart is CGATS text with a data-format block in it; that is the one
    property every ``.ti1``/``.ti2`` ChromIQ or ArgyllCMS writes has and no
    bitmap does. Deliberately forgiving about everything else, because this
    judges a file somebody else may have made: it refuses what is plainly not
    a chart rather than deciding what a good one looks like.
    """
    try:
        with open(path, "rb") as fh:
            head = fh.read(65536)
    except OSError:
        return False
    return "BEGIN_DATA_FORMAT" in head.decode("utf-8", "ignore")


def is_full_project(ti2_path: Path) -> "Path | None":
    """If *ti2_path* sits inside a complete ChromIQ project (an ancestor holds
    ``project.json``), return that project root; else None (A1a vs A1b)."""
    for anc in ti2_path.resolve().parents:
        if (anc / "project.json").is_file():
            return anc
    return None


@writes_chart_pages
def copy_whole_project(src_root: Path, working_dir: Path, new_name: str,
                       *, replace: bool = False) -> Path:
    """Copy an entire external ChromIQ project into *working_dir* as *new_name*
    (A1b option i). On a name collision: *replace* False raises
    :class:`FileExistsError`; *replace* True archives the existing project's
    contents to its own ``old/<timestamp>/`` first, then copies in. Returns the
    new project root."""
    name = FileManager._sanitise(FileManager.strip_workfile_ext(new_name))
    dest = Path(working_dir) / name
    if dest.exists():
        if not replace:
            raise FileExistsError(str(dest))
        _archive_project_contents(dest)
    else:
        shutil.copytree(src_root, dest)
        return dest
    # replace path: dest still exists but emptied into old/ — copy the source in
    for item in Path(src_root).iterdir():
        target = dest / item.name
        if item.is_dir():
            shutil.copytree(item, target, dirs_exist_ok=True)
        else:
            shutil.copy2(item, target)
    return dest


class ReplaceFailed(OSError):
    """The archive step of a Replace could not be carried out.

    A DISTINCT TYPE, because the window that reports it promises something very
    specific: "Nothing has been changed." Catching plain `OSError` around a
    whole import made that sentence a lie twice over — an unreadable SOURCE file
    on a brand-new name showed it though no replace was involved, and a copy
    that failed AFTER a successful archive showed it while the project sat
    empty with everything in `old/`. Only the archive step raises this.
    """

    def __init__(self, folder, reason):
        super().__init__(str(reason))
        self.folder = folder
        self.reason = reason


def _archive_project_contents(project_root: Path) -> Path:
    """Move a project's current contents (except an existing ``old/``) into
    ``<project>/old/<timestamp>/`` before an overwrite.

    ALL OR NOTHING. This used to move item by item with no pre-flight and no
    rollback, so a failure part way through left the runs at the top level and
    the manifest inside ``old/`` — a project that is neither the old one nor a
    fresh one, and that :func:`core.file_manager.peek_project` then reads as
    "there is no project here" — while the caller told the user nothing had been
    changed. Measured, on a folder made read-only half way through.

    Now the folder is checked for writability first, every move is recorded, and
    any failure puts them all back before the error is raised. A rollback that
    itself fails is logged at ERROR with both paths, because at that point only
    a person can put it right.
    """
    from datetime import datetime

    items = [p for p in project_root.iterdir() if p.name != "old"]
    if not items:
        return project_root / "old"
    if not os.access(project_root, os.W_OK):
        raise OSError(f"{project_root} is not writable")
    # A SECOND ARCHIVE IN THE SAME SECOND MUST NOT LAND IN THE FIRST ONE.
    # The stamp is to the second and the folder was reused with
    # `exist_ok=True`, so two replaces inside one second put their contents in
    # the same place: top-level files OVERWRITTEN, directories NESTED as
    # `runs/runs/run1/…`. The first archive — the one the person was promised
    # was kept — is the casualty. Measured. A suffix is cheap and the name
    # stays readable.
    _stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    dest = project_root / "old" / _stamp
    _n = 2
    while dest.exists():
        dest = project_root / "old" / f"{_stamp}-{_n}"
        _n += 1
    dest.mkdir(parents=True, exist_ok=False)
    moved: "list[tuple[Path, Path]]" = []
    try:
        for item in items:
            target = dest / item.name
            shutil.move(str(item), str(target))
            moved.append((target, item))
    except OSError:
        for target, original in reversed(moved):
            try:
                shutil.move(str(target), str(original))
            except OSError:
                log.error("ARCHIVE ROLLBACK FAILED: %s could not be put back "
                          "as %s — this project needs a person", target, original)
        raise
    return dest


# ---------------------------------------------------------------------------
# Pages for a chart that arrived without them
# ---------------------------------------------------------------------------
#
# Knut, issue #182, 2026-09-11, choosing between two readings of "loading a ti2
# should generate":
#
#   *"A agree with implementing your point 1: 'Rebuild only the missing pages,
#   from the recipe the file itself carries. That fixes the unprintable run and
#   changes nothing else. A chart you have already printed still reprints
#   exactly as it was.'"*
#
# So this is deliberately NOT a re-layout. Importing a `.ti2` with no page
# bitmaps beside it used to leave a run that cannot be printed at all: the
# preview showed nothing and the Print tab had no pages. The chart itself is
# never touched — the `.ti2` that came in is the `.ti2` that stays, byte for
# byte — and the pages are drawn from what that file records: its own patch
# order, its instrument and its paper.
#
# He also ruled that this says nothing to the user: *"I don't think so. it is
# the ti2 file that is imported, and any existing tif files may not show
# according to the settings, margins and other features in the Create Chart tab
# in ChromIQ (it may also come from a completely different external source)."*

def chart_page_tiffs(ti2_path: "Path | str") -> "list[Path]":
    """The printable pages beside *ti2_path*, in page order."""
    from core.file_manager import stem_files
    p = Path(ti2_path)
    return sorted(stem_files(p.parent, p.stem, ".tif", ".tiff",
                             "_*.tif", "_*.tiff"))


#: How the app waits while pages are drawn: ``wait_for_pages(job)`` runs *job*
#: and returns its result. The main window puts `ui.page_drawing_box.
#: draw_while_waiting` here (a worker thread, the busy cursor and, when it
#: takes longer, a small window); without a window the job simply runs.
wait_for_pages = None


@writes_chart_pages
def rebuild_missing_pages(ti2_path: "Path | str",
                          bin_dir: "Path | str") -> "list[Path]":
    """Draw the pages of the chart at *ti2_path* when it has none. Returns them.

    Does nothing and returns what is there when the chart already has pages, or
    when the file cannot be read as a chart. The chart's own `.ti1` is written
    beside it if the import brought none, because a run holding a `.ti2` and no
    patch set cannot be restored or re-laid-out later either.

    **The `.ti2` is preserved.** The layout tool writes one of its own as a
    side effect of drawing, and it is discarded: the imported file is what the
    measurement will be read against, and a chart that quietly changes under a
    sheet somebody has already printed is the fault this is meant to prevent.

    **AND THE PAGES AGREE WITH IT, OR THERE ARE NONE (4.3.128).** Before it is
    discarded, the drawing's own `.ti2` is compared with the imported one:
    pages are kept only when every patch sits where the imported file says
    (`workflow.chart_pages`). Until 4.3.127 printtarg's standard layout was
    kept unseen, so most charts not made with exactly those settings got
    pages whose patches were somewhere else.
    """
    ti2 = Path(ti2_path)
    have = chart_page_tiffs(ti2)
    if have or not ti2.is_file():
        return have
    import tempfile

    from workflow import chart_pages
    work = Path(tempfile.mkdtemp(prefix="chromiq_pages_"))
    out: list[Path] = []
    try:
        try:
            def job():
                return chart_pages.draw(ti2, work, Path(bin_dir))
            got = wait_for_pages(job) if wait_for_pages else job()
        except Exception as exc:          # noqa: BLE001 — a file we cannot read
            log.warning("cannot read %s as a chart, so no pages were drawn: %s",
                        ti2.name, exc)
            return []
        if got is None or not got.tiffs:
            log.warning("%s: no pages were kept, because none could be drawn "
                        "with every patch where the chart file says", ti2.name)
            return []
        try:
            out = _put_in_place(ti2, got)
        except OSError as exc:            # a full disk, a locked file
            log.warning("%s: no pages were kept, because they or the files "
                        "beside them could not be put in place: %s",
                        ti2.name, exc)
            return []
    finally:
        shutil.rmtree(work, ignore_errors=True)
    log.info("drew %d pages for the imported chart %s", len(out), ti2.name)
    if got.how != "record":
        # (pages drawn from the chart's own record have the frame in place)
        drop_frame_claim(ti2)
    return out


def draw_right_pages(ti2_path: "Path | str", wrong: "list[Path]",
                     bin_dir: "Path | str") -> "tuple[list[Path], Path | None]":
    """Pages that match the chart file, in place of *wrong*, which
    `workflow.old_wrong_pages` has proved to be another sheet's. Returns them
    and the ``old/<date>/`` folder the wrong ones are in now.

    ``([], None)`` when no way of drawing matches the file, and an OSError when
    a file cannot be moved or written: either way nothing has changed. The
    chart file, the measurements and the profiles are never touched."""
    import tempfile

    from workflow import chart_pages
    ti2 = Path(ti2_path)
    work = Path(tempfile.mkdtemp(prefix="chromiq_pages_"))
    try:
        def job():
            return chart_pages.draw(ti2, work, Path(bin_dir))
        try:
            got = wait_for_pages(job) if wait_for_pages else job()
        except Exception as exc:          # noqa: BLE001 — then there are none
            log.warning("%s: the pages could not be drawn again: %s",
                        ti2.name, exc)
            got = None
        if got is None or not got.tiffs:
            return [], None
        moved: "dict[Path, Path]" = {}
        out = _put_in_place(ti2, got, wrong, moved)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if got.how != "record":
        drop_frame_claim(ti2)
    kept = moved[wrong[0]].parent
    log.info("%s: %d pages drawn again; the ones that did not match the chart "
             "file are kept in %s", ti2.name, len(out), kept)
    return out, kept


def _put_in_place(ti2: Path, got, instead_of: "list[Path]" = (),
                  moved: "dict[Path, Path] | None" = None) -> "list[Path]":
    """The drawn pages *got* beside *ti2*: all of them, or everything as it was
    and an OSError. The pages *instead_of* leave for ``old/<date>/``; *moved*
    gets every move.

    They are copied under other names first (a full disk stops here, with
    nothing changed), then the files that describe another sheet are set aside,
    and only then the pages get their names. So new pages never stand beside
    the patch places of the old sheet, not even when a file cannot be moved
    (locked, or on Windows open in another program)."""
    # One page is <stem>.tif and several are <stem>_01.tif…, which is
    # printtarg's own convention and the one the run folder already uses.
    many = len(got.tiffs) > 1
    pages = [(tif, ti2.with_name(f"{ti2.stem}_{i:02d}{tif.suffix}" if many
                                 else f"{ti2.stem}{tif.suffix}"))
             for i, tif in enumerate(sorted(got.tiffs), start=1)]
    beside = []
    ti1 = ti2.with_suffix(".ti1")
    if not ti1.exists() and got.ti1 is not None and got.ti1.exists():
        beside.append((got.ti1, ti1))
    # where the patches are on THESE pages, for the preview
    places = ti2.with_suffix(".strips.json")
    if got.strips_json is not None and not (
            got.how == "record" and places.is_file()
            and places.read_bytes() == got.strips_json.read_bytes()):
        beside.append((got.strips_json, places))
    parts = {dst: dst.with_name(dst.name + ".part")
             for _src, dst in beside + pages}
    moved = {} if moved is None else moved
    placed: "list[Path]" = []
    try:
        for src, dst in beside + pages:
            shutil.copy2(src, parts[dst])
        if stuck := [p.name for p in instead_of if not _can_be_moved(p)]:
            raise PermissionError("cannot be moved: " + ", ".join(stuck))
        if got.how != "record":
            # another sheet than the one the chart's side files describe
            _set_the_first_sheet_aside(ti2, moved)
        if instead_of:
            from core.file_manager import Run
            Run.for_dir(ti2.parent).archive_to_old(list(instead_of),
                                                   moved=moved)
        for dst, part in parts.items():     # the pages last
            new = not dst.exists()
            part.replace(dst)
            if new:
                placed.append(dst)
    except OSError:
        for path in (*placed, *parts.values()):
            path.unlink(missing_ok=True)
        for src, kept in moved.items():     # (over what was written since)
            kept.replace(src)
        for folder in {kept.parent for kept in moved.values()}:
            try:
                folder.rmdir()
                folder.parent.rmdir()       # old/, when it was made for this
            except OSError:
                pass
        raise
    return [dst for _src, dst in pages]


#: What ``channels.json`` records of the SHEET a chart was laid out on: where
#: every strip and patch is (pixels, with their resolution and paper), the ink
#: edges beside the strip letters, and printtarg's own scan recognition pages.
#: (The places of a frame for camera photos and a centre cross go with them,
#: `edge_frame.RECORD_KEY` and `CROSS_RECORD_KEY`.) What stays says how the
#: chart was made and holds on any sheet: engine and version, seed, colour
#: kind, date, label patterns and rule, strip length, the recipe, and, outside
#: ``layout``, the inks, the notes and the printer calibration.
_PLACES_ON_THE_SHEET = ("strips", "patches", "dpi", "paper_mm",
                        "label_band_bottom_px", "patch_ink_top_px",
                        "cht_pages", "locs")


_MOVING = ".moving"


def _can_be_moved(path: Path) -> bool:
    """Whether *path* can leave its place: not when it is locked, nor on
    Windows while another program has it open."""
    probe = path.with_name(path.name + _MOVING)
    try:
        path.rename(probe)
    except OSError:
        return False
    for wait_s in (0.0, 0.05, 0.1, 0.2, 0.4, 0.8):
        time.sleep(wait_s)            # (a virus scanner can hold it a moment)
        try:
            probe.rename(path)
            return True
        except OSError as exc:
            why = exc
    log.error("%s could not get its name back and is called %s; it gets it "
              "back when the chart is opened next: %s",
              path.name, probe.name, why)
    return False


def give_names_back(ti2: "Path | None") -> None:
    """A file of the chart *ti2* still called ``….moving`` (`_can_be_moved` was
    ended between its two renames) gets its own name back, unless there is a
    file of that name again. Asked before a chart's files are looked up."""
    if ti2 is None or not ti2.parent.is_dir():
        return
    from core.file_manager import stem_files
    for probe in stem_files(ti2.parent, ti2.stem, "*" + _MOVING):
        path = probe.with_name(probe.name[:-len(_MOVING)])
        if path.exists():
            continue
        try:
            probe.rename(path)
            log.info("%s has its name back", path.name)
        except OSError as exc:
            log.warning("%s could not get its name back: %s", probe.name, exc)


def _set_the_first_sheet_aside(ti2: Path, moved: "dict[Path, Path]") -> None:
    """Pages of another sheet are about to stand beside *ti2*: patch size and
    margins can differ from the sheet the chart was first printed on. Every
    file that says where the patches are on THAT sheet leaves its place, or it
    would be used with the new pages: the scan recognition files (``.cht``, one
    a page), the printable PDF, the patch map (``.strips.json``), and what
    ``channels.json`` holds of it.

    Nothing is lost. The files move, as they are, into the ``old/<date>/``
    folder beside the chart (a run's own, or ``verifications/old/``), where
    every displaced file goes, and ``channels.json`` stays without the places,
    its original in the same folder: somebody who has the first print can still
    scan and read it with them.

    When a file that holds places cannot be moved, nothing is and this raises
    an OSError: no page may stand beside it. Only the PDF may stay then (it is
    often open in a viewer): ChromIQ reads no place from it, and it is a whole
    chart by itself. *moved* gets every move, for the caller to undo."""
    import json

    from core.file_manager import Run, stem_files
    from core.text_io import read_text
    from workflow.layout_engine import edge_frame as _ef
    side = ti2.with_suffix(".channels.json")
    kept = None
    try:
        doc = json.loads(read_text(side))
        layout = doc.get("layout") if isinstance(doc, dict) else None
    except (OSError, ValueError):
        layout = None
    if isinstance(layout, dict):
        gone = [k for k in (*_PLACES_ON_THE_SHEET, _ef.RECORD_KEY,
                            _ef.CROSS_RECORD_KEY) if k in layout]
        for key in gone:
            layout.pop(key)
        if layout.get("engine") in ("printtarg", "derived"):
            doc.pop("layout")               # it was the places and nothing else
        if gone:
            kept = json.dumps(doc)
    paths = [ti2.with_suffix(ext) for ext in (".cht", ".pdf", ".strips.json")]
    paths += [p for p in stem_files(ti2.parent, ti2.stem, "_*.cht")
              if p.stem.rsplit("_", 1)[-1].isdigit()]
    if kept is not None:
        paths.append(side)
    stuck = [p for p in paths if p.exists() and not _can_be_moved(p)]
    if any(p.suffix != ".pdf" for p in stuck):
        raise PermissionError("cannot be moved: "
                              + ", ".join(p.name for p in stuck))
    if stuck:
        log.warning("%s: %s cannot be moved (locked or open), so it stays. It "
                    "shows the sheet the chart was first printed on",
                    ti2.name, stuck[0].name)
    where = Run.for_dir(ti2.parent).archive_to_old(
        [p for p in paths if p not in stuck], moved=moved)
    if kept is not None:
        side.write_text(kept, encoding="utf-8")
    if where is not None:
        log.info("%s: the files that describe the sheet it was first printed "
                 "on are kept in %s", ti2.name, where)


def drop_frame_claim(ti2_path: "Path | str") -> bool:
    """THE FRAME FOR CAMERA PHOTOS AND THE CENTRE CROSS ARE CLAIMED ONLY
    WHERE THEY ARE (4.3.106, the audit of 2026-12-13, row 25). Pages drawn
    again without the chart's recorded layout have no frame, so a frame
    or cross recorded for the chart (``channels.json`` / ``strips.json``) is
    no longer in its fixed places. That record is removed (the patches stay,
    as ordinary patches), silently: Knut's ruling above says this tells
    the user nothing (a line goes to the log file only). Returns whether
    anything was recorded.

    The ``.ti2`` itself is NOT touched, as Knut ruled above: it stays byte
    for byte. Its ``CHROMIQ_EDGE_FRAME`` / ``CHROMIQ_CENTRE_CROSS`` keywords
    may stay in it, and nothing counts a frame from them alone
    (`edge_frame.chart_record` is the record)."""
    import json
    from workflow.layout_engine import edge_frame as _ef
    ti2 = Path(ti2_path)
    dropped = False
    for side in (ti2.with_suffix(".channels.json"),
                 ti2.with_suffix(".strips.json")):
        try:
            doc = json.loads(side.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        lay = doc.get("layout") if isinstance(doc, dict) else None
        holder = lay if isinstance(lay, dict) else doc
        if not isinstance(holder, dict):
            continue
        hit = False
        for key in (_ef.RECORD_KEY, _ef.CROSS_RECORD_KEY):
            if key in holder:
                holder.pop(key)
                hit = True
        if hit:
            side.write_text(json.dumps(doc), encoding="utf-8")
            dropped = True
    if dropped:
        # for the log file only: Knut's ruling above, this says nothing to
        # the user
        log.info("%s: pages drawn without them, the frame/cross record of "
                 "the chart was removed (its patches are ordinary now)",
                 ti2.name)
    return dropped
