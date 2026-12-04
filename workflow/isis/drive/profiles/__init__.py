# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""i1iSis models. NEVER A REFUSAL for a model or a firmware (Basti,
2026-12-04: "dont limit it to this exact device and firmware").

A model with its own profile uses it. Any other i1iSis uses the closest
profile, with its sheet width from what the person says (the standard
i1iSis takes narrower sheets than the XL), and the session says plainly that
this is a first try on that model and asks for the app log. Firmware is
read and logged, never compared to refuse anything.
"""
from __future__ import annotations

from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Profile:
    key: str
    name: str
    usb_pids: tuple
    id_code: str
    recorded_firmware: tuple
    max_sheet_w_mm: float
    x_per_mm: float
    y_per_mm: float
    home_left_of_paper_mm: float
    lamp_level: int
    s_t: int
    recorded: bool          # driven in a recording; False: a first try


@dataclass(frozen=True)
class Choice:
    profile: Profile
    first_try: bool         # model or firmware never recorded
    why: str                # for the log


def profiles() -> "list[Profile]":
    from .isis_xl import PROFILE as XL
    return [XL]


def choose_profile(usb_pid: "int | None", id_code: str, firmware: str,
                   sheet_w_mm: "float | None" = None) -> Choice:
    """The profile for this device. Never raises for a model or firmware.
    *sheet_w_mm*: the widest sheet the person says the model takes, for a
    model without a profile (None: the closest profile's own width)."""
    for p in profiles():
        if usb_pid in p.usb_pids:
            fw_new = firmware not in p.recorded_firmware
            return Choice(p, fw_new,
                          f"{p.name} by its USB id; firmware {firmware}"
                          + (" (first try on this firmware)" if fw_new
                             else " (as recorded)"))
    closest = profiles()[0]
    width = closest.max_sheet_w_mm
    if sheet_w_mm:
        width = min(float(sheet_w_mm), closest.max_sheet_w_mm)
    p = replace(closest, key=f"closest:{closest.key}",
                name=f"i1iSis (USB id {usb_pid or 0:04x})",
                max_sheet_w_mm=width, recorded=False)
    return Choice(p, True, f"no profile for USB id {usb_pid or 0:04x} "
                  f"(answer code {id_code}, firmware {firmware}); using the "
                  f"{closest.name} profile with sheets up to {width:g} mm "
                  "as a first try")
