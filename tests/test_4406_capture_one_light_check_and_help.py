# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""4.3.106: what a real Capture One test showed (2026-12-13, Capture One Pro
16.9.2, ~/Desktop/ChromIQ-work/2026-12-13_c1_test/RESULTS.md).

1. A TIFF exported from Capture One with ICC Profile "No color correction"
   embeds that profile, which encodes light about gamma 1.8 in its A2B0
   table, while its rTRC/gTRC/bTRC bend the other way. The light check's
   limits are for sRGB-encoded photos: such a photo is now judged on the
   sRGB scale, said in one line; an untagged or sRGB photo is judged and
   worded exactly as before.
2. The Capture One part of the (i) of "Profile format" names what Capture
   One really shows, in English and in Capture One's own German, names the
   button as it reads ("Install profile"), the restart, and the optional
   style and recipe in docs/guides/presets/capture-one.

The test profiles are synthetic: no file of Capture One or of any user."""
from __future__ import annotations

import json
import struct
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent


# ------------------------------------------------------------ test profiles
def _lstar(y: float) -> float:
    return 116.0 * y ** (1 / 3) - 16.0 if y > 216 / 24389 else y * 24389 / 27


def _curv(gamma: "float | None" = None, table=None) -> bytes:
    if table is not None:
        vals = [int(round(min(1.0, max(0.0, v)) * 65535)) for v in table]
        return (struct.pack(">4sII", b"curv", 0, len(vals))
                + struct.pack(f">{len(vals)}H", *vals))
    return struct.pack(">4sIIH", b"curv", 0, 1, int(round(gamma * 256)))


def _xyz(x, y, z) -> bytes:
    return struct.pack(">4sI3i", b"XYZ ", 0,
                       *(int(round(v * 65536)) for v in (x, y, z)))


def _matrix_profile(name: str, trc: bytes) -> bytes:
    from workflow.icc_convert import _assemble_v2, _text_desc_tag
    return _assemble_v2({
        b"desc": _text_desc_tag(name),
        b"wtpt": _xyz(0.9642, 1.0, 0.8249),
        b"rXYZ": _xyz(0.4361, 0.2225, 0.0139),
        b"gXYZ": _xyz(0.3851, 0.7169, 0.0971),
        b"bXYZ": _xyz(0.1431, 0.0606, 0.7141),
        b"rTRC": trc, b"gTRC": trc, b"bTRC": trc,
    })


def _srgb_table(n=1024):
    from workflow.fall_off import _srgb_fwd
    return [_srgb_fwd(i / (n - 1)) for i in range(n)]


def _c1_like_profile(gamma: float = 1.8) -> bytes:
    """Like Capture One's "Phase One - No color correction": a scanner
    profile with a Lab lut16 A2B0 whose neutral axis is *gamma*, and TRCs
    that bend the other way (which a CMM ignores beside an A2B0)."""
    from workflow.icc_convert import _assemble_v2, _text_desc_tag
    n, grid = 256, 2
    lab_l = [_lstar((i / (n - 1)) ** gamma) / 100.0 for i in range(n)]
    ins = [int(round(v * 65535)) for v in lab_l] * 3
    clut = []
    for r in (0, 1):
        for g in (0, 1):
            for b in (0, 1):
                # L* (legacy 16-bit: 100 at 0xFF00) as the share of ones,
                # a* = b* = 0 (0x8000): affine, so the diagonal is exact
                clut += [int(round((r + g + b) / 3.0 * 0xFF00)),
                         0x8000, 0x8000]
    outs = [0, 65535] * 3
    mft2 = (struct.pack(">4sIBBBB", b"mft2", 0, 3, 3, grid, 0)
            + struct.pack(">9i", 65536, 0, 0, 0, 65536, 0, 0, 0, 65536)
            + struct.pack(">HH", n, 2)
            + struct.pack(f">{len(ins)}H", *ins)
            + struct.pack(f">{len(clut)}H", *clut)
            + struct.pack(f">{len(outs)}H", *outs))
    data = bytearray(_assemble_v2({
        b"desc": _text_desc_tag("Test - No color correction"),
        b"wtpt": _xyz(0.9642, 1.0, 0.8249),
        b"rTRC": _curv(1 / gamma), b"gTRC": _curv(1 / gamma),
        b"bTRC": _curv(1 / gamma),
        b"A2B0": mft2,
    }))
    data[12:16] = b"scnr"
    data[20:24] = b"Lab "
    return bytes(data)


def _tiff(path: Path, icc: "bytes | None") -> Path:
    import tifffile
    img = np.full((8, 8, 3), 40000, np.uint16)
    extra = [(34675, 7, len(icc), icc, True)] if icc else []
    tifffile.imwrite(path, img, photometric="rgb", extratags=extra)
    return path


# ------------------------------------------------------------- tone curves
def test_the_a2b0_neutral_axis_wins_over_the_trcs(tmp_path):
    from workflow import fall_off
    curve = fall_off.tone_curve_of(_tiff(tmp_path / "c1.tif",
                                         _c1_like_profile()))
    assert curve.name == "Test - No color correction"
    for v in (0.3, 0.5, 0.75, 0.96):
        assert curve.to_light(v) == pytest.approx(v ** 1.8, abs=2e-3)
        assert curve.to_value(v ** 1.8) == pytest.approx(v, abs=2e-3)
    assert fall_off.differs_from_srgb(curve)


def test_the_colorimetric_table_is_read_before_the_perceptual_one():
    from workflow import fall_off
    from workflow.icc_convert import _tag_table
    data = bytearray(_c1_like_profile(1.8))
    other = _c1_like_profile(2.6)
    a2b = bytes(other[slice(*(lambda o, n: (o, o + n))(
        *_tag_table(other)[b"A2B0"]))])
    # the same file with a gamma 2.6 table added as A2B1
    from workflow.icc_convert import _assemble_v2
    tags = {sig: bytes(data[o:o + n])
            for sig, (o, n) in _tag_table(bytes(data)).items()}
    tags[b"A2B1"] = a2b
    blob = bytearray(_assemble_v2(tags))
    blob[12:16], blob[20:24] = b"scnr", b"Lab "
    curve = fall_off.curve_from_icc(bytes(blob))
    assert curve.to_light(0.5) == pytest.approx(0.5 ** 2.6, abs=2e-3)


def test_srgb_untagged_and_adobe_like_photos_are_not_converted(tmp_path):
    from workflow import fall_off
    untagged = fall_off.tone_curve_of(_tiff(tmp_path / "u.tif", None))
    assert untagged is fall_off.SRGB
    srgb = fall_off.tone_curve_of(_tiff(
        tmp_path / "s.tif",
        _matrix_profile("sRGB test", _curv(table=_srgb_table()))))
    adobe = fall_off.tone_curve_of(_tiff(
        tmp_path / "a.tif", _matrix_profile("Adobe-like", _curv(563 / 256))))
    g18 = fall_off.tone_curve_of(_tiff(
        tmp_path / "p.tif", _matrix_profile("gamma 1.8", _curv(1.8))))
    assert srgb.name == "sRGB test"
    assert not fall_off.differs_from_srgb(untagged)
    assert not fall_off.differs_from_srgb(srgb)
    assert not fall_off.differs_from_srgb(adobe)
    assert not fall_off.differs_from_srgb(True)
    assert fall_off.differs_from_srgb(g18)


# ---------------------------------------------------------- the light check
def _page(white=245, grey=123, black=20):
    frame, pos, dev = [], {}, {}
    for i in range(24):
        loc = f"A{i + 1}"
        colour = ("white", "black", "grey")[i % 3]
        frame.append({"loc": loc, "colour": colour})
        pos[loc] = (float(i % 6) * 10.0, float(i // 6) * 10.0)
        v = {"white": white, "black": black, "grey": grey}[colour] / 2.55
        dev[loc] = (v, v, v)
    return frame, pos, dev


def test_a_capture_one_like_tiff_is_judged_on_the_srgb_scale(tmp_path):
    from workflow import fall_off, scan_read_check as s
    curve = fall_off.tone_curve_of(_tiff(tmp_path / "c1.tif",
                                         _c1_like_profile()))
    frame, pos, dev = _page()
    got = s.frame_evenness(frame, pos, dev, curve=curve)
    assert got.profile == "Test - No color correction"
    assert round(got.photo_white_mean) == 245
    # 245 at gamma 1.8 is 93 % light, 247 in sRGB; 123 is 27 %, 142
    assert round(got.white_mean) == 247
    assert round(got.grey_mean) == 142
    lines = s.frame_evenness_lines(got, 1)
    assert lines[2].startswith("This photo carries its own colour profile, "
                               "“Test - No color correction”")
    assert lines[2].endswith("the white patches average 245.")
    assert any(ln.startswith("The photo may be too bright: white patches "
                             "read up to 247") for ln in lines)
    i = next(i for i, ln in enumerate(lines)
             if ln.startswith("The photo may be too bright"))
    assert lines[i + 1].startswith("If you photographed raw and made this "
                                   "TIFF in a raw program")
    assert "—" not in "".join(lines)


def test_a_well_exposed_gamma_18_photo_reads_right_after_conversion(tmp_path):
    from workflow import fall_off, scan_read_check as s
    curve = fall_off.tone_curve_of(_tiff(tmp_path / "c1.tif",
                                         _c1_like_profile()))
    # 83 % light (235 in sRGB) is 230 at gamma 1.8
    frame, pos, dev = _page(white=230, grey=110)
    lines = s.frame_evenness_lines(
        s.frame_evenness(frame, pos, dev, curve=curve), 1)
    assert any(ln.startswith("The exposure looks right") for ln in lines)
    assert not any("raw program" in ln for ln in lines
                   if not ln.startswith("This photo carries"))


@pytest.mark.parametrize("which", ["none", "untagged", "srgb", "adobe",
                                   "table-gamma-2.2", "linear-raw"])
def test_srgb_untagged_and_raw_reads_say_exactly_what_they_said(tmp_path,
                                                                which):
    """Byte-identical lines: the curve changes nothing unless it is clearly
    not sRGB's, and a raw photo ChromIQ read itself is never converted."""
    from workflow import fall_off, scan_read_check as s
    curve = {
        "none": None,
        "untagged": fall_off.tone_curve_of(_tiff(tmp_path / "u.tif", None)),
        "srgb": fall_off.tone_curve_of(_tiff(
            tmp_path / "s.tif",
            _matrix_profile("sRGB test", _curv(table=_srgb_table())))),
        "adobe": fall_off.tone_curve_of(_tiff(
            tmp_path / "a.tif", _matrix_profile("Adobe", _curv(563 / 256)))),
        # a profile with tables only, whose grey axis is about Adobe's
        # (a scanner profile from scanning software): not converted
        "table-gamma-2.2": fall_off.tone_curve_of(_tiff(
            tmp_path / "t.tif", _c1_like_profile(563 / 256))),
        "linear-raw": fall_off.tone_curve_of(_tiff(
            tmp_path / "c.tif", _c1_like_profile())),
    }[which]
    linear = which == "linear-raw"
    for white, grey in ((245, 123), (235, 128), (170, 60), (230, 50)):
        frame, pos, dev = _page(white, grey)
        before = s.frame_evenness(frame, pos, dev, linear=linear)
        after = s.frame_evenness(frame, pos, dev, linear=linear, curve=curve)
        assert after == before
        assert s.frame_evenness_lines(after, 2) == \
            s.frame_evenness_lines(before, 2)


