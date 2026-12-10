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
    archived = None
    if holds_other_measurement(run, measured):
        from workflow.confirmed_patches import confirmed_path
        archived = run.archive_to_old([target, confirmed_path(target)])
    shutil.copy2(measured, target)
    return target, archived
