r"""Which USB driver Windows has bound to each instrument, for the app log (issue 226).

The app log is the one log testers send. Until 2026-12-20 it said nothing about the driver: a
tester's i1Pro 2 timed out on strip reads with the libusb-win32 1.4.0.0 driver ChromIQ had
installed and stopped doing so with ArgyllCMS's own package (libusb0.sys 1.2.7.3), and no log
could show which of the two was in use. So when a measurement starts and when the Instrument
drivers window looks for instruments, ChromIQ writes one line per libusb-win32 device (and per
known instrument on another driver): VID:PID, the service, and from the device's driver key
ProviderName, DriverVersion, DriverDate, InfPath and DriverDesc; and once the FILE version and
architecture of the libusb0.sys the libusb0 service loads (its ImagePath). The INF's
DriverVersion can disagree with the file (ArgyllCMS's INF says 1.2.6.0 for a 1.2.7.3 file;
ChromIQ's says 1.2.7.3 on ARM64 for a 1.4.0.2 file), so the file version is what counts.

Read only: winreg and the driver file's own version resource, no new dependency. Nothing here
raises to its caller; a value that cannot be read is written as "not readable". Everything
below the two ``*_now`` functions is pure and runs on every OS (``tests/test_usb_driver_report.py``).
"""
from __future__ import annotations

import os
import struct
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

from core.logger import get_logger

log = get_logger(__name__)

NOT_READABLE = "not readable"

#: The values read from the device's driver key (Control\Class\<Driver>), in log order.
CLASS_VALUES = ("ProviderName", "DriverVersion", "DriverDate", "InfPath", "DriverDesc")

_ENUM_USB = r"SYSTEM\CurrentControlSet\Enum\USB"
_CLASS = r"SYSTEM\CurrentControlSet\Control\Class"
_LIBUSB0_SERVICE = r"SYSTEM\CurrentControlSet\Services\libusb0"

#: IMAGE_FILE_HEADER.Machine -> the name Windows uses for that architecture.
_MACHINES = {0x014C: "x86", 0x8664: "x64", 0xAA64: "arm64"}


# --------------------------------------------------------------------------- the driver file

def pe_file_version(data: bytes) -> "str | None":
    """The file version in a PE file's VS_FIXEDFILEINFO ("1.2.7.3"), or None."""
    i = data.find(b"\xbd\x04\xef\xfe")
    if i < 0 or len(data) < i + 16:
        return None
    ms, ls = struct.unpack_from("<II", data, i + 8)
    return f"{ms >> 16}.{ms & 0xFFFF}.{ls >> 16}.{ls & 0xFFFF}"


def pe_machine(data: bytes) -> "str | None":
    """The architecture a PE file is built for ("x64", "arm64", "x86"), or None."""
    try:
        if data[:2] != b"MZ":
            return None
        pe = struct.unpack_from("<I", data, 0x3C)[0]
        if data[pe:pe + 4] != b"PE\0\0":
            return None
        return _MACHINES.get(struct.unpack_from("<H", data, pe + 4)[0])
    except (struct.error, IndexError):
        return None


def image_path_to_file(image_path: str, system_root: "str | None" = None) -> "Path | None":
    r"""The file a service's ImagePath names. Windows writes it in several forms:
    ``\SystemRoot\System32\drivers\libusb0.sys``, ``System32\drivers\libusb0.sys`` (relative to
    the Windows folder), ``%SystemRoot%\...``, ``\??\C:\...`` or a plain ``C:\...``."""
    p = str(image_path or "").strip().strip('"')
    if not p:
        return None
    root = system_root or os.environ.get("SystemRoot") or r"C:\Windows"
    low = p.lower()
    if low.startswith("\\??\\"):
        p = p[4:]
    elif low.startswith("\\systemroot\\"):
        p = root + p[len("\\systemroot"):]
    elif low.startswith("%systemroot%"):
        p = root + p[len("%systemroot%"):]
    elif not (len(p) > 1 and p[1] == ":") and not p.startswith("\\\\"):
        p = root.rstrip("\\") + "\\" + p.lstrip("\\")
    return Path(p)


@dataclass(frozen=True)
class DriverFile:
    path: str
    version: "str | None"
    machine: "str | None"

    def words(self) -> str:
        if self.version is None:
            return f"libusb0.sys={NOT_READABLE}" + (f" ({self.path})" if self.path else "")
        arch = f", {self.machine}" if self.machine else ""
        return f"libusb0.sys={self.version} ({self.path}{arch})"


def driver_file_from(image_path: "str | None",
                     read_bytes: Callable[[Path], bytes] = lambda p: p.read_bytes(),
                     system_root: "str | None" = None) -> DriverFile:
    """The libusb0 service's driver file, its version and architecture; never raises."""
    path = image_path_to_file(image_path or "", system_root) if image_path else None
    if path is None:
        return DriverFile("", None, None)
    try:
        data = read_bytes(path)
    except Exception:      # noqa: BLE001 - a log line never blocks anything
        return DriverFile(str(path), None, None)
    return DriverFile(str(path), pe_file_version(data), pe_machine(data))


