"""A CHART WITH "Strip label position" LEFT GETS THE STANDARD WARNINGS (the i1iO redesign,
step 6; Knut 2026-12-01, answer 3; `workflow.warning_frame.left_findings`, wired into
Create Chart's notices, `TabChart._engine_text_notes`).

From the chart's own furniture (`workflow.i1io.left_layout.furniture_of`, A's hook), the
same formulas as a Top chart's are asked through the frame: each check fires exactly when
the formula its Top twin uses fires on the same values turned. A default chart (square,
hexagons, clip border, Letter) says nothing. Create Chart words them for the page as the
preview shows it; a Top chart goes the way it always went (the Left notes are never asked).
"""
from __future__ import annotations

from dataclasses import replace

import pytest

from workflow import text_edge_fit as tef
from workflow import warning_frame as wf
from workflow.layout_engine import page_frame as pf
from workflow.layout_engine.presets import default_recipe


@pytest.fixture(autouse=True)
def _on():
    from workflow.i1io import support
    was = support.i1io_enabled()
    support.set_enabled_for_this_process(True)
    yield
    support.set_enabled_for_this_process(was)


def _left(paper="A4", **fields):
    """A Left i1iO recipe (the landscape sheet's words), *fields* in those words."""
    r = pf.recipe_to_landscape(default_recipe("IO2", paper))
    return replace(r, strip_label_side="left", **fields)


def _found(r, n=400, report=None):
    """(the furniture, the findings) of the Left recipe *r*."""
    from workflow.i1io.left_layout import furniture_of
    f = furniture_of(r.build_kwargs(), n)
    return f, wf.left_findings(
        f, t=r.effective_text_edge_top_mm, b=r.effective_text_edge_mm,
        sides=r.effective_text_edge_clip_mm, markers=bool(r.helper_markers),
        marker_edge_mm=float(r.helper_marker_edge_mm or 0.0),
        marker_len_mm=float(r.helper_marker_len_mm or 0.0),
        markers_top_bottom=bool(r.helper_markers_top_bottom),
        markers_sides=bool(r.helper_markers_sides), report=report,
        rules=int(r.i1io_rules or 0))


@pytest.mark.parametrize("paper,fields", [
    ("A4", {}), ("Letter", {}), ("A4", {"i1io_hex": True}),
    ("A4", {"i1io_clip_border": True, "clip_content_mode": "notes",
            "clip_side": "top"}),
])
def test_a_default_left_chart_says_nothing(paper, fields):
    _f, found = _found(_left(paper, **fields))
    assert found == [], [x.message for x in found]


def _by(found, message):
    return [x for x in found if x.message == message]


@pytest.mark.parametrize("sides", [2.0, 4.0, 6.0, 7.0, 7.5, 8.0, 10.0, 14.0])
def test_sides_limits_the_strip_letters_as_t_does_on_top(sides):
    """Answer 2: "Sides" does not move the letters; crossing it is said."""
    f, found = _found(_left(text_edge_clip_mm=sides))
    ink = f["formula"]["label_ink_top_mm"]
    twin = tef.strip_letters_above_text_edge(ink, sides)
    hit = _by(found, "letters_past_sides")
    assert bool(hit) == (twin is not None)
    if hit:
        assert hit[0].answer == twin and hit[0].page_edge == "left"
        assert hit[0].control == wf.SIDES


@pytest.mark.parametrize("left", [21.0, 15.0, 12.0, 10.0, 8.0, 6.0])
def test_the_left_margin_holds_the_letters_off_the_patches(left):
    r = _left(margin_left=left)
    f, found = _found(r)
    ff = f["formula"]
    twin = tef.strip_label_overlap(ff["label_band_mm"], r.effective_text_edge_clip_mm,
                                   ff["label_ink_reach_mm"], anchor_mm=0.0,
                                   margin_anchored=True,
                                   ink_reach_mm=ff["label_ink_reach_mm"])
    hit = _by(found, "letters_on_patches")
    assert bool(hit) == (twin is not None)
    if hit:
        assert hit[0].answer == twin and hit[0].page_edge == "left"


@pytest.mark.parametrize("t", [4.0, 8.0, 10.0, 11.0, 12.0, 16.0])
def test_t_limits_the_patch_numbers_at_the_top(t):
    """Answer 3: the side formulas at the top, with T."""
    f, found = _found(_left(text_edge_top_mm=t))
    nb = f["number_band"]
    twin = tef.strip_letters_above_text_edge(nb[1], t)
    hit = _by(found, "numbers_past_t")
    assert bool(hit) == (twin is not None)
    if hit:
        assert hit[0].page_edge == "top" and hit[0].control == wf.T


