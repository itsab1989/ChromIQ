"""Cross-platform ArgyllCMS discovery for the real-render tests.

The scanner / registration tests shell out to real Argyll tools (``scanin``,
``colprof``, …) and read reference targets from Argyll's ``ref/`` directory.
They historically probed only the macOS default (``/Applications/Argyll/bin``)
and a bare ``scanin`` name, so they silently *skipped* on Windows even with
Argyll installed (the executable is ``scanin.exe`` in a versioned per-user dir).

Resolve both the bin dir and the ref dir the way the app itself does —
``argyll_candidate_dirs()`` covers the standard per-OS install locations,
including versioned Windows installs — while still honouring the
``CHROMIQ_ARGYLL_BIN`` / ``CHROMIQ_ARGYLL_REF`` overrides used by CI.
"""
from __future__ import annotations

import os
from pathlib import Path

from core.platform_paths import argyll_candidate_dirs
from core.resource_path import argyll_binary

__all__ = ["argyll_binary", "argyll_bin_dir", "argyll_tool", "argyll_ref_dir"]


def argyll_bin_dir() -> Path | None:
    """First directory that actually contains Argyll's ``scanin`` — the
    ``CHROMIQ_ARGYLL_BIN`` override first, then the app's own candidate dirs.
    ``None`` when Argyll isn't installed."""
    candidates: list[Path] = []
    env = os.environ.get("CHROMIQ_ARGYLL_BIN")
    if env:
        candidates.append(Path(env))
    candidates.extend(argyll_candidate_dirs())
    for d in candidates:
        if (d / argyll_binary("scanin")).exists():
            return d
    return None


def argyll_tool(name: str) -> str | None:
    """Absolute path (as ``str``) to an Argyll tool, or ``None`` if not found."""
    d = argyll_bin_dir()
    if d is None:
        return None
    p = d / argyll_binary(name)
    return str(p) if p.exists() else None


def argyll_ref_dir() -> Path | None:
    """Argyll's ``ref/`` directory — a sibling of ``bin/`` on every platform.
    Honours the ``CHROMIQ_ARGYLL_REF`` override and falls back to the macOS
    default; ``None`` when it can't be located."""
    env = os.environ.get("CHROMIQ_ARGYLL_REF")
    if env and Path(env).is_dir():
        return Path(env)
    d = argyll_bin_dir()
    if d is not None and (d.parent / "ref").is_dir():
        return d.parent / "ref"
    mac = Path("/Applications/Argyll/ref")
    return mac if mac.is_dir() else None


# ---------------------------------------------------------------------------
# THE HEADLESS ARGYLL FOR THE SUITE (macOS, 2026-12-12)
# ---------------------------------------------------------------------------
# Every launch of a stock macOS Argyll tool that includes ui.h (targen,
# printtarg, colprof, xicclu, profcheck, scanin, ...) creates an NSApplication,
# and WindowServer keeps one Mach port per launch for ever. A gate launches
# Argyll tens of thousands of times; near ~306k ports macOS kills WindowServer
# and the whole GUI session ends (1, 5 and 12 Dec 2026). The suite therefore
# runs a headless build of the SAME Argyll version
# (scripts/build_headless_argyll.sh, native/argyll_headless/ui_headless.patch),
# proven byte-identical apart from time stamps (scripts/check_headless_argyll.py)
# and re-proven on every run by tests/test_headless_argyll_matches_official.py.
#
# Used only when ALL hold: macOS; the build's stamp exists, says every check
# passed and names the installed Argyll's version; nobody pinned the suite to
# another Argyll (CHROMIQ_ARGYLL_BIN set by the caller, or
# CHROMIQ_REAL_ARGYLL=1). Otherwise the installed Argyll, and the run header
# says why. Linux, Windows and CI are untouched. The app never sees any of it.
import functools as _functools
import hashlib as _hashlib
import json as _json
import re as _re
import subprocess as _subprocess
import sys as _sys

_MAC_DEFAULT = "/Applications/Argyll/bin"
HEADLESS_ROOT = Path(os.environ.get(
    "CHROMIQ_HEADLESS_ARGYLL_ROOT",
    Path.home() / "Library" / "Application Support" / "ChromIQ-dev"
    / "argyll-headless"))

#: Tools that open windows or talk to real instruments: they stay on the
#: official build (the headless build installs them as links to it).
OFFICIAL_ONLY = frozenset({
    "dispcal", "dispread", "dispwin", "specplot", "spotread", "chartread",
    "ccxxmake", "illumread", "oeminst"})

#: The decision, made once per run by the controller and inherited by every
#: worker and child through the environment (so the official version is asked
#: once, not once per worker): "headless" or "official".
_DECISION_ENV = "CHROMIQ_SUITE_ARGYLL"
_REASON_ENV = "CHROMIQ_SUITE_ARGYLL_WHY"
_OFFICIAL_ENV = "CHROMIQ_OFFICIAL_ARGYLL_BIN"
_HEADLESS_ENV = "CHROMIQ_HEADLESS_ARGYLL_BIN"

