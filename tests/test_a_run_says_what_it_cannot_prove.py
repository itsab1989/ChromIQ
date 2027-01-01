"""A run must state up front what it is not able to prove.

The gate header named the platform, PyQt, the rootdir, the plugins and the
worker count. It never named the two things that decide how much of the suite
actually ran, and both had already produced a wrong claim in writing:

* Seven files carry a module-level `skipif` on a GITIGNORED build artefact
  (`chromiq-chartread`), and an eighth skips part of itself on the same thing.
  Absent, those seven skip WHOLESALE. Measured 2026-09-03 in a
  worktree of the very commit a release was being judged on: 9,867 passed /
  227 skipped, where the machine that had built the helper reported 9,952 /
  142. Same tree, 85 fewer tests, and the only difference in the log was the
  total. A written claim that "the helper was present so nothing was silently
  skipped" was therefore an inference from a remembered number, and there was
  no artefact that could have falsified it.

* At least fourteen files skip on BUILD SHAPE ("no engine panel in this
  build"). Those turn a REMOVAL into a pass.

So: the header states the capability facts before the first test, the census at
the end groups every skip the run actually took, and a release gate refuses to
start without the helper rather than dropping 85 tests quietly.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

import tests.conftest as ct

REPO = Path(__file__).resolve().parents[1]


class _Cfg:
    def __init__(self, **opts):
        self._o = opts

    def getoption(self, name):
        return self._o.get(name.lstrip("-").replace("-", "_"), False)


# ---------------------------------------------------------------------------
# The header
# ---------------------------------------------------------------------------

def test_the_header_names_the_helper_either_way():
    lines = "\n".join(ct.pytest_report_header(_Cfg(runslow=True)))
    assert "chart-reading engine:" in lines
    assert ("helper PRESENT" in lines) or ("helper ABSENT" in lines)


def test_the_header_says_which_tier_this_is():
    gate = "\n".join(ct.pytest_report_header(_Cfg(runslow=True)))
    daily = "\n".join(ct.pytest_report_header(_Cfg(runslow=False)))
    assert "THE RELEASE GATE" in gate
    assert "NOT a gate" in daily, (
        "an everyday run must say it is not a gate; reading one as a gate is "
        "how a release decision gets made on the wrong evidence")


def test_the_header_says_where_the_output_root_points():
    """The other thing a reader cannot check afterwards: whether this run could
    reach the owner's real projects folder."""
    lines = "\n".join(ct.pytest_report_header(_Cfg(runslow=True)))
    assert "output root:" in lines
    assert "NOT SANDBOXED" not in lines, (
        "this run's output root is the real ~/ChromIQ")


def test_the_header_promises_the_census():
    lines = "\n".join(ct.pytest_report_header(_Cfg(runslow=True)))
    assert "census" in lines


# ---------------------------------------------------------------------------
# The census
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("reason,bucket", [
    ("the engine layout panel is not available in this build", "BUILD SHAPE"),
    ("no engine panel in this build", "BUILD SHAPE"),
    ("this build has no row-indicator checkbox", "BUILD SHAPE"),
    ("the sentence is not shown in this state", "BUILD SHAPE"),
    ("this one does not open the dialog itself", "BUILD SHAPE"),
    ("chromiq-chartread helper not built", "the helper is not built"),
    ("Argyll targen not available", "ArgyllCMS is not installed here"),
    ("offscreen platform doesn't report app-level focus here",
     "the platform cannot show it"),
    # Names Windows for a good reason and must not land in the platform
    # bucket because of it.
    ("wdi_simple.exe is a Windows binary and cannot be run here",
     "wdi-simple is not here"),
    ("wdi_simple.exe is not on this host (looked in …)",
     "wdi-simple is not here"),
    # …while the Argyll half of the same test file still reads as Argyll,
    # even though its reason mentions wdi-simple.
    ("ArgyllCMS is not installed on this host, so its usb/ArgyllCMS.inf "
     "cannot be read; wdi-simple's own numbering still applies",
     "ArgyllCMS is not installed here"),
    ("slow end-to-end build — use --runslow", "the slow tier was not asked for"),
])
def test_a_reason_lands_in_the_bucket_that_describes_it(reason, bucket):
    assert ct._skip_bucket(reason).startswith(bucket)


