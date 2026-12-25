"""Issue 226 (4.3.118, approved by Basti 2026-12-20): the averaging window of a
lined-up UV pass is judged by its HARM, not by its window flatness.

Per patch, M1 and M2 from the readings actually averaged (the span less
EDGE_STEPS) against M1 and M2 from the inner window (the central part, TRIM at
each end); the largest dE00 over the strip refuses the pass ("uv_pass_shifted")
above 0.15 (0.10 until 4.3.128). The helper does it in C (chromiq_dualscan.c cq_dual_window_harm,
chromiq_dualdev.c after the cut); workflow/dual_scan/harm.py is its twin. Here
the two are held equal on INVENTED strips (synthetic fixtures only: the
tester's recordings and anything derived from them stay in the private study
folder), and the rule is checked on planted cases.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from workflow.dual_scan import cut, harm, model
from workflow.dual_scan.colour import de00_spectra, spec_to_lab
from workflow.dual_scan.reasons import DualScanRefused

ROOT = Path(__file__).resolve().parent.parent
HELPER = ROOT / "native" / "chartread_helper"
WL = model.WAVELENGTHS
S = 1.137


def _invented():
    from tests.test_i1pro2_dual_scan_engine import _invented as inv
    return inv()


def _strip(n=8, seed=0):
    """n invented patches: smooth lamp spectra and their UV readings (reflected
    LED light plus a blue glow), as the maths test's patch() makes them."""
    rng = np.random.default_rng(seed)
    L, U = [], []
    for p in range(n):
        lvl = 0.08 + 0.8 * rng.random()
        tilt = 0.3 * (rng.random() - 0.5)
        l = np.clip(lvl * (1 + tilt * (WL - 555) / 175.0), 0.02, 0.95)
        g = 0.0004 * (1 + 4 * rng.random()) * np.exp(-0.5 * ((WL - 440) / 25.0) ** 2)
        u = g + 0.012 * np.exp(-(WL - 380) / 25.0) * l
        L.append(l)
        U.append(u)
    return np.array(L), np.array(U)


def _cases():
    out = []
    for seed in range(6):
        L, U = _strip(seed=seed)
        I = U.copy()
        # the averaged readings with some of the next patch in them (a wrong offset)
        mix = 0.03 * seed
        Uu = (1 - mix) * U + mix * np.roll(U, 1, axis=0)
        cnt = [5] * len(L)
        if seed == 3:
            cnt[2] = 0                     # no inner reading: left out
            cnt[5] = 1                     # one: left out too (MIN_INNER)
        out.append((f"s{seed}", L, Uu, I, cnt, -1.0))
    L, U = _strip(seed=9)
    out.append(("same", L, U, U.copy(), [4] * len(L), -1.0))
    # short / fast patches: fewer than half judged, the window flatness decides
    L, U = _strip(seed=5)
    Uu = 0.7 * U + 0.3 * np.roll(U, 1, axis=0)
    few = [5, 5, 5, 1, 1, 0, 1, 0]
    out.append(("few_flat_ok", L, Uu, U.copy(), few, 0.0004))
    out.append(("few_flat_bad", L, Uu, U.copy(), few, 0.0021))
    out.append(("none_unjudged", L, Uu, U.copy(), [0] * len(L), -1.0))
    return out


def _write(path: Path, cases) -> None:
    def vec(tag, v):
        return tag + " " + " ".join(repr(float(x)) for x in np.ravel(v)) + "\n"
    with path.open("w", encoding="utf-8") as f:
        for name, L, U, I, cnt, wf in cases:
            f.write(f"harm {name} {len(L)}\n")
            for r in L:
                f.write(vec("L", r))
            for r in U:
                f.write(vec("U", r))
            for r in I:
                f.write(vec("I", r))
            f.write(vec("N", cnt))
            f.write(vec("F", [wf]))


@pytest.fixture(scope="module")
def c_out(tmp_path_factory):
    from tests.test_i1pro3_lights_modes import _build_and_run
    p = tmp_path_factory.mktemp("harmcases") / "cases.txt"
    cases = _cases()
    _write(p, cases)
    mp = pytest.MonkeyPatch()
    mp.setenv("CQ_DUAL_HARM_CASES", str(p))
    try:
        out = _build_and_run(tmp_path_factory, "i1pro2_dual_maths_test")
    finally:
        mp.undo()
    return cases, out


