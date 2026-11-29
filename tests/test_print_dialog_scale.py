"""Open item 73 (4.3.73): the macOS print dialog closed with a setting that
would print the chart at anything but 100 % is refused before anything is
sent (``workflow.print_dialog_scale``, M-PRINT-DIALOG-SCALED).

Every dialog state here is PLANTED: plain dictionaries, or a bare
``NSPrintInfo`` that is never shown and never handed to a print operation.
No test here opens the print dialog, builds an ``NSPrintOperation`` or calls
lp / lpr; the tab's ``print_frames`` is replaced by a fake that raises.
"""
from __future__ import annotations

import inspect
import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QSettings                        # noqa: E402
from PyQt6.QtWidgets import QApplication, QMessageBox     # noqa: E402

from workflow import measurement_messages as MM           # noqa: E402
from workflow import print_dialog_scale as S              # noqa: E402

A4 = (595.28, 841.89)
PPD = ('*PaperDimension A4/A4: "595 842"\n'
       '*PaperDimension Letter/US Letter: "612 792"\n')


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def kinds(faults):
    return [f for f, _ in faults]


# ---- the decision, on planted dialog states --------------------------------
def test_the_dialog_as_chromiq_opens_it_is_100_percent():
    assert S.scale_faults(1.0, {}, A4, PPD) == []
    # what a dialog left alone carries: not a fault
    assert S.scale_faults(1.0, {S.KEY_MAPPING_TYPE: 1, S.KEY_NUP: False,
                                S.KEY_ROWS: 1, S.KEY_COLUMNS: 1,
                                S.KEY_FIT_TO_PAGE: "false",
                                "print-scaling": "auto", "number-up": 1,
                                "Duplex": "None"}, A4, PPD) == []


@pytest.mark.parametrize("scaling,percent", [(0.93, "93"), (1.5, "150"),
                                             (0.995, "99.5")])
def test_a_scale_other_than_100_is_refused(scaling, percent):
    assert S.scale_faults(scaling, {}, A4, PPD) == [(S.FAULT_SCALE, {"percent": percent})]


def test_a_scale_within_rounding_of_100_is_100():
    assert S.scale_faults(1.004, {}, A4, PPD) == []


def test_scale_to_fit_paper_size_onto_another_paper_is_refused():
    st = {S.KEY_MAPPING_TYPE: 2, S.KEY_MAPPING_MEDIA: "Letter"}
    assert kinds(S.scale_faults(1.0, st, A4, PPD)) == [S.FAULT_SCALE_TO_FIT_PAPER]


def test_scale_to_fit_onto_the_charts_own_paper_changes_nothing_and_prints():
    """A WRONG FIX WOULD BLOCK A CORRECT PRINT: ticked with the very paper the
    chart is formatted for, the dialog scales nothing."""
    for media in ("A4", "a4", "iso_a4_210x297mm"):
        st = {S.KEY_MAPPING_TYPE: 2, S.KEY_MAPPING_MEDIA: media}
        assert S.scale_faults(1.0, st, A4, PPD) == [], media
    # turned the other way round it is the same paper
    st = {S.KEY_MAPPING_TYPE: "2", S.KEY_MAPPING_MEDIA: "A4"}
    assert S.scale_faults(1.0, st, (A4[1], A4[0]), PPD) == []


def test_scale_to_fit_onto_a_paper_that_cannot_be_told_is_refused():
    st = {S.KEY_MAPPING_TYPE: 2, S.KEY_MAPPING_MEDIA: "SomethingOdd"}
    assert kinds(S.scale_faults(1.0, st, A4, PPD)) == [S.FAULT_SCALE_TO_FIT_PAPER]
    assert kinds(S.scale_faults(1.0, {S.KEY_MAPPING_TYPE: 2}, A4, None)) == [
        S.FAULT_SCALE_TO_FIT_PAPER]


@pytest.mark.parametrize("rows,cols,n", [(1, 2, 2), (2, 2, 4), (4, 4, 16)])
def test_several_pages_per_sheet_is_refused(rows, cols, n):
    st = {S.KEY_NUP: True, S.KEY_ROWS: rows, S.KEY_COLUMNS: cols}
    assert S.scale_faults(1.0, st, A4, PPD) == [(S.FAULT_PAGES_PER_SHEET, {"n": n})]


