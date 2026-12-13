"""No test names the official Argyll bin folder by its literal path.

On macOS the suite runs a headless build of the installed Argyll
(tests/argyll_env.py): every launch of the stock build leaks one WindowServer
Mach port for good, and near ~306k ports the whole GUI session ends (1, 5 and
12 Dec 2026). A test that hard-codes ``/Applications/Argyll/bin`` launches the
stock build behind that switch's back. Use ``tests.argyll_env.suite_bin()``
(or ``argyll_tool()`` / ``argyll_bin_dir()``); a test that must run the
official build on purpose is marked ``argyll_official`` and uses
``official_bin()`` inside ``official_calls()``.

The files below keep the literal as DATA, never to launch anything; their
count is pinned, so a new occurrence in them fails too.
"""
from __future__ import annotations

from pathlib import Path

TESTS = Path(__file__).resolve().parent
LITERAL = "/Applications/Argyll" + "/bin"

#: file -> (occurrences, why the literal is data there)
ALLOWED = {
    "argyll_env.py": (4, "the one place that knows the default"),
    "test_platform_paths.py": (2, "asserts the app's own macOS default and candidate order"),
    "test_argyll_not_found_dialog.py": (2, "docstrings about ~/Applications/Argyll/bin"),
    "test_argyll_command_boxes.py": (2, "the command text shown to the user"),
    "test_flk1_printtarg_lays_out_the_same_every_time.py": (2, "is_printtarg() on a path string"),
    "test_4327_the_edge_note_reads_a_chart_once.py": (1, "a cache key, nothing runs"),
    "test_printtarg_argument_vocabulary.py": (1, "printtarg must NOT be spawned there"),
    "test_the_generator_never_builds_the_same_set_twice.py": (2, "a settings key compared, nothing runs"),
    "test_the_conversion_never_ruins_a_correct_measurement.py": (1, "a docstring"),
    "test_a_build_that_cannot_start_archives_nothing.py": (1, "a docstring"),
    "test_colprof_algorithms_fit_the_device_class.py": (1, "an Argyll error line as data"),
    "test_every_import_door_can_draw_the_pages.py": (1, "the app's own fallback for a blank setting"),
}


def _counts() -> dict[str, int]:
    found = {}
    for f in TESTS.rglob("*.py"):
        if f == Path(__file__).resolve() or "data" in f.relative_to(TESTS).parts:
            continue
        n = f.read_text(encoding="utf-8", errors="replace").count(LITERAL)
        if n:
            found[str(f.relative_to(TESTS))] = n
    return found


def test_no_test_hardcodes_the_official_argyll_bin():
    found = _counts()
    new = {f: n for f, n in found.items()
           if f not in ALLOWED or n > ALLOWED[f][0]}
    assert not new, (
        f"{LITERAL} hard-coded in {new}: use tests.argyll_env.suite_bin() so the "
        "suite runs the headless Argyll on macOS (a stock launch leaks a "
        "WindowServer port for good)")


def test_the_allowed_list_is_not_stale():
    found = _counts()
    stale = {f: (found.get(f, 0), n) for f, (n, _) in ALLOWED.items()
             if found.get(f, 0) < n}
    assert not stale, f"lower the counts in ALLOWED (found, allowed): {stale}"


def test_the_build_links_the_same_official_only_tools_the_suite_expects():
    """The build script and tests/argyll_env.py name the window and instrument
    tools that stay official; the two lists must not drift apart."""
    import re
    from tests.argyll_env import OFFICIAL_ONLY
    sh = (TESTS.parent / "scripts" / "build_headless_argyll.sh").read_text(
        encoding="utf-8")
    m = re.search(r"^for t in ([a-z0-9 ]+); do", sh, re.M)
    assert m and set(m.group(1).split()) == set(OFFICIAL_ONLY)