def test_an_unknown_reason_is_reported_rather_than_absorbed():
    """The property that stops the table rotting: a reason nobody has
    classified must be visible, not folded into whichever bucket is nearest."""
    assert ct._skip_bucket("mumble mumble something new").startswith(
        "UNCATEGORISED")


def test_the_census_prints_the_shape_bucket_loudly():
    class _W:
        def __init__(self):
            self.lines = []
            self.stats = {"skipped": [
                _Rep("no engine panel in this build"),
                _Rep("no engine panel in this build"),
                _Rep("Argyll targen not available"),
            ]}

        def write_sep(self, _c, title, **kw):
            self.lines.append(title)

        def write_line(self, text, **kw):
            self.lines.append(text)

    class _Rep:
        def __init__(self, reason):
            self.longrepr = ("some_test.py", 12, f"Skipped: {reason}")

    w = _W()
    ct._skip_census(w, _Cfg())
    out = "\n".join(w.lines)
    assert "WHAT THIS RUN DID NOT TEST - 3 skips" in out
    assert "BUILD SHAPE" in out
    assert "2 x no engine panel in this build" in out
    assert "ArgyllCMS is not installed here" in out


# ---------------------------------------------------------------------------
# The helper, and where it is looked for
# ---------------------------------------------------------------------------

def test_the_suite_looks_for_the_helper_where_the_app_does():
    """It used to look in ONE place - the CMake build tree, which is
    gitignored - while the app has always had a second: `native/chromiq-
    chartread`, the binary that is committed and that ships. A worktree, a
    fresh clone and any CI runner have the second and not the first."""
    sys.path.insert(0, str(REPO / "tests" / "helpers"))
    import replay_tools
    from workflow.chartread_engine import helper_path
    assert replay_tools.HELPER == Path(helper_path())


def test_the_committed_helper_is_in_the_tree():
    """If this ever fails, a fresh clone silently loses the engine tests
    again."""
    shipped = REPO / "native" / "chromiq-chartread"
    assert shipped.is_file(), (
        "the shipped chart-reading helper is not in the tree, so a checkout "
        "with no build directory can prove nothing about the engine")


