"""1 Dec 2026: EVERY FIRMWARE OF THE i1iO 2 IS ACCEPTED.

A second i1iO 2 owner (issue 129, comment 7307243188) was refused by 4.3.80 as
"not_the_recorded_table": his table answered a1 with 005D010802 (firmware 1.08), the recording
has 005D010702 (firmware 1.07). The owner's ruling, Basti, 1 Dec 2026: "you cant refuse a table
because it is not the recorded one."

a1 is 00 5D (the model), the firmware's major and minor byte, then 02. Every firmware of that
model is accepted and named in the logs; an answer that is no i1iO 2's still stops before
anything moves. The lines ChromIQ sends do not change with the firmware: proved here byte for
byte against the recorded table's firmware on the simulated table.
"""
from __future__ import annotations

import logging

import pytest

from tests.i1io_table import job_harness as H
from tests.i1io_table import session_sim as sim_mod
from tests.i1io_table.test_4352_guidance_off import _session_log, _to_done, _unguided
from tests.i1io_table.test_window import open_window, settings  # noqa: F401 (the fixture)
from tests.i1io_table.window_sim import WindowSim
from ui import i1io_table_window as W
from workflow.i1io.table import job as J
from workflow.i1io.table import session_table as tbl

MOVES = ("m0", "m1", "m2", "i1", "i0")


def _moves(lines):
    return [ln for ln in lines if ln[1:3] in MOVES]


def _done_line(cid: str, data: str) -> str:
    body = f":${cid}0{data}"
    return body + tbl.checksum(body).upper()


# ---- the answer's fields -------------------------------------------------------------------------

@pytest.mark.parametrize("a1, firmware", [
    ("005D010702", "1.07"),          # the recorded table
    ("005D010802", "1.08"),          # the second owner's real table (issue 129)
    ("005D010902", "1.09"),          # any other firmware of the model
    ("005D010A02", "1.10"),
    ("005D020002", "2.00"),
])
def test_every_firmware_of_the_model_is_an_i1io2(a1, firmware):
    assert tbl.table_firmware(a1) == firmware
    reply = tbl.parse_done(_done_line("a1", a1), "identity")
    assert reply.data == a1


@pytest.mark.parametrize("a1", [
    "005D010800",                    # the simulator's "identity" fault: the model's last byte
    "005E010702",                    # another model
    "00A1000100",
    "0000000000",
])
def test_an_answer_that_is_no_i1io2_s_is_refused(a1):
    assert tbl.table_firmware(a1) is None
    with pytest.raises(tbl.ProtocolError) as e:
        tbl.parse_done(_done_line("a1", a1), "identity")
    assert str(e.value).startswith(f"the table answered a1 with {a1}")
    assert J.doubt_id(str(e.value)) == "not_an_i1io2_table"


def test_the_recorded_identity_is_kept_and_no_longer_an_exact_check():
    assert tbl.RECORDED_IDENTITY == sim_mod.IDENTITY == "005D010702"
    assert tbl.table_firmware(tbl.RECORDED_IDENTITY) == tbl.RECORDED_FIRMWARE
    assert "identity" not in tbl.EXACT_DATA
    # 1 Dec 2026 (the owner: "only write it into the log"): k2 is no longer an exact check
    assert "k2" not in tbl.EXACT_DATA
    assert tbl.RECORDED_K2 == sim_mod.K2


# ---- the job on the simulated table --------------------------------------------------------------

STEPS = ["open", "align", "home"]


def test_a_firmware_108_table_gets_exactly_the_lines_a_107_table_gets():
    res7, _job7, sim7, _p = H.run_steps(STEPS)
    res8, job8, sim8, _p = H.run_steps(STEPS, identity=sim_mod.IDENTITY_FW108)
    assert [r.kind for r in res8] == [r.kind for r in res7]
    assert all(r.ok for r in res8[:-1]), [(r.step, r.reason) for r in res8]
    assert _moves(sim8.received), "the arm moved on the 1.08 table"
    assert sim8.received == sim7.received
    assert sim8.violations == []
    assert job8._table.firmware == "1.08"


def test_a_table_that_is_no_i1io2_stops_after_its_first_answer_and_nothing_moves():
    job, sim, _t = H.make_job()
    sim.inject("identity", "a1")
    r = H.Person(job, sim).drive(job.open())
    assert r.kind == J.Kind.STOPPED and r.reason == "not_an_i1io2_table"
    assert r.detail.get("answer") == "005D010800"
    assert sim.received == [";a133"] and not _moves(sim.received)


