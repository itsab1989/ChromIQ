"""The turned i1Profiler files for charts with thin spacers and for strips up to
249 mm (4.3.130, approved by Basti 2026-12-25).

Shown on two A4 sheets with one i1Pro 2: 22 strips of 30 patches of about 7.97
mm with black and white spacers of about 0.3 mm, strips of 247.8 and 248.6 mm,
read against an i1Profiler chart of 30 x 8.04 mm without spacers. Only the
number of patches in a row and their order must match the sheet, so the file
states a patch that i1Profiler can fit 30 times into its 241.5 mm row.

What is pinned: the length the file states; that i1Profiler's measured rules
then give exactly the chart's rows and columns; what stays refused; that a chart
without spacers in a normal strip gets the settings it always got; that the note
says what has been tried; and that a measurement of such a chart comes back with
every reading on its own patch.
"""
from __future__ import annotations

import inspect
import json
import math
import os
import re

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core.file_manager import exports_subdir                       # noqa: E402
from workflow import i1profiler_turned as T                        # noqa: E402
from tests.test_i1profiler_turned_export import (                  # noqa: E402
    _attrs, _chart, _geometry, _strips_of)
from tests.test_i1profiler_turned_import import (                  # noqa: E402
    _expected_xyz, _mxf_from_txf, _xyz_by_sid)


#: The patch name as the file carries it.
NAME = r'<cc:Tag Name="SampleName" Value="([^"]*)"'


def _i1profiler_grid(n: int, w: float, page_w: float, cap: float):
    """i1Profiler's own grid (measured, docs/dev_pxwf_format.md):
    ``(columns, rows)``."""
    most = math.floor(min(cap, page_w - 31) / w + 1e-9)
    rows = math.ceil(n / most)
    return math.ceil(n / rows), rows


def _makes_the_charts_grid(plan, family):
    d = T.design_settings(plan, family)
    assert 0.0 <= d["patch_w_percent"] <= 100.0
    assert plan.columns * d["patch_w_mm"] <= 241.5 + 1e-9
    for cap in T.ROW_CAP_MM[family]:       # whichever end is the true one
        assert _i1profiler_grid(plan.columns * plan.rows, d["patch_w_mm"],
                                d["page_w_mm"], cap) \
            == (plan.columns, plan.rows)


def _long(folder, name, n=660, **kw):
    """A sheet of the shape that was read: area first, 22 strips of 30."""
    args = dict(layout_mode="area_first", area_method="by_grid", area_cols=22,
                area_rows=30, patch_w_mm=0.0, patch_h_mm=0.0,
                spacer_mode="bw", spacer_width_mm=0.3, edge_spacers=True,
                margin_top=38.5, margin_right=5.0, margin_bottom=10.0,
                margin_left=26.0, use_instrument_margins=False)
    args.update(kw)
    return _chart(folder, name, n, **args)


@pytest.fixture(scope="module")
def charts(tmp_path_factory):
    d = tmp_path_factory.mktemp("spaced")
    return {
        "long": _long(d / "long", "Long"),
        "long_plain": _long(d / "lp", "LongPlain", spacer_mode="none",
                            margin_bottom=10.6),
        "own": _chart(d / "own", "Own", 350, spacer_mode="colored"),
        "two": _chart(d / "two", "Two", 700, spacer_mode="bw",
                      spacer_width_mm=0.5),
        "right": _chart(d / "right", "Right", 350, spacer_mode="bw",
                        clip_side="right"),
    }


# ---------------------------------------------------------------------------
# The length the file states
# ---------------------------------------------------------------------------

def test_the_stated_length_is_the_printed_one_while_the_row_can_hold_it():
    assert T.stated_length_mm(24, 240.0) == 10.0
    assert T.stated_length_mm(30, 241.5) == 8.05
    assert T.stated_length_mm(30, 8.05 * 30 + 0.01) == 8.05
    # a spaced strip: the row is as long as the strip on paper
    assert T.stated_length_mm(21, 230.0) == pytest.approx(10.95)


