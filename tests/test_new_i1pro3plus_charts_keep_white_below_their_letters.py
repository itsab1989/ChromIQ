"""An i1Pro 3 Plus chart begun from 4.3.131 on keeps bare paper between its
strip letters and its strips, to put the instrument down on (decided on
2026-12-26), and no other chart moves: not an older one, and not one of any
other instrument.

With "Use instrument margins" the letters hang 4 mm from the paper's edge and
the strip starts at the top margin. Where the instrument's row says 9 or 6 mm
(A3, A2 and the small papers) the letters were printed on the first spacer and
the first patch. The white is the clear length ArgyllCMS keeps there
(printtarg.c, `lcar`), 20 mm. `letters_clear_patches` in the build
arguments says that a chart was begun since; `instruments.letters_rule_on` when
it counts, `geometry._law_ends` what it does.
"""
from __future__ import annotations

import json
import os
from dataclasses import replace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from data.patch_db import PAPER_SIZES                           # noqa: E402
from tests._strip_letter_overlap import measure                 # noqa: E402
from tests.test_the_i1pro3plus_strips_use_the_long_ruler import (  # noqa: E402,F401
    _P3_ROW, _guided_row, _open, _pick, _rows_say, qapp, session, store)
from workflow.chart_creator import (                            # noqa: E402
    ChartParams, engine_build_kwargs)
from workflow.layout_engine import geometry, instruments, papers  # noqa: E402
from workflow.layout_engine.presets import (                    # noqa: E402
    LayoutRecipe, PresetStore, default_recipe)

BOTH = ("p3",)
MODES = ("area_first", "patch_first")
#: printtarg.c, "Leading clear area before first patch"
WHITE = {"p3": 20.0}


def _new(inst, paper, mode, **over):
    """A new Manual chart at its factory settings, as the panel hands it on:
    "Use instrument margins" with the numbers of Preferences > Instrument
    Limits for this instrument and paper, or the built-in ones."""
    from core.settings import AppSettings, thresholds_for_combo
    w, h = papers.piece_mm_of({"instrument": inst, "paper": paper})
    row = thresholds_for_combo(AppSettings().get_margin_thresholds(), inst,
                               w, h)
    if not row:                 # the panel's own fallback, small papers
        row = {k.upper(): v for k, v in
               instruments.builtin_instrument_margins(inst, paper).items()}
    r = replace(default_recipe(inst, paper), layout_mode=mode,
                area_ratio=1.0, use_instrument_margins=True,
                **{f: float(row[k]) for k, f in (
                    ("T", "margin_top"), ("R", "margin_right"),
                    ("B", "margin_bottom"), ("L", "margin_left"))})
    return replace(r, **over)


def _before(kw):
    """The same chart as 4.3.130 laid it out."""
    return {k: v for k, v in kw.items()
            if k not in ("letters_clear_patches", "auto_strip")}


def _laid(kw):
    """(patches on a sheet, patches a strip, top of the strip's first spacer,
    lowest ink of the letters), millimetres from the paper's edge."""
    g = instruments.geom_from_build_kwargs(kw)
    w, h = papers.piece_mm_of(kw)
    n = geometry.patches_per_sheet(g, w, h)
    la = geometry.compute(g, w, h, n)
    pl = geometry.placement(g, w, h, la)
    return (n, la.steps_in_pass,
            round(pl.y0_first - (g.pspa if g.edge_spacers else 0.0), 4),
            round(pl.leader_top + g.label_ink_reach_mm, 4))


# --- on paper ---------------------------------------------------------------
@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("inst", BOTH)
def test_the_full_white_is_below_the_letters(tmp_path, inst, mode):
    """Every paper of the list, one full page, the renderer's own pixels. The
    helper measures from the letters to the first patch; the edge spacer before
    it is white between black patches, so its length is taken off."""
    for paper in PAPER_SIZES:
        kw = _new(inst, paper, mode).build_kwargs()
        n = _laid(kw)[0]
        got = measure(dict(kw, dpi=300), n, tmp_path / paper)
        spacer = instruments.geom_from_build_kwargs(kw).pspa
        assert not got.touches, paper
        assert got.clear_mm - spacer >= WHITE[inst], (
            paper, got.clear_mm, spacer)
        assert got.patches == n, paper


@pytest.mark.parametrize("inst", BOTH)
def test_guided_charts_have_the_full_white_too(tmp_path, inst):
    for paper in PAPER_SIZES:
        kw = engine_build_kwargs(ChartParams(
            instrument=inst, paper=paper, disable_left_border=False,
            auto_strip_mm=475.0))
        got = measure(dict(kw, dpi=300), _laid(kw)[0], tmp_path / paper)
        spacer = instruments.geom_from_build_kwargs(kw).pspa
        assert got.clear_mm - spacer >= WHITE[inst], (paper, got.clear_mm)


