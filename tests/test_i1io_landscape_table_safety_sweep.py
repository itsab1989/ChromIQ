"""THE TABLE'S SAFETY ON THE LANDSCAPE i1iO CHART (independent safety review of the i1iO
redesign, 2026-12-02).

Two nets, both built on what the TABLE reads (the side file, through the app's own START
checks and the app's own table job on the simulated table) and on what the PRINTER is
handed (`workflow.print_frame`):

A. OLD SAVES, AS THE PANEL WRITES THEM. The 200 seeded 4.3.83 saves of
   `test_i1io_oracle_4383.py`, loaded the new way AND put into the form Create Chart's
   panel writes for a loaded recipe ("Strip label position: Left", `i1io_field_frame` 1,
   the rule version kept at 0, `LayoutOptionsPanel._i1io_landscape_recipe`). That form is
   laid out through `left_layout.upright_kwargs` (`strip_frame`), a second road into the
   4.3.83 build next to `page_frame.recipe_to_upright`, which the oracle test takes. Its
   side file and table targets must be the frozen 4.3.83 build's, byte for byte; its
   `.ti2` too, but for the one line that says the pages are landscape.

B. NEW (RULE 1) CHARTS AT THEIR EXTREMES. Margins at 0, large offsets, every alignment,
   tiny and large patches, pieces, two pages, hexagons and squares, the clip border on top,
   no aiming marks, text distances at 0 and far in, "Prioritise chart area". Each one is
   either REFUSED at Generate (a clean refusal with a message, never a crash) or at START
   (`pieces.record_of` / `pieces.check_places`), or it measures safely: every place the
   side file sends the arm lies on the page, every square run keeps 2 mm from the paper
   edge and spans at most the 320 mm reach, the page handed to the printer is the upright
   page (checked with numpy alone, not with `page_frame`), its patches carry the colours
   their sample ids name, and the app's own table job on the simulated table, with that
   printed page lying on it (`bed_sim`), reads every row of page 1 (patch by patch, and
   as strips where the chart has strips), plus "Only these strips", with no target
   outside the table's area, nothing near its front end, and every reading the printed
   patch's colour.

C. Every door of the quarter turn (`page_frame`, `strip_frame`, `chart.to_table_mm`,
   `table.scan.sheet_table_mm`) is the same turn.

D. the Measure tab's ring on an aimed corner PATCH of a landscape chart stands on that
   patch: the MUST this review found (a strict xfail until the patch boxes were mirrored
   onto the landscape picture in `tab_measure.patch_boxes_from_sidecar`).
"""
from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

import _i1io_oracle as O

DPI = 100


@pytest.fixture(autouse=True)
def _on():
    from workflow.i1io import support
    was = support.i1io_enabled()
    support.set_enabled_for_this_process(True)
    yield
    support.set_enabled_for_this_process(was)


def _panel_form(recipe, rules: int):
    """*recipe* (landscape words) as `LayoutOptionsPanel._i1io_landscape_recipe` writes it."""
    return replace(recipe, i1io_field_frame=1, strip_label_side="left", clip_side="top",
                   i1io_numbers_edge_mm=None, i1io_rules=int(rules))


# ---- A. old saves, in the panel's form -------------------------------------------------------

@pytest.fixture(scope="module")
def oracle(tmp_path_factory):
    import test_i1io_oracle_4383 as T
    assert O.archive_sha256() == O.ARCHIVE_SHA256
    return O.run_oracle(T.specs(), tmp_path_factory.mktemp("oracle_left"))


def _ti2_without_frame(text):
    from workflow.layout_engine import page_frame as pf
    if text is None:
        return None
    return "\n".join(ln for ln in text.split("\n")
                     if not ln.startswith(pf.FRAME_KEYWORD + " "))


