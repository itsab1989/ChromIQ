"""The journal that lets a run delete's renumbering survive a crash (2026-11-30).

Deleting a profile run (`core.run_delete.delete_run`) is a SEQUENCE: the run
folder goes to the Trash, the later runs are renamed in two phases through
``runN.chromiq-renumber-tmp``, then every ``meta.json``, the saved reports
that name the runs and ``project.json`` are rewritten. Each step is atomic on
its own; the sequence is not. Before this module a crash (the app killed, the
power gone) between two steps was never repaired: a leftover temporary folder
was listed as a run, and folders that had already moved while their
``meta.json`` and reports had not pointed those at the OTHER run's
measurement, with no error anywhere.

**WHAT IT DOES.** Before anything moves, `delete_run` writes
``runs/.chromiq-renumber.json``: the run being deleted, the renames, and the
FINAL content of everything it will rewrite (each run's ids, each report's
text, the manifest's run list). The phase is updated after each of the two
rename phases, and the file is removed after the last rewrite. When
`Project.load` finds one left behind by a process that is gone, it calls
:func:`recover`:

* phase ``trash`` and the deleted run's folder still in place: nothing was
  changed yet, so the journal is simply removed (rolled back);
* otherwise the run is in the Trash, and it is never brought back from there
  automatically, so the delete is FINISHED: the renames are completed from
  the phase on record, and the rewrites are applied from the stored final
  values. Every rewrite writes a final value, never a transformation of what
  is there, so applying it twice is the same as applying it once.

**IT NEVER DELETES AND NEVER OVERWRITES.** A rename whose destination already
exists, or a folder present under both its old and its temporary name, is a
state no crash can make (a person put a folder back by hand, say). Recovery
then stops before that step, changes nothing more, keeps the journal and
every folder, and logs it; Delete stays refused in that project until the
journal is gone (`core.run_delete.BLOCK_UNFINISHED`), and its tooltip says so.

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

PHASE_TRASH = "trash"      # written before the run folder goes to the Trash
PHASE_PLACE = "place"      # every renamed run is at its temporary name
PHASE_REWRITE = "rewrite"  # every folder is in place; rewrites follow

#: The meta.json fields that name a run (`core.run_delete._rewrite_metas`).
META_FIELDS = ("run_id", "parent_run", "preconditioning_source_run",
               "duplicated_from")


def journal_path(runs_root: Path) -> Path:
    return Path(runs_root) / JOURNAL_NAME


def _pid_alive(pid: int) -> bool:
    """Whether process *pid* still runs (same rule as
    `workflow.print_preview._pid_alive`; ``os.kill(pid, 0)`` is NOT safe on
    Windows, where 0 is CTRL_C_EVENT)."""
    if pid <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes
            k = ctypes.windll.kernel32  # type: ignore[attr-defined]
            h = k.OpenProcess(0x1000, False, pid)
            if not h:
                return False
            code = ctypes.c_ulong()
            k.GetExitCodeProcess(h, ctypes.byref(code))
            k.CloseHandle(h)
            return code.value == 259           # STILL_ACTIVE
        except Exception:      # noqa: BLE001 — unknown counts as alive
            return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


def write(runs_root: Path, data: dict) -> "Path | None":
    """Write the journal atomically (scratch file, fsync, `os.replace`).
    Returns its path, or None when it could not be written (logged)."""
    path = journal_path(runs_root)
    data = dict(data, version=VERSION, pid=os.getpid())
    tmp = path.with_name(path.name + ".tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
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
    except FileNotFoundError:
        pass
    except OSError as exc:
        log.warning("could not remove the renumber journal %s: %s", path, exc)


def read(runs_root: Path) -> "dict | None":
    path = journal_path(runs_root)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        log.error("the renumber journal %s cannot be read (%s); it is kept "
                  "and nothing is changed", path, exc)
        return {"unreadable": True}
    return data if isinstance(data, dict) else {"unreadable": True}


def pending(runs_root: Path) -> bool:
    """A journal is on disk: a delete is unfinished (or still running)."""
    return journal_path(runs_root).is_file()


# --------------------------------------------------------------------------
# Recovery
# --------------------------------------------------------------------------

@dataclass
class Recovery:
    """What :func:`recover` did."""
    #: "none" (no journal), "busy" (its process still runs), "rolled_back",
    #: "finished", or "stuck" (kept everything; see ``problem``).
    outcome: str = "none"
    problem: str = ""
    renamed: list = field(default_factory=list)


def _plain(name) -> bool:
    return (isinstance(name, str) and name and "/" not in name
            and "\\" not in name and name not in (".", "..")
            and name.startswith("run"))


def recover(project) -> Recovery:
    """Finish or roll back a delete a crashed ChromIQ left half done.

    Called by `Project.load`. Never raises, never deletes, never overwrites.
    """
    try:
        return _recover(project)
    except Exception as exc:      # noqa: BLE001 — opening must never fail
        log.error("could not repair an interrupted run delete in %s: %s",
                  getattr(project, "root", "?"), exc, exc_info=True)
        return Recovery("stuck", problem=str(exc))


def _recover(project) -> Recovery:
    runs = Path(project.runs_root)
    data = read(runs)
    if data is None:
        return Recovery()
    path = journal_path(runs)
    if data.get("unreadable"):
        return Recovery("stuck", problem="the journal cannot be read")
    if data.get("version") != VERSION:
        log.error("renumber journal %s has version %r, this ChromIQ knows %d; "
                  "kept, nothing changed", path, data.get("version"), VERSION)
        return Recovery("stuck", problem="unknown journal version")
    pid = int(data.get("pid") or 0)
    if pid == os.getpid() or _pid_alive(pid):
        # A delete in THIS process, or in another ChromIQ that still runs, is
        # not interrupted: it is working. Leave it alone.
        log.info("renumber journal %s belongs to a running ChromIQ (pid %d); "
                 "left alone", path, pid)
        return Recovery("busy")

    deleted = data.get("deleted")
    pairs = data.get("renumbering") or []
    if not _plain(deleted) or not all(
            isinstance(p, list) and len(p) == 2 and _plain(p[0]) and _plain(p[1])
            for p in pairs):
        log.error("renumber journal %s names something that is not a run "
                  "folder; kept, nothing changed", path)
        return Recovery("stuck", problem="the journal is not plausible")
    phase = data.get("phase")
    log.warning("found a run delete in %s that never finished (deleting %s, "
                "phase %s); repairing it", project.root, deleted, phase)

    if phase == PHASE_TRASH:
        if (runs / deleted).exists():
            # The folder never went: nothing at all was changed.
            remove(path)
            log.warning("the run delete had not started; nothing was changed "
                        "and %s is still in place", runs / deleted)
            return Recovery("rolled_back")
        phase = "rename"          # it is in the Trash: finish the delete

    out = Recovery("finished")
    if phase == "rename":
        # Phase 1 was under way: every folder still at its old name goes to
        # its temporary name. Phase 2 cannot have begun (PHASE_PLACE is
        # written before it does), so an old name here is the ORIGINAL run.
        for old, _new in pairs:
            src, tmp = runs / old, runs / f"{old}{TMP_SUFFIX}"
            if src.exists() and tmp.exists():
                return _stuck(out, f"both {src.name} and {tmp.name} exist")
            if src.exists():
                src.rename(tmp)
                out.renamed.append((old, tmp.name))
        phase = PHASE_PLACE
    if phase == PHASE_PLACE:
        for old, new in pairs:
            tmp, dst = runs / f"{old}{TMP_SUFFIX}", runs / new
            if not tmp.exists():
                continue                 # already placed, or never there
            if dst.exists():
                # `rename` onto an EMPTY folder succeeds on POSIX, so this is
                # asked first: never put one run where another already is.
                return _stuck(out, f"{dst.name} exists while {tmp.name} "
                                   f"waits to become it")
            tmp.rename(dst)
            out.renamed.append((tmp.name, new))
        phase = PHASE_REWRITE
    if phase != PHASE_REWRITE:
        return _stuck(out, f"unknown phase {phase!r}")

    # Every folder is in place: the stored final values, applied again.
    _apply_metas(project, data.get("metas") or {})
    _apply_reports(Path(project.root), data.get("reports") or [])
    survivors = [r for r in (data.get("survivors") or []) if _plain(r)]
    if survivors:
        current = data.get("current")
        project.set_runs(survivors, current=current if current in survivors
                         else survivors[-1])
    remove(path)
    log.warning("finished the interrupted run delete in %s: %s is in the "
                "Trash and the runs are numbered %s", project.root, deleted,
                ", ".join(survivors))
    return out


def _stuck(out: Recovery, why: str) -> Recovery:
    log.error("could not finish the interrupted run delete safely: %s. "
              "Every folder and the journal are kept as they are, and Delete "
              "is refused in this project until the journal is gone.", why)
    out.outcome, out.problem = "stuck", why
    return out


def meta_targets(project, survivors_old_new: "list[tuple[str, str]]",
                 deleted: str, mapping: dict) -> dict:
    """The final run-naming fields of every surviving run's ``meta.json``,
    keyed by the run's NEW id: what `core.run_delete._rewrite_metas` writes,
    worked out before anything moves so it can be written again verbatim."""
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


def _apply_metas(project, metas: dict) -> None:
    for new_id, vals in metas.items():
        if not _plain(new_id) or not isinstance(vals, dict):
            continue
        run = project.run(new_id)
        if not run.dir.exists():
            continue
        try:
            meta = run.load_meta()
            for attr in META_FIELDS:
                if attr in vals:
                    setattr(meta, attr, vals[attr])
            run.save_meta(meta)
        except Exception:      # noqa: BLE001
            log.warning("could not update %s", run.meta_path, exc_info=True)


def report_entries(project_root: Path, changes: dict) -> list:
    """``[{"path", "text"}]`` for the journal: each report's path where it
    will be AFTER the move, relative to the project when it is inside it (so
    a project folder moved before the next start still finds its own)."""
    import hashlib
    root = Path(project_root)
    out = []
    for p, (raw, text) in changes.items():
        p = Path(p)
        before = hashlib.sha256(raw).hexdigest()
        try:
            rel = p.relative_to(root)
            out.append({"path": rel.as_posix(), "inside": True, "text": text,
                        "before": before})
        except ValueError:
            out.append({"path": str(p), "inside": False, "text": text,
                        "before": before})
    return out


def _apply_reports(project_root: Path, entries: list) -> None:
    from core.report_refs import RefPlan, apply_plan
    plan = RefPlan()
    for e in entries:
        try:
            p = (project_root / e["path"]) if e.get("inside") else Path(e["path"])
            text = e["text"]
        except (KeyError, TypeError):
            continue
        if not p.is_file():
            continue                       # gone since; nothing to point
        try:
            raw = p.read_bytes()
        except OSError:
            continue
        if raw == text.encode("utf-8"):
            continue                       # written before the crash
        import hashlib
        if hashlib.sha256(raw).hexdigest() != e.get("before"):
            # Neither what it was nor what it was to become: somebody changed
            # it since. Their version wins; it is never overwritten.
            log.warning("%s changed since the interrupted delete; left as it "
                        "is", p)
            continue
        plan.changes[p] = (raw, text)
    if plan and not apply_plan(plan):
        log.error("the saved reports could not be renumbered with the runs; "
                  "they may name a run by its old number")
