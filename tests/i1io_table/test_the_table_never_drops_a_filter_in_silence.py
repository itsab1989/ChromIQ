"""The i1iO 2 table and "Spectral filter type (-F)" (docs/design/i1pro2_dual_scan.md 31.8).

The row is open on a table chart because M0, M1 and M2 are chosen there; it is never sent as -F.
Once the dual scan had one setting with "Only when M1 or M2 is chosen" as its default, the
polariser or the D65 filter in that row read plain M0 without a word (third review, F1). Now:

* START refuses both, with the window the hand measurement has, before anything is opened or
  written: a new measurement, a saved target's row, Continue Measurement, the next read of an
  averaging set, patch by patch, and a calibration chart;
* the note before START says it too;
* the setting changed to "Off" (Preferences closed) greys the row of the chart already loaded, and
  no -F reaches the table's job, whether the row was refreshed or not (F1b). Changed back, the row
  is open again.
"""
from __future__ import annotations

import pytest

from tests.i1io_table.test_fix10_open_points import _opt
from tests.i1io_table.test_window_in_the_measure_tab import (  # noqa: F401 - fixtures
    beta, start, tab, table_run)
from workflow import measurement_messages as M
from workflow.dual_scan import session as D

CAPS = frozenset({"i1pro2_dual_conditions", "i1pro2_dual_scan", "i1io_table_dual"})
NOT_DUAL = [("p", "polar"), ("6", "D65")]


@pytest.fixture
def table_tab(tab, beta, monkeypatch):
    monkeypatch.setattr(tab, "_current_mode", lambda: "manual")
    monkeypatch.setattr(tab, "_dual_caps", lambda: CAPS)
    tab.said = []
    monkeypatch.setattr(tab, "_say_on_screen", lambda t, b: tab.said.append((t, b)))
    return tab


def _choose(tab, code):
    """The person's row: ticked, with this filter."""
    opt = _opt(tab, "filter")
    opt.checkbox.setChecked(True)
    i = next(k for k in range(opt.widget.count()) if str(opt.widget.itemData(k)) == code)
    opt.widget.setCurrentIndex(i)
    assert tab._measure_filter_code() == code
    return opt


def _start(tab, run, monkeypatch, code=None, before=None):
    """START as the person presses it, the row chosen after the chart was loaded."""
    real = tab.set_ti1_path

    def load(path):
        real(path)
        if code:
            _choose(tab, code)
        if before:
            before()
    monkeypatch.setattr(tab, "set_ti1_path", load)
    start(tab, run, monkeypatch)


def _refused(tab, code, word):
    assert getattr(tab, "_table_window", None) is None, "the table must not be opened"
    assert len(tab.said) == 1, tab.said
    title, body = tab.said[0]
    assert title == M.M_DUAL_FILTER_NOT_DUAL.render(setting="", start="")[0]
    assert word in body and "Nothing has been measured or changed" in body
    assert title in tab._log.toPlainText()


@pytest.mark.parametrize("setting", [D.CHOICE_M1_M2, D.CHOICE_ALWAYS])
@pytest.mark.parametrize("code,word", NOT_DUAL)
def test_start_refuses_a_filter_the_i1pro2_does_not_have(table_tab, tmp_path, monkeypatch,
                                                         setting, code, word):
    tab = table_tab
    tab._settings.set(D.SETTING, setting)
    written = []
    monkeypatch.setattr(tab, "save_target_settings", lambda *a, **k: written.append(1))
    run, _sheet = table_run(tmp_path)
    files = sorted(p.name for p in run.dir.rglob("*"))
    _start(tab, run, monkeypatch, code)
    _refused(tab, code, word)
    assert written == [] and sorted(p.name for p in run.dir.rglob("*")) == files


@pytest.mark.parametrize("pbp", [False, True])
def test_in_rows_and_patch_by_patch(table_tab, tmp_path, monkeypatch, pbp):
    tab = table_tab
    run, _sheet = table_run(tmp_path)
    _start(tab, run, monkeypatch, "p", before=lambda: tab._m_pbp_cb.setChecked(pbp))
    _refused(tab, "p", "polar")


def test_a_saved_targets_row_is_refused_as_well(table_tab, tmp_path, monkeypatch):
    """A target or a preset puts its row back through `measure_settings.apply`."""
    from workflow.measure_settings import apply, snapshot
    tab = table_tab
    run, _sheet = table_run(tmp_path)
    tab.set_ti1_path(run.artefact(".ti1"))
    _choose(tab, "p")
    stored = snapshot(tab)
    _opt(tab, "filter").checkbox.setChecked(False)
    assert tab._measure_filter_code() is None
    _start(tab, run, monkeypatch, before=lambda: apply(tab, stored))
    _refused(tab, "p", "polar")


