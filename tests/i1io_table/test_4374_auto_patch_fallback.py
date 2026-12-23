"""Item 80b (2026-11-29): a strip row refused only for its READINGS, after a scan move whose
both arrivals were confirmed, is read once patch by patch BY ITSELF when the sub-option
"If a row cannot be read as a strip, read it patch by patch automatically" (Preferences > Beta,
under the i1iO table Beta, key ``i1io_table_auto_patch_fallback``) is on. OFF by default when
it shipped (4.3.74); ON by default since 2026-11-30 (Basti, after the table owner's first
real-table run of 4.3.76), and with it on the page's "rest patch by patch" question is not
asked (decision 4, revised): every qualifying row is tried by itself, once. The job's own
default stays False, so every job-level test here that does not ask for ``auto`` is the off net.

THE HARD SAFETY RULE (the coordinator, 29 Nov): only recorded table and instrument sequences in
their recorded context. So the first test here is the design's test 2, and it decides the
feature: from the same state, the table lines and the instrument's commands of the automatic
try are byte for byte those of today's manual "Read it patch by patch" answer, single and dual.

| the rule                                                              | here                      |
|-----------------------------------------------------------------------|---------------------------|
| the wire of the automatic try IS the manual answer's (single, dual)   | test_the_wire_*           |
| off: every question and every line as 4.3.73                          | test_off_*                |
| only the reasons after a confirmed move; never the others             | test_*_reason_*           |
| never after a Stop, a problem, a guided turn, calibration due         | test_never_*              |
| once per row; a failed patch try asks with its first paragraph        | test_once_*               |
| dual: a pairing refusal is tried, an M0-kept row is asked             | test_dual_*               |
| guided mode acts too, the measurement holds the patch values          | test_guided_*, test_the_* |
| the setting, the Beta registry and the window's words                 | test_the_setting_*        |
| on by default; a box switched off by hand stays off                   | test_the_default_*        |
| on: no "rest patch by patch" question; off: asked as in 4.3.73        | test_decision_4_*         |
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.i1io_table import job_harness as H
from tests.i1io_table import reader_sim as RS
from tests.i1io_table.test_dual_table import dual_setup, long_sheet
from tests.i1io_table.test_window import settings  # noqa: F401 (the fixture)
from workflow.i1io.table import identity as idn
from workflow.i1io.table import job as J
from workflow.i1io.table import lines as cl
from workflow.i1io.table import strip as stp

STRIP = ["-v", "-c", "1", "chart"]


def _job(tmp_path, sheet=None, faults=None, script=None, auto=False, dual=False, **kw):
    sheet = sheet or (long_sheet() if dual else H.demo_sheet())
    job, sim, helper, run = RS.make_reading_job(tmp_path, sheet=sheet, aims=H.demo_aims(sheet),
                                                ask_after_each_step=False, faults=faults, **kw)
    if dual:
        job.dual = dual_setup()
    job.auto_patch_fallback = bool(auto)
    rep = job.set_options(STRIP)
    assert rep.ok, (rep.reason, rep.detail)
    events: list = []
    job.on_progress = events.append
    return job, sim, helper, run, H.Person(job, sim, script), events


def _ready(job, p, steps=("open", "calibrate", "align")):
    for s in steps:
        r = p.drive(getattr(job, s)())
        assert r.ok, (s, r.reason, r.detail)


def _broken_stream(monkeypatch, reason="strip_patch_not_on_one_colour"):
    """The strip's cut refuses the row for its readings (the move itself ran and both arrivals
    were confirmed): the cut is the real one, its verdict replaced."""
    real = stp.cut_row

    def cut(plan, outdir, fired, **kw):
        c = real(plan, outdir, fired, **kw)
        return stp.Cut(False, reason, info=c.info)
    monkeypatch.setattr(stp, "cut_row", cut)


def _norm(text: str, root) -> str:
    return str(text).replace(str(root), "<ROOT>")


def _instrument(helper, root) -> dict:
    """Everything the simulated helper was asked to do: the spot readers' command lines and
    charts, every reading and where, the strip readers and what each was sent."""
    return {"started": [[_norm(a, root) for a in argv] for argv in helper.started],
            "charts": list(helper.charts),
            "reads": helper.reads,
            "readings_at": [tuple(x) for x in helper.readings_at],
            "calibrations": helper.calibrations,
            "scans": [_norm(s, root) for s in helper.scans],
            "events": [[{k: _norm(v, root) if isinstance(v, str) else v
                         for k, v in ev.items() if k not in ("t", "time", "ms")}
                        for ev in getattr(proc, "events", [])] for proc in helper.procs]}


def _sitting(tmp_path, monkeypatch, auto, dual=False, reason="strip_patch_not_on_one_colour",
             faults=None):
    if faults is None:
        _broken_stream(monkeypatch, reason)
    job, sim, helper, run, p, events = _job(tmp_path, auto=auto, dual=dual, faults=faults)
    _ready(job, p)
    mark: dict = {}

    def watch(ev):
        events.append(ev)
        if ev.get("event") == "row_end" and ev.get("status") == "failed" and "n" not in mark:
            mark["n"] = len(sim.received)
    job.on_progress = watch
    r = p.drive(job.read_row())
    monkeypatch.undo()
    return job, sim, helper, p, r, mark, events


# ---- test 2 of the design: THE WIRE PROOF (it decides the feature) --------------------------

@pytest.mark.parametrize("dual", [False, True], ids=["single", "dual"])
def test_the_wire_of_the_automatic_try_is_the_manual_answers_byte_for_byte(tmp_path,
                                                                          monkeypatch, dual):
    """(a) the sub-option off and the person answers "Read it patch by patch" (then GO);
    (b) the sub-option on and nobody is asked. Same sheet, same fault. Everything the table
    heard (the whole sitting, and from the refusal to the row's end) and everything the
    instrument was asked are the same, and every line is one the allow-list knows."""
    faults = {"scan": {"uv_wrong_strip": True}} if dual else None
    a = _sitting(tmp_path / "a", monkeypatch, auto=False, dual=dual, faults=faults)
    b = _sitting(tmp_path / "b", monkeypatch, auto=True, dual=dual, faults=faults)
    ja, sa, ha, pa, ra, ma, _ea = a
    jb, sb, hb, pb, rb, mb, _eb = b
    assert ra.ok and rb.ok, (ra.reason, ra.detail, rb.reason, rb.detail)
    assert ra.detail["row_kind"] == rb.detail["row_kind"] == "spot"
    assert ra.detail["read_patch_by_patch_because"] == "chosen_by_you"
    assert rb.detail["read_patch_by_patch_because"].startswith("strip_refused:")
    # (a) was asked, (b) was not
    assert [x for x in pa.asked if x[1] == J.Confirm.ROW_FAILED_STRIP]
    assert [x for x in pa.asked if x[1] == J.Confirm.GO and x[2].get("again")]
    assert not [x for x in pb.asked if x[1] == J.Confirm.ROW_FAILED_STRIP]
    assert not [x for x in pb.asked if x[1] == J.Confirm.GO and x[2].get("again")]
    # the strip part is the same, and the refusal came at the same line
    assert ma["n"] == mb["n"] and ma["n"] > 0
    # THE PROOF: byte for byte, from the refusal to the row's end, and over the whole sitting
    assert len(sb.received) > mb["n"]
    assert sa.received[ma["n"]:] == sb.received[mb["n"]:]
    assert sa.received == sb.received
    ia, ib = _instrument(ha, tmp_path / "a"), _instrument(hb, tmp_path / "b")
    assert ib["started"] and ib["reads"] > 0 and ib["readings_at"]   # the spot reader ran
    assert ia == ib
    # and every line the automatic try sent is one the released allow-list classifies
    for ln in sb.received[mb["n"]:]:
        assert cl.classify((ln + "\r").encode()) is not None, ln
    # the patch try really moved the arm patch by patch
    assert any(ln.startswith(";m0") for ln in sb.received[mb["n"]:])
    assert not any(ln.startswith(";m2") for ln in sb.received[mb["n"]:])
    for j in (ja, jb):
        j.close()


# ---- off = 4.3.73 --------------------------------------------------------------------------

def test_off_is_the_default_and_asks_as_before(tmp_path, monkeypatch):
    _broken_stream(monkeypatch)
    job, sim, helper, run = RS.make_reading_job(tmp_path, sheet=H.demo_sheet(),
                                                aims=H.demo_aims(H.demo_sheet()),
                                                ask_after_each_step=False)
    assert job.auto_patch_fallback is False
    assert job.set_options(STRIP).ok
    p = H.Person(job, sim, {J.Confirm.ROW_FAILED_STRIP: "skip"})
    _ready(job, p)
    r = p.drive(job.read_row())
    asked = [x for x in p.asked if x[1] == J.Confirm.ROW_FAILED_STRIP]
    assert len(asked) == 1 and "after_auto" not in asked[0][2]
    assert r.ok and r.detail["status"] == "skipped"
    assert job.auto_patch_tries == []
    job.close()


# ---- which refusals: only after a confirmed move, only for the readings ---------------------

@pytest.mark.parametrize("why", sorted(J.AUTO_PATCH_REASONS - set(J.PAIRING_REASONS)))
def test_a_whitelisted_reason_is_read_patch_by_patch_by_itself(tmp_path, monkeypatch, why):
    """Every single-strip reason on the list (the dual pairing reasons: test_dual_*)."""
    _broken_stream(monkeypatch, why)
    job, sim, helper, run, p, events = _job(tmp_path, auto=True)
    _ready(job, p)
    r = p.drive(job.read_row())
    assert r.ok and r.detail["status"] == "read" and r.detail["row_kind"] == "spot"
    assert r.detail["read_patch_by_patch_because"] == f"strip_refused:{why}"
    assert not [x for x in p.asked if x[1] in (J.Confirm.ROW_FAILED_STRIP,
                                               J.Confirm.ROW_FAILED)]
    assert not [x for x in p.asked if x[1] == J.Confirm.GO and x[2].get("again")]
    assert not [e for e in events if e.get("event") == "countdown"]
    fb = [e for e in events if e.get("event") == "strip_fallback"]
    assert fb and fb[0]["auto"] is True and fb[0]["strip_why"] == why
    res = [e for e in events if e.get("event") == "auto_patch_result"]
    assert res and res[0]["result"] == "read" and res[0]["strip_why"] == why
    assert job.auto_patch_tries and job.auto_patch_tries[0]["result"] == "read"
    assert job.turned_guided is None
    assert job.rows_again[0] == 1
    job.close()


@pytest.mark.parametrize("why", ["strip_instrument_delivered_nothing",
                                 idn.REASON_STRIP, idn.REASON_PAGE,
                                 "strip_move_refused_by_the_table", "arrived_beside_the_target",
                                 "uv_pass_failed_clean", "lamp_pass_timing_off",
                                 "uv_pass_no_uv_light"])
def test_any_other_reason_is_asked_as_before(tmp_path, monkeypatch, why):
    _broken_stream(monkeypatch, why)
    job, sim, helper, run, p, events = _job(tmp_path, auto=True,
                                            script={J.Confirm.ROW_FAILED_STRIP: "skip"})
    _ready(job, p)
    p.drive(job.read_row())
    assert [x for x in p.asked if x[1] == J.Confirm.ROW_FAILED_STRIP]
    assert job.auto_patch_tries == []
    assert not [e for e in events if e.get("event") == "strip_fallback"]
    job.close()


def test_a_refusal_before_the_scan_move_is_asked(tmp_path):
    """The instrument was not ready: the reader refused before anything moved along the row."""
    job, sim, helper, run, p, events = _job(tmp_path, auto=True,
                                            faults={"scan": {"not_ready": True}},
                                            script={J.Confirm.ROW_FAILED_STRIP: "skip"})
    p.drive(job.open())
    p.drive(job.calibrate())
    p.drive(job.align())
    p.drive(job.read_row())
    asked = [x for x in p.asked if x[1] == J.Confirm.ROW_FAILED_STRIP]
    assert asked and asked[0][2]["why"] not in J.AUTO_PATCH_REASONS
    assert job.auto_patch_tries == []
    job.close()


def test_the_row_identity_check_refusal_is_asked_not_tried(tmp_path, monkeypatch):
    """The colours say the sheet lies off: patch by patch would read the same wrong place."""
    monkeypatch.setattr(J.TableJob, "_judge_row", lambda self, plan, rec, pts: "shifted")
    job, sim, helper, run, p, events = _job(tmp_path, auto=True,
                                            script={J.Confirm.ROW_FAILED_STRIP: "skip"})
    _ready(job, p)
    p.drive(job.read_row())
    asked = [x for x in p.asked if x[1] == J.Confirm.ROW_FAILED_STRIP]
    assert asked and asked[0][2]["why"] == idn.REASON_STRIP
    assert job.auto_patch_tries == []
    job.close()


# ---- never ----------------------------------------------------------------------------------

def test_never_after_a_problem_report(tmp_path, monkeypatch):
    _broken_stream(monkeypatch)
    job, sim, helper, run, p, events = _job(tmp_path, auto=True,
                                            script={J.Confirm.ROW_FAILED_STRIP: "skip"})
    _ready(job, p)
    job.problems.append((J.PROBLEM_SOMETHING_WRONG, None, 0))
    p.drive(job.read_row())
    assert [x for x in p.asked if x[1] == J.Confirm.ROW_FAILED_STRIP]
    assert job.auto_patch_tries == []
    job.close()


def test_never_once_the_sitting_turned_guided(tmp_path, monkeypatch):
    _broken_stream(monkeypatch)
    job, sim, helper, run, p, events = _job(tmp_path, auto=True,
                                            script={J.Confirm.ROW_FAILED_STRIP: "skip"})
    _ready(job, p)
    job.turned_guided = "stopped_by_person"
    p.drive(job.read_row())
    assert [x for x in p.asked if x[1] == J.Confirm.ROW_FAILED_STRIP]
    assert job.auto_patch_tries == []
    job.close()


def test_never_when_the_calibration_is_due_for_the_patch_row(tmp_path, monkeypatch):
    _broken_stream(monkeypatch)
    job, sim, helper, run, p, events = _job(tmp_path, auto=True,
                                            script={J.Confirm.ROW_FAILED_STRIP: "skip"})
    _ready(job, p)
    real = J.TableJob._calibration_due_for
    state = {"strip_done": False}

    def due(self, n):
        return state["strip_done"] or real(self, n)

    def watch(ev):
        if ev.get("event") == "row_end" and ev.get("status") == "failed":
            state["strip_done"] = True
    job.on_progress = watch
    monkeypatch.setattr(J.TableJob, "_calibration_due_for", due)
    n_before = None
    r = p.drive(job.read_row())
    asked = [x for x in p.asked if x[1] == J.Confirm.ROW_FAILED_STRIP]
    assert asked and asked[0][2]["calibration_due"] is True
    assert job.auto_patch_tries == []
    del n_before, r
    job.close()


def test_never_after_a_stop_asked_during_the_strip(tmp_path, monkeypatch):
    """...and nothing is asked about the row either: it ends as stopped and stays to be read
    (walkthrough of 4.3.119, fault 2)."""
    _broken_stream(monkeypatch)
    job, sim, helper, run, p, events = _job(tmp_path, auto=True,
                                            script={J.Confirm.ROW_FAILED_STRIP: "skip"})
    _ready(job, p)

    def watch(ev):
        if ev.get("event") == "row_end" and ev.get("status") == "failed":
            job._pause_stop = True
    job.on_progress = watch
    r = p.drive(job.read_row())
    assert job.auto_patch_tries == [] and r.reason == "stopped_between_patches"
    assert not [x for x in p.asked if x[1] == J.Confirm.ROW_FAILED_STRIP]
    assert job.rows_left()[0] == 1 and not job._pause_stop
    job.close()


# ---- once per row ---------------------------------------------------------------------------

def test_once_a_failed_patch_try_asks_with_its_own_first_paragraph(tmp_path, monkeypatch):
    _broken_stream(monkeypatch)
    job, sim, helper, run, p, events = _job(tmp_path, auto=True,
                                            script={J.Confirm.ROW_FAILED: "skip"})
    _ready(job, p)
    calls = {"n": 0}
    real = J.TableJob._row_attempt

    def failing(self, plan, attempt, **kw):
        calls["n"] += 1
        rec = yield from real(self, plan, attempt, **kw)
        rec.update(status="failed", why="patch_reading_failed", accepted=[])
        return rec
    monkeypatch.setattr(J.TableJob, "_row_attempt", failing)
    answers = iter(["again", "skip"])
    p.on_ask = lambda person, res: person.script.__setitem__(J.Confirm.ROW_FAILED, next(answers)) \
        if res.confirm == J.Confirm.ROW_FAILED else None
    r = p.drive(job.read_row())
    asked = [x for x in p.asked if x[1] == J.Confirm.ROW_FAILED]
    assert len(asked) == 2, p.asked
    d = asked[0][2]
    assert d["after_auto"] is True and d["strip_why"] == "strip_patch_not_on_one_colour"
    # review item 4: the person's own retry failed too: its page no longer says "both ways"
    assert "after_auto" not in asked[1][2] and "strip_why" not in asked[1][2]
    assert r.ok and r.detail["status"] == "skipped"
    assert job.auto_patch_tries[0]["result"] == "failed"
    # never a second automatic try of that row in this sitting
    assert [e["event"] for e in events].count("strip_fallback") == 1
    job.close()


def test_once_per_row_a_second_strip_refusal_of_the_same_row_is_asked(tmp_path, monkeypatch):
    _broken_stream(monkeypatch)
    job, sim, helper, run, p, events = _job(tmp_path, auto=True,
                                            script={J.Confirm.ROW_FAILED_STRIP: "skip"})
    _ready(job, p)
    job.auto_patch_tried.add((job.page, 0))
    p.drive(job.read_row())
    assert [x for x in p.asked if x[1] == J.Confirm.ROW_FAILED_STRIP]
    assert job.auto_patch_tries == []
    job.close()


# ---- dual -----------------------------------------------------------------------------------

def test_dual_a_pairing_refusal_is_tried_and_gives_m1_m2_per_patch(tmp_path):
    job, sim, helper, run, p, events = _job(tmp_path, auto=True, dual=True,
                                            faults={"scan": {"uv_wrong_strip": True}})
    _ready(job, p)
    r = p.drive(job.read_row())
    assert r.ok and r.detail["row_kind"] == "spot" and r.detail["status"] == "read"
    assert r.detail["read_patch_by_patch_because"] == "strip_refused:uv_pass_wrong_strip"
    assert not [x for x in p.asked if x[1] == J.Confirm.ROW_FAILED_STRIP]
    job.close()


def test_dual_a_row_that_kept_its_m0_is_asked(tmp_path, monkeypatch):
    """Decision 3: the lamp pass is kept as M0 (only the UV pass failed): asked as today."""
    job, sim, helper, run, p, events = _job(tmp_path, auto=True, dual=True,
                                            faults={"scan": {"uv_not_ready": True}},
                                            script={J.Confirm.ROW_FAILED_STRIP: "skip"})
    _ready(job, p)
    p.drive(job.read_row())
    asked = [x for x in p.asked if x[1] == J.Confirm.ROW_FAILED_STRIP]
    assert asked
    assert job.auto_patch_tries == []
    job.close()


# ---- guided mode, and the measurement -------------------------------------------------------

@pytest.mark.parametrize("guided", [True, False], ids=["guided", "unguided"])
def test_guided_and_unguided_act_alike_and_the_values_are_measured(tmp_path, monkeypatch,
                                                                  guided):
    _broken_stream(monkeypatch)
    job, sim, helper, run, p, events = _job(tmp_path, auto=True)
    job.guided = guided
    _ready(job, p)
    r = p.drive(job.read_row())
    assert r.ok and r.detail["status"] == "read"
    assert job.turned_guided is None
    m = job.measurement()
    assert m.ok, (m.reason, m.detail)
    # the strip offer counts the row as a strip fallback
    assert any(job.strip_fallbacks.values())
    job.close()


def test_the_session_log_says_the_try_and_its_result(tmp_path, monkeypatch):
    _broken_stream(monkeypatch)
    job, sim, helper, run, p, events = _job(tmp_path, auto=True)
    _ready(job, p)
    p.drive(job.read_row())
    text = job.diag.log_path.read_text(encoding="utf-8")
    assert re.search(r"the strip was refused \(strip_patch_not_on_one_colour\) after the scan "
                     r"move reached the row end; the row is read patch by patch by itself",
                     text), text[-3000:]
    assert "auto patch fallback: row 1 of page 1 read patch by patch" in text
    job.close()
    # review N1: the session summary keeps the tries
    import json
    summ = json.loads(next(job.diag.folder.rglob("session_summary.json")).read_text("utf-8"))
    assert summ["auto_patch_tries"][0]["strip_why"] == "strip_patch_not_on_one_colour"
    assert summ["auto_patch_tries"][0]["result"] == "read"


def test_off_writes_no_auto_patch_key_into_the_session_summary(tmp_path, monkeypatch):
    import json
    _broken_stream(monkeypatch)
    job, sim, helper, run, p, events = _job(tmp_path, auto=False,
                                            script={J.Confirm.ROW_FAILED_STRIP: "skip"})
    _ready(job, p)
    p.drive(job.read_row())
    job.close()
    summ = json.loads(next(job.diag.folder.rglob("session_summary.json")).read_text("utf-8"))
    assert "auto_patch_tries" not in summ


# ---- the setting, Preferences and the window ------------------------------------------------

def test_the_setting_is_on_by_default_per_computer_and_named_in_every_header():
    from core.beta_registry import BETA_SUB_OPTIONS
    from core.settings import DEFAULTS
    from ui import i1io_table_window as W
    assert DEFAULTS[W.AUTO_PATCH_KEY] is True
    assert W.AUTO_PATCH_KEY == "i1io_table_auto_patch_fallback"
    assert W.AUTO_PATCH_KEY in BETA_SUB_OPTIONS


def test_the_setting_row_is_greyed_only_with_the_beta_off_and_saved(qapp, tmp_path):
    from PyQt6.QtCore import QSettings
    from core.settings import AppSettings
    from ui import i1io_table_window as W
    from ui.dialogs.settings_dialog import SettingsDialog, i1io_auto_patch_help
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "p.ini"), QSettings.Format.IniFormat)
    s.set("i1io_support_beta", False)
    dlg = SettingsDialog(s)
    try:
        box = dlg._i1io_auto_patch_check
        assert box in dlg.i1io_sub_rows() and dlg._i1io_auto_patch_tip in dlg.i1io_sub_rows()
        # ticked by default (2026-11-30), greyed while the i1iO Beta is off
        assert box.isChecked() and not box.isEnabled()
        dlg._i1io_support_check.setChecked(True)
        assert box.isEnabled()
        box.setChecked(False)
        dlg._save_and_close()
        assert W.auto_patch_fallback(s) is False
    finally:
        dlg.deleteLater()
    dlg = SettingsDialog(s)
    try:
        assert not dlg._i1io_auto_patch_check.isChecked()      # switched off by hand: kept
    finally:
        dlg.deleteLater()
    help_text = i1io_auto_patch_help()
    assert "**Default:** on" in help_text and "**Default:** off" not in help_text
    assert "—" not in help_text
    assert "does not ask whether to read the rest of a page patch by patch" in help_text


def test_the_window_passes_the_setting_and_says_the_try(qtbot, monkeypatch, tmp_path, settings,
                                                        caplog):
    """The real window over the simulated table, guidance off, every strip refused for its
    readings: no failed-row page, the notice says the try, the app log has its two lines."""
    import logging
    from tests.i1io_table.test_4352_guidance_off import UNGUIDED_ANSWERS, _to_done
    from tests.i1io_table.test_window import open_window
    from ui import i1io_table_window as W
    caplog.set_level(logging.INFO, logger="chromiq.events")
    _broken_stream(monkeypatch)
    settings.set(W.AUTO_PATCH_KEY, True)
    win, sim, run, p, saved, finished = open_window(qtbot, monkeypatch, tmp_path, settings,
                                                    guided=False, args=list(STRIP))
    notices: list = []
    win.notice.connect(notices.append)
    p.script.update(UNGUIDED_ANSWERS)
    shown = _to_done(p, allowed=("aimed", "start_up_arm"))
    assert "row_failed_strip" not in shown and "row_failed" not in shown
    job = sim.jobs[0]
    assert job.auto_patch_fallback is True and job.auto_patch_tries
    assert any(n.startswith("Row 1 could not be read as a strip: ") and
               "one patch at a time, by itself" in n for n in notices), notices
    # fix round: once the try has read the row, its "is now reading" notice is replaced
    from workflow import measurement_messages as M
    started = [i for i, n in enumerate(notices) if "one patch at a time, by itself" in n]
    done = M.M_I1IO_DRIVE_AUTO_PATCH_DONE.render(row=1)[1]
    assert done == "Row 1 was read patch by patch, and ChromIQ uses those values."
    assert done in notices[started[0] + 1:], notices
    msgs = [r.getMessage() for r in caplog.records]
    assert any(m.startswith("table row fallback") and "result=started" in m for m in msgs)
    assert any(m.startswith("table row fallback") and "result=read" in m for m in msgs)
    assert any(m.startswith("table session") and "auto_patch_fallback=on" in m for m in msgs)


def test_the_failed_row_page_after_the_automatic_try_says_both_ways_first(qapp):
    from workflow import measurement_messages as M
    title, body = M.M_I1IO_DRIVE_ROW_FAILED_AFTER_AUTO.render(row=3, strip_why="x")
    assert title == "Row 3 was tried in both ways"
    assert body.startswith("ChromIQ first tried to read row 3 as a strip")
    assert "M-I1IO-DRIVE-STRIP-AUTO-PATCH" in M.PROPOSED
    assert "M-I1IO-DRIVE-ROW-FAILED-AFTER-AUTO" in M.PROPOSED


@pytest.mark.parametrize("reason", ["strip_placement_not_confirmed",
                                    "strip_patch_not_on_one_colour"])
def test_the_wire_of_a_whole_page_is_the_manual_answers_when_the_first_row_is_refused(
        tmp_path, monkeypatch, reason):
    """The transition back: row 1 refused (read patch by patch), then every other row of the
    page as a strip again. The whole page's wire and instrument record are those of the manual
    answer, so nothing after the automatic try differs either."""
    from tests.i1io_table.test_job_reading import read_page, small_sheet
    runs = []
    for auto, sub in ((False, "a"), (True, "b")):
        real = stp.cut_row
        calls = {"n": 0}

        def cut(plan, outdir, fired, _real=real, _calls=calls, **kw):
            c = _real(plan, outdir, fired, **kw)
            _calls["n"] += 1
            return stp.Cut(False, reason, info=c.info) if _calls["n"] == 1 else c
        monkeypatch.setattr(stp, "cut_row", cut)
        job, sim, helper, run, p, events = _job(tmp_path / sub, sheet=small_sheet(), auto=auto)
        _ready(job, p)
        rows = read_page(job, p)
        monkeypatch.undo()
        assert len(rows) >= 2 and all(r.ok and r.detail["status"] == "read" for r in rows)
        assert [r.detail["row_kind"] for r in rows] == ["spot"] + ["strip"] * (len(rows) - 1)
        assert job.measurement().ok
        runs.append((job, sim, helper, p))
    (ja, sa, ha, pa), (jb, sb, hb, pb) = runs
    assert [x for x in pa.asked if x[1] == J.Confirm.ROW_FAILED_STRIP]
    assert not [x for x in pb.asked if x[1] == J.Confirm.ROW_FAILED_STRIP]
    assert sa.received == sb.received
    assert _instrument(ha, tmp_path / "a") == _instrument(hb, tmp_path / "b")
    for j in (ja, jb):
        j.close()


# ---- the fix round after the reviews (29 Nov) ----------------------------------------------

def test_s1_a_stop_pressed_right_after_the_refusal_ends_the_try_before_its_first_move(
        tmp_path, monkeypatch):
    """Safety review S-1: Stop pressed at the moment the automatic try is announced (the patch
    reader is still opening): no patch move and no reading follow, the row ends stopped."""
    _broken_stream(monkeypatch)
    job, sim, helper, run, p, events = _job(tmp_path, auto=True)
    _ready(job, p)
    mark: dict = {}

    def watch(ev):
        events.append(ev)
        if ev.get("event") == "strip_fallback" and ev.get("auto"):
            mark["n"], mark["reads"] = len(sim.received), helper.reads
            job.stop_at_next_pause()
    job.on_progress = watch
    r = p.drive(job.read_row())
    assert mark, "the automatic try was never started"
    after = sim.received[mark["n"]:]
    assert not any(ln.startswith(";m0") or ln.startswith(";m2") for ln in after), after
    assert helper.reads == mark["reads"]
    assert r.kind != J.Kind.OK or r.detail.get("status") != "read"
    assert job.auto_patch_tries and job.auto_patch_tries[0]["result"] == "ended"
    job.close()


@pytest.mark.parametrize("what", ["problem", "stopped_by_person"])
def test_s1_a_problem_report_after_the_refusal_ends_the_try_before_its_first_move(
        tmp_path, monkeypatch, what):
    _broken_stream(monkeypatch)
    job, sim, helper, run, p, events = _job(tmp_path, auto=True)
    _ready(job, p)
    mark: dict = {}

    def watch(ev):
        if ev.get("event") == "strip_fallback" and ev.get("auto"):
            mark["n"], mark["reads"] = len(sim.received), helper.reads
            if what == "problem":
                job.problems.append((J.PROBLEM_SOMETHING_WRONG, None, 0))
            else:
                job.stopped_by_person = True
    job.on_progress = watch
    p.drive(job.read_row())
    after = sim.received[mark["n"]:]
    assert not any(ln.startswith(";m0") for ln in after), after
    assert helper.reads == mark["reads"]
    job.close()


def test_a_whitelisted_reason_given_before_the_move_finished_is_asked(tmp_path, monkeypatch):
    """Review item 3: the reason alone is not enough; the scan move must have reached the row
    end with both arrivals confirmed. Row 1 is read as a strip (the arm is held, GO given for
    the page); row 2 fails with a listed reason BEFORE its move: asked, not tried."""
    from tests.i1io_table.test_job_reading import small_sheet
    real = J.TableJob._check_row_wavelength
    calls = {"n": 0}

    def refuse(self, *a, **k):
        calls["n"] += 1
        if calls["n"] == 2:
            raise J._RowFailed("strip_patch_not_on_one_colour", "")
        return real(self, *a, **k)
    monkeypatch.setattr(J.TableJob, "_check_row_wavelength", refuse)
    job, sim, helper, run, p, events = _job(tmp_path, sheet=small_sheet(), auto=True,
                                            script={J.Confirm.ROW_FAILED_STRIP: "skip"})
    _ready(job, p)
    r1 = p.drive(job.read_row())
    assert r1.ok and r1.detail["row_kind"] == "strip" and r1.detail["status"] == "read"
    assert job._go_page == job.page and not job._table.arm_free and not job._hands_off_due
    n0 = len(sim.received)
    p.drive(job.read_row())
    asked = [x for x in p.asked if x[1] == J.Confirm.ROW_FAILED_STRIP]
    assert asked and asked[0][2]["why"] == "strip_patch_not_on_one_colour"
    assert not any(ln.startswith(";m2") for ln in sim.received[n0:])
    assert job.auto_patch_tries == []
    job.close()


def test_decision_4_on_the_second_placement_refusal_on_a_page_is_tried_without_a_question(
        tmp_path, monkeypatch):
    """Decision 4, revised 2026-11-30 (Basti, after the owner's real-table run of 4.3.76, whose
    only interruption was this question): with the fallback on, row 1 AND row 2 refused by the
    placement check are each tried patch by patch by themselves; the "rest of the page patch
    by patch" question is never asked, and the rest of the page is not switched to patches."""
    from tests.i1io_table.test_job_reading import small_sheet
    _broken_stream(monkeypatch, stp.PLACEMENT_REASON)
    job, sim, helper, run, p, events = _job(tmp_path, sheet=small_sheet([4, 4, 4]), auto=True,
                                            script={J.Confirm.ROW_FAILED_STRIP: "skip"})
    _ready(job, p)
    rows = [p.drive(job.read_row()) for _ in range(3)]
    assert all(r.ok and r.detail["status"] == "read" for r in rows)
    assert [r.detail["row_kind"] for r in rows] == ["spot"] * 3
    assert all(r.detail["read_patch_by_patch_because"]
               == "strip_refused:" + stp.PLACEMENT_REASON for r in rows)
    assert not [x for x in p.asked if x[1] in (J.Confirm.ROW_FAILED_STRIP,
                                                J.Confirm.ROW_FAILED)]
    assert not [x for x in p.asked if x[1] == J.Confirm.GO and x[2].get("again")]
    assert [t["row"] for t in job.auto_patch_tries] == [1, 2, 3]
    assert all(t["result"] == "read" for t in job.auto_patch_tries)
    assert job.rest_offered == set() and job.rest_by_patch == set()
    assert job.placement_refused_rows[0] == {0, 1, 2}
    assert job.measurement().ok
    job.close()


def test_decision_4_off_the_second_placement_refusal_still_asks_with_the_rest_offer(
        tmp_path, monkeypatch):
    """The off net: the same page, the fallback off, asks as in 4.3.73: row 1 without the
    rest offer, row 2 with it."""
    from tests.i1io_table.test_job_reading import small_sheet
    _broken_stream(monkeypatch, stp.PLACEMENT_REASON)
    job, sim, helper, run, p, events = _job(tmp_path, sheet=small_sheet(), auto=False,
                                            script={J.Confirm.ROW_FAILED_STRIP: "skip"})
    _ready(job, p)
    p.drive(job.read_row())
    p.drive(job.read_row())
    asked = [x for x in p.asked if x[1] == J.Confirm.ROW_FAILED_STRIP]
    assert [(a[2]["row"], a[2]["offer_rest"]) for a in asked] == [(1, False), (2, True)]
    assert job.auto_patch_tries == [] and job.rest_offered == {0}
    job.close()


def test_decision_4_a_row_whose_automatic_try_also_fails_still_asks_tried_both_ways(
        tmp_path, monkeypatch):
    """With the fallback on and the rest offer gone, a SECOND placement refusal whose patch try
    fails too is asked on the patch row's failed-row page with the "tried both ways" paragraph,
    and never with the rest offer."""
    from tests.i1io_table.test_job_reading import small_sheet
    _broken_stream(monkeypatch, stp.PLACEMENT_REASON)
    job, sim, helper, run, p, events = _job(tmp_path, sheet=small_sheet(), auto=True,
                                            script={J.Confirm.ROW_FAILED: "skip"})
    _ready(job, p)
    r1 = p.drive(job.read_row())
    assert r1.ok and r1.detail["row_kind"] == "spot" and r1.detail["status"] == "read"
    real = J.TableJob._row_attempt

    def failing(self, plan, attempt, **kw):
        rec = yield from real(self, plan, attempt, **kw)
        rec.update(status="failed", why="patch_reading_failed", accepted=[])
        return rec
    monkeypatch.setattr(J.TableJob, "_row_attempt", failing)
    r2 = p.drive(job.read_row())
    assert r2.ok and r2.detail["status"] == "skipped"
    assert not [x for x in p.asked if x[1] == J.Confirm.ROW_FAILED_STRIP]
    asked = [x for x in p.asked if x[1] == J.Confirm.ROW_FAILED]
    assert len(asked) == 1 and asked[0][2]["after_auto"] is True
    assert asked[0][2]["offer_rest"] is False and asked[0][2]["row"] == 2
    assert [t["result"] for t in job.auto_patch_tries] == ["read", "failed"]
    job.close()


def test_decision_4_the_wire_of_a_page_of_placement_refusals_is_the_manual_answers(
        tmp_path, monkeypatch):
    """The wire proof for the revised decision 4: every row of a page refused by the placement
    check. (a) the fallback off, the person answers "Read it patch by patch" each time (row 2
    and on with the rest offer on the page, which they do not take) and GO; (b) the fallback
    on, nobody is asked. Table lines and instrument record identical, byte for byte."""
    from tests.i1io_table.test_job_reading import read_page, small_sheet
    runs = []
    for auto, sub in ((False, "a"), (True, "b")):
        _broken_stream(monkeypatch, stp.PLACEMENT_REASON)
        job, sim, helper, run, p, events = _job(tmp_path / sub, sheet=small_sheet([4, 4, 4]),
                                                auto=auto)
        _ready(job, p)
        rows = read_page(job, p)
        monkeypatch.undo()
        assert len(rows) == 3 and all(r.ok and r.detail["status"] == "read" for r in rows)
        assert [r.detail["row_kind"] for r in rows] == ["spot"] * 3
        assert job.measurement().ok
        runs.append((job, sim, helper, p))
    (ja, sa, ha, pa), (jb, sb, hb, pb) = runs
    offers = [x[2]["offer_rest"] for x in pa.asked if x[1] == J.Confirm.ROW_FAILED_STRIP]
    assert offers == [False, True, False]
    assert not [x for x in pb.asked if x[1] == J.Confirm.ROW_FAILED_STRIP]
    assert sa.received == sb.received
    for ln in sb.received:
        assert cl.classify((ln + "\r").encode()) is not None, ln
    assert _instrument(ha, tmp_path / "a") == _instrument(hb, tmp_path / "b")
    for j in (ja, jb):
        j.close()


def test_the_default_is_on_for_a_store_that_never_held_the_key_and_off_once_switched_off(
        tmp_path):
    """Basti, 2026-11-30: users who never touched the box get the new default (on); anyone who
    switched it off keeps it off. Preferences writes the key only when the box changes, so a
    store without the key never touched it; one switched on by hand keeps on as well."""
    from PyQt6.QtCore import QSettings
    from core.settings import AppSettings
    from ui import i1io_table_window as W
    for stored, want in ((None, True), (False, False), (True, True),
                         ("false", False), ("true", True)):
        s = AppSettings()
        s._qs = QSettings(str(tmp_path / f"{stored}.ini"), QSettings.Format.IniFormat)
        if stored is not None:
            s._qs.setValue(W.AUTO_PATCH_KEY, stored)
        assert W.auto_patch_fallback(s) is want, (stored, want)
        assert bool(s.get(W.AUTO_PATCH_KEY)) is want


def test_the_default_unchanged_box_writes_nothing(qapp, tmp_path):
    """Opening and saving Preferences without touching the box leaves the key out of the
    store, so a later change of the default reaches this person too."""
    from PyQt6.QtCore import QSettings
    from core.settings import AppSettings
    from ui import i1io_table_window as W
    from ui.dialogs.settings_dialog import SettingsDialog
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "p.ini"), QSettings.Format.IniFormat)
    s.set("i1io_support_beta", True)
    dlg = SettingsDialog(s)
    try:
        assert dlg._i1io_auto_patch_check.isChecked()
        dlg._save_and_close()
    finally:
        dlg.deleteLater()
    assert s._qs.value(W.AUTO_PATCH_KEY, None) is None
    assert W.auto_patch_fallback(s) is True


