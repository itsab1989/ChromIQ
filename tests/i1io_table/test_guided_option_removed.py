# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""2026-12-01: "Guided, step by step measurement" is REMOVED from the i1iO table Beta, and so is
4.3.79's rule that the first sitting on a table is guided.

Basti, 1 Dec 2026: *"the guided step by step measurement should be off for the first
measurement as well. that was the whole purpose of turning it off. and i dont want this option
anymore at all as we are working towards getting this option out of beta i want to remove some
safeguards."*

Every START from the window builds an UNGUIDED job; a stored ``i1io_table_ask_after_each_step``
is ignored; ``i1io_table_sittings_completed_on`` is neither read nor written. A sitting still
turns guided after trouble (job.TURNS_GUIDED: tested in test_4352_fix_round.py and the window
tests). On the wire nothing changes: a sitting on a table never driven before, whatever the old
key says, is the sitting 4.3.79 ran on a known table with the key off. On the simulated table
and helper; no hardware."""
from __future__ import annotations

import json

import pytest
from PyQt6.QtCore import QSettings

from core.settings import DEFAULTS, AppSettings
from tests.i1io_table import job_harness as H
from tests.i1io_table import reader_sim as RS
from tests.i1io_table.test_4352_guidance_off import CASES, UNGUIDED_ANSWERS, _to_done
from tests.i1io_table.test_job_reading import small_sheet
from tests.i1io_table.test_window import ARGS, open_window, project, settings  # noqa: F401
from tests.i1io_table.window_person import WindowPerson
from tests.i1io_table.window_sim import WindowSim
from ui import i1io_table_window as W
from workflow.i1io.table import job as J

OLD_KEY = "i1io_table_ask_after_each_step"
OLD_LIST = "i1io_table_sittings_completed_on"


@pytest.fixture(autouse=True)
def _no_breach():
    J.HANDS_OFF_BREACHES.clear()
    yield
    J.HANDS_OFF_BREACHES.clear()


def _store(tmp_path, text: "str | None") -> AppSettings:
    path = tmp_path / "ChromIQ.ini"
    if text is not None:
        path.write_text("[General]\n" + text, encoding="utf-8")
    s = AppSettings()
    s._qs = QSettings(str(path), QSettings.Format.IniFormat)
    return s


_KEY: "list[str]" = []


def sim_table_key() -> str:
    """The salted key of the simulated table (WindowSim's default reach store), read the way
    the job reads it: by opening a job on it (nothing moves)."""
    if not _KEY:
        s = WindowSim()
        job = s.factory(small_sheet(), 0, None, "20261117-150000", False)
        r = H.Person(job, s.sim).drive(job.open())
        assert r.ok, (r.reason, r.detail)
        _KEY.append(job.reach.key)
        job.close()
    assert _KEY[0]
    return _KEY[0]


# ---- the option is gone ---------------------------------------------------------------------

def test_the_option_has_no_key_no_default_and_no_helpers():
    assert OLD_KEY not in DEFAULTS and OLD_LIST not in DEFAULTS
    from core.beta_registry import LOGGED_KEYS
    assert OLD_KEY not in LOGGED_KEYS
    for name in ("ASK_KEY", "GUIDED_KEY", "COMPLETED_KEY", "GUIDANCE_MEANING_FROM",
                 "ask_after_each_step", "guided", "consent_page_guided", "table_known",
                 "guided_for_start", "first_sitting_guided"):
        assert not hasattr(W, name), name
    for name in ("_first_sitting_check", "sitting_completed", "MAY_OFFER_DO_NOT_ASK_AGAIN"):
        assert not hasattr(J.TableJob, name) and not hasattr(J, name), name
    from workflow import measurement_messages as M
    assert not hasattr(M, "M_I1IO_GUIDED_HELP")


@pytest.mark.parametrize("text", [None, f"{OLD_KEY}=true\n", f"{OLD_KEY}=false\n"],
                         ids=["missing", "true", "false"])
def test_a_stored_value_is_ignored_and_every_start_uses_the_popups(tmp_path, text):
    s = _store(tmp_path, text)
    assert W.presentation_for(s) == (W.PRESENTATION_POPUPS if W.QUIET_POPUPS
                                     else W.PRESENTATION_PANEL)


def test_the_job_built_without_the_window_stays_guided():
    """The job's own default is unchanged (on): tests and drivers build guided jobs; the window
    passes False."""
    import inspect
    assert inspect.signature(J.TableJob.__init__).parameters["guided"].default is True


@pytest.mark.parametrize("text", [None, f"{OLD_KEY}=true\n"], ids=["missing", "true"])
def test_preferences_has_no_guided_row_and_writes_no_key(qapp, tmp_path, text):
    from PyQt6.QtWidgets import QCheckBox
    from core.i18n import tr
    from ui.dialogs.settings_dialog import SettingsDialog
    s = _store(tmp_path, (text or "") + "i1io_support_beta=true\n")
    dlg = SettingsDialog(s)
    try:
        assert not hasattr(dlg, "_i1io_ask_check")
        labels = [b.text() for b in dlg.findChildren(QCheckBox)]
        assert not any("Guided, step by step" in t or tr("Guided, step by step measurement")
                       == t for t in labels)
        assert dlg.findChild(QCheckBox, "i1io_guided_check") is None
        dlg._save_and_close()
    finally:
        dlg.deleteLater()
    assert s.is_stored(OLD_KEY) is (text is not None)       # nothing written, nothing removed


def test_the_consent_page_has_one_tick_and_writes_no_guidance(qtbot, monkeypatch, tmp_path,
                                                             settings):
    settings.set(OLD_KEY, True)
    win, sim, run, p, saved, finished = open_window(qtbot, monkeypatch, tmp_path, settings,
                                                    guided=False, consent=False)
    assert p.page() == "consent" and len(win._tick_widgets) == 1
    assert "Guided, step by step" not in win._text.text()
    assert "Guided, step by step" not in win._tick_widgets[0].text()
    win._tick_widgets[0].setChecked(True)
    p.press("I understand, drive my table")
    assert W.consent_given(settings) and settings.get(W.CONSENT_KEY) == 5 == W.CONSENT_VERSION
    assert settings.get(OLD_KEY) in (True, "true")           # untouched, and ignored
    assert sim.jobs and sim.jobs[0].guided is False
    assert "prepare" not in win.pages_shown


# ---- every sitting from the window is unguided, also the first on a table -------------------

def _window_sitting(qtbot, monkeypatch, settings, where, case="warm", args=None):
    sim = WindowSim(**dict(CASES.get(case, {})))
    monkeypatch.setattr(W, "JOB_FACTORY", sim.factory)
    monkeypatch.setattr(W, "USB_STATUS", lambda: (True, ""))
    settings.set(W.CAL_KEY, "table tile")
    settings.set(W.CONSENT_KEY, W.CONSENT_VERSION)
    _proj, run = project(where, small_sheet())
    win = W.TableMeasureWindow(None, settings, small_sheet(), run, args or ARGS, stamp=RS.STAMP)
    qtbot.addWidget(win)
    notices = []
    win.notice.connect(notices.append)
    win.show()
    win.start()
    p = WindowPerson(win, sim, lambda c: qtbot.waitUntil(c, timeout=15000))
    p.script.update(UNGUIDED_ANSWERS)
    p.script.update({"done": "Close"})
    pages = _to_done(p)
    job = sim.jobs[0]
    assert job.guided is False and job.turned_guided is None and job.ended == "saved"
    assert sim.sim.violations == [] and J.HANDS_OFF_BREACHES == []
    return sim, win, pages, notices


def _clear_tables(settings):
    for k in (W.LAST_TABLE_KEY, W.ROWS_DONE_KEY):
        settings.set(k, "")
    settings.unset(OLD_LIST)


@pytest.mark.parametrize("old", [None, True], ids=["key_missing", "key_stored_true"])
def test_a_first_sitting_on_a_new_table_asks_no_step_question(qtbot, monkeypatch, tmp_path,
                                                              settings, old):
    _clear_tables(settings)
    if old is None:
        settings.unset(OLD_KEY)
    else:
        settings.set(OLD_KEY, old)
    sim, win, pages, notices = _window_sitting(qtbot, monkeypatch, settings, tmp_path)
    assert win.presentation == (W.PRESENTATION_POPUPS if W.QUIET_POPUPS
                                else W.PRESENTATION_PANEL)
    assert pages == ["aimed"] * 3                          # the only questions: the aims
    assert "prepare" not in win.pages_shown and "report_after_step" not in win.pages_shown
    assert win.countdowns_seen                             # the hands-off countdown stays
    assert not any("Guided" in n or "guided step by step" in n for n in notices)
    # nothing is recorded for a "first sitting" any more
    assert not settings.is_stored(OLD_LIST)
    assert settings.get(W.LAST_TABLE_KEY) == sim_table_key()


# ---- the wire --------------------------------------------------------------------------------

def _instrument(helper, root) -> dict:
    """Everything the simulated helper was asked to do (as test_4374_auto_patch_fallback)."""
    def norm(v):
        return str(v).replace(str(root), "<ROOT>")
    return {"started": [[norm(a) for a in argv] for argv in helper.started],
            "charts": list(helper.charts), "reads": helper.reads,
            "readings_at": [tuple(x) for x in helper.readings_at],
            "calibrations": helper.calibrations, "scans": [norm(s) for s in helper.scans]}


def _norm_roots(rec: dict, name: str) -> str:
    return json.dumps(rec, sort_keys=True, default=str).replace("/" + name, "/<RUN>")


#: rows read as strips (no -p), as test_4352_the_rows_note_goes_by_itself does
STRIPS = ["-v", "-c", "1", "-S", "chart"]


@pytest.mark.parametrize("case,args", [("warm", None), ("failed_row", None),
                                       ("warm", STRIPS)], ids=["warm", "failed_row", "strips"])
def test_the_wire_of_a_new_table_is_the_wire_of_a_known_table_with_the_key_off(
        qtbot, monkeypatch, tmp_path, settings, case, args):
    """The reference is the configuration of 4.3.79's unguided sitting (a table on its record of
    completed sittings, the key stored false), COMPUTED ON THIS SAME TREE. Against it, a table
    never driven before with the key missing, and one with the key stored true (both guided in
    4.3.79): every line the table heard, every page shown and everything the instrument's helper
    was asked, the same. So this proves that neither the old key nor the old record changes
    anything any more; it does not guard the unguided wire itself against a change. That is done
    by T7 (test_4352_guidance_off.py::test_t7_the_unguided_wire_is_the_guided_wire) and the
    tester line tests (test_job_wire_identity.py, test_job_reading_wire.py,
    test_job_strip_wire.py). The comparison with v4.3.79 itself was made across the trees (the
    spec, "the option and the first-sitting rule removed")."""
    def sitting(name, old, known):
        _clear_tables(settings)
        if known:
            key = sim_table_key()
            settings.set(W.LAST_TABLE_KEY, key)
            settings.set(OLD_LIST, key)
            settings.set(W.ROWS_DONE_KEY, key)
        if old is None:
            settings.unset(OLD_KEY)
        else:
            settings.set(OLD_KEY, old)
        where = tmp_path / name
        sim, win, pages, _n = _window_sitting(qtbot, monkeypatch, settings, where, case, args)
        if args:
            assert sim.jobs[0].row_kind == "strip"
        return list(sim.sim.received), pages, _norm_roots(_instrument(sim.helper, where), name)
    ref = sitting("ref", False, True)
    for name, old in (("new", None), ("newtrue", True)):
        got = sitting(name, old, False)
        assert got[0] == ref[0], name
        assert got[1] == ref[1], name
        assert got[2] == ref[2], name
    assert ref[0] and "prepare" not in ref[1] and "report_after_step" not in ref[1]