def test_a_k2_answer_never_seen_is_accepted_and_only_logged():
    """1 Dec 2026, the owner: "could we be less strict on this answer anyway and only write it
    into the log?" A well-formed k2 nobody has seen goes on, byte for byte as the recorded
    table, and is named in the session log."""
    res7, _job7, sim7, _p = H.run_steps(STEPS)
    res, job, sim, _p = H.run_steps(STEPS, identity=sim_mod.IDENTITY_FW108,
                                    k2="0B600000000014")
    assert [r.kind for r in res] == [r.kind for r in res7]
    assert all(r.ok for r in res[:-1]), [(r.step, r.reason) for r in res]
    assert sim.received == sim7.received and sim.violations == []
    assert job._table.k2_answer == "0B600000000014" and job._table.k2_known is False
    session = "\n".join(job.diag.lines)
    assert ("the table describes itself with k2 = 0B600000000014, an answer ChromIQ has not "
            "seen from an i1iO 2 so far") in session


# ---- 1 Dec 2026: the second owner's table, exactly as it answered (issue 129, 7321428090) -------

def test_the_second_owner_s_k2_is_a_known_answer_with_its_source():
    assert tbl.k2_known(sim_mod.K2_SECOND) and tbl.k2_known(sim_mod.K2)
    assert "7321428090" in tbl.KNOWN_K2[sim_mod.K2_SECOND]
    assert not tbl.k2_known("0B600000000014")
    reply = tbl.parse_done(_done_line("k2", sim_mod.K2_SECOND), "k2")
    assert reply.data == "0B40000000000C"


def test_his_exact_answers_go_on_and_get_exactly_the_recorded_table_s_lines():
    """a1 005D010802, a1 005D010802, k2 0B40000000000C (his 4.3.83 session.log): the START goes
    on, and the table gets byte for byte what the recorded table gets."""
    res7, _job7, sim7, _p = H.run_steps(STEPS)
    res, job, sim, _p = H.run_steps(STEPS, identity=sim_mod.IDENTITY_FW108,
                                    k2=sim_mod.K2_SECOND)
    assert sim.received[:3] == [";a133", ";a133", ";k228"]
    assert [r.kind for r in res] == [r.kind for r in res7]
    assert all(r.ok for r in res[:-1]), [(r.step, r.reason) for r in res]
    assert _moves(sim.received)
    assert sim.received == sim7.received and sim.violations == []
    t = job._table
    assert (t.firmware, t.k2_answer, t.k2_known) == ("1.08", "0B40000000000C", True)
    session = "\n".join(job.diag.lines)
    assert "the table's firmware is 1.08" in session
    assert ("the table describes itself with k2 = 0B40000000000C, an answer a real i1iO 2 has "
            "given before") in session
    assert "a1 = 005D010802, k2 = 0B40000000000C" in session
    assert job.reach_diag["model"]["k2"] == "0B40000000000C"


@pytest.mark.parametrize("fault", ["k2_short", "k2_not_hex", "status", "bad_checksum",
                                   "no_answer"])
def test_a_malformed_k2_still_stops_before_anything_moves(fault):
    job, sim, _t = H.make_job(identity=sim_mod.IDENTITY_FW108, k2=sim_mod.K2_SECOND)
    sim.inject(fault, "k2")
    r = H.Person(job, sim).drive(job.open())
    assert r.kind == J.Kind.STOPPED, (r.kind, r.reason)
    assert sim.received == [";a133", ";a133", ";k228"]
    assert not _moves(sim.received)
    if fault in ("k2_short", "k2_not_hex"):
        assert r.reason == "table_describes_itself_differently"
    # the firmware was written in plain words before the stop
    session = "\n".join(job.diag.lines)
    assert "the table's firmware is 1.08" in session
    i_fw = session.index("the table's firmware is 1.08")
    i_stop = session.index("nothing more is sent")
    assert i_fw < i_stop


def test_a_k2_of_the_wrong_length_is_named_in_the_stop():
    job, sim, _t = H.make_job(identity=sim_mod.IDENTITY_FW108, k2=sim_mod.K2_SECOND)
    sim.inject("k2_short", "k2")
    H.Person(job, sim).drive(job.open())
    session = "\n".join(job.diag.lines)
    assert "answer to k2 has 12 data characters, expected 14 (0B4000000000)" in session


# ---- the logs ------------------------------------------------------------------------------------

def test_the_firmware_is_in_the_session_log_at_start(tmp_path):
    job, sim, _t = H.make_job(identity=sim_mod.IDENTITY_FW108, folder=tmp_path)
    r = H.Person(job, sim).drive(job.open())
    assert r.ok and r.detail.get("firmware") == "1.08"
    session = "\n".join(job.diag.lines)
    assert "the table's firmware is 1.08 (ChromIQ's recordings were made with 1.07" in session


def _app_firmware_lines(caplog):
    return [r.getMessage() for r in caplog.records
            if r.getMessage().startswith("table firmware")]


@pytest.mark.parametrize("identity, firmware, words", [
    (sim_mod.IDENTITY_FW108, "1.08", "The table reports firmware 1.08. ChromIQ's recordings were "
                                     "made on firmware 1.07"),
    (sim_mod.IDENTITY, "1.07", "the firmware ChromIQ's recordings were made on"),
])
def test_the_firmware_is_in_the_app_log_at_start(qtbot, monkeypatch, tmp_path, settings, caplog,
                                                 identity, firmware, words):
    caplog.set_level(logging.INFO, logger="chromiq.events")
    sim = WindowSim(identity=identity)
    win, sim, run, p, *_ = _unguided(qtbot, monkeypatch, tmp_path, settings, sim=sim)
    _to_done(p)
    app = _app_firmware_lines(caplog)
    assert len(app) == 1, app
    assert f"firmware={firmware}" in app[0] and "recorded=1.07" in app[0] and words in app[0]
    assert "k2=0B600000000013" in app[0] and "k2_known=yes" in app[0]