def test_c_and_python_give_the_same_harm(c_out):
    cases, out = c_out
    tab, cal = _invented()
    got = {ln.split()[1]: ln.split()[2:] for ln in out.splitlines()
           if ln.startswith("harmcase ")}
    assert set(got) == {c[0] for c in cases}, out[-1500:]
    spread, verdicts = [], {}
    for name, L, U, I, cnt, wf in cases:
        py = harm.window_harm(L, U, I, cnt, cal, tab, S)
        c = got[name]
        np.testing.assert_allclose([float(v) for v in c[:3]], py[:3], rtol=0, atol=1e-9,
                                   err_msg=name)
        assert int(c[3]) == py[3], name
        why, by = harm.window_verdict(py[0], py[3], len(cnt), wf if wf >= 0 else float("nan"))
        assert (c[4], c[5]) == (by, why or "ok"), (name, c, by, why)
        verdicts[name] = (by, why or "ok")
        if by == "harm":
            spread.append(py[0])
    assert got["same"][:4] == ["0", "0", "0", "8"]
    assert int(got["s3"][3]) == 6                     # counts 0 and 1 are not judged
    assert verdicts["few_flat_ok"] == ("flatness", "ok")
    assert verdicts["few_flat_bad"] == ("flatness", "uv_pass_shifted")
    assert verdicts["none_unjudged"] == ("flatness", "ok")      # no flatness either
    # the cases reach both sides of the limit, so the comparison means something
    assert min(spread) < harm.MAX_WINDOW_HARM < max(spread), spread


def test_c_and_python_give_the_same_lab_and_de00(c_out):
    cases, out = c_out
    rows = [ln.split() for ln in out.splitlines() if ln.startswith("harmlab ")]
    assert rows
    by = {c[0]: c for c in cases}
    for t in rows:
        name, i = t[1], int(t[2])
        L, I = by[name][1][i], by[name][3][i]
        np.testing.assert_allclose([float(v) for v in t[3:6]], spec_to_lab(L)[0],
                                   rtol=0, atol=1e-9)
        assert abs(float(t[6]) - float(de00_spectra(L, I)[0])) < 1e-9


def test_the_lab_weights_header_is_what_the_generator_writes():
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "gen_dual_lab_weights.py"),
                        "--check"], capture_output=True, text=True, encoding="utf-8",
                       timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr


def test_the_limit_is_the_same_in_c_and_python():
    h = (HELPER / "chromiq_dualscan.h").read_text(encoding="utf-8")
    m = re.search(r"#define CQ_DUAL_MAX_WINDOW_HARM\s+([0-9.]+)", h)
    assert m and float(m.group(1)) == harm.MAX_WINDOW_HARM == 0.15


@pytest.mark.parametrize("h,why", [(0.0, None), (0.12, None), (0.149, None),
                                   (0.151, "uv_pass_shifted"), (0.3, "uv_pass_shifted")])
def test_a_harm_the_readings_noise_alone_can_make_is_accepted(h, why):
    """4.3.129 (Basti, 2026-12-25): 0.15; between 0.10 and 0.15 good glossy strips were refused."""
    assert harm.window_verdict(h, 8, 8, 0.0) == (why, "harm")


def test_the_cut_no_longer_refuses_by_window_flatness():
    """The cut itself judges travel and the central-60 % alignment only."""
    c = (HELPER / "chromiq_dualscan.c").read_text(encoding="utf-8")
    body = c[c.index("const char *cq_dual_cut("):c.index("static double cq_dual_flat_win(")]
    assert "CQ_DUAL_MAX_EDGE_FLATNESS" not in re.sub(r"/\*.*?\*/", "", body, flags=re.S)
    assert '"uv_pass_shifted"' not in body
    py = (ROOT / "workflow" / "dual_scan" / "cut.py").read_text(encoding="utf-8")
    assert "wflat > MAX_EDGE_FLATNESS" not in py


