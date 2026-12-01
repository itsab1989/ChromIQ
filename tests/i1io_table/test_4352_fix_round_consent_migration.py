"""4.3.52 fix round, MUST-2 of the independent safety review: the one-time migration of the old
"Don't ask after each step"; and, since 2026-11-30, consent version 5: "Guided, step by step
measurement" is OFF by default.

4.3.50 / 4.3.51's OFF dropped only the report after each step; 4.3.52's OFF is far more
automatic. A choice given for the old meaning (a value stored under consent 1 to 3) is not
consent to the new one: the consent page shows the guidance ON for it (MUST-2, kept). Every other
person sees their own value on the page's tick, or the new default (off) when nothing was ever
stored, and the page says so ("This is now off unless you switch it on. The box below shows how
it is set for you ..."). Version 5 shows the page once more to everybody who gave consent 4, so
they read that the guidance is now off by default; a stored true (which the version 4 page wrote
unless it was unticked there) stays on. Tested with settings files as 4.3.50 and 4.3.78 write
them and with a fresh install."""
from __future__ import annotations

import logging

import pytest
from PyQt6.QtCore import QSettings

from core.i18n import tr
from tests.i1io_table.test_job_reading import small_sheet
from tests.i1io_table.test_window import ARGS, project
from tests.i1io_table.window_person import WindowPerson
from tests.i1io_table.window_sim import WindowSim
from ui import i1io_table_window as W
from workflow import measurement_messages as M

SENTENCE = ("It is now off by default. The box below shows your own setting: tick it if ChromIQ "
            "should ask you before each step. If ChromIQ has no record of a completed measurement "
            "on a table, the first measurement on it is always guided. You can also change it "
            "later in Preferences > Beta.")
OLD_SENTENCE = ("This is switched on now, also if you had switched off the earlier question.")


def _settings_file(tmp_path, text: "str | None"):
    """An AppSettings on an .ini file with *text* as its content (None: a fresh install, no
    file)."""
    from core.settings import AppSettings
    path = tmp_path / "ChromIQ.ini"
    if text is not None:
        path.write_text(text, encoding="utf-8")
    s = AppSettings()
    s._qs = QSettings(str(path), QSettings.Format.IniFormat)
    s.set(W.CAL_KEY, "table tile")
    return s


#: what 4.3.50 writes after the consent of version 3 and the done page's old tick
INI_4350_OFF = ("[General]\ni1io_table_consent_given=3\ni1io_table_ask_after_each_step=false\n"
                "i1io_support_beta=true\n")
INI_4350_ON = ("[General]\ni1io_table_consent_given=3\ni1io_table_ask_after_each_step=true\n"
               "i1io_support_beta=true\n")


def _start(qtbot, monkeypatch, tmp_path, s):
    # a table driven to the end before (2026-12-01: a first sitting is guided whatever the
    # setting; test_first_sitting_guided.py): these tests are about the consent page
    monkeypatch.setattr(W, "table_known", lambda *a, **k: True)
    sim = WindowSim()
    monkeypatch.setattr(W, "JOB_FACTORY", sim.factory)
    monkeypatch.setattr(W, "USB_STATUS", lambda: (True, ""))
    _proj, run = project(tmp_path, small_sheet())
    win = W.TableMeasureWindow(None, s, small_sheet(), run, ARGS)
    qtbot.addWidget(win)
    win.show()
    win.start()
    p = WindowPerson(win, sim, lambda c: qtbot.waitUntil(c, timeout=15000))
    return win, sim, p


#: what 4.3.52 to 4.3.78 write after the consent of version 4 (the tick left on, or unticked
#: there or later)
INI_4378_ON = ("[General]\ni1io_table_consent_given=4\ni1io_table_ask_after_each_step=true\n"
               "i1io_support_beta=true\n")
INI_4378_OFF = ("[General]\ni1io_table_consent_given=4\ni1io_table_ask_after_each_step=false\n"
                "i1io_support_beta=true\n")
#: consent 4 given and the key never written (the version 4 page always wrote it, so only a
#: hand-edited or partly restored store looks like this)
INI_4378_NO_KEY = "[General]\ni1io_table_consent_given=4\ni1io_support_beta=true\n"