@pytest.mark.parametrize("cond", ["aims_void", "hands_off_due", "only_home", "go_page",
                                  "arm_free", "accepted"])
def test_never_for_each_other_condition(tmp_path, monkeypatch, cond):
    """Each remaining "never" condition of _auto_patch_due, set right after the strip failed."""
    _broken_stream(monkeypatch)
    job, sim, helper, run, p, events = _job(tmp_path, auto=True,
                                            script={J.Confirm.ROW_FAILED_STRIP: "skip"})
    _ready(job, p)
    if cond == "accepted":
        real = J.TableJob._strip_attempt

        def keep_one(self, plan, attempt):
            rec = yield from real(self, plan, attempt)
            rec["accepted"] = [{"loc": plan.patches[0].loc}]
            return rec
        monkeypatch.setattr(J.TableJob, "_strip_attempt", keep_one)

    def watch(ev):
        if ev.get("event") == "row_end" and ev.get("status") == "failed":
            if cond == "aims_void":
                job.aims_void = True
            elif cond == "hands_off_due":
                job._hands_off_due = True
            elif cond == "only_home":
                job.only_home = True
            elif cond == "go_page":
                job._go_page = None
            elif cond == "arm_free":
                job._table.arm_free = True
    job.on_progress = watch
    try:
        p.drive(job.read_row())
    except AssertionError:
        pass                                 # an answer the state no longer offers: fine here
    assert job.auto_patch_tries == []
    job.close()


