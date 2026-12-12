# SPDX-License-Identifier: AGPL-3.0-or-later
"""No test, and no script, ends a process with a signal macOS reports as a crash.

On 2026-12-11 every everyday tier and gate put a set of "Python quit
unexpectedly" windows on Basti's screen (Python-*.ips and bash-*.ips in
~/Library/Logs/DiagnosticReports, one set per run). They came from the DCP
tests, which crash a child process on purpose to prove that ChromIQ survives
it: a stand-in LibRaw calling ``abort()``, a stand-in reading process calling
``os.abort()``, a stand-in check process running ``kill -SEGV $$``.

SIGABRT, SIGSEGV, SIGBUS, SIGILL, SIGFPE, SIGTRAP and SIGQUIT make macOS'
ReportCrash write a report and show the window. SIGKILL does not, and to the
code under test it is the same thing: a process that died by a signal
(``QProcess.ExitStatus.CrashExit``, a negative ``returncode``). So a test that
needs a crash ends the process with SIGKILL:

    C       kill(getpid(), SIGKILL);
    Python  os.kill(os.getpid(), signal.SIGKILL)
    sh      kill -KILL $$

A file that must still raise one of the reported signals goes on ``ALLOWED``
below, with the reason it does not reach the crash reporter (or why it must).
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

_REPORTED = r"(?:SEGV|ABRT|BUS|ILL|FPE|TRAP|QUIT|IOT|SYS)"

#: What plants a real crash. Written so that this file does not match itself.
PATTERNS = {
    "os.abort()": re.compile(r"\bos\.abort\s*\("),
    "C abort();": re.compile(r"(?<![\w.])abort\s*\(\s*\)\s*;"),
    "C __builtin_trap": re.compile(r"__builtin_trap\s*\("),
    "C raise(SIG...)": re.compile(r"(?<![\w.])raise\s*\(\s*SIG" + _REPORTED),
    "C kill(..., SIG...)": re.compile(r"(?<![\w.])kill\s*\([^;\n]*,\s*SIG" + _REPORTED),
    # (?<=\\n): a shell script written from a Python string, "...\nkill -SEGV $$"
    "sh kill -SIG": re.compile(r"(?:\b|(?<=\\n))kill\s+-(?:s\s+)?(?:SIG)?" + _REPORTED + r"\b"),
    "sh kill -<number>": re.compile(r"(?:\b|(?<=\\n))kill\s+-(?:3|4|5|6|7|8|10|11|12)\b"),
    "os.kill(..., SIG...)": re.compile(r"os\.kill(?:pg)?\s*\([^\n]*?SIG" + _REPORTED),
    "signal.raise_signal": re.compile(r"raise_signal\s*\(\s*(?:signal\.)?SIG" + _REPORTED),
    "ctypes.string_at(0)": re.compile(r"string_at\s*\(\s*0\b"),
    "libc .abort()": re.compile(r"(?:libc|CDLL\([^)]*\))\.abort\s*\("),
    "send_signal(SIG...)": re.compile(
        r"(?:send_signal|pthread_kill|killpg)\s*\([^\n]*?SIG" + _REPORTED),
    "os.kill(..., <number>)": re.compile(
        r"os\.kill(?:pg)?\s*\([^\n]*,\s*(?:3|4|5|6|7|8|10|11|12)\s*\)"),
    "[\"kill\", \"-SIG\"]": re.compile(
        r"[\"']kill[\"']\s*,\s*[\"']-(?:s[\"']\s*,\s*[\"'])?(?:SIG)?"
        r"(?:" + _REPORTED[3:-1] + r"|3|4|5|6|7|8|10|11|12)\b"),
    "faulthandler._<crash>": re.compile(
        r"faulthandler\._(?:sigsegv|sigabrt|sigfpe|read_null|fatal_error"
        r"|stack_overflow|fatal_error_c_thread)\b"),
}

#: path relative to the repo -> (the one pattern it may match, why).
#: Only that pattern: anything else planted in the file is still caught.
ALLOWED = {
    "tests/test_crash_log_is_readable.py": (
        "os.kill(..., SIG...)",
        "sends itself SIGSEGV only after setting SIGSEGV to SIG_IGN; faulthandler "
        "writes its dump, hands the signal back to 'ignore' and the process leaves "
        "through os._exit(0). Nothing dies, nothing is reported (its own guard, "
        "test_no_test_here_crashes_a_process_for_real, keeps it so)."),
}

_SCANNED = ("tests", "scripts")


def _files():
    me = Path(__file__).resolve()
    for top in _SCANNED:
        for p in sorted((ROOT / top).rglob("*.py")):
            if p.resolve() == me or "/data/" in p.as_posix():
                continue
            yield p
        for ext in ("*.sh", "*.c"):
            yield from sorted((ROOT / top).rglob(ext))


def _hits(text: str):
    out = []
    for no, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("# "):        # a Python comment, prose
            continue
        for name, rx in PATTERNS.items():
            if rx.search(line):
                out.append((no, name, line.strip()))
    return out


def test_no_test_or_script_crashes_a_process_for_real():
    bad = []
    for p in _files():
        rel = p.relative_to(ROOT).as_posix()
        allowed = ALLOWED.get(rel, ("", ""))[0]
        for no, name, line in _hits(p.read_text(encoding="utf-8", errors="replace")):
            if name == allowed:
                continue
            bad.append(f"{rel}:{no}: {name}: {line}")
    assert not bad, (
        "A real crash in a test or script puts a crash report and a 'quit "
        "unexpectedly' window on the user's Mac at every run. End the process "
        "with SIGKILL instead (kill(getpid(), SIGKILL) / os.kill(os.getpid(), "
        "signal.SIGKILL) / kill -KILL $$), or put the file on ALLOWED with the "
        "reason:\n" + "\n".join(bad))


def test_every_allowed_file_exists_and_still_needs_its_entry():
    for rel, (pattern, why) in ALLOWED.items():
        p = ROOT / rel
        assert p.is_file(), f"{rel} is on ALLOWED but no longer exists"
        assert pattern in PATTERNS, f"{rel}: {pattern!r} is not a pattern"
        assert len(why) > 40, f"{rel}: give the reason in full"
        assert any(h[1] == pattern for h in _hits(p.read_text(encoding="utf-8"))), (
            f"{rel} no longer plants a reported signal: take it off ALLOWED")


def test_the_guard_finds_each_way_of_crashing():
    planted = [
        'if (bad) { abort(); }',
        '    os.abort()',
        'crash.write_text("#!/bin/sh\\nkill -SEGV $$\\n")',
        'crash.write_text("#!/bin/sh\\nkill -11 $$\\n")',
        'kill -11 $$',
        'kill -s ABRT $$',
        'os.kill(os.getpid(), signal.SIGSEGV)',
        'os.kill(pid, signal.SIGABRT)',
        'raise(SIGSEGV);',
        'kill(getpid(), SIGBUS);',
        'signal.raise_signal(signal.SIGILL)',
        'ctypes.string_at(0)',
        'faulthandler._sigsegv()',
        '__builtin_trap();',
        'proc.send_signal(signal.SIGSEGV)',
        'os.kill(pid, 11)',
        'subprocess.run(["kill", "-SEGV", str(pid)])',
        "subprocess.run(['kill', '-11', str(pid)])",
        'ctypes.CDLL(None).abort()',
        'libc.abort()',
        'signal.pthread_kill(t, signal.SIGABRT)',
    ]
    for line in planted:
        assert _hits(line), f"the guard misses: {line}"
    fine = [
        'kill(getpid(), SIGKILL);',
        'os.kill(os.getpid(), signal.SIGKILL)',
        'kill -KILL $$',
        'kill -9 $$',
        'runner.abort()',
        'self._manager.abort()',
        'os.killpg(pid, signal.SIGKILL)',
        'proc.send_signal(signal.SIGTERM)',
        'os.kill(pid, 9)',
        'subprocess.run(["kill", "-KILL", str(pid)])',
        'os.kill(pid, 0)',
    ]
    for line in fine:
        assert not _hits(line), f"the guard wrongly flags: {line}"