@pytest.mark.parametrize("b", [4.0, 8.0, 9.0, 10.0, 14.0])
def test_b_limits_the_name_line_at_the_bottom(b):
    """Answer 6: the line with the chart's name is the Sheet text, with B."""
    f, found = _found(_left(text_edge_mm=b))
    W, H = f["page_mm"]
    below = H - f["sheet_text"]["rect"][3]
    # read with the tolerance of a printed pixel and the number shown (Knut's
    # pass of 4.3.91, S7): 0.07 mm past B is not said
    twin = tef.strip_letters_above_text_edge(below, b, tol_mm=wf.EDGE_DISTANCE_TOL_MM)
    hit = _by(found, "name_past_b")
    assert bool(hit) == (twin is not None)
    if hit:
        assert hit[0].page_edge == "bottom" and hit[0].control == wf.B


def test_the_numbers_keep_1_mm_from_the_patches():
    """Answer 5, asked of the furniture as it is drawn: a numbers band closer than 1 mm
    to the patches is said, one farther is not."""
    f, _ = _found(_left())
    for gap in (0.2, 0.9, 1.0, 1.4):
        g = dict(f)
        nb = list(f["number_band"])
        top = f["patch_area"][1]
        nb[3] = top - gap
        g["number_band"] = tuple(nb)
        hit = _by(wf.left_findings(g, t=0.0, b=0.0, sides=0.0, rules=1),
                  "numbers_near_patches")
        # a chart of the 4.3.83 rules is not told about a rule of new charts
        assert not _by(wf.left_findings(g, t=0.0, b=0.0, sides=0.0),
                       "numbers_near_patches")
        assert bool(hit) == (gap < 1.0 - 1e-6), gap


def test_the_numbers_keep_1_mm_from_the_clip_border():
    r = _left(i1io_clip_border=True, clip_content_mode="notes", clip_side="top")
    f, _ = _found(r)
    assert f["clip_band"] is not None
    for gap in (0.3, 0.9, 1.0, 2.0):
        g = dict(f)
        nb = list(f["number_band"])
        h = nb[3] - nb[1]
        # from what the clip border prints, its content's ink (answer 5)
        nb[1] = f["clip_ink_reach_mm"] + gap
        nb[3] = nb[1] + h
        g["number_band"] = tuple(nb)
        hit = _by(wf.left_findings(g, t=0.0, b=0.0, sides=0.0, rules=1),
                  "numbers_near_clip")
        assert bool(hit) == (gap < 1.0 - 1e-6), gap


def test_every_message_has_its_words_in_create_chart():
    import inspect
    from ui.tabs.tab_chart import TabChart
    src = inspect.getsource(TabChart._left_chart_text_notes)
    for key in wf.LEFT_MESSAGES:
        assert f'"{key}": tr(' in src, key


# ---- Create Chart ----------------------------------------------------------------------------

@pytest.fixture
def chart_tab(qapp, tmp_path):
    from PyQt6.QtCore import QSettings
    from core.argyll_runner import ArgyllRunner
    from core.file_manager import FileManager
    from core.settings import AppSettings
    from ui.tabs.tab_chart import TabChart
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "t.ini"), QSettings.Format.IniFormat)
    s.set("custom_output_path", str(tmp_path / "out"))
    s.set("use_chromiq_layout_engine", True)
    tab = TabChart(ArgyllRunner(s), FileManager(s), s)
    tab._switch_mode("manual")
    tab._manual_engine_check.setChecked(True)
    yield tab
    tab.deleteLater()


def test_create_chart_words_the_left_chart_s_notices(chart_tab, monkeypatch):
    """With the 4.3.83 rules "Sides" and "T" PLACE the letters and the numbers (old
    saves build as they were built); the left margin and B are what can still be
    crossed (the label offset moves the letters past the margin's reserve), and the
    notices name the page's own controls."""
    from ui.tabs.tab_chart import TabChart
    r = _left(strip_label_offset_x_mm=15.0, label_style_explicit=True, text_edge_mm=10.0)
    monkeypatch.setattr(TabChart, "_notice_layout_recipe", lambda self: r)
    warns, over = TabChart._engine_text_notes(chart_tab, None)
    said = "\n".join(over)
    assert warns == over and len(over) == 2, said
    assert "The strip letters are printed over the patches" in said
    assert "Make “Left” under “Margins (mm)” larger" in said
    assert "“B” under “Text distance from edge (mm)”" in said
    assert "Make “Bottom” under “Margins (mm)” larger" in said


def test_a_top_chart_never_asks_the_left_notes(chart_tab, monkeypatch):
    from ui.tabs.tab_chart import TabChart
    asked = []
    monkeypatch.setattr(TabChart, "_left_chart_text_notes",
                        lambda *a, **k: asked.append(1) or ([], []))
    for inst in ("i1", "CM", "SS", "CR30", "IO2"):
        r = default_recipe(inst, "A4")
        monkeypatch.setattr(TabChart, "_notice_layout_recipe", lambda self, r=r: r)
        TabChart._engine_text_notes(chart_tab, None)
    assert asked == []


