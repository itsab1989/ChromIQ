"""4.3.124 (Sebastian, 2026-12-23): on the i1iO table a flagged patch that is read again on the SAME
aims confirms nothing.

If the arm stood beside the patch, it stands there again and reads the same wrong colour. So the
patch stays red, is not kept as confirmed, and the "Sheet not moved" check does not trust it. After
new aims everything is as before (#182 K4), and so is every reading made by hand.
"""
from __future__ import annotations

import pytest

from tests import test_k182_k3_k4_overlay_and_memory as K4
from tests.i1io_table import test_4418_reuse_aims as SQ
from tests.i1io_table import test_4419_hex_aim_check as HX
from tests.i1io_table.test_4418_reuse_aims import table  # noqa: F401 - a fixture
from tests.i1io_table.test_4419_hex_aim_check import charts  # noqa: F401 - a fixture
from tests.i1io_table.test_job_ending import job_on
from tests.i1io_table.test_job_reading import read_page, ready_to_read
from workflow import confirmed_patches as cp
from workflow import measurement_messages as M
from workflow.i1io.table import reuse_aims as ra
from workflow.patch_flags import FLAG_CONFIRMED, FLAG_CORRECTED, FLAG_RED, FlagJudge

LAB, EXP = (30.0, 10.0, 5.0), (50.0, 0.0, 0.0)
OTHER = (30.0, 40.0, 5.0)


@pytest.fixture(autouse=True)
def _no_record_before_or_after():
    ra.put(None)
    yield
    ra.put(None)


# ---- the judge ----------------------------------------------------------------------------------

def _judge(judge, lab=LAB, flagged=True, live=True, **kw):
    return judge.judge("A1", EXP, lab, 22.0 if flagged else 1.0, flagged, live=live, limit=10.0,
                       **kw)


def test_the_same_colour_on_the_same_aims_confirms_nothing_and_on_new_aims_it_does():
    j = FlagJudge()
    assert _judge(j).flag is FLAG_RED
    for _ in range(3):                                # however often it is read there
        v = _judge(j, same_aims=True)
        assert v.flag is FLAG_RED and v.same_aims and j.confirmed == [] and j.export() == {}
    v = _judge(j)                                     # aimed anew
    assert v.flag == FLAG_CONFIRMED and not v.same_aims and j.confirmed == ["A1"]


def test_the_rest_of_the_re_read_rules_holds_on_the_same_aims():
    j = FlagJudge()
    _judge(j)
    v = _judge(j, OTHER, same_aims=True)              # another colour: the readings do not agree
    assert v.flag is FLAG_RED and v.unsettled and not v.same_aims
    j = FlagJudge()
    _judge(j)
    assert _judge(j, EXP, flagged=False, same_aims=True).flag == FLAG_CORRECTED


def test_what_was_confirmed_before_stays_confirmed():
    j = FlagJudge()
    _judge(j)
    _judge(j)
    kept = j.export()
    again = FlagJudge()
    again.load(kept)                                  # an existing .confirmed.json
    assert _judge(again, live=False).flag == FLAG_CONFIRMED
    v = _judge(again, same_aims=True)
    assert v.flag == FLAG_CONFIRMED and not v.same_aims and again.confirmed == ["A1"]
    # a clearly different colour takes it away, as ever, and does not confirm itself there
    _judge(again, OTHER, same_aims=True)
    v = _judge(again, OTHER, same_aims=True)
    assert v.flag is FLAG_RED and again.confirmed == []


def test_the_reason_is_still_known_when_the_file_is_shown_after_the_sitting():
    j = FlagJudge()
    _judge(j)
    _judge(j, same_aims=True)
    j.reset()
    v = _judge(j, live=False)
    assert v.flag is FLAG_RED and v.same_aims
    j.reset()
    assert not _judge(j, OTHER, live=False).same_aims      # another measurement: not said


# ---- the table says which patches ---------------------------------------------------------------

