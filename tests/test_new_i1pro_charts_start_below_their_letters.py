"""A Manual i1Pro or i1Pro 3 Plus chart begun from 4.3.131 on keeps bare paper
between its strip letters and its strips, to put the instrument down on
(decided on 2026-12-26), and no other chart moves.

With "Use instrument margins" the letters hang 4 mm from the paper's edge and
the strip starts at the top margin. Where the instrument's row says 9 or 6 mm
(A3, A2 and the small papers) the letters were printed on the first spacer, on
an i1Pro 3 Plus on the first patch too. The white is the clear length
ArgyllCMS keeps there (printtarg.c, `lcar`): 10 mm, i1Pro 3 Plus 20 mm. `letters_clear_patches` in the build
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

BOTH = ("i1", "p3")
MODES = ("area_first", "patch_first")
#: printtarg.c, "Leading clear area before first patch"
WHITE = {"i1": 10.0, "p3": 20.0}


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
            auto_strip_mm=475.0 if inst == "p3" else 0.0))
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
    for inst, spacer, on_patch in (("i1", 1.0, False), ("p3", 2.0, True)):
        kw = _before(_new(inst, "A3", "area_first").build_kwargs())
        got = measure(dict(kw, dpi=150), _laid(kw)[0], tmp_path / inst)
        assert got.clear_mm < spacer, inst
        assert bool(got.touches) == on_patch or inst == "i1", inst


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


@pytest.mark.parametrize("typed", [
    {"text_edge_top_mm": 6.0},
    {"indicator_size_mm": 5.0}, {"strip_label_offset_mm": 1.0},
    {"strip_label_offset_mm": -1.0}, {"strip_indicator_gap_mm": 1.0}])
@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("inst", BOTH)
def test_what_somebody_typed_is_not_overruled(inst, mode, typed):
    for paper in ("A3", "A2", "4x6"):
        kw = _new(inst, paper, mode, **typed).build_kwargs()
        assert kw["letters_clear_patches"] is True
        without = {k: v for k, v in kw.items() if k != "letters_clear_patches"}
        assert instruments.geom_from_build_kwargs(kw) == \
            instruments.geom_from_build_kwargs(without), (paper, typed)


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
    """Turned into an i1Pro's: its typed margins stand, untouched 6 mm do
    not."""
    store.set("use_chromiq_layout_engine", True)
    store.set("chart_mode", "manual")
    t = session()
    panel = t._manual_layout_panel
    for typed in (True, False):
        cm = replace(default_recipe("CM", "A3"), use_instrument_margins=False,
                     margins_explicit=typed)
        panel.set_recipe(cm)
        _pick(panel.instr, "i1")
        assert panel.margins["t"].value() == 6.0
        kw = panel.get_recipe().build_kwargs()
        assert ("letters_clear_patches" in kw) is not typed
        t._target_i1_letters = None
        kw = t._retargeted(cm, "i1", "A3").build_kwargs()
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
#: paper that loses patches (the i1Pro 3 Plus's smallest papers are not offered
#: in Create Chart). White comes before the patch count.
_COST = {
    ("p3", "patch_first"): {
        "127x178": (35, 30), "4x6": (24, 20), "10x15cm": (24, 16),
        "postcard": (24, 16)},
    ("p3", "area_first"): {
        "A2": (744, 720), "594x420": (714, 680), "329x483": (450, 414),
        "483x329": (476, 420), "A3": (336, 320), "11x17": (330, 315),
        "Legal": (198, 176), "203x254": (120, 110), "127x178": (35, 30),
        "4x6": (28, 20), "10x15cm": (28, 20), "postcard": (28, 20)},
    ("i1", "patch_first"): {
        "203x254": (441, 420), "127x178": (165, 143), "4x6": (96, 88),
        "10x15cm": (96, 88), "postcard": (96, 80)},
    ("i1", "area_first"): {
        "A2": (3024, 2976), "594x420": (3036, 2898), "329x483": (1800, 1764),
        "483x329": (1904, 1848), "A3": (1376, 1344), "11x17": (1350, 1290),
        "Legal": (792, 770), "203x254": (546, 504), "127x178": (187, 165),
        "4x6": (112, 96), "10x15cm": (112, 96), "postcard": (112, 96)},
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
                auto_strip_mm=475.0 if inst == "p3" else 0.0))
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
        assert (kw.get("letters_clear_patches") is True) == (inst in BOTH)
        d = replace(default_recipe(inst, "A4"),
                    letters_clear_patches=True).to_dict()
        assert ("letters_clear_patches" in d) == (inst != "CM")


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
            panel.set_recipe(LayoutRecipe.from_dict(_recipe("i1", new)))
            assert panel.get_recipe().letters_clear_patches is new
    finally:
        dlg.deleteLater()
    # every chart the window begins from the defaults says so
    src = inspect.getsource(E)
    assert src.count("rec = default_recipe(") == \
        src.count("rec.letters_clear_patches = False") == 4


def test_the_built_in_presets_and_an_old_guided_chart_never_ask_for_it():
    """Guided asks for it on a new i1Pro 3 Plus chart only: the i1Pro's has
    the white anyway."""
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
            if isinstance(r, dict) and r.get("instrument") in BOTH:
                seen += 1
                assert "letters_clear_patches" not in \
                    LayoutRecipe.from_dict(r).build_kwargs()
            if type(p).__name__ == "_Ti1Preset":
                assert "letters_clear_patches" not in \
                    T.fls_engine_recipe(p).build_kwargs()
    assert seen


# --- the app: an old target keeps its sheet, a new one is clear ---------------
_I1_ROW = {"printtarg-i": {"enabled": True, "value": "i1"}}


def _recipe(inst, new):
    r = _new(inst, "A3", "area_first").to_dict()
    if not new:
        r.pop("letters_clear_patches", None)
        r.pop("auto_strip_mm", None)
    return r


_OLD_I1 = {
    "whole": lambda: (dict(
        mode="manual", engine_on=True, guided=_guided_row("i1", "A3"),
        engine_recipe=_recipe("i1", False)), _I1_ROW),
    "no recipe": lambda: (dict(
        mode="manual", engine_on=True, guided=_guided_row("i1", "A3")),
        _I1_ROW),
    "no Guided row": lambda: (dict(
        mode="manual", engine_on=True,
        engine_recipe=_recipe("i1", False)), _I1_ROW),
    "rows only": lambda: ({}, _I1_ROW),
    "mode only": lambda: (dict(mode="manual", engine_on=True), _I1_ROW),
    "engine off, Manual on another": lambda: (dict(
        mode="manual", engine_on=False, guided=_guided_row("i1", "A3"),
        engine_recipe=default_recipe("CM", "A3").to_dict()), _I1_ROW),
}


def _defaults(store, kind):
    store.set("use_chromiq_layout_engine", True)
    store.set("chart_mode", "manual")
    if kind == "factory":
        return
    inst = "CM" if kind == "CM" else "i1"
    store.set("chart_instrument", inst)
    store.set("chart_paper", "A3")
    store.set("manual_printtarg_-i_l", inst)
    store.set("manual_printtarg_-p_l", "A3")
    store.set("manual_engine_recipe",
              default_recipe("CM", "A3").to_dict() if inst == "CM"
              else _recipe("i1", kind == "i1 now"))


@pytest.mark.parametrize("defaults", ["factory", "CM", "i1 before", "i1 now"])
@pytest.mark.parametrize("record", list(_OLD_I1))
def test_an_old_i1pro_target_keeps_its_sheet_on_every_way(
        qapp, store, session, defaults, record):              # noqa: F811
    _defaults(store, defaults)
    t = session()
    _open(t, *_OLD_I1[record]())
    panel = t._manual_layout_panel

    def held(when):
        qapp.processEvents()
        r = panel.get_recipe()
        assert r.instrument != "i1" or not r.letters_clear_patches, when
        row = t._shared_get("guided")
        assert "letters_clear_patches" not in row, when
    held("opened")
    t._guided_btn.click()
    held("Guided")
    t._manual_btn.click()
    held("Manual")
    t._set_engine_checked(False)
    held("engine off")
    t._set_engine_checked(True)
    held("engine on")
    _pick(panel.instr, "CM")
    _pick(panel.instr, "i1")
    held("another instrument and back")
    assert panel.get_recipe().instrument == "i1"


def test_what_a_record_says_about_the_letters():
    from ui.tabs.tab_chart import TabChart
    says = TabChart._i1_letters_of_target
    assert says({}, {}) is None                       # begins now
    assert says({"guided": _guided_row("CM", "A4")},
                {"printtarg-i": {"value": "CM"}}) is None
    assert says({}, _I1_ROW) is False
    assert says({"mode": "manual"}, {}) is False      # an old record, silent
    assert says({"guided": _guided_row(
        "i1", "A4", letters_clear_patches=True)}, _I1_ROW) is True
    assert says({"engine_recipe": _recipe("i1", True)}, _I1_ROW) is True


@pytest.mark.parametrize("inst,old_ui,row", [
    ("i1", lambda: _OLD_I1["whole"]()[0], _I1_ROW),
    ("p3", lambda: dict(mode="manual", engine_on=True,
                        guided=_guided_row("p3", "A3"),
                        engine_recipe=_recipe("p3", False)), _P3_ROW)])
def test_an_old_target_is_opened_and_then_a_new_one_begun(
        qapp, store, session, inst, old_ui, row):             # noqa: F811
    """The new target's chart has the long strips and the clear letters,
    whatever stood on screen before it."""
    store.set("use_chromiq_layout_engine", True)
    store.set("chart_mode", "manual")
    t = session()
    _open(t, old_ui(), row)
    panel = t._manual_layout_panel
    _pick(panel.paper, "A3")
    assert "letters_clear_patches" not in panel.get_recipe().build_kwargs()
    t._open_on_saved_defaults_as_a_fresh_start()
    qapp.processEvents()
    _pick(panel.instr, inst)
    _pick(panel.paper, "A3")
    r = panel.get_recipe()
    assert r.instrument == inst and r.use_instrument_margins
    kw = r.build_kwargs()
    assert kw["letters_clear_patches"] is True
    _n, _s, top, letters = _laid(kw)
    assert top > letters
    if inst == "p3":
        assert r.auto_strip_mm == 475.0
        _pick(panel.layout_mode, "patch_first")
        assert _laid(panel.get_recipe().build_kwargs())[1] == 16
    # …and the old one opened again is what it was
    _open(t, old_ui(), row)
    assert "letters_clear_patches" not in panel.get_recipe().build_kwargs()


def test_a_guided_i1pro_target_begun_now_is_clear_when_manual_takes_it(
        qapp, store, session):                                # noqa: F811
    _defaults(store, "CM")
    t = session()
    _pick(t._instr_combo, "i1")
    row = t._shared_get("guided")
    assert row["letters_clear_patches"] is True
    _open(t, dict(mode="guided", engine_on=True, guided=row,
                  engine_recipe=default_recipe("CM", "A3").to_dict()), _I1_ROW)
    assert t._shared_get("guided")["letters_clear_patches"] is True
    t._manual_btn.click()
    r = t._manual_layout_panel.get_recipe()
    assert (r.instrument, r.letters_clear_patches) == ("i1", True)


def test_saved_defaults_and_their_target(qapp, store, session):  # noqa: F811
    """A default saved before is a chart saved before; a target that has its
    own answer takes that, not the default's."""
    _defaults(store, "i1 before")
    t = session()
    assert t._manual_layout_panel.get_recipe().letters_clear_patches is False
    new, old = (LayoutRecipe.from_dict(_recipe("i1", x)) for x in (True, False))
    t._target_i1_letters = None
    assert t._with_the_targets_strip(new) is new
    assert t._with_the_targets_strip(old) is old
    t._target_i1_letters = False
    assert t._with_the_targets_strip(new).letters_clear_patches is False
    t._target_i1_letters = True
    assert t._with_the_targets_strip(old).letters_clear_patches is True


