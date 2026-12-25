"""`workflow/chart_pages.py` names the Beta instruments, and with a Beta off
that must change nothing: an ordinary chart gets the same pages to the byte,
no Beta module is loaded for it, and a chart of a Beta instrument is not drawn
through a door that is closed. This is why the three registers of files that
may name a Beta list it."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tests.test_4428_the_pictures_show_the_chart_files_colours import (
    _engine_chart, _ti1)
from workflow.chart_import import rebuild_missing_pages

ROOT = Path(__file__).resolve().parent.parent
_ET = ROOT / "tests" / "data" / "b1_basti_et8550_1005" / "chart.ti2"
_NO_ARGYLL = Path("/no/argyll/here")


@pytest.fixture
def betas():
    from workflow.barbieri import support as barbieri
    from workflow.fd9 import support as fd9
    from workflow.i1io import support as i1io
    from workflow.isis import support as isis
    every = (barbieri, fd9, i1io, isis)
    before = [m._latched for m in every]

    def switch(on):
        for m in every:
            m.set_enabled_for_this_process(on)
    yield switch
    for m, value in zip(every, before):
        m._latched = value


@pytest.mark.parametrize("source", ["file", "record"])
def test_an_ordinary_chart_gets_the_same_pages_on_and_off(source, betas,
                                                          tmp_path):
    betas(False)
    if source == "file":
        ti2, sides = _ET, []
    else:
        ti2 = _engine_chart(tmp_path / "made", "iRGB").ti2_path
        sides = [ti2.with_suffix(".ti1")]
    got = {}
    for on in (False, True):
        betas(on)
        d = tmp_path / str(on)
        d.mkdir()
        for f in (ti2, *sides):
            shutil.copy2(f, d / f.name)
        pages = rebuild_missing_pages(d / ti2.name, _NO_ARGYLL)
        assert pages
        got[on] = {p.name: [x for x in p.read_bytes().split(b"\n")
                            if not x.startswith(b"CREATED")]
                   for p in d.iterdir()}
    assert got[False] == got[True]


def test_no_beta_module_is_loaded_for_it(tmp_path):
    shutil.copy2(_ET, tmp_path / "chart.ti2")
    code = (
        "import json, sys\n"
        "from pathlib import Path\n"
        "from workflow.chart_import import rebuild_missing_pages\n"
        "n = len(rebuild_missing_pages(Path(sys.argv[1]), Path('/no/argyll')))\n"
        "names = ('workflow.i1io', 'workflow.isis', 'workflow.barbieri', "
        "'workflow.fd9')\n"
        "print('PROBE' + json.dumps([n, sorted(m for m in sys.modules "
        "if m.startswith(names))]))\n")
    env = dict(os.environ, PYTHONPATH=str(ROOT),
               CHROMIQ_SETTINGS_FILE=str(tmp_path / "s.ini"))
    r = subprocess.run([sys.executable, "-c", code, str(tmp_path / "chart.ti2")],
                       cwd=tmp_path, env=env, capture_output=True, text=True,
                       encoding="utf-8", timeout=600)
    line = next((x for x in r.stdout.splitlines() if x.startswith("PROBE")), "")
    assert line, r.stderr[-1500:]
    count, loaded = json.loads(line[5:])
    assert count == 1
    # the switches themselves (`support`) and nothing behind them
    behind = [m for m in loaded if m.count(".") > 1
              and not m.endswith(".support")]
    assert not behind


@pytest.mark.parametrize("code", ["IO2", "XRISIS", "B100XY"])
def test_a_beta_instruments_chart_is_drawn_only_with_its_beta_on(
        code, betas, tmp_path):
    from workflow.chart_creator import ChartCreator, ChartParams, _NoRun, \
        engine_build_kwargs
    from workflow.layout_engine.chart import build_chart

    class NoRun(_NoRun):
        _engine_build_kwargs = ChartCreator._engine_build_kwargs

    betas(True)
    made = tmp_path / "made"
    made.mkdir()
    params = ChartParams(instrument=code, paper="A4", tiff_dpi=150)
    kw = engine_build_kwargs(params)
    if code == "IO2":
        kw["i1io_landscape"] = True
    res = build_chart(_ti1(made / "c.ti1", "iRGB"), made / "c", **kw)
    ChartCreator._embed_layout_geometry(NoRun(), made, "c", res, params)
    for page in res.tiff_paths:
        page.unlink()
    for on in (False, True):
        betas(on)
        d = tmp_path / str(on)
        shutil.copytree(made, d)
        before = {p.name: p.read_bytes() for p in d.iterdir()}
        pages = rebuild_missing_pages(d / "c.ti2", _NO_ARGYLL)
        if on:
            assert pages
        else:
            assert pages == []
            assert {p.name: p.read_bytes() for p in d.iterdir()} == before
