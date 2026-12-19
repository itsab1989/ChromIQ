"""4.3.116: WITH THE SWITCH OFF, AN i1iO CHART IS THE CHART 4.3.115 MADE.

Review of 4.3.116 (2026-12-18): "test Beta-off against a stored master
fixture or golden file". ``tests/data/i1io_4416_off_golden.json`` was recorded
by THIS FILE run in the 4.3.115 tree (master 9ecb4de1f), before any of the
i1Profiler grid existed::

    cd <4.3.115 tree> && python <this file> record <golden.json>

Every case is a new chart (no date of its own would make it a redraw, but the
record strip's date is pinned so the bytes compare), made from the default
i1iO recipe as Create Chart hands it on, with the patch sets below. Here each
is built again the way this tree's Create Chart, the patch set editor and
their estimates ask for i1Profiler's grid with the switch OFF, and compared:
the ``.ti2`` (its CREATED line aside), the side, strips and channels files,
and every page's pixels. Pixels are compared only where Pillow is the
recorded one; a case that cannot be compared in full is SKIPPED with the
reason, never passed.
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

GOLDEN = Path(__file__).resolve().parent / "data" / "i1io_4416_off_golden.json"

#: name -> (paper, patches)
CASES = {
    "A4_300": ("A4", 300),
    "A4_1000_two_pages": ("A4", 1000),
    "A4_24_one_row": ("A4", 24),
    "Letter_300": ("Letter", 300),
}


def _ti1(path: Path, n: int) -> Path:
    rnd = random.Random(4416)
    rows = []
    for i in range(n):
        dev = [100.0, 100.0, 100.0] if i == 0 else [
            round(rnd.uniform(0, 100), 4) for _ in range(3)]
        rows.append(f"{i + 1} " + " ".join(f"{v:.4f}" for v in dev)
                    + " 50.0 50.0 50.0")
    path.write_text(
        "CTI1\n\n"
        'DESCRIPTOR "Argyll Calibration Target chart information 1"\n'
        'COLOR_REP "iRGB"\n\n'
        "NUMBER_OF_FIELDS 7\nBEGIN_DATA_FORMAT\n"
        "SAMPLE_ID RGB_R RGB_G RGB_B XYZ_X XYZ_Y XYZ_Z\n"
        "END_DATA_FORMAT\n\n"
        f"NUMBER_OF_SETS {n}\nBEGIN_DATA\n" + "\n".join(rows)
        + "\nEND_DATA\n", encoding="utf-8")
    return path


def _kwargs(paper: str) -> dict:
    from workflow.layout_engine import presets
    kw = presets.default_recipe("IO2", paper).build_kwargs()
    kw.update(paper=paper, dpi=72, seed=7, chart_date="2026-12-18")
    kw.pop("instrument", None)
    return kw


def _digests(folder: Path) -> dict:
    from PIL import Image
    out = {}
    for p in sorted(folder.iterdir()):
        if p.suffix == ".ti2":
            text = "\n".join(line for line in p.read_text(
                encoding="utf-8").splitlines() if not line.startswith(
                    "CREATED"))
            out[p.name] = hashlib.sha256(text.encode()).hexdigest()
        elif p.suffix == ".json":
            out[p.name] = hashlib.sha256(p.read_bytes()).hexdigest()
        elif p.suffix == ".tif":
            with Image.open(p) as im:
                out[p.name + ":pixels"] = hashlib.sha256(
                    im.tobytes()).hexdigest()
    return out


def build(folder: Path, paper: str, n: int, ask=None) -> dict:
    from workflow.i1io import support
    from workflow.layout_engine import chart
    before = support._latched
    support.set_enabled_for_this_process(True)
    try:
        folder.mkdir(parents=True, exist_ok=True)
        ti1 = _ti1(folder / "c.ti1", n)
        kw = _kwargs(paper)
        if ask is not None:
            ask(kw)
        chart.build_chart(ti1, folder / "c", instrument="IO2",
                          i1io_landscape=True, **kw)
    finally:
        support._latched = before
    return _digests(folder)


def record(out: Path, work: Path) -> None:
    import PIL
    doc = {"recorded_in": "4.3.115 (master 9ecb4de1f)",
           "pillow": PIL.__version__, "cases": {}}
    for name, (paper, n) in CASES.items():
        doc["cases"][name] = build(work / name, paper, n)
    out.write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n",
                   encoding="utf-8")


# ---- the test ---------------------------------------------------------------

def _creator_ask(kw: dict) -> None:
    """What Create Chart does to a new chart's kwargs (switch OFF)."""
    from types import SimpleNamespace
    from workflow.chart_creator import ChartCreator
    ChartCreator._add_i1io_i1profiler_grid(
        kw, SimpleNamespace(instrument="IO2", chart_date=""))


def _editor_ask(kw: dict) -> None:
    """What the patch set editor's Save does (its settings say OFF)."""
    from workflow.i1io.i1profiler_grid import ask_for_new_chart
    ask_for_new_chart(kw, redraw=False, instrument="IO2", switch=False)


if "pytest" in sys.modules:
    import pytest

    @pytest.fixture(autouse=True)
    def _switch_off():
        from workflow.i1io import i1profiler_grid as G
        G.set_enabled_for_this_process(False)
        try:
            yield
        finally:
            G.set_enabled_for_this_process(None)

    @pytest.mark.parametrize("ask", [_creator_ask, _editor_ask],
                             ids=["create_chart", "patch_set_editor"])
    @pytest.mark.parametrize("name", sorted(CASES))
    def test_off_is_the_chart_4_3_115_made(tmp_path, name, ask):
        import PIL
        doc = json.loads(GOLDEN.read_text(encoding="utf-8"))
        want = doc["cases"][name]
        paper, n = CASES[name]
        got = build(tmp_path / name, paper, n, ask=ask)
        assert sorted(got) == sorted(want)
        pixels = PIL.__version__ == doc["pillow"]
        for key in want:
            if key.endswith(":pixels") and not pixels:
                continue
            assert got[key] == want[key], (name, key)
        if not pixels:
            pytest.skip(f"pixels recorded with Pillow {doc['pillow']}, this "
                        f"is {PIL.__version__}: files compared, pixels not")

    def test_the_golden_holds_every_case():
        doc = json.loads(GOLDEN.read_text(encoding="utf-8"))
        assert set(doc["cases"]) == set(CASES)
        assert doc["recorded_in"].startswith("4.3.115")


if __name__ == "__main__" and sys.argv[1:2] == ["record"]:
    import tempfile
    sys.path.insert(0, os.getcwd())
    with tempfile.TemporaryDirectory() as tmp:
        record(Path(sys.argv[2]), Path(tmp))