@pytest.mark.parametrize("cond", ["aims_void", "hands_off_due", "go_page", "pause_stop",
                                  "turned_guided", "calibration_due", "only_home", "arm_free"])
def test_never_for_each_condition_on_the_pages_second_placement_refusal(tmp_path, monkeypatch,
                                                                         cond):
    """Fix round 2026-11-30 (safety review, should-fix 1): the newly allowed path is the
    automatic try at a page's SECOND placement refusal (until 4.3.76 that row was asked with the
    rest offer). Every guard is proved there too: row 1 is tried and read; the guard is set right
    after row 2's strip failed; row 2 gets no automatic try. And (nit 2) where row 2 is asked,
    the question carries the 4.3.54 rest offer again, because the try was not due."""
    from tests.i1io_table.test_job_reading import small_sheet
    _broken_stream(monkeypatch, stp.PLACEMENT_REASON)
    job, sim, helper, run, p, events = _job(tmp_path, sheet=small_sheet([4, 4, 4]), auto=True,
                                            script={J.Confirm.ROW_FAILED_STRIP: "skip"})
    _ready(job, p)
    r1 = p.drive(job.read_row())
    assert r1.ok and r1.detail["row_kind"] == "spot" and r1.detail["status"] == "read"
    assert [t["row"] for t in job.auto_patch_tries] == [1]
    real_due = J.TableJob._calibration_due_for
    state = {"on": False}
    monkeypatch.setattr(J.TableJob, "_calibration_due_for",
                        lambda self, n: (cond == "calibration_due" and state["on"])
                        or real_due(self, n))

    def watch(ev):
        if ev.get("event") == "row_end" and ev.get("status") == "failed" and not state["on"]:
            state["on"] = True
            if cond == "aims_void":
                job.aims_void = True
            elif cond == "hands_off_due":
                job._hands_off_due = True
            elif cond == "go_page":
                job._go_page = None
            elif cond == "pause_stop":
                job._pause_stop = True
            elif cond == "turned_guided":
                job.turned_guided = "stopped_by_person"
            elif cond == "only_home":
                job.only_home = True
            elif cond == "arm_free":
                job._table.arm_free = True
    job.on_progress = watch
    try:
        p.drive(job.read_row())
    except AssertionError:
        pass                                 # an answer the state no longer offers: fine here
    assert state["on"], "row 2's strip did not fail"
    assert [t["row"] for t in job.auto_patch_tries] == [1], job.auto_patch_tries
    asked = [x for x in p.asked if x[1] == J.Confirm.ROW_FAILED_STRIP]
    if cond in ("aims_void", "hands_off_due", "go_page", "turned_guided", "calibration_due"):
        assert len(asked) == 1, p.asked
    for a in asked:
        assert a[2]["row"] == 2 and a[2]["offer_rest"] is True, a[2]
    job.close()