# --------------------------------------------------------------------------- whether to advise

def _parts(version: "str | None") -> "tuple[int, ...] | None":
    try:
        return tuple(int(x) for x in str(version).split("."))
    except (TypeError, ValueError):
        return None


#: The libusb-win32 kernel drivers with the hang of libusb-win32 issue 77 (a bulk read that ends
#: on a packet boundary waits until its timeout): the rewritten transfer code of 1.3.0.0 up to
#: 1.4.0.0, fixed in 1.4.0.1 (released as 1.4.0.2). 1.4.0.0 is what ChromIQ installed before
#: issue 226, what Zadig 2.9 installs, and what ArgyllCMS 3.5.0 ships for ARM64.
AFFECTED_FROM = (1, 3)
FIXED_IN = (1, 4, 0, 1)


def driver_update_advised(version: "str | None", machine: "str | None") -> bool:
    """True when the loaded libusb0.sys is one of the versions with the issue 77 hang and
    "Reinstall Driver" installs one without it: 1.2.7.3 on x86 and x64, 1.4.0.2 on ARM64.

    Review of 4.3.118 (S1): the same rule on every architecture, so that the window's sentence
    ("this version is known to ...") is true wherever it is shown. An unknown version or
    architecture never advises anything."""
    v = _parts(version)
    if v is None or machine not in ("x64", "x86", "arm64"):
        return False
    return AFFECTED_FROM <= v < FIXED_IN


#: The engine's "instrument" event names the model ("X-Rite i1 Pro 2"); which USB device that is
#: (`core.usb_driver_installer.KNOWN_COLORIMETERS`). Words in order of the more specific first.
_MODEL_IDS = (
    ("i1pro3", ("0765", "6009")),
    ("i1pro", ("0971", "2000")),          # i1 Pro and i1 Pro 2 share one id
    ("i1studio", ("0765", "6008")),
    ("colormunki", ("0971", "2007")),     # Photo / Design; the Display is HID and never here
    ("dtp20", ("0765", "d020")),
)


def usb_ids_for_model(model: "str | None") -> "tuple[str, str] | None":
    """The (vid, pid) of the instrument the engine named, or None when it is not one ChromIQ
    knows on USB."""
    m = "".join(str(model or "").lower().split())
    if not m:
        return None
    for word, ids in _MODEL_IDS:
        if word in m:
            return ids
    return None


def instrument_driver_advised(ids: "tuple[str, str] | None",
                              instances: "Iterable[tuple[str, str, str, str]]",
                              driver: "DriverFile") -> bool:
    """Review of 4.3.118 (S2): advise only when THE instrument that timed out is attached and
    bound to libusb-win32, and the libusb0.sys it runs on is affected. Another device on an old
    libusb0 (an i1iO table) next to an instrument on another driver is never the instrument's
    problem. UNKNOWN IS NO: an instrument ChromIQ cannot name, no attached instance of it, or a
    registry that cannot be read gives no advice, because the paragraph tells the person to
    replace a driver, and the window's own Retry advice stands either way. Pure."""
    if ids is None:
        return False
    services = [str(svc or "").strip().lower()
                for vid, pid, svc, _drv in instances if (vid, pid) == ids]
    if not services or any(s != "libusb0" for s in services):
        return False
    return driver_update_advised(driver.version, driver.machine)


# --------------------------------------------------------------------------- the device lines

@dataclass(frozen=True)
class BoundDevice:
    vid: str
    pid: str
    name: str
    service: str
    values: "tuple[tuple[str, str], ...]"   # CLASS_VALUES in order, "not readable" if missing

    def words(self) -> str:
        head = f"{self.vid}:{self.pid}" + (f" {self.name}" if self.name else "")
        rest = " ".join(f'{k}="{v}"' for k, v in self.values)
        return f"{head}: service={self.service or NOT_READABLE} {rest}"


def bound_devices(instances: "Iterable[tuple[str, str, str, str]]",
                  class_values: Callable[[str], "dict[str, str] | None"],
                  known: "dict[tuple[str, str], str]",
                  service: str = "libusb0") -> "list[BoundDevice]":
    """One entry per attached device instance bound to *service*, or known to ChromIQ.

    *instances* yields ``(vid, pid, service, driver_key)`` for every PRESENT instance
    (lower-case vid and pid); *class_values(driver_key)* returns that driver key's values, or
    None when it cannot be read. Pure."""
    out: "list[BoundDevice]" = []
    seen = set()
    for vid, pid, svc, driver in instances:
        svc_l = str(svc or "").strip().lower()
        name = known.get((vid, pid), "")
        if svc_l != service and not name:
            continue
        key = (vid, pid, svc_l, driver)
        if key in seen:
            continue
        seen.add(key)
        vals = None
        if driver:
            try:
                vals = class_values(driver)
            except Exception:      # noqa: BLE001
                vals = None
        vals = vals or {}
        out.append(BoundDevice(vid, pid, name, str(svc or "").strip(),
                               tuple((k, str(vals.get(k)) if vals.get(k) not in (None, "")
                                      else NOT_READABLE) for k in CLASS_VALUES)))
    return out


