"""A whole page of the tester's chart (A4, 28 x 36 patches of 6 mm) measured
by driving the simulated i1iSis XL: every patch read, the spectra as the
sheet has them, nothing sent outside the gate, the safe ending at the end,
and the faults ending cleanly with the sheet fed out.

The simulator (`sim.py`) shares some of the drive's beliefs (the backward
sweep's X offset, the record lag, where the bar lands, the head's range), so
these tests cannot catch an error in them. The independent check is a real
recording replayed through the drive's own code: run
``python3 -I scripts/isis_drive_replay.py RECORDING.pcap CHART.isis.json``
before every release that changes ``workflow/isis/drive/`` (review S11)."""
from __future__ import annotations

import threading

import pytest

from workflow.isis.drive import lines as L
from workflow.isis.drive.job import ASK_INSERT, ASK_MODEL_WIDTH, PageJob

from .charts import side_for, write_ti2
from .sim import Sheet, SimIsis


@pytest.fixture(scope="module")
def side():
    return side_for()


def _run(tmp_path, side, faults=(), stop_after=None, firmware="03.00c",
         usb_pid=0x2006, width=None, insert=True):
    ti2 = write_ti2(tmp_path / "chart.ti2", side)
    sim = SimIsis(faults=faults, firmware=firmware, usb_pid=usb_pid)
    logs, asked = [], []
    stop = threading.Event()

    def log(s):
        logs.append(s)
        if stop_after and stop_after in s:
            stop.set()

    def ask(kind, **_kw):
        asked.append(kind)
        if kind == ASK_INSERT:
            assert sim.lamp is None, "the lamp is on at the sheet question"
            if insert:
                sim.lay_sheet(side)
            return insert
        if kind == ASK_MODEL_WIDTH:
            return width
        return True
    job = PageJob(sim, ti2, side, log=log, ask=ask, stop=stop,
                  cache_dir=tmp_path / "cache",
                  out_ti3=tmp_path / "chart.ti3")
    res = job.run()
    return res, sim, logs, asked, job


def _ended_safely(sim):
    """The recorded ending: the sheet fed back, motors off at the end."""
    assert sim.motors is False
    assert sim.lamp is None
    assert sim.sent[-2:] == ["m T 0000 0000", "m F 0000 0000"]


def _all_gated(sim, side):
    box = L.box_for(330.0, float(side["paper_mm"][1]))
    for text in sim.sent:
        L.check_text(text, box)


def test_a_whole_page(tmp_path, side):
    res, sim, logs, asked, job = _run(tmp_path, side)
    assert res.ok and res.kind == "done", (res, logs[-5:])
    assert res.measured == res.expected == 1008
    assert not sim.violations
    _all_gated(sim, side)
    _ended_safely(sim)
    assert asked == [ASK_INSERT]
    # the spectra are the sheet's (the sim's invented truth)
    from workflow.isis.chart import placement_order
    from workflow.isis.drive.facts import BANDS_NM
    locs = placement_order(None, side)
    worst = 0.0
    for slot, loc in enumerate(locs):
        got = job.spectra[loc]
        for nm, v in zip(BANDS_NM.value, got):
            if nm < 400:
                continue           # below the pixels: nearest value
            worst = max(worst, abs(v - Sheet.truth(slot, nm)))
    assert worst < 0.01, worst
    assert res.ti3 and res.ti3.is_file()
    text = res.ti3.read_text(encoding="utf-8")
    assert "NUMBER_OF_SETS 1008" in text and "SPEC_380" in text
    assert res.raw and res.raw.is_file()
    # a page takes about as long as i1Profiler's (R2: 189 s)
    assert 60 < sim.clock < 400, sim.clock


def test_the_log_has_model_firmware_and_every_line_but_no_serial(tmp_path,
                                                                 side):
    res, sim, logs, _a, _j = _run(tmp_path, side)
    text = "\n".join(logs)
    assert "model: i1iSis XL; firmware 03.00c" in text
    assert "sn:<not logged>" in text and "sn:00000" not in text
    assert "> M A 05ee 014b" in text and "< ZM" in text
    sent_logged = sum(1 for s in logs if s.startswith("i1iSis: > "))
    assert sent_logged == len(sim.sent)
    assert "Chip" not in text


def test_cancel_at_the_sheet_question_ends_without_a_sheet(tmp_path, side):
    res, sim, _l, asked, _j = _run(tmp_path, side, insert=False)
    assert res.kind == "cancelled" and not res.ok
    _ended_safely(sim)
    assert not sim.violations


@pytest.mark.parametrize("fault,kind", [
    ("no_answer:L b 00", "timeout"),
    ("garbled:I M", "answer"),
    ("bad_check", "answer"),
    ("short_move", "position"),
    ("no_bar", "bar"),
    ("dim_lamp", "white"),
])
def test_a_fault_ends_the_page_cleanly(tmp_path, side, fault, kind):
    res, sim, logs, _a, _j = _run(tmp_path, side, faults=(fault,))
    assert not res.ok and res.kind == kind, (res, logs[-4:])
    assert not sim.violations
    _all_gated(sim, side)
    if fault not in ("no_answer:L b 00", "garbled:I M"):
        _ended_safely(sim)


def test_unplugged_mid_sweep_says_so(tmp_path, side):
    res, sim, logs, _a, _j = _run(tmp_path, side,
                                  faults=("unplug_mid_sweep",))
    assert not res.ok and res.kind in ("link", "timeout"), res
    assert any("could not finish" in s for s in logs)


