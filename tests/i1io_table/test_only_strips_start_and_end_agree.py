"""ONLY THESE STRIPS: START and the ending name the SAME strips read without the page check.

The fault (showcase of 4.3.71, a 44-strip chart of two A4 pages, "A-G,K,Z"): START said "Strips K
and Z have no neighbour in your choice, so the page check cannot tell ...", and the ending said only
"This strip was read without the page check: Z." START was true. The page blend check fits RUNS of
two or more neighbouring rows of one length (``strip_choice.blend_groups``); K, alone among the
chosen rows of page 1, was never in a run, but the job vouched for every row of the page once the
run A-G passed. It never judged K against anything, measured or expected. Now the check returns
the rows it really fitted (``judged_rows``) and only those are vouched for, in the ending's list
AND in the set that End this step after a failed row keeps (safety review 81c, F2: "rows a passing
check judged stay"). START asks the same function, so the two cannot drift apart.
"""
from __future__ import annotations

import itertools
import json

import numpy as np
import pytest

from tests.i1io_table import bed_sim as B
from tests.i1io_table import job_harness as H
from tests.i1io_table.test_job_reading import read_page, ready_to_read
from workflow.i1io import strip_choice as sc
from workflow.i1io.table import job as J
from workflow.i1io.table import page_blend as pb

STRIP = ["-v", "-c", "1", "chart"]
SPOT = ["-v", "-c", "1", "-p", "chart"]
COMPACT = {"patch_h": 8.0, "patch_w": 8.0, "spacer_width": 1.0, "i1io_limits": 2}


# ---- the rule itself, on sheets of any shape ----------------------------------------------------

def _label(i: int) -> str:
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def _sheet(rows_per_page, cols=6, short_last=None, pieces=False):
    """A sheet of strips A, B, ... laid page by page, *cols* patches each (the chart's last strip
    *short_last* patches when given)."""
    total = sum(rows_per_page)
    pages, k = [], 0
    for n in rows_per_page:
        strips = []
        for _ in range(n):
            m = short_last if (short_last and k == total - 1) else cols
            strips.append({"patches": [{"loc": f"{_label(k)}{c + 1}"} for c in range(m)]})
            k += 1
        pages.append({"strips": strips})
    out = {"pages": pages}
    if pieces:
        out["sheet"] = {"pieces": len(pages)}
    return out


def _locs(sheet, labels) -> "set[str]":
    return {q["loc"] for pg in sheet["pages"] for st in pg["strips"] for q in st["patches"]
            if J._strip_of(q["loc"]) in labels}


def _what_the_check_vouches_for(sheet, labels, seed=7) -> "set[str]":
    """The strips the job's own call of the check vouches for when every chosen row is read whole,
    in reading order, on a right sheet: ``judge`` after each row over the rows read so far, the
    union of its ``judged_rows`` when it passes (as ``TableJob._judge_page``)."""
    rng = np.random.default_rng(seed)
    want = _locs(sheet, labels)
    vouched: "set[str]" = set()
    for page in sheet["pages"]:
        expected, measured, rows = {}, {}, {}
        for k, st in enumerate(page["strips"]):
            locs = [q["loc"] for q in st["patches"]]
            for q in locs:
                expected[q] = tuple(rng.uniform([20, -60, -60], [95, 60, 60]))
            if not locs or not all(q in want for q in locs):
                continue
            for q in locs:
                measured[q] = tuple(0.9 * np.array(expected[q]) + 2.0
                                    + rng.normal(0, 0.3, 3))
            rows[k] = locs
            v = pb.judge(dict(rows), measured, expected)
            assert not v["beside"], v
            if v["judged"]:
                vouched |= {J._strip_of(rows[r][0]) for r in v["judged_rows"]}
    return vouched


def _agree(sheet, labels):
    lone = sc.lone_strips(_locs(sheet, labels), sheet, J._strip_of)
    unchecked = set(labels) - _what_the_check_vouches_for(sheet, labels)
    assert set(lone) == unchecked, (sorted(labels), lone, sorted(unchecked))
    return lone


def test_the_showcase_case_names_k_and_z_on_both_sides():
    sheet = _sheet([22, 22])
    labels = set("ABCDEFG") | {"K", "Z"}
    assert _agree(sheet, labels) == ["K", "Z"]


@pytest.mark.parametrize("labels, lone", [
    ({"A"}, ["A"]),                         # the first strip of the chart, alone
    ({"L"}, ["L"]),                         # the last strip of the chart (and of page 2)
    ({"F"}, ["F"]),                         # the last row of page 1
    ({"G"}, ["G"]),                         # the first row of page 2
    ({"F", "G"}, ["F", "G"]),               # neighbours in the chart, but on two pages
    ({"A", "B"}, []),                       # a pair
    ({"E", "F"}, []),                       # a pair ending at a page's last row
    ({"K", "L"}, []),                       # the chart's last pair
    ({"A", "C", "E"}, ["A", "C", "E"]),     # gaps of one
    ({"A", "B", "D", "G", "H", "L"}, ["D", "L"]),
])
def test_singles_pairs_and_page_edges(labels, lone):
    assert _agree(_sheet([6, 6]), labels) == lone


