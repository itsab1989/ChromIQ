"""4.3.122 (issue 129): WHAT THE LOGS AND THE PAGE SAY ABOUT THE EIGHT CHECK PATCHES.

An owner's sheet of small hexagons lay still and four of five checks failed. The log had only the
worst patch, so nobody could see that the arm stood beside one corner. Now every check patch is named
with its dE00 and how far the arm arrived beside its target, the verdict with its reason; and the page
says that small patches can fail on a sheet that has not moved. The check itself is unchanged.
"""
from __future__ import annotations

import pytest

from tests.i1io_table import bed_sim as B
from tests.i1io_table import test_4419_hex_aim_check as HX
from tests.i1io_table.test_job_reading import read_page
from workflow import measurement_messages as M
from workflow.i1io.table import reuse_aims as ra


@pytest.fixture(scope="module")
def chart(tmp_path_factory):
    return B.build_chart(tmp_path_factory.mktemp("small"), count=700, i1io_hex=True,
                         i1io_hex_turned=True, patch_w=5.7, patch_h=5.7, i1io_limits=2)


@pytest.mark.parametrize("moved", [False, True])
def test_every_check_patch_and_the_reason_are_in_the_log(tmp_path, chart, moved):
    from core.app_log import MAX_VALUE
    place = HX._place(tmp_path, chart)
    HX._first(tmp_path, chart, place)
    job, sim, _h, p = HX._again(tmp_path, chart, place, shift=(0.0, 3.0 if moved else 0.0))
    done = read_page(job, p)
    n, way = HX._note(job), job._check_row["way"]
    assert len(way) == 8 and n["compared"] == 8
    assert n["passed"] is not moved and all(r.ok for r in done) is not moved
    parts = n["each"].split("; ")
    assert [x.split(" ")[0] for x in parts] == way
    assert all(x.count(" dE00 (") == 1 and x.endswith(" mm)") for x in parts)
    assert len(n["each"]) <= MAX_VALUE and len(n["reason"]) <= MAX_VALUE      # never cut there
    if moved:
        over = [x.split(" ")[0] for x in parts if float(x.split(" ")[1]) > ra.MAX_DE00]
        assert n["reason"].startswith("above the limit: ") and n["over"] == len(over)
        assert set(n["reason"].split(": ")[1].split(", ")) == set(over)
    else:
        assert n["reason"] == "every check patch is within the limit"
    log = HX._log(job)
    assert n["each"] in log and f"Because: {n['reason']}" in log
    assert sim.violations == []


def test_a_patch_that_could_not_be_read_is_named_too(tmp_path, chart):
    place = HX._place(tmp_path, chart)
    HX._first(tmp_path, chart, place)
    job, _sim, helper, p = HX._again(tmp_path, chart, place)
    way = job._check_row["way"]
    helper.faults = {"read_loc": {way[2]: "error"}}
    assert not read_page(job, p)[-1].ok
    n = HX._note(job)
    assert n["passed"] is False and n["why"]
    assert n["each"].startswith(f"{way[0]} not compared (") and f"{way[7]} not compared" in n["each"]


def test_the_longest_names_fit_one_value_of_the_app_log():
    from core.app_log import MAX_VALUE
    locs = [f"AH{k}" for k in range(10, 18)]
    v = {"each": dict.fromkeys(locs, 100.0), "arrivals": dict.fromkeys(locs, (-0.4, 0.4))}
    assert len(ra.patches_each(v, locs)) <= MAX_VALUE


def test_the_app_logs_line_has_both(qtbot, monkeypatch, tmp_path):
    import core.app_log as al
    said = []
    win = HX._window(qtbot, monkeypatch, tmp_path, False)
    monkeypatch.setattr(al, "line", lambda name, **kw: said.append((name, kw)))
    win._live_event({"event": "aims_reuse", "what": "check_patches", "passed": True,
                     "reason": "every check patch is within the limit", "each": "C7 0.12 dE00"})
    kw = next(k for n, k in said if n == "table aims reuse")
    assert kw["reason"].startswith("every check patch") and kw["each"] == "C7 0.12 dE00"


@pytest.mark.parametrize("pieces", [False, True])
def test_the_page_says_that_small_patches_can_fail_on_a_still_sheet(pieces):
    body = M.of_pieces(M.M_I1IO_DRIVE_REUSE_CHECK_PATCHES_FAILED, pieces).render(page=1)[1]
    what = "piece" if pieces else "sheet"
    assert (f"ChromIQ read eight patches of {'piece' if pieces else 'page'} 1 only as a check. At "
            "least one of them does not match your earlier reading of the same patch, so the "
            f"{what} may have moved. With small patches this can also happen when nothing has "
            "moved. Nothing of them is kept") in body
