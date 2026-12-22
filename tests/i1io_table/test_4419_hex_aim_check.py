"""After 4.3.118 (issue 129): "THE SHEET WAS NOT MOVED" ON HEXAGONAL CHARTS, CHECKED BY EIGHT PATCHES.

A row of hexagons cannot be read as a strip, so 4.3.118 did not offer the aiming points of the last
sitting on them. Now eight single patches, one in each of eight zones of the page, are read first
and compared with their earlier readings; one more than 2.0 dE00 apart, or one unread, and the aims
are given up (``workflow/i1io/table/reuse_aims.py``, "EIGHT PATCHES INSTEAD OF A ROW").

A REAL hexagon chart, built by the layout engine, lies on the simulated table (``bed_sim``: the
arm reads what is printed under it, through the opening), so a sheet moved or turned really shows
the neighbours' colours. Simulated table and helper only (no USB, no instrument).

| what                                                                      | tests                |
|---------------------------------------------------------------------------|----------------------|
| the selection and every reason for no offer                               | test_pick_*, test_no_offer_* |
| an unmoved sheet passes; shifted / turned / both / a whole pitch fail     | test_an_unmoved_*, test_a_moved_* |
| unread, reader lost, stop, refusal, exception: aims given up, nothing read| test_every_other_way_out_* |
| the caps: given for the eight only, the rest taken back                   | test_the_caps_*      |
| the same two table lines, no scan line                                    | test_the_wire_*      |
| nothing of the eight is kept                                              | test_what_is_saved_* |
| profiling, refine, continue, verification, calibration, pages             | test_every_run_type_*, test_a_continued_*, test_the_second_page_* |
| square charts and dual sittings as before                                 | test_square_*, test_no_offer_with_the_dual_scan |
| the window's words, sheet and piece                                       | test_the_window_*    |
"""
from __future__ import annotations

from types import SimpleNamespace as NS

import pytest

from core.file_manager import Project
from tests.i1io_table import bed_sim as B
from tests.i1io_table import job_harness as H
from tests.i1io_table.test_4418_reuse_aims import (
    _aim_asks, _aimed_res, _offered, _saved_files, _stopped_check, _why_not_offered)
from tests.i1io_table.test_job_reading import read_page, ready_to_read
from workflow.i1io.table import caps as cp
from workflow.i1io.table import job as J
from workflow.i1io.table import reuse_aims as ra
from workflow.i1io.table import strip as stp

C = J.Confirm
FIRST = "20261221-100000"
AGAIN = "20261221-110000"
KINDS = ("straight", "zigzag")


@pytest.fixture(autouse=True)
def _no_record_before_or_after():
    ra.put(None)
    yield
    ra.put(None)


@pytest.fixture(scope="module")
def charts(tmp_path_factory):
    """Hexagon charts of 8 mm, both ways they lie, and one of two pages."""
    made = {}

    def get(kind, count=400):
        if (kind, count) not in made:
            made[kind, count] = B.build_chart(
                tmp_path_factory.mktemp("hex"), count=count, i1io_hex=True,
                i1io_hex_turned=kind == "straight", patch_w=8.0, patch_h=8.0, i1io_limits=2)
        return made[kind, count]
    return get


def _place(tmp_path, chart, kind="profile"):
    """A fresh project with *chart* as this run type's own chart, as ``table_place`` gives it."""
    proj = Project.create(tmp_path / "Hex-Target", "Hex-Target")
    run = proj.current_run()
    run.ensure_dir()
    if kind == "calibration":
        place = proj.calibration
        place.ensure_dir()
    elif kind == "verification":
        run.verifications_dir.mkdir(parents=True, exist_ok=True)
        place = run.verification_chart()
    else:
        place = run
    place.chart_ti2.write_text(chart.run.chart_ti2.read_text(encoding="ascii"),
                               encoding="ascii")
    return place


def _start(tmp_path, chart, place, stamp, args=("-p",), locs=None, script=None, shift=(0.0, 0.0),
           turn=0.0, page=0, **kw):
    bed = B.Bed(chart.laid(page), shift_mm=shift, turn_deg=turn)
    job, sim, helper, _r = B.bed_job(tmp_path / stamp, chart, bed, stamp=stamp, run=place,
                                     aims=B.Bed(chart.laid(page)).aims(chart.sheet, page),
                                     ask_after_each_step=False, **kw)
    p = H.Person(job, sim, script)
    rep = job.set_options(list(args), only_locs=locs)
    assert rep.ok, (rep.reason, rep.detail)
    return job, sim, helper, p


