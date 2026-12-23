"""4.3.124: WHERE THE ARM STOOD OVER A PAGE, for the app log only (``workflow/i1io/table/arm_place.py``).
All charts, colours and displacements here are made up.

| what                                                                    | where |
|-------------------------------------------------------------------------|-------|
| a planted displacement is found, in the table's directions               | test_the_sheet_beside_* |
| one corner only: that corner, and no other one                           | test_one_corner_* |
| nothing planted, or a bad print: nothing seen, and the limit is said     | test_nothing_planted_*, test_a_bad_print_* |
| the page cannot tell: one line with the reason                           | test_one_line_* |
| an error is one line; the measurement is whole                           | test_an_error_* |
| the lines sent and the readings are the same with and without it         | test_nothing_changes |
| every run type, dual scan, the first i1Pro, a page continued             | test_every_kind_* |
| a dropped row is left out; a page aimed twice                            | test_the_record_* |
| the window writes it into the app log, from a thread of its own          | test_the_window_* |
"""
from __future__ import annotations

import logging
import math
import threading

import numpy as np
import pytest

from tests.i1io_table import bed_sim as B
from tests.i1io_table import job_harness as H
from tests.i1io_table.test_dual_table import dual_setup
from tests.i1io_table.test_job_reading import ready_to_read
from tests.i1io_table.test_window import open_window, settings  # noqa: F401
from workflow.i1io.table import arm_place as ap
from workflow.i1io.table import job as J
from workflow.i1io.table import reuse_aims as ra

SPOT = ["-v", "-c", "1", "-p", "chart"]
STRIP = ["-v", "-c", "1", "chart"]


@pytest.fixture(autouse=True)
def _no_kept_aims():
    ra.put(None)
    yield
    ra.put(None)


# ---- the calculation ---------------------------------------------------------------------------

def _colour(rgb):
    """A made-up printer: smooth, and nothing like the expected colours of a chart."""
    r, g, b = np.moveaxis(np.asarray(rgb, float), -1, 0) ** 1.4
    return np.stack([5 + 42 * r + 26 * g + 6 * b + 9 * r * g, 4 + 22 * r + 54 * g + 4 * b + 8 * g * b,
                     4 + 3 * r + 9 * g + 50 * b + 7 * b * g], -1)


def _page(planted, size=5.5, seed=1, rows=30, cols=34):
    """(arguments of Fit) of a honeycomb whose readings are made *planted* (4 corners x 2) mm beside
    their patches, by laying the opening over the patches point by point."""
    rng = np.random.default_rng(seed)
    at = np.array([(size * (i + 0.5 * (j % 2)), size * math.sqrt(3) / 2 * j)
                   for j in range(rows) for i in range(cols)])
    rgb = rng.random((len(at), 3))
    colour = np.vstack([_colour(rgb), _colour(np.ones((1, 3)))])
    x, y = ((at - at.min(0)) / (at.max(0) - at.min(0))).T
    share = np.c_[(1 - x) * (1 - y), (1 - x) * y, x * y, x * (1 - y)]
    beside = rng.normal(0, 0.1, at.shape)
    stood = at + share @ np.asarray(planted, float) + beside
    g = np.arange(-2.2, 2.25, 0.2)
    dx, dy = np.meshgrid(g, g)
    disc = np.c_[dx.ravel(), dy.ravel()]
    disc = disc[np.hypot(*disc.T) <= ap.OPENING_R_MM]
    xyz = np.zeros((len(at), 3))
    for n, p in enumerate(stood):
        near = np.argsort(np.hypot(*(at - p).T))[:12]
        d = np.hypot(p[0] + disc[:, :1] - at[near, 0], p[1] + disc[:, 1:] - at[near, 1])
        k = np.where(d.min(1) <= size / math.sqrt(3) + 0.01, near[d.argmin(1)], len(at))
        xyz[n] = colour[k].mean(0) * (1 + rng.normal(0, 0.002))
    return at, rgb, np.arange(len(at)), xyz, beside, True


