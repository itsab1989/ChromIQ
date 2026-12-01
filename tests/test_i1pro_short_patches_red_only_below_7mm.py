"""The i1Pro family's short-patch warning is red only below 7.0 mm (Knut
2026-12-01, iMessage: "Sounds good").

7.0 mm is i1Profiler's own minimum for these instruments. Before, 50 of the
80 built-in i1Pro presets (7.2 to 7.8 mm along the strip) showed the red
warning. Now: below 7.0 mm the red M-CHART-PATCHES-SHORT as before; from
7.0 mm up to under ArgyllCMS's 10 mm one calm [INFO] line about reading pace
(M-CHART-PATCHES-PACE) in the Create Chart and Measure logs, nothing red and
no warning counted, whoever chose the size. The ColorMunki (14 mm) and the
i1Pro 3 Plus (16 mm) are unchanged.
"""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from workflow import measurement_messages as M
from workflow import patch_size_check as P


def _channels(tmp_path, h_px, *, inst="i1", recipe=None, guided=False,
              name="c"):
    layout = {"engine": "chromiq", "dpi": 300,
              "recipe": {"instrument": inst, **(recipe or {})},
              "patches": [{"loc": "1A", "h": h_px}]}
    if guided:
        layout["margins_chosen_by_user"] = False
    p = tmp_path / f"{name}.channels.json"
    p.write_text(json.dumps({"layout": layout}), encoding="utf-8")
    return p


class _Log:
    def __init__(self):
        self.lines = []

    def appendPlainText(self, text):
        self.lines.append(text)


def _note(tmp_path, h_px, **kw):
    from ui.tabs.tab_chart import TabChart
    _channels(tmp_path, h_px, name="chart", **kw)
    ti2 = tmp_path / "chart.ti2"
    ti2.write_text("CTI2\n", encoding="utf-8")
    fake = SimpleNamespace(_margin_ti2=ti2, _log=_Log())
    return TabChart._short_patch_note(fake), fake


def test_the_threshold_is_seven_mm():
    assert P.I1_RED_BELOW_MM == 7.0
    assert P.ARGYLL_MIN_PATCH_LENGTH_MM == {"i1": 10.0, "p3": 16.0,
                                            "CM": 14.0}


def test_6_9_mm_is_red():
    f = P.judge("i1", [6.9])
    assert f is not None and not f.calm and not f.pace
    title, _body = P.note_text(f)
    assert title == M.M_CHART_PATCHES_SHORT.title


@pytest.mark.parametrize("mm", [7.0, 7.2, 7.8, 8.0, 9.5, 9.9])
@pytest.mark.parametrize("auto", [True, False])
def test_from_7_to_under_10_mm_only_the_calm_pace_line(mm, auto):
    f = P.judge("i1", [mm], auto_sized=auto)
    assert f is not None and f.calm and f.pace
    title, body = P.note_text(f)
    assert title == M.M_CHART_PATCHES_PACE.title
    assert "Min. strip reading speed" in body and "Preferences" in body
    assert "ArgyllCMS" not in body and "10 mm" not in body
    assert "—" not in title + body
    assert P.log_line(f) == "[INFO] " + body
    assert M.M_CHART_PATCHES_PACE.id in M.PROPOSED


@pytest.mark.parametrize("px,mm", [(83, "7"), (117, "9.9")])
def test_create_chart_7_and_9_9_mm_nothing_red(tmp_path, px, mm):
    # 83 px at 300 dpi = 7.03 mm, 117 px = 9.91 mm; a size the person set
    warn, fake = _note(tmp_path, px,
                       recipe={"layout_mode": "patch_first",
                               "patch_h_mm": 9.0})
    assert warn is None                       # nothing counted, nothing red
    assert fake._short_patch_panel_line is None
    assert fake._log.lines == [
        "[INFO] " + M.M_CHART_PATCHES_PACE.render(
            patch=mm, instrument="i1Pro")[1]]


def test_create_chart_6_9_mm_is_red(tmp_path):
    warn, fake = _note(tmp_path, 81)          # 6.86 mm
    assert warn and warn.startswith("⚠ ")
    assert fake._short_patch_panel_line.startswith("⚠ Patches 6.9 mm")
    assert fake._log.lines[0].startswith(
        "[" + M.M_CHART_PATCHES_SHORT.title + "]")


def test_ten_mm_says_nothing():
    assert P.judge("i1", [10.0]) is None


@pytest.mark.parametrize("inst,lengths,red", [
    ("CM", [13.9], True), ("CM", [9.0], True), ("CM", [7.5], True),
    ("CM", [14.0], False),
    ("p3", [15.9], True), ("p3", [9.0], True), ("p3", [7.5], True),
    ("p3", [16.0], False),
])
def test_colormunki_and_i1pro3_plus_are_unchanged(inst, lengths, red):
    f = P.judge(inst, lengths)
    assert (f is not None and not f.calm) is red
    if f is not None:
        assert not f.pace
    # their automatic sizes above 8.0 mm stay on the old calm line
    g = P.judge(inst, lengths, auto_sized=True)
    if g is not None and g.calm:
        assert not g.pace and lengths[0] > P.CALM_ABOVE_MM
        assert P.note_text(g)[0] == M.M_CHART_PATCHES_SHORT_AUTO.title


def test_colormunki_extra_high_density_is_unchanged():
    f = P.judge("CM", [12.9], extra_high=True, auto_sized=True)
    assert f is not None and f.extra_high and not f.calm and not f.pace


@pytest.mark.parametrize("inst", ["41", "51", "SS", "CR30", "IO2"])
def test_other_instruments_are_not_judged(inst):
    assert P.judge(inst, [5.0]) is None


def test_the_measure_log_line_is_calm(qapp, tmp_path):
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from ui.tabs.tab_measure import TabMeasure
    s = AppSettings()
    tab = TabMeasure(ArgyllRunner(s), s)
    ti1 = tmp_path / "c.ti1"
    ti1.write_text("CTI1\n", encoding="utf-8")
    _channels(tmp_path, 92)                   # 7.79 mm
    tab._ti1_path = ti1
    tab._say_short_patches()
    text = tab._log.toPlainText()
    assert text.count("[INFO] The patches on this chart are 7.8 mm") == 1
    assert "Note: the patches of this chart" not in text
    tab.deleteLater()