def _place(tmp_path, kind):
    from core.file_manager import Project
    proj = Project.create(tmp_path / "Same-Aims", "Same-Aims")
    run = proj.current_run()
    run.ensure_dir()
    if kind == "calibration":
        proj.calibration.ensure_dir()
        return proj.calibration
    if kind == "verification":
        run.verifications_dir.mkdir(parents=True, exist_ok=True)
        return run.verification_chart()
    return run


def _listen(job):
    seen = []
    job.on_progress = seen.append
    return seen


def _same(seen):
    return [bool(e.get("same_aims")) for e in seen if e["event"] == "patch_read"]


@pytest.mark.parametrize("kind", ["profile", "calibration", "verification"])
@pytest.mark.parametrize("dual", [False, True])
def test_squares_a_row_read_again_in_the_sitting(tmp_path, table, kind, dual):  # noqa: F811
    from tests.i1io_table.test_dual_table import dual_setup
    sheet = SQ._sheet(**(SQ.DUAL_SHEET if dual else {}))
    job, sim, _h, p = job_on(_place(tmp_path, kind), tmp_path / "s", sheet=sheet, stamp=SQ.FIRST)
    if dual:
        job.dual = dual_setup("M2")
    assert job.set_options([]).ok and job.row_kind == "strip"
    ready_to_read(job, p)
    seen = _listen(job)
    assert all(r.ok for r in read_page(job, p))
    assert _same(seen) and not any(_same(seen))
    del seen[:]
    assert p.drive(job.read_row(2)).ok
    assert len(_same(seen)) == len(SQ._row_locs(sheet)) and all(_same(seen))
    assert sim.violations == []


@pytest.mark.parametrize("kind", ["profile", "calibration", "verification"])
def test_squares_refine_with_the_sheet_not_moved_and_aimed_anew(tmp_path, table, kind):  # noqa: F811
    place, sheet = _place(tmp_path, kind), SQ._sheet()
    SQ._first_sitting(place, tmp_path, sheet)
    assert set(ra.peek()["read_on"]) == SQ._page_locs(sheet)
    got = {}
    for stamp, anew in ((SQ.REFINE, False), ("20261223-120000", True)):
        job, _sim, _h, p = SQ._refine(place, tmp_path, sheet, stamp=stamp)
        if anew:
            ready_to_read(job, p)
        else:
            SQ._reuse(job, p)
        seen = _listen(job)
        assert all(r.ok for r in read_page(job, p)) and job.save().ok
        assert p.drive(job.home()).ok
        job.close()
        got[anew] = _same(seen)
        # handed on: the whole first sitting's patches, or only those read on the new aims
        assert set(ra.peek()["read_on"]) == (SQ._flagged(sheet) if anew else SQ._page_locs(sheet))
    assert got == {False: [True, True], True: [False, False]}


@pytest.mark.parametrize("shape", ["straight", "zigzag"])
@pytest.mark.parametrize("kind", ["profile", "calibration", "verification"])
def test_hexagons_patch_by_patch(tmp_path, charts, shape, kind):  # noqa: F811
    ch = charts(shape)
    place = HX._place(tmp_path, ch, kind)
    HX._first(tmp_path, ch, place)
    got = {}
    for stamp, chosen in (("20261221-103000", True), ("20261221-104000", False)):
        job, _sim, _h, p = HX._again(tmp_path, ch, place, chosen=chosen, stamp=stamp)
        seen = _listen(job)
        assert all(r.ok for r in read_page(job, p)) and job.save().ok
        assert p.drive(job.home()).ok
        job.close()
        got[chosen] = _same(seen)
    assert got == {True: [True, True], False: [False, False]}


# ---- the Measure tab: outline, file, card -------------------------------------------------------

def _table_reads(tab, same_aims, scale=1.0):
    row = next(p for p in K4._strip("A")["patches"] if p["loc"] == "A17")
    ev = {"event": "patch_read", "loc": "A17", "xyz": [v * scale for v in row["xyz"]]}
    if same_aims:
        ev["same_aims"] = True
    tab._on_table_progress_event(ev)


