"""4.3.122, review finding B1: "Skip initial calibration (-N)", the instrument's own tile, and a
calibration that did not finish: the instrument may still lie out of the arm. "Next step" went on to
the aims, which the job refuses until a calibration is made: refused every time, and the person could
only end the measurement. Now "Next step" makes the calibration on the own tile again."""
from __future__ import annotations

import pytest

from tests.i1io_table.test_job_reading import small_sheet
from tests.i1io_table.test_window import ARGS, open_window, settings  # noqa: F401
from tests.i1io_table.window_sim import WindowSim
from ui import i1io_table_window as W


def _open(qtbot, monkeypatch, tmp_path, settings, place, faults=None):  # noqa: F811
    settings.set(W.CAL_KEY, place)
    win, sim, _r, p, *_rest = open_window(
        qtbot, monkeypatch, tmp_path, settings, asking=False, sheet=small_sheet([4, 4, 4, 4]),
        sim=WindowSim(faults=faults or {}), args=[*ARGS, "-N"])
    return win, sim, p


@pytest.mark.parametrize("way", ["the calibration fails", "End this step at Seated"])
def test_next_step_asks_for_the_own_tile_again(qtbot, monkeypatch, tmp_path, settings, way):  # noqa: F811
    fails = way == "the calibration fails"
    win, sim, p = _open(qtbot, monkeypatch, tmp_path, settings, "own tile",
                        {"open": "cal_fails", "open_at": 2} if fails else None)
    job = sim.jobs[0]
    if fails:
        p.drive_until("refused")
    else:
        p.drive_until("calibration_reseated")
        p.press("End this step")
        p.idle()
    assert job.instrument_out and job.minus_n_checked and job.calibration is None
    assert "Next step" in p.labels()
    p.press("Next step")
    p.idle()
    assert p.page() == "calibration_own_tile"          # not another refusal
    p.drive_until("rows")
    assert job.calibration is not None and not job.instrument_out
    win._popup.hide()


def test_minus_n_on_the_tables_tile_goes_on_as_before(qtbot, monkeypatch, tmp_path, settings):  # noqa: F811
    """A failed calibration on the table's tile leaves the instrument in the arm: the next step is
    still the aims (as in 4.3.121)."""
    win, sim, p = _open(qtbot, monkeypatch, tmp_path, settings, "table tile",
                        {"open": "cal_fails", "open_at": 2})
    p.drive_until("refused")
    job = sim.jobs[0]
    assert not job.instrument_out and job.minus_n_checked and job.calibration is None
    assert win._next_action()[0] == job.align
    win._popup.hide()
