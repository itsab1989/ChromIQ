"""The fake-USB harness executables, built once and CACHED ON DISK across
workers and runs (speed round 2026-12-14; the model is the demo-project cache
in tests/conftest.py).

About twenty test files prove the helper's wire by building a harness of
``native/chartread_helper`` (``cmake -S ... -B ...`` and ``cmake --build
--target <harness>``) and RUNNING it. Each built the whole vendored instrument
library again in its own folder: 40-96 s of setup per file, about 500 s of a
gate, for executables that are the same bytes every time the sources are.

So the executable is cached, keyed by everything that decides its bytes:

* the CONTENT of every file of the source tree that is configured (its
  ``CMakeLists.txt``, the helper, its ``tests/`` harnesses), of the sibling
  ``instlib`` it compiles, and of ``win_version.cmake`` / ``.rc.in``;
* every ``-D`` given to cmake, and for a ``-D`` that names a folder (an old
  release's driver files, Argyll's upstream ones), the content of that folder;
* the toolchain: ``cmake --version``, the C compiler's ``--version`` (``$CC``
  or ``cc``), on macOS the SDK path and version, the platform, and the
  environment variables a compiler or cmake reads (CC, CFLAGS, ...);
* the target's name.

A changed byte in any of them is another key, so it is built again: a mutation
in the driver or a harness is compiled and run exactly as before. Only the
BUILD is cached; every harness is still RUN by its test, every time.

Safe for parallel workers: one lock file per entry (``fcntl.flock``), the
build happens in a private folder, and a finished executable is moved onto
its key path with ``os.replace`` and a ``.complete`` marker written last, so a
half-built entry is never used. ``CHROMIQ_NATIVE_BUILD_CACHE=0`` builds in a
throwaway folder as before (no cache); ``CHROMIQ_NATIVE_BUILD_CACHE_DIR``
moves it. Entries unused for 7 days are removed when a new one is written.
"""
from __future__ import annotations

import contextlib
import hashlib
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Iterable, Mapping

#: The folder's name in the system temp folder: tests/conftest.py's sweep and
#: scripts/session_cleanup.py keep it, as they keep the demo-project cache.
CACHE_NAME = "chromiq-native-build-cache"

#: Environment variables that can change what cmake or the compiler produce.
_TOOL_ENV = ("CC", "CFLAGS", "CPPFLAGS", "LDFLAGS", "SDKROOT", "DEVELOPER_DIR",
             "MACOSX_DEPLOYMENT_TARGET", "CMAKE_GENERATOR", "CMAKE_BUILD_TYPE",
             "CMAKE_C_COMPILER_LAUNCHER", "CMAKE_TOOLCHAIN_FILE", "CMAKE_PREFIX_PATH",
             "CMAKE_OSX_ARCHITECTURES", "CMAKE_OSX_DEPLOYMENT_TARGET",
             "CMAKE_OSX_SYSROOT", "LIBRARY_PATH", "C_INCLUDE_PATH", "CPATH")

_UNUSED_DAYS = 7


def enabled() -> bool:
    return os.environ.get("CHROMIQ_NATIVE_BUILD_CACHE", "1") not in ("0", "", "off")


def cache_home() -> Path:
    env = os.environ.get("CHROMIQ_NATIVE_BUILD_CACHE_DIR")
    if env:
        return Path(env)
    real = os.environ.get("CHROMIQ_SUITE_REAL_TMP") or tempfile.gettempdir()
    return Path(real) / CACHE_NAME


def _run_text(cmd) -> str:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=60)
        return f"{r.returncode}\n{r.stdout}\n{r.stderr}"
    except (OSError, subprocess.SubprocessError) as exc:
        return f"unavailable: {type(exc).__name__}"


_TOOLCHAIN: "dict[str, str]" = {}


def toolchain_identity(cmake: str) -> str:
    """What builds the bytes, besides the sources. Worked out once per process
    (and per cmake and environment)."""
    env = "\n".join(f"{k}={os.environ.get(k, '')}" for k in _TOOL_ENV)
    memo = f"{cmake}\n{env}"
    if memo not in _TOOLCHAIN:
        cc = os.environ.get("CC") or "cc"
        parts = [f"python-platform={platform.platform()}",
                 f"machine={platform.machine()}", f"sys.platform={sys.platform}",
                 f"cmake={cmake}", _run_text([cmake, "--version"]),
                 f"cc={shutil.which(cc) or cc}", _run_text([cc, "--version"]), env]
        if sys.platform == "darwin":
            parts += [_run_text(["xcrun", "--show-sdk-path"]),
                      _run_text(["xcrun", "--show-sdk-version"]),
                      _run_text(["xcode-select", "-p"])]
        _TOOLCHAIN[memo] = "\n".join(parts)
    return _TOOLCHAIN[memo]


def _hash_tree(h, root: Path, label: str) -> None:
    """Every file under *root*: its relative path and its bytes."""
    h.update(f"\0tree:{label}\0".encode())
    if root.is_file():
        h.update(root.read_bytes())
        return
    if not root.is_dir():
        h.update(b"\0missing\0")
        return
    files = sorted(p for p in root.rglob("*") if p.is_file())
    for p in files:
        rel = p.relative_to(root).as_posix()
        h.update(f"\0file:{rel}\0{p.stat().st_size}\0".encode())
        h.update(p.read_bytes())


