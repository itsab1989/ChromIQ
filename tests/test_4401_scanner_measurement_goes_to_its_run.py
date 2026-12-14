"""#221 (Basti, 2026-12-10, option a): the scanner window's printer measurement
of a run's own chart goes to that run, and Build Profile can build from it.

Before: Tools > "Build profile with scanner or camera", scenario 3 ("A profile
for my printer, measured with this scanner"), saved the measurement only as
``<chart>-printer.ti3`` beside the first scan. The run had no measurement, so
BUILD PROFILE stayed greyed, with no tooltip, while the window's log told the
user to "load that in the Build Profile tab".
"""
from __future__ import annotations

import os
import re
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QSettings                       # noqa: E402

from core.settings import AppSettings                    # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "tests/data/g_basti_et8550_run1_verify"
STEM = "ET8550_EpsPremSG_AdobeRGB_CM_Okt26-verify"


def _settings(tmp_path) -> AppSettings:
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "t.ini"), QSettings.Format.IniFormat)
    return s


def _measurement_text() -> str:
    text = (SRC / f"{STEM}.ti3").read_text(encoding="utf-8")
    return "\n".join(ln for ln in text.splitlines()
                     if "CHROMIQ_VERIFICATION" not in ln) + "\n"


def _project(tmp_path: Path, name: str = "Scan-Proj") -> Path:
    """A project with one run holding a chart and no measurement, plus the
    scanner window's output beside a scan folder outside the run."""
    root = tmp_path / name
    run = root / "runs" / "run1"
    run.mkdir(parents=True)
    (root / "project.json").write_text(
        '{"schema_version": 3, "target_name": "%s", "current_run": "run1", '
        '"runs": ["run1"]}' % name, encoding="utf-8")
    shutil.copy2(SRC / f"{STEM}.ti2", run / f"{name}.ti2")
    return root


def _scanner_output(tmp_path: Path, name: str = "Scan-Proj") -> Path:
    scans = tmp_path / "scans"
    scans.mkdir(exist_ok=True)
    measured = scans / f"{name}-printer.ti3"
    measured.write_text(_measurement_text(), encoding="utf-8")
    return measured


class _Runner:
    is_running = False

    def run(self, *a, **k):
        raise AssertionError("no Argyll in this test")


@pytest.fixture
def dialog(qapp, tmp_path, monkeypatch):
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    d = ScannerProfileDialog(_Runner(), _settings(tmp_path))
    asked: list = []
    d._asked = asked
    d._answer = False

    def _ask(run, project, have=0, new=0):
        asked.append((run, project))
        d._counts = (have, new)
        return d._answer
    monkeypatch.setattr(d, "_ask_replace_run_measurement", _ask)
    got: list = []
    d.measurement_in_run.connect(got.append)
    d._got = got
    yield d
    d.close()
    d.deleteLater()


def test_a_run_chart_measurement_goes_into_the_run_and_arms_build_profile(
        dialog, tmp_path):
    root = _project(tmp_path)
    measured = _scanner_output(tmp_path)
    run_dir = root / "runs" / "run1"
    base = run_dir / "Scan-Proj"

    assert dialog._hand_measurement_to_run(measured, base) is True
    target = run_dir / "Scan-Proj.ti3"
    assert target.read_bytes() == measured.read_bytes()
    assert dialog._asked == [], "a run without a measurement is not asked"
    assert dialog._got == [target]
    # no -printer.ti2 side copy is put into the run by the hand-over
    assert not (run_dir / "Scan-Proj-printer.ti2").exists()
    log = dialog._log.toPlainText()
    assert "The measurement is now part of Run 1 in “Scan-Proj”" in log

    # Build Profile, given that file the way the main window gives it
    from ui.tabs.tab_profile import TabProfile
    from core.argyll_runner import ArgyllRunner
    s = _settings(tmp_path / "tp")
    (tmp_path / "tp").mkdir(exist_ok=True)
    tab = TabProfile(ArgyllRunner(s), s)
    assert not tab._build_btn.isEnabled()
    tab.set_ti3_path(target, propagate=False)
    assert tab._build_btn.isEnabled()
    tab.deleteLater()