def test_the_rest_offer_is_kept_when_the_automatic_try_is_not_due(tmp_path, monkeypatch):
    """Nit 2: fallback on, a sitting turned guided before the page: no row is tried by itself,
    so row 1 is asked plainly and row 2 (the second placement refusal) WITH the rest offer, as
    in 4.3.76."""
    from tests.i1io_table.test_job_reading import small_sheet
    _broken_stream(monkeypatch, stp.PLACEMENT_REASON)
    job, sim, helper, run, p, events = _job(tmp_path, sheet=small_sheet(), auto=True,
                                            script={J.Confirm.ROW_FAILED_STRIP: "skip"})
    _ready(job, p)
    job.turned_guided = "stopped_by_person"
    p.drive(job.read_row())
    p.drive(job.read_row())
    asked = [x for x in p.asked if x[1] == J.Confirm.ROW_FAILED_STRIP]
    assert [(a[2]["row"], a[2]["offer_rest"]) for a in asked] == [(1, False), (2, True)]
    assert job.auto_patch_tries == [] and job.rest_offered == {0}
    job.close()


def _ti3_rows(path) -> "list[str]":
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    body = text.split("\nBEGIN_DATA\n", 1)[1].split("\nEND_DATA", 1)[0]
    return [ln.strip() for ln in body.strip().splitlines()]


