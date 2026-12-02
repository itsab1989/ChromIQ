"""4.3.88 fix bundle (a second i1iO 2 table owner's 4.3.87 logs, 2 Dec 2026): the logs tell
the truth about how the rows are read and what a chart is aimed at.

* item 1: "Patch-by-patch mode (-p)" was honoured but never listed in ``used``, so the job
  log's "reading options" line showed nothing for it (strip mode said "strip").
* item 2: the alignment line said "(hexagonal patches)" for every bracket chart; square-patch
  charts have corner brackets too since 4.3.80.
* item 3: the app log's "table session" line says how the rows are read.
Log text only: nothing the table reads or is sent changes."""
from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest

from tests.i1io_table import job_harness as H
from tests.i1io_table import reader_sim as RS
from tests.i1io_table.test_window import ARGS, open_window, settings  # noqa: F401
from workflow.i1io.table import job as J
from workflow.i1io.table import spot as sp


def test_item1_patch_by_patch_is_said_in_used():
    rep = sp.options_from_chartread_args(["-v", "-c", "1", "-p", "-S", "Chart"])
    assert rep.ok and not rep.options.strip
    assert rep.used == ("-p", "-S")
    # said once, however often it was given
    assert sp.options_from_chartread_args(["-p", "-p", "Chart"]).used == ("-p",)
    # strip mode unchanged
    strip = sp.options_from_chartread_args(["-v", "-c", "1", "-S", "Chart"])
    assert strip.used == ("-S", "strip") and "-p" not in strip.used
    # what the reader gets is unchanged by the word in "used"
    assert rep.options.reader_args() == ("-S",)


def _sheet_4380():
    return json.loads((Path(__file__).parent.parent / "data"
                       / "i1io_4380_bracket_chart.i1io.json").read_text(encoding="utf-8"))


def test_item1_and_2_the_job_log_of_a_square_bracket_chart(tmp_path):
    sheet = _sheet_4380()
    job, sim, _helper, _run = RS.make_reading_job(tmp_path, sheet=sheet,
                                                  aims=H.demo_aims(sheet),
                                                  ask_after_each_step=False)
    assert not job.hexagonal()
    assert job.set_options(["-p"]).ok
    p = H.Person(job, sim, {J.Confirm.FRONT_CHOICE: "go on"})
    for s in ("open", "calibrate", "align"):
        r = p.drive(getattr(job, s)())
        assert r.ok, (s, r.reason, r.detail)
    log = job.diag.log_path.read_text(encoding="utf-8")
    job.close()
    assert 'reading options: {"used": ["-p"]' in log
    assert ("aimed at the corner of each of its three corner brackets (square patches) "
            "(aim at: bracket corners; the Aim at choice does not apply)") in log
    assert "hexagonal patches" not in log


@pytest.mark.parametrize("args, want", (
    (ARGS, 'rows_read="patch by patch" '),
    ([a for a in ARGS if a != "-p"], "rows_read=strip "),
))
def test_item3_the_table_session_line_says_how_rows_are_read(qtbot, monkeypatch, tmp_path,
                                                             settings, caplog,  # noqa: F811
                                                             args, want):
    assert "-p" in ARGS
    with caplog.at_level(logging.INFO, logger="chromiq.events"):
        open_window(qtbot, monkeypatch, tmp_path, settings, asking=False, args=list(args))
    m = [r.getMessage() for r in caplog.records if r.name == "chromiq.events"]
    (opened,) = [x for x in m if x.startswith("table session:")]
    assert want in opened, opened
