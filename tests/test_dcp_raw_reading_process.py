# SPDX-License-Identifier: AGPL-3.0-or-later
"""DCP camera profiles Beta, round 3 (#223): a raw photo is read in a separate
process. The window never waits for it, has a Stop, and a LibRaw or a DNG
Converter that crashes or hangs ends only that process: ChromIQ says so in
plain words and goes on with the next route.
"""
from __future__ import annotations

import ast
import inspect
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication  # noqa: E402

from tests.test_dcp_raw_routes import (  # noqa: E402
    HOMEBREW_LIBRAW, _dng, _FakeSettings, _read, _scanner)
from ui import raw_read_process as rrp  # noqa: E402
from workflow import libraw_capi as lc  # noqa: E402
from workflow import measurement_messages as M  # noqa: E402
from workflow import raw_read_job as job  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
needs_posix = pytest.mark.skipif(sys.platform == "win32",
                                 reason="the stand-ins are scripts")

# The stand-in "crashes" with SIGKILL, not abort(): a SIGABRT or SIGSEGV makes
# macOS write a crash report and show "Python quit unexpectedly" on the user's
# screen at every suite run (4.3.103). The reader treats any death by a signal
# (QProcess CrashExit) the same way, so the test proves the same thing.
# tests/test_no_test_crashes_a_process_for_real.py keeps it that way.
CRASHING_LIBRAW_C = r"""
#include <dlfcn.h>
#include <string.h>
#include <stdlib.h>
#include <signal.h>
#include <unistd.h>
typedef int (*open_fn)(void *, const char *);
int libraw_open_file(void *data, const char *name) {
    if (!strstr(name, "libraw_check")) { kill(getpid(), SIGKILL); }
    static open_fn real;
    if (!real) {
        void *h = dlopen("%s", RTLD_NOW);
        real = (open_fn)dlsym(h, "libraw_open_file");
    }
    return real(data, name);
}
"""


def _crashing_libraw(tmp_path) -> Path:
    """A LibRaw that passes ChromIQ's check (the real Homebrew libraw_r reads
    the test photo) and then crashes on any other photo, as an unfinished
    development build might."""
    if sys.platform != "darwin" or not HOMEBREW_LIBRAW.exists() or not shutil.which("cc"):
        pytest.skip("needs macOS, a C compiler and Homebrew's LibRaw")
    src = tmp_path / "crashing.c"
    src.write_text(CRASHING_LIBRAW_C % HOMEBREW_LIBRAW, encoding="utf-8")
    lib = tmp_path / "libraw_r.dylib"
    subprocess.run(["cc", "-dynamiclib", "-o", str(lib), str(src),
                    f"-Wl,-reexport_library,{HOMEBREW_LIBRAW}"],
                   check=True, capture_output=True, timeout=120)
    assert lc.check_library(lib)["ok"], "the stand-in must pass the check"
    return lib


def _hanging_converter(tmp_path) -> "tuple[Path, Path]":
    """A DNG Converter that never finishes; it writes its process id."""
    pid = tmp_path / "converter.pid"
    exe = tmp_path / "hanging-dng-converter"
    exe.write_text(f"#!{sys.executable}\nimport os, time\n"
                   f"open({str(pid)!r}, 'w').write(str(os.getpid()))\n"
                   "time.sleep(60)\n", encoding="utf-8")
    exe.chmod(0o755)
    return exe, pid


def _written(pid: Path) -> bool:
    """The file is there AND holds the number: under load a test saw it empty."""
    return pid.exists() and bool(pid.read_text(encoding="utf-8").strip())


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    try:                           # a zombie child of nobody here is gone
        out = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)],
                             capture_output=True, text=True, encoding="utf-8",
                             timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return True
    return bool(out.strip()) and not out.strip().startswith("Z")


def _wait_for(cond, limit_s=30.0):
    end = time.monotonic() + limit_s
    while not cond() and time.monotonic() < end:
        QApplication.processEvents()
        time.sleep(0.02)
    return cond()


# ---------------------------------------------------------------- the process

