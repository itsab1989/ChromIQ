# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""4.3.107 (Basti, 2026-12-13): scanner and camera profiles are built
without the reverse (B2A) table, colprof -bn, unless the Expert Options
switch "Also build the reverse table (B2A)" is ticked (kept by Save as
Defaults with the other Expert Options). Printer profiles,
the scanner window's printer path included, are unchanged.

Evidence: ~/Desktop/ChromIQ-work/2026-12-13_b2a_check/RESULTS.md (A2B
byte-identical; only a conversion INTO the camera profile needs B2A; ICC.1
§8.3.2 makes BToA0 optional in an input profile).
"""
from __future__ import annotations

import os
import shutil
import struct
import subprocess
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication  # noqa: E402

from ui.dialogs import scanner_colprof as sc  # noqa: E402
from workflow import measurement_messages as M  # noqa: E402
from workflow.profile_builder import ProfileBuilder  # noqa: E402

DATA = Path(__file__).parent / "data" / "dcp_cc24_canon5d_d65_scanin.ti3"
KEY = sc.B2A_INPUT_KEY


@pytest.fixture
def _app():
    return QApplication.instance() or QApplication([])


def _args(adv, printer, main=None):
    v = sc.effective_adv_vals(adv, printer, None)
    p = sc.make_profile_params(Path("x.ti3"), "d",
                               main or {"ptype": "x", "quality": "h"}, v)
    return ProfileBuilder(None)._build_args(p)


# ---------------------------------------------------------- the command
@pytest.mark.parametrize("main", [
    {"ptype": "x", "quality": "h"}, {"ptype": "l", "quality": "m"},
    {"ptype": "s", "quality": "m"}, dict(sc.SETUP_SMALL),
    dict(sc.SETUP_LARGE), dict(sc.SETUP_INSTRUMENT)])
def test_an_input_profile_has_no_reverse_table_by_default(main):
    args = _args({}, False, main)
    assert args.count("-bn") == 1
    assert args.index("-bn") < len(args) - 1        # an option, not the file


def test_the_switch_builds_the_reverse_table():
    args = _args({KEY: True}, False)
    assert not [a for a in args[:-1] if a.startswith("-b")], args


def test_a_printer_choice_of_b2a_cannot_reach_an_input_profile():
    args = _args({"b2a_on": True, "b2a_q": "h", "-b": "h"}, False)
    assert "-bh" not in args and args.count("-bn") == 1


@pytest.mark.parametrize("adv", [
    {}, {"b2a_on": True, "b2a_q": "h", "-b": "h"},
    {"b2a_on": True, "b2a_q": "n", "-b": "n"},
    {"-S": "/x/Clay.icm", "gamut_mode": "S", "gamut_path": "/x/Clay.icm"},
    {"-r": 1.0, "-ni": True}])
def test_printer_profiles_are_unchanged(adv):
    """The switch is an INPUT key: a printer build's command is the same
    with or without it, and -b is only ever the printer's own choice."""
    plain = _args(dict(adv), True)
    assert _args({**adv, KEY: True}, True) == plain
    assert _args({**adv, KEY: False}, True) == plain
    want = adv.get("-b", "")
    got = [a for a in plain[:-1] if a.startswith("-b")]
    assert got == ([f"-b{want}"] if want else []), plain


# ------------------------------------------------------------ the switch
def test_the_switch_is_in_the_input_panel_only_off_by_default(_app):
    ds = sc.ScannerAdvancedDialog({}, printer=False)
    dp = sc.ScannerAdvancedDialog({}, printer=True)
    try:
        cb = ds._flags[KEY]
        assert not cb.isChecked()
        assert cb.text() == M.M_SCAN_B2A_OPTION.title
        assert ds.values()[KEY] is False
        # the -R switch stays last, right above its lock note
        assert list(ds._flags)[-2:] == [KEY, "-R"]
        assert KEY not in dp._flags and KEY not in dp.values()
    finally:
        ds.deleteLater()
        dp.deleteLater()


def test_the_switch_is_saved_and_restored(_app):
    ds = sc.ScannerAdvancedDialog({KEY: True}, printer=False)
    try:
        assert ds._flags[KEY].isChecked()
        out = ds.values()
        assert out[KEY] is True
        again = sc.ScannerAdvancedDialog(out, printer=False)
        try:
            assert again._flags[KEY].isChecked()
            again.restore_defaults()
            assert again.values()[KEY] is False
        finally:
            again.deleteLater()
    finally:
        ds.deleteLater()


