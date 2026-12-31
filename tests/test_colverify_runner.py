"""Tools → "Verify against reference" (colverify wrapper).

Covers, without needing the Argyll binary:
  * parsing pasted reference tables (Lab/XYZ, index- and name-prefixed rows);
  * the reference .ti3 emitter (SAMPLE_ID 1..N, correct PCS fields, optional RGB);
  * chart patch-count cross-check reading only the first CGATS table;
  * colverify argument construction and summary/per-patch parsing.

If the colverify binary is present, an end-to-end run asserts a zero-error
self-comparison.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from core.resource_path import argyll_binary
from tests.argyll_env import argyll_tool
from workflow.colverify_runner import (
    ColverifyParams,
    ColverifyRunner,
    PatchDelta,
    chart_patch_count,
    interpret,
    parse_reference_values,
    vrml_output_path,
    write_reference_ti3,
)


# --- reference table parsing ----------------------------------------------

def test_parse_plain_triples():
    rows = parse_reference_values("100 0 0\n50.5 -1.2 3.4\n")
    assert rows == [(100.0, 0.0, 0.0), (50.5, -1.2, 3.4)]


def test_parse_tolerates_index_and_name_and_separators():
    text = "# header\n1, 100, 0, 0\nGS01\t50\t0\t0\n\n  2  95.0  -1.0  2.0 \n"
    assert parse_reference_values(text) == [
        (100.0, 0.0, 0.0),
        (50.0, 0.0, 0.0),
        (95.0, -1.0, 2.0),
    ]


def test_parse_rejects_short_line():
    with pytest.raises(ValueError, match="Line 2"):
        parse_reference_values("100 0 0\n50 0\n")


def test_parse_rejects_empty():
    with pytest.raises(ValueError, match="empty"):
        parse_reference_values("\n# only a comment\n")


# --- reference .ti3 emitter ------------------------------------------------

def test_write_reference_lab(tmp_path: Path):
    out = write_reference_ti3(
        tmp_path / "ref.ti3", [(100.0, 0.0, 0.0), (50.0, 1.0, -2.0)], space="LAB"
    )
    text = out.read_text(encoding="utf-8")
    assert "SAMPLE_ID LAB_L LAB_A LAB_B" in text
    assert "NUMBER_OF_SETS 2" in text
    assert 'DEVICE_CLASS "OUTPUT"' in text
    body = text.split("BEGIN_DATA\n", 1)[1].split("END_DATA", 1)[0].splitlines()
    assert body[0].split()[0] == "1"          # SAMPLE_ID starts at 1
    assert body[1].split()[0] == "2"
    assert body[0].split()[1:] == ["100.0000", "0.0000", "0.0000"]


def test_write_reference_xyz_with_rgb(tmp_path: Path):
    out = write_reference_ti3(
        tmp_path / "ref.ti3",
        [(95.0, 100.0, 108.0)],
        space="XYZ",
        rgb=[(100.0, 100.0, 100.0)],
    )
    text = out.read_text(encoding="utf-8")
    assert "SAMPLE_ID RGB_R RGB_G RGB_B XYZ_X XYZ_Y XYZ_Z" in text
    assert 'COLOR_REP "RGB_XYZ"' in text


def test_write_reference_rgb_length_mismatch(tmp_path: Path):
    with pytest.raises(ValueError, match="doesn't match"):
        write_reference_ti3(
            tmp_path / "ref.ti3", [(1.0, 2.0, 3.0)], rgb=[(0, 0, 0), (1, 1, 1)]
        )


# --- chart patch-count cross-check ----------------------------------------

def test_chart_patch_count_first_table_only(tmp_path: Path):
    # A .ti1-like file with three tables; only the first (3 rows) is the patch list.
    chart = tmp_path / "chart.ti1"
    chart.write_text(
        "BEGIN_DATA\n1 a\n2 b\n3 c\nEND_DATA\n"
        "BEGIN_DATA\nx\ny\nEND_DATA\n"
        "BEGIN_DATA\np\nq\nr\ns\nEND_DATA\n", encoding="utf-8"
    )
    assert chart_patch_count(chart) == 3


# --- colverify args + parsing ---------------------------------------------

def test_build_args_defaults(tmp_path: Path):
    p = ColverifyParams(ref_ti3=tmp_path / "ref.ti3", measured_ti3=tmp_path / "m.ti3")
    args = ColverifyRunner(None)._build_args(p)
    assert args == ["-v", "2", "-k", "-s", "ref.ti3", "m.ti3"]


def test_build_args_cie76_no_sort(tmp_path: Path):
    p = ColverifyParams(
        ref_ti3=tmp_path / "ref.ti3",
        measured_ti3=tmp_path / "m.ti3",
        de_formula="",
        sort=False,
        per_patch=False,
    )
    assert ColverifyRunner(None)._build_args(p) == ["ref.ti3", "m.ti3"]


def test_parse_results_summary_and_patches():
    log = (
        "Verify results:\n"
        "1: 100.0 0.0 0.0 <=> 99.5 0.1 -0.2  de 0.530000\n"
        "12: 50.0 1.0 -2.0 <=> 51.0 1.2 -2.1  de 1.040000\n"
        "  Total errors (CIEDE2000):     peak = 1.040000, avg = 0.785000\n"
        "  Worst 10% errors (CIEDE2000): peak = 1.040000, avg = 1.040000\n"
    )
    res = ColverifyRunner(None).parse_results(log)
    assert res.peak_de == pytest.approx(1.04)
    assert res.avg_de == pytest.approx(0.785)
    assert res.patch_errors == [("1", 0.53), ("12", 1.04)]


# --- gamut-skip arg + richer parsing --------------------------------------

def test_build_args_with_vrml(tmp_path: Path):
    p = ColverifyParams(
        ref_ti3=tmp_path / "ref.ti3", measured_ti3=tmp_path / "m.ti3", vrml=True,
    )
    args = ColverifyRunner(None)._build_args(p)
    assert args == ["-v", "2", "-k", "-s", "-W", "ref.ti3", "m.ti3"]


def test_vrml_output_path_swaps_extension(tmp_path: Path):
    assert vrml_output_path(tmp_path / "chart.ti3") == tmp_path / "chart.x3d.html"
    # multi-dot stems keep all but the final extension (colverify strips one)
    assert vrml_output_path(tmp_path / "a.b.ti3") == tmp_path / "a.b.x3d.html"


def test_build_args_with_gamut_profile(tmp_path: Path):
    prof = tmp_path / "matte.icc"
    p = ColverifyParams(
        ref_ti3=tmp_path / "ref.ti3",
        measured_ti3=tmp_path / "m.ti3",
        gamut_profile=prof,
    )
    args = ColverifyRunner(None)._build_args(p)
    # no -s with a profile: colverify 3.5.0 then counts the wrong patches
    # (4.3.132), so ChromIQ sorts the patch lines itself
    assert args == ["-v", "2", "-k", "-L", str(prof), "ref.ti3", "m.ti3"]


_FULL_LOG = (
    "Verify results:\n"
    "1: 100.000000 0.000000 0.000000 <=> 99.500000 0.100000 -0.200000  de 0.530000\n"
    "12: 50.000000 1.000000 -2.000000 <=> 47.000000 1.200000 -2.100000  de 3.040000\n"
    "  Total errors (CIEDE2000):     peak = 3.040000, avg = 1.785000\n"
    "  Worst 10% errors (CIEDE2000): peak = 3.040000, avg = 3.040000\n"
    "  Best  90% errors (CIEDE2000): peak = 0.530000, avg = 0.530000\n"
    "  avg err X  1.0, Y  1.0, Z  1.0\n"
    "  avg err L* 1.750000, a* 0.150000, b* 0.150000\n"
)


def test_parse_full_patch_triples_and_extras():
    res = ColverifyRunner(None).parse_results(_FULL_LOG)
    assert res.avg_de == pytest.approx(1.785)
    assert res.worst10_avg == pytest.approx(3.04)
    assert res.best90_avg == pytest.approx(0.53)
    assert (res.comp_l, res.comp_a, res.comp_b) == pytest.approx((1.75, 0.15, 0.15))
    # full per-patch triples captured
    assert len(res.patches) == 2
    assert res.patches[0].target == pytest.approx((100.0, 0.0, 0.0))
    assert res.patches[1].measured == pytest.approx((47.0, 1.2, -2.1))
    # backward-compatible flat list still populated, once per patch
    assert res.patch_errors == [("1", 0.53), ("12", 3.04)]


def test_parse_gamut_count():
    res = ColverifyRunner(None).parse_results(
        _FULL_LOG + "No of test patches in gamut = 42/50\n"
    )
    assert (res.in_gamut, res.total_patches) == (42, 50)


# --- PatchDelta lightness/colour split ------------------------------------

def test_patch_delta_lightness_dominated():
    # deep shadow on matte: big ΔL*, tiny Δa*b*  →  reachability, not colour error
    pd = PatchDelta("GS01", target=(5.0, 0.0, 0.0), measured=(22.0, 0.4, -0.3), de=17.0)
    assert pd.dl == pytest.approx(17.0)
    assert pd.dab == pytest.approx(0.5)
    assert pd.lightness_dominated is True


def test_patch_delta_colour_dominated():
    pd = PatchDelta("D5", target=(50.0, 0.0, 0.0), measured=(50.5, 6.0, -8.0), de=10.0)
    assert pd.lightness_dominated is False


# --- interpret() -----------------------------------------------------------

def test_interpret_no_result():
    assert "did not return a result" in interpret(ColverifyRunner(None).parse_results(""))


def _log_of(*pairs):
    """What colverify prints for (reference, measured) pairs: its component
    means are ABSOLUTE (colverify.c, fabs), so they carry no direction."""
    rows, n = [], len(pairs)
    for k, (r, m) in enumerate(pairs, 1):
        de = sum((a - b) ** 2 for a, b in zip(r, m)) ** 0.5
        rows.append("%d: %f %f %f <=> %f %f %f  de %f" % (k, *r, *m, de))
    mean = [sum(abs(m[c] - r[c]) for r, m in pairs) / n for c in range(3)]
    return "\n".join(["Verify results:", *rows,
                      "  Total errors (CIEDE2000):     peak = 9.0, avg = 3.0",
                      "  avg err L* %f, a* %f, b* %f" % tuple(mean)]) + "\n"


def _said(*pairs):
    return interpret(ColverifyRunner(None).parse_results(_log_of(*pairs)))


def _moved(dl, da=0.0, db=0.0):
    return [((L, 1.0, -2.0), (L + dl, 1.0 + da, -2.0 + db)) for L in (30.0, 50.0, 70.0)]


def test_interpret_says_darker_for_a_darker_print():
    """Until 4.3.131 every print was called lighter: colverify's own mean was
    read as if it had a sign."""
    text = _said(*_moved(-3.4, 0.2))
    assert "darker than the reference (ΔL* -3.4)" in text
    assert "lighter" not in text


def test_interpret_says_lighter_for_a_lighter_print():
    text = _said(*_moved(3.4, 0.2))
    assert "lighter than the reference (ΔL* +3.4)" in text
    assert "darker" not in text


def test_interpret_names_no_direction_when_there_is_none():
    text = _said(*_moved(4.0), *_moved(-4.0))
    assert "lighter" not in text and "darker" not in text
    assert "difference is in colour" not in text


def test_interpret_large_mixed_lightness_errors_are_not_called_a_colour_shift():
    text = _said(*_moved(4.0, 2.0), *_moved(-4.0, 2.0))
    assert "difference is in colour" not in text


def test_interpret_flags_colour_lean():
    text = _said(*_moved(0.1, 3.0, -4.0))
    assert "difference is in colour (Δa*b* 5.0)" in text


def test_interpret_says_most_only_when_it_is_clearly_most():
    """Review of 4.3.132: "ΔL* +1.7 … the colour itself is much closer (2.9)"
    and "in colour (1.6), not in lightness (+2.9)" were possible, because the
    sizes were compared and other numbers shown."""
    mixed_l = _said(*_moved(3.0, 2.9), *_moved(3.0, 2.9), *_moved(3.0, 2.9),
                    *_moved(-2.2, 2.6))
    mixed_c = _said(*_moved(2.9, 3.0), *_moved(2.9, 3.0), *_moved(2.9, 3.0),
                    *_moved(2.9, -3.0))
    equal = _said(*_moved(3.0, 2.9))
    for text in (mixed_l, mixed_c, equal):
        assert "Most of the difference" not in text, text
    assert "darker than the reference (ΔL* -3.0)" in _said(*_moved(-3.0, 1.9))


def test_an_id_of_several_words_is_a_patch_like_any_other():
    """"Dark Skin" with a place on the sheet: three words before the colon."""
    res = ColverifyRunner(None).parse_results(
        "Dark Skin A1: 38.0 13.0 14.0 <=> 36.0 13.0 14.0  de 2.000000\n"
        "Light Skin A2: 65.0 18.0 17.0 <=> 62.0 18.0 17.0  de 3.000000\n")
    assert [p.dl for p in res.patches] == pytest.approx([-2.0, -3.0])
    assert [e for _i, e in res.patch_errors] == [2.0, 3.0]


def test_interpret_without_patch_lines_names_no_direction():
    text = interpret(ColverifyRunner(None).parse_results(
        "  Total errors (CIEDE2000):     peak = 9.0, avg = 3.0\n"
        "  avg err L* 3.4, a* 0.1, b* 0.1\n"))
    assert "lighter" not in text and "darker" not in text


def test_interpret_explains_gamut_skip():
    res = ColverifyRunner(None).parse_results(
        _FULL_LOG + "No of test patches in gamut = 42/50\n"
    )
    text = interpret(res)
    assert "8 of 50" in text
    assert "left out" in text.lower()


# --- end-to-end (binary required) -----------------------------------------

def _argyll_bin(name: str) -> str | None:
    return argyll_tool(name) or shutil.which(argyll_binary(name))


def test_colverify_zero_error_self_compare(tmp_path: Path):
    binp = _argyll_bin("colverify")
    if not binp:
        pytest.skip("colverify binary not available")
    rows = [(100.0, 0.0, 0.0), (50.0, 1.0, -2.0), (20.0, -5.0, 8.0)]
    ref = write_reference_ti3(tmp_path / "ref.ti3", rows, space="LAB")
    out = subprocess.run(
        [binp, "-k", str(ref), str(ref)],
        capture_output=True, text=True, cwd=tmp_path, encoding="utf-8",
    )
    res = ColverifyRunner(None).parse_results(out.stdout)
    assert res.avg_de == pytest.approx(0.0, abs=1e-4)
    assert res.peak_de == pytest.approx(0.0, abs=1e-4)


# --- the dots of the 3D difference map (4.3.143) --------------------------

def _plot(tmp_path: Path, moved: float, n: int = 500, grey: bool = False) -> Path:
    """The page of the real colverify: *n* patches, each measured *moved* off."""
    import subprocess

    from tests.argyll_env import argyll_tool

    def ti3(name, by):
        side = range(8)
        places = [(10 + 11 * a, -70 + 20 * b, -70 + 20 * c)
                  for a in side for b in side for c in side][:n]
        if grey:
            places = [(5 + 90 * i / (n - 1), 0, 0) for i in range(n)]
        rows = "\n".join(f"{i + 1} {L + by:.4f} {a:.4f} {b:.4f}"
                         for i, (L, a, b) in enumerate(places))
        (tmp_path / name).write_text(
            'CTI3\n\nDESCRIPTOR "x"\nORIGINATOR "x"\nDEVICE_CLASS "OUTPUT"\n'
            'COLOR_REP "RGB_LAB"\n\nNUMBER_OF_FIELDS 4\nBEGIN_DATA_FORMAT\n'
            'SAMPLE_ID LAB_L LAB_A LAB_B\nEND_DATA_FORMAT\n\n'
            f"NUMBER_OF_SETS {n}\nBEGIN_DATA\n{rows}\nEND_DATA\n", encoding="utf-8")
    ti3("ref.ti3", 0)
    ti3("m.ti3", moved)
    p = ColverifyParams(ref_ti3=tmp_path / "ref.ti3", measured_ti3=tmp_path / "m.ti3",
                        vrml=True)
    subprocess.run([str(argyll_tool("colverify")), *ColverifyRunner(None)._build_args(p)],
                   cwd=tmp_path, check=True, capture_output=True, timeout=300)
    return vrml_output_path(p.measured_ti3)


@pytest.mark.parametrize("moved, radius", [(0.2, 0.7), (1.0, 0.7), (8.0, 8 / 6), (60.0, None)])
def test_the_map_has_a_green_and_a_red_dot_and_they_leave_the_line_free(
        tmp_path: Path, moved, radius):
    """The window promises a green dot (reference) and a red one (measurement)
    at each line; ``-w`` drew the lines only."""
    import re

    from workflow.colverify_runner import fit_the_dots
    page = _plot(tmp_path, moved)
    before = page.read_text(encoding="utf-8")
    fit_the_dots(page)
    after = page.read_text(encoding="utf-8")
    size = r"<Sphere radius='([^']+)'"
    own, now = (float(re.search(size, t).group(1)) for t in (before, after))
    assert own > 3 and now == pytest.approx(own if radius is None else radius, abs=1e-3)
    assert set(re.findall(size, after)) == {re.search(size, after).group(1)}
    # nothing but the size, and one dot of each colour for every patch
    assert re.sub(size, "", after) == re.sub(size, "", before)
    assert after.count("diffuseColor='0.200000 1.000000 0.200000'") == 500
    assert after.count("diffuseColor='1.000000 0.200000 0.200000'") == 500


@pytest.mark.parametrize("steps", [21, 128])
def test_the_dots_of_a_grey_chart_can_be_found(tmp_path: Path, steps):
    """ArgyllCMS sizes its dots by the room the patches fill, and greys fill
    none: its own were a small part of a unit, and ours were held down to them."""
    import re

    from workflow.colverify_runner import fit_the_dots
    page = _plot(tmp_path, 1.0, steps, grey=True)
    size = r"<Sphere radius='([^']+)'"
    assert float(re.search(size, page.read_text(encoding="utf-8")).group(1)) < 0.5
    fit_the_dots(page)
    sizes = re.findall(size, page.read_text(encoding="utf-8"))
    assert len(sizes) == 2 * steps and set(map(float, sizes)) == {0.7}


def test_a_page_without_dots_is_left_alone(tmp_path: Path):
    from workflow.colverify_runner import fit_the_dots
    page = tmp_path / "m.x3d.html"
    page.write_text("<html></html>", encoding="utf-8")
    fit_the_dots(page)
    fit_the_dots(tmp_path / "gone.x3d.html")
    assert page.read_text(encoding="utf-8") == "<html></html>"


def test_the_dots_take_other_colours_again_and_again_and_keep_their_place(
        tmp_path: Path):
    """The app's own colours, once when the map opens and once for every
    switch of the look: green stays the reference, red the measurement."""
    from workflow.colverify_runner import colour_the_dots, x3d_colour

    page = _plot(tmp_path, 8.0, 100)
    before = page.read_text(encoding="utf-8")
    colour_the_dots(page, "#56d6a5", "#ff4573")
    colour_the_dots(page, "#ffffff", "#101010")
    after = page.read_text(encoding="utf-8")
    for name, own, now in (("reference", "0.200000 1.000000 0.200000", "#ffffff"),
                           ("measurement", "1.000000 0.200000 0.200000", "#101010")):
        mark = f"<Material class='{name}' diffuseColor='"
        assert after.count(mark + x3d_colour(now) + "'") == 100
        after = after.replace(mark + x3d_colour(now), "<Material diffuseColor='" + own)
    assert after == before, "something other than the colours changed"


@pytest.mark.parametrize("patches, moved", [(20, 0.2), (100, 60.0), (512, 1.0)])
def test_the_map_starts_as_large_as_it_can_be_turned_uncut(
        tmp_path: Path, patches, moved):
    """It started from ArgyllCMS's fixed 340 away and filled a part of the
    window. Whichever way it is turned, no dot may leave the angle of view."""
    import math
    import re

    from workflow.colverify_runner import fit_the_dots, fit_the_view
    page = _plot(tmp_path, moved, patches)
    fit_the_dots(page)
    before = page.read_text(encoding="utf-8")
    fit_the_view(page)
    after = page.read_text(encoding="utf-8")
    eye, middle = (tuple(map(float, v.split())) for v in re.search(
        r"<Viewpoint position='([^']+)' centerOfRotation='([^']+)'>", after).groups())
    assert eye[:2] == middle[:2] and eye[2] > middle[2]     # straight in front
    size = float(re.search(r"<Sphere radius='([^']+)'", after).group(1))
    dots = [tuple(map(float, at.split()))
            for at in re.findall(r"<Transform translation='([^']+)'", after)]
    assert len(dots) == 2 * patches
    reach = max(math.dist(at, middle) for at in dots) + size
    room = math.dist(eye, middle) * math.sin(math.pi / 8)
    assert 0.94 * room < reach < 0.97 * room, "cut off when turned, or too small"
    # nothing but the view
    head = re.compile(r"<Viewpoint [^>]*>|<script>\n\(function.*?</script>\n", re.DOTALL)
    assert head.sub("", after) == head.sub("", before)
    assert after.count('window.addEventListener("resize", fit)') == 1


def test_a_page_without_dots_keeps_its_view(tmp_path: Path):
    from workflow.colverify_runner import fit_the_view
    page = tmp_path / "m.x3d.html"
    own = "<html><head></head><Viewpoint position='0 0 340.000000'></Viewpoint></html>"
    page.write_text(own, encoding="utf-8")
    fit_the_view(page)
    fit_the_view(tmp_path / "gone.x3d.html")
    assert page.read_text(encoding="utf-8") == own
