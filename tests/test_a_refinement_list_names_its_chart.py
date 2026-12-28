"""A refinement-strips list records the chart it was made for, and the Measure
tab ticks it for you only when it fits the chart you measure now (Basti,
2026-10-25, from jctay's forum post 149834: a list from a check of an earlier
layout was ticked by itself on a rebuilt chart)."""
from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from workflow import profcheck_runner as P                    # noqa: E402

TI2 = """CTI2
CREATED "{when}"
NUMBER_OF_FIELDS 4
BEGIN_DATA_FORMAT
SAMPLE_ID SAMPLE_LOC RGB_R RGB_G
END_DATA_FORMAT
NUMBER_OF_SETS 2
BEGIN_DATA
1 A1 {a} 0.0
2 A2 100.0 0.0
END_DATA
"""


def _chart(p: Path, a="50.0", when="Mon"):
    p.write_text(TI2.format(a=a, when=when), encoding="latin-1")
    return p


def test_the_fingerprint_ignores_the_date_and_follows_the_patches(tmp_path):
    a = P.chart_fingerprint(_chart(tmp_path / "a.ti2", when="Mon"))
    b = P.chart_fingerprint(_chart(tmp_path / "b.ti2", when="Tue"))
    c = P.chart_fingerprint(_chart(tmp_path / "c.ti2", a="51.0"))
    assert a and a == b and a != c


def test_a_list_for_this_chart_fits_and_one_for_another_does_not(tmp_path):
    chart = _chart(tmp_path / "x.ti2")
    lst = P.write_refine_strips(tmp_path, "x", [("A", 3.0)], chart=chart)
    assert P.refine_list_fingerprint(lst) == P.chart_fingerprint(chart)
    assert P.parse_refine_strips(lst) == ["A"], "the strips must still read"
    assert P.refine_list_fits_chart(lst, chart) == ""
    _chart(chart, a="60.0")                 # the chart is built again
    assert P.refine_list_fits_chart(lst, chart) == "other_chart"


def test_an_old_list_counts_as_not_matching_when_the_chart_is_newer(tmp_path):
    lst = tmp_path / "Refine_Strips_x.txt"
    lst.write_text("# CHROMIQ_REFINE_STRIPS_V1\nA\t3.00\n", encoding="utf-8")
    old = time.time() - 3600
    os.utime(lst, (old, old))
    chart = _chart(tmp_path / "x.ti2")
    assert P.refine_list_fits_chart(lst, chart) == "older_than_chart"
    os.utime(chart, (old - 60, old - 60))
    assert P.refine_list_fits_chart(lst, chart) == ""


def test_the_measure_tab_asks_the_rule_and_explains(qapp):
    import inspect
    from ui.tabs import tab_measure
    src = inspect.getsource(tab_measure)
    assert "refine_list_fits_chart(" in src
    assert "rcb.setChecked(not why)" in src
    assert "setToolTip(tip)" in src


# --- a list belongs to the measurement it was made from (4.3.133) -----------

TI3 = """CTI3
NUMBER_OF_FIELDS 5
BEGIN_DATA_FORMAT
SAMPLE_ID SAMPLE_LOC XYZ_X XYZ_Y XYZ_Z
END_DATA_FORMAT
NUMBER_OF_SETS {n}
BEGIN_DATA
{rows}
END_DATA
"""


def _ti3(p: Path, readings: dict) -> Path:
    rows = "\n".join(f'{i} "{loc}" {x:.6f} {x:.6f} {x:.6f}'
                     for i, (loc, x) in enumerate(readings.items(), 1))
    p.write_text(TI3.format(n=len(readings), rows=rows), encoding="latin-1")
    return p


CHECKED = {"A1": 10.0, "A2": 20.0, "C1": 30.0, "C2": 0.41}


def _list(folder: Path, ti3: Path) -> Path:
    return P.write_refine_strips(folder, "x", [("A", 9.0), ("C", 8.0)],
                                 patches=[("A1", 9.0), ("C2", 8.0)],
                                 measurement=ti3)


def test_the_list_records_the_readings_it_was_made_from(tmp_path):
    lst = _list(tmp_path, _ti3(tmp_path / "x.ti3", CHECKED))
    assert P.refine_list_readings(lst) == [("A1", "XYZ", 10.0, 10.0, 10.0),
                                           ("C2", "XYZ", .41, .41, .41)]
    # an older ChromIQ and this one still read the strips and patches
    assert P.parse_refine_strips(lst) == ["A", "C"]
    assert P.parse_refine_patches(lst) == ["A1", "C2"]


def test_a_fresh_measurement_ends_the_old_list_whatever_the_file_times(tmp_path):
    lst = _list(tmp_path, _ti3(tmp_path / "x.ti3", CHECKED))
    fresh = _ti3(tmp_path / "x.ti3", {k: v + 0.004 for k, v in CHECKED.items()})
    old = time.time() - 9999
    os.utime(fresh, (old, old))                   # a restored backup, a copy
    assert P.refine_list_fits_measurement(lst, fresh) == "other_measurement"


def test_a_chance_near_match_is_another_reading_and_rounding_is_not(tmp_path):
    """Two real readings of one patch can agree to 0.0003; a file rewritten
    with fewer digits differs by its rounding only."""
    old = _ti3(tmp_path / "x.ti3", CHECKED)
    lst = _list(tmp_path, old)
    near = _ti3(tmp_path / "near.ti3", {k: v + 0.0003 for k, v in CHECKED.items()})
    assert P.refine_list_fits_measurement(lst, near) == "other_measurement"
    rounded = _ti3(tmp_path / "r.ti3", {k: v + 0.00005 for k, v in CHECKED.items()})
    assert P.refine_list_fits_measurement(lst, rounded) == ""


