"""The expected half of a patch is painted under the white its colour was made for.

targen's estimate for an RGB chart is under D65 (``APPROX_WHITE_POINT
95.106486 100 108.844025``), the readings and the preview's conversion are under
D50. Painted without adapting, the expected half of a white patch was light
cyan (235, 255, 255) in "Each patch shows: Expected & measured (split)".

4.3.125 changed only the paint; since 4.3.126 the L*a*b* and the ΔE of the card
are counted from the same adapted colour (UMM 10.6b,
tests/test_4426_the_expected_colour_is_compared_under_d50.py). The measured half
is untouched.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PyQt6.QtCore import QRect  # noqa: E402

from tests.argyll_env import argyll_ref_dir, argyll_tool  # noqa: E402
from workflow import verify_expected as ve  # noqa: E402
from workflow.icc_info import xyz_to_lab  # noqa: E402
from workflow.measurement_report import (_bradford_d65_to_d50,  # noqa: E402
                                         chart_design_is_d65,
                                         engine_patch_de, per_patch_overlay)

D65 = '95.106486 100.000000 108.844025'
D50 = '96.422000 100.000000 82.521000'
#: A refinement chart's white: the paper as run 1's profile predicts it, D50.
PAPER = '80.534140 83.786690 72.643320'

#: loc, device, XYZ as targen estimates it (D65).
RGB_CHART = [
    ("A1", (100, 100, 100), (95.106486, 100.0, 108.844025)),
    ("A2", (50, 50, 50), (21.1382, 22.1734, 24.0653)),
    ("B1", (0, 0, 100), (18.8706, 8.1470, 95.1262)),
    ("B2", (100, 0, 0), (41.8290, 22.0516, 2.9132)),
]
MEASURED = {"A1": (80.5, 83.8, 72.6), "A2": (19.0, 19.8, 16.3),
            "B1": (8.0, 6.0, 30.0), "B2": (35.0, 20.0, 5.0)}


def _write(path: Path, white, rows=RGB_CHART, fields="RGB_R RGB_G RGB_B",
           rep="iRGB", kind="CTI2", extra=()) -> Path:
    lines = [kind, "", 'ORIGINATOR "test"']
    if white:
        lines.append(f'APPROX_WHITE_POINT "{white}"')
    lines += [f'COLOR_REP "{rep}"', *extra,
              f"NUMBER_OF_FIELDS {5 + len(fields.split())}", "BEGIN_DATA_FORMAT",
              f"SAMPLE_ID SAMPLE_LOC {fields} XYZ_X XYZ_Y XYZ_Z",
              "END_DATA_FORMAT", f"NUMBER_OF_SETS {len(rows)}", "BEGIN_DATA"]
    for i, (loc, dev, xyz) in enumerate(rows, 1):
        lines.append(" ".join([str(i), f'"{loc}"', *(str(v) for v in dev),
                               *(f"{v:.6f}" for v in xyz)]))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines + ["END_DATA", ""]), encoding="utf-8")
    return path


def _tab(ti2: Path, locs=("A1", "A2", "B1", "B2")):
    from core.argyll_runner import ArgyllRunner
    from core.settings import AppSettings
    from ui.tabs.tab_measure import TabMeasure
    s = AppSettings()
    tab = TabMeasure(ArgyllRunner(s), s)
    tab._ti1_path = ti2
    tab._page_stripe_rects = [[QRect(0, 20 * i, 600, 18) for i in range(2)]]
    tab._strips_per_page = [2]
    tab._engine_strips = [{"strip": c} for c in "AB"]
    tab._patch_boxes = [{loc: QRect(22 * i, 0, 20, 18)
                         for i, loc in enumerate(locs)}]
    return tab


def _event(loc, exyz):
    m = MEASURED[loc]
    return {"id": loc, "loc": loc, "exyz": list(exyz), "xyz": list(m),
            "de": round(engine_patch_de(exyz, m), 2)}


def _paint(tab, how, rows=RGB_CHART, ti2=None):
    """The preview's (expected rgb, measured rgb, info) per patch, reached the
    way *how* reaches it."""
    evs = [_event(loc, x) for loc, _d, x in rows]
    if how == "strip":
        for s in "AB":
            tab._on_strip_measured(
                {"strip": s, "patches": [e for e in evs if e["loc"][0] == s]})
    elif how == "patch":                # hand spot reads, the CR30, the table
        for e in evs:
            tab._on_patch_measured(e)
    elif how == "chart":                # XY charts, FD-9, imports
        tab._on_chart_measured({"patches": evs})
    else:                               # from the file, after the session
        ti3 = _write(tab._ti1_path.with_suffix(".ti3"), None,
                     [(loc, d, MEASURED[loc]) for loc, d, _x in rows],
                     kind="CTI3")
        patches = per_patch_overlay(ti3, tab._ti1_path,
                                    expected=getattr(tab, "_live_expected", None))
        assert patches
        tab._on_chart_measured({"patches": patches}, live=False)
    infos = {i["loc"]: i for _b, i in tab._preview._patch_info[0]}
    drawn = {}
    for box, exp, meas, flag in tab._preview._patch_overlay[0]:
        loc = next(k for k, b in tab._patch_boxes[0].items() if b == box)
        drawn[loc] = (exp.getRgb()[:3], meas.getRgb()[:3], flag)
        assert infos[loc]["exp_rgb"] == drawn[loc][0]      # card = swatch
        assert infos[loc]["meas_rgb"] == drawn[loc][1]
    return drawn, infos


def _painted(tab, loc, exyz):
    """What the preview paints for an expected XYZ of the chart."""
    from ui.tabs.tab_measure import _xyz_d50_to_srgb8
    return _xyz_d50_to_srgb8(tab._with_expected(
        [{"loc": loc, "exyz": list(exyz), "xyz": [50, 50, 50], "de": 1.0}])[0]["exyz"])


def _spread(rgb):
    return max(rgb) - min(rgb)


#: Where each run type keeps its chart.
PLACES = {"profiling": "P/runs/run1/P.ti2",
          "verification": "P/runs/run1/verifications/P-verify.ti2",
          "calibration": "P/cal/P-cal.ti2"}


@pytest.mark.parametrize("how", ["strip", "patch", "chart", "file"])
@pytest.mark.parametrize("run_type", list(PLACES))
def test_white_is_painted_white_in_every_reading_mode(qapp, tmp_path, run_type, how):
    tab = _tab(_write(tmp_path / PLACES[run_type], D65))
    drawn, infos = _paint(tab, how)
    assert drawn["A1"][0] == (255, 255, 255)               # was (235, 255, 255)
    assert _spread(drawn["A2"][0]) <= 2                    # grey, was bluish
    for loc, _dev, xyz in RGB_CHART:
        m = MEASURED[loc]
        # The numbers go with the colour painted (4.3.126).
        xyz = _bradford_d65_to_d50(*xyz)
        assert infos[loc]["exp_lab"] == xyz_to_lab(tuple(v / 100 for v in xyz))
        assert infos[loc]["meas_lab"] == xyz_to_lab(tuple(v / 100 for v in m))
        assert infos[loc]["de"] == round(engine_patch_de(xyz, m), 2)
        # The measured half is the plain D50 conversion, never adapted.
        from ui.tabs.tab_measure import _xyz_d50_to_srgb8
        assert drawn[loc][1] == _xyz_d50_to_srgb8(list(m))


@pytest.mark.parametrize("how", ["strip", "patch", "chart", "file"])
def test_a_refinement_chart_keeps_its_paper(qapp, tmp_path, how):
    """Made with a pre-conditioning profile: D50 already, painted as before."""
    from ui.tabs.tab_measure import _xyz_d50_to_srgb8
    rows = [("A1", (100, 100, 100), tuple(float(v) for v in PAPER.split())),
            ("B1", (0, 0, 100), (8.1, 6.2, 31.0))]
    ti2 = _write(tmp_path / "P/runs/run2/P.ti2", PAPER, rows,
                 extra=('ACCURATE_EXPECTED_VALUES "true"',))
    drawn, _ = _paint(_tab(ti2), how, rows)
    for loc, _d, xyz in rows:
        assert drawn[loc][0] == _xyz_d50_to_srgb8(list(xyz))


@pytest.mark.parametrize("how", ["strip", "patch", "chart", "file"])
def test_a_profiles_prediction_is_d50_whatever_the_chart_says(qapp, tmp_path, how):
    """A verification ChromIQ printed: the expected colour is the run
    profile's, on a chart that names D65. A patch without a prediction still
    has the chart's own estimate."""
    from ui.tabs.tab_measure import _xyz_d50_to_srgb8
    tab = _tab(_write(tmp_path / PLACES["verification"], D65))
    paper = (80.5, 83.8, 72.6)
    tab._live_expected = ve.LiveExpected(ve.SOURCE_PREDICTION, "t", {"A1": paper})
    drawn, _ = _paint(tab, how)
    assert drawn["A1"][0] == _xyz_d50_to_srgb8(list(paper)) == drawn["A1"][1]
    assert _spread(drawn["A2"][0]) <= 2