@pytest.mark.parametrize("edge,length", [(2.0, 2.0), (4.0, 4.0), (6.0, 4.0), (8.0, 6.0)])
def test_the_helper_markers_hold_the_letters_as_on_top(edge, length):
    f, _ = _found(_left())
    ff = f["formula"]
    found = wf.left_findings(f, t=0.0, b=0.0, sides=0.0, markers=True,
                             marker_edge_mm=edge, marker_len_mm=length,
                             markers_top_bottom=False, markers_sides=True)
    # the page's "Sides" markers stand where a Top chart's top/bottom markers do
    twin = tef.strip_label_marker_overlap(0.0, ff["label_ink_top_mm"], True, edge, length,
                                          True, margin_anchored=True)
    hit = _by(found, "letters_on_markers")
    assert bool(hit) == (twin is not None)
    off = wf.left_findings(f, t=0.0, b=0.0, sides=0.0, markers=True, marker_edge_mm=edge,
                           marker_len_mm=length, markers_top_bottom=True,
                           markers_sides=False)
    assert not _by(off, "letters_on_markers")


@pytest.mark.parametrize("reach", [10.0, 17.0, 17.5, 20.0, 30.0])
def test_the_clip_border_against_the_top_margin(reach):
    f, _ = _found(_left())
    g = dict(f, clip_band=(0.0, 0.0, f["page_mm"][0], reach))
    found = wf.left_findings(g, t=4.0, b=0.0, sides=0.0)
    twin = tef.clip_content_overlap(wf.formula_edge(wf.LEFT, "top"), f["patch_area"][1],
                                    reach, 4.0)
    assert bool(_by(found, "clip_on_patches")) == (twin is not None)


@pytest.mark.parametrize("lift", [0.0, 5.0, 20.0, 40.0])
def test_the_name_line_against_the_patches(lift):
    f, _ = _found(_left())
    st = dict(f["sheet_text"])
    x0, y0, x1, y1 = st["rect"]
    st["rect"] = (x0, y0 - lift, x1, y1 - lift)
    g = dict(f, sheet_text=st)
    H = f["page_mm"][1]
    found = wf.left_findings(g, t=0.0, b=0.0, sides=0.0)
    twin = tef.strip_label_overlap(H - f["patch_area"][3], 0.0, H - st["rect"][1],
                                   anchor_mm=0.0, ink_reach_mm=H - st["rect"][1])
    assert bool(_by(found, "name_on_patches")) == (twin is not None)


# ---- the build's own three: held, near neighbour, off the sheet --------------------------------

@pytest.mark.parametrize("y", [0.0, 2.0, -2.0, 5.0, 9.0, -30.0, 60.0])
def test_label_offset_y_is_held_and_said_as_on_top(y):
    """The letters' sideways move (the page's "Y" on a Left chart) is held by the
    build's own decision (`chart.held_letters`, the same as the Top raster's
    `StripLabelShift`); the notices fire exactly when it says held / near the neighbour."""
    f, found = _found(_left(strip_label_offset_mm=y, label_style_explicit=True))
    shift = f["letter_shift"]
    held = bool(shift and shift["held"])
    near = bool(shift and shift["near_neighbour"])
    assert bool(_by(found, "letters_held")) == held
    assert bool(_by(found, "letters_near_neighbour")) == near
    if shift:
        assert shift["page_axis"] == "y"
    if y == 0.0:
        assert shift is None and not held and not near


def test_both_shift_notices_fire_on_some_value():
    seen = set()
    for y in (-60.0, -20.0, 3.0, 6.0, 20.0, 60.0):
        _f, found = _found(_left(strip_label_offset_mm=y, label_style_explicit=True))
        seen |= {x.message for x in found}
    assert {"letters_held", "letters_near_neighbour"} <= seen, seen


@pytest.mark.parametrize("x", [0.0, -6.0, -9.0, -12.0])
def test_ink_off_the_sheet_is_said_with_no_tolerance(x):
    f, found = _found(_left(strip_label_offset_x_mm=x, label_style_explicit=True))
    gone = [g for g in f["off_sheet"] if g["what"] != "number"]
    assert bool(_by(found, "letters_off_sheet")) == bool(gone)
    if gone:
        assert all(min(g["rect"][0], g["rect"][1]) < 0 for g in gone)


def test_numbers_off_the_sheet():
    f, _ = _found(_left())
    g = dict(f, off_sheet=[{"what": "number", "rect": (10.0, -1.0, 12.0, 2.0),
                            "where": "partly off"}])
    found = wf.left_findings(g, t=0.0, b=0.0, sides=0.0)
    assert _by(found, "numbers_off_sheet") and not _by(found, "letters_off_sheet")


def test_no_check_of_the_inventory_is_left_without_a_route():
    assert wf.checks("hook") == ()
