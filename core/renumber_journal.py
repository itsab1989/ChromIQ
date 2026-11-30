"""The marker that a run delete was in progress (2026-11-30).

Deleting a profile run (`core.run_delete.delete_run`) is a SEQUENCE: the run
folder goes to the Trash, the later runs are renamed in two phases through
``runN.chromiq-renumber-tmp``, then every ``meta.json``, the saved reports
that name the runs and ``project.json`` are rewritten. Each step is atomic on
its own; the sequence is not. A crash between two steps (the app killed, the
power gone) can leave a temporary folder that is listed as a run, or folders
whose ``meta.json`` and reports still name the old numbers and so point at
the OTHER run's measurement.

**WHAT THIS DOES, AND WHAT IT DELIBERATELY DOES NOT.** Before anything moves,
`delete_run` writes ``runs/.chromiq-renumber.json`` (which run, which
renames, which phase, which process), updates the phase after each rename
phase, and removes it after the last rewrite. Its only job is to say "a
delete was in progress here".

When a project is opened (`Project.load`) and either that file or any
``*.chromiq-renumber-tmp`` folder is in ``runs/``, :func:`inspect` LOGS what
it finds and CHANGES NOTHING on disk: no write, no rename, no repair.
Delete is then refused in that project (`core.run_delete.BLOCK_UNFINISHED`)
with a reason that says so, until a person has looked at it.

An automatic finish or roll-back on load was built first and taken out
again after a data-safety review (2026-11-30): a journal names files, and a
stale, foreign or hand-edited one could have had ChromIQ write outside the
project or hide runs, to save a person from a crash inside a sequence that
lasts milliseconds. Keeping every file and saying so is the safer trade.

Qt-free, so it can be tested without a window.
"""
from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, field
from pathlib import Path

log = logging.getLogger(__name__)

#: The journal's file name, inside ``runs/``. Starts with a dot, so the
#: ``runs/run*`` globs of `peek_project` and friends never take it for a run.
JOURNAL_NAME = ".chromiq-renumber.json"
#: Marker of the two-phase rename (`core.run_delete._TMP_SUFFIX` is this).
TMP_SUFFIX = ".chromiq-renumber-tmp"
VERSION = 1
#: The largest marker that is read at all. A real one is a few hundred bytes;
#: anything bigger is not ours and is reported as unreadable, unread.
MAX_JOURNAL_BYTES = 64 * 1024
#: How much of the marker's ``phase`` reaches the log (shown with repr, so a
#: hand-made value cannot start a line of its own).
MAX_PHASE_CHARS = 40

PHASE_TRASH = "trash"      # written before the run folder goes to the Trash
PHASE_PLACE = "place"      # every renamed run is at its temporary name
PHASE_REWRITE = "rewrite"  # every folder is in place; rewrites follow
PHASE_ROLLBACK_FAILED = "rollback_failed"

#: The meta.json fields that name a run (`core.run_delete._rewrite_metas`).
META_FIELDS = ("run_id", "parent_run", "preconditioning_source_run",
               "duplicated_from")


def journal_path(runs_root: Path) -> Path:
    return Path(runs_root) / JOURNAL_NAME


