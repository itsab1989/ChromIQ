"""A measurement stopped, saved and continued later is ONE measurement (4.3.139).

Every stop writes a report, dated by the file as it was then, so one sheet read
once stood in the Measurement Report as three measurements, each a possible
trend point. The later report now records what it continues; the window lists
the latest state only, and the earlier reports stay on disk, byte for byte, and
in "Report shown", named "unfinished, n of N patches".

A MISSING LINK ALWAYS MEANS "SHOW IT": measured again, imported, a complete
measurement read again, an older ChromIQ's reports.
"""
from __future__ import annotations

import json
import os
import shutil

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tests.test_import_measurement_module import (  # noqa: E402
    _PATCHES, _cgats, _env, _tab)
from workflow.measurement_continuation import (  # noqa: E402
    continues, earlier_states, link_at_end, state_at_start)

DAY = 1798000000


def _write(ti3, patches, when):
    ti3.parent.mkdir(parents=True, exist_ok=True)
    ti3.write_text(_cgats("CTI3", patches), encoding="utf-8")
    os.utime(ti3, (when, when))


@pytest.fixture(params=["profiling", "verification", "calibration"])
def place(request, tmp_path, qapp):
    """(settings, tab, chart, measurement file) of each run type."""
    s, fm, ctl = _env(tmp_path)
    tab = _tab(s, fm, ctl)
    run = fm.project().current_run()
    if request.param == "profiling":
        chart, ti3 = run.chart_ti2, run.measurement_ti3
    elif request.param == "verification":
        run.profile_icc.write_bytes(b"icc")
        chart = run.verify_chart_ti2
        ti3 = run.verification("2026-12-15_100000").measurement_ti3
    else:
        ti3 = tmp_path / "P" / "cal" / "P-cal.ti3"
        chart = ti3.with_suffix(".ti2")
    chart.parent.mkdir(parents=True, exist_ok=True)
    chart.write_text(_cgats("CTI2", _PATCHES), encoding="utf-8")
    tab._ti1_path = chart.with_suffix(".ti1")
    tab._save_report_cb.setChecked(True)
    yield s, tab, chart, ti3
    tab.deleteLater()


def _reports(ti3):
    return sorted((ti3.parent / "reports").glob("report_*.json"),
                  key=lambda p: json.loads(p.read_text(encoding="utf-8"))["created"])


def _stop_and_continue(tab, ti3, counts=(3, 5, 8), note=True):
    """The tab's own two steps round a session: the note at the start, the
    report at the end."""
    for i, n in enumerate(counts):
        tab._note_what_this_read_continues(ti3 if i and note else None)
        _write(ti3, _PATCHES[:n], DAY + 100 * i)
        tab._maybe_save_measurement_report(ti3)


def _window(s, ti3, qapp):
    from ui.dialogs.measurement_report_dialog import MeasurementReportDialog
    dlg = MeasurementReportDialog(s, None, initial_ti3=ti3)
    dlg.show()
    qapp.processEvents()
    return dlg


def _entries(dlg):
    c = dlg._saved_combo
    return [c.itemText(i) for i in range(c.count()) if c.itemData(i)]


def _pick(dlg, words, qapp):
    c = dlg._saved_combo
    i = next(i for i in range(c.count()) if words in c.itemText(i))
    c.setCurrentIndex(i)
    dlg._on_saved_chosen(i)
    qapp.processEvents()


def _patches(rows):
    return [r["patches"] for r in rows]


def test_one_row_and_every_report(place, qapp):
    s, tab, _chart, ti3 = place
    _stop_and_continue(tab, ti3)
    files = _reports(ti3)
    assert len(files) == 3
    links = [json.loads(p.read_text(encoding="utf-8")).get("continues") for p in files]
    assert links[0] is None
    assert [(x["patches"], x["total"]) for x in links[1:]] == [(3, 8), (5, 8)]
    before = [p.read_bytes() for p in files]
    dlg = _window(s, ti3, qapp)
    try:
        assert _patches(dlg._history) == [8]
        assert dlg._profile_list.count() == 2          # the name and one date
        stopped = [x for x in _entries(dlg) if "unfinished" in x]
        assert len(stopped) == 2
        assert "· unfinished, 5 of 8 patches ·" in stopped[0]
        assert "· unfinished, 3 of 8 patches ·" in stopped[1]
        # the earlier report opens as saved, with its own measurement ticked
        _pick(dlg, "unfinished, 3 of 8", qapp)
        assert _patches(dlg._history) == [3, 8]
        assert _patches(dlg._runs_for_document()) == [3]
        # and it leaves the list again with a new report
        _pick(dlg, "New report", qapp)
        assert _patches(dlg._history) == [8]
        dlg._select_all_btn.click()
        assert _patches(dlg._runs_for_document()) == [8]
    finally:
        dlg.close()
    assert [p.read_bytes() for p in files] == before


def test_a_report_made_again_keeps_the_link(place, qapp, monkeypatch):
    """Generate for the finished measurement, and then the automatic report
    is gone: the stopped parts must not come back as measurements."""
    s, tab, _chart, ti3 = place
    _stop_and_continue(tab, ti3)
    automatic = _reports(ti3)[-1]
    dlg = _window(s, ti3, qapp)
    try:
        monkeypatch.setattr(dlg, "_say_generated", lambda *a: None)
        _pick(dlg, "New report", qapp)
        dlg._on_generate_report()
        qapp.processEvents()
    finally:
        dlg.close()
    assert len(_reports(ti3)) == 4
    automatic.unlink()
    dlg = _window(s, ti3, qapp)
    try:
        assert _patches(dlg._history)[-1] == 8
        assert 5 not in _patches(dlg._history)
    finally:
        dlg.close()


