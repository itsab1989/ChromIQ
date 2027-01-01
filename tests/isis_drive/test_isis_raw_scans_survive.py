"""What the i1iSis saw is on disk when something goes wrong (2027-01-01).

Until 4.3.147 the raw scans were written once, when the measurement ended, so
a program that ended in the middle lost every page; and into ``cache/``, which
the next chart made in the run sweeps. Now each page has its own file, written
when its sheet is out and the i1iSis is idle."""
from __future__ import annotations

import json
import threading

import pytest

from workflow.isis.drive import job as J
from workflow.isis.drive.job import ASK_INSERT, ChartJob

from .charts import side_for, write_ti2
from .sim import SimIsis


class Killed(BaseException):
    """The program ends here: nothing in the job may catch it."""


@pytest.fixture(scope="module")
def one_page():
    return side_for()


@pytest.fixture(scope="module")
def two_pages():
    side = side_for(N=1500)
    assert side["pages"] == 2
    return side


def _job(tmp_path, side, sim, *, on_log=None):
    ti2 = tmp_path / "chart.ti2"
    if not ti2.exists():
        write_ti2(ti2, side)
    logs = []
    stop = threading.Event()

    def ask(kind, **kw):
        if kind == ASK_INSERT:
            sim.lay_sheet(side, page=kw["page"] - 1)
        return True

    def log(s):
        logs.append(s)
        if on_log:
            on_log(s, logs, stop)
    job = ChartJob(sim, ti2, side, ask=ask, log=log, stop=stop,
                   cache_dir=tmp_path / "cache", raw_dir=tmp_path / "scans",
                   out_ti3=tmp_path / "chart.ti3")
    return job, logs


def _files(tmp_path):
    return sorted((tmp_path / "scans").glob("isis-raw-scans-*.json"))


