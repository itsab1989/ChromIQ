# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""Read a camera's raw photo for a DCP (part of the DCP camera profiles Beta, #223).

Basti, 2026-12-11: *"the user should not need to use external tools or the
command line."* So the scanner and camera window takes the raw photo itself
while the Beta is on. This module turns it into what a DCP must be made from:
a 16-bit TIFF that is linear, in the camera's own colours and NOT white
balanced, the same as ``dcraw -r 1 1 1 1 -o 0 -H 0 -T -6 -W -g 1 1`` (DCamProf's
tutorial). It also finds the camera's name as Adobe spells it.

THE READERS, in this order (Basti, 2026-12-11):

1. a LibRaw the user picked in Preferences > Paths, once it has passed the
   health check in a separate process (workflow/libraw_capi.check_library);
2. the LibRaw shipped with ChromIQ (the library file the rawpy wheel carries;
   LGPL 2.1 or CDDL, built without LibRaw's GPL demosaic packs; terms in
   THIRD-PARTY-NOTICES.md, "Raw photo reader");
3. Adobe DNG Converter, when the user has installed it: it turns the photo
   into a DNG, which a LibRaw above then reads (workflow/dng_converter.py).
   With "Adobe DNG Converter first" in Preferences it goes first.

All of them through LibRaw's C interface (workflow/libraw_capi.py), so a newer
LibRaw needs no new ChromIQ. The picture is read at the camera's full size
(round 3, 2026-12-11; it was binned 2 x 2 before, which is harmless for a
chart that fills the frame but halves a small one for chart recognition), in
a process of its own (workflow/raw_read_job.py), so the window never waits.

THE NAME. Lightroom and Camera Raw offer a DCP only for raw photos whose camera
matches its ``UniqueCameraModel`` exactly. In order:

1. a DNG names it itself (tag 50708), which is exactly the name;
2. Adobe's own camera profiles on this computer, when Lightroom or Camera Raw is
   installed, each carry the exact name; LibRaw's make and model are matched to
   them ignoring capitals, spaces and punctuation ("Nikon Z6_3" is Adobe's
   "Nikon Z 6 3", "Pentax K-r" is "PENTAX K-r");
3. otherwise LibRaw's normalised make and model ("Canon EOS R5 Mark II" for the
   file whose EXIF says "Canon EOS R5m2").
"""
from __future__ import annotations

import logging
import os
import re
import struct
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)

#: File endings the raw route takes. A DNG is a raw file too.
RAW_SUFFIXES = frozenset({
    ".dng", ".cr2", ".cr3", ".crw", ".nef", ".nrw", ".arw", ".srf", ".sr2",
    ".raf", ".orf", ".rw2", ".rwl", ".pef", ".srw", ".x3f", ".3fr", ".fff",
    ".iiq", ".mos", ".mef", ".mrw", ".erf", ".kdc", ".dcr", ".raw", ".gpr",
})

#: Where Adobe keeps its own camera profiles (read only, never written).
ADOBE_PROFILE_DIRS = (
    "/Library/Application Support/Adobe/CameraRaw/CameraProfiles",
    os.path.join(os.environ.get("PROGRAMDATA", r"C:\ProgramData"),
                 "Adobe", "CameraRaw", "CameraProfiles"),
)


class RawError(Exception):
    """Why a raw photo could not be read. ``code`` is for the caller."""

    def __init__(self, code: str, detail: str = "", *, version: str = "",
                 user_library_problem: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail
        #: The LibRaw that tried first ("" when none loads).
        self.version = version
        #: Why the LibRaw chosen in Preferences was not used ("" = it was, or
        #: none was chosen).
        self.user_library_problem = user_library_problem


def is_raw(path) -> bool:
    return Path(path).suffix.lower() in RAW_SUFFIXES


def output_name(photo: Path) -> str:
    return photo.stem + "-linear.tif"


# ---------------------------------------------------------------- the camera name

def _key(name: str) -> str:
    return re.sub(r"[^0-9a-z]", "", name.lower())


def dng_unique_camera_model(path) -> str:
    """Tag 50708 of a DNG's first IFD, or "" (read with nothing but struct)."""
    try:
        with open(path, "rb") as f:
            head = f.read(8)
            if head[:2] == b"II":
                e = "<"
            elif head[:2] == b"MM":
                e = ">"
            else:
                return ""
            (off,) = struct.unpack(e + "I", head[4:8])
            f.seek(off)
            (n,) = struct.unpack(e + "H", f.read(2))
            entries = f.read(12 * n)
            for k in range(n):
                tag, typ, count, val = struct.unpack(e + "HHII", entries[12 * k:12 * k + 12])
                if tag != 50708 or typ not in (1, 2):
                    continue
                if count <= 4:
                    raw = entries[12 * k + 8:12 * k + 8 + count]
                else:
                    f.seek(val)
                    raw = f.read(min(count, 256))
                return raw.split(b"\0")[0].decode("ascii", "replace").strip()
    except (OSError, struct.error):
        return ""
    return ""


