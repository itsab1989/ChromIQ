"""THE FRAME FOR CAMERA PHOTOS AND THE CENTRE CROSS IN THE PATCH SET EDITOR
(4.3.106; the audit of 2026-12-13, ~/Desktop/ChromIQ-work/2026-12-13_frame_audit/
FINDINGS.md, rows 2, 3, 4, 6 and 25).

Basti's design (2026-12-13), option 1: the frame and cross patches are NOT
listed in the patch set editor, so they can never be replaced, moved,
shuffled or deleted; they survive any new or edited patch set because the
layout adds them again. Its conditions, pinned here:

a) they are recognised ONLY by their recorded place (the chart's record),
   never by colour: a white, black or grey patch of the person's own stays;
b) the preview draws their places greyed and never selects them;
c) one line under the patches says how many the layout adds;
d) counts and free places leave room for them.

And the bugs the audit found: Save As unchanged lost the frame (row 2);
Shuffle moved frame patches (row 3); Overwrite back to Create Chart gave a
double frame (row 4); the layout estimate with a frame under "Prioritise
chart area" was wrong (row 6); a bare import whose pages printtarg drew again
kept a frame marker (row 25). Plus Basti's follow-up: adding or removing
patches lays the frame out again around the new count, page by page.
"""
from __future__ import annotations

import json
import os
import re
import shutil
from collections import Counter
from dataclasses import replace
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QSettings                            # noqa: E402

from workflow.camera_frame import support as cf               # noqa: E402
from workflow.layout_engine import edge_frame as ef           # noqa: E402

DATA = Path(__file__).parent / "data"
#: A chart made with 4.3.105 (before this fix): i1Pro, A4, 100 patches of
#: the person's own, measured edge patches (46) and 8 paper patches that
#: complete the last strip; 154 in all (the audit's run1-original).
OLD = DATA / "frame_4405" / "FrameAudit.ti2"


@pytest.fixture
def beta_on():
    before = cf.latched_value()
    cf.set_enabled_for_this_process(True)
    try:
        yield
    finally:
        cf.set_enabled_for_this_process(before)


@pytest.fixture
def beta_off():
    before = cf.latched_value()
    cf.set_enabled_for_this_process(False)
    try:
        yield
    finally:
        cf.set_enabled_for_this_process(before)


def _copy_old(tmp_path: Path, sub: str = "old") -> Path:
    d = tmp_path / sub
    d.mkdir()
    for ext in (".ti1", ".ti2", ".channels.json"):
        shutil.copy2(OLD.with_suffix(ext), d / f"FrameAudit{ext}")
    return d / "FrameAudit.ti2"


def _editor(qapp, tmp_path):
    import ui.dialogs.ti2_relayout_dialog as M
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "ed.ini"), QSettings.Format.IniFormat)
    s._qs.clear()
    ed = M.Ti2RelayoutDialog(ArgyllRunner(s), s)
    ed._regenerate = lambda **k: None
    return ed


def _sets(path: Path) -> int:
    return int(re.search(r"NUMBER_OF_SETS\s+(\d+)",
                         path.read_text(encoding="utf-8")).group(1))


def _rows(ti2: Path) -> "list[tuple[int, str, tuple]]":
    out = []
    for line in ti2.read_text(encoding="utf-8").splitlines():
        t = line.split()
        if len(t) >= 5 and t[0].isdigit() and t[1].startswith('"'):
            out.append((int(t[0]), t[1].strip('"'),
                        tuple(round(float(v), 3) for v in t[2:5])))
    return out


def _same_patches(a, b) -> None:
    """The same patches, in any order (the .ti2 keeps 5 decimals)."""
    a = sorted(tuple(float(v) for v in p) for p in a)
    b = sorted(tuple(float(v) for v in p) for p in b)
    assert len(a) == len(b)
    for x, y in zip(a, b):
        assert all(abs(u - v) < 1e-3 for u, v in zip(x, y)), (x, y)


