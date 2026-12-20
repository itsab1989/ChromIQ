"""Issue 226 (4.3.118, approved by Basti 2026-12-20): the averaging window of a
lined-up UV pass is judged by its HARM, not by its window flatness.

Per patch, M1 and M2 from the readings actually averaged (the span less
EDGE_STEPS) against M1 and M2 from the inner window (the central part, TRIM at
each end); the largest dE00 over the strip refuses the pass ("uv_pass_shifted")
above 0.10. The helper does it in C (chromiq_dualscan.c cq_dual_window_harm,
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
        mix = 0.02 * seed
        Uu = (1 - mix) * U + mix * np.roll(U, 1, axis=0)
        cnt = [5] * len(L)
        if seed == 3:
            cnt[2] = 0                     # no inner reading: left out
        out.append((f"s{seed}", L, Uu, I, cnt))
    L, U = _strip(seed=9)
    out.append(("same", L, U, U.copy(), [4] * len(L)))
    return out


def _write(path: Path, cases) -> None:
    def vec(tag, v):
        return tag + " " + " ".join(repr(float(x)) for x in np.ravel(v)) + "\n"
    with path.open("w", encoding="utf-8") as f:
        for name, L, U, I, cnt in cases:
            f.write(f"harm {name} {len(L)}\n")
            for r in L:
                f.write(vec("L", r))
            for r in U:
                f.write(vec("U", r))
            for r in I:
                f.write(vec("I", r))
            f.write(vec("N", cnt))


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
    got = {ln.split()[1]: [float(v) for v in ln.split()[2:]]
           for ln in out.splitlines() if ln.startswith("harmcase ")}
    assert set(got) == {c[0] for c in cases}, out[-1500:]
    spread = []
    for name, L, U, I, cnt in cases:
        py = harm.window_harm(L, U, I, cnt, cal, tab, S)
        np.testing.assert_allclose(got[name], py, rtol=0, atol=1e-9, err_msg=name)
        spread.append(py[0])
    assert got["same"] == [0.0, 0.0, 0.0]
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
    assert m and float(m.group(1)) == harm.MAX_WINDOW_HARM == 0.10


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
    assert "CQ_DUAL_MAX_WINDOW_HARM" in d[i:i + 300] and '"uv_pass_shifted"' in d[i:i + 300]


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
    assert harm.judge_window(cells, lp, up, ur, L, r, cal, tab, S) == (0.0, 0.0, 0.0)


def test_the_log_keeps_the_harm():
    from workflow.dual_scan import pace
    src = Path(pace.__file__).read_text(encoding="utf-8")
    for k in ("window_harm_m1", "window_harm_m2", "max_window_harm"):
        assert f'"{k}"' in src
    d = (HELPER / "chromiq_dualdev.c").read_text(encoding="utf-8")
    assert '\\"max_window_harm\\":%.2f' in d
