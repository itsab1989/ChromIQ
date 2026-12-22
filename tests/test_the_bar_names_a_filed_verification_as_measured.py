"""Once a verification is saved, the bar's date no longer says "no measurement
yet" (4.3.120, seen on screen at the i1iO table and by hand).

The bar was filled when Start made the dated folder, which was empty then, and
nothing filled it again: a verification does not emit `measure_finished`.
"""
from __future__ import annotations

import inspect
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication  # noqa: E402

from tests.test_182_a_a_verification_writes_its_automatic_report import (  # noqa: E402
    _guided_ending, _measurement, _setup)
from ui.measurement_target_bar import MeasurementTargetBar  # noqa: E402

UNREAD = "no measurement yet"


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def _entry(bar, vid):
    box = bar._verify_combo
    return box.itemText(box.findData(vid))


def _with_a_bar(tmp_path, qapp):
    s, fm, ctl, run, tab = _setup(tmp_path, qapp, tick=False)
    v = run.new_verification()
    v.ensure_dir()
    ctl.set_verification_id(v.id)
    bar = MeasurementTargetBar(ctl, show_verification=True)
    tab.verification_filed.connect(bar.refresh)     # as MainWindow does
    bar.refresh()
    assert UNREAD in _entry(bar, v.id)
    return ctl, run, tab, bar, v


def test_a_measured_verification(tmp_path, qapp, monkeypatch):
    ctl, run, tab, bar, v = _with_a_bar(tmp_path, qapp)
    try:
        # Read in the saved window's place: the bar is right WHILE it is open.
        said = []
        monkeypatch.setattr(tab, "_ask_how_printed",
                            lambda ti3: said.append(_entry(bar, v.id)))
        _guided_ending(tab, run, monkeypatch, saved=[])
        assert v.measurement_ti3.is_file()
        assert UNREAD not in _entry(bar, v.id)
        assert all(UNREAD not in t for t in said)
        assert ctl.target.verification_id == v.id, "the selection moved"
    finally:
        bar.deleteLater()
        tab.deleteLater()


def test_an_imported_verification(tmp_path, qapp, monkeypatch):
    ctl, run, tab, bar, v = _with_a_bar(tmp_path, qapp)
    try:
        tab._switch_mode("import")
        tab._import_path = _measurement(tmp_path)
        monkeypatch.setattr(tab, "_show_import_done", lambda *a: None)
        monkeypatch.setattr(tab, "_ask_how_printed", lambda ti3: None)
        tab._on_import_measurement()
        assert v.measurement_ti3.is_file()
        assert UNREAD not in _entry(bar, v.id)
    finally:
        bar.deleteLater()
        tab.deleteLater()


def test_the_main_window_listens():
    from ui.main_window import MainWindow
    assert ("verification_filed.connect(self._refresh_target_bar)"
            in inspect.getsource(MainWindow))
