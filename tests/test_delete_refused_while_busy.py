"""Delete is refused while anything works on the project (2026-11-30).

Deleting a run moves its folder to the Trash and RENAMES every run after it.
Under a running process that is how a project gets damaged: a profile build
writes its ``.icc`` into ``runs/run4`` after run 4 became run 3, a chart
build lays out pages into a folder that now has another number, a
measurement saves into the wrong run.

Before this, `core.run_delete.plan_for` knew only "measuring". The bar's
button was greyed during a chart or profile build (`set_build_running`), but
its tooltip still said "Delete profile run 3 and everything in it", and a
press that did arrive was answered by nothing at all. Now:

* every kind of work has a reason of its own: a measurement (by hand, the
  i1iO table, the FD-9) keeps ``BLOCK_MEASURING``; a chart or profile build
  (colprof or the profile engine) is ``BLOCK_BUILDING``; any other ChromIQ
  tool still running is ``BLOCK_BUSY``;
* the button's state comes from the FLAGS MainWindow keeps; the live process
  checks are asked only when Delete is pressed, so a process that is just
  ending can never leave the button greyed;
* a press while busy, and a press whose question was answered after work
  started, is refused with a window that says why, and nothing moves.
"""
from __future__ import annotations

import os
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication, QMessageBox  # noqa: E402

import core.run_delete as rd  # noqa: E402
from tests.test_knut_beta102_icon_buttons import _bar, _project  # noqa: E402
from tests.test_run_delete import _project as _plain_project  # noqa: E402
from tests.test_run_delete import _Target  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


# ---------------------------------------------------------------------------
# The rule (Qt-free)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("code", rd.BUSY_BLOCKS)
def test_busy_wins_over_every_selection(tmp_path, code):
    p = _plain_project(tmp_path, runs=3)
    assert rd.plan_for(p, _Target("run2"), busy=code) == code
    assert rd.plan_for(p, _Target("run1", "verification"), busy=code) == code
    assert rd.plan_for(p, _Target(""), busy=code) == code
    assert isinstance(rd.plan_for(p, _Target("run2")), rd.DeletePlan)


@pytest.mark.parametrize("code", [rd.BLOCK_BUILDING, rd.BLOCK_BUSY,
                                  rd.BLOCK_UNFINISHED])
def test_each_new_reason_says_why_and_when(code):
    text = rd.block_tooltip(code)
    assert text != rd.block_tooltip("no such code"), "fell back to a stranger"
    assert len(text) > 80
    assert "—" not in text, "no em dash in new text (CLAUDE.md)"
    assert "(s)" not in text
    assert "—" not in rd.refusal_title()


def test_the_measuring_flag_still_comes_first(tmp_path):
    p = _plain_project(tmp_path, runs=2)
    assert rd.plan_for(p, _Target("run1"), measuring=True,
                       busy=rd.BLOCK_BUILDING) == rd.BLOCK_MEASURING


# ---------------------------------------------------------------------------
# MainWindow: which work counts, and when the live checks are asked
# ---------------------------------------------------------------------------

def _window(monkeypatch, **kw):
    from ui.main_window import MainWindow
    from workflow.engine_builder import EngineProfileBuilder
    # ANY engine build counts, not only the Build Profile tab's builder
    # (review item 8): the class-wide question the quit guard asks.
    monkeypatch.setattr(EngineProfileBuilder, "any_running",
                        classmethod(lambda cls: kw.get("engine", False)))
    me = SimpleNamespace(
        _measuring=False, _profile_building=False, _chart_building=False,
        _chart_locked=False,
        _tab_measure=SimpleNamespace(
            a_measurement_is_running=lambda: kw.get("session", False)),
        _tab_profile=SimpleNamespace(_engine_builder=SimpleNamespace(
            is_running=False)),
        _runner=SimpleNamespace(is_running=kw.get("runner", False)))
    for k in ("_measuring", "_profile_building", "_chart_building",
              "_chart_locked"):
        if k in kw:
            setattr(me, k, kw[k])
    return lambda pressed=False: MainWindow._busy_reason_for_delete(
        me, pressed)


@pytest.mark.parametrize("what, kw, code", [
    ("a measurement by hand, the table or the FD-9 (measurement_active)",
     {"_measuring": True}, rd.BLOCK_MEASURING),
    ("a profile build, colprof or the engine (profile_active)",
     {"_profile_building": True}, rd.BLOCK_BUILDING),
    ("a chart build announced (target_started)",
     {"_chart_building": True}, rd.BLOCK_BUILDING),
    ("a chart build's tool running", {"_chart_locked": True},
     rd.BLOCK_BUILDING),
])
def test_the_flags_grey_the_button(monkeypatch, what, kw, code):
    probe = _window(monkeypatch, **kw)
    assert probe(False) == code, what
    assert probe(True) == code, what


@pytest.mark.parametrize("what, kw, code", [
    ("an i1iO table or FD-9 session the flag missed", {"session": True},
     rd.BLOCK_MEASURING),
    ("any profile engine build, in any window", {"engine": True},
     rd.BLOCK_BUILDING),
    ("any other Argyll tool", {"runner": True}, rd.BLOCK_BUSY),
])
def test_the_live_checks_count_only_when_pressed(monkeypatch, what, kw, code):
    """A live check while the state is worked out could see a process that is
    just ending and leave the button greyed until the next change."""
    probe = _window(monkeypatch, **kw)
    assert probe(False) == "", what
    assert probe(True) == code, what


def test_idle_is_idle(monkeypatch):
    assert _window(monkeypatch)(True) == ""


