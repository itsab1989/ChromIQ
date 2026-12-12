"""The fixes from the 4.4.04 real-user walkthrough
(~/Desktop/ChromIQ-work/2026-12-12_walkthrough_4404/FINDINGS.md), one test
or a few per finding. The on-screen proof is in that folder's fixes/."""
from __future__ import annotations

import inspect
import math
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

CHT = Path("/Applications/Argyll/ref/ColorChecker.cht")


# ------------------------------------------------ finding 1: the fit's polish
@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    if not CHT.is_file():
        pytest.skip("ArgyllCMS ref/ColorChecker.cht not installed")
    from core.text_io import read_text
    from workflow.cht_parser import parse_cht
    from workflow.photo_fit import patch_pitch_px
    from workflow.standard_targets import demo_scan_layout, make_test_scan
    d = tmp_path_factory.mktemp("polish")
    tif, _cie = make_test_scan(CHT, d)
    text = read_text(CHT, lenient=True)
    boxes = parse_cht(text).patches
    _sc, px0, py0, pw, ph, *_rest = demo_scan_layout(text, boxes)
    truth = [(px0, py0), (px0 + pw, py0), (px0 + pw, py0 + ph), (px0, py0 + ph)]
    bbox = (min(b.x1 for b in boxes), min(b.y1 for b in boxes),
            max(b.x2 for b in boxes), max(b.y2 for b in boxes))
    return tif, boxes, truth, patch_pitch_px(boxes, truth, bbox)


def _worst(a, b):
    return max(math.dist(p, q) for p, q in zip(a, b))


def test_an_offset_the_coarse_fit_is_blind_to_is_corrected_by_the_polish(demo):
    """THE CAUSE OF FINDING 1. Off by an eighth of a pitch on both axes, every
    coarse box still sits inside its patch, so the coarse fit alone answers
    "already-the-best-fit" and the read's bigger box reaches the neighbour.
    The polish (boxes of the full sample size) finds the patches."""
    from workflow.photo_fit import refine_corners
    tif, boxes, truth, pitch = demo
    start = [(x + 0.12 * pitch, y - 0.12 * pitch) for x, y in truth]
    coarse = refine_corners(tif, boxes, start, polish=False)
    assert not coarse.ok and coarse.reason == "already-the-best-fit"
    res = refine_corners(tif, boxes, start)
    assert res.ok, res.reason
    assert _worst(res.corners, truth) < 0.06 * pitch


def test_the_polish_never_leaves_the_grid_further_out(demo):
    from workflow.photo_fit import CLAMP_PITCHES, refine_corners
    tif, boxes, truth, pitch = demo
    for dx, dy in ((0.15, 0.0), (0.0, 0.15), (0.2, 0.1)):
        start = [(x + dx * pitch, y + dy * pitch) for x, y in truth]
        a = refine_corners(tif, boxes, start, polish=False)
        b = refine_corners(tif, boxes, start)
        assert b.ok
        assert _worst(b.corners, start) <= CLAMP_PITCHES * pitch + 1e-6
        if a.ok:
            assert _worst(b.corners, truth) <= _worst(a.corners, truth) + 0.01 * pitch


def test_the_honeycomb_is_not_polished():
    from workflow import scan_placement
    assert "polish=not hexagonal" in inspect.getsource(scan_placement)


# ------------------------------------------- finding 1: the advice it gives
class _Report:
    def __init__(self, sides, uv):
        self.flank_side_by_patch = sides
        self.patch_uv = uv


SQUARE = [(0, 0), (100, 0), (100, 80), (0, 80)]


@pytest.mark.parametrize("side,way", [("top", "down"), ("bottom", "up"),
                                      ("left", "right"), ("right", "left")])
def test_boxes_reaching_one_way_send_the_grid_the_other_way(side, way):
    from workflow.placement_probe import flank_hint
    names = [f"A{i}" for i in range(10)]
    rep = _Report({n: side for n in names},
                  {n: (0.1 * i, 0.95) for i, n in enumerate(names)})
    got = flank_hint(rep, names, SQUARE)
    assert got is not None
    corners, w = got
    assert w == way
    assert sorted(corners) == ["bottom-left", "bottom-right"]


def test_boxes_all_over_the_chart_name_all_four_corners():
    from workflow.placement_probe import flank_hint
    uv = {}
    for i in range(5):
        for j in range(5):
            uv[f"P{i}{j}"] = (i / 4, j / 4)
    rep = _Report({n: "left" for n in uv}, uv)
    corners, way = flank_hint(rep, list(uv), SQUARE)
    assert len(corners) == 4 and way == "right"


def test_boxes_that_disagree_get_no_direction():
    from workflow.placement_probe import flank_hint
    rep = _Report({"A": "top", "B": "bottom", "C": "left"},
                  {"A": (0, 0), "B": (1, 1), "C": (0.5, 0.5)})
    assert flank_hint(rep, ["A", "B", "C"], SQUARE) is None


