"""A "Print grey" chart (targen -d0, COLOR_REP "K") is drawn the right way round.

GRAY_K is the amount of black ink: 100 is black. Up to 4.3.127 ChromIQ's own
layout engine had no case for it and drew it like light, so the pages and the
exported PDF were a negative of the chart file (and of printtarg's page).
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import zlib
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tests.argyll_env import suite_bin
from workflow.layout_engine.colorants import to_display_rgb


def grey_ti1(path: Path, rep: str = "K", n: int = 40) -> Path:
    """A one-channel patch set, GRAY_K (ink) or GRAY_W (light)."""
    rows = []
    for i in range(n):
        v = round(100.0 * (i * 7 % n) / (n - 1), 3)
        y = 100.0 - 0.95 * v if rep == "K" else 5 + 0.95 * v
        rows.append(f"{i + 1} {v} {y * .9642:.4f} {y:.4f} {y * .8249:.4f}")
    path.write_text(
        'CTI1\n\nDESCRIPTOR "Argyll Calibration Target chart information 1"\n'
        f'ORIGINATOR "Argyll targen"\nCREATED "x"\nCOLOR_REP "{rep}"\n\n'
        f'NUMBER_OF_FIELDS 5\nBEGIN_DATA_FORMAT\nSAMPLE_ID GRAY_{rep} XYZ_X '
        f'XYZ_Y XYZ_Z\nEND_DATA_FORMAT\n\nNUMBER_OF_SETS {n}\nBEGIN_DATA\n'
        + "\n".join(rows) + "\nEND_DATA\n", encoding="utf-8")
    return path


def _build(tmp_path, rep):
    from workflow.layout_engine.chart import build_chart
    from workflow.layout_engine.presets import default_recipe
    res = build_chart(grey_ti1(tmp_path / "c.ti1", rep), tmp_path / "c",
                      **dict(default_recipe("i1", "A4").build_kwargs(),
                             export_pdf=True))
    from workflow.ti2_relayout import ChartSpec
    return res, {p.loc: p.dev[0]
                 for p in ChartSpec.from_ti2(res.ti2_path).patches}


@pytest.mark.parametrize("rep, light_at_100", [("K", False), ("W", True)])
def test_the_page_shows_what_the_chart_file_says(rep, light_at_100, tmp_path):
    res, dev = _build(tmp_path, rep)
    img = np.asarray(Image.open(res.tiff_paths[0]).convert("L")).astype(int)
    seen = 0
    for b in json.loads((tmp_path / "c.strips.json").read_text(
            encoding="utf-8"))["patches"]:
        v = dev[b["loc"]]
        want = 255 * (v if light_at_100 else 100 - v) / 100
        got = img[int(b["y"] + b["h"] / 2), int(b["x"] + b["w"] / 2)]
        assert abs(got - want) <= 1, (b["loc"], v)
        seen += 1
    assert seen >= 40


@pytest.mark.parametrize("rep", ["K", "W"])
def test_the_exported_pdf_agrees_with_the_page(rep, tmp_path):
    res, dev = _build(tmp_path, rep)
    data = (tmp_path / "c.pdf").read_bytes()
    text = "".join(
        zlib.decompress(m).decode("latin-1", "replace") for m in re.findall(
            rb"/FlateDecode >>\nstream\n(.*?)\nendstream", data, re.DOTALL)[:1])
    greys = {float(g) for g in re.findall(r"^([\d.]+) g$", text, re.MULTILINE)}
    for v in dev.values():
        want = (v if rep == "W" else 100 - v) / 100
        assert min(abs(g - want) for g in greys) < 1e-3
    # which way round: the light half of the ramp is not mirrored by itself
    first = min(dev, key=lambda k: (len(k), k))
    fills = re.findall(r"^([\d.]+) g\n[\d.]+ [\d.]+ ([\d.]+) ([\d.]+) re f$",
                       text, re.MULTILINE)
    assert float(fills[0][0]) == 1.0                    # the paper
    big = [float(g) for g, w, h in fills[1:] if float(w) * float(h) > 200]
    assert abs(big[0] - (dev[first] if rep == "W"
                         else 100 - dev[first]) / 100) < 1e-3


@pytest.mark.parametrize("rep", ["K", "W"])
def test_an_fd9_pdf_agrees_with_its_page(rep, tmp_path, monkeypatch):
    """The FD-9's own code hands over how light the grey is: the PDF writer
    must not turn it round a second time (marks and labels were white)."""
    from workflow.fd9 import support
    from workflow.layout_engine.chart import build_chart
    from workflow.layout_engine.presets import default_recipe
    from workflow.ti2_relayout import ChartSpec
    monkeypatch.setattr(support, "_latched", True)
    res = build_chart(grey_ti1(tmp_path / "c.ti1", rep), tmp_path / "c",
                      **dict(default_recipe("FD9", "A4").build_kwargs(),
                             export_pdf=True))
    dev = {p.loc: p.dev[0] for p in ChartSpec.from_ti2(res.ti2_path).patches}
    text = zlib.decompress(re.search(
        rb"/FlateDecode >>\nstream\n(.*?)\nendstream",
        (tmp_path / "c.pdf").read_bytes(), re.DOTALL)[1]).decode("latin-1")
    rects = [tuple(map(float, m)) for m in re.findall(
        r"^([\d.]+) g\n([\d.]+) ([\d.]+) ([\d.]+) ([\d.]+) re f$", text,
        re.MULTILINE)]
    assert rects[0][0] == 1.0                           # the paper
    if rep == "K":
        assert rects[1][0] == 0.0                       # a mark: black
    doc = json.loads((tmp_path / "c.strips.json").read_text(encoding="utf-8"))
    pt, high = 72.0 / doc["dpi"], rects[0][4]
    seen = 0
    for b in doc["patches"]:
        x, y = (b["x"] + b["w"] / 2) * pt, high - (b["y"] + b["h"] / 2) * pt
        grey = [g for g, rx, ry, w, h in rects[1:]
                if rx < x < rx + w and ry < y < ry + h]
        v = dev[b["loc"]]
        assert abs(grey[-1] - (v if rep == "W" else 100 - v) / 100) < 1e-3, v
        seen += 1
    assert seen >= 40


def test_other_colour_kinds_are_as_they_were():
    assert to_display_rgb((100.0,), "K") == (0, 0, 0)
    assert to_display_rgb((0.0,), "K") == (255, 255, 255)
    assert to_display_rgb((100.0,), "W") == (255, 255, 255)
    assert to_display_rgb((100.0, 0.0, 50.0), "iRGB") == (255, 0, 128)
    assert to_display_rgb((0.0, 0.0, 0.0), "CMY") == (255, 255, 255)
    assert to_display_rgb((0.0, 0.0, 0.0, 100.0), "CMYK") == (0, 0, 0)


@pytest.mark.skipif(not (suite_bin() / "printtarg").exists(),
                    reason="no ArgyllCMS on this machine")
def test_printtarg_draws_it_the_same_way_round(tmp_path):
    """printtarg's own page: one channel of ink (photometric 0, 0 = paper)."""
    import tifffile
    from workflow.ti2_relayout import ChartSpec
    for tool in (["targen", "-d0", "-s12", "-f0", "p"],
                 ["printtarg", "-ii1", "-pA4", "-t72", "-r", "p"]):
        subprocess.run([str(suite_bin() / tool[0]), *tool[1:]], cwd=tmp_path,
                       check=True, capture_output=True, timeout=300,
                       stdin=subprocess.DEVNULL)
    with tifffile.TiffFile(tmp_path / "p.tif") as f:
        page = f.pages[0]
        assert int(page.photometric) == 0
        ink = page.asarray()
    assert ink[2, 2] == 0                                # paper: no ink
    on_page = set((255 - ink.astype(int)).ravel().tolist())
    spec = ChartSpec.from_ti2(tmp_path / "p.ti2")
    assert spec.color_rep == "K" and len(spec.patches) >= 12
    for p in spec.patches:
        ours = to_display_rgb(p.dev, "K")[0]
        assert min(abs(ours - v) for v in on_page) <= 1, p.loc
        # its light: the paper white patches are the bright ones
        assert (ours > 128) == (p.xyz[1] > 21), (p.loc, p.dev, p.xyz)