@pytest.mark.parametrize("dual", [False, True], ids=["single", "dual"])
def test_the_written_measurement_is_the_manual_answers(tmp_path, monkeypatch, dual):
    """Review item 3: the .ti3 the automatic try leads to holds the same rows as the one the
    manual answer leads to (and, for dual, the same M1 / M2 condition files)."""
    faults = {"scan": {"uv_wrong_strip": True}} if dual else None
    out = []
    for auto, sub in ((False, "a"), (True, "b")):
        if not dual:
            _broken_stream(monkeypatch)
        job, sim, helper, run, p, events = _job(tmp_path / sub, auto=auto, dual=dual,
                                                faults=faults)
        _ready(job, p)
        r = p.drive(job.read_row())
        monkeypatch.undo()
        assert r.ok and r.detail["status"] == "read" and r.detail["row_kind"] == "spot"
        m = job.measurement()
        assert m.ok, (m.reason, m.detail)
        main = run.i1io_table_measurement(RS.STAMP)
        files = {"main": _ti3_rows(main)}
        for f in sorted((main.parent / "conditions").glob("*-M?.ti3")):
            files[f.stem[-2:]] = _ti3_rows(f)
        assert files
        out.append(files)
        job.close()
    assert out[0] == out[1]
    if dual:
        assert {"M1", "M2"} <= set(out[1]), sorted(out[1])   # the M1 / M2 files too
    assert all(len(v) > 1 for v in out[1].values())


