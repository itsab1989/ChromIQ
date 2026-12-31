"""4.3.144: after the USB cable was out, Retry failed every time (a real i1Studio, 31 Dec 2026).

The reader keeps the USB connection it opened at its start, so nothing it does after a Retry can
work. The window says so, and its main button is the one that helps: Save and stop, then
Continue Measurement. What every button sends is unchanged."""
from __future__ import annotations

import json

import pytest

from tests.test_4416_226_comm import (  # noqa: F401 - fixtures
    DISCONNECT_EVENT, TIMEOUT_EVENT, qapp, settings, tab,
)

COMS = "Strip read failed due to communication problem"


def _open(tab, monkeypatch, reason=COMS, *, press=None):
    from PyQt6.QtWidgets import QDialog, QLabel, QPushButton
    seen, sent = {}, []
    monkeypatch.setattr(tab._manager, "send_key", sent.append)

    def run(dlg):
        buttons = dlg.findChildren(QPushButton)
        seen["text"] = " ".join(w.text() for w in dlg.findChildren(QLabel))
        seen["primary"] = [b.text() for b in buttons if b.objectName() == "primary"]
        seen["default"] = [b.text() for b in buttons if b.isDefault()]
        if press:
            next(b for b in buttons if b.text() == press).click()
        return dlg.result()
    monkeypatch.setattr(QDialog, "exec", run)
    tab._on_strip_error(reason, False)
    return seen, sent


@pytest.mark.parametrize("engine", [True, False])
def test_save_and_stop_is_the_main_button(tab, monkeypatch, engine):
    monkeypatch.setattr(type(tab._manager), "engine_active", property(lambda self: engine))
    seen, _ = _open(tab, monkeypatch)
    assert "The instrument lost communication with the computer" in seen["text"]
    assert "it usually fails" in seen["text"]
    # only the engine has the readings on disk already: chartread's window promises nothing
    assert ("goes on where you stopped" in seen["text"]) == engine
    assert ("It is not certain that the readings" in seen["text"]) == (not engine)
    (primary,) = seen["primary"]
    (default,) = seen["default"]
    assert primary == default and primary.startswith("Save")
    assert primary in seen["text"]                         # the text names the button as it is


def test_a_timeout_and_a_misread_keep_retry(tab, monkeypatch):
    for event, reason in ((None, "Too many patches"), (TIMEOUT_EVENT, COMS)):
        if event:
            tab._manager._handle_engine_line(json.dumps(event), lambda _l: None)
        seen, _ = _open(tab, monkeypatch, reason)
        assert seen["primary"] == ["Retry"]


def test_retry_still_sends_what_it_sent(tab, monkeypatch):
    monkeypatch.setattr(tab, "_arm_key_watchdog", lambda: None)
    assert _open(tab, monkeypatch, press="Retry")[1] == ["\r"]


def test_a_pulled_cable_is_not_called_a_timeout():
    from workflow.measure_manager import coms_failure_is_timeout
    assert coms_failure_is_timeout(TIMEOUT_EVENT) and not coms_failure_is_timeout(DISCONNECT_EVENT)
