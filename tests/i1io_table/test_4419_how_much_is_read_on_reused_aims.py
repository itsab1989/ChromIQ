"""After 4.3.118: HOW MUCH MAY BE READ ON THE AIMING POINTS USED AGAIN (reuse_aims.too_much_to_read).

"The sheet was not moved" is offered when at most 10 patches of the page (9 on a chart of
hexagons) are read one by one, or
when exactly one whole strip is read as a strip (one pass) and nothing else. Every other list: no
offer, and one line in the app log with the counts. Only the page the recorded aims belong to
counts, because every further page is aimed at anew. Simulated table only."""
from __future__ import annotations

import pytest

from tests.i1io_table import bed_sim as B
from tests.i1io_table import job_harness as H
from tests.i1io_table import test_4419_hex_aim_check as HX
from tests.i1io_table import test_4419_turned_sheet_squares as SQ
from tests.i1io_table.test_job_reading import read_page, ready_to_read
from workflow.i1io.table import job as J
from workflow.i1io.table import reuse_aims as ra

C = J.Confirm
RUNS = ("profile", "calibration", "verification")
WAYS = {"strips": ((), False), "patch by patch": (("-p",), False), "dual scan": ((), True),
        "hexagons": (("-p",), False)}


@pytest.fixture(autouse=True)
def _no_record_before_or_after():
    ra.put(None)
    yield
    ra.put(None)


@pytest.fixture(scope="module")
def charts(tmp_path_factory):
    made = {}

    def get(way, count=None):
        shape = way if way in ("hexagons", "dual scan") else "squares"
        if (shape, count) not in made:
            tmp = tmp_path_factory.mktemp("c")
            made[shape, count] = (
                B.build_chart(tmp, count=400, i1io_hex=True, i1io_hex_turned=True, patch_w=8.0,
                              patch_h=8.0, i1io_limits=2) if shape == "hexagons" else
                B.build_chart(tmp, count=200, patch_w=8.0, patch_h=12.0, i1io_limits=2)
                if shape == "dual scan" else
                B.build_chart(tmp, count=count or 330, patch_w=8.0, patch_h=8.0, i1io_limits=2))
        return made[shape, count]
    return get


def _rows(ch, page=0):
    return [[q["loc"] for q in st["patches"]] for st in ch.sheet["pages"][page]["strips"]
            if st.get("patches")]


def _inner(ch, n, page=0):
    """*n* patches of the page's middle rows, no whole row (the page's ends stay for the check)."""
    rows = _rows(ch, page)
    mid = len(rows) // 2
    two = rows[mid][1:-1] + rows[mid + 1][1:-1]
    assert len(two) >= n
    return set(two[:n])


def _why(job):
    """None when the reuse was offered at the first aiming page, else the reason."""
    notes = [n for n in job.reuse_notes if n["what"] in ("offered", "not_offered")]
    assert len(notes) == 1, notes
    return None if notes[0]["what"] == "offered" else notes[0]["why"]


def _refine(tmp_path, ch, place, way, locs, chosen):
    args, dual = WAYS[way]
    job, sim, _h, p = SQ._again(tmp_path, ch, place, args, locs=set(locs), dual=dual,
                                chosen=chosen)
    offered = [d.get("reuse_offer") for _s, c, d, *_r in p.asked if c == C.AIMED]
    assert bool(offered[0]) == (_why(job) is None)
    return job, sim, p


# ---- 10 yes, 11 no -----------------------------------------------------------------------------

@pytest.mark.parametrize("way", list(WAYS))
@pytest.mark.parametrize("run_type", RUNS)
def test_the_most_single_patches_are_offered_and_one_more_is_not(tmp_path, charts, run_type, way):
    ch = charts(way)
    most, rest = ((9, "9 patches on a chart of hexagons)") if way == "hexagons" else
                  (10, "10 patches, or 1 single-pass strip and nothing else)"))
    place = HX._place(tmp_path, ch, run_type)
    SQ._first(tmp_path, ch, place, WAYS[way][0], dual=WAYS[way][1])
    kept = ra.peek()
    job, _sim, _p = _refine(tmp_path / "more", ch, place, way, _inner(ch, most + 1), chosen=False)
    assert _why(job) == (f"too_many_patches_to_read_one_by_one ({most + 1} patches read one by one "
                         f"and 0 whole strips; at most {rest}")
    log = HX._log(job)
    assert log.count("are not offered again (too_many_patches_to_read_one_by_one (") == 1
    if way == "patch by patch":
        assert job.strip_calibration is None               # no strip white made for nothing
    job.close()
    ra.put(kept)
    job, sim, p = _refine(tmp_path / "most", ch, place, way, _inner(ch, most), chosen=True)
    assert _why(job) is None
    done = read_page(job, p)
    assert job.aims_reused["checked"] and sim.violations == []
    assert done and all(r.ok for r in done)


