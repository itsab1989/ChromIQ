"""THE PAGE BLEND CHECK COUNTS AS JUDGED ONLY THE ROWS IT REALLY TESTED (after 4.3.72).

Two gaps an independent review found (REVIEW_LONE, point 6), both against the specification
(``docs/design/i1io_table_support.md``, the page blend check: "Not judged ... rows whose neighbours
differ by less than 12 dE76"), and both deciding which rows stay at End this step after a failed row
("rows a passing check judged stay"):

1. ``measure_chart.blend_share`` skips a pair of neighbouring rows whose fitted colours differ by
   less than ``BLEND_MIN_DIFF`` (12 dE76): it never tests either for the other's colour. The page
   check still counted every row of the run as judged, so a row it never tested was vouched for
   and kept. Now ``blend_share(fitted=)`` says which rows it tested and only those are judged; a
   page where it tested none is "not judged".
2. ``measure_chart.blend_groups`` cut each run of neighbouring rows to the length of its FIRST
   row: a short first row left the full rows after it unjudged (and a row of another length in the
   middle made the rows on either side of it count as neighbours). Now a row of another length
   ends one run and starts the next.

START (``strip_choice.lone_strips``) asks the same ``blend_groups``. It cannot foresee gap 1: the
difference is measured on the map the check fits to the READINGS. So START never names a strip the
check then judged, and the ending names, beside START's strips, the ones whose neighbours turned out
too alike to test. Nothing new is sent to the table.
"""
from __future__ import annotations

import itertools
import json

import numpy as np
import pytest

from tests.i1io_table import bed_sim as B
from tests.i1io_table import job_harness as H
from tests.i1io_table.test_4369_the_page_blend_check import _fail_row, _read_whole_page
from tests.i1io_table.test_job_reading import ready_to_read
from tests.i1io_table.test_only_strips_start_and_end_agree import _label, _locs, _sheet
from workflow.i1io import measure_chart as mc
from workflow.i1io import strip_choice as sc
from workflow.i1io.table import job as J
from workflow.i1io.table import page_blend as pb

STRIP = ["-v", "-c", "1", "chart"]


def _page(lens, twins=(), share=0.0, seed=3, noise=0.3):
    """``(rows, measured, expected)`` of one page: row k has ``lens[k]`` patches (0: not read);
    a row in *twins* repeats the colours of the row above it within 2 dE76; with *share* every
    row is read that much on the row below it (a sheet across from its aims)."""
    rng = np.random.default_rng(seed)
    exp: "dict[int, list]" = {}
    for k, n in enumerate(lens):
        if k in twins:
            exp[k] = [np.array(exp[k - 1][c]) + rng.normal(0, 1.0, 3) for c in range(n)]
        else:
            exp[k] = [rng.uniform([20, -60, -60], [95, 60, 60]) for _ in range(n)]
    rows = {k: [f"R{k}C{c}" for c in range(n)] for k, n in enumerate(lens) if n}
    expected = {q: tuple(exp[k][c]) for k, locs in rows.items() for c, q in enumerate(locs)}
    measured = {}
    for k, locs in rows.items():
        nb = k + 1 if k + 1 in rows and len(rows[k + 1]) == len(locs) else k
        for c, q in enumerate(locs):
            v = (1 - share) * exp[k][c] + share * exp[nb][c]
            measured[q] = tuple(0.9 * v + 2.0 + rng.normal(0, noise, 3))
    return rows, measured, expected


# ---- 1. a pair the check skipped is not judged ---------------------------------------------------

def test_blend_share_says_which_rows_it_tested_and_answers_the_same():
    for seed in range(12):
        rows, m, e = _page([24] * 5, twins=(2,) if seed % 2 else (), seed=seed,
                           share=0.3 if seed % 3 == 0 else 0.0)
        E = np.array([e[rows[r][c]] for c in range(24) for r in range(5)], float)
        M = np.array([m[rows[r][c]] for c in range(24) for r in range(5)], float)
        fitted: "set[int]" = set()
        assert mc.blend_share(E, M, 5, 24, fitted=fitted) == mc.blend_share(E, M, 5, 24)
        assert fitted == set(range(5))
    # rows 1 and 2 alike, and a page of only those two: neither is tested
    rows, m, e = _page([24, 24], twins=(1,))
    E = np.array([e[rows[r][c]] for c in range(24) for r in range(2)], float)
    M = np.array([m[rows[r][c]] for c in range(24) for r in range(2)], float)
    fitted = set()
    mc.blend_share(E, M, 2, 24, fitted=fitted)
    assert fitted == set()


