"""4.3.121: A CHART OF HEXAGONAL PATCHES WHOSE SHEET SLIPS WHILE IT IS READ IS NOTICED
(``workflow/i1io/table/hex_place.py``).

The fault (walkthrough of 4.3.120): 10 mm hexagons, the sheet slips 5 mm along the rows after row 3:
every reading is half its own patch and half the next one, no check said a word, and the measurement
was saved as complete.

| what                                                                     | where |
|--------------------------------------------------------------------------|-------|
| a slip in any direction is found, on both honeycombs, whatever the printer | test_a_slip_is_found_* |
| an unmoved sheet never is, also with a printer unlike the expected colours | test_an_unmoved_sheet_* |
| colours that have nothing to do with the chart are not called a slip     | test_colours_that_* |
| rows of unrelated colours on a good page are not called a slip           | test_rows_of_* |
| too little to go by: not judged, never refused                           | test_too_little_* |
| the job: the page's rows go, End this step, aimed again, read whole      | test_the_job_* |
| nothing new is sent                                                      | test_nothing_new_is_sent |
| rows this check confirmed stay after a refusal for its place             | test_confirmed_rows_* |
"""
from __future__ import annotations

import json
import math
import random

import pytest

from tests.i1io_table import bed_sim as B
from tests.i1io_table import job_harness as H
from tests.i1io_table.test_job_reading import ready_to_read
from workflow.i1io.table import hex_place as hp
from workflow.i1io.table import job as J
from workflow.i1io.table.strip import lab_d50

#: the charts are shared: every sitting has a folder of its own
STAMPS = iter(range(100000, 200000))
SPOT = ["-v", "-c", "1", "-p", "chart"]


@pytest.fixture(scope="module")
def charts(tmp_path_factory):
    made = {}

    def chart(turned=True, size=8.0, count=200, colours=None, name=""):
        key = (turned, size, count, name)
        if key not in made:
            made[key] = B.build_chart(
                tmp_path_factory.mktemp("hex"), count=count, colours=colours, i1io_hex=True,
                i1io_hex_turned=turned, patch_w=size, patch_h=size, i1io_limits=2)
        return made[key]
    return chart


# ---- the check itself, on a real chart's places and a printer nobody has characterised --------

def _printer(kind: str):
    """RGB 0..100 -> XYZ: "bed" as the bed prints; "odd": other inks and tone curves (a new paper
    whose colours are nothing like the expected ones)."""
    if kind == "bed":
        return lambda c: B.expected_xyz(c)

    def odd(c):
        r, g, b = (v / 100.0 for v in c)
        r, g, b = r ** 1.3, g ** 2.4, (0.15 + 0.85 * b) ** 1.8
        return (6 + 40 * r + 28 * g + 6 * b + 9 * r * g, 5 + 24 * r + 52 * g + 3 * b + 8 * g * b,
                4 + 3 * r + 9 * g + 50 * b + 6 * b * g)
    return odd


def _rows(chart):
    return [[(q["loc"], tuple(q["centre_mm"])) for q in s["patches"]]
            for s in chart.sheet["pages"][0]["strips"] if s["patches"]]


