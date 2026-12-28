"""Verify against reference with a profile: only printable colours are counted.

colverify 3.5.0 with ``-L profile`` leaves out the colours the profile cannot
print, but with ``-s`` as well it asks the flag of another patch than the one
it counts, and its "Worst 10%" and "Best 90%" lines do that always (found
2026-12-27: an average of 8.63 where .95 is right). So ChromIQ does not pass
``-s`` with a profile, sorts the patch lines itself and works the two lines
out from them (``gamut_run_log``).

The real tool runs here on made-up files whose truth is known: the printable
colours are the profile's own, each off by its own small step in L*, and the
colours no printer can make are off by 30 (CIE76, so ΔE = the step).
"""
from __future__ import annotations

import os
import random
import re
import shutil
import subprocess
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication  # noqa: E402

from core.i18n import tr  # noqa: E402
from core.resource_path import argyll_binary  # noqa: E402
from tests.argyll_env import argyll_tool  # noqa: E402
from tests.test_4330_verify_against_reference_reaches_colverify import (  # noqa: E402
    _dialog,
    _log,
    _SyncRunner,
)
from workflow.colverify_runner import (  # noqa: E402
    ColverifyParams,
    ColverifyRunner,
    gamut_run_log,
    worst10_best90,
    write_reference_ti3,
)

COLVERIFY = argyll_tool("colverify") or shutil.which(argyll_binary("colverify"))
XICCLU = argyll_tool("xicclu") or shutil.which(argyll_binary("xicclu"))
needs_argyll = pytest.mark.skipif(
    not (COLVERIFY and XICCLU), reason="ArgyllCMS not available")

ICC = (Path(__file__).resolve().parent / "data" / "g_basti_et8550_run1_verify"
       / "ET8550_EpsPremSG_AdobeRGB_CM_Okt26.icc")
UNPRINTABLE = [(50, 110, -90), (60, -120, 90), (30, 90, -110), (80, 20, 125),
               (55, 110, 95), (40, -90, -90)]
