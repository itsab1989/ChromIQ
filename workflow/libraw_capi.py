# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""LibRaw through its plain C interface (part of the DCP camera profiles Beta, #223).

WHY THE C INTERFACE AND NOT A PYTHON BINDING. Basti, 2026-12-11: a user must be
able to replace the raw library with a newer LibRaw, development builds
included, without waiting for a ChromIQ release (the LGPL expects exactly that).
A compiled binding such as rawpy is tied to the LibRaw it was built against; the
C functions used here (``libraw_init``, ``libraw_open_file``, ``libraw_unpack``,
``libraw_dcraw_process``, ``libraw_dcraw_make_mem_image`` and the ``libraw_set_*``
setters) have kept their signatures across LibRaw versions, so any LibRaw file
from 0.20 on can be loaded with ``ctypes`` and asked the same questions.

THE BUILT-IN LIBRARY is the LibRaw shared library the rawpy wheel carries (a
separate file on every system: ``libraw_r.dylib``, ``libraw_r.so``,
``raw_r.dll``). rawpy itself is never imported. A LibRaw the user picks in
Preferences > Paths is used first, but only after `check_library` has loaded it
and decoded `CHECK_FILE` in a SEPARATE process: a library that crashes takes that
process down, never the app.

WHAT A DECODE IS. The same as ``dcraw -r 1 1 1 1 -o 0 -H 0 -T -6 -W -g 1 1``:
camera colours (output colour 0), every channel multiplier 1 (no white balance),
highlights clipped, 16 bits, gamma 1 / slope 1, no automatic brightening,
``adjust_maximum_thr`` 0 (the white level is the camera's, not the brightest
pixel's, so a clipped patch is still recognised as clipped). The demosaiced
picture is then binned 2 x 2 (a quarter of the pixels, no information a patch
average needs is lost).
"""
from __future__ import annotations

import ctypes
import glob
import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

#: LibRaw's own "unsupported file format" answer.
LIBRAW_FILE_UNSUPPORTED = -2
#: libraw_processed_image_t.type of a bitmap.
LIBRAW_IMAGE_BITMAP = 2

ROOT = Path(__file__).resolve().parents[1]
#: A tiny DNG made by ChromIQ itself (scripts/make_libraw_check_dng.py): a 6 x 4
#: patch chart in a known camera's colours, with the expected values beside it.
CHECK_FILE = ROOT / "data" / "raw" / "libraw_check.dng"
CHECK_EXPECTED = ROOT / "data" / "raw" / "libraw_check.json"

#: The environment variable that turns a ChromIQ process into the check.
CHECK_ENV = "CHROMIQ_LIBRAW_CHECK"
CHECK_TIMEOUT_S = 60


class LibRawError(Exception):
    """``code``: "no-library", "unsupported", "unreadable", "no-image"."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


class _Processed(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int), ("height", ctypes.c_ushort),
                ("width", ctypes.c_ushort), ("colors", ctypes.c_ushort),
                ("bits", ctypes.c_ushort), ("data_size", ctypes.c_uint)]


class _IParams(ctypes.Structure):
    # libraw_iparams_t (LibRaw >= 0.20): its first six members.
    _fields_ = [("guard", ctypes.c_char * 4), ("make", ctypes.c_char * 64),
                ("model", ctypes.c_char * 64), ("software", ctypes.c_char * 64),
                ("normalized_make", ctypes.c_char * 64),
                ("normalized_model", ctypes.c_char * 64)]


def builtin_library() -> "Path | None":
    """The LibRaw file shipped with ChromIQ (inside the rawpy wheel's folder)."""
    roots = []
    base = getattr(sys, "_MEIPASS", None)
    if base:
        roots += [Path(base) / "rawpy", Path(base)]
        # macOS .app: the Frameworks folder holds the collected libraries.
        roots += [Path(sys.executable).resolve().parent.parent / "Frameworks" / "rawpy"]
    try:
        import importlib.util
        spec = importlib.util.find_spec("rawpy")
        if spec is not None and spec.origin:
            roots.append(Path(spec.origin).parent)
    except (ImportError, ValueError):
        pass
    pats = ("raw_r.dll", "libraw_r.dylib", "libraw_r.*.dylib",
            ".dylibs/libraw_r*.dylib", "libraw_r.so", "libraw_r.so.*",
            "libraw_r-*.so*", "../rawpy.libs/libraw_r*.so*")
    for r in roots:
        for pat in pats:
            hits = sorted(glob.glob(str(r / pat)))
            if hits:
                return Path(hits[0])
    return None