def test_firmware_and_an_unseen_k2_are_in_the_app_log(qtbot, monkeypatch, tmp_path, settings,
                                                      caplog):
    caplog.set_level(logging.INFO, logger="chromiq.events")
    sim = WindowSim(identity=sim_mod.IDENTITY_FW108, k2="0B600000000014")
    win, sim, run, p, *_ = _unguided(qtbot, monkeypatch, tmp_path, settings, sim=sim)
    _to_done(p)
    app = _app_firmware_lines(caplog)
    assert len(app) == 1, app
    assert "firmware=1.08" in app[0] and "k2=0B600000000014" in app[0]
    assert "k2_known=no" in app[0] and "only logged" in app[0]
    assert sim.sim.violations == []


def test_firmware_is_in_the_app_log_even_when_k2_stops_the_start(qtbot, monkeypatch, tmp_path,
                                                                settings, caplog):
    caplog.set_level(logging.INFO, logger="chromiq.events")
    sim = WindowSim(identity=sim_mod.IDENTITY_FW108, table_faults=[("k2_not_hex", "k2")])
    win, sim, run, p, *_ = open_window(qtbot, monkeypatch, tmp_path, settings, sim=sim)
    p.drive_until(("stopped", "refused", "done"))
    app = _app_firmware_lines(caplog)
    assert len(app) == 1 and "firmware=1.08" in app[0], app
    assert not _moves(sim.sim.received)


# ---- what the person reads -----------------------------------------------------------------------

@pytest.mark.parametrize("rid", ["not_an_i1io2_table", "table_describes_itself_differently"])
@pytest.mark.parametrize("detail", [{"answer": "005D010800"}, {}])
def test_the_sentences_are_their_own_and_plain(rid, detail):
    text = W.reason_text(rid, detail)
    assert "could not do this step" not in text
    assert "—" not in text
    assert "recorded" not in text
    assert "sent nothing that moves the arm" in text
    if detail:
        assert "005D010800" in text


def test_the_window_measures_a_whole_page_on_a_firmware_108_table(qtbot, monkeypatch, tmp_path,
                                                                  settings):
    sim = WindowSim(identity=sim_mod.IDENTITY_FW108)
    win, sim, run, p, *_ = _unguided(qtbot, monkeypatch, tmp_path, settings, sim=sim)
    _to_done(p)
    assert sim.sim.violations == []
    assert _moves(sim.sim.received)
    p.press("Close")
    assert "the table's firmware is 1.08" in _session_log(run)


def test_the_window_names_the_answer_of_a_table_that_is_no_i1io2(qtbot, monkeypatch, tmp_path,
                                                                 settings):
    sim = WindowSim(table_faults=[("identity", "a1")])
    win, sim, run, p, *_ = open_window(qtbot, monkeypatch, tmp_path, settings, sim=sim)
    p.drive_until(("stopped", "refused", "done"))
    text = win._text.text()
    assert "could not do this step" not in text
    assert "005D010800" in text and "not the answer of an i1iO 2" in text
    assert sim.sim.received == [";a133"]


# ---- safety review (1 Dec 2026): the opening's other self-description checks --------------------

@pytest.mark.parametrize("fault", ["memory_bad_start", "memory_short"])
def test_a_memory_block_never_seen_stops_before_anything_moves_with_its_own_sentence(fault):
    """The memory block's start and length are checked as before (not loosened), but the stop
    gets the plain "describes itself differently" sentence, not "could not do this step", and
    the block (which holds the serial field) is never quoted."""
    job, sim, _t = H.make_job(identity=sim_mod.IDENTITY_FW108)
    sim.inject(fault, "u8")
    r = H.Person(job, sim).drive(job.open())
    assert r.kind == J.Kind.STOPPED and r.reason == "table_describes_itself_differently"
    assert "answer" not in r.detail
    assert not _moves(sim.received)
    text = W.reason_text(r.reason, r.detail)
    assert "could not do this step" not in text
    assert "sent nothing that moves the arm" in text


@pytest.mark.parametrize("reason, rid", [
    ("answer to a1 has 12 data characters, expected 10", "not_an_i1io2_table"),
    ("answer to k2 has 16 data characters, expected 14", "table_describes_itself_differently"),
    ("answer to u8 has 10 data characters, expected 512", "table_describes_itself_differently"),
    ("the table's memory block does not start as recorded", "table_describes_itself_differently"),
])
def test_the_opening_length_and_memory_checks_have_their_own_ids(reason, rid):
    assert J.doubt_id(reason) == rid
