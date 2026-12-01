"""4.3.52 fix round, MUST-2 of the independent safety review: the one-time migration of the old
"Don't ask after each step"; since 2026-11-30 consent version 5; and since 2026-12-01 (Basti)
"Guided, step by step measurement" is REMOVED.

The consent page has one tick ("I have read this.") and no guidance paragraph; whatever an
earlier version stored under ``i1io_table_ask_after_each_step`` is ignored, and every START from
the window is unguided. The version stays 5: removing a paragraph gives nothing new to consent
to, so a person who gave consent 5 is not asked again; consent 1 to 4 still sees the page once.
Tested with settings files as 4.3.50, 4.3.78 and 4.3.79 write them and with a fresh install."""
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

KEPT = ("ChromIQ does not ask before the arm moves, and it opens the i1Pro 2 without asking.")
GONE = ("Guided, step by step measurement", "It is now off by default",
        "This is switched on now, also if you had switched off the earlier question",
        "first measurement on it is always guided", "The box below")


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


#: what 4.3.79 writes after the consent of version 5 (the guidance tick left off)
INI_4379 = ("[General]\ni1io_table_consent_given=5\ni1io_table_ask_after_each_step=false\n"
            "i1io_table_sittings_completed_on=00112233aabbccdd\ni1io_support_beta=true\n")
INI_4379_ON = INI_4379.replace("each_step=false", "each_step=true")


@pytest.mark.parametrize("ini", [INI_4350_OFF, INI_4350_ON, None, INI_4378_ON, INI_4378_OFF,
                                 INI_4378_NO_KEY],
                         ids=["4350-old-tick-off", "4350-old-tick-on", "fresh-install",
                              "4378-on", "4378-off", "4378-no-key"])
def test_the_consent_page_has_one_tick_and_the_sitting_is_unguided(
        qtbot, monkeypatch, tmp_path, ini, caplog):
    s = _settings_file(tmp_path, ini)
    stored_before = s.get("i1io_table_ask_after_each_step") if ini else None
    with caplog.at_level(logging.INFO, logger="chromiq.events"):
        win, sim, p = _start(qtbot, monkeypatch, tmp_path, s)
        assert p.page() == "consent"                # consent 1 to 4: the page once more
        text = win._text.text()
        assert tr(KEPT) in text
        assert not any(g in text for g in GONE)
        assert len(win._tick_widgets) == 1
        win._tick_widgets[0].setChecked(True)
        p.press("I understand, drive my table")
        assert W.consent_given(s)
        assert sim.jobs and sim.jobs[0].guided is False
        p.idle()
        assert "prepare" not in win.pages_shown, win.pages_shown
    msgs = [r.getMessage() for r in caplog.records if r.name == "chromiq.events"]
    assert not [m for m in msgs if m.startswith("table guidance:") and "consent_page" in m]
    # the old key is neither written nor removed: it is ignored
    assert s.get("i1io_table_ask_after_each_step") == stored_before


@pytest.mark.parametrize("ini", [INI_4379, INI_4379_ON], ids=["4379-off", "4379-on"])
def test_consent_5_is_not_asked_again_and_the_old_key_is_ignored(qtbot, monkeypatch, tmp_path,
                                                                 ini):
    """Consent 5 given on 4.3.79 (with the old key off or on): the next START shows no consent
    page and builds an unguided job; the old record of completed sittings is not read."""
    s = _settings_file(tmp_path, ini)
    win, sim, p = _start(qtbot, monkeypatch, tmp_path, s)
    p.idle()
    assert "consent" not in win.pages_shown and "prepare" not in win.pages_shown
    assert sim.jobs[0].guided is False


def test_the_consent_stays_version_5():
    assert W.CONSENT_VERSION == 5 and not hasattr(W, "GUIDANCE_MEANING_FROM")
    from workflow.i1io.table import job as J
    # the reader's facts are on every page from version 4 on (5 included)
    assert W.CONSENT_VERSION >= J.CONSENT_WITH_READER_FACTS
    import inspect
    src = inspect.getsource(W)
    i = src.index("CONSENT_VERSION = 5")
    assert "STAYS 5" in src[i - 1000:i] and "WITHOUT asking for consent again" in src[i - 1000:i]


def test_the_consent_text_is_the_catalogues():
    body = M.M_I1IO_DRIVE_CONSENT_GUIDANCE.body
    assert KEPT in body and "Please stay beside the table while it measures" in body
    assert not any(g in body for g in GONE)
    assert M.M_I1IO_DRIVE_CONSENT_GUIDANCE.title == "How the table measures"
