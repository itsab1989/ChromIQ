"""The expected L*a*b* and ΔE of an RGB chart are counted under D50 (UMM 10.6b).

targen's estimate for an RGB chart is under D65, readings are under D50. Read as
D50, white paper was expected at b* -19 and every white patch counted ΔE*ab 15 to
18 off. Sebastian, 2026-12-24: the L*a*b* and the difference are corrected too.

What compares patches with each other (the neighbour check, the yellow rule)
stays on the chart's own numbers: its limits were measured on them.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

from tests.test_4425_the_expected_half_is_painted_under_the_right_white import (  # noqa: E402,E501
    D50, D65, MEASURED, PLACES, RGB_CHART, _event, _paint, _tab, _write)
from workflow import confirmed_patches as cp  # noqa: E402
from workflow import verify_expected as ve  # noqa: E402
from workflow.icc_info import xyz_to_lab  # noqa: E402
from workflow.measurement_report import (_bradford_d65_to_d50,  # noqa: E402
                                         _reference_labs, engine_patch_de)


def _lab(xyz):
    return xyz_to_lab(tuple(float(v) / 100.0 for v in xyz))


def _de(a, b):
    return sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5


OWN = {loc: xyz for loc, _d, xyz in RGB_CHART}
NEW = {loc: _bradford_d65_to_d50(*xyz) for loc, xyz in OWN.items()}


# --- the one function -------------------------------------------------------

def test_white_is_expected_neutral_and_twice_changes_nothing():
    ev = [_event(loc, xyz) for loc, xyz in OWN.items()]
    out = ve.apply_expected(ev, None, d65=True)
    white = _lab(out[0]["exyz"])
    assert white[0] == pytest.approx(100, abs=0.1)
    assert abs(white[1]) < 0.2 and abs(white[2]) < 0.2      # was b* -19
    for p, q in zip(ev, out):
        assert q["de"] == round(engine_patch_de(q["exyz"], p["xyz"]), 2)
        assert ve.chart_exyz(q) == p["exyz"] and ve.chart_de(q) == p["de"]
        assert "chart_exyz" not in p                       # a copy, the event is as sent
    assert ve.apply_expected(out, None, d65=True) == out
    assert ve.apply_expected(ev, None) == ev               # a D50 chart
    assert ve.chart_exyz(ev[0]) == ev[0]["exyz"] and ve.chart_de(ev[0]) == ev[0]["de"]


def test_a_prediction_is_never_adapted():
    paper = (80.5, 83.8, 72.6)
    le = ve.LiveExpected(ve.SOURCE_PREDICTION, "t", {"A1": paper})
    ev = [_event(loc, xyz) for loc, xyz in OWN.items()]
    out = ve.apply_expected(ev, le, d65=True)
    assert out[0]["exyz"] == list(paper) and "chart_exyz" not in out[0]
    assert out[1]["exyz"] == pytest.approx(NEW["A2"])
    # ...also when the estimate had been adapted before the prediction was known
    again = ve.apply_expected(ve.apply_expected(ev, None, d65=True), le, d65=True)
    assert again[0] == out[0]


def test_a_reading_without_an_expected_colour_is_left_alone():
    ev = [{"loc": "A1", "xyz": [50, 50, 50]}]
    assert ve.apply_expected(ev, None, d65=True) == ev


# --- every reading route, every run type ------------------------------------

@pytest.mark.parametrize("how", ["strip", "patch", "chart", "file"])
@pytest.mark.parametrize("run_type", list(PLACES))
def test_the_card_counts_from_the_colour_it_shows(qapp, tmp_path, run_type, how):
    tab = _tab(_write(tmp_path / PLACES[run_type], D65))
    _drawn, infos = _paint(tab, how)
    for loc, info in infos.items():
        assert info["exp_lab"] == _lab(NEW[loc])
        assert info["de"] == round(_de(_lab(NEW[loc]), _lab(MEASURED[loc])), 2)
        assert info["adapted"] is True
        # The neighbour check and the yellow rule keep the chart's own.
        assert tab._neighbour_check()._rows[loc][0] == pytest.approx(
            _lab(OWN[loc]), abs=0.05)
        assert tab._nb_inputs[loc][0] == _lab(OWN[loc])


@pytest.mark.parametrize("how", ["strip", "patch", "chart", "file"])
def test_a_d50_chart_is_compared_as_before(qapp, tmp_path, how):
    tab = _tab(_write(tmp_path / PLACES["profiling"], D50))
    _drawn, infos = _paint(tab, how)
    for loc, info in infos.items():
        assert info["exp_lab"] == _lab(OWN[loc]) and info["adapted"] is False
        assert info["de"] == round(engine_patch_de(OWN[loc], MEASURED[loc]), 2)


def test_the_limit_the_outline_and_the_sound_agree(qapp, tmp_path, monkeypatch):
    """White at a limit of 15: 17.8 off as counted before, 11 now."""
    import core.sound as snd
    tab = _tab(_write(tmp_path / PLACES["profiling"], D65))
    monkeypatch.setattr(tab, "_patch_warn_limit", lambda: 15.0)
    monkeypatch.setattr(tab, "_neighbour_suspect", lambda loc: None)
    played = []
    monkeypatch.setattr(tab._sound, "play", played.append)
    ev = _event("A1", OWN["A1"])
    ev["xyz"] = [84.0, 87.0, 74.0]
    ev["de"] = round(engine_patch_de(ev["exyz"], ev["xyz"]), 2)
    assert ev["de"] > 15.0
    tab._on_patch_measured(ev)
    tab._on_patch_sound(ev)
    info = tab._preview._patch_info[0][0][1]
    assert info["de"] < 15.0 and info["warn"] is False
    assert played == [snd.PATCH_OK]


def test_the_table_and_the_slip_question_use_the_same_function(qapp, tmp_path):
    tab = _tab(_write(tmp_path / PLACES["profiling"], D65))
    chart = tab._table_chart_expected(tab._ti1_path)
    assert chart["A1"] == pytest.approx(list(OWN["A1"]))   # what the table hands over
    got = tab._manager._expected_for_slip_check([_event("A1", OWN["A1"])])
    assert got[0]["exyz"] == pytest.approx(NEW["A1"])
    # "Strip read OK: A (worst patch ΔE ...)" names the card's number.
    ev = {"patches": [_event("A1", OWN["A1"])], "worst_de": 17.7}
    assert tab._manager._worst_de_as_shown(ev) == got[0]["de"]
    assert tab._manager._worst_de_as_shown({"worst_de": 17.7}) == 17.7


# --- the card's word why ----------------------------------------------------

def _card(qapp, info):
    from PyQt6.QtWidgets import QWidget
    from ui.tiff_preview import _PatchInfoTile
    parent = QWidget()
    card = _PatchInfoTile(parent)
    card.set_content(info, "both")
    return " ".join(str(t) for _c, t in card._rows)


@pytest.mark.parametrize("adapted, outlined, own, said", [
    (True, True, 17.8, True), (True, False, 17.8, True),
    (True, False, 7.2, True), (True, False, 5.2, True),
    (True, False, 7.19, False), (True, True, 5.21, False),
    (True, True, 6.2, False), (False, True, 17.8, False)])
def test_the_card_says_why_the_neighbour_check_names_another_error(
        qapp, adapted, outlined, own, said):
    """Outlined or not, whenever its number and the card's differ by 1.0 or
    more: never two numbers for one patch without a word why."""
    info = {"loc": "B3", "exp_rgb": (255, 255, 255), "meas_rgb": (240, 240, 235),
            "exp_lab": (100.0, 0.0, 0.0), "meas_lab": (95.0, 0.0, 3.7), "de": 6.2,
            "warn_de": 95.0, "kind": "estimated", "adapted": adapted,
            "nb_compare": lambda loc: (4, 1.0),
            "nb_detail": lambda loc: (4, 1.0, own, own - 1.0)}
    if outlined:
        info["neighbour"] = {"n": 4, "locs": ["A1", "A2", "B1", "B2"],
                             "further": 12.0, "limit": 10.0}
    text = _card(qapp, info)
    assert ("chart's original values" in text) is said
    if said:
        assert f"says ΔE*ab {own:.2f} instead of ΔE*ab 6.20." in text


def test_the_app_log_names_both_worst_errors(qapp, tmp_path):
    tab = _tab(_write(tmp_path / PLACES["profiling"], D65))
    ev = {"patches": [_event("A1", OWN["A1"])], "worst_de": 17.7}
    shown = tab._manager._worst_de_as_shown(ev)
    assert shown != 17.7
    assert tab._manager._worst_de_both(ev) == {
        "worst_de": shown, "worst_de_chart_values": 17.7}
    # one number when there is only one count
    assert tab._manager._worst_de_both({"worst_de": 17.7}) == {"worst_de": 17.7}
    assert tab._manager._worst_de_both({}) == {"worst_de": None}


# --- the memory file --------------------------------------------------------

def _ref(loc, count, prev=0.4):
    """A confirmed entry, its ΔE counted from *count* (OWN or NEW)."""
    e, m = _lab(OWN[loc]), _lab(MEASURED[loc])
    de = round(_de(_lab(count[loc]), m), 2)
    return {"kind": "confirmed", "de": de, "prev_de": round(de + prev, 2),
            "exp_lab": [round(v, 4) for v in e], "meas_lab": [round(v, 4) for v in m],
            "shift": [round(a - b, 4) for a, b in zip(m, e)], "standout": 3.0}


def test_an_old_memory_is_read_in_the_new_count_and_a_new_one_as_it_is():
    old, new = _ref("A1", OWN), _ref("A1", NEW)
    assert abs(old["de"] - new["de"]) > 5
    got = cp.in_corrected_numbers({"A1": old}, OWN)["A1"]
    assert got["de"] == pytest.approx(new["de"], abs=0.02)
    assert got["prev_de"] == pytest.approx(new["prev_de"], abs=0.02)
    assert {k: got[k] for k in ("kind", "exp_lab", "meas_lab", "shift", "standout")} \
        == {k: old[k] for k in ("kind", "exp_lab", "meas_lab", "shift", "standout")}
    assert cp.in_corrected_numbers({"A1": new}, OWN)["A1"] == new
    assert cp.in_corrected_numbers({"A1": old}, {})["A1"] == old     # not adapted


def test_a_number_of_neither_count_is_left_alone():
    """A sheet judged against its profile's prediction: its ΔE is nearer to
    the old count than to the new one, and is neither."""
    old, new = _ref("A1", OWN)["de"], _ref("A1", NEW)["de"]
    entry = dict(_ref("A1", OWN), de=round(old + (old - new) * 0.4, 2))
    assert cp.in_corrected_numbers({"A1": entry}, OWN)["A1"] == entry
    near = dict(_ref("A1", OWN), de=round(old + 0.02, 2))
    assert cp.in_corrected_numbers({"A1": near}, OWN)["A1"]["de"] == pytest.approx(
        new, abs=0.03)


def test_an_unsettled_and_a_corrected_entry():
    m = [round(v, 4) for v in _lab(MEASURED["A1"])]
    old_de, new_de = _ref("A1", OWN)["de"], _ref("A1", NEW)["de"]
    entry = {"kind": "unsettled", "prevs": [old_de],
             "readings": [{"de": old_de, "meas_lab": m, "slipped": True}]}
    got = cp.in_corrected_numbers({"A1": entry}, OWN)["A1"]
    assert got["prevs"] == [got["readings"][0]["de"]]
    assert got["prevs"][0] == pytest.approx(new_de, abs=0.02)
    assert got["readings"][0]["slipped"] is True
    green = {"kind": "corrected", "de": 58.1, "by": "limit"}
    assert cp.in_corrected_numbers({"A1": green}, OWN)["A1"] == green


def _old_project(tmp_path, monkeypatch, limit=5.0):
    """A run measured with 4.3.125: B1 confirmed, A2 never settled, A1 green."""
    ti2 = _write(tmp_path / PLACES["profiling"], D65)
    ti3 = _write(ti2.with_suffix(".ti3"), None,
                 [(loc, d, MEASURED[loc]) for loc, d, _x in RGB_CHART], kind="CTI3")
    m = [round(v, 4) for v in _lab(MEASURED["A2"])]
    de = _ref("A2", OWN)["de"]
    cp.write(ti3, {"B1": _ref("B1", OWN),
                   "A2": {"kind": "unsettled", "prevs": [de],
                          "readings": [{"de": de, "meas_lab": m}]},
                   "A1": {"kind": "corrected", "de": 58.1, "by": "limit"}}, "patch")
    tab = _tab(ti2)
    tab._settings.set("measure_show_overlay", True)
    for cb in (tab._overlay_cb, tab._m_overlay_cb):
        cb.blockSignals(True)
        cb.setChecked(True)
        cb.blockSignals(False)
    tab._settings.set("patch_read_warn_de_estimated", limit)
    return tab, ti3, cp.confirmed_path(ti3)


@pytest.mark.parametrize("limit", [5.0, 95.0, 200.0])
def test_showing_the_tab_never_writes_the_memory(qapp, tmp_path, monkeypatch, limit):
    """Open, switch tabs and measurements: the file stays byte for byte the
    one 4.3.125 wrote, whatever the limit hides."""
    from PyQt6.QtGui import QShowEvent
    tab, ti3, mem = _old_project(tmp_path, monkeypatch, limit)
    before = mem.read_bytes()
    other = _write(tmp_path / "other" / "o.ti2", D65)
    _write(other.with_suffix(".ti3"), None,
           [(loc, d, MEASURED[loc]) for loc, d, _x in RGB_CHART], kind="CTI3")
    mine = tab._ti1_path
    for _ in range(2):
        tab.showEvent(QShowEvent())
        tab.refresh_patch_flags()
        assert tab._memory_for == ti3 and tab._preview._patch_info[0]
        tab._ti1_path = other
        tab._overlay_painted_key = None
        tab.refresh_patch_flags()
        assert tab._memory_for == other.with_suffix(".ti3")
        tab._ti1_path = mine
        tab._overlay_painted_key = None
        tab.refresh_patch_flags()
        assert tab._memory_for == ti3
        assert mem.read_bytes() == before
    assert not cp.confirmed_path(other.with_suffix(".ti3")).exists()


def test_a_changed_limit_or_a_session_loses_nothing_of_the_old_file(
        qapp, tmp_path, monkeypatch):
    """What a re-read decided stays as 4.3.125 wrote it until the patch is
    read again, so going back to it finds its own numbers."""
    tab, ti3, mem = _old_project(tmp_path, monkeypatch)
    before = json.loads(mem.read_text(encoding="utf-8"))["patches"]
    tab.refresh_patch_flags()
    tab._settings.set("patch_read_warn_de_estimated", 200.0)
    tab.refresh_patch_flags()
    now = json.loads(mem.read_text(encoding="utf-8"))["patches"]
    assert {loc: now[loc] for loc in before} == before
    # A session reads A2 again: only A2's entry is new.
    judge = tab._flag_judge()
    ev = _event("A2", OWN["A2"])
    tab._on_patch_measured(ev)
    out = judge.export()
    assert out["B1"] == before["B1"] and out["A1"] == before["A1"]
    assert out.get("A2") != before["A2"]


def test_what_a_table_read_and_dropped_comes_back_as_it_was(
        qapp, tmp_path, monkeypatch):
    tab, ti3, mem = _old_project(tmp_path, monkeypatch)
    before = json.loads(mem.read_text(encoding="utf-8"))["patches"]
    tab.refresh_patch_flags()
    judge = tab._flag_judge()
    shown = judge._refs["B1"].de
    kept = judge.export()
    tab._on_patch_measured(_event("B1", OWN["B1"]))
    judge.take_back({"B1"}, kept, convert=tab._memory_in_corrected_numbers)
    assert judge.export()["B1"] == before["B1"]
    assert judge._refs["B1"].de == shown != before["B1"]["de"]
    judge.take_back({"B1"}, {})
    assert "B1" not in judge.export()


def test_an_old_file_still_makes_its_patch_yellow(qapp, tmp_path, monkeypatch):
    ti2 = _write(tmp_path / PLACES["profiling"], D65)
    ti3 = _write(ti2.with_suffix(".ti3"), None,
                 [(loc, d, MEASURED[loc]) for loc, d, _x in RGB_CHART], kind="CTI3")
    cp.write(ti3, {"B1": _ref("B1", OWN)}, "patch")
    before = cp.confirmed_path(ti3).read_text(encoding="utf-8")
    tab = _tab(ti2)
    monkeypatch.setattr(tab, "_patch_warn_limit", lambda: 5.0)
    assert tab._show_overlay_from_existing_ti3() is True
    info = {i["loc"]: i for _b, i in tab._preview._patch_info[0]}["B1"]
    assert info["flag"] == "confirmed"
    assert info["prev_de"] == pytest.approx(info["de"] + 0.4, abs=0.02)
    assert json.loads(before)["patches"]["B1"]["de"] != info["de"]


# --- the Measurement Report -------------------------------------------------

def test_the_report_asks_the_patch_set_first(tmp_path):
    """A .ti2 that names D65 over a D50 patch set (CMYK, refinement)."""
    ti2 = _write(tmp_path / "c.ti2", D65)
    assert _reference_labs(ti2)["1"] == pytest.approx(_lab(NEW["A1"]))
    _write(tmp_path / "c.ti1", D50, kind="CTI1")
    assert _reference_labs(ti2)["1"] == pytest.approx(_lab(OWN["A1"]))


# --- a real sheet -----------------------------------------------------------

def test_a_real_print_is_nearer_to_what_it_was_expected_to_be():
    from workflow.measurement_report import per_patch_overlay
    folder = Path(__file__).parent / "data" / "g_basti_et8550_run1_verify"
    ti3 = next(iter(sorted(folder.rglob("*.ti3"))))
    ti2 = next(iter(sorted(folder.rglob("*.ti2"))))
    rows = per_patch_overlay(ti3, ti2)
    assert len(rows) == 616
    before = sorted(ve.chart_de(p) for p in rows)
    after = sorted(p["de"] for p in rows)
    assert before[308] > 11 and after[308] < 6.5
    assert sum(p["de"] < ve.chart_de(p) for p in rows) > 0.9 * len(rows)


# --- the DEFAULT limit still catches a misread, on every route ---------------

@pytest.mark.parametrize("how", ["strip", "patch", "table", "chart", "file"])
@pytest.mark.parametrize("folder", ["runs/run1", "cal"])
def test_a_misread_is_red_at_the_default_limit(qapp, tmp_path, folder, how):
    """Knut's own strips at the shipped settings, the patch error limit alone
    (the neighbour check switched off): the blue A17 read as the orange of A12
    is outlined red on every route, and none of his real blues is."""
    import tests.test_k182_k3_k4_overlay_and_memory as k4
    from workflow import patch_flags as pf
    orange = next(m for loc, _e, m in k4.KNUT if loc == "A12")
    rows = [(loc, e, orange if loc == "A17" else m) for loc, e, m in k4.KNUT]
    tab = k4._tab(tmp_path / folder, {"chartread_engine": "chromiq",
                             "patch_neighbour_check": False})
    k4._live_session(tab)
    evs = [{"loc": loc, "exyz": list(e), "xyz": list(m),
            "de": round(engine_patch_de(e, m), 2)} for loc, e, m in rows]
    if how == "strip":
        for s in "AFO":
            tab._on_strip_measured({"strip": s, "patches": [
                p for p in evs if p["loc"][0] == s]})
    elif how == "patch":
        for p in evs:
            tab._on_patch_measured(p)
    elif how == "table":
        tab._spot_session = True
        tab._table_expected = {loc: e for loc, e, _m in rows}
        for p in evs:
            tab._on_table_progress_event(
                {"event": "patch_read", "loc": p["loc"], "xyz": p["xyz"]})
    elif how == "chart":
        tab._on_chart_measured({"patches": evs})
    else:
        tab._session_live = False
        k4._write_ti3(tmp_path / folder, rows)
        assert tab._show_overlay_from_existing_ti3()
    info = k4._info(tab, "A17")
    assert info["warn_de"] == 92.0
    assert info["kind"] == ("calibration" if folder == "cal" else "estimated")
    assert info["de"] > 92.0 and info["warn"] is True
    flags = k4._flags(tab)
    assert len(flags) == len(rows)
    assert [loc for loc, f in flags.items() if f] == ["A17"]
    assert flags["A17"] is pf.FLAG_RED


@pytest.mark.parametrize("beyond, red", [(0.02, True), (-0.02, False)])
def test_the_default_limit_is_met_by_the_corrected_number(qapp, tmp_path, beyond, red):
    """The two sides of 92.00, counted from the adapted expected colour."""
    import tests.test_k182_k3_k4_overlay_and_memory as k4
    tab = k4._tab(tmp_path, {"chartread_engine": "chromiq",
                             "patch_neighbour_check": False})
    e = next(e for loc, e, _m in k4.KNUT if loc == "A17")
    lo, hi = 0.0, 1.0                       # from the blue towards a yellow
    to = (70.0, 80.0, 5.0)
    for _ in range(60):
        t = (lo + hi) / 2
        m = [a + (b - a) * t for a, b in zip(_bradford_d65_to_d50(*e), to)]
        if engine_patch_de(_bradford_d65_to_d50(*e), m) < 92.0 + beyond:
            lo = t
        else:
            hi = t
    tab._on_patch_measured({"loc": "A17", "exyz": list(e), "xyz": m,
                            "de": round(engine_patch_de(e, m), 2)})
    info = k4._info(tab, "A17")
    assert info["de"] == pytest.approx(92.0 + beyond, abs=0.011)
    assert info["warn"] is red
