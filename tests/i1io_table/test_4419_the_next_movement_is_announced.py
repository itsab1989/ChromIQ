"""Walkthrough of 4.3.119, fault 3 (4.3.118 had it too): THE HANDS-AWAY QUESTION NAMES THE MOVEMENT
THAT REALLY COMES NEXT.

After a step, "As described, my hands are away" is the hands-off confirmation, and the page says
what the arm does right after it. In a Refine it named the next row of the page, although the arm
passes over the rows with nothing to read. Here whole simulated sittings are driven through the
window's own buttons; at every such question the words are compared with the first movement the
simulated table then receives, or with there being none before the next question."""
from __future__ import annotations

import re
from types import SimpleNamespace

import pytest

from tests.i1io_table import bed_sim as B
from tests.i1io_table.test_4419_hex_aim_check import _place
from tests.i1io_table.test_window import open_window, settings  # noqa: F401  (a fixture)
from ui import i1io_table_window as W
from workflow.i1io.table import job as J
from workflow.i1io.table import reuse_aims as ra
from workflow.i1io.table import spot as sp

SQUARES = dict(count=200, patch_w=8.0, patch_h=8.0)
HEXAGONS = dict(count=400, i1io_hex=True, i1io_hex_turned=True, patch_w=8.0, patch_h=8.0)
TWO_PAGES = dict(count=800, patch_w=8.0, patch_h=8.0)
HOME_LINE_X = 1102            # the line the resting place lies on (geometry.py)
AT_ONCE = "ChromIQ goes on at once: "
NOTHING = "Nothing moves before ChromIQ's next question."


@pytest.fixture(autouse=True)
def _no_record_before_or_after():
    ra.put(None)
    yield
    ra.put(None)


@pytest.fixture(scope="module")
def charts(tmp_path_factory):
    made = {}

    def get(name):
        if name not in made:
            made[name] = B.build_chart(tmp_path_factory.mktemp("c"), i1io_limits=2, **{
                "squares": SQUARES, "hexagons": HEXAGONS, "two pages": TWO_PAGES}[name])
        return made[name]
    return get


def _moves(sim, since=0):
    return [x for x in sim.sim.received[since:] if x.startswith((";m", ";i"))]


def _target(line):
    x, y = int(line[3:7], 16), int(line[7:11], 16)
    return tuple(v - 0x10000 if v & 0x8000 else v for v in (x, y))


def _start_of(job, page, row, strip=None):
    """Where the arm goes first for row *row* (1..) of *page* (1..), planned here once more."""
    kind = ("strip" if strip else job.row_kind)
    kw = dict(cap_y=job._cap(), only_locs=None if strip else job.only_locs)
    try:
        plan = sp.plan_row(job.sheet, page - 1, row - 1, job.alignment, job._table.front_y,
                           kind=kind, **kw)
    except sp.RowRefused:
        plan = sp.plan_row(job.sheet, page - 1, row - 1, job.alignment, job._table.front_y,
                           kind="spot", **kw)
    return tuple(plan.scan.start if plan.kind == "strip" else plan.patches[0].target)


def _near(a, b, d=6):
    return abs(a[0] - b[0]) <= d and abs(a[1] - b[1]) <= d


def _expected(job, words):
    """A check of the first movement's line for the announced *words*."""
    m = re.fullmatch(r"the arm moves to row (\d+) of page (\d+) and reads it", words)
    if m:
        page, row = int(m[2]), int(m[1])
        assert page == job.page + 1
        at = _start_of(job, page, row)
        return lambda line: line.startswith(";m0") and _near(_target(line), at)
    if words == "the arm goes back to its resting place":
        return lambda line: line.startswith(";i1") or _target(line)[0] == HOME_LINE_X
    if words.startswith("the arm moves slowly towards the front"):
        return lambda line: line.startswith(";m0") and _target(line)[1] <= job.front_need
    if words == (f"the arm moves over page {job.page + 1} to the patches ChromIQ reads to check "
                 "the aiming points"):
        info = job.aims_reused
        if info.get("check_patches"):
            names = info["check_patches"]
            row = next(k for k, st in enumerate(job.sheet["pages"][job.page]["strips"])
                       if any(q["loc"] == names[0] for q in st["patches"]))
            at = tuple(sp.plan_row(job.sheet, job.page, row, job.alignment, job._table.front_y,
                                   kind="spot", cap_y=job._cap(),
                                   only_locs={names[0]}).patches[0].target)
        else:
            at = _start_of(job, job.page + 1, info["check_rows"][0] + 1, strip=True)
        return lambda line: line.startswith(";m0") and _near(_target(line), at)
    raise AssertionError(f"unknown words: {words!r}")


