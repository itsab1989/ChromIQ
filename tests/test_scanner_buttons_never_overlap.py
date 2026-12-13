"""The scanner/camera window's bottom buttons keep their gap in every language.

Basti's #223 how-to picture (4.3.102, French): the green build button,
"CRÉER UN PROFIL AVEC SCANNER OU APPAREIL PHOTO", ran under "FERMER". The pane
is fixed-width and was sized from the buttons that were VISIBLE when the window
opened; "Reveal profile" and "Install profile" are hidden until a build, and
once they appeared their column asked for more than was left beside the build
button. The grid then squeezed the build button below its own minimum, and Qt
lets a squeezed widget overlap its neighbour. French, Polish, Russian and
Ukrainian did it; the label now goes onto two lines there
(`ScannerProfileDialog._fit_the_build_button`, the app's `rewrap_button_label`).

Measured in a process per language (`tests/scanner_button_probe.py`), with all
six buttons shown, Install and Reveal on their longer labels, in scanner and
printer mode, at the size the window opens and at its minimum size. A wrapped
label also gets the height its lines need, capital accents included: at the
minimum size "CRÉER" first lost its accent in a 42 px button.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from tests.helpers.languages import shipped_languages

ROOT = Path(__file__).resolve().parents[1]
PROBE = ROOT / "tests" / "scanner_button_probe.py"
#: Generous: about two seconds idle, and the gate saturates every core.
PROBE_TIMEOUT = 300


@pytest.mark.parametrize("lang", shipped_languages())
def test_the_bottom_buttons_never_overlap(tmp_path, lang):
    try:
        done = subprocess.run(
            [sys.executable, str(PROBE), lang, str(tmp_path)],
            cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
            timeout=PROBE_TIMEOUT,
            env={**os.environ, "QT_QPA_PLATFORM": "offscreen",
                 "PYTHONIOENCODING": "utf-8"})
    except subprocess.TimeoutExpired:
        pytest.fail(f"the button probe for {lang!r} did not finish within "
                    f"{PROBE_TIMEOUT}s: that is a hang, not a failed check")
    assert done.returncode == 0, done.stderr[-2500:]
    res = json.loads(done.stdout.strip().splitlines()[-1])
    assert res["language_applied"] == lang
    assert not res["bad"], f"{lang}: " + "; ".join(res["bad"][:6])


@pytest.mark.parametrize("lang", shipped_languages())
def test_the_install_dcp_button_never_overlaps(tmp_path, lang):
    """4.3.105: with the DCP Beta on, "Install DCP (Lightroom / Camera Raw)"
    is a fourth row under Reveal and "Install ICC Profile Anyway", across
    both columns; the frame Beta's fall-off row is in the window too. Same
    checks, every language, both sizes, scanner and printer mode."""
    try:
        done = subprocess.run(
            [sys.executable, str(PROBE), lang, str(tmp_path), "betas"],
            cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
            timeout=PROBE_TIMEOUT,
            env={**os.environ, "QT_QPA_PLATFORM": "offscreen",
                 "PYTHONIOENCODING": "utf-8"})
    except subprocess.TimeoutExpired:
        pytest.fail(f"the button probe for {lang!r} did not finish within "
                    f"{PROBE_TIMEOUT}s: that is a hang, not a failed check")
    assert done.returncode == 0, done.stderr[-2500:]
    res = json.loads(done.stdout.strip().splitlines()[-1])
    assert res["language_applied"] == lang
    assert not res["bad"], f"{lang}: " + "; ".join(res["bad"][:6])


def test_english_keeps_its_one_line_label(tmp_path):
    """The wrap is only for a language that needs it."""
    done = subprocess.run(
        [sys.executable, str(PROBE), "en", str(tmp_path)],
        cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
        timeout=PROBE_TIMEOUT,
        env={**os.environ, "QT_QPA_PLATFORM": "offscreen",
             "PYTHONIOENCODING": "utf-8"})
    assert done.returncode == 0, done.stderr[-2500:]
    res = json.loads(done.stdout.strip().splitlines()[-1])
    assert res["labels"] == {"scanner": "Build profile with scanner or camera",
                             "printer": "Build printer profile"}