def test_the_underscore_spelling_of_the_keys_is_read_too():
    st = {"com_apple_print_PageToPaperMappingType": 2,
          "com_apple_print_PageToPaperMappingMediaName": "Letter",
          "com_apple_print_PrintSettings_PMLayoutNUp": True,
          "com_apple_print_PrintSettings_PMLayoutRows": 2,
          "com_apple_print_PrintSettings_PMLayoutColumns": 2}
    assert kinds(S.scale_faults(1.0, st, A4, PPD)) == [
        S.FAULT_SCALE_TO_FIT_PAPER, S.FAULT_PAGES_PER_SHEET]


def test_rows_left_over_with_n_up_switched_off_are_not_a_fault():
    st = {S.KEY_NUP: False, S.KEY_ROWS: 2, S.KEY_COLUMNS: 2}
    assert S.scale_faults(1.0, st, A4, PPD) == []


def test_a_preset_carrying_cups_options_is_refused():
    assert kinds(S.scale_faults(1.0, {"number-up": "4"}, A4, PPD)) == [
        S.FAULT_PAGES_PER_SHEET]
    assert kinds(S.scale_faults(1.0, {"fit-to-page": "true"}, A4, PPD)) == [
        S.FAULT_FIT_TO_PAGE]
    for v in ("fit", "fill"):
        assert kinds(S.scale_faults(1.0, {"print-scaling": v}, A4, PPD)) == [
            S.FAULT_FIT_TO_PAGE]
    assert S.scale_faults(1.0, {"scaling": "80"}, A4, PPD) == [
        (S.FAULT_SCALE, {"percent": "80"})]
    assert S.scale_faults(1.0, {"natural-scaling": "100"}, A4, PPD) == []


def test_every_fault_at_once_is_named_once_each():
    st = {S.KEY_MAPPING_TYPE: 2, S.KEY_MAPPING_MEDIA: "Letter", S.KEY_NUP: True,
          S.KEY_ROWS: 1, S.KEY_COLUMNS: 2, S.KEY_FIT_TO_PAGE: "true",
          "scaling": "50"}
    assert kinds(S.scale_faults(0.5, st, A4, PPD)) == [
        S.FAULT_SCALE, S.FAULT_SCALE_TO_FIT_PAPER, S.FAULT_PAGES_PER_SHEET,
        S.FAULT_FIT_TO_PAGE]


# ---- a real NSPrintInfo, never shown and never printed -----------------------
@pytest.mark.skipif(sys.platform != "darwin", reason="macOS print info")
def test_the_values_are_read_from_a_real_print_info():
    """The dialog writes these into NSPrintInfo; planted here by hand on a
    print info that is never shown or handed to a print operation."""
    AppKit = pytest.importorskip("AppKit")
    Foundation = pytest.importorskip("Foundation")
    pi = AppKit.NSPrintInfo.alloc().init()
    pi.setPaperSize_(Foundation.NSMakeSize(*A4))
    pi.setScalingFactor_(1.0)
    assert S.faults_of_print_info(pi, PPD) == []
    pi.setScalingFactor_(0.9)
    pi.printSettings()[S.KEY_MAPPING_TYPE] = 2
    pi.printSettings()[S.KEY_MAPPING_MEDIA] = "Letter"
    pi.printSettings()[S.KEY_NUP] = True
    pi.printSettings()[S.KEY_ROWS] = 2
    pi.printSettings()[S.KEY_COLUMNS] = 1
    # the proxy hands the keys back with their dots as underscores
    assert "com_apple_print_PageToPaperMappingType" in dict(pi.printSettings())
    assert S.faults_of_print_info(pi, PPD) == [
        (S.FAULT_SCALE, {"percent": "90"}), (S.FAULT_SCALE_TO_FIT_PAPER, {}),
        (S.FAULT_PAGES_PER_SHEET, {"n": 2})]


def test_a_print_info_that_cannot_be_read_is_no_fault():
    class Broken:
        def scalingFactor(self):
            raise RuntimeError

        def printSettings(self):
            raise RuntimeError

        def paperSize(self):
            raise RuntimeError
    assert S.faults_of_print_info(Broken()) == []