def test_the_main_window_gives_it_to_build_profile_only_for_the_bar_run(
        tmp_path):
    from ui.main_window import MainWindow
    root = _project(tmp_path)
    run_dir = root / "runs" / "run1"
    ti3 = run_dir / "Scan-Proj.ti3"
    ti3.write_text(_measurement_text(), encoding="utf-8")
    taken: list = []
    pre: list = []
    target = SimpleNamespace(is_verification=lambda: False,
                             is_calibration=lambda: False)

    def _fake(selected_dir, tgt=target):
        return SimpleNamespace(
            _target_ctl=SimpleNamespace(
                target=tgt,
                selected_run=lambda: (SimpleNamespace(dir=selected_dir, id="r")
                                      if selected_dir else None)),
            _tab_profile=SimpleNamespace(
                set_ti3_path=lambda p, propagate=True: taken.append(p),
                set_preconditioning_source=lambda src: pre.append(src)),
            _tab_measure=SimpleNamespace(
                preconditioning_choice=lambda: "PRE"))

    MainWindow.take_scanner_measurement(_fake(run_dir), ti3)
    assert taken == [ti3]
    # review point 3: set_ti3_path clears the pre-conditioning source, so the
    # Measure tab's opt-in is forwarded again, as after a measurement
    assert pre == ["PRE"]
    taken.clear()
    other = root / "runs" / "run2"
    other.mkdir()
    MainWindow.take_scanner_measurement(_fake(other), ti3)
    MainWindow.take_scanner_measurement(_fake(None), ti3)
    verifying = SimpleNamespace(is_verification=lambda: True,
                                is_calibration=lambda: False)
    MainWindow.take_scanner_measurement(_fake(run_dir, verifying), ti3)
    assert taken == []


def test_an_existing_measurement_is_not_replaced_without_a_yes(dialog,
                                                               tmp_path):
    root = _project(tmp_path)
    measured = _scanner_output(tmp_path)
    run_dir = root / "runs" / "run1"
    target = run_dir / "Scan-Proj.ti3"
    before = _measurement_text().replace("CREATED", "CREATED_X", 1)
    target.write_text(before, encoding="utf-8")

    dialog._answer = False
    assert dialog._hand_measurement_to_run(measured, run_dir / "Scan-Proj")
    assert dialog._asked == [("1", "Scan-Proj")]
    assert dialog._counts[0] > 0 and dialog._counts[1] > 0   # point 5
    assert target.read_text(encoding="utf-8") == before
    assert not (run_dir / "old").exists()
    assert dialog._got == []
    assert "Run 1 keeps the measurement it had" in dialog._log.toPlainText()

    dialog._answer = True
    assert dialog._hand_measurement_to_run(measured, run_dir / "Scan-Proj")
    assert target.read_bytes() == measured.read_bytes()
    archived = list((run_dir / "old").glob("*/Scan-Proj.ti3"))
    assert len(archived) == 1
    assert archived[0].read_text(encoding="utf-8") == before
    assert dialog._got == [target]


def test_the_same_measurement_already_in_the_run_is_not_asked_about(
        dialog, tmp_path):
    root = _project(tmp_path)
    measured = _scanner_output(tmp_path)
    run_dir = root / "runs" / "run1"
    shutil.copy2(measured, run_dir / "Scan-Proj.ti3")
    assert dialog._hand_measurement_to_run(measured, run_dir / "Scan-Proj")
    assert dialog._asked == []
    assert not (run_dir / "old").exists()


def test_a_chart_outside_any_project_changes_nothing(dialog, tmp_path):
    loose = tmp_path / "loose"
    loose.mkdir()
    shutil.copy2(SRC / f"{STEM}.ti2", loose / "Chart.ti2")
    measured = _scanner_output(tmp_path, "Chart")
    before = sorted(p.relative_to(tmp_path) for p in tmp_path.rglob("*"))
    assert dialog._hand_measurement_to_run(measured, loose / "Chart") is False
    assert sorted(p.relative_to(tmp_path) for p in tmp_path.rglob("*")) \
        == before
    assert dialog._asked == [] and dialog._got == []