_ADOBE_NAMES: "dict[str, str] | None" = None


def adobe_camera_names(dirs=ADOBE_PROFILE_DIRS) -> "dict[str, str]":
    """{key: exact UniqueCameraModel} of Adobe's own profiles here, {} if none."""
    global _ADOBE_NAMES
    if _ADOBE_NAMES is not None and dirs is ADOBE_PROFILE_DIRS:
        return _ADOBE_NAMES
    from workflow.dcp_profile import TAG_UNIQUE_CAMERA_MODEL
    names: dict[str, str] = {}
    for d in dirs:
        std = Path(d) / "Adobe Standard"
        if not std.is_dir():
            continue
        for p in std.glob("*.dcp"):
            try:
                b = p.read_bytes()
                if b[:4] != b"IIRC":
                    continue
                (off,) = struct.unpack_from("<I", b, 4)
                (n,) = struct.unpack_from("<H", b, off)
                for k in range(n):
                    tag, typ, count, val = struct.unpack_from("<HHII", b, off + 2 + 12 * k)
                    if tag == TAG_UNIQUE_CAMERA_MODEL:
                        raw = (b[off + 10 + 12 * k:off + 14 + 12 * k] if count <= 4
                               else b[val:val + count])
                        name = raw.split(b"\0")[0].decode("ascii", "replace").strip()
                        if name:
                            names.setdefault(_key(name), name)
                        break
            except (OSError, struct.error):
                continue
    if dirs is ADOBE_PROFILE_DIRS:
        _ADOBE_NAMES = names
    return names


def camera_name(path, lib=None, adobe_dirs=ADOBE_PROFILE_DIRS) -> "tuple[str, str]":
    """``(name, where it came from)`` for the raw photo at ``path``."""
    if Path(path).suffix.lower() == ".dng":
        name = dng_unique_camera_model(path)
        if name:
            return name, "dng"
    make = model = ""
    if lib is not None:
        try:
            make, model = lib.camera(path)
        except Exception:  # noqa: BLE001 — a name is a convenience
            make = model = ""
    if not model:
        return "", ""
    name = model if model.lower().startswith(make.lower()) else f"{make} {model}".strip()
    exact = adobe_camera_names(adobe_dirs).get(_key(name))
    if exact:
        return exact, "adobe"
    return name, "libraw"


# ---------------------------------------------------------------- the readers

ROUTE_BUILTIN_FIRST = "builtin"
ROUTE_CONVERTER_FIRST = "dng-first"
ROUTE_DEFAULT = ROUTE_BUILTIN_FIRST

_CHECKS: "dict[tuple, dict]" = {}