def test_a_longer_strip_is_stated_as_long_as_the_row_can_hold():
    assert T.stated_length_mm(30, 247.8) == 8.05
    assert T.stated_length_mm(23, 248.0) == 10.5
    assert T.stated_length_mm(29, 248.0) == 8.32        # cut, not rounded
    lo, hi = T.ROW_CAP_MM["i1Pro 2"]
    for per in range(10, 35):
        L = T.stated_length_mm(per, 248.0)
        # exactly per patches on a row, wherever in 241.5..242.4 the cap is
        assert math.floor(lo / L + 1e-9) == math.floor(hi / L) == per
        # and never further from the sheet than on the ones that were read
        assert L * per / 248.0 > 0.972
        L = T.stated_length_mm(per, T.STRIP_MAX_MM)
        assert math.floor(lo / L + 1e-9) == math.floor(hi / L) == per
        assert L * per / T.STRIP_MAX_MM > 0.968


@pytest.mark.parametrize("key", ["long", "long_plain", "own", "two", "right"])
def test_i1profilers_rules_give_exactly_the_charts_grid(charts, key):
    plan = T.plan_for(charts[key])
    assert plan.families == ["i1Pro 2", "i1Pro 3"], (plan.reasons,
                                                     plan.family_reasons)
    for fam in T.FAMILIES:
        _makes_the_charts_grid(plan, fam)


@pytest.mark.parametrize("paper", ["A4", "Letter", "A4R", "LetterR", "4x6",
                                   "Legal", "A3", "127x178"])
@pytest.mark.parametrize("width", [0.3, 1.0])
def test_every_paper_with_spacers_keeps_its_grid(tmp_path, paper, width):
    ti2 = _chart(tmp_path, "P", 150, paper=paper, patch_w_mm=8.0,
                 patch_h_mm=8.0, spacer_mode="bw", spacer_width_mm=width)
    plan = T.plan_for(ti2)
    assert plan.families == ["i1Pro 2", "i1Pro 3"], (plan.reasons,
                                                     plan.family_reasons)
    assert plan.spacer_mm == pytest.approx(width, abs=0.05)
    for fam in T.FAMILIES:
        _makes_the_charts_grid(plan, fam)


def test_the_sheet_that_was_read(charts):
    plan = T.plan_for(charts["long"])
    assert (plan.rows, plan.columns) == (22, 30)
    assert 247.0 < plan.strip_len_mm < 248.1
    assert plan.spacer_mm == pytest.approx(0.3, abs=0.05)
    assert plan.shortened and plan.patch_len_mm == 8.05


def test_a_25_mm_patch_and_its_spacer_state_i1profilers_longest(tmp_path):
    ti2 = _chart(tmp_path, "Big", 60, patch_w_mm=10.0, patch_h_mm=25.0,
                 spacer_mode="bw")
    plan = T.plan_for(ti2)
    assert plan.qualifies, plan.family_reasons
    assert plan.patch_len_mm == 25.0 and not plan.shortened
    for fam in T.FAMILIES:
        _makes_the_charts_grid(plan, fam)


# ---------------------------------------------------------------------------
# What stays refused
# ---------------------------------------------------------------------------

def test_a_spacer_wider_than_1_mm_is_refused_with_its_width(tmp_path):
    ti2 = _chart(tmp_path, "W", 200, spacer_mode="bw", spacer_width_mm=1.2)
    plan = T.plan_for(ti2)
    assert plan.families == []
    assert re.search(r"spacers between its patches are 1\.\d+ mm wide, .*at "
                     r"most 1 mm", plan.reasons[0]), plan.reasons


def test_bare_paper_between_the_patches_is_still_refused(tmp_path):
    ti2 = _chart(tmp_path, "G", 200, spacer_mode="none", inter_patch_mm=0.5)
    plan = T.plan_for(ti2)
    assert plan.families == [] and "there is a gap of" in plan.reasons[0]


def test_a_patch_shorter_than_7_mm_is_refused_by_its_own_length(tmp_path):
    """6.5 mm and a 1 mm spacer make 7.5 mm, but the patch is what is read."""
    ti2 = _chart(tmp_path, "S", 200, spacer_mode="bw", patch_h_mm=6.5,
                 patch_w_mm=8.0)
    plan = T.plan_for(ti2)
    for fam in T.FAMILIES:
        assert re.match(r"the patches are 6\.\d\d mm long",
                        plan.family_reasons[fam][0]), plan.family_reasons


def test_a_7_mm_patch_with_a_spacer_qualifies(tmp_path):
    ti2 = _chart(tmp_path, "S7", 200, spacer_mode="bw", patch_h_mm=7.0,
                 patch_w_mm=8.0, spacer_width_mm=0.3)
    assert T.plan_for(ti2).qualifies


