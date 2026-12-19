"""4.3.117 (GitHub #226, approved by Basti 2026-12-19): a real i1Pro 2 whose UV
table kA is exactly 0 at a band where its daylight table kD is still small and
positive is accepted, and M1 is worked out correctly there.

A tester's real i1Pro 2 was refused with ``bad_uv_tables``, rule "kD!=0 where kA==0
at 550 nm (kA=-0, kD=0.0012269)": its kA table tapers to zero one band before its
kD table does. The old rule existed only because M1 was written as
``L + (kD/kA - 1) J``, 0/0 at kA = 0. Where kA = 0, J = 0 (no lamp glow), M2 = L,
and the limit of M1 for kA -> 0 is ``L + s kD (Ue - Te L)``.

* accepted: kA == 0 (also -0) with kD >= 0 inside 410-550 nm;
* still refused: non-finite values, true negatives (-0 is zero), kA or kD non-zero
  outside 410-550 nm, kD <= 0 where kA > 0, kA == 0 at every band;
* a band with kA > 0 is computed exactly as before (the formula is unchanged
  there; the old-vs-new comparison of every recording is in the round's notes).

Design: docs/design/i1pro2_dual_scan.md, the factory tables' rules (DRAFT). The
tester's 18 kA and kD values are copied here as numbers (factory data, no
identifier of the instrument).
"""
from __future__ import annotations

import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from workflow.dual_scan import model                    # noqa: E402
from workflow.dual_scan.reasons import DualScanRefused  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
HELPER = ROOT / "native" / "chartread_helper"
WL = model.WAVELENGTHS

#: The tester's real factory tables (issue 226, the app log of 2026-12-19),
#: 380-550 nm. kD is -0 at 400 nm, kA is -0 at 550 nm (zero with the sign bit).
KA_REAL = [0.0, 0.0, 0.0, 0.00259468425, 0.00267592957, 0.00263639959, 0.00237112609,
           0.00210475479, 0.00185668038, 0.00164690439, 0.00148525811, 0.00134795287,
           0.00116640155, 0.000988287502, 0.000776149041, 0.000524063944, 0.000332466851,
           -0.0]
KD_REAL = [0.0, 0.0, -0.0, 0.0123707391, 0.00461516064, 0.00429763598, 0.00312116253,
           0.00262398599, 0.00257495116, 0.00252908189, 0.0025236411, 0.00264991797,
           0.00254848576, 0.00257199188, 0.00232158345, 0.00219399482, 0.00235959096,
           0.00122690178]
S = 1.156
I550 = 17


def _cc():
    if sys.platform == "win32":
        pytest.skip("the helper's C parts are compiled here on macOS and Linux only")
    cc = shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
    if cc is None:
        pytest.skip("no C compiler")
    return cc


def _c_array(v) -> str:
    return ", ".join(repr(float(x)) if not (x == 0 and math.copysign(1, x) < 0) else "-0.0"
                     for x in v)


# The tile and a patch: W = 1, T = 0.01, E = 2e4 (Te = 200 at every band, a lit
# LED); a patch with a brightener-like UV reading.
_MAIN = r"""
#include <math.h>
#include <stdio.h>
#include <string.h>
#include "chromiq_dualscan.h"
static const double KA[18] = { @KA@ };
static const double KD[18] = { @KD@ };
static void tables(cq_dual_cal *c) {
	int j;
	memset(c, 0, sizeof(*c));
	c->nb = CQ_DUAL_NB; c->wl_short = 380.0; c->wl_long = 730.0; c->have_uv_tile = 1;
	for (j = 0; j < CQ_DUAL_NB; j++) {
		c->W[j] = 1.0; c->T[j] = 0.01; c->E[j] = 2.0e4;
		if (j < 18) { c->kA[j] = KA[j]; c->kD[j] = KD[j]; }
	}
}
static void patch(double *L, double *U) {
	int j;
	for (j = 0; j < CQ_DUAL_NB; j++) {
		double wl = 380.0 + 10.0 * j;
		L[j] = 0.6 + 0.004 * j;
		U[j] = 0.01 * L[j] + 2.0e-4 * exp(-0.5 * pow((wl - 450.0) / 40.0, 2.0)) + 1.0e-5;
	}
}
static void show(const char *name, const cq_dual_cal *c) {
	char rule[200];
	double L[CQ_DUAL_NB], U[CQ_DUAL_NB], m1[CQ_DUAL_NB], m2[CQ_DUAL_NB];
	const char *why = cq_dual_check_rule(c, rule, sizeof(rule));
	int j;
	printf("check %s|%s|%s\n", name, why ? why : "ok", rule);
	patch(L, U);
	why = cq_dual_patch(c, @S@, L, U, m1, m2);
	printf("patch %s %s |", name, why ? why : "ok");
	for (j = 0; why == NULL && j < CQ_DUAL_NB; j++) printf(" %.17g", m1[j]);
	printf(" |");
	for (j = 0; why == NULL && j < CQ_DUAL_NB; j++) printf(" %.17g", m2[j]);
	printf(" |");
	for (j = 0; j < CQ_DUAL_NB; j++) printf(" %.17g", L[j]);
	printf(" |");
	for (j = 0; j < CQ_DUAL_NB; j++) printf(" %.17g", U[j]);
	printf("\n");
}
int main(void) {
	cq_dual_cal c;
	int j;
	tables(&c); show("real", &c);
	tables(&c); c.kA[17] = 1.0e-12; show("tiny", &c);
	tables(&c); c.kD[17] = 0.0; show("kd0", &c);
	tables(&c); c.kD[17] = -0.0; show("kdneg0", &c);
	tables(&c); c.kA[17] = 0.0; show("kapos0", &c);
	tables(&c); c.kD[17] = -1.0e-4; show("kdneg", &c);
	tables(&c); c.kD[2] = 1.0e-5; show("kd400", &c);
	tables(&c); c.kD[18] = 1.0e-5; show("kd560", &c);
	tables(&c); c.kA[2] = 1.0e-4; show("ka400", &c);
	tables(&c); c.kD[16] = 0.0; show("kd0_where_ka", &c);
	tables(&c); c.kA[5] = NAN; show("nan", &c);
	tables(&c); for (j = 0; j < CQ_DUAL_NB; j++) c.kA[j] = 0.0; show("ka_zero_everywhere", &c);
	return 0;
}
"""