def test_stop_finishes_the_sweep_and_feeds_the_sheet_out(tmp_path, side):
    res, sim, logs, _a, _j = _run(tmp_path, side, stop_after="rows 3-4")
    assert res.kind == "stopped" and not res.ok
    assert 0 < res.measured < res.expected
    _ended_safely(sim)
    assert "M A 0000 fcc4" in sim.sent[-8:]
    assert not sim.violations


def test_another_firmware_is_never_refused(tmp_path, side):
    res, sim, logs, _a, _j = _run(tmp_path, side, firmware="04.10a")
    assert res.ok
    assert any("FIRST TRY" in s for s in logs)
    assert res.first_try_model


def test_another_model_uses_the_closest_profile(tmp_path, side):
    res, sim, logs, asked, _j = _run(tmp_path, side, usb_pid=0x2007,
                                     width=230)
    assert res.ok, res
    assert asked == [ASK_MODEL_WIDTH, ASK_INSERT]
    text = "\n".join(logs)
    assert "no profile for USB id 2007" in text
    assert "sheets up to 230 mm" in text


def test_a_chart_of_two_pages_is_read_sheet_after_sheet(tmp_path):
    side = side_for(N=1500)
    assert side["pages"] == 2
    ti2 = write_ti2(tmp_path / "chart.ti2", side)
    sim = SimIsis()
    asked = []

    def ask(kind, **kw):
        asked.append((kind, kw.get("page"), kw.get("pages")))
        sim.lay_sheet(side, page=kw["page"] - 1)
        return True
    job = PageJob(sim, ti2, side, ask=ask, out_ti3=tmp_path / "c.ti3")
    res = job.run()
    assert res.ok and res.measured == res.expected == 1500, res
    assert asked == [(ASK_INSERT, 1, 2), (ASK_INSERT, 2, 2)]
    assert "NUMBER_OF_SETS 1500" in res.ti3.read_text(encoding="utf-8")
    assert not sim.violations
    _ended_safely(sim)


def test_no_ti3_unless_every_patch_is_read(tmp_path, side):
    res, sim, _l, _a, _j = _run(tmp_path, side, stop_after="rows 3-4")
    assert res.ti3 is None and not (tmp_path / "chart.ti3").exists()
    assert res.raw and res.raw.is_file()


# ---- the row being read, for the chart preview (Basti, 2026-12-04) ----------

def _rows_seen(tmp_path, side, faults=(), stop_after=None, pages=None):
    ti2 = write_ti2(tmp_path / "chart.ti2", side)
    sim = SimIsis(faults=faults)
    evs = []
    stop = threading.Event()

    def ask(kind, **kw):
        sim.lay_sheet(side, page=kw.get("page", 1) - 1)
        return True

    def log(s):
        if stop_after and stop_after in s:
            stop.set()
    job = PageJob(sim, ti2, side, ask=ask, log=log, stop=stop,
                  progress=evs.append, pages=pages)
    res = job.run()
    return res, evs, sim


def test_the_rows_in_order_with_their_directions(tmp_path, side):
    """Every row, 1..36, announced before the move to it and done after its
    spectra are in: odd rows forward (S g ... 0017), even rows backward
    (ffe9), exactly as the recorded page reads them."""
    res, evs, sim = _rows_seen(tmp_path, side)
    assert res.ok
    starts = [(e["row"], e["direction"]) for e in evs if e["event"] == "row_start"]
    assert starts == [(r, "forward" if r % 2 else "backward")
                      for r in range(1, 37)]
    # start, end, start, end ... and every end "read"
    assert [e["event"] for e in evs] == ["row_start", "row_end"] * 36
    assert all(e["status"] == "read" for e in evs if e["event"] == "row_end")
    assert all(e["page"] == 1 for e in evs)
    # each row names its 28 patches, one per column, none twice
    named = [loc for e in evs if e["event"] == "row_start" for loc in e["locs"]]
    assert all(len(e["locs"]) == 28 for e in evs if e["event"] == "row_start")
    assert len(named) == len(set(named)) == 1008
    # and the sweeps sent agree: one forward / backward S g per row, in turn
    sweeps = [t.split()[4] for t in sim.sent
              if t.startswith("S g") and t.split()[4] in ("0017", "ffe9")]
    row_sweeps = sweeps[-36:]      # the bar sweep (forward) comes first
    assert len(sweeps) == 37
    assert row_sweeps == ["0017" if r % 2 else "ffe9" for r in range(1, 37)]


def test_a_fault_leaves_the_current_row_not_read(tmp_path, side):
    res, evs, _sim = _rows_seen(tmp_path, side, stop_after="rows 3-4")
    assert res.kind == "stopped"
    ends = [e for e in evs if e["event"] == "row_end"]
    assert [e["status"] for e in ends][-1] == "failed"
    assert all(e["status"] == "read" for e in ends[:-1])
    assert len(ends) == len([e for e in evs if e["event"] == "row_start"])


def test_with_two_pages_the_rows_follow_the_page(tmp_path):
    side = side_for(N=1500)
    res, evs, _sim = _rows_seen(tmp_path, side)
    assert res.ok
    pages = [e["page"] for e in evs if e["event"] == "row_start"]
    rows = int(side["rows"])
    assert pages == [1] * rows + [2] * pages.count(2) and pages.count(2) > 0
    second = [e for e in evs if e["event"] == "row_start" and e["page"] == 2]
    per = int(side["columns"]) * rows
    assert sum(len(e["locs"]) for e in second) == 1500 - per
