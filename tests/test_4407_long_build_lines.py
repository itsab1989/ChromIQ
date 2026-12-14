# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""4.3.107 (Basti, 2026-12-13: "yes do it for 4.3.107"): a scanner or camera
profile that takes long to build says so.

* The busy strip of every tool window counts in minutes and seconds from
  60 s on (`tools_dialogs.busy_elapsed_text`).
* M-SCAN-LONG-BUILD (or -RAW, for a raw photo ChromIQ read) when a cLUT
  profile at Quality High or Ultra starts, never for a matrix, a lower
  quality or the printer path.
* M-SCAN-LONG-BUILD-B2A once, when colprof names its reverse table and the
  build has run for LONG_BUILD_B2A_AFTER_S.

Measured: ~/Desktop/ChromIQ-work/speed_notes/2026-12-13_camera_profile_build_time.md
"""
from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tests.test_4405_review_fixes import _dialog            # noqa: E402
from workflow import measurement_messages as M               # noqa: E402


# ------------------------------------------------------------- the counter
@pytest.mark.parametrize("secs,text", [
    (0, ""), (2, ""), (3, "3 s – still working"),
    (59, "59 s – still working"),
    (60, "1 min 0 s – still working"),
    (61, "1 min 1 s – still working"),
    (119, "1 min 59 s – still working"),
    (120, "2 min 0 s – still working"),
    (3659, "60 min 59 s – still working"),
    (3660, "61 min 0 s – still working"),
])
def test_the_counter_says_minutes_from_a_minute_on(secs, text):
    from ui.dialogs.tools_dialogs import busy_elapsed_text
    assert busy_elapsed_text(secs) == text
    assert "—" not in busy_elapsed_text(secs)


def test_the_counter_is_translated():
    from core import i18n
    from ui.dialogs.tools_dialogs import busy_elapsed_text
    i18n.set_language("de")
    try:
        assert busy_elapsed_text(75) == "1 min 15 s – arbeitet noch"
        assert busy_elapsed_text(150) == "2 min 30 s – arbeitet noch"
        assert busy_elapsed_text(30) == "30 s – arbeitet noch"
    finally:
        i18n.set_language("en")


# ---------------------------------------------------------- the start line
def _params(algo, quality, b2a=""):
    """b2a "": "Also build the reverse table (B2A)" ticked; "n": not (-bn,
    the default since 4.3.107)."""
    return SimpleNamespace(algorithm=algo, quality=quality, b2a_quality=b2a)


def _log(d) -> str:
    return d._log.toPlainText()


@pytest.mark.parametrize("algo,quality,long_", [
    ("x", "h", True), ("l", "h", True), ("x", "u", True),
    ("x", "m", False), ("x", "l", False), ("s", "h", False),
    ("m", "h", False), ("s", "m", False)])
def test_the_start_line_only_for_a_clut_at_high(qapp, tmp_path, algo,
                                                 quality, long_):
    d = _dialog(tmp_path)
    try:
        d._log.clear()
        d._say_long_build(_params(algo, quality))
        said = M.M_SCAN_LONG_BUILD.title in _log(d)
        assert said is long_
        assert M.M_SCAN_LONG_BUILD_RAW.title not in _log(d)
        assert d._long_build is long_
        if long_:
            assert ("“High”" if quality == "h" else "“Ultra”") in _log(d)
    finally:
        d.deleteLater()


@pytest.mark.parametrize("quality", ["h", "u"])
def test_no_start_line_without_the_reverse_table(qapp, tmp_path, quality):
    """The default since 4.3.107: -bn, built in seconds from a TIFF."""
    d = _dialog(tmp_path)
    try:
        d._all_shots = lambda: [{"path": "x.tif", "linear": True}]
        d._log.clear()
        d._say_long_build(_params("x", quality, "n"))
        assert _log(d) == ""
        assert d._long_build is False
    finally:
        d.deleteLater()


def test_the_window_builds_without_the_reverse_table_by_default(qapp,
                                                                tmp_path):
    from ui.dialogs import scanner_colprof as sc
    d = _dialog(tmp_path)
    try:
        assert not d._printer_mode()
        p = sc.make_profile_params(Path("x.ti3"), "d",
                                   {"ptype": "x", "quality": "h"},
                                   d._effective_adv())
        assert p.b2a_quality == "n"
        assert d._is_long_build(p) is False
    finally:
        d.deleteLater()


def test_a_raw_photo_gets_the_raw_line(qapp, tmp_path):
    d = _dialog(tmp_path)
    try:
        d._all_shots = lambda: [{"path": "x.tif", "linear": True}]
        d._log.clear()
        d._say_long_build(_params("x", "h"))
        assert M.M_SCAN_LONG_BUILD_RAW.title in _log(d)
        assert M.M_SCAN_LONG_BUILD.title not in _log(d)
        assert "half an hour" in _log(d)
    finally:
        d.deleteLater()


def test_never_on_the_printer_path(qapp, tmp_path):
    d = _dialog(tmp_path)
    try:
        d._printer_mode = lambda: True
        d._log.clear()
        d._say_long_build(_params("x", "h"))
        assert _log(d) == ""
        assert d._long_build is False
    finally:
        d.deleteLater()


# ------------------------------------------------------------ the B2A line
def _arm(d, *, long_=True, ago=0.0):
    import time
    d._log.clear()
    d._say_long_build(_params("x", "h" if long_ else "m"))
    d._log.clear()
    d._colprof_started = time.monotonic() - ago


def _feed(d, line):
    on_line, _found = d._watch_profile_check()
    on_line(line)


def test_the_b2a_line_comes_once_after_two_minutes(qapp, tmp_path):
    d = _dialog(tmp_path)
    try:
        _arm(d, ago=30)
        _feed(d, "Creating B to A tables")
        d._say_b2a_running()
        assert M.M_SCAN_LONG_BUILD_B2A.title not in _log(d), \
            "said before two minutes"
        d._colprof_started -= M.LONG_BUILD_B2A_AFTER_S
        for _ in range(5):
            d._say_b2a_running()
        assert _log(d).count(M.M_SCAN_LONG_BUILD_B2A.title) == 1
    finally:
        d.deleteLater()


def test_no_b2a_line_without_colprof_naming_it(qapp, tmp_path):
    d = _dialog(tmp_path)
    try:
        _arm(d, ago=600)
        _feed(d, "Done A to B table creation")
        d._say_b2a_running()
        assert M.M_SCAN_LONG_BUILD_B2A.title not in _log(d)
    finally:
        d.deleteLater()


def test_no_b2a_line_for_a_short_build_or_after_the_end(qapp, tmp_path):
    d = _dialog(tmp_path)
    try:
        _arm(d, long_=False, ago=600)
        _feed(d, "Creating B to A tables")
        d._say_b2a_running()
        assert M.M_SCAN_LONG_BUILD_B2A.title not in _log(d)
        _arm(d, ago=600)
        _feed(d, "Creating B to A tables")
        d._long_build = False                   # what _finish does
        d._say_b2a_running()
        assert M.M_SCAN_LONG_BUILD_B2A.title not in _log(d)
    finally:
        d.deleteLater()


def test_a_second_long_build_says_it_again(qapp, tmp_path):
    d = _dialog(tmp_path)
    try:
        for _ in range(2):
            _arm(d, ago=600)
            _feed(d, "Creating B to A tables")
            d._say_b2a_running()
            d._say_b2a_running()
            assert _log(d).count(M.M_SCAN_LONG_BUILD_B2A.title) == 1
    finally:
        d.deleteLater()


def test_no_b2a_line_during_the_cam_clip_retry(qapp, tmp_path):
    """The retry with -bn builds no reverse table (4.3.105)."""
    d = _dialog(tmp_path)
    try:
        _arm(d, ago=600)
        _feed(d, "Creating B to A tables")
        d._profiler.no_b2a_retry = "retried"
        d._say_b2a_running()
        assert M.M_SCAN_LONG_BUILD_B2A.title not in _log(d)
    finally:
        d._profiler.no_b2a_retry = ""
        d.deleteLater()


def test_the_busy_tick_asks_for_the_b2a_line():
    import inspect
    from ui.dialogs import scanin_dialog as sd
    src = inspect.getsource(sd.ScannerProfileDialog._update_busy_label)
    assert "super()._update_busy_label()" in src
    assert "self._say_b2a_running()" in src
    fin = inspect.getsource(sd.ScannerProfileDialog._finish)
    assert "self._long_build = False" in fin


def test_the_texts_promise_nothing_unmeasured_and_have_no_em_dash():
    for m in M.SCAN_LONG_BUILD_MESSAGES:
        assert "—" not in m.title + m.body
        assert not m.approved
    # measured: the raw builds at High were stopped at 18 and 25 min, still
    # in the reverse table, so the text gives no upper limit
    assert "still running after 25 minutes" in M.M_SCAN_LONG_BUILD_RAW.body
    assert "or more" in M.M_SCAN_LONG_BUILD_RAW.body
    for m in (M.M_SCAN_LONG_BUILD, M.M_SCAN_LONG_BUILD_RAW):
        # the quicker choice named is the one that leaves the A2B unchanged
        assert f"untick “{M.M_SCAN_B2A_OPTION.title}”" in m.body
        assert "Medium" not in m.body
    assert M.LONG_BUILD_B2A_AFTER_S == 120