def resolve_user_library(text: str) -> "Path | None":
    """A user's entry: the library file itself, or a folder that holds one."""
    text = (text or "").strip()
    if not text:
        return None
    p = Path(text).expanduser()
    if p.is_dir():
        for pat in ("libraw_r.dylib", "libraw_r.*.dylib", "libraw.dylib",
                    "libraw_r.so*", "libraw.so*", "libraw_r.dll", "raw_r.dll",
                    "libraw.dll", "lib/libraw_r.dylib", "lib/libraw_r.so*",
                    "bin/libraw.dll", "bin/libraw_r.dll"):
            hits = sorted(glob.glob(str(p / pat)))
            if hits:
                return Path(hits[0])
        return None
    return p


@dataclass
class LibRaw:
    path: Path
    lib: object
    version: str

    @classmethod
    def load(cls, path) -> "LibRaw":
        path = Path(path)
        try:
            lib = ctypes.CDLL(str(path))
            lib.libraw_version.restype = ctypes.c_char_p
            version = lib.libraw_version().decode("ascii", "replace")
            lib.libraw_init.restype = ctypes.c_void_p
            lib.libraw_init.argtypes = [ctypes.c_uint]
            lib.libraw_close.argtypes = [ctypes.c_void_p]
            lib.libraw_unpack.argtypes = [ctypes.c_void_p]
            lib.libraw_dcraw_process.argtypes = [ctypes.c_void_p]
            lib.libraw_dcraw_make_mem_image.restype = ctypes.c_void_p
            lib.libraw_dcraw_make_mem_image.argtypes = [ctypes.c_void_p,
                                                        ctypes.POINTER(ctypes.c_int)]
            lib.libraw_dcraw_clear_mem.argtypes = [ctypes.c_void_p]
            lib.libraw_strerror.restype = ctypes.c_char_p
            lib.libraw_strerror.argtypes = [ctypes.c_int]
            if sys.platform == "win32":
                lib.libraw_open_wfile.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
            else:
                lib.libraw_open_file.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
            for name, argt in (("libraw_set_output_color", [ctypes.c_int]),
                               ("libraw_set_output_bps", [ctypes.c_int]),
                               ("libraw_set_no_auto_bright", [ctypes.c_int]),
                               ("libraw_set_highlight", [ctypes.c_int]),
                               ("libraw_set_bright", [ctypes.c_float]),
                               ("libraw_set_adjust_maximum_thr", [ctypes.c_float]),
                               ("libraw_set_demosaic", [ctypes.c_int]),
                               ("libraw_set_gamma", [ctypes.c_int, ctypes.c_float]),
                               ("libraw_set_user_mul", [ctypes.c_int, ctypes.c_float])):
                fn = getattr(lib, name)
                fn.argtypes = [ctypes.c_void_p] + argt
                fn.restype = None
        except (OSError, AttributeError) as exc:
            raise LibRawError("no-library", f"{path}: {exc}") from exc
        return cls(path=path, lib=lib, version=version)

    # ------------------------------------------------------------ one file
    def _open(self, photo):
        h = self.lib.libraw_init(0)
        if not h:
            raise LibRawError("unreadable", "libraw_init failed")
        if sys.platform == "win32":
            rc = self.lib.libraw_open_wfile(h, str(photo))
        else:
            rc = self.lib.libraw_open_file(h, os.fsencode(str(photo)))
        if rc != 0:
            self.lib.libraw_close(h)
            msg = (self.lib.libraw_strerror(rc) or b"").decode("ascii", "replace")
            raise LibRawError("unsupported" if rc == LIBRAW_FILE_UNSUPPORTED
                              else "unreadable", f"{rc} {msg}")
        return h

    #: the camera's "as shot" white balance (R, G, B multipliers) of the last
    #: photo `decode` read, () when this LibRaw cannot say. FOR THE PREVIEW
    #: ONLY (workflow/raw_preview.py): the decoded values stay unbalanced.
    last_as_shot: tuple = ()

    def _as_shot(self, h) -> tuple:
        fn = getattr(self.lib, "libraw_get_cam_mul", None)
        if fn is None:
            return ()
        fn.restype = ctypes.c_float
        fn.argtypes = [ctypes.c_void_p, ctypes.c_int]
        try:
            mul = tuple(float(fn(h, i)) for i in range(3))
        except (OSError, ValueError):
            return ()
        return mul if all(m > 0 and m == m for m in mul) else ()

    def camera(self, photo) -> "tuple[str, str]":
        """LibRaw's normalised (make, model) of ``photo``, ("", "") if unknown."""
        if not hasattr(self.lib, "libraw_get_iparams"):
            return "", ""
        self.lib.libraw_get_iparams.restype = ctypes.c_void_p
        self.lib.libraw_get_iparams.argtypes = [ctypes.c_void_p]
        h = self._open(photo)
        try:
            ip = _IParams.from_address(self.lib.libraw_get_iparams(h))
            make = (ip.normalized_make or ip.make).decode("ascii", "replace").strip()
            model = (ip.normalized_model or ip.model).decode("ascii", "replace").strip()
        finally:
            self.lib.libraw_close(h)
        return make, model

    def decode(self, photo, *, binned: bool = False) -> np.ndarray:
        """``photo`` as a linear camera-native uint16 (rows, cols, 3) array, at
        the camera's full size (round 3: a photo is read in a process of its
        own, so the window carries no decode; and full size makes no
        assumption about how small the chart is in the frame). ``binned``
        gives each 2 x 2 block's mean, which the health check compares with
        its recorded values."""
        h = self._open(photo)
        try:
            L = self.lib
            L.libraw_set_output_color(h, 0)          # raw camera colours
            L.libraw_set_output_bps(h, 16)
            L.libraw_set_gamma(h, 0, 1.0)
            L.libraw_set_gamma(h, 1, 1.0)
            L.libraw_set_no_auto_bright(h, 1)
            L.libraw_set_bright(h, 1.0)
            L.libraw_set_highlight(h, 0)             # clip
            L.libraw_set_adjust_maximum_thr(h, 0.0)
            # The quickest demosaic (bilinear; one pass on X-Trans). A patch
            # is averaged over its inside afterwards, where the colour is
            # even and a finer demosaic changes nothing but the time (13 s
            # against 2 s on a 40-megapixel Fujifilm file); it differs only
            # at edges, which scanin's sample box keeps away from.
            L.libraw_set_demosaic(h, 0)
            for k in range(4):
                L.libraw_set_user_mul(h, k, 1.0)     # no white balance
            for step in (L.libraw_unpack, L.libraw_dcraw_process):
                rc = step(h)
                if rc != 0:
                    msg = (L.libraw_strerror(rc) or b"").decode("ascii", "replace")
                    raise LibRawError("unsupported" if rc == LIBRAW_FILE_UNSUPPORTED
                                      else "unreadable", f"{rc} {msg}")
            self.last_as_shot = self._as_shot(h)
            err = ctypes.c_int(0)
            ptr = L.libraw_dcraw_make_mem_image(h, ctypes.byref(err))
            if not ptr:
                raise LibRawError("no-image", str(err.value))
            try:
                head = _Processed.from_address(ptr)
                if head.type != LIBRAW_IMAGE_BITMAP or head.colors != 3 or head.bits != 16:
                    raise LibRawError("no-image", f"type {head.type} colors "
                                                  f"{head.colors} bits {head.bits}")
                n = int(head.height) * int(head.width) * 3
                # A view on LibRaw's own buffer, copied (or binned) straight
                # from it before LibRaw frees it.
                buf = (ctypes.c_uint16 * n).from_address(
                    ptr + ctypes.sizeof(_Processed))
                view = np.ctypeslib.as_array(buf).reshape(
                    int(head.height), int(head.width), 3)
                img = bin2x2(view) if binned else view.copy()
                del view, buf
            finally:
                L.libraw_dcraw_clear_mem(ptr)
        finally:
            self.lib.libraw_close(h)
        return img