def test_dual_both_pairing_reasons(tmp_path):
    """uv_pass_wrong_strip is tried by itself; uv_pass_no_uv_light (it can point at the UV LED)
    asks as in 4.3.73 (L-1)."""
    job, sim, helper, run, p, events = _job(tmp_path / "a", auto=True, dual=True,
                                            faults={"scan": {"uv_no_light": True}},
                                            script={J.Confirm.ROW_FAILED_STRIP: "skip"})
    _ready(job, p)
    p.drive(job.read_row())
    asked = [x for x in p.asked if x[1] == J.Confirm.ROW_FAILED_STRIP]
    assert asked and asked[0][2]["why"] == "uv_pass_no_uv_light"
    assert job.auto_patch_tries == []
    job.close()
    assert "uv_pass_wrong_strip" in J.AUTO_PATCH_REASONS
    assert "uv_pass_no_uv_light" not in J.AUTO_PATCH_REASONS


def test_dual_a_missing_readings_file_is_asked(tmp_path, monkeypatch):
    """L-1: a dual pass that left no readings file is the instrument's matter, not the data's."""
    from workflow.i1io.table import scan as sc
    real = sc.run_row

    def run_row(d, scan, plan, log, folder, *a, **k):
        res = real(d, scan, plan, log, folder, *a, **k)
        if k.get("uv_pass"):
            f = Path(folder) / f"{plan.name}.spec.csv"
            if f.exists():
                f.unlink()
        return res
    monkeypatch.setattr(sc, "run_row", run_row)
    job, sim, helper, run, p, events = _job(tmp_path, auto=True, dual=True,
                                            script={J.Confirm.ROW_FAILED_STRIP: "skip"})
    _ready(job, p)
    p.drive(job.read_row())
    asked = [x for x in p.asked if x[1] == J.Confirm.ROW_FAILED_STRIP]
    assert asked and asked[0][2]["why"] == "strip_readings_unreadable", asked
    assert job.auto_patch_tries == []
    job.close()


