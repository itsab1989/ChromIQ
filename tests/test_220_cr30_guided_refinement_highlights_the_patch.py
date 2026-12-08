"""Issue 220 (jiatao99, 4.3.97, CR30): in a refinement the patch to read was
not highlighted. "the log says it needs to measure square xxx, nothing is
highlighted"; he had to click the patch himself.

Guided refinement patch by patch (#211) takes the reader to each patch Check &
Refine listed, and every one of them is already measured. The CR30 bridge
(`workflow/cr30/measure_bridge.py`) arms a reader for a measured patch only
when the user ASKED for it, which it learns from `note_goto` before a jump
goes out. The guide's jumps did not reach `note_goto`: `_guided_patch_at` sent
a plain `goto_patch` while every other patch goto the manager sends goes
through `_goto_patch_noting`. So the guided patch arrived as a measured patch
merely passed over: no reader, and the tab, which asks `armed_for` before it
highlights, drew nothing. The patch the reader OPENS on had the same fault
with no goto at all, so the guide now marks its arrival (`guided`).

Nothing a reading sends changes: a guided patch is read exactly as a clicked
one is (one read, one value), and a patch merely passed over is still skipped
as before.
"""
from __future__ import annotations

import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest                                                   # noqa: E402
from PyQt6.QtCore import QRect                                  # noqa: E402

from tests.test_cr30_measure_bridge import Harness              # noqa: E402
from workflow.measure_manager import MeasureManager             # noqa: E402


class _Runner:
    is_running = True

    def __init__(self):
        self.sent: list = []

    def write_stdin(self, data):
        self.sent.append(data)


def _wire(manager, h: Harness):
    """The tab's wiring, without the tab: spot prompts go to the bridge, and
    the manager tells the bridge about a goto before it sends it."""
    manager.patch_ready.connect(h.bridge.on_patch_ready)
    manager.set_before_goto_patch(h.bridge.note_goto)


def _guided_session(targets, h: Harness):
    m = MeasureManager(_Runner())
    m._engine_active = True
    m._spot_mode = True
    m._is_resume = True
    m._chart_was_complete = True
    m.set_guided_patches(targets)
    _wire(m, h)
    lines: list = []

    def feed(*evs):
        for ev in evs:
            m._handle_engine_line(json.dumps(ev), lines.append)
            h.settle()
    return m, feed, lines


def _ready(loc, all_done=True):
    """A refinement: the chart is complete, so every prompt says so."""
    return {"event": "spot_ready", "id": "1", "loc": loc, "read": True,
            "all_done": all_done}


def _read(loc):
    return {"event": "patch_read", "id": "1", "loc": loc}


def test_the_guided_patch_is_armed_after_the_guide_jumps_to_it():
    h = Harness()
    h.gate.clear()                      # the operator has not pressed yet
    try:
        m, feed, lines = _guided_session(["A2", "B3"], h)
        feed(_ready("A1"))              # the reader opens on the first patch
        assert not h.bridge.armed_for("A1"), (
            "the patch the guide is leaving was armed")
        feed(_ready("A2"))              # the guide's jump lands
        assert "please read it now" in "\n".join(lines)
        assert h.bridge.armed_for("A2"), (
            "issue 220: the log says read patch A2, and no reader is armed for "
            "it, so the preview highlights nothing and the button does nothing")
        assert {"cmd": "next_unread"} not in h.sent, (
            "the bridge moved the reader away from the guided patch")
    finally:
        h.gate.set()
        h.bridge.stop()
        h.settle()


def test_every_guided_patch_is_armed_in_turn_and_read_once():
    h = Harness()
    m, feed, _lines = _guided_session(["A2", "B3"], h)
    feed(_ready("A1"), _ready("A2"))
    assert h.sent == [{"cmd": "value",
                       "xyz": "10.000000 20.000000 30.000000"}], (
        "the guided patch A2 was not read exactly once")
    h.gate.clear()
    try:
        # read; the engine steps on to A3 by itself, the guide jumps to B3
        feed(_read("A2"), _ready("A3"))
        assert not h.bridge.armed_for("A3"), (
            "the patch the engine stepped to was armed while the guide jumps")
        feed(_ready("B3"))
        assert h.bridge.armed_for("B3")
        assert {"cmd": "next_unread"} not in h.sent
    finally:
        h.gate.set()
        h.bridge.stop()
        h.settle()