def test_chromiq_itself_never_loads_libraw_while_reading(tmp_path, monkeypatch):
    """The window's process loads no LibRaw and decodes nothing: the photo
    is read all the same, by the separate process."""
    def refuse(*_a, **_k):
        raise AssertionError("LibRaw loaded in ChromIQ's own process")
    monkeypatch.setattr(lc.LibRaw, "load", classmethod(refuse))
    monkeypatch.setattr(lc, "check_library", refuse)
    dng = _dng(tmp_path, "IMG_1.dng", camera="Canon EOS 5D", patch=30)
    dlg = _scanner(_FakeSettings(tmp_path, camera_profiles_beta=True))
    try:
        dlg._use_scan(str(dng))
        assert dlg._raw_reading(), "the window goes on while the photo is read"
        assert dlg._raw_box is not None and dlg._raw_box.isVisible()
        assert _wait_for(lambda: not dlg._raw_reading())
        assert dlg._cur_shot()["path"] == dlg._convert_dir() / "IMG_1-linear.tif"  # never beside the photo (4.3.102)
        assert dlg._raw_box is None
    finally:
        dlg.deleteLater()


def test_a_user_libraw_that_crashes_on_a_real_photo_leaves_chromiq_alive(tmp_path):
    lib = _crashing_libraw(tmp_path)
    dng = _dng(tmp_path, "IMG_7.dng", camera="Canon EOS 5D", patch=30)
    dlg = _scanner(_FakeSettings(tmp_path, camera_profiles_beta=True,
                                 raw_libraw_path=str(lib)))
    try:
        _read(dlg, dng)
        log = dlg._log.toPlainText()
        assert M.M_SCAN_RAW_LIBRARY_SKIPPED.render(path="", problem="")[0] in log
        assert "it crashed the reading process" in log
        assert "Raw photo read: IMG_7.dng" in log
        assert dlg._cur_shot()["path"] == dlg._convert_dir() / "IMG_7-linear.tif"  # never beside the photo (4.3.102)
        assert dlg._raw_reader.crashes == [("user-libraw", "it crashed the reading process")]
    finally:
        dlg.deleteLater()


@needs_posix
def test_a_hanging_converter_is_ended_said_and_the_next_route_reads(tmp_path, monkeypatch):
    monkeypatch.setitem(rrp.STAGE_LIMIT_S, "dng-converter", 2)
    exe, pid = _hanging_converter(tmp_path)
    dng = _dng(tmp_path, "IMG_8.dng", camera="Canon EOS 5D", patch=30)
    dlg = _scanner(_FakeSettings(tmp_path, camera_profiles_beta=True,
                                 dng_converter_path=str(exe),
                                 raw_reader_route="dng-first"))
    try:
        _read(dlg, dng)
        log = dlg._log.toPlainText()
        title = M.M_SCAN_RAW_READER_CRASHED.render(file="", reader="", problem="")[0]
        assert title in log and "Adobe DNG Converter stopped working" in log
        assert "did not finish in time" in log
        assert "Raw photo read: IMG_8.dng" in log
        assert dlg._cur_shot()["path"] == dlg._convert_dir() / "IMG_8-linear.tif"  # never beside the photo (4.3.102)
        assert _wait_for(lambda: not _alive(int(pid.read_text(encoding="utf-8"))), 10), \
            "the time limit ends DNG Converter too"
    finally:
        dlg.deleteLater()


@needs_posix
def test_stop_ends_the_reading_and_the_converter_and_loads_nothing(tmp_path):
    exe, pid = _hanging_converter(tmp_path)
    dng = _dng(tmp_path, "IMG_9.dng", camera="Canon EOS 5D", patch=30)
    dlg = _scanner(_FakeSettings(tmp_path, camera_profiles_beta=True,
                                 dng_converter_path=str(exe),
                                 raw_reader_route="dng-first"))
    try:
        before = dict(dlg._cur_shot())
        dlg._use_scan(str(dng))
        assert _wait_for(lambda: _written(pid))
        assert _wait_for(lambda: "Adobe DNG Converter" in dlg._raw_box.labelText())
        from PyQt6.QtWidgets import QPushButton
        (stop,) = dlg._raw_box.findChildren(QPushButton)
        assert stop.text() == "Stop"
        stop.click()
        assert _wait_for(lambda: not dlg._raw_reading(), 15)
        assert "was stopped. Nothing was loaded." in dlg._log.toPlainText()
        assert dlg._cur_shot() == before
        assert _wait_for(lambda: not _alive(int(pid.read_text(encoding="utf-8"))), 10), \
            "Stop ends DNG Converter too"
        assert not (tmp_path / "IMG_9-linear.tif").exists()
    finally:
        dlg.deleteLater()