def test_the_two_conversions_into_an_i1pro_layout(qapp, store,
                                                  session):   # noqa: F811
    _defaults(store, "CM")
    t = session()
    other = default_recipe("CM", "A3")
    for own, want in ((None, True), (False, False), (True, True)):
        t._target_i1_letters = own
        assert t._retargeted(
            other, "i1", "A3").letters_clear_patches is want
        t._set_engine_checked(False)
        _rows_say(t, "i1")
        assert t._printtarg_as_engine_recipe(
            other).letters_clear_patches is want


def test_a_printtarg_i1pro_chart_of_a_target_with_nothing_stored(
        qapp, store, session):                                # noqa: F811
    class Store:
        def load_meta(self):
            return self
    _defaults(store, "i1 now")
    t = session()
    t._apply_ui_state({})
    t._settings_store = Store()
    t._set_engine_checked(False)
    _rows_say(t, "i1")
    t._take_the_strip_of_a_printtarg_chart()
    assert t._strip_letters_here("i1") is False
    assert t._manual_layout_panel._strip_letters_clear is None


def test_a_redrawn_imported_page_has_neither_rule():
    """`chart_pages` draws a page again that may be printed already."""
    import inspect
    from workflow import chart_pages
    src = inspect.getsource(chart_pages._roomiest)
    assert "letters_clear_patches=False, auto_strip_mm=0.0" in src