def _check_saved(ti2: Path, own: "list[tuple]", *, cross: bool = False):
    """Everything a framed chart saved from the editor must be: the frame
    once, in its places, white and black, recorded and marked; the person's
    own patches all there, once; the paper patches less than a strip."""
    text = ti2.read_text(encoding="utf-8")
    doc = json.loads(ti2.with_suffix(".channels.json").read_text(
        encoding="utf-8"))
    lay = doc["layout"]
    rec = lay["edge_frame"]
    assert rec["mode"] == "measured"
    m = re.search(r'CHROMIQ_EDGE_FRAME\s+"(\d+)"', text)
    assert m and int(m.group(1)) == rec["count"] == len(rec["patches"])
    crec = lay.get("centre_cross") or {}
    mc = re.search(r'CHROMIQ_CENTRE_CROSS\s+"(\d+)"', text)
    if cross:
        assert mc and int(mc.group(1)) == crec["count"] == len(crec["patches"])
    else:
        assert mc is None and not crec
    rows = _rows(ti2)
    by_loc = {loc: rgb for _i, loc, rgb in rows}
    for e in list(rec["patches"]) + list(crec.get("patches") or []):
        want = (100.0,) * 3 if e["colour"] == "white" else (0.0,) * 3
        assert by_loc[e["loc"]] == want, e
    n_fixed = rec["count"] + (crec.get("count") or 0)
    n_own = _sets(ti2.with_suffix(".ti1"))
    assert n_own == len(own)
    _same_patches([rgb for i, _l, rgb in rows if i <= n_own], own)
    fill = len(rows) - n_own - n_fixed
    steps = int(re.search(r'STEPS_IN_PASS\s+"?(\d+)', text).group(1))
    assert 0 <= fill < steps
    # every page has its frame, except a short last page without room for
    # one (it is said in the log, `page_without_frame_messages`)
    pages = {int(p["page"]) for p in lay.get("patches") or []}
    framed = {int(e["page"]) for e in rec["patches"]}
    assert framed <= pages and pages - framed <= {max(pages)}
    assert 0 in framed
    # what the scanner window reads: a measured frame with white patches
    assert any(e["colour"] == "white" for e in rec["patches"])
    return len(pages), rec["count"], (crec.get("count") or 0), fill


# ---- a) recognised by the record alone ------------------------------------------

def test_recognised_by_the_record_never_by_colour(tmp_path):
    ti2 = _copy_old(tmp_path)
    from workflow.ti2_relayout import ChartSpec
    spec = ChartSpec.from_ti2(ti2)
    places = ef.recorded_places(ti2, [(p.sample_id, p.loc)
                                      for p in spec.patches])
    assert places is not None
    assert (places.mode, places.cross) == ("measured", False)
    assert (places.frame_count, places.cross_count, places.fill_count) == (
        46, 0, 8)
    own = [p for p in spec.patches if not places.holds(p.sample_id, p.loc)]
    assert len(own) == 100
    # the person's own whites and blacks are all still there
    ti1 = Counter(r for _i, _l, r in _rows(ti2) if _i <= 100)
    assert Counter(tuple(round(v, 3) for v in p.dev) for p in own) == ti1
    assert ti1[(100.0, 100.0, 100.0)] >= 1 and ti1[(0.0, 0.0, 0.0)] >= 1


def test_no_record_no_frame_even_with_the_keyword(tmp_path):
    ti2 = _copy_old(tmp_path)
    ti2.with_suffix(".channels.json").unlink()
    assert ef.recorded_places(ti2, [("1", "A1")]) is None


def test_a_record_that_is_not_the_charts_is_not_believed(tmp_path):
    ti2 = _copy_old(tmp_path)
    from workflow.ti2_relayout import ChartSpec
    spec = ChartSpec.from_ti2(ti2)
    pats = [(p.sample_id, p.loc) for p in spec.patches if p.loc != "A1"]
    assert ef.recorded_places(ti2, pats) is None


# ---- loading, Save As unchanged (row 2), and charts made before the fix ---------

def test_an_old_framed_chart_opens_with_only_its_own_patches(
        qapp, tmp_path, beta_on):
    ed = _editor(qapp, tmp_path)
    assert ed._load_chart_from(_copy_old(tmp_path)) is True
    assert ed._grid.count() == 100
    assert ed._engine_panel.get_recipe().edge_frame == "measured"
    assert ed._fixed_counts == (46, 0, 8)
    note = ed._fixed_note_lbl.text()
    assert "46 frame patches" in note and "centre cross" not in note
    assert "8 paper white patches" in note


def _places(ti2):
    """SAMPLE_LOC -> RGB of every patch of a .ti2."""
    return {loc: tuple(rgb) for _i, loc, rgb in _rows(ti2)}