NONE = np.zeros((4, 2))


def test_nothing_planted_nothing_seen_and_the_limit_is_said():
    res = ap.Fit(*_page(NONE)).result()
    assert [p["state"] for p in res["places"]] == ["none"] * 5
    assert all(res["room"] <= p["limit"] <= 1.6 for p in res["places"])
    lines = ap.words(res)
    assert len(lines) == 6
    assert "not from expected colours; for the log only" in lines[0]
    assert all("none seen (about" in x and "mm or more would show" in x for x in lines[1:])


@pytest.mark.parametrize("corner", range(4))
def test_one_corner_is_found_and_no_other(corner):
    v = NONE.copy()
    v[corner] = (-0.9, 0.7)
    res = ap.Fit(*_page(v)).result()
    p = res["places"][corner]
    assert p["state"] == "seen" and p["mm"] == pytest.approx((-0.9, 0.7), abs=0.25)
    assert p["explains"] > 0.1 and p["telling"] >= ap.MIN_TELLING
    assert [q["state"] for k, q in enumerate(res["places"]) if k not in (corner, 4)] == ["none"] * 3
    line = ap.words(res)[1 + corner]
    assert line.startswith(ap.PLACES[corner]) and "stood beside the patches by X -" in line


def test_a_part_of_the_page_that_was_not_read_is_said_so():
    at, rgb, ix, xyz, beside, hexagonal = _page(NONE)
    k = ix[:340]                                     # the back third of the page
    lines = ap.words(ap.Fit(at, rgb, k, xyz[k], beside[k], hexagonal).result())
    assert lines[2] == "front left (mark 2): cannot tell; nothing was read there"
    assert "none seen" in lines[1]


def test_a_bad_print_is_not_called_a_displacement():
    """A clogged nozzle: every fifth row of the print without one of its inks."""
    at, rgb, ix, xyz, beside, hexagonal = _page(NONE)
    bad = np.rint(at[:, 1] / (5.5 * math.sqrt(3) / 2)).astype(int) % 5 == 0
    xyz[bad] = _colour(np.c_[rgb[bad][:, 0], np.ones(bad.sum()), rgb[bad][:, 2]])
    res = ap.Fit(at, rgb, ix, xyz, beside, hexagonal).result()
    assert not [p for p in res["places"] if p["state"] == "seen"]


# ---- in the job --------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def charts(tmp_path_factory):
    made = {}

    def chart(count=700, size=5.66, hexagonal=True, colours=None):
        key = (count, size, hexagonal, colours is not None)
        if key not in made:
            shape = {"i1io_hex": True, "i1io_hex_turned": True} if hexagonal else {}
            made[key] = B.build_chart(tmp_path_factory.mktemp("arm"), count=count, patch_w=size,
                                      patch_h=size, i1io_limits=2, dpi=600, colours=colours, **shape)
        return made[key]
    return chart


def _place(tmp_path, chart, kind):
    from core.file_manager import Project
    proj = Project.create(tmp_path / "T", "T")
    run = proj.current_run()
    run.ensure_dir()
    if kind == "calibration":
        run = proj.calibration
        run.ensure_dir()
    elif kind == "verification":
        run.verifications_dir.mkdir(parents=True, exist_ok=True)
        run = run.verification_chart()
    run.chart_ti2.write_text(chart.run.chart_ti2.read_text(encoding="utf-8"), encoding="utf-8")
    return run