def test_the_window_ticks_saves_and_reopens_it(_app, tmp_path):
    """The real checkbox in the window's Advanced section: it reaches the
    live values and the command preview, Save as Defaults stores it in the
    scanner bucket (`scanner_colprof_configs`, like every Expert Option),
    and a new window opens with it ticked."""
    from PyQt6.QtWidgets import QCheckBox
    from tests.test_4405_review_fixes import _dialog
    d = _dialog(tmp_path)
    try:
        assert d._active_ctx == "chart" and not d._printer_mode()
        assert "-bn" in d._cmd_preview.text()
        label = M.M_SCAN_B2A_OPTION.title
        box = next(c for c in d._adv_inline_body.findChildren(QCheckBox)
                   if c.text() == label)
        assert not box.isChecked()
        box.click()
        assert d._adv_vals[KEY] is True
        assert d._effective_adv()["-b"] == ""
        assert "-bn" not in d._cmd_preview.text()
        d._save_defaults_clicked()
        stored = d._settings.get("scanner_colprof_configs")
        assert stored["chart"]["adv"][KEY] is True
        assert KEY not in (stored.get("printer") or {}).get("adv", {})
        settings = d._settings
    finally:
        d.deleteLater()
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    from tests.test_4405_review_fixes import _Runner
    again = ScannerProfileDialog(_Runner(), settings)
    try:
        assert again._adv_vals.get(KEY) is True
        box = next(c for c in again._adv_inline_body.findChildren(QCheckBox)
                   if c.text() == M.M_SCAN_B2A_OPTION.title)
        assert box.isChecked()
        assert again._effective_adv()["-b"] == ""
    finally:
        again.deleteLater()


# ------------------------------------------------- the real profile, tags
def _tags(icc: Path) -> "list[str]":
    d = icc.read_bytes()
    n = struct.unpack(">I", d[128:132])[0]
    return [d[132 + 12 * i:136 + 12 * i].decode("latin-1") for i in range(n)]


def _tag(icc: Path, sig: str) -> bytes:
    d = icc.read_bytes()
    n = struct.unpack(">I", d[128:132])[0]
    for i in range(n):
        s, off, size = struct.unpack(">4sII", d[132 + 12 * i:144 + 12 * i])
        if s.decode("latin-1") == sig:
            return d[off:off + size]
    raise KeyError(sig)


@pytest.mark.parametrize("b2a", [False, True])
def test_a_real_build_has_a_reverse_table_only_when_asked(tmp_path, b2a):
    from tests.argyll_env import argyll_tool
    colprof = argyll_tool("colprof")
    if not colprof:
        pytest.skip("no colprof")
    work = tmp_path / ("on" if b2a else "off")
    work.mkdir()
    shutil.copy(DATA, work / "cam.ti3")
    v = sc.effective_adv_vals({KEY: b2a}, False, None)
    p = sc.make_profile_params(work / "cam.ti3", "cam",
                               {"ptype": "x", "quality": "l"}, v)
    args = ProfileBuilder(None)._build_args(p)
    r = subprocess.run([colprof, *args], cwd=work, capture_output=True,
                       encoding="utf-8", errors="replace", timeout=300)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    icc = work / "cam.icc"
    tags = _tags(icc)
    assert "A2B0" in tags
    assert ("B2A0" in tags) is b2a, tags


def test_the_forward_table_is_the_same_either_way(tmp_path):
    from tests.argyll_env import argyll_tool
    colprof = argyll_tool("colprof")
    if not colprof:
        pytest.skip("no colprof")
    a2b = {}
    for b2a in (False, True):
        work = tmp_path / str(b2a)
        work.mkdir()
        shutil.copy(DATA, work / "cam.ti3")
        v = sc.effective_adv_vals({KEY: b2a}, False, None)
        p = sc.make_profile_params(work / "cam.ti3", "cam",
                                   {"ptype": "x", "quality": "l"}, v)
        r = subprocess.run([colprof, *ProfileBuilder(None)._build_args(p)],
                           cwd=work, capture_output=True, encoding="utf-8",
                           errors="replace", timeout=300)
        assert r.returncode == 0, r.stdout[-2000:]
        a2b[b2a] = _tag(work / "cam.icc", "A2B0")
    assert a2b[False] == a2b[True]
