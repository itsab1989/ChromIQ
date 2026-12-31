"""Windows-only: enumerate connected ArgyllCMS-compatible USB devices and
install the libusb-win32 driver via wdi-simple (libwdi).

The names in this module still say WinUSB — `has_winusb`, `install_winusb` —
and they are wrong. What is installed, and the only thing ArgyllCMS can read an
instrument through, is libusb-win32. See `ARGYLL_USB_SERVICE`. The names are
left alone deliberately: three branches are live in this file and a rename
would collide with all of them."""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os
import sys
import time
from enum import Enum
from pathlib import Path
from typing import NamedTuple

from core.logger import get_logger
from core.resource_path import resource_path

log = get_logger(__name__)

# VID/PID → display name for every instrument that needs ArgyllCMS's WinUSB /
# libusb0 driver. This table mirrors the *active* device lines in the
# usb/ArgyllCMS.inf shipped with ArgyllCMS 3.5.0, without the ones that need no
# such driver (`HID_COLORIMETERS`) and without 04D8:FE17 (HCFR V4.0), which the
# inf names but no source file of ArgyllCMS 3.5.0 knows: it could not be read
# with any driver.
# VID/PID are lower-case hex to match enumerate_connected(), which lower-cases
# what it reads from the registry.
#
# Deliberately NOT included:
#   • Devices the inf comments out: 0765:5020 (Eye-One Display 3) and
#     0765:600A (D123).
#   • HID colorimeters Argyll reads without libusb (i1 Display Pro, ColorMunki
#     Display, etc.) — they must stay on their HID driver, so prompting to
#     install WinUSB for them would break them.
#
# i1 Pro family note: the i1 Pro and i1 Pro 2 share GretagMacbeth 0971:2000
# ("Eye-One Pro"); the i1 Pro 3 and i1 Pro 3+ share X-Rite 0765:6009
# ("i1 Pro3"). One mapping covers each pair — the inf has no separate i1 Pro 2
# or i1 Pro 3+ line.
KNOWN_COLORIMETERS: dict[tuple[str, str], str] = {
    # --- Gretag Macbeth / X-Rite spectrophotometers (VID 0971) ---
    ("0971", "2000"): "GretagMacbeth i1 Pro / i1 Pro 2",
    ("0971", "2001"): "GretagMacbeth Eye-One Monitor",
    ("0971", "2003"): "GretagMacbeth Eye-One Display 2",
    ("0971", "2007"): "X-Rite ColorMunki Photo/Design",
    # --- X-Rite (VID 0765) ---
    ("0765", "6009"): "X-Rite i1 Pro 3 / i1 Pro 3+",
    ("0765", "6008"): "X-Rite i1 Studio",
    ("0765", "6003"): "X-Rite ColorMunki Smile",
    ("0765", "d020"): "X-Rite DTP20 (Pulse)",
    ("0765", "d092"): "X-Rite DTP92Q",
    ("0765", "d094"): "X-Rite DTP94",
    # --- Datacolor / ColorVision (VID 085C) ---
    ("085c", "0100"): "Datacolor Spyder 1",
    ("085c", "0200"): "Datacolor Spyder 2",
    ("085c", "0300"): "Datacolor Spyder 3",
    ("085c", "0400"): "Datacolor Spyder 4",
    ("085c", "0500"): "Datacolor Spyder 5",
    ("085c", "0a00"): "Datacolor SpyderX",
    ("085c", "0a0a"): "Datacolor SpyderX2",
    ("085c", "0a0b"): "Datacolor Spyder 2024",
    # --- Sequel Imaging (VID 0670) ---
    ("0670", "0001"): "Eye-One Display 1",
    # --- HCFR Association (VID 04DB) ---
    ("04db", "005b"): "HCFR Colorimeter V3.1",
    # --- Image Engineering (VID 2457) ---
    ("2457", "4000"): "Image Engineering EX1",
}

#: IN THE INF, AND STILL NOT OFFERED (4.3.144): ArgyllCMS reads these through Windows' own HID
#: driver, which every Windows has, so they need no driver and are not listed for one. Known by
#: name all the same, for the app log and so that none is ever taken for an i1iSis.
HID_COLORIMETERS: dict[tuple[str, str], str] = {
    ("0971", "2005"): "GretagMacbeth Huey",
    ("0765", "5001"): "X-Rite Huey (HueyL)",
    ("0765", "5010"): "X-Rite Huey (HueyL)",
    ("273f", "1004"): "Hughski ColorHug 2",
    ("273f", "1001"): "Hughski ColorHug",
    ("04d8", "f8da"): "Hughski ColorHug",
}


# INSTRUMENTS THAT MUST NEVER BE GIVEN WinUSB — a third class, kept in its own
# table so no existing code path can hand one to install_winusb by accident.
#
# The CR30 (#159) does not speak USB directly: it is behind a CH340 USB-to-
# serial bridge and ChromIQ reaches it as a COM port through pyserial. Replacing
# its vendor serial driver with WinUSB does not "install a driver" — it DESTROYS
# the COM port, and the instrument goes dark in ChromIQ and in every other
# serial application until someone rolls the driver back by hand in Device
# Manager.
#
# This is the same reasoning as the HID exclusion above, with a worse outcome:
# a HID colorimeter given WinUSB stops working; a serial one stops existing.
#
# ⚠ 1a86:7523 is the generic CH340 chip and sits inside millions of unrelated
# serial devices — Arduinos, cheap adapters, lab gear. Its presence NEVER means
# "a CR30 is attached". Identification stays behavioural (open the port and ask
# the device what it is), which is why nothing here may auto-install anything.
# ⚠ THE WHOLE CH34x FAMILY, NOT JUST THE CR30's CHIP. Read from WCH's own
# CH341SER.INF (4.0.2026.02) as installed on Windows, [ControlFlags]:
#
#     ExcludeFromSelect = USB\VID_1A86&PID_7523
#     ExcludeFromSelect = USB\VID_1A86&PID_5523
#     ExcludeFromSelect = USB\VID_1A86&PID_7522
#     ExcludeFromSelect = USB\VID_1A86&PID_E523
#     ExcludeFromSelect = USB\VID_4348&PID_5523
#     ExcludeFromSelect = USB\VID_4348&PID_5523&REV_0250   <- same chip, REV-qualified
#
# Six hardware IDs, FIVE distinct VID/PID pairs. This table used to hold one of
# them, so `is_vendor_serial()` said False for four serial bridges that WinUSB
# would destroy exactly as thoroughly as it destroys the CR30's. That was
# harmless only for as long as nothing else consumed the list; `core.ch34x_driver`
# now derives CH34X_IDS from it, so the set that decides "offer driver help for
# this adapter" and the set that decides "never give this adapter WinUSB" are
# literally the same object and cannot drift apart.
VENDOR_SERIAL_DEVICES: dict[tuple[str, str], str] = {
    ("1a86", "7523"): "USB-serial bridge (CH340) — used by the CR30",
    ("1a86", "5523"): "USB-serial bridge (CH341A)",
    ("1a86", "7522"): "USB-serial bridge (CH340K)",
    ("1a86", "e523"): "USB-serial bridge (CH330)",
    ("4348", "5523"): "USB-serial bridge (CH341)",
}


def is_vendor_serial(vid: str, pid: str) -> bool:
    """Would WinUSB break this device rather than drive it?"""
    return (str(vid).lower(), str(pid).lower()) in VENDOR_SERIAL_DEVICES


#: The one Windows service name that means ArgyllCMS can open the instrument.
#:
#: NOT A LIST, AND IT USED TO BE ONE. `("winusb", "libusb0")` was accepted here
#: for as long as this file has existed, which made a WinUSB-bound instrument
#: report "driver installed ✓" while `spotread` printed `** No ports found **`
#: — a closed loop with no way out from inside the app, and ChromIQ's own Zadig
#: instructions walked users into it by telling them to choose WinUSB.
#:
#: Argyll reaches a USB instrument on Windows by opening the kernel device
#: object `\\.\libusb0-%04d`. Measured on `spotread.exe` (Argyll 3.5.0): that
#: format string is the ONLY device path in the binary, it imports no
#: `WinUsb_*` symbol at all, and it does not link `libusb0.dll` either — so a
#: user-mode compatibility shim cannot stand in for the driver. Only
#: libusb-win32's `libusb0.sys` creates that object. `usb/ArgyllCMS.inf` binds
#: `AddService = libusb0` for all 28 devices Argyll supports, and Argyll's own
#: changelog dates the switch at V1.5.0 (2013): "No longer using libusb for USB
#: access… MSWin uses the libusb-win32 kernel driver."
#:
#: `libusbk` IS DELIBERATELY NOT HERE EITHER. Zadig offers it and users pick it,
#: and its `libusb0.dll` shim makes it look interchangeable — but that shim is
#: user-mode API emulation, and Argyll neither links it nor enumerates a device
#: interface: it calls `CreateFile` on the name and then issues
#: `LIBUSB_IOCTL_*` codes to whatever answers. Nothing in this project has
#: measured `libusbK.sys` creating `\\.\libusb0-NNNN`, so accepting it would be
#: asserting a compatibility claim nobody here has tested, in order to withhold
#: help from a user whose instrument may well be dark. Argyll installs libusb0
#: and nothing else; so does ChromIQ, and so this accepts libusb0 and nothing
#: else.
ARGYLL_USB_SERVICE = "libusb0"


class UsbDevice(NamedTuple):
    vid: str        # 4-char hex, lower-case, no 0x prefix
    pid: str
    name: str
    # True only if libusb-win32 (`libusb0`) is bound — the one driver ArgyllCMS
    # can read an instrument through. The NAME is a leftover; see
    # ARGYLL_USB_SERVICE above for why WinUSB is not enough.
    has_winusb: bool


# ---- THE i1iO TABLE: listed like an instrument behind the Beta (owner's ruling, 2026-11-18) -----
#
# On Windows the X-Rite i1iO 2 table (USB 0971:2004) is reached the same way ArgyllCMS reaches an
# instrument: through libusb-win32's kernel driver (libusb0.sys), which this installer binds.
# Owner, 2026-11-18, overruling the 4.3.45 rule that kept the table out of the driver window:
# "the same issue exists with any other xrite instrument that is held by argylls driver. so
# nothing special here and it should be allowed to install it and the app shall help with it."
# So, with the Beta "X-Rite i1iO support" on (the CALLER decides: `include_table=True`), the
# table is listed in the Instrument drivers window exactly like an instrument, with the same
# Install Driver button, the same certificate disclosure and the same permission prompt. The i1Pro
# 2 in the table's arm is its own USB device (0971:2000, in KNOWN_COLORIMETERS) and keeps its own
# entry.
#
# It stays out of KNOWN_COLORIMETERS, deliberately: Beta off = the window is exactly as before,
# and the guard below still refuses a table device that does not carry the person's choice. The
# window attaches that choice (`table_device_for(ExplicitTableChoice(...))`) only after the person
# pressed its install button, which is the same explicit choice an instrument gets.
# UNTESTED ON REAL WINDOWS HARDWARE WITH A TABLE.
TABLE_DEVICE: "dict[tuple[str, str], str]" = {("0971", "2004"): "X-Rite i1iO 2 table"}