# ---- whole strips ------------------------------------------------------------------------------

@pytest.mark.parametrize("run_type", RUNS)
def test_one_whole_strip_read_as_a_strip_is_offered(tmp_path, charts, run_type):
    ch = charts("strips")
    place = HX._place(tmp_path, ch, run_type)
    SQ._first(tmp_path, ch, place)
    row = _rows(ch)[len(_rows(ch)) // 2]
    assert len(row) > ra.MAX_READ_SINGLY
    job, sim, p = _refine(tmp_path, ch, place, "strips", row, chosen=True)
    assert _why(job) is None
    before = SQ._strip_moves(sim)
    assert all(r.ok for r in read_page(job, p))
    assert SQ._strip_moves(sim) == before + 3              # the two check rows and this strip
    assert job.strip_fallbacks.get(0, {}) == {} and sim.violations == []


@pytest.mark.parametrize("case,way,reason", [
    ("one strip", "patch by patch", "too_many_patches_to_read_one_by_one"),
    ("two strips", "strips", "more_than_one_strip_to_read"),
    ("a strip and a patch", "strips", "a_strip_and_single_patches_to_read"),
    ("one strip", "dual scan", "a_whole_dual_strip_to_read"),
])
@pytest.mark.parametrize("run_type", RUNS)
def test_every_other_list_with_a_whole_strip_is_not_offered(
        tmp_path, charts, run_type, case, way, reason):
    ch = charts(way)
    place = HX._place(tmp_path, ch, run_type)
    SQ._first(tmp_path, ch, place, WAYS[way][0], dual=WAYS[way][1])
    rows = _rows(ch)
    mid = len(rows) // 2
    locs = set(rows[mid])
    if case == "two strips":
        locs |= set(rows[mid + 1])
    elif case == "a strip and a patch":
        locs |= {rows[mid + 1][2]}
    job, _sim, _p = _refine(tmp_path, ch, place, way, locs, chosen=False)
    singly = {"patch by patch": len(locs)}.get(way, 1 if case == "a strip and a patch" else 0)
    strips = 0 if way == "patch by patch" else 2 if case == "two strips" else 1
    assert _why(job).startswith(f"{reason} ({singly} patches read one by one and {strips} whole ")


def test_a_whole_strip_the_planner_does_not_take_counts_as_single_patches(
        tmp_path, charts, monkeypatch):
    ch = charts("strips")
    place = HX._place(tmp_path, ch)
    SQ._first(tmp_path, ch, place)
    rows = _rows(ch)
    k = len(rows) // 2
    real = J.sp.plan_row

    def plan_row(sheet, page, index, *a, **kw):
        if index == k and kw.get("kind") == "strip":
            raise J.sp.RowRefused("strip_row_too_long", page=page + 1, row=index + 1)
        return real(sheet, page, index, *a, **kw)
    monkeypatch.setattr(J.sp, "plan_row", plan_row)
    job, _sim, _p = _refine(tmp_path, ch, place, "strips", rows[k], chosen=False)
    assert _why(job).startswith(f"too_many_patches_to_read_one_by_one ({len(rows[k])} patches")


# ---- several pages -----------------------------------------------------------------------------

@pytest.mark.parametrize("here,offered", [(10, True), (11, False)])
@pytest.mark.parametrize("way", ["strips", "patch by patch"])
def test_only_the_page_of_the_recorded_aims_counts(tmp_path, charts, way, here, offered):
    """A Refine of page 1 leaves page 1's aims. The next list has *here* patches on page 1 and 30
    on page 2, which gets aims of its own (and no offer)."""
    ch = charts(way, 1000)
    assert len(ch.sheet["pages"]) == 2
    place, args = HX._place(tmp_path, ch), WAYS[way][0]
    HX._first(tmp_path, ch, place, args=args) if args else _first_strips(tmp_path, ch, place)
    ra.put(None)
    job, _s, p = _aimed_refine_of_page_1(tmp_path, ch, place, args)
    assert ra.peek()["page"] == 0
    locs = _inner(ch, here) | _inner(ch, 30, page=1)
    job, sim, helper, p = SQ._again(tmp_path / "x", ch, place, args, locs=locs, chosen=offered)
    assert (_why(job) is None) == offered
    if not offered:
        assert _why(job).startswith("too_many_patches_to_read_one_by_one (11 patches")
        return
    assert all(r.ok for r in read_page(job, p))
    assert p.drive(job.home()).ok and job.next_page().ok
    helper.bed.laid = ch.laid(1)
    p.script.pop((C.AIMED, 1))
    asked = len(p.asked)
    assert p.drive(job.align()).ok
    assert not any(d.get("reuse_offer") for _s, c, d, *_r in p.asked[asked:] if c == C.AIMED)
    assert len([n for n in job.reuse_notes if n["what"] in ("offered", "not_offered")]) == 1


def _first_strips(tmp_path, ch, place):
    job, sim, helper, p = SQ._start(tmp_path, ch, place, SQ.FIRST, ())
    ready_to_read(job, p)
    assert all(r.ok for r in read_page(job, p))
    assert p.drive(job.home()).ok and job.next_page().ok
    helper.bed.laid = ch.laid(1)
    assert p.drive(job.align()).ok
    assert all(r.ok for r in read_page(job, p))
    assert job.save().ok and p.drive(job.home()).ok
    job.close()


def _aimed_refine_of_page_1(tmp_path, ch, place, args):
    job, sim, _h, p = SQ._start(tmp_path, ch, place, "20261221-103000", (*args, "-r"),
                                locs=_inner(ch, 1))
    ready_to_read(job, p)
    assert all(r.ok for r in read_page(job, p))
    assert job.save().ok and p.drive(job.home()).ok
    job.close()
    return job, sim, p


# ---- the rule, and the app log -------------------------------------------------------------------

def test_the_rule_itself():
    ok = [(0, 1, False), (1, 0, False), (10, 0, False), (10, 0, True)]
    no = {(11, 0, False): "too_many_patches_to_read_one_by_one",
          (11, 0, True): "too_many_patches_to_read_one_by_one",
          (0, 2, False): "more_than_one_strip_to_read",
          (1, 1, False): "a_strip_and_single_patches_to_read",
          (0, 1, True): "a_whole_dual_strip_to_read",
          (3, 2, True): "a_whole_dual_strip_to_read"}
    assert ra.MAX_READ_SINGLY == 10
    assert all(ra.too_much_to_read(*x) is None for x in ok)
    for x, why in no.items():
        said = ra.too_much_to_read(*x)
        assert said.startswith(f"{why} ({x[0]} patches read one by one and {x[1]} whole strips; "
                               "at most 10 patches"), said
    assert ra.HEX_MAX_READ_SINGLY == 9
    assert ra.too_much_to_read(9, 0, hexagons=True) is None
    assert ra.too_much_to_read(10, 0, hexagons=True).endswith(
        "(10 patches read one by one and 0 whole strips; at most 9 patches on a chart of hexagons)")


def test_the_app_log_has_one_line_with_the_counts(caplog):
    import logging
    from ui import i1io_table_window as W

    class Panel:
        _live = None

        def __getattr__(self, name):
            raise AttributeError(name)
    ev = {"event": "aims_reuse", "what": "not_offered", "page": 1, "from": "20261221-100000",
          "why": ra.too_much_to_read(29, 0)}
    with caplog.at_level(logging.INFO):
        try:
            W.TableMeasureWindow._live_event(Panel(), ev)
        except AttributeError:
            pass                                           # the stand-in has no page to update
    lines = [r.getMessage() for r in caplog.records if "table aims reuse" in r.getMessage()]
    assert len(lines) == 1
    assert "what=not_offered" in lines[0] and "29 patches read one by one" in lines[0]
    assert "at most 10 patches" in lines[0]