def test_corners_are_named_where_they_are_in_the_picture():
    """A chart photographed upside down: its own first corner is at the
    bottom right of the picture, and that is the name the user gets."""
    from workflow.placement_probe import flank_hint
    upside_down = [(100, 80), (0, 80), (0, 0), (100, 0)]
    rep, flagged = _field(lambda u, v: (0.0, 12.0 * (1 - u) * (1 - v)))
    corners, _way = flank_hint(rep, flagged, upside_down)
    assert corners == ["bottom-right"]


def _field(move_at):
    """A 15 x 15 grid of boxes; a box reaches over its edge where the grid
    is more than a third of the largest move out, the way the edge lens sees
    it. *move_at(u, v)* is how far the grid sits off there (dx, dy)."""
    uv, vec, flank, flagged = {}, {}, {}, []
    worst = max(math.hypot(*move_at(i / 14, j / 14))
                for i in range(15) for j in range(15))
    for i in range(15):
        for j in range(15):
            n = f"P{i}_{j}"
            u, v = i / 14, j / 14
            uv[n] = (u, v)
            dx, dy = move_at(u, v)
            off = math.hypot(dx, dy)
            if off > worst / 3:
                vec[n] = (dx / off, dy / off)
                flank[n] = off / worst
                flagged.append(n)
    rep = _Report({}, uv)
    rep.flank_vec_by_patch = vec
    rep.flank_by_patch = flank
    return rep, flagged


def test_only_the_bottom_corners_off_names_only_the_bottom_corners():
    """The recheck of 425d3290c: the two bottom corners 18 px too high gave
    "drag all four corners down"."""
    from workflow.placement_probe import flank_hint
    rep, flagged = _field(lambda u, v: (0.0, -18.0 * v))   # grid too high
    corners, way = flank_hint(rep, flagged, SQUARE)
    assert sorted(corners) == ["bottom-left", "bottom-right"] and way == "down"


def test_the_whole_grid_off_names_all_four():
    from workflow.placement_probe import flank_hint
    rep, flagged = _field(lambda u, v: (15.0, 0.0))
    corners, way = flank_hint(rep, flagged, SQUARE)
    assert len(corners) == 4 and way == "left"


def test_one_corner_pulled_off_on_a_slant_names_that_corner_and_the_slant():
    """The recheck: one corner moved diagonally got no corner at all."""
    from workflow.placement_probe import flank_hint
    rep, flagged = _field(lambda u, v: (20.0 * (1 - u) * (1 - v),
                                        14.0 * (1 - u) * (1 - v)))
    corners, way = flank_hint(rep, flagged, SQUARE)
    assert corners == ["top-left"] and way == "up-left"
    from ui.dialogs.scanin_dialog import ScannerProfileDialog as D
    text = D._flank_text("Page 1", rep, flagged, SQUARE)
    assert "drag the top-left corner up and to the left a little" in text


def test_the_moved_profile_note_is_the_last_line_after_done():
    from ui.dialogs import scanin_dialog
    src = inspect.getsource(scanin_dialog.ScannerProfileDialog._finish)
    assert src.index("super()._finish(success)") < src.index("_say_archived_again")


def test_the_edge_sentence_has_no_percentage_and_says_what_to_drag():
    from ui.dialogs.scanin_dialog import ScannerProfileDialog as D
    names = [f"A{i}" for i in range(4)]
    rep = _Report({n: "bottom" for n in names},
                  {n: (0.3 * i, 1.0) for i, n in enumerate(names)})
    text = D._flank_text("Page 1", rep, names, SQUARE)
    assert "%" not in text and "agreement" not in text
    assert "drag the two bottom corners up a little" in text
    generic = D._flank_text("Page 1", None, names, SQUARE)
    assert "Drag the corners until every box sits inside its patch" in generic


def test_a_grid_that_is_off_does_not_also_blame_the_light():
    """Finding 9: a dark read caused by a grid off its patches said "too
    dark" on top of the edge warning."""
    from ui.dialogs import scanin_dialog
    src = inspect.getsource(scanin_dialog.ScannerProfileDialog._check_read_is_this_chart)
    assert 'job.get("grid_off")' in src
    src = inspect.getsource(scanin_dialog.ScannerProfileDialog._alignment_verdicts)
    assert "dark_head" in src


# ------------------------------------- finding 2: one alignment result window
def test_the_alignment_result_window_is_one_and_its_folder_goes():
    from ui.dialogs import scanin_dialog
    src = inspect.getsource(scanin_dialog.ScannerProfileDialog._show_alignment_result)
    assert "_close_alignment_result" in src
    import tempfile
    d = Path(tempfile.mkdtemp(prefix="chromiq-aligncheck-"))
    (d / "x.tif").write_bytes(b"0")
    scanin_dialog._ALIGNCHECK_TMPS.add(d)
    scanin_dialog._drop_all_aligncheck_tmps()
    assert not d.exists()
    assert d not in scanin_dialog._ALIGNCHECK_TMPS


