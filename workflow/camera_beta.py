# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""THE ONE SWITCH FOR CAMERA PROFILES (Preferences > Beta, 4.3.108).

Basti, 2026-12-14: *"those options are the reason i would have preferred all
of this to be in one beta ... the dcp option should merge into this as well
because all of this touches the same tool"*. Until 4.3.107 there were three
Beta switches for Tools > Build profile with scanner or camera:

* "Frame for camera photos" (``camera_frame_beta``): the frame and centre
  cross in Create Chart, the light check, light fall-off and lens correction,
  and the lens database;
* "DCP camera profiles in the scanner and camera tool"
  (``dcp_profiles_beta``): raw photos read by ChromIQ, the DCP rows, Install
  DCP, the second and third light, Preferences > Paths > Raw photos;
* "Printer profile measured with a camera" (``camera_printer_beta``): the two
  camera entries of the Usage scenario list.

They are now ONE switch, ``camera_profiles_beta``, and every place that asked
one of the three asks this module (or :func:`stored_value` for the live
store). The three old modules' functions (`workflow.camera_frame.support`,
`workflow.camera_printer.support`, `workflow.dcp_profile.dcp_beta_on`) are
thin names for these, so it stays one switch.

MIGRATION (`core.settings.AppSettings._migrate_one_camera_beta`, schema 38):
the switch starts ON for a store where any of the three old keys was on, and
is not written at all otherwise (off = the default). The old keys are read
for that once and then left where they are; nothing reads them afterwards.

**Restart to apply**, like the other Betas: :func:`enabled` is read ONCE per
process (``main()`` latches it before the window is built). The DCP part
(`workflow.dcp_profile.dcp_beta_on`) answers from that same running value
once it is fixed, and from the settings it is given only before that.
"""

from __future__ import annotations

from typing import Any

#: The AppSettings key (``core.settings.DEFAULTS``: False).
SETTING = "camera_profiles_beta"

#: The keys it replaced (4.3.107 and before): read ONCE, by the schema 38
#: migration, and never again.
OLD_SETTINGS: "tuple[str, ...]" = (
    "camera_frame_beta", "dcp_profiles_beta", "camera_printer_beta")

_latched: "bool | None" = None
#: True once the running value was FIXED (``main()``'s latch, or a test or
#: driver setting it), not merely read lazily by :func:`enabled`.
_fixed = False


def stored_value(settings: Any) -> bool:
    """What Preferences holds now (it may differ from the running value)."""
    try:
        return bool(settings.get(SETTING, False))
    except Exception:  # noqa: BLE001 - a broken store means "off"
        return False


def latch_from(settings: Any) -> bool:
    """Fix the running value from *settings*. Called once by ``main()``."""
    global _latched, _fixed
    _latched = stored_value(settings)
    _fixed = True
    return _latched


def enabled() -> bool:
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
    global _latched, _fixed
    _latched = None if value is None else bool(value)
    _fixed = value is not None


def latched_value() -> "bool | None":
    """The running value as it is, without reading the store (tests use it
    to put things back as they found them)."""
    return _latched


def fixed_value() -> "bool | None":
    """The running value when it was fixed (by ``main()``, a test or a
    driver), else None. `workflow.dcp_profile.dcp_beta_on` answers from it,
    so that in the app the DCP part follows the restart like the rest."""
    return _latched if _fixed else None


def was_on_before(raw_values: "dict[str, Any]") -> bool:
    """The migration's rule: True when any of the three old keys holds an
    "on" value (a bool, or the "true" / "1" text a QSettings ini gives)."""
    for key in OLD_SETTINGS:
        raw = raw_values.get(key)
        if raw is True or str(raw).strip().lower() in ("true", "1", "yes"):
            return True
    return False