def test_the_window_passes_the_photo_curve():
    # 4.3.107: the repeat after [DONE] keeps the new line (it no longer
    # skips it); test_4407_light_check_repeat.py pins that
    import inspect
    from ui.dialogs import scanin_dialog as sd
    src = inspect.getsource(sd.ScannerProfileDialog._report_light_evenness)
    assert "curve=None if linear else self._job_curve(job)" in src


def test_the_new_lines_are_in_the_catalogue_and_in_section_m():
    from workflow import measurement_messages as mm
    body = mm.M_SCAN_LIGHT_PARTS.body
    assert mm._SCAN_LIGHT_CONVERTED in body.split("\n")
    assert mm._SCAN_LIGHT_BRIGHT_RAW_PROGRAM in body.split("\n")
    spec = (ROOT / "docs/design/unified_measurement_management.md").read_text(
        encoding="utf-8")
    assert "> " + mm._SCAN_LIGHT_CONVERTED + "\n" in spec
    assert "> " + mm._SCAN_LIGHT_BRIGHT_RAW_PROGRAM + "\n" in spec


# ---------------------------------------------------------------- the help
def test_the_capture_one_help_names_what_capture_one_shows():
    """4.3.106 (Basti, 2026-12-13): the (i) keeps only what matters most and
    links the guides; the click-by-click steps moved to
    docs/guides/capture-one.md. Both still use Capture One's own names."""
    from workflow import dcp_texts
    text = dcp_texts.programs_help()
    c1 = text.split("• Capture One")[1].split("• darktable")[0]
    for words in ("“No color correction”", "“Linear Response”",
                  "TIFF exported by Capture One", "not from the raw file",
                  "choose “ICC profile” as the Profile format",
                  "After “Install profile”, restart Capture One",
                  "keep the Curve at “Linear Response”",
                  "fits Capture One only"):
        assert words in c1, words
    assert ("<https://github.com/itsab1989/ChromIQ/tree/master/docs/"
            "guides>") in text
    assert "No Color Correction" not in text
    assert "Install ICC profile" not in c1
    assert "—" not in text
    guide = (ROOT / "docs/guides/capture-one.md").read_text(encoding="utf-8")
    for words in ("**Show All**", "**No color correction**", "**Effects**",
                  "**Linear Response**", "**Embed camera profile**",
                  "**Adjustments > Copy Adjustments**",
                  "**Adjustments > Apply Adjustments**",
                  "**INSTALL PROFILE**", "Quit Capture One",
                  "ICC Profile > Show All > Other**", "file name",
                  "**ChromIQ profiling**", "**ChromIQ profiling TIFF**",
                  "**Import Styles and Style Brushes…**", "Recipes165"):
        assert words in guide, words
    assert "No Color Correction" not in guide
    assert "—" not in guide