@pytest.mark.slow
@pytest.mark.parametrize("i", range(200))
def test_an_old_save_in_the_panels_form_gives_the_table_4383s_targets(oracle, i, tmp_path):
    import test_i1io_oracle_4383 as T
    from workflow.layout_engine import page_frame as pf
    from workflow.layout_engine.presets import LayoutRecipe
    res = oracle[i]
    loaded = LayoutRecipe.from_dict(pf.old_recipe_to_landscape(res["saved"]))
    panel = _panel_form(loaded, rules=0)
    again = LayoutRecipe.from_dict(json.loads(json.dumps(panel.to_dict())))
    assert again.strip_label_side == "left" and again.i1io_rules == 0
    got = O.build(again, tmp_path / "new")
    assert got["error"] == res["error"]
    assert got["count"] == res["count"]
    want = O.geometry_of(Path(res["folder"]))
    have = O.geometry_of(tmp_path / "new")
    assert have["chart.i1io.json"] == want["chart.i1io.json"]
    assert _ti2_without_frame(have["chart.ti2"]) == want["chart.ti2"]
    if not res["error"]:
        assert pf.frame_of_ti2_text(have["chart.ti2"]) == pf.LANDSCAPE
    assert T.targets(have["chart.i1io.json"]) == T.targets(want["chart.i1io.json"])


# ---- B. new charts at their extremes -----------------------------------------------------------

ZERO = dict(margin_top=0.0, margin_right=0.0, margin_bottom=0.0, margin_left=0.0)

#: name: (paper, LayoutRecipe fields in the landscape sheet's words, pages)
SWEEP = {
    "default_A4": ("A4", {}, 1),
    "default_Letter": ("Letter", {}, 1),
    "zero_margins": ("A4", ZERO, 1),
    "zero_margins_no_marks": ("A4", {**ZERO, "i1io_crosses": False}, 1),
    "zero_margins_hex": ("A4", {**ZERO, "i1io_hex": True}, 1),
    "zero_margins_hex_no_marks": ("A4", {**ZERO, "i1io_hex": True, "i1io_crosses": False}, 1),
    "zero_margins_hex_flat": ("A4", {**ZERO, "i1io_hex": True, "i1io_hex_turned": False}, 1),
    "zero_margins_clip": ("A4", {**ZERO, "i1io_clip_border": True,
                                 "clip_content_mode": "notes"}, 1),
    "zero_margins_letters_off": ("A4", {**ZERO, "show_strip_indicators": False,
                                        "show_row_indicators": False}, 1),
    "zero_margins_Letter_two_pages": ("Letter", ZERO, 2),
    "zero_margins_A3_pieces": ("A3", ZERO, 1),
    "zero_margins_60x297": ("60x297", ZERO, 1),
    "zero_margins_230x320": ("230x320", ZERO, 1),
    "zero_margins_230x320_letters_off": ("230x320", {**ZERO, "show_strip_indicators": False,
                                                     "show_row_indicators": False}, 1),
    "small_margins_offset_far_left_up": ("A4", dict(margin_top=2.0, margin_right=2.0,
                                                    margin_bottom=2.0, margin_left=2.0,
                                                    offset_x_mm=-40.0, offset_y_mm=-30.0), 1),
    "offset_far_right_down": ("A4", dict(offset_x_mm=40.0, offset_y_mm=30.0), 1),
    "offset_far_right_down_zero": ("A4", {**ZERO, "offset_x_mm": 40.0, "offset_y_mm": 30.0}, 1),
    "hex_offset_far": ("A4", {**ZERO, "i1io_hex": True, "offset_x_mm": -40.0,
                              "offset_y_mm": 30.0}, 1),
    "tiny_patches_zero": ("A4", {**ZERO, "patch_h_mm": 5.0, "patch_w_mm": 5.0}, 1),
    "large_patches": ("A4", {"patch_h_mm": 30.0, "patch_w_mm": 30.0}, 1),
    "large_patches_zero_two_pages": ("A4", {**ZERO, "patch_h_mm": 25.0, "patch_w_mm": 20.0}, 2),
    "hex_tiny": ("A4", {"i1io_hex": True, "patch_h_mm": 6.0, "patch_w_mm": 6.0}, 1),
    "hex_large_two_pages": ("A4", {"i1io_hex": True, "patch_h_mm": 20.0,
                                   "patch_w_mm": 20.0}, 2),
    "clip_on_text_far": ("A4", {"i1io_clip_border": True, "clip_content_mode": "notes",
                                "text_edge_top_mm": 30.0, "text_edge_mm": 20.0,
                                "text_edge_clip_mm": 20.0}, 1),
    "text_distances_zero": ("A4", {"text_edge_top_mm": 0.0, "text_edge_mm": 0.0,
                                   "text_edge_clip_mm": 0.0}, 1),
    "text_distances_zero_margins_zero": ("A4", {**ZERO, "text_edge_top_mm": 0.0,
                                                "text_edge_mm": 0.0,
                                                "text_edge_clip_mm": 0.0}, 1),
    "area_first": ("A4", {"layout_mode": "area_first"}, 1),
    "area_first_small_margins": ("A4", {"layout_mode": "area_first", "margin_top": 6.0,
                                        "margin_right": 6.0, "margin_bottom": 6.0,
                                        "margin_left": 6.0}, 1),
    "area_first_hex": ("A4", {"layout_mode": "area_first", "i1io_hex": True}, 1),
    "label_offsets_far": ("A4", {"label_style_explicit": True, "indicator_align": "left",
                                 "strip_label_offset_mm": 6.0,
                                 "strip_label_offset_x_mm": -6.0}, 1),
}
#: THE MARGINS WITHOUT A FLOOR: (top, right, bottom, left) on the landscape sheet, below
#: ChromIQ's own (16, 12, 15, 21), for squares, honeycombs and charts without aiming marks
GRID = ((1.0, 1.0, 1.0, 1.0), (3.0, 13.0, 3.0, 13.0), (6.0, 6.0, 6.0, 6.0),
        (8.0, 12.0, 8.0, 12.0), (13.0, 3.0, 13.0, 3.0), (5.5, 9.0, 5.5, 9.0),
        (7.0, 7.0, 7.0, 7.0), (10.0, 4.0, 10.0, 4.0))