#: The sentence that says the two lines are ChromIQ's.
NOTE = tr("ChromIQ worked out the lines “Worst 10%” and “Best 90%” itself, from "
          "the patches listed above. ArgyllCMS also counts the left-out colours "
          "there, so its own numbers would be wrong.")


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture(scope="module")
def made_up(tmp_path_factory):
    """(reference, measurement, {patch number: ΔE} of the printable ones).
    Relative colours, paper 100 0 0, so that colverify's own judgement of
    what is printable is beyond doubt."""
    rnd = random.Random(7)
    dev = [tuple(rnd.choice((.3, .4, .5, .6, .7, .8)) for _ in range(3))
           for _ in range(30)]
    out = subprocess.run(
        [XICCLU, "-ff", "-ir", "-pl", str(ICC)], capture_output=True, text=True,
        input="".join("%f %f %f\n" % d for d in dev), encoding="utf-8",
        timeout=240).stdout
    labs = [tuple(float(x) for x in ln.split("->")[-1].split("[")[0].split())
            for ln in out.splitlines() if "->" in ln]
    assert len(labs) == len(dev), out
    rows, steps, truth = [(100.0, 0.0, 0.0)], [.5], {"1": .5}
    for i, q in enumerate(labs):
        rows.append(q)
        steps.append(round(.1 * (i + 1), 1))
        truth[str(len(rows))] = steps[-1]
        if i % 5 == 1:
            rows.append(UNPRINTABLE[i // 5])
            steps.append(30.0)
    d = tmp_path_factory.mktemp("made up")
    ref = write_reference_ti3(d / "ref.ti3", rows)
    meas = write_reference_ti3(
        d / "m.ti3", [(q[0] - s, q[1], q[2]) for q, s in zip(rows, steps)])
    assert len(rows) == 37 and len(truth) == 31
    return ref, meas, truth


@pytest.fixture(scope="module")
def mended(made_up):
    """Whether this colverify counts the right patches itself. 3.5.0 does
    not; one that does needs no sentence, and the numbers stay the same."""
    ref, meas, _truth = made_up
    out = subprocess.run(
        [COLVERIFY, "-v", "2", "-L", str(ICC), ref.name, meas.name],
        cwd=ref.parent, capture_output=True, text=True,
        encoding="utf-8", timeout=240).stdout
    return "30.0000" not in out


def _run(ref, meas, runner=None, **kw):
    shown, codes = [], []
    cv = ColverifyRunner(runner or _SyncRunner())
    cv.run(ColverifyParams(ref_ti3=ref, measured_ti3=meas, de_formula="", **kw),
           shown.append, codes.append)
    assert codes == [0], shown
    return cv, shown


@needs_argyll
@pytest.mark.parametrize("vrml", [False, True])
@pytest.mark.parametrize("sort", [True, False])
def test_the_numbers_are_those_of_the_printable_patches(
        made_up, mended, sort, vrml):
    ref, meas, truth = made_up
    cv, shown = _run(ref, meas, gamut_profile=ICC, sort=sort, vrml=vrml)
    res = cv.parse_results()
    des = sorted(truth.values(), reverse=True)
    assert (res.in_gamut, res.total_patches) == (31, 37)
    assert {k: round(v, 2) for k, v in res.patch_errors} == truth
    assert res.avg_de == pytest.approx(sum(des) / 31, abs=1e-3)
    assert res.peak_de == pytest.approx(3.0, abs=1e-3)
    # 31 patches: 10 % are 3, 90 % are 28 (each rounded to whole patches)
    assert res.worst10_peak == pytest.approx(3.0, abs=1e-3)
    assert res.worst10_avg == pytest.approx(sum(des[:3]) / 3, abs=1e-3)
    assert res.best90_peak == pytest.approx(des[3], abs=1e-3)
    assert res.best90_avg == pytest.approx(sum(des[3:]) / 28, abs=1e-3)

    order = [k for k, _v in res.patch_errors]
    if sort:
        assert [v for _k, v in res.patch_errors] == sorted(
            (v for _k, v in res.patch_errors), reverse=True)
    else:
        assert order == sorted(order, key=int)
    # what is shown is what is kept, and it says whose numbers these are
    assert shown == res.raw_log.splitlines()
    best = next(i for i, ln in enumerate(shown) if "Best  90%" in ln)
    assert (shown[best + 1] == NOTE) is not mended
    assert "30.0000" not in res.raw_log


@needs_argyll
def test_without_a_profile_nothing_is_touched(made_up):
    """The same arguments, the lines as they come, and no sentence."""
    ref, meas, _truth = made_up
    runner = _SyncRunner()
    cv, shown = _run(ref, meas, runner)
    (_tool, args, cwd), = runner.calls
    assert args == ["-v", "2", "-s", "ref.ti3", "m.ti3"]
    raw = subprocess.run([COLVERIFY, *args], cwd=cwd, capture_output=True,
                         text=True,
        encoding="utf-8", timeout=240)
    want = (raw.stdout + raw.stderr).splitlines()
    assert shown == want
    assert cv.last_log == "\n".join(want) + "\n"
    assert cv.parse_results().raw_log == cv.last_log


def test_without_a_profile_the_lines_are_shown_as_they_arrive(tmp_path):
    shown, seen_at = [], []

    class _Slow:
        def run(self, _tool, _args, _cwd, on_line=None, on_finish=None):
            on_line("one")
            seen_at.append(list(shown))
            on_finish(0)

    ColverifyRunner(_Slow()).run(
        ColverifyParams(tmp_path / "r.ti3", tmp_path / "m.ti3"),
        shown.append, lambda _c: None)
    assert seen_at == [["one"]]


@needs_argyll
def test_the_window_and_its_report_show_the_right_numbers(
        made_up, mended, tmp_path, qapp, monkeypatch):
    ref, meas, truth = made_up
    own = tmp_path / "print" / "m.ti3"
    own.parent.mkdir()
    shutil.copyfile(meas, own)
    dlg = _dialog(_SyncRunner(), monkeypatch)
    try:
        dlg._measured = own
        dlg._use_profile(ICC)
        dlg._formula.setCurrentIndex(dlg._formula.findData(""))
        dlg._use_reference_file(ref)
        dlg._execute()
        text = _log(dlg)
        assert "avg = 1.516" in text, text
        assert (NOTE in text) is not mended and "30.0000" not in text, text
        assert "1.52" in dlg._banner.text() and "1.37" in dlg._banner.text()
        report, = (p for p in own.parent.rglob("*") if p.is_file()
                   and p.name.startswith("Verify_Reference"))
        saved = report.read_text(encoding="utf-8")
        assert (NOTE in saved) is not mended and "30.0000" not in saved
        ids = re.findall(r"^(\d+): .*<=>", saved, re.M)
        assert ids == sorted(truth, key=lambda k: -truth[k]), ids
    finally:
        dlg.close()
        dlg.done(0)


class _GivesUp:
    """colverify 3.5.0 when every colour is out of gamut, word for word."""
    is_running = False

    def run(self, _tool, _args, _cwd, on_line=None, on_finish=None):
        for ln in ("No of test patches = 6",
                   "File 0 Chose patch 4 as white, XYZ 0.762185 0.383961 1.6",
                   "File 1 Chose patch 4 as white, XYZ 0.774708 0.373538 1.7",
                   "No of test patches in gamut = 0/6",
                   "No test patches in gamut - givig up"):
            on_line(ln)
        on_finish(0)


def test_no_printable_colour_at_all_is_said_as_it_is(
        tmp_path, qapp, monkeypatch):
    """colverify gives up without a result (exit code 0). The window blamed
    the patch numbers, which are right."""
    own = tmp_path / "print" / "m.ti3"
    own.parent.mkdir()
    ref = write_reference_ti3(tmp_path / "ref.ti3", UNPRINTABLE)
    write_reference_ti3(own, UNPRINTABLE)
    dlg = _dialog(_GivesUp(), monkeypatch)
    try:
        dlg._measured = own
        dlg._use_profile(ICC)
        dlg._use_reference_file(ref)
        dlg._execute()
        for text in (dlg._banner.text(), _log(dlg)):
            assert tr(
                "There is nothing to compare: according to the chosen "
                "profile, this printer and paper cannot reproduce any of the "
                "reference colours. Please check that you chose the profile "
                "the chart was printed with, and that the reference belongs "
                "to this chart.") in text, text
            assert "SAMPLE_ID" not in text
        assert not [p for p in own.parent.rglob("*")
                    if p.name.startswith("Verify_Reference")]
    finally:
        dlg.close()
        dlg.done(0)


# --- the rewriting alone ---------------------------------------------------

def _raw(worst=(9.0, 9.0), best=(9.0, 9.0), n=12, counted=None):
    """A colverify log of *n* counted patches with ΔE .1, .2, … ."""
    return [
        "No of test patches = 20",
        f"No of test patches in gamut = {counted or n}/20",
        *(f"{i + 1} A{i + 1}: 50.000000 1.000000 -2.000000 <=> 50.000000 "
          f"1.000000 -2.000000  de {(i + 1) / 10:f}" for i in range(n)),
        "No of test patches in worst 10% are = 1",
        "No of test patches in best 90% are = 11",
        "Verify results:",
        "  Total errors (CIEDE2000):     peak = 1.200000, avg = 0.650000",
        "  Worst 10%% errors (CIEDE2000): peak = %f, avg = %f" % worst,
        "  Best  90%% errors (CIEDE2000): peak = %f, avg = %f" % best,
        "  avg err X  0.010000, Y  0.020000, Z  0.030000",
        "  avg err L* 0.100000, a* 0.200000, b* 0.300000",
    ]


def test_a_mended_colverify_is_left_alone():
    log = _raw(worst=(1.2, 1.2), best=(1.1, .6))
    assert gamut_run_log(list(log), sort=False) == log
    got = gamut_run_log(list(log), sort=True)
    assert sorted(got) == sorted(log) and NOTE not in got
    assert got[2].startswith("12 A12:") and got[13].startswith("1 A1:")


def test_ids_of_several_words_are_counted_too():
    log = [ln.replace(" A", " Skin A") if ": 50.0" in ln else ln
           for ln in _raw()]
    got = gamut_run_log(list(log), sort=True)
    assert NOTE in got and got[2].startswith("12 Skin A12:")


def test_only_the_two_lines_change():
    log = _raw()
    got = gamut_run_log(list(log), sort=False)
    at = got.index(NOTE)
    assert got[at - 2:at] == [
        "  Worst 10% errors (CIEDE2000): peak = 1.200000, avg = 1.200000",
        "  Best  90% errors (CIEDE2000): peak = 1.100000, avg = 0.600000"]
    assert got[:at - 2] == log[:at - 2] and got[at + 1:] == log[at:]


def test_a_line_cut_anywhere_by_a_pipe_read_changes_nothing():
    """ArgyllRunner hands on what one read held, so any line may come in two
    pieces. Every cut of every line gives the same result as no cut."""
    log = _raw()
    want = gamut_run_log(list(log), sort=True)
    for i, ln in enumerate(log):
        if ln.endswith(("results:", "patches = 20")) or i > len(log) - 3:
            continue            # nothing is read from these
        for k in range(1, len(ln)):
            got = gamut_run_log([*log[:i], ln[:k], ln[k:], *log[i + 1:]], True)
            assert got == want, (ln[:k], ln[k:])


def test_a_missing_patch_line_gives_no_number_rather_than_a_wrong_one():
    got = gamut_run_log(_raw(counted=13), sort=True)
    assert not [ln for ln in got if "10% errors" in ln or "90% errors" in ln]
    assert NOTE not in got
    res = ColverifyRunner(None).parse_results("\n".join(got))
    assert res.best90_avg is None and res.avg_de == pytest.approx(.65)


@pytest.mark.parametrize("n, n10, n90", [
    (1, 0, 1), (4, 0, 4), (5, 1, 5), (10, 1, 9), (14, 1, 13), (15, 2, 14),
    (31, 3, 28)])
def test_the_shares_are_rounded_as_colverify_rounds_them(n, n10, n90):
    des = [float(i) for i in range(1, n + 1)]
    worst, best = des[n - n10:], des[:n90]
    assert worst10_best90(des) == pytest.approx((
        max(worst, default=0), sum(worst) / (n10 or 1),
        max(best), sum(best) / n90))


def test_a_failed_run_is_shown_as_it_came(tmp_path):
    shown, codes = [], []

    class _Fails:
        def run(self, _tool, args, _cwd, on_line=None, on_finish=None):
            assert "-s" not in args and args[:2] == ["-v", "2"]
            on_line("colverify: Error - Can't open file 'p.icc'")
            on_finish(1)

    cv = ColverifyRunner(_Fails())
    cv.run(ColverifyParams(tmp_path / "r.ti3", tmp_path / "m.ti3",
                           gamut_profile=tmp_path / "p.icc"),
           shown.append, codes.append)
    assert codes == [1]
    assert shown == ["colverify: Error - Can't open file 'p.icc'"]