@pytest.mark.parametrize("margins", ["row", "6 mm, nobody typed them"])
@pytest.mark.parametrize("inst", BOTH)
def test_a_calibration_chart_of_few_patches_has_it_too(tmp_path, inst,
                                                       margins):
    """The number of patches decides their size with "Prioritise chart area".
    The second case is a target whose stored layout has the tick off and the
    6 mm every recipe starts with (a chart made without choosing margins),
    after its instrument was changed."""
    over = {} if margins == "row" else dict(
        use_instrument_margins=False, margin_top=6.0, margin_right=6.0,
        margin_bottom=6.0, margin_left=6.0, patch_area_align="center-left")
    for paper in ("A3", "A4", "4x6"):
        for n in (12, 63, 70):
            kw = _new(inst, paper, "area_first", **over).build_kwargs()
            got = measure(dict(kw, dpi=300), n, tmp_path / f"{paper}{n}")
            spacer = instruments.geom_from_build_kwargs(kw).pspa
            assert got.clear_mm - spacer >= WHITE[inst], (paper, n)


def test_the_same_charts_without_the_rule_do_have_letters_on_the_strip(
        tmp_path):
    """The proof that the test above can fail."""
    kw = _before(_new("p3", "A3", "area_first").build_kwargs())
    got = measure(dict(kw, dpi=150), _laid(kw)[0], tmp_path / "p3")
    assert got.clear_mm < 2.0 and got.touches


@pytest.mark.parametrize("inst", ["i1", "CM", "CR30", "SS", "41", "51"])
def test_every_other_instrument_is_laid_out_as_before(inst):
    """Testers own them and read their charts. A recipe that carries the mark
    all the same (written by hand) changes nothing for them either; the
    SpectroScan and the CR30 have their own rule of 4.3.96 in Guided."""
    for paper in ("A4", "A3", "A2", "4x6"):
        r = default_recipe(inst, paper)
        assert not r.letters_clear_patches and not r.margin_top_typed
        assert "letters_clear_patches" not in r.build_kwargs()
        if inst in ("CR30", "SS"):
            continue
        for mode in MODES:
            r = replace(default_recipe(inst, paper), layout_mode=mode,
                        use_instrument_margins=True)
            marked = replace(r, letters_clear_patches=True,
                             margin_top_typed=True)
            assert marked.build_kwargs() == r.build_kwargs()
            assert marked.to_dict() == r.to_dict()
            assert instruments.geom_from_build_kwargs(
                {**r.build_kwargs(), "letters_clear_patches": True}) == \
                instruments.geom_from_build_kwargs(r.build_kwargs())


# --- only where the white is too short ----------------------------------------
_STYLES = {
    "factory": {},
    "helper markers": {"helper_markers": True},
    "no clip border": {"clip_border": False, "clip_content_mode": "off"},
    "clip border on the right": {"clip_side": "right"},
    "labels turned": {"indicator_rotation": 90},
    "underlined": {"underline_mode": "black"},
    "bold": {"indicator_bold": True},
}


@pytest.mark.parametrize("style", list(_STYLES))
@pytest.mark.parametrize("inst", BOTH)
def test_only_a_chart_with_too_little_white_is_moved(inst, style):
    moved = 0
    for paper in PAPER_SIZES:
        for mode in MODES:
            kw = _new(inst, paper, mode, **_STYLES[style]).build_kwargs()
            without = {k: v for k, v in kw.items()
                       if k != "letters_clear_patches"}
            n0, s0, top0, _ends0 = _laid(without)
            n1, s1, top1, ends1 = _laid(kw)
            # (the letters as the rule reckons them: a "Q" among them)
            white = WHITE[inst]
            if ends1 + white <= top0:
                assert (n1, s1, top1) == (n0, s0, top0), (paper, mode)
            else:
                moved += 1
                assert top1 >= ends1 + white - 1e-3
                assert top1 > top0
    assert moved, "this style shows nothing"


def test_letters_switched_off_move_nothing():
    for inst in BOTH:
        kw = _new(inst, "A3", "area_first",
                  show_strip_indicators=False).build_kwargs()
        assert kw.get("draw_indicators") is False
        without = {k: v for k, v in kw.items() if k != "letters_clear_patches"}
        assert _laid(kw) == _laid(without)


#: the letters as somebody may want them, in the chart or in Preferences
_LETTERS = [
    {"indicator_size_mm": 3.0}, {"indicator_size_mm": 8.0},
    {"strip_label_offset_mm": 5.0}, {"strip_label_offset_mm": -2.0},
    {"text_edge_top_mm": 2.0}, {"text_edge_top_mm": 15.0},
    {"strip_indicator_gap_mm": 3.0},
    {"indicator_size_mm": 5.0, "indicator_rotation": 90}]