def _read(chart, printer, slip=(0.0, 0.0), from_row=0, seed=1, only=None):
    """[(row index, {loc: Lab})]: every patch read through the round opening, the sheet moved by
    *slip* = (along, across) mm from row *from_row* on, 0.15 mm of the arm's own scatter."""
    rng, rows = random.Random(seed), _rows(chart)
    rgb = {q: tuple(100 * v for v in c) for q, c in hp.device_rgb(chart.run.chart_ti2).items()}
    colour = {q: printer(c) for q, c in rgb.items()}
    paper = printer((100, 100, 100))
    pts = [(x, y, q) for r in rows for q, (x, y) in r]
    (x0, y0), (x1, y1) = rows[0][0][1], rows[0][1][1]
    pitch = math.hypot(x1 - x0, y1 - y0)
    (ax, ay), (bx, by) = rows[0][0][1], rows[0][-1][1]
    n = math.hypot(bx - ax, by - ay)
    ux, uy = (bx - ax) / n, (by - ay) / n
    disc = [(a * 0.45, b * 0.45) for a in range(-5, 6) for b in range(-5, 6)
            if math.hypot(a, b) <= 5]
    out = []
    for i, r in enumerate(rows):
        lab = {}
        al, ac = slip if i >= from_row else (0.0, 0.0)
        for q, (x, y) in r:
            if only is not None and q not in only:
                continue
            cx = x + al * ux - ac * uy + rng.gauss(0, 0.15)
            cy = y + al * uy + ac * ux + rng.gauss(0, 0.15)
            near = [p for p in pts if abs(p[0] - cx) < 2 * pitch and abs(p[1] - cy) < 2 * pitch]
            s = [0.0, 0.0, 0.0]
            for dx, dy in disc:
                d, w = min((((p[0] - cx - dx) ** 2 + (p[1] - cy - dy) ** 2, p[2]) for p in near),
                           default=(9e9, None))
                c = colour[w] if d <= (pitch / math.sqrt(3)) ** 2 else paper
                s = [a + b for a, b in zip(s, c)]
            g = 1.0 + rng.gauss(0, 0.002)
            lab[q] = lab_d50([g * v / len(disc) for v in s])
        if lab:
            out.append((i, lab))
    return out


def _page(chart):
    return hp.Page(_rows(chart), hp.device_rgb(chart.run.chart_ti2))


def _first_refusal(page, readings):
    for n in range(1, len(readings) + 1):
        v = hp.judge(page, readings[:n])
        if v["beside"]:
            return readings[n - 1][0], v
    return None, v


@pytest.mark.parametrize("turned", [True, False], ids=["turned", "standing"])
@pytest.mark.parametrize("kind", ["bed", "odd"])
@pytest.mark.parametrize("slip", [(5.0, 0.0), (-5.0, 0.0), (0.0, 5.0), (3.5, -3.5), (4.0, 0.0)])
def test_a_slip_is_found_in_every_direction(charts, turned, kind, slip):
    chart = charts(turned)
    page = _page(chart)
    row, v = _first_refusal(page, _read(chart, _printer(kind), slip, from_row=3))
    assert row is not None and 3 <= row <= 5, (row, v)
    assert v["from_row"] >= 2 and v["moved_mm"] == pytest.approx(math.hypot(*slip), abs=1.6)
    # said in the rows' own directions
    assert v["along_mm"] == pytest.approx(abs(slip[0]), abs=1.8)
    assert v["across_mm"] == pytest.approx(abs(slip[1]), abs=1.8)
    assert not v["judged_rows"]
    assert v["left"] < hp.MOST_LEFT / 2 and v["rows_left"] < hp.MOST_LEFT_ROWS / 2
    assert "unexplained at the best other place 0." in hp.summary(v)


def test_colours_that_have_nothing_to_do_with_the_chart_are_never_called_a_slip(charts):
    """Gate 1 of 4.3.121: a simulated sheet with random colours was refused at row 3. A few dozen
    readings of anything fit one of the many places tried much less badly than their own. A slip is
    claimed only when the readings are explained there."""
    chart = charts(size=10.0, count=125)
    page, rows = _page(chart), _rows(chart)
    assert not page.unfit
    fooled = []
    for seed in range(120, 140):
        rnd = random.Random(seed)
        got = [(i, {q: (rnd.uniform(20, 90), rnd.uniform(-40, 40), rnd.uniform(-40, 40))
                    for q, _c in r}) for i, r in enumerate(rows)]
        for n in range(2, len(got) + 1):
            v = hp.judge(page, got[:n])
            assert not v["beside"] and not v["judged"], (seed, n, v)
            assert v["left"] > 1.4 * hp.MOST_LEFT, (seed, n, v)
            assert v["why"] == hp.NOWHERE == "the readings fit no place on this page"
            assert "fit no place on this page (unexplained at the best other place" in hp.summary(v)
            if v["evidence"] >= hp.EVIDENCE and v["ratio"] >= hp.RATIO:
                fooled.append(seed)
        page.forget()
    assert fooled, "no page here would have been refused without the limit: the test proves nothing"


