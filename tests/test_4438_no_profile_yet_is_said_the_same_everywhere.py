"""4.3.138: a verification run without a finished profile. START refuses to
measure it (approved, unchanged); Create Chart and Print Chart said otherwise,
and questions about the measurement came before the refusal."""
from __future__ import annotations

import inspect
from types import SimpleNamespace

import pytest

from ui.tabs import tab_print as P
from ui.tabs.tab_measure import TabMeasure
from workflow import measurement_messages as M

NOTICES = [P._CM_NOTICE_NO_PROFILE, P._CM_NOTICE_PROFILE_IN_ONE_OTHER_RUN,
           P._CM_NOTICE_PROFILE_IN_OTHER_RUNS]


def test_every_tab_promises_what_start_does():
    said = NOTICES + [M.M_VERIFY_CREATE_NO_PROFILE.render()[1]]
    for text in said:
        assert "raw and measure it" not in text
        assert "Measuring it waits until this run has a finished profile" in text
        assert "print the sheet again through it" in text.replace("\n", " ")
        assert "raw" in text and "have to wait" not in text
        assert "\u2014" not in text


def _stand_in(guard):
    seen = []
    t = SimpleNamespace(
        _fd9_live=False, _runner=SimpleNamespace(is_running=False),
        _verification_guard=lambda: guard,
        _show_verification_guard=lambda b: seen.append(b))
    t._verification_waits_for_a_profile = (
        lambda: TabMeasure._verification_waits_for_a_profile(t))
    return t, seen


def test_start_says_it_before_any_other_question(monkeypatch):
    from ui.tabs import tab_measure as T
    monkeypatch.setattr(T, "_fd9_ask", lambda *a: False)

    def asked(*a):
        raise AssertionError("a question came before the refusal")
    monkeypatch.setattr(T, "_verify_mode", asked)
    t, seen = _stand_in(M.M_VERIFY_NO_PROFILE)
    TabMeasure._on_start(t)
    assert seen == [M.M_VERIFY_NO_PROFILE]
    for other in (None, M.M_VERIFY_NO_CHART):      # those go on as before
        t, seen = _stand_in(other)
        with pytest.raises(AssertionError, match="a question"):
            TabMeasure._on_start(t)
        assert seen == []


def test_the_preparation_window_waits_for_the_profile():
    src = inspect.getsource(TabMeasure._verification_preflight_due)
    assert "self._verification_waits_for_a_profile()" in src


def test_a_profile_built_while_the_tab_is_open_asks_for_it_again():
    asked = []
    for shown in (True, False):
        t = SimpleNamespace(isVisible=lambda: shown,
                            _queue_verification_preflight=lambda: asked.append(shown))
        TabMeasure.a_profile_was_built(t, "a.icc", "a.ti3")
    assert asked == [True]
    from ui.main_window import MainWindow
    assert "self._tab_measure.a_profile_was_built" in inspect.getsource(MainWindow)
