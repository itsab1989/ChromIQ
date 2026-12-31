"""A tick counts while the box covers it (30 Dec 2026, review M1 and M2).

The box of the Measure tab hides every option while a measurement runs. Whoever asked an option `isVisible()` then was
told "not there": "Continue Measurement" was lost after every stop, and a shrunken measurement was no longer put back.
Every test here has the tab SHOWN and the box UP when the measurement ends, as in the app.
"""
from __future__ import annotations

import ast
import json
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import (QApplication, QCheckBox, QGroupBox, QStackedWidget,  # noqa: E402
                             QVBoxLayout, QWidget)

from core.measurement_target import RUN_TYPE_CALIBRATION, RUN_TYPE_PROFILING  # noqa: E402
from tests.test_import_measurement_module import _cgats, _env, _tab, _verify_env  # noqa: E402
from ui.option_offered import is_offered  # noqa: E402
from workflow.bw_mode import support as bw  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CHART = [(i % 10 * 11.0, i // 10 * 9.0, (i * 7) % 100) for i in range(110)]
KINDS = ["profiling", "refine", "calibration", "verification", "black and white"]


def _readings(path: Path) -> int:
    body = path.read_text(encoding="utf-8").split("BEGIN_DATA\n")[-1].split("END_DATA")[0]
    return len([x for x in body.splitlines() if x.strip()])


class Case:
    """A project of one kind in a shown tab, and a measurement that runs in it."""

    def __init__(self, kind, mode, reader, tmp_path, qtbot, monkeypatch):
        self.kind, self.qtbot = kind, qtbot
        if kind == "verification":
            s, fm, ctl, run = _verify_env(tmp_path)
            chart = run.verify_chart_ti2
            date = run.new_verification()
            date.ensure_dir()
            ctl.set_verification_id(date.id)
        else:
            s, fm, ctl = _env(tmp_path)
            project = fm.project()
            if kind == "calibration":
                s.set("calibration_mode", True)
                project.calibration.ensure_dir()
                chart = project.calibration.ti2
            else:
                chart = project.run("run1").chart_ti2
        s.set("chartread_engine", reader)
        s.set("averaging_enabled", False)
        self.patches = CHART
        if kind == "black and white":
            self.patches = [(i / 1.09,) * 3 for i in range(110)]
            monkeypatch.setattr(bw, "_latched", True)
            chart.with_suffix(".channels.json").write_text(
                json.dumps({"layout": {"recipe": {bw.MARK: True}}}), encoding="utf-8")
        chart.write_text(_cgats("CTI2", self.patches).replace("iRGB_XYZ", "iRGB"), encoding="utf-8")
        assert bw.is_bw_chart(chart) == (kind == "black and white")
        self.tab = tab = _tab(s, fm, ctl)
        qtbot.addWidget(tab)
        self.said = []
        monkeypatch.setattr(tab, "_say_on_screen", lambda title, body: self.said.append((title, body)))
        monkeypatch.setattr(tab, "_ask_how_printed", lambda ti3: None)
        monkeypatch.setattr(tab, "_show_verification_saved", lambda dst: None)
        monkeypatch.setattr(tab, "_queue_overlay_offer", lambda *a, **k: None)
        monkeypatch.setattr(tab, "_queue_verification_preflight", lambda *a, **k: None)
        self.painted = []
        monkeypatch.setattr(tab, "_show_overlay_from_existing_ti3", lambda *a: self.painted.append(1) or True)
        if kind == "calibration":
            ctl.set_calibration_allowed(True)
            ctl.set_profile_run("run1")
            ctl.set_run_type(RUN_TYPE_CALIBRATION)
        elif kind != "verification":
            ctl.set_profile_run("run1")
            ctl.set_run_type(RUN_TYPE_PROFILING)
        self.ti3 = chart.with_suffix(".ti3")
        if kind == "refine":
            self.write(88)
        tab.resize(1280, 800)
        tab.show()
        qtbot.waitExposed(tab)
        tab.set_ti1_path(chart)
        tab._switch_mode(mode)
        qtbot.wait(20)
        guided = mode == "guided"
        self.resume = tab._resume_cb if guided else tab._m_resume_cb
        self.overlay = tab._overlay_cb if guided else tab._m_overlay_cb

    def write(self, n: int) -> None:
        self.ti3.write_text(_cgats("CTI3", self.patches[:n]), encoding="utf-8")

    def begin(self) -> None:
        """What START leaves behind, up to the reader."""
        tab = self.tab
        tab._ti3_mtime_before = None
        tab._all_done_shown = tab._measure_failed = False
        tab._verify_run = self.kind == "verification"
        tab._begin_session_guard(self.ti3)
        tab._session_live = True
        tab.measurement_active.emit(True)
        self.qtbot.wait(20)
        assert tab._reading_box.isVisible() and not tab._stack.isVisible(), "the box is not up: nothing is tested"

    def stop(self) -> None:
        self.tab._on_measure_done(0)

    def after(self) -> None:
        self.qtbot.waitUntil(lambda: not self.tab._reading_box.isVisible(), timeout=3000)


@pytest.fixture
def case(tmp_path, qtbot, monkeypatch):
    return lambda kind, mode="guided", reader="chromiq": Case(kind, mode, reader, tmp_path, qtbot, monkeypatch)


# ---- the question that protects readings -------------------------------------------------------
@pytest.mark.parametrize("box_up", [False, True])
@pytest.mark.parametrize("ticked", [False, True])
@pytest.mark.parametrize("mode", ["guided", "manual"])
def test_replacing_is_asked_unless_the_measurement_is_continued(case, monkeypatch, mode, ticked, box_up):
    """The real tab and its real options, seen and covered: Start over readings asks, Continue does not."""
    from PyQt6.QtWidgets import QMessageBox
    c = case("refine", mode)
    assert is_offered(c.resume)
    c.resume.setChecked(ticked)
    asked = []
    monkeypatch.setattr(QMessageBox, "exec", lambda box: asked.append([b.text() for b in box.buttons()]) or 0)
    monkeypatch.setattr(QMessageBox, "clickedButton", lambda box: None)
    if box_up:
        c.begin()
    assert c.tab._confirm_replacing_measurement() is ticked
    assert asked == ([] if ticked else [["Measure anyway", "Cancel"]])


@pytest.mark.parametrize("mode", ["guided", "manual"])
@pytest.mark.parametrize("remembered", [True, False])
def test_a_selected_verification_ticks_the_overlay_from_the_remembered_answer(case, mode, remembered):
    """`_offer_existing_overlay_now` on the real tab: the overlay box is offered and follows the remembered answer."""
    c = case("verification", mode)
    ctl = c.tab._target_ctl
    c.ti3 = ctl.project_or_none().run("run1").verification(ctl.target.verification_id).measurement_ti3
    c.write(66)
    c.tab._update_resume_availability()
    c.tab._settings.set("overlay_prompt_show_overlay", remembered)
    c.tab._sync_overlay_checkboxes(False)
    assert is_offered(c.overlay) and not c.overlay.isChecked()
    c.tab._apply_the_remembered_overlay_answer()
    assert c.overlay.isChecked() == remembered


# ---- M1: a stopped measurement goes on ---------------------------------------------------------
@pytest.mark.parametrize("reader", ["chromiq", "argyll"])
@pytest.mark.parametrize("mode", ["guided", "manual"])
@pytest.mark.parametrize("kind", KINDS)
def test_a_stopped_measurement_continues_with_the_next_start(case, kind, mode, reader):
    c = case(kind, mode, reader)
    if kind == "refine":
        c.resume.setChecked(True)
    c.begin()
    c.write(88 if kind == "refine" else 66)
    c.stop()
    for when in ("while the box is still there", "after it"):
        assert c.resume.isChecked(), f"{when}: the next Start would replace the readings"
        assert c.tab._start_btn.text() == "Continue Measurement", when
        assert c.tab._will_resume(), when
        assert c.overlay.isChecked() == (reader == "chromiq"), when
        c.after()
    assert c.resume.isVisible()
    assert "Press Continue Measurement" in c.tab._log.toPlainText()


@pytest.mark.parametrize("mode", ["guided", "manual"])
def test_the_i1io_tables_stop_continues_too(case, mode):
    c = case("profiling", mode)
    c.begin()
    c.write(66)
    c.tab._table_run_type = "profile"
    c.tab._on_table_measurement_saved(c.ti3, {"resume_next": True})
    assert c.resume.isChecked() and c.overlay.isChecked()
    assert c.tab._start_btn.text() == "Continue Measurement"
    c.tab._session_live = False
    c.tab.measurement_active.emit(False)
    c.after()
    assert c.resume.isChecked()


def test_the_measurement_ends_while_another_tab_is_in_front(case):
    c = case("profiling")
    c.begin()
    c.write(66)
    c.tab.hide()
    c.stop()
    assert c.resume.isChecked() and c.tab._start_btn.text() == "Continue Measurement"


# ---- M2: a measurement never shrinks -----------------------------------------------------------
@pytest.mark.parametrize("mode", ["guided", "manual"])
def test_a_shrunken_measurement_is_put_back_and_said(case, mode):
    c = case("refine", mode)                    # 88 readings
    c.resume.setChecked(True)
    c.begin()
    c.write(10)
    c.stop()
    assert _readings(c.ti3) == 88, "the earlier readings are gone"
    assert [t for t, _b in c.said] == ["This session ended with fewer readings than it started with"]
    assert "88" in c.said[0][1] and "10" in c.said[0][1]


def test_a_replaced_measurement_may_have_fewer_readings(case):
    c = case("refine")
    c.resume.setChecked(False)
    c.begin()
    c.write(10)
    c.stop()
    assert _readings(c.ti3) == 10 and c.said == []


# ---- the keyboard ------------------------------------------------------------------------------
def test_stop_does_not_keep_the_keyboard_when_the_large_box_hides_the_log(case, monkeypatch):
    c = case("profiling")
    tab = c.tab
    monkeypatch.setattr(type(tab), "_reader_reports_readings", lambda _self: True)      # (else the log stays)
    c.begin()
    tab._reading_box.set_large(True)
    try:
        assert not tab._log.isVisible()
        tab.activateWindow()
        tab._stop_btn.setEnabled(True)
        tab._stop_btn.setFocus()
        c.qtbot.waitUntil(lambda: QApplication.focusWidget() is tab._stop_btn, timeout=3000)
        tab._measuring_goes_on()                # "Keep measuring"
        assert QApplication.focusWidget() is not tab._stop_btn, "the space bar would press Stop"
    finally:
        tab._reading_box.set_large(False)
        tab._session_live = False
        tab.measurement_active.emit(False)


# ---- the one question --------------------------------------------------------------------------
def test_offered_is_not_the_same_as_seen(qtbot):
    stack = QStackedWidget()
    qtbot.addWidget(stack)
    page = QWidget()
    lay = QVBoxLayout(page)
    group = QGroupBox(page)
    lay.addWidget(group)
    box = QCheckBox("x", group)
    stack.addWidget(page)
    stack.addWidget(QWidget())
    box.setVisible(True)
    assert is_offered(box), "never shown yet is not taken away"
    stack.show()
    assert is_offered(box) and box.isVisible()
    stack.setCurrentIndex(1)
    assert is_offered(box) and not box.isVisible()
    stack.hide()
    assert is_offered(box)
    group.setVisible(False)
    assert not is_offered(box), "its group was taken away (an FD-9 chart)"
    group.setVisible(True)
    box.setVisible(False)
    assert not is_offered(box) and not is_offered(None)


def test_no_tick_is_asked_whether_it_can_be_seen():
    """`cb.isVisible() and cb.isChecked()`, or a tick set only where it can be seen: never in this tab's code."""
    bad = []
    for name in ("ui/tabs/tab_measure.py", "ui/fd9_measurement.py", "ui/i1io_only_strips.py", "ui/verify_mode_ui.py"):
        for node in ast.walk(ast.parse((ROOT / name).read_text(encoding="utf-8"))):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr in ("isVisible", "isVisibleTo")
                    and isinstance(node.func.value, ast.Name) and node.func.value.id.lstrip("_").endswith("cb")):
                bad.append(f"{name}:{node.lineno}")
    assert not bad, f"ask ui/option_offered.py::is_offered: {bad}"


@pytest.mark.parametrize("kind", KINDS)
def test_a_lost_instrument_ends_like_any_interruption(case, kind, monkeypatch):
    """Readings on the disk: it is said, and the next Start goes on with them (before: "start a new measurement")."""
    c = case(kind)
    told = []
    monkeypatch.setattr(c.tab, "_show_instrument_disconnected_window", lambda saved=False: told.append(saved))
    c.begin()
    c.write(66)
    c.tab._instrument_disconnected = True
    c.stop()
    c.after()
    assert told == [True] and c.tab._will_resume() and c.tab._start_btn.text() == "Continue Measurement"


def test_a_lost_instrument_with_nothing_read_promises_nothing(case, monkeypatch):
    c = case("profiling")
    told = []
    monkeypatch.setattr(c.tab, "_show_instrument_disconnected_window", lambda saved=False: told.append(saved))
    c.begin()
    c.tab._instrument_disconnected = True
    c.stop()
    assert told == [False]
