"""4.3.138: an average of readings all taken with ``-F`` off can be continued
with ``-F`` still off.

Such a reading records M0 and that ChromIQ took it from the instrument's
normal mode (``MEASUREMENT_CONDITION_SOURCE "INSTRUMENT_DEFAULT"``, R4). The
step after ArgyllCMS's ``average`` wrote the condition again without its
source, the line went, and "Refine / resume" refused the averaged measurement
although nothing had been changed. A merge had the opposite fault: it kept
the FIRST file's line, whatever the others said.

The line stays only when every file records the same condition from the same
source; it is never invented.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent / "helpers"))
sys.path.insert(0, str(Path(__file__).parent))

from tests.argyll_env import argyll_tool, suite_bin
from workflow.measurement_condition import (CONDITION_SOURCE_KEYWORD as SOURCE,
                                            condition_fits_normal_mode,
                                            read_condition, read_header_keyword,
                                            record_condition)
from workflow.ti3_merge import (condition_check, merge_measurements,
                                merge_preconditioning,
                                settle_combined_condition)

DEFAULT = "INSTRUMENT_DEFAULT"
AVERAGE = argyll_tool("average")
needs_argyll = pytest.mark.skipif(
    not AVERAGE, reason="ArgyllCMS average not available")


def _ti3(path, cond=None, source=None, off=0.0):
    rows = "\n".join(f'{i} "A{i}" {i * 10}.0 {i * 5}.0 {i * 3}.0 '
                     f'{20 + i + off} {21 + i + off} {15 + i + off}'
                     for i in range(1, 7))
    path.write_text(
        'CTI3\n\nDESCRIPTOR "x"\nORIGINATOR "Argyll chartread"\n'
        'DEVICE_CLASS "OUTPUT"\nCOLOR_REP "iRGB_XYZ"\n'
        'TARGET_INSTRUMENT "GretagMacbeth i1 Pro"\n\nNUMBER_OF_FIELDS 8\n'
        'BEGIN_DATA_FORMAT\nSAMPLE_ID SAMPLE_LOC RGB_R RGB_G RGB_B '
        'XYZ_X XYZ_Y XYZ_Z\nEND_DATA_FORMAT\n\nNUMBER_OF_SETS 6\n'
        f'BEGIN_DATA\n{rows}\nEND_DATA\n', encoding="utf-8")
    if cond:
        record_condition(path, cond, source)
    return path


CASES = [
    # (condition, source) of each file; does the line stay?
    ([("M0", DEFAULT), ("M0", DEFAULT)], True),
    ([("M0", DEFAULT)] * 3, True),
    ([("M0", DEFAULT), ("M0", None)], False),     # one of them with -F M0
    ([("M0", None), ("M0", DEFAULT)], False),
    ([("M0", None), ("M0", None)], False),
    ([("M0", DEFAULT), (None, None)], False),     # one that names nothing
    ([(None, None), ("M0", DEFAULT)], False),
    ([("M0", DEFAULT), ("M0", "SOMETHING_ELSE")], False),
]


def _files(tmp_path, kinds):
    return [_ti3(tmp_path / f"read{n}.ti3", c, s, off=n / 10)
            for n, (c, s) in enumerate(kinds, 1)]


@needs_argyll
@pytest.mark.parametrize("median", [False, True])
@pytest.mark.parametrize("kinds,stays", CASES)
def test_an_average(tmp_path, kinds, stays, median):
    reads = _files(tmp_path, kinds)
    out = tmp_path / "average.ti3"
    subprocess.run([str(AVERAGE), *(["-e"] if median else []),
                    *map(str, reads), str(out)],
                   check=True, timeout=120, capture_output=True)
    data = out.read_bytes().split(b"BEGIN_DATA_FORMAT", 1)[1]
    settle_combined_condition(out, condition_check(reads), confirmed=True)
    assert condition_fits_normal_mode(out) is stays
    assert (read_header_keyword(out, SOURCE) == DEFAULT) is stays
    assert out.read_bytes().split(b"BEGIN_DATA_FORMAT", 1)[1] == data


def test_the_known_condition_of_a_confirmed_average_has_no_source(tmp_path):
    """M1 beside one that names nothing, "Average them": M1, and no source."""
    reads = _files(tmp_path, [("M1", None), (None, None)])
    out = _ti3(tmp_path / "out.ti3", "M1", DEFAULT)
    settle_combined_condition(out, condition_check(reads), confirmed=True)
    assert read_condition(out) == "M1"
    assert read_header_keyword(out, SOURCE) is None


@needs_argyll
@pytest.mark.parametrize("kinds,stays", CASES)
def test_a_merge_of_measurements(tmp_path, kinds, stays):
    files = _files(tmp_path, kinds)
    out = tmp_path / "merged.ti3"
    merge_measurements(files, out, suite_bin())
    assert (read_header_keyword(out, SOURCE) == DEFAULT) is stays


@needs_argyll
@pytest.mark.parametrize("kinds,stays", [c for c in CASES if len(c[0]) == 2])
def test_a_merge_with_the_measurement_before(tmp_path, kinds, stays):
    fresh, pre = _files(tmp_path, kinds)
    out = tmp_path / "merged.ti3"
    merge_preconditioning(fresh, pre, out, suite_bin())
    assert (read_header_keyword(out, SOURCE) == DEFAULT) is stays


def _rows(path):
    """{patch: its XYZ} of a measurement"""
    text = path.read_text(encoding="latin-1")
    names = text.split("BEGIN_DATA_FORMAT")[1].split("END_DATA_FORMAT")[0].split()
    out = {}
    for line in text.split("BEGIN_DATA\n")[1].split("END_DATA")[0].splitlines():
        r = dict(zip(names, line.split()))
        if r:
            out[r["SAMPLE_LOC"].strip('"')] = tuple(
                float(r[c]) for c in ("XYZ_X", "XYZ_Y", "XYZ_Z"))
    return out


def _read_and_save(base, replay, strips, args=()):
    """The real reading program (replay) reads *strips*; each is saved."""
    from replay_tools import ReplaySession
    from test_chartread_engine import _quit
    s = ReplaySession(base, replay, extra_args=list(args))
    for strip in strips:
        s.wait_event("strip_ready", strip=strip)
        n = s.event_index()
        s.send(cmd="swipe")
        s.wait_event("strip_read", after=n, strip=strip)
        s.wait_event("saved", after=n)
    _quit(s)


@needs_argyll
def test_an_averaged_measurement_goes_on_to_the_next_saved_strip(tmp_path):
    """Two reads of strips A and B, averaged, continued with -F off: strip C
    is read and saved beside the averaged ones, which stay as they are."""
    import shutil

    import test_calibrate_during_measurement_gui as G
    from replay_tools import HELPER, write_replay_script
    from test_4323_review_r2a import _resume_tab
    from ui.tabs.tab_measure import TabMeasure
    if not HELPER.exists():
        pytest.skip("chromiq-chartread helper not built")
    base, replay = G._chart(tmp_path)
    ti3 = base.with_suffix(".ti3")
    reads = []
    for n, noise in enumerate((0.2, 0.4), 1):
        write_replay_script(base.with_suffix(".ti2"), replay, noise=noise)
        _read_and_save(base, replay, "AB")
        record_condition(ti3, "M0", DEFAULT)
        reads.append(tmp_path / f"read{n}.ti3")
        shutil.move(ti3, reads[-1])
    subprocess.run([str(AVERAGE), *map(str, reads), str(ti3)],
                   check=True, timeout=120, capture_output=True)
    settle_combined_condition(ti3, condition_check(reads), confirmed=True)
    averaged = _rows(ti3)
    one, two = (_rows(r) for r in reads)
    assert {q[0] for q in averaged} == {"A", "B"}
    for q, v in averaged.items():
        assert v == pytest.approx([(a + b) / 2 for a, b in zip(one[q], two[q])],
                                  abs=2e-3)
    tab = _resume_tab(ti3, None)
    assert TabMeasure._blocked_by_a_differing_condition(tab) is False
    _read_and_save(base, replay, "C", ["-r"])
    now = _rows(ti3)
    assert {q[0] for q in now} == {"A", "B", "C"}
    for q, v in averaged.items():
        assert now[q] == pytest.approx(v, abs=2e-3), q