#: the table's driver states, as `table_driver_state` names them
TABLE_DRIVER_NONE = "none"                  # no driver bound (or the table never seen)
TABLE_DRIVER_LIBUSB0 = "libusb0"            # libusb-win32: the job can open it ("driver installed")
TABLE_DRIVER_VENDOR = "vendor_driver"       # X-Rite's or any other driver (i1Profiler's way)
TABLE_DRIVER_CANNOT_TELL = "cannot_tell"    # not Windows, or the registry could not be read

#: the words a person confirms to choose the table's driver (the later window's own text decides
#: what is shown; this is the token the code checks)
TABLE_CHOICE_WORDS = "install the libusb-win32 driver for my i1iO table"


class ExplicitTableChoice:
    """The person's explicit choice to give the TABLE the libusb-win32 driver. Built only with
    the exact words above, and only by the Instrument drivers window after the person pressed its
    install button with the table listed (`ui/dialogs/settings_dialog.py::_show_usb_installer`);
    nothing in ChromIQ builds one by itself."""

    def __init__(self, words: str):
        if words != TABLE_CHOICE_WORDS:
            raise ValueError("not the explicit choice for the table's driver")
        self.words = words


class TableUsbDevice(UsbDevice):
    """The table as an install target: only from `table_device_for`, which attaches the
    person's choice to it (`choice`). Built any other way it carries none, and `install_winusb`
    refuses it (review of step 6: the guard checks the CHOICE, not just the type)."""


def _choice_holds(device) -> bool:
    choice = getattr(device, "choice", None)
    return (isinstance(choice, ExplicitTableChoice) and choice.words == TABLE_CHOICE_WORDS
            and getattr(choice, "for_device", None) == (device.vid, device.pid)
            and (device.vid, device.pid) in TABLE_DEVICE)


def table_device_for(choice: ExplicitTableChoice, listed=None) -> "UsbDevice":
    """The table as an install target, carrying the person's *choice*. *listed* is the table
    the window listed: its own (vid, pid) is used, after checking that it IS a table (review
    446, note: with a second table id in TABLE_DEVICE, the first entry would be the wrong
    device). Without *listed*, the one table id there is."""
    if not isinstance(choice, ExplicitTableChoice) or choice.words != TABLE_CHOICE_WORDS:
        raise ValueError("the table's driver needs the person's explicit choice")
    if listed is not None:
        vid, pid = str(listed.vid).lower(), str(listed.pid).lower()
        if (vid, pid) not in TABLE_DEVICE:
            raise ValueError("the table's driver is only for the table")
        name = TABLE_DEVICE[(vid, pid)]
    else:
        (vid, pid), name = next(iter(TABLE_DEVICE.items()))
    device = TableUsbDevice(vid=vid, pid=pid, name=name, has_winusb=False)
    choice.for_device = (vid, pid)
    device.choice = choice
    return device


def is_table(vid: str, pid: str) -> bool:
    return (str(vid).lower(), str(pid).lower()) in TABLE_DEVICE


def table_driver_can_help() -> bool:
    """Whether installing the driver for the table can let THIS ChromIQ drive it on this computer.

    False only for an x64 ChromIQ under emulation on a Windows for ARM computer: that process
    cannot load the ARM64 libusb0.dll the driver package puts into System32 (measured
    2026-11-18). The ARM64 build on the same computer can (the owner, 2026-11-18: "many modern
    pcs use arm processors so this should work for them"): it lists the devices through
    cfgmgr32 and opens the table through that libusb0.dll, so it needs no libusb-1.0. Read only."""
    try:
        from core.usb_library import table_drive_impossible_here
        return not table_drive_impossible_here()
    except Exception:      # noqa: BLE001 - cannot tell: offer it, as for an instrument
        return True


def table_driver_state(entries: "list[tuple[str, list[tuple[str, str]]]] | None",
                       present_instances: "set[str] | None") -> "tuple[str, dict]":
    """The table's driver right now, from the registry's ``Enum\\USB`` entries (as
    `_registry_usb_entries` reads them) and cfgmgr32's present instances (None: could not ask).
    Pure: tested on every system. Never the serial number: instance keys are not returned."""
    return _driver_state_of(entries, present_instances, is_table)


def _driver_state_of(entries, present_instances, matches) -> "tuple[str, dict]":
    """`table_driver_state` for the devices *matches(vid, pid)* names (the table, the i1iSis):
    one reading, so the two can never drift apart."""
    if entries is None:
        return TABLE_DRIVER_CANNOT_TELL, {"why": "the registry could not be read"}
    services = []
    seen = False
    for combo, instances in entries:
        parts = combo.upper().split("&")
        if len(parts) < 2 or not matches(parts[0].replace("VID_", ""),
                                         parts[1].replace("PID_", "")):
            continue
        seen = True
        live = instances
        if present_instances is not None:
            live = [pair for pair in instances
                    if _instance_id(combo, pair[0]) in present_instances]
            pair_ids = (parts[0].replace("VID_", "").lower(),
                        parts[1].replace("PID_", "").lower())
            if not live and any(usb_ids_in_instance(one) == pair_ids
                                for one in present_instances):
                # review WIN2, N8: cfgmgr32 says the table's vid:pid IS here but no instance
                # id matched: presence is not in doubt (as in `attached_devices`), so the
                # remembered instances speak, and "not connected" is never said of it
                live = instances
        services += [str(svc).strip().lower() for _, svc in live]
    if not seen or not services:
        return TABLE_DRIVER_NONE, {"seen": seen, "present": bool(services)}
    if all(s == ARGYLL_USB_SERVICE for s in services):
        return TABLE_DRIVER_LIBUSB0, {"service": ARGYLL_USB_SERVICE}
    named = sorted({s for s in services if s})
    if not named:
        return TABLE_DRIVER_NONE, {"seen": True}
    # a mixture (one instance libusb0, another not) is not "installed": the live one decides
    return TABLE_DRIVER_VENDOR, {"services": [s for s in named if s != ARGYLL_USB_SERVICE]
                                 or named}


def table_driver_state_now() -> "tuple[str, dict]":
    """`table_driver_state` on this computer (Windows only; read only)."""
    if sys.platform != "win32":
        return TABLE_DRIVER_CANNOT_TELL, {"why": "not Windows"}
    try:
        return table_driver_state(_registry_usb_entries(), present_usb_instance_ids())
    except Exception as exc:      # noqa: BLE001 - read only: cannot tell
        return TABLE_DRIVER_CANNOT_TELL, {"why": type(exc).__name__}


# ---- THE i1iSis: listed like the i1iO table, behind its drive sub-option (Basti, 2026-12-05) ---
#
# 4.3.92's "Measure with the i1iSis from ChromIQ (first try)" opens the i1iSis exactly as the i1iO
# table is opened (`workflow/isis/drive/transport.py::open_isis` through
# `core.usb_library.table_backend`): on Windows through libusb-win32 (libusb0). Basti, 2026-12-05:
# "isnt it mostly the same as for the other devices? then add this". So, with that sub-option on
# (the CALLER decides: `include_isis=True`), the i1iSis is listed in the Instrument drivers window
# as the table is: a section and a button of its own, the same certificate disclosure and
# permission prompt, never part of the instruments' install, and the guard in `install_winusb`
# refuses an i1iSis device that does not carry the person's choice. Sub-option off: the window is
# exactly as before. Every id the drive's profiles know is listed (the family rule: never refuse
# a model; `tests/isis_drive/test_isis_windows_driver.py` keeps this in step with
# `workflow.isis.drive.profiles`). AN i1iSis MODEL WITH AN ID NO PROFILE KNOWS (review of 4.3.93,
# M2, the coordinator's option (a)): with the sub-option on, an X-Rite device (vendor 0971 or
# 0765) that is NOT a known non-i1iSis instrument is listed too, as "possibly an i1iSis (model not
# known yet)" (`possible_isis`), and is installable only after the person confirmed that it is
# their i1iSis (`ExplicitIsisChoice(..., model_confirmed=True)`); the same guard, button and
# disclosure. UNTESTED ON REAL WINDOWS HARDWARE WITH AN i1iSis.
ISIS_DEVICE: "dict[tuple[str, str], str]" = {("0971", "2006"): "X-Rite i1iSis XL"}

#: X-Rite's two USB vendor ids (0971 the older GretagMacbeth one the i1iSis XL uses, 0765 the
#: newer X-Rite one, e.g. the i1Pro 3): an i1iSis model ChromIQ does not know may carry either
ISIS_VENDOR_IDS = ("0971", "0765")

#: Windows services that an i1iSis never has (its one interface is vendor class): a device
#: driven by one of them is a keyboard-like (HID), a storage, an audio or video device, or the
#: parent of a composite device, and is never offered as a possible i1iSis
NOT_AN_ISIS_SERVICES = frozenset({"hidusb", "usbccgp", "usbstor", "usbaudio", "usbvideo",
                                  "wudfrd"})


def _known_not_isis() -> "set[tuple[str, str]]":
    """Every X-Rite (vid, pid) known NOT to be an i1iSis: the instruments of the Instrument
    drivers window (`KNOWN_COLORIMETERS`), the i1iO table, and every X-Rite id ArgyllCMS knows
    (`core.argyll_instruments.ARGYLL_USB_IDS`, the list the drive itself excludes,
    `workflow.isis.drive.transport.NOT_ISIS_IDS`)."""
    out = set(KNOWN_COLORIMETERS) | set(HID_COLORIMETERS) | set(TABLE_DEVICE)
    try:
        from core.argyll_instruments import ARGYLL_USB_IDS
        out |= {(f"{v:04x}", f"{p:04x}") for (v, p) in ARGYLL_USB_IDS}
    except Exception:      # noqa: BLE001 - the window's own lists at least
        pass
    return {(v.lower(), p.lower()) for v, p in out}


def possible_isis(vid: str, pid: str) -> bool:
    """An X-Rite device that may be an i1iSis model ChromIQ does not know yet: X-Rite's vendor
    id, not a known i1iSis, not a known other instrument (by its ids alone; the listing also
    leaves out the services an i1iSis never has, `NOT_AN_ISIS_SERVICES`)."""
    key = (str(vid).lower(), str(pid).lower())
    return (key[0] in ISIS_VENDOR_IDS and key not in ISIS_DEVICE
            and key not in _known_not_isis())


def possible_isis_name(vid: str, pid: str) -> str:
    """The listed name of a possible i1iSis (the window adds its own translated words)."""
    return f"X-Rite device {str(vid).lower()}:{str(pid).lower()}"

#: the i1iSis's driver states: the table's words, read the same way (`isis_driver_state`)
ISIS_DRIVER_NONE = TABLE_DRIVER_NONE
ISIS_DRIVER_LIBUSB0 = TABLE_DRIVER_LIBUSB0
ISIS_DRIVER_VENDOR = TABLE_DRIVER_VENDOR
ISIS_DRIVER_CANNOT_TELL = TABLE_DRIVER_CANNOT_TELL