def _doc(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _labels(path):
    return [s["label"] for s in _doc(path)["scans"]]


def _on_page_two(what, error):
    """A log hook that raises *error* once, at *what* on the second page."""
    fired = []

    def on_log(s, logs, _stop):
        if not fired and what in s and any(
                "page 1 read and fed out" in x for x in logs):
            fired.append(1)
            raise error
    return on_log


def test_a_program_that_ends_on_page_two_keeps_page_one(tmp_path, two_pages):
    job, _l = _job(tmp_path, two_pages, SimIsis(),
                   on_log=_on_page_two("rows 3-4", Killed()))
    with pytest.raises(Killed):
        job.run()
    files = _files(tmp_path)
    assert [f.stem.rsplit("-", 1)[1] for f in files] == ["page1"]
    labels = _labels(files[0])
    for r in range(1, int(two_pages["rows"]) + 1):
        assert f"page 1 row {r}" in labels
    assert _doc(files[0])["ended"] == {"kind": "read"}
    assert not list((tmp_path / "scans").glob("*.tmp"))


def test_an_exception_on_page_two_keeps_both(tmp_path, two_pages):
    job, _l = _job(tmp_path, two_pages, SimIsis(), on_log=_on_page_two(
        "rows 3-4", RuntimeError("/Users/somebody/planted")))
    res = job.run()
    assert res.kind == "other"
    first, second = _files(tmp_path)
    assert res.raw == second
    # no page is in two files
    assert all(x.startswith("page 1 ") for x in _labels(first))
    assert all(x.startswith("page 2 ") for x in _labels(second))
    end = _doc(second)["ended"]
    assert end["kind"] == "other" and end["detail"] == "RuntimeError"
    assert "somebody" not in second.read_text(encoding="utf-8")


def test_stop_keeps_the_rows_read_so_far(tmp_path, one_page):
    job, _l = _job(tmp_path, one_page, SimIsis(),
                   on_log=lambda s, _a, stop: "rows 3-4" in s and stop.set())
    res = job.run()
    assert res.kind == "stopped"
    raw, = _files(tmp_path)
    assert res.raw == raw and raw.name == job.raw_name     # the plain name
    assert "page 1 row 4" in _labels(raw)
    assert "page 1 row 5" not in _labels(raw)
    assert not any("last scan" in x for x in _labels(raw))
    assert _doc(raw)["ended"]["kind"] == "stopped"


def test_writing_happens_only_while_the_i1isis_is_idle(tmp_path, two_pages,
                                                       monkeypatch):
    sim, seen = SimIsis(), []
    real = J.SP.save_raw

    def save(*a, **k):
        seen.append((sim.motors, sim.lamp, sim.sheet))
        return real(*a, **k)
    monkeypatch.setattr(J.SP, "save_raw", save)
    job, _l = _job(tmp_path, two_pages, sim)
    assert job.run().ok
    assert seen == [(False, None, None)] * 2


def test_a_write_that_fails_changes_nothing_else(tmp_path, two_pages,
                                                 monkeypatch):
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    sim1, sim2 = SimIsis(), SimIsis()
    job1, _l = _job(tmp_path / "a", two_pages, sim1)
    res1 = job1.run()

    def full(*a, **k):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(J.SP, "save_raw", full)
    job2, logs = _job(tmp_path / "b", two_pages, sim2)
    res2 = job2.run()
    assert res1.ok and res2.ok and res2.raw is None
    assert any("could not be kept" in s and "No space" in s for s in logs)
    assert sim2.sent == sim1.sent and sim2.clock == sim1.clock
    assert job2.spectra == job1.spectra
    assert res2.ti3.read_bytes() == res1.ti3.read_bytes()


def test_a_page_that_could_not_be_written_is_tried_again(tmp_path, two_pages,
                                                         monkeypatch):
    real, calls = J.SP.save_raw, []

    def once(*a, **k):
        calls.append(1)
        if len(calls) == 1:
            raise OSError(28, "No space left on device")
        return real(*a, **k)
    monkeypatch.setattr(J.SP, "save_raw", once)
    job, _l = _job(tmp_path, two_pages, SimIsis())
    assert job.run().ok
    assert len(_files(tmp_path)) == 2


@pytest.mark.parametrize("fault,step,row", [
    ("bad_check", "finding the bar", None),        # the sweep along the bar
    ("unplug_mid_sweep", "finding the bar", None),
    ("bad_check", "reading the rows", 3),
    ("unplug_mid_sweep", "reading the rows", 3),
    ("no_bar", "finding the bar", None),
    ("dim_lamp", "start-up", None),
])
def test_a_fault_leaves_what_was_seen_and_why(tmp_path, one_page, fault, step,
                                              row):
    sim = SimIsis(faults=() if row else (fault,))

    def on_log(s, _logs, _stop):
        if row and "rows 1-2 of" in s:
            # the sim's fault falls on the next sweep: row 3
            sim.faults, sim.row_sweeps = (fault,), 0
    job, _l = _job(tmp_path, one_page, sim, on_log=on_log)
    res = job.run()
    assert not res.ok
    raw, = _files(tmp_path)
    doc = _doc(raw)
    assert doc["ended"] == {"kind": res.kind, "step": step,
                            "row": row, "detail": res.detail}
    assert res.step_at_end == step and res.row_at_end == row
    assert doc["page"] == 1 and doc["firmware"] and doc["chart"]["sha256"]
    last = doc["scans"][-1]
    if fault == "no_bar":
        assert last["label"] == "page 1 bar-sweep"
    else:
        # the very scan that was refused, or the part of it that arrived
        assert last["label"] == "page 1 last scan before the end"
    assert last["bytes"]
    text = raw.read_text(encoding="utf-8")
    assert str(tmp_path) not in text and "sn:" not in text


def test_the_page_can_be_worked_out_again_from_its_file(tmp_path, one_page):
    """The dark and the white of every pair of rows are in the file, and the
    bytes read back as the scans they were."""
    from workflow.isis.drive.framing import parse_scan
    job, _l = _job(tmp_path, one_page, SimIsis())
    assert job.run().ok
    raw, = _files(tmp_path)
    labels = _labels(raw)
    for r in range(1, int(one_page["rows"]) + 1, 2):
        i = labels.index(f"page 1 row {r} dark")
        assert labels[i + 1:i + 3] == [f"page 1 row {r} white",
                                       f"page 1 row {r}"]
    for s in _doc(raw)["scans"]:
        n = int(s["sent"].split()[2], 16)
        assert len(parse_scan(bytes.fromhex(s["bytes"]), n)) == n + 5


def test_a_new_chart_in_the_run_leaves_the_scans(tmp_path):
    """cache/ is swept with every new chart; the scans are not in it."""
    from core.file_manager import Run
    run = Run.for_dir(tmp_path / "p" / "runs" / "run1")
    run.ensure_dir()
    for d in (run.isis_scans_dir, run.cache_dir):
        d.mkdir(parents=True)
        (d / "isis-raw-scans-20270101-120000.json").write_text(
            "{}", encoding="utf-8")
    run.reset_chart_artefacts()
    assert len(list(run.isis_scans_dir.iterdir())) == 1
    assert not run.cache_dir.exists()