def test_the_patch_the_reader_opens_on_is_armed_when_it_is_listed():
    """No goto is sent when the first listed patch is where the reader starts,
    so the guide marks the prompt itself."""
    h = Harness()
    h.gate.clear()
    try:
        m, feed, _lines = _guided_session(["A1", "B3"], h)
        feed(_ready("A1"))
        assert h.bridge.armed_for("A1"), (
            "the first listed patch, where the reader opens, was never armed")
    finally:
        h.gate.set()
        h.bridge.stop()
        h.settle()


def test_without_the_guide_a_measured_patch_passed_over_is_still_skipped():
    """A GUARD (it passes on master too): the rule `test_cr30_can_re_read_a_patch.py` pins, through the manager:
    an ordinary resume does not re-measure what is done."""
    h = Harness()
    m = MeasureManager(_Runner())
    m._engine_active = True
    m._spot_mode = True
    m._is_resume = True
    _wire(m, h)
    m._handle_engine_line(json.dumps(_ready("A17", all_done=False)),
                          lambda _s: None)
    h.settle()
    assert h.read_calls == []
    assert h.sent == [{"cmd": "next_unread"}]


def test_a_guided_mark_never_overrides_a_jump_in_flight():
    """A GUARD (it passes on master too): the user clicked another patch: the guided prompt for the old one
    belongs to the patch being left (B.4)."""
    h = Harness()
    h.bridge.note_goto("C5")
    h.bridge.on_patch_ready({"loc": "A2", "read": True, "all_done": True,
                             "guided": True})
    h.settle()
    assert h.read_calls == [] and h.sent == []


def test_a_refused_guided_jump_does_not_leave_the_bridge_waiting():
    """Review of the fix: the guide's jump is now announced to the bridge, so
    a jump the engine REFUSES (``patch_not_found``, a listed patch the chart
    does not have) must be withdrawn too. Otherwise every later prompt counts
    as "the patch being left" and, on a chart with unread patches, the next
    one is never armed or highlighted."""
    h = Harness()
    h.gate.clear()
    try:
        m, feed, _lines = _guided_session(["Q99"], h)
        m._chart_was_complete = False
        m.set_goto_patch_refused(h.bridge.goto_refused)
        feed(_ready("A1", all_done=False) | {"read": False})
        assert h.bridge.navigating, "the guide's jump was not announced"
        feed({"event": "error", "kind": "patch_not_found", "detail": "Q99"},
             _ready("A1", all_done=False) | {"read": False})
        assert h.bridge.armed_for("A1"), (
            "after the engine refused the jump to Q99 the bridge still waited "
            "for it, so the unread patch A1 was never armed")
    finally:
        h.gate.set()
        h.bridge.stop()
        h.settle()


def test_a_refused_jump_to_another_patch_changes_nothing():
    h = Harness()
    h.bridge.note_goto("C5")
    h.bridge.goto_refused("Q99")
    assert h.bridge.navigating


# --- the tab: the highlight follows the armed reader ---------------------

@pytest.fixture
def tab(tmp_path):
    from PyQt6.QtCore import QSettings
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from ui.tabs.tab_measure import TabMeasure
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    s.set("custom_output_path", str(tmp_path / "out"))
    s.set("chartread_engine", "chromiq")
    return TabMeasure(ArgyllRunner(s), s)


def test_the_measure_tab_highlights_the_guided_patch(tab, monkeypatch):
    h = Harness()
    h.gate.clear()
    m = tab._manager
    sent: list = []
    monkeypatch.setattr(m, "send_command", lambda cmd: sent.append(cmd))
    m._engine_active = True
    m._spot_mode = True
    m._is_resume = True
    m._chart_was_complete = True
    m.set_guided_patches(["A2"])
    tab._cr30_bridge = h.bridge
    assert m._goto_patch_refused is not None, (
        "the tab does not tell the bridge about a refused jump")
    boxes = {"A1": QRect(0, 0, 10, 10), "A2": QRect(10, 0, 10, 10)}
    monkeypatch.setattr(tab, "_locate_patch",
                        lambda loc: (0, boxes[loc]) if loc in boxes
                        else (-1, None))
    try:
        for ev in (_ready("A1"), _ready("A2")):
            m._handle_engine_line(json.dumps(ev), lambda _s: None)
            h.settle()
        assert {"cmd": "goto", "patch": "A2"} in sent
        assert tab._preview._active_patch_box == boxes["A2"], (
            "issue 220: the patch to read again is not highlighted")
    finally:
        h.gate.set()
        h.bridge.stop()
        h.settle()
        tab._cr30_bridge = None