#: the words a person confirms to choose the i1iSis's driver (the token the code checks)
ISIS_CHOICE_WORDS = "install the libusb-win32 driver for my i1iSis"


class ExplicitIsisChoice:
    """The person's explicit choice to give the i1iSis the libusb-win32 driver. Built only with
    the exact words above, and only by the Instrument drivers window after the person pressed the
    i1iSis's own install button (`ui/dialogs/settings_dialog.py::_show_usb_installer`); nothing in
    ChromIQ builds one by itself."""

    def __init__(self, words: str, model_confirmed: bool = False):
        if words != ISIS_CHOICE_WORDS:
            raise ValueError("not the explicit choice for the i1iSis's driver")
        self.words = words
        #: True only when the person also confirmed that an X-Rite device ChromIQ does not
        #: know (`possible_isis`) IS their i1iSis (the window's own question)
        self.model_confirmed = model_confirmed is True


class IsisUsbDevice(UsbDevice):
    """The i1iSis as an install target: only from `isis_device_for`, which attaches the person's
    choice (`choice`). Built any other way it carries none, and `install_winusb` refuses it.
    `unknown_model`: listed as a possible i1iSis (`possible_isis`), not by a known id."""
    unknown_model: bool = False


def _isis_choice_holds(device) -> bool:
    choice = getattr(device, "choice", None)
    if not (isinstance(choice, ExplicitIsisChoice) and choice.words == ISIS_CHOICE_WORDS
            and getattr(choice, "for_device", None) == (device.vid, device.pid)):
        return False
    if (device.vid, device.pid) in ISIS_DEVICE:
        return True
    return possible_isis(device.vid, device.pid) and choice.model_confirmed is True


def isis_device_for(choice: ExplicitIsisChoice, listed) -> "UsbDevice":
    """The listed i1iSis as an install target, carrying the person's *choice*: its own (vid, pid),
    after checking that it IS an i1iSis."""
    if not isinstance(choice, ExplicitIsisChoice) or choice.words != ISIS_CHOICE_WORDS:
        raise ValueError("the i1iSis's driver needs the person's explicit choice")
    vid, pid = str(listed.vid).lower(), str(listed.pid).lower()
    if (vid, pid) in ISIS_DEVICE:
        device = IsisUsbDevice(vid=vid, pid=pid, name=ISIS_DEVICE[(vid, pid)], has_winusb=False)
    elif possible_isis(vid, pid) and choice.model_confirmed is True:
        # a model ChromIQ does not know, on the person's word that it is their i1iSis; its ids
        # go into the app log so that a later version can know it
        log.info("i1iSis driver: the person confirmed that X-Rite device %s:%s is their "
                 "i1iSis (a model ChromIQ does not know yet)", vid, pid)
        device = IsisUsbDevice(vid=vid, pid=pid, name=possible_isis_name(vid, pid),
                               has_winusb=False)
        device.unknown_model = True
    else:
        raise ValueError("the i1iSis's driver is only for the i1iSis")
    choice.for_device = (vid, pid)
    device.choice = choice
    return device


def is_isis(vid: str, pid: str) -> bool:
    return (str(vid).lower(), str(pid).lower()) in ISIS_DEVICE


def isis_driver_state(entries: "list[tuple[str, list[tuple[str, str]]]] | None",
                      present_instances: "set[str] | None") -> "tuple[str, dict]":
    """The i1iSis's driver right now, read exactly as the table's (`table_driver_state`).

    EXCEPT WHEN WINDOWS COULD NOT SAY WHAT IS CONNECTED (review of 4.3.93, S2): then every
    instance the registry remembers would speak, and an i1iSis once held by X-Rite's driver at
    another port, or not connected at all, would block START with "the driver is missing".
    It is "cannot tell" instead, and the opening decides."""
    if entries is not None and present_instances is None:
        return ISIS_DRIVER_CANNOT_TELL, {"why": "Windows could not say what is connected"}
    return _driver_state_of(entries, present_instances, is_isis)


def possible_isis_without_driver(entries: "list[tuple[str, list[tuple[str, str]]]] | None",
                                 present_instances: "set[str] | None") -> "list[str]":
    """The CONNECTED X-Rite devices that may be an i1iSis model ChromIQ does not know
    (`possible_isis`, never one with a service an i1iSis never has) and do not have libusb-win32,
    as "vid:pid" words, for START's offer and the app log. Empty when Windows could not say what
    is connected: then nothing is claimed. Pure, read only."""
    if entries is None or present_instances is None:
        return []
    out = []
    for dev in attached_devices(entries, present_instances, include_isis=True):
        if getattr(dev, "unknown_model", False) and not dev.has_winusb:
            out.append(f"{dev.vid}:{dev.pid}")
    return out


def possible_isis_without_driver_now() -> "list[str]":
    """`possible_isis_without_driver` on this computer (Windows only; read only, never raises)."""
    if sys.platform != "win32":
        return []
    try:
        return possible_isis_without_driver(_registry_usb_entries(),
                                            present_usb_instance_ids())
    except Exception:      # noqa: BLE001 - read only: nothing claimed
        return []


def isis_driver_state_now() -> "tuple[str, dict]":
    """`isis_driver_state` on this computer (Windows only; read only)."""
    if sys.platform != "win32":
        return ISIS_DRIVER_CANNOT_TELL, {"why": "not Windows"}
    try:
        return isis_driver_state(_registry_usb_entries(), present_usb_instance_ids())
    except Exception as exc:      # noqa: BLE001 - read only: cannot tell
        return ISIS_DRIVER_CANNOT_TELL, {"why": type(exc).__name__}


def _wdi_simple_path() -> Path:
    # Single x64 binary — runs on both x64 and ARM64 Windows via the x64 emulation layer.
    return resource_path("assets/wdi_simple.exe")


# ---------------------------------------------------------------------------
# Which of the remembered devices is actually attached
# ---------------------------------------------------------------------------
#
# `HKLM\SYSTEM\CurrentControlSet\Enum\USB` is a MEMORY, NOT A CENSUS. Windows
# keeps a subkey for every USB device the machine has ever seen, for ever, and
# for every port each one was ever plugged into. A plain walk of it therefore
# answers "what has this machine known?", which is not the question anyone here
# is asking.
#
# Measured on the ARM64 box, 2026-09-05: the registry remembered 6 vid:pid,
# cfgmgr32 said 5 were present; and the ONE attached instrument had two instance
# keys, only one of which was live. Both halves of that matter, and they fail
# differently:
#
#   • a remembered vid:pid that is gone  -> a device reported as connected when
#     it is not in the building. `unbound_targets()` then says "the driver did
#     not bind" about hardware that cannot bind anything.
#   • a remembered INSTANCE that is gone -> its stale `Service` value is OR-ed
#     into `has_winusb`. Move the instrument to another USB port and the old
#     ghost's `libusb0` masks the new instance's missing driver, so
#     `unbound_targets()` returns empty and the app claims an install that never
#     happened. That is precisely the failure `unbound_targets()` exists to
#     catch, so the check must not be built on the thing it is checking.
#
# `CM_Get_Device_ID_ListW` with `CM_GETIDLIST_FILTER_PRESENT` answers the real
# question, at instance granularity, with no extra dependency.
#
# ONE IMPLEMENTATION, DELIBERATELY. This used to live in
# `ui/dialogs/settings_dialog.py`, where it filtered the dialog's own call and
# left `unbound_targets()` — the other caller, and the one whose entire job is
# to not be fooled — reading ghosts. A filter that lives beside one caller is a
# filter the next caller will not know about. It belongs where the ghosts come
# from, so that no consumer of `enumerate_connected()` has to remember anything.
#
# NOTE ON THE FAILURE DIRECTION. When the question cannot be asked at all — not
# Windows, no cfgmgr32, the call fails — `present_usb_instance_ids()` returns
# None and NOTHING is filtered. A ghost in the list is a lie the user can see
# and ignore. A real instrument filtered OUT is a working feature that silently
# refuses to help. Of the two, only the first is survivable, so the fallback is
# deliberately the noisy one.

#: `CM_GETIDLIST_FILTER_ENUMERATOR` — restrict to the "USB" enumerator.
_CM_GETIDLIST_FILTER_ENUMERATOR = 0x00000001
#: `CM_GETIDLIST_FILTER_PRESENT` — the whole point: attached right now.
_CM_GETIDLIST_FILTER_PRESENT = 0x00000100
_CR_SUCCESS = 0
#: `CR_BUFFER_SMALL`: the list grew between the size call and the list call.
_CR_BUFFER_SMALL = 0x0000001A
_CM_LIST_ATTEMPTS = 3


def usb_ids_in_instance(instance_id: str) -> "tuple[str, str] | None":
    r"""The (vid, pid) inside a PnP instance ID, lower-case, or None.

    ``USB\VID_1A86&PID_7523\7&3b74c78&0&1`` → ``("1a86", "7523")``.
    Composite children carry a third token (``&MI_00``) and hubs carry no VID
    at all (``USB\ROOT_HUB30\…``); both are handled by looking for the tokens
    rather than counting them.

    Lower-case out, because the registry side of the comparison is lower-cased
    too and the two have to agree — Windows writes these IDs upper-case.
    """
    parts = instance_id.split("\\")
    if len(parts) < 2:
        return None
    vid = pid = None
    for token in parts[1].upper().split("&"):
        if token.startswith("VID_"):
            vid = token[4:].lower()
        elif token.startswith("PID_"):
            pid = token[4:].lower()
    if vid is None or pid is None:
        return None
    return vid, pid


def present_usb_instance_ids() -> "set[str] | None":
    """Every USB device-instance ID attached right now, UPPER-CASE.

    None means the question could not be asked — see the note above: callers
    must then filter nothing rather than hide anything. An empty set is a real
    answer ("nothing is attached") and is NOT the same as None.
    """
    if sys.platform != "win32":
        return None
    try:
        cfgmgr = ctypes.WinDLL("cfgmgr32")
        flags = ctypes.c_ulong(
            _CM_GETIDLIST_FILTER_ENUMERATOR | _CM_GETIDLIST_FILTER_PRESENT)
        enumerator = ctypes.c_wchar_p("USB")
        raw = None
        # review WIN2, N1: a device plugged in between the size call and the list call makes
        # the list longer than the buffer (CR_BUFFER_SMALL); ask again, up to three times,
        # rather than answer "cannot tell" and refuse START once
        for _attempt in range(_CM_LIST_ATTEMPTS):
            size = ctypes.c_ulong(0)
            if cfgmgr.CM_Get_Device_ID_List_SizeW(
                    ctypes.byref(size), enumerator, flags) != _CR_SUCCESS:
                return None
            buf = ctypes.create_unicode_buffer(size.value)
            answer = cfgmgr.CM_Get_Device_ID_ListW(enumerator, buf, size, flags)
            if answer == _CR_BUFFER_SMALL:
                continue
            if answer != _CR_SUCCESS:
                return None
            raw = buf[:size.value]
            break
        if raw is None:
            return None
    except Exception as exc:   # noqa: BLE001 — a missing DLL must not kill the caller
        log.warning("could not ask Windows which USB devices are present: %s", exc)
        return None
    return {one.upper() for one in raw.split("\0") if one}