def test_35_patches_in_248_mm_would_fall_below_i1profilers_7_mm(tmp_path):
    ti2 = _long(tmp_path, "Many", n=22 * 35, area_rows=35, spacer_mode="none",
                margin_bottom=10.6)
    plan = T.plan_for(ti2)
    assert plan.columns == 35 and 247.0 < plan.strip_len_mm < 248.1
    for fam in T.FAMILIES:
        why = plan.family_reasons[fam]
        assert len(why) == 1 and "6.90 mm long there" in why[0], why
        assert "7 mm these files are written for" in why[0]


def test_a_strip_past_249_mm_is_refused_and_both_ways_out_are_named(tmp_path):
    ti2 = _long(tmp_path, "Past", margin_bottom=7.5)
    plan = T.plan_for(ti2)
    assert plan.strip_len_mm > 249
    for fam in T.FAMILIES:
        assert "longer than the 249 mm that fit the ruler of an i1Pro 2" \
            in plan.family_reasons[fam][0]
    note = T.note_not_qualified(plan, "Past")
    assert note.count("margin larger, until the strips are at most 249 mm") == 1
    # both lengths of the strip, and why they differ
    assert f"{plan.strip_len_mm:.1f} mm long from the first patch" in note
    assert note.count(f"Create Chart shows {plan.shown_len_mm:.1f} mm") == 1


def _shown_on_create_chart(ti2):
    from workflow.margin_inspector import measure_from_engine
    report, _ruler = measure_from_engine(
        ti2.with_name(f"{ti2.stem}.channels.json"))
    return report.strip_length_mm


def test_the_longest_strip_that_was_read_gets_its_files(tmp_path):
    """248.64 mm from first patch to last were read with a real i1Pro 2
    (249.34 mm with the spacers at the ends), so such a chart is not refused."""
    ti2 = _long(tmp_path, "Proven", dpi=360, margin_bottom=9.0,
                spacer_width_mm=0.35)
    plan = T.plan_for(ti2)
    assert plan.strip_len_mm == pytest.approx(248.64, abs=0.1)
    assert _shown_on_create_chart(ti2) == pytest.approx(249.34, abs=0.1)
    assert plan.qualifies and plan.patch_len_mm == 8.05


def test_the_note_and_create_chart_name_the_same_strip_alike(charts):
    plan = T.plan_for(charts["long"])
    shown = f"{_shown_on_create_chart(charts['long']):.1f}"
    assert shown != f"{plan.strip_len_mm:.1f}"
    text = "\n".join(T._sheet_notes(plan))
    assert f"{plan.strip_len_mm:.1f} mm long from the first patch" in text
    assert text.count(f"Create Chart shows {shown} mm") == 1
    # no spacers at the ends: one length, and no sentence about two
    plain = T.plan_for(charts["long_plain"])
    assert f"{_shown_on_create_chart(charts['long_plain']):.1f}" \
        == f"{plain.strip_len_mm:.1f}"
    assert "Create Chart shows" not in "\n".join(T._sheet_notes(plain))


# ---------------------------------------------------------------------------
# A chart 4.3.129 wrote files for gets the same ones
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("length", [7.0, 8.0, 8.88, 10.0, 24.0])
def test_a_plain_chart_states_its_printed_patch_as_before(tmp_path, length):
    """The old rule, worked out here from the rectangles, against the new."""
    ti2 = _chart(tmp_path, "Plain", 200, patch_w_mm=8.0, patch_h_mm=length)
    lay = _geometry(ti2)
    mm = 25.4 / lay["dpi"]
    _s, by_strip = _strips_of(lay)
    spans = [(m[-1]["y"] + m[-1]["h"] - m[0]["y"]) * mm / len(m)
             for m in by_strip.values()]
    plan = T.plan_for(ti2)
    assert plan.patch_len_mm == round(sum(spans) / len(spans), 2)
    assert not plan.shortened and plan.spacer_mm == 0.0
    T.write_turned_export(ti2, tmp_path / "x", "Plain")
    files = T.TurnedFiles(tmp_path / "x", "Plain")
    order = json.loads(files.order.read_text(encoding="utf-8"))
    assert list(order) == ["version", "what", "chart", "chart_sha256", "turn",
                           "patches", "rows", "columns", "sheets",
                           "patch_length_mm", "strip_width_mm", "families",
                           "row_to_strip", "order"]
    note = files.note.read_text(encoding="utf-8")
    assert "on this sheet" not in note and "Coloured spacers" not in note