def test_a_pair_of_alike_rows_alone_is_not_judged():
    rows, m, e = _page([24, 24], twins=(1,))
    v = pb.judge(rows, m, e)
    assert not v["judged"] and not v["beside"] and v["judged_rows"] == []
    assert v["why"] == "the neighbouring rows differ by less than 12 dE76"
    assert pb.summary(v) == ("page blend check: not judged: the neighbouring rows differ by less "
                             "than 12 dE76")


def test_a_row_whose_only_neighbour_is_alike_is_not_among_the_judged_rows():
    """Rows 1 and 2 alike, rows 3 and 4 different: row 1 (its only neighbour alike) is not judged;
    row 2 is, against row 3. The share and its row are what they were."""
    rows, m, e = _page([24] * 4, twins=(1,))
    v = pb.judge(rows, m, e)
    assert v["judged"] and not v["beside"]
    assert v["judged_rows"] == [1, 2, 3]


def test_alike_rows_in_the_middle_leave_the_rest_judged():
    rows, m, e = _page([24] * 6, twins=(3,))
    v = pb.judge(rows, m, e)
    assert v["judged_rows"] == [0, 1, 2, 3, 4, 5]     # 2 and 3 each have another neighbour
    rows, m, e = _page([24] * 6, twins=(3, 4))        # 2, 3 and 4 alike: 3 has none
    v = pb.judge(rows, m, e)
    assert v["judged_rows"] == [0, 1, 2, 4, 5]


def test_a_blended_page_is_still_found_beside_alike_rows():
    rows, m, e = _page([24] * 6, twins=(1,), share=0.36)
    v = pb.judge(rows, m, e)
    assert v["judged"] and v["beside"], v


# ---- 2. a short first row does not hide the rows after it ---------------------------------------

@pytest.mark.parametrize("lens, groups", [
    ({0: 6, 1: 6, 2: 6}, [[0, 1, 2]]),
    ({0: 4, 1: 6, 2: 6, 3: 6}, [[1, 2, 3]]),           # the review's case: a short FIRST row
    ({0: 6, 1: 6, 2: 4}, [[0, 1]]),                     # a short last row (as before)
    ({0: 6, 1: 4, 2: 6, 3: 6}, [[2, 3]]),               # rows 0 and 2 are not neighbours
    ({0: 6, 1: 6, 2: 4, 3: 4}, [[0, 1], [2, 3]]),
    ({0: 6, 1: 4, 2: 6}, []),
    ({0: 6, 2: 6, 3: 6}, [[2, 3]]),                     # a gap ends a run, as before
    ({0: 6}, []),
])
def test_blend_groups(lens, groups):
    rows = {k: [f"R{k}C{c}" for c in range(n)] for k, n in lens.items()}
    assert mc.blend_groups(rows) == groups


def test_a_short_first_row_is_unjudged_and_the_full_rows_after_it_are_judged():
    rows, m, e = _page([10, 24, 24, 24])
    v = pb.judge(rows, m, e)
    assert v["judged"] and v["judged_rows"] == [1, 2, 3]


def test_a_sheet_across_from_its_aims_is_found_behind_a_short_first_row():
    """Until 4.3.72 this page was "not judged" (the run cut to the first row's 10 patches)."""
    rows, m, e = _page([10, 24, 24, 24, 24], share=0.36)
    v = pb.judge(rows, m, e)
    assert v["judged"] and v["beside"], v


def test_start_and_the_ending_agree_on_a_short_first_strip():
    """START's prediction asks the same groups: with strip A short, A alone is named (before, A,
    B and C were named, and the check judged none of them)."""
    from tests.i1io_table.test_only_strips_start_and_end_agree import _agree
    sheet = _sheet([4, 4])
    for q in sheet["pages"][0]["strips"][0]["patches"][3:]:
        sheet["pages"][0]["strips"][0]["patches"].remove(q)
    assert _agree(sheet, set("ABC")) == ["A"]
    assert _agree(sheet, set("AB")) == ["A", "B"]


# ---- START and the ending, with alike neighbours ------------------------------------------------

def _vouched(sheet, labels, twins, seed=7) -> "set[str]":
    """As ``_what_the_check_vouches_for``, with the strips in *twins* alike to the strip above
    them (on the paper, so in what is expected and in what is read)."""
    rng = np.random.default_rng(seed)
    want = _locs(sheet, labels)
    out: "set[str]" = set()
    k = 0
    for page in sheet["pages"]:
        expected, measured, rows, prev = {}, {}, {}, None
        for r, st in enumerate(page["strips"]):
            locs = [q["loc"] for q in st["patches"]]
            name = _label(k)
            k += 1
            for c, q in enumerate(locs):
                expected[q] = (tuple(np.array(expected[prev[c]]) + rng.normal(0, 1.0, 3))
                               if name in twins and prev else
                               tuple(rng.uniform([20, -60, -60], [95, 60, 60])))
            prev = locs
            if not all(q in want for q in locs):
                continue
            for q in locs:
                measured[q] = tuple(0.9 * np.array(expected[q]) + 2.0 + rng.normal(0, 0.3, 3))
            rows[r] = locs
            v = pb.judge(dict(rows), measured, expected)
            assert not v["beside"], v
            if v["judged"]:
                out |= {J._strip_of(rows[x][0]) for x in v["judged_rows"]}
    return out


