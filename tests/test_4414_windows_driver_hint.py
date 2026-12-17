"""Issue #225: on Windows, every "No measuring instrument was found" window names
ArgyllCMS's own USB driver and where it is installed; on macOS and Linux those
windows are byte-identical to before.

A Windows user's i1Pro 2 worked in i1Profiler while ChromIQ said no instrument
was found: ArgyllCMS on Windows reads the i1Pro family, the ColorMunki and the
i1Studio only through its own USB driver. The paragraph is §M's
M-NO-INSTRUMENT-WINDOWS-DRIVER (`ui/windows_driver_hint.py`).

The windows covered: the Measure tab's three (M-NO-INSTRUMENT, -FAST, -NONE),
which also serve calibration, verification and every other run type, and Tools ▸
Read single patches' window in both its branches (it serves every manager of that
dialog: spotread, the ChromIQ reader helper, the CR30, and ambient light).
"""
from __future__ import annotations

import sys

import pytest

from PyQt6.QtWidgets import QMessageBox

from core import i18n
from core.i18n import tr
from ui.windows_driver_hint import (no_instrument_driver_paragraph,
                                    with_windows_driver_hint)
from workflow import measurement_messages as M

OTHERS = ("darwin", "linux")

#: Read single patches' two texts exactly as they were before #225
SPOT_PLAIN = (
    "Check that the instrument is plugged in, try a different USB "
    "port and plug straight into the computer rather than through "
    "a hub, and close any other program that may be holding it.")
SPOT_FAST = (
    "Check that the instrument is plugged in, try a different USB "
    "port and plug straight into the computer rather than through "
    "a hub, and close any other program that may be holding it.\n\n"
    "If it still is not found, the likeliest cause on an older "
    "computer is a shortcut ChromIQ uses called “Faster "
    "instrument connection”: it skips the ports an instrument is "
    "never plugged into, and on some computers that is what stops "
    "the instrument being seen at all. The button below turns it "
    "off straight away. Try again afterwards. You can switch it "
    "back on whenever you like in Preferences ▸ Measurement.")


@pytest.fixture
def language():
    yield i18n.set_language
    i18n.set_language(i18n.SOURCE_LANGUAGE)


# ---- the paragraph itself ----------------------------------------------------
@pytest.mark.parametrize("platform", OTHERS)
def test_nowhere_but_windows_is_there_a_paragraph(platform):
    assert no_instrument_driver_paragraph(platform) == ""
    assert with_windows_driver_hint("abc", platform) == "abc"


def test_on_windows_it_names_the_driver_and_the_button():
    text = no_instrument_driver_paragraph("win32")
    assert "ArgyllCMS's own USB driver" in text
    for name in ("i1Pro, i1Pro 2, i1Pro 3", "ColorMunki Photo or Design",
                 "i1Studio", "i1Profiler"):
        assert name in text
    assert ("open Preferences ▸ General ▸ ArgyllCMS Binaries and click "
            "“Instrument drivers”.") in text
    assert "{" not in text and "—" not in text
    assert with_windows_driver_hint("abc", "win32") == "abc\n\n" + text


@pytest.mark.parametrize("code", [c for c, _ in i18n.available_languages()])
def test_every_language_names_the_labels_as_they_are_on_screen(language, code):
    language(code)
    text = no_instrument_driver_paragraph("win32")
    assert text != tr(M.M_NO_INSTRUMENT_WINDOWS_DRIVER.body)    # filled
    assert "{" not in text
    for label in (tr("Preferences"), tr("General"), tr("ArgyllCMS Binaries"),
                  tr("Instrument drivers…").rstrip("…").rstrip()):
        assert label in text, (code, label)
    if code != i18n.SOURCE_LANGUAGE:
        assert text != M.M_NO_INSTRUMENT_WINDOWS_DRIVER.body, code


def test_the_text_is_proposed_and_shown_at_once():
    assert "M-NO-INSTRUMENT-WINDOWS-DRIVER" in M.PROPOSED
    assert M.CATALOGUE["M-NO-INSTRUMENT-WINDOWS-DRIVER"] is \
        M.M_NO_INSTRUMENT_WINDOWS_DRIVER


# ---- the Measure tab -------------------------------------------------------
@pytest.fixture
def mtab(qapp):
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from ui.tabs.tab_measure import TabMeasure
    st = AppSettings()
    t = TabMeasure(ArgyllRunner(st), st)
    before = st.get("fast_instrument_connect", True)
    yield t
    st.set("fast_instrument_connect", before)
    t.deleteLater()