def test_an_edited_framed_patch_set_is_laid_out_from_the_grid(
        qapp, tmp_path, beta_on):
    """Only an UNCHANGED patch set is built from the chart's own .ti1; one
    edit and the grid is what goes out, with the frame laid out again."""
    ed = _editor(qapp, tmp_path)
    ed._load_chart_from(_copy_old(tmp_path))
    ed._grid.takeItem(0)
    ed._renumber()
    own = ed._program_from_grid()
    out = tmp_path / "out"
    out.mkdir()
    ed._write_engine_chart_into(out, "ed")
    _check_saved(out / "ed.ti2", own)
    assert _sets(out / "ed.ti1") == 99


def test_save_as_unchanged_keeps_the_frame(qapp, tmp_path, beta_on):
    ed = _editor(qapp, tmp_path)
    src = _copy_old(tmp_path)
    ed._load_chart_from(src)
    own = ed._program_from_grid()
    out = tmp_path / "out"
    out.mkdir()
    ed._write_engine_chart_into(out, "ed")
    assert _check_saved(out / "ed.ti2", own) == (1, 46, 0, 8)
    old = json.loads(src.with_suffix(".channels.json").read_text(encoding="utf-8"))
    new = json.loads((out / "ed.channels.json").read_text(encoding="utf-8"))
    assert ([(e["loc"], e["colour"]) for e in old["layout"]["edge_frame"]
             ["patches"]] == [(e["loc"], e["colour"]) for e in
                              new["layout"]["edge_frame"]["patches"]])
    # and every place of the sheet holds what it held: an unchanged patch
    # set is the printed chart again (review of 4.3.106: the paper patches
    # completing the last strip sat among the person's own, and leaving
    # them out of the grid moved 86 of 154 places)
    was, now = _places(src), _places(out / "ed.ti2")
    assert was.keys() == now.keys()
    moved = [loc for loc in was
             if max(abs(a - b) for a, b in zip(was[loc], now[loc])) > 1e-3]
    assert not moved, moved[:10]
    # and opened again, it is the same 100 patches of the person's own
    ed2 = _editor(qapp, tmp_path)
    ed2._load_chart_from(out / "ed.ti2")
    assert ed2._grid.count() == 100


def test_beta_off_the_editor_is_as_before(qapp, tmp_path, beta_off):
    ed = _editor(qapp, tmp_path)
    ed._load_chart_from(_copy_old(tmp_path))
    assert ed._grid.count() == 154
    assert ed._engine_panel.get_recipe().edge_frame == "off"
    assert ed._fixed_places is None and not ed._fixed_note_lbl.text()


def test_a_chart_without_a_frame_loads_as_before(qapp, tmp_path, beta_on):
    src = _copy_old(tmp_path)
    doc = json.loads(src.with_suffix(".channels.json").read_text(encoding="utf-8"))
    doc["layout"].pop("edge_frame")
    doc["layout"]["recipe"]["edge_frame"] = "off"
    src.with_suffix(".channels.json").write_text(json.dumps(doc), encoding="utf-8")
    ed = _editor(qapp, tmp_path)
    ed._load_chart_from(src)
    assert ed._grid.count() == 154
    assert ed._engine_panel.get_recipe().edge_frame == "off"
    assert not ed._fixed_note_lbl.isVisibleTo(ed)


# ---- Shuffle, delete, move (row 3) ------------------------------------------------

def test_shuffle_leaves_the_frame_in_its_places(qapp, tmp_path, beta_on):
    ed = _editor(qapp, tmp_path)
    src = _copy_old(tmp_path)
    ed._load_chart_from(src)
    own = ed._program_from_grid()
    ed._engine_preview_timer.stop()
    ed._randomise_patches()
    assert ed._engine_panel.get_recipe().randomize is True
    out = tmp_path / "out"
    out.mkdir()
    ed._write_engine_chart_into(out, "sh")
    _check_saved(out / "sh.ti2", own)
    old = json.loads(src.with_suffix(".channels.json").read_text(encoding="utf-8"))
    new = json.loads((out / "sh.channels.json").read_text(encoding="utf-8"))
    assert old["layout"]["edge_frame"]["patches"] == \
        new["layout"]["edge_frame"]["patches"]


