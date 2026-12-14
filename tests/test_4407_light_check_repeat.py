# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""4.3.107: the light check said again after [DONE] keeps the "judged on the
sRGB scale" line of a TIFF with its own, non-sRGB profile (a Capture One
export), as the first check prints it (the 4.3.106 walkthrough, item 6;
Basti 2026-12-13, "fix this for the next release").

Untagged, sRGB-tagged and raw photos say exactly what 4.3.106 said, first
check and repeat: `tests/data/light_check_repeat_4406.json` is the repeat
4.3.106 printed for them, captured from the unchanged tree by driving the
same two window methods as here."""
from __future__ import annotations

import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tests.test_4405_review_fixes import _dialog            # noqa: E402
from tests.test_4406_capture_one_light_check_and_help import (  # noqa: E402
    _c1_like_profile, _curv, _matrix_profile, _srgb_table, _tiff)
from workflow import fall_off                                # noqa: E402
from workflow import measurement_messages as mm              # noqa: E402
from workflow.camera_frame import support as cf              # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
BASELINE = json.loads((ROOT / "tests/data/light_check_repeat_4406.json")
                      .read_text(encoding="utf-8"))
REPEAT_HEAD = "Light check, page 1 (said again from further up):"


@pytest.fixture
def frame_beta():
    cf.set_enabled_for_this_process(True)
    yield
    cf.set_enabled_for_this_process(None)


def _curve(which, tmp_path):
    return {
        "untagged": lambda: fall_off.tone_curve_of(
            _tiff(tmp_path / "u.tif", None)),
        "srgb": lambda: fall_off.tone_curve_of(_tiff(
            tmp_path / "s.tif",
            _matrix_profile("sRGB test", _curv(table=_srgb_table())))),
        "raw": lambda: True,
        "c1": lambda: fall_off.tone_curve_of(
            _tiff(tmp_path / "c.tif", _c1_like_profile())),
    }[which]()


def _check_and_repeat(qapp, tmp_path, curve, white, grey):
    """The window's own light check on a framed page, then its repeat."""
    d = _dialog(tmp_path)
    try:
        frame, patches, ids, rgb = [], [], [], []
        for i in range(24):
            loc = f"A{i + 1}"
            colour = ("white", "black", "grey")[i % 3]
            frame.append({"loc": loc, "colour": colour, "page": 0})
            patches.append({"loc": loc, "page": 0, "x": float(i % 6) * 10,
                            "y": float(i // 6) * 10, "w": 5.0, "h": 5.0})
            v = {"white": white, "black": 20, "grey": grey}[colour] / 2.55
            ids.append(loc)
            rgb.append((v, v, v))
        d._layout = {"edge_frame": {"mode": "measured", "patches": frame},
                     "patches": patches}
        d._job_is_linear = lambda job: curve is True
        d._job_curve = lambda job: curve
        d._light_verdicts = []
        d._log.clear()
        d._report_light_evenness({"kind": "scanin", "page": 1}, None,
                                 SimpleNamespace(ids=ids, scan_rgb=rgb))
        first = d._log.toPlainText()
        d._log.clear()
        d._say_light_again()
        return first, d._log.toPlainText()
    finally:
        d.deleteLater()


@pytest.mark.parametrize("white,grey", [(245, 123), (230, 110)])
def test_the_repeat_keeps_the_srgb_scale_line(qapp, tmp_path, frame_beta,
                                              white, grey):
    first, repeat = _check_and_repeat(qapp, tmp_path, _curve("c1", tmp_path),
                                      white, grey)
    head = mm._SCAN_LIGHT_CONVERTED.split("{profile}")[0]
    said = [ln for ln in first.splitlines() if ln.startswith(head)]
    assert len(said) == 1
    lines = repeat.splitlines()
    assert lines[0] == REPEAT_HEAD
    # right under the heading, as in the first check right after the whites
    # and blacks, and word for word the same
    assert lines[1] == said[0]
    # the rest of the repeat is the first check without its two number lines
    assert lines[1:] == first.splitlines()[2:]


@pytest.mark.parametrize("which", ["untagged", "srgb", "raw"])
@pytest.mark.parametrize("white,grey", [(245, 123), (230, 110)])
def test_untagged_srgb_and_raw_repeat_byte_identical(qapp, tmp_path,
                                                     frame_beta, which,
                                                     white, grey):
    first, repeat = _check_and_repeat(qapp, tmp_path,
                                      _curve(which, tmp_path), white, grey)
    assert repeat == BASELINE[f"{which}-{white}"]
    assert "carries its own colour profile" not in first + repeat
