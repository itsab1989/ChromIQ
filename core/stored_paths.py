"""The paths a project's settings hold, after its folder got another name.

A run's ``meta.json``, ``cache/new_run.json`` and a chart's
``.channels.json`` store whole paths: the calibration of ``printtarg -K`` /
``-I``, the layout engine's calibration, a pre-conditioning profile. Most of
them name a file in the project itself (``<project>/cal/<project>-cal.cal``),
so a rename of the project made them name a folder that is gone (4.3.136).

* :func:`follow_rename`: right after a rename, every stored path below the
  old folder becomes the one below the new folder.
* :func:`mend_former_paths`: for a project renamed by an EARLIER version (or
  with a part brought back from ``old/``), when it is opened.

Both change only the text of the path; the rest of a file stays byte for byte
as it was. Reports have their own rewriting (`core.report_refs`), and what lies
in ``old/`` is history and is left alone.
"""
from __future__ import annotations

import json
import logging
import os
import unicodedata
from pathlib import Path

from core.report_refs import RefPlan, apply_plan

log = logging.getLogger(__name__)


def _nfc(s) -> str:
    return unicodedata.normalize("NFC", str(s))


def _below(path: Path, root: Path) -> "tuple[str, ...] | None":
    """The parts of *path* below *root*, or None when it is not below it."""
    p, r = Path(_nfc(path)), Path(_nfc(root))
    try:
        rel = p.relative_to(r)
    except ValueError:
        return None
    return rel.parts if rel.parts and ".." not in rel.parts else None


def _named_after_the_project(name: str, old: str, new: str) -> "str | None":
    """*name* with the project's new name, when it is a file ChromIQ names
    after the project (the rule `Project.rename` renames by)."""
    from core.file_manager import project_file_tail
    tail = project_file_tail(name, old)
    return None if tail is None else new + tail


def after_rename(value: str, old_root: Path, new_root: Path) -> "str | None":
    """The path *value* after the project folder *old_root* became
    *new_root*: None when it is no path below the old folder."""
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        path = Path(value)
        if not path.is_absolute():
            return None
        parts = _below(path, old_root)
        if parts is None:
            return None
        same = Path(new_root).joinpath(*parts)
        named = _named_after_the_project(parts[-1], Path(old_root).name,
                                         Path(new_root).name)
        # the file that IS there; a file that is missing takes the name it
        # would have been given
        if named is None or (same.exists()
                             and not same.with_name(named).exists()):
            return str(same)
        return str(same.with_name(named))
    except (OSError, ValueError):
        return None


