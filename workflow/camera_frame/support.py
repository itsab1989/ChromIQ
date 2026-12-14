# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""THE ONE SWITCH FOR THE FRAME FOR CAMERA PHOTOS (Preferences > Beta, #223).

Since 4.3.108 this is a part of the one camera switch, Preferences >
Beta > "Camera profiles" (`workflow.camera_beta`); the functions below are
that switch's.

Asked for by a person who photographs printed charts to make camera profiles
(issue #223): white and black patches round the patch area, as a
ColorChecker SG has, so that the light can be checked across the sheet.
Basti, 2026-12-11: *"i would like to have the frame thing built as a beta
option with the usual workflow"*, and the same day: *"with the beta off
everything stays as it is. but the frame should work for all instruments and
chart types even the ones currently in beta as well"*.

With this switch ON, and only then, Create Chart > Manual (with the ChromIQ
layout engine) shows the group "Camera and scanner targets" with one row,
"Frame for camera photos", whose values are
:data:`workflow.layout_engine.edge_frame.MODES`:

* ``"off"`` (the default): the chart is built exactly as without the option;
* ``"measured"``: the outer patches of every page become white and black, alternating
  patches in fixed places, measured with the rest; only the inside is
  shuffled.
* ``"greys"``: the same places, white, black and a middle grey in turn
  (`edge_frame.GREYS`).

The value lives in the layout recipe (``LayoutRecipe.edge_frame``), so it is
kept by Save as Defaults, presets and per target like every layout option, and
it is written ONLY when it is not ``"off"``: every chart, preset, default and
saved file made with the switch off is byte for byte what it was.

**Restart to apply**, like the other Betas: the value is read ONCE per process
(``main()`` latches it before the window is built).

**A chart made with it, drawn again while it is off**, is refused with words
that name the option (:class:`EdgeFrameBetaOff`), never drawn without its
frame: a frame left out silently would be a different chart from the printed
one.
"""

from __future__ import annotations

# 4.3.108: ONE switch for every camera Beta (`workflow.camera_beta`,
# Basti 2026-12-14). These names stay so that every caller keeps
# asking the same question; they all answer from that one switch.
from workflow.camera_beta import (  # noqa: E402,F401
    SETTING, stored_value, latch_from, set_enabled_for_this_process,
    latched_value, fixed_value)
from workflow.camera_beta import enabled as camera_frame_enabled  # noqa: E402,F401


class EdgeFrameBetaOff(ValueError):
    """A chart with a frame for camera photos, drawn while the Beta is off:
    refused, never drawn without its frame."""
