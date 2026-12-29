"""4.3.115 (GitHub #226, Basti 2026-12-18): the i1Pro 2 dual scan asks for a
new calibration only when one can help, and the log says which factory-table
rule refused and the values.

A tester's real i1Pro 2 was refused with ``bad_uv_tables`` after every
calibration (``cq_dual_check``, chromiq_dualscan.c). Patch by patch the helper
asked for a new calibration only for a reason a calibration can mend
(``cq_dd_cal_reason``); a strip by hand was refused with "calibrate again"
WHATEVER the reason (``cq_dd_strip``, the ``cq_dd.uncal`` block), and the app
said "calibrate again" in Calibration Complete, at the strip prompt and in the
ending note. And nothing in the log said which rule refused the tables.

* (a) the strip uses the spot path's rule: a reason a calibration cannot mend
  keeps the strip as M0 at once (M1 / M2 then end, the existing note); the four
  curable reasons are unchanged; no app text asks for a calibration for it;
* (b) the ``dual_calibration`` event carries ``rule`` and, for refused tables,
  the 18 kA / kD values at their wavelengths; the app writes them into
  chromiq.log; never an identifier of the instrument.

Design: docs/design/i1pro2_dual_scan.md section 23. The acceptance rules
themselves are NOT changed here.
"""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from workflow import measurement_messages as M          # noqa: E402
from workflow.dual_scan import session as D             # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
HELPER = ROOT / "native" / "chartread_helper"


def _code(text: str) -> str:
    """C source without its comments."""
    return re.sub(r"/\*.*?\*/", "", text, flags=re.S)


def _dualdev() -> str:
    return _code((HELPER / "chromiq_dualdev.c").read_text(encoding="utf-8"))


def _fn(src: str, head: str) -> str:
    k = src.index(head)
    return src[k:src.index("\n}\n", k) + 3]


def _cc():
    if sys.platform == "win32":
        pytest.skip("the helper's C parts are compiled here on macOS and Linux only")
    cc = shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
    if cc is None:
        pytest.skip("no C compiler")
    return cc


def _build(tmp_path, name: str, source: str, *extra: str) -> Path:
    prog = tmp_path / f"{name}.c"
    prog.write_text(source, encoding="utf-8")
    exe = tmp_path / name
    r = subprocess.run([_cc(), "-std=c99", "-I", str(HELPER), "-o", str(exe), str(prog),
                        *extra, "-lm"], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=120)
    assert r.returncode == 0, r.stderr[-3000:]
    return exe


