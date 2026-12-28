"""4.3.134 (UMM 10.6c): a row read in two passes hands each patch's M1 and M2 to the preview, the
very values its files hold, and nothing about the row's records changes. Simulated table only."""
from __future__ import annotations

from pathlib import Path

import pytest

from tests.i1io_table.test_4350_dual_m1_m2_per_row import SPOT, STRIP, _job, _read_all
from tests.i1io_table.test_dual_table import _ready
from tests.i1io_table.test_window import settings  # noqa: F401 (fixture)
from workflow import i1pro3_conditions as ic
from workflow.measurement_report import parse_ti3


def _xyz(path):
    d = parse_ti3(path)
    return {loc: list(d.xyz[i]) for i, loc in enumerate(d.sample_locs)}


@pytest.mark.parametrize("args", [STRIP, SPOT], ids=["rows", "patch by patch"])
def test_the_events_carry_what_the_files_hold(tmp_path, args):
    job, _sim, _h, run, p, _rep = _job(tmp_path, args=args)
    seen = {}
    job.on_progress = lambda ev: seen.update({ev["loc"]: ev}) if ev["event"] == "patch_read" else None
    _ready(job, p)
    assert all(r.ok for r in _read_all(job, p)) and job.save().ok
    main = Path(run.measurement_ti3)
    assert seen and set(seen) == set(_xyz(main))
    for cond in ("M1", "M2"):
        held = _xyz(ic.condition_file(main, cond))
        for loc, ev in seen.items():
            assert ev["cond"][cond] == pytest.approx(held[loc], abs=2e-3), (loc, cond)