def _sitting(ch, win, sim, p, on_report=None, stop_at=("done",), limit=600):
    """Drives to *stop_at*; [(step, the announced words or None)] of every question after a step."""
    said = []
    for _ in range(limit):
        page = p.page()
        if page in stop_at:
            return said
        if page == "sheet_laid" and win.job.page:
            laid = ch.laid(win.job.page)
            sim.bed.laid = laid
            sim.sim.aims = B.Bed(laid).aims(ch.sheet, win.job.page)
        if page != "report_after_step":
            p.answer_page(page)
            continue
        text, step = win._text.text(), win.job.report_due
        if on_report is not None and on_report(said, text):
            continue
        n = len(sim.sim.received)
        if AT_ONCE in text:
            words = text.split(AT_ONCE, 1)[1].split(".", 1)[0]
            ok = _expected(win.job, words)
            p.answer_page(page)
            p.wait(lambda: bool(_moves(sim, n)))
            got = _moves(sim, n)
            assert ok(got[0]), (step, words, got[:2], said[-3:])
        else:
            assert NOTHING in text, text
            words, pages = None, len(win.pages_shown)
            p.answer_page(page)
            p.wait(lambda: len(win.pages_shown) > pages)
            assert not _moves(sim, n), (step, text[-200:], _moves(sim, n)[:2])
        said.append((step, words))
    raise AssertionError(p.seen[-20:])


def _open(qtbot, monkeypatch, tmp_path, settings, ch, place, stamp, args=(), locs=None,  # noqa: F811
          chosen=None):
    orig = W.TableMeasureWindow.__init__

    def init(self, *a, **k):
        k.update(only_locs=locs, chosen=chosen)
        orig(self, *a, **k)
    monkeypatch.setattr(W.TableMeasureWindow, "__init__", init)
    sim = B.bed_window_sim(ch, B.Bed(ch.laid(0)))
    more = ["-r"] if locs or chosen else []
    try:
        win, sim, _run, p, *_ = open_window(
            qtbot, monkeypatch, tmp_path, settings, sheet=ch.sheet, run=place, sim=sim,
            stamp=stamp, asking=True,
            args=["-v", *more, "-c", "1", *args, str(place.chart_ti2)[:-4]])
    finally:
        monkeypatch.setattr(W.TableMeasureWindow, "__init__", orig)
    p.script.update(end_of_session="Save and stop", row_failed_strip="Read it again as a strip")
    return win, sim, p


def _rows(ch):
    return [[q["loc"] for q in st["patches"]] for pg in ch.sheet["pages"]
            for st in pg["strips"]]


def _wanted_rows(ch, locs):
    return [(pg + 1, k + 1) for pg, page in enumerate(ch.sheet["pages"])
            for k, st in enumerate(page["strips"])
            if locs is None or any(q["loc"] in locs for q in st["patches"])]


def _close(p):
    if "Not now" in p.labels():         # (strips as the default? the last page's question)
        p.press("Not now")
    if "Close" in p.labels():
        p.press("Close")


def _announced_rows(said):
    out = []
    for _step, words in said:
        m = re.fullmatch(r"the arm moves to row (\d+) of page (\d+) and reads it", words or "")
        if m:
            out.append((int(m[2]), int(m[1])))
    return out


def _measure(qtbot, monkeypatch, tmp_path, settings, ch, place, args):  # noqa: F811
    """A first measurement of every patch, every announcement checked."""
    win, sim, p = _open(qtbot, monkeypatch, tmp_path, settings, ch, place, "20261222-100000",
                        args)
    said = _sitting(ch, win, sim, p)
    assert sim.sim.violations == []
    return win, sim, p, said


@pytest.mark.parametrize("name,args", [("squares", ()), ("squares", ("-p",)),
                                       ("hexagons", ("-p",)), ("two pages", ())],
                         ids=["squares strips", "squares patch by patch", "hexagons",
                              "two pages"])