def test_the_helper_judges_only_a_lined_up_pass_after_the_cut():
    d = (HELPER / "chromiq_dualdev.c").read_text(encoding="utf-8")
    i = d.index("cq_dual_window_harm(&cq_dd.cal")
    head = d[d.rindex("why = cq_dual_cut(", 0, i):i]
    assert "cq_dd_edge(align_state) >= 0.0" in head and "cq_dual_inner(" in head
    after = d[i:i + 900]
    assert "cq_dual_window_verdict(" in after and "flat_w" in after
    v = (HELPER / "chromiq_dualscan.c").read_text(encoding="utf-8")
    j = v.index("const char *cq_dual_window_verdict(")
    body = v[j:v.index("\n}", j)]
    assert "CQ_DUAL_MAX_WINDOW_HARM" in body and "CQ_DUAL_MAX_EDGE_FLATNESS" in body
    assert '"uv_pass_shifted"' in body and "CQ_DUAL_MIN_INNER" not in body


# ------------------------------------------------------------ the rule itself

def _lined(uv):
    return cut.CutResult(uv=uv, counts=[5] * len(uv), flatness=0.0, lined_up="lined_up")


def _positions(L, U, contaminate=0.0, step=1.0, per=10):
    """Lamp cells of *per* readings, UV readings at the same places; with
    *contaminate* > 0 the readings near both ends of each cell carry the
    neighbouring patch (the average then does, the inner window does not)."""
    n = len(L)
    lp = np.arange(n * per) * step
    cells = [(k * per, per) for k in range(n)]
    up, ur = [], []
    for k in range(n):
        for j in range(per):
            x = k * per + j
            edge = j in (0, 1, per - 2, per - 1)    # inside the average, outside the inner window
            nb = U[k - 1] if j < per // 2 else U[(k + 1) % n]
            up.append(float(x))
            ur.append((1 - contaminate) * U[k] + contaminate * nb if edge else U[k])
    return cells, lp, np.array(up), np.array(ur)


def test_a_clean_lined_up_pass_is_accepted():
    tab, cal = _invented()
    L, U = _strip(seed=4)
    cells, lp, up, ur = _positions(L, U)
    r = _lined(cut.cut_uv_pass(cells, lp, up, ur, edge=cut.EDGE_STEPS).uv)
    h = harm.judge_window(cells, lp, up, ur, L, r, cal, tab, S)
    assert h[0] < 1e-9


def test_a_pass_whose_patch_ends_carry_the_neighbour_is_refused():
    tab, cal = _invented()
    L, U = _strip(seed=4)
    cells, lp, up, ur = _positions(L, U, contaminate=0.9)
    r = _lined(cut.cut_uv_pass(cells, lp, up, ur, edge=cut.EDGE_STEPS).uv)
    with pytest.raises(DualScanRefused) as e:
        harm.judge_window(cells, lp, up, ur, L, r, cal, tab, S)
    assert e.value.reason == "uv_pass_shifted"


def test_a_pass_that_is_not_lined_up_is_not_judged():
    tab, cal = _invented()
    L, U = _strip(seed=4)
    cells, lp, up, ur = _positions(L, U, contaminate=0.9)
    r = cut.cut_uv_pass(cells, lp, up, ur, edge=cut.EDGE_STEPS)
    r.lined_up = "not_lined_up"
    assert harm.judge_window(cells, lp, up, ur, L, r, cal, tab, S) == (0.0, 0.0, 0.0, 0)


def test_the_log_keeps_the_harm():
    from workflow.dual_scan import pace
    src = Path(pace.__file__).read_text(encoding="utf-8")
    for k in ("window_harm_m1", "window_harm_m2", "max_window_harm", "window_harm_judged",
              "window_harm_patches", "window_rule"):
        assert f'"{k}"' in src
    d = (HELPER / "chromiq_dualdev.c").read_text(encoding="utf-8")
    assert '\\"max_window_harm\\":%.2f' in d