def test_rows_of_unrelated_colours_on_a_good_page_are_not_called_a_slip(charts):
    """The page as a whole is explained well, those rows are not: they have a limit of their own."""
    chart = charts()
    page, fooled = _page(chart), []
    good = _read(chart, _printer("bed"))
    *before, (row, lab) = good
    for seed in range(60):
        colours = list(lab.values())
        random.Random(seed).shuffle(colours)
        v = hp.judge(page, before + [(row, dict(zip(lab, colours)))])
        assert not v["beside"], (seed, v)
        if v["evidence"] >= hp.EVIDENCE and v["ratio"] >= hp.RATIO:
            assert v["why"] == hp.NOWHERE and v["rows_left"] > hp.MOST_LEFT_ROWS, (seed, v)
            fooled.append((seed, v["left"] <= hp.MOST_LEFT))
    assert any(f[1] for f in fooled), fooled


def test_a_sheet_beside_its_aims_from_the_first_row_is_found_too(charts):
    row, v = _first_refusal(_page(charts()), _read(charts(), _printer("odd"), (5.0, 0.0)))
    assert row is not None and row <= 5, v


@pytest.mark.parametrize("turned", [True, False], ids=["turned", "standing"])
@pytest.mark.parametrize("kind", ["bed", "odd"])
@pytest.mark.parametrize("slip", [(0.0, 0.0), (0.8, 0.0), (0.0, -0.8)])
def test_an_unmoved_sheet_is_never_refused_and_is_confirmed(charts, turned, kind, slip):
    """Also one a little beside its aims: the opening still sees its own patch only."""
    chart = charts(turned)
    page = _page(chart)
    for seed in (1, 2):
        got = _read(chart, _printer(kind), slip, seed=seed)
        row, v = _first_refusal(page, got)
        assert row is None, (row, v)
        assert v["judged"] and len(v["judged_rows"]) >= len(got) - 1, v


RAMPS = [tuple(100.0 if i != k else 100.0 - 100.0 * n / 49 for i in range(3))
         for k in range(3) for n in range(50)]
GREYS = [(100.0 - 100.0 * n / 199,) * 3 for n in range(200)]