def present_usb_ids() -> "set[tuple[str, str]] | None":
    """Every (vid, pid) attached to this machine right now, or None.

    Derived from `present_usb_instance_ids()`, so this module asks cfgmgr32
    exactly once and cannot hold two answers that disagree.
    """
    instances = present_usb_instance_ids()
    if instances is None:
        return None
    return {ids for one in instances
            if (ids := usb_ids_in_instance(one)) is not None}


def _instance_id(combo: str, instance: str) -> str:
    r"""Rebuild the PnP instance ID a registry path stands for, UPPER-CASE.

    ``VID_0765&PID_6008`` + ``7&3b74c78&0&1``
    → ``USB\VID_0765&PID_6008\7&3B74C78&0&1``.

    The registry's key names reproduce the middle token of the instance ID
    exactly, composite ``&MI_00`` children included, so this compares character
    for character against cfgmgr32's list once both are upper-cased.
    """
    return ("USB\\" + combo + "\\" + instance).upper()


def attached_devices(
    entries: "list[tuple[str, list[tuple[str, str]]]]",
    present_instances: "set[str] | None",
    include_table: bool = False,
    include_isis: bool = False,
) -> list[UsbDevice]:
    """The known colorimeters among *entries* that are attached right now.

    *include_table* (the Beta "X-Rite i1iO support" on, decided by the caller) lists the i1iO 2
    table too, as a `TableUsbDevice` WITHOUT the person's choice: `install_winusb` refuses it until
    the Instrument drivers window attaches that choice after its install button was pressed.
    *include_isis* (the i1iSis drive sub-option on) lists the i1iSis the same way, as an
    `IsisUsbDevice` without the choice.

    *entries* is what the registry holds, already read out:
    ``[(combo_key, [(instance_key, service), …]), …]`` — e.g.
    ``("VID_0765&PID_6008", [("7&3b74c78&0&1", "libusb0")])``. A service that
    could not be read is ``""``.

    *present_instances* is `present_usb_instance_ids()`: upper-case instance
    IDs, or None for "could not ask", in which case nothing is filtered.

    Pure — no registry, no ctypes — so it runs and is tested on every OS.
    """
    present_pairs = (None if present_instances is None
                     else {ids for one in present_instances
                           if (ids := usb_ids_in_instance(one)) is not None})

    found: list[UsbDevice] = []
    for combo, instances in entries:
        parts = combo.upper().split("&")
        if len(parts) < 2:
            continue
        vid = parts[0].replace("VID_", "").lower()
        pid = parts[1].replace("PID_", "").lower()
        name = KNOWN_COLORIMETERS.get((vid, pid))
        is_the_table = False
        if name is None and include_table and (vid, pid) in TABLE_DEVICE:
            name, is_the_table = TABLE_DEVICE[(vid, pid)], True
        is_the_isis = unknown_model = False
        if name is None and include_isis and (vid, pid) in ISIS_DEVICE:
            name, is_the_isis = ISIS_DEVICE[(vid, pid)], True
        elif (name is None and include_isis and len(parts) == 2
              and present_instances is not None      # safety review S2: never a guess
              and possible_isis(vid, pid)
              and not any(str(svc).strip().lower() in NOT_AN_ISIS_SERVICES
                          for _, svc in instances)):
            # an X-Rite device ChromIQ does not know, possibly another i1iSis model (M2);
            # only a whole device (no "&MI_xx" interface of a composite one)
            name, is_the_isis, unknown_model = possible_isis_name(vid, pid), True, True
        if name is None:
            continue

        # GUARD 1 — remembered, but gone. Drop it here: nothing downstream
        # should ever be handed a device that is not attached.
        if present_pairs is not None and (vid, pid) not in present_pairs:
            log.debug("skipping %s:%s (%s): remembered by the registry, "
                      "not attached", vid, pid, name)
            continue

        # GUARD 2 — remembered INSTANCES of a device that IS attached. Only the
        # live ones may speak for the driver state; a ghost instance's stale
        # `Service` is exactly what fools the post-install check.
        live = instances
        if present_instances is not None:
            live = [pair for pair in instances
                    if _instance_id(combo, pair[0]) in present_instances]
            if not live:
                # cfgmgr32 says this vid:pid IS here but no instance ID matched.
                # Presence is not in doubt, only which node it is, so fall back
                # rather than hide a real instrument — see the note on the
                # failure direction above.
                log.debug("no instance of %s:%s matched the present list; "
                          "falling back to every remembered instance", vid, pid)
                live = instances

        # ONE SERVICE, NOT A SET — see ARGYLL_USB_SERVICE. A device bound to
        # WinUSB is not driven for our purposes: Argyll cannot open it.
        #
        # `.strip()` because an equality test is less forgiving than the `in`
        # test it replaced was ever asked to be, and this value comes back from
        # the registry rather than from us. A stray space would read as "not
        # driven", which errs in the module's stated safe direction — offering
        # help that is not needed is visible and declinable — but there is no
        # reason to make a working user argue with the window over whitespace.
        has_winusb = any(
            str(service).strip().lower() == ARGYLL_USB_SERVICE
            for _, service in live)
        kind = (TableUsbDevice if is_the_table
                else IsisUsbDevice if is_the_isis else UsbDevice)
        dev = kind(vid=vid, pid=pid, name=name, has_winusb=has_winusb)
        if unknown_model:
            dev.unknown_model = True
        found.append(dev)

    # Composite USB devices register multiple keys per VID/PID (parent + MI_xx
    # interface children). Keep only the first occurrence of each (vid, pid).
    seen: set[tuple[str, str]] = set()
    unique: list[UsbDevice] = []
    for dev in found:
        key = (dev.vid, dev.pid)
        if key not in seen:
            seen.add(key)
            unique.append(dev)
    return unique


def _registry_usb_entries() -> "list[tuple[str, list[tuple[str, str]]]]":
    r"""Read ``Enum\USB`` into the plain data `attached_devices()` consumes.

    Everything this returns is REMEMBERED, not present. The filtering is
    `attached_devices()`'s job and happens in exactly one place.
    """
    import winreg
    try:
        base = winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Enum\USB"
        )
    except OSError:
        return []

    entries: "list[tuple[str, list[tuple[str, str]]]]" = []
    i = 0
    while True:
        try:
            combo = winreg.EnumKey(base, i)   # e.g. "VID_0765&PID_5020"
        except OSError:
            break
        i += 1

        instances: "list[tuple[str, str]]" = []
        try:
            dev_key = winreg.OpenKey(base, combo)
            j = 0
            while True:
                try:
                    inst = winreg.EnumKey(dev_key, j)
                except OSError:
                    break
                j += 1
                try:
                    svc, _ = winreg.QueryValueEx(
                        winreg.OpenKey(dev_key, inst), "Service")
                except OSError:
                    svc = ""
                instances.append((inst, str(svc)))
        except OSError:
            pass
        entries.append((combo, instances))
    return entries


#: The Windows services that drive a USB HUB (lower-case; the registry writes ``usbhub`` and
#: ``USBHUB3``, so compare lower-cased). Review WIN2, F-M1 (2026-11-18): the cfgmgr32 list
#: carries no device class, and a hub chip may carry an instrument maker's vendor id (WCH's
#: CH334/CH335 hubs are 1A86:8091, in very many cheap hubs and docks; Microchip's are 04D8), so
#: a hub has to be named as one, or the i1iO check counts it as "another measuring instrument".
#: ``usbhub`` (USB 2) and ``usbhub3`` (USB 3, Windows 8 and later) are Windows' own; the others
#: are the vendor USB 3 stacks of the Windows 7 years (Intel, Renesas, AMD, ASMedia). The class
#: test in `is_hub_entry` is the main signal and catches any other hub driver too.
HUB_SERVICES = frozenset({"usbhub", "usbhub3", "iusb3hub", "nusb3hub", "amdhub30",
                          "amdhub31", "asmthub3"})


def is_hub_entry(service: str, compatible_ids) -> bool:
    r"""Whether one ``Enum\USB`` instance is a USB hub: its service is a hub driver, or Windows
    made a hub-class compatible id for it (``USB\Class_09...``, from the device descriptor's
    bDeviceClass 9, the same test as the libusb route's ``bDeviceClass == 9``). Pure."""
    if str(service or "").strip().lower() in HUB_SERVICES:
        return True
    return any(str(c).strip().upper().startswith("USB\\CLASS_09")
               for c in (compatible_ids or ()))


def usb_hub_instance_ids() -> "set[str] | None":
    r"""The UPPER-CASE instance ids (``USB\VID_1A86&PID_8091\...``) of the USB hubs the registry
    knows, by `is_hub_entry`; None when the registry could not be read (the caller then marks
    no hub, the behaviour before this list existed). Read only; nothing is opened."""
    if sys.platform != "win32":
        return None
    try:
        import winreg
        base = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Enum\USB")
    except OSError:
        return None
    hubs: "set[str]" = set()
    i = 0
    while True:
        try:
            combo = winreg.EnumKey(base, i)
        except OSError:
            break
        i += 1
        try:
            dev_key = winreg.OpenKey(base, combo)
        except OSError:
            continue
        j = 0
        while True:
            try:
                inst = winreg.EnumKey(dev_key, j)
            except OSError:
                break
            j += 1
            values = {}
            try:
                key = winreg.OpenKey(dev_key, inst)
            except OSError:
                continue
            for name in ("Service", "CompatibleIDs"):
                try:
                    values[name], _ = winreg.QueryValueEx(key, name)
                except OSError:
                    values[name] = None
            compat = values["CompatibleIDs"]
            if isinstance(compat, str):
                compat = [compat]
            if is_hub_entry(values["Service"] or "", compat or ()):
                hubs.add(_instance_id(combo, inst))
    return hubs


def enumerate_connected(include_table: bool = False,
                        include_isis: bool = False) -> list[UsbDevice]:
    """Return the known colorimeters ATTACHED RIGHT NOW, with their driver state.

    *include_table*: list the i1iO 2 table as well (see `attached_devices`); the Instrument
    drivers window passes it with the Beta "X-Rite i1iO support" on. *include_isis*: the
    i1iSis as well, with the i1iSis drive sub-option on.

    "Connected" is meant literally: devices the registry merely remembers are
    filtered out here, once, so that no caller has to know the registry
    remembers anything. See the long note above for why, and for what happens
    when Windows cannot be asked.
    """
    if sys.platform != "win32":
        return []
    return attached_devices(_registry_usb_entries(), present_usb_instance_ids(),
                            include_table=include_table, include_isis=include_isis)


