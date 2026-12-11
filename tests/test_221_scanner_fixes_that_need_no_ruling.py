"""#221 (Knut 7622563241, audit 2026-12-11): the scanner window's faults that
need no ruling from Knut, each pinned here.

1. Scenario 2 ("so it can stand in for a measuring instrument") has its own
   default name, so building scenario 1 and then 2 keeps both profiles.
   Scenario 1's name is byte-identical to before.
2. A rebuild under the same name archives the previous combined ``.ti3`` with
   the ``.icc``; it used to be overwritten because it is the build's input.
3. Picking a chart no longer writes the run's own ``<stem>.cht`` / ``.cie``:
   the window builds its copy in the run's ``cache/scanner-window/``.
4. The chart field is filled from the target bar's run; the file dialogs
   start in that run's folder, and a scan's in the last scan folder of it.
6. No explanation lines under the window's controls (Basti, 2026-11-25 and
   2026-12-11): the scenario glosses, the grid paragraphs and the "one scan
   per page" wording live behind the ⓘ; status lines stay.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QSettings                       # noqa: E402

from core.settings import AppSettings                    # noqa: E402
from ui.dialogs import scanner_colprof as sc              # noqa: E402

PROJ = "Demo-Full-RGB"


class _Runner:
    is_running = False

    def run(self, *a, **k):
        raise AssertionError("no Argyll in this test")


def _settings(tmp_path) -> AppSettings:
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "t.ini"), QSettings.Format.IniFormat)
    return s


@pytest.fixture
def dlg(qapp, tmp_path):
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    d = ScannerProfileDialog(_Runner(), _settings(tmp_path))
    yield d
    d.deleteLater()


@pytest.fixture
def run(demo_project):
    from core.file_manager import Run
    root = demo_project(PROJ)
    return Run.for_dir(root / "runs" / "run1")


def _digests(folder: Path) -> dict:
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(folder.iterdir())
            if p.is_file() and p.suffix in (".cht", ".cie")}


# ---------------------------------------------------------------- 1. names
def test_scenario_one_keeps_its_name_and_scenario_two_gets_its_own(dlg):
    base = Path("/x/Demo-Full-RGB")
    dlg._scenario_radios[sc.SCENARIO_EVERYDAY].setChecked(True)
    first = dlg._default_profile_name(base)
    assert first == "Demo-Full-RGB scanner"            # byte-identical to before
    dlg._scenario_radios[sc.SCENARIO_INSTRUMENT].setChecked(True)
    second = dlg._default_profile_name(base)
    assert second == "Demo-Full-RGB scanner measuring"
    assert second != first


def test_a_custom_state_keeps_the_plain_name(dlg):
    """No radio lit (settings that match no scenario) is not scenario 2."""
    base = Path("/x/T")
    dlg._scenario_group.setExclusive(False)
    for rb in dlg._scenario_radios.values():
        rb.setChecked(False)
    assert dlg._default_profile_name(base) == "T scanner"


def test_scenario_two_does_not_archive_scenario_one(dlg, tmp_path):
    """Building 2 after 1 in the same folder replaces nothing."""
    folder = tmp_path / "run"
    folder.mkdir()
    (folder / "T scanner.icc").write_bytes(b"1" * 2000)
    (folder / "T scanner.ti3").write_text("CTI3 one\n", encoding="utf-8")
    dlg._scenario_radios[sc.SCENARIO_INSTRUMENT].setChecked(True)
    name = dlg._default_profile_name(folder / "T")
    read = folder / (name + ".ti3")
    read.write_text("CTI3 two\n", encoding="utf-8")
    assert dlg._archive_previous_profile(read, name) is None
    assert (folder / "T scanner.icc").read_bytes() == b"1" * 2000
    assert not (folder / "old").exists()


# ------------------------------------------- 2. the previous .ti3 is kept
def test_a_rebuild_archives_the_previous_measurement_with_its_profile(
        dlg, tmp_path):
    folder = tmp_path / "run"
    folder.mkdir()
    ti3 = folder / "T scanner.ti3"
    ti3.write_text("CTI3 previous\n", encoding="utf-8")
    (folder / "T scanner.icc").write_bytes(b"p" * 2000)
    dlg._keep_previous_ti3(ti3)
    ti3.write_text("CTI3 new\n", encoding="utf-8")      # the build writes over it
    dest = dlg._archive_previous_profile(ti3, "T scanner")
    assert dest is not None
    assert (dest / "T scanner.icc").read_bytes() == b"p" * 2000
    assert (dest / "T scanner.ti3").read_text(encoding="utf-8") \
        == "CTI3 previous\n", "the measurement of the archived profile was lost"
    assert ti3.read_text(encoding="utf-8") == "CTI3 new\n", \
        "this build's own input must stay where it is"
    assert not (folder / "cache" / dlg._PREVIOUS_TI3_DIRNAME).exists()


def test_nothing_to_keep_on_a_first_build(dlg, tmp_path):
    dlg._keep_previous_ti3(tmp_path / "T scanner.ti3")
    assert dlg._previous_ti3 is None
    assert not (tmp_path / "cache").exists()


def test_the_execute_path_keeps_the_previous_measurement_before_reading(
        dlg, run, monkeypatch):
    """`_execute` parks the profile's .ti3 BEFORE any job runs (the one-page
    read and the page combination both write over it)."""
    dlg._set_chart(run.measurement_ti3)
    assert dlg._layout is not None
    base = run.dir / PROJ
    named = run.dir / (dlg._default_profile_name(base) + ".ti3")
    named.write_text("CTI3 previous\n", encoding="utf-8")
    for pg in dlg._pages:
        shots = dlg._page_shots(pg)
        shots.clear()
        shots.append({"path": run.dir / f"{PROJ}_{pg + 1:02d}.tif",
                      "corners": [(0, 0), (9, 0), (9, 9), (0, 9)]})
    monkeypatch.setattr(dlg, "_run_job", lambda i: None)
    dlg._execute()
    copy = dlg._previous_ti3_copy(named)
    assert copy is not None and copy.read_text(encoding="utf-8") \
        == "CTI3 previous\n"


# ------------------------------------------- 3. the run's own chart files
def test_picking_a_chart_leaves_the_run_root_untouched(dlg, run):
    from workflow.scanin_target import build_scanin_target
    build_scanin_target(run)                    # Tools > Create scanner target
    before = _digests(run.dir)
    assert f"{PROJ}.cie" in before
    mtimes = {n: (run.dir / n).stat().st_mtime_ns for n in before}
    dlg._set_chart(run.measurement_ti3)
    assert dlg._layout is not None
    assert _digests(run.dir) == before
    assert {n: (run.dir / n).stat().st_mtime_ns for n in before} == mtimes
    cht, cie = dlg._files_for_page(dlg._pages[0], run.dir / PROJ)
    assert cie.parent == run.scanner_window_dir
    assert cht.parent == run.scanner_window_dir and cht.is_file()


def test_the_printer_scenario_does_not_replace_a_measured_cie(dlg, run):
    """PROPOSAL 4.5: the .ti2 pick used to rebuild the run's .cie from the
    aim values, over the measured one."""
    from workflow.scanin_target import build_scanin_target
    build_scanin_target(run)
    measured = (run.dir / f"{PROJ}.cie").read_bytes()
    dlg._set_chart(run.measurement_ti3)
    dlg._printer_cb.setChecked(True)
    assert Path(dlg._ti3).suffix == ".ti2"
    assert (run.dir / f"{PROJ}.cie").read_bytes() == measured


def test_a_chart_without_scanner_files_gets_none_in_its_run(dlg, run):
    for p in run.dir.glob("*.c[hi][te]"):
        p.unlink()
    dlg._set_chart(run.measurement_ti3)
    assert not list(run.dir.glob("*.cht")) and not list(run.dir.glob("*.cie"))


def test_an_emptied_cache_is_built_again(dlg, run):
    import shutil
    dlg._set_chart(run.measurement_ti3)
    shutil.rmtree(run.cache_dir)
    cht, cie = dlg._files_for_page(dlg._pages[0], run.dir / PROJ)
    assert cht.is_file() and cie.is_file()


# ------------------------------------------------ 4. the target bar's run
def test_the_chart_is_filled_in_from_the_bars_run(dlg, run):
    dlg.use_bar_run(run)
    assert Path(dlg._ti3_field.text()) == run.measurement_ti3
    assert dlg._layout is not None and dlg._chart_reject_reason is None


def test_the_printer_scenario_fills_in_the_ti2(dlg, run):
    dlg._printer_cb.setChecked(True)
    dlg.use_bar_run(run)
    assert Path(dlg._ti3_field.text()) == run.chart_ti2


def test_no_run_changes_nothing(dlg):
    dlg.use_bar_run(None)
    assert dlg._ti3_field.text() == "" and dlg._layout is None
    assert dlg._bar_run_dir is None


def test_a_run_the_window_cannot_read_leaves_it_empty_and_quiet(dlg, run):
    run.chart_channels_json.unlink()
    log_before = dlg._log.toPlainText()
    dlg.use_bar_run(run)
    assert dlg._ti3_field.text() == "" and dlg._layout is None
    assert dlg._log.toPlainText() == log_before
    # the dialogs still start in the run
    assert dlg._chart_start_dir() == run.dir


def test_a_run_with_no_measurement_fills_nothing_in_scanner_mode(dlg, run):
    run.measurement_ti3.unlink()
    dlg.use_bar_run(run)
    assert dlg._ti3_field.text() == ""


def test_the_dialogs_start_in_the_run_and_the_last_scan_folder(dlg, run,
                                                                 tmp_path):
    dlg.use_bar_run(run)
    assert dlg._chart_start_dir() == run.dir
    assert dlg._scan_start_dir() == run.dir
    scans = tmp_path / "my scans"
    scans.mkdir()
    scan = scans / "page1.tif"
    scan.write_bytes((run.dir / f"{PROJ}_01.tif").read_bytes())
    dlg._use_scan(str(scan))
    assert dlg._scan_start_dir() == scans
    # remembered per run: another window on the same run starts there too
    from ui.dialogs.scanin_dialog import ScannerProfileDialog
    other = ScannerProfileDialog(_Runner(), dlg._settings)
    try:
        other.use_bar_run(run)
        assert other._scan_start_dir() == scans
    finally:
        other.deleteLater()


def test_the_main_window_offers_no_run_without_a_project():
    """`scanner_bar_run` asks `has_project`, which never invents a project."""
    import inspect
    from ui.main_window import MainWindow
    src = inspect.getsource(MainWindow.scanner_bar_run)
    assert "has_project()" in src and "is_calibration()" in src


# ------------------------------------- 6. no explanation under the controls
_MOVED = (
    "The usual choice. Scans and photos open looking right.",
    "For measuring, not for looking at, and the printer scenario below uses it.",
    "No spectrophotometer needed. It uses the profile from the scenario above.",
    "Drag the four corners onto the target's patch area",
    "Drag inside the grid to move it",
    "one scan per page",
)


def test_no_explanation_lines_are_left_under_the_controls(dlg, run):
    from PyQt6.QtWidgets import QLabel
    dlg.show()
    dlg.use_bar_run(run)
    shown = [lbl.text() for lbl in dlg.findChildren(QLabel)
             if lbl.isVisibleTo(dlg)]
    for text in _MOVED:
        hit = [t for t in shown if text in t]
        assert not hit, f"still under a control: {hit[0][:80]!r}"
    assert dlg._scenario_glosses == []
    # status lines stay
    assert "240" in dlg._chart_note.text()
    assert dlg._page_hint.text() == "Scans: 0 of 3 pages"
    dlg.hide()


def test_the_moved_text_is_behind_an_info_button(dlg):
    from ui.tooltip_button import TooltipButton
    bodies = {t._title: t._body for t in dlg.findChildren(TooltipButton)}
    grid = bodies.get("Placing the grid", "")
    assert "Drag the four corners onto the target's patch area" in grid
    assert "Drag inside the grid to move it" in grid
    assert "one scan or photo of every page" in bodies.get("Page", "")
    usage = bodies.get("Usage scenario", "")
    for _k, _label, _short, full in dlg._scenarios():
        assert full in usage


# -------------------------------------- 5. the target tool's closing line
def test_the_target_tool_no_longer_reads_like_a_required_step():
    import inspect
    from ui.dialogs import scanin_target_dialog as T
    src = inspect.getsource(T.ScaninTargetDialog._report)
    assert "then use 'Build" not in src
    assert "WHEN_YOU_NEED_THESE_FILES" in src
    assert T.ScaninTargetDialog.HELP.startswith(T.WHEN_YOU_NEED_THESE_FILES)
    assert "—" not in T.WHEN_YOU_NEED_THESE_FILES
