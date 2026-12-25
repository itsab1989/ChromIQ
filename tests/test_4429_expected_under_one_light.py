"""4.3.129, section 27 C of docs/design/i1pro2_dual_scan.md: the reading engine compares a reading
with targen's D65 estimate converted to D50, never converts colours that are D50 already, and asks
about an unexpected colour only when the strip as a whole is far off.

Driven on the real helper with a made-up chart; the limits' numbers come from real prints and stand
in chromiq_chartread.c.
"""
from __future__ import annotations

import re
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent / "helpers"))
import strip_nine_fixture as nine  # noqa: E402
from replay_tools import HELPER, ReplaySession  # noqa: E402

from tests.test_4429_wrong_strip_check import _app_args, _first  # noqa: E402
from tests.test_r1_a_strip_is_filed_with_its_own_rows_direction import _quit, _swipe  # noqa: E402
from workflow.measurement_report import _bradford_d65_to_d50, chart_design_is_d65  # noqa: E402

needs_helper = pytest.mark.skipif(not HELPER.exists(), reason="chromiq-chartread helper not built")
SRC = Path(__file__).resolve().parents[1] / "native" / "chartread_helper" / "chromiq_chartread.c"
P = ((41.2391, 35.7584, 18.0481), (21.2639, 71.5169, 7.2192), (1.9331, 11.9195, 95.0532))


def _d65(rgb):
    """targen's kind of estimate: sRGB, white 95.05 100 108.9, a little flare"""
    lin = [((c / 100 + 0.055) / 1.055) ** 2.4 if c > 4.045 else c / 1292 for c in rgb]
    return tuple(1.0 + 0.99 * sum(m * v for m, v in zip(row, lin)) for row in P)


def _session(tmp_path, change=None, extra="", d65=True):
    """The strip-nine patches with D65 expected colours; every reading is the perfect print of
    them (D50), put through *change(strip, patch, lab)*."""
    rgbs = nine.patch_rgbs()
    base = tmp_path / "c"
    ti2 = nine.write_chart(base)
    out, rows, n = [], [f"PATCHES {nine.PER}"], 0
    for ln in ti2.read_text(encoding="latin-1").splitlines():
        t = ln.split()
        if len(t) == 8 and t[1].startswith('"') and t[0].isdigit():
            x = _d65(rgbs[n])
            strip, k = n // nine.PER + 1, n % nine.PER
            read = nine.xyz_to_lab(_bradford_d65_to_d50(*x))
            if k == 0:
                rows.append(f"STRIP {strip}")
            read = nine.lab_to_xyz(change(strip, k, read) if change else read)
            rows.append(" ".join(f"{max(v, 0.001):.5f}" for v in read))
            if not d65:
                x = _bradford_d65_to_d50(*x)
            ln = " ".join(t[:5] + [f"{v:.5f}" for v in x]) + " "
            n += 1
        out.append(ln)
    ti2.write_text("\n".join(out).replace("CHART_ID", 'RANDOM_START "7"\n' + extra + "CHART_ID", 1)
                   + "\n", encoding="latin-1")
    replay = tmp_path / "r.txt"
    replay.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return base, replay


def _strip(tmp_path, args, strip, **kw):
    base, replay = _session(tmp_path, **kw)
    with ReplaySession(base, replay, extra_args=args) as s:
        s.wait_event("strip_ready")
        ev = _first(s, _swipe(s, strip))
        s.proc.kill()
    return ev


@needs_helper
def test_a_perfect_print_fits_only_when_compared_under_one_light(tmp_path):
    for n in "ab":
        (tmp_path / n).mkdir()
    far = _strip(tmp_path / "a", ["-S"], "2")
    near = _strip(tmp_path / "b", ["-S", "--expected-d65"], "2")
    assert far["expected_corr"] > 5 and far["worst_de"] > 10
    assert near["expected_corr"] < 0.1 and near["worst_de"] < 0.1
    # what the event carries is the chart's own numbers, with and without
    assert [p["exyz"] for p in far["patches"]] == [p["exyz"] for p in near["patches"]]
    assert [p["de"] for p in far["patches"]] == [p["de"] for p in near["patches"]]