@pytest.mark.parametrize("pieces", [False, True], ids=["pages", "pieces"])
def test_every_choice_of_a_small_two_page_chart(pieces):
    """Every choice of one to four strips of a 2 + 3 + 3 chart (three pages, or three pieces)."""
    sheet = _sheet([2, 3, 3], pieces=pieces)
    strips = [_label(i) for i in range(8)]
    for n in range(1, 5):
        for labels in itertools.combinations(strips, n):
            _agree(sheet, set(labels))


def test_a_short_last_strip_is_not_a_neighbour_of_a_full_one():
    """The check fits rows of one length only: the chart's short last strip beside a full one is
    read without the check, and START says so (before the fix START called them neighbours)."""
    sheet = _sheet([4, 4], short_last=3)
    assert _agree(sheet, {"G", "H"}) == ["G", "H"]
    assert _agree(sheet, {"F", "G", "H"}) == ["H"]


# ---- in the job, on the bed that reads what lies on it ------------------------------------------

def _bed_job(tmp_path, layout, kind, chosen_rows):
    ch = B.build_chart(tmp_path, count=192, **(COMPACT if layout == "compact" else {}))
    rows = ch.sheet["pages"][0]["strips"]
    labels = {J._strip_of(rows[k]["patches"][0]["loc"]) for k in chosen_rows}
    want = _locs(ch.sheet, labels)
    bed = B.Bed(ch.laid(), shift_mm=(0.0, 0.0))
    job, sim, helper, run = B.bed_job(tmp_path, ch, bed, ask_after_each_step=False,
                                      aims=B.Bed(ch.laid()).aims(ch.sheet))
    assert job.set_options(SPOT if kind == "spot" else STRIP, chosen_strips=want).ok
    p = H.Person(job, sim, {J.Confirm.ROW_FAILED: "skip", J.Confirm.ROW_FAILED_STRIP: "skip",
                            J.Confirm.ROW_IDENTITY: "right"})
    ready_to_read(job, p)
    return job, p, ch, want


@pytest.mark.parametrize("layout, kind", [("standard", "strip"), ("standard", "spot"),
                                          ("compact", "spot")])
def test_the_job_names_what_start_named(tmp_path, layout, kind):
    """Rows 1 to 3, the last row but two alone and the page's last row: START names those two; the
    ending's list (from the job) is the same strips, and the lone rows' records say the check did
    not fit them."""
    ch0 = B.build_chart(tmp_path / "probe", count=192,
                        **(COMPACT if layout == "compact" else {}))
    last = len(ch0.sheet["pages"][0]["strips"]) - 1
    assert last >= 5
    job, p, ch, want = _bed_job(tmp_path / "job", layout, kind, [0, 1, 2, last - 2, last])
    lone = sc.lone_strips(want, ch.sheet, J._strip_of)
    assert len(lone) == 2
    rows = read_page(job, p)
    assert rows and all(r.ok for r in rows), [(r.reason, r.detail) for r in rows]
    named = []
    for r in job.end_state()["read_without_the_page_check"]:
        s = J._strip_of(r["loc"])
        if s not in named:
            named.append(s)
    assert named == lone
    recs = [json.loads(f.read_text(encoding="utf-8"))
            for f in sorted(job.diag.folder.rglob("*.row.json"))]
    assert any(r.get("page_blend", {}).get("judged") for r in recs)


def test_end_this_step_after_a_failure_reads_the_lone_row_again(tmp_path, monkeypatch):
    """Safety review 81c, F2 ("rows a passing check judged stay"): rows 1 to 3 judged and passing,
    row 5 read alone on the same page (never judged), row 7 refused by the placement check, End
    this step: rows 1 to 3 stay, row 5 is emptied and read again after the new aims. Before the
    fix row 5 was kept as if the check had vouched for it."""
    from tests.i1io_table.test_4369_the_page_blend_check import _fail_row
    job, p, ch, want = _bed_job(tmp_path, "standard", "strip", [0, 1, 2, 4, 6])
    p.script[J.Confirm.ROW_FAILED_STRIP] = "stop"
    _fail_row(monkeypatch, 5)
    for _ in range(20):
        if not job.rows_left():
            break
        if not p.drive(job.read_row()).ok:
            break
    recs = [json.loads(f.read_text(encoding="utf-8"))
            for f in sorted(job.diag.folder.rglob("*.row.json"))]
    kept = {r["row"] for r in recs if r["accepted"]}
    assert kept == {1, 2, 3}
    assert any(r["row"] == 5 and r.get("dropped_later") == J.UNVOUCHED for r in recs)