@pytest.mark.parametrize("colours, why", [
    (RAMPS + [(100.0 - 2 * n,) * 3 for n in range(50)], "single inks or greys"),
    (GREYS, "single inks or greys"),
    ([(20.0 + n % 3 * 30, 90.0 - n % 2 * 60, 40.0 + n % 5 * 10) for n in range(200)], "different"),
    ([(50.0 + n % 10, 40.0 + n // 10 % 10, 45.0 + n * 7 % 10) for n in range(200)], "too alike"),
], ids=["ramps", "greys", "few colours", "similar colours"])
def test_a_chart_that_cannot_say_where_it_was_read_is_not_judged(charts, colours, why):
    """F1: a printer's own tone curve on such a chart looks like a sheet one patch off. Decided from
    the design: neither refused nor confirmed, moved or not."""
    chart = charts(colours=colours, name=why + str(len(set(colours))))
    page = _page(chart)
    assert why in page.unfit
    for slip in ((0.0, 0.0), (5.0, 0.0)):
        row, v = _first_refusal(page, _read(chart, _printer("odd"), slip, 3))
        assert row is None and not v["judged"] and not v["judged_rows"] and why in v["why"]
    assert why in hp.summary(v)


def test_a_chart_in_order_is_not_judged(charts):
    steps = [(r * 20.0, g * 20.0, b * 20.0) for r in range(6) for g in range(6) for b in range(6)]
    import numpy as np
    n = 18                                  # neighbours in a row differ by one step of one ink
    rgb = np.array(steps[:n * 12]) / 100.0
    near = np.array([(i % n, i // n) for i in range(n * 12)])
    assert hp.unfit(np, rgb, near)
    mixed = np.random.default_rng(1).permutation(rgb)
    assert hp.unfit(np, mixed, near) == ""


def test_too_little_to_go_by_is_not_judged(charts):
    chart = charts()
    page = _page(chart)
    locs = [q for r in _rows(chart) for q, _c in r]
    few = set(random.Random(3).sample(locs, hp.MIN_PATCHES - 1))
    got = _read(chart, _printer("bed"), (5.0, 0.0), only=few)
    for n in range(1, len(got) + 1):
        v = hp.judge(page, got[:n])
        assert not v["judged"] and not v["beside"] and not v["judged_rows"]
    assert "fewer than" in v["why"] and "not judged" in hp.summary(v)
    # a page of one colour says nothing about where it was read
    flat = [(i, {q: (60.0, 1.0, 2.0) for q in lab}) for i, lab in _read(chart, _printer("bed"))]
    page = hp.Page(_rows(chart), {q: (0.5, 0.5, 0.5) for q in locs})
    v = hp.judge(page, flat)
    assert not v["judged"] and not v["beside"]
    assert hp.judge(None, flat, "the chart names no RGB values")["why"] == \
        "the chart names no RGB values"
    # readings that are no numbers never raise
    assert not hp.judge(page, [(0, {locs[0]: (float("nan"), 0.0, 0.0)})])["judged"]


def test_the_refine_of_scattered_patches_is_judged_when_there_are_enough(charts):
    chart = charts()
    locs = [q for r in _rows(chart) for q, _c in r]
    some = set(random.Random(5).sample(locs, 90))
    page = _page(chart)
    assert _first_refusal(page, _read(chart, _printer("odd"), only=some))[0] is None
    assert _first_refusal(page, _read(chart, _printer("odd"), (5.0, 0.0), 3, only=some))[0]


# ---- in the job --------------------------------------------------------------------------------

def _job(tmp_path, chart, **kw):
    bed = B.Bed(chart.laid())
    job, sim, helper, run = B.bed_job(tmp_path, chart, bed, ask_after_each_step=False,
                                      stamp=f"20261222-{next(STAMPS)}",
                                      aims=B.Bed(chart.laid()).aims(chart.sheet), **kw)
    sim.jitter = False
    assert job.set_options(SPOT).ok and job.hexagonal()
    p = H.Person(job, sim, {J.Confirm.ROW_FAILED: "stop", J.Confirm.ROW_IDENTITY: "right"})
    p.events, p.bed = [], bed
    job.on_progress = p.events.append
    ready_to_read(job, p)
    return job, sim, p


def _records(job):
    return [json.loads(f.read_text(encoding="utf-8"))
            for f in sorted(job.diag.folder.rglob("*.row.json"))]


def _walk(job, p, slip=None, at=3):
    rows = job.rows_left()
    for i in range(len(rows)):
        if slip and i == at:
            p.bed.shift_mm = slip
        r = p.drive(job.read_row())
        if not r.ok:
            return i, r
    return None, r


@pytest.mark.parametrize("slip", [(4.0, 0.0), (-4.0, 0.0), (0.0, 4.0)],
                         ids=["along", "back along", "across"])
def test_the_job_keeps_no_row_read_beside_its_place(tmp_path, charts, slip):
    chart = charts()
    job, sim, p = _job(tmp_path, chart)
    at, r = _walk(job, p, slip)
    assert at is not None and 3 <= at <= 5 and r.reason == "stopped_after_a_failed_row"
    failed = [(c, d) for _s, c, d, *_r in p.asked if c == J.Confirm.ROW_FAILED]
    assert len(failed) == 1 and failed[0][1]["why"] == "page_not_where_aimed"
    assert failed[0][1]["only_end"] and failed[0][1]["aim_again"]
    recs = _records(job)
    kept = sorted({x["row"] for x in recs if x["accepted"]})
    # only rows from before the slip, and the one just before it never (the margin)
    assert kept in ([], [1], [1, 2]), kept
    assert {r for _pg, r in job._aim_vouched} >= {r - 1 for r in kept}
    last = [x for x in recs if x.get("page_place", {}).get("moved_mm")]
    assert last and last[-1]["page_place"]["evidence"] >= hp.EVIDENCE
    assert 0 <= last[-1]["page_place"]["left"] <= hp.MOST_LEFT
    assert 0 <= last[-1]["page_place"]["rows_left"] <= hp.MOST_LEFT_ROWS
    said = [e["what"] for e in p.events if e.get("event") == "row_page_blend" and e["beside"]]
    assert said and "READ BESIDE THEIR PLACE" in said[0]
    assert job.rows_left()[0] == len(kept) + 1
    dropped = set(range(1, at + 1)) - set(kept)
    assert {m["row"] for m in job.rows_not_kept()} == dropped
    # the rule on the way on is the page blend check's: the aims are given up at the homing
    assert job._aims_refused == {0}


def test_the_job_confirms_the_rows_of_a_sheet_that_lies_still(tmp_path, charts):
    job, sim, p = _job(tmp_path, charts())
    at, r = _walk(job, p)
    assert at is None, (at, r.reason)
    n = len(charts().sheet["pages"][0]["strips"])
    assert {row for _pg, row in job._aim_vouched} == set(range(n))
    assert job.rows_read_without_the_page_check() == []


def test_nothing_new_is_sent(tmp_path, charts, monkeypatch):
    """The whole page, with the check and with it switched off: the same lines."""
    wires = []
    for on in (True, False):
        monkeypatch.setattr(hp, "HEX_PLACE_CHECK", on)
        job, sim, p = _job(tmp_path / str(on), charts(count=60))
        assert _walk(job, p)[0] is None
        assert bool(job._aim_vouched) is on
        assert p.drive(job.home()).ok
        wires.append(list(sim.received))
    assert wires[0] == wires[1] and len(wires[0]) > 100


def test_confirmed_rows_stay_after_a_refusal_for_its_place(tmp_path, charts):
    """The existing rule (F2, 4.3.120): rows a passing page check has judged stay when a LATER row
    is refused for a reason about the sheet's place. A honeycomb had no such check before."""
    job, sim, p = _job(tmp_path, charts())
    for _ in range(4):
        assert p.drive(job.read_row()).ok
    vouched = {r for _pg, r in job._aim_vouched}
    assert {0, 1, 2} <= vouched
    plan = type("Plan", (), {"page": 0, "index": 4})()
    dropped, kept, _why = job._unvouched_rows(plan, "reading_implausible")
    assert not set(dropped) & vouched


def test_rows_confirmed_before_a_whole_patchs_slip_are_kept_and_nothing_else(tmp_path, charts):
    """The sheet slips a whole patch: the row identity check refuses the row, End this step. The
    rows this check had confirmed before are kept, the refused one is not."""
    job, sim, p = _job(tmp_path, charts())
    at, r = _walk(job, p, (8.0, 0.0))
    assert at == 3 and r.reason == "stopped_after_a_failed_row"
    failed = [d for _s, c, d, *_r in p.asked if c == J.Confirm.ROW_FAILED]
    assert failed[-1]["why"] == "row_not_in_its_place"
    assert sorted({x["row"] for x in _records(job) if x["accepted"]}) == [1, 2, 3]
    assert job.rows_left()[0] == 4


@pytest.mark.parametrize("kind", ["dual scan", "refine", "second page"])
def test_every_kind_of_sitting_finds_it(tmp_path, charts, kind):
    chart = charts(count=900) if kind == "second page" else charts()
    page = 1 if kind == "second page" else 0
    only = None
    if kind == "refine":
        locs = [q for r in _rows(chart) for q, _c in r]
        only = set(random.Random(2).sample(locs, 80))
    bed = B.Bed(chart.laid(page))
    for slip in (None, (4.0, 0.0)):
        bed.shift_mm = (0.0, 0.0)
        job, sim, helper, run = B.bed_job(
            tmp_path / str(slip), chart, bed, ask_after_each_step=False,
            aims=B.Bed(chart.laid(page)).aims(chart.sheet, page),
            stamp=f"20261222-{next(STAMPS)}")
        if kind == "dual scan":
            from tests.i1io_table.test_dual_table import dual_setup
            job.dual = dual_setup("M1")
        assert job.set_options(SPOT, only_locs=only).ok
        job.page = page
        p = H.Person(job, sim, {J.Confirm.ROW_FAILED: "stop"})
        p.events, p.bed = [], bed
        job.on_progress = p.events.append
        ready_to_read(job, p)
        at, r = _walk(job, p, slip, at=2)
        failed = [d["why"] for _s, c, d, *_r in p.asked if c == J.Confirm.ROW_FAILED]
        if slip is None:
            assert at is None and not failed and job._aim_vouched
        else:
            assert at in (2, 3, 4) and failed == ["page_not_where_aimed"]


def test_the_page_says_it_in_the_honeycombs_words():
    from types import SimpleNamespace as NS

    from ui import i1io_table_window as W
    from workflow import measurement_messages as M
    say = W.TableMeasureWindow._reason
    win = NS(job=NS(hexagonal=lambda: True), _sheet={})
    assert say(win, "page_not_where_aimed") == M.M_I1IO_DRIVE_PAGE_BESIDE_HEX.render()[1]
    win.job.hexagonal = lambda: False
    assert say(win, "page_not_where_aimed") == M.M_I1IO_DRIVE_PAGE_BESIDE.render()[1]


# ---- 4.3.121, the review's round ----------------------------------------------------------------

def _kept(job):
    return sorted({x["row"] for x in _records(job) if x["accepted"]})


def _aim_again(job, p):
    p.bed.shift_mm = (0.0, 0.0)
    assert p.drive(job.home()).ok
    ready_to_read(job, p, ("align",))


def test_rows_clearly_before_a_late_slip_stay_and_are_not_read_again(tmp_path, charts):
    """F2: a slip before the 7th row used to take all six good rows with it."""
    job, sim, p = _job(tmp_path, charts())
    at, r = _walk(job, p, (4.0, 0.0), at=6)
    assert at is not None and 6 <= at <= 7
    kept = _kept(job)
    assert kept and kept == list(range(1, len(kept) + 1)) and 3 <= len(kept) <= 5, kept
    _aim_again(job, p)
    assert job.rows_left()[0] == len(kept) + 1
    assert _walk(job, p)[0] is None and job.rows_left() == []
    assert job.rows_not_kept() == [] and job.rows_kept_in_doubt() == []
    assert job.rows_read_without_the_page_check() == []


def test_a_page_is_refused_once_and_then_kept_and_named(tmp_path, charts):
    """F1 b: aimed again and refused again: a slip is not the likely reason. The rows stay, the check
    judges the page no further, and the ending names the rows and what to look at."""
    job, sim, p = _job(tmp_path, charts())
    assert _walk(job, p, (4.0, 0.0))[0] is not None
    assert job.rows_kept_in_doubt() == []
    _aim_again(job, p)
    n, slipped = len(p.asked), job.rows_left()[4]
    at, r = _walk(job, p, (4.0, 0.0), at=4)
    assert at is None, (at, r.reason)
    assert not [c for _s, c, *_r in p.asked[n:] if c == J.Confirm.ROW_FAILED]
    assert job.rows_left() == [] and len(_kept(job)) == len(charts().sheet["pages"][0]["strips"])
    doubt = job.rows_kept_in_doubt()
    assert len(doubt) == 1 and doubt[0]["page"] == 1 and abs(doubt[0]["row"] - slipped) <= 1, doubt
    # none of them counts as confirmed, and none after them
    assert not {(0, m["row"] - 1) for m in doubt} & job._aim_vouched
    said = [e["what"] for e in p.events if e.get("event") == "row_page_blend"]
    assert sum("NOT REFUSED AGAIN" in t for t in said) == 1 and hp.TWICE in said[-1]
    # that row and every row read after it, said once at that moment (what the person reads:
    # test_4421_the_rows_in_doubt_are_named_as_printed.py)
    strips = len(charts().sheet["pages"][0]["strips"])
    assert doubt[0]["rows"][0] == doubt[0]["row"] and doubt[0]["rows"][-1] == strips
    assert doubt[0]["rows"] == sorted(set(doubt[0]["rows"]))
    [now] = [e for e in p.events if e.get("event") == "page_in_doubt"]
    assert (now["page"], now["row"]) == (1, doubt[0]["row"])


@pytest.mark.parametrize("where", ["summary", "judge", "record", "keep"])
def test_an_error_in_the_check_never_ends_a_sitting(tmp_path, charts, monkeypatch, where):
    """F6."""
    def broken(*_a, **_k):
        raise RuntimeError("provoked")
    if where == "record":
        monkeypatch.setattr(J.TableJob, "_note_page_verdict", broken)
    else:
        monkeypatch.setattr(hp, {"keep": "_keep"}.get(where, where), broken)
    job, sim, p = _job(tmp_path, charts())
    if where == "keep":
        assert _walk(job, p, (4.0, 0.0), at=5)[0] is not None
        assert _kept(job) == []               # none can be told apart: none stays
        return
    assert _walk(job, p)[0] is None
    assert len(_kept(job)) == len(charts().sheet["pages"][0]["strips"])


@pytest.mark.parametrize("then", ["Stop", "unplugged", "problem"])
def test_what_interrupts_after_a_slip_brings_nothing_back(tmp_path, charts, then):
    """At the refused row's page: the page offers "End this step" only, so "Skip it" cannot keep
    a row; a Stop, a problem or an unplugged table leaves the same rows."""
    job, sim, p = _job(tmp_path, charts())
    seen = []

    def on_ask(person, res):
        if res.confirm != J.Confirm.ROW_FAILED:
            return None
        seen.append(res.detail)
        if then == "Stop":
            job.stop_at_next_pause()
        elif then == "unplugged":
            sim.unplugged = True
        else:
            job.report_problem(J.PROBLEM_SOMETHING_WRONG)
        return None
    p.on_ask = on_ask
    _walk(job, p, (4.0, 0.0), at=6)
    assert seen and seen[0]["only_end"]
    kept = _kept(job)
    assert kept == list(range(1, len(kept) + 1)) and len(kept) <= 5, kept
    job.save()
    assert _kept(job) == kept
    job.close()


def test_skip_it_answered_all_the_same_keeps_no_row_read_beside_its_place(tmp_path, charts):
    """No page offers it; the job stays safe if it is answered."""
    job, sim, p = _job(tmp_path, charts())
    p.script[J.Confirm.ROW_FAILED] = "skip"
    for i in range(9):
        if i == 5:
            p.bed.shift_mm = (4.0, 0.0)
        if not job.rows_left() or not p.drive(job.read_row()).ok:
            break
    assert set(_kept(job)) <= {1, 2, 3, 4, 5}


@pytest.mark.parametrize("size", [6.5, 8.0])
@pytest.mark.parametrize("ink", [1.0, 1.5, 0.75])
def test_a_calibration_chart_as_create_chart_makes_it_is_read_whole(tmp_path, monkeypatch, size, ink):
    """F1: each ink's ramp in order on strips of its own, 50 steps, tone curves of other inks: the
    unmoved sheet was refused again and again. Not judged now: 4.3.120's behaviour."""
    plain = B.spectrum_of
    ramps = [(100.0, 100.0, 100.0)] + [c for c in RAMPS if c != (100.0, 100.0, 100.0)]
    chart = B.build_chart(tmp_path / "c", colours=ramps, i1io_hex=True, i1io_hex_turned=True,
                          i1io_limits=2, patch_w=size, patch_h=size, randomize=False,
                          ramps_per_strip=True)

    def spectrum(lin):
        v = [min(1.0, max(0.0, float(x))) for x in lin]
        dev = [x * 12.92 if x <= .0031308 else 1.055 * x ** (1 / 2.4) - .055 for x in v]
        return plain([10 ** -(1.5 * (1 - d) ** (ink * k)) for d, k in zip(dev, (1.0, .9, 1.1))])
    monkeypatch.setattr(B, "spectrum_of", spectrum)
    job, sim, p = _job(tmp_path, chart)
    at, r = _walk(job, p)
    assert at is None, (at, r.reason)
    assert not job._aim_vouched and not job._place_refused
    whys = [x["page_blend"]["why"] for x in _records(job) if x.get("page_blend")]
    assert whys and all("single inks or greys" in w for w in whys)


@pytest.mark.parametrize("run_type", ["verification", "profile"])
@pytest.mark.parametrize("dual", [False, True], ids=["one lamp", "dual scan"])
def test_a_verification_and_a_dual_scan_keep_the_rows_before_the_slip(tmp_path, run_type, dual):
    from tests.i1io_table import test_4419_hex_aim_check as HX
    from tests.i1io_table import test_4419_turned_sheet_squares as SQ
    chart = B.build_chart(tmp_path / "chart", count=200, patch_w=8.0, patch_h=8.0, i1io_hex=True,
                          i1io_hex_turned=True)
    place = HX._place(tmp_path / "place", chart, run_type)
    bed = B.Bed(chart.laid(0))
    job, sim, _h, p = SQ._start(tmp_path / "place", chart, place, SQ.FIRST, ("-p",), bed=bed,
                                dual=dual)
    ready_to_read(job, p)
    p.script[J.Confirm.ROW_FAILED] = "stop"
    for i in range(len(job.rows_left())):
        if i == 5:
            bed.shift_mm = (4.0, 0.0)
        r = p.drive(job.read_row())
        if not r.ok:
            break
    failed = [d["why"] for _s, c, d, *_r in p.asked if c == J.Confirm.ROW_FAILED]
    assert i in (5, 6) and failed == ["page_not_where_aimed"], (i, failed)
    kept = _kept(job)
    assert kept == list(range(1, len(kept) + 1)) and 1 <= len(kept) <= 4, kept
    job.close()


def test_the_table_log_names_every_row_that_is_missing(tmp_path, charts):
    """F6: "Missing on this page: row 4", though rows 1 to 3 had gone with it."""
    from types import SimpleNamespace as NS

    from ui import i1io_table_window as W
    job, sim, p = _job(tmp_path, charts())
    at, _r = _walk(job, p, (4.0, 0.0))
    n = len(charts().sheet["pages"][0]["strips"])
    text = W.TableMeasureWindow.state_text(NS(job=job, _sheet=job.sheet,
                                              _rows_on_page=lambda: n,
                                              _labels_of=lambda _p: lambda _one, row: "ABCDEFGHIJ"[row - 1]))
    line = next(t for t in text.splitlines() if t.startswith("Missing on this page"))
    want = sorted(({m["row"] for m in job.rows_not_kept()} | {at + 1}))
    assert len(want) > 1 and line == f"Missing on this page: rows {W.row_ranges(want, lambda r: 'ABCDEFGHIJ'[r - 1])}."


@pytest.mark.parametrize("creep", [((3.5, 0.0), (5.0, 0.0)), ((0.0, 6.0), (0.0, 6.0))],
                         ids=["3.5 mm along, then 5", "a row pitch across"])
def test_what_4395_could_not_see_is_found_earlier(tmp_path, charts, creep):
    """The two sittings of test_4395 that end differently with this check on: a sheet that crept along
    the rows (rows 3 to 5 passed their identity check there), and one the person calls the right one
    though it lies a row off. Both are refused within two rows of the move."""
    job, sim, p = _job(tmp_path, charts(count=300))
    for i in range(7):
        if i == 2:
            p.bed.shift_mm = creep[0]
        if i == 5:
            p.bed.shift_mm = creep[1]
        if not p.drive(job.read_row()).ok:
            break
    failed = [d for _s, c, d, *_r in p.asked if c == J.Confirm.ROW_FAILED]
    assert i in (2, 3, 4) and failed[-1]["why"] == "page_not_where_aimed", (i, failed)
    assert set(_kept(job)) <= {1, 2}


@pytest.mark.parametrize("why", ["row_not_in_its_place", "strip_placement_not_confirmed",
                                 "reading_implausible", "something_added_later", None])
def test_whatever_refuses_a_later_row_the_confirmed_rows_stay(tmp_path, charts, why):
    """test_4395 holds that nothing stays after these on a honeycomb NO check has judged."""
    job, sim, p = _job(tmp_path, charts())
    for _ in range(3):
        assert p.drive(job.read_row()).ok
    plan = type("Plan", (), {"page": 0, "index": 3})()
    job._drop_unvouched_rows(plan, why=why, beside=False)
    assert _kept(job) == [1, 2, 3]
