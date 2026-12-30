"""4.3.138: what the black and white mode Beta and the small points of the same
version only do together. Each came from a branch of its own."""
import os
import types

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtWidgets import QApplication, QPushButton, QWidget  # noqa: E402

from workflow import measurement_messages as M  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.mark.parametrize("message, waits", [
    (M.M_BW_NO_VERIFICATION, True), (M.M_VERIFY_NO_PROFILE, True),
    (M.M_VERIFY_NO_CHART, False), (None, False)])
def test_start_refuses_a_black_and_white_run_before_any_question(message, waits):
    from ui.tabs.tab_measure import TabMeasure
    tab = types.SimpleNamespace(_verification_guard=lambda: message)
    assert TabMeasure._verification_waits_for_a_profile(tab) is waits


def test_print_chart_does_not_promise_such_a_run_a_colour_profile(monkeypatch):
    from ui import bw_profile
    from ui.tabs.tab_print import TabPrint
    tab = types.SimpleNamespace(_profiles_in_other_runs=lambda _run: [])
    monkeypatch.setattr(bw_profile, "run_is_bw", lambda _run: True)
    text = TabPrint._no_profile_notice(tab, object())
    title, body = M.M_BW_NO_VERIFICATION.render()
    assert title in text and body.split("\n")[0] in text
    monkeypatch.setattr(bw_profile, "run_is_bw", lambda _run: False)
    assert title not in TabPrint._no_profile_notice(tab, object())


def test_the_folder_beside_a_text_follows_a_new_look(qapp, monkeypatch):
    from ui import theme
    from ui.widgets import apply_themed_icons, set_folder_icon_beside_text
    look = {"mode": "dark"}
    monkeypatch.setattr(theme, "active_mode", lambda *_a: look["mode"])
    root = QWidget()
    btn = QPushButton("Add images…", root)
    set_folder_icon_beside_text(btn, "folder_print")
    size = btn.iconSize()

    def shot():
        return btn.icon().pixmap(size).toImage()
    dark = shot()
    look["mode"] = "neutral"
    apply_themed_icons(root)
    assert shot() != dark
    assert btn.iconSize() == size
    look["mode"] = "dark"
    apply_themed_icons(root)
    assert shot() == dark
