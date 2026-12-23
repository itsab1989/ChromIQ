"""4.3.122: what the table's window, the logs and the averaging say with a first i1Pro (Rev A to D)
in the arm; and its measurement in every kind of run (the reading: test_4422_first_i1pro.py)."""
from __future__ import annotations

import logging
from pathlib import Path

import pytest

from tests.i1io_table import bed_sim as B
from tests.i1io_table import job_harness as H
from tests.i1io_table.test_4418_dual_table_verification import _verification
from tests.i1io_table.test_4418_reuse_aims_calibration import calibration
from tests.i1io_table.test_4422_first_i1pro import SPOT, STRIP, _job, _saved, _word
from tests.i1io_table.test_job_ending import project
from tests.i1io_table.test_job_reading import read_page, ready_to_read
from tests.i1io_table.test_job_safety import shaped_sheet
from tests.i1io_table.test_pieces_measured import _on_to, chart, four  # noqa: F401  (fixtures)
from tests.i1io_table.test_window import open_window, settings  # noqa: F401
from tests.i1io_table.window_sim import WindowSim
from workflow import average_runner as AV
from workflow import measurement_messages as M
from workflow.i1io.table import reuse_aims as ra


@pytest.fixture(autouse=True)
def _no_kept_aims():
    ra.put(None)
    yield
    ra.put(None)


@pytest.mark.parametrize("asking", [False, True], ids=("pop-ups", "panel"))
def test_the_notice_comes_once_and_the_pages_say_i1pro(qtbot, monkeypatch, tmp_path, settings,  # noqa: F811
                                                       caplog, asking):
    caplog.set_level(logging.INFO)
    win, sim, run, p, saved, _f = open_window(
        qtbot, monkeypatch, tmp_path, settings, asking=asking,
        sim=WindowSim(instrument="i1pro"))
    p.script["first_i1pro"] = "Go on"
    assert p.drive_until("first_i1pro") == "first_i1pro"
    assert not any(s[1:3] == "m2" for s in sim.sim.received)
    assert win._title.text() == M.M_I1IO_DRIVE_FIRST_I1PRO.render(rows="")[0]
    assert "Rev A to D" in win._text.text() and "M0" in win._text.text()
    texts = []
    show = win._show

    def watched(*a, **k):
        out = show(*a, **k)
        texts.append(win._text.text())
        return out
    monkeypatch.setattr(win, "_show", watched)
    p.drive_until("end_of_session")
    p.press("Save and stop")
    assert p.seen.count("first_i1pro") == 1 and texts
    assert not [t for t in texts if "i1Pro 2" in t and "Rev A" not in t]
    assert saved
    text = Path(run.measurement_ti3).read_text(encoding="utf-8")
    assert _word(text, "DEVCALSTD") == "GMDI"
    lines = [r.getMessage() for r in caplog.records if "table instrument" in r.getMessage()]
    assert len(lines) == 1 and "GretagMacbeth i1 Pro" in lines[0]
    assert "serial" not in lines[0].lower()


def test_with_an_i1pro2_nothing_of_it_is_shown(qtbot, monkeypatch, tmp_path, settings):  # noqa: F811
    win, sim, run, p, saved, _f = open_window(qtbot, monkeypatch, tmp_path, settings, asking=False)
    p.drive_until("end_of_session")
    assert "first_i1pro" not in p.seen
    assert win._for_the_instrument("the i1Pro 2") == "the i1Pro 2"
    win._on_end_pressed()
    p.idle()


def test_an_instrument_that_is_neither_is_named_as_such(qtbot, monkeypatch, tmp_path, settings):  # noqa: F811
    win, sim, run, p, *_ = open_window(qtbot, monkeypatch, tmp_path, settings, asking=False,
                                       sim=WindowSim(faults={"open": "wrong_model"}))
    seen = []
    for _ in range(40):
        page = p.page()
        seen.append(win._text.text())
        if "neither an i1Pro 2 nor an i1Pro of the first" in seen[-1] or page not in p.script:
            break
        p.answer_page(page)
    assert "neither an i1Pro 2 nor an i1Pro of the first" in seen[-1], (page, seen[-1])