# ---------------------------------------------------------------------------
# The files and the note
# ---------------------------------------------------------------------------

def test_the_file_and_its_note_for_the_sheet_that_was_read(charts, tmp_path):
    res = T.write_turned_export(charts["long"], tmp_path, "L")
    assert not res.skipped
    files = T.TurnedFiles(tmp_path, "L")
    for fam in T.FAMILIES:
        a = _attrs(files.txf(fam))
        assert a["PatchSizeWidthValue"] == "8.05"
        assert (a["NumberPatchColumns"], a["NumberPatchRows"],
                a["NumberPatchPages"]) == ("30", "22", "1")
        assert float(a["PageWidth"]) == T.PAGE_W_MM
    order = json.loads(files.order.read_text(encoding="utf-8"))
    assert order["patch_length_mm"] == 8.05
    assert order["sheet_strip_length_mm"] == pytest.approx(247.8, abs=0.5)
    assert order["sheet_spacer_mm"] == pytest.approx(0.3, abs=0.05)
    note = files.note.read_text(encoding="utf-8")
    for must in ("columns: 30, rows: 22, pages: 1, patch width 8.05 mm",
                 "about 0.3 mm wide",
                 "Coloured spacers have not been tried",
                 "An i1Pro 3 has not been tried yet",
                 "the ruler of the i1Pro 3 has not been tried",
                 "the first i1Pro, whose ruler ends at about 238 mm",
                 "5. Check the chart i1Profiler now shows"):
        assert must in note, must
    assert "—" not in note


def test_only_what_is_on_the_sheet_is_in_its_note(charts, tmp_path):
    for key, spacers, long in (("own", True, False),
                               ("long_plain", False, True)):
        T.write_turned_export(charts[key], tmp_path, key)
        note = T.TurnedFiles(tmp_path, key).note.read_text(encoding="utf-8")
        assert ("The spacers on this sheet" in note) is spacers
        assert ("The long strips on this sheet" in note) is long


def test_no_text_still_says_a_chart_must_have_no_spacers():
    from ui import file_guide
    from ui.dialogs import settings_dialog
    for mod in (T, file_guide, settings_dialog):
        src = re.sub(r'"\s*\n\s*"', "", inspect.getsource(mod))
        for gone in ("with no spacers and every strip full",
                     "with no spacers between the patches",
                     "count every spacer as a patch",
                     "Nobody has yet read such a sheet"):
            assert gone not in src, (mod.__name__, gone)


# ---------------------------------------------------------------------------
# The way back
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("key", ["long", "own", "two", "right"])
def test_a_measurement_of_a_chart_with_spacers_comes_back_patch_for_patch(
        charts, tmp_path, key):
    """The written ``.txf`` read back as i1Profiler would measure it, imported
    through the doors' own functions."""
    from workflow.measurement_import import (assess,
                                             complete_from_turned_order)
    from workflow.reference_convert import cxf_measurement_to_ti3
    ti2 = charts[key]
    stem = ti2.stem
    folder = exports_subdir(ti2.parent)
    assert not T.write_turned_export(ti2, folder, stem).skipped
    files = T.TurnedFiles(folder, stem)
    plan = T.plan_for(ti2)
    # entry j of the file is the patch at that place of the PRINTED sheet
    strips, by_strip = _strips_of(_geometry(ti2))
    names = re.findall(NAME, files.txf("i1Pro 2").read_text(encoding="utf-8"))
    assert len(names) == plan.rows * plan.columns
    rows = sorted(enumerate(strips), key=lambda e: (
        e[1]["page"], e[1]["x"] if plan.turn == T.CLOCKWISE else -e[1]["x"]))
    for j, name in enumerate(names):
        c, r = divmod(j, plan.rows)
        strip = by_strip[rows[r][0]]
        place = (plan.columns - 1 - c) if plan.turn == T.CLOCKWISE else c
        assert strip[place]["loc"] == name
    for fam in T.FAMILIES:
        mxf = _mxf_from_txf(files.txf(fam), tmp_path / f"{T.file_tag(fam)}.mxf")
        ti3 = cxf_measurement_to_ti3(mxf, tmp_path / f"{T.file_tag(fam)}.ti3")
        v = assess(ti3, ti2)
        assert v.ok and v.turned_order, v.reason
        assert complete_from_turned_order(ti3, ti2) == len(plan.order)
        assert _xyz_by_sid(ti3) == _expected_xyz(ti2, tmp_path)