# ---------------------------------------------------------------------------
# The command line, built where a test can read it
# ---------------------------------------------------------------------------
#
# `--driver` IS NOT AN OPTION OF wdi-simple, AND NEVER WAS. This read
# `--driver WinUSB` until 2026-09-06, and wdi-simple answers an unknown long
# option by printing its usage and exiting ZERO — which `install_winusb()`
# returned as success. Measured against a real driverless i1Studio: the app
# reported the install had succeeded, and `setupapi.dev.log` recorded nothing
# whatever. It had never installed a driver for any instrument, on any
# architecture, for as long as the feature had existed.
#
# It survived because nothing asserted on the command line. Every test either
# monkeypatched `install_winusb` whole or exercised the serial refusal, so the
# string was the one part of this file no oracle could see. That is why it is
# a named function now:
# `tests/test_the_driver_installer_speaks_wdi_simples_language.py` checks every
# option it emits against wdi-simple's OWN usage text, so an option libwdi does
# not have cannot survive a run.

#: wdi-simple's `-t/--type` numbering, quoted from its usage text:
#: "(0=WinUSB, 1=libusb-win32, 2=libusbK, 3=usbser, 4=custom)".
#:
#: 1, AND THE ALTERNATIVE IS NOT MERELY WORSE — IT DOES NOT WORK. ArgyllCMS
#: reaches a USB instrument on Windows by opening the kernel device object
#: `\\.\libusb0-%04d`, which only libusb-win32's libusb0.sys creates: that
#: format string is the ONLY device path in `spotread.exe`, which imports no
#: `WinUsb_*` symbol at all. Argyll's own changelog dates the switch — V1.5.0,
#: 2013: "No longer using libusb for USB access, using native USB access
#: instead. MSWin uses the libusb-win32 kernel driver." — and `usb/ArgyllCMS.inf`
#: still binds `AddService = libusb0` for all 28 devices it supports. A WinUSB
#: binding would leave `spotread` printing "** No ports found **" while Device
#: Manager showed a healthy driver.
#:
#: (The two WinUSB lines in Argyll's changelog are from V1.2.0 and V1.3.3,
#: 2010-2011, and describe the FORKED libusb-1.0 back end Argyll abandoned in
#: V1.5.0. They do not say the shipping code speaks WinUSB. It does not.)
WDI_DRIVER_TYPE = 1


# ---------------------------------------------------------------------------
# WHAT THE INSTALL WRITES TO THE MACHINE BESIDES A DRIVER — measured, and not
# avoidable with the tool we ship
# ---------------------------------------------------------------------------
#
# Pressing Install Driver puts a **self-signed certificate** into
# `Cert:\LocalMachine\Root` AND `Cert:\LocalMachine\TrustedPublisher`, subject
# `CN=<hardware id> (libwdi autogenerated)`. `Root` is the trusted ROOT store,
# so the whole machine trusts it — every user, every program, not just ChromIQ.
# `usb_installer_text()` in `ui/dialogs/settings_dialog.py` tells the user so
# before they click; this comment is the evidence behind that text.
#
# ⚠ AND IT IS NOT "TRUSTED FOR EVERYTHING", WHICH IS WHAT THIS COMMENT SAID
# FIRST. The certificate carries extension 2.5.29.37 (Extended Key Usage),
# marked CRITICAL, containing exactly one purpose: Code Signing
# (1.3.6.1.5.5.7.3.3). Critical means Windows must honour it, so the
# certificate cannot vouch for a web site, an e-mail, a client identity or a
# timestamp — only for signed code. Read off the store by OID; the first read
# selected extensions by `Oid.FriendlyName -match 'Enhanced|Key Usage'` on a
# GERMAN Windows, where that name is "Erweiterte Schlüsselverwendung", matched
# nothing, and was written up as "no EKU at all". A scarier sentence than the
# truth, in a change whose whole subject is saying what is true. Confirmed in
# libwdi's source as well: `pki.c:723,749`.
#
# Two more properties, both measured, both load-bearing for the user text:
#   • `HasPrivateKey : False` in both stores — the machine keeps the public
#     certificate only. libwdi destroys the key after signing (`pki.c:938`'s own
#     header: "deleting the self signed certificate private key so that it
#     cannot be reused"), though `DeletePrivateKey` only warns on failure, so
#     the user text says what the store holds rather than promising a deletion.
#   • `wdi_simple.exe` imports ADVAPI32, KERNEL32, SETUPAPI, SHELL32, USER32,
#     ntdll and ole32 — no networking library — and its strings contain no
#     `winhttp`/`wininet`/`ws2_32`/`urlmon`/`InternetOpen`/`WSAStartup` either,
#     so it cannot load one dynamically. That is what "nothing is sent
#     anywhere" rests on.
#
# MEASURED ON THE ARM64 BENCH, 2026-09-06, `--type 1`, one instrument
# (0765:6008), read-only. WINDOWS' TEST MODE WAS ON THERE, which decides it on
# Windows on ARM: see `windows_test_mode` below. Attribution is from three clocks:
#
#     06:38:32  an unrelated `--type 0` (WinUSB) install
#     06:43:28  chromiq.log: "Installing libusb-win32: wdi_simple.exe --vid …"
#     06:43:31  certificate NotBefore, thumbprint AE01C1E7…7D1F
#     06:43:32  DriverStore package usb_device.inf_arm64_fc20940799386822
#     06:44:11  chromiq.log: "wdi-simple exit code: 0"
#
# Three seconds after our click, five minutes after anything else.
#
# IT IS NOT `--cert`. `wdi_simple_args()` passes neither `--cert` nor
# `--stealth-cert` — those install a certificate from wdi-simple's own embedded
# resources, an opt-in feature we do not use. libwdi does this on its own,
# because it GENERATES the driver package: the INF it writes carries
# `CatalogFile = usb_device.cat`, and nobody can pre-sign a catalogue for a
# file that does not exist until the user clicks. So libwdi mints a certificate,
# signs the catalogue, and installs the certificate where Windows will look.
#
# THERE IS NO WAY TO TURN IT OFF FROM HERE. wdi-simple's whole option surface,
# read out of the shipped binary, is: --name --inf --manufacturer --vid --pid
# --iid --type --wcid --filter --dest --external --extract --cert
# --stealth-cert --silent --progressbar --timeout --log --help. No --no-sign,
# no --cert-subject, no way to reach only TrustedPublisher and not Root.
#
# `--external` DOES NOT HELP, and the reason is specific: it would hand libwdi
# an INF of ours instead of its embedded one, and the obvious candidate —
# ArgyllCMS's own `usb/ArgyllCMS.inf` — ships with UNSIGNED catalogues
# (ArgyllCMS.cat / _x64 / _arm64 all decode to zero SignerInfos). libwdi would
# sign them with the same autogenerated certificate.
#
# ARGYLL'S OWN INSTALLER DOES THE IDENTICAL THING. `ArgyllCMS_install_USB.exe`
# is itself a libwdi program — it carries `wdi_prepare_driver`,
# `wdi_install_driver`, `CreateSelfSignedCert`, `CN=%s (libwdi autogenerated)`
# and the literal message `Added certificate '%s' to 'Root' and
# 'TrustedPublisher' stores`. `CN=ArgyllCMS (libwdi autogenerated)` has been in
# both stores on this bench since 2026-05-08, four months before ChromIQ ran.
#
# A FRESH ONE EACH TIME, AND THE OLD ONE IS DELETED. Three libusb-win32
# packages are in this machine's DriverStore and their catalogues carry three
# different thumbprints under one subject; only the newest is still in the
# store. The store holds one certificate, not one per install.
#
# THE DRIVER DOES NOT DEPEND ON IT. `libusb0.sys` — the image Windows actually
# loads — is signed by a commercial EV certificate (CN=Dontech ApS, issued by
# GlobalSign GCC R45 EV CodeSigning CA 2020), independently of anything libwdi
# generated. And the two older packages, whose certificates libwdi has already
# deleted, are still enumerated and ranked by Windows with the instrument
# running. So the certificate is an INSTALL-TIME gate. The exact experiment —
# delete the current certificate, reboot, does the bound device still start —
# was NOT run, because it would mean modifying a certificate store on a working
# bench. Do not upgrade "expected to keep working" into a guarantee.


def driver_extraction_dir() -> Path:
    r"""Where wdi-simple should unpack the driver package before installing it.

    `--dest` IS NOT OPTIONAL, though it looks it. wdi-simple's default is the
    RELATIVE path `usb_driver`, so the files land wherever the elevated process
    happens to be started from — a directory this code neither chooses nor can
    predict. Measured on the bench it resolved to `C:\Users\<user>\usb_driver`,
    a stale x64-only tree another tool had left months earlier, and wdi-simple
    died with `check_dir: Unable to create directory 'usb_driver'
    (0x000000B7 ERROR_ALREADY_EXISTS)` then `Extracting driver files...
    Access denied` (WDI_ERROR_ACCESS). Run from inside the app, whose working
    directory differs again, the same cause surfaced as WDI_ERROR_RESOURCE,
    because the arm64 files it needed were not in that x64-only tree.

    So the value must be ABSOLUTE and must not depend on a working directory.
    `%SystemRoot%\Temp` is that: it exists on every Windows install, it is the
    same path for the elevated child as for us, and it does not roam.

    ⚠ IT IS NOT A SECURITY BOUNDARY, WHATEVER IT LOOKS LIKE. This was first
    written believing `Windows\Temp` was administrators-only. It is not.
    Measured on the ARM64 bench with an unprivileged token: an ordinary user
    can create a directory here, and the ACL the new directory inherits is
    `BUILTIN\Users:(I)(CI)(S,WD,AD,X)` plus CREATOR OWNER full control — so
    whoever creates `chromiq-wdi` OWNS everything wdi-simple later extracts
    into it, including the `installer_x64.exe` / `installer_arm64.exe` that the
    ELEVATED process then runs. Both were openable for writing from a normal
    shell. A user-writable destination and this one are equally exposed; do not
    add a check here and think the gap is closed. See A8_wdi_hardening.md.
    """
    return Path(os.environ.get("SystemRoot", r"C:\Windows")) / "Temp" / "chromiq-wdi"


def wdi_simple_args(device: UsbDevice) -> str:
    """The exact command line `install_winusb()` hands to wdi-simple.

    Split out so the arguments can be asserted on without launching anything —
    see the note above for what the absence of that assertion cost.

    `--vid` / `--pid` carry the `0x` prefix wdi-simple's usage demands ("use 0x
    prefix for hex"): without it 0765 is read as decimal 765 and the installer
    binds a driver to a device that does not exist. `--name` is quoted because
    every name in `KNOWN_COLORIMETERS` contains spaces.
    """
    return (
        f'--vid 0x{device.vid} --pid 0x{device.pid} '
        f'--name "{device.name}" '
        f'--type {WDI_DRIVER_TYPE} --dest "{driver_extraction_dir()}"'
    )