# ---- where print_frames asks -------------------------------------------------
def test_print_frames_checks_after_the_dialog_and_before_either_sender():
    """MUTATION: take the check out, or move it before the dialog or after a
    sender, and this goes red."""
    from workflow import native_print_macos as npm
    src = inspect.getsource(npm.print_frames)
    check = src.index("faults_of_print_info(print_info")
    assert src.index("panel.runModalWithPrintInfo_(print_info)") < check
    assert check < src.index("_print_device_rgb_postscript(print_info")
    assert check < src.index("printOperationWithView_printInfo_")
    assert check < src.index("_lock_no_color_management(print_info, after_dialog=True)")
    assert "raise ChartWouldBeScaled(_scaled)" in src[check:check + 200]


# ---- the window ----------------------------------------------------------------
def test_the_window_names_each_setting_to_change():
    faults = [(S.FAULT_SCALE, {"percent": "93"}), (S.FAULT_PAGES_PER_SHEET, {"n": 4})]
    title, body = MM.M_PRINT_DIALOG_SCALED.render(
        count=2, changes=S.changes_text(faults))
    assert title == "The print dialog would change the size of the chart"
    assert "These settings" in body
    assert "• Scale is set to 93 %. Set it to 100 %." in body
    assert "• Under Layout, “Pages per Sheet” is set to 4. Set it to 1." in body
    assert "Nothing was printed." in body
    _t, one = MM.M_PRINT_DIALOG_SCALED.render(
        count=1, changes=S.changes_text([(S.FAULT_SCALE_TO_FIT_PAPER, {})]))
    assert "This setting" in one and "These settings" not in one
    assert "—" not in body + one


def test_the_window_is_translated(monkeypatch):
    from core import i18n
    i18n.set_language("de")
    try:
        title, body = MM.M_PRINT_DIALOG_SCALED.render(
            count=1, changes=S.changes_text([(S.FAULT_SCALE, {"percent": "93"})]))
        assert title == "Der Druckdialog würde die Größe des Charts ändern"
        assert "„Skalieren“ steht auf 93 %" in body
    finally:
        i18n.set_language("en")


# ---- the tab: refused, nothing sent, no print record ---------------------------
def test_the_tab_shows_the_refusal_and_records_no_print(qapp, tmp_path, monkeypatch):
    from core.file_manager import FileManager, Project
    from core.measurement_target import RUN_TYPE_PROFILING
    from core.settings import AppSettings
    from ui.measurement_target_bar import MeasurementTargetController
    from ui.tabs import tab_print as tp
    from workflow import native_print_macos as npm

    monkeypatch.setattr(tp, "is_macos", lambda: True)
    monkeypatch.setattr("sys.platform", "darwin")
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    s.set("custom_output_path", str(tmp_path))
    s.set("use_native_print_dialog", True)
    fm = FileManager(s)
    Project.create(tmp_path / "P", "P").current_run().ensure_dir()
    fm.set_target_name("P")
    ctl = MeasurementTargetController(fm)
    ctl.set_profile_run("run1")
    ctl.set_run_type(RUN_TYPE_PROFILING)
    tab = tp.TabPrint(s)
    tab.set_target_controller(ctl)
    recorded = []
    tab._commit_print_record = lambda submitted: recorded.append(submitted)
    faults = [(S.FAULT_SCALE, {"percent": "93"}), (S.FAULT_SCALE_TO_FIT_PAPER, {})]

    def dialog_closed_scaled(pages, **kw):     # the faked print layer
        raise S.ChartWouldBeScaled(faults)
    monkeypatch.setattr(npm, "print_frames", dialog_closed_scaled)
    monkeypatch.setattr(npm, "_print_device_rgb_postscript",
                        lambda *a, **k: pytest.fail("a job was sent"))
    shown = []
    monkeypatch.setattr(tp.QMessageBox, "exec",
                        lambda box: shown.append((box.text(), box.informativeText())) or 0)
    tab._print_native([(tmp_path / "p.tif", 0)])
    assert recorded == [False]
    want = MM.M_PRINT_DIALOG_SCALED.render(count=2, changes=S.changes_text(faults))
    assert shown == [want]