@pytest.mark.parametrize("letters", _LETTERS, ids=str)
def test_the_white_is_reckoned_from_the_real_ink(tmp_path, letters):
    """A size, an offset or a distance somebody chose is kept, and the 20 mm
    with it (they were switched off by it, with a green "Margins: OK")."""
    for paper in ("A3", "A2", "203x254"):
        for mode in MODES:
            kw = _new("p3", paper, mode, **letters).build_kwargs()
            for name, value in letters.items():
                key = {"text_edge_top_mm": "text_edge_top",
                       "strip_indicator_gap_mm": "strip_indicator_gap"}.get(
                           name, name)
                assert kw[key] == value
            n = _laid(kw)[0]
            _n, _s, top, ends = _laid(kw)
            assert top - ends >= 20.0, (paper, mode)
            if kw.get("indicator_rotation"):
                continue                # (the helper reads upright letters)
            got = measure(dict(kw, dpi=300), n, tmp_path / (paper + mode))
            spacer = instruments.geom_from_build_kwargs(kw).pspa
            assert got.clear_mm - spacer >= 20.0, (paper, mode)


def test_the_size_from_preferences_keeps_the_white(qapp, store,
                                                   session):  # noqa: F811
    """Preferences, Chart Layout, hands its label size to every new Manual
    chart: nobody typed anything in this one."""
    _begin(store)
    store.set("strip_indicator_size_mm", 3.0)
    t = session()
    panel = t._manual_layout_panel
    _pick(panel.instr, "p3")
    _pick(panel.paper, "A3")
    _pick(panel.layout_mode, "area_first")
    kw = t._current_layout_recipe().build_kwargs()
    assert kw["indicator_size_mm"] == 3.0
    _n, _s, top, letters = _laid(kw)
    assert top >= letters + 20.0


def test_letters_moved_so_far_that_nothing_fits_are_left_to_the_warning():
    """No sheet is refused for the white that 4.3.130 laid out."""
    for mode in MODES:
        kw = _new("p3", "A3", mode, strip_label_offset_mm=380.0).build_kwargs()
        n, _s, top, letters = _laid(kw)
        assert n > 200 and top <= 20.0 < letters


def test_the_chart_offset_moves_letters_and_strips_together():
    """The offset of the whole chart is not white below the letters. (With
    "Prioritise chart area" there is no such offset.)"""
    for y in (-3.0, 4.0, 30.0):
        still, moved = (_laid(_new("p3", "A3", "patch_first", offset_y_mm=o)
                              .build_kwargs()) for o in (0.0, y))
        assert moved[:2] == still[:2]
        assert moved[2] - still[2] == pytest.approx(y, abs=1e-3)
        assert moved[3] - still[3] == pytest.approx(y, abs=1e-3)


def test_only_two_sheets_give_up_the_tail_of_a_q():
    """Where the letters have a band of their own, a "Q" among them: all other
    sheets have the whole white, these two would lose a row for it. (Guided:
    18.8 mm in the pixels.)"""
    less = {}
    for paper in PAPER_SIZES:
        for name, kw in (
                ("guided", engine_build_kwargs(ChartParams(
                    instrument="p3", paper=paper, disable_left_border=False,
                    auto_strip_mm=475.0))),
                ("manual", _new("p3", paper, "patch_first",
                                use_instrument_margins=False, margin_top=6.0,
                                margin_right=6.0, margin_bottom=6.0,
                                margin_left=6.0).build_kwargs())):
            assert kw["letters_clear_patches"] is True
            n, _s, top, letters = _laid(kw)
            if top - letters < 20.0 - 1e-6:
                less[paper, name] = (n, round(top - letters, 1))
    assert less == {
        ("A4R", "guided"): (112, 19.0), ("203x254", "guided"): (90, 19.0),
        ("A4R", "manual"): (112, 18.5), ("203x254", "manual"): (90, 18.5)}
    # …and never more than the tail: letters moved down push the strip down
    kw = _new("p3", "A4R", "patch_first", use_instrument_margins=False,
              margin_top=6.0, margin_right=6.0, margin_bottom=6.0,
              margin_left=6.0, strip_label_offset_mm=5.0).build_kwargs()
    n, _s, top, letters = _laid(kw)
    assert top - letters >= 20.0 and n < 112


def _note(kw_over, **recipe):
    """What "Measured from Preview" says of a new A3 chart, the first row
    where the layout has it."""
    from ui.tabs.tab_chart import TabChart
    r = replace(_new("p3", "A3", recipe.pop("mode", "area_first"), **recipe),
                **kw_over)
    kw = r.build_kwargs()
    return TabChart._short_white_note(
        r, instruments.geom_from_build_kwargs(kw), _laid(kw)[2])


