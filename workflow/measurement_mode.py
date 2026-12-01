# SPDX-License-Identifier: AGPL-3.0-or-later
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

TWO RECORDS THAT CAN DISAGREE. With the Beta on, a build also writes the
Beta's ``measurement_condition`` (``i1pro3_conditions.BUILT_FROM_KEY``). It
comes from ``file_condition``, which says "M0" for a file that names no
condition (4.3.40's assumption, kept so the reports judge as before), so it
can say M0 where this record says "not recorded", and it knows nothing of
merges. Trust ``measurement_condition`` for what the reports and Check &
Refine DID (they read it); trust ``measurement_mode`` for what the readings
really ARE. A future feature that shows or uses the mode reads this one.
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
FROM_INPUTS = "every merged input"


#: Header keywords only an import writes: i1Profiler's instrument name, and
#: the measuring date every import keeps from its source (i1Profiler .txt /
#: CxF, the Spectro32 export). Such a file was measured by another program,
#: so ChromIQ cannot say whether an i1Pro 2 read it in one pass or two.
IMPORT_MARKERS = ("CHROMIQ_I1P_INSTRUMENT", "CHROMIQ_MEASURED")

#: The record's ``mode`` / ``dual_scan`` when the inputs of a merge differ.
MIXED = "mixed"


def _mode_of(readings: Path) -> "tuple[str, str]":
    from workflow.measurement_condition import read_condition
    cond = (read_condition(readings) or "").upper()
    if cond in MODES:
        return cond, FROM_KEYWORD
    if cond:
        # a value ChromIQ does not know: kept out rather than read as one
        return NOT_RECORDED, ""
    try:
        # the pair rule of `i1pro3_conditions._condition_from_pair`, with
        # the readings hashed ONCE (this runs on the GUI thread), and not at
        # all when there is no conditions folder
        from core.file_manager import Run
        from workflow import i1pro3_conditions as C
        folder = Run.condition_dir_of(readings)
        if folder.is_dir():
            key = C.data_block_hash(readings)
            if key is not None:
                have = [c for c in C.CONDITIONS
                        if (folder / f"{key}-{c}.ti3").is_file()]
                if len(have) == 2:
                    free = [c for c in C.CONDITIONS if c not in have]
                    return free[0], FROM_PAIR
    except Exception:  # noqa: BLE001
        log.debug("no condition pair for %s", readings, exc_info=True)
    return NOT_RECORDED, ""


def _imported(path: Path) -> bool:
    from workflow.measurement_condition import read_header_keyword
    if any(read_header_keyword(path, k) for k in IMPORT_MARKERS):
        return True
    inst = (read_header_keyword(path, "TARGET_INSTRUMENT") or "").strip()
    return inst.lower().startswith("i1profiler")


def _dual_of(path: Path, inst: str) -> dict:
    """The dual scan fields of one file: what its header says, and False for
    an i1Pro 2 file ChromIQ read itself without them. Nothing for an import
    (i1Profiler's own dual scan leaves no ChromIQ keyword) and for every
    other instrument."""
    import math
    from core.measure_pace import model_key
    from workflow.dual_scan.storage import read_dual_record
    dual = read_dual_record(path)
    if dual.dual:
        out: dict = {"dual_scan": True}
        if dual.scale is not None and math.isfinite(dual.scale):
            out["dual_scale"] = round(dual.scale, 4)
        if dual.chosen:
            out["dual_chosen"] = dual.chosen
        return out
    if model_key(inst) == "i1pro2" and not _imported(path):
        return {"dual_scan": False}
    return {}


def mode_record(readings: "str | Path | None",
                main: "str | Path | None" = None,
                run_dir: "str | Path | None" = None,
                inputs: "list[str | Path] | None" = None) -> dict:
    """The record for a build from *readings* (the file the builder read:
    ``params.readings_from or params.ti3_path``). *main* is the run's own
    measurement when the readings are one of its condition files (it holds
    the instrument and the dual scan keywords); *run_dir* makes ``file``
    relative to the run.

    *inputs*: the files a refinement merge combined into *readings*
    (``merged.ti3``). ``average -m`` keeps the FIRST file's header only, so
    the merged file's own keywords would describe one of them as if it were
    all. Each input is asked instead: the mode is recorded only when they
    all agree, else :data:`MIXED`, with each input's own mode under
    ``inputs`` (the same for the dual scan fields). "mixed" rather than
    "not recorded" because each part IS known, and a later reader must be
    able to tell "two modes" from "nobody knows".

    ``{}`` when there is no readings file at all. Never raises."""
    try:
        if not readings or not Path(readings).is_file():
            return {}
        readings = Path(readings)
        main = Path(main) if main and Path(main).is_file() else readings
        from workflow.measurement_condition import (
            CONDITION_SOURCE_KEYWORD, read_header_keyword)
        parts = [Path(p) for p in (inputs or []) if p and Path(p).is_file()]
        if len(parts) < 2:
            parts = []
        rec: dict = {}
        inst = (read_header_keyword(main, "TARGET_INSTRUMENT") or "").strip()
        if parts:
            each = []
            for p in parts:
                m, how = _mode_of(p)
                one = {"file": _rel(p, run_dir), "mode": m}
                if how:
                    one["from"] = how
                pinst = (read_header_keyword(p, "TARGET_INSTRUMENT")
                         or "").strip()
                if pinst:
                    one["instrument"] = pinst
                one.update(_dual_of(p, pinst))
                each.append(one)
            modes = {e["mode"] for e in each}
            rec["mode"] = modes.pop() if len(modes) == 1 else MIXED
            if rec["mode"] in MODES:
                rec["from"] = FROM_INPUTS
        else:
            mode, how = _mode_of(readings)
            rec["mode"] = mode
            if how:
                rec["from"] = how
        rec["file"] = _rel(readings, run_dir)
        source = read_header_keyword(readings, CONDITION_SOURCE_KEYWORD)
        if source and not parts:
            rec["source"] = source
        if inst:
            rec["instrument"] = inst
        if parts:
            duals = [{k: e[k] for k in e if k.startswith("dual_")}
                     for e in each]
            if all(d == duals[0] for d in duals):
                rec.update(duals[0])
            elif any(d.get("dual_scan") for d in duals):
                rec["dual_scan"] = MIXED
            rec["inputs"] = each
        else:
            rec.update(_dual_of(main, inst))
        if _imported(main) or any(_imported(p) for p in parts):
            rec["imported"] = True
        return rec
    except Exception:  # noqa: BLE001 - a record never fails a build
        log.warning("could not work out the measurement mode of %s",
                    readings, exc_info=True)
        return {}


def _rel(path: Path, run_dir: "str | Path | None") -> str:
    try:
        return (path.relative_to(Path(run_dir)).as_posix()
                if run_dir else path.name)
    except ValueError:
        return path.name


def recorded_mode(run) -> dict:
    """*run*'s record as its last build wrote it (``{}`` for a profile built
    before 4.3.76, or outside a run)."""
    try:
        built = getattr(run.load_meta(), "profile_build", None) or {}
    except Exception:  # noqa: BLE001
        return {}
    rec = built.get(MODE_KEY)
    return dict(rec) if isinstance(rec, dict) else {}
