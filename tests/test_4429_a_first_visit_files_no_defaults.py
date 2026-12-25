"""SELECTING A RUN FOR THE FIRST TIME FILES NOTHING, AND COMING BACK TO CREATE
CHART SHOWS THE CHART'S SETTINGS (4.3.129).

A run whose settings were never stored opens on the defaults, and then its
chart is painted over them. The main window's loader ran first and pointed the
tab at the new run, so the "write the outgoing target" of the tab's own handler
filed those defaults into it: "Number of pages: 1" for a chart of 4 pages. Going
to Print Chart and back loaded them, with the red line "What is on screen is not
in this run's chart yet" although nobody had touched anything.

per_target_settings.md: §4 S9 (a run records its own the first time it is
USED), §4c D-4 (a default is not an answer), §2.2 (the chart wins).
"""
from __future__ import annotations

import json

import pytest

from tests.test_opening_a_project_never_writes_the_target_it_leaves import (  # noqa: F401
    _open, _pump, world)

NAME = "Demo-Full-RGB"


def _go(qapp, win, tab) -> None:
    win._tabs.setCurrentWidget(tab)
    _pump(qapp, 200)


def _select(qapp, win, run: str, kind: str) -> None:
    from core.measurement_target import (RUN_TYPE_CALIBRATION,
                                             RUN_TYPE_PROFILING,
                                             RUN_TYPE_VERIFICATION)
    if kind == "calibration":
        win._settings.set("calibration_mode", True)
        win._apply_calibration_mode()
    win._target_ctl.set_run_type({"profiling": RUN_TYPE_PROFILING,
                                  "verification": RUN_TYPE_VERIFICATION,
                                  "calibration": RUN_TYPE_CALIBRATION}[kind])
    if kind != "calibration":
        win._target_ctl.set_profile_run(run)
    _pump(qapp, 400)


def _answered(qapp, tab) -> None:
    """targen has said whether it makes this chart's patches; the red line
    and Generate wait for that."""
    for _ in range(300):
        if not tab._chart_build_in_flight():
            break
        _pump(qapp, 100)


def _meta(project, run: str, kind: str):
    where = {"profiling": f"runs/{run}", "calibration": "cal",
             "verification": f"runs/{run}/verifications"}[kind]
    path = project / where / "meta.json"
    return json.loads(path.read_text(encoding="utf-8")) \
        if path.is_file() else {}


def _screen(win):
    tab = win._tab_chart
    return (tab._pages_spin.value(), tab._manual_pages_spin.value(),
            tab._chart_settings_fingerprint())


def _pages(win) -> int:
    return len(win._tab_print._tiff_pages)


@pytest.mark.parametrize("seen_from, run, kind", [
    ("chart", "run1", "profiling"), ("chart", "run2", "verification"),
    ("chart", "run1", "calibration"),
    ("chart", "run3", "profiling"),       # the one the open itself ends on
    ("print", "run1", "profiling"), ("print", "run2", "verification"),
    ("print", "run1", "calibration")])
def test_a_run_never_used_before(qapp, world, run, kind, seen_from):  # noqa: F811
    win, copy = world
    project = copy(NAME)
    _open(qapp, win, project)
    if run != "run3":
        _select(qapp, win, "run2" if run != "run2" else "run1", "profiling")
    if seen_from == "print":               # selected there, Create Chart later
        _go(qapp, win, win._tab_print)
    assert not _meta(project, run, kind).get("create_chart_settings")
    _select(qapp, win, run, kind)
    n = _pages(win)
    assert n >= 1
    assert not _meta(project, run, kind).get("create_chart_settings")
    _go(qapp, win, win._tab_chart)
    before = _screen(win)
    assert before[:2] == (n, n) and win._tab_chart._unapplied_lbl.isHidden()
    for _ in range(2):
        _go(qapp, win, win._tab_print)
        _go(qapp, win, win._tab_chart)
        assert _screen(win) == before
        assert win._tab_chart._unapplied_lbl.isHidden()
    # used now, so it has its own: the chart's
    assert _meta(project, run, kind)["create_chart_ui"]["guided"]["pages"] == n


def test_the_same_run_announced_again_keeps_the_charts_settings(
        qapp, world):  # noqa: F811
    """Switching Calibration options on, for one, announces the target again."""
    win, copy = world
    _open(qapp, win, copy(NAME))
    before = _screen(win)
    assert before[:2] == (_pages(win),) * 2 and _pages(win) > 1
    win._settings.set("calibration_mode", True)
    win._apply_calibration_mode()
    win._target_ctl.changed.emit()
    _pump(qapp, 400)
    assert _screen(win)[:2] == before[:2]
    _go(qapp, win, win._tab_print)
    _go(qapp, win, win._tab_chart)
    assert _screen(win)[:2] == before[:2]
    assert win._tab_chart._unapplied_lbl.isHidden()


def test_a_value_somebody_changed_is_kept_and_reported(qapp, world):  # noqa: F811
    win, copy = world
    project = copy(NAME)
    _open(qapp, win, project)
    _select(qapp, win, "run1", "profiling")
    tab = win._tab_chart
    _answered(qapp, tab)
    tab._pages_spin.setValue(7)
    tab._manual_pages_spin.setValue(7)
    count = next(w for w in tab._manual_widgets["targen"] if w.flag == "-f")
    count.set_value(777)
    _answered(qapp, tab)
    tab._refresh_unapplied_warning()
    assert not tab._unapplied_lbl.isHidden()
    for _ in range(2):
        _go(qapp, win, win._tab_print)
        _go(qapp, win, tab)
        assert (tab._pages_spin.value(), int(count.get_raw_value())) \
            == (7, 777)
        _answered(qapp, tab)
        tab._refresh_unapplied_warning()
        assert not tab._unapplied_lbl.isHidden()
    stored = _meta(project, "run1", "profiling")
    assert stored["create_chart_ui"]["guided"]["pages"] == 7
    assert stored["create_chart_settings"]["targen-f"]["value"] == 777


def test_a_change_made_before_the_run_was_left_reaches_only_that_run(
        qapp, world):  # noqa: F811
    win, copy = world
    project = copy(NAME)
    _open(qapp, win, project)
    _select(qapp, win, "run1", "profiling")
    count = next(w for w in win._tab_chart._manual_widgets["targen"]
                 if w.flag == "-f")
    count.set_value(777)
    _pump(qapp, 100)
    win._target_ctl.about_to_change_target.emit()     # the pulldown opens
    _select(qapp, win, "run2", "profiling")
    assert _meta(project, "run1", "profiling")[
        "create_chart_settings"]["targen-f"]["value"] == 777
    assert not _meta(project, "run2", "profiling").get(
        "create_chart_settings")