def test_too_little_white_is_said_and_only_then():
    typed = dict(use_instrument_margins=False, margin_top_typed=True)
    for mode in MODES:
        assert _note({}, mode=mode) is None
        assert _note({"indicator_size_mm": 3.0}, mode=mode) is None
    said = _note(dict(typed, margin_top=20.0))
    assert "“Top”" in said and "it needs 20 mm" in said
    assert "—" not in said
    # doing what it says is enough
    import re
    more = float(re.search(r"by about ([\d.]+) mm", said)[1])
    assert _note(dict(typed, margin_top=20.0 + more + 0.1)) is None
    # letters ON the patches have the warning they always had
    assert _note(dict(typed, margin_top=9.0)) is None
    # held by the top margin, "Top" moves both: "Y" is named
    low = _note(dict(typed, strip_label_offset_mm=6.0), mode="patch_first")
    assert "“Y” next to “Label offset”" in low
    # an older chart, and every other instrument, never
    assert _note(dict(typed, margin_top=20.0,
                      letters_clear_patches=False)) is None
    from ui.tabs.tab_chart import TabChart
    for inst in ("i1", "CM", "SS", "CR30"):
        r = replace(_new(inst, "A3", "area_first"), letters_clear_patches=True)
        g = instruments.geom_from_build_kwargs(r.build_kwargs())
        for top in (9.0, 12.0, 15.0):
            assert TabChart._short_white_note(r, g, top) is None


def test_the_panel_says_it_instead_of_margins_ok():
    """The notices of "Measured from Preview" themselves, with the first row
    measured where the layout has it."""
    from types import SimpleNamespace
    from tests.test_the_raised_left_margin_is_reported import _Tab
    from ui.tabs.tab_chart import TabChart
    for top, said in ((20.0, True), (40.0, False)):
        r = _new("p3", "A3", "area_first", use_instrument_margins=False,
                 margin_top_typed=True, margin_top=top)
        report = SimpleNamespace(top_mm=top, bottom_mm=9.0, left_mm=26.0,
                                 right_mm=9.0)
        _all, over = TabChart._engine_text_notes(_Tab(r), report)
        assert any("mm of empty paper between the strip letters" in x
                   for x in over) is said, (top, over)


def test_the_tail_of_a_q_is_not_warned_about():
    from ui.tabs.tab_chart import TabChart
    r = _new("p3", "A4R", "patch_first", use_instrument_margins=False,
             margin_top=6.0, margin_right=6.0, margin_bottom=6.0,
             margin_left=6.0)
    kw = r.build_kwargs()
    assert TabChart._short_white_note(
        r, instruments.geom_from_build_kwargs(kw), _laid(kw)[2]) is None


def test_turned_letters_are_reckoned_for_a_full_page():
    """Turned, the longest label decides how far they reach: the capacity,
    asked without a count, and the build of that many patches agree."""
    for mode in MODES:
        kw = _new("p3", "A2", mode, indicator_rotation=90).build_kwargs()
        n = _laid(kw)[0]
        assert _laid(dict(kw, area_target_count=n))[1:] == _laid(kw)[1:], mode


def test_area_first_asks_until_letters_and_patches_agree():
    """The patch size decides where the letters end and the other way round;
    this sheet needs the third answer, or its strip runs past the margin."""
    from workflow.layout_engine import area_fit
    kw = dict(_new("p3", "594x420", "area_first",
                   indicator_rotation=90).build_kwargs(),
              area_target_count=300)
    size = area_fit.derive_area_patch_size(kw)
    g = instruments.geom_from_build_kwargs(
        {**kw, "patch_w": size[0], "patch_h": size[1]})
    top = geometry._law_ends(g, 420.0, g.margin_t, g.margin_b)[0]
    assert area_fit._derive_area_patch_size(kw, top) == size


@pytest.mark.parametrize("engine", [True, False])
@pytest.mark.parametrize("since", [False, True])
def test_defaults_without_a_manual_layout_are_the_same_in_both_modes(
        qapp, store, session, engine, since):                 # noqa: F811
    """Saved on the i1Pro 3 Plus from Guided, or with the layout by printtarg:
    before 4.3.131 = 220 mm and no white, in Manual too; since = both."""
    store.set("use_chromiq_layout_engine", engine)
    store.set("chart_mode", "guided")
    store.set("chart_instrument", "p3")
    store.set("chart_paper", "A3")
    if since:
        store.set("chart_auto_strip_mm", 475.0)
    t = session()
    for begin in (lambda: t._apply_ui_state({}),
                  t._open_on_saved_defaults_as_a_fresh_start):
        begin()
        t._manual_btn.click()
        t._set_engine_checked(True)
        r = t._manual_layout_panel.get_recipe()
        assert r.instrument == "p3"
        assert r.auto_strip_mm == t._guided_auto_strip() == (
            475.0 if since else 0.0)
        assert r.letters_clear_patches is since


