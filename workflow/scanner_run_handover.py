"""The scanner window's printer measurement goes to the run whose chart it read.

Basti, 2026-12-10 (#221, option a): the scanner window's third usage scenario,
"A profile for my printer, measured with this scanner", reads a ChromIQ chart
the user printed and saves the measurement as ``<chart>-printer.ti3`` beside the
first scan. When the chart is a project run's own chart, that measurement IS
the run's measurement, and until 4.3.101 it never reached the run: Build
Profile stayed greyed, and the window told the user to load the file there,
which only worked as a side effect of Check & Refine and swapped the Measure
tab's chart for the ``-printer.ti2`` copy.

So the measurement is copied to the run's own ``<name>.ti3`` (beside the run's
own ``<name>.ti2``, never the ``-printer`` copy), and a run that already holds a
measurement is asked first: nothing is replaced without a yes, and a replaced
measurement moves to the run's ``old`` folder with its confirmed-patch record,
the same rule as a fresh read in the Measure tab
(`TabMeasure._archive_measurement_before_replacing`). The scanner window's own
``-printer.icc`` is never touched: Build Profile writes the run's ``<name>.icc``.

A chart that is not a project run's own chart (a verification chart in
``verifications/``, the calibration chart in ``cal/``, a chart copied out of a
project) is left exactly as before.
"""
from __future__ import annotations

import filecmp
import shutil
from pathlib import Path

from core.file_manager import Run, nfc
from core.logger import get_logger

log = get_logger(__name__)


def project_run_of_chart(chart_ti2: Path) -> "Run | None":
    """The profile run whose own chart *chart_ti2* is, or None.

    A run's chart is ``<project>/runs/<id>/<project>.ti2`` in a folder that
    holds ``project.json``. Anything else (another stem in a run folder, the
    ``-verify`` chart, ``cal/``, a loose copy) is not a run's chart."""
    try:
        chart = Path(chart_ti2)
        if not chart.is_file():
            return None
        run_dir = chart.parent
        if run_dir.parent.name != "runs":
            return None
        if not (run_dir.parents[1] / "project.json").is_file():
            return None
        run = Run.for_dir(run_dir)
        own = run.chart_ti2
        if not own.is_file() or nfc(own.name) != nfc(chart.name):
            return None
        if own.resolve() != chart.resolve():
            return None
        return run
    except (OSError, IndexError, ValueError):
        return None


def run_label(run: Run) -> str:
    """"run2" -> "2", for "Run {n}"."""
    rid = run.id
    return rid[3:] if rid.startswith("run") and rid[3:].isdigit() else rid


def project_name(run: Run) -> str:
    return run.dir.parents[1].name


def holds_other_measurement(run: Run, measured: Path) -> bool:
    """True when the run already has a measurement that is not this one."""
    have = run.measurement_ti3
    if not have.is_file():
        return False
    try:
        return not filecmp.cmp(have, measured, shallow=False)
    except OSError:
        return True


def hand_over(measured: Path, run: Run) -> "tuple[Path, Path | None]":
    """Copy *measured* to the run's measurement, moving one that is there
    (and differs) into the run's ``old`` folder first. Returns the run's
    measurement and the archive folder (None when nothing was moved).

    The caller has asked before calling this when the run held another
    measurement."""
    target = run.measurement_ti3
    had_one = target.is_file()
    archived = None
    moved: "dict[Path, Path]" = {}
    if holds_other_measurement(run, measured):
        from workflow.confirmed_patches import confirmed_path
        archived = run.archive_to_old([target, confirmed_path(target)],
                                      moved=moved)
    try:
        shutil.copy2(measured, target)
    except OSError:
        # Put back what was moved aside: a failed hand-over leaves the run
        # exactly as it found it.
        _undo_archive(moved, archived)
        raise
    try:
        keep_chart_copy(run, replaced_a_measurement=had_one)
    except Exception:      # noqa: BLE001 - as in the Measure tab: never fatal
        log.warning("could not keep the run's chart copy", exc_info=True)
    return target, archived


def _undo_archive(moved: "dict[Path, Path]", archived: "Path | None") -> None:
    for src, dst in moved.items():
        try:
            if dst.exists() and not src.exists():
                shutil.move(str(dst), str(src))
        except OSError:
            pass
    try:
        if archived is not None and archived.is_dir() \
                and not any(archived.iterdir()):
            archived.rmdir()
            old = archived.parent
            if old.name == "old" and not any(old.iterdir()):
                old.rmdir()
    except OSError:
        pass


def keep_chart_copy(run: Run, *, replaced_a_measurement: bool) -> None:
    """The run's stored chart (``runs/runN/chart/``, #130) after the hand-over,
    as a Measure-tab read leaves it (`TabMeasure._snapshot_profiling_chart`):
    the live chart is copied there and the stale mark cleared. When a stored
    copy differs from the live chart and the run held a measurement before,
    the copy is left alone and the run is marked stale, which is what the
    Measure tab's "keep" answer does: nobody was asked to replace it here."""
    from workflow.chart_slot import slot_for
    from workflow.verify_chart_snapshot import (slot_has_snapshot,
                                                slot_live_differs,
                                                snapshot_slot)
    slot = slot_for(run)
    meta = run.load_meta()
    if replaced_a_measurement and slot_has_snapshot(slot) \
            and slot_live_differs(slot):
        if not meta.chart_snapshot_stale:
            meta.chart_snapshot_stale = True
            run.save_meta(meta)
        return
    snapshot_slot(slot)
    if meta.chart_snapshot_stale:
        meta.chart_snapshot_stale = False
        run.save_meta(meta)


def patches_in(path: Path) -> int:
    """How many readings *path* holds (0 when it cannot be read)."""
    from workflow.measurement_state import count_sets
    counts = count_sets(path)
    return (counts[1] or 0) if counts else 0