def user_library_health(path, keep_going=None) -> dict:
    """The separate-process check of a user's LibRaw, once per file version
    (per process: the reading process is new for each photo)."""
    from workflow.libraw_capi import check_library
    p = Path(path)
    try:
        st = p.stat()
        key = (str(p.resolve()), st.st_mtime_ns, st.st_size)
    except OSError as exc:
        return {"ok": False, "error": str(exc)}
    if key not in _CHECKS:
        out = check_library(p, keep_going=keep_going)
        if out.get("error") == "stopped":
            return out                       # not a verdict on the library
        _CHECKS[key] = out
    return _CHECKS[key]


@dataclass(frozen=True)
class RawRead:
    tiff: Path               # the linear camera-native 16-bit TIFF written
    camera: str              # the name for "Camera model name", "" if unknown
    camera_from: str         # "dng", "adobe", "libraw" or ""
    size: "tuple[int, int]"  # width, height of the TIFF
    via: str                 # "user-libraw", "libraw" or "dng-converter"
    libraw_version: str      # the LibRaw that decoded it
    user_library_problem: str = ""   # why the user's LibRaw was not used
    as_shot: tuple = ()      # the camera's white balance, for the PREVIEW only


def _libraries(user_library: str, skip=frozenset(),
               on_stage=None, keep_going=None) -> "tuple[list, str]":
    from workflow import libraw_capi as lc
    libs, problem = [], ""
    user = lc.resolve_user_library(user_library)
    if user_library.strip() and "user-libraw" in skip:
        problem = skip_reason("user-libraw", skip)
    elif user_library.strip():
        if user is None or not user.exists():
            problem = f"not found: {user_library}"
        else:
            if on_stage:
                on_stage("user-libraw")
            health = user_library_health(user, keep_going)
            if health.get("ok"):
                try:
                    libs.append(("user-libraw", lc.LibRaw.load(user)))
                except lc.LibRawError as exc:
                    problem = str(exc)
            else:
                problem = health.get("error") or (
                    f"version {health.get('version', '?')} decoded the test "
                    f"file wrongly ({health.get('worst')})")
    builtin = lc.builtin_library()
    if builtin is not None and "libraw" not in skip and not (libs and Path(libs[0][1].path) == builtin):
        try:
            if on_stage:
                on_stage("libraw")
            libs.append(("libraw", lc.LibRaw.load(builtin)))
        except lc.LibRawError:
            pass
    return libs, problem


def skip_reason(via: str, skip) -> str:
    """Why a route is left out: ``skip`` maps a route to the reason (a set
    gives no reason)."""
    reason = skip.get(via, "") if isinstance(skip, dict) else ""
    return reason or "it stopped the reading process"


