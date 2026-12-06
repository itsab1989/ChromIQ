"""4.3.95 (speed, TABLE SAFETY CODE): the move check of the table job gives the same answers.

``TableJob._seg_visited`` decides whether a move's swept rectangle lies on ground the arm was
already driven to (the first-visit rule, the re-judged move after a question, the automatic
second move beside a target, the strip row's own move check). Up to 4.3.94 it tested every
point of a 1 mm grid against every rectangle the sitting had driven, a list that grows by one
with every move: about 14 ms per move after a dozen rows, and quadratic over a sitting. 4.3.95
answers from one region when one holds the whole rectangle, and otherwise tests the grid
points against only the rectangles that reach it.

Basti's rule for speedups: prove identical behaviour. Two nets:

1. THE FUNCTION: the old code (kept verbatim in move_trace.py) and the new one give the same
   answer on tens of thousands of random moves against random driven records and reach
   records, with coordinates on a coarse lattice so that edges touch exactly.
2. WHOLE SITTINGS: every scenario of move_trace.py (1960-patch honeycombs zigzag and straight
   and their two pages, a rectangular chart in strips and patch by patch, "Complete it" after
   an interrupted sitting, a dropped row read again, rows read again, a dual row, an arrival
   beside its target, the first-visit question answered yes and refused, a sheet refused at
   the alignment) is recorded with the old and with the new move check: every line sent to
   the simulated table and its virtual time, every step result, every question, every move
   check with its answer, the state after every step, the driven record, the measurement.
   The two recordings must be equal.
"""
from __future__ import annotations

import random

import pytest

from tests.i1io_table import job_harness as H
from tests.i1io_table import move_trace as M
from workflow.i1io.table import geometry as geo
from workflow.i1io.table import job as J
from workflow.i1io.table import reach as rc


# ---- 1. the function ---------------------------------------------------------------------------

def _rand_point(rng, lattice):
    # around the recorded boxes, the target area and beyond, on a lattice so that edges meet
    x = rng.randrange(-2600, 3000, lattice)
    y = rng.randrange(-200, 3600, lattice)
    return (x + rng.choice((0, 0, 0, 1, -1)), y + rng.choice((0, 0, 0, 1, -1)))


def _rand_driven(rng, n, lattice):
    out = []
    for _k in range(n):
        a = _rand_point(rng, lattice)
        if rng.random() < 0.5:     # a move's own rectangle: a line or a small box
            b = (a[0] + rng.choice((0, rng.randrange(-900, 900, lattice))),
                 a[1] + rng.choice((0, rng.randrange(-300, 300, lattice))))
        else:                      # a first-visit "yes": a widened rectangle
            b = _rand_point(rng, lattice)
            a, b = ((min(a[0], b[0]) - 10, min(a[1], b[1]) - 10),
                    (max(a[0], b[0]) + 10, max(a[1], b[1]) + 10))
        out.append((a, b) if rng.random() < 0.5 else (b, a))
    return out


def _rand_reach(rng):
    if rng.random() < 0.25:
        return None
    return rc.Reach(front_y=rng.randrange(1500, 3600, 10),
                    right_end_x=rng.randrange(-1800, -1000, 10),
                    left_x=rng.choice((None, rng.randrange(1500, 2600, 10))),
                    motor_front_y=rng.choice((None, rng.randrange(1500, 3600, 10))))


@pytest.fixture(scope="module")
def bare_job():
    job, _sim, _t = H.make_job()
    return job


@pytest.mark.parametrize("seed", range(8))
def test_old_and_new_give_the_same_answer_on_random_moves(bare_job, seed):
    rng = random.Random(4395 + seed)
    job = bare_job
    seen = {True: 0, False: 0}
    for _case in range(20):
        lattice = rng.choice((5, 10, 50))
        job.driven = _rand_driven(rng, rng.choice((0, 1, 3, 20, 200)), lattice)
        job.reach = _rand_reach(rng)
        for _m in range(40):
            a = _rand_point(rng, lattice)
            kind = rng.random()
            if kind < 0.3 and job.driven:          # a move inside or along a driven rectangle
                p, q = rng.choice(job.driven)
                b = (rng.choice((p[0], q[0])), rng.choice((p[1], q[1])))
                a = (rng.choice((p[0], q[0], a[0])), rng.choice((p[1], q[1], a[1])))
            elif kind < 0.5:                       # a row: one axis only
                b = (a[0] + rng.randrange(-3000, 3000, lattice), a[1])
            elif kind < 0.6:
                b = a                              # no move at all
            else:
                b = _rand_point(rng, lattice)
            old = M.old_seg_visited(job, a, b)
            new = M.NEW_SEG_VISITED(job, a, b)
            assert old == new, (a, b, job.driven, job.reach)
            seen[old] += 1
    # both answers were met many times (the net is not one-sided)
    assert seen[True] > 100 and seen[False] > 100, seen