def bin2x2(img: np.ndarray) -> np.ndarray:
    """Each 2x2 block's rounded mean. Sums in quarter-size uint32 arrays, so
    no full-size widened copy of the image is made."""
    h, w = (img.shape[0] // 2) * 2, (img.shape[1] // 2) * 2
    s = img[0:h:2, 0:w:2].astype(np.uint32)
    s += img[1:h:2, 0:w:2]
    s += img[0:h:2, 1:w:2]
    s += img[1:h:2, 1:w:2]
    s += 2
    s //= 4
    return s.astype(np.uint16)


# ---------------------------------------------------------------- the health check

def check_in_this_process(path) -> dict:
    """Load ``path``, decode `CHECK_FILE`, compare with the expected patches."""
    lib = LibRaw.load(path)
    img = lib.decode(CHECK_FILE, binned=True)
    exp = json.loads(CHECK_EXPECTED.read_text(encoding="utf-8"))
    worst = 0.0
    for (r, c), want in zip(exp["centres_binned"], exp["rgb16"]):
        got = img[r - 1:r + 2, c - 1:c + 2].reshape(-1, 3).mean(axis=0)
        worst = max(worst, float(np.abs(got - np.array(want)).max()) / 65535.0)
    make, model = lib.camera(CHECK_FILE)
    ok = worst <= exp["tolerance"] and img.shape[:2] == tuple(exp["shape_binned"])
    return {"ok": bool(ok), "version": lib.version, "worst": round(worst, 5),
            "camera": f"{make} {model}".strip(), "shape": list(img.shape)}


def run_check_if_asked() -> None:
    """Called first thing in main.py: CHROMIQ_LIBRAW_CHECK=<library> makes this
    process the check, print one JSON line and exit."""
    target = os.environ.get(CHECK_ENV, "").strip()
    if not target:
        return
    try:
        out = check_in_this_process(target)
    except BaseException as exc:  # noqa: BLE001 — report, then fail
        out = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    print("chromiq-libraw-check " + json.dumps(out), flush=True)
    sys.exit(0 if out.get("ok") else 1)


def check_library(path, timeout_s: float = CHECK_TIMEOUT_S, keep_going=None) -> dict:
    """Run the check in a separate process. Never raises; ``{"ok": False,
    "error": ...}`` for a library that fails, hangs or crashes its process."""
    from core.argyll_env import argyll_env
    env = {**os.environ, CHECK_ENV: str(path)}
    if getattr(sys, "frozen", False):
        cmd = [sys.executable]
    else:
        cmd = [sys.executable, "-c",
               "import sys; sys.path.insert(0, sys.argv[1]); "
               "from workflow.libraw_capi import run_check_if_asked; "
               "run_check_if_asked()", str(ROOT)]
    kw = {}
    if sys.platform == "win32":
        kw["creationflags"] = 0x08000000             # CREATE_NO_WINDOW
    import time
    try:
        proc = subprocess.Popen(cmd, env=argyll_env(env), stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True,
                                encoding="utf-8", errors="replace", **kw)
    except OSError as exc:
        return {"ok": False, "error": str(exc)}
    end = time.monotonic() + timeout_s
    while True:
        # ``keep_going()`` False (the window's Stop) ends the check at once.
        try:
            stdout, _err = proc.communicate(timeout=0.5)
            break
        except subprocess.TimeoutExpired:
            stopped = keep_going is not None and not keep_going()
            if stopped or time.monotonic() > end:
                proc.kill()
                proc.communicate()
                return {"ok": False, "error": "stopped" if stopped
                        else f"did not finish in {timeout_s:.0f} s"}
    returncode = proc.returncode
    for line in (stdout or "").splitlines():
        if line.startswith("chromiq-libraw-check "):
            try:
                out = json.loads(line.split(" ", 1)[1])
            except ValueError:
                break
            if returncode != 0:
                out["ok"] = False
            return out
    return {"ok": False,
            "error": f"the check process ended with code {returncode}"}
