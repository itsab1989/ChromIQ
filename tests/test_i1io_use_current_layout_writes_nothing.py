""""USE THE CURRENT LAYOUT" WRITES NOTHING UNTIL GENERATE CHART (review M1, the
coordinator's ruling, 2026-12-03).

The reviewer pressed the button on an old i1iO save in a real run with Auto-update preview
on, the app's normal state, and the auto-update rebuilt the run's chart at once: its .ti1,
.ti2, .tif, .i1io.json, .channels.json and exports were replaced by a chart of today's
rules, so "open the chart again and it is as it was" was false.

Now the press only changes the panel: the auto-update preview neither schedules nor runs a
build until an explicit Generate Chart (said once in the log), every file of the run is
byte for byte and date for date what it was, and loading the run's chart again gives the
old save back. Generate Chart, or loading any recipe, ends the wait.
"""
from __future__ import annotations

from dataclasses import replace

import pytest

from tests._cal_target_fixture import (fingerprint, make_window, show_run,
                                       write_run_chart)


@pytest.fixture(autouse=True)
def i1io_on():
    from workflow.i1io import support
    before = support._latched
    support.set_enabled_for_this_process(True)
    try:
        yield
    finally:
        support._latched = before


@pytest.fixture
def win(qapp, tmp_path, monkeypatch):
    w = make_window(qapp, tmp_path)
    run1 = w._file_mgr.project().current_run()
    files = write_run_chart(run1, given=True)
    show_run(w, qapp, run1.id)
    tc = w._tab_chart
    built = []
    monkeypatch.setattr(
        tc._creator, "load_ti1_and_generate_preview",
        lambda ti1, params, *a, **k: built.append(ti1))
    yield w, run1, files, built
    w.close()


def _old_save_in_the_panel(tc, qapp):
    p = tc._manual_layout_panel
    i = p.instr.findData("IO2")
    p.instr.setCurrentIndex(i)
    p.instr.activated.emit(i)
    qapp.processEvents()
    p.set_recipe(replace(p.get_recipe(), i1io_rules=0))
    qapp.processEvents()
    assert p.get_recipe().i1io_rules == 0
    return p


def test_the_button_with_auto_update_on_writes_nothing(win, qapp):
    w, run1, files, built = win
    tc = w._tab_chart
    tc._settings.set("auto_update_preview", True)
    p = _old_save_in_the_panel(tc, qapp)
    tc._current_ti1_path = files["ti1"]
    tc._last_auto_sig = None
    before = fingerprint(run1.dir)
    p._i1io_old_button.click()
    qapp.processEvents()
    assert p.get_recipe().i1io_rules == 1          # the panel converted
    tc._maybe_schedule_auto_preview()
    assert not tc._auto_preview_timer.isActive()   # nothing scheduled
    tc._auto_regenerate_preview()                   # nor run when asked directly
    qapp.processEvents()
    assert built == []
    assert fingerprint(run1.dir) == before          # every file, bytes and dates
    assert "press Generate Chart" in tc._log.toPlainText()
    # a further change made while it waits writes nothing either
    p.text_edge_top.setValue(p.text_edge_top.value() + 1.0)
    qapp.processEvents()
    tc._auto_regenerate_preview()
    assert built == [] and fingerprint(run1.dir) == before


def test_loading_the_run_again_gives_the_old_save(win, qapp):
    w, run1, files, built = win
    tc = w._tab_chart
    tc._settings.set("auto_update_preview", True)
    p = _old_save_in_the_panel(tc, qapp)
    old = replace(p.get_recipe(), i1io_rules=0)
    p._i1io_old_button.click()
    qapp.processEvents()
    p.set_recipe(old)                               # what opening the chart again does
    qapp.processEvents()
    assert p.get_recipe().i1io_rules == 0
    assert not getattr(p, "_i1io_conversion_pending", False)
    assert not p._i1io_old_row.isHidden()


def test_generate_ends_the_wait(win, qapp, monkeypatch):
    w, run1, files, built = win
    tc = w._tab_chart
    tc._settings.set("auto_update_preview", True)
    p = _old_save_in_the_panel(tc, qapp)
    p._i1io_old_button.click()
    qapp.processEvents()
    assert p._i1io_conversion_pending
    monkeypatch.setattr(tc._creator, "generate", lambda *a, **k: None)
    monkeypatch.setattr(type(tc), "_confirm_displacing_results",
                        lambda *a, **k: "")
    try:
        tc._on_generate()
    except Exception:      # noqa: BLE001 - only the flag is asked about here
        pass
    assert not p._i1io_conversion_pending