def _sit(tmp_path, chart, shift=(0.0, 0.0), args=SPOT, kind="profile", record=True, dual=False,
         instrument=None, only=None, rows=None, stamp="20261223-100000", run=None, **kw):
    """(what was said, job, sim, run) of a sitting; the sheet lies *shift* mm beside the aims."""
    run = run or _place(tmp_path, chart, kind)
    job, sim, helper, _r = B.bed_job(
        tmp_path / stamp, chart, B.Bed(chart.laid(), shift_mm=shift), stamp=stamp, run=run,
        aims=B.Bed(chart.laid()).aims(chart.sheet), ask_after_each_step=False, **kw)
    sim.jitter = False
    if instrument:
        helper.instrument = instrument
    if dual:
        job.dual = dual_setup("M1")
    assert job.arm_log is None                   # nothing is worked out unless somebody asks
    said = []
    if record:
        job.arm_log = ap.Record(chart.sheet, chart.run.chart_ti2,
                                lambda page, lines: said.append((page, lines)))
    if record == "broken":
        job.arm_log.sheet = {"pages": None}
    rep = job.set_options(list(args), only_locs=only)
    assert rep.ok, (rep.reason, rep.detail)
    p = H.Person(job, sim, {J.Confirm.ROW_FAILED: "stop", J.Confirm.ROW_FAILED_STRIP: "stop"})
    ready_to_read(job, p)
    n = 0
    while job.rows_left() and (rows is None or n < rows):
        r = p.drive(job.read_row())
        assert r.ok, (r.reason, r.detail)
        n += 1
    assert not said                              # not while the page is being read
    saved = job.save()
    assert saved.ok, (saved.reason, saved.detail)
    p.drive(job.home())
    job.close()
    if record:
        job.arm_log.wait()
    return said, job, sim, run


def test_the_sheet_beside_its_aims_is_found_in_the_tables_directions(tmp_path, charts):
    """The sheet lies 0.8 mm nearer the front: the opening stands 0.8 mm towards the back of each
    patch, which is a smaller Y. And 0.8 mm to the right: a larger X (X falls to the right)."""
    for shift, want in (((0.0, 0.8), (0.0, -0.8)), ((0.8, -0.5), (0.8, 0.5))):
        said, *_ = _sit(tmp_path / str(shift[0]), charts(), shift)
        (page, lines), = said
        assert page == 1 and len(lines) == 6
        assert "X and Y as the table counts them" in lines[0]
        for name, line in zip(ap.PLACES, lines[1:]):
            assert line.startswith(name + ": the opening stood beside the patches by X "), line
            got = [float(line.split(f"{a} ")[1].split(" mm")[0]) for a in (" X", " Y")]
            assert got == pytest.approx(want, abs=0.25), line
            assert "(+/- " in line and "; rests on " in line and " % of the misfit there" in line


GREYS = [tuple(100.0 - 100.0 * n / 74 if c in (k, 3) else 100.0 for k in range(3))
         for c in range(4) for n in range(75)]


@pytest.mark.parametrize("kw, args, why", [
    (dict(count=200, size=8.0, hexagonal=False), STRIP, "it was read in whole rows"),
    (dict(count=200, size=8.0), SPOT, "the patches are large: up to 1.7 mm"),
    (dict(count=150), SPOT, "readings on these aims: "),
    (dict(count=300, colours=GREYS), SPOT, "single inks or greys"),
], ids=["rows", "large patches", "few readings", "ramps"])
def test_one_line_says_why_the_page_cannot_tell(tmp_path, charts, kw, args, why):
    said, *_ = _sit(tmp_path, charts(**kw), args=args)
    (_page_no, lines), = said
    assert len(lines) == 1 and why in lines[0]
    assert lines[0].startswith("where the arm stood cannot be told from this page: ")


def test_an_error_in_it_is_one_line_and_nothing_changes(tmp_path, charts):
    """With it, without it, and with an error in it: the lines sent, the row states and the saved
    measurement, byte for byte."""
    got, words = [], []
    for record in (True, False, "broken"):
        said, job, sim, run = _sit(tmp_path / str(record), charts(), (0.0, 0.8), record=record)
        got.append((list(sim.received), job.row_status, run.measurement_ti3.read_bytes()))
        words.append(said)
    assert got[0] == got[1] == got[2] and len(got[0][0]) > 100
    assert len(words[0][0][1]) == 6 and words[1] == []
    (_page_no, lines), = words[2]
    assert len(lines) == 1 and lines[0].startswith("where the arm stood could not be worked out (")
    assert "the measurement is not touched" in lines[0]


