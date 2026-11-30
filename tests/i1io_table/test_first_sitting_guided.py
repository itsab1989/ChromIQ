# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""2026-12-01 (the coordinator's ruling on the safety review of the guidance-off default): THE
FIRST SITTING ON A TABLE IS ALWAYS GUIDED, whatever "Guided, step by step measurement" says.
The evidence for "off" comes from one owner whose table already had a reach record; a new table
has none.

A table is known when its salted key is on ``i1io_table_sittings_completed_on`` (a sitting
completed in any way: TableJob.sitting_completed) or on ``i1io_table_rows_completed_on`` (a
completed sitting in rows, since 4.3.52). Decided twice: at START from the table connected last
(a guided job, the first page with its notice), and at the opening from the table ACTUALLY
connected, by its key, before anything moves (TableJob._first_sitting_check). Nothing is sent
for it. On the simulated table and helper; no hardware."""
from __future__ import annotations

import pytest

from core.i18n import tr
from tests.i1io_table import job_harness as H
from tests.i1io_table.test_4352_guidance_off import UNGUIDED_ANSWERS, _to_done
from tests.i1io_table.test_job_reading import small_sheet
from tests.i1io_table.test_window import open_window, settings  # noqa: F401 (the fixture)
from tests.i1io_table.window_sim import WindowSim
from ui import i1io_table_window as W
from workflow.i1io.table import job as J

_KEY: "list[str]" = []


def sim_table_key() -> str:
    """The salted key of the simulated table (WindowSim's default reach store), read the way
    the job reads it: by opening a job on it (nothing moves)."""
    if not _KEY:
        s = WindowSim()
        job = s.factory(small_sheet(), 0, None, "20261117-150000", False)
        r = H.Person(job, s.sim).drive(job.open())
        assert r.ok, (r.reason, r.detail)
        _KEY.append(job.reach.key)
        job.close()
    assert _KEY[0]
    return _KEY[0]


def known_sim_table(settings, rows_list: bool = False) -> str:
    """The simulated table as a table driven to the end before (and connected last)."""
    key = sim_table_key()
    settings.set(W.LAST_TABLE_KEY, key)
    settings.set(W.ROWS_DONE_KEY if rows_list else W.COMPLETED_KEY, key)
    settings.set(W.COMPLETED_KEY if rows_list else W.ROWS_DONE_KEY, "")
    return key


def _clear(settings):
    for k in (W.LAST_TABLE_KEY, W.COMPLETED_KEY, W.ROWS_DONE_KEY):
        settings.set(k, "")


@pytest.fixture(autouse=True)
def _no_breach():
    J.HANDS_OFF_BREACHES.clear()
    yield
    J.HANDS_OFF_BREACHES.clear()


def test_an_unknown_table_with_the_guidance_off_gets_a_guided_sitting(
        qtbot, monkeypatch, tmp_path, settings):
    _clear(settings)
    win, sim, run, p, saved, finished = open_window(qtbot, monkeypatch, tmp_path, settings,
                                                    guided=False, known_table="record")
    assert W.guided(settings) is False                  # the setting is not changed
    assert win.presentation == W.PRESENTATION_PANEL
    assert p.page() == "prepare"                        # the first page, as a guided START
    assert tr(win.first_sitting_text()) in win._text.text()
    assert not win._tick_widgets[0].isChecked()         # the tick shows the SETTING
    job = sim.jobs[0]
    assert job.guided is True
    # unticking (or ticking and unticking) the tick there does not make this sitting unguided
    win._tick_widgets[0].setChecked(True)
    win._tick_widgets[0].setChecked(False)
    assert job.guided is True and W.guided(settings) is False
    p.script.update({"front_choice": "Go forward carefully, my hands are away",
                     "end_of_session": "Save and stop"})
    p.drive_until("done")
    assert "report_after_step" in win.pages_shown and "go" in win.pages_shown
    assert job.ended == "saved" and job.sitting_completed()
    assert J.HANDS_OFF_BREACHES == [] and sim.sim.violations == []
    p.press("Close")
    # the table is known now: its key on the list, and connected last
    key = sim_table_key()
    assert key in settings.get(W.COMPLETED_KEY, "").split(",")
    assert settings.get(W.LAST_TABLE_KEY) == key and W.table_known(settings)


@pytest.mark.parametrize("rows_list", [False, True], ids=["completed-list", "rows-list"])
def test_a_known_table_with_the_guidance_off_gets_an_unguided_sitting(
        qtbot, monkeypatch, tmp_path, settings, rows_list):
    known_sim_table(settings, rows_list)
    win, sim, run, p, saved, finished = open_window(qtbot, monkeypatch, tmp_path, settings,
                                                    guided=False, known_table="record")
    p.script.update(UNGUIDED_ANSWERS)
    shown = _to_done(p)
    job = sim.jobs[0]
    assert job.guided is False and not job.first_sitting_guided
    assert shown == ["aimed"] * 3 and "prepare" not in win.pages_shown
    assert win.presentation == W.PRESENTATION_POPUPS
    assert job.ended == "saved" and J.HANDS_OFF_BREACHES == [] and sim.sim.violations == []


def test_a_known_table_with_the_guidance_on_gets_a_guided_sitting(qtbot, monkeypatch, tmp_path,
                                                                  settings):
    known_sim_table(settings)
    win, sim, run, p, saved, finished = open_window(qtbot, monkeypatch, tmp_path, settings,
                                                    guided=True, known_table="record")
    assert p.page() == "prepare"
    assert tr(win.first_sitting_text()) not in win._text.text()
    assert sim.jobs[0].guided is True and not sim.jobs[0].first_sitting_guided


def test_another_table_than_the_one_connected_last_is_guided_from_the_opening(
        qtbot, monkeypatch, tmp_path, settings):
    """The table connected last is known, so the START is unguided; but the table connected now
    has another key: at the opening, before anything moves, the job turns guided and says why."""
    _clear(settings)
    settings.set(W.LAST_TABLE_KEY, "00112233aabbccdd")
    settings.set(W.COMPLETED_KEY, "00112233aabbccdd")
    sim = WindowSim()
    events: list = []
    win, sim, run, p, saved, finished = open_window(qtbot, monkeypatch, tmp_path, settings,
                                                    guided=False, known_table="record", sim=sim)
    win.notice.connect(events.append)
    job = sim.jobs[0]
    assert "prepare" not in win.pages_shown              # the START was unguided ...
    p.script.update({"front_choice": "Go forward carefully, my hands are away",
                     "end_of_session": "Save and stop", "done": "Close"})
    p.drive_until("done")
    assert job.first_sitting_guided is True and job.guided is True   # ... the opening is not
    # nothing moved before the job turned guided: every movement had its hands-off question
    assert "go" in win.pages_shown and "report_after_step" in win.pages_shown
    assert any(tr(win.first_sitting_text()) == e for e in events), events
    assert J.HANDS_OFF_BREACHES == [] and sim.sim.violations == []


def test_the_check_at_the_opening_moves_nothing_and_a_table_without_a_key_is_guided():
    s = WindowSim()
    job = s.factory(small_sheet(), 0, None, "20261117-150000", False)
    job.known_table = lambda key: False
    r = H.Person(job, s.sim).drive(job.open())
    assert r.ok and job.guided is True and job.first_sitting_guided is True
    assert not [ln for ln in s.sim.received if ln[1:3] in ("m0", "m1", "m2", "i0", "i1")]
    job.close()
    # no key: not known, so guided (the window's answer is never asked with an empty key)
    s2 = WindowSim()
    job2 = s2.factory(small_sheet(), 0, None, "20261117-150000", False)
    asked = []
    job2.known_table = lambda key: asked.append(key) or True
    job2.reach = None
    job2._first_sitting_check()
    assert job2.guided is True and asked == []
    # a job built without the window (known_table None) keeps its own guided value
    s3 = WindowSim()
    job3 = s3.factory(small_sheet(), 0, None, "20261117-150000", False)
    assert H.Person(job3, s3.sim).drive(job3.open()).ok
    assert job3.guided is False and not job3.first_sitting_guided
    job3.close()
    # an opening with the record saying known: nothing changes
    s4 = WindowSim()
    job4 = s4.factory(small_sheet(), 0, None, "20261117-150000", False)
    job4.known_table = lambda key: key == sim_table_key()
    assert H.Person(job4, s4.sim).drive(job4.open()).ok
    assert job4.guided is False and not job4.first_sitting_guided
    job4.close()


def test_an_unguided_sitting_that_was_stopped_does_not_make_a_table_known(tmp_path):
    s = WindowSim()
    job = s.factory(small_sheet(), 0, None, "20261117-150000", False)
    job.ended, job.stop_pressed = "saved", True
    assert job.sitting_completed() is False
    job.stop_pressed = False
    job.row_status = {0: {0: "read"}}                  # one row of two: not a whole page
    assert job.sitting_completed() is False
