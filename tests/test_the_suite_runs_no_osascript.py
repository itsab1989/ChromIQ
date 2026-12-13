"""The test suite starts no `osascript`, and installs no DCP into Adobe's folder.

2026-12-12 (`~/Desktop/ChromIQ-work/2026-12-12_session_crash/`): every
process that talks to the window server opens a WindowServer connection whose
Mach ports are never given back, and near ~306k ports macOS kills the whole
GUI session. `core/alert_sound.py` asks AppleScript for the alert volume at
every measurement start, and the suite starts hundreds of measurements with
fakes: about 320 ports per 5 minutes of a gate. `tests/conftest.py` stubs it
for the whole run; users are not affected.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

from core import alert_sound

ROOT = Path(__file__).resolve().parents[1]


def test_the_alert_volume_question_is_stubbed_in_the_suite():
    from tests import conftest
    assert alert_sound._alert_volume is conftest._suite_alert_volume


def test_describe_starts_no_process(monkeypatch):
    started = []

    def record(args, *a, **kw):
        started.append(args)
        raise AssertionError(f"a process was started: {args!r}")

    monkeypatch.setattr(subprocess, "run", record)
    monkeypatch.setattr(subprocess, "Popen", record)
    line = alert_sound.describe()
    assert line.startswith("macOS alert sound at measurement start")
    assert started == []


def test_osascript_lives_only_where_the_suite_stubs_it():
    """A new `osascript` call in app code would leak ports again in the
    suite: stub it in conftest, then add its file here."""
    found = set()
    for folder in ("core", "ui", "workflow"):
        for f in (ROOT / folder).rglob("*.py"):
            text = f.read_text(encoding="utf-8", errors="replace")
            code = "\n".join(ln for ln in text.splitlines()
                             if not ln.lstrip().startswith("#"))
            if re.search(r"[\"']osascript[\"']", code):
                found.add(f.relative_to(ROOT).as_posix())
    main = (ROOT / "main.py").read_text(encoding="utf-8")
    assert "osascript" not in main
    assert found == {"core/alert_sound.py"}


def test_the_dcp_install_folder_is_a_sandbox_in_the_suite():
    from core.platform_paths import dcp_install_dir
    where = dcp_install_dir()
    assert where is not None
    assert "Adobe" not in where.parts
    assert "chromiq-dcp-install-" in str(where)
