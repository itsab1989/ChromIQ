# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""THE ONE SWITCH FOR A PRINTER PROFILE MEASURED WITH A CAMERA (Preferences >
Beta, 4.3.107).

Basti, 2026-12-13: *"will be part of the next update if you agree that it is
worth trying. same care as always"*. The pattern is
:mod:`workflow.camera_frame.support`.

With the switch ON, and only then, the scanner and camera window's "Usage
scenario" list gets two more entries, below the three it always had:

* "A profile for my camera, so it can stand in for a measuring instrument";
* "A profile for my printer, measured with this camera".

Inside those two entries, and only there, the window reads raw photos and
offers the light fall-off and lens rows, even while the DCP and the frame for
camera photos Betas are off (DESIGN §1a, §8). Outside them those rows appear
under their own switches, exactly as before.

**Restart to apply**, like the other Betas: the value is read ONCE per process
(``main()`` latches it before the window is built). With the switch off,
nothing of this feature is built or read.
"""

from __future__ import annotations

from typing import Any

#: The AppSettings key (``core.settings.DEFAULTS``: False).
SETTING = "camera_printer_beta"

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


def camera_printer_enabled() -> bool:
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