# ---------------------------------------------------------------------------
# WINDOWS ON ARM REFUSES wdi-simple's DRIVER UNLESS ITS TEST MODE IS ON
# ---------------------------------------------------------------------------
#
# Since 4.3.144 this is only the fallback there: the driver signed by Microsoft comes
# first (`arm_way` below, core/usb_signed_driver.py) and needs no test mode.
#
# Measured 2026-12-29, Windows 11 ARM64 (build 26300) in a virtual machine,
# Secure Boot off, Memory Integrity off, no instrument, with the published
# 4.3.137's wdi_simple.exe and the arguments of `wdi_simple_args`:
#
#     test mode on    exit 0, the driver package is in the driver store
#     test mode off   exit -12, setupapi: "Driver package signer is not trusted
#                     by system, and Code Integrity is enforced" (0xE0000243)
#
# Another developer reported the same refusal on the public ArgyllCMS list for
# ArgyllCMS's own package on a real ARM laptop. Every earlier ARM64 measurement
# in this file was made with test mode ON, so none of them shows what a normal
# ARM computer does. Intel and AMD computers install it normally.

#: The FAQ section for this case. Its heading is pinned by
#: tests/test_4438_windows_on_arm_driver.py, because the address is made from it.
WINDOWS_ON_ARM_HELP_URL = (
    "https://github.com/itsab1989/ChromIQ/blob/master/docs/FAQ.md"
    "#windows-on-arm-the-usb-driver-is-not-installed")

_SYSTEM_CODE_INTEGRITY_INFORMATION = 103
_CODE_INTEGRITY_TESTSIGN = 0x2


def _code_integrity_options() -> int:
    """Windows' code integrity flags. Read only, needs no administrator."""
    class _Info(ctypes.Structure):
        _fields_ = [("Length", ctypes.c_uint32), ("Options", ctypes.c_uint32)]

    info = _Info(ctypes.sizeof(_Info), 0)
    ntdll = ctypes.WinDLL("ntdll")
    ntdll.NtQuerySystemInformation.restype = ctypes.c_int32
    status = ntdll.NtQuerySystemInformation(
        ctypes.c_int(_SYSTEM_CODE_INTEGRITY_INFORMATION), ctypes.byref(info),
        ctypes.c_uint32(ctypes.sizeof(info)), None)
    if status != 0:
        raise OSError(f"NtQuerySystemInformation: 0x{status & 0xFFFFFFFF:08X}")
    return int(info.Options)


def windows_test_mode() -> "bool | None":
    """Whether Windows' test mode is on now; None when it cannot be read."""
    if sys.platform != "win32":
        return None
    try:
        return bool(_code_integrity_options() & _CODE_INTEGRITY_TESTSIGN)
    except Exception:      # noqa: BLE001 - cannot tell is an answer of its own
        log.warning("Windows' test mode could not be read", exc_info=True)
        return None


def driver_refusal_expected() -> str:
    """What to expect of the USB driver on THIS COMPUTER, before anything is installed:
    ``"off"`` a Windows on ARM computer with test mode off (Windows refuses the driver),
    ``"unknown"`` one whose test mode cannot be read, ``""`` everywhere else. The computer
    decides, not the build: an x64 ChromIQ on an ARM computer meets the same refusal."""
    try:
        from core.usb_library import machine_is_arm64
        if not machine_is_arm64():
            return ""
    except Exception:      # noqa: BLE001 - cannot tell: the window as it always was
        return ""
    mode = windows_test_mode()
    return "" if mode else "unknown" if mode is None else "off"


class ArmWay(Enum):
    """How ChromIQ gives one instrument its driver on a Windows on ARM computer."""
    SIGNED = "signed"       # the Microsoft-signed package can be assigned now
    DONE = "done"           # the instrument has exactly that driver, and it runs
    OLD = "old"             # wdi-simple, as on every other computer (needs test mode)
    BLOCKED = "blocked"     # nothing is changed: another driver is there, see the `Look`


def signed_way_possible() -> bool:
    """Whether the signed package is the way on this computer: Windows 11 on an ARM64 machine
    (also under an x64 ChromIQ), and the package is in this build, unchanged. False everywhere
    else, and then nothing in this module behaves differently from before."""
    if sys.platform != "win32":
        return False
    try:
        from core.usb_library import machine_is_arm64
        if not machine_is_arm64() or sys.getwindowsversion().build < 22000:
            return False
        from core import usb_signed_driver as signed
        problem = signed.package_problem(signed.package_dir())
    except Exception:      # noqa: BLE001 - cannot tell: the way it always was
        log.warning("the signed USB driver could not be looked at", exc_info=True)
        return False
    if problem:
        log.error("the signed USB driver is not usable: %s", problem)
    return not problem


def arm_way(device, win=None) -> "tuple[ArmWay, object | None]":
    """The way for one listed *device*, and what was seen (`core.usb_signed_driver.Look`, None
    when the signed package is not the way here). Changes nothing, needs no administrator.

    IN DOUBT NOTHING IS CHANGED. All libusb0 packages share one Windows service and one driver
    file, so another package on the computer blocks the signed one. Only with Windows' test mode
    on, and with no instrument on the signed driver yet, the old way goes on as before there."""
    if not signed_way_possible():
        return ArmWay.OLD, None
    from core import usb_signed_driver as signed
    E = signed.Ending
    try:
        seen = signed.look(device.vid, device.pid, win or signed.Windows())
    except Exception:      # noqa: BLE001 - cannot look: do nothing rather than guess
        log.error("the drivers on this computer could not be read", exc_info=True)
        return ArmWay.BLOCKED, signed.Look(E.UNEXPECTED)
    log.info("USB driver, signed way for %s:%s: %s%s", device.vid, device.pid,
             seen.ending.name.lower(), f" ({seen.other})" if seen.other else "")
    if seen.ending is E.READY:
        return ArmWay.SIGNED, seen
    if seen.ending is E.ALREADY:
        return ArmWay.DONE, seen
    if seen.ending in (E.OTHER_PACKAGE, E.OTHER_LIBUSB0, E.OTHER_DRIVER) \
            and windows_test_mode() and not any(p.official for p in seen.installed):
        return ArmWay.OLD, seen
    return ArmWay.BLOCKED, seen


#: wdi-simple's exit codes (libwdi's `enum wdi_error`) that name ANOTHER cause than Windows
#: refusing the package: -1 to -18 without -12, which is what the refusal gives (measured).
_NOT_A_REFUSAL = frozenset(range(-18, 0)) - {-12}
#: ...and the one that is the person's own No in a Windows security window.
_CANCELLED_IN_WINDOWS = -14


def _signed(code: int) -> int:
    """An exit code as wdi-simple wrote it: Windows hands -12 back as 4294967284."""
    return code - 0x1_0000_0000 if code & 0x8000_0000 else code


def _judge_the_ending(attempt: "InstallAttempt", exit_code: "int | None") -> "InstallAttempt":
    """Name a refusal by Windows on ARM as one, and write the one log line that explains it."""
    expected = driver_refusal_expected()
    code = None if exit_code is None else _signed(exit_code)
    if attempt is InstallAttempt.FAILED and expected:
        if code == _CANCELLED_IN_WINDOWS:
            attempt = InstallAttempt.CANCELLED_IN_WINDOWS
        elif code not in _NOT_A_REFUSAL:
            attempt = InstallAttempt.REFUSED_BY_WINDOWS
    try:
        from core.ch34x_driver import machine_arch
        arch = machine_arch() or "unknown"
    except Exception:      # noqa: BLE001 - a log line never blocks the install
        arch = "unknown"
    mode = windows_test_mode()
    log.info("USB driver install: %s (computer: %s, Windows test mode: %s, "
             "installer exit code: %s)", attempt.value, arch,
             "unknown" if mode is None else "on" if mode else "off",
             "none" if code is None else code)
    return attempt


DEFAULT_INSTALL_TIMEOUT_MS = 300_000
"""How long ChromIQ WATCHES an elevated wdi-simple before it stops watching.

Five minutes, and it is the SIBLING'S number: `ch34x_driver._run_elevated`
already waits exactly this long for an elevated `pnputil`. It is deliberately
not offered as a margin over a measurement. Measured on the bench 2026-09-06,
a real successful install of an X-Rite i1Studio on an IDLE 2-core ARM64 VM:
`00:41:24.501` to `00:42:13.129`, **48.6 s** against the 60 s this used to
allow — 11.4 s of headroom on a machine doing nothing else.

Most of that is libwdi creating a system restore point, which is neither our
cost nor controllable, and it is not even a stable cost: Windows throttles it
with `SystemRestorePointCreationFrequency` (24 h by default), so the FIRST
install of a day is the slow one and the rest are seconds. On a machine that is
actually busy the first one can outrun any number written here.

CLAUDE.md: *"a timeout that is too TIGHT is a phantom red … budget a subprocess
for the loaded machine, not the idle one, and make a timeout say 'did not
finish' rather than letting it read like a crash."* Both halves are needed, and
the SECOND is what makes the first survivable — see `InstallAttempt`. This
number is a ceiling on how long a person is asked to sit and watch. It is not a
promise about libwdi, and running out of it is not a failure.
"""

_WAIT_SLICE_MS = 100

# `WAIT_TIMEOUT` IS 258. `STILL_ACTIVE` IS 259. They are one apart and they are
# not the same KIND of thing: the first is what a wait returned, the second is
# what a still-running process's exit code reads as. Reading the second because
# the first had been thrown away is the whole of the bug this module carried
# until 2026-09-06, so both are written down here, next to each other, where
# the difference cannot be missed.
WAIT_OBJECT_0 = 0x00000000
WAIT_ABANDONED = 0x00000080
WAIT_TIMEOUT = 0x00000102        # 258
STILL_ACTIVE = 259               # 0x103 — an EXIT CODE. Never a wait result.

ERROR_ACCESS_DENIED = 5
ERROR_CANCELLED = 1223


