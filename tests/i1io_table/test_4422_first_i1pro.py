"""4.3.122: a first i1Pro (Rev A to D) in the arm of an i1iO 2.

It is read patch by patch and M0 only, whatever START asked for; its colour standard is GMDI,
and the table's stored white tile values (XRGA) are brought into it before they are used; its
readings are never put together with another instrument's; anything that is neither of the two
instruments is refused as before. Nothing new goes to the table: the lines of such a sitting are
those of a patch by patch sitting with an i1Pro 2."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from tests.i1io_table import job_harness as H
from tests.i1io_table import reader_sim as RS
from tests.i1io_table.test_4350_refine_aims_every_page import _two_pages
from tests.i1io_table.test_dual_table import dual_setup
from tests.i1io_table.test_job_ending import job_on, project, small_sheet
from tests.i1io_table.test_job_reading import read_page, ready_to_read
from tests.i1io_table.test_job_safety import shaped_sheet
from workflow.i1io.table import calstd as cs
from workflow.i1io.table import instrument as ins
from workflow.i1io.table import job as J
from workflow.i1io.table import measurement as ms
from workflow.i1io.table import reuse_aims as ra
from workflow.i1io.table import spot as sp

ROOT = Path(__file__).resolve().parents[2]
SPOT = ["-v", "-c", "1", "-p", "chart"]
STRIP = ["-v", "-c", "1", "chart"]
TILE = tuple(round(0.84 + 0.0008 * k, 4) for k in range(36))
SECOND = "20261223-120000"


@pytest.fixture(autouse=True)
def _no_kept_aims():
    ra.put(None)
    yield
    ra.put(None)


def _job(tmp_path, instrument="i1pro", args=SPOT, sheet=None, run=None, stamp=RS.STAMP,
         dual=False, stored=True, tile=TILE, faults=None, **kw):
    if run is None:
        run = project(tmp_path)[1]
    job, sim, helper, p = job_on(run, tmp_path, sheet=sheet, stamp=stamp, faults=faults, **kw)
    helper.instrument = instrument
    sim.stored_tile = tile
    job.stored_tile_white = stored
    if dual:
        job.dual = dual_setup("M1")
    rep = job.set_options(args)
    assert rep.ok, (rep.reason, rep.detail)
    return job, sim, helper, run, p


def _saved(job, run) -> str:
    r = job.save()
    assert r.ok, (r.reason, r.detail)
    return Path(run.measurement_ti3).read_text(encoding="utf-8")


def _moves(sim):
    return [ln for ln in sim.received if ln[1:3] in ("m0", "m1", "m2", "i0", "i1")]


def _word(text, key):
    m = re.search(rf'^{key}\s+"([^"]*)"', text, re.M)
    return m.group(1) if m else None


# ---- which instrument --------------------------------------------------------------------------

def test_only_the_two_instruments_have_a_key():
    assert sp.instrument_key("X-Rite i1 Pro 2") == "i1pro2"
    assert sp.instrument_key("GretagMacbeth i1 Pro") == "i1pro"
    for other in ("X-Rite i1 Pro 3", "X-Rite ColorMunki", "GretagMacbeth i1 Monitor", "", None,
                  "i1 Pro", "X-Rite i1 Pro 2 "):
        assert sp.instrument_key(other) is None


def test_the_names_are_argyllcms_own():
    src = (ROOT / "native/instlib/insttypes.c").read_text(encoding="utf-8", errors="replace")
    for name in (sp.I1PRO2_MODEL, *sp.I1PRO_MODELS):
        assert f'"{name}"' in src


# ---- a sitting ---------------------------------------------------------------------------------

@pytest.mark.parametrize("args,dual,dropped", [
    (SPOT, False, ()), (STRIP, False, ()), (SPOT, True, ("dual",)), (STRIP, True, ("dual",))])
def test_every_start_is_m0_only(tmp_path, args, dual, dropped):
    sheet = shaped_sheet([6, 6], along=10.6, across=10.0, w=210.0, h=297.0)
    seen = []
    job, sim, helper, run, p = _job(tmp_path, args=args, dual=dual, sheet=sheet)
    job.on_progress = seen.append
    ready_to_read(job, p)
    assert job.first_i1pro and job.dual is None
    assert job.row_trial == ("place" if args == STRIP else None)
    assert job.first_i1pro_dropped == dropped
    assert [e["dropped"] for e in seen if e["event"] == "first_i1pro"] == [list(dropped)]
    assert all(r.ok for r in read_page(job, p))
    # patch by patch chosen: no strip reader was ever started
    assert bool(helper.scans) is (args == STRIP)
    assert any(ln[1:3] == "m2" for ln in sim.received) is (args == STRIP)
    text = _saved(job, run)
    assert _word(text, "TARGET_INSTRUMENT") == "GretagMacbeth i1 Pro"
    assert _word(text, "DEVCALSTD") == "GMDI"
    assert not list(Path(run.dir).rglob("*M1*.ti3")) and "CHROMIQ_DUAL" not in text


def test_the_table_gets_the_lines_of_a_patch_by_patch_sitting(tmp_path):
    lines = {}
    from workflow.i1io.table.reach import MemoryReachStore
    off = MemoryReachStore(H.REACH_LIKE_4348)   # whole rows chosen, but they did not work earlier
    off.set_rows_state("i1pro", "off", J.ROW_TRIAL_WAY)
    for kind, args, store in (("i1pro2", SPOT, None), ("i1pro", SPOT, None),
                              ("i1pro", STRIP, off)):
        job, sim, helper, run, p = _job(tmp_path / f"{kind}{len(args)}", instrument=kind,
                                        args=args, reach_store=store)
        ready_to_read(job, p)
        read_page(job, p)
        p.drive(job.home())
        lines[kind, len(args)] = list(sim.received)
    a, b, c = lines.values()
    assert a == b == c


@pytest.mark.parametrize("fault,reason", [("wrong_model", "wrong_instrument"),
                                          ("no_model", "instrument_not_reported")])
def test_another_instrument_is_refused_before_anything_is_aimed(tmp_path, fault, reason):
    job, sim, helper, run, p = _job(tmp_path, faults={"open": fault})
    assert p.drive(job.open()).ok
    n = len(_moves(sim))
    r = p.drive(job.calibrate())
    assert not r.ok and r.reason == reason
    assert len(_moves(sim)) == n and job.instrument_key is None


@pytest.mark.parametrize("first,then", [("i1pro", "i1pro2"), ("i1pro2", "i1pro")])
def test_a_swapped_instrument_is_refused_and_reads_nothing(tmp_path, first, then):
    job, sim, helper, run, p = _job(tmp_path, instrument=first)
    ready_to_read(job, p)
    helper.instrument_from[len(helper.started) + 1] = then
    reads = helper.reads
    p.script[J.Confirm.ROW_FAILED] = "stop"
    r = p.drive(job.read_row())
    assert not r.ok and helper.reads == reads
    assert "instrument_changed" in "\n".join(job.diag.lines) or r.reason == "instrument_changed"


def test_several_pages(tmp_path):
    job, sim, helper, run, p = _job(tmp_path, args=STRIP, sheet=_two_pages())
    ready_to_read(job, p)
    assert all(r.ok for r in read_page(job, p))
    assert p.drive(job.home()).ok and job.next_page().ok
    assert p.drive(job.align()).ok
    assert all(r.ok for r in read_page(job, p))
    text = _saved(job, run)
    n = sum(len(st["patches"]) for pg in job.sheet["pages"] for st in pg["strips"])
    assert _word(text, "DEVCALSTD") == "GMDI" and f"NUMBER_OF_SETS {n}" in text


# ---- the colour standard -----------------------------------------------------------------------

def test_the_equations_are_argyllcms_own():
    src = (ROOT / "native/instlib/xrga.c").read_text(encoding="utf-8", errors="replace")
    num = r"\{\s*(-?[\d.]+),\s*(-?[\d.]+),\s*(-?[\d.]+)\s*\}"
    c = [tuple(float(v) for v in m) for m in re.findall(num, src)]
    for pair, eq in cs.EQUATIONS.items():
        assert eq in c, (pair, eq)


def test_a_conversion_there_and_back_is_the_same_spectrum():
    out = cs.convert(cs.convert(TILE, "XRGA", "GMDI"), "GMDI", "XRGA")
    assert out[1:-1] == pytest.approx(TILE[1:-1], abs=2e-4)
    assert cs.convert(TILE, "GMDI", "GMDI") == TILE
    with pytest.raises(ValueError):
        cs.convert(TILE, "XRGA", None)


@pytest.mark.parametrize("instrument,standard,extra", [
    ("i1pro", "GMDI", []), ("i1pro", "XRGA", ["-A", "A"]), ("i1pro", "XRDI", ["-A", "X"]),
    # 4.3.124: an i1Pro 2 read with -A
    ("i1pro2", "GMDI", ["-A", "G"]), ("i1pro2", "XRDI", ["-A", "X"])])
def test_the_saved_values_are_in_the_standard_the_file_declares(tmp_path, monkeypatch, instrument,
                                                                standard, extra):
    """A physical truth goes in (XRGA), read by an instrument in *standard* whose own white is
    off by its own error per band; what is saved must be the truth in *standard*."""
    from workflow.i1io.table import measurement as M
    truth = [0.1 + 0.6 / (1 + pow(2.718281828, -(w - 560) / 12)) for w in cs_wl()]
    error = [1.02 + 0.0004 * k for k in range(36)]

    def seen(x, y):
        true = TILE if y < 300 else truth
        return [v * e for v, e in zip(cs.convert(true, "XRGA", standard), error)]
    monkeypatch.setattr(RS, "spectrum_at", seen)
    job, sim, helper, run, p = _job(tmp_path, instrument, args=SPOT[:-1] + extra + ["chart"])
    ready_to_read(job, p)
    assert job.white_scale is not None
    assert all(r.ok for r in read_page(job, p))
    text = _saved(job, run)
    assert _word(text, "DEVCALSTD") == standard
    assert _word(text, M.WHITE_KEYWORD) == M.WHITE_STORED
    fields, rows, _t = M._rows_by_loc(Path(run.measurement_ti3))
    want = cs.convert(truth, "XRGA", standard)
    at = [i for i, f in enumerate(fields) if f.startswith("SPEC_")]
    for parts in rows.values():
        assert [float(parts[i]) / 100 for i in at] == pytest.approx(want, abs=3e-5)
    rec = json.loads((Path(job.diag.folder) / "white_scale.json").read_text(encoding="utf-8"))
    assert rec["used"] and rec["standard"] == standard


def cs_wl():
    return range(380, 731, 10)


def test_without_a_declared_standard_the_instruments_own_white_is_used(tmp_path):
    job, sim, helper, run, p = _job(tmp_path, faults={"no_calstd": True})
    assert p.drive(job.open()).ok
    r = p.drive(job.calibrate())
    assert r.ok and r.detail["stored_white"] == {"used": False,
                                                "why": "stored_white_standard_not_known"}
    assert p.drive(job.align()).ok
    read_page(job, p)
    text = _saved(job, run)
    assert _word(text, "DEVCALSTD") is None and ms.WHITE_KEYWORD not in text


@pytest.mark.parametrize("extra", [[], ["-A", "A"], ["-A", "N"]])
def test_the_i1pro2s_factors_are_the_stored_values_as_they_are(tmp_path, extra):
    job, sim, helper, run, p = _job(tmp_path, "i1pro2", args=SPOT[:-1] + extra + ["chart"])
    ready_to_read(job, p)
    want, _w = sp.stored_white_factors(TILE, job._tile_spectrum)
    assert job.white_scale == pytest.approx(want, abs=1e-6)
    rec = json.loads((Path(job.diag.folder) / "white_scale.json").read_text(encoding="utf-8"))
    assert "standard" not in rec


# ---- never mixed -------------------------------------------------------------------------------

def _first_sitting(tmp_path, instrument, skip="1-1"):
    job, sim, helper, run, p = _job(tmp_path, instrument=instrument,
                                    faults={"read_loc": {skip: "dies"}} if skip else None)
    p.script[J.Confirm.ROW_FAILED] = "skip"
    ready_to_read(job, p)
    read_page(job, p)
    _saved(job, run)
    job.close()
    return run


@pytest.mark.parametrize("first,then,mixes", [
    ("i1pro", "i1pro2", True), ("i1pro2", "i1pro", True),
    ("i1pro", "i1pro", False), ("i1pro2", "i1pro2", False)])
@pytest.mark.parametrize("what", ["continue", "refine"])
def test_continue_and_refine_only_with_the_same_instrument(tmp_path, first, then, mixes, what):
    run = _first_sitting(tmp_path, first, "1-1" if what == "continue" else None)
    before = Path(run.measurement_ti3).read_bytes()
    job, sim, helper, p = job_on(run, tmp_path / "b", stamp=SECOND)
    helper.instrument = then
    sim.stored_tile = TILE
    job.stored_tile_white = True
    locs = None if what == "continue" else ["1-1"]
    assert job.set_options(["-v", "-p", "-r", "chart"], only_locs=locs).ok
    assert p.drive(job.open()).ok
    n = len(_moves(sim))
    r = p.drive(job.calibrate())
    if mixes:
        assert not r.ok and r.reason == "built_on_another_instrument"
        assert len(_moves(sim)) == n and helper.calibrations <= 1 and helper.reads == 0
        assert Path(run.measurement_ti3).read_bytes() == before
        return
    assert r.ok, (r.reason, r.detail)
    assert p.drive(job.align()).ok
    read_page(job, p)
    text = _saved(job, run)
    assert _word(text, "DEVCALSTD") == ("GMDI" if first == "i1pro" else "XRGA")


@pytest.mark.parametrize("instrument,extra,differs", [
    ("i1pro", ["-A", "A"], (("GMDI",), "XRGA")), ("i1pro", [], None),
    ("i1pro2", ["-A", "G"], (("XRGA",), "GMDI")), ("i1pro2", [], None)])
def test_a_measurement_continued_in_another_colour_standard_says_so(tmp_path, instrument, extra,
                                                                    differs):
    """Nothing is converted, and the file then declares no standard; the readings go on."""
    run = _first_sitting(tmp_path, instrument)
    job, sim, helper, p = job_on(run, tmp_path / "b", stamp=SECOND)
    helper.instrument = instrument
    sim.stored_tile = TILE
    job.stored_tile_white = True
    assert job.set_options(["-v", "-p", "-r", *extra, "chart"]).ok
    ready_to_read(job, p)
    assert job.standards_differ == differs
    read_page(job, p)
    assert (_word(_saved(job, run), "DEVCALSTD") is None) is (differs is not None)


def test_a_base_that_names_no_instrument_is_not_completed_with_a_first_i1pro():
    old, new = "GretagMacbeth i1 Pro", "X-Rite i1 Pro 2"
    assert ms.instruments_do_not_mix([old, None]) and ms.instruments_do_not_mix([old, new])
    assert not ms.instruments_do_not_mix([old, old]) and not ms.instruments_do_not_mix([new, None])
    assert not ms.instruments_do_not_mix([old, "X-Rite i1 Pro"])


def test_the_assembly_is_the_last_net(tmp_path):
    job, sim, helper, run, p = _job(tmp_path)
    ready_to_read(job, p)
    read_page(job, p)
    f = sorted(Path(job.diag.folder).glob("*/*.row.json"))[0]
    ti3 = f.parent / json.loads(f.read_text(encoding="utf-8"))["reader_ti3"]
    ti3.write_text(ti3.read_text(encoding="utf-8").replace("GretagMacbeth i1 Pro",
                                                           "X-Rite i1 Pro 2"), encoding="utf-8")
    r = job.measurement()
    assert not r.ok and "readings_of_two_instruments" in (r.reason, str(r.detail))


def test_aims_kept_by_one_instrument_are_not_offered_to_the_other(tmp_path):
    run = _first_sitting(tmp_path, "i1pro", None)
    job, sim, helper, p = job_on(run, tmp_path / "b", stamp=SECOND)
    job.instrument_key = sp.I1PRO2
    job._reuse_candidate = {"instrument": "i1pro", "stamp": "x", "readings": [1, 2, 3]}
    ra_why = J.ra.why_not
    try:
        J.ra.why_not = lambda *a, **k: None
        assert job._reuse_offer([1, 2, 3], "centres") is None
    finally:
        J.ra.why_not = ra_why
    assert job.reuse_notes[-1]["why"] == "another_instrument"


# ---- time, the log -------------------------------------------------------------------------------

def test_the_white_is_renewed_earlier_for_the_slower_instrument(tmp_path):
    job, sim, helper, run, p = _job(tmp_path)
    ready_to_read(job, p)
    n = 40
    left = sp.row_seconds(n, ins.I1PRO.patch_s) + sp.CAL_MARGIN_S
    job.calibration_left_s = lambda: left - 1
    assert job._calibration_due_for(n)
    job.calibration_left_s = lambda: left + 1
    assert not job._calibration_due_for(n)
    job.lamp_off_ms = 3000
    assert job._calibration_due_for(n)
    job.instrument_key = sp.I1PRO2
    assert not job._calibration_due_for(n)


@pytest.mark.parametrize("old", [False, True])
def test_the_log_names_the_instrument_without_its_serial_number(tmp_path, old):
    job, sim, helper, run, p = _job(tmp_path, args=STRIP, faults={"old_helper": True} if old
                                    else None)
    ready_to_read(job, p)
    log = "\n".join(job.diag.lines)
    assert "the instrument in the arm is a first i1Pro (GretagMacbeth i1 Pro)" in log
    assert ("an older program" in log) is old and "serial" not in str(job.first_i1pro_facts)
    if not old:
        assert job.first_i1pro_facts["standard"] == "GMDI"


def test_the_button_wait_takes_a_first_i1pro_in_the_real_helper(tmp_path):
    import os
    import subprocess
    exe = ROOT / "native/chromiq-chartread"
    if not exe.exists() or os.name == "nt":
        pytest.skip("no helper for this system")
    (tmp_path / "r.txt").write_text("PATCHES 1\nSTRIP A\n50 50 50\n", encoding="ascii")
    for name, ok in (("i1pro", True), ("i1pro2", True), ("colormunki", False), ("i1pro3", False)):
        try:
            r = subprocess.run([str(exe), "--json", "--replay", "r.txt", "--i1io-press-wait",
                                "-c", "1"], input='{"cmd":"press_quit"}\n', cwd=tmp_path,
                               capture_output=True, text=True, encoding="utf-8", timeout=120,
                               env=dict(os.environ, CHROMIQ_REPLAY_INSTRUMENT=name))
        except OSError:
            pytest.skip("the helper does not run here")
        assert ("press_wait_ready" in r.stdout) is ok, (name, r.stdout)
        assert ("press_instrument" in r.stdout) is not ok