@pytest.mark.parametrize("gone", [[2], [1, 2]])
def test_deleting_an_unfinished_report_brings_no_other_back(place, qapp, gone):
    """The report in between was the only one that named the first part, so
    deleting it made the first part a measurement of its own."""
    s, tab, _chart, ti3 = place
    _stop_and_continue(tab, ti3, counts=(2, 3, 5, 8))
    files = _reports(ti3)
    last = json.loads(files[-1].read_text(encoding="utf-8"))
    assert [x["patches"] for x in last["continues"]["before"]] == [3, 2]
    for i in gone:
        files[i].unlink()
    dlg = _window(s, ti3, qapp)
    try:
        assert _patches(dlg._history) == [8]
        assert any("unfinished, 2 of 8" in x for x in _entries(dlg))
    finally:
        dlg.close()


def test_the_measurement_in_the_folder_is_always_listed(place, qapp):
    """Continued on a wrong sheet, and the stopped file put back by hand: it
    is the run's measurement again, whatever a report says about it."""
    s, tab, _chart, ti3 = place
    _stop_and_continue(tab, ti3, counts=(3,))
    kept = ti3.with_name("kept")
    shutil.copy2(ti3, kept)
    tab._note_what_this_read_continues(ti3)
    _write(ti3, _PATCHES[:8], DAY + 100)
    tab._maybe_save_measurement_report(ti3)
    shutil.copy2(kept, ti3)
    kept.unlink()
    dlg = _window(s, ti3, qapp)
    try:
        assert _patches(dlg._history) == [3, 8]
        assert not any("unfinished" in x for x in _entries(dlg))
    finally:
        dlg.close()


def test_a_project_renamed_in_between_keeps_the_link(place, qapp):
    s, tab, chart, ti3 = place
    _stop_and_continue(tab, ti3, counts=(2, 3))
    new = ti3.with_name("New" + ti3.name)
    os.rename(ti3, new)
    os.rename(chart, chart.with_name("New" + chart.name))
    tab._ti1_path = chart.with_name("New" + chart.name).with_suffix(".ti1")
    tab._note_what_this_read_continues(new)
    _write(new, _PATCHES[:8], DAY + 300)
    tab._maybe_save_measurement_report(new)
    dlg = _window(s, new, qapp)
    try:
        assert _patches(dlg._history) == [8]
        assert len([x for x in _entries(dlg) if "unfinished" in x]) == 2
    finally:
        dlg.close()


def test_without_a_link_every_row_is_shown(place, qapp):
    """Reports of an older ChromIQ, or a sheet measured again."""
    s, tab, _chart, ti3 = place
    _stop_and_continue(tab, ti3, note=False)
    dlg = _window(s, ti3, qapp)
    try:
        assert _patches(dlg._history) == [3, 5, 8]
        assert not [x for x in _entries(dlg) if "unfinished" in x]
    finally:
        dlg.close()


def test_what_is_not_a_continuation(tmp_path):
    chart, ti3 = tmp_path / "c.ti2", tmp_path / "c.ti3"
    chart.write_text(_cgats("CTI2", _PATCHES), encoding="utf-8")
    # a complete measurement read again, wholly or in part
    _write(ti3, _PATCHES, DAY)
    assert state_at_start(ti3, chart) is None
    # nothing there, or a chart of unknown size
    assert state_at_start(tmp_path / "none.ti3", chart) is None
    _write(ti3, _PATCHES[:4], DAY)
    assert state_at_start(ti3, tmp_path / "none.ti2") is None
    start = state_at_start(ti3, chart)
    assert (start["patches"], start["total"]) == (4, 8)
    # the session added nothing
    assert link_at_end(start, ti3, "later") is None
    # another measurement took its place (an import after a stopped read)
    _write(ti3, [(r * .7, g * .7 + 9, b * .7 + 9) for r, g, b in _PATCHES],
           DAY + 9)
    assert link_at_end(start, ti3, "later") is None
    # the same date: it is the same measurement already
    _write(ti3, _PATCHES, DAY + 9)
    assert link_at_end(start, ti3, start["created"]) is None
    assert link_at_end(start, ti3, "later")["patches"] == 4


@pytest.mark.parametrize("link", [
    None, 5, [], {}, {"created": "2026-01-01", "patches": "3", "total": 8},
    {"created": "2026-01-01", "patches": 8, "total": 8},
    {"created": "2027-01-01", "patches": 3, "total": 8}])
def test_a_link_that_cannot_be_read_hides_nothing(link):
    rep = {"created": "2026-06-01", "_origin_dir": "/x", "ti3": "a.ti3",
           "continues": link}
    assert continues(rep) is None and earlier_states([rep]) == {}


def test_another_runs_measurement_is_never_hidden():
    link = {"created": "2026-01-01", "ti3": "a.ti3", "patches": 3, "total": 8}
    states = earlier_states([{"created": "2026-06-01", "_origin_dir": "/run2",
                              "ti3": "a.ti3", "continues": link}])
    assert list(states) == [("/run2", "2026-01-01", "a.ti3")]


def test_a_raw_sheet_is_never_compared_with_itself(tmp_path):
    """Three reports of one place name one file; the change against the last
    raw check read 0.00 for a sheet compared with itself."""
    from workflow.measurement_report import annotate_raw_drift
    _write(tmp_path / "a.ti3", _PATCHES, DAY)
    rows = [{"is_verification": True, "reference_source": "design",
             "printing": {"colour": "raw"}, "_origin_dir": str(tmp_path),
             "ti3": "a.ti3", "created": str(i)} for i in range(3)]
    annotate_raw_drift(rows)
    assert [r.get("raw_drift") for r in rows] == [None, None,
                                                  {"baseline": True}]
