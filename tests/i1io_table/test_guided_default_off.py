# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""2026-11-30: "Guided, step by step measurement" (Preferences > Beta, key
``i1io_table_ask_after_each_step``) is OFF by default.

Basti's decision, after the table owner's three clean real sittings with the guidance off (and
one clean Stop): every arm state as expected, nothing refused, every speed as sent, the aiming
mode left off at the endings. Only the DEFAULT changes: a stored value is the person's and is
kept (true stays on, false stays off); a store without the key reads off. Nothing on the wire
changes: an unguided sitting is the same whether the key is false or was never written. The
consent page (version 5) is tested in test_4352_fix_round_consent_migration.py."""
from __future__ import annotations

import pytest
from PyQt6.QtCore import QSettings

from core.settings import DEFAULTS, AppSettings
from tests.i1io_table import reader_sim as RS
from tests.i1io_table.test_4352_guidance_off import CASES, UNGUIDED_ANSWERS, _to_done
from tests.i1io_table.test_job_reading import small_sheet
from tests.i1io_table.test_window import ARGS, project, settings  # noqa: F401 (the fixture)
from tests.i1io_table.window_person import WindowPerson
from tests.i1io_table.window_sim import WindowSim
from ui import i1io_table_window as W


def _store(tmp_path, text: "str | None") -> AppSettings:
    path = tmp_path / "ChromIQ.ini"
    if text is not None:
        path.write_text("[General]\n" + text, encoding="utf-8")
    s = AppSettings()
    s._qs = QSettings(str(path), QSettings.Format.IniFormat)
    return s


@pytest.mark.parametrize("text,guided", [
    (None, False), ("i1io_table_ask_after_each_step=false\n", False),
    ("i1io_table_ask_after_each_step=true\n", True)],
    ids=["missing", "false", "true"])
def test_the_default_is_off_and_a_stored_value_is_kept(tmp_path, text, guided):
    s = _store(tmp_path, text)
    assert W.ask_after_each_step(s) is guided and W.guided(s) is guided
    # no table known yet: every START is guided (the first sitting on a table), in the panel
    assert W.guided_for_start(s) is True
    assert W.presentation_for(s) == W.PRESENTATION_PANEL
    # a table driven to the end before: the setting decides
    s.set(W.LAST_TABLE_KEY, "00112233aabbccdd")
    s.set(W.COMPLETED_KEY, "00112233aabbccdd")
    assert W.guided_for_start(s) is guided
    assert W.presentation_for(s) == (W.PRESENTATION_PANEL if guided else W.PRESENTATION_POPUPS)
    assert s.is_stored(W.ASK_KEY) is (text is not None)   # reading never writes it


def test_the_default_lives_in_one_place():
    assert DEFAULTS[W.ASK_KEY] is False
    # a store that cannot answer: the safe answer (guided), as before
    class Broken:
        def get(self, *a, **k):
            raise RuntimeError("no store")
    assert W.ask_after_each_step(Broken()) is True and W.consent_page_guided(Broken()) is True


def test_the_job_built_without_the_window_stays_guided():
    """The job's own default is unchanged (on): only the window reads the setting, so a job built
    without it is the guided net, as before."""
    import inspect
    from workflow.i1io.table import job as J
    assert inspect.signature(J.TableJob.__init__).parameters["guided"].default is True


@pytest.mark.parametrize("text,ticked", [
    (None, False), ("i1io_table_ask_after_each_step=false\n", False),
    ("i1io_table_ask_after_each_step=true\n", True)],
    ids=["missing", "false", "true"])
def test_preferences_shows_the_value_and_writes_the_key_only_when_it_changes(qapp, tmp_path,
                                                                           text, ticked):
    from ui.dialogs.settings_dialog import SettingsDialog
    s = _store(tmp_path, (text or "") + "i1io_support_beta=true\n")
    dlg = SettingsDialog(s)
    try:
        assert dlg._i1io_ask_check.isChecked() is ticked
        dlg._save_and_close()
    finally:
        dlg.deleteLater()
    # OK without a change: a missing key stays missing (it keeps following the default)
    assert s.is_stored(W.ASK_KEY) is (text is not None)
    assert W.guided(s) is ticked
    dlg = SettingsDialog(s)
    try:
        dlg._i1io_ask_check.setChecked(not ticked)
        dlg._save_and_close()
    finally:
        dlg.deleteLater()
    assert s.is_stored(W.ASK_KEY) and W.guided(s) is (not ticked)


def _instrument(helper, root) -> dict:
    """Everything the simulated helper was asked to do (as test_4374_auto_patch_fallback)."""
    def norm(v):
        return str(v).replace(str(root), "<ROOT>")
    return {"started": [[norm(a) for a in argv] for argv in helper.started],
            "charts": list(helper.charts), "reads": helper.reads,
            "readings_at": [tuple(x) for x in helper.readings_at],
            "calibrations": helper.calibrations, "scans": [norm(s) for s in helper.scans]}


#: rows read as strips (no -p), as test_4352_the_rows_note_goes_by_itself does
STRIPS = ["-v", "-c", "1", "-S", "chart"]


@pytest.mark.parametrize("case,args", [("warm", None), ("failed_row", None),
                                       ("warm", STRIPS)], ids=["warm", "failed_row", "strips"])
def test_the_wire_of_a_sitting_is_the_same_for_a_missing_key_and_a_stored_false(
        qtbot, monkeypatch, tmp_path, settings, case, args):
    """Only the default changed: on a table driven to the end before (the real record, not a
    stand-in), a sitting with the key never written runs exactly as one with it stored false
    (4.3.78's only way to switch the guidance off): every line the table heard, and everything
    the instrument's helper was asked, the same."""
    from tests.i1io_table.test_first_sitting_guided import known_sim_table
    known_sim_table(settings)

    def sitting(where, unset):
        sim = WindowSim(**dict(CASES.get(case, {})))
        monkeypatch.setattr(W, "JOB_FACTORY", sim.factory)
        monkeypatch.setattr(W, "USB_STATUS", lambda: (True, ""))
        if unset:
            settings.unset(W.ASK_KEY)
        else:
            settings.set(W.ASK_KEY, False)
        settings.set(W.CAL_KEY, "table tile")
        settings.set(W.CONSENT_KEY, W.CONSENT_VERSION)
        _proj, run = project(where, small_sheet())
        win = W.TableMeasureWindow(None, settings, small_sheet(), run, args or ARGS,
                                   stamp=RS.STAMP)
        qtbot.addWidget(win)
        win.show()
        win.start()
        p = WindowPerson(win, sim, lambda c: qtbot.waitUntil(c, timeout=15000))
        p.script.update(UNGUIDED_ANSWERS)
        p.script.update({"done": "Close"})
        pages = _to_done(p)
        job = sim.jobs[0]
        assert job.guided is False and not job.first_sitting_guided and job.ended == "saved"
        if args:
            assert job.row_kind == "strip"
        assert sim.sim.violations == []
        return list(sim.sim.received), pages, _instrument(sim.helper, where)
    missing = sitting(tmp_path / "missing", True)
    stored = sitting(tmp_path / "false", False)
    assert missing[0] == stored[0]
    assert missing[1] == stored[1]
    assert _norm_roots(missing[2], "missing") == _norm_roots(stored[2], "false")
    assert "prepare" not in missing[1] and "report_after_step" not in missing[1]


def _norm_roots(rec: dict, name: str) -> str:
    import json
    return json.dumps(rec, sort_keys=True, default=str).replace("/" + name, "/<RUN>")