def test_eight_files_skip_wholesale_without_it():
    """Pins the count the header quotes, so the header cannot go stale in
    silence. Wholesale means a module-level `pytestmark` - the whole file
    disappears - which is the case a reader cannot notice from a total."""
    whole, partial = [], []
    for p in sorted((REPO / "tests").glob("test_*.py")):
        text = p.read_text(encoding="utf-8", errors="replace")
        if p.name == Path(__file__).name:
            continue
        if not re.search(r"\bHELPER\b(?!_)", text) \
                or "replay_tools" not in text:
            continue
        head = text.split("def test_", 1)[0]
        (whole if re.search(r"^pytestmark\s*=", head, re.M) and "HELPER" in head
         else partial).append(p.name)
    # 10 and 9 since the strip-pattern merge (2026-10-03): the calibrate-
    # during-a-measurement tests and the Bluetooth-port guard on one side, the
    # legacy-label replay tests and the 22 pattern variants on the other.
    # 11 in part since #211 (2026-10-15): the real engine keeping every row
    # of a refinement, and collapsing a measurement whose names repeat.
    # 12 in part once both met (b8 merge, 2026-10-15): #210's safety net
    # read on a real print.
    # 13 in part after the beta 8 review (2026-10-16): the engine's answer
    # to a jump it cannot make, which guided refinement patch by patch
    # relies on.
    # 14 in part with M3 (2026-10-21): the real engine refusing a save keeps
    # the temporary file and says so.
    # 15 in part with B1 (2026-10-21): the instrument's button as Retry,
    # driven through the real engine's replay instrument.
    # 16 in part with 4.3.8 beta 4 (2026-10-21): "I read strip B" giving the
    # strip its earlier reading back, on the real engine's replay instrument.
    # 17 in part with 4.3.10 (forum post 149786): a perfect read of jctay's
    # chart rebuilt, through the real engine.
    # 18 in part with the pause between pages (4.3.10, forum post 149802):
    # the engine's hold after a strip, on its replay instrument.
    # 19 in part with the hold behind "All Strips Read" (4.3.10, Basti's
    # ColorMunki hand test): {"cmd":"hold"} on the replay instrument.
    # 21 in part with the instrument button shortcuts (4.3.14, Basti
    # 2026-10-25): the engine's press groups and the app's mapping, on the
    # replay instrument.
    # 22 in part with the i1Pro 2 lights (Beta, 2026-11-13): the helper's
    # --caps, its replay instrument with and without --i1pro2-lights.
    # 23 in part with the ruler check (Beta, 2026-11-14): the replay
    # instrument as an i1Pro 2 / i1Pro 3 with and without --ruler.
    # 24 in part with Refine / resume at another spectral resolution (4.3.37):
    # the real helper stops when it writes a resumed file of another type.
    # 25 in part with R1 (4.3.39): a strip filed under its own row takes that
    # row's direction, on the replay instrument. 26 with R2: the engine turns
    # a strip round on {"cmd":"turn"}. 27 with R3: patch-by-patch resume
    # starts at the strip a strip measurement left unread. 28 with R4: the
    # helper's filter event, and a real engine .ti3 read with the keyword.
    # 29 with the M0/M1/M2 Beta (2026-11-15): the replay instrument as an
    # i1Pro 3 writing the measurement's M1/M2 pair. 30 with the margin
    # tolerance (Beta, 2026-11-16): the replay instrument as an i1Pro 2 whose
    # refused swipe hands over its segments.
    # 36 in part with the hand dual scan's gaps (4.3.49): the simulated helper
    # around the real one (tests/test_i1pro2_dual_gaps_4349.py).
    # 37 in part with the kept conditions (4.3.49): the real helper keeping the record of
    # M1 / M2 after an end, its partial files and Continue (test_conditions_kept_4349.py)
    # 38 with the final fix round's test (4.3.49 review: a hand-edited partial pair on the real helper)
    # 39 with the strip shift test (4.3.50): a strip read one patch out, kept by the real
    # helper and asked about (tests/test_strip_shift_in_the_helper.py)
    # 40 with the app log's conditions end line (4.3.50, A7: a real dual scan's files counted,
    # tests/test_the_app_log_says_where_the_conditions_went.py)
    # 42 with item 17 (4.3.58, helper 23a): a refused first pass of a dual strip asks for no
    # second pass (tests/test_dual_refused_pass_one_asks_no_second.py)
    # 43 with item 43 steps 2-3 (helper 24a): the spot session's replay tests
    # (test_item43_steps23.py; its manager and window tests run without the helper);
    # 44 with 4.3.72 (helper 29a): the dual Stop-in-the-wait app test's simulation
    # (test_dual_stop_in_the_wait_app.py)
    # 12 wholesale with 4.3.117 (issue 226, 2026-12-19): the tester's factory tables
    # through the shipped helper's replay instrument
    # 45 in part with 4.3.118 (issue 226 review, 2026-12-20): kept strips and their
    # M1 / M2 written once across a guided restart (test_4418_226_restart_review.py)
    # 47 in part with 4.3.129 (2026-12-25): the wrong strip switch and the expected
    # colours under one light (test_4429_wrong_strip_check.py, test_4429_expected_under_one_light.py)
    # 48 in part with 4.3.130 (2026-12-25): the opt-in red's failure in the simulated
    # dual scan against the real helper (test_4430_red_at_once.py)
    # 49 in part with 4.3.131 (2026-12-26): the i1Pro 3 Plus's longest strips read to
    # the end (test_the_i1pro3plus_strips_use_the_long_ruler.py)
    # 50 in part with 4.3.134 (2026-12-28): "All Strips Read" on every route, with both
    # readers (test_4434_all_read_never_over_a_question.py)
    # 51 in part with 4.3.134 (2026-12-28): a dual scan whose second pass lies beside the
    # first (the ruler record and its message, on the real helper)
    # 52 in part since 2026-12-28: a dual strip whose passes cannot be lined up
    # 53 in part since 2026-12-29: a dual strip completed patch by patch
    # 54 in part since 2026-12-30 (4.3.138): an average keeps where its
    # condition came from.
    # 55 in part since 4.3.140: the sound of a dual strip's good first pass
    # 57 in part since 2026-12-31: a dual strip's first pass compared at once
    # 56 in part since 4.3.140: the space bar reads the waiting patch
    assert len(whole) == 12 and len(partial) == 57, (
        "the number of files gated on the chart-reading helper has changed "
        f"({len(whole)} wholesale, {len(partial)} in part) -> update the "
        f"header in tests/conftest.py. wholesale={whole} partial={partial}")


