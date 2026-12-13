"""colprof's rare "CAM clip" stop is built once more without the B2A table.

On Apple Silicon, colprof 3.5.0 (and 3.5.2 beta 1) sometimes ends with exit 1
and "Unexpected failure to return 1 solution on CAM clip for input to output
table" (xicc/xlut.c:1386) while it builds the OPTIONAL B2A table of the scanner
window's command for 100 patches or more (-ax -qh -u -R): about one build in
200, depending on floating-point rounding. The scanner / camera window then
runs colprof once more with the same arguments and -bn. A2B0, wtpt and bkpt
come out byte-identical to a normal build; ChromIQ reads no B2A of an input
profile. Investigation: ~/Desktop/ChromIQ-work/2026-12-12_colprof_camclip.

The retry happens ONLY on that exact message and ONLY for the scanner / camera
build: every other failure, and every printer build, is left as it was.

``tests/data/colprof_camclip_frame.ti3`` is a SIMULATED 525-patch camera read
(the frame for camera photos, made by the 4.3.105 reader from a simulated
photo) on which colprof 3.5.0 arm64 stops with that error, deterministically.
"""
from __future__ import annotations

import inspect
import os
import platform
import struct
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication  # noqa: E402

from workflow import measurement_messages as M  # noqa: E402
from workflow.profile_builder import (  # noqa: E402
    CAMCLIP_FAILURE, ProfileBuilder, with_no_b2a)

DATA = Path(__file__).parent / "data" / "colprof_camclip_frame.ti3"

#: A stand-in colprof: logs its arguments, then behaves as MODE says.
#:   camclip  - the CAM clip error without -bn, a profile with -bn
#:   other    - another colprof error, always
#:   ok       - a profile, always
#:   always   - the CAM clip error without -bn, another error with -bn
#:   anyway   - the CAM clip error, with or without -bn
_FAKE = r"""#!/bin/sh
printf '%s\n' "$@" >> "{calls}"
echo "--END--" >> "{calls}"
mode="$(cat "{mode}")"
base=""
for a in "$@"; do base="$a"; done
has_bn=0
for a in "$@"; do [ "$a" = "-bn" ] && has_bn=1; done
profile() {{
  head -c 4000 /dev/zero > "$base.icc"
  echo "Done A to B table creation"
  echo "Profile check complete, peak err = 1.500000, avg err = 0.500000"
  exit 0
}}
case "$mode" in
  ok) profile ;;
  other) echo "colprof: Error - Something else went wrong"; exit 1 ;;
  camclip)
    [ $has_bn = 1 ] && profile
    : > "$base.icc"
    echo "Creating B to A tables"
    echo "colprof: Error - {msg}"; exit 1 ;;
  anyway)
    : > "$base.icc"
    echo "colprof: Error - {msg}"; exit 1 ;;
  always)
    if [ $has_bn = 1 ]; then echo "colprof: Error - Still broken"; exit 1; fi
    : > "$base.icc"
    echo "colprof: Error - {msg}"; exit 1 ;;
esac
"""


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def fake_colprof(tmp_path):
    """(settings, calls file, set_mode) for a bin folder holding a fake colprof."""
    if sys.platform == "win32":
        pytest.skip("the stand-in colprof is a shell script")
    from core.settings import AppSettings
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    calls, mode = tmp_path / "calls.txt", tmp_path / "mode.txt"
    tool = bin_dir / "colprof"
    tool.write_text(_FAKE.format(calls=calls, mode=mode, msg=CAMCLIP_FAILURE),
                    encoding="utf-8")
    tool.chmod(0o755)
    s = AppSettings()
    before = s.get("argyll_bin_path")
    s.set("argyll_bin_path", str(bin_dir))
    try:
        yield s, calls, (lambda m: mode.write_text(m, encoding="utf-8"))
    finally:
        # the sandboxed store outlives this test in the worker
        s.set("argyll_bin_path", before)


def _calls(calls: Path) -> "list[list[str]]":
    if not calls.is_file():
        return []
    runs, cur = [], []
    for ln in calls.read_text(encoding="utf-8").splitlines():
        if ln == "--END--":
            runs.append(cur)
            cur = []
        else:
            cur.append(ln)
    return runs


def _scanner_params(ti3: Path):
    from ui.dialogs import scanner_colprof
    return scanner_colprof.make_profile_params(
        ti3, "camclip test", dict(scanner_colprof.SETUP_LARGE),
        {"wp_mode": scanner_colprof.SETUP_LARGE["wp_mode"]})


def _build(qtbot, settings, ti3: Path, retry: bool):
    from core.argyll_runner import ArgyllRunner
    runner = ArgyllRunner(settings)
    builder = ProfileBuilder(runner)
    lines: list[str] = []
    codes: list[int] = []
    builder.build(_scanner_params(ti3), on_line=lines.append,
                  on_finish=codes.append, retry_camclip_without_b2a=retry)
    qtbot.waitUntil(lambda: bool(codes), timeout=60_000)
    return builder, lines, codes[0]