def test_a_saved_layout_preset_keeps_its_own_answer(
        qapp, store, session, monkeypatch):                   # noqa: F811
    """…over what the old defaults say."""
    from ui.tabs.tab_chart import TabChart
    presets = PresetStore()
    for mode in ("clip", "noclip"):
        presets.set(default_recipe("p3", "A3", mode=mode))
    monkeypatch.setattr(TabChart, "_layout_store", lambda self: presets)
    store.set("use_chromiq_layout_engine", True)
    store.set("chart_mode", "manual")
    store.set("chart_instrument", "p3")
    store.set("chart_paper", "A3")
    t = session()
    _rows_say(t, "p3")
    t._init_manual_layout_panel()
    r = t._manual_layout_panel.get_recipe()
    assert (r.instrument, r.paper, r.auto_strip_mm) == ("p3", "A3", 475.0)


def test_the_rows_of_another_instrument_say_nothing_about_this_one():
    """A target with nothing but its parameter rows: of the i1Pro 3 Plus an
    old one, of another instrument the i1Pro 3 Plus picked in it is new."""
    from ui.tabs.tab_chart import TabChart
    says = TabChart._strip_of_target
    assert says({}, {"printtarg-i": {"value": "p3"}}) == 0.0
    assert says({}, {"printtarg-i": {"value": "i1"}}) is None
    assert says({}, {}) is None


@pytest.mark.parametrize("inst", BOTH)
def test_a_typed_top_margin_stands_and_one_nobody_typed_does_not(inst):
    for mode in MODES:
        r = _new(inst, "A3", mode, use_instrument_margins=False,
                 margin_top_typed=True)
        assert "letters_clear_patches" not in r.build_kwargs()
        assert LayoutRecipe.from_dict(r.to_dict()) == r
    free = _new(inst, "A3", "area_first", use_instrument_margins=False)
    assert "margin_top_typed" not in free.to_dict()
    ticked = _new(inst, "A3", "area_first", margin_top_typed=True)
    for x in (free, ticked):
        _n, _s, top, letters = _laid(x.build_kwargs())
        assert top >= letters + WHITE[inst]
    old = replace(ticked, letters_clear_patches=False)
    assert "margin_top_typed" not in old.to_dict()


@pytest.mark.parametrize("inst", BOTH)
def test_the_panel_knows_who_wrote_the_top_margin(qapp, store,
                                                  session, inst):  # noqa: F811
    """Typed counts, also beside a layout mode somebody picked and after Save
    and load; the app's own number, or typing that very number, does not."""
    store.set("use_chromiq_layout_engine", True)
    store.set("chart_mode", "manual")
    t = session()
    panel = t._manual_layout_panel
    _pick(panel.instr, inst)
    _pick(panel.paper, "A3")
    says = lambda: "letters_clear_patches" in panel.get_recipe().build_kwargs()
    assert says()
    panel.use_instr_margins.setChecked(False)
    own = panel._as_box_shows("t", panel.instrument_row_now()["t"])
    panel.margins["t"].setValue(own)
    panel.margins["l"].setValue(12.0)
    assert says()                                     # only "Left" was typed
    panel.margins["t"].setValue(own + 1.0)
    assert not says()
    _pick(panel.layout_mode, "patch_first")
    _pick(panel.layout_mode, "area_first")
    saved = panel.get_recipe()
    assert saved.margin_top_typed and saved.letters_clear_patches
    panel.set_recipe(default_recipe("CM", "A4"))
    assert not panel._top_margin_typed
    panel.set_recipe(LayoutRecipe.from_dict(saved.to_dict()))
    assert not says()
    panel.use_instr_margins.setChecked(True)          # the tick: not typed
    assert says()


def test_a_layout_of_another_instrument_with_typed_margins(qapp, store,
                                                           session):  # noqa: F811
    """Turned into an i1Pro 3 Plus's: its typed margins stand, untouched 6 mm do
    not."""
    store.set("use_chromiq_layout_engine", True)
    store.set("chart_mode", "manual")
    t = session()
    panel = t._manual_layout_panel
    for typed in (True, False):
        cm = replace(default_recipe("CM", "A3"), use_instrument_margins=False,
                     margins_explicit=typed)
        panel.set_recipe(cm)
        _pick(panel.instr, "p3")
        assert panel.margins["t"].value() == 6.0
        kw = panel.get_recipe().build_kwargs()
        assert ("letters_clear_patches" in kw) is not typed
        t._target_auto_strip_mm = None
        kw = t._retargeted(cm, "p3", "A3").build_kwargs()
        assert ("letters_clear_patches" in kw) is not typed


