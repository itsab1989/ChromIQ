"""4.3.134 (Sebastian, 2026-12-28; UMM 10.6c): a profile built from M1 or M2 is compared, while a
verification is measured and when it is painted from disk, with the readings in that condition.

An M0 profile, a profile whose build record does not say it, a measurement in one condition and a
patch without the other reading stay exactly as they were."""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

sys.path.insert(0, str(Path(__file__).parent / "helpers"))
sys.path.insert(0, str(Path(__file__).parent))

import test_conditions_kept_4349 as K  # noqa: E402
import test_k182_verify_expected_prediction as P  # noqa: E402
from replay_tools import HELPER, ReplaySession  # noqa: E402
from test_k182_verify_expected_prediction import qapp  # noqa: E402,F401

from core.file_manager import Run  # noqa: E402
from workflow import i1pro3_conditions as ic  # noqa: E402
from workflow import verify_expected as ve  # noqa: E402
from workflow.measurement_report import engine_patch_de, per_patch_overlay  # noqa: E402

needs_helper = pytest.mark.skipif(not HELPER.exists(), reason="chromiq-chartread helper not built")
M1 = [80.0, 84.0, 75.0]


def pred(cond="", by=None):
    return ve.LiveExpected(ve.SOURCE_PREDICTION, "t", by or {"A1": (80.0, 84.0, 74.0)},
                           condition=cond)


def event(**kw):
    return {"loc": "A1", "xyz": [79.0, 83.0, 66.0], "exyz": [95.0, 100.0, 108.9], "de": 9.0, **kw}


def test_the_same_condition_is_compared_and_named():
    ev = event(cond={"M1": M1, "M2": [70.0, 74.0, 60.0]})
    (out,) = ve.apply_expected([ev], pred("M1"))
    assert out["xyz"] == M1 and out["compared_in"] == "M1"
    assert out["de"] == round(engine_patch_de([80.0, 84.0, 74.0], M1), 2)
    assert ev["xyz"] == [79.0, 83.0, 66.0]                       # the event is not touched
    assert ve.apply_expected([out], pred("M1")) == [out]         # twice changes nothing


@pytest.mark.parametrize("le, ev", [
    (pred(""), event(cond={"M1": M1})),                          # an M0 or unknown profile
    (pred("M1"), event()),                                       # one condition only
    (pred("M2"), event(cond={"M1": M1})),                        # not read in that one
])
def test_everything_else_is_as_before(le, ev):
    (out,) = ve.apply_expected([ev], le)
    assert out["xyz"] == [79.0, 83.0, 66.0] and "compared_in" not in out
    assert out["de"] == round(engine_patch_de([80.0, 84.0, 74.0], ev["xyz"]), 2)


def test_without_a_prediction_the_measurements_own_reading_stays():
    ev = event(cond={"M1": M1})
    assert ve.apply_expected([ev], None) == [ev]
    assert ve.apply_expected([ev], ve.estimate("x")) == [ev]


@pytest.mark.parametrize("record, want", [
    ({}, ""), ({ic.BUILT_FROM_KEY: "M0"}, ""), ({ic.BUILT_FROM_KEY: "M1"}, "M1"),
    ({ic.BUILT_FROM_KEY: "M2", "profile": "P.icc"}, "M2"),
    ({ic.BUILT_FROM_KEY: "M1", "profile": "merged.icc"}, ""),    # written for another profile
])
def test_the_condition_comes_from_the_build_record_only(tmp_path, record, want):
    run = Run.for_dir(tmp_path / "P" / "runs" / "run1")
    run.dir.mkdir(parents=True)
    run.save_meta(run.load_meta())
    (run.dir / f"{run.stem}.icc").write_bytes(b"x")
    if record.get("profile") == "P.icc":
        record = {**record, "profile": f"{run.stem}.icc"}
    if record:
        run.record_profile_build(record)
    assert ve.profile_own_condition(run) == want


def test_no_run_is_not_known():
    assert ve.profile_own_condition(None) == ""


# ---------------------------------------------------------------- the reading engine
def _patches(s):
    return {p["loc"]: p for e in s.events if e.get("event") == "strip_read"
            for p in e["patches"]}


def _overlay_equals_live(base, live, cond):
    """The repaint from disk is the live picture (UMM 10.6)."""
    main, ti2 = base.with_suffix(".ti3"), base.with_suffix(".ti2")
    le = pred(cond, {loc: tuple(p["exyz"]) for loc, p in live.items()})
    disk = {p["loc"]: p for p in per_patch_overlay(main, ti2, expected=le)}
    n = 0
    for p in ve.apply_expected(live.values(), le):
        q = disk[p["loc"]]
        assert q.get("compared_in") == p.get("compared_in"), p["loc"]
        assert q["xyz"] == pytest.approx(p["xyz"], abs=2e-3)
        assert q["de"] == pytest.approx(p["de"], abs=0.02)
        n += "compared_in" in p
    return n