def test_a_gate_without_the_helper_refuses_to_start(tmp_path, monkeypatch):
    """The judgement, made explicit: a plain run stays green (a fresh clone is
    the normal case for a build artefact), a RELEASE GATE does not."""
    monkeypatch.setattr(ct, "_helper_path", lambda: None)
    with pytest.raises(pytest.UsageError) as exc:
        ct._enforce_the_helper(_Cfg(runslow=True))
    assert "release gate" in str(exc.value)
    assert "cmake" in str(exc.value)

    # an everyday run is untouched…
    ct._enforce_the_helper(_Cfg(runslow=False))
    # …and the gate can still be run knowingly.
    ct._enforce_the_helper(_Cfg(runslow=True, allow_missing_helper=True))


def test_a_gate_with_the_helper_starts():
    ct._enforce_the_helper(_Cfg(runslow=True))


def test_a_real_gate_run_without_the_helper_stops(tmp_path):
    """The one above proves the FUNCTION refuses. This proves the RUN calls it.

    Written because deleting the call from `pytest_configure` left the other
    test green: a check nothing invokes is not a check. `$CHROMIQ_CHARTREAD` is
    the app's own override and pointing it at a missing file is the cheapest
    way to make a real run believe the helper is gone.
    """
    out = subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:randomly", "-n", "0",
         "--runslow", "--collect-only", "-q",
         f"tests/{Path(__file__).name}"],
        cwd=str(REPO), timeout=300, capture_output=True, text=True,
        encoding="utf-8",
        env={**__import__("os").environ,
             "CHROMIQ_CHARTREAD": str(tmp_path / "no-such-helper")})
    text = out.stdout + out.stderr
    assert out.returncode != 0, text[-2000:]
    assert "release gate" in text, text[-2000:]
    assert "--allow-missing-helper" in text

    # …and the escape hatch really is one.
    ok = subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:randomly", "-n", "0",
         "--runslow", "--allow-missing-helper", "--collect-only", "-q",
         f"tests/{Path(__file__).name}"],
        cwd=str(REPO), timeout=300, capture_output=True, text=True,
        encoding="utf-8",
        env={**__import__("os").environ,
             "CHROMIQ_CHARTREAD": str(tmp_path / "no-such-helper")})
    assert ok.returncode == 0, (ok.stdout + ok.stderr)[-2000:]
    assert "helper ABSENT" in ok.stdout, (
        "the run continued without saying, in the header, that it cannot "
        "prove anything about the chart-reading engine")


# ---------------------------------------------------------------------------
# End to end: what a reader actually sees
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("quiet", [True, False])
@pytest.mark.parametrize("workers", ["0", "2"])
def test_the_header_really_reaches_the_top_of_a_run(tmp_path, quiet, workers):
    """Not the hook in isolation - a real pytest run, and the header in its
    output above the first test.

    Both verbosities AND both scheduler shapes, because both can lose it and
    the gate uses both at once:

    * `-q` DISCARDS `pytest_report_header` - pytest calls the hook and prints
      nothing. (The 41 gate logs on the Desktop were run at normal verbosity
      and would have shown it; `-q` is still how this suite is usually driven.)
    * under xdist the CONTROLLER does not run `pytest_collection_finish`, which
      is where the `-q` fallback lived first. It printed perfectly at `-n0` and
      printed nothing at all in the `-n auto` gate: absent exactly where it was
      needed, correct everywhere else.
    """
    # One fast node inside tests/, so the repo's own conftest is loaded - a
    # file written into tmp_path has a different rootdir and never sees it.
    node = (f"tests/{Path(__file__).name}"
            "::test_a_gate_with_the_helper_starts")
    out = subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:randomly", "-n", workers,
         node] + (["-q"] if quiet else []),
        cwd=str(REPO), timeout=300, capture_output=True, text=True, encoding="utf-8")
    text = out.stdout + out.stderr
    assert "what this run can and cannot prove:" in text, text[-3000:]
    assert "chart-reading engine:" in text
    assert text.index("what this run can and cannot prove:") < text.index(
        "1 passed"), "the header is not at the top of the run"
