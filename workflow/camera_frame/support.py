# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""THE ONE SWITCH FOR THE FRAME FOR CAMERA PHOTOS (Preferences > Beta, #223).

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
* ``"thin"``: black bars round the patch area, in the margin, with paper
  between them; no patch is used and no instrument measures them;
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

from typing import Any

#: The AppSettings key (``core.settings.DEFAULTS``: False).
SETTING = "camera_frame_beta"

_latched: "bool | None" = None


def stored_value(settings: Any) -> bool:
    """What Preferences holds now (it may differ from the running value)."""
    try:
        return bool(settings.get(SETTING, False))
    except Exception:  # noqa: BLE001 - a broken store means "off"
        return False


def latch_from(settings: Any) -> bool:
    """Fix the running value from *settings*. Called once by ``main()``."""
    global _latched
    _latched = stored_value(settings)
    return _latched


def camera_frame_enabled() -> bool:
    """True when the Beta is on for THIS run of ChromIQ (read once)."""
    global _latched
    if _latched is None:
        try:
            from core.settings import AppSettings
            _latched = stored_value(AppSettings())
        except Exception:  # noqa: BLE001
            _latched = False
    return _latched


def set_enabled_for_this_process(value: "bool | None") -> None:
    """Tests and drivers only: set the running value (None = read again)."""
    global _latched
    _latched = None if value is None else bool(value)


class EdgeFrameBetaOff(ValueError):
    """A chart with a frame for camera photos, drawn while the Beta is off:
    refused, never drawn without its frame."""
