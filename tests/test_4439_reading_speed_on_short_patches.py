"""Reading speed on short patches (4.3.139; docs/design/i1pro2_dual_scan.md section 33).

* the note about short patches also says when the whole opening of the instrument hardly fits on a
  patch, and which "Minimum readings per patch" a length needs;
* with the default settings no built-in chart is told anything new;
* Off, the reading speed switched off, patch by patch and charts without ChromIQ's layout record
  are never asked for a value;
* a value changed in Preferences is judged again.
The two passes of a dual scan: tests/test_dual_scan_pace.py.
"""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from core.measure_pace import (MODEL_DEFAULTS, OPENING_MM, PaceConfig, PaceTracker,
                               explanation_for)
from workflow import patch_size_check as P

DEFAULTS = {f"pace_min_samples_{k}": v[1] for k, v in MODEL_DEFAULTS.items()}


@pytest.mark.parametrize("inst,mm,value", [
    ("i1", 6.3, 14), ("i1", 7.5, 10), ("i1", 9.5, 8), ("i1", 10.0, 8), ("i1", 4.5, None),
    ("p3", 16.0, 8), ("p3", 9.8, 22), ("CM", 14.0, 8), ("CM", 8.8, 20), ("CM", 7.0, None),
    ("CR30", 5.0, None), ("SS", 7.0, None), (None, 9.0, None)])
def test_the_least_good_value(inst, mm, value):
    assert P.least_readings(inst, mm) == value


@pytest.mark.parametrize("inst,limit", [("i1", 6.3), ("p3", 9.8), ("CM", 8.8)])
def test_patches_with_less_than_1_8_mm_of_clean_space_are_too_short(inst, limit):
    assert limit == pytest.approx(OPENING_MM[inst] + P.MIN_CLEAN_SPACE_MM)
    assert not P.judge(inst, [limit]).no_room
    short = P.judge(inst, [limit - 0.1])
    assert short.no_room and not short.calm
    title, body = P.note_text(short)
    assert f"shorter than {limit} mm are too short" in body
    assert f"shorter than {limit} mm are too short" in P.panel_line(short)
    assert "clean space" not in body.lower(), "the clean space is never named"


def test_the_length_shown_and_the_limit_named_never_contradict_each_other():
    for k in range(560, 700):
        f = P.judge("i1", [k / 100])
        assert f.no_room == (f.patch_mm < 6.3), k


@pytest.mark.parametrize("model,mm", [("i1pro2", 7.5), ("i1pro3", 7.5), ("i1pro3plus", 16.0),
                                      ("colormunki", 14.0)])
def test_with_its_default_no_instrument_is_asked_for_more(model, mm):
    inst = next(i for i, rows in P.PACE_ROWS.items() if model in rows)
    f = P.judge(inst, [mm], settings=DEFAULTS)
    assert f is None or (not f.rows and not f.no_room)


def test_no_built_in_chart_is_told_anything_new():
    from core.resource_path import resource_path
    from ui.tabs import tab_chart as T
    from workflow.layout_engine import geometry, instruments, papers
    from workflow.layout_engine.presets import LayoutRecipe
    from workflow.preset_eligibility import patch_count
    judged = 0
    for p in T.KNUT_PRESETS:
        rec = p.layout_recipe if p.layout_recipe is not None else T.fls_engine_recipe(p)
        rec = rec if isinstance(rec, dict) else rec.to_dict()
        inst = rec.get("instrument")
        if inst not in OPENING_MM:
            continue
        kw = LayoutRecipe.from_dict(dict(rec)).build_kwargs()
        n = kw["area_target_count"] = patch_count(resource_path(p.ti1_asset))
        g = instruments.geom_from_build_kwargs(kw)
        w, h = papers.piece_mm_of(kw)
        dpi = int(kw.get("dpi") or 300)
        rects = geometry.patch_rects_px(g, w, h, geometry.compute(g, w, h, n), dpi,
                                        "A-Z, A-Z", "0-9,@-9,@-9;1-999")
        f = P.judge(inst, [r["h"] * 25.4 / dpi for r in rects], dpi, settings=DEFAULTS)
        assert f is None or (not f.no_room and not f.rows), p.name
        judged += 1
    assert judged >= 159


def test_a_value_that_is_too_low_is_named_with_its_row():
    low = dict(DEFAULTS, pace_min_samples_i1pro2=8)
    f = P.judge("i1", [7.5], settings=low)
    assert (f.readings, f.rows) == (10, ("i1pro2",))
    title, body = P.note_text(f)
    assert "7.5 mm long along the strip" in body and "to 10 or more" in body
    assert "in the row of the instrument you use: i1Pro 2" in body
    assert "to 10 or more" in P.panel_line(f) and "to 10 or more" in P.log_line(f)
    # long patches can need more than a very low value too
    assert P.judge("i1", [12.0], settings=low) is None
    assert P.judge("i1", [12.0], settings=dict(low, pace_min_samples_i1pro2=5)).readings == 7


def test_a_short_patch_note_carries_the_value_in_the_same_note():
    f = P.judge("i1", [6.0], settings=dict(DEFAULTS, pace_min_samples_i1pro2=10))
    title, body = P.note_text(f)
    assert title == "Patches shorter than ArgyllCMS recommends for this instrument"
    assert body.count("6 mm long") == 2 and "too short for dependable readings" in body
    assert "to 16 or more" in body