@needs_helper
def test_colours_that_are_d50_already_fit_without_the_option(tmp_path):
    ev = _strip(tmp_path, ["-S"], "2", d65=False)
    assert ev["expected_corr"] < 0.1


@needs_helper
@pytest.mark.parametrize("inst", ["", "i1pro2", "i1pro3", "colormunki"])
@pytest.mark.parametrize("backwards", [False, True])
def test_every_wrong_strip_is_still_caught_with_each_instrument(tmp_path, monkeypatch, inst,
                                                                backwards):
    if inst:
        monkeypatch.setenv("CHROMIQ_REPLAY_INSTRUMENT", inst)
    base, replay = _session(tmp_path)
    with ReplaySession(base, replay,
                       extra_args=["-S", "--wrong-strip", "on", "--expected-d65"]) as s:
        s.wait_event("strip_ready")
        for strip in range(1, nine.STRIPS + 1):
            other = strip % nine.STRIPS + 1
            ev = _first(s, _swipe(s, str(strip), **{"as": str(other), "reversed": backwards}))
            assert (ev.get("kind"), ev.get("read")) == ("wrong_strip", str(other)), strip
            i = s.event_index()
            s.send(cmd="retry")
            s.wait_event("strip_ready", after=i)
            assert _first(s, _swipe(s, str(strip), reversed=backwards))["event"] == "strip_read"
        _quit(s)


def _one_far(strip, k, lab):
    """one patch of strip 2 a long way off, the rest as they are"""
    if (strip, k) != (2, 4):
        return lab
    return lab[0] + 20, lab[1] + (110 if lab[1] < 0 else -110), lab[2]


def _all_far(strip, k, lab):
    """every patch of strip 2 a long way off, in a way no other strip fits"""
    return (100.0 - lab[0], 60.0 - lab[1], 70.0 - lab[2]) if strip == 2 else lab


ASK = ["--wrong-strip", "off", "--expected-d65"]          # -S not given: the colour question is on


@needs_helper
def test_one_far_patch_alone_is_no_question(tmp_path):
    ev = _strip(tmp_path, ASK, "2", change=_one_far)
    assert ev["event"] == "strip_read" and ev["worst_de"] >= 95 and ev["expected_corr"] < 50


@needs_helper
@pytest.mark.parametrize("check", ["on", "off"])
def test_a_strip_far_off_as_a_whole_is_still_asked_about(tmp_path, check):
    base, replay = _session(tmp_path, change=_all_far)
    with ReplaySession(base, replay, extra_args=["--wrong-strip", check, "--expected-d65"]) as s:
        s.wait_event("strip_ready")
        ev = _first(s, _swipe(s, "2"))
        if ev["event"] == "strip_warning" and ev["kind"] == "wrong_strip":
            i = s.event_index()
            s.send(cmd="accept")
            ev = _first(s, i)
        s.proc.kill()
    assert (ev["event"], ev.get("kind")) == ("strip_warning", "unexpected_response")
    assert ev["worst_de"] >= 95


@needs_helper
def test_a_wrong_strip_brings_the_colour_question_when_its_own_check_is_off(tmp_path):
    """The strip asked for is judged, not the one that happens to fit best: with the wrong strip
    check off a wrong strip far from the right one is still an unexpected colour."""
    base, replay = _session(tmp_path)
    with ReplaySession(base, replay, extra_args=ASK) as s:
        s.wait_event("strip_ready")
        ev = _first(s, _swipe(s, "2", **{"as": "9"}))
        s.proc.kill()
    assert ev.get("kind") == "unexpected_response"


@needs_helper
def test_minus_s_still_turns_it_off(tmp_path):
    assert _strip(tmp_path, ["-S", *ASK], "2", change=_all_far)["event"] == "strip_read"


