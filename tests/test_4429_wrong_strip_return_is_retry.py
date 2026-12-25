# SPDX-License-Identifier: AGPL-3.0-or-later
"""4.3.129: in "Wrong Strip Read" the filled button is Retry, and Return and
Space press it. Filing the reading under the strip asked for needs a click on
Use Anyway."""
from __future__ import annotations

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QPushButton, QWidget

from core.i18n import tr
from ui.tabs.tab_measure import TabMeasure


class _Tab(QWidget):
    """Only what the window needs, with the real method on it."""
    GIVE_UP_PENDING = TabMeasure.GIVE_UP_PENDING
    END_SAVE = TabMeasure.END_SAVE
    _on_wrong_strip = TabMeasure._on_wrong_strip

    def __init__(self, act):
        super().__init__()
        self._act, self.sent = act, []

    def _cue_window(self, _):
        pass

    def _exec_measurement_window(self, dlg):
        dlg.show()
        self._act(dlg)
        dlg.close()

    def _resolve_give_up(self, choice):
        return choice

    def _send_failure_choice(self, choice):
        self.sent.append(choice)

    def _arm_key_watchdog(self):
        pass


def _button(dlg, text):
    return next(b for b in dlg.findChildren(QPushButton) if b.text() == tr(text))


def _ask(qapp, act):
    tab = _Tab(act)
    tab._on_wrong_strip("O", "B")
    tab.deleteLater()
    return tab.sent


@pytest.mark.parametrize("key", [Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space])
def test_the_key_reads_the_strip_again(qapp, key):
    assert _ask(qapp, lambda d: QTest.keyClick(d.focusWidget() or d, key)) == [" "]


def test_only_retry_is_filled_and_default(qapp):
    seen = {}

    def look(dlg):
        for name in ("Use Anyway", "Retry", "Give Up"):
            b = _button(dlg, name)
            seen[name] = (b.objectName() == "primary", b.isDefault())

    _ask(qapp, look)
    assert seen == {"Use Anyway": (False, False), "Retry": (True, True), "Give Up": (False, False)}


def test_use_anyway_still_files_the_reading(qapp):
    assert _ask(qapp, lambda d: _button(d, "Use Anyway").click()) == ["\r"]