@pytest.mark.parametrize("change", [{"pace_min_samples_i1pro2": 0}, {"pace_hint_enabled": False}])
def test_off_is_never_asked_for_a_value(change):
    low = dict(DEFAULTS, pace_min_samples_i1pro2=5)
    assert P.judge("i1", [7.5], settings=low).rows
    assert not P.judge("i1", [7.5], settings=dict(low, **change)).rows


def test_patch_by_patch_has_no_clean_space():
    low = dict(DEFAULTS, pace_min_samples_i1pro2=5)
    assert P.judge("i1", [12.0], settings=low, strips=False) is None
    f = P.judge("i1", [6.0], settings=low, strips=False)
    assert f is not None and not f.no_room and not f.rows


def test_a_pixel_of_rounding_is_no_shorter_patch():
    px = 25.4 / 300
    lengths = [88 * px, 89 * px] * 20                    # laid out at 7.49 mm
    assert P._length_as_laid_out(lengths, px) == pytest.approx(88.5 * px)
    # several pages, one with a really shorter patch: that one counts
    assert P._length_as_laid_out(lengths + [80 * px], px) == pytest.approx(80 * px)


def _chart(folder, h, inst="i1", engine="chromiq"):
    (folder / "c.channels.json").write_text(json.dumps({"layout": {
        "engine": engine, "dpi": 300, "recipe": {"instrument": inst},
        "patches": [{"loc": "A1", "h": h}, {"loc": "A2", "h": h}]}}), encoding="utf-8")
    ti = folder / "c.ti2"
    ti.write_text("CTI2\n", encoding="utf-8")
    return ti


@pytest.mark.parametrize("engine", ["printtarg", ""])
def test_a_chart_without_chromiqs_record_is_not_judged(tmp_path, engine):
    _chart(tmp_path, 60, engine=engine)
    assert P.from_channels(tmp_path / "c.channels.json", {"pace_min_samples_i1pro2": 1}) is None


def test_create_chart_says_it_again_when_the_value_was_changed(tmp_path):
    """Preferences closed with another value while the chart is shown."""
    from ui.tabs.tab_chart import TabChart
    ti2 = _chart(tmp_path, 142)                          # 12.02 mm: no note of its own
    logged = []
    fake = SimpleNamespace(
        _settings=dict(DEFAULTS), _short_patch_logged=None, _margin_ti2=ti2,
        _log=SimpleNamespace(appendPlainText=logged.append,
                             ensureCursorVisible=lambda: None))
    ask = lambda: TabChart._short_patch_note(fake)       # noqa: E731
    assert ask() is None and not logged
    fake._settings["pace_min_samples_i1pro2"] = 5
    assert "to 7 or more" in ask()
    ask()
    assert len(logged) == 1 and "to 7 or more" in logged[0]
    fake._settings["pace_min_samples_i1pro2"] = 20
    assert ask() is None and len(logged) == 1


@pytest.mark.parametrize("model,patch_s", [("i1pro3", 33 / 400), ("i1pro3plus", 66 / 400)])
def test_the_limit_of_a_pass_is_each_instruments_own(model, patch_s):
    from tests.test_dual_scan_pace import _ev
    from workflow.dual_scan import pace as D
    rate, minimum = MODEL_DEFAULTS[model][:2]
    t = PaceTracker(PaceConfig(sample_hz=rate, min_samples=minimum, min_patch_seconds=0.0))
    for factor, kind in ((0.9, D.CLOSE), (1.05, D.CLOSE), (1.3, D.GOOD)):
        s = 12 * patch_s * factor
        said = D.accepted(_ev(lamp_s=s, uv_s=s), "B", t)
        assert (said.kind, said.quick) == (kind, factor < 1)


@pytest.mark.parametrize("key", list(P.PACE_ROWS["i1"]) + ["i1pro3plus", "colormunki"])
def test_the_help_names_the_opening(key):
    inst = next(i for i, rows in P.PACE_ROWS.items() if key in rows)
    body = explanation_for(key)[1]
    assert "Short patches need more readings" in body
    assert f"counts with a width of about {OPENING_MM[inst]:g} mm" in body
    # (the Label offset help says 6 mm for the ColorMunki: said here why)
    assert ("The opening itself is about 6 mm wide" in body) == (key == "colormunki")
    assert ("read twice" in body) == (key == "i1pro2")


@pytest.mark.parametrize("before", [None, "X-Rite i1 Pro 2", "X-Rite i1 Pro 3"])
def test_the_line_at_start_does_not_ask_the_instrument_of_the_measurement_before(tmp_path, before):
    from ui.tabs.tab_measure import TabMeasure
    _chart(tmp_path, 89)
    said = []
    TabMeasure._say_short_patches(SimpleNamespace(
        _ti1_path=tmp_path / "c.ti1", _settings=dict(DEFAULTS, pace_min_samples_i1pro2=5),
        _reported_instrument=before, _is_pbp_checked=lambda: False,
        _log=SimpleNamespace(appendPlainText=said.append, ensureCursorVisible=lambda: None)))
    assert "to 10 or more" in said[0]