@needs_helper
def test_accurate_values_keep_argylls_30_on_one_patch(tmp_path):
    ev = _strip(tmp_path, ASK, "2", change=_one_far,
                extra='KEYWORD "ACCURATE_EXPECTED_VALUES"\nACCURATE_EXPECTED_VALUES "true"\n')
    assert ev.get("kind") == "unexpected_response"


@needs_helper
@pytest.mark.parametrize("extra,asked", [((), True), (("--expected-d65",), False)])
def test_patch_by_patch_a_printed_blue_is_not_unexpected(tmp_path, monkeypatch, extra, asked):
    """A printer's blue against sRGB's: 106 from the estimate as it is, 89 under one light."""
    from tests import test_cr30_external_values as ext
    monkeypatch.setattr(ext, "_rgb_for", lambda i, _f=ext._rgb_for: (0.0, 0.0, 100.0)
                        if i == 1 else _f(i))
    r = ext.Reader(tmp_path, extra=extra)
    try:
        end = time.time() + 8
        while not r.events("spot_ready") and time.time() < end:
            time.sleep(0.05)
        first = r.events("spot_ready")[-1]
        r.send({"cmd": "value", "xyz": "6.969 6.236 19.808"})
        end = time.time() + 8
        while len(r.events("spot_ready")) < 2 and time.time() < end:
            time.sleep(0.05)
        said = any("unexpected response" in ln for ln in r.raw)
        assert said is asked
        assert (r.events("spot_ready")[-1]["id"] == first["id"]) is asked
    finally:
        r.kill()


def test_the_matrix_is_the_apps():
    s = SRC.read_text(encoding="utf-8")
    m = re.search(r"br\[3\]\[3\] = \{(.*?)\n\t\};", s, re.S)
    v = [float(x) for x in re.findall(r"-?\d+\.\d+", m.group(1))]
    unit = [_bradford_d65_to_d50(*(1.0 if i == j else 0.0 for i in range(3))) for j in range(3)]
    assert v == [unit[j][i] for i in range(3) for j in range(3)]


# ---- which charts the app names as D65 -------------------------------------------------------

def _files(tmp_path, *, rep="iRGB", white="95.106486 100.000000 108.844025", ti1=True):
    head = f'COLOR_REP "{rep}"\n' + (f'APPROX_WHITE_POINT "{white}"\n' if white else "")
    (tmp_path / "chart.ti2").write_text("CTI2\n\n" + head + "BEGIN_DATA\nEND_DATA\n", encoding="utf-8")
    if ti1:
        (tmp_path / "chart.ti1").write_text("CTI1\n\n" + head + "BEGIN_DATA\nEND_DATA\n",
                                            encoding="utf-8")


CAPS = {"expected_d65", "wrong_strip_switch"}


@pytest.mark.parametrize("kw,given", [
    ({}, True), ({"ti1": False}, True),
    ({"white": "96.42 100.0 82.49"}, False),                 # made from a profile: D50 already
    ({"white": None}, False),                                # says nothing: left as it is
    ({"rep": "CMYK", "ti1": False}, False),                  # targen's ink estimate is under D50
    ({"rep": "CMYKOG", "ti1": False}, False),
])
def test_only_a_d65_estimate_is_named_as_one(qapp, tmp_path, monkeypatch, kw, given):
    _files(tmp_path, **kw)
    assert chart_design_is_d65(tmp_path / "chart.ti1") is given
    a = _app_args(qapp, tmp_path, monkeypatch, CAPS)
    assert ("--expected-d65" in a) is given


def test_a_helper_that_does_not_know_it_is_not_given_it(qapp, tmp_path, monkeypatch):
    _files(tmp_path)
    assert "--expected-d65" not in _app_args(qapp, tmp_path, monkeypatch, {"wrong_strip_switch"})


def test_the_bundled_helper_knows_it():
    from workflow.chartread_engine import helper_caps
    if not HELPER.exists():
        pytest.skip("no helper")
    assert "expected_d65" in helper_caps(HELPER)