def test_the_grid_holds_no_frame_patch_to_delete_or_move(
        qapp, tmp_path, beta_on):
    ed = _editor(qapp, tmp_path)
    ed._load_chart_from(_copy_old(tmp_path))
    # every row of the grid is one of the person's own (the .ti1)
    from workflow.ti2_relayout import load_rgb_program
    ti1 = Counter(tuple(round(v, 3) for v in p) for p in load_rgb_program(
        OLD.with_suffix(".ti1")))
    grid = Counter(tuple(round(v, 3) for v in p)
                   for p in ed._program_from_grid())
    assert grid == ti1
    # delete the first 30 rows and move one: the frame stays a frame
    for r in range(29, -1, -1):
        ed._grid.takeItem(r)
    ed._move([0], ed._grid.count() - 1)
    out = tmp_path / "out"
    out.mkdir()
    ed._write_engine_chart_into(out, "del")
    _check_saved(out / "del.ti2", ed._program_from_grid())


# ---- the preview: greyed, never selectable (b) -----------------------------------

def test_the_preview_greys_and_never_selects_fixed_places(
        qapp, tmp_path, beta_on):
    ed = _editor(qapp, tmp_path)
    ed._load_chart_from(_copy_old(tmp_path))
    ed._engine_preview_timer.stop()
    ed._do_engine_preview()
    assert len(ed._engine_fixed_slots) == 54          # 46 frame + 8 paper
    hit = 0
    for (pg, slot), d in ed._engine_patch_rects.items():
        if slot in ed._engine_fixed_slots and pg == ed._page:
            assert ed._engine_patch_at(d["x"] + d["w"] / 2,
                                       d["y"] + d["h"] / 2) is None
            hit += 1
    assert hit == 54
    # an own patch is still selectable
    own_slot = next(s for (pg, s) in ed._engine_patch_rects
                    if s not in ed._engine_fixed_slots)
    d = ed._engine_patch_rects[(0, own_slot)]
    assert ed._engine_patch_at(d["x"] + d["w"] / 2,
                               d["y"] + d["h"] / 2) is not None


# ---- Overwrite back to Create Chart (row 4) ---------------------------------------

def test_overwrite_hands_back_only_the_persons_own_patches(
        qapp, tmp_path, beta_on):
    ed = _editor(qapp, tmp_path)
    ed._load_chart_from(_copy_old(tmp_path))
    staged = {}

    def _apply(staging, name):
        staged["ti1"] = _sets(Path(staging) / f"{name}.ti1")
        shutil.copy2(Path(staging) / f"{name}.ti1", tmp_path / "handed.ti1")
        return True
    ed._on_apply = _apply
    ed._prompt_apply_action = lambda: "overwrite"
    ed.accept = lambda: None
    ed._save_and_apply()
    assert staged["ti1"] == 100
    # Create Chart lays it out with its frame: exactly one, 154 not 208
    from workflow.chart_creator import _edge_frame_log_lines
    from workflow.layout_engine.chart import build_chart
    from workflow.layout_engine.presets import LayoutRecipe
    rec = LayoutRecipe.from_channels_json(OLD.with_suffix(".channels.json"))
    d = tmp_path / "cc"
    d.mkdir()
    res = build_chart(tmp_path / "handed.ti1", d / "c", **rec.build_kwargs())
    assert res.layout.total_patches == 154
    assert res.edge_frame_patches == 46 and res.edge_frame_own == 100
    assert any("100 patches of your own" in line
               for line in _edge_frame_log_lines(res, "measured"))


# ---- adding and removing patches (Basti's follow-up) ------------------------------

def _grow(ed, n: int) -> None:
    import random
    rnd = random.Random(n)
    for _ in range(n):
        ed._grid.addItem(ed._grid_item(tuple(
            float(rnd.randint(1, 99)) for _c in range(3))))
    ed._renumber()


def test_adding_and_removing_patches_lays_the_frame_out_again(
        qapp, tmp_path, beta_on):
    ed = _editor(qapp, tmp_path)
    ed._load_chart_from(_copy_old(tmp_path))
    out = tmp_path / "out"
    out.mkdir()
    # +50: still one page, a larger frame round it
    _grow(ed, 50)
    ed._do_engine_preview()
    own = ed._program_from_grid()
    pages, frame, cross, fill = _check_saved(
        _save(ed, out, "plus50"), own)
    assert (pages, len(own)) == (1, 150)
    assert ed._fixed_counts == (frame, 0, fill)
    # +300 more: another page, each with its own frame
    _grow(ed, 300)
    ed._do_engine_preview()
    own = ed._program_from_grid()
    pages, frame2, _c, fill2 = _check_saved(_save(ed, out, "plus350"), own)
    assert pages >= 2 and frame2 > frame
    assert ed._fixed_counts == (frame2, 0, fill2)
    # reopened, the frame patches are not the person's own
    ed2 = _editor(qapp, tmp_path)
    ed2._load_chart_from(out / "plus350" / "plus350.ti2")
    assert ed2._grid.count() == len(own)
    # -300: back to one page, the frame shrinks with the pages
    for r in range(ed2._grid.count() - 1, ed2._grid.count() - 301, -1):
        ed2._grid.takeItem(r)
    ed2._do_engine_preview()
    own = ed2._program_from_grid()
    pages, frame3, _c, fill3 = _check_saved(_save(ed2, out, "minus300"), own)
    assert pages == 1 and frame3 < frame2
    assert ed2._fixed_counts == (frame3, 0, fill3)
    # -50 from the original chart
    ed3 = _editor(qapp, tmp_path)
    ed3._load_chart_from(_copy_old(tmp_path, "again"))
    for r in range(49, -1, -1):
        ed3._grid.takeItem(r)
    own = ed3._program_from_grid()
    assert _check_saved(_save(ed3, out, "minus50"), own)[0] == 1


