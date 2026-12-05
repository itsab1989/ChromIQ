"""core.cgats_row: a CGATS data row split as ArgyllCMS reads it (4.3.94, crismi2, issue #129).

A patch name with a space (``"0 22"``, from a Strip pattern like ``" ,0-9,@-9"``) is one field.
Everything else must split exactly as ``str.split()`` did, so every chart with ordinary names,
and every file ChromIQ writes from one, stays byte-identical.
"""
from __future__ import annotations

import random
import re
import subprocess
from pathlib import Path

import pytest

from core.cgats_row import split_row, unquote

ROOT = Path(__file__).resolve().parent.parent


def test_a_quoted_name_with_a_space_is_one_field():
    assert split_row('1 "0 22" 100.0 50.0 3.5') == ["1", '"0 22"', "100.0", "50.0", "3.5"]
    assert split_row('12\t"A 1"\t"x  y" 4') == ["12", '"A 1"', '"x  y"', "4"]
    assert unquote('"0 22"') == "0 22"


@pytest.mark.parametrize("line", [
    "", "   ", "1 2 3", '1 "A1" 2', '1 "" 2', 'x"y', '1 "A1', '"', '""',
    'a "b" "c"', '\t1\t"Z99"\t 0.5 \n', '1 "A1""B2" 3',
])
def test_without_a_quoted_space_it_is_str_split(line):
    assert split_row(line) == line.split()


def test_random_rows_without_a_quoted_space_split_as_before():
    rng = random.Random(4394)
    alphabet = ['"', " ", "\t", "A", "1", ".", "-", "e", "Z", "0"]
    n = 0
    for _ in range(20000):
        line = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 30)))
        # a run of complete quoted values with no whitespace inside them
        if any(re.search(r"\s", q) for q in re.findall(r'"[^"]*"', line)):
            continue
        assert split_row(line) == line.split(), repr(line)
        n += 1
    assert n > 1000


def _cgats_files():
    out = subprocess.run(["git", "ls-files", "*.ti1", "*.ti2", "*.ti3"], cwd=ROOT,
                         capture_output=True, text=True, encoding="utf-8",
                         check=False).stdout.split("\n")
    return [ROOT / f for f in out if f]


def test_every_data_row_of_every_chart_and_measurement_in_the_repo_splits_as_before():
    """The files the suite and the app ship (charts, measurements, references): every row,
    in every table, gives exactly the old fields."""
    files = _cgats_files()
    assert len(files) > 100
    rows = 0
    for f in files:
        text = f.read_text(encoding="utf-8", errors="replace")
        for block in re.findall(r"^BEGIN_DATA\s*$(.*?)^END_DATA", text, re.S | re.M):
            for ln in block.splitlines():
                if any(re.search(r"\s", q) for q in re.findall(r'"[^"]*"', ln)):
                    continue
                assert split_row(ln) == ln.split(), (f.name, ln)
                rows += 1
    assert rows > 10000


def test_the_table_reader_uses_the_same_rule():
    """workflow/i1io/table/reader.py keeps its own copy (it reaches ChromIQ only for the
    helper's path); the two must not drift."""
    from core import cgats_row
    from workflow.i1io.table import reader as rd
    assert rd._CGATS_FIELD.pattern == cgats_row._FIELD.pattern


@pytest.mark.parametrize("mod", ["workflow.profcheck_runner", "workflow.refine_plan"])
def test_profcheck_lines_keep_a_location_with_a_space(mod):
    """profcheck prints "[dE] <id> @ <loc>:" and the loc is the chart's, spaces and all."""
    import importlib
    m = importlib.import_module(mod)
    rx = m._PATCH_RE if hasattr(m, "_PATCH_RE") else m._ROW
    for line, loc in (("[1.234] 5 @ A1: 1 2 3", "A1"), ("[1.234] 5 @ 0 22: 1 2 3", "0 22"),
                      ("[0.5] 7: 1 2 3", None)):
        g = rx.search(line).groups()
        assert g[2] == loc, (mod, line, g)
    # a line without its own location never takes the next line's
    text = "[1.0] 5: a\n[2.0] 6 @ B2: b"
    assert [g.groups()[2] for g in re.finditer(rx.pattern, text, re.M)] == [None, "B2"]


# ---- the hand path: pairing a measurement with its chart by name ----------------------------

_TI2 = """CTI2

DESCRIPTOR "Argyll Calibration Target chart information 2"
COLOR_REP "RGB"

NUMBER_OF_FIELDS 8
BEGIN_DATA_FORMAT
SAMPLE_ID SAMPLE_LOC RGB_R RGB_G RGB_B XYZ_X XYZ_Y XYZ_Z
END_DATA_FORMAT

NUMBER_OF_SETS 3
BEGIN_DATA
1 "0 1" 100.00 0.00 0.00 41.2 21.3 1.9
2 "0 2" 0.00 100.00 0.00 35.8 71.5 11.9
3 "0 22" 0.00 0.00 100.00 18.0 7.2 95.0
END_DATA
"""

_TI3 = """CTI3

DESCRIPTOR "Argyll Calibration Target chart information 3"
COLOR_REP "LAB"

NUMBER_OF_FIELDS 5
BEGIN_DATA_FORMAT
SAMPLE_ID SAMPLE_LOC LAB_L LAB_A LAB_B
END_DATA_FORMAT

NUMBER_OF_SETS 3
BEGIN_DATA
3 "0 22" 30.1 70.2 -100.3
1 "0 1" 53.2 80.1 67.2
2 "0 2" 87.7 -86.2 83.2
END_DATA
"""


def test_a_hand_measurement_with_spaced_names_pairs_with_its_chart(tmp_path):
    from workflow import measurement_pairing as mp
    ti2, ti3 = tmp_path / "c.ti2", tmp_path / "c.ti3"
    ti2.write_text(_TI2, encoding="ascii")
    ti3.write_text(_TI3, encoding="ascii")
    assert mp.chart_locations(ti2) == ["0 1", "0 2", "0 22"]
    m = mp.match_by_name(ti3, ti2)
    assert m.ok and m.matched == 3, m
    assert mp.attach_device_values_from_chart(ti3, ti2) == 3
    text = ti3.read_text(encoding="ascii")
    body = text.split("\nBEGIN_DATA\n", 1)[1].split("\nEND_DATA", 1)[0].splitlines()
    rows = [split_row(r) for r in body]
    # the chart's order, each name whole, its own device values, the reading kept
    assert [r[1] for r in rows] == ['"0 1"', '"0 2"', '"0 22"']
    assert rows[2][2:5] == ["0.00", "0.00", "100.00"] and rows[2][5:] == ["30.1", "70.2", "-100.3"]


def test_the_measurement_report_reads_a_spaced_name_whole(tmp_path):
    from workflow.ti3_analysis import parse_ti3
    ti3 = tmp_path / "m.ti3"
    ti3.write_text(_TI3, encoding="ascii")
    d = parse_ti3(ti3)
    assert [loc.strip('"') for loc in d.sample_locs] == ["0 22", "0 1", "0 2"]