def test_a_strip_of_short_patches_falls_back_to_the_window_flatness():
    """Review 2026-12-20: patches whose readings all lie in the outer part are
    not judged by the harm; with fewer than half judged, the strip is held to
    the old window flatness at 0.001 (the stricter side), in C and Python."""
    tab, cal = _invented()
    L, U = _strip(seed=4)
    n = len(L)
    # a fast pass over short patches: 3 lamp readings a patch, the UV readings
    # near both ends of each, none in the central 60 %
    per = 3
    lp = np.arange(n * per, dtype=float)
    cells = [(k * per, per) for k in range(n)]
    up = np.array([k * per + f for k in range(n) for f in (0.1, 0.3, 1.7, 1.9)])
    ur = np.array([U[k] for k in range(n) for _f in range(4)])
    _inner, counts = harm.inner_uv(cells, lp, up, ur)
    assert max(counts) < harm.MIN_INNER
    for wf, refused in ((0.0004, False), (0.0021, True), (float("nan"), False)):
        r = cut.CutResult(uv=U, counts=[4] * n, flatness=0.0, window_flatness=wf,
                          lined_up="lined_up")
        if refused:
            with pytest.raises(DualScanRefused, match="window flatness"):
                harm.judge_window(cells, lp, up, ur, L, r, cal, tab, S)
        else:
            assert harm.judge_window(cells, lp, up, ur, L, r, cal, tab, S)[3] == 0
    assert harm.window_verdict(0.0, 0, n, 0.002) == ("uv_pass_shifted", "flatness")
    assert harm.window_verdict(0.5, 3, 8, 0.0) == (None, "flatness")
    assert harm.window_verdict(0.5, 4, 8, 0.0) == ("uv_pass_shifted", "harm")
    assert harm.window_verdict(0.05, 4, 8, 0.5) == (None, "harm")


# ------------------------------------------------- the inner window's guard (N3)

def test_a_cell_outside_the_lamp_readings_is_never_read_c_and_python(tmp_path_factory):
    """Review 2026-12-21 N3: cq_dual_inner checks start + length <= the lamp
    readings, as cq_dual_window_stats does; such a cell counts 0 (not judged),
    in C and in the Python twin, and the good cells are unchanged."""
    from tests.test_i1pro3_lights_modes import _build_and_run
    lp = [float(i) for i in range(12)]
    up = [i + 0.5 for i in range(11)]
    uv = [[10.0 + i] for i in range(11)]
    cases = {
        "good": [(0, 4), (4, 4), (8, 4)],
        "past_end": [(0, 4), (4, 4), (9, 4)],
        "negative": [(-1, 4), (4, 4), (8, 4)],
        "empty": [(0, 4), (4, 0), (8, 4)],
    }
    p = tmp_path_factory.mktemp("innercases") / "inner.txt"
    with p.open("w", encoding="utf-8") as fp:
        for name, cells in cases.items():
            fp.write(f"inner {name} {len(cells)} {len(lp)} {len(up)}\n")
            fp.write("C " + " ".join(f"{s} {n}" for s, n in cells) + "\n")
            fp.write("P " + " ".join(map(str, lp)) + "\n")
            fp.write("Q " + " ".join(map(str, up)) + "\n")
            fp.write("V " + " ".join(str(v[0]) for v in uv) + "\n")
    mp = pytest.MonkeyPatch()
    mp.setenv("CQ_DUAL_INNER_CASES", str(p))
    try:
        out = _build_and_run(tmp_path_factory, "i1pro2_dual_maths_test")
    finally:
        mp.undo()
    got = {ln.split()[1]: ln.split()[2:] for ln in out.splitlines()
           if ln.startswith("innercase ")}
    assert set(got) == set(cases), out[-800:]
    for name, cells in cases.items():
        means, counts = harm.inner_uv(cells, lp, up, uv)
        c = got[name]
        assert [int(x) for x in c[0::2]] == counts, name
        np.testing.assert_allclose([float(x) for x in c[1::2]], means[:, 0], atol=1e-12,
                                   err_msg=name)
    assert harm.inner_uv(cases["past_end"], lp, up, uv)[1][2] == 0
    assert harm.inner_uv(cases["negative"], lp, up, uv)[1][0] == 0
    assert all(k > 0 for k in harm.inner_uv(cases["good"], lp, up, uv)[1])
