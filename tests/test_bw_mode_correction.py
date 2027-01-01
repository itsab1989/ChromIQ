"""The arithmetic and the two files of the black and white profile
(`workflow.bw_mode`).

THE NUMBERS IN ``data/bw_mode_correction.json`` ARE NOT CHROMIQ'S OWN: they
were worked out from the same invented readings by the program whose prints
were measured before this was built (2026-12-28). A difference here is a fault
of ChromIQ, not a reason to write new numbers.

TOLERANCE: the correction may be 1 of 65535 off, a lightness 0.000002, a fact
nothing (they are rounded to two places). On the machine it was made on it is
bit for bit the same; the tolerance is only for another processor's cube root.

Since 4.3.147 the greys are smoothed within their uncertainty first (approved
by Sebastian, 2027-01-01; `test_4447_black_and_white_without_rings.py`). None
of the pinned numbers was changed for it: they are held against the same
arithmetic without that step, and the step itself may change such a clean
chart by 0.06 L* at most.

Every reading here is invented.
"""
from __future__ import annotations

import io
import json
import math
from datetime import datetime
from pathlib import Path

import numpy as np
import pytest

from workflow.bw_mode import profile
from workflow.bw_mode.correction import (D50, Correction, Reading, Refused,
                                         aim, l_to_y, y_to_l)

DATA = Path(__file__).parent / "data" / "bw_mode_correction.json"
AT = [0, 1, 257, 2000, 5000, 9000, 14000, 20000, 28000, 37000, 46000, 54000,
      60000, 64000, 65000, 65534, 65535]
GREYS = [round(i * 255 / 50) for i in range(51)]
CASES = {"once": dict(repeats=1, dirt={"B3": 1.35}),
         "three_times": dict(repeats=3, dirt={"A7": .6, "D9": 1.5}),
         "black_turns_back": dict(repeats=3, turn=True)}


def _table(path: Path, kind: str, rows) -> None:
    fields = "SAMPLE_ID SAMPLE_LOC RGB_R RGB_G RGB_B XYZ_X XYZ_Y XYZ_Z"
    path.write_text(
        f'{kind}   \n\nDESCRIPTOR "invented"\nCOLOR_REP "RGB_XYZ"\n'
        f"NUMBER_OF_FIELDS 8\nBEGIN_DATA_FORMAT\n{fields} \nEND_DATA_FORMAT\n\n"
        f"NUMBER_OF_SETS {len(rows)}\nBEGIN_DATA\n"
        + "\n".join(rows) + "\nEND_DATA\n", encoding="utf-8")


def _printed(g: float, turn: bool) -> float:
    """L* of an invented printer for the grey *g*."""
    lightness = 14 + 82 * (g / 255) ** 1.25 + 2.5 * math.sin(g / 23)
    if turn and g < 20:
        lightness += (20 - g) * .8
    return lightness


def chart(folder: Path, repeats=1, dirt=None, turn=False, lose=(), change=None,
          stem="P"):
    """An invented chart and its measurement: (ti2, ti3)."""
    order = [g for _ in range(repeats) for g in GREYS]
    order = [order[(i * 35) % len(order)] for i in range(len(order))]
    a, b = [], []
    for i, g in enumerate(order):
        loc = f"{chr(65 + i // 17)}{i % 17 + 1}"
        lightness = _printed(g, turn) + .08 * math.sin(i * 2.7)
        y = float(l_to_y(lightness)) * (dirt or {}).get(loc, 1)
        if change:
            y = change(g, y)
        head = f'{i + 1} "{loc}" ' + " ".join(["%.4f" % (g / 2.55)] * 3)
        xyz = [100 * y * f * w for f, w in zip((1.004, 1, .985), D50)]
        a.append(head + " 50.0 50.0 50.0")
        if loc not in lose:
            b.append(head + "".join(" %.6f" % z for z in xyz))
    ti2, ti3 = folder / f"{stem}.ti2", folder / f"{stem}.ti3"
    _table(ti2, "CTI2", a)
    _table(ti3, "CTI3", b)
    return ti2, ti3


@pytest.mark.parametrize("name", CASES)
def test_the_numbers_are_the_ones_that_were_tried_on_paper(name, tmp_path):
    want = json.loads(DATA.read_text(encoding="utf-8"))[name]
    ti2, ti3 = chart(tmp_path, **CASES[name])
    r = Reading.of_files(ti3, ti2)
    dirt = r.standing_out()
    assert [k for k, _ in dirt] == [k for k, _ in want["standing_out"]]
    assert [d for _, d in dirt] == pytest.approx(
        [d for _, d in want["standing_out"]], abs=2e-6)
    r = r.without([k for k, _ in dirt])
    r.refuse_if_impossible()
    c = Correction(r, smoothed=False)
    assert np.abs(c.lut[AT].astype(int) - want["lut"]).max() <= 1
    assert c.facts(r) == want["facts"]
    now = Correction(r)
    assert now.facts(r) == want["facts"]
    assert np.abs(c.printed_l(now.lut / 65535)
                  - c.printed_l(c.lut / 65535)).max() < .06


def test_the_correction_does_what_it_promises(tmp_path):
    ti2, ti3 = chart(tmp_path, repeats=3)
    r = Reading.of_files(ti3, ti2)
    c = Correction(r)
    v = np.linspace(0, 1, 500)
    prints = c.printed_l(c.lut[np.round(v * 65535).astype(int)] / 65535)
    assert np.abs(prints - aim(v, c.black_y)).max() < .05
    assert (np.diff(c.lut.astype(int)) >= 0).all()
    assert abs(c.facts(r)["worst_before"]) > 2, "nothing was corrected here"