def report_lines(when: str, devices: "list[BoundDevice]", driver: DriverFile) -> "list[str]":
    """The app-log lines: one per device, the driver file in each (pure)."""
    file_words = driver.words()
    if not devices:
        return [f"USB driver ({when}): no libusb-win32 device or known instrument attached; "
                f"{file_words}"]
    return [f"USB driver ({when}): {d.words()} {file_words}" for d in devices]


# --------------------------------------------------------------------------- Windows

def _reg_values(winreg, path: str) -> "dict[str, str]":
    out = {}
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as key:
        i = 0
        while True:
            try:
                name, value, _ = winreg.EnumValue(key, i)
            except OSError:
                break
            i += 1
            out[name] = value
    return out


def _present_instances(winreg) -> "list[tuple[str, str, str, str]]":
    from core.usb_driver_installer import (
        _instance_id, present_usb_instance_ids, usb_ids_in_instance)
    present = present_usb_instance_ids()
    out = []
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _ENUM_USB) as base:
        i = 0
        while True:
            try:
                combo = winreg.EnumKey(base, i)
            except OSError:
                break
            i += 1
            try:
                dev = winreg.OpenKey(base, combo)
            except OSError:
                continue
            with dev:
                j = 0
                while True:
                    try:
                        inst = winreg.EnumKey(dev, j)
                    except OSError:
                        break
                    j += 1
                    iid = _instance_id(combo, inst)
                    if present is not None and iid not in present:
                        continue
                    ids = usb_ids_in_instance(iid)
                    if ids is None:
                        continue
                    try:
                        vals = _reg_values(winreg, _ENUM_USB + "\\" + combo + "\\" + inst)
                    except OSError:
                        vals = {}
                    out.append((ids[0], ids[1], str(vals.get("Service") or ""),
                                str(vals.get("Driver") or "")))
    return out


def _known_devices() -> "dict[tuple[str, str], str]":
    from core.usb_driver_installer import (
        HID_COLORIMETERS, ISIS_DEVICE, KNOWN_COLORIMETERS, TABLE_DEVICE)
    known = {**KNOWN_COLORIMETERS, **HID_COLORIMETERS}
    for table in (TABLE_DEVICE, ISIS_DEVICE):
        for k, v in table.items():
            known.setdefault(k, v)
    return known


def libusb0_driver_file_now() -> DriverFile:
    """The driver file the libusb0 service loads on this computer; never raises."""
    if sys.platform != "win32":
        return DriverFile("", None, None)
    try:
        import winreg
        image = _reg_values(winreg, _LIBUSB0_SERVICE).get("ImagePath")
    except Exception:      # noqa: BLE001 - no libusb0 service: never installed
        image = None
    if not image:
        # The service writes no ImagePath when its INF names the default place.
        root = os.environ.get("SystemRoot") or r"C:\Windows"
        candidate = Path(root) / "System32" / "drivers" / "libusb0.sys"
        image = str(candidate) if candidate.exists() else None
    return driver_file_from(image)


def report_lines_now(when: str) -> "list[str]":
    """The lines for this computer, now; [] off Windows. Never raises."""
    if sys.platform != "win32":
        return []
    try:
        import winreg
        driver = libusb0_driver_file_now()
        devices = bound_devices(
            _present_instances(winreg),
            lambda key: _reg_values(winreg, _CLASS + "\\" + key),
            _known_devices())
        return report_lines(when, devices, driver)
    except Exception as exc:      # noqa: BLE001
        return [f"USB driver ({when}): {NOT_READABLE} ({type(exc).__name__}: {exc})"]


def log_usb_drivers(when: str) -> None:
    """Write the lines into the app log (Windows only); never raises."""
    try:
        for line in report_lines_now(when):
            log.info("%s", line)
    except Exception:      # noqa: BLE001
        log.debug("USB driver lines not written", exc_info=True)


def driver_update_advised_now(model: "str | None" = None) -> "tuple[bool, DriverFile]":
    """Whether the instrument *model* (the engine's name for it) should get the newer driver,
    and the libusb0.sys file; never raises (False when anything cannot be read)."""
    try:
        if sys.platform != "win32":
            return False, DriverFile("", None, None)
        import winreg
        f = libusb0_driver_file_now()
        ids = usb_ids_for_model(model)
        if ids is None:
            return False, f
        return instrument_driver_advised(ids, _present_instances(winreg), f), f
    except Exception:      # noqa: BLE001
        return False, DriverFile("", None, None)