@pytest.mark.parametrize("case", ["plain", "m0_kept", "not_written", "page_beside"])
def test_the_after_auto_paragraph_only_on_the_plain_failed_row_page(qtbot, monkeypatch,
                                                                     tmp_path, case):
    """Review item 1: the M0-only, M1 / M2 not written and page-beside pages keep their own
    titles and words; only the plain failed-row page says "tried in both ways", first."""
    from types import SimpleNamespace as NS
    from PyQt6.QtCore import QSettings
    from core.settings import AppSettings
    from tests.i1io_table.test_window import open_window
    from workflow import measurement_messages as M
    st = AppSettings()
    st._qs = QSettings(str(tmp_path / "w.ini"), QSettings.Format.IniFormat)
    win, sim, run, p, saved, finished = open_window(qtbot, monkeypatch, tmp_path, st)
    win._row_label = lambda _page, row: str(row)       # (rows this small sheet does not have)
    detail = {"row": 3, "page": 1, "why": "patch_reading_failed", "again_allowed": True,
              "after_auto": True, "strip_why": stp.PLACEMENT_REASON, "read": 0,
              "patches": 10, "kind": "spot"}
    if case == "m0_kept":
        detail["m0_kept"] = True
    elif case == "not_written":
        detail["why"] = "dual_conditions_not_written"
    elif case == "page_beside":
        detail.update(why=idn.REASON_PAGE, only_end=True)
    win._ask(NS(kind="needs_confirmation", confirm="row_failed", step="read_row",
                choices=(), detail=detail))
    text, title = win._text.text(), win._title.text()
    first = M.M_I1IO_DRIVE_ROW_FAILED_AFTER_AUTO.render(row=3, strip_why="x")[1]
    lead = first.split(":")[0]
    if case == "plain":
        assert title == "Row 3 was tried in both ways"
        assert text.startswith(lead)
    else:
        assert title != "Row 3 was tried in both ways"
        assert lead not in text