def _ti3(tmp_path) -> Path:
    t = tmp_path / "work" / "camera.ti3"
    t.parent.mkdir()
    t.write_text("CTI3\n", encoding="utf-8")
    return t


# ---- the rule ------------------------------------------------------------
def test_with_no_b2a_adds_bn_once_before_the_file():
    assert with_no_b2a(["-v", "-ax", "/x/base"]) == ["-v", "-ax", "-bn", "/x/base"]
    # a description that reads "-bn" is not the option
    assert with_no_b2a(["-D", "-bn", "/x/base"]) == ["-D", "-bn", "-bn", "/x/base"]


def test_the_message_is_argylls_own_words():
    assert CAMCLIP_FAILURE == ("Unexpected failure to return 1 solution on CAM "
                               "clip for input to output table")


def test_the_camclip_message_is_retried_once_with_bn(app, qtbot, tmp_path,
                                                     fake_colprof):
    s, calls, mode = fake_colprof
    mode("camclip")
    ti3 = _ti3(tmp_path)
    builder, lines, code = _build(qtbot, s, ti3, retry=True)
    runs = _calls(calls)
    assert len(runs) == 2, runs
    assert "-bn" not in runs[0]
    assert runs[1] == with_no_b2a(runs[0])
    assert runs[1].count("-bn") == 1
    assert "camclip test" in runs[0]          # one argument, spaces kept
    assert code == 0
    assert builder.no_b2a_retry == "retried"
    title, body = M.M_SCAN_COLPROF_NO_B2A_RETRY.render()
    assert title in lines and body in lines
    # the second run's own lines follow, so the self-check reads ITS fit
    assert lines.index(title) < lines.index(
        "Profile check complete, peak err = 1.500000, avg err = 0.500000")
    assert builder.expected_icc_path(_scanner_params(ti3)).stat().st_size > 1000


def test_another_failure_is_not_retried(app, qtbot, tmp_path, fake_colprof):
    s, calls, mode = fake_colprof
    mode("other")
    builder, lines, code = _build(qtbot, s, _ti3(tmp_path), retry=True)
    assert len(_calls(calls)) == 1
    assert code != 0 and builder.no_b2a_retry == ""
    assert M.M_SCAN_COLPROF_NO_B2A_RETRY.render()[0] not in lines


def test_a_success_is_not_retried(app, qtbot, tmp_path, fake_colprof):
    s, calls, mode = fake_colprof
    mode("ok")
    builder, _lines, code = _build(qtbot, s, _ti3(tmp_path), retry=True)
    assert len(_calls(calls)) == 1
    assert code == 0 and builder.no_b2a_retry == ""


def test_without_the_switch_the_camclip_message_is_not_retried(app, qtbot,
                                                               tmp_path,
                                                               fake_colprof):
    """The printer builds (the Build Profile tab, the window's printer mode)
    never pass the switch, so their failure stays as colprof reported it."""
    s, calls, mode = fake_colprof
    mode("camclip")
    builder, _lines, code = _build(qtbot, s, _ti3(tmp_path), retry=False)
    assert len(_calls(calls)) == 1
    assert code != 0 and builder.no_b2a_retry == ""


def test_a_failed_retry_is_marked_failed_and_not_retried_again(app, qtbot,
                                                               tmp_path,
                                                               fake_colprof):
    s, calls, mode = fake_colprof
    mode("always")
    builder, _lines, code = _build(qtbot, s, _ti3(tmp_path), retry=True)
    assert len(_calls(calls)) == 2
    assert code != 0 and builder.no_b2a_retry == "failed"
    assert "Still broken" in builder.last_output()


# ---- the window ------------------------------------------------------------
def test_only_the_scanner_build_asks_for_the_retry():
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    scanner = inspect.getsource(ScannerProfileDialog._build_profile)
    printer = inspect.getsource(ScannerProfileDialog._build_printer_profile)
    assert "retry_camclip_without_b2a=True" in scanner
    assert "retry_camclip_without_b2a" not in printer
    from ui.tabs import tab_profile
    assert "retry_camclip_without_b2a" not in inspect.getsource(tab_profile)


def _window_build(qtbot, settings, tmp_path, b2a=True):
    """*b2a*: "Also build the reverse table (B2A)" ticked. The retry is only
    ever needed then: without it (the default since 4.3.107) the build
    already has -bn."""
    from core.argyll_runner import ArgyllRunner
    from ui.dialogs import scanner_colprof
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    dlg = ScannerProfileDialog(ArgyllRunner(settings), settings)
    dlg._adv_vals[scanner_colprof.B2A_INPUT_KEY] = b2a
    scan = tmp_path / "scans" / "photo.ti3"
    scan.parent.mkdir()
    scan.write_text(DATA.read_text(encoding="utf-8"), encoding="utf-8")
    ended: list[bool] = []
    real_finish = dlg._finish
    dlg._finish = lambda ok: (ended.append(ok), real_finish(ok))  # type: ignore
    dlg._build_profile([scan], scan.with_suffix(""))
    qtbot.waitUntil(lambda: bool(ended), timeout=60_000)
    return dlg, ended[0]