def read_linear(path, dest_dir, *, fallback_dirs=(), user_library: str = "",
                converter: str = "", route: str = ROUTE_DEFAULT,
                skip=frozenset(), on_stage=None, keep_going=None) -> RawRead:
    """Write ``<photo>-linear.tif`` into ``dest_dir`` (or, when that folder
    cannot be written, the first of ``fallback_dirs`` that can) and name the
    camera. The photo is decoded once and DNG Converter runs at most once,
    into a private temporary folder, whatever the folders.

    Raises RawError: "no-raw-reader" (no LibRaw loads), "unsupported" (no
    LibRaw knows the format and no DNG Converter is installed), "unreadable"
    (the file is not a readable raw photo), "converter-failed" (DNG Converter
    ran and could not help either), "not-written" (no folder could be
    written).

    ``skip`` names routes ("user-libraw", "libraw", "dng-converter") not to
    try: workflow/raw_read_job.py leaves out a route whose earlier attempt
    took its process down. ``on_stage(route)`` is called before each route
    loads or reads anything, so the parent knows which one was at work if the
    process ends. ``keep_going()`` returning False stops DNG Converter."""
    from workflow import dng_converter as dc
    from workflow import libraw_capi as lc
    path, dest_dir = Path(path), Path(dest_dir)
    libs, problem = _libraries(user_library, skip, on_stage, keep_going)
    if problem:
        log.warning("the LibRaw chosen in Preferences is not used: %s", problem)
    exe = None if "dng-converter" in skip else dc.find(converter)
    if not libs:
        if "libraw" in skip:
            raise RawError("crashed", "LibRaw: " + skip_reason("libraw", skip),
                           user_library_problem=problem)
        raise RawError("no-raw-reader", problem or "no LibRaw library loads",
                       user_library_problem=problem)

    def decode_with_libraries(photo: Path):
        last = None
        for via, lib in libs:
            try:
                if on_stage:
                    on_stage(via)
                return via, lib, lib.decode(photo)
            except lc.LibRawError as exc:
                log.info("LibRaw %s (%s) could not read %s: %s", lib.version,
                         via, photo.name, exc)
                last = exc
        raise last

    def via_converter():
        # Into a folder of its own: a camera card cannot be written, and a
        # user's own file of the same name is never touched.
        import shutil
        import tempfile
        work = Path(tempfile.mkdtemp(prefix="chromiq-dng-"))
        try:
            if on_stage:
                on_stage("dng-converter")
            dng = dc.convert(exe, path, work, keep_going=keep_going)
            via, lib, img = decode_with_libraries(dng)
            name, where = camera_name(dng, lib)
        finally:
            shutil.rmtree(work, ignore_errors=True)
        return "dng-converter", lib, img, name, where

    result = None
    converter_error = None
    if route == ROUTE_CONVERTER_FIRST and exe is not None:
        try:
            result = via_converter()
        except (dc.DngConverterError, lc.LibRawError) as exc:
            if getattr(exc, "code", "") == "stopped":     # Stop, or its time is up
                raise RawError("stopped", "stopped") from exc
            log.info("DNG Converter first did not work for %s: %s", path.name, exc)
            converter_error = exc
    last_code = ""
    if result is None:
        try:
            via, lib, img = decode_with_libraries(path)
            name, where = camera_name(path, lib)
            result = via, lib, img, name, where
        except lc.LibRawError as exc:
            last_code = exc.code
            if exe is None:
                code = "unreadable" if exc.code == "unreadable" else "unsupported"
                raise RawError(code, str(exc), version=libs[0][1].version,
                               user_library_problem=problem) from exc
    if result is None:
        try:
            if converter_error is not None:      # it has had its turn already
                raise converter_error
            result = via_converter()
        except (dc.DngConverterError, lc.LibRawError) as exc:
            if getattr(exc, "code", "") == "stopped":
                raise RawError("stopped", "stopped") from exc
            raise RawError("converter-failed", f"{last_code}; {exc}",
                           version=libs[0][1].version,
                           user_library_problem=problem) from exc
    via, lib, img, name, where = result
    if on_stage:
        on_stage(via)              # the write of a big TIFF gets a fresh time limit
    import tifffile
    out, last = None, None
    for folder in (dest_dir, *map(Path, fallback_dirs)):
        target = folder / output_name(path)
        tmp = target.with_name(target.stem + ".part.tif")
        try:
            folder.mkdir(parents=True, exist_ok=True)
            tifffile.imwrite(tmp, img, photometric="rgb")
            tmp.replace(target)
            out = target
            break
        except OSError as exc:
            log.warning("could not write the raw photo's TIFF in %s: %s",
                        folder, exc)
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
            last = exc
    if out is None:
        raise RawError("not-written", str(last), version=lib.version,
                       user_library_problem=problem)
    log.info("raw photo %s read to %s (%dx%d) by %s, LibRaw %s (%s); camera %r from %s",
             path.name, out.name, img.shape[1], img.shape[0], via, lib.version,
             lib.path, name, where or "nowhere")
    return RawRead(tiff=out, camera=name, camera_from=where,
                   size=(int(img.shape[1]), int(img.shape[0])), via=via,
                   libraw_version=lib.version, user_library_problem=problem,
                   as_shot=tuple(getattr(lib, "last_as_shot", ()) or ()))