def _save(ed, out: Path, name: str) -> Path:
    d = out / name
    d.mkdir()
    ed._write_engine_chart_into(d, name)
    return d / f"{name}.ti2"


def test_a_cross_survives_too_and_both_are_named(qapp, tmp_path, beta_on):
    """A chart with a frame AND a centre cross, made by the editor itself
    from the old chart with the cross added to its recipe."""
    ed = _editor(qapp, tmp_path)
    ed._load_chart_from(_copy_old(tmp_path))
    r = ed._engine_panel.get_recipe()
    ed._engine_panel.set_recipe(replace(r, centre_cross=True))
    out = tmp_path / "out"
    out.mkdir()
    own = ed._program_from_grid()
    _p, frame, cross, fill = _check_saved(_save(ed, out, "fc"), own,
                                          cross=True)
    ed2 = _editor(qapp, tmp_path)
    ed2._load_chart_from(out / "fc" / "fc.ti2")
    assert ed2._grid.count() == 100
    assert ed2._fixed_counts == (frame, cross, fill)
    assert ed2._fixed_note_lbl.text().startswith(
        f"Plus {frame} frame patches and {cross} centre cross patches")


# ---- a new patch set keeps them ---------------------------------------------------

def test_a_new_patch_set_keeps_the_frame(qapp, tmp_path, beta_on):
    ed = _editor(qapp, tmp_path)
    ed._load_chart_from(_copy_old(tmp_path))
    colours = tmp_path / "colours.txt"
    colours.write_text("\n".join(["#ffffff", "#000000"] + [
        f"#{i:02x}{i:02x}40" for i in range(10, 90)]), encoding="utf-8")
    assert ed._load_colour_chart_from(colours) is True
    assert ed._engine_active()
    assert ed._engine_panel.get_recipe().edge_frame == "measured"
    out = tmp_path / "out"
    out.mkdir()
    _check_saved(_save(ed, out, "new"), ed._program_from_grid())


# ---- d) free places on a page ------------------------------------------------------

def test_the_places_per_page_leave_room_for_the_frame(qapp, tmp_path,
                                                      beta_on):
    ed = _editor(qapp, tmp_path)
    ed._load_chart_from(_copy_old(tmp_path))
    with_frame = ed._engine_cap_per_page()
    r = ed._engine_panel.get_recipe()
    ed._engine_panel.set_recipe(replace(r, edge_frame="off"))
    without = ed._engine_cap_per_page()
    assert 0 < with_frame < without


# ---- the Create Chart estimate (row 6) ----------------------------------------------

@pytest.mark.parametrize("inst", ["i1", "p3", "CM"])
def test_the_estimate_is_the_build_with_a_frame_area_first(
        qapp, tmp_path, beta_on, inst):
    from scripts import instrument_parity as ip
    from workflow.layout_engine.chart import build_chart
    from workflow.layout_engine.presets import default_recipe
    with ip.no_waiting_windows():
        bench = ip.Bench(tmp_path)
        tab = bench.tab(bench.settings(engine=True))
        try:
            tab._switch_mode("manual")
            tab._set_manual_value("printtarg", "-i", inst)
            tab._set_engine_recipe(default_recipe(inst, "A4"))
            qapp.processEvents()
            tab._manual_auto_patches_check.setChecked(False)
            tab._on_auto_patches_toggled(False)
            tab._set_manual_value("targen", "-f", 100)
            tab._set_engine_recipe(replace(tab._current_layout_recipe(),
                                           edge_frame="measured"))
            qapp.processEvents()
            tab._refresh_layout_estimate()
            lay = tab._estimated_layout
            r = tab._current_layout_recipe()
            assert r.layout_mode == "area_first" and r.instrument == inst
            d = tmp_path / "b"
            d.mkdir()
            res = build_chart(OLD.with_suffix(".ti1"), d / "c",
                              **r.build_kwargs())
            assert (lay.total_patches, lay.pages, lay.steps_in_pass) == (
                res.layout.total_patches, res.layout.pages,
                res.layout.steps_in_pass)
        finally:
            bench.drop(tab)