# --- no fewer patches -------------------------------------------------------
def test_no_i1pro3plus_chart_holds_fewer_patches_than_before():
    """The strip rule alone, every paper, both directions, both modes: never
    fewer than 4.3.130, and where it is not longer the very same sheet."""
    for paper in PAPER_SIZES:
        guided = [engine_build_kwargs(ChartParams(
            instrument="p3", paper=paper, disable_left_border=lb,
            auto_strip_mm=475.0)) for lb in (False, True)]
        manual = [{k: v for k, v in _new(
            "p3", paper, mode, clip_border=clip).build_kwargs().items()
            if k != "letters_clear_patches"}
            for mode in MODES for clip in (True, False)]
        for kw in guided + manual:
            now, was = _laid(kw), _laid(_before(kw))
            assert now[0] >= was[0], paper
            if now[1] == was[1]:        # (but for the "Q" both reckon with)
                assert now[:3] == was[:3], paper


#: what the white below the letters costs: (4.3.130, now) per sheet, every
#: paper that loses patches (the smallest papers are not offered in Create
#: Chart). White comes before the patch count.
_COST = {
    ("p3", "patch_first"): {
        "127x178": (35, 30), "4x6": (24, 20), "10x15cm": (24, 16),
        "postcard": (24, 16)},
    ("p3", "area_first"): {
        "A2": (744, 720), "594x420": (714, 680), "329x483": (450, 414),
        "483x329": (476, 420), "A3": (336, 320), "11x17": (330, 315),
        "Legal": (198, 176), "203x254": (120, 110), "127x178": (35, 30),
        "4x6": (28, 20), "10x15cm": (28, 20), "postcard": (28, 20)},
}


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("inst", BOTH)
def test_what_the_room_for_the_letters_costs(inst, mode):
    lost = {}
    for paper in PAPER_SIZES:
        kw = _new(inst, paper, mode).build_kwargs()
        now, was = _laid(kw)[0], _laid(_before(kw))[0]
        if now < was:
            lost[paper] = (was, now)
    assert lost == _COST[inst, mode]


@pytest.mark.parametrize("inst", BOTH)
def test_a4_letter_and_every_guided_sheet_lose_no_patch(inst):
    for paper in ("A4", "A4R", "Letter", "LetterR"):
        for mode in MODES:
            kw = _new(inst, paper, mode).build_kwargs()
            assert _laid(kw)[0] >= _laid(_before(kw))[0], (paper, mode)
    for paper in PAPER_SIZES:
        for lb in (False, True):
            kw = engine_build_kwargs(ChartParams(
                instrument=inst, paper=paper, disable_left_border=lb,
                auto_strip_mm=475.0))
            assert _laid(kw)[0] >= _laid(_before(kw))[0], paper


def test_no_offered_i1pro3plus_sheet_has_fewer_patches_by_patch_size(
        qapp, store, session):                                # noqa: F811
    """Both rules together, every paper Create Chart offers it in Manual."""
    store.set("use_chromiq_layout_engine", True)
    store.set("chart_mode", "manual")
    t = session()
    panel = t._manual_layout_panel
    _pick(panel.instr, "p3")
    offered = [panel.paper.itemData(i) for i in range(panel.paper.count())]
    offered = [p for p in offered if p in PAPER_SIZES]
    assert len(offered) >= 12
    for paper in offered:
        kw = _new("p3", paper, "patch_first").build_kwargs()
        assert _laid(kw)[0] >= _laid(_before(kw))[0], paper


@pytest.mark.parametrize("paper,per_sheet", [("A4R", 112), ("LetterR", 105)])
def test_a4_and_letter_landscape_are_the_sheets_of_before(paper, per_sheet):
    kw = _new("p3", paper, "patch_first").build_kwargs()
    assert _laid(kw)[0] == per_sheet
    assert _laid(kw)[:3] == _laid(_before(kw))[:3]


def test_the_estimate_and_the_built_chart_agree(tmp_path):
    """One full page as it was counted is one page as it is built, its first
    patch where the geometry (and so "Measured from Preview") has it."""
    from tests._strip_letter_overlap import write_black_ti1
    from workflow.layout_engine import chart
    for inst in BOTH:
        for mode in MODES:
            for pages in (1, 2):
                kw = dict(_new(inst, "A3", mode).build_kwargs(), dpi=100)
                n, steps, top, _e = _laid(kw)
                d = tmp_path / f"{inst}{mode}{pages}"
                d.mkdir()
                chart.build_chart(write_black_ti1(d / "c.ti1", n * pages),
                                  d / "c", **kw)
                assert len(list(d.glob("c*.tif"))) == pages, (inst, mode)
                strips = json.loads((d / "c.strips.json").read_text())
                first = min(p["y"] for p in strips["patches"]) * 25.4 / 100
                lead = instruments.geom_from_build_kwargs(kw).pspa
                assert first == pytest.approx(top + lead, abs=0.3)
                assert f'STEPS_IN_PASS "{steps}"' in (
                    d / "c.ti2").read_text(encoding="utf-8")