# ----------------------------- finding 3: a raw photo's results beside it
def test_a_raw_photo_s_results_go_beside_the_raw_file(tmp_path):
    from ui.dialogs.scanin_dialog import ScannerProfileDialog as D
    raw = tmp_path / "shot.dng"
    raw.write_bytes(b"")
    tif = tmp_path / "cache" / "shot-linear.tif"
    assert D._result_dir({"source": raw}, tif) == tmp_path
    assert D._result_dir({}, tif) == tif.parent
    jpg = tmp_path / "shot.jpg"
    assert D._result_dir({"source": jpg}, tif) == tif.parent


# --------------------------------------- finding 7: exposure and middle grey
def _even(**kw):
    from workflow.scan_read_check import FrameEvenness
    base = dict(whites=20, white_low=230, white_high=238, white_mean=234,
                worst_off=2, brighter_side="", blacks=0, black_low=None,
                black_high=None, even=True, exposure="fine")
    base.update(kw)
    return FrameEvenness(**base)


def test_the_exposure_is_not_called_right_when_the_grey_says_otherwise():
    from workflow.scan_read_check import frame_evenness_lines
    ok = " ".join(frame_evenness_lines(_even(greys=4, grey_mean=125), 1))
    assert "The exposure looks right" in ok
    off = " ".join(frame_evenness_lines(_even(greys=4, grey_mean=175), 1))
    assert "The exposure looks right" not in off
    assert "The white patches average 234, between 180 and 242" in off


# ----------------------------------------------- finding 10: busy buttons
def test_the_alignment_buttons_are_greyed_while_busy():
    from ui.dialogs import scanin_dialog
    src = inspect.getsource(scanin_dialog.ScannerProfileDialog._set_busy)
    assert "_check_align_btn" in src and "_auto_align_btn" in src


# --------------------------------------------- finding 11: the left column
def test_the_left_column_boxes_are_laid_out_by_their_minimum():
    from ui.dialogs.scanin_dialog import _NoHeightForWidthBox
    assert _NoHeightForWidthBox().hasHeightForWidth() is False
    from ui.dialogs import scanin_dialog
    src = inspect.getsource(scanin_dialog.ScannerProfileDialog)
    assert "self._chromiq_box = _NoHeightForWidthBox(self)" in src
    assert "self._printer_box = _NoHeightForWidthBox(self)" in src
    assert 'tr("MEASURE · PRINTER PROFILE FROM A SCAN")' in src


# ------------------------------------------ findings 14 and 15: small things
def test_qt_s_folder_word_is_filled_in_from_its_other_context():
    from core.i18n import QT_CONTEXT_GAPS, QT_MNEMONIC_GAPS
    assert ("QAbstractFileIconProvider", "Folder", "QFileDialog") in QT_CONTEXT_GAPS
    assert ("QFileDialog", "&Look in:", "Look in:") in QT_MNEMONIC_GAPS


def test_the_patch_size_shows_two_places_like_the_table():
    from workflow.patch_size_check import _mm
    assert _mm(8.55).replace(",", ".") == "8.55"
    assert _mm(8.5).replace(",", ".") == "8.5"
    assert _mm(9.0) == "9"


def test_open_project_has_one_title_and_one_pattern():
    from ui.tabs import tab_chart
    src = inspect.getsource(tab_chart)
    assert 'tr("ChromIQ project") + " (project.json)"' in src
    assert 'tr("Open a printer profile project")' in src


# ------------------------------------- picture review of 425d3290c (B items)
def test_a_camera_build_is_named_a_camera_profile():
    from ui.dialogs import scanin_dialog
    src = inspect.getsource(scanin_dialog.ScannerProfileDialog._default_profile_name)
    assert "'camera' if self._is_camera_build() else 'scanner'" in src
    src = inspect.getsource(scanin_dialog.ScannerProfileDialog._is_camera_build)
    assert "_dcp_wanted()" in src and "is_raw" in src


def test_the_light_verdicts_are_said_again_after_done_and_never_from_a_bad_grid():
    from ui.dialogs import scanin_dialog
    D = scanin_dialog.ScannerProfileDialog
    fin = inspect.getsource(D._finish)
    assert fin.index("super()._finish(success)") < fin.index("_say_light_again")
    read = inspect.getsource(D._check_read_is_this_chart)
    assert 'job.get("grid_off")' in read and "light check skipped" in read


def test_install_says_the_dcp_is_copied_by_hand():
    from ui.dialogs import scanin_dialog
    src = inspect.getsource(scanin_dialog.ScannerProfileDialog._install_profile)
    assert 'with_suffix(".dcp")' in src and "Install Profile installs the ICC profile only" in src


def test_the_dng_converter_help_says_where_the_dng_really_goes():
    from workflow.dcp_texts import converter_help
    _t, body = converter_help()
    assert "temporary folder" in body and "in the photo's folder" not in body


def test_the_raw_reading_window_grows_with_its_text(qapp):
    from ui.raw_read_box import RawReadBox
    box = RawReadBox(None, "short", "#4c9")
    h0 = box.sizeHint().height()
    box.setLabelText("Lecture de la photo raw " + "tres-long-nom-de-fichier " * 12)
    assert box._label.height() >= box._label.heightForWidth(box._label.width())
    assert box.height() > h0 - 1
    box._closing = True
    box.close()