# ---- every kind of run ---------------------------------------------------------------------

@pytest.mark.parametrize("kind", ["profiling", "calibration", "verification"])
def test_every_kind_of_run(tmp_path, kind):
    if kind == "profiling":
        place = project(tmp_path)[1]
    elif kind == "calibration":
        place = calibration(tmp_path)[1]
    else:
        place = _verification(tmp_path)[1]
    sheet = shaped_sheet([8] * 3, along=12.0, across=8.0, w=210.0, h=297.0)
    job, sim, helper, run, p = _job(tmp_path / "s", args=STRIP, sheet=sheet, run=place)
    ready_to_read(job, p)
    assert all(r.ok for r in read_page(job, p))
    text = _saved(job, run)
    assert _word(text, "TARGET_INSTRUMENT") == "GretagMacbeth i1 Pro"
    assert _word(text, "DEVCALSTD") == "GMDI" and "NUMBER_OF_SETS 24" in text


# ---- averaging ------------------------------------------------------------------------------

def _ti3(tmp_path, name, instrument, table):
    from workflow.i1io.table import measurement as ms
    f = tmp_path / name
    said = f'{ms.TABLE_KEYWORD} "YES"\n' if table else ""
    f.write_text(f'CTI3\n\nTARGET_INSTRUMENT "{instrument}"\n{said}BEGIN_DATA\nEND_DATA\n',
                 encoding="utf-8")
    return f


def test_averaging_knows_the_same_names_as_the_table():
    from workflow.i1io.table import measurement as ms
    from workflow.i1io.table import spot as sp
    assert (AV.TABLE_KEYWORD, AV.FIRST_I1PRO_NAMES) == (ms.TABLE_KEYWORD, sp.I1PRO_MODELS)


@pytest.mark.parametrize("a,b,table,refused", [
    ("GretagMacbeth i1 Pro", "X-Rite i1 Pro 2", True, True),
    ("GretagMacbeth i1 Pro", "X-Rite i1 Pro 2", False, False),       # by hand: as before
    ("GretagMacbeth i1 Pro", "GretagMacbeth i1 Pro", True, False),
    ("X-Rite i1 Pro 2", "X-Rite i1 Pro 2", True, False)])
def test_two_instruments_are_not_averaged_when_the_table_read_one(tmp_path, a, b, table, refused):
    files = [_ti3(tmp_path, "a.ti3", a, table), _ti3(tmp_path, "b.ti3", b, False)]
    assert bool(AV.AverageRunner._two_instruments(files)) is refused


# ---- real charts from the layout engine, on the bed ---------------------------------------------

@pytest.mark.parametrize("what", ["hexagons", "squares"])
def test_a_real_chart_on_the_bed(tmp_path, what):
    kw = {"i1io_hex": True, "i1io_hex_turned": True, "patch_w": 8.0, "patch_h": 8.0,
          "i1io_limits": 2} if what == "hexagons" else {}
    ch = B.build_chart(tmp_path, count=60, **kw)
    job, sim, helper, _r = B.bed_job(tmp_path / "s", ch, B.Bed(ch.laid(0)), run=ch.run)
    helper.instrument = "i1pro"
    p = H.Person(job, sim)
    assert job.set_options(SPOT if what == "hexagons" else STRIP).ok
    ready_to_read(job, p)
    assert all(r.ok for r in read_page(job, p)) and not helper.scans
    assert _word(_saved(job, ch.run), "DEVCALSTD") == "GMDI"


def test_the_first_two_pieces_of_a_cut_sheet(tmp_path, four):  # noqa: F811
    bed = B.Bed(four.laid(0))
    job, sim, helper, _r = B.bed_job(tmp_path / "s", four, bed, run=four.run)
    helper.instrument = "i1pro"
    p = H.Person(job, sim)
    assert job.set_options(STRIP).ok
    ready_to_read(job, p)
    assert all(r.ok for r in read_page(job, p))
    _on_to(job, p, bed, four, 1)
    assert all(r.ok for r in read_page(job, p)) and not helper.scans
    assert _word(_saved(job, four.run), "DEVCALSTD") == "GMDI"
