"""Issue 226 (4.3.118): the independent review of 2026-12-20, items 1-3 and 8,
and the proof the review asked for: across a guided restart every kept strip
and its M1 / M2 is written exactly once.

1. The "does not answer" window closes by itself once the instrument answers
   or the read ends, and neither of its answers is acted on then.
2. The open wait is armed ONLY for an i1Pro 2 dual-scan read; every other
   instrument and read is as in 4.3.117 (the coordinator's ruling: no change
   for other instruments).
3. The guided restart is never dropped: it waits for as long as a window is
   open; only a start of the person's own takes it over.
8. A restart inside a verification run continues the same dated verification.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication, QMessageBox   # noqa: E402

sys.path.insert(0, str(Path(__file__).parent / "helpers"))
from tests.test_4417_226_measure_ui import (_TABS, _make_tab,  # noqa: E402,F401
                                            _no_session_outlives_its_test)
from tests.test_engine_fallback import _drain_timers  # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    yield QApplication.instance() or QApplication([])


# ------------------------------------------------------------ 2. dual only

def _manager(tmp_path, *, dual: bool):
    from tests.test_engine_fallback import _start_engine_run
    m = _start_engine_run(tmp_path)[0]
    m._dual_requested = dual
    m._open_wait_replay = False
    m._external_values = False
    return m


@pytest.mark.parametrize("dual", [False, True])
def test_only_a_dual_scan_read_waits_for_the_open(tmp_path, dual):
    m = _manager(tmp_path, dual=dual)
    m._arm_open_wait()
    assert m.instrument_open_pending() is dual
    m._disarm_open_wait()


def test_a_non_dual_session_never_arms_the_wait(tmp_path):
    """The session_start of an ordinary engine read (any instrument) leaves it
    off, so nothing about it can differ from 4.3.117."""
    from tests.test_engine_fallback import _feed_engine, _start_engine_run
    m, _runner, lines, _fin = _start_engine_run(tmp_path)
    assert not getattr(m, "_dual_requested", False)
    _feed_engine(m, {"event": "session_start", "chart": "x.ti2"}, lines)
    assert not m.instrument_open_pending()
    assert getattr(m, "_open_wait_timer", None) is None   # never even made


def test_the_wait_says_when_it_is_over(tmp_path):
    m = _manager(tmp_path, dual=True)
    seen: list = []
    m.instrument_open_settled.connect(lambda: seen.append(True))
    m._arm_open_wait()
    m._disarm_open_wait()
    m._disarm_open_wait()               # once only
    assert seen == [True]


# ------------------------------------------------------------ 1. it closes

def test_the_no_answer_window_closes_itself_when_the_instrument_answers(monkeypatch):
    tab = _make_tab()
    m = tab._manager
    m._dual_requested = True
    m._open_wait_replay = False
    m._external_values = False
    monkeypatch.setattr(type(m._runner), "is_running", property(lambda self: True))
    m._arm_open_wait()
    acted: list = []
    monkeypatch.setattr(m, "abort", lambda: acted.append("abort"))
    monkeypatch.setattr(m, "keep_waiting_for_instrument", lambda: acted.append("wait"))
    monkeypatch.setattr(tab, "_cue_window", lambda *_a: None)
    shown: list = []

    def _exec(box):
        shown.append(box.objectName())
        assert box.isVisible() or True
        # the instrument answers while the window is up
        box.show()
        m._disarm_open_wait()
        return 0
    monkeypatch.setattr(QMessageBox, "exec", _exec)
    closed: list = []
    real_done = QMessageBox.done
    monkeypatch.setattr(QMessageBox, "done",
                        lambda self, r: (closed.append(r), real_done(self, r)))
    tab._on_instrument_no_answer(60)
    assert shown == ["instrument_no_answer"]
    assert closed, "the window was not closed when the instrument answered"
    assert acted == []                  # neither Stop nor Keep Waiting acted on
    assert getattr(tab, "_no_answer_box", None) is None


# ------------------------------------------------------------ 3. never dropped

def test_the_restart_waits_through_a_long_window_and_then_starts(monkeypatch):
    tab = _make_tab()
    starts: list = []
    monkeypatch.setattr(type(tab), "_on_start", lambda self: starts.append(True))
    monkeypatch.setattr(type(tab), "DUAL_RESTART_POLL_MS", 1)
    modal = {"on": True}
    monkeypatch.setattr(QApplication, "activeModalWidget",
                        staticmethod(lambda: object() if modal["on"] else None))
    tab._dual_restart_pending = "B"
    tab._dual_restart_saved = tab._dual_restart_snapshot()
    tab._dual_restart_after_end()
    _drain_timers(900)                  # far more than the old 200 tries
    assert starts == []
    assert tab._dual_restart_go == "B"  # still waiting, not dropped
    modal["on"] = False
    _drain_timers(100)
    assert starts == [True]


def test_a_start_of_the_persons_own_takes_the_restart_over(monkeypatch):
    tab = _make_tab()
    tab._dual_restart_go = "B"
    monkeypatch.setattr(tab, "_current_mode", lambda: "manual")   # stops early
    try:
        tab._on_start()
    except Exception:                   # noqa: BLE001 - only the first line matters
        pass
    assert tab._dual_restart_go == ""


def test_the_restart_never_drops_itself_in_the_source():
    import inspect
    from ui.tabs.tab_measure import TabMeasure
    src = inspect.getsource(TabMeasure._dual_restart_continue)
    # never dropped silently: the only way out other than the start is the
    # told drop (M-DUAL-RESTART-DROPPED, review S3), never a count running out
    assert "_dual_restart_tries >" not in src and "dropped" not in src
    assert src.count("self._dual_restart_drop(") == 1


# ------------------------------------------------------------ 8. verification

def test_a_restart_in_a_verification_continues_the_same_date(tmp_path, monkeypatch):
    """The partial verification is filed on its date by the ending; the start
    the restart makes then reads into THAT date with Continue Measurement."""
    from tests.test_182_a_a_verification_writes_its_automatic_report import _setup
    from tests.test_import_measurement_module import _PATCHES, _cgats
    qapp = QApplication.instance()
    s, fm, ctl, run, tab = _setup(tmp_path, qapp, tick=False)
    v = run.new_verification()
    v.ensure_dir()
    ctl.set_verification_id(v.id)
    seen: list = []

    def _start(self):
        cb = self._resume_cb if self._current_mode() == "guided" else self._m_resume_cb
        seen.append((ctl.target.verification_id, not cb.isHidden(), cb.isChecked(),
                     v.measurement_ti3.is_file()))
    monkeypatch.setattr(type(tab), "_on_start", _start)
    monkeypatch.setattr(type(tab), "DUAL_RESTART_POLL_MS", 1)
    tab._dual_restart_pending = "B"
    tab._resume_cb.setChecked(False)
    tab._m_resume_cb.setChecked(False)
    monkeypatch.setattr(tab, "_ask_how_printed", lambda ti3: None)
    monkeypatch.setattr(tab, "_show_verification_saved", lambda dst: None)
    tab._ti1_path = run.verify_chart_ti2
    # the press: 4 patches were saved so far (review S3: the save is checked)
    tab._dual_restart_read_patches = 4
    tab._dual_restart_saved = tab._dual_restart_snapshot()
    # what the restart's Save Partial & Quit leaves: half of the patches
    run.verify_chart_ti2.with_suffix(".ti3").write_text(
        _cgats("CTI3", _PATCHES[:4]), encoding="utf-8")
    tab._verify_run = True
    tab._ti3_mtime_before = None
    tab._all_done_shown = False
    tab._measure_failed = False
    try:
        tab._on_measure_done(0)
        _drain_timers(300)
    finally:
        tab.deleteLater()
    assert seen, "the restart did not start"
    vid, visible, checked, filed = seen[0]
    assert vid == v.id and filed
    assert visible and checked, "the restart would start the verification afresh"


# ---------------------------------------------- kept strips are written once

@pytest.mark.skipif(not __import__("replay_tools").HELPER.exists(),
                    reason="chromiq-chartread helper not built")
def test_across_a_restart_every_strip_and_its_m1_m2_is_written_once(tmp_path, monkeypatch):
    """What the guided restart does, on the REAL helper through its replay
    instrument: sitting 1 reads A and B with both passes, then Save Partial &
    Quit at C (the two quits the restart sends); sitting 2 is Continue
    Measurement (-r) with a new dual calibration and reads C and D. Every
    strip is in the main file and in M1 / M2 exactly once, A and B keep the
    values of sitting 1, none is missing."""
    from replay_tools import ReplaySession
    from tests.test_conditions_kept_4349 import (_dual_args, _dual_chart, _locs, _read,
                                                 _rows, _strips)
    from workflow import i1pro3_conditions as ic
    monkeypatch.setenv("CHROMIQ_REPLAY_INSTRUMENT", "i1pro2")
    base, rp = _dual_chart(tmp_path)
    cdir = tmp_path / "conditions"
    cdir.mkdir()
    main = base.with_suffix(".ti3")
    with ReplaySession(base, rp, extra_args=_dual_args(cdir)) as s:
        _read(s)
        _read(s)
        s.wait_event("strip_ready")
        i = s.event_index()
        s.send(cmd="quit")                  # the restart's first q: the strip stops
        s.wait_event("strip_interrupted", after=i)
        s.send(cmd="quit")                  # the second: give up, the file is written
        s.finish()
    assert _strips(_locs(main)) == ["A", "B"]
    first = {c: _rows(ic.condition_file(main, c) or ic.partial_sibling_path(main, c))
             for c in ("M1", "M2")}
    assert all(_strips(list(r)) == ["A", "B"] for r in first.values())
    with ReplaySession(base, rp, extra_args=_dual_args(cdir, resume=True)) as s:
        _read(s)
        _read(s)
        i = s.event_index()
        s.send(cmd="done")
        s.wait_event("done", timeout=8, after=i)
        s.finish()
    locs = _locs(main)
    assert len(locs) == len(set(locs)), "a patch was written twice"
    assert _strips(locs) == ["A", "B", "C", "D"]
    for c in ("M1", "M2"):
        f = ic.condition_file(main, c)
        assert f is not None, f"no complete {c} file after the restart"
        cl = _locs(f)
        assert len(cl) == len(set(cl)), f"a patch is twice in {c}"
        assert sorted(cl) == sorted(locs), f"{c} misses or adds a patch"
        rows = _rows(f)
        assert all(rows[loc] == row for loc, row in first[c].items()), (
            f"{c} of A / B changed across the restart")


# ------------------------------------- the saved strips are continued, not replaced

@pytest.mark.parametrize("saved", [True, False])
def test_the_restart_continues_what_it_saved(monkeypatch, saved):
    """With strips saved, the start again is Continue Measurement even if the
    box was unticked (a new start would measure over them); with nothing
    saved (the first strip) it stays a new start."""
    tab = _make_tab()
    monkeypatch.setattr(type(tab), "DUAL_RESTART_POLL_MS", 1)
    monkeypatch.setattr(type(tab._runner), "is_running", property(lambda self: False))
    monkeypatch.setattr(tab, "_current_mode", lambda: "guided")

    def _avail(self):
        self._resume_cb.setHidden(not saved)
        if not saved:
            self._resume_cb.setChecked(False)
    monkeypatch.setattr(type(tab), "_update_resume_availability", _avail)
    tab._resume_cb.setChecked(False)
    seen: list = []
    monkeypatch.setattr(type(tab), "_on_start",
                        lambda self: seen.append(self._resume_cb.isChecked()))
    tab._dual_restart_pending = "C"
    tab._dual_restart_saved = tab._dual_restart_snapshot()
    tab._dual_restart_after_end()
    _drain_timers(100)
    assert seen == [saved]


# ------------------------------- S3: only after its own save, on what it saved

def _saved_restart(tab, tmp_path, monkeypatch, *, patches=4, run_type="profiling"):
    """A chart on disk, a target, and the press of Restart Instrument with
    *patches* saved; returns (chart, starts)."""
    from types import SimpleNamespace
    chart = tmp_path / "chart.ti2"
    chart.write_text("CTI2\nchart one\n", encoding="utf-8")
    tab._ti1_path = chart
    tab._target_ctl = SimpleNamespace(target=SimpleNamespace(
        run_type=run_type, profile_run="run1", verification_id=""))
    tab._dual_restart_read_patches = patches
    tab._dual_restart_save_failed = False
    tab._dual_restart_pending = "B"
    tab._dual_restart_saved = tab._dual_restart_snapshot()
    starts: list = []
    monkeypatch.setattr(type(tab), "_on_start", lambda self: starts.append(True))
    monkeypatch.setattr(type(tab), "_update_resume_availability", lambda self: None)
    monkeypatch.setattr(type(tab), "DUAL_RESTART_POLL_MS", 1)
    monkeypatch.setattr(type(tab._runner), "is_running", property(lambda self: False))
    return chart, starts


def _dropped(tab) -> bool:
    return "[Restart Instrument: please start again yourself]" in tab._log.toPlainText()


@pytest.mark.parametrize("run_type", ["profiling", "calibration", "verification"])
def test_after_its_own_save_the_restart_starts(tmp_path, monkeypatch, run_type):
    tab = _make_tab()
    chart, starts = _saved_restart(tab, tmp_path, monkeypatch, run_type=run_type)
    chart.with_suffix(".ti3").write_text("CTI3\n", encoding="utf-8")   # the save
    tab._dual_restart_after_end()
    _drain_timers(100)
    assert starts == [True] and not _dropped(tab)


def test_nothing_read_yet_starts_afresh_without_a_file(tmp_path, monkeypatch):
    tab = _make_tab()
    _chart, starts = _saved_restart(tab, tmp_path, monkeypatch, patches=0)
    tab._dual_restart_after_end()
    _drain_timers(100)
    assert starts == [True]


def test_a_failed_save_never_starts(tmp_path, monkeypatch):
    tab = _make_tab()
    chart, starts = _saved_restart(tab, tmp_path, monkeypatch)
    chart.with_suffix(".ti3").write_text("CTI3\n", encoding="utf-8")
    tab._dual_restart_save_failed = True          # the automatic save failed
    tab._dual_restart_after_end()
    _drain_timers(100)
    assert starts == [] and _dropped(tab)
    assert tab._dual_restart_go == ""


def test_a_save_that_wrote_no_file_never_starts(tmp_path, monkeypatch):
    tab = _make_tab()
    _chart, starts = _saved_restart(tab, tmp_path, monkeypatch)
    tab._dual_restart_after_end()                 # no .ti3 beside the chart
    _drain_timers(100)
    assert starts == [] and _dropped(tab)


@pytest.mark.parametrize("change", ["other_chart", "chart_content", "run", "run_type",
                                    "verification"])
def test_a_switched_target_or_chart_never_starts(tmp_path, monkeypatch, change):
    """The ending's window was used to open something else: checked when the
    reader ends AND again just before the start."""
    tab = _make_tab()
    chart, starts = _saved_restart(tab, tmp_path, monkeypatch)
    chart.with_suffix(".ti3").write_text("CTI3\n", encoding="utf-8")
    modal = {"on": True}
    monkeypatch.setattr(QApplication, "activeModalWidget",
                        staticmethod(lambda: object() if modal["on"] else None))
    tab._dual_restart_after_end()
    _drain_timers(30)
    assert tab._dual_restart_go == "B" and starts == []
    t = tab._target_ctl.target
    if change == "other_chart":
        other = tmp_path / "other.ti2"
        other.write_text("CTI2\nchart one\n", encoding="utf-8")
        tab._ti1_path = other
    elif change == "chart_content":
        chart.write_text("CTI2\nchart two\n", encoding="utf-8")
    elif change == "run":
        t.profile_run = "run2"
    elif change == "run_type":
        t.run_type = "verification"
    else:
        t.verification_id = "2026-12-21"
    modal["on"] = False
    _drain_timers(100)
    assert starts == [] and _dropped(tab)
    assert tab._dual_restart_go == ""


def test_the_dropped_text_is_in_the_catalogue():
    from workflow import measurement_messages as M
    assert M.CATALOGUE["M-DUAL-RESTART-DROPPED"] is M.M_DUAL_RESTART_DROPPED
    assert M.M_DUAL_RESTART_DROPPED.approved is False
    assert "Start Measurement" in M.M_DUAL_RESTART_DROPPED.render()[1]


# ----------------------------------------- N2: a failed UV read is per attempt

def test_a_failed_uv_read_belongs_to_one_attempt(tmp_path):
    from tests.test_engine_fallback import _feed_engine, _start_engine_run
    m, _runner, lines, _fin = _start_engine_run(tmp_path)
    _feed_engine(m, {"event": "scan_started"}, lines)
    _feed_engine(m, {"event": "dual_uv_read_failed", "strip": "B"}, lines)
    assert m.dual_uv_read_failed_strip == "B"
    _feed_engine(m, {"event": "scan_started"}, lines)      # B read again
    assert m.dual_uv_read_failed_strip == ""