def test_every_announcement_of_a_measurement_and_what_builds_on_it(
        qtbot, monkeypatch, tmp_path, settings, charts, name, args):  # noqa: F811
    ch = charts(name)
    place = _place(tmp_path, ch)
    win, sim, p, said = _measure(qtbot, monkeypatch, tmp_path, settings, ch, place, args)
    # every row but the first of a page (after the aims) is announced after the one before it
    rows = _wanted_rows(ch, None)
    assert set(rows) - set(_announced_rows(said)) <= {(pg, 1) for pg, _r in rows}
    _close(p)
    every = _rows(ch)
    # a Refine of patches in rows far apart, on every page, aimed again
    pages = len(ch.sheet["pages"])
    per = len(ch.sheet["pages"][0]["strips"])
    locs = {every[2][1], every[2][3], every[6][2]} | (
        {every[per + 1][1], every[per + 4][5]} if pages > 1 else set())
    ra.put(None)
    win, sim, p = _open(qtbot, monkeypatch, tmp_path, settings, ch, place, "20261222-110000",
                        args, locs=locs)
    said = _sitting(ch, win, sim, p)
    want = _wanted_rows(ch, locs)
    got = _announced_rows(said)
    assert got and set(got) <= set(want) and set(want) - set(got) <= {
        next(w for w in want if w[0] == pg) for pg in {w[0] for w in want}}, (got, want)
    _close(p)
    # "Only these strips": two strips of the Refine list
    chosen = set(every[2]) | set(every[6])
    ra.put(None)
    win, sim, p = _open(qtbot, monkeypatch, tmp_path, settings, ch, place, "20261222-120000",
                        args, locs=chosen)
    said = _sitting(ch, win, sim, p)
    assert (1, 7) in _announced_rows(said) and set(_announced_rows(said)) <= {(1, 3), (1, 7)}


@pytest.mark.parametrize("name,args", [("squares", ()), ("hexagons", ("-p",))],
                         ids=["squares", "hexagons"])
def test_after_the_check_of_the_aiming_points_the_right_row_is_announced(
        qtbot, monkeypatch, tmp_path, settings, charts, name, args):  # noqa: F811
    ch = charts(name)
    place = _place(tmp_path, ch)
    _w, _s, p, _said = _measure(qtbot, monkeypatch, tmp_path, settings, ch, place, args)
    _close(p)
    assert ra.peek() is not None
    every = _rows(ch)
    win, sim, p = _open(qtbot, monkeypatch, tmp_path, settings, ch, place, "20261222-110000",
                        args, locs={every[3][2], every[6][3]})
    p.script["aimed"] = "Sheet not moved"
    said = _sitting(ch, win, sim, p)
    # after the aims the arm asks its own question first, so nothing is announced there...
    assert said[0] == ("align", None) or ("align", None) in said
    assert _announced_rows(said) == [(1, 7)]
    assert sim.sim.violations == []


@pytest.mark.parametrize("name,args", [("squares", ()), ("hexagons", ("-p",))],
                         ids=["squares", "hexagons"])
def test_the_check_after_the_careful_steps_is_announced(
        qtbot, monkeypatch, tmp_path, settings, charts, name, args):  # noqa: F811
    """Second review, S3-C, 11: after the 5 mm steps to the front nothing is asked before the
    check, so the page names it, and it is the first movement. (No chart here needs those steps:
    the need is made up, each step taking the arm 50 units further.)"""
    ch = charts(name)
    place = _place(tmp_path, ch)
    _w, _s, p, _said = _measure(qtbot, monkeypatch, tmp_path, settings, ch, place, args)
    _close(p)
    every = _rows(ch)
    win, sim, p = _open(qtbot, monkeypatch, tmp_path, settings, ch, place, "20261222-110000",
                        args, locs={every[3][2], every[6][3]})
    p.script["aimed"] = "Sheet not moved"
    p.script.setdefault("go", "Go")
    st = {"short": False, "from": None}
    align, creep, reached = J.TableJob._align, J.TableJob._creep, J.TableJob.front_reached

    def _align(self, *a, **k):
        out = yield from align(self, *a, **k)
        self.front_need, st["short"] = self._cap(), True
        return out

    def _creep(self, *a, **k):
        st["from"] = self._table.motions_sent
        out = yield from creep(self, *a, **k)
        st["short"] = False
        return out

    def front_reached(self):
        if not st["short"]:
            return reached(self)
        sent = 0 if st["from"] is None else self._table.motions_sent - st["from"]
        return min(reached(self), 2600 + 50 * sent)
    monkeypatch.setattr(J.TableJob, "_align", _align)
    monkeypatch.setattr(J.TableJob, "_creep", _creep)
    monkeypatch.setattr(J.TableJob, "front_reached", front_reached)
    said = _sitting(ch, win, sim, p)
    assert ("creep", "the arm moves over page 1 to the patches ChromIQ reads to check the aiming "
                     "points") in said
    assert _announced_rows(said) == [(1, 7)] and sim.sim.violations == []


