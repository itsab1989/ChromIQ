# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""The measurement mode every profile build records (Basti, 2026-11-30).

Every build writes, into its run's ``meta.json``
(``RunMeta.profile_build[MODE_KEY]``), the mode of the readings it was built
from: M0, M1, M2 (or M3) and, for an X-Rite i1Pro 2, whether they came from a
dual scan. It is recorded with the Beta "X-Rite i1Pro 3 and i1Pro 2: keep M0,
M1 and M2 from every scan" on AND off, so that the mode is known later.

RECORDING ONLY. Nothing reads this record yet: the like-with-like logic of
the measurement report (measurement_report_limits.md §62) still reads the
Beta's own key, ``i1pro3_conditions.BUILT_FROM_KEY``, through
``profile_condition``, so a report is byte for byte what it was. That is why
the record is a key of its own and not that one: with the Beta off,
``profile_condition`` would otherwise start naming a mode, and the reports of
every verification of an M1 or M2 profile would change.

NEVER A GUESS. The mode is what the readings file says, in this order:

1. its ``MEASUREMENT_CONDITION`` (written by the Measure tab at the end of a
   session from ``-F`` or the instrument's normal mode, by the engine in a
   condition file, by an import when the export states it, by a merge when
   its reads agree);
2. for a main file that records none, the pair of condition files the
   engine wrote beside it, when exactly two of the three are there (the
   third is then the main file's, ``i1pro3_conditions._condition_from_pair``);
3. otherwise :data:`NOT_RECORDED`. A stock chartread file or an import whose
   export did not say gets that, never the "M0" 4.3.40 assumes for judging.
"""
from __future__ import annotations

import logging
from pathlib import Path

log = logging.getLogger(__name__)

#: ``RunMeta.profile_build`` key of the record.
MODE_KEY = "measurement_mode"

#: The record's ``mode`` when the readings do not say.
NOT_RECORDED = "not recorded"

#: The modes a file can name (``measurement_condition.FILTER_CONDITIONS``).
MODES = ("M0", "M1", "M2", "M3")

#: How the mode was known (the record's ``from``).
FROM_KEYWORD = "MEASUREMENT_CONDITION"
FROM_PAIR = "condition files beside it"


def _mode_of(readings: Path) -> "tuple[str, str]":
    from workflow.measurement_condition import read_condition
    cond = (read_condition(readings) or "").upper()
    if cond in MODES:
        return cond, FROM_KEYWORD
    if cond:
        # a value ChromIQ does not know: kept out rather than read as one
        return NOT_RECORDED, ""
    try:
        from workflow import i1pro3_conditions as C
        have = [c for c in C.CONDITIONS
                if (p := C.sibling_path(readings, c)) is not None
                and p.is_file()]
        if len(have) == 2:
            free = [c for c in C.CONDITIONS if c not in have]
            return free[0], FROM_PAIR
    except Exception:  # noqa: BLE001
        log.debug("no condition pair for %s", readings, exc_info=True)
    return NOT_RECORDED, ""


def mode_record(readings: "str | Path | None",
                main: "str | Path | None" = None,
                run_dir: "str | Path | None" = None) -> dict:
    """The record for a build from *readings* (the file the builder read:
    ``params.readings_from or params.ti3_path``). *main* is the run's own
    measurement when the readings are one of its condition files (it holds
    the instrument and the dual scan keywords); *run_dir* makes ``file``
    relative to the run. ``{}`` when there is no readings file at all.
    Never raises."""
    try:
        if not readings or not Path(readings).is_file():
            return {}
        readings = Path(readings)
        main = Path(main) if main and Path(main).is_file() else readings
        from workflow.measurement_condition import (
            CONDITION_SOURCE_KEYWORD, read_header_keyword)
        mode, how = _mode_of(readings)
        rec: dict = {"mode": mode}
        if how:
            rec["from"] = how
        try:
            rec["file"] = (readings.relative_to(Path(run_dir)).as_posix()
                           if run_dir else readings.name)
        except ValueError:
            rec["file"] = readings.name
        source = read_header_keyword(readings, CONDITION_SOURCE_KEYWORD)
        if source:
            rec["source"] = source
        inst = (read_header_keyword(main, "TARGET_INSTRUMENT") or "").strip()
        if inst:
            rec["instrument"] = inst
        from core.measure_pace import model_key
        from workflow.dual_scan.storage import read_dual_record
        dual = read_dual_record(main)
        if dual.dual:
            rec["dual_scan"] = True
            if dual.scale is not None:
                rec["dual_scale"] = round(dual.scale, 4)
        elif model_key(inst) == "i1pro2":
            # an i1Pro 2 file without the dual scan keywords was read in
            # one pass; for other instruments the question does not arise
            rec["dual_scan"] = False
        return rec
    except Exception:  # noqa: BLE001 - a record never fails a build
        log.warning("could not work out the measurement mode of %s",
                    readings, exc_info=True)
        return {}


def recorded_mode(run) -> dict:
    """*run*'s record as its last build wrote it (``{}`` for a profile built
    before 4.3.76, or outside a run)."""
    try:
        built = getattr(run.load_meta(), "profile_build", None) or {}
    except Exception:  # noqa: BLE001
        return {}
    rec = built.get(MODE_KEY)
    return dict(rec) if isinstance(rec, dict) else {}