def _run(exe: Path, *args: str) -> str:
    r = subprocess.run([str(exe), *args], capture_output=True, text=True,
                       encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    return r.stdout


# ------------------------------------------------- (a) the helper's strip

def _strip_harness(tmp_path) -> Path:
    """The REAL code of cq_dd_strip's block for a strip after an unusable
    calibration, with cq_dd_ask_calibration and cq_dd_cal_reason, compiled
    with stubs for what it calls (nothing else of the helper is needed)."""
    src = _dualdev()
    body = _fn(src, "static void cq_dd_strip(")
    unc = body.index("if (cq_dd.uncal != NULL) {")
    block = body[unc:body.index("\n\t}\n", unc)] + "\n\t}\n"
    prog = (
        "#include <stdio.h>\n#include <stdlib.h>\n#include <string.h>\n"
        "typedef int inst_code;\n#define inst_ok 0\n#define inst_misread 1\n"
        "#define CQ_DUAL_PHASE_OFF 0\n"
        "static struct { const char *uncal; const char *why; int n; int cal_asked; } cq_dd;\n"
        "static int last_cal = -1; static const char *last_why = \"\";\n"
        "static void i1pro2_cq_dual_arm(void *it, int ph) { (void)it; (void)ph; }\n"
        "static void cq_dd_result(const char *what, const char *strip, const char *why,\n"
        "    int nuv, const int *c, int np, const void *u, const char *pairing,\n"
        "    int calibrate, const void *pc) { (void)what; (void)strip; (void)nuv; (void)c;\n"
        "    (void)np; (void)u; (void)pairing; (void)pc; last_cal = calibrate;\n"
        "    last_why = why; }\n"
        + _fn(src, "static int cq_dd_ask_calibration(void) {")
        + _fn(src, "static int cq_dd_cal_reason(const char *why) {")
        + "static void uncal_strip(const char *strip, inst_code *rv) {\n"
          "\tvoid *it = NULL;\n\tstruct { double *L; } l;\n\tl.L = NULL;\n\t(void)it;\n\t"
        + block + "}\n"
        "int main(int argc, char **argv) {\n"
        "  int i, k;\n"
        "  for (i = 1; i < argc; i++) {\n"
        "    cq_dd.cal_asked = 0;          /* cq_dd_after_cal: a new calibration */\n"
        "    printf(\"%s\", argv[i]);\n"
        "    for (k = 0; k < 2; k++) {     /* the strip, then read again without a calibration */\n"
        "      inst_code rv = inst_ok;\n"
        "      cq_dd.uncal = argv[i]; cq_dd.why = NULL; cq_dd.n = 7; last_cal = -1;\n"
        "      uncal_strip(\"A\", &rv);\n"
        "      printf(\" %s/cal%d/%s/n%d\", rv == inst_misread ? \"misread\" : \"kept\",\n"
        "             last_cal, cq_dd.why ? cq_dd.why : \"-\", cq_dd.n);\n"
        "    }\n"
        "    printf(\"\\n\");\n"
        "  }\n  return 0;\n}\n")
    return _build(tmp_path, "uncal_strip", prog)


def _strip_results(tmp_path, *reasons: str) -> "dict[str, list[str]]":
    out = _run(_strip_harness(tmp_path), *reasons)
    return {ln.split()[0]: ln.split()[1:] for ln in out.splitlines() if ln.strip()}


def test_a_strip_after_the_factory_tables_were_refused_is_kept_as_m0_at_once(tmp_path):
    """Rouli16's case: never "calibrate again" (no misread, calibrate false); the
    strip is kept, and cq_dd.why carries the reason, so the strip loop's
    cq_cond_after_read ends M1 / M2 with the note (below)."""
    res = _strip_results(tmp_path, "bad_uv_tables", "no_uv_tables", "bad_values")
    for why in ("bad_uv_tables", "no_uv_tables", "bad_values"):
        assert res[why][0] == f"kept/cal0/{why}/n0", (why, res[why])


def test_the_curable_reasons_still_ask_once_then_keep(tmp_path):
    """Unchanged since 4.3.49: refused once per calibration with "calibrate
    again" (a misread), read again without a calibration it is kept."""
    cur = ("no_dual_calibration", "uv_tile_dark", "calibration_mode_changed",
           "calibration_mismatch")
    res = _strip_results(tmp_path, *cur)
    for why in cur:
        assert res[why] == [f"misread/cal1/{why}/n0", f"kept/cal0/{why}/n0"], (why, res[why])


def test_a_kept_strip_with_a_reason_ends_m1_m2_in_the_strip_loop():
    """CHARACTERISATION: what makes "M1 / M2 end at once" true for the kept
    strip: the strip loop's cq_cond_after_read turns cq_dd.why into the
    conditions end "dual_<why>" (the note M-DUAL-ENDED-INSTRUMENT in the app)."""
    c = _code((HELPER / "chromiq_chartread.c").read_text(encoding="utf-8", errors="replace"))
    fn = _fn(c, "static void cq_cond_after_read(int rv, int n) {")
    dual = fn[fn.index("if (cq_cond_dual && !cq_cond_replay) {"):]
    assert "cq_dd.why != NULL" in dual
    assert 'snprintf(buf, sizeof(buf), "dual_%s", cq_dd.why' in dual
    assert "cq_cond_lose(buf);" in dual


def test_the_strip_and_the_spot_use_the_same_rule():
    src = _dualdev()
    strip = _fn(src, "static void cq_dd_strip(")
    unc = strip.index("if (cq_dd.uncal != NULL) {")
    block = strip[unc:strip.index("\n\t}\n", unc)]
    assert "cq_dd_cal_reason(cw) && cq_dd_ask_calibration()" in block
    assert "cq_dd_cal_reason(why) && cq_dd_ask_calibration()" in _fn(src, "static void cq_dd_spot(")


def test_the_app_and_the_helper_name_the_same_curable_reasons():
    fn = _fn(_dualdev(), "static int cq_dd_cal_reason(const char *why) {")
    assert set(re.findall(r'strcmp\(why, "([a-z_]+)"\)', fn)) == set(D.CALIBRATION_MENDS)
    for why in ("bad_uv_tables", "no_uv_tables", "bad_values"):
        assert not D.calibration_mends(why) and not D.calibration_mends("dual_" + why)
    assert D.calibration_mends("dual_uv_tile_dark")


# ------------------------------------------------- (b) the rule, in C and in Python

_RULE_MAIN = r"""
#include <math.h>
#include <stdio.h>
#include <string.h>
#include "chromiq_dualscan.h"
static void good(cq_dual_cal *c) {
	int j;
	memset(c, 0, sizeof(*c));
	c->nb = CQ_DUAL_NB; c->wl_short = 380.0; c->wl_long = 730.0; c->have_uv_tile = 1;
	for (j = 0; j < CQ_DUAL_NB; j++) {
		c->W[j] = 1.0; c->T[j] = 0.01; c->E[j] = 2.0e4;
		if (j >= 3 && j <= 17) { c->kA[j] = 1.0e-4 * (1.0 + 0.05 * j); c->kD[j] = 1.6 * c->kA[j]; }
	}
}
static void show(const char *name, const cq_dual_cal *c) {
	char rule[160];
	const char *why = cq_dual_check_rule(c, rule, sizeof(rule));
	const char *plain = cq_dual_check(c);
	printf("%s|%s|%s|%s\n", name, why ? why : "ok", rule,
	       (why == plain || (why && plain && strcmp(why, plain) == 0)) ? "same" : "DIFFERENT");
}
int main(void) {
	cq_dual_cal c;
	int j;
	good(&c); show("ok", &c);
	good(&c); c.kA[2] = 1.0e-4; c.kD[2] = 1.6e-4; show("out400", &c);
	good(&c); c.kD[5] = 0.0; show("kd0", &c);
	good(&c); c.kD[1] = 1.0e-5; show("kdstray", &c);
	good(&c); c.kA[4] = NAN; show("nan", &c);
	good(&c); c.kD[7] = -1.0e-5; show("neg", &c);
	good(&c); for (j = 0; j < CQ_DUAL_NB; j++) c.kA[j] = c.kD[j] = 0.0; show("zero", &c);
	good(&c); for (j = 0; j < CQ_DUAL_NB; j++) c.T[j] = 1.0e-6; show("dark", &c);
	good(&c); c.have_uv_tile = 0; show("notile", &c);
	/* several faults at once (review of 2026-12-18): the first band decides */
	good(&c); for (j = 0; j < CQ_DUAL_NB; j++) c.kA[j] = c.kD[j] = 0.0; c.kD[1] = 1.0e-5;
	show("zerostray", &c);
	good(&c); c.kA[2] = 1.0e-4; c.kD[2] = 1.6e-4; c.kD[7] = -1.0e-5; show("outneg", &c);
	good(&c); c.kD[5] = 0.0; c.kA[9] = NAN; show("kd0nan", &c);
	good(&c); c.kD[1] = 1.0e-5; c.kA[20] = 1.0e-4; c.kD[20] = 1.0e-4; show("strayout", &c);
	good(&c); c.kA[25] = 2.5e-4; c.kD[25] = 3.0e-4; show("out630", &c);
	good(&c); c.kD[6] = -2.0e-5; c.kA[3] = -1.0e-6; show("negneg", &c);
	return 0;
}
"""


@pytest.fixture(scope="module")
def rules(tmp_path_factory) -> "dict[str, tuple[str, str, str]]":
    tmp = tmp_path_factory.mktemp("rule")
    exe = _build(tmp, "rule", _RULE_MAIN, str(HELPER / "chromiq_dualscan.c"))
    out = {}
    for ln in _run(exe).splitlines():
        name, why, rule, same = ln.split("|")
        out[name] = (why, rule, same)
    return out


def test_the_helper_names_the_rule_that_refused(rules):
    assert rules["ok"] == ("ok", "", "same")
    want = {
        "out400": ("bad_uv_tables", "kA>0 outside 410-550 nm at 400 nm (kA=0.0001, kD=0.00016)"),
        "kd0": ("bad_uv_tables", "kD<=0 where kA>0 at 430 nm (kA=0.000125, kD=0)"),
        "kdstray": ("bad_uv_tables", "kD!=0 where kA==0 at 390 nm (kA=0, kD=1e-05)"),
        "nan": ("bad_uv_tables", "non-finite kA at 420 nm"),
        "neg": ("bad_uv_tables", "negative kD at 450 nm (kA=0.000135, kD=-1e-05)"),
        "zero": ("no_uv_tables", "kA==0 at every band"),
        "notile": ("no_dual_calibration", "no UV reading of the tile"),
        # several faults: the first band in the helper's order decides, and above
        # 550 nm (outside the event's 18 values) the rule names the values itself
        "zerostray": ("bad_uv_tables", "kD!=0 where kA==0 at 390 nm (kA=0, kD=1e-05)"),
        "outneg": ("bad_uv_tables", "kA>0 outside 410-550 nm at 400 nm (kA=0.0001, kD=0.00016)"),
        "kd0nan": ("bad_uv_tables", "kD<=0 where kA>0 at 430 nm (kA=0.000125, kD=0)"),
        "strayout": ("bad_uv_tables", "kD!=0 where kA==0 at 390 nm (kA=0, kD=1e-05)"),
        "out630": ("bad_uv_tables", "kA>0 outside 410-550 nm at 630 nm (kA=0.00025, kD=0.0003)"),
        "negneg": ("bad_uv_tables", "negative kA at 410 nm (kA=-1e-06, kD=0.000184)"),
    }
    for name, (why, rule) in want.items():
        assert rules[name] == (why, rule, "same"), (name, rules[name])
    why, rule, same = rules["dark"]
    assert why == "uv_tile_dark" and same == "same"
    assert re.fullmatch(r"Te mean [0-9.e+-]+ at 380-410 nm below 100", rule), rule


def test_the_rules_themselves_are_unchanged(rules):
    """Every case refuses with the same id cq_dual_check gave before this round
    (the words are new, the decisions are not)."""
    assert {k: v[0] for k, v in rules.items()} == {
        "ok": "ok", "out400": "bad_uv_tables", "kd0": "bad_uv_tables",
        "kdstray": "bad_uv_tables", "nan": "bad_uv_tables", "neg": "bad_uv_tables",
        "zero": "no_uv_tables", "dark": "uv_tile_dark", "notile": "no_dual_calibration",
        "zerostray": "bad_uv_tables", "outneg": "bad_uv_tables", "kd0nan": "bad_uv_tables",
        "strayout": "bad_uv_tables", "out630": "bad_uv_tables", "negneg": "bad_uv_tables"}


def test_the_python_twin_gives_the_same_words(rules):
    from workflow.dual_scan import model
    from workflow.dual_scan.reasons import DualScanRefused
    wl = model.WAVELENGTHS
    base_a = np.where((wl >= 410) & (wl <= 550), 1.0e-4 * (1.0 + 0.05 * np.arange(36)), 0.0)
    base_d = 1.6 * base_a

    def case(name):
        a, d = base_a.copy(), base_d.copy()
        if name == "out400":
            a[2], d[2] = 1.0e-4, 1.6e-4
        elif name == "kd0":
            d[5] = 0.0
        elif name == "kdstray":
            d[1] = 1.0e-5
        elif name == "nan":
            a[4] = np.nan
        elif name == "neg":
            d[7] = -1.0e-5
        elif name == "zero":
            a[:] = 0.0
            d[:] = 0.0
        elif name == "zerostray":
            a[:] = 0.0
            d[:] = 0.0
            d[1] = 1.0e-5
        elif name == "outneg":
            a[2], d[2] = 1.0e-4, 1.6e-4
            d[7] = -1.0e-5
        elif name == "kd0nan":
            d[5] = 0.0
            a[9] = np.nan
        elif name == "strayout":
            d[1] = 1.0e-5
            a[20], d[20] = 1.0e-4, 1.0e-4
        elif name == "out630":
            a[25], d[25] = 2.5e-4, 3.0e-4
        elif name == "negneg":
            d[6] = -2.0e-5
            a[3] = -1.0e-6
        return a, d

    model.UVTables.from_values(*case("ok"))
    for name in ("out400", "kd0", "kdstray", "nan", "neg", "zero", "zerostray", "outneg",
                 "kd0nan", "strayout", "out630", "negneg"):
        with pytest.raises(DualScanRefused) as e:
            model.UVTables.from_values(*case(name))
        assert (e.value.reason, e.value.detail) == rules[name][:2], name


# ------------------------------------------------- (b) the event

_DETAIL_MAIN = r"""
#include <math.h>
#include <stdio.h>
#include <string.h>
#include "chromiq_dualscan.h"
static cq_dual_cal cal;
static void show(int ok) {
	char buf[1600];
	const char *why = cq_dual_check(&cal);
	cq_dual_cal_detail(&cal, why, buf, sizeof(buf));
	printf("{\"event\":\"dual_calibration\",\"ok\":%s,\"why\":\"%s\"%s}\n",
	       ok ? "true" : "false", why ? why : "", buf);
}
int main(void) {
	int j;
	memset(&cal, 0, sizeof(cal));
	cal.nb = CQ_DUAL_NB; cal.wl_short = 380.0; cal.wl_long = 730.0;
	cal.have_uv_tile = 1;
	for (j = 0; j < CQ_DUAL_NB; j++) {
		cal.W[j] = 1.0; cal.T[j] = 0.01; cal.E[j] = 2.0e4;
		if (j >= 2 && j <= 17) { cal.kA[j] = 1.0e-4 * (1.0 + 0.05 * j); cal.kD[j] = 1.6 * cal.kA[j]; }
	}
	show(0);
	cal.kA[2] = cal.kD[2] = 0.0;
	cal.kD[9] = NAN;
	show(0);
	cal.kD[9] = 1.6 * cal.kA[9];
	for (j = 0; j < CQ_DUAL_NB; j++) cal.T[j] = 1.0e-6;
	show(0);
	for (j = 0; j < CQ_DUAL_NB; j++) cal.T[j] = 0.01;
	show(1);
	return 0;
}
"""


@pytest.fixture(scope="module")
def events(tmp_path_factory) -> "list[dict]":
    """The event detail as the helper writes it (chromiq_dualscan.c cq_dual_cal_detail, the
    one function the hand path's dual_calibration and the table's tdual_calibration call)."""
    tmp = tmp_path_factory.mktemp("detail")
    exe = _build(tmp, "detail", _DETAIL_MAIN, str(HELPER / "chromiq_dualscan.c"))
    return [json.loads(ln) for ln in _run(exe).splitlines() if ln.strip()]


def test_the_event_names_the_rule_and_the_18_values(events):
    ev = events[0]
    assert ev["why"] == "bad_uv_tables"
    assert ev["rule"] == "kA>0 outside 410-550 nm at 400 nm (kA=0.00011, kD=0.000176)"
    assert ev["tables_nm"] == list(range(380, 551, 10))
    assert len(ev["kA"]) == len(ev["kD"]) == 18
    assert ev["kA"][:2] == [0, 0] and ev["kA"][2] == pytest.approx(1.1e-4, rel=1e-9)
    assert ev["kD"][17] == pytest.approx(1.6e-4 * (1.0 + 0.05 * 17), rel=1e-9)


def test_a_non_finite_value_is_null_and_the_line_stays_json(events):
    ev = events[1]
    assert ev["rule"] == "non-finite kD at 470 nm"
    assert ev["kD"][9] is None and len(ev["kD"]) == 18


def test_other_reasons_carry_the_rule_only_and_a_good_one_nothing(events):
    dark, good = events[2], events[3]
    assert dark["why"] == "uv_tile_dark" and dark["rule"].startswith("Te mean ")
    assert "kA" not in dark and "kD" not in dark
    assert set(good) == {"event", "ok", "why"}


def test_no_identifier_of_the_instrument_is_in_the_event(events):
    for ev in events:
        text = json.dumps(ev).lower()
        for word in ("serial", "s/n", "unit", "chip", "id\""):
            assert word not in text, (word, ev)
    src = _code((HELPER / "chromiq_dualscan.c").read_text(encoding="utf-8"))
    fn = _fn(src, "void cq_dual_cal_detail(const cq_dual_cal *c, const char *why, char *buf, size_t n) {")
    assert "serial" not in fn.lower() and "i1pro2_cq_" not in fn


def test_both_dual_calibration_events_carry_the_detail():
    src = _dualdev()
    after = _fn(src, "static void cq_dd_after_cal(inst *p) {")
    assert "cq_dd_cal_detail(detail, sizeof(detail)" in after
    assert re.search(r'\\"driver\\":%d%s}",.*?ev, detail\);', after, re.S)
    start = _fn(src, "static const char *cq_dd_start(inst *it) {")
    assert "cq_dd_cal_detail(detail, sizeof(detail)" in start
    assert re.search(r'restore_detail\\":\\"%s\\"%s}",.*?rdet_esc, detail\);', start, re.S)


# ------------------------------------------------- (b) into chromiq.log

_EV = {"event": "dual_calibration", "ok": False, "why": "bad_uv_tables", "mode": "scan",
       "lamp_clocks": 139, "uv_clocks": 139, "volts": [1310, 1304], "driver": 0,
       "rule": "kA>0 outside 410-550 nm at 400 nm",
       "tables_nm": list(range(380, 551, 10)),
       "kA": [0, 0] + [round(1.0e-4 * (1 + 0.05 * j), 9) for j in range(2, 18)],
       "kD": [0, 0] + [round(1.6e-4 * (1 + 0.05 * j), 9) for j in range(2, 17)] + [None]}


class _Runner:
    def __init__(self):
        self.sent, self.is_running = [], True

    def write_stdin(self, text):
        self.sent.append(text)


def test_the_line_reaches_the_app_log_through_the_privacy_filter(qapp, tmp_path):
    """The event as the helper prints it, through the manager's own line
    handling, into a file written exactly as chromiq.log is (the same
    ScrubbingFormatter, DEBUG, on the root logger): which rule, and the 18 kA /
    kD values with their wavelengths, in one line."""
    from core.log_privacy import ScrubbingFormatter
    from workflow.measure_manager import MeasureManager
    m = MeasureManager(_Runner())
    m._engine_active = True
    path = tmp_path / "chromiq.log"
    fh = logging.FileHandler(path, encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(ScrubbingFormatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    root = logging.getLogger()
    old = root.level
    root.addHandler(fh)
    root.setLevel(logging.DEBUG)
    try:
        m._handle_engine_line(json.dumps(_EV), lambda _l: None)
    finally:
        root.removeHandler(fh)
        root.setLevel(old)
        fh.close()
    text = path.read_text(encoding="utf-8")
    lines = [ln for ln in text.splitlines() if "dual factory tables:" in ln]
    assert len(lines) == 1, text[-3000:]
    ln = lines[0]
    assert "why=bad_uv_tables" in ln
    assert 'rule="kA>0 outside 410-550 nm at 400 nm"' in ln
    ka = re.search(r" kA=(\S+)", ln).group(1).split(",")
    kd = re.search(r" kD=(\S+)", ln).group(1).split(",")
    assert len(ka) == len(kd) == 18
    assert ka[0] == "380:0" and ka[2] == "400:0.00011" and ka[17].startswith("550:")
    assert kd[17] == "550:nan"
    assert "[18 items]" not in ln
    # the event's own line is still there, without the lists
    assert re.search(r"dual calibration: ok=off why=bad_uv_tables .*rule=", text)
    assert "serial" not in ln.lower()


def test_the_app_never_copies_an_identifier_into_the_line(caplog):
    """Only the rule and the values are read, so an identifier the event might
    ever carry cannot reach the line."""
    from workflow.measure_manager import _log_dual_factory_tables
    ev = dict(_EV, serial="1234567", name="My i1Pro 2")
    with caplog.at_level(logging.INFO, logger="chromiq.events"):
        _log_dual_factory_tables(ev)
    got = [r.getMessage() for r in caplog.records if "dual factory tables" in r.getMessage()]
    assert len(got) == 1
    assert "1234567" not in got[0] and "My i1Pro" not in got[0]
    with caplog.at_level(logging.INFO, logger="chromiq.events"):
        caplog.clear()
        _log_dual_factory_tables(dict(_EV, ok=True))
        _log_dual_factory_tables({"event": "dual_calibration", "ok": False, "why": "uv_tile_dark"})
    assert not [r for r in caplog.records if "dual factory tables" in r.getMessage()]


# ------------------------------------------------- (a) the app's texts

def _fake(tmp_path):
    from tests.test_i1pro2_dual_scan_ui_fix import _fake as fake_tab
    from ui.tabs.tab_measure import TabMeasure
    fake, logged, notices, _f = fake_tab(tmp_path)
    TabMeasure._dual_reset(fake)
    TabMeasure._on_dual_session(fake, {"active": True, "dual": True,
                                       "scale": 1.156, "chosen": "M2"})
    return fake, logged, notices


def _says_calibrate(text: str) -> bool:
    low = text.lower()
    return ("calibrate again" in low or "calibrate button" in low
            or "after a new calibration" in low or "calibrate now" in low)


def test_calibration_complete_never_asks_for_a_calibration_for_the_factory_tables(
        qapp, tmp_path):
    from ui.tabs.tab_measure import TabMeasure
    for why in ("bad_uv_tables", "no_uv_tables", "bad_values"):
        fake, logged, _n = _fake(tmp_path / why)
        TabMeasure._on_dual_calibration(fake, dict(_EV, why=why))
        title, body = TabMeasure._dual_calibration_parts(fake)
        assert (title, body) == M.M_DUAL_CAL_CANNOT.render(reason=D.reason_sentence(why))
        assert not _says_calibrate(title + " " + body), (why, body)


def test_calibration_complete_still_asks_for_the_curable_reasons(qapp, tmp_path):
    from ui.tabs.tab_measure import TabMeasure
    for why in ("uv_tile_dark", "no_dual_calibration"):
        fake, *_ = _fake(tmp_path / why)
        TabMeasure._on_dual_calibration(fake, {"ok": False, "why": why})
        assert TabMeasure._dual_calibration_parts(fake) == M.M_DUAL_CAL_REFUSED.render(
            reason=D.reason_sentence(why))


def test_the_strip_prompt_says_no_calibrate_again_for_the_factory_tables(qapp, tmp_path):
    from ui.tabs.tab_measure import TabMeasure
    fake, logged, _n = _fake(tmp_path / "bad")
    TabMeasure._on_dual_calibration(fake, dict(_EV))
    TabMeasure._dual_pass_one(fake, "A")
    shown = " ".join(t + " " + b for t, b in fake.__dict__.get("prompts", []))
    shown += " ".join(logged)
    assert not _says_calibrate(shown), shown
    assert M.M_DUAL_PASS_ONE_NO_CAL.render(strip="A")[0] not in shown
    assert M.M_DUAL_PASS_ONE.render(strip="A")[0] not in shown, "no second pass is asked for"
    # a curable reason: unchanged
    fake, logged, _n = _fake(tmp_path / "dark")
    TabMeasure._on_dual_calibration(fake, {"ok": False, "why": "uv_tile_dark"})
    TabMeasure._dual_pass_one(fake, "A")
    assert fake.prompts[-1] == M.M_DUAL_PASS_ONE_NO_CAL.render(strip="A")


def test_the_ending_for_the_factory_tables_offers_no_calibration(qapp, tmp_path):
    from ui.tabs.tab_measure import TabMeasure
    fake, logged, notices = _fake(tmp_path / "bad")
    fake._manager._dual_end_kept = True
    TabMeasure._on_dual_ended(fake, "dual_bad_uv_tables")
    title, body = M.M_DUAL_ENDED_INSTRUMENT.render(reason=D.reason_sentence("bad_uv_tables"))
    assert fake._dual_ended_text == f"{title}. {body}"
    assert not _says_calibrate(fake._dual_ended_text)
    # another end keeps M-DUAL-ENDED-KEPT
    fake, logged, notices = _fake(tmp_path / "ruler")
    fake._manager._dual_end_kept = True
    TabMeasure._on_dual_ended(fake, "dual_dual_needs_ruler")
    title, body = M.M_DUAL_ENDED_KEPT.render(reason=D.reason_sentence("dual_needs_ruler"))
    assert fake._dual_ended_text == f"{title}. {body}"


def test_a_value_that_is_not_a_number_ends_without_a_later_promise(qapp, tmp_path):
    """Review of 2026-12-18, item 3: section 11 counts bad_values among the reasons a
    calibration cannot mend and Calibration Complete says M1 / M2 stop, so the ending makes
    no promise of them through Continue Measurement either (M-DUAL-ENDED-KEPT did)."""
    from ui.tabs.tab_measure import TabMeasure
    fake, logged, notices = _fake(tmp_path / "values")
    fake._manager._dual_end_kept = True
    TabMeasure._on_dual_ended(fake, "dual_bad_values")
    title, body = M.M_DUAL_ENDED_VALUES.render(reason=D.reason_sentence("bad_values"))
    assert fake._dual_ended_text == f"{title}. {body}"
    assert not _says_calibrate(fake._dual_ended_text)
    assert "Continue Measurement" not in fake._dual_ended_text
    # an instrument without what the dual scan needs: the instrument's own ending
    fake, logged, notices = _fake(tmp_path / "na")
    fake._manager._dual_end_kept = True
    TabMeasure._on_dual_ended(fake, "dual_not_available")
    title, body = M.M_DUAL_ENDED_INSTRUMENT.render(reason=D.reason_sentence("not_available"))
    assert fake._dual_ended_text == f"{title}. {body}"
    # a record NOT kept: M-DUAL-ENDED as before (it promises nothing)
    fake, logged, notices = _fake(tmp_path / "lost")
    fake._manager._dual_end_kept = False
    TabMeasure._on_dual_ended(fake, "dual_bad_values")
    title, body = M.M_DUAL_ENDED.render(reason=D.reason_sentence("bad_values"))
    assert fake._dual_ended_text == f"{title}. {body}"


# ------------------------------------------------- review item 1: the note before START

def _note_fake(tmp_path, resume: bool, settings=None, record=None, dual=True):
    from tests.test_dual_final_fix_4349 import _fake as fake49, _on, _run, _ti3
    from core.file_manager import Run
    from ui.tabs.tab_measure import TabMeasure
    from workflow.dual_scan.record import PassRecord
    main = _ti3(_run(tmp_path), ["A1", "B1"], dual=dual)
    if record:
        rec = PassRecord(["A", "B"])
        for strip in ("A", "B"):
            rec.helper_lamp_only(strip, record)
        rec.save(Run.dual_pass_record(main))
    sett = _on()
    sett.update(settings or {})
    f = fake49(main, resume, sett)
    f._dual_run_cannot = lambda: TabMeasure._dual_run_cannot(f)
    return f


@pytest.mark.parametrize("resume", [True, False])
@pytest.mark.parametrize("why", ["bad_uv_tables", "no_uv_tables", "bad_values"])
def test_the_note_before_start_promises_no_m1_m2_after_such_an_end(
        tmp_path, qapp, resume, why):
    """Rouli16's case: every strip M0 only, its pass record says bad_uv_tables. The fill note
    (M-DUAL-CONTINUE-FILL-ALL / M-DUAL-FILL-OFFER-ALL) said Continue Measurement gives the
    whole measurement M1 and M2; now the honest M-DUAL-LAST-CANNOT."""
    from ui.tabs.tab_measure import TabMeasure
    f = _note_fake(tmp_path, resume, record=why)
    fill = TabMeasure._fill_note_text(f)
    assert fill[0], "the strips-to-complete note would come"
    kind, title, body = TabMeasure._dual_fill_note(f, fill)
    assert (title, body) == M.M_DUAL_LAST_CANNOT.render(reason=D.reason_sentence(why))
    assert kind == "cannot:last_" + why
    assert "Continue Measurement" not in body and not _says_calibrate(body)


def test_the_kept_factory_reason_counts_without_a_record(tmp_path, qapp):
    from ui.tabs.tab_measure import TabMeasure
    f = _note_fake(tmp_path, True, settings={TabMeasure._DUAL_LAST_KEY: "bad_uv_tables"})
    kind, title, body = TabMeasure._dual_fill_note(f, TabMeasure._fill_note_text(f))
    assert (title, body) == M.M_DUAL_LAST_CANNOT.render(
        reason=D.reason_sentence("bad_uv_tables"))


@pytest.mark.parametrize("record,last", [
    ("uv_tile_dark", ""), ("dual_needs_ruler", ""), ("", ""), ("", "uv_tile_dark")])
def test_a_curable_end_keeps_the_fill_note(tmp_path, qapp, record, last):
    """A reason a calibration (or a new reading) can mend: the note is the one before."""
    from ui.tabs.tab_measure import TabMeasure
    f = _note_fake(tmp_path, True, record=record,
                   settings={TabMeasure._DUAL_LAST_KEY: last} if last else None)
    fill = TabMeasure._fill_note_text(f)
    assert fill[0]
    assert TabMeasure._dual_fill_note(f, fill) == ("",) + tuple(fill)


def test_an_i1pro3_measurement_keeps_its_own_note(tmp_path, qapp):
    from ui.tabs.tab_measure import TabMeasure
    f = _note_fake(tmp_path, True, dual=False,
                   settings={TabMeasure._DUAL_LAST_KEY: "bad_uv_tables"})
    assert TabMeasure._dual_run_cannot(f) == ""


def test_every_fill_note_before_start_goes_through_the_check():
    import inspect
    from ui.tabs.tab_measure import TabMeasure
    src = inspect.getsource(TabMeasure._dual_note_now)
    # two fill notes of an ordinary read stay as they are (nobody asked for a dual scan, or an
    # i1Pro 3 takes M1 / M2 by itself); every other one goes through the check
    src = src[src.index("start = self._start_button_name()"):]
    assert src.count('return ("",) + tuple(fill)') == 1
    assert 'plan.why_not == "other_instrument" and not always' in src
    assert src.count("self._dual_fill_note(fill)") == 3


# ------------------------------------------------- review item 2: the i1iO table

def test_the_table_asks_for_a_calibration_only_when_one_can_help(qapp):
    from ui.i1io_table_window import reason_text
    for why in ("bad_uv_tables", "no_uv_tables", "bad_values", "dual_not_available"):
        text = reason_text("dual_calibration_failed", {"why": why})
        assert "calibrate again;" not in text.lower(), (why, text)
        assert "Calibrating again does not help here" in text
        assert D.reason_sentence(why) in text
        assert "\u2014" not in text
    for why in ("no_dual_calibration", "uv_tile_dark", "calibration_mismatch"):
        text = reason_text("dual_calibration_failed", {"why": why})
        assert "Please calibrate again" in text, (why, text)


def test_the_table_raises_with_the_helper_reason():
    src = (ROOT / "workflow" / "i1io" / "table" / "job.py").read_text(encoding="utf-8")
    raises = re.findall(r'raise StageFailed\("dual_calibration_failed",\s*why=[^\n]*', src)
    assert len(raises) == 2 and all('.get("why")' in r for r in raises), raises


def test_the_table_helper_event_names_the_rule_and_the_values():
    src = _code((HELPER / "chromiq_tablescan.c").read_text(encoding="utf-8"))
    fn = _fn(src, "static void ts_dual_after_cal(inst *it) {")
    assert "cq_dual_cal_detail(&ts_dd.cal, why, detail, sizeof(detail));" in fn
    assert re.search(r'\\"kept\\":%s%s}",.*?kept \? "true" : "false", detail\);', fn, re.S)
    for word in ("serial", "i1pro2_cq_serial"):
        assert word not in fn.lower()


def test_the_table_reader_writes_the_refusal_into_the_app_log(caplog):
    from workflow.i1io.table.reader import _Proc
    seen = []
    proc = _Proc.__new__(_Proc)
    proc.log = lambda kind, text: seen.append((kind, text))
    ev = dict(_EV, event="tdual_calibration", serial="1234567")
    with caplog.at_level(logging.INFO, logger="chromiq.events"):
        _Proc._dual_refused(proc, ev)
    msgs = [r.getMessage() for r in caplog.records]
    refused = [m for m in msgs if "i1pro2 dual calibration refused" in m]
    tables = [m for m in msgs if "dual factory tables" in m]
    assert len(refused) == 1 and "where=table" in refused[0] and "why=bad_uv_tables" in refused[0]
    assert 'rule="kA>0 outside 410-550 nm at 400 nm"' in refused[0]
    assert len(tables) == 1 and "where=table" in tables[0] and " kA=380:0," in tables[0]
    assert seen == [("DATA", "dual calibration refused: bad_uv_tables "
                             "(kA>0 outside 410-550 nm at 400 nm)")]
    assert not [m for m in msgs if "1234567" in m]


def test_the_new_texts_ask_for_nothing_a_calibration_cannot_give():
    for msg in (M.M_DUAL_CAL_CANNOT, M.M_DUAL_ENDED_INSTRUMENT, M.M_DUAL_ENDED_VALUES):
        title, body = msg.render(reason="R")
        assert not _says_calibrate(title + " " + body)
        assert "\u2014" not in title + body
        assert not msg.approved


# ------------------------------------------------- the simulated helper follows the helper

def test_the_simulation_keeps_the_first_strip_for_refused_factory_tables(tmp_path, monkeypatch):
    from tests.test_i1pro2_dual_scan_ui import _sim_events
    monkeypatch.setenv("CHROMIQ_DUAL_SIM_CAL", "badtables")

    def script(s):
        s.wait_event("strip_ready", timeout=10)
        j = s.event_index()
        s.send(cmd="swipe")
        s.wait_event("strip_read", after=j)
        s.wait_event("strip_ready", after=j)
        k = s.event_index()
        s.send(cmd="done")
        s.wait_event("unread_confirm", after=k)
        s.send(cmd="yes")
        s.wait_event("done", timeout=10)
        s.finish()

    s, *_ = _sim_events(tmp_path, monkeypatch, script)
    assert not [e for e in s.events if e.get("event") == "dual_pass"]
    results = [e for e in s.events if e.get("event") == "dual_pass_result"]
    assert [(r["ok"], r["why"], r["calibrate"]) for r in results] == [
        (False, "bad_uv_tables", False)]
    ends = [e for e in s.events if e.get("event") == "conditions" and not e.get("active")]
    assert [e["why"] for e in ends] == ["dual_bad_uv_tables"]
    assert not [e for e in s.events if e.get("event") == "error"], "no misread"


# ------------------------------------------------- Build Profile's explanation (coordinator, 18 Dec)

def _bp_main(tmp_path, record, *, dual=True, pair=False, gaps=("B", "C")):
    from tests.test_dual_final_fix_4349 import _partial_pair, _run, _ti3
    from core.file_manager import Run
    from workflow.dual_scan.record import PassRecord
    main = _ti3(_run(tmp_path), ["A1", "B1", "C1"], dual=dual)
    if pair:
        _partial_pair(main, [f"{s}1" for s in "ABC" if s not in gaps])
    if record:
        rec = PassRecord(["A", "B", "C"])
        for strip in gaps:
            rec.helper_lamp_only(strip, record)
        rec.save(Run.dual_pass_record(main))
    return main


_ONE_OR_MORE = [(("C",), "strip C"), (("B", "C"), "strips B, C")]


@pytest.mark.parametrize("gaps,named", _ONE_OR_MORE)
@pytest.mark.parametrize("why", ["bad_uv_tables", "no_uv_tables", "not_available"])
def test_build_profile_says_nothing_changes_an_instrument_end(tmp_path, why, gaps, named):
    """Build Profile's "why no M1 / M2" (i1pro3_conditions.no_file_reason) said Continue
    Measurement takes you back to the strips for a reading with both passes, also after the
    factory tables were refused. For the instrument's own reasons (nothing changes them) it now
    says the reason and that the profile can only be made from M0, with no Continue sentence."""
    from core.i18n import tr
    from workflow import i1pro3_conditions as ic
    text = ic.no_file_reason(_bp_main(tmp_path, why, pair=True, gaps=gaps))
    assert text == tr(
        "M1 and M2 are missing from {strips}, read with M0 only, because the "
        "dual scan stopped during the measurement: {reason} The profile of this "
        "measurement can only be made from M0.").format(
            strips=named, reason=D.reason_sentence(why))
    assert "Continue Measurement" not in text and "tries" not in text
    assert "these strips" not in text and not _says_calibrate(text)


@pytest.mark.parametrize("gaps,named", _ONE_OR_MORE)
@pytest.mark.parametrize("pair", [False, True])
def test_build_profile_for_a_value_that_is_not_a_number_tries_again(tmp_path, gaps, named, pair):
    from workflow import i1pro3_conditions as ic
    text = ic.no_file_reason(_bp_main(tmp_path, "bad_values", gaps=gaps, pair=pair))
    # without any pair kept every strip has M0 only (i1pro3_conditions.m0_only_locs)
    named = named if pair else "strips A, B, C"
    assert f"missing from {named}," in text and D.reason_sentence("bad_values") in text
    assert "Continue Measurement calibrates and tries the dual scan again" in text
    assert "M0 stays the only condition there" in text
    assert "takes you back" not in text and "these strips" not in text


def test_build_profile_texts_fit_one_strip_or_several_in_every_language():
    """The translations name {strips} in a way that reads for one strip or several (the
    translation challenge of 2026-12-18, K8): same placeholders, no em dash, the old key gone."""
    import json
    from string import Formatter
    keys = {
        "M1 and M2 are missing from {strips}, read with M0 only, because the dual scan stopped "
        "during the measurement: {reason} Continue Measurement calibrates and tries the dual "
        "scan again, and if the same happens, M0 stays the only condition there. Until then "
        "the profile of this measurement can only be made from M0.",
        "M1 and M2 are missing from {strips}, read with M0 only, because the dual scan stopped "
        "during the measurement: {reason} The profile of this measurement can only be made "
        "from M0."}
    old = ("M1 and M2 are missing from {strips}, read with M0 only, because the dual scan "
           "stopped during the measurement: {reason} Continue Measurement tries the dual scan "
           "again with its own calibration, and if the same happens, these strips stay M0 only. "
           "Until then this measurement can be built from M0 only.")
    src = (ROOT / "workflow" / "i1pro3_conditions.py").read_text(encoding="utf-8")
    flat = re.sub(r'"\s*\n\s*"', "", src)
    for k in keys:
        assert k in flat, k[:60]
    for f in sorted((ROOT / "data" / "i18n").glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        if "@language_name" not in d:
            continue
        assert old not in d, f.name
        for k in keys:
            v = d[k]
            assert sorted(x[1] for x in Formatter().parse(v) if x[1]) == ["reason", "strips"]
            assert "\u2014" not in v
    ja = json.loads((ROOT / "data" / "i18n" / "ja.json").read_text(encoding="utf-8"))
    for k in keys:
        assert ja[k].count("ため") == 1 and "独自" not in ja[k]


@pytest.mark.parametrize("record", ["", "dual_needs_ruler", "uv_tile_dark"])
def test_build_profile_keeps_its_promise_for_the_other_ends(tmp_path, record):
    from workflow import i1pro3_conditions as ic
    text = ic.no_file_reason(_bp_main(tmp_path / "p", record, pair=True, gaps=("C",)))
    assert "Continue Measurement" in text and "takes you back" in text
    text = ic.no_file_reason(_bp_main(tmp_path / "n", record))
    assert "To add them" in text and "takes you back" in text


def test_build_profile_for_the_i1pro3_is_unchanged(tmp_path):
    from workflow import i1pro3_conditions as ic
    text = ic.no_file_reason(_bp_main(tmp_path, "", dual=False, pair=True))
    assert "all three conditions" in text and "takes you back" in text