@pytest.mark.parametrize("white", [None, "95.05 100", "a b c", D50])
def test_a_chart_that_names_no_white_or_d50_is_painted_as_before(qapp, tmp_path, white):
    from ui.tabs.tab_measure import _xyz_d50_to_srgb8
    drawn, _ = _paint(_tab(_write(tmp_path / "c.ti2", white)), "chart")
    for loc, _d, xyz in RGB_CHART:
        assert drawn[loc][0] == _xyz_d50_to_srgb8(list(xyz))


def test_the_ti1_decides_where_the_ti2_names_the_wrong_white(tmp_path):
    """An FD-9 .ti2 always names D65; its CMYK or refinement patch set is D50.
    And the layout engine names the brightest patch as white, yellow here, for
    a patch set without a white patch."""
    fd9 = _write(tmp_path / "fd9.ti2", D65, rep="CMYK")
    # Without the patch set an ink chart is never taken for D65 (4.3.126).
    assert chart_design_is_d65(fd9) is False
    assert chart_design_is_d65(_write(tmp_path / "rgb.ti2", D65)) is True
    _write(tmp_path / "fd9.ti1", D50, rep="CMYK", kind="CTI1")
    assert chart_design_is_d65(fd9) is False
    no_white = _write(tmp_path / "n.ti2", "75.572500 85.560600 44.418400")
    assert chart_design_is_d65(no_white) is False
    _write(tmp_path / "n.ti1", D65, kind="CTI1")
    assert chart_design_is_d65(no_white) is True
    assert chart_design_is_d65(None) is False
    assert chart_design_is_d65(tmp_path / "missing.ti2") is False