def test_only_a_run_s_own_chart_counts(tmp_path):
    from workflow.scanner_run_handover import project_run_of_chart
    root = _project(tmp_path)
    run_dir = root / "runs" / "run1"
    assert project_run_of_chart(run_dir / "Scan-Proj.ti2").dir == run_dir
    # the verification chart, the calibration chart, another stem in a run
    ver = run_dir / "verifications"
    ver.mkdir()
    shutil.copy2(SRC / f"{STEM}.ti2", ver / "Scan-Proj-verify.ti2")
    cal = root / "cal"
    cal.mkdir()
    shutil.copy2(SRC / f"{STEM}.ti2", cal / "Scan-Proj-cal.ti2")
    shutil.copy2(SRC / f"{STEM}.ti2", run_dir / "Other.ti2")
    for p in (ver / "Scan-Proj-verify.ti2", ver / "Scan-Proj.ti2",
              cal / "Scan-Proj-cal.ti2", run_dir / "Other.ti2"):
        assert project_run_of_chart(p) is None, p
    # a run folder with no project.json around it
    (root / "project.json").unlink()
    assert project_run_of_chart(run_dir / "Scan-Proj.ti2") is None


NO_MEASUREMENT_TIP = ("No measurement in this run yet. Measure the chart, or "
                      "load one with the load icon at the top right of this "
                      "tab.")


def test_the_greyed_build_button_says_why(qapp, tmp_path):
    from core.argyll_runner import ArgyllRunner
    from ui.tabs.tab_profile import TabProfile, no_measurement_tip
    assert no_measurement_tip() == NO_MEASUREMENT_TIP
    s = _settings(tmp_path)
    tab = TabProfile(ArgyllRunner(s), s)
    assert not tab._build_btn.isEnabled()

    def _ok(tip):
        head, _sep, rest = tip.partition("\n")
        assert head.startswith("Build Profile"), tip
        assert rest == NO_MEASUREMENT_TIP, tip
    _ok(tab._build_btn.toolTip())
    # the main window's start-up hint pass must not append a second shortcut
    from ui.keyboard_help import attach_shortcut_hint
    attach_shortcut_hint(tab._build_btn, "primary_action")
    _ok(tab._build_btn.toolTip())
    tab.clear_files()
    _ok(tab._build_btn.toolTip())
    tab.deleteLater()


def test_the_tip_and_the_new_texts_are_translated():
    import json
    from workflow import measurement_messages as M
    keys = [NO_MEASUREMENT_TIP, "Use this scan", "Keep the one in the run"]
    for m in M.SCAN_PRINTER_RUN_MESSAGES:
        keys += [m.title] + ([m.body] if m.body != "{folder}" else [])
    for f in sorted((ROOT / "data/i18n").glob("*.json")):
        cat = json.loads(f.read_text(encoding="utf-8"))
        for k in keys:
            assert cat.get(k), (f.name, k)
            assert "—" not in cat[k], (f.name, k)


def test_the_old_load_it_yourself_line_is_kept_only_for_other_charts():
    src = (ROOT / "ui/dialogs/scanin_dialog.py").read_text(encoding="utf-8")
    i = src.index("load that in the Build Profile tab")
    # (the camera printer Beta, 4.3.107, hands its own words over too)
    assert re.search(r"if not self\._hand_measurement_to_run\(\s*measured, "
                     r"base(, self\._camera_handover_words\(\))?\):"
                     r"\s*\n\s*self\._log\.appendPlainText\(tr\(\s*\n\s*"
                     r"\"Install it as your printer's profile",
                     src[i - 600:i]), "the line must sit behind the hand-over"


# ---- review of 15d468c57 ------------------------------------------------

def test_a_run_in_use_is_not_written(dialog, tmp_path):
    """Point 1: a session that writes nothing would delete the scanner's copy
    when it restores what it displaced; an averaging set would fold it in."""
    root = _project(tmp_path)
    measured = _scanner_output(tmp_path)
    run_dir = root / "runs" / "run1"
    seen: list = []
    dialog.run_in_use = lambda d: seen.append(d) or True
    assert dialog._hand_measurement_to_run(measured, run_dir / "Scan-Proj")
    assert seen == [run_dir]
    assert not (run_dir / "Scan-Proj.ti3").exists()
    assert dialog._got == [] and dialog._asked == []
    assert ("Run 1 is in use right now, so this measurement was not added "
            "to it") in dialog._log.toPlainText()