@needs_posix
def test_closing_the_window_while_reading_leaves_no_process(tmp_path):
    exe, pid = _hanging_converter(tmp_path)
    dng = _dng(tmp_path, "IMG_10.dng")
    dlg = _scanner(_FakeSettings(tmp_path, camera_profiles_beta=True,
                                 dng_converter_path=str(exe),
                                 raw_reader_route="dng-first"))
    dlg._use_scan(str(dng))
    assert _wait_for(lambda: _written(pid))
    proc_pid = int(dlg._raw_reader._proc.processId())
    dlg.done(0)
    assert not dlg._raw_reading()
    assert _wait_for(lambda: not _alive(proc_pid), 10)
    assert _wait_for(lambda: not _alive(int(pid.read_text(encoding="utf-8"))), 10)
    dlg.deleteLater()


def test_the_process_writes_an_answer_and_names_its_stages(tmp_path):
    dng = _dng(tmp_path, "IMG_11.dng", camera="Canon EOS 5D")
    job.write_job(tmp_path / "job.json", photo=dng, dest_dir=tmp_path / "o",
                  result=tmp_path / "r.json", stop=tmp_path / "stop")
    program, args = job.command()
    env = {**os.environ, job.JOB_ENV: str(tmp_path / "job.json")}
    res = subprocess.run([program, *args], env=env, capture_output=True, text=True,
                         encoding="utf-8", timeout=120)
    assert res.returncode == 0, res.stderr
    assert job.STAGE_PREFIX + "libraw" in res.stdout
    rr = job.result_from_json(__import__("json").loads((tmp_path / "r.json").read_text(encoding="utf-8")))
    assert rr.tiff == tmp_path / "o" / "IMG_11-linear.tif" and rr.camera == "Canon EOS 5D"


def test_main_hands_over_to_the_reading_process_before_logging():
    src = (ROOT / "main.py").read_text("utf-8")
    assert "CHROMIQ_RAW_READ" in src and "run_job_if_asked" in src
    assert src.index("run_job_if_asked") < src.index("configure_logging()")
    assert src.index("run_job_if_asked") < src.index("from PyQt6")


def test_the_runner_has_no_thread_no_lambda_and_no_wait_cursor():
    """CLAUDE.md: no self-capturing lambda on a child's signal, worker objects
    never destroyed on their QThread (there is none), no wait cursor."""
    from ui.dialogs import scanin_dialog as sd
    src = inspect.getsource(rrp)
    assert "QThread" not in src and "moveToThread" not in src
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "connect":
            assert not any(isinstance(a, ast.Lambda) for a in node.args)
    for name in ("_start_raw_read", "_raw_read_done", "_raw_read_stage",
                 "_stop_raw_read", "done"):
        body = inspect.getsource(getattr(sd.ScannerProfileDialog, name))
        assert "OverrideCursor" not in body and "lambda" not in body
    assert "read_linear" not in inspect.getsource(sd)


# ---------------------------------------------------------------- round 3, 4 and 6

def test_on_linux_the_raw_filter_takes_capital_endings_too():
    """A Linux file dialog matches "*.cr2" against "IMG_1.cr2" only; cameras
    write "IMG_1.CR2". macOS and Windows match either way: unchanged there."""
    import re
    from ui.dialogs import scanin_dialog as sd
    from workflow import raw_photo
    lin = sd._both_letter_cases(sd._SCAN_FILTER_RAW, "linux")
    pats = set(re.findall(r"\*\.\w+", lin.split(";;")[1]))
    for suf in raw_photo.RAW_SUFFIXES:
        assert {f"*{suf}", f"*{suf.upper()}"} <= pats
    for plat in ("darwin", "win32"):
        assert sd._both_letter_cases(sd._SCAN_FILTER_RAW, plat) == sd._SCAN_FILTER_RAW
    assert "_both_letter_cases(tr(_SCAN_FILTER_RAW))" in inspect.getsource(
        sd.ScannerProfileDialog._pick_scan)
    assert raw_photo.is_raw("IMG_1.CR2") and raw_photo.is_raw("img_1.cr2")


def test_a_raw_photo_is_read_at_full_size_and_the_check_stays_binned(tmp_path):
    from workflow import raw_photo
    rr = raw_photo.read_linear(lc.CHECK_FILE, tmp_path)
    lib = lc.LibRaw.load(lc.builtin_library())
    full = lib.decode(lc.CHECK_FILE)
    assert rr.size == (full.shape[1], full.shape[0]) == (124, 84)
    assert lib.decode(lc.CHECK_FILE, binned=True).shape[:2] == (42, 62)
    assert "binned=True" in inspect.getsource(lc.check_in_this_process)