def _sync_dir(folder: Path) -> None:
    """fsync *folder*, so the rename of the journal into it survives a power
    cut. Not possible on Windows (a folder cannot be opened); best effort."""
    if os.name == "nt":
        return
    try:
        fd = os.open(str(folder), os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def write(runs_root: Path, data: dict) -> "Path | None":
    """Write the journal atomically (scratch file, fsync, `os.replace`, then
    the folder). Returns its path, or None when it could not be written."""
    path = journal_path(runs_root)
    data = dict(data, version=VERSION, pid=os.getpid())
    tmp = path.with_name(path.name + ".tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
        _sync_dir(path.parent)
        return path
    except OSError as exc:
        log.warning("could not write the renumber journal %s: %s", path, exc)
        try:
            tmp.unlink()
        except OSError:
            pass
        return None


def set_phase(path: "Path | None", data: dict, phase: str) -> None:
    """Record *phase*. Raises OSError when it cannot: the caller is between
    two rename phases and must roll back rather than go on unrecorded."""
    if path is None:
        return
    data["phase"] = phase
    if write(path.parent, data) is None:
        raise OSError(f"could not record phase {phase} in {path}")


def remove(path: "Path | None") -> None:
    if path is None:
        return
    try:
        path.unlink()
        _sync_dir(path.parent)
    except FileNotFoundError:
        pass
    except OSError as exc:
        log.warning("could not remove the renumber journal %s: %s", path, exc)


def leftover_tmp_folders(runs_root: Path) -> "list[str]":
    """Names of ``*.chromiq-renumber-tmp`` entries in ``runs/`` (one
    directory listing of ``runs/`` itself, never deeper)."""
    try:
        with os.scandir(runs_root) as it:
            return sorted(e.name for e in it if e.name.endswith(TMP_SUFFIX))
    except OSError:
        return []


def unfinished(runs_root: Path) -> bool:
    """A delete was in progress here and never finished (or is running in
    this very moment): the journal, or a temporary rename, is on disk."""
    runs_root = Path(runs_root)
    return (journal_path(runs_root).is_file()
            or bool(leftover_tmp_folders(runs_root)))


# --------------------------------------------------------------------------
# What a project opened with an unfinished delete is told (read only)
# --------------------------------------------------------------------------

@dataclass
class Unfinished:
    """What :func:`inspect` found. Nothing in here is ever acted on."""
    journal: bool = False
    tmp_folders: list = field(default_factory=list)
    #: "ok", "unreadable", "unknown version", "implausible", or "" (none)
    journal_state: str = ""
    deleted: str = ""
    phase: str = ""
    renumbering: list = field(default_factory=list)


def _plain(name) -> bool:
    """A run folder's own name: ``runN``, nothing that walks anywhere."""
    return (isinstance(name, str) and name.startswith("run")
            and name[3:].isdigit())


def summarise(runs_root: Path) -> Unfinished:
    """Read the journal, if any, for the log. Never trusts what it names:
    an unknown version or a name that is not a plain ``runN`` is reported
    as such and not echoed as if it were a run."""
    runs_root = Path(runs_root)
    out = Unfinished(tmp_folders=leftover_tmp_folders(runs_root))
    path = journal_path(runs_root)
    if not path.is_file():
        return out
    out.journal = True
    try:
        with open(path, "rb") as fh:  # binary: no encoding to name
            raw = fh.read(MAX_JOURNAL_BYTES + 1)
        if len(raw) > MAX_JOURNAL_BYTES:
            raise ValueError("marker too large")
        data = json.loads(raw.decode("utf-8"))
    except (OSError, ValueError):
        out.journal_state = "unreadable"
        return out
    if not isinstance(data, dict):
        out.journal_state = "unreadable"
        return out
    if data.get("version") != VERSION:
        out.journal_state = "unknown version"
        return out
    pairs = data.get("renumbering") or []
    if not _plain(data.get("deleted")) or not isinstance(pairs, list) or not all(
            isinstance(p, list) and len(p) == 2 and _plain(p[0])
            and _plain(p[1]) for p in pairs):
        out.journal_state = "implausible"
        return out
    out.journal_state = "ok"
    out.deleted = data["deleted"]
    out.phase = str(data.get("phase") or "")[:MAX_PHASE_CHARS]
    out.renumbering = [tuple(p) for p in pairs]
    return out


def inspect(project_root: Path) -> "Unfinished | None":
    """Called by `Project.load`. None when no delete was left unfinished
    (one ``is_file`` and one listing of ``runs/``). Otherwise the state is
    LOGGED and returned; NOTHING on disk is changed."""
    runs = Path(project_root) / "runs"
    if not runs.is_dir() or not unfinished(runs):
        return None
    found = summarise(runs)
    moves = ", ".join(f"{o} -> {n}" for o, n in found.renumbering) or "none"
    log.error(
        "an earlier run delete in %s did not finish. Nothing is changed and "
        "Delete is refused in this project until someone has looked at it. "
        "Journal: %s (%s); run being deleted: %s; phase: %s; renames: %s; "
        "temporary folders: %s",
        project_root, "present" if found.journal else "absent",
        found.journal_state or "-", found.deleted or "?",
        (repr(found.phase[:MAX_PHASE_CHARS]) if found.phase else "?"),
        moves,
        ", ".join(found.tmp_folders) or "none")
    return found


def meta_targets(project, survivors_old_new: "list[tuple[str, str]]",
                 deleted: str, mapping: dict) -> dict:
    """The final run-naming fields of every surviving run's ``meta.json``,
    keyed by the run's NEW id: worked out before anything moves, so that the
    values written are final ones rather than a remapping of what is there
    (which would remap a reference twice if it ever ran twice)."""
    out: dict = {}
    for old, new in survivors_old_new:
        run = project.run(old)
        if not run.dir.exists():
            continue
        try:
            meta = run.load_meta()
        except Exception:      # noqa: BLE001
            continue
        vals = {"run_id": new}
        for attr in META_FIELDS[1:]:
            ref = getattr(meta, attr, None)
            if ref == deleted:
                ref = None                 # the run it named is gone
            elif ref in mapping:
                ref = mapping[ref]
            vals[attr] = ref
        out[new] = vals
    return out