def _measure_window(mtab, monkeypatch, platform, refused, fast):
    shown = {}
    monkeypatch.setattr(mtab, "_exec_measurement_window",
                        lambda box: shown.setdefault("box", box))
    monkeypatch.setattr(mtab, "_cue_window", lambda *_: None)
    mtab._manager.start_refused_port = refused
    mtab._settings.set("fast_instrument_connect", fast)
    mtab._no_instrument_shown = False
    monkeypatch.setattr(sys, "platform", platform)
    try:
        mtab._show_no_instrument_window()
    finally:
        monkeypatch.undo()
    return shown["box"]


VARIANTS = [("/dev/cu.Bluetooth-Incoming-Port", True, "M-NO-INSTRUMENT-NONE"),
            (None, True, "M-NO-INSTRUMENT-FAST"),
            (None, False, "M-NO-INSTRUMENT")]


@pytest.mark.parametrize("platform", OTHERS)
@pytest.mark.parametrize("refused,fast,mid", VARIANTS)
def test_the_measure_window_is_unchanged_off_windows(mtab, monkeypatch, platform,
                                                     refused, fast, mid):
    box = _measure_window(mtab, monkeypatch, platform, refused, fast)
    title, body = M.CATALOGUE[mid].render(n=mtab._NO_INSTRUMENT_DELAY_S)
    assert box.text() == title
    assert box.informativeText() == body
    assert "USB driver" not in box.informativeText()


@pytest.mark.parametrize("refused,fast,mid", VARIANTS)
def test_the_measure_window_ends_with_the_paragraph_on_windows(mtab, monkeypatch,
                                                               refused, fast, mid):
    box = _measure_window(mtab, monkeypatch, "win32", refused, fast)
    title, body = M.CATALOGUE[mid].render(n=mtab._NO_INSTRUMENT_DELAY_S)
    assert box.text() == title
    assert box.informativeText() == (
        body + "\n\n" + no_instrument_driver_paragraph("win32"))
    # no new button: OK, and the switch only where it always was
    labels = sorted(b.text() for b in box.buttons())
    want = sorted([tr("OK")] + ([tr("Turn off faster connection")]
                                if mid == "M-NO-INSTRUMENT-FAST" else []))
    assert labels == want


# ---- Read single patches -----------------------------------------------------
@pytest.fixture
def spot(qapp, tmp_path):
    from PyQt6.QtCore import QSettings
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from ui.dialogs.spot_read_dialog import SpotReadDialog
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    dlg = SpotReadDialog(ArgyllRunner(s), s, None)
    before = s.get("fast_instrument_connect", True)
    yield dlg
    s.set("fast_instrument_connect", before)
    dlg.deleteLater()


def _spot_window(spot, monkeypatch, platform, fast):
    shown = {}

    def fake_exec(box):
        shown["box"] = box
        return 0

    monkeypatch.setattr(QMessageBox, "exec", fake_exec)
    spot._settings.set("fast_instrument_connect", fast)
    monkeypatch.setattr(sys, "platform", platform)
    try:
        spot._on_no_instrument()
    finally:
        monkeypatch.undo()
    return shown["box"]


@pytest.mark.parametrize("platform", OTHERS)
@pytest.mark.parametrize("fast", [True, False])
def test_the_spot_window_is_unchanged_off_windows(spot, monkeypatch, platform, fast):
    box = _spot_window(spot, monkeypatch, platform, fast)
    assert box.text() == tr("No measuring instrument was found.")
    assert box.informativeText() == tr(SPOT_FAST if fast else SPOT_PLAIN)


@pytest.mark.parametrize("fast", [True, False])
def test_the_spot_window_ends_with_the_paragraph_on_windows(spot, monkeypatch, fast):
    box = _spot_window(spot, monkeypatch, "win32", fast)
    assert box.text() == tr("No measuring instrument was found.")
    assert box.informativeText() == (
        tr(SPOT_FAST if fast else SPOT_PLAIN) + "\n\n"
        + no_instrument_driver_paragraph("win32"))
    labels = sorted(b.text() for b in box.buttons())
    want = sorted([tr("OK")] + ([tr("Turn off faster connection")] if fast else []))
    assert labels == want


def test_the_spot_window_in_french_on_windows(spot, monkeypatch, language):
    language("fr")
    box = _spot_window(spot, monkeypatch, "win32", False)
    text = box.informativeText()
    assert text.startswith(tr(SPOT_PLAIN))
    assert "Préférences ▸ Général ▸ Binaires ArgyllCMS" in text
    assert "Pilotes des instruments" in text