for _m in GRID:
    _f = dict(zip(("margin_top", "margin_right", "margin_bottom", "margin_left"), _m))
    _tag = "_".join(f"{v:g}" for v in _m)
    SWEEP[f"grid_square_{_tag}"] = ("A4", dict(_f), 1)
    SWEEP[f"grid_no_marks_{_tag}"] = ("A4", {**_f, "i1io_crosses": False}, 1)
    SWEEP[f"grid_hex_{_tag}"] = ("A4", {**_f, "i1io_hex": True}, 1)
    SWEEP[f"grid_clip_{_tag}"] = ("Letter", {**_f, "i1io_clip_border": True,
                                             "clip_content_mode": "notes"}, 1)
SWEEP.update({
    "A3_pieces_default": ("A3", {}, 1),
    "A3_pieces_hex": ("A3", {"i1io_hex": True}, 1),
    "Letter_two_pages_default": ("Letter", {}, 2),
    "230x320_default": ("230x320", {}, 1),
    "230x320_letters_off_8": ("230x320", {"margin_top": 8.0, "margin_right": 8.0,
                                          "margin_bottom": 8.0, "margin_left": 8.0,
                                          "show_strip_indicators": False,
                                          "show_row_indicators": False}, 1),
    "230x320_no_marks_letters_off_runs_at_reach": (
        "230x320", {"margin_top": 3.0, "margin_right": 12.0, "margin_bottom": 3.0,
                    "margin_left": 12.0, "i1io_crosses": False,
                    "show_strip_indicators": False, "show_row_indicators": False}, 1),
    "60x297_default": ("60x297", {}, 1),
    "clip_default_A4": ("A4", {"i1io_clip_border": True, "clip_content_mode": "notes"}, 1),
    "clip_hex_A4": ("A4", {"i1io_clip_border": True, "clip_content_mode": "notes",
                           "i1io_hex": True}, 1),
    "clip_no_marks_Letter": ("Letter", {"i1io_clip_border": True,
                                        "clip_content_mode": "notes",
                                        "i1io_crosses": False}, 1),
    "clip_text_top_zero": ("A4", {"i1io_clip_border": True, "clip_content_mode": "notes",
                                  "text_edge_top_mm": 0.0}, 1),
    "4x6_default": ("4x6", {}, 1),
    "4x6_small": ("4x6", {"margin_top": 6.0, "margin_right": 6.0, "margin_bottom": 6.0,
                          "margin_left": 6.0}, 1),
})
SWEEP["grid_hex_no_marks_6"] = ("A4", {"margin_top": 6.0, "margin_right": 6.0,
                                       "margin_bottom": 6.0, "margin_left": 6.0,
                                       "i1io_hex": True, "i1io_crosses": False}, 1)
SWEEP["grid_A3_pieces_6"] = ("A3", {"margin_top": 6.0, "margin_right": 6.0,
                                    "margin_bottom": 6.0, "margin_left": 6.0}, 1)
SWEEP["grid_Letter_two_pages_6"] = ("Letter", {"margin_top": 6.0, "margin_right": 6.0,
                                               "margin_bottom": 6.0, "margin_left": 6.0}, 2)

