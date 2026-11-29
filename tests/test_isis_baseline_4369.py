"""AN i1iSis CHART ON A PAPER ITS MODEL TAKES IS THE CHART 4.3.69 MADE.

Charts in pieces (`workflow.isis.pieces`) are only for papers the chosen
model cannot take as they are. Every case of `_isis_baseline.cases` (both
models, Guided and Manual, the papers each model takes, the options that
change the furniture) is built here and the digests of its geometry files,
the i1Profiler test chart and its order file included, are compared with the
stored ones of 4.3.69 (``tests/data/isis_baseline_4369.json``). ``CREATED``
and what a font decides are left out (fonts differ between machines).
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import _isis_baseline as base

STORED = json.loads((Path(__file__).parent / "data"
                     / "isis_baseline_4369.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def _on():
    from workflow.isis import support
    was = support.isis_enabled()
    support.set_enabled_for_this_process(True)
    yield
    support.set_enabled_for_this_process(was)


def test_the_stored_cases_are_the_cases():
    assert set(STORED["cases"]) == set(base.cases())


@pytest.mark.parametrize("name", sorted(base.cases()))
def test_the_chart_is_the_one_4369_made(name, tmp_path):
    base.build_case(name, base.cases()[name], tmp_path / "c")
    got = base.digests(tmp_path / "c", fonts=False)
    assert got == STORED["cases"][name]