def test_alike_neighbours_are_named_at_the_end_and_start_never_names_a_judged_strip():
    """Every choice of one to four strips of a 2 + 3 + 3 chart, with strips C and E alike to the
    strip above them: START's strips are always among the ending's; the ending adds exactly the
    strips whose every chosen neighbour is alike."""
    sheet = _sheet([2, 3, 3])
    strips = [_label(i) for i in range(8)]
    twins = {"D", "G"}                    # D alike to C (page 2), G alike to F (page 3)
    extra_seen = set()
    for n in range(1, 5):
        for labels in itertools.combinations(strips, n):
            labels = set(labels)
            lone = set(sc.lone_strips(_locs(sheet, labels), sheet, J._strip_of))
            unchecked = labels - _vouched(sheet, labels, twins)
            assert lone <= unchecked, (sorted(labels), lone, unchecked)
            extra_seen |= unchecked - lone
            for s in unchecked - lone:
                assert s in {"C", "D", "F", "G"}, (sorted(labels), s)
    assert extra_seen == {"C", "D", "F", "G"}
    # the plain case: C and D alone are neighbours START cannot fault, and neither is judged
    labels = {"C", "D"}
    assert sc.lone_strips(_locs(sheet, labels), sheet, J._strip_of) == []
    assert labels - _vouched(sheet, labels, twins) == {"C", "D"}


# ---- in the job: End this step after a failed row re-reads what the check never tested ---------

def _alike_chart(tmp_path, count=192):
    """A chart of near-identical light colours (a pale tint ladder): every pair of neighbouring
    rows differs by far less than 12 dE76, so the page check tests none of them."""
    rnd = np.random.default_rng(11)
    colours = [tuple(float(x) for x in np.clip(rnd.normal([88, 86, 84], 1.5), 0, 100))
               for _ in range(count)]
    return B.build_chart(tmp_path, count=count, colours=colours)


def _job(tmp_path, ch, script=None):
    bed = B.Bed(ch.laid(), shift_mm=(0.0, 0.0))
    job, sim, helper, run = B.bed_job(tmp_path, ch, bed, ask_after_each_step=False,
                                      aims=B.Bed(ch.laid()).aims(ch.sheet))
    assert job.set_options(STRIP).ok
    p = H.Person(job, sim, {J.Confirm.ROW_FAILED: "skip", J.Confirm.ROW_FAILED_STRIP: "skip",
                            J.Confirm.ROW_IDENTITY: "right", **(script or {})})
    ready_to_read(job, p)
    return job, sim, p


def _records(job):
    return [json.loads(f.read_text(encoding="utf-8"))
            for f in sorted(job.diag.folder.rglob("*.row.json"))]


def test_alike_rows_are_not_judged_and_end_this_step_reads_them_again(tmp_path, monkeypatch):
    """Rows 1 to 3 of a chart of alike colours read, row 4 refused by the placement check, End
    this step: the check tested none of rows 1 to 3, so none is kept; they are read again after
    the new aims. Until 4.3.72 all three stayed as if the check had vouched for them."""
    ch = _alike_chart(tmp_path / "c")
    job, sim, p = _job(tmp_path / "j", ch, {J.Confirm.ROW_FAILED_STRIP: "stop"})
    _fail_row(monkeypatch, 4)
    _read_whole_page(job, p)
    recs = _records(job)
    assert {r["row"] for r in recs if r["accepted"]} == set()
    assert {r["row"] for r in recs if r.get("dropped_later") == J.UNVOUCHED} == {1, 2, 3}
    judged = [r["page_blend"] for r in recs if r["row"] in (2, 3)]
    assert judged and all(not b["judged"] and "differ by less than 12 dE76" in b["why"]
                          for b in judged)


def test_alike_rows_read_whole_are_named_by_the_ending(tmp_path):
    ch = _alike_chart(tmp_path / "c", count=96)
    job, sim, p = _job(tmp_path / "j", ch)
    rows = _read_whole_page(job, p)
    assert rows and all(r.ok for r in rows)
    named = {(r["page"], r["row"]) for r in job.rows_read_without_the_page_check()}
    n = len(ch.sheet["pages"][0]["strips"])
    assert named == {(1, k) for k in range(1, n + 1)}
    assert job._blend_vouched_sitting == set()