class InstallAttempt(Enum):
    """What ChromIQ SAW when it asked Windows to install a driver.

    **NOT A BOOL, AND DELIBERATELY NOT USABLE AS ONE.** `install_winusb` used
    to return `code.value == 0`, and its caller wrote
    `all(install_winusb(d) for d in targets)` — so every ending this function
    can reach was squeezed through one yes/no, and the ending that is neither a
    yes nor a no came out as "no". `__bool__` raises for that reason: the shape
    that caused the bug cannot be written again without an exception naming it.

    `STILL_RUNNING` is the member the whole class exists for. It means ChromIQ
    stopped WATCHING — because its own budget ran out, or because the user
    pressed the button that says so. It does **not** mean stopped installing:
    nothing here stops an elevated driver install, nothing here tries, and
    closing the process handle does not touch the process. Reported as a
    failure it sends somebody to Zadig to repair a machine that is repairing
    itself.
    """

    #: The elevated process ran and exited 0.
    INSTALLED = "installed"
    #: ChromIQ's own guard refused the device — it is a vendor SERIAL
    #: instrument, and WinUSB would destroy its COM port.
    REFUSED = "refused"
    #: Drivers can only be installed on Windows.
    NOT_WINDOWS = "not_windows"
    #: `wdi_simple.exe` is not in this build, or is empty.
    NO_INSTALLER = "no_installer"
    #: The user answered No at the permission prompt (`ERROR_CANCELLED`).
    CANCELLED_AT_PROMPT = "cancelled_at_prompt"
    #: Windows refused to ask for permission at all — the managed-desktop
    #: `ConsentPromptBehaviorUser = 0`. NOT the same as declining a prompt.
    ELEVATION_REFUSED = "elevation_refused"
    #: `ShellExecuteExW` failed before any prompt appeared.
    ELEVATION_FAILED = "elevation_failed"
    #: The process ran and exited non-zero.
    FAILED = "failed"
    #: The same on a Windows on ARM computer whose test mode is not on, with an exit
    #: code that names no other cause: Windows does not accept the driver's signature.
    REFUSED_BY_WINDOWS = "refused_by_windows"
    #: On such a computer: the person said No in a Windows security window, after the
    #: installer had started (elsewhere this stays FAILED, as it always was).
    CANCELLED_IN_WINDOWS = "cancelled_in_windows"
    # The signed driver on Windows on ARM (`core/usb_signed_driver.py`):
    #: Windows did not take it, or it did not run. The instrument is as it was before.
    SIGNED_FAILED = "signed_failed"
    #: The same, and the instrument could NOT be put back as it was before.
    SIGNED_NOT_RESTORED = "signed_not_restored"
    #: Windows finishes the installation only after a restart.
    RESTART_NEEDED = "restart_needed"
    #: ChromIQ itself stopped before changing anything: another driver is there, the
    #: instrument is gone, or two of the same kind are connected.
    STOPPED_BEFORE = "stopped_before"
    #: Still running when ChromIQ stopped watching. NOT stopped, NOT undone,
    #: and NOT a failure.
    STILL_RUNNING = "still_running"
    #: The wait ended in a way that says nothing about the install.
    LOST_TRACK = "lost_track"

    def __bool__(self) -> bool:
        raise TypeError(
            f"{self!r} is not a yes/no answer. 'Still running' is neither a "
            "success nor a failure, and collapsing it into one is how a "
            "timeout came to be reported as a failed install. Compare it to "
            "the member you mean."
        )


#: Endings after which ChromIQ must NOT go on to elevate for the next
#: instrument, when a run covers more than one.
#:
#: THE DEFAULT IS TO CARRY ON, and that is the fix to a second fault in the
#: same expression as the timeout one. `all(install_winusb(d) for d in targets)`
#: is a GENERATOR, so the first falsy answer stopped the iteration and the
#: remaining instruments were never attempted at all — while the outcome window
#: named them among the ones the install "did not take" on. A device that was
#: never tried is not a device that failed.
#:
#: But "attempt every target unconditionally" is wrong in the other direction,
#: and one of the reasons only exists now that the timeout is honest:
#:
#: * `STILL_RUNNING` / `LOST_TRACK` — an elevated wdi-simple may still be
#:   running. Starting a second one while the first holds Windows' PnP install
#:   lock is a way to make a good install fail, and it would ask for consent
#:   while the last install is unfinished.
#: * `CANCELLED_AT_PROMPT` — the user said No. Putting the prompt straight back
#:   up is not a thing to do to somebody.
#: * `RESTART_NEEDED`: Windows is in the middle of something.
#: * `ELEVATION_REFUSED` / `ELEVATION_FAILED` / `NOT_WINDOWS` / `NO_INSTALLER` /
#:   `REFUSED_BY_WINDOWS` / `SIGNED_FAILED` / `SIGNED_NOT_RESTORED`: nothing about the next device would go any differently.
#:
#: `FAILED` and `REFUSED` are deliberately NOT here. A process that ran and
#: exited non-zero has released the lock, and the serial-device guard's refusal
#: is about that one device and elevates nothing — in both cases the next
#: instrument deserves its own attempt. The caller must then say which
#: instruments it did not reach; see `usb_install_outcome`.
HALTS_A_MULTI_DEVICE_RUN = frozenset({
    InstallAttempt.STILL_RUNNING,
    InstallAttempt.LOST_TRACK,
    InstallAttempt.CANCELLED_AT_PROMPT,
    InstallAttempt.ELEVATION_REFUSED,
    InstallAttempt.ELEVATION_FAILED,
    InstallAttempt.NOT_WINDOWS,
    InstallAttempt.NO_INSTALLER,
    InstallAttempt.REFUSED_BY_WINDOWS,
    InstallAttempt.CANCELLED_IN_WINDOWS,
    InstallAttempt.SIGNED_FAILED,
    InstallAttempt.SIGNED_NOT_RESTORED,
    InstallAttempt.RESTART_NEEDED,
})


def _watch_the_installer(kernel32, handle, *, timeout_ms: int,
                         progress=None, label: str = "wdi-simple",
                         on_exit=None,
                         ) -> InstallAttempt:
    """Wait for an elevated installer, without going deaf while it runs.

    Split out of `install_winusb` so that it can be driven WITHOUT Windows and
    without a real elevated process: *kernel32* is any object carrying
    `WaitForSingleObject`, `GetExitCodeProcess` and `CloseHandle`, and *handle*
    is whatever those three accept. That seam is what
    `tests/test_a_driver_install_that_has_not_finished_is_not_a_failure.py`
    drives, and the thing it pins is that a `WAIT_TIMEOUT` never reaches
    `GetExitCodeProcess` AT ALL — not that its answer is interpreted kindly.

    The wait is taken in `_WAIT_SLICE_MS` slices rather than one long one, so
    that *progress* can be called between them. *progress* receives the seconds
    waited so far and may return `False` to say "stop watching"; the deadline is
    measured with `time.monotonic()` and NOT by counting slices, because a slice
    costs `_WAIT_SLICE_MS` PLUS however long *progress* takes — and *progress*
    is the Qt event pump, which can spin a nested modal loop for minutes.
    Counted slices would make "five minutes" mean anything at all.

    Every ending closes the handle, including the ones that give up. Closing a
    process handle releases OUR reference to the process; it does not signal,
    stop or otherwise affect the process.
    """
    started = time.monotonic()
    deadline = started + timeout_ms / 1000.0
    try:
        while True:
            wait = kernel32.WaitForSingleObject(handle, _WAIT_SLICE_MS)
            if wait != WAIT_TIMEOUT:
                break
            if progress is not None and \
                    progress(time.monotonic() - started) is False:
                log.info("%s: ChromIQ stopped watching at the user's request "
                         "after %.1f s. The install has NOT been stopped and "
                         "nothing has been undone.",
                         label, time.monotonic() - started)
                return InstallAttempt.STILL_RUNNING
            if time.monotonic() >= deadline:
                log.info("%s: still running after %.0f s, which is ChromIQ's "
                         "whole budget. It has NOT been stopped and nothing "
                         "has been undone.", label, timeout_ms / 1000.0)
                return InstallAttempt.STILL_RUNNING
        if wait != WAIT_OBJECT_0:
            # `WAIT_FAILED` is 0xFFFFFFFF and arrives here as 4294967295 only
            # because `install_winusb` sets `restype` to DWORD; ctypes would
            # otherwise hand back a signed -1. Either way it is not
            # WAIT_OBJECT_0 and says nothing about the install.
            log.error("%s: the wait ended in 0x%X, which says nothing about "
                      "the install", label, wait & 0xFFFFFFFF)
            return InstallAttempt.LOST_TRACK
        code = wt.DWORD()
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
            # AND THIS RETURN VALUE MATTERS TOO. On failure `code.value` is
            # left at 0, and 0 is the success code — so an unchecked call turns
            # "we could not ask" into "it worked". (The serial half still has
            # this one, at `core/ch34x_driver.py:1561`.)
            log.error("%s: GetExitCodeProcess failed; the exit code is not "
                      "known and must not be guessed", label)
            return InstallAttempt.LOST_TRACK
    finally:
        kernel32.CloseHandle(handle)
    log.info("%s exit code: %d", label, code.value)
    if on_exit is not None:
        on_exit(code.value)
    return (InstallAttempt.INSTALLED if code.value == 0
            else InstallAttempt.FAILED)


def install_winusb(device: UsbDevice, *,
                   progress=None,
                   timeout_ms: int = DEFAULT_INSTALL_TIMEOUT_MS,
                   ) -> InstallAttempt:
    """Install the USB driver for *device* via wdi-simple (elevated UAC).

    Returns an `InstallAttempt`, never a bool — see that class for why, and for
    the one member that is neither a success nor a failure.

    *progress* is called with the seconds waited so far while the elevated
    process runs, roughly ten times a second, and may return `False` to stop
    the WAIT. The UI passes a callback that pumps Qt's event loop and reads its
    "Stop waiting" button; nothing else in this module knows or cares that Qt
    exists. Nothing here can stop the INSTALL, and nothing here tries.

    **THIS FUNCTION USED TO END LIKE THIS:**

        kernel32.WaitForSingleObject(sei.hProcess, 60_000)
        code = wt.DWORD()
        kernel32.GetExitCodeProcess(sei.hProcess, ctypes.byref(code))
        return code.value == 0

    Three faults in four lines, all measured on the bench 2026-09-06 against a
    real driverless i1Studio. The budget was 60 s against an install that took
    **48.6 s on an idle machine**. The wait's return value was discarded, so a
    `WAIT_TIMEOUT` fell through to `GetExitCodeProcess`, which answers
    `STILL_ACTIVE` (259) for a process that is still installing — and `259 != 0`
    reported a FAILED install about one that was succeeding, then offered Zadig
    to repair a machine that was repairing itself. And the whole wait sat on the
    GUI thread: `Responding = False` for ~50 s with no spinner, no message and
    no cursor change.

    The COM-port half next door had all of this right already
    (`core/ch34x_driver.py::_run_elevated` — 300 s, `WAIT_TIMEOUT` mapped to
    `Reason.STILL_RUNNING`, `CloseHandle` in a `finally`, the three elevation
    failures kept apart), and its own comment names this function as the
    pattern it deliberately did not copy. This is that standard, arriving here.
    """
    # REFUSED OUTRIGHT, BELT AND BRACES. The table above is the guard; this is
    # the one that still holds if somebody adds a serial instrument to
    # KNOWN_COLORIMETERS by mistake. It matters because the dialog's "Reinstall"
    # path runs this over EVERY detected device, so a single wrong table entry
    # would brick a CR30 while the user was repairing something else entirely.
    if is_vendor_serial(device.vid, device.pid):
        log.error("refusing to install WinUSB on %s (%s:%s): it is a vendor "
                  "serial device, and WinUSB would destroy its COM port",
                  device.name, device.vid, device.pid)
        return InstallAttempt.REFUSED
    # THE i1iO TABLE ONLY ON THE PERSON'S EXPLICIT CHOICE, as every instrument (owner's rulings
    # of 2026-11-17 and 2026-11-18): the Instrument drivers window attaches that choice after its
    # install button was pressed with the table listed. A table device that did not come from
    # `table_device_for(ExplicitTableChoice(...))` is refused here.
    if is_table(device.vid, device.pid) and not _choice_holds(device):
        log.error("refusing to install a driver on the i1iO table (%s:%s) without the "
                  "person's explicit choice", device.vid, device.pid)
        return InstallAttempt.REFUSED
    # THE i1iSis THE SAME WAY (2026-12-05): only an `isis_device_for(ExplicitIsisChoice(...))`
    # device, which the Instrument drivers window builds after the i1iSis's own button.
    # And an X-Rite device that may be an i1iSis model ChromIQ does not know: only with that
    # choice AND the person's confirmation that it is their i1iSis (review of 4.3.93, M2).
    if (is_isis(device.vid, device.pid) or possible_isis(device.vid, device.pid)) \
            and not _isis_choice_holds(device):
        log.error("refusing to install a driver on the i1iSis (%s:%s) without the "
                  "person's explicit choice", device.vid, device.pid)
        return InstallAttempt.REFUSED

    # AFTER the serial guard, never before it. On a non-Windows host every
    # refusal used to come out as the same `False`, so
    # `test_install_winusb_refuses_it_even_when_asked_directly` passed with the
    # guard deleted — its own docstring says so. Three named refusals make that
    # test mean what it says on every platform.
    if sys.platform != "win32":
        return InstallAttempt.NOT_WINDOWS

    way, seen = arm_way(device)
    if way in (ArmWay.BLOCKED, ArmWay.DONE):
        return InstallAttempt.STOPPED_BEFORE
    if way is ArmWay.SIGNED:
        attempt = _install_signed(device, progress=progress, timeout_ms=timeout_ms)
        # The old way only where it can work and can harm nobody: test mode is on, and no
        # instrument was on a signed package (the old one would take the place of its file).
        if attempt is not InstallAttempt.SIGNED_FAILED or not windows_test_mode() \
                or any(p.official for p in seen.installed):
            return attempt
        log.info("the signed USB driver failed and Windows' test mode is on: the old way")

    wdi = _wdi_simple_path()
    if not wdi.exists() or wdi.stat().st_size == 0:
        log.error("wdi-simple not found or empty at %s", wdi)
        return InstallAttempt.NO_INSTALLER

    args = wdi_simple_args(device)
    log.info("Installing libusb-win32: %s %s", wdi.name, args)
    return _judge_the_ending(*_run_elevated(
        str(wdi), args, label="wdi-simple", progress=progress, timeout_ms=timeout_ms))