@pytest.mark.parametrize("name", ["squares", "two pages"])
def test_a_continue_announces_only_the_rows_that_are_missing(
        qtbot, monkeypatch, tmp_path, settings, charts, name):  # noqa: F811
    ch = charts(name)
    place = _place(tmp_path, ch)
    win, sim, p = _open(qtbot, monkeypatch, tmp_path, settings, ch, place, "20261222-100000")
    # two rows, then End measurement and Save
    _sitting(ch, win, sim, p, on_report=lambda said, t: bool(
        len(_announced_rows(said)) >= 2 and "row" in t and _end(win)))
    _close(p)
    from workflow.i1io.table.job import _xyz_by_loc
    have = set(_xyz_by_loc(place.measurement_ti3))
    every = _rows(ch)
    missing = {x for r in every for x in r} - have
    assert have and missing
    # a row in the middle of the rest is taken as read already: a gap to be passed over
    gap = every[next(k for k, row in enumerate(every) if set(row) <= missing) + 1]
    missing -= set(gap)
    ra.put(None)
    win, sim, p = _open(qtbot, monkeypatch, tmp_path, settings, ch, place, "20261222-110000",
                        locs=missing)
    said = _sitting(ch, win, sim, p)
    want = _wanted_rows(ch, missing)
    assert set(_announced_rows(said)) <= set(want) and len(_announced_rows(said)) >= len(want) - \
        len(ch.sheet["pages"])


def _end(win):
    win._on_end_pressed()
    return True


@pytest.mark.parametrize("when", ["before the question", "while it is open"])
def test_a_white_that_runs_out(qtbot, monkeypatch, tmp_path, settings, charts, when):  # noqa: F811
    """Before the question: nothing is announced, for the way home asks first. While the question
    names the next row: nothing moves on its answer either, the arm's own question comes."""
    ch = charts("squares")
    place = _place(tmp_path, ch)
    win, sim, p = _open(qtbot, monkeypatch, tmp_path, settings, ch, place, "20261222-100000")
    done = []

    def on_report(said, text):
        if done or len(_announced_rows(said)) < 2:
            return False
        job, n = win.job, len(sim.sim.received)
        assert "moves to row" in text
        job.calibration["t"] = job._table.t.now() - sp.CAL_VALID_S
        if when == "before the question":
            win._ask_report(win._report_res)
            assert NOTHING in win._text.text() and AT_ONCE not in win._text.text()
        pages = len(win.pages_shown)
        p.answer_page("report_after_step")
        p.wait(lambda: len(win.pages_shown) > pages)
        assert p.page() == "go" and not _moves(sim, n)
        done.append(1)
        return True
    _sitting(ch, win, sim, p, on_report=on_report)
    assert done and sim.sim.violations == []


def test_the_careful_steps_to_the_front_are_announced(qtbot, monkeypatch, tmp_path,
                                                      settings):  # noqa: F811
    """No chart reads its front rows unannounced: the words and the 5 mm steps go together."""
    job = SimpleNamespace(
        ended=None, calibration_due=False, calibration={"t": 0}, alignment=object(),
        aims_void=False, page=0, front_need=2800, front_reached=lambda: 2700,
        out_known=lambda: True, state=lambda: SimpleNamespace(arm_free=False),
        options_report=SimpleNamespace(options=SimpleNamespace(skip_initial_calibration=False)),
        rows_to_read=lambda: [3], page_has_something_to_read=lambda: True, creep="creep")
    win = W.TableMeasureWindow.__new__(W.TableMeasureWindow)
    win.job, win._again_rows = job, []
    fn, _status, words = win._next_action()
    assert fn == "creep" and words.startswith("the arm moves slowly towards the front")


@pytest.mark.parametrize("first,words", [
    ("check", "the arm moves over page 1 to the patches ChromIQ reads to check the aiming points"),
    ("white", None), (None, "the arm moves to row 3 of page 1 and reads it")])
def test_what_comes_before_the_row_is_named(first, words):
    """After the careful steps to the front the check of the aiming points used again can be the
    next movement, with no question of its own before it."""
    win = W.TableMeasureWindow.__new__(W.TableMeasureWindow)
    win.job = SimpleNamespace(page=0, before_the_row=lambda row: first)
    win._sheet = {"pages": [{"strips": []}]}
    win._row_label = lambda _page, row: str(row)
    assert win._move_before_row(3) == words