@pytest.fixture
def on_the_table(tmp_path, monkeypatch, qapp):
    from workflow import patch_flags as pf
    monkeypatch.setattr(pf, "PEERS_ON", False)
    tab = K4._tab(tmp_path)
    tab._session_live = True
    tab._spot_session = True
    tab._table_expected = {loc: e for loc, e, _m in K4.KNUT}
    return tab


def _card(tab):
    from PyQt6.QtWidgets import QWidget
    from ui.tiff_preview import _PatchInfoTile
    host = QWidget()
    tile = _PatchInfoTile(host)
    tile.set_content(K4._info(tab, "A17"), "both")
    return " ".join(" ".join(t for _s, t in tile._rows if t).split())


def test_in_the_tab_it_stays_red_is_not_kept_and_the_card_says_why(tmp_path, on_the_table):
    tab = on_the_table
    ti3 = tmp_path / "chart.ti3"
    _table_reads(tab, False)
    before = _card(tab)
    assert "Same value after a re-read:" in before
    _table_reads(tab, True, 1.004)
    assert K4._flags(tab)["A17"] is True
    assert not ((cp.read_raw(ti3) or {}).get("patches"))
    said = M._CARD_SAME_AIMS.format(loc="A17")
    card = _card(tab)
    assert said in card and "Same value after a re-read:" not in card
    assert M._CARD_RED_READ_AGAIN.format(loc="A17") not in card
    # and the "Sheet not moved" check does not trust it
    assert "A17" not in ra.trusted_locations({"A17", "F4"}, {"A17"}, set(), set())
    # the sitting is over and the file is shown: still red, still said why
    K4._end_session(tab, K4._write_ti3(tmp_path, scale=1.004))
    assert K4._flags(tab)["A17"] is True and said in _card(tab)
    assert "A17" not in ((cp.read_raw(ti3) or {}).get("patches") or {})
    # aimed anew: yellow, and kept
    tab._session_live = True
    _table_reads(tab, False, 1.004)
    assert K4._flags(tab)["A17"] == FLAG_CONFIRMED and said not in _card(tab)
    assert cp.read_raw(ti3)["patches"]["A17"]["kind"] == "confirmed"


def test_the_card_says_it_of_no_other_measurement(tmp_path, on_the_table):
    import os
    tab = on_the_table
    _table_reads(tab, False)
    _table_reads(tab, True, 1.004)
    older = K4._write_ti3(tmp_path, scale=1.004)
    os.utime(older, (1_700_000_000, 1_700_000_000))
    K4._end_session(tab, older)
    assert K4._flags(tab)["A17"] is True and not K4._info(tab, "A17")["same_aims"]


def test_a_reading_without_the_mark_confirms_as_ever(tmp_path, on_the_table):
    """By hand, and every other instrument: nothing marks a reading."""
    _table_reads(on_the_table, False)
    _table_reads(on_the_table, False, 1.004)
    assert K4._flags(on_the_table)["A17"] == FLAG_CONFIRMED


def test_the_card_of_a_neighbour_suspect_says_it_too(qapp):
    from PyQt6.QtWidgets import QWidget
    from ui.tiff_preview import _PatchInfoTile
    info = {"loc": "J28", "exp_rgb": (128, 128, 128), "meas_rgb": (120, 120, 120),
            "exp_lab": (50.0, 0.0, 0.0), "meas_lab": (50.0, 5.0, 0.0), "de": 5.0, "warn": False,
            "warn_de": 95.0, "fenced": False, "flag": "", "accurate": False,
            "neighbour": {"further": 6.0, "n": 4, "limit": 5.0}}
    said = M._CARD_SAME_AIMS.format(loc="J28")
    for same in (False, True):
        host = QWidget()
        tile = _PatchInfoTile(host)
        tile.set_content(dict(info, same_aims=same), "both")
        text = " ".join(" ".join(t for _s, t in tile._rows if t).split())
        assert (said in text) is same and ("Same value after a re-read:" in text) is not same