def _elevated_self(device: UsbDevice) -> "tuple[str, str]":
    """The program and the arguments that start ChromIQ again for the one elevated step."""
    from core.usb_signed_driver import ARGUMENT
    args = f"{ARGUMENT} {device.vid}:{device.pid}"
    if getattr(sys, "frozen", False):
        return sys.executable, args
    main = Path(__file__).resolve().parent.parent / "main.py"
    return sys.executable, f'"{main}" {args}'


def _install_signed(device: UsbDevice, *, progress, timeout_ms: int) -> InstallAttempt:
    """The signed package for one instrument: one permission window, and the answer is in the
    exit code. Windows' own details are in C:\\Windows\\INF\\setupapi.dev.log."""
    from core import usb_signed_driver as signed
    E = signed.Ending
    program, args = _elevated_self(device)
    log.info("Installing the signed libusb-win32 %s for %s:%s",
             signed.APPROVED_PACKAGES[0].version, device.vid, device.pid)
    attempt, code = _run_elevated(program, args, label="signed USB driver", progress=progress,
                                  timeout_ms=timeout_ms, show=1)      # SW_SHOWNORMAL
    ending, error = signed.unpack(code)
    if attempt in (InstallAttempt.INSTALLED, InstallAttempt.FAILED):
        if ending in (E.DONE, E.ALREADY):
            attempt = InstallAttempt.INSTALLED
        elif ending is E.RESTART:
            attempt = InstallAttempt.RESTART_NEEDED
        elif ending in (E.FAILED_UNCHANGED, E.FAILED_RESTORED, E.NOT_ACCEPTED, E.BAD_PACKAGE):
            attempt = InstallAttempt.SIGNED_FAILED
        elif ending in (None, E.UNEXPECTED, E.FAILED_NOT_RESTORED):
            attempt = InstallAttempt.SIGNED_NOT_RESTORED      # a crash says nothing: look
        else:
            attempt = InstallAttempt.STOPPED_BEFORE
    log.info("USB driver install: %s (signed libusb-win32 %s, answer: %s, Windows error: "
             "0x%08X)", attempt.value, signed.APPROVED_PACKAGES[0].version,
             ending.name.lower() if ending else "none" if code is None else "not ours", error)
    return attempt


def _run_elevated(program: str, args: str, *, label: str, progress, timeout_ms: int,
                  show: int = 0) -> "tuple[InstallAttempt, int | None]":
    """Start *program* as administrator (one permission window) and watch it. Returns what was
    seen and the exit code, None when there is none."""
    # ShellExecuteExW with "runas" → UAC elevation for this one step only,
    # never for the running ChromIQ.
    SEE_MASK_NOCLOSEPROCESS = 0x40
    # `SEE_MASK_NOASYNC` makes ShellExecuteExW finish the shell operation before
    # it returns, instead of leaving it to be completed asynchronously against
    # the caller's message loop. It is what the serial half sets
    # (`ch34x_driver._run_elevated`) and it is the reason the permission prompt
    # is still, deliberately, frozen time: consent is answered before this call
    # returns, and ChromIQ pumps nothing while Windows is asking. That is a
    # second or two. The fifty seconds are afterwards, and those are pumped.
    SEE_MASK_NOASYNC = 0x100

    class _SHELLEXECUTEINFOW(ctypes.Structure):
        _fields_ = [
            ("cbSize",       wt.DWORD),
            ("fMask",        wt.ULONG),
            ("hwnd",         wt.HWND),
            ("lpVerb",       wt.LPCWSTR),
            ("lpFile",       wt.LPCWSTR),
            ("lpParameters", wt.LPCWSTR),
            ("lpDirectory",  wt.LPCWSTR),
            ("nShow",        ctypes.c_int),
            ("hInstApp",     wt.HINSTANCE),
            ("lpIDList",     ctypes.c_void_p),
            ("lpClass",      wt.LPCWSTR),
            ("hkeyClass",    wt.HKEY),
            ("dwHotKey",     wt.DWORD),
            ("hIcon",        wt.HANDLE),
            ("hProcess",     wt.HANDLE),
        ]

    sei = _SHELLEXECUTEINFOW()
    sei.cbSize       = ctypes.sizeof(_SHELLEXECUTEINFOW)
    sei.fMask        = SEE_MASK_NOCLOSEPROCESS | SEE_MASK_NOASYNC
    sei.lpVerb       = "runas"
    sei.lpFile       = program
    sei.lpParameters = args
    sei.nShow        = show

    # `use_last_error=True`, so that the three ways elevation can fail stay
    # three things. This used to log "UAC cancelled or ShellExecuteExW failed"
    # for all of them — and `ConsentPromptBehaviorUser = 0`, an ordinary
    # managed-desktop setting, makes it fail with NO PROMPT AT ALL, which is not
    # the same as somebody declining one.
    shell32  = ctypes.WinDLL("shell32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    if not shell32.ShellExecuteExW(ctypes.byref(sei)):
        err = ctypes.get_last_error()
        if err == ERROR_CANCELLED:
            log.info("%s: the user said No at the permission prompt", label)
            return InstallAttempt.CANCELLED_AT_PROMPT, None
        if err == ERROR_ACCESS_DENIED:
            log.info("%s: Windows refused to ask for permission at "
                     "all — no prompt was shown", label)
            return InstallAttempt.ELEVATION_REFUSED, None
        log.error("%s: ShellExecuteExW failed (%d)", label, err)
        return InstallAttempt.ELEVATION_FAILED, None

    # ctypes defaults `restype` to a SIGNED int, which would hand back -1 for
    # `WAIT_FAILED` instead of 0xFFFFFFFF. Neither is WAIT_OBJECT_0 so the
    # outcome is the same either way, but the log line should read 0xFFFFFFFF.
    kernel32.WaitForSingleObject.restype = wt.DWORD
    codes: "list[int]" = []
    attempt = _watch_the_installer(kernel32, sei.hProcess,
                                   timeout_ms=timeout_ms, progress=progress,
                                   label=label, on_exit=codes.append)
    return attempt, codes[0] if codes else None


def unbound_targets(targets: list[UsbDevice]) -> list[UsbDevice]:
    """Re-enumerate and return which *targets* still lack the `libusb0` driver.

    wdi-simple can exit 0 without actually binding the driver to the live device
    — e.g. a stale "ghost" instance from a previous USB port misdirects it — so
    the exit code alone can't be trusted. Call this after install_winusb() to
    confirm the driver really bound: an empty result means every target is now
    driven; a non-empty result means the install silently failed and the caller
    should fall back to Zadig.
    """
    target_ids = {(t.vid, t.pid) for t in targets}
    # the table is re-read only when it was a target (its own entry, behind the Beta)
    with_table = any(is_table(t.vid, t.pid) for t in targets)
    # the i1iSis likewise (its own entry, behind its sub-option); no keyword when neither
    with_isis = any(is_isis(t.vid, t.pid) or possible_isis(t.vid, t.pid) for t in targets)
    kw = {}
    if with_table:
        kw["include_table"] = True
    if with_isis:
        kw["include_isis"] = True
    return [
        d for d in enumerate_connected(**kw)
        if (d.vid, d.pid) in target_ids and not d.has_winusb
    ]


# Public Zadig download page, used as a fallback when the bundled zadig.exe
# isn't present — e.g. running from source, where assets/zadig.exe is only
# fetched by the Windows CI build (.github/workflows/build-windows.yml).
ZADIG_URL = "https://zadig.akeo.ie"


def launch_zadig() -> str:
    """Launch the bundled Zadig GUI, or fall back to its download page.

    Returns one of:
      "launched"      — the bundled zadig.exe was started.
      "download_page" — zadig.exe wasn't bundled (or failed to start), so the
                        Zadig download page was opened in the browser instead.
      "failed"        — neither the executable nor the download page could be opened.
    """
    zadig = resource_path("assets/zadig.exe")
    if zadig.exists() and zadig.stat().st_size > 0:
        import subprocess
        try:
            subprocess.Popen([str(zadig)], close_fds=True)
            return "launched"
        except OSError as exc:
            log.error("Failed to launch zadig.exe: %s — opening download page", exc)
    else:
        log.info("zadig.exe not bundled at %s; opening download page", zadig)

    try:
        import webbrowser
        if webbrowser.open(ZADIG_URL):
            return "download_page"
    except Exception as exc:   # pragma: no cover - platform browser quirks
        log.error("Failed to open Zadig download page: %s", exc)
    return "failed"