@needs_helper
def test_two_passes_live_and_from_disk(tmp_path, monkeypatch):
    """An i1Pro 2's dual scan: strip B kept its first pass only."""
    monkeypatch.setenv("CHROMIQ_REPLAY_INSTRUMENT", "i1pro2")
    base, rp = K._dual_chart(tmp_path)
    cdir = tmp_path / "conditions"
    cdir.mkdir()
    with ReplaySession(base, rp, extra_args=K._dual_args(cdir)) as s:
        K._read(s)
        K._read(s, m0=True)
        K._done(s, unread=True)
    live = _patches(s)
    assert {loc[0] for loc, p in live.items() if set(p.get("cond") or ()) == {"M1", "M2"}} == {"A"}
    assert not any("cond" in p for loc, p in live.items() if loc[0] == "B")
    for cond in ("M1", "M2"):
        assert _overlay_equals_live(base, live, cond) == sum(loc[0] == "A" for loc in live)


@needs_helper
def test_an_i1pro3s_three_conditions_from_one_pass(tmp_path, monkeypatch):
    monkeypatch.setenv("CHROMIQ_REPLAY_INSTRUMENT", "i1pro3")
    base, rp = K._i1pro3_chart(tmp_path)
    cdir = tmp_path / "conditions"
    cdir.mkdir()
    with ReplaySession(base, rp, extra_args=K._a3(cdir)) as s:
        K._read(s)
        K._read(s)
        K._done(s, unread=True)
    live = _patches(s)
    assert all(set(p["cond"]) == {"M1", "M2"} for p in live.values())
    assert _overlay_equals_live(base, live, "M1") == len(live)


@needs_helper
def test_a_single_pass_session_sends_what_it_always_did(tmp_path, monkeypatch):
    monkeypatch.setenv("CHROMIQ_REPLAY_INSTRUMENT", "i1pro3")
    base, rp = K._i1pro3_chart(tmp_path)
    with ReplaySession(base, rp) as s:
        K._read(s)
        K._done(s, unread=True)
    assert all(set(p) == {"id", "loc", "xyz", "exyz", "de"} for p in _patches(s).values())


# ---------------------------------------------------------------- the Measure tab
def _strip(cond):
    ps = []
    for loc, _r, x in P.PATCHES:
        if loc[0] == "A":
            ps.append({"id": loc, "loc": loc, "exyz": [1.0, 1.0, 1.0], "de": 150.0,
                       "xyz": [v * 0.5 for v in x]})
            if cond:
                ps[-1]["cond"] = {"M1": [float(v) for v in x]}
    return {"strip": "A", "patches": ps}


def _rows(info):
    from PyQt6.QtWidgets import QWidget

    from ui.tiff_preview import _PatchInfoTile
    host = QWidget()
    tile = _PatchInfoTile(host)
    tile.set_content(info, "both")
    return [t for _s, t in tile._rows]


def test_the_outlines_and_the_card_follow_the_profiles_condition(qapp, tmp_path):  # noqa: F811
    tab = P._tab(tmp_path)
    tab._live_expected = pred("M1", P.PRED)
    tab._on_strip_measured(_strip(False))                        # only M0: far off, red
    assert any(P._flags(tab).values())
    assert "Measured" in _rows(P._info(tab, "A2"))
    tab = P._tab(tmp_path)
    tab._live_expected = pred("M1", P.PRED)
    tab._on_strip_measured(_strip(True))                         # M1 is the prediction itself
    assert not any(P._flags(tab).values())
    info = P._info(tab, "A2")
    assert info["de"] == 0.0 and info["meas_lab"] == pytest.approx(info["exp_lab"])
    assert "Measured (M1)" in _rows(info) and "Measured" not in _rows(info)


def test_the_i1io_table_hands_its_rows_conditions_on(qapp, tmp_path, monkeypatch):  # noqa: F811
    tab = P._tab(tmp_path)
    tab._table_expected = {loc: x for loc, _r, x in P.PATCHES}
    seen = []
    monkeypatch.setattr(tab, "_on_patch_measured", seen.append)
    tab._on_table_progress({"event": "patch_read", "loc": "A2", "xyz": [1, 2, 3], "row": 1,
                            "page": 1, "cond": {"M1": M1}})
    tab._on_table_progress({"event": "patch_read", "loc": "A3", "xyz": [1, 2, 3], "row": 1,
                            "page": 1, "cond": {}})
    assert seen[0]["cond"] == {"M1": M1} and "cond" not in seen[1]