def test_the_same_measurement_copied_or_restored_keeps_its_list(tmp_path):
    ti3 = _ti3(tmp_path / "x.ti3", CHECKED)
    lst = _list(tmp_path, ti3)
    new = time.time() + 9999
    os.utime(ti3, (new, new))
    assert P.refine_list_fits_measurement(lst, ti3) == ""


def test_a_refinement_half_done_goes_on_and_a_finished_one_is_over(tmp_path):
    ti3 = _ti3(tmp_path / "x.ti3", CHECKED)
    lst = _list(tmp_path, ti3)
    _ti3(ti3, {**CHECKED, "A1": 11.0, "A2": 21.0})
    assert P.refine_list_fits_measurement(lst, ti3) == ""
    _ti3(ti3, {**CHECKED, "A1": 11.0, "A2": 21.0, "C1": 31.0, "C2": 0.45})
    assert P.refine_list_fits_measurement(lst, ti3) == "other_measurement"


def test_an_old_list_without_readings_goes_by_the_time(tmp_path):
    lst = tmp_path / "Refine_Strips_x.txt"
    lst.write_text("# CHROMIQ_REFINE_STRIPS_V1\nA\t3.00\n", encoding="utf-8")
    ti3 = _ti3(tmp_path / "x.ti3", CHECKED)
    old = time.time() - 3600
    os.utime(lst, (old, old))
    assert P.refine_list_fits_measurement(lst, ti3) == "older_than_measurement"
    os.utime(ti3, (old - 60, old - 60))
    assert P.refine_list_fits_measurement(lst, ti3) == ""


def test_no_measurement_is_no_reason(tmp_path):
    lst = _list(tmp_path, _ti3(tmp_path / "x.ti3", CHECKED))
    assert P.refine_list_fits_measurement(lst, None) == ""
    assert P.refine_list_fits_measurement(lst, tmp_path / "gone.ti3") == ""


def test_both_places_that_write_a_list_name_the_measurement():
    import inspect
    from ui.tabs import tab_check_refine
    src = inspect.getsource(tab_check_refine)
    calls = src.count("write_refine_strips(\n")
    assert calls == 2 and src.count("measurement=self._ti3_path,") == 1 \
        and src.count("measurement=ti3,") == 1


def _tab_on(qapp, tmp_path, ti3_values, list_from):
    """The real Measure tab on a run folder that holds a chart, a measurement
    and the list of a check of *list_from*."""
    from PyQt6.QtCore import QSettings
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from ui.tabs.tab_measure import TabMeasure
    run = tmp_path / "run2"
    (run / "reports").mkdir(parents=True)
    chart = _chart(run / "x.ti2")
    checked = _ti3(tmp_path / "checked.ti3", list_from)
    lst = P.write_refine_strips(run / "reports", "x", [("A", 9.0)],
                                patches=[("A1", 9.0)], chart=chart,
                                measurement=checked)
    if ti3_values:
        _ti3(run / "x.ti3", ti3_values)
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    t = TabMeasure(ArgyllRunner(s), s)
    t.set_ti1_path(chart)
    return t, lst


def test_after_duplicate_and_a_fresh_measurement_the_box_is_not_ticked(
        qapp, tmp_path):
    t, lst = _tab_on(qapp, tmp_path, {"A1": 12.0, "A2": 22.0}, CHECKED)
    for cb in (t._refine_cb, t._m_refine_cb):
        assert cb.isEnabled() and not cb.isChecked()
        assert "no longer in your measurement" in cb.toolTip()
    assert "no longer in your measurement" in t._log.toPlainText()
    assert lst.is_file(), "a list is never deleted"


def test_the_list_of_this_measurement_is_ticked(qapp, tmp_path):
    t, _ = _tab_on(qapp, tmp_path, CHECKED, CHECKED)
    assert t._refine_cb.isChecked() and t._m_refine_cb.isChecked()
    assert not t._refine_cb.toolTip()


@pytest.mark.parametrize("same", [True, False])
def test_a_dated_verification_is_compared_with_its_own_readings(
        qapp, tmp_path, monkeypatch, same):
    """The run's own list and measurement say nothing about a date's."""
    from ui.tabs.tab_measure import TabMeasure
    t, _ = _tab_on(qapp, tmp_path, CHECKED, CHECKED)
    day = tmp_path / "verifications" / "2026-12-28"
    day.mkdir(parents=True)
    own = {"A1": 12.0, "A2": 22.0}
    ti3 = _ti3(day / "x-verify.ti3", own)
    from workflow.run_compliance import reports_dir_for
    lst = P.write_refine_strips(
        reports_dir_for(ti3), "x", [("A", 9.0)], patches=[("A1", 9.0)],
        chart=tmp_path / "run2" / "x.ti2",
        measurement=ti3 if same else tmp_path / "run2" / "x.ti3")
    monkeypatch.setattr(TabMeasure, "_is_verification_run", lambda self: True)
    monkeypatch.setattr(TabMeasure, "_selected_measurement_ti3", lambda self: ti3)
    t.set_ti1_path(tmp_path / "run2" / "x.ti2")
    assert t._refine_strips_path == lst
    assert t._refine_cb.isChecked() is same
    assert t._m_refine_cb.isChecked() is same
