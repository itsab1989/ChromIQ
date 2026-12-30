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
import stat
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


#: Written into a copy before its first file goes back. Found when a project
#: is opened, it says that files of this copy may be back already and that the
#: person may have worked in the folder since: then nothing is swept there and
#: nothing is replaced (4.3.136; both cost files).
PUTTING_BACK = ".putting-back"


#: Written into a copy once every file is in it (4.3.139). Found without it
#: when a project is opened, the ChromIQ that made it ended in the middle: what
#: is not in the copy is still in the folder and belongs to the old chart, so
#: nothing is swept there.
COMPLETE = ".complete"

#: Locked by the ChromIQ whose build needs the copy (4.3.139). A second
#: ChromIQ that opened the same project took the copy of a RUNNING build for
#: one of a crash, put the old chart back and removed the copy. The system
#: takes the lock away when a process ends, however it ends, so a copy a crash
#: left is never locked and is put back at the next start as before.
IN_USE = ".in-use"

#: the notes ChromIQ leaves in a copy; none of them is a file of the chart
NOTES = (PUTTING_BACK, COMPLETE, IN_USE)

#: the copies this process has locked, and the open file of each
_HELD: "dict[str, int]" = {}


def _lock(fd: int) -> "bool | None":
    """True: locked now. False: another process has it. None: this disk (a
    share, perhaps) cannot say."""
    try:
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError as exc:
        return False if exc.errno in (errno.EACCES, errno.EAGAIN,
                                      errno.EWOULDBLOCK) else None


def hold(aside: Path) -> None:
    """Say that *aside* belongs to a build of this process. Never raises: a
    copy that cannot be locked is treated as before 4.3.139."""
    let_go(aside)
    try:
        fd = os.open(aside / IN_USE, os.O_RDWR | os.O_CREAT, 0o600)
    except OSError as exc:
        log.info("%s could not be locked: %s", aside, exc)
        return
    if _lock(fd):
        _HELD[str(aside)] = fd
    else:
        os.close(fd)


def let_go(aside: Path) -> None:
    fd = _HELD.pop(str(aside), None)
    if fd is not None:
        try:
            os.close(fd)
        except OSError:
            log.debug("could not close the lock of %s", aside, exc_info=True)


def held_elsewhere(aside: Path) -> bool:
    """True when another ChromIQ that is running needs *aside*."""
    if str(aside) in _HELD:
        return False
    try:
        fd = os.open(aside / IN_USE, os.O_RDWR)
    except OSError:
        return False
    try:
        return _lock(fd) is False
    finally:
        os.close(fd)


def putting_back_began(aside: Path) -> bool:
    return (aside / PUTTING_BACK).exists()


def _mark(aside: Path) -> None:
    try:
        (aside / PUTTING_BACK).touch()
    except OSError as exc:          # (a full disk: moving back needs no room)
        log.warning("could not mark %s: %s", aside, exc)


def _taken(p: Path) -> OSError:
    return FileExistsError(errno.EEXIST, os.strerror(errno.EEXIST), str(p))


def _no_other_chart(aside: Path, place: Path) -> bool:
    """The copy's own .ti2 goes back last. So while it is still in the copy
    and *place* holds no other one, nobody has made a chart there since, and
    what is missing belongs to this one. Otherwise an old page or reading
    would lie beside a chart it does not belong to."""
    def charts(folder):             # (not the "._" files of a foreign drive)
        return [p for p in folder.glob("*.ti2") if not p.name.startswith(".")]
    try:
        return bool(charts(aside)) and all(
            _same(aside / p.name, p) for p in charts(place))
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


def _holds_a_file(p: Path) -> bool:
    try:
        return bool(_files_below(p))
    except OSError:                 # (what cannot be read is not empty)
        return True


def _unlock_our_copy(p: Path) -> None:
    """Take the lock that was copied with a locked file off the COPY, which
    could be neither renamed nor removed with it. The person's file keeps
    its own."""
    st = p.stat()
    locks = getattr(st, "st_flags", 0) & (stat.UF_IMMUTABLE | stat.UF_APPEND)
    if locks:
        os.chflags(p, st.st_flags & ~locks)
    if os.name == "nt":             # "Read-only" does the same on Windows
        p.chmod(st.st_mode | stat.S_IWRITE)


def copy_checked(src: Path, dst: Path) -> None:
    """Copy *src* to *dst*; *dst* is complete or what it was before."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(f".chromiq-{os.getpid()}.part")
    try:
        shutil.copy2(src, tmp, follow_symlinks=False)
        if not src.is_symlink() and tmp.stat().st_size != src.stat().st_size:
            raise OSError(errno.EIO, os.strerror(errno.EIO), str(src))
        if not src.is_symlink():
            _unlock_our_copy(tmp)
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


def locked_file(paths: "Iterable[Path]") -> "Path | None":
    """The first of *paths* that is locked (Get Info > Locked on a Mac): it can
    be neither moved nor removed nor written over, by us or by ArgyllCMS."""
    locks = stat.UF_IMMUTABLE | stat.UF_APPEND | stat.SF_IMMUTABLE \
        | stat.SF_APPEND
    for p in paths:
        try:
            if getattr(p.lstat(), "st_flags", 0) & locks:
                return p
        except OSError:
            continue
    return None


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


def _put_one_back(src: Path, dst: Path, *, replace: bool) -> None:
    if _same(src, dst):
        src.unlink()
        return
    if not replace and os.path.lexists(dst):
        raise _taken(dst)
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
    first, then folders (exports/), and the .ti2 last. None when all of them
    are back and *aside* is gone. Otherwise what is left is kept in
    ``old/<date>/`` and returned.

    A copy that was marked by an earlier try replaces nothing, and all of it
    is kept when *place* has another chart by now."""
    left: "list[str]" = []
    first: "OSError | None" = None
    try:
        again = putting_back_began(aside)
        items = sorted((p for p in aside.iterdir() if p.name not in NOTES),
                       key=lambda p: (p.suffix.lower() == ".ti2",
                                      _is_folder(p), p.name))
    except OSError as exc:
        let_go(aside)
        return KeptFiles(aside, place, [], exc)
    if not any(_holds_a_file(p) for p in items):
        let_go(aside)
        shutil.rmtree(aside, ignore_errors=True)
        return None
    _mark(aside)
    if again and not _no_other_chart(aside, place):
        return KeptFiles(_keep(aside, place), place,
                         [p.name for p in items], _taken(place))
    for item in items:
        try:
            files = _files_below(item)
        except OSError as exc:
            files, first = [], first or exc
            left.append(item.name)
        for f in files:
            rel = f.relative_to(aside)
            try:
                _put_one_back(f, place / rel, replace=not again)
            except OSError as exc:
                log.warning("Could not put %s back: %s", rel, exc)
                left.append(rel.as_posix())
                first = first or exc
    if not left:
        let_go(aside)
        shutil.rmtree(aside, ignore_errors=True)
        return None
    return KeptFiles(_keep(aside, place), place, left, first)


def _keep(aside: Path, place: Path) -> Path:
    """Move *aside* to a dated folder of its own in *place*/old, or, when
    old/ takes nothing, to a name in *place* that is not hidden."""
    let_go(aside)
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
            _mark(aside)            # (if there was no room for it before)
            return aside
    try:
        for note in NOTES:
            (dest / note).unlink(missing_ok=True)
    except OSError:
        log.debug("could not clear the mark", exc_info=True)
    log.warning("kept what could not be put back in %s", dest)
    return dest