def test_the_main_window_says_when_a_run_is_in_use(tmp_path):
    from ui.main_window import MainWindow
    run_dir = tmp_path / "P" / "runs" / "run1"
    run_dir.mkdir(parents=True)
    other = tmp_path / "P" / "runs" / "run2"
    other.mkdir()

    def _win(running=False, live=False, averaging=False, chart=None,
             runner=False, engine=False):
        tm = SimpleNamespace(a_measurement_is_running=lambda: running,
                             _session_live=live, _averaging_active=averaging,
                             _ti1_path=chart)
        return SimpleNamespace(
            _tab_measure=tm, _runner=SimpleNamespace(is_running=runner),
            _tab_profile=SimpleNamespace(
                _engine_builder=SimpleNamespace(is_running=engine)))

    ask = MainWindow.scanner_run_in_use
    assert ask(_win(), run_dir) is False
    assert ask(_win(running=True), run_dir) is True
    assert ask(_win(live=True), run_dir) is True
    assert ask(_win(averaging=True, chart=run_dir / "P.ti1"), run_dir) is True
    assert ask(_win(averaging=True, chart=other / "P.ti1"), run_dir) is False
    assert ask(_win(runner=True), run_dir) is True
    assert ask(_win(engine=True), run_dir) is True


def test_the_run_keeps_a_copy_of_its_chart_as_after_a_read(dialog, tmp_path):
    """Point 2: as TabMeasure._snapshot_profiling_chart does."""
    from core.file_manager import Run
    root = _project(tmp_path)
    measured = _scanner_output(tmp_path)
    run_dir = root / "runs" / "run1"
    run = Run.for_dir(run_dir)
    meta = run.load_meta()
    meta.chart_snapshot_stale = True
    run.save_meta(meta)
    assert dialog._hand_measurement_to_run(measured, run_dir / "Scan-Proj")
    snap = run.chart_snapshot_dir / "Scan-Proj.ti2"
    assert snap.is_file()
    assert snap.read_bytes() == (run_dir / "Scan-Proj.ti2").read_bytes()
    assert Run.for_dir(run_dir).load_meta().chart_snapshot_stale is False


def test_a_differing_stored_chart_is_kept_and_marked_when_replacing(
        dialog, tmp_path):
    from core.file_manager import Run
    root = _project(tmp_path)
    measured = _scanner_output(tmp_path)
    run_dir = root / "runs" / "run1"
    run = Run.for_dir(run_dir)
    (run_dir / "Scan-Proj.ti3").write_text(
        _measurement_text().replace("CREATED", "CREATED_X", 1),
        encoding="utf-8")
    run.chart_snapshot_dir.mkdir()
    stored = run.chart_snapshot_dir / "Scan-Proj.ti2"
    stored.write_text((run_dir / "Scan-Proj.ti2").read_text(
        encoding="utf-8").replace("CREATED", "CREATED_OTHER", 1),
        encoding="utf-8")
    before = stored.read_bytes()
    dialog._answer = True
    assert dialog._hand_measurement_to_run(measured, run_dir / "Scan-Proj")
    assert stored.read_bytes() == before
    assert Run.for_dir(run_dir).load_meta().chart_snapshot_stale is True


def test_a_failed_copy_puts_the_old_measurement_back(tmp_path, monkeypatch):
    """Point 4."""
    from core.file_manager import Run
    from workflow import scanner_run_handover as H
    root = _project(tmp_path)
    measured = _scanner_output(tmp_path)
    run_dir = root / "runs" / "run1"
    target = run_dir / "Scan-Proj.ti3"
    before = _measurement_text().replace("CREATED", "CREATED_X", 1)
    target.write_text(before, encoding="utf-8")

    def _boom(*a, **k):
        raise OSError("disk full")
    monkeypatch.setattr(H.shutil, "copy2", _boom)
    with pytest.raises(OSError):
        H.hand_over(measured, Run.for_dir(run_dir))
    assert target.read_text(encoding="utf-8") == before
    assert not (run_dir / "old").exists()


def test_the_question_names_both_patch_counts():
    """Point 5."""
    from workflow import measurement_messages as M
    _t, body = M.M_SCAN_PRINTER_RUN_HAS_MEASUREMENT.render(
        run="1", project="P", have=616, new=212)
    assert "Patches measured: 616 in the run, 212 in this scan." in body
    assert "build it again in the Build Profile tab" in body