def test_the_window_says_so_and_builds(app, qtbot, tmp_path, fake_colprof):
    s, calls, mode = fake_colprof
    mode("camclip")
    dlg, ok = _window_build(qtbot, s, tmp_path)
    try:
        log = dlg._log.toPlainText()
        title, body = M.M_SCAN_COLPROF_NO_B2A_RETRY.render()
        assert ok and title in log and body in log
        assert log.index(body) < log.index("[OK]")
        assert len(_calls(calls)) == 2
    finally:
        dlg.deleteLater()


def test_the_window_gives_a_clear_message_when_the_retry_fails(app, qtbot,
                                                               tmp_path,
                                                               fake_colprof):
    s, calls, mode = fake_colprof
    mode("always")
    dlg, ok = _window_build(qtbot, s, tmp_path)
    try:
        log = dlg._log.toPlainText()
        title, body = M.M_SCAN_COLPROF_NO_B2A_FAILED.render()
        assert not ok
        assert f"[ERROR] {title}" in log and body in log
        assert "Still broken" in log.split(body, 1)[1]
    finally:
        dlg.deleteLater()


def test_without_the_reverse_table_there_is_nothing_to_retry(app, qtbot,
                                                              tmp_path,
                                                              fake_colprof):
    """4.3.107: the default build already has -bn, so it runs once."""
    s, calls, mode = fake_colprof
    mode("camclip")
    dlg, ok = _window_build(qtbot, s, tmp_path, b2a=False)
    try:
        runs = _calls(calls)
        assert ok and len(runs) == 1 and runs[0].count("-bn") == 1, runs
        title, _ = M.M_SCAN_COLPROF_NO_B2A_RETRY.render()
        assert title not in dlg._log.toPlainText()
    finally:
        dlg.deleteLater()


def test_a_build_with_bn_is_never_retried(app, qtbot, tmp_path, fake_colprof):
    """Even if the message came: -bn twice would build the same thing."""
    import dataclasses
    from core.argyll_runner import ArgyllRunner
    s, calls, mode = fake_colprof
    mode("anyway")
    builder = ProfileBuilder(ArgyllRunner(s))
    params = dataclasses.replace(_scanner_params(_ti3(tmp_path)),
                                 b2a_quality="n")
    codes: list[int] = []
    builder.build(params, on_line=lambda _l: None, on_finish=codes.append,
                  retry_camclip_without_b2a=True)
    qtbot.waitUntil(lambda: bool(codes), timeout=60_000)
    assert codes[0] != 0
    assert len(_calls(calls)) == 1
    assert builder.no_b2a_retry == ""


# ---- the real colprof ------------------------------------------------------
def _tags(icc: Path) -> "list[str]":
    d = icc.read_bytes()
    n = struct.unpack(">I", d[128:132])[0]
    return [d[132 + 12 * i:136 + 12 * i].decode("latin-1") for i in range(n)]


@pytest.mark.slow
@pytest.mark.skipif(sys.platform != "darwin" or platform.machine() != "arm64",
                    reason="the CAM clip stop was reproduced on macOS arm64 only")
def test_the_real_colprof_stop_builds_a_profile_without_b2a(app, qtbot,
                                                             tmp_path):
    """Measured 2026-12-12: the suite's headless colprof 3.5.0 (the same
    sources as the official one, tests/argyll_env.py) stops on this read the
    way the official binary does, after about 60 s, and the -bn build takes
    about 10 s more."""
    from core.settings import AppSettings
    from tests.argyll_env import suite_bin
    if not (suite_bin() / "colprof").exists():
        pytest.skip(f"no colprof in {suite_bin()}")
    s = AppSettings()
    before = s.get("argyll_bin_path")
    s.set("argyll_bin_path", str(suite_bin()))
    try:
        _real_build(qtbot, s, tmp_path)
    finally:
        s.set("argyll_bin_path", before)


def _real_build(qtbot, s, tmp_path):
    ti3 = tmp_path / "frame.ti3"
    ti3.write_text(DATA.read_text(encoding="utf-8"), encoding="utf-8")
    from core.argyll_runner import ArgyllRunner
    builder = ProfileBuilder(ArgyllRunner(s))
    params = _scanner_params(ti3)
    args = builder._build_args(params)
    for flag in ("-ax", "-qh", "-u", "-R"):
        assert flag in args, args
    lines: list[str] = []
    codes: list[int] = []
    builder.build(params, on_line=lines.append, on_finish=codes.append,
                  retry_camclip_without_b2a=True)
    qtbot.waitUntil(lambda: bool(codes), timeout=600_000)
    if builder.no_b2a_retry == "" and codes[0] == 0:
        pytest.skip("colprof built this read at the first try here: the CAM "
                    "clip stop does not reproduce with this binary")
    assert builder.no_b2a_retry == "retried", "\n".join(lines[-20:])
    assert codes[0] == 0
    icc = builder.expected_icc_path(params)
    tags = _tags(icc)
    assert "A2B0" in tags and "wtpt" in tags and "bkpt" in tags
    assert not [t for t in tags if t.startswith("B2A")], tags
