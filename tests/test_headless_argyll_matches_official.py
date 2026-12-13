"""The headless Argyll the suite runs answers exactly like the installed one.

On macOS the suite launches a headless build of the installed ArgyllCMS
(tests/argyll_env.py; why: every stock launch leaks a WindowServer Mach port
for good). Its stamp says it passed the full byte-identity check when it was
built; THESE tests re-prove it on every run against the official binaries
that are installed NOW, so a drift (an Argyll update, a rebuilt keg, a broken
build) turns the run red instead of quietly testing another Argyll.

They are the ``argyll_official`` set: the only tests that launch the official
build on purpose. Elsewhere (Linux, Windows, CI, or no stamped build) the
suite already runs the official build and they skip.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from tests import argyll_env as AE

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check_headless_argyll as CHK  # noqa: E402

pytestmark = [
    pytest.mark.argyll_official,
    pytest.mark.skipif(
        os.environ.get("CHROMIQ_SUITE_ARGYLL") != "headless",
        reason="this run uses the installed ArgyllCMS, not the headless "
               "build: nothing to compare"),
]


def test_the_headless_build_is_the_installed_version():
    with AE.official_calls():
        official = AE.argyll_version(AE.official_bin())
    assert official and AE.argyll_version(AE.suite_bin()) == official


def test_the_outputs_are_the_same_as_the_official_tools(tmp_path):
    """targen, printtarg, fakeread, colprof, profcheck, xicclu, icclu,
    spec2cie and scanin, once with each build, every file and log compared;
    only creation time stamps may differ."""
    with AE.official_calls():
        res = CHK.identity_check(AE.suite_bin(), AE.official_bin(), tmp_path,
                                 only=CHK.QUICK)
    assert res["passed"], res
    assert res["files"] > 25 and res["raw"] > res["masked"], res


def test_the_window_and_instrument_tools_are_the_official_ones():
    for name in AE.OFFICIAL_ONLY:
        p = AE.suite_bin() / name
        if p.exists():
            assert p.resolve() == (AE.official_bin() / name).resolve(), name


def test_the_app_and_a_stray_official_path_both_land_on_the_headless_build():
    import core.settings as cs
    assert cs.DEFAULTS["argyll_bin_path"] == str(AE.suite_bin())
    # a test or settings double that still names the official folder
    proc = subprocess.Popen([str(AE.official_bin() / "targen")],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    proc.wait(timeout=60)
    assert str(proc.args[0]).startswith(str(AE.suite_bin())), proc.args
    with AE.official_calls():
        assert AE._mapped(str(AE.official_bin() / "targen")) == str(
            AE.official_bin() / "targen")