@pytest.mark.parametrize("kind", ["calibration", "verification"])
def test_every_kind_of_run_says_it(tmp_path, charts, kind):
    said, *_ = _sit(tmp_path, charts(), (0.0, 0.8), kind=kind)
    assert len(said) == 1 and len(said[0][1]) == 6 and "Y -0." in said[0][1][4]


def test_every_kind_of_reading_says_it(tmp_path, charts):
    chart = charts()
    dual, *_ = _sit(tmp_path / "dual", chart, (0.0, 0.8), dual=True)
    assert "Y -0." in dual[0][1][4]
    old, *_ = _sit(tmp_path / "old", chart, (0.0, 0.8), instrument="i1pro")
    assert "Y -0." in old[0][1][4]


def test_a_page_continued_later_says_what_it_read_then(tmp_path, charts):
    chart = charts()
    few, _j, _s, run = _sit(tmp_path, chart, rows=2)
    assert "at least 250 are needed" in few[0][1][0]
    locs = {q["loc"] for st in chart.sheet["pages"][0]["strips"] for q in st["patches"]}
    left = locs - set(J._xyz_by_loc(run.measurement_ti3))
    more, *_ = _sit(tmp_path, chart, run=run, args=[*SPOT[:-1], "-r", "chart"], only=left,
                    stamp="20261223-110000")
    assert len(more[0][1]) == 6 and f"from {len(left)} readings" in more[0][1][0]


# ---- what the job tells ------------------------------------------------------------------------

def _reading(loc, ok=True):
    return {"loc": loc, "xyz": [1.0, 2.0, 3.0], "read_at": [1, 2], "plausible": ok}


def test_the_record_of_rows_dropped_and_of_a_page_aimed_twice():
    rec = ap.Record({}, None, None)
    first, second = object(), object()
    rec.row(0, first, [_reading("A1"), _reading("A2"), _reading("A3", ok=False)])
    rec.row(0, first, [_reading("B1")])
    rec.dropped(0, ["B1", "B2"], False)
    kept = ((1.0, 2.0, 3.0), (1, 2))
    assert rec._aims[0] == [[first, {"A1": kept, "A2": kept}, False]]
    rec.dropped(0, ["A2"], True)
    with pytest.raises(ap.CannotTell, match="did not lie where it was aimed at"):
        rec._lines(0, rec._aims[0])
    rec.row(0, second, [_reading("C1")])
    assert rec._aims[0][-1][0] is second and not rec._aims[0][-1][2]
    for nonsense in (None, [None], [{}], [{"loc": 1, "plausible": True, "xyz": 5, "read_at": 5}]):
        rec.row(0, second, nonsense)             # never raises
    rec.dropped(7, None, True)
    rec.page_done(5, 0)                          # nothing was read there: not a word
    assert rec.threads == []


# ---- the window --------------------------------------------------------------------------------

def test_the_window_writes_it_into_the_app_log(qtbot, monkeypatch, tmp_path, settings,  # noqa: F811
                                               caplog):
    win, _sim, _run, p, _s, _f = open_window(qtbot, monkeypatch, tmp_path, settings, asking=False)
    real, names = ap.Record._work, []

    def work(self, *a):
        names.append(threading.current_thread().name)
        real(self, *a)
    monkeypatch.setattr(ap.Record, "_work", work)
    with caplog.at_level(logging.INFO, logger="chromiq.events"):
        p.drive_until("end_of_session")
        p.press("Save and stop")
        p.drive_until("done")
        win.job.arm_log.wait()
    lines = [r.getMessage() for r in caplog.records if "table arm place" in r.getMessage()]
    assert len(lines) == 1 and "cannot be told from this page" in lines[0] and "page=1" in lines[0]
    assert names == ["arm-place-log"]