def test_a_new_chart_in_the_same_place_is_asked_again(qapp, tmp_path):
    ti2 = _write(tmp_path / "c.ti2", D65)
    tab = _tab(ti2)
    white = RGB_CHART[0][2]
    assert _painted(tab, "A1", white) == (255, 255, 255)
    _write(ti2, D50)
    os.utime(ti2, (1, 1))
    assert _painted(tab, "A1", white) != (255, 255, 255)


# --- real charts: targen, then ChromIQ's own layout engine ------------------

def _targen(tmp_path, *args) -> Path:
    exe = argyll_tool("targen")
    if not exe:
        pytest.skip("ArgyllCMS targen is not installed")
    r = subprocess.run([exe, *args, "chart"], cwd=tmp_path, timeout=300,
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return tmp_path / "chart.ti1"


def _paper_painted(qapp, ti2: Path, device: float):
    """What the preview paints for the bare paper patch of a real chart."""
    from workflow.printer_calibration import read_table
    fields, rows, _kw = read_table(ti2)
    dev = [f for f in fields if f.split("_")[0] not in ("SAMPLE", "XYZ")]
    row = next(r for r in rows.values()
               if all(abs(float(r[f]) - device) < 0.01 for f in dev))
    tab = _tab(ti2)
    return _painted(tab, str(row["SAMPLE_LOC"]).strip('"'),
                    [float(row[f"XYZ_{a}"]) for a in "XYZ"])


@pytest.mark.parametrize("args, paper", [
    (("-d2", "-e2", "-f40"), 100.0),            # profiling, RGB
    (("-d2", "-e1", "-s12", "-g8", "-f0"), 100.0),    # calibration ramps
    (("-d4", "-e2", "-f60", "-l280"), 0.0),     # CMYK
])
def test_a_real_chart_has_white_paper(qapp, tmp_path, args, paper):
    from workflow.layout_engine.chart import build_ti2_from_ti1
    ti1 = _targen(tmp_path, *args)
    ti2 = tmp_path / "chart.ti2"
    build_ti2_from_ti1(ti1, ti2, instrument="i1", paper="A4", seed=1)
    rgb = _paper_painted(qapp, ti2, paper)
    assert min(rgb) >= 250, rgb


def test_a_real_fd9_cmyk_chart_has_white_paper(qapp, tmp_path):
    from workflow.fd9 import support
    from workflow.fd9.chart import build_chart
    ti1 = _targen(tmp_path, "-d4", "-e2", "-f60", "-l280")
    support.set_enabled_for_this_process(True)
    try:
        build_chart(ti1, tmp_path / "chart", paper="A4")
    finally:
        support.set_enabled_for_this_process(None)
    rgb = _paper_painted(qapp, tmp_path / "chart.ti2", 0.0)
    assert min(rgb) >= 250, rgb


def test_a_real_refinement_chart_is_not_adapted(tmp_path):
    ref = argyll_ref_dir()
    profile = (ref / "sRGB.icm") if ref else None
    if profile is None or not profile.is_file():
        pytest.skip("ArgyllCMS's sRGB.icm is not installed")
    from workflow.layout_engine.chart import build_ti2_from_ti1
    ti1 = _targen(tmp_path, "-d2", "-e2", "-f40", "-c", str(profile))
    text = ti1.read_text(encoding="utf-8")
    assert "ACCURATE_EXPECTED_VALUES" in text
    ti2 = tmp_path / "chart.ti2"
    build_ti2_from_ti1(ti1, ti2, instrument="i1", paper="A4", seed=1)
    # Which white these values are under is what the profile says; the
    # answer must match the white the .ti1 carries.
    import re
    z = float(re.search(r'APPROX_WHITE_POINT "\S+ \S+ ([\d.]+)"', text)[1])
    assert chart_design_is_d65(ti2) is (z > 96.0)


@pytest.mark.parametrize("nothing", [None, "", Path(""), Path(".")])
def test_no_chart_is_no_d65_and_no_error(nothing):
    """A measurement event with no chart set must still paint."""
    from workflow.measurement_report import chart_design_is_d65
    assert chart_design_is_d65(nothing) is False