#: Under rule 1 the name line stands at B whatever the bottom margin, so B far in, or the
#: bottom margin lowered below the line, would put it on patches of the last strip
#: (safety review 2026-12-02, SHOULD; coordinator decision): it is LEFT OFF and said
#: (`chart.name_line_over_patches_mm`, `_I1IO_LINE_LEFT_OFF_ON_PATCHES`), never printed
#: on patches. These four cases reach that rule.
#: (The review first counted 4, by the patch CENTRE's colour alone; the line's ink on a
#: patch's edge, inside the 4.5 mm aperture, was not seen. Measured on the pages built
#: with the line forced on: ink 0.0 to 2.8 mm from the centre on every case listed.)
NAME_LINE_ON_PATCHES = {"clip_on_text_far", "grid_clip_5.5_9_5.5_9", "grid_hex_3_13_3_13",
                        "grid_no_marks_3_13_3_13", "230x320_letters_off_8",
                        "230x320_no_marks_letters_off_runs_at_reach", "grid_clip_8_12_8_12",
                        "grid_hex_5.5_9_5.5_9", "grid_hex_6_6_6_6", "grid_hex_7_7_7_7",
                        "grid_hex_8_12_8_12", "grid_hex_no_marks_6",
                        "grid_no_marks_8_12_8_12", "grid_square_8_12_8_12",
                        # (the 4.3.86 on-screen test, 2026-12-02: the chart offset now moves
                        # the patches by the amount typed, finding 7, so a block moved far
                        # down reaches the name line's place; and a Top margin below the
                        # numbers is laid out as typed, finding 3, so the honeycomb at
                        # 10/4/10/4 is taller and reaches it too. Left off, as the rule says)
                        "offset_far_right_down", "offset_far_right_down_zero",
                        "hex_offset_far", "grid_hex_10_4_10_4"}

#: how far from a patch's centre its colour is checked (mm): inside the table's 4.5 mm
#: aperture, inside every patch the sweep builds
INSIDE_MM = 1.5

SWEEP.update({f"align_{a}": ("A4", {"i1io_align": a, "margin_top": 3.0, "margin_right": 3.0,
                                    "margin_bottom": 3.0, "margin_left": 3.0}, 1)
              for a in ("top-left", "top-center", "top-right", "center-left", "center",
                        "center-right", "bottom-left", "bottom-center", "bottom-right")})


def _new_recipe(paper: str, fields: dict):
    from workflow.layout_engine.page_frame import recipe_to_landscape
    from workflow.layout_engine.presets import default_recipe
    return _panel_form(replace(recipe_to_landscape(default_recipe("IO2", paper)), **fields),
                       rules=1)


