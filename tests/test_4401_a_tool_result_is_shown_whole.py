"""A result a tool window shows AFTER it opened is shown whole (4.3.101, bug 2
of 2026-12-10).

Tools > "Verify a profile (independent check)" opened around an EMPTY verdict
line and pinned that height. The verdict that came back is three paragraphs
("Verdict: Good", "Average ΔE ... | Peak ΔE ...", a sentence), and at the
window's own size only two half-lines of it showed: the issue 221 how-to had
to make the window 260 pt taller to photograph it. Driven on screen on 4.3.100:
the verdict needed 96 px and got 34.

What is asked here is what a person sees: after the run, every pixel the
verdict's text needs lies inside the window, and inside the scroll area's
visible part where the window scrolls. On a big screen and held to a small
work area (a 1366x768 laptop), where the window scrolls to it instead.
The siblings on the same base class that fill a line after opening are held
to the same: "Verify against reference" (a refusal, cut off the same way on
4.3.100: 14 of 150 px) and "Apply device link" (the source-space note, which
already showed whole; kept as a guard).
"""
from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QPoint, QRect  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from core.settings import AppSettings  # noqa: E402
from workflow.profcheck_runner import ProfcheckRunner  # noqa: E402

_LOG = (
    "Profile check complete, errors(CIEDE2000): max. = 4.21, avg. = 0.68\n"
    "  [0.68] 1 @ A1: ...\n"
    "  [4.21] 2 @ B2: ...\n"
)


class _FakeChecker:
    """profcheck without Argyll: replays a canned log."""

    def run(self, params, on_line, on_finish):
        for line in _LOG.splitlines():
            on_line(line)
        on_finish(1)

    def parse_results(self):
        return ProfcheckRunner(None).parse_results(_LOG)

    def captured_warnings(self):
        return []

    def primary_failure(self):
        return None


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


def _settle(app, rounds=8):
    for _ in range(rounds):
        app.processEvents()


def _shown_height(dlg, label) -> int:
    """Pixels of *label* a person can see: inside the window and, in a
    scrolling window, inside the scroll area's viewport."""
    r = QRect(label.mapTo(dlg, QPoint(0, 0)), label.size()).intersected(
        dlg.rect())
    if dlg._scroll is not None:
        vp = dlg._scroll.viewport()
        r = r.intersected(QRect(vp.mapTo(dlg, QPoint(0, 0)), vp.size()))
    return r.height() if r.isValid() else 0


def _assert_whole(dlg, label):
    need = label.heightForWidth(label.width())
    assert need > 0, "the line holds no text"
    assert label.height() >= need, (
        f"the text needs {need} px and its line is {label.height()} px tall: "
        f"it is cut off (window {dlg.width()}x{dlg.height()})")
    assert _shown_height(dlg, label) >= need, (
        f"only {_shown_height(dlg, label)} of the {need} px the text needs "
        f"are on screen (window {dlg.width()}x{dlg.height()})")


def _verify_profile(app, tmp_path, small_screen=None):
    """*small_screen*: (client width, client height) the work area holds."""
    from ui.dialogs.tools_dialogs import VerifyProfileDialog
    dlg = VerifyProfileDialog(runner=SimpleNamespace(is_running=False),
                              settings=AppSettings())
    if small_screen is not None:
        w, h = small_screen
        dlg._work_area_width_cap = lambda fallback: w
        dlg._work_area_cap = lambda fallback: h
    dlg._checker = _FakeChecker()
    dlg.show()
    _settle(app)
    opened = dlg.height()
    dlg._use_profile(tmp_path / "Photo.icc")
    dlg._use_measured(tmp_path / "Photo.ti3")
    dlg._execute()
    _settle(app)
    return dlg, opened


def test_the_verdict_is_shown_whole_at_the_default_size(app, tmp_path):
    dlg, _opened = _verify_profile(app, tmp_path)
    try:
        assert dlg._banner.text().startswith("Verdict:")
        _assert_whole(dlg, dlg._banner)
    finally:
        dlg.close()


def test_the_verdict_is_shown_whole_on_a_small_screen(app, tmp_path):
    """A 1366x768 laptop: a client area of about 690 px high. The window may
    not grow past it, not even in its minimum, so it scrolls to the verdict
    instead; and it is not widened past the work area either, because the
    clamp only moves a window sideways (review of a4ab5b27c)."""
    dlg, opened = _verify_profile(app, tmp_path, small_screen=(700, 690))
    try:
        assert dlg.minimumHeight() <= 690, dlg.minimumHeight()
        assert opened <= 690 and dlg.height() <= 690, (opened, dlg.height())
        assert dlg.width() <= 700, dlg.width()
        _assert_whole(dlg, dlg._banner)
    finally:
        dlg.close()


def test_the_window_grows_only_by_what_the_verdict_needs(app, tmp_path):
    """Not bigger than needed: the growth is the verdict's own height, give or
    take the line it opened with."""
    dlg, opened = _verify_profile(app, tmp_path)
    try:
        need = dlg._banner.heightForWidth(dlg._banner.width())
        assert dlg.height() - opened <= need
        # and the rows above it are whole: the Browse buttons were cut too
        for b in dlg.findChildren(type(dlg._run_btn)):
            if b.isVisible() and b.text().replace("&", "") == "Browse…":
                assert b.height() >= b.sizeHint().height() - 1
    finally:
        dlg.close()


def test_a_refusal_in_verify_against_reference_is_shown_whole(app):
    from ui.dialogs.tools_dialogs import VerifyAgainstReferenceDialog
    from workflow.measurement_messages import M_VERIFY_REFERENCE_UNUSABLE
    dlg = VerifyAgainstReferenceDialog(
        runner=SimpleNamespace(is_running=False), settings=AppSettings())
    dlg.show()
    _settle(app)
    try:
        dlg._say_refused(M_VERIFY_REFERENCE_UNUSABLE, file="expected.txt",
                         reason="it holds no colour values ChromIQ can read")
        _settle(app)
        _assert_whole(dlg, dlg._banner)
    finally:
        dlg.close()


def test_the_device_link_note_is_shown_whole(app, tmp_path):
    from ui.dialogs.devicelink_apply_dialog import DeviceLinkApplyDialog
    dlg = DeviceLinkApplyDialog(SimpleNamespace(is_running=False),
                                AppSettings())
    dlg.show()
    _settle(app)
    try:
        link = tmp_path / "printer.icc"
        link.write_bytes(b"")
        dlg._set_link(link)
        _settle(app)
        assert dlg._note.text()
        _assert_whole(dlg, dlg._note)
    finally:
        dlg.close()
