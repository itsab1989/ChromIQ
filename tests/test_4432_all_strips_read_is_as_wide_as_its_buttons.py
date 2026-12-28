"""The "All Strips Read" window is never narrower than its row of buttons.

Qt opens a window at two thirds of the screen at most, and a minimum width set
by hand switches the layout's own minimum off. In Ukrainian the green button
was cut at the window's edge; on a small screen it was so in every language.

Run with the app's button font (`ButtonFontFilter`, as `main()` installs it)
and without: which of the two a worker has otherwise depends on the test files
it ran before. A button may be narrower than Qt's recommended size, never
narrower than its label as it is painted.
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QTimer
from PyQt6.QtGui import QFont, QFontMetrics
from PyQt6.QtWidgets import QApplication, QPushButton

from tests.test_measure_averaging import tab  # noqa: F401 (the fixture)


@pytest.fixture(params=[True, False], ids=["app font", "plain font"])
def button_font(request):
    """The app-wide filter as asked for here, and afterwards as it was."""
    from ui.widgets import ButtonFontFilter
    app = QApplication.instance()
    old = getattr(app, "_test_btn_filter", None)
    if old is not None:
        app.removeEventFilter(old)
    mine = ButtonFontFilter(app) if request.param else None
    if mine is not None:
        app.installEventFilter(mine)
    yield request.param
    if mine is not None:
        app.removeEventFilter(mine)
        mine.deleteLater()
    if old is not None:
        app.installEventFilter(old)


def _painted(b: QPushButton) -> int:
    """The width of the label as the button paints it."""
    text = b.text().replace("&&", "\0").replace("&", "").replace("\0", "&")
    if b.font().capitalization() == QFont.Capitalization.AllUppercase:
        text = text.upper()
    return QFontMetrics(b.font()).horizontalAdvance(text)


@pytest.mark.parametrize("reads", [1, 3])
def test_every_button_is_inside_the_window(tab, tmp_path, monkeypatch, reads,  # noqa: F811
                                           button_font):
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
                         b.width(), _painted(b))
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
