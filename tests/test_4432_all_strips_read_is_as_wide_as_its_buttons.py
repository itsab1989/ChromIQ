"""The "All Strips Read" window is never narrower than its row of buttons.

Qt opens a window at two thirds of the screen at most, and a minimum width set
by hand switches the layout's own minimum off. In Ukrainian the green button
was cut at the window's edge; on a small screen it was so in every language.
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication, QPushButton

from tests.test_measure_averaging import tab  # noqa: F401 (the fixture)


@pytest.mark.parametrize("reads", [1, 3])
def test_every_button_is_inside_the_window(tab, tmp_path, monkeypatch, reads):  # noqa: F811
    run = tmp_path / "runs" / "run1"
    (run / "reads").mkdir(parents=True)
    for n in range(1, reads):
        (run / "reads" / f"read{n}.ti3").write_text("x", encoding="utf-8")
    tab._ti1_path = run / "P.ti2"
    tab._averaging_active = reads > 1
    monkeypatch.setattr(tab, "_arm_key_watchdog", lambda *a: None)
    monkeypatch.setattr(tab._manager, "send_key", lambda k: None)
    seen = []

    def look():
        dlg = QApplication.activeModalWidget()
        try:
            seen.extend((b.text(), b.geometry().right(), dlg.width(),
                         b.width(), b.sizeHint().width())
                        for b in dlg.findChildren(QPushButton)
                        if b.parent() is dlg)
        finally:
            dlg.reject()

    QTimer.singleShot(200, look)
    tab._show_all_stripes_averaging_dialog()
    assert len(seen) >= 3
    for text, right, window, has, needs in seen:
        assert right < window, (text, right, window)
        assert has >= needs, (text, has, needs)
