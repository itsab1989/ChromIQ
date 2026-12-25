"""Return presses the FILLED button in the averaging windows after a read.

Knut's standard for every window (K44, `ui/default_button.py`). With two or
more reads Return pressed "Use last read only", and the other reads were left
out, while "Average all reads & build" was the button drawn filled.
What Escape does is pinned as it was.
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QDialog, QPushButton

from tests.test_measure_averaging import tab  # noqa: F401 — the fixture


def _press(key):
    """Press *key* in the window that opens next; what was filled goes to the
    returned list."""
    filled = []

    def go():
        dlg = QApplication.activeModalWidget()
        assert isinstance(dlg, QDialog)
        filled.extend(b for b in dlg.findChildren(QPushButton)
                      if b.objectName() == "primary" and b.isDefault())
        filled[:] = [b.text() for b in filled]
        QTest.keyClick(dlg, key)
    QTimer.singleShot(200, go)
    return filled


def _after_all_strips(tab, tmp_path, monkeypatch, reads: int, key):
    run = tmp_path / "runs" / "run1"
    (run / "reads").mkdir(parents=True)
    for n in range(1, reads):
        (run / "reads" / f"read{n}.ti3").write_text("x",
                                                      encoding="utf-8")
    tab._ti1_path = run / "P.ti2"
    tab._averaging_active = reads > 1
    monkeypatch.setattr(tab, "_arm_key_watchdog", lambda *a: None)
    monkeypatch.setattr(tab._manager, "send_key", lambda k: None)
    tab._pending_avg_action = None
    filled = _press(key)
    tab._show_all_stripes_averaging_dialog()
    return filled, tab._pending_avg_action


@pytest.mark.parametrize("reads, wanted", [(1, "build"), (2, "average"),
                                           (3, "average")])
def test_all_strips_read(tab, tmp_path, monkeypatch, reads, wanted):  # noqa: F811
    filled, action = _after_all_strips(tab, tmp_path, monkeypatch, reads,
                                       Qt.Key.Key_Return)
    assert action == wanted
    assert len(filled) == 1


@pytest.mark.parametrize("reads, wanted", [(0, "continue"), (2, "average")])
def test_measurement_complete(tab, reads, wanted):  # noqa: F811
    filled = _press(Qt.Key.Key_Return)
    action, _method = tab._show_completion_dialog(
        Path("P.ti3"), [Path(f"read{n}.ti3") for n in range(reads)])
    assert action == wanted
    assert len(filled) == 1


def test_escape_is_unchanged(tab, tmp_path, monkeypatch):  # noqa: F811
    _filled, action = _after_all_strips(tab, tmp_path, monkeypatch, 2,
                                        Qt.Key.Key_Escape)
    assert action == "average"