# ---- a bare import whose pages printtarg draws again (row 25) ---------------------

def test_a_frame_claim_is_dropped_where_it_is_not(tmp_path, beta_on):
    from workflow.chart_import import drop_frame_claim
    ti2 = _copy_old(tmp_path)
    before = ti2.read_bytes()
    assert drop_frame_claim(ti2) is True
    # the imported .ti2 stays byte for byte (Knut, #182, 2026-09-11)
    assert ti2.read_bytes() == before
    lay = json.loads(ti2.with_suffix(".channels.json").read_text(encoding="utf-8"))["layout"]
    assert "edge_frame" not in lay and "centre_cross" not in lay
    assert drop_frame_claim(ti2) is False           # nothing left to drop


def test_a_chart_without_a_frame_is_left_byte_for_byte(tmp_path):
    from workflow.chart_import import drop_frame_claim
    ti2 = _copy_old(tmp_path)
    text = re.sub(r'^(KEYWORD "CHROMIQ_EDGE_FRAME"|CHROMIQ_EDGE_FRAME .*)\n',
                  "", ti2.read_text(encoding="utf-8"), flags=re.MULTILINE)
    ti2.write_text(text, encoding="utf-8")
    ch = ti2.with_suffix(".channels.json")
    doc = json.loads(ch.read_text(encoding="utf-8"))
    doc["layout"].pop("edge_frame")
    ch.write_text(json.dumps(doc), encoding="utf-8")
    b2, bc = ti2.read_bytes(), ch.read_bytes()
    assert drop_frame_claim(ti2) is False
    assert ti2.read_bytes() == b2 and ch.read_bytes() == bc


def test_rebuilt_pages_drop_the_claim(tmp_path, beta_on, monkeypatch):
    from workflow import chart_import as ci
    from workflow import ti2_relayout as R
    ti2 = _copy_old(tmp_path)
    ti2.with_suffix(".channels.json").unlink()      # a bare import

    def _fake(spec, program, work, bin_dir, **kw):
        tif = Path(work) / "FrameAudit.tif"
        tif.write_bytes(b"II*\x00")
        return type("Res", (), {"tiffs": [tif]})()
    monkeypatch.setattr(R, "regenerate", _fake)
    before = ti2.read_bytes()
    out = ci.rebuild_missing_pages(ti2, tmp_path)
    assert out
    # the .ti2 stays byte for byte, and its keyword alone claims nothing:
    # no record, so no frame, no cross (the layout information and the
    # scanner window both read the record)
    assert ti2.read_bytes() == before
    assert ef.chart_record(ti2) == ({}, {}) or not any(ef.chart_record(ti2))


# ---- the texts ------------------------------------------------------------------------

def test_the_note_names_only_what_is_there():
    assert ef.fixed_places_note(0, 0, 0) == ""
    assert "centre cross" not in ef.fixed_places_note(46, 0, 0)
    assert "frame patches" not in ef.fixed_places_note(0, 41, 0)
    both = ef.fixed_places_note(88, 41, 0)
    assert both.startswith("Plus 88 frame patches and 41 centre cross")
    assert "paper" not in both
    assert ef.fixed_places_note(46, 0, 1).endswith(
        "One paper white patch is added so that the last strip is complete.")


def test_the_new_lines_are_in_the_catalogue():
    from workflow import measurement_messages as mm
    for t in (mm._EDITOR_FIXED_FRAME_AND_CROSS, mm._EDITOR_FIXED_FRAME,
              mm._EDITOR_FIXED_CROSS, mm._EDITOR_FIXED_FILL_ONE,
              mm._EDITOR_FIXED_FILL):
        assert t in mm.M_EDGE_FRAME_PARTS.body
        assert "—" not in t
    # the import of a chart without pages says nothing to the user (Knut,
    # #182, 2026-09-11): no text for it
    assert not hasattr(mm, "_EDGE_FRAME_IMPORT_DROPPED")