# --- the mark ---------------------------------------------------------------
def test_who_carries_the_mark():
    for inst in ("i1", "p3", "CM", "SS", "CR30"):
        kw = default_recipe(inst, "A4").build_kwargs()
        assert (kw.get("letters_clear_patches") is True) == (inst == "p3")
        d = replace(default_recipe(inst, "A4"),
                    letters_clear_patches=True).to_dict()
        assert ("letters_clear_patches" in d) == (inst in ("p3", "SS", "CR30"))


@pytest.mark.parametrize("inst", BOTH)
def test_the_mark_survives_every_round_trip_and_its_absence_too(inst):
    new = default_recipe(inst, "A3")
    assert LayoutRecipe.from_dict(new.to_dict()).letters_clear_patches is True
    assert LayoutRecipe.from_build_kwargs(
        new.build_kwargs()).letters_clear_patches is True
    presets = PresetStore()
    presets.set(new)
    back = PresetStore.from_named_dict(presets.as_named_dict())
    assert back.get(inst, "A3", new.mode()).letters_clear_patches is True
    for junk in (None, 1, "yes", [], False):
        d = dict(new.to_dict(), letters_clear_patches=junk)
        old = LayoutRecipe.from_dict(d)
        assert old.letters_clear_patches is False
        assert "letters_clear_patches" not in old.to_dict()
        assert "letters_clear_patches" not in old.build_kwargs()


def test_the_patch_set_editor_never_begins_a_chart_with_it(
        qapp, store):                                         # noqa: F811
    """Its panel, whichever instrument is picked in it; a chart of Create
    Chart opened in the editor keeps what it has."""
    from ui.dialogs.ti2_relayout_dialog import Ti2RelayoutDialog
    import inspect
    from ui.dialogs import ti2_relayout_dialog as E
    store.set("use_chromiq_layout_engine", True)
    from core.argyll_runner import ArgyllRunner
    dlg = Ti2RelayoutDialog(ArgyllRunner(store), store)
    try:
        panel = dlg._engine_panel
        panel.set_recipe(default_recipe("CM", "A4"))
        for inst in BOTH:
            _pick(panel.instr, inst)
            r = panel.get_recipe()
            assert (r.instrument, r.letters_clear_patches) == (inst, False)
        for new in (True, False):
            panel.set_recipe(LayoutRecipe.from_dict(_recipe("p3", new)))
            assert panel.get_recipe().letters_clear_patches is new
    finally:
        dlg.deleteLater()
    # every chart the window begins from the defaults says so
    src = inspect.getsource(E)
    assert src.count("rec = default_recipe(") == \
        src.count("rec.letters_clear_patches = False") == 4


def test_the_built_in_presets_and_an_old_guided_chart_never_ask_for_it():
    """Guided asks for it on a new i1Pro 3 Plus chart only."""
    import ui.tabs.tab_chart as T
    for inst, mm in (("i1", 475.0), ("i1", 0.0), ("p3", 0.0), ("p3", 475.0)):
        assert ("letters_clear_patches" in engine_build_kwargs(ChartParams(
            instrument=inst, paper="A3", auto_strip_mm=mm))) == (
                inst == "p3" and mm > 0)
    seen = 0
    for val in vars(T).values():
        for p in (val.values() if isinstance(val, dict) else
                  val if isinstance(val, (list, tuple)) else ()):
            r = getattr(p, "layout_recipe", None)
            if isinstance(r, dict) and r.get("instrument") in ("i1", "p3"):
                seen += 1
                assert "letters_clear_patches" not in \
                    LayoutRecipe.from_dict(r).build_kwargs()
            if type(p).__name__ == "_Ti1Preset":
                assert "letters_clear_patches" not in \
                    T.fls_engine_recipe(p).build_kwargs()
    assert seen


# --- the app: an old target keeps its sheet, a new one is clear ---------------
def _recipe(inst, new):
    r = _new(inst, "A3", "area_first").to_dict()
    if not new:
        r.pop("letters_clear_patches", None)
        r.pop("auto_strip_mm", None)
    return r


def _p3_ui(new):
    return dict(mode="manual", engine_on=True, guided=_guided_row("p3", "A3"),
                engine_recipe=_recipe("p3", new))


def _begin(store):                                             # noqa: F811
    store.set("use_chromiq_layout_engine", True)
    store.set("chart_mode", "manual")