@pytest.mark.parametrize("averaging", [False, True])
def test_continue_and_the_next_read_of_an_averaging_set(table_tab, tmp_path, monkeypatch,
                                                        averaging):
    tab = table_tab
    run, _sheet = table_run(tmp_path)
    if averaging:
        tab._averaging_active = True
    else:
        main = run.measurement_ti3
        main.write_text("CTI3\n", encoding="ascii")
        monkeypatch.setattr(tab, "_measurement_to_continue", lambda: main)
    _start(tab, run, monkeypatch, "6")
    _refused(tab, "6", "D65")


def test_the_calibration_chart_on_the_table(table_tab, tmp_path):
    """It is read with the lamp only, so M1 or M2 in the row changes nothing there; a filter the
    instrument does not have is refused all the same."""
    tab = table_tab
    cal = tmp_path / "Target" / "cal"
    cal.mkdir(parents=True)
    tab._ti1_path = cal / "Target-cal.ti1"
    for code, want in (("p", False), ("6", False), ("5", None), ("n", None)):
        tab.said.clear()
        _choose(tab, code)
        assert tab._table_dual_setup() is want, code
        assert len(tab.said) == (want is False), code


@pytest.mark.parametrize("code", ["n", "5", "u", None])
def test_every_choice_the_i1pro2_has_still_starts_and_never_as_f(table_tab, tmp_path,
                                                                 monkeypatch, code):
    tab = table_tab
    run, _sheet = table_run(tmp_path)
    _start(tab, run, monkeypatch, code)
    assert tab.said == [] and tab._table_window is not None
    assert not [a for a in tab._table_window._chart_args if str(a).startswith("-F")]
    assert (tab._table_window._dual is not None) is (code in ("5", "u"))


@pytest.mark.parametrize("code,word", NOT_DUAL)
def test_the_note_before_start_says_it_too(table_tab, tmp_path, code, word):
    tab = table_tab
    tab._settings.set("chartread_engine", "chromiq")
    run, _sheet = table_run(tmp_path)
    tab.set_ti1_path(run.artefact(".ti1"))
    _choose(tab, code)
    kind, title, body = tab._dual_note_now()
    assert kind == "cannot:filter" and word in title + body


# ---- the setting changed while the chart is loaded -----------------------------------------

def test_the_row_follows_the_setting_when_preferences_close(table_tab, tmp_path):
    tab = table_tab
    row = _opt(tab, "filter")
    run, _sheet = table_run(tmp_path)
    tab.set_ti1_path(run.artefact(".ti1"))
    tip = row.checkbox.toolTip()
    _choose(tab, "p")
    others = [tab._m_instr_spin, _opt(tab, "tolerance").checkbox]
    tab._settings.set(D.SETTING, D.CHOICE_OFF)
    tab.refresh_engine_visibility()                       # what the main window calls after OK
    assert not row.checkbox.isEnabled() and not row.widget.isEnabled() and row.suppressed
    assert "i1Pro 2" in row.checkbox.toolTip() and tab._measure_filter_code() is None
    assert row.checkbox.isChecked(), "greyed, never unticked"
    tab._settings.set(D.SETTING, D.CHOICE_M1_M2)
    tab.refresh_engine_visibility()
    assert row.checkbox.isEnabled() and row.widget.isEnabled() and not row.suppressed
    assert row.checkbox.toolTip() == tip and tab._measure_filter_code() == "p"
    assert not any(w.isEnabled() for w in others), "the other rows stay greyed"


@pytest.mark.parametrize("refreshed", [True, False])
@pytest.mark.parametrize("code", ["5", "p"])
def test_with_off_no_f_reaches_the_tables_job(table_tab, tmp_path, monkeypatch, code, refreshed):
    tab = table_tab
    run, _sheet = table_run(tmp_path)

    def off():
        tab._settings.set(D.SETTING, D.CHOICE_OFF)
        if refreshed:
            tab.refresh_engine_visibility()
    _start(tab, run, monkeypatch, code, before=off)
    assert tab._table_window is not None and tab._table_window._dual is None
    assert not [a for a in tab._table_window._chart_args if str(a).startswith("-F")]


def test_another_chart_after_the_change_has_its_row_back(table_tab, tmp_path):
    """The refresh keeps what the row was before the table chart."""
    tab = table_tab
    row = _opt(tab, "filter").checkbox
    was = (row.isEnabled(), row.toolTip())
    run, _sheet = table_run(tmp_path)
    tab.set_ti1_path(run.artefact(".ti1"))
    for value in (D.CHOICE_OFF, D.CHOICE_M1_M2, D.CHOICE_OFF):
        tab._settings.set(D.SETTING, value)
        tab.refresh_engine_visibility()
    other, _s = table_run(tmp_path / "other", side=False)
    tab.set_ti1_path(other.artefact(".ti1"))
    assert (row.isEnabled(), row.toolTip()) == was
    assert tab._table_options_snapshot is None
