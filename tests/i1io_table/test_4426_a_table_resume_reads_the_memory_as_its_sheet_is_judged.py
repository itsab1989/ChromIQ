"""A verification judged against its profile's prediction, resumed on the table.

The stored yellow memory is read against the expected colours, so they must be
known first: read before them, an entry was converted as if it counted from the
chart's own estimate (UMM 10.6b). The hand path had the order right.
"""
from __future__ import annotations

import inspect

from tests.i1io_table.test_window_in_the_measure_tab import (  # noqa: F401
    beta, start, tab, table_run)
from workflow import confirmed_patches as cp
from workflow import verify_expected as ve
from workflow.icc_info import xyz_to_lab

WHITE = 'APPROX_WHITE_POINT "95.045781 100.000003 108.905751"'


def _lab(xyz):
    return xyz_to_lab(tuple(v / 100.0 for v in xyz))


def test_the_memory_is_taken_after_the_expected_colours(tab, beta, tmp_path, monkeypatch):  # noqa: F811
    run, _sheet = table_run(tmp_path)
    for f in (run.chart_ti2, run.artefact(".ti1")):
        text = f.read_text(encoding="ascii")
        f.write_text(text.replace('COLOR_REP "RGB"', WHITE + '\nCOLOR_REP "RGB"', 1),
                     encoding="ascii")
    # A1's reading; its ΔE happens to be the one the unadapted estimate gives.
    measured, own = (30.0, 32.0, 20.0), (50.0, 50.0, 50.0)
    m, e = _lab(measured), _lab(own)
    de = round(sum((a - b) ** 2 for a, b in zip(m, e)) ** 0.5, 2)
    entry = {"kind": "confirmed", "de": de, "prev_de": de, "exp_lab": list(e),
             "meas_lab": list(m), "shift": [a - b for a, b in zip(m, e)],
             "standout": None}
    run.measurement_ti3.write_text(
        run.chart_ti2.read_text(encoding="ascii").replace("CTI2", "CTI3", 1),
        encoding="ascii")
    cp.write(run.measurement_ti3, {"A1": entry}, "patch")
    le = ve.LiveExpected(ve.SOURCE_PREDICTION, "t", {"A1": (41.0, 40.0, 30.0)})
    monkeypatch.setattr(tab, "_begin_live_expected",
                        lambda: setattr(tab, "_live_expected", le))
    monkeypatch.setattr(tab, "_table_refinement_locs", lambda _p: {"A1", "A2"})
    monkeypatch.setattr(tab, "_confirm_replacing_measurement", lambda: True)
    got = []
    real = tab._load_confirmed_memory

    def load(ti3):
        mode = real(ti3)
        got.append((ti3, tab._chart_estimate_is_d65(), tab._live_expected,
                    tab._flag_judge()._refs["A1"].de))
        return mode
    monkeypatch.setattr(tab, "_load_confirmed_memory", load)
    start(tab, run, monkeypatch)
    assert getattr(tab, "_table_window", None) is not None
    assert got and got[0][0] == run.measurement_ti3 and got[0][1] is True
    assert all(live is le and shown == de for _t, _w, live, shown in got)
    assert tab._live_expected is le


def test_every_start_settles_the_expected_colours_first():
    from ui.tabs.tab_measure import TabMeasure
    src = inspect.getsource(TabMeasure)
    calls = [i for i in range(len(src)) if src.startswith("self._take_session_memory(", i)]
    assert len(calls) == 2                       # the table and the hand measurement
    table = inspect.getsource(TabMeasure._started_the_table_drive)
    assert table.index("self._begin_live_expected()") < table.index(
        "self._take_session_memory(")