@pytest.mark.parametrize("record", ["whole", "no recipe", "rows only"])
def test_an_old_target_keeps_its_letters_where_they_were(
        qapp, store, session, record):                        # noqa: F811
    """On every way Manual takes to the instrument (the strip length has the
    same ways, tested with every kind of default in its own file)."""
    _begin(store)
    ui = {"whole": _p3_ui(False), "rows only": {},
          "no recipe": dict(mode="manual", engine_on=True,
                            guided=_guided_row("p3", "A3"))}[record]
    t = session()
    _open(t, ui, _P3_ROW)
    panel = t._manual_layout_panel

    def held(when):
        qapp.processEvents()
        r = panel.get_recipe()
        assert r.instrument != "p3" or not r.letters_clear_patches, when
    held("opened")
    t._guided_btn.click()
    t._manual_btn.click()
    held("Guided and Manual")
    t._set_engine_checked(False)
    t._set_engine_checked(True)
    held("engine off and on")
    _pick(panel.instr, "CM")
    _pick(panel.instr, "p3")
    held("another instrument and back")
    assert panel.get_recipe().instrument == "p3"


def test_an_old_target_is_opened_and_then_a_new_one_begun(
        qapp, store, session):                                # noqa: F811
    """The new target's chart has the long strips and the clear letters,
    whatever stood on screen before it."""
    _begin(store)
    t = session()
    _open(t, _p3_ui(False), _P3_ROW)
    panel = t._manual_layout_panel
    _pick(panel.paper, "A3")
    assert "letters_clear_patches" not in panel.get_recipe().build_kwargs()
    t._open_on_saved_defaults_as_a_fresh_start()
    qapp.processEvents()
    _pick(panel.instr, "p3")
    _pick(panel.paper, "A3")
    r = panel.get_recipe()
    assert r.instrument == "p3" and r.use_instrument_margins
    kw = r.build_kwargs()
    assert kw["letters_clear_patches"] is True
    _n, _s, top, letters = _laid(kw)
    assert top >= letters + 20.0
    assert r.auto_strip_mm == 475.0
    _pick(panel.layout_mode, "patch_first")
    assert _laid(panel.get_recipe().build_kwargs())[1] == 16
    # …and the old one opened again is what it was
    _open(t, _p3_ui(False), _P3_ROW)
    assert "letters_clear_patches" not in panel.get_recipe().build_kwargs()


def test_saved_defaults_and_their_target(qapp, store, session):  # noqa: F811
    """A target that has its own answer takes that, not the default's."""
    _begin(store)
    t = session()
    new, old = (LayoutRecipe.from_dict(_recipe("p3", x)) for x in (True, False))
    t._target_auto_strip_mm = None
    assert t._with_the_targets_strip(new) is new
    assert t._with_the_targets_strip(old) is old
    t._target_auto_strip_mm = 0.0
    assert t._with_the_targets_strip(new).letters_clear_patches is False
    t._target_auto_strip_mm = 475.0
    assert t._with_the_targets_strip(old).letters_clear_patches is True


def test_the_conversions_into_the_i1pro3plus(qapp, store, session):  # noqa: F811
    """…and into the i1Pro, which has no such rule."""
    _begin(store)
    t = session()
    other = default_recipe("CM", "A3")
    for own, want in ((None, True), (0.0, False), (475.0, True)):
        t._target_auto_strip_mm = own
        for inst in ("p3", "i1"):
            says = want and inst == "p3"
            t._set_engine_checked(True)
            assert t._retargeted(
                other, inst, "A3").letters_clear_patches is says
            t._set_engine_checked(False)
            _rows_say(t, inst)
            assert t._printtarg_as_engine_recipe(
                other).letters_clear_patches is says


@pytest.mark.parametrize("chosen", [False, None])
def test_a_restored_chart_whose_margins_nobody_chose(
        qapp, store, session, chosen, tmp_path):              # noqa: F811
    """A stored chart's layout counts as chosen as a whole. Its record says
    when nobody chose the margins (`margins_chosen_by_user` False, every
    Guided chart): the i1Pro 3 Plus picked then gets its white."""
    import inspect
    from ui.tabs.tab_chart import TabChart
    _begin(store)
    t = session()
    panel = t._manual_layout_panel
    r = replace(default_recipe("CM", "A3"), use_instrument_margins=False,
                layout_explicit=True)
    if chosen is False:
        assert t._apply_guided_engine_recipe(r)
    else:
        t._set_engine_recipe(r)
    _pick(panel.instr, "p3")
    _pick(panel.layout_mode, "area_first")
    kw = panel.get_recipe().build_kwargs()
    assert ("letters_clear_patches" in kw) is (chosen is False)
    # …and the way through the chart's own record asks the same
    src = inspect.getsource(TabChart)
    assert 'layout.get("margins_chosen_by_user") is False\n' \
        '                            and recipe.instrument != "p3"' in src


def test_a_redrawn_imported_page_has_neither_rule():
    """`chart_pages` draws a page again that may be printed already."""
    import inspect
    from workflow import chart_pages
    src = inspect.getsource(chart_pages._roomiest)
    assert "letters_clear_patches=False, auto_strip_mm=0.0" in src