def source_key(src: Path, defines: "Mapping[str, str]", cmake: str) -> str:
    """The key of one configured tree: sources, -D values, toolchain."""
    src = Path(src).resolve()
    h = hashlib.sha256()
    h.update(b"chromiq-native-build-cache v1\0")
    h.update(toolchain_identity(cmake).encode("utf-8", "replace"))
    _hash_tree(h, src, "src")
    native = src.parent
    _hash_tree(h, native / "instlib", "instlib")
    for name in ("win_version.cmake", "win_version.rc.in"):
        _hash_tree(h, native / name, name)
    for k in sorted(defines):
        v = str(defines[k])
        if v and Path(v).is_dir():
            # a folder of sources (an old release's files, written into this
            # run's temp folder): its CONTENT decides the bytes, not where
            # this run happened to put it
            h.update(f"\0define:{k}=<folder>\0".encode())
            _hash_tree(h, Path(v), f"define:{k}")
        else:
            h.update(f"\0define:{k}={v}\0".encode())
    return h.hexdigest()


def _exe_name(target: str) -> str:
    return target + (".exe" if sys.platform == "win32" else "")


@contextlib.contextmanager
def _locked(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a+", encoding="utf-8") as fh:
        try:
            import fcntl
        except ImportError:              # Windows: no lock; the atomic
            yield                         # publish still keeps it correct
            return
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


def _configure_and_build(cmake: str, src: Path, build: Path, targets,
                         defines: "Mapping[str, str]", timeout: int, env=None) -> None:
    args = [cmake, "-S", str(src), "-B", str(build), "-DCMAKE_BUILD_TYPE=Release"]
    args += [f"-D{k}={v}" for k, v in defines.items()]
    subprocess.run(args, check=True, capture_output=True, timeout=600, env=env)
    jobs = str(max(2, (os.cpu_count() or 4) // 2))
    r = subprocess.run([cmake, "--build", str(build), "--target", *targets, "-j", jobs],
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=timeout, env=env)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]


def _find_exe(build: Path, target: str) -> Path:
    return next(p for p in build.rglob(target + "*")
                if p.is_file() and os.access(p, os.X_OK)
                and p.name in (target, target + ".exe"))


def _prune(home: Path, keep: "set[Path]") -> None:
    cutoff = time.time() - _UNUSED_DAYS * 86400
    for entry in home.iterdir():
        if entry in keep or not entry.is_dir():
            continue
        mark = entry / ".complete"
        try:
            used = mark.stat().st_mtime if mark.is_file() else entry.stat().st_mtime
        except OSError:
            continue
        if used < cutoff:
            shutil.rmtree(entry, ignore_errors=True)
            with contextlib.suppress(OSError):
                (home / (entry.name + ".lock")).unlink()


def build_targets(src: Path, targets: Iterable[str], *,
                  defines: "Mapping[str, str] | None" = None,
                  scratch: "Path | None" = None, timeout: int = 900,
                  env=None) -> "dict[str, Path]":
    """``{target: executable}`` for every target of the cmake tree *src*,
    configured with ``-DCMAKE_BUILD_TYPE=Release`` and *defines*: from the
    cache, or built (and cached) now. *scratch* is where an uncached build
    goes when the cache is off. Run the returned executables; never write to
    them."""
    import pytest
    targets = list(dict.fromkeys(targets))
    defines = dict(defines or {})
    cmake = shutil.which("cmake")
    if cmake is None:
        pytest.skip("cmake not available: the helper is not built here")
    src = Path(src)
    if not enabled():
        build = Path(scratch or tempfile.mkdtemp(prefix="chromiq-native-build-")) / "build"
        _configure_and_build(cmake, src, build, targets, defines, timeout, env)
        return {t: _find_exe(build, t) for t in targets}

    home = cache_home()
    home.mkdir(parents=True, exist_ok=True)
    base = source_key(src, defines, cmake)
    entries = {t: home / f"{t}-{hashlib.sha256((base + t).encode()).hexdigest()[:24]}"
               for t in targets}

    def ready(t) -> bool:
        return (entries[t] / ".complete").is_file() and \
            (entries[t] / _exe_name(t)).is_file()

    out: "dict[str, Path]" = {}
    missing = [t for t in targets if not ready(t)]
    with contextlib.ExitStack() as locks:
        for t in sorted(missing):            # one order: no deadlock
            locks.enter_context(_locked(home / (entries[t].name + ".lock")))
        missing = [t for t in targets if not ready(t)]   # another worker's
        if missing:
            staging = Path(tempfile.mkdtemp(prefix="chromiq-build-", dir=str(home)))
            try:
                _configure_and_build(cmake, src, staging / "build", missing,
                                     defines, timeout, env)
                for t in missing:
                    exe = _find_exe(staging / "build", t)
                    entry_tmp = staging / ("entry-" + t)
                    entry_tmp.mkdir()
                    shutil.copy2(exe, entry_tmp / _exe_name(t))
                    (entry_tmp / ".complete").write_text(
                        f"{base}\n{t}\n", encoding="utf-8")
                    if entries[t].exists():   # a marker-less leftover
                        shutil.rmtree(entries[t], ignore_errors=True)
                    os.replace(entry_tmp, entries[t])
            finally:
                shutil.rmtree(staging, ignore_errors=True)
            with contextlib.suppress(OSError):
                _prune(home, set(entries.values()))
    for t in targets:
        assert ready(t), f"{t}: no executable in {entries[t]}"
        with contextlib.suppress(OSError):
            os.utime(entries[t] / ".complete")      # last used
        out[t] = entries[t] / _exe_name(t)
    return out


#: What `build_target` built in this process: {target: executables}. The guard
#: against real instrument readers in conftest.py lets the simulated reader
#: through by this path, never by its name.
BUILT: "dict[str, set[Path]]" = {}


def build_target(src: Path, target: str, **kw) -> Path:
    exe = build_targets(src, [target], **kw)[target]
    BUILT.setdefault(target, set()).add(exe.resolve())
    return exe