def test_the_raw_program_help_links_the_guides_clickably():
    from core.help_markup import links
    from workflow import dcp_texts
    assert links(dcp_texts.format_help()[1]) == [dcp_texts.GUIDES_URL]
    assert (ROOT / "docs/guides/README.md").is_file()


def test_the_button_the_help_names_is_the_button_an_icc_build_shows():
    """With Profile format "ICC profile" (no DCP written) the button reads
    "Install profile"; "Install ICC profile" only when a DCP was built too."""
    import inspect
    from ui.dialogs import scanin_dialog as sd
    src = inspect.getsource(sd.ScannerProfileDialog._offer_install)
    both, other = src.split("else:\n            self._install_btn.setText(")
    assert 'tr("Install ICC profile")' in both
    assert 'tr("Install profile")' in other


def test_german_uses_capture_ones_german_names():
    from workflow import dcp_texts
    de = json.loads((ROOT / "data/i18n/de.json").read_text(encoding="utf-8"))
    steps = [de[k] for k in _help_keys(dcp_texts)]
    text = "\n".join(steps)
    for words in ("ICC-Profil „No color correction“",
                  "Kurve „Lineare Wiedergabe“", "„Profil installieren“",
                  "„ICC-Profil“ als Profilformat"):
        assert words in text, words
    assert "Show All" not in text and "Linear Response" not in text