# ---------------------------------------------------------------- review of round 3

def _stand_in(tmp_path, monkeypatch, body: str):
    """Start ``body`` (Python, with ``job`` the parsed job and ``run_real()``
    the real reading process) instead of the reading process."""
    real_program, real_args = job.command()
    script = tmp_path / "stand_in.py"
    script.write_text(
        "import json, os, subprocess, sys, time\n"
        f"job = json.load(open(os.environ[{job.JOB_ENV!r}], encoding='utf-8'))\n"
        "def run_real():\n"
        f"    return subprocess.run([{real_program!r}, *{real_args!r}]).returncode\n"
        + body, encoding="utf-8")
    monkeypatch.setattr(job, "command", lambda: (sys.executable, [str(script)]))


@needs_posix
def test_a_crash_of_the_built_in_libraw_is_said_and_chromiq_stays(tmp_path, monkeypatch):
    from PyQt6.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox, "exec", lambda box: 0)
    # SIGKILL, not os.abort(): see CRASHING_LIBRAW_C.
    _stand_in(tmp_path, monkeypatch,
              "if 'libraw' not in job['skip']:\n"
              "    print('chromiq-raw-stage libraw', flush=True)\n"
              "    import signal\n"
              "    os.kill(os.getpid(), signal.SIGKILL)\n"
              "sys.exit(run_real())\n")
    dng = _dng(tmp_path, "IMG_12.dng")
    dlg = _scanner(_FakeSettings(tmp_path, camera_profiles_beta=True))
    try:
        _read(dlg, dng)
        log = dlg._log.toPlainText()
        assert ("While reading IMG_12.dng, the LibRaw that comes with ChromIQ "
                "stopped working") in log
        assert M.M_SCAN_RAW_FAILED.render(file="", problem="")[0] in log
        assert dlg._raw_reader.crashes[0] == ("libraw", "it crashed the reading process")
        assert not dlg._cur_shot()["path"]
    finally:
        dlg.deleteLater()


@needs_posix
def test_a_process_that_ends_before_any_route_names_no_reader(tmp_path, monkeypatch):
    from PyQt6.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox, "exec", lambda box: 0)
    _stand_in(tmp_path, monkeypatch, "sys.exit(3)\n")
    dng = _dng(tmp_path, "IMG_13.dng")
    dlg = _scanner(_FakeSettings(tmp_path, camera_profiles_beta=True))
    try:
        _read(dlg, dng)
        log = dlg._log.toPlainText()
        assert M.M_SCAN_RAW_READER_CRASHED.render(file="", reader="", problem="")[0] not in log
        assert "the reading process ended with code 3" in log
        assert M.M_SCAN_RAW_FAILED.render(file="", problem="")[0] in log
    finally:
        dlg.deleteLater()


@needs_posix
def test_a_stop_after_the_tiff_was_written_leaves_no_tiff(tmp_path, monkeypatch):
    _stand_in(tmp_path, monkeypatch, "run_real()\ntime.sleep(30)\n")
    dng = _dng(tmp_path, "IMG_14.dng")
    dlg = _scanner(_FakeSettings(tmp_path, camera_profiles_beta=True))
    out = dlg._convert_dir()          # the TIFF is never written beside the photo
    (out / "IMG_14-linear.part.tif").write_bytes(b"half")   # an earlier kill
    try:
        dlg._use_scan(str(dng))
        assert _wait_for(lambda: (out / "IMG_14-linear.tif").exists())
        dlg._stop_raw_read()
        assert _wait_for(lambda: not dlg._raw_reading(), 15)
        assert not (out / "IMG_14-linear.tif").exists()
        assert not (out / "IMG_14-linear.part.tif").exists()
        assert not (tmp_path / "IMG_14-linear.tif").exists()
        assert "was stopped. Nothing was loaded." in dlg._log.toPlainText()
    finally:
        dlg.deleteLater()


def test_the_reading_process_keeps_its_temporary_files_in_the_job_folder():
    src = inspect.getsource(rrp.RawReadProcess._launch)
    assert '"TMPDIR", "TEMP", "TMP"' in src
    assert "os.setpgrp()" in inspect.getsource(job.run_job_if_asked)
    assert "waitForFinished(STOP_GRACE_MS)" not in inspect.getsource(rrp.RawReadProcess.abandon)