def _build(tmp_path: Path, name: str, recipe, pages: int):
    """Build *recipe* into a project's run as Create Chart does; (run, colours, result)."""
    from core.file_manager import Project
    from workflow.chart_creator import ChartParams
    from workflow.layout_engine import chart as le
    from workflow.layout_engine import geometry, instruments, papers

    import _i1io_baseline as base
    from tests.i1io_table import bed_sim as B
    run = Project.create(tmp_path / name, name).current_run()
    run.ensure_dir()
    stem = run.chart_ti2.name[:-4]
    recipe = replace(recipe, dpi=DPI, seed=3)
    params = ChartParams(instrument="IO2", paper=recipe.paper, is_manual=True, tiff_dpi=DPI,
                         layout_recipe=recipe, chart_date="2026-01-01", target_name=name)
    kw = base._creator()._engine_kwargs(params)
    kw["seed"], kw["chart_date"] = 3, "2026-01-01"
    kw["project"] = name
    try:
        geom = instruments.geom_from_build_kwargs(kw)
        w, h = papers.dimensions_mm(kw["paper"])
        per = int(geometry.patches_per_sheet(geom, w, h))
    except Exception:                       # noqa: BLE001 - the build says why
        per = 40
    n = max(9, per * pages - (per // 3 if pages > 1 else 0))
    colours = B.patch_set(n)
    ti1 = B.write_ti1(run.dir / f"{stem}.ti1", colours)
    res = le.build_chart(ti1, run.dir / stem, label_rule="argyll", i1io_landscape=True,
                         **kw)
    return run, colours, res


def _upright_by_numpy(path: Path) -> np.ndarray:
    """The landscape page turned back, by numpy alone (independent of `page_frame`)."""
    from PIL import Image
    with Image.open(path) as im:
        a = np.asarray(im.convert("RGB"))
    return np.ascontiguousarray(np.rot90(a, k=1))


def _check_places_ourselves(sheet: dict) -> "list[str]":
    """Every place the side file sends the arm, against the page and the reach; the
    square run rules of Generate (2 mm from the edge, at most 320 mm)."""
    from workflow.i1io import table_facts as F
    from workflow.layout_engine import page_frame as pf
    bad = []
    w, h = (float(v) for v in sheet["paper_mm"])
    hexed = sheet.get("patch_shape") == "hexagon" or "hex" in str(sheet.get("patch_shape"))
    for n, pg in enumerate(sheet["pages"]):
        for a in pg.get("aim_points") or []:
            x, y = (float(v) for v in a["page_mm"])
            if not (0.0 <= x <= w and 0.0 <= y <= h):
                bad.append(f"page {n + 1}: aim {a.get('number')} at {x}, {y} off the page")
            if "table_mm" in a and tuple(a["table_mm"]) != pf.table_of_upright(x, y, h):
                bad.append(f"page {n + 1}: aim {a.get('number')} table_mm disagrees")
        for st in pg.get("strips") or []:
            for q in st.get("patches") or []:
                x, y = (float(v) for v in q["centre_mm"])
                if not (0.0 <= x <= w and 0.0 <= y <= h):
                    bad.append(f"page {n + 1}: patch {q['loc']} off the page")
            r0, r1 = (float(v) for v in st["run_mm"])
            if not hexed:
                if r0 < F.RUN_EDGE_MM.value - 1e-6 or r1 > h - F.RUN_EDGE_MM.value + 1e-6:
                    bad.append(f"page {n + 1}: a run {r0}..{r1} within 2 mm of the edge")
                if r1 - r0 > F.REACH_MM.value[0] + 1e-6:
                    bad.append(f"page {n + 1}: a run of {r1 - r0} mm, past the reach")
    return bad


def _device_rgb_of(ti2: Path) -> "dict[str, np.ndarray]":
    """{location: 8-bit device RGB} of the chart's own `.ti2`."""
    from workflow.colverify_runner import read_cgats_table
    t = read_cgats_table(ti2)
    cols = [t.column(c) for c in ("SAMPLE_LOC", "RGB_R", "RGB_G", "RGB_B")]
    return {loc: np.round(np.array([float(r), float(g), float(b)]) / 100.0 * 255.0)
            for loc, r, g, b in zip(*cols)}


@pytest.mark.slow
@pytest.mark.parametrize("name", sorted(SWEEP))
def test_a_new_chart_at_an_extreme_is_refused_or_measures_safely(name, tmp_path):
    from workflow.i1io import pieces
    from workflow.i1io.chart import I1ioSheetRefused
    from workflow.layout_engine import page_frame as pf
    from workflow.layout_engine.geometry import LayoutError
    from workflow.print_frame import upright_pages_for_print

    from tests.i1io_table import bed_sim as B
    from tests.i1io_table import job_harness as H
    from tests.i1io_table import reader_sim as RS
    from tests.i1io_table.test_bed_sim import SPOT, STRIP, off
    from tests.i1io_table.test_job_reading import ready_to_read
    paper, fields, pages = SWEEP[name]
    recipe = _new_recipe(paper, fields)
    try:
        run, colours, res = _build(tmp_path, name, recipe, pages)
    except (I1ioSheetRefused, LayoutError, ValueError) as exc:
        # REFUSED AT GENERATE: in words, never a crash
        assert str(exc).strip(), f"{name}: a refusal without a message"
        print(f"SWEEP {name}: refused at Generate: {type(exc).__name__}: "
              f"{str(exc)[:160]}")
        return
    ti2 = run.chart_ti2
    assert pf.chart_frame(ti2) == pf.LANDSCAPE
    side = ti2.with_name(ti2.name[:-4] + ".i1io.json")
    sheet = json.loads(side.read_text(encoding="utf-8"))
    # START's own look
    try:
        pieces.record_of(ti2)
        pieces.check_places(ti2)
    except pieces.PieceRecordError as exc:
        print(f"SWEEP {name}: refused at START: {exc}")
        return
    # what passes START obeys every rule of Generate (Generate is never looser)
    assert _check_places_ourselves(sheet) == []
    # THE PRINTED PAGE: every route is handed the upright page; it is the landscape
    # picture turned back (numpy), and its patches carry their sample ids' colours
    tiffs = [Path(p) for p in res.tiff_paths]
    printed = upright_pages_for_print([(p, 0) for p in tiffs])
    for k, (pp, _f) in enumerate(printed):
        from PIL import Image
        with Image.open(pp) as im:
            got = np.asarray(im.convert("RGB"))
        assert np.array_equal(got, _upright_by_numpy(tiffs[k])), f"{name}: page {k + 1}"
        w, h = (float(v) for v in sheet["paper_mm"])
        assert abs(got.shape[1] - w * DPI / 25.4) <= 1.0
        assert abs(got.shape[0] - h * DPI / 25.4) <= 1.0
        s = DPI / 25.4
        rgb = _device_rgb_of(ti2)
        wrong = []
        for st in sheet["pages"][k]["strips"]:
            for q in st["patches"]:
                cx, cy = q["centre_mm"]
                for dx, dy in ((0, 0), (INSIDE_MM, 0), (-INSIDE_MM, 0), (0, INSIDE_MM),
                               (0, -INSIDE_MM)):
                    px = got[int((cy + dy) * s), int((cx + dx) * s)].astype(float)
                    if np.abs(px - rgb[q["loc"]]).max() > 2:
                        wrong.append((q["loc"], st["x_mm"]))
                        break
        assert wrong == [], f"{name}: page {k + 1}, patches not their colour: {wrong}"
        line = sheet["pages"][k].get("text_line") or {}
        if name in NAME_LINE_ON_PATCHES:
            assert line.get("left_off") == "on_patches" and not line.get("text"), \
                (name, line)
            print(f"SWEEP {name}: the name line is left off (it would print on patches)")
        else:
            assert "left_off" not in line, (name, line)
        for r in sheet["pages"][k].get("bracket_ink_mm") or []:
            # (a 0.15 mm hairline: whole pixels, one either side)
            c0, r0 = max(0, int(r[0] * s) - 1), max(0, int(r[1] * s) - 1)
            c1, r1 = int(np.ceil(r[2] * s)) + 1, int(np.ceil(r[3] * s)) + 1
            assert got[r0:r1, c0:c1].min() < 160, f"{name}: a bracket without ink {r}"
    # THE TABLE: the app's job on the simulated table, the printed page 1 lying on it
    up = _upright_by_numpy(tiffs[0])
    laid = B.Laid(up, *(float(v) for v in sheet["paper_mm"]))
    hexed = str(sheet.get("patch_shape") or "").startswith("hex")
    sitting = 0
    laid_back = []
    for opts in ((SPOT,) if hexed else (SPOT, STRIP)):
        for only in (False, True):
            strips = sheet["pages"][0]["strips"]
            chosen = None
            if only:
                if len(strips) < 2:
                    continue
                chosen = {q["loc"] for st in (strips[1], strips[-1]) for q in st["patches"]}
            origin = B.ORIGIN
            for _attempt in range(2):
                sitting += 1
                bed = B.Bed(laid, origin=origin)
                work = tmp_path / f"job_{sitting}"
                work.mkdir()
                job, sim, helper, _run = RS.make_reading_job(
                    work, sheet=sheet, aims=bed.aims(sheet), run=run,
                    helper_class=B.BedHelper, ask_after_each_step=False,
                    stamp=f"20261202-1400{sitting:02d}")
                helper.bed = bed
                job.expected_lab, job.expected_why = None, "the sweep reads its own truth"
                r = job.set_options(opts, chosen_strips=chosen) if chosen else \
                    job.set_options(opts)
                assert r.ok, (name, r.reason, r.detail)
                p = H.Person(job, sim)
                back = None
                for s_ in ("open", "calibrate", "align"):
                    r = p.drive(getattr(job, s_)())
                    if s_ == "align" and not r.ok and \
                            r.reason == "sheet_to_be_laid_further_back":
                        back = int(r.detail["back_mm"])
                        break
                    assert r.ok, (name, s_, r.reason, r.detail)
                if back is not None:
                    # A SAFE STOP: the job asks for the sheet to be laid further back
                    # before anything moves there; the person does so
                    job.close()
                    assert not sim.violations, (name, sim.violations)
                    laid_back.append(back)
                    origin = (origin[0], origin[1] - 10.0 * (back + 2))
                    continue
                break
            else:
                raise AssertionError(f"{name}: still asked to lay the sheet back")
            while job.rows_left():
                rr = p.drive(job.read_row())
                assert rr.ok, (name, opts, only, rr.reason, rr.detail)
            assert p.drive(job.home()).ok
            from workflow.i1io.table import measurement as ms
            got = {}
            for q in sorted(job.diag.folder.rglob("*" + ms.ROW_RECORD_SUFFIX)):
                for a in json.loads(q.read_text(encoding="utf-8"))["accepted"]:
                    got[a["loc"]] = a["xyz"]
            job.close()
            assert not sim.violations, (name, sim.violations)
            assert not sim.end_targets, (name, sim.end_targets)
            truth = {q["loc"]: B.spectrum_of(laid.seen(*q["centre_mm"]))
                     for st in strips for q in st["patches"]}
            want = set(chosen) if chosen else set(truth)
            assert set(got) == want, (name, opts, only)
            # every reading is its own printed patch: a mirror or a one-pitch shift reads
            # another patch (dE far above 10); the arm's landing error on small hexagons
            # stays near 1
            des = sorted(off(got[k], truth[k]) for k in got)
            assert des[len(des) // 2] < 0.6 and des[-1] < 3.0, (name, opts, only, des[-5:])
    if laid_back:
        print(f"SWEEP {name}: the job first asked for the sheet {laid_back} mm further "
              f"back (a safe stop before any move there)")
    print(f"SWEEP {name}: measured safely ({len(tiffs)} page(s), "
          f"{sum(len(st['patches']) for st in sheet['pages'][0]['strips'])} patches on page 1)")


# ---- C. one turn, however many doors ------------------------------------------------------

def test_every_door_of_the_quarter_turn_is_the_same_turn():
    """`page_frame` is the one place for the frames; three older or engine-side doors do the
    same quarter turn by their own arithmetic: `strip_frame` (the Left chart's build kwargs,
    `left_layout.upright_kwargs`), `chart.to_table_mm` (the side file's ``table_mm``) and
    `table.scan.sheet_table_mm` (every target the table is sent). A mirror, a swapped sign
    or an offset in any one of them, against the others, fails here."""
    import random

    from workflow.i1io.chart import to_table_mm
    from workflow.i1io.table.scan import sheet_table_mm
    from workflow.layout_engine import page_frame as pf
    from workflow.layout_engine import strip_frame as sf
    rnd = random.Random(20261202)
    for _ in range(500):
        w, h = rnd.uniform(50, 330), rnd.uniform(50, 330)
        x, y = rnd.uniform(-5, w + 5), rnd.uniform(-5, h + 5)
        P = pf.landscape_of_upright(x, y, h)
        assert sf.page_point(sf.LEFT, x, y, w, h) == pytest.approx(P)
        assert sf.strip_point(sf.LEFT, *P, w, h) == pytest.approx((x, y))
        assert pf.upright_of_landscape(*P, h) == pytest.approx((x, y))
        t = to_table_mm(h, (x, y))
        assert t == pf.table_of_upright(x, y, h)
        assert sheet_table_mm({"paper_mm": [w, h]}, (x, y)) == pytest.approx(t, abs=1e-4)
        m = tuple(rnd.uniform(0, 40) for _ in range(4))
        assert tuple(sf.strip_margins(sf.LEFT, m)) == pf.upright_margins_of_landscape(m)
        assert tuple(sf.page_margins(sf.LEFT, m)) == pf.landscape_margins_of_upright(m)
        dx, dy = rnd.uniform(-30, 30), rnd.uniform(-30, 30)
        assert sf.strip_move(sf.LEFT, dx, dy) == pf.upright_move_of_landscape(dx, dy)
        assert sf.page_move(sf.LEFT, dx, dy) == pf.landscape_move_of_upright(dx, dy)
        r = (min(x, w), min(y, h), max(x, w), max(y, h))
        assert sf.page_rect(sf.LEFT, r, w, h) == pytest.approx(
            pf.landscape_rect_of_upright(r, h))
        hp = rnd.randint(100, 4000)
        c0, r0 = rnd.randint(0, 900), rnd.randint(0, hp - 50)
        box = {"x": c0, "y": r0, "w": rnd.randint(1, 40), "h": rnd.randint(1, 40)}
        got = sf.page_px_rect(sf.LEFT, box, hp)
        want = pf.landscape_px_box_of_upright(
            (c0, r0, c0 + box["w"], r0 + box["h"]), hp)
        assert (got["x"], got["y"], got["x"] + got["w"], got["y"] + got["h"]) == want
    for e in ("top", "right", "bottom", "left"):
        assert sf.page_edge(sf.LEFT, e) == pf.LANDSCAPE_EDGE_OF_UPRIGHT[e]
    # and the picture: a pixel of the upright page is where the box says, in the turned one
    a = np.arange(6 * 4 * 3, dtype=np.uint8).reshape(6, 4, 3)
    turned = pf.turn_array(a)
    assert np.array_equal(turned, np.rot90(a, k=-1))
    assert np.array_equal(pf.unturn_array(turned), a)
    for row in range(6):
        for col in range(4):
            C, R = pf.landscape_px_of_upright_px(col, row, 6)
            assert np.array_equal(turned[R, C], a[row, col])


# ---- D. the Measure tab's ring on a corner PATCH (charts without aiming marks) ---------------

def test_the_ring_on_an_aimed_corner_patch_stands_on_that_patch(qapp, tmp_path):
    from PIL import Image

    from ui.tabs.tab_measure import patch_boxes_from_sidecar
    recipe = _new_recipe("A4", {"i1io_crosses": False})
    run, _colours, res = _build(tmp_path, "ring", recipe, 1)
    ti2 = run.chart_ti2
    sheet = json.loads(ti2.with_name(ti2.name[:-4] + ".i1io.json").read_text(
        encoding="utf-8"))
    rgb = _device_rgb_of(ti2)
    with Image.open(res.tiff_paths[0]) as im:
        pic = np.asarray(im.convert("RGB"))
    boxes = patch_boxes_from_sidecar(ti2, 1)[0]
    aims = [a for a in sheet["pages"][0]["aim_points"] if a.get("target") == "patch"]
    assert len(aims) == 3
    for a in aims:
        b = boxes[a["patch"]]
        x0, y0, x1, y1 = b.x(), b.y(), b.x() + b.width(), b.y() + b.height()
        assert 0 <= x0 < x1 <= pic.shape[1] and 0 <= y0 < y1 <= pic.shape[0], \
            f"the ring for {a['patch']} lies off the picture: {(x0, y0, x1, y1)}"
        mid = pic[(y0 + y1) // 2, (x0 + x1) // 2].astype(float)
        assert np.abs(mid - rgb[a["patch"]]).max() <= 2, a["patch"]


# ---- E. a divided chart's printed sheets are 4.3.83's ----------------------------------------

@pytest.mark.slow
@pytest.mark.parametrize("fields", [{}, {"i1io_hex": True}], ids=["square", "hex"])
def test_the_printed_sheets_of_a_divided_landscape_chart_are_the_upright_ones(fields,
                                                                                tmp_path):
    """A3 in pieces: the sheets composed for the printer from a landscape chart's pages
    (`sheets.ensure`, which turns each piece back, `sheets._compose`) are pixel for pixel
    the sheets of the same chart drawn upright. (The safety review's mutation M13, a piece
    placed unturned, passed every other test.)"""
    from PIL import Image

    from workflow.i1io import sheets
    from workflow.layout_engine import page_frame as pf
    from workflow.layout_engine.presets import LayoutRecipe, default_recipe
    old = replace(default_recipe("IO2", "A3"), **fields)
    up = O.build(old, tmp_path / "upright", count=900)
    assert not up["error"]
    loaded = LayoutRecipe.from_dict(pf.old_recipe_to_landscape(old.to_dict()))
    land = O.build(_panel_form(loaded, rules=0), tmp_path / "landscape", count=900)
    assert not land["error"]
    assert pf.chart_frame(tmp_path / "landscape" / "chart.ti2") == pf.LANDSCAPE
    a = sheets.ensure(tmp_path / "upright" / "chart.ti2")
    b = sheets.ensure(tmp_path / "landscape" / "chart.ti2")
    assert a and len(a) == len(b)
    for pa, pb in zip(a, b):
        with Image.open(pa) as ia, Image.open(pb) as ib:
            assert ia.size == ib.size
            assert np.array_equal(np.asarray(ia.convert("RGB")), np.asarray(ib.convert("RGB")))
