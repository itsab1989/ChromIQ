"""4.3.133: an i1Pro 2 dual scan shows the ready light after its calibration.

A tester's log, three times: the pulse of ArgyllCMS's calibration, 7 ms later
the light off (the dual calibration reads the white tile once more, with the
UV LED), then nothing until the first strip. The Measure log had promised a
softly pulsing white. A single scan ends its calibration with the pulse.

The REAL helper through the REAL vendored driver on the fake USB layer
(native/chartread_helper/tests/dual_strip_wire_test.c). Nothing here touches
an instrument, and nobody has tried it on one yet.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

from tests.test_4430_red_at_once import LIGHTS, run
from tests.test_dual_strip_stop_in_the_wait import LAMP_OK, build, make_chart

ROOT = Path(__file__).resolve().parent.parent
PULSE = ["CTL d6 00000902", "WR 03 2306 bytes a3422646626c1117"]
OFF_SLOW = ["CTL d6 00000012", "WR 03 000000010000000a00000002003640000001"]

pytestmark = pytest.mark.skipif(sys.platform == "win32",
                                reason="the fake-USB helper test is built on macOS and Linux")


@pytest.fixture(scope="module")
def exe(tmp_path_factory) -> Path:
    return build(tmp_path_factory)


@pytest.fixture(scope="module")
def chart(tmp_path_factory) -> Path:
    return make_chart(tmp_path_factory.mktemp("chart"))


def _sent(r):
    return [(t, w) for t, w in r.wire if w.split()[0] in ("CTL", "WR")]


@pytest.mark.parametrize("flags", [LIGHTS, ["--i1pro2-lights"]])
def test_the_calibration_ends_with_the_ready_light(exe, chart, tmp_path, flags):
    r = run(exe, chart, tmp_path / "r", [[(1.4, "press")]], flags, LAMP_OK)
    assert r.code == 0 and "WEDGED" not in r.lines
    sent = _sent(r)
    end = next(i for i, (_t, w) in enumerate(sent) if w == "CTL d8 in4")
    words = [w for _t, w in sent]
    # exactly the two transfers of ArgyllCMS's own ready light, once
    assert words[end + 1:end + 3] == PULSE
    assert words[end + 3].startswith("CTL d4"), "nothing else before the trigger"
    # RULE B: the first strip's trigger waits the quiet time after the light,
    # although the button was pressed 0.3 s after it
    assert sent[end + 3][0] - sent[end + 2][0] >= 2.05
    kinds = [e.get("sent") or e["event"] for _t, e in r.events
             if e.get("event") in ("lights", "dual_calibration", "strip_ready")]
    assert kinds.index("dual_calibration") > kinds.index("pulse")
    before = kinds[:kinds.index("strip_ready")]
    assert [k for k in before if k in ("pulse", "off_slow")][-1] == "pulse"


def test_a_calibration_asked_for_between_strips_ends_with_it_too(exe, chart, tmp_path):
    r = run(exe, chart, tmp_path / "r",
            [[(0.2, {"cmd": "calibrate"}), (1.4, "press")]], LIGHTS, LAMP_OK)
    assert r.code == 0 and len(r.kinds("dual_calibration")) == 2
    words = [w for _t, w in _sent(r)]
    # each calibration: a pulse, off for the tile, and the pulse again
    assert words.count(PULSE[1]) == 4
    assert "WEDGED" not in r.lines


def test_without_the_lights_option_nothing_is_sent(exe, chart, tmp_path):
    r = run(exe, chart, tmp_path / "r", [[(1.4, "press")]], [], LAMP_OK)
    assert r.code == 0
    assert not [w for _t, w in _sent(r) if w.startswith(("CTL d6", "WR 03"))]


def test_a_failed_tile_reading_sends_nothing_more():
    src = (ROOT / "native" / "chartread_helper" / "chromiq_dualdev.c").read_text(encoding="utf-8")
    assert "\tif (ev == 0)\n\t\ti1pro2_cq_lights_ready(p);\n" in src
    assert src.count("i1pro2_cq_lights_ready(") == 1