@pytest.fixture(scope="module")
def c_out(tmp_path_factory) -> "dict[str, dict]":
    tmp = tmp_path_factory.mktemp("ka_zero")
    src = (_MAIN.replace("@KA@", _c_array(KA_REAL)).replace("@KD@", _c_array(KD_REAL))
           .replace("@S@", repr(S)))
    prog = tmp / "ka_zero.c"
    prog.write_text(src, encoding="utf-8")
    exe = tmp / "ka_zero"
    r = subprocess.run([_cc(), "-std=c99", "-I", str(HELPER), "-o", str(exe), str(prog),
                        str(HELPER / "chromiq_dualscan.c"), "-lm"], capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=120)
    assert r.returncode == 0, r.stderr[-3000:]
    r = subprocess.run([str(exe)], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr[-2000:]
    out: "dict[str, dict]" = {}
    for ln in r.stdout.splitlines():
        if ln.startswith("check "):
            name, why, rule = ln[6:].split("|")
            out.setdefault(name, {}).update(why=why, rule=rule)
        elif ln.startswith("patch "):
            head, m1, m2, L, U = ln[6:].split("|")
            name, pwhy = head.split()[:2]
            f = lambda s: np.array([float(x) for x in s.split()])  # noqa: E731
            out[name].update(pwhy=pwhy, m1=f(m1), m2=f(m2), L=f(L), U=f(U))
    return out


def _tile():
    return model.DualCalibration(white=np.ones(36), uv_tile=np.full(36, 0.01),
                                 emis=np.full(36, 2.0e4))


# ------------------------------------------------------------------ the check

def test_the_real_tables_now_pass_the_check_in_c_and_in_python(c_out):
    assert c_out["real"]["why"] == "ok" and c_out["real"]["rule"] == ""
    assert c_out["real"]["pwhy"] == "ok"
    t = model.UVTables.from_values(KA_REAL, KD_REAL)
    assert t.daylight_only_band.tolist() == [i == I550 for i in range(36)]
    assert t.band.sum() == 14              # 410-540 nm carry lamp glow


def test_minus_zero_is_zero_not_negative(c_out):
    for name in ("kdneg0", "kapos0", "kd0"):
        assert c_out[name]["why"] == "ok", name
    model.UVTables.from_values(KA_REAL[:17] + [0.0], KD_REAL[:17] + [-0.0])


@pytest.mark.parametrize("name, why, rule", [
    ("kdneg", "bad_uv_tables", "negative kD at 550 nm (kA=-0, kD=-0.0001)"),
    ("kd400", "bad_uv_tables", "kD!=0 where kA==0 at 400 nm (kA=0, kD=1e-05)"),
    ("kd560", "bad_uv_tables", "kD!=0 where kA==0 at 560 nm (kA=0, kD=1e-05)"),
    ("ka400", "bad_uv_tables", "kA>0 outside 410-550 nm at 400 nm (kA=0.0001, kD=-0)"),
    ("kd0_where_ka", "bad_uv_tables", "kD<=0 where kA>0 at 540 nm (kA=0.000332467, kD=0)"),
    ("nan", "bad_uv_tables", "non-finite kA at 430 nm"),
    ("ka_zero_everywhere", "no_uv_tables", "kA==0 at every band"),
])
def test_what_is_still_refused_in_c_and_in_python(c_out, name, why, rule):
    assert (c_out[name]["why"], c_out[name]["rule"]) == (why, rule)
    assert c_out[name]["pwhy"] == why          # cq_dual_patch refuses as the check does
    a = np.array(KA_REAL + [0.0] * 18)
    d = np.array(KD_REAL + [0.0] * 18)
    if name == "kdneg":
        d[17] = -1.0e-4
    elif name == "kd400":
        d[2] = 1.0e-5
    elif name == "kd560":
        d[18] = 1.0e-5
    elif name == "ka400":
        a[2] = 1.0e-4
    elif name == "kd0_where_ka":
        d[16] = 0.0
    elif name == "nan":
        a[5] = np.nan
    elif name == "ka_zero_everywhere":
        a[:] = 0.0
    with pytest.raises(DualScanRefused) as e:
        model.UVTables.from_values(a, d)
    assert (e.value.reason, e.value.detail) == (why, rule)


# ------------------------------------------------------------ the calculation

def test_m1_at_the_ka_zero_band_is_the_limit_formula(c_out):
    r = c_out["real"]
    L, U = r["L"], r["U"]
    te, ue = 0.01 / 1.0 * 2.0e4, U * 2.0e4
    # J = 0 there: M2 = L exactly, and M1 = L + s kD (Ue - Te L) (to rounding: the
    # compiler may fuse a multiply and an add, so a few units in the last place)
    assert r["m2"][I550] == L[I550]
    want = L[I550] + S * KD_REAL[I550] * (ue[I550] - te * L[I550])
    assert abs(r["m1"][I550] - want) <= 1e-14 * abs(want)
    assert r["m1"][I550] != L[I550]          # the daylight glow is really there


def test_the_limit_is_continuous_with_the_old_formula_at_a_tiny_ka(c_out):
    """kA = 1e-12 at 550 nm takes the kA > 0 path, L + (kD/kA - 1) J: it must
    agree with the kA = 0 limit to about 1e-9."""
    real, tiny = c_out["real"], c_out["tiny"]
    assert tiny["why"] == "ok"
    assert abs(tiny["m1"][I550] - real["m1"][I550]) < 1e-9
    assert abs(tiny["m2"][I550] - real["m2"][I550]) < 1e-9
    # and an independent evaluation of the old formula at that tiny kA
    L, U = real["L"][I550], real["U"][I550]
    te, ue, ka, kd = 200.0, real["U"][I550] * 2.0e4, 1.0e-12, KD_REAL[I550]
    j = S * ka * (ue - te * L) / (1.0 - S * ka * te)
    assert abs((L + (kd / ka - 1.0) * j) - real["m1"][I550]) < 1e-9
    del U


def test_the_bands_with_ka_above_zero_are_the_formula_as_before(c_out):
    r = c_out["real"]
    L, U = r["L"], r["U"]
    for i in range(36):
        ka = KA_REAL[i] if i < 18 else 0.0
        kd = KD_REAL[i] if i < 18 else 0.0
        if ka > 0:
            te, ue = 0.01 / 1.0 * 2.0e4, U[i] * 2.0e4
            j = S * ka * (ue - te * L[i]) / (1.0 - S * ka * te)
            # the formula as before, to rounding (a fused multiply-add may differ
            # in the last place; the byte identity of the helper's own output is
            # proved old against new on every recording, not here)
            assert abs(r["m2"][i] - (L[i] - j)) <= 1e-14 * abs(L[i]), i
            assert abs(r["m1"][i] - (L[i] + (kd / ka - 1.0) * j)) <= 1e-14 * abs(L[i]), i
        elif i != I550:
            assert r["m1"][i] == r["m2"][i] == L[i], i


def test_the_python_twin_gives_the_helpers_numbers(c_out):
    r = c_out["real"]
    t = model.UVTables.from_values(KA_REAL, KD_REAL)
    out = model.compute(r["L"], r["U"], _tile(), t, S)
    np.testing.assert_array_equal(out.m0[0], r["L"])
    np.testing.assert_allclose(out.m1[0], r["m1"], rtol=0, atol=1e-15)
    np.testing.assert_allclose(out.m2[0], r["m2"], rtol=0, atol=1e-15)
    assert out.glow[0][I550] == 0.0


def test_forward_and_back_give_the_papers_m1_at_550_nm():
    """The inverse (an invented paper read by an instrument with these tables)
    and the formula agree at every band, the kA = 0 band included."""
    t = model.UVTables.from_values(KA_REAL, KD_REAL)
    cal = _tile()
    m2 = np.full((3, 36), 0.5) + 0.01 * np.arange(36)[None, :]
    g = np.array([[0.0], [0.002], [0.004]]) * np.exp(-0.5 * ((WL - 450) / 40.0) ** 2)[None, :]
    L, U, M1 = model.forward(m2, g, cal, t, S)
    out = model.compute(L, U, cal, t, S)
    np.testing.assert_allclose(out.m1, M1, rtol=0, atol=1e-12)
    np.testing.assert_allclose(out.m2[:, t.band], m2[:, t.band], rtol=0, atol=1e-12)
    assert np.all(out.m2[:, I550] == L[:, I550])
    assert np.all(M1[1:, I550] > m2[1:, I550])     # the daylight glow is in M1 at 550 nm


def test_the_helper_names_the_new_rule_in_its_build():
    ext = (HELPER / "chromiq_ext.h").read_text(encoding="utf-8")
    assert "+dual-ka-zero-band" in re.search(r'#define CQ_HELPER_BUILD "[^"]+"', ext).group(0)
    data = (ROOT / "native" / "chromiq-chartread").read_bytes()
    assert b"+dual-ka-zero-band" in data
