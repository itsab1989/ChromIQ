"""Setting a chart's files aside and putting them back without losing one.

4.3.136: the first file that would not go back stopped the loop, and the whole
copy was then deleted with everything still in it. So here every file goes on
its own, a good file is only ever replaced by a complete one (`os.replace`),
and what could not go back is kept in the folder's ``old/<date>/``.
"""
from __future__ import annotations

import errno
import filecmp
import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Iterable, NamedTuple

from core.logger import get_logger

log = get_logger(__name__)


class KeptFiles(NamedTuple):
    """What could not be put back, and where it is now."""
    folder: Path            #: where the files are kept
    place: Path             #: the folder they belong in
    files: "list[str]"      #: their names, below either folder
    why: OSError            #: what the first of them met


def _same(a: Path, b: Path) -> bool:
    try:
        if a.is_symlink() or b.is_symlink():
            return (a.is_symlink() and b.is_symlink()
                    and os.readlink(a) == os.readlink(b))
        return b.is_file() and filecmp.cmp(a, b, shallow=False)
    except OSError:
        return False


def _is_folder(p: Path) -> bool:
    return p.is_dir() and not p.is_symlink()


def _files_below(p: Path) -> "list[Path]":
    if not _is_folder(p):
        return [p]
    # os.walk, not rglob: a folder that cannot be read must raise
    out: "list[Path]" = []

    def refuse(exc):
        raise exc
    for base, dirs, names in os.walk(p, onerror=refuse):
        out += [Path(base) / n for n in names]
        out += [Path(base) / d for d in dirs if (Path(base) / d).is_symlink()]
    return sorted(out)


def copy_checked(src: Path, dst: Path) -> None:
    """Copy *src* to *dst*; *dst* is complete or what it was before."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(f".chromiq-{os.getpid()}.part")
    try:
        shutil.copy2(src, tmp, follow_symlinks=False)
        if not src.is_symlink() and tmp.stat().st_size != src.stat().st_size:
            raise OSError(errno.EIO, os.strerror(errno.EIO), str(src))
        os.replace(tmp, dst)
    except BaseException:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            log.warning("could not remove %s", tmp)
        raise


def copy_aside(paths: "Iterable[Path]", into: Path) -> None:
    """Copy every file (and folder) of *paths* into *into*. Raises OSError
    when one cannot be copied: the copy is then not complete."""
    for p in paths:
        for f in _files_below(p):
            copy_checked(f, into / p.name / f.relative_to(p)
                         if f != p else into / p.name)


def set_aside(p: Path, into: Path) -> None:
    """Move *p* into *into*. Raises OSError, with *p* untouched, unless a
    complete copy is there."""
    dst = into / p.name
    try:
        os.rename(p, dst)
        return
    except OSError as why:
        log.info("%s could not be moved aside (%s), copying it", p.name, why)
    copy_aside([p], into)
    # complete over there; one that is open elsewhere may stay here as well
    try:
        shutil.rmtree(p) if _is_folder(p) else p.unlink()
    except OSError as exc:
        log.warning("Could not clear %s: %s", p, exc)


def _put_one_back(src: Path, dst: Path) -> None:
    if _same(src, dst):
        src.unlink()
        return
    if _is_folder(dst):
        raise IsADirectoryError(errno.EISDIR, os.strerror(errno.EISDIR),
                                str(dst))
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.replace(src, dst)            # whole, or not at all
    except OSError as exc:
        if exc.errno != errno.EXDEV:
            raise
        copy_checked(src, dst)
        src.unlink()


def put_back(aside: Path, place: Path) -> "KeptFiles | None":
    """Put every file of *aside* back into *place*: the chart's own files
    first, folders (exports/) last. None when all of them are back and
    *aside* is gone. Otherwise what is left is kept in ``old/<date>/`` and
    returned."""
    left: "list[str]" = []
    first: "OSError | None" = None
    try:
        items = sorted(aside.iterdir(), key=lambda p: (_is_folder(p), p.name))
    except OSError as exc:
        return KeptFiles(aside, place, [], exc)
    for item in items:
        try:
            files = _files_below(item)
        except OSError as exc:
            files, first = [], first or exc
            left.append(item.name)
        for f in files:
            rel = f.relative_to(aside)
            try:
                _put_one_back(f, place / rel)
            except OSError as exc:
                log.warning("Could not put %s back: %s", rel, exc)
                left.append(rel.as_posix())
                first = first or exc
    if not left:
        shutil.rmtree(aside, ignore_errors=True)
        return None
    return KeptFiles(_keep(aside, place), place, left, first)


def _keep(aside: Path, place: Path) -> Path:
    """Move *aside* to a dated folder of its own in *place*/old, or, when
    old/ takes nothing, to a name in *place* that the Finder shows."""
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    dest, n = place / "old" / stamp, 2
    while dest.exists():
        dest, n = place / "old" / f"{stamp}_{n}", n + 1
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        os.rename(aside, dest)
    except OSError as exc:
        log.warning("%s cannot go into old/: %s", aside.name, exc)
        dest, n = place / f"chart-files-kept-{stamp}", 2
        while dest.exists():
            dest, n = place / f"chart-files-kept-{stamp}_{n}", n + 1
        try:
            os.rename(aside, dest)
        except OSError as exc2:
            log.warning("%s stays where it is: %s", aside, exc2)
            return aside
    log.warning("kept what could not be put back in %s", dest)
    return dest