_header_line: str | None = None


def suite_bin() -> Path:
    """The Argyll bin folder this test run launches tools from: the headless
    build when the run uses it, otherwise ``/Applications/Argyll/bin`` exactly
    as the tests always hard-coded (so nothing changes off macOS). Use this,
    never the literal (tests/test_no_hardcoded_argyll_bin_in_tests.py)."""
    if (os.environ.get(_DECISION_ENV) == "headless"
            and os.environ.get(_HEADLESS_ENV)):
        return Path(os.environ[_HEADLESS_ENV])
    return Path(_MAC_DEFAULT)


def official_bin() -> Path:
    """The installed, official Argyll bin folder, whatever the run uses."""
    return Path(os.environ.get(_OFFICIAL_ENV) or _MAC_DEFAULT)


def argyll_version(bin_dir: Path) -> str | None:
    """``X.Y.Z`` from ``targen``'s usage line (one launch), or None."""
    try:
        out = _subprocess.run([str(bin_dir / argyll_binary("targen"))],
                              capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=60,
                              stdin=_subprocess.DEVNULL)
    except (OSError, _subprocess.SubprocessError):
        return None
    m = _re.search(r"Version (\d+\.\d+\.\d+)", out.stdout + out.stderr)
    return m.group(1) if m else None


def _sha256(p: Path) -> str | None:
    try:
        return _hashlib.sha256(Path(p).read_bytes()).hexdigest()
    except OSError:
        return None