def _help_keys(dcp_texts):
    import ast
    import inspect
    tree = ast.parse(inspect.getsource(dcp_texts.capture_one_help))
    return [ast.literal_eval(c.args[0]) for c in ast.walk(tree)
            if isinstance(c, ast.Call) and getattr(c.func, "id", "") == "tr"]


# --------------------------------------------------------- the preset files
def test_the_capture_one_preset_files_are_shipped_and_neutral():
    folder = ROOT / "docs/guides/presets/capture-one"
    style = (folder / "ChromIQ profiling.costyle").read_text(encoding="utf-8")
    recipe = (folder / "ChromIQ profiling TIFF.xml").read_text(
        encoding="utf-8")
    readme = (folder / "README.md").read_text(encoding="utf-8")
    assert 'V="Phase One Effects - No color correction.icm"' in style
    assert "Linear Response" in style
    assert '<E K="tiffBits" V="16" />' in recipe
    assert '<E K="tiffCompression" V="0" />' in recipe
    assert '<E K="OutputFileFormat" V="2" />' in recipe
    for text in (style, recipe):
        for personal in ("/Users/", "Basti", "C:\\", "/home/", "/Volumes/"):
            assert personal not in text
    for words in ("Install", "Use", "Uninstall", "Recipes165",
                  "Import Styles and Style Brushes…"):
        assert words in readme
    assert "—" not in readme