def _first(tmp_path, chart, place, **kw):
    """A complete patch by patch measurement of the chart, saved, homed and closed."""
    job, sim, _h, p = _start(tmp_path, chart, place, FIRST, **kw)
    ready_to_read(job, p)
    for pg in range(len(chart.sheet["pages"])):
        if pg:
            assert p.drive(job.home()).ok and job.next_page().ok
            job_bed = B.Bed(chart.laid(pg))
            _h.bed.laid = job_bed.laid
            assert p.drive(job.align()).ok
        assert all(r.ok for r in read_page(job, p))
    s = job.save()
    assert s.ok, (s.reason, s.detail)
    assert p.drive(job.home()).ok
    job.close()
    assert ra.peek() is not None
    return job


def _flags(chart, page=0):
    """Two patches the quality check flagged, in the middle of the page."""
    rows = [st["patches"] for st in chart.sheet["pages"][page]["strips"] if st.get("patches")]
    a, b = rows[len(rows) // 2], rows[len(rows) // 2 + 1]
    return {a[len(a) // 3]["loc"], b[len(b) // 3]["loc"]}


def _again(tmp_path, chart, place, chosen=True, stamp=AGAIN, locs=None, **kw):
    """The Refine of the flagged patches; *chosen*: "Sheet not moved"."""
    kw.setdefault("script", {C.ROW_FAILED_STRIP: "stop"})
    job, sim, helper, p = _start(tmp_path, chart, place, stamp, args=("-p", "-r"),
                                 locs=set(locs or _flags(chart)), **kw)
    if chosen:
        p.script[(C.AIMED, 1)] = ra.CHOICE
    ready_to_read(job, p)
    return job, sim, helper, p


def _note(job):
    return next((n for n in job.reuse_notes if n["what"] == "check_patches"), None)


def _log(job):
    return job.diag.log_path.read_text(encoding="utf-8")


def _assert_given_up(job, sim, moves):
    """Every way out but a pass: void, tainted, aim again, and nothing read on these aims."""
    assert job.aims_void is True and job._snapshot_tainted is True and job.needs_aims()
    assert job.page in job._aims_refused and not job.aims_reused.get("checked")
    assert not job._aims_check_due()
    r = job.read_row()
    assert not r.ok and r.reason in ("needs_alignment", "sending_closed", "not_at_a_row",
                                     "session_ended", "table_gone"), r.reason
    assert [x for x in sim.received if x.startswith(";m")] == moves
    assert not list(job.diag.folder.rglob("*.row.json"))
    assert sim.violations == []


# ---- the selection ---------------------------------------------------------------------------

def _page_rows(chart, page=0):
    return [[(q["loc"], tuple(q["centre_mm"])) for q in st["patches"]]
            for st in chart.sheet["pages"][page]["strips"] if st.get("patches")]


def _readings(chart, page=0):
    return {loc: tuple(100.0 * v for v in B.xyz_of(s))
            for loc, s in B.values_of(chart, page).items()}


def _pick(rows, xyz, **kw):
    return ra.hex_check_patches(rows, xyz, stp.lab_d50, **kw)


@pytest.mark.parametrize("kind", KINDS)
def test_pick_one_patch_in_each_of_the_eight_zones(charts, kind):
    ch = charts(kind)
    rows, xyz = _page_rows(ch), _readings(ch)
    c, why = _pick(rows, xyz)
    assert why == "" and len(set(c["locs"])) == 8 and sorted(c["way"]) == sorted(c["locs"])
    share = ra._page_shares(rows)
    for loc, ((ax, ay), _name) in zip(c["locs"], ra.HEX_ZONES):
        assert abs(share[loc][0] - ax) <= 1 / 6 + 1e-9 and abs(share[loc][1] - ay) <= 1 / 6 + 1e-9
    assert min(c["counts"]) >= ra.HEX_MIN_PER_DIRECTION
    assert min(c["corners"]) >= ra.HEX_MIN_AT_CORNER
    assert _pick(rows, xyz)[0] == c                                  # the same every time


@pytest.mark.parametrize("kind", KINDS)
def test_pick_the_six_neighbours_of_a_hexagon(charts, kind):
    rows = _page_rows(charts(kind))
    nbs = ra.hex_neighbours(rows)
    at = {loc: c for r in rows for loc, c in r}
    assert set(nbs) == set(at) and all(len(v) == 6 for v in nbs.values())
    whole = [loc for loc, v in nbs.items() if None not in v]
    assert len(whole) > len(at) / 2
    for loc in whole:
        assert len(set(nbs[loc])) == 6
        for k, other in enumerate(nbs[loc]):
            assert loc in nbs[other]                                 # mutual
            d = ((at[loc][0] - at[other][0]) ** 2 + (at[loc][1] - at[other][1]) ** 2) ** 0.5
            assert 7.0 < d < 10.0, (loc, k, d)
    assert any(None in v for v in nbs.values())                      # the edge has paper beside it


def test_pick_never_a_patch_in_doubt_and_never_its_colour(charts):
    ch = charts("straight")
    rows, xyz = _page_rows(ch), _readings(ch)
    c, _why = _pick(rows, xyz)
    for how in ("refined", "slipped"):
        d, why = _pick(rows, xyz, **{how: {c["locs"][0], c["locs"][4]}})
        assert why == "" and not {c["locs"][0], c["locs"][4]} & set(d["locs"])
    gone = {k: v for k, v in xyz.items() if k != c["locs"][0]}
    assert c["locs"][0] not in _pick(rows, gone)[0]["locs"]
    # a doubtful neighbour's colour is not used: with every other patch in doubt nothing shows
    a, b = c["locs"][0], ra.hex_neighbours(rows)[c["locs"][0]]
    others = {n for n in b if n}
    e, _w = _pick(rows, xyz, refined=others)
    assert e is None or a != e["locs"][0] or e["corners"][0] < c["corners"][0]


def test_pick_every_reason_for_none(charts):
    ch = charts("straight")
    rows, xyz = _page_rows(ch), _readings(ch)
    assert _pick([], xyz) == (None, "hexagons_not_a_honeycomb")
    assert _pick(rows, {}) == (None, "hexagons_no_trusted_patch")
    assert _pick(rows, xyz, refined=set(xyz)) == (None, "hexagons_no_trusted_patch")
    share = ra._page_shares(rows)
    corner = {loc for loc, (x, y) in share.items() if x <= 0.4 and y <= 0.4}
    assert _pick(rows, xyz, refined=corner) == (
        None, "hexagons_no_trusted_patch_in_a_zone (the first row's start)")
    grey = dict.fromkeys(xyz, (40.0, 41.5, 34.0))
    c, why = _pick(rows, grey)
    assert c is None and why.startswith("hexagons_a_direction_would_not_show (0, ")
    # one corner as white as the paper beside it, on a page that otherwise shows every direction
    white = max(xyz.values(), key=lambda v: v[1])
    flat = {loc: (white if loc in corner else v) for loc, v in xyz.items()}
    c, why = _pick(rows, flat)
    assert c is None and why.startswith("hexagons_a_corner_would_not_show ("), why


def test_the_module_stays_standard_library_only():
    import ast
    from pathlib import Path
    tree = ast.parse(Path(ra.__file__).read_text(encoding="utf-8"))
    top = {(n.module or "").split(".")[0] if isinstance(n, ast.ImportFrom) else a.name.split(".")[0]
           for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))
           for a in n.names}
    import sys
    assert {t for t in top if t} <= set(sys.stdlib_module_names) | {"core", "workflow"}


# ---- offered, passed, failed -----------------------------------------------------------------

@pytest.mark.parametrize("run_type", ["profile", "calibration", "verification"])
@pytest.mark.parametrize("kind", KINDS)
def test_every_run_type_offers_it_and_an_unmoved_sheet_passes(tmp_path, charts, kind, run_type):
    ch = charts(kind)
    place = _place(tmp_path, ch, run_type)
    assert place.run_type == run_type
    _first(tmp_path, ch, place)
    earlier = place.measurement_ti3.read_bytes()
    job, sim, _h, p = _again(tmp_path, ch, place)
    asks = _aim_asks(p)
    assert asks[0]["reuse_offer"] is True and asks[0]["reuse_patches"] == 8
    assert not any(a.get("reuse_offer") for a in asks[1:])
    assert place.measurement_ti3.read_bytes() == earlier
    way = job.aims_reused["check_patches"]
    assert len(way) == 8 and not set(way) & _flags(ch) and job.aims_reused["check_rows"] == []
    assert all(r.ok for r in read_page(job, p))
    n = _note(job)
    assert n["passed"] is True and n["compared"] == 8 and n["worst"] < 1.0 and n["why"] is None
    assert job.aims_reused["checked"] is True and job.aims_void is False
    s = job.save()
    assert s.ok, (s.reason, s.detail)
    assert p.drive(job.home()).ok
    job.close()
    assert ra.peek() is not None                  # a passed, clean sitting leaves its aims again
    log = _log(job)
    assert "8 single patches (" in log and ": passed; their readings are not kept" in log
    assert sim.violations == []


MOVED = {"2.5 mm along the table": ((2.5, 0.0), 0.0), "2.5 mm to the front": ((0.0, 2.5), 0.0),
         "turned 1.2 degrees": ((0.0, 0.0), 1.2), "turned back 1.2 degrees": ((0.0, 0.0), -1.2),
         "both": ((-1.5, 1.5), 0.8), "a whole patch": ((8.0, 0.0), 0.0),
         "a whole patch the other way": ((-8.0, 0.0), 0.0)}


@pytest.mark.parametrize("how", list(MOVED))
@pytest.mark.parametrize("kind", KINDS)
def test_a_moved_sheet_fails_and_nothing_is_kept_or_read(tmp_path, charts, kind, how):
    ch = charts(kind)
    place = _place(tmp_path, ch)
    _first(tmp_path, ch, place)
    earlier = place.measurement_ti3.read_bytes()
    shift, turn = MOVED[how]
    job, sim, _h, p = _again(tmp_path, ch, place, shift=shift, turn=turn)
    rows = read_page(job, p)
    assert rows[-1].reason == "stopped_after_failed_check_patches"
    n = _note(job)
    assert n["passed"] is False and n["over"] >= 1 and n["worst"] > ra.MAX_DE00
    ask = next(d for _s, c, d, *_ in p.asked if c == C.ROW_FAILED_STRIP)
    assert ask["check_patches"] == 8 and ask["row"] is None and ask["only_end"] is True
    assert ask["aims_check_row"] and ask["aim_again"] and ask["check_refused"] is None
    assert not ask["again_allowed"] and not ask["offer_rest"]
    _assert_given_up(job, sim, [x for x in sim.received if x.startswith(";m")])
    assert place.measurement_ti3.read_bytes() == earlier
    assert "NOT passed (" in _log(job)
    job.close()
    assert ra.peek() is None                      # never left for a later START


@pytest.mark.parametrize("kind", KINDS)
def test_after_a_failed_check_new_aims_read_the_refine(tmp_path, charts, kind):
    ch = charts(kind)
    place = _place(tmp_path, ch)
    _first(tmp_path, ch, place)
    job, sim, helper, p = _again(tmp_path, ch, place, shift=(0.0, 2.5))
    assert not read_page(job, p)[-1].ok
    # the person goes on: home, and aims at the marks where they lie now
    assert p.drive(job.home()).ok
    asked = len(_aim_asks(p))
    p.script.pop((C.AIMED, 1))
    sim.aims = helper.bed.aims(ch.sheet)
    r = p.drive(job.align())
    assert r.ok, (r.reason, r.detail)
    new = _aim_asks(p)[asked:]
    assert len(new) == 3 and not any(a.get("reuse_offer") for a in new)
    assert job.aims_reused is None and job.aims_void is False
    rows = read_page(job, p)
    assert rows and all(r.ok for r in rows)
    s = job.save()
    assert s.ok, (s.reason, s.detail)
    assert p.drive(job.home()).ok
    assert sim.violations == []


# ---- every other way out ---------------------------------------------------------------------

@pytest.mark.parametrize("how", ["first_visit_declined", "stopped_before_the_strip",
                                 "stage_failed", "doubt", "unexpected"])
def test_every_other_way_out_gives_the_aims_up(tmp_path, charts, how):
    ch = charts("straight")
    place = _place(tmp_path, ch)
    _first(tmp_path, ch, place)
    job, sim, _h, p = _again(tmp_path, ch, place)
    before = job._table.c_caps
    job._check_patches_attempt = _stopped_check(how)
    got = read_page(job, p)
    assert got and not got[-1].ok
    _assert_given_up(job, sim, [x for x in sim.received if x.startswith(";m")])
    assert "the check patches of the aiming points used again were not completed" in _log(job)
    assert job._table is None or job._table.c_caps == before          # the whole grant taken back
    job.close()
    assert ra.peek() is None


@pytest.mark.parametrize("fault", ["error", "implausible", "no_values", "dies", "cal_required"])
def test_every_other_way_out_a_patch_that_cannot_be_read(tmp_path, charts, fault):
    """The reader itself refuses, or its helper ends, at the fourth check patch, every time."""
    ch = charts("straight")
    place = _place(tmp_path, ch)
    _first(tmp_path, ch, place)
    earlier = place.measurement_ti3.read_bytes()
    job, sim, helper, p = _again(tmp_path, ch, place)
    helper.faults = {"read_loc": {job.aims_reused["check_patches"][3]: fault}}
    got = read_page(job, p)
    assert got and not got[-1].ok
    n = _note(job)
    if n is not None:
        assert n["passed"] is False and n["why"]
        ask = next(d for _s, c, d, *_ in p.asked if c == C.ROW_FAILED_STRIP)
        assert ask["check_refused"] == n["why"] and ask["check_patches"] == 8
    _assert_given_up(job, sim, [x for x in sim.received if x.startswith(";m")])
    assert place.measurement_ti3.read_bytes() == earlier
    job.close()
    assert ra.peek() is None


def test_every_other_way_out_stop_between_two_check_patches(tmp_path, charts):
    ch = charts("straight")
    place = _place(tmp_path, ch)
    _first(tmp_path, ch, place)
    job, sim, _h, p = _again(tmp_path, ch, place)
    seen = []

    def progress(ev):
        if ev.get("event") == "aims_check_patch":
            seen.append((ev["number"], ev["count"], ev["loc"]))
            if ev["number"] == 3:
                job.stop_at_next_pause()
    job.on_progress = progress
    got = read_page(job, p)
    assert not got[-1].ok and [s[:2] for s in seen] == [(1, 8), (2, 8), (3, 8)]
    from ui import i1io_table_window as W
    said = W.step_done_text("read_row", got[-1].detail, 1, got[-1].reason)
    assert "the check was not finished, because you pressed Stop" in said and "?" not in said
    _assert_given_up(job, sim, [x for x in sim.received if x.startswith(";m")])


def test_every_other_way_out_a_missing_reading_in_the_readers_file(tmp_path, charts, monkeypatch):
    ch = charts("straight")
    place = _place(tmp_path, ch)
    _first(tmp_path, ch, place)
    job, sim, _h, p = _again(tmp_path, ch, place)
    real = J.rd.read_ti3_spectra
    lost = job.aims_reused["check_patches"][5]

    def without(path):
        wl, data = real(path)
        return wl, {k: v for k, v in data.items()
                    if not ("aims_check" in str(path) and k == lost)}
    monkeypatch.setattr(J.rd, "read_ti3_spectra", without)
    assert not read_page(job, p)[-1].ok
    assert _note(job)["why"] == "check_patches_not_read"
    _assert_given_up(job, sim, [x for x in sim.received if x.startswith(";m")])


def test_every_other_way_out_the_plan_is_refused(tmp_path, charts):
    ch = charts("straight")
    place = _place(tmp_path, ch)
    _first(tmp_path, ch, place)
    job, sim, _h, p = _again(tmp_path, ch, place)

    def refused(*_a, **_k):
        raise J.geo.AreaRefused("beyond the sheet")
    job._check_patches_plan = refused
    assert not read_page(job, p)[-1].ok
    assert _note(job)["why"] and _note(job)["passed"] is False
    _assert_given_up(job, sim, [x for x in sim.received if x.startswith(";m")])


def test_one_patch_over_the_limit_is_enough(tmp_path, charts):
    """Seven that match do not outvote one that does not."""
    ch = charts("straight")
    place = _place(tmp_path, ch)
    _first(tmp_path, ch, place)
    job, sim, _h, p = _again(tmp_path, ch, place)
    loc = job.aims_reused["check_patches"][6]
    lab = dict(job._earlier_lab())
    lab[loc] = (lab[loc][0] + (6.0 if lab[loc][0] < 60 else -6.0), *lab[loc][1:])
    job._earlier_lab = lambda: lab
    assert not read_page(job, p)[-1].ok
    n = _note(job)
    assert n["over"] == 1 and n["worst_patch"] == loc and n["median"] < 1.0
    _assert_given_up(job, sim, [x for x in sim.received if x.startswith(";m")])


# ---- the caps and the wire -------------------------------------------------------------------

@pytest.mark.parametrize("shift", [(0.0, 0.0), (0.0, 2.5)])
def test_the_caps_grow_for_the_eight_patches_only(tmp_path, charts, shift):
    ch = charts("straight")
    place = _place(tmp_path, ch)
    _first(tmp_path, ch, place)
    job, sim, _h, p = _again(tmp_path, ch, place, shift=shift)
    real, seen = job._check_patches_read, []

    def spy():
        d = job._table
        a = (d.c_caps, d.lines_sent, d.motions_sent)
        try:
            return (yield from real())
        finally:
            seen.append((a, (d.c_caps, d.lines_sent, d.motions_sent)))
    job._check_patches_read = spy
    read_page(job, p)
    assert len(seen) == 1                                             # once in the sitting
    (caps0, lines0, moves0), (caps1, lines1, moves1) = seen[0]
    # exactly what the check sent was added, nothing is left over for anything else
    assert caps1 == (caps0[0] + lines1 - lines0, caps0[1] + moves1 - moves0)
    grants = [g for g in job.caps_granted if "check patches" in g[0]]
    assert len(grants) == 2 and grants[0][1:] == cp.spot_row_step(8)
    assert 0 < lines1 - lines0 <= grants[0][1] and moves1 - moves0 == 8 <= grants[0][2]


def test_the_wire_the_eight_patches_use_the_lines_of_a_patch_by_patch_row(tmp_path, charts):
    ch = charts("straight")
    place = _place(tmp_path, ch)
    _first(tmp_path, ch, place)
    job, sim, _h, p = _again(tmp_path, ch, place)
    start = len(sim.received)
    real, end = job._check_patches_read, []

    def spy():
        v = yield from real()
        end.append(len(sim.received))
        return v
    job._check_patches_read = spy
    assert all(r.ok for r in read_page(job, p))
    check, rest = sim.received[start:end[0]], sim.received[end[0]:]

    def kinds(lines):
        return {(x[:2], len(x)) for x in lines}         # the letter and the length of a line
    assert kinds(check) <= kinds(rest) and sum(x.startswith(";m") for x in check) == 8
    assert sim.violations == []


# ---- nothing kept ----------------------------------------------------------------------------

@pytest.mark.parametrize("run_type", ["profile", "calibration", "verification"])
def test_what_is_saved_is_what_the_same_refine_aimed_by_hand_saves(tmp_path, charts, run_type):
    ch = charts("straight")
    out = []
    for chosen in (False, True):
        ra.put(None)
        place = _place(tmp_path / str(chosen), ch, run_type)
        _first(tmp_path / str(chosen), ch, place)
        job, sim, helper, p = _again(tmp_path / str(chosen), ch, place, chosen=chosen)
        helper.bed.noise = 0.0                    # the eight readings more draw no other noise
        assert all(r.ok for r in read_page(job, p))
        assert job.save().ok and p.drive(job.home()).ok
        job.close()
        folder = place.i1io_table_session_dir(AGAIN)
        out.append((_saved_files(run_of(place)), sorted(
            f.relative_to(folder).as_posix() for f in folder.rglob("*.row.json")),
            sorted(f.name for f in folder.rglob("aims_check/*.check.json"))))
    (a, rows_a, check_a), (b, rows_b, check_b) = out
    # the measurement and every other file, byte for byte (first sitting's noise is seeded)
    assert sorted(a) == sorted(b) and [k for k in a if a[k] != b[k]] == []
    assert rows_a == rows_b and check_a == [] and check_b == ["check_patches.check.json"]


def run_of(place):
    """What :func:`_saved_files` walks: the place's folder, its sitting folders left out."""
    d = place.dir if hasattr(place, "dir") else place.measurement_ti3.parent
    return NS(dir=d)


# ---- continue, pages -------------------------------------------------------------------------

def test_a_continued_measurement_is_mostly_not_offered_and_says_why(tmp_path, charts):
    """Continue of a page read to a half: the other half has no earlier reading, so its zones
    have no trusted patch."""
    ch = charts("straight")
    place = _place(tmp_path, ch)
    job, sim, _h, p = _start(tmp_path, ch, place, FIRST)
    ready_to_read(job, p)
    n = len([s for s in ch.sheet["pages"][0]["strips"] if s.get("patches")])
    for _ in range(n // 2):
        assert p.drive(job.read_row()).ok
    assert p.drive(job.home()).ok
    assert job.save().ok
    job.close()
    if ra.peek() is None:
        return                                    # an incomplete sitting leaves no aims at all
    job, sim, _h, p = _start(tmp_path, ch, place, AGAIN, args=("-p", "-r"))
    ready_to_read(job, p)
    assert not _offered(p)
    why = _why_not_offered(job)
    assert why and "patch_by_patch" not in why


def test_the_second_page_has_its_own_eight_patches_and_the_first_page_no_offer(tmp_path, charts):
    ch = charts("straight", 900)
    assert len(ch.sheet["pages"]) >= 2
    last = len(ch.sheet["pages"]) - 1
    place = _place(tmp_path, ch)
    _first(tmp_path, ch, place)
    rec = ra.peek()
    assert rec["page"] == last
    # the last page's aims are not offered for page 1
    job, sim, _h, p = _again(tmp_path / "x", ch, place, chosen=False)
    assert not _offered(p) and _why_not_offered(job) == "another_page"
    job.close()
    # a Refine of the last page only: offered there, its patches are that page's
    ra.put(rec)
    job, sim, helper, p = _start(tmp_path / "y", ch, place, "20261221-120000",
                                 args=("-p", "-r"), locs=_flags(ch, last), page=last,
                                 script={C.ROW_FAILED_STRIP: "stop", (C.AIMED, 1): ra.CHOICE})
    job.page = last
    ready_to_read(job, p)
    here = {q["loc"] for st in ch.sheet["pages"][last]["strips"] for q in st["patches"]}
    if not _offered(p):
        # the last page may be too short to show every direction; the log names it
        assert _why_not_offered(job).startswith("hexagons_")
        return
    assert set(job.aims_reused["check_patches"]) <= here
    assert all(r.ok for r in read_page(job, p)) and _note(job)["passed"] is True


# ---- no offer, and why -----------------------------------------------------------------------

def test_no_offer_with_the_dual_scan(tmp_path, charts):
    find = J.TableJob._find_check_patches
    assert find(NS(dual=object()), [], {}) == "hexagons_dual_scan"


def test_no_offer_names_the_real_reason_in_the_log(tmp_path, charts, monkeypatch):
    """It read "patch_by_patch_mode" for every hexagon chart: the hexagons were asked last."""
    ch = charts("straight")
    place = _place(tmp_path, ch)
    _first(tmp_path, ch, place)
    rec = ra.peek()
    rows = _page_rows(ch)
    share = ra._page_shares(rows)
    corner = {loc for loc, (x, y) in share.items() if x > 0.7 and y > 0.7}
    monkeypatch.setattr(ra, "HEX_MAX_READ_SINGLY", len(corner))      # the limit is not what is tested
    job, sim, _h, p = _again(tmp_path, ch, place, chosen=False, locs=corner)
    assert not _offered(p)
    why = _why_not_offered(job)
    assert why == "hexagons_no_trusted_patch_in_a_zone (the last row's end)"
    assert why in _log(job)
    job.close()
    # the recorded aims do not fit the sheet they are said to be of
    bent = dict(rec, readings=[tuple(rec["readings"][0]), tuple(rec["readings"][1]),
                               (rec["readings"][2][0] + 300, rec["readings"][2][1] + 300)])
    ra.put(bent)
    job, sim, _h, p = _again(tmp_path, ch, place, chosen=False, stamp="20261221-130000")
    assert not _offered(p) and _why_not_offered(job) == "recorded_aims_do_not_fit"


def test_no_offer_when_a_check_patch_is_out_of_reach(tmp_path, charts, monkeypatch):
    ch = charts("straight")
    place = _place(tmp_path, ch)
    _first(tmp_path, ch, place)

    def refused(self, *_a, **_k):
        raise J.geo.AreaRefused("beyond the sheet")
    monkeypatch.setattr(J.TableJob, "_check_patches_plan", refused)
    job, sim, _h, p = _again(tmp_path, ch, place, chosen=False)
    assert not _offered(p)
    assert _why_not_offered(job).startswith("hexagons_a_check_patch_is_out_of_reach (")


def test_square_charts_never_ask_for_the_eight_patches(tmp_path, monkeypatch):
    ch = B.build_chart(tmp_path / "sq", count=200, patch_w=8.0, patch_h=8.0, i1io_limits=2)
    monkeypatch.setattr(J.TableJob, "_find_check_patches",
                        lambda *_a: pytest.fail("a square chart asked for check patches"))
    place = _place(tmp_path, ch)
    _first(tmp_path, ch, place)
    job, sim, _h, p = _again(tmp_path, ch, place, chosen=False)
    assert all("reuse_patches" not in a for a in _aim_asks(p))
    assert job.hexagonal() is False
    read_page(job, p)
    assert not any("check patches" in g[0] for g in job.caps_granted)


# ---- the window ------------------------------------------------------------------------------

def _window(qtbot, monkeypatch, tmp_path, pieces):
    from PyQt6.QtCore import QSettings
    from core.settings import AppSettings
    from tests.i1io_table.test_window import open_window
    st = AppSettings()
    st._qs = QSettings(str(tmp_path / "w.ini"), QSettings.Format.IniFormat)
    win, *_rest = open_window(qtbot, monkeypatch, tmp_path, st)
    if pieces:
        win._sheet = dict(win._sheet, sheet={"pieces": 2})
    return win


@pytest.mark.parametrize("pieces", [False, True])
def test_the_window_speaks_of_eight_patches(qtbot, monkeypatch, tmp_path, pieces):
    from ui import i1io_table_window as W
    from workflow import measurement_messages as M
    win = _window(qtbot, monkeypatch, tmp_path, pieces)
    word, other = ("piece", "sheet") if pieces else ("sheet", "piece")
    win._ask(_aimed_res(reuse_offer=True, reuse_from=FIRST, reuse_clock="10:42",
                        reuse_patches=8))
    body = M.of_pieces(M.M_I1IO_DRIVE_AIM_REUSE_PATCHES, pieces).render(clock="10:42")[1]
    text = win._text.text()
    assert body in text and "one row" not in text
    assert "several patches" in body and "eight" not in body
    assert "about 30 seconds" in body                 # eight, or ten on small hexagons
    assert "You do not have to aim for this" in body
    assert word in body and other not in body
    assert [b.text() for b in win._buttons][:2] == [
        W.tr("Aimed"), W.tr(f"{word.capitalize()} not moved")]
    for refused, msg in ((None, M.M_I1IO_DRIVE_REUSE_CHECK_PATCHES_FAILED),
                         ("reading_failed", M.M_I1IO_DRIVE_REUSE_CHECK_PATCHES_UNREAD)):
        win._ask(NS(kind="needs_confirmation", confirm="row_failed_strip", step="read_row",
                    choices=(), detail={
                        "row": None, "page": 2, "why": "page_not_where_aimed", "loc": None,
                        "read": 0, "patches": 8, "kind": "spot", "again_allowed": False,
                        "aim_again": True, "only_end": True, "reused_aims_failed": True,
                        "aims_check_row": True, "check_patches": 8, "check_refused": refused,
                        "moved": True, "m0_kept": False}))
        title, body = M.of_pieces(msg, pieces).render(page=2)
        text = win._text.text()
        assert win._title.text() == title and body in text
        assert f"{'piece' if pieces else 'page'} 2" in body
        assert ("With small patches this can also happen when nothing has moved" in body) \
            == (refused is None)
        assert other not in body and "None" not in text and "Row " not in text
        assert M.M_I1IO_DRIVE_REUSE_CHECK_PATCHES_AIM_AGAIN.render()[1] in text
        assert [b.text() for b in win._buttons] == [W.tr("End this step")]


def test_the_window_says_which_check_patch_is_read(qtbot, monkeypatch, tmp_path):
    win = _window(qtbot, monkeypatch, tmp_path, False)
    win._live = {"now": ""}
    win._live_event({"event": "aims_check_patch", "loc": "C7", "number": 3, "count": 8})
    assert "check patch 3 of 8" in str(win._live.get("now")) and "C7" in win._live["now"]


@pytest.mark.parametrize("pieces", [False, True])
def test_the_window_says_how_the_step_ended(pieces):
    from ui import i1io_table_window as W
    text = W.step_done_text("read_row", {}, 2, "stopped_after_failed_check_patches",
                            pieces=pieces)
    assert ("piece 2" in text) == pieces and ("page 2" in text) == (not pieces)
    assert "the check did not pass" in text and "row" not in text and "?" not in text