def _decide() -> tuple[str, str, Path | None, Path | None]:
    """(decision, reason, headless bin, official bin)."""
    if os.environ.get("CHROMIQ_REAL_ARGYLL") == "1":
        return "official", "CHROMIQ_REAL_ARGYLL=1 asked for it", None, None
    if os.environ.get("CHROMIQ_ARGYLL_BIN"):
        return ("official", "CHROMIQ_ARGYLL_BIN is set by the caller "
                f"({os.environ['CHROMIQ_ARGYLL_BIN']})", None, None)
    official = Path(_MAC_DEFAULT)
    if not (official / "targen").exists():
        return "official", f"no Argyll at {official}", None, None
    version = argyll_version(official)
    if not version:
        return "official", f"could not read the version of {official}", None, official
    home = HEADLESS_ROOT / version
    stamp = home / "stamp.json"
    if not stamp.is_file():
        return ("official", f"no headless build for {version} (build it: "
                "scripts/build_headless_argyll.sh <Argyll source zip>)", None, official)
    try:
        s = _json.loads(stamp.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return "official", f"unreadable stamp {stamp}: {exc}", None, official
    if s.get("version") != version:
        return ("official", f"the headless build is {s.get('version')}, the "
                f"installed Argyll is {version}", None, official)
    if not s.get("checks_passed"):
        return ("official", f"the headless {version} build failed its checks "
                f"({stamp})", None, official)
    # the SAME official binaries it was proven against (a rebuilt keg of the
    # same version, another install) and the patches now in the repo
    against = s.get("checked_against") or {}
    if against.get("bin") != str(official.resolve()):
        return ("official", f"the headless build was checked against "
                f"{against.get('bin')}, not {official.resolve()}", None, official)
    for tool, digest in (against.get("sha256") or {"targen": None}).items():
        if digest != _sha256(official / tool):
            return ("official", f"the installed {tool} is not the one the "
                    "headless build was checked against: rebuild it", None, official)
    patches = Path(__file__).resolve().parents[1] / "native" / "argyll_headless"
    now = {p.name: _sha256(p) for p in sorted(patches.glob("*.patch"))}
    if s.get("patches") != now:
        return ("official", "native/argyll_headless/*.patch changed since the "
                "headless build was made: rebuild it", None, official)
    if not (home / "bin" / "targen").exists():
        return "official", f"{home / 'bin'} has no targen", None, official
    return "headless", f"same version {version} as {official}", home / "bin", official


def configure_suite_argyll(cs, ini: str, child_ini: str) -> None:
    """Called from tests/conftest.py::pytest_configure in every process.

    *cs* is ``core.settings`` (DEFAULTS is moved), *ini* the sandboxed store
    and *child_ini* the one child processes get (both seeded)."""
    global _header_line
    if _sys.platform != "darwin":
        return
    if _DECISION_ENV in os.environ:        # a worker or child: inherit
        decision = os.environ[_DECISION_ENV]
        why = os.environ.get(_REASON_ENV, "")
        headless = (Path(os.environ[_HEADLESS_ENV])
                    if decision == "headless" and os.environ.get(_HEADLESS_ENV)
                    else None)
        if headless is None and decision == "headless":
            decision, why = "official", "the headless folder was not inherited"
            os.environ[_DECISION_ENV] = decision
        official = Path(os.environ.get(_OFFICIAL_ENV) or _MAC_DEFAULT)
    else:
        decision, why, headless, official = _decide()
        os.environ[_DECISION_ENV] = decision
        os.environ[_REASON_ENV] = why
        if official is not None:
            os.environ[_OFFICIAL_ENV] = str(official)
    if decision != "headless" or headless is None:
        _header_line = ("  ArgyllCMS: the INSTALLED build, NOT the headless test "
                        f"build: {why}. Every Argyll launch adds a WindowServer "
                        "port for good (CLAUDE.md, headless Argyll).")
        return
    _header_line = f"  ArgyllCMS: headless test build {headless} ({why})"
    os.environ[_HEADLESS_ENV] = str(headless)
    os.environ["CHROMIQ_ARGYLL_BIN"] = str(headless)
    # PATH too: shutil.which("targen") and a child's PATH discovery find it first
    path = os.environ.get("PATH", "")
    if path.split(os.pathsep)[0] != str(headless):
        os.environ["PATH"] = str(headless) + os.pathsep + path
    cs.DEFAULTS["argyll_bin_path"] = str(headless)
    from PyQt6.QtCore import QSettings
    for f in (ini, child_ini):
        QSettings(str(f), QSettings.Format.IniFormat).setValue(
            "argyll_bin_path", str(headless))
    _install_launch_redirect(headless, official or Path(_MAC_DEFAULT))


def header_line() -> str | None:
    return _header_line


# --- the safety net: a launch of the official build goes to the headless one
_redirect: dict = {}
_official_depth = 0


class official_calls:
    """``with official_calls(): ...`` lets launches inside reach the official
    build untouched (the tests that compare the two builds)."""

    def __enter__(self):
        global _official_depth
        _official_depth += 1
        return self

    def __exit__(self, *exc):
        global _official_depth
        _official_depth -= 1
        return False


def _mapped(prog):
    """The headless twin of an official Argyll tool path, else *prog*."""
    if not _redirect or _official_depth:
        return prog
    s = os.fspath(prog) if isinstance(prog, os.PathLike) else prog
    if not isinstance(s, str) or not os.path.isabs(s):
        return prog
    hit = _redirect["cache"].get(s)
    if hit is None:
        hit = s
        name = os.path.basename(s)
        if name not in OFFICIAL_ONLY and name in _redirect["tools"]:
            try:
                real = os.path.realpath(s)
                if (os.path.dirname(real) == _redirect["official"]
                        or real == os.path.realpath(
                            os.path.join(_redirect["official_dir"], name))):
                    hit = os.path.join(_redirect["headless"], name)
            except OSError:
                pass
        _redirect["cache"][s] = hit
    if hit == s:
        return prog
    if _redirect["log"]:
        with open(_redirect["log"], "a", encoding="utf-8") as f:
            f.write(f"{os.getpid()} redirected {s}\n")
    return hit


def _install_launch_redirect(headless: Path, official: Path) -> None:
    """Route every launch of an official Argyll tool (whatever path names it:
    /Applications/Argyll/bin, /opt/homebrew/bin, the keg) through
    ``subprocess.Popen`` or ``QProcess`` to the headless build. The settings
    and the swept tests already ask for the headless build; this catches a
    hand-written settings double or a new test that names the official one.

    Known gaps, by design: only argv[0] / the program is rewritten (not a
    ``Popen(executable=...)``), ``official_calls`` is process-wide rather than
    per thread, and a Python child process has no net (it gets
    ``CHROMIQ_ARGYLL_BIN``, ``PATH`` and the seeded child settings instead)."""
    if _redirect:
        return
    _redirect.update(
        official=os.path.realpath(official), official_dir=str(official),
        headless=str(headless),
        tools={p.name for p in headless.iterdir()}, cache={},
        log=os.environ.get("CHROMIQ_ARGYLL_LAUNCH_LOG", ""))

    orig_init = _subprocess.Popen.__init__

    @_functools.wraps(orig_init)       # keeps Popen's signature visible
    def popen_init(self, args, *a, **kw):
        if isinstance(args, (list, tuple)) and args:
            m = _mapped(args[0])
            if m is not args[0]:
                args = [m, *args[1:]]
        elif not kw.get("shell"):
            args = _mapped(args)
        return orig_init(self, args, *a, **kw)

    _subprocess.Popen.__init__ = popen_init

    from PyQt6.QtCore import QProcess
    orig_start, orig_set = QProcess.start, QProcess.setProgram

    @_functools.wraps(orig_start)
    def start(self, *a, **kw):
        if a and isinstance(a[0], (str, os.PathLike)):
            a = (_mapped(a[0]), *a[1:])
        else:
            prog = self.program()
            m = _mapped(prog)
            if m is not prog:
                orig_set(self, m)
        return orig_start(self, *a, **kw)

    @_functools.wraps(orig_set)
    def set_program(self, program):
        return orig_set(self, _mapped(program))

    try:
        QProcess.start = start
        QProcess.setProgram = set_program
    except (AttributeError, TypeError):    # a sip type that refuses: the
        pass                               # settings still point headless
