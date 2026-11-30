"""The i1iO table tests' own guards apply to every test of tests/i1io_table, however the files are
named on the command line (item 80d's review, 2026-11-29).

pytest 9 attached tests/i1io_table/conftest.py's autouse fixtures to the Package node of the
directory's FIRST command-line group only: ``pytest tests/i1io_table/a.py tests/b.py
tests/i1io_table/c.py`` ran c.py without them, so the hands-off hold stayed at 0.6 s and the
window walks failed ("The page is laid ..." still held). The guards now live in
``hands_off_fixtures.py`` and are imported by the root conftest."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GUARDS = ("_zz_i1io_1_hands_off_answers_pressable_at_once",
          "_zz_i1io_2_no_move_without_the_hands_off_confirmation")


def test_the_guards_are_on_for_this_test(request):
    assert all(g in request.fixturenames for g in GUARDS), request.fixturenames


def test_the_guards_stay_off_outside_the_directory(request):
    from tests.i1io_table import hands_off_fixtures as HF

    class _Node:
        nodeid = "tests/test_i18n.py::test_x"

    class _Req:
        node = _Node()
    assert HF._in_this_directory(_Req()) is False
    assert HF._in_this_directory(request) is True


def test_the_guards_are_set_up_after_every_other_root_fixture(request):
    """Review S-1: the two guards come LAST among the fixtures this test uses (so they are torn
    down first, and a refused move during any other fixture's cleanup is still checked), the
    hold before the breach check."""
    names = list(request.fixturenames)
    i1, i2 = (names.index(g) for g in GUARDS)
    assert i1 < i2
    others = [n for n in names if n.startswith("_") and n not in GUARDS]
    assert others, names
    assert all(names.index(n) < i1 for n in others), names
    # every other autouse fixture the root conftest gives, by name, sorts before them
    import tests.conftest as root
    autouse = [n for n in dir(root)
               if getattr(getattr(getattr(root, n), "_fixture_function_marker", None),
                           "autouse", False)]
    assert all(n < GUARDS[0] for n in autouse if n not in GUARDS), autouse


def test_they_apply_when_the_directory_is_named_in_two_groups():
    """The reproduction: a file of this directory, a file of another, then this file again
    (only its first test selected). Red before the move, green after."""
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen"}
    env.pop("PYTEST_XDIST_WORKER", None)
    env.pop("PYTEST_ADDOPTS", None)
    r = subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:randomly", "-p", "no:cacheprovider",
         "-n", "0", "-q",
         "tests/i1io_table/test_bed_sim.py", "tests/test_hex_support.py",
         "tests/i1io_table/test_the_hands_off_guards_are_on.py",
         "-k", "test_the_guards_are_on_for_this_test"],
        cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8",
        timeout=600)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-2000:]
    assert "1 passed" in r.stdout, r.stdout[-2000:]