def test_the_window_is_the_catalogues_m_run_delete_busy():
    """Review item 9: the refusal window is §M M-RUN-DELETE-BUSY (proposed,
    shown), its reason the greyed button's own tooltip."""
    from workflow import measurement_messages as M
    msg = M.CATALOGUE["M-RUN-DELETE-BUSY"]
    assert msg.approved is False
    for code in rd.REFUSED_IN_A_WINDOW:
        title, body = rd.busy_message(code)
        assert (title, body) == msg.render(reason=rd.block_tooltip(code))
        assert body.startswith(rd.block_tooltip(code))
        assert body.endswith("Nothing was deleted or renumbered.")


def test_main_window_installs_the_probe():
    import inspect

    from ui.main_window import MainWindow
    src = inspect.getsource(MainWindow)
    assert "self._target_ctl.busy_probe = self._busy_reason_for_delete" in src


# ---------------------------------------------------------------------------
# The real bar
# ---------------------------------------------------------------------------

def _select(ctl, bar, run_id):
    ctl.target.profile_run = run_id
    ctl.target.run_type = "profiling"
    ctl.target.verification_id = ""
    bar.refresh()


def test_a_build_greys_delete_with_its_own_reason(qapp, tmp_path):
    fm, proj, _run = _project(tmp_path, runs=3)
    ctl, bar = _bar(fm)
    state = {"busy": ""}
    ctl.busy_probe = lambda pressed=False: state["busy"]
    _select(ctl, bar, "run2")
    assert ctl.delete_state()[0] is True
    state["busy"] = rd.BLOCK_BUILDING
    bar.set_build_running(True)
    enabled, tip = ctl.delete_state()
    assert enabled is False
    assert tip == rd.block_tooltip(rd.BLOCK_BUILDING)
    assert not bar._delete_btn.isEnabled()
    assert "building" in bar._delete_btn.toolTip()
    state["busy"] = ""
    bar.set_build_running(False)
    assert bar._delete_btn.isEnabled()
    bar.deleteLater()


def test_a_probe_that_fails_counts_as_busy(qapp, tmp_path):
    fm, _proj, _run = _project(tmp_path, runs=2)
    ctl, bar = _bar(fm)

    def broken(pressed=False):
        raise RuntimeError("no")
    ctl.busy_probe = broken
    assert ctl.busy_reason() == rd.BLOCK_BUSY
    bar.deleteLater()


def _boxes(monkeypatch, answer=None):
    """Every QMessageBox shown: (title, text). *answer* names the button the
    confirmation is answered with (None = Cancel)."""
    seen = []

    def fake_exec(box):
        seen.append((box.windowTitle(), box.text()))
        pick = None
        for b in box.buttons():
            if answer and answer.lower() in b.text().lower():
                pick = b
        box._picked = pick
        return 0

    monkeypatch.setattr(QMessageBox, "exec", fake_exec)
    monkeypatch.setattr(QMessageBox, "clickedButton",
                        lambda box: getattr(box, "_picked", None))
    return seen


@pytest.mark.parametrize("code", rd.REFUSED_IN_A_WINDOW)
def test_a_press_while_busy_is_refused_in_words(qapp, tmp_path, monkeypatch,
                                                code):
    """The flags say idle (the button is live) but the press-time check finds
    work: the window says why, and nothing is deleted or renumbered."""
    fm, proj, _run = _project(tmp_path, runs=3)
    ctl, bar = _bar(fm)
    ctl.busy_probe = lambda pressed=False: code if pressed else ""
    _select(ctl, bar, "run2")
    seen = _boxes(monkeypatch, answer="Delete run")
    bar._on_delete_clicked()
    assert len(seen) == 1, seen
    title, text = seen[0]
    # the headline leads the text, as in every Delete window (a macOS
    # message box shows no title)
    assert text.startswith(rd.refusal_title())
    assert rd.block_tooltip(code) in text
    assert "Nothing was deleted or renumbered." in text
    assert sorted(d.name for d in proj.runs_root.iterdir() if d.is_dir()) \
        == ["run1", "run2", "run3"]
    bar.deleteLater()


def test_work_that_starts_while_the_question_is_open_stops_the_delete(
        qapp, tmp_path, monkeypatch):
    fm, proj, _run = _project(tmp_path, runs=3)
    ctl, bar = _bar(fm)
    state = {"busy": ""}
    ctl.busy_probe = lambda pressed=False: state["busy"]
    _select(ctl, bar, "run2")
    seen = []

    def fake_exec(box):
        seen.append((box.windowTitle(), box.text()))
        if len(seen) == 1:              # the confirmation: work starts now
            state["busy"] = rd.BLOCK_MEASURING
            for b in box.buttons():
                if "delete run" in b.text().lower():
                    box._picked = b
        return 0

    monkeypatch.setattr(QMessageBox, "exec", fake_exec)
    monkeypatch.setattr(QMessageBox, "clickedButton",
                        lambda box: getattr(box, "_picked", None))
    bar._on_delete_clicked()
    assert len(seen) == 2
    assert seen[1][1].startswith(rd.refusal_title())
    assert sorted(d.name for d in proj.runs_root.iterdir() if d.is_dir()) \
        == ["run1", "run2", "run3"]
    bar.deleteLater()


def test_an_idle_press_still_deletes(qapp, tmp_path, monkeypatch):
    fm, proj, _run = _project(tmp_path, runs=3)
    ctl, bar = _bar(fm)
    ctl.busy_probe = lambda pressed=False: ""
    _select(ctl, bar, "run2")
    _boxes(monkeypatch, answer="Delete run")
    bar._on_delete_clicked()
    assert sorted(d.name for d in proj.runs_root.iterdir() if d.is_dir()) \
        == ["run1", "run2"]
    bar.deleteLater()
