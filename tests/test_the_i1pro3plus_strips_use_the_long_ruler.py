"""An i1Pro 3 Plus chart begun from 4.3.131 on uses its long ruler, and a chart
saved before keeps the 220 mm strips it was laid out with.

The ruler takes a scan of 515 mm; the instrument needs 20 mm of clear paper
before the first and after the last patch (printtarg.c), so patches and spacers
may take 475 mm. Until 4.3.131 "auto" stopped at 220 mm, the standard ruler's
number, with "Prioritise patch size" and in Guided. `LayoutRecipe.auto_strip_mm`
says which rule a chart has: absent = saved before = 220 mm.
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QSettings                              # noqa: E402
from PyQt6.QtWidgets import QApplication                        # noqa: E402

from workflow.chart_creator import (                            # noqa: E402
    ChartParams, engine_build_kwargs)
from workflow.layout_engine import geometry, instruments, papers  # noqa: E402
from workflow.layout_engine.presets import (                    # noqa: E402
    LayoutRecipe, PresetStore, default_recipe)

ALL = ("i1", "p3", "CM", "41", "51", "SS", "CR30")


def _laid_out(kw):
    """(patches per sheet, patches per strip, strip length in mm)"""
    g = instruments.geom_from_build_kwargs(kw)
    w, h = papers.piece_mm_of(kw)
    n = geometry.patches_per_sheet(g, w, h)
    s = geometry.compute(g, w, h, n).steps_in_pass
    return n, s, s * (g.plen + g.pspa) + g.pspa


def _patch_first(paper, **kw):
    r = default_recipe("p3", paper, mode="noclip")
    r.layout_mode = "patch_first"
    for k, v in kw.items():
        setattr(r, k, v)
    return r


def _old(recipe):
    d = recipe.to_dict()
    d.pop("auto_strip_mm", None)
    return LayoutRecipe.from_dict(d)


# --- the number -------------------------------------------------------------
def test_the_number_is_the_ruler_less_the_run_up():
    g = instruments.build("p3")
    assert instruments.P3_XL_RULER_MM == 515.0
    assert instruments.P3_STRIP_MAX_MM == 475.0
    assert g.ruler_mm == instruments.P3_XL_RULER_MM - g.lcar - g.tspa
    # the same reckoning gives the i1Pro its 240
    i1 = instruments.build("i1")
    assert i1.ruler_mm == 260.0 - i1.lcar - i1.tspa == 240.0


# --- the layout -------------------------------------------------------------
@pytest.mark.parametrize("paper", ["A3", "A2", "11x17", "329x483"])
def test_a_new_chart_uses_the_ruler_and_an_old_one_does_not(paper):
    new, old = _patch_first(paper), _old(_patch_first(paper))
    n, _s, length = _laid_out(new.build_kwargs())
    n0, _s0, length0 = _laid_out(old.build_kwargs())
    assert 220.0 < length <= 475.0
    assert length0 <= 220.0
    assert n > n0


def test_no_paper_gives_a_strip_beyond_the_ruler_on_auto():
    for paper in ("A4", "A3", "A2", "250x900", "610x914"):
        for spacer in ("colored", "none"):
            _n, _s, length = _laid_out(
                _patch_first(paper, spacer_mode=spacer).build_kwargs())
            assert length <= 475.0 + 1e-6, (paper, spacer, length)


def test_a_typed_length_and_dont_cap_stand():
    for kw in ({"max_strip_mm": 150.0}, {"max_strip_mm": 500.0},
               {"nolimit": True}):
        new = _patch_first("A2", **kw)
        assert _laid_out(new.build_kwargs()) == \
            _laid_out(_old(new).build_kwargs()), kw


def test_area_first_is_the_same_with_and_without_the_mark():
    for paper in ("A4", "A3", "A2"):
        r = default_recipe("p3", paper)
        r.layout_mode = "area_first"
        assert _laid_out(r.build_kwargs()) == \
            _laid_out(_old(r).build_kwargs()), paper


# --- the mark ---------------------------------------------------------------
def test_only_the_i1pro3plus_ever_carries_the_mark():
    for inst in ALL:
        r = default_recipe(inst, "A4")
        r.auto_strip_mm = 475.0
        assert ("auto_strip_mm" in r.to_dict()) == (inst == "p3"), inst
        assert ("auto_strip" in r.build_kwargs()) == (inst == "p3"), inst
        if inst != "p3":
            # …and no layout listens to it
            assert instruments.build(inst, auto_strip=475.0) == \
                instruments.build(inst), inst


def test_the_mark_survives_every_round_trip_and_its_absence_too():
    new = _patch_first("A3")
    assert LayoutRecipe.from_dict(new.to_dict()).auto_strip_mm == 475.0
    assert LayoutRecipe.from_build_kwargs(
        new.build_kwargs()).auto_strip_mm == 475.0
    store = PresetStore()
    store.set(new)
    back = PresetStore.from_named_dict(store.as_named_dict())
    assert back.get("p3", "A3", new.mode()).auto_strip_mm == 475.0

    old = _old(new)
    assert old.auto_strip_mm == 0.0
    assert "auto_strip_mm" not in old.to_dict()
    assert "auto_strip" not in old.build_kwargs()
    assert LayoutRecipe.from_build_kwargs(
        old.build_kwargs()).auto_strip_mm == 0.0


@pytest.mark.parametrize("junk", [
    None, "", "abc", True, -5, float("nan"), float("inf"), [], {}, 1e9])
def test_a_damaged_mark_reads_as_the_old_rule(junk):
    d = dict(_patch_first("A3").to_dict(), auto_strip_mm=junk)
    assert LayoutRecipe.from_dict(d).auto_strip_mm == 0.0
    assert instruments.build("p3", auto_strip=junk).mxrowl == \
        pytest.approx(220.0)


def test_params_that_say_nothing_build_the_old_chart():
    """A built-in preset without a recipe, and every caller of before."""
    p = ChartParams(instrument="p3", paper="A3")
    assert "auto_strip" not in engine_build_kwargs(p)
    p.auto_strip_mm = 475.0
    assert engine_build_kwargs(p)["auto_strip"] == 475.0
    q = ChartParams(instrument="i1", paper="A3", auto_strip_mm=475.0)
    assert "auto_strip" not in engine_build_kwargs(q)


def _ti1(path, n):
    rows = "\n".join(f"{i + 1} {i % 101} {(i * 7) % 101} {(i * 13) % 101} "
                     f"{20 + i % 60} {21 + i % 59} {15 + i % 53}"
                     for i in range(n))
    path.write_text(
        'CTI1\n\nDESCRIPTOR "x"\nORIGINATOR "x"\nCOLOR_REP "iRGB"\n'
        "NUMBER_OF_FIELDS 7\nBEGIN_DATA_FORMAT\n"
        "SAMPLE_ID RGB_R RGB_G RGB_B XYZ_X XYZ_Y XYZ_Z\nEND_DATA_FORMAT\n"
        f"NUMBER_OF_SETS {n}\nBEGIN_DATA\n{rows}\nEND_DATA\n",
        encoding="utf-8")
    return path


def test_the_built_chart_is_the_one_that_was_counted(tmp_path):
    """The build takes the mark by name; a page more or less would show it."""
    from workflow.layout_engine import chart
    kw = _patch_first("A3").build_kwargs()
    n, steps, _length = _laid_out(kw)
    kw["dpi"] = 72
    chart.build_chart(_ti1(tmp_path / "c.ti1", n + 5), tmp_path / "c", **kw)
    text = (tmp_path / "c.ti2").read_text(encoding="utf-8")
    assert f'STEPS_IN_PASS "{steps}"' in text
    assert len(list(tmp_path.glob("c*.tif"))) == 2


@pytest.mark.parametrize("paper,patch_h,steps", [("A2", 0.0, 21),
                                                 ("A2", 16.0, 26)])
def test_the_longest_strips_are_read_to_the_end(tmp_path, paper, patch_h,
                                                steps):
    """Every strip of a two-page chart through ChromIQ's own reader, whose
    instrument is a replay: the strip's length in patches is no obstacle.
    (That an i1Pro 3 Plus reads 475 mm in one movement is not proved here.)"""
    from tests.helpers.replay_tools import (HELPER, ReplaySession,
                                            parse_ti2_rows,
                                            write_replay_script)
    from workflow.layout_engine import chart
    if not HELPER.exists():
        pytest.skip("the chart-reading helper is not built")
    kw = _patch_first(paper, patch_h_mm=patch_h).build_kwargs()
    n, s, length = _laid_out(kw)
    assert s == steps and length <= 475.0
    total = n + 2 * s                               # two strips on page 2
    kw.update(dpi=72, seed=3)
    chart.build_chart(_ti1(tmp_path / "c.ti1", total), tmp_path / "c", **kw)
    per, rows = parse_ti2_rows(tmp_path / "c.ti2")
    assert per == steps and len(rows) == total // s
    replay = tmp_path / "replay.txt"
    write_replay_script(tmp_path / "c.ti2", replay)
    with ReplaySession(tmp_path / "c", replay) as sess:
        sess.wait_event("strip_ready")
        for _ in rows:
            at = sess.event_index()
            sess.send(cmd="swipe")
            ev = sess.wait_event("strip_read", after=at, timeout=30)
            assert len(ev["patches"]) == steps
            assert max(p["de"] for p in ev["patches"]) < 5.0
            sess.wait_event("saved", after=at, timeout=30)
        sess.send(cmd="done")
        sess.wait_event("done", timeout=30)
    assert f"NUMBER_OF_SETS {total}" in (
        tmp_path / "c.ti3").read_text(encoding="utf-8")


# --- the app's state --------------------------------------------------------
@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture()
def store(tmp_path):
    from core.settings import AppSettings
    s = AppSettings()
    s._qs = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    s.set("custom_output_path", str(tmp_path / "out"))
    return s


@pytest.fixture()
def session(qapp, store):
    from core.argyll_runner import ArgyllRunner
    from core.file_manager import FileManager
    from ui.tabs import tab_chart as TC
    made = []

    def start():
        t = TC.TabChart(ArgyllRunner(store), FileManager(store), store)
        qapp.processEvents()
        made.append(t)
        return t
    yield start
    for t in made:
        t.hide()
        t.deleteLater()
    qapp.processEvents()


def _pick(combo, data):
    combo.setCurrentIndex(combo.findData(data))


def _guided_row(instr, paper, **more):
    return {"instrument": instr, "paper": paper, "pages": 1,
            "double_density": False, "triple_density": False,
            "left_border": False, "no_strip_limit": False, "precond": "",
            **more}


def test_guided_new_chart_then_an_old_target_then_new_again(
        qapp, store, session):
    store.set("chart_mode", "guided")
    t = session()
    _pick(t._instr_combo, "p3")
    _pick(t._paper_combo, "420x297")
    assert t._collect_guided().auto_strip_mm == 475.0
    new_row = t._shared_get("guided")
    assert new_row["auto_strip_mm"] == 475.0

    # an old target: its row says nothing, and saying nothing it is written back
    t._apply_ui_state({"mode": "guided",
                       "guided": _guided_row("p3", "420x297")})
    assert t._collect_guided().auto_strip_mm == 0.0
    assert "auto_strip_mm" not in t._shared_get("guided")
    before = t._predicted_patch_count

    # the new one again, by its own row
    t._apply_ui_state({"mode": "guided", "guided": new_row})
    assert t._collect_guided().auto_strip_mm == 475.0
    assert t._predicted_patch_count > before

    # from an old target over another instrument: the p3 picked then is new
    t._apply_ui_state({"mode": "guided",
                       "guided": _guided_row("p3", "420x297")})
    t._apply_ui_state({"mode": "guided", "guided": _guided_row("i1", "A4")})
    assert "auto_strip_mm" not in t._shared_get("guided")
    _pick(t._instr_combo, "p3")
    assert t._collect_guided().auto_strip_mm == 475.0


def test_guided_shows_the_count_it_builds(qapp, store, session):
    store.set("chart_mode", "guided")
    t = session()
    _pick(t._instr_combo, "p3")
    for paper in ("A4", "420x297", "594x420"):
        _pick(t._paper_combo, paper)
        kw = engine_build_kwargs(t._collect_guided())
        assert t._predicted_patch_count == _laid_out(kw)[0], paper


def test_a_default_saved_on_the_p3_before_keeps_220(qapp, store, session):
    old = _old(_patch_first("A3")).to_dict()
    store.set("chart_mode", "manual")
    store.set("chart_instrument", "p3")
    store.set("use_chromiq_layout_engine", True)
    store.set("manual_printtarg_-i_l", "p3")
    store.set("manual_printtarg_-p_l", "A3")
    store.set("manual_engine_recipe", old)
    t = session()
    assert t._guided_auto_strip() == 0.0
    r = t._manual_layout_panel.get_recipe()
    assert (r.instrument, r.auto_strip_mm) == ("p3", 0.0)


def test_a_target_without_a_guided_row(qapp, store, session):
    """Nothing stored at all: the saved default's own rule. Something stored,
    but no Guided row: an old target, 220 mm whatever the default says."""
    store.set("chart_mode", "guided")
    store.set("chart_instrument", "p3")
    t = session()
    t._apply_ui_state({"mode": "guided", "guided": _guided_row(
        "p3", "A4", auto_strip_mm=475.0)})
    t._apply_ui_state({})                        # an old default: no key
    assert t._instr_combo.currentData() == "p3"
    assert t._guided_auto_strip() == 0.0
    store.set("chart_auto_strip_mm", 475.0)      # a default saved now
    t._apply_ui_state({})
    assert t._guided_auto_strip() == 475.0
    t._apply_ui_state({"mode": "guided"})
    assert t._instr_combo.currentData() == "p3"
    assert t._guided_auto_strip() == 0.0


def test_save_as_defaults_keeps_what_the_chart_has(qapp, store, session):
    store.set("chart_mode", "guided")
    t = session()
    _pick(t._instr_combo, "p3")
    t._on_save_defaults()
    assert float(store.get("chart_auto_strip_mm")) == 475.0
    again = session()
    assert again._instr_combo.currentData() == "p3"
    assert again._guided_auto_strip() == 475.0


def test_the_manual_panel_carries_the_mark_of_what_it_loaded(
        qapp, store, session):
    store.set("chart_mode", "manual")
    store.set("use_chromiq_layout_engine", True)
    panel = session()._manual_layout_panel
    panel.set_recipe(_old(_patch_first("A3")))
    panel.max_strip.setValue(100.0)              # an edit, and back
    panel.max_strip.setValue(0.0)
    assert panel.get_recipe().auto_strip_mm == 0.0
    panel.set_recipe(_patch_first("A3"))
    assert panel.get_recipe().auto_strip_mm == 475.0
    # another instrument's recipe, then the i1Pro 3 Plus picked by hand
    panel.set_recipe(default_recipe("CM", "A4"))
    assert panel.get_recipe().auto_strip_mm == 0.0
    _pick(panel.instr, "p3")
    assert panel.get_recipe().auto_strip_mm == 475.0


# --- imported pages ---------------------------------------------------------
def test_a_redrawn_imported_page_keeps_the_whole_ruler():
    """`chart_pages` caps the patch height by the 515 mm it always had: a page
    drawn again must be the page that may be printed already."""
    import inspect
    from workflow import chart_pages
    src = inspect.getsource(chart_pages._roomiest)
    assert 'P3_XL_RULER_MM if key == "p3"' in src
