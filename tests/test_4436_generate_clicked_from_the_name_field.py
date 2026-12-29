"""4.3.136: a new project name typed, then Generate Chart clicked with the mouse.

The press takes the focus from the field, and the rename window opens before
the button gets it. The release went to that window: the button stayed down
and no chart was made, although the project had been renamed.
"""
from __future__ import annotations

import pytest
from PyQt6.QtCore import QEvent, QPointF, Qt
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtWidgets import QApplication, QLabel

from tests.test_4436_a_rename_keeps_the_bars_chart import (  # noqa: F401
    NEW, PRJ, open_project)
from tests.test_4436_a_rename_takes_the_settings_along import told  # noqa: F401


@pytest.fixture
def click(open_project, qapp, qtbot, monkeypatch, told):              # noqa: F811
    from ui.tabs import tab_chart as T
    w, root = open_project("run 1")
    tc = w._tab_chart
    monkeypatch.setattr(w._file_mgr, "project_has_built_profile",
                        lambda _n: False)
    qtbot.waitUntil(tc._generate_btn.isEnabled, timeout=60000)
    generated = []
    tc._generate_btn.clicked.disconnect()
    tc._generate_btn.clicked.connect(lambda: generated.append(
        w._file_mgr.get_target_name()))

    def go(answer, button=None, release=False):
        button = button or tc._generate_btn
        monkeypatch.setattr(T, "TargetChangeDialog", type("D", (), {
            "__init__": lambda *_a, **_k: None, "exec": lambda _s: 1,
            "result_action": lambda _s: answer}))
        # what Qt says while the press takes the focus
        monkeypatch.setattr(QApplication, "focusWidget",
                            staticmethod(lambda: button))
        monkeypatch.setattr(QApplication, "mouseButtons", staticmethod(
            lambda: Qt.MouseButton.LeftButton))
        edit = tc._manual_target_name_edit
        edit.setText(NEW)
        tc._maybe_rename_on_edit(edit, QLabel())
        kinds = [QEvent.Type.MouseButtonPress]
        if release:
            kinds.append(QEvent.Type.MouseButtonRelease)
        for kind in kinds:
            at = QPointF(5, 5)
            left = Qt.MouseButton.LeftButton
            QApplication.sendEvent(button, QMouseEvent(
                kind, at, button.mapToGlobal(at), left, left,
                Qt.KeyboardModifier.NoModifier))
        assert button.isDown() is not release, "test setup"
        for _ in range(5):
            qapp.processEvents()
        assert not button.isDown()
        return generated
    return go, tc, root


def test_after_a_rename_the_click_makes_the_chart(click):
    from ui.tabs.tab_chart import TargetChangeAction as A
    go, _tc, root = click
    assert go(A.RENAME) == [NEW]
    assert (root.parent / NEW).is_dir()


@pytest.mark.parametrize("answer", ["KEEP", "CANCEL"])
def test_a_new_project_on_its_defaults_is_looked_at_first(click, answer):
    from ui.tabs.tab_chart import TargetChangeAction as A
    go, _tc, _root = click
    assert go(getattr(A, answer)) == []


def test_a_click_that_arrives_whole_is_not_doubled(click):
    from ui.tabs.tab_chart import TargetChangeAction as A
    go, _tc, _root = click
    assert go(A.RENAME, release=True) == [NEW]


def test_another_button_only_comes_up_again(click):
    from ui.tabs.tab_chart import TargetChangeAction as A
    go, tc, _root = click
    assert go(A.RENAME, button=tc._manual_btn) == []
