# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""The i1iSis on USB: an FTDI serial chip, opened as i1Profiler opens it.

The FTDI packet handling and the pyusb error handling follow the i1iO
table's (its own copy: the app never imports the table package); the set-up
is the i1iSis's own,
byte for byte as recorded (`facts.SETUP`, `facts.DTR_PULSE`).

Every write passes the gate once more here, at the wire (`lines.check_bytes`)
with the session's box, whoever called it.
"""
from __future__ import annotations

import sys
import time

from core.logger import get_logger

from . import facts as F
from .lines import Box, ForbiddenLine, check_bytes

log = get_logger(__name__)


class TransportError(Exception):
    """The USB link failed. Nothing more is sent."""


class NotFound(Exception):
    """No i1iSis could be opened; *problem* says why (for the log and the
    message id), *candidates* what was seen."""

    def __init__(self, problem: str, detail: str = "",
                 seen: "list[str] | None" = None):
        super().__init__(f"{problem}: {detail}" if detail else problem)
        self.problem = problem
        self.detail = detail
        #: every X-Rite device seen on USB, for the log ("0971:2007, shape:
        #: ..."); never a serial number
        self.seen = list(seen or [])


class Transport:
    """What the session needs from a link: write one line, read bytes."""

    box: "Box | None" = None
    usb_pid: "int | None" = None

    def write(self, data: bytes) -> None:
        raise NotImplementedError

    def read(self, timeout: float) -> bytes:
        raise NotImplementedError

    def now(self) -> float:
        return time.monotonic()

    def sleep(self, s: float) -> None:
        time.sleep(s)

    def close(self) -> None:
        pass


def _strip_ftdi(packet: bytes) -> bytes:
    """FTDI puts two status bytes before every 64-byte packet's payload
    (the same chip as the i1iO table's; its own copy, so the app never
    imports the table package)."""
    return b"".join(packet[i + 2:i + 64] for i in range(0, len(packet), 64))


#: FTDI line-status bits that mean bytes were lost or damaged on the serial
#: side: overrun 0x02, parity 0x04, framing 0x08, break 0x10, RX FIFO 0x80.
LINE_ERROR_BITS = 0x9E


def _check_line_status(packet: bytes) -> None:
    for i in range(0, len(packet), 64):
        if len(packet) > i + 1 and packet[i + 1] & LINE_ERROR_BITS:
            raise TransportError(f"the i1iSis's USB chip reports a line "
                                 f"error (status 0x{packet[i + 1]:02x})")


class FtdiIsis(Transport):
    """The real i1iSis through pyusb."""

    def __init__(self, dev, usb_core, usb_util, timeout_codes=()):
        self.dev, self._core, self._util = dev, usb_core, usb_util
        self._timeout_error = getattr(usb_core, "USBTimeoutError", None)
        self._timeout_codes = tuple(timeout_codes)
        self._claimed = False
        self._closed = False
        self.usb_pid = getattr(dev, "idProduct", None)

    def _is_timeout(self, exc) -> bool:
        if (self._timeout_error is not None
                and isinstance(exc, self._timeout_error)):
            return True
        if getattr(exc, "errno", None) in (60, 110):
            return True
        return bool(self._timeout_codes) and getattr(
            exc, "backend_error_code", None) in self._timeout_codes

    def setup(self) -> None:
        """Claim the interface and send the recorded FTDI set-up and DTR
        pulse. No i1iSis command is sent here."""
        USBError = self._core.USBError
        try:
            try:
                self.dev.get_active_configuration()
            except USBError as exc:
                if "Configuration not set" not in str(exc):
                    raise
                self.dev.set_configuration()
            self._util.claim_interface(self.dev, 0)
            self._claimed = True
            for req, val, idx in F.SETUP.value:
                self.dev.ctrl_transfer(0x40, req, val, idx, None, 1000)
            for (req, val, idx), wait in F.DTR_PULSE.value:
                self.dev.ctrl_transfer(0x40, req, val, idx, None, 1000)
                if wait:
                    time.sleep(wait)
        except USBError as exc:
            err = TransportError("could not set up the i1iSis's USB link ("
                                 f"{getattr(exc, 'strerror', None) or type(exc).__name__})")
            err.usb_error = exc
            raise err from None

    def write(self, data: bytes) -> None:
        if self.box is None:
            raise ForbiddenLine("no box: the session has not set one")
        check_bytes(data, self.box)          # the gate again, at the wire
        try:
            n = self.dev.write(F.EP_OUT.value, data, 1000)
        except self._core.USBError as exc:
            raise TransportError("USB write failed ("
                                 f"{getattr(exc, 'strerror', None) or type(exc).__name__})") from None
        if n != len(data):
            raise TransportError(f"USB write sent {n} of {len(data)} bytes")

    def read(self, timeout: float) -> bytes:
        try:
            raw = bytes(self.dev.read(F.EP_IN.value, 4096,
                                      max(1, int(timeout * 1000))))
        except self._core.USBError as exc:
            if self._is_timeout(exc):
                return b""
            raise TransportError("USB read failed ("
                                 f"{getattr(exc, 'strerror', None) or type(exc).__name__})") from None
        _check_line_status(raw)
        return _strip_ftdi(raw)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        steps = [lambda: self._util.dispose_resources(self.dev)]
        if self._claimed:
            steps.insert(0, lambda: self._util.release_interface(self.dev, 0))
        for step in steps:
            try:
                step()
            except Exception:      # noqa: BLE001 - closing never raises
                pass


# ---- finding the i1iSis -------------------------------------------------------

#: i1iSis models by USB product id (only the XL is recorded)
KNOWN_PIDS = {F.PID_XL.value: "i1iSis XL"}
#: other X-Rite devices on vendor id 0971 that are NOT an i1iSis and are
#: never opened here: the i1Pro family and the i1iO table
def _known_other_xrite() -> "dict[int, str]":
    """The X-Rite instruments that are known NOT to be an i1iSis (the
    i1iO table, and every X-Rite product id ArgyllCMS knows,
    `core.argyll_instruments.ARGYLL_USB_IDS`): never offered as an i1iSis
    (safety review, 2026-12-04)."""
    out = {0x2004: "i1iO table"}
    try:
        from core.argyll_instruments import ARGYLL_USB_IDS
        out.update({pid: name for (vid, pid), name in ARGYLL_USB_IDS.items()
                    if vid == F.VID.value and pid not in KNOWN_PIDS})
    except Exception:      # noqa: BLE001 - the two recorded ones at least
        out[0x2000] = "i1Pro / i1Pro 2"
    return out


#: never opened here: the i1Pro family, the i1iO table, the other X-Rite
#: instruments ArgyllCMS knows (i1 Monitor, i1 Display 2, Huey, ColorMunki)
NOT_ISIS_PIDS = _known_other_xrite()

#: X-Rite's two USB vendor ids: 0971 (the i1iSis XL's) and 0765 (X-Rite's newer one, the
#: i1Pro 3's). An i1iSis model ChromIQ does not know may carry either (review of 4.3.93, M2:
#: never refuse a model), so both are looked at; only 0971:2006 is a KNOWN i1iSis.
XRITE_VIDS = (F.VID.value, 0x0765)


def _known_other_xrite_ids() -> "dict[tuple[int, int], str]":
    """`NOT_ISIS_PIDS` by (vendor id, product id), for both X-Rite vendor ids: every X-Rite id
    ArgyllCMS knows (on 0765 the i1Pro 3, i1Studio, i1Display Pro, Huey, DTPs) and the table."""
    out = {(F.VID.value, pid): name for pid, name in NOT_ISIS_PIDS.items()}
    try:
        from core.argyll_instruments import ARGYLL_USB_IDS
        out.update({(vid, pid): name for (vid, pid), name in ARGYLL_USB_IDS.items()
                    if vid in XRITE_VIDS
                    and not (vid == F.VID.value and pid in KNOWN_PIDS)})
    except Exception:      # noqa: BLE001 - the 0971 ones at least
        pass
    return out


NOT_ISIS_IDS = _known_other_xrite_ids()


def _ids(dev) -> "tuple[int, int]":
    return (getattr(dev, "idVendor", None), getattr(dev, "idProduct", None))


def shape_matches(dev) -> "list[str]":
    """The recorded i1iSis XL's USB shape (one vendor interface, bulk 0x02
    and 0x81 of 64 bytes); the list of what differs. Reads cached
    descriptors only, never the serial number."""
    problems = []
    try:
        intfs = list(dev[0])
        if len(intfs) != 1:
            problems.append(f"{len(intfs)} interfaces")
        intf = intfs[0]
        cls = (intf.bInterfaceClass, intf.bInterfaceSubClass,
               intf.bInterfaceProtocol)
        if cls != (0xFF, 0xFF, 0xFF):
            problems.append(f"interface class {cls}")
        eps = sorted((e.bEndpointAddress, e.bmAttributes & 3,
                      e.wMaxPacketSize) for e in intf.endpoints())
        if eps != [(0x02, 2, 64), (0x81, 2, 64)]:
            problems.append(f"endpoints {eps}")
    except Exception as exc:     # noqa: BLE001
        problems.append(f"descriptors unreadable ({type(exc).__name__})")
    return problems


def can_talk_to(dev) -> bool:
    """The part of the shape the drive needs: bulk OUT 0x02 and bulk IN 0x81
    on interface 0 (a different interface class or count is tried)."""
    try:
        eps = {(e.bEndpointAddress, e.bmAttributes & 3)
               for e in list(dev[0])[0].endpoints()}
    except Exception:     # noqa: BLE001
        return False
    return {(0x02, 2), (0x81, 2)} <= eps


def seen_line(dev) -> str:
    """One X-Rite device for the log: its ids and how its shape differs."""
    vid = getattr(dev, "idVendor", None) or F.VID.value
    pid = getattr(dev, "idProduct", 0) or 0
    shape = shape_matches(dev)
    return (f"{vid:04x}:{pid:04x}"
            + (f" ({NOT_ISIS_IDS[(vid, pid)]})" if (vid, pid) in NOT_ISIS_IDS else "")
            + (f", shape differs: {'; '.join(shape)}" if shape else
               ", shaped like the recorded i1iSis XL"))


def candidates(devices) -> "tuple[list, list, list]":
    """(known i1iSis devices, possible other i1iSis models, other X-Rite
    devices) among pyusb *devices*. A possible model is an X-Rite device
    that is not a known other X-Rite device and has the two bulk endpoints
    the drive talks through (its shape may otherwise differ): it is opened
    only when the person says it is an i1iSis (never refused, never
    assumed). The third list holds the X-Rite devices the drive cannot talk
    to, for the log and the message."""
    known, maybe, other = [], [], []
    for d in devices:
        vid, pid = _ids(d)
        if vid not in XRITE_VIDS:
            continue
        if vid == F.VID.value and pid in KNOWN_PIDS:
            known.append(d)
        elif (vid, pid) not in NOT_ISIS_IDS and can_talk_to(d):
            maybe.append(d)
        elif (vid, pid) not in NOT_ISIS_IDS:
            other.append(d)
    return known, maybe, other


def open_isis(allow_unknown_model: bool = False,
              system: "str | None" = None) -> FtdiIsis:
    """Find and open the i1iSis through ChromIQ's own USB route (the one
    the i1iO table uses: the bundled libusb-1.0, or on Windows libusb0).
    Sends only the FTDI set-up. Raises NotFound with a problem word."""
    import core.usb_library as usb_library
    system = system or sys.platform
    if system == "win32" and usb_library.table_drive_impossible_here():
        # REVIEW OF 4.3.93, M1: the x64 ChromIQ on a Windows for ARM PC cannot load the ARM64
        # libusb0.dll, whatever driver the i1iSis has, so no driver offer can help: said FIRST,
        # before the driver check, as the i1iO table does (`job.py`, review WIN2 F-S1)
        raise NotFound("no-usb", "libusb0-does-not-load-arm64")
    driver = windows_driver_state() if system == "win32" else None
    if driver is not None and driver_missing(*driver):
        # Windows: a known i1iSis is here and libusb-win32 does not hold it (X-Rite's driver,
        # or none). Said before anything is opened, as the i1iO table does
        # (`session_table.open_table`); the Instrument drivers window can install it.
        raise NotFound("driver-missing", driver[0])
    if driver is not None and driver[0] != "libusb0":
        # No known i1iSis with libusb-win32. An X-Rite device ChromIQ does not know, connected
        # without that driver, may be another i1iSis model (review of 4.3.93, M2): its ids go
        # into the app log, and the Instrument drivers window lists it as possibly an i1iSis
        # SAFETY REVIEW S1: looked up and logged here (read only), but offered only when the
        # search below finds no usable i1iSis, so a working device is always tried first
        unknown = windows_unknown_without_driver()
        if unknown:
            log.info("i1iSis drive: X-Rite devices ChromIQ does not know, connected without "
                     "libusb-win32: %s", ", ".join(unknown))
    else:
        unknown = []
    tb = usb_library.table_backend(system)
    if tb.backend is None:
        if driver is not None and driver[0] == "libusb0" \
                and tb.problem == "no-libusb0-dll":
            # Windows lists the driver, but its libusb0.dll is missing: installing it again
            # puts the file back (the table's M-I1IO-DRIVE-TABLE-DRIVER-FILE case)
            raise NotFound("driver-file", tb.problem)
        if unknown:
            # nothing could be searched, so nothing usable was found
            raise NotFound("driver-missing-unknown", ", ".join(unknown))
        raise NotFound("no-usb", tb.problem or "no backend")
    import usb.core
    import usb.util
    try:
        devices = [d for vid in XRITE_VIDS
                   for d in usb.core.find(find_all=True, idVendor=vid, backend=tb.backend)]
    except Exception as exc:        # noqa: BLE001 - said by its problem word
        raise NotFound("find", type(exc).__name__) from None
    known, maybe, other = candidates(devices)
    seen = [seen_line(d) for d in devices
            if getattr(d, "idVendor", None) in XRITE_VIDS]
    chosen = known + (maybe if allow_unknown_model else [])
    if not chosen:
        if maybe:
            raise NotFound("maybe-other-model",
                           ", ".join(f"{getattr(d, 'idVendor', 0):04x}:"
                                     f"{getattr(d, 'idProduct', 0):04x}"
                                     for d in maybe), seen)
        if unknown:
            # no known and no possible i1iSis answered through libusb-win32, and an X-Rite
            # device ChromIQ does not know is connected without it (safety review S1)
            raise NotFound("driver-missing-unknown", ", ".join(unknown), seen)
        if other:
            raise NotFound("other-shape",
                           ", ".join(f"{getattr(d, 'idVendor', 0):04x}:"
                                     f"{getattr(d, 'idProduct', 0):04x}"
                                     for d in other), seen)
        raise NotFound("none", "", seen)
    if len(chosen) > 1:
        raise NotFound("several", str(len(chosen)), seen)
    dev = chosen[0]
    t = FtdiIsis(dev, usb.core, usb.util,
                 timeout_codes=usb_library.LIBUSB0_TIMEOUT_CODES
                 if tb.kind == "libusb0" else ())
    try:
        t.setup()
    except TransportError as exc:
        t.close()
        raise NotFound("claim", str(exc), seen) from None
    except BaseException:
        t.close()
        raise
    return t


def windows_driver_state() -> "tuple[str, dict]":
    """The i1iSis's driver on this Windows computer, as the Instrument drivers window reads it
    (`core.usb_driver_installer.isis_driver_state_now`; read only, never raises)."""
    try:
        import core.usb_driver_installer as inst
        return inst.isis_driver_state_now()
    except Exception as exc:      # noqa: BLE001 - cannot tell: the opening decides
        return "cannot_tell", {"why": type(exc).__name__}


def windows_unknown_without_driver() -> "list[str]":
    """The connected X-Rite devices that may be an i1iSis model ChromIQ does not know and lack
    libusb-win32, as "vid:pid" (`core.usb_driver_installer.possible_isis_without_driver_now`;
    read only, never raises; empty when Windows could not say what is connected)."""
    try:
        import core.usb_driver_installer as inst
        return list(inst.possible_isis_without_driver_now())
    except Exception:      # noqa: BLE001 - nothing claimed: the opening decides
        return []


def driver_missing(state: str, detail: dict) -> bool:
    """True when a known i1iSis is connected without libusb-win32: X-Rite's driver (or another)
    holds it, or it has none. Not when it is not connected, or Windows could not be asked: then
    the opening itself says what it finds."""
    if state == "vendor_driver":
        return True
    return (state == "none" and bool(detail.get("seen"))
            and detail.get("present", True) is not False)


def usb_summary(t: Transport) -> str:
    """For the log: USB ids and chip revision; never the serial number."""
    dev = getattr(t, "dev", None)
    if dev is None:
        return "simulated i1iSis"
    return (f"USB {getattr(dev, 'idVendor', 0):04x}:"
            f"{getattr(dev, 'idProduct', 0):04x}, bcdDevice "
            f"{getattr(dev, 'bcdDevice', 0):04x}")