def map_values(value, fn):
    """*value* (any JSON value) with every string, dictionary names left as
    they are, replaced by ``fn(string)`` where that is not None."""
    if isinstance(value, str):
        new = fn(value)
        return value if new is None else new
    if isinstance(value, dict):
        return {k: map_values(v, fn) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return type(value)(map_values(v, fn) for v in value)
    return value


def _strings(value, into: "set[str]") -> "set[str]":
    if isinstance(value, str):
        into.add(value)
    elif isinstance(value, dict):
        for v in value.values():
            _strings(v, into)
    elif isinstance(value, list):
        for v in value:
            _strings(v, into)
    return into


def _settings_files(root: Path) -> "list[Path]":
    """The project's own JSON files that hold settings."""
    out = []
    try:
        for p in sorted(Path(root).rglob("*.json")):
            above = p.relative_to(root).parts[:-1]
            if ("old" in above or "reports" in above
                    or p.name == "project.json" or not p.is_file()):
                continue
            out.append(p)
    except OSError:
        log.warning("could not look through %s", root, exc_info=True)
    return out


def _rewrite(files, fn, names=()) -> int:
    """Put ``fn(path text)`` in the place of every stored path it answers
    for; the number of files changed. All or none, never fatal. Only files
    that hold one of *names* are looked into, when any are given."""
    plan = RefPlan()
    marks = {json.dumps(unicodedata.normalize(form, n), ensure_ascii=a)[1:-1]
             .encode("utf-8")
             for n in names for form in ("NFC", "NFD") for a in (True, False)}
    for p in files:
        try:
            raw = p.read_bytes()
            if marks and not any(m in raw for m in marks):
                continue
            text = raw.decode("utf-8")
            found = _strings(json.loads(text), set())
        except (OSError, ValueError):
            continue
        new_text = text
        for old in found:
            new = fn(old)
            if new is None or new == old:
                continue
            for ascii_only in (True, False):
                new_text = new_text.replace(
                    json.dumps(old, ensure_ascii=ascii_only),
                    json.dumps(new, ensure_ascii=ascii_only))
        if new_text != text:
            plan.changes[p] = (raw, new_text)
    if not plan:
        return 0
    if not apply_plan(plan):
        log.warning("the stored paths in %s could not be rewritten",
                    ", ".join(str(p) for p in plan.changes))
        return 0
    return len(plan.changes)


def follow_rename(old_root: Path, new_root: Path) -> int:
    """After a rename: the project's stored paths name the new folder."""
    try:
        return _rewrite(_settings_files(new_root),
                        lambda v: after_rename(v, old_root, new_root),
                        [Path(old_root).name])
    except Exception:                              # noqa: BLE001
        log.warning("could not rewrite the stored paths of %s", new_root,
                    exc_info=True)
        return 0


def follow_rename_in_settings(settings, old_root: Path,
                              new_root: Path) -> int:
    """The same for the app's own settings (saved defaults, the folders last
    used) and for the presets the person saved."""
    def fn(v):
        return after_rename(v, old_root, new_root)

    changed = 0
    store = getattr(settings, "_qs", None)
    try:
        for key in (store.allKeys() if store is not None else ()):
            value = store.value(key)
            new = value
            if isinstance(value, str) and value[:1] in "{[":
                try:
                    data = json.loads(value)
                except ValueError:
                    continue
                mapped = map_values(data, fn)
                if mapped != data:
                    new = json.dumps(mapped)
            elif isinstance(value, (str, list, dict)):
                new = map_values(value, fn)
            if new != value:
                store.setValue(key, new)
                changed += 1
    except Exception:                              # noqa: BLE001
        log.warning("could not rewrite the paths in the settings",
                    exc_info=True)
    try:
        from core.preset_store import tab_dir
        folder = tab_dir("create_chart").parent
        if folder.is_dir():
            changed += _rewrite(sorted(folder.glob("*/*.json")), fn)
    except Exception:                              # noqa: BLE001
        log.warning("could not rewrite the paths in the presets",
                    exc_info=True)
    return changed


def _here_now(value: str, root: Path, former: "list[str]") -> "str | None":
    """Where the file *value* names is in this project now, when that is
    CERTAIN; else None.

    Certain means: the file is gone, it was in a folder BESIDE this project
    with a name this project had, no folder of that name is there any more
    (else it may be another project's), and exactly one file of this project
    is that file."""
    try:
        path = Path(value)
        if not value.strip() or not path.is_absolute() or path.exists():
            return None
        parts = _below(path, root.parent)
        if parts is None or len(parts) < 2 or parts[0] not in former:
            return None
        if os.path.lexists(root.parent / parts[0]):
            return None
        same = root.joinpath(*parts[1:])
        fits = {same} if same.is_file() else set()
        named = _named_after_the_project(parts[-1], parts[0], root.name)
        if named is not None and same.with_name(named).is_file():
            fits.add(same.with_name(named))
        return str(fits.pop()) if len(fits) == 1 else None
    except (OSError, ValueError):
        return None


def mend_former_paths(root: Path, former_names: "list[str]") -> int:
    """For a project renamed by an earlier version: a stored path that names
    a file under one of its former names becomes the path of that file here.
    Anything that is not certain is left as it is."""
    root = Path(root)
    former = [_nfc(n) for n in former_names or [] if _nfc(n) != _nfc(root.name)]
    if not former:
        return 0
    try:
        n = _rewrite(_settings_files(root), lambda v: _here_now(v, root, former),
                     former)
    except Exception:                              # noqa: BLE001
        log.warning("could not mend the stored paths of %s", root,
                    exc_info=True)
        return 0
    if n:
        log.info("%s: the settings named files under a former name of this "
                 "project; they name the project's own files again (%d "
                 "file(s))", root.name, n)
    return n