@pytest.mark.parametrize("result", ["read", "failed", "ended"])
def test_the_try_notice_is_replaced_when_the_try_ends(qtbot, monkeypatch, tmp_path, result):
    """Fix round (the proof picture): the automatic try's notice never outlives the try. Read:
    one result line; failed or ended: the notice area is given back (the page speaks)."""
    from PyQt6.QtCore import QSettings
    from core.settings import AppSettings
    from tests.i1io_table.test_window import open_window
    from workflow import measurement_messages as M
    st = AppSettings()
    st._qs = QSettings(str(tmp_path / "w.ini"), QSettings.Format.IniFormat)
    win, sim, run, p, saved, finished = open_window(qtbot, monkeypatch, tmp_path, st)
    win._row_label = lambda _page, row: str(row)       # (rows this small sheet does not have)
    notices: list = []
    win.notice.connect(notices.append)
    win._auto_patch_event({"event": "strip_fallback", "auto": True, "page": 1, "row": 4,
                           "strip_why": stp.PLACEMENT_REASON, "patches": 12})
    win._auto_patch_event({"event": "auto_patch_result", "page": 1, "row": 4, "result": result,
                           "strip_why": stp.PLACEMENT_REASON, "patches": 12, "seconds": 3.0,
                           "why": None if result == "read" else "patch_reading_failed"})
    assert len(notices) == 2 and notices[0].startswith("Row 4 could not be read as a strip")
    if result == "read":
        assert notices[1] == M.M_I1IO_DRIVE_AUTO_PATCH_DONE.render(row=4)[1]
    else:
        assert notices[1] == ""
    # any other progress event leaves the notice alone (the older notices are unchanged)
    win._auto_patch_event({"event": "row_end", "row": 4, "status": "read"})
    win._auto_patch_event({"event": "strip_fallback", "row": 5, "why": "strip_row_too_long"})
    assert len(notices) == 2


def test_decision_4_the_window_with_the_untouched_default_asks_nothing_on_placement_refusals(
        qtbot, monkeypatch, tmp_path, settings):
    """The real window over the simulated table, the key never written (the default, ON since
    2026-11-30), every strip refused by the row placement check: the page runs to its ending
    with no failed-row page at all, the rest offer included; every row read patch by patch."""
    from tests.i1io_table.test_window import open_window
    from ui import i1io_table_window as W
    settings._qs.remove(W.AUTO_PATCH_KEY)      # never touched (the worker's store is shared)
    assert settings._qs.value(W.AUTO_PATCH_KEY, None) is None
    real = stp.cut_row
    monkeypatch.setattr(stp, "cut_row", lambda plan, outdir, fired, **kw: stp.Cut(
        False, stp.PLACEMENT_REASON, info=real(plan, outdir, fired, **kw).info))
    win, sim, run, person, saved, finished = open_window(
        qtbot, monkeypatch, tmp_path, settings, asking=False, args=list(STRIP))
    page = person.drive_until(("row_failed_strip", "row_failed", "end_of_session"))
    assert page == "end_of_session", win.pages_shown
    assert "row_failed_strip" not in win.pages_shown and "row_failed" not in win.pages_shown
    job = sim.jobs[0]
    assert job.auto_patch_fallback is True
    assert len(job.auto_patch_tries) >= 2
    assert all(t["result"] == "read" for t in job.auto_patch_tries)
    assert job.rest_offered == set() and len(job.placement_refused_rows[0]) >= 2