def test_of_three_readings_the_middle_one_counts(tmp_path):
    ti2, ti3 = chart(tmp_path, repeats=3)
    clean = Correction(Reading.of_files(ti3, ti2))
    ti2, ti3 = chart(tmp_path, repeats=3, dirt={"A7": 1.6}, stem="Q")
    spoiled = Correction(Reading.of_files(ti3, ti2))
    assert np.abs(clean.lut.astype(int) - spoiled.lut).max() < 65535 * .002


@pytest.mark.parametrize("reason,kw", [
    ("white", dict(change=lambda g, y: y * .4 if g == 255 else y)),
    ("not_dark", dict(change=lambda g, y: .5 + y * .4)),
    ("backwards", dict(change=lambda g, y: y if g > 200
                       else .02 + (200 - g) / 400)),
    ("uneven", dict(change=lambda g, y: y * (1.5 if g // 5 % 2 else .7)
                    if 0 < g < 150 else y)),
    ("impossible", dict(change=lambda g, y: 2 if g == 128 else y)),
    ("too_much_missing", dict(lose=["A1"])),            # A1 is black
])
def test_what_cannot_be_right_is_refused_with_its_reason(tmp_path, reason, kw):
    ti2, ti3 = chart(tmp_path, **kw)
    with pytest.raises(Refused) as e:
        Reading.of_files(ti3, ti2).refuse_if_impossible()
    assert e.value.reason == reason
    from ui.bw_profile import refusal_text
    text = refusal_text(e.value)
    assert text and "{" not in text


def test_another_charts_measurement_and_an_unreadable_file(tmp_path):
    ti2, ti3 = chart(tmp_path)
    s = ti3.read_text(encoding="utf-8")
    ti3.write_text(s.replace('"A2"', '"Z2"'), encoding="utf-8")
    with pytest.raises(Refused) as e:
        Reading.of_files(ti3, ti2)
    assert e.value.reason == "other_chart"
    ti3.write_text("nothing", encoding="utf-8")
    with pytest.raises(Refused) as e:
        Reading.of_files(ti3, ti2)
    assert e.value.reason == "unreadable"


# ---------------------------------------------------------------- the files
def _made(tmp_path, **kw):
    ti2, ti3 = chart(tmp_path, repeats=3, **kw)
    return ti3, profile.make(
        Reading.of_files(ti3, ti2), tmp_path, measurement=ti3, condition="M2",
        settings={"paper": " Papier Ü ", "tone": "Dark"}, project="Ü",
        when=datetime(2026, 12, 29, 12))


def test_a_colour_engine_reads_the_icc_and_gets_the_same_numbers(tmp_path):
    """Perceptual, from the charts' own sRGB: ChromIQ's correction. 2 of 255:
    the engine works with 8 bit numbers and the profile's table of 4096."""
    from PIL import Image, ImageCms

    from workflow.bw_mode.support import srgb_profile
    _ti3, made = _made(tmp_path)
    icc = ImageCms.ImageCmsProfile(str(made.path))
    assert icc.profile.xcolor_space.strip() == "GRAY"
    assert icc.profile.device_class.strip() == "prtr"
    v = np.arange(256, dtype=np.uint8)
    im = Image.fromarray(np.stack([v] * 3, -1)[None])
    t = ImageCms.buildTransform(
        ImageCms.ImageCmsProfile(io.BytesIO(srgb_profile())), icc, "RGB", "L",
        ImageCms.Intent.PERCEPTUAL)
    got = np.asarray(ImageCms.applyTransform(im, t))[0].astype(float)
    want = made.correction.lut[np.arange(256) * 257] / 257
    assert np.abs(got - want).max() < 2


def test_what_was_made_is_read_again_exactly(tmp_path):
    ti3, made = _made(tmp_path)
    back = profile.load(tmp_path)
    assert (back.correction.lut == made.correction.lut).all()
    assert not back.stale and back.condition == "M2"
    assert back.settings == {"paper": "Papier Ü", "tone": "Dark",
                             "colour_tone": "", "quality": ""}
    assert profile.settings_line(back.settings) == "Papier Ü · Dark"
    assert back.facts == made.facts
    # a renamed project keeps it, another measurement does not
    ti3 = ti3.rename(tmp_path / "Other.ti3")
    assert not profile.load(tmp_path).stale
    ti3.write_text(ti3.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    assert profile.load(tmp_path).stale


@pytest.mark.parametrize("harm", ["no record", "cut record", "other icc",
                                  "numbers"])
def test_a_damaged_pair_is_no_profile(tmp_path, harm):
    _ti3, made = _made(tmp_path)
    rec = tmp_path / "greyscale.json"
    if harm == "no record":
        rec.unlink()
    elif harm == "cut record":
        rec.write_text(rec.read_text(encoding="utf-8")[:400], encoding="utf-8")
    elif harm == "other icc":
        made.path.write_bytes(made.path.read_bytes() + b"x")
    else:
        d = json.loads(rec.read_text(encoding="utf-8"))
        d["greys"] = d["greys"][:-1]
        rec.write_text(json.dumps(d), encoding="utf-8")
    assert profile.load(tmp_path) is None


def test_lightness_and_light_are_inverse():
    steps = np.linspace(0, 100, 401)
    assert np.abs(y_to_l(l_to_y(steps)) - steps).max() < 1e-9