@pytest.mark.parametrize("ini,was,tick", [
    (INI_4350_OFF, False, True), (INI_4350_ON, True, True), (None, False, False),
    (INI_4378_ON, True, True), (INI_4378_OFF, False, False), (INI_4378_NO_KEY, False, False)],
    ids=["4350-old-tick-off", "4350-old-tick-on", "fresh-install", "4378-on", "4378-off",
         "4378-no-key"])
def test_the_consent_page_shows_the_guidance_as_it_is_and_stores_it(
        qtbot, monkeypatch, tmp_path, ini, was, tick, caplog):
    s = _settings_file(tmp_path, ini)
    assert W.guided(s) is was                       # the stored value (or the default) as read
    assert W.consent_page_guided(s) is tick
    with caplog.at_level(logging.INFO, logger="chromiq.events"):
        win, sim, p = _start(qtbot, monkeypatch, tmp_path, s)
        assert p.page() == "consent"                # version 5: also after consent 4
        text = win._text.text()
        assert tr(SENTENCE) in text and tr(OLD_SENTENCE) not in text
        assert len(win._tick_widgets) == 2 and win._tick_widgets[1].isChecked() is tick
        win._tick_widgets[0].setChecked(True)
        p.press("I understand, drive my table")
        assert W.guided(s) is tick and W.consent_given(s)
        assert sim.jobs and sim.jobs[0].guided is tick
        if tick:
            assert p.page() == "prepare", p.page()  # the guided START: the first page is shown
        else:
            p.idle()
            assert "prepare" not in win.pages_shown, win.pages_shown
    msgs = [r.getMessage() for r in caplog.records if r.name == "chromiq.events"]
    lines = [m for m in msgs if m.startswith("table guidance:") and "consent_page" in m]
    assert lines and f"now={'on' if tick else 'off'}" in lines[0] \
        and f"was={'on' if was else 'off'}" in lines[0], lines
    # stored in the file itself, as the next START reads it (also when it is the default)
    s._qs.sync()
    assert QSettings(str(tmp_path / "ChromIQ.ini"), QSettings.Format.IniFormat).value(
        W.ASK_KEY) in ((True, "true") if tick else (False, "false"))


@pytest.mark.parametrize("ini", [INI_4350_OFF, None], ids=["4350-old-tick-off", "fresh-install"])
def test_the_tick_changed_on_the_consent_page_is_the_persons_own_choice(qtbot, monkeypatch,
                                                                        tmp_path, ini):
    s = _settings_file(tmp_path, ini)
    win, sim, p = _start(qtbot, monkeypatch, tmp_path, s)
    assert p.page() == "consent"
    want = not win._tick_widgets[1].isChecked()
    win._tick_widgets[0].setChecked(True)
    win._tick_widgets[1].setChecked(want)
    p.press("I understand, drive my table")
    assert W.guided(s) is want and sim.jobs[0].guided is want


def test_after_the_consent_the_choice_is_the_persons(qtbot, monkeypatch, tmp_path):
    """Consent 5 given, the guidance off: the next START keeps it off and shows no consent
    page."""
    s = _settings_file(tmp_path, f"[General]\ni1io_table_consent_given={W.CONSENT_VERSION}\n"
                                 "i1io_table_ask_after_each_step=false\n")
    win, sim, p = _start(qtbot, monkeypatch, tmp_path, s)
    p.idle()
    assert "consent" not in win.pages_shown
    assert W.guided(s) is False and sim.jobs[0].guided is False


def test_the_consent_is_version_5_and_the_guidance_meaning_is_from_4():
    assert W.CONSENT_VERSION == 5 and W.GUIDANCE_MEANING_FROM == 4
    from workflow.i1io.table import job as J
    # the reader's facts are on every page from version 4 on (5 included)
    assert W.CONSENT_VERSION >= J.CONSENT_WITH_READER_FACTS


def test_the_consent_text_is_the_catalogues():
    body = M.M_I1IO_DRIVE_CONSENT_GUIDANCE.body
    assert SENTENCE in body and OLD_SENTENCE not in body
    assert "While it is off, ChromIQ does not ask before the arm moves" in body