def test_old_and_new_agree_on_every_edge_of_a_recorded_box(bare_job):
    """The recorded boxes (geometry.DRIVEN) and the known ground are closed at their edges: a
    move that ends ON an edge is visited, one unit beyond is not (when nothing else holds it)."""
    job = bare_job
    job.driven = []
    for reach in (None, rc.Reach()):
        job.reach = reach
        for box in geo.DRIVEN:
            for dx0 in (-1, 0, 1):
                for dx1 in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        a = (box.xmin + dx0, box.ymin + dy)
                        b = (box.xmax + dx1, box.ymax - dy)
                        assert M.old_seg_visited(job, a, b) == M.NEW_SEG_VISITED(job, a, b), \
                            (box, a, b, reach)


def test_the_new_check_does_not_test_every_driven_rectangle_at_every_point(bare_job):
    """What the change is for: with 3000 driven rectangles, none holding the move, the old code
    made points x rectangles tests; the new one tests each rectangle once."""
    job = bare_job
    job.reach = None
    job.driven = [((-2500 + k, 3500), (-2500 + k, 3500)) for k in range(3000)]
    a, b = (-1000, 700), (1000, 700)        # outside every recorded box and driven point
    calls = {"n": 0}
    real = J._rect_contains

    def counting(r, p):
        calls["n"] += 1
        return real(r, p)
    J._rect_contains = counting
    try:
        old = M.old_seg_visited(job, a, b)
        n_old = calls["n"]
        calls["n"] = 0
        new = M.NEW_SEG_VISITED(job, a, b)
        n_new = calls["n"]
    finally:
        J._rect_contains = real
    assert old is new is False
    assert n_old == 3000 and n_new == 0       # the first grid point fails in both


# ---- 2. whole sittings -------------------------------------------------------------------------

@pytest.fixture(scope="module")
def sheets(tmp_path_factory):
    t = tmp_path_factory.mktemp("move_trace_charts")
    return {k: M.build_sheet(k, t / k, n=(600 if k == "rect" else 1960))
            for k in ("hexz", "hexs", "rect")}


def _params():
    out = []
    for name in M.NAMES:
        marks = (pytest.mark.slow,) if name in M.BIG else ()
        out.append(pytest.param(name, marks=marks, id=name))
    return out


@pytest.mark.parametrize("name", _params())
def test_a_whole_sitting_is_the_same_with_the_old_and_the_new_check(sheets, tmp_path, name):
    old = M.record_all("old", sheets, tmp_path, which=(name,))[name]
    new = M.record_all("new", sheets, tmp_path, which=(name,))[name]
    for part in (("first", "second") if "first" in old else (None,)):
        o = old[part] if part else old
        n = new[part] if part else new
        for key in o:
            assert o[key] == n[key], (name, part, key)
        assert o["sent"], name                       # the table was really driven
    s = M.summary(old)
    s = s["second"] if "second" in s else s
    # each scenario does what its name says (the recordings are not empty shells)
    if "refused" in name:
        assert "first_visit_declined" in s["refused"] and s["false"] > 0
    elif name == "hex_straight_laid_too_far_forward":
        assert "sheet_to_be_laid_further_back" in s["refused"]
    else:
        assert s["measurement"] or name.startswith("two_page"), s
        assert s["move_checks"] > 0
    if name.startswith("no_known_ground_first_visit_yes"):
        assert s["first_visit_asked"] > 0 and s["false"] > 0 and s["true"] > 0
    if name == "arrival_beside":
        assert old["steps"][-1]["state"]["beside_retries"] == 2
    if name == "row_dropped_read_again_spot":
        assert J.Confirm.ROW_FAILED in [a[1] for a in old["asked"]]
    if name in ("hex_zigzag_1960", "hex_straight_1960"):
        assert s["move_checks"] > 3900 and s["max_driven"] >= 1959
    if name == "hex_zigzag_1960":
        assert any(st["step"] == "next_page" and st["kind"] == J.Kind.OK for st in old["steps"])
