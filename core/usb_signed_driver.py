r"""Windows on ARM: the Microsoft-signed libusb0 driver, assigned to one instrument by ChromIQ itself.

Windows on ARM refuses the driver package that wdi-simple makes on the spot, because it is signed
only by its own certificate (0xE0000243, `core/usb_driver_installer.py`). The unchanged package of
libusb-win32 is signed by Microsoft and accepted, also with Secure Boot on; but its .inf names none
of the instruments, so Windows does not choose it by itself. A program can: `DiInstallDevice` with
the package's one driver selected for the device. Measured 2026-12-31 with a real i1Studio in a
Windows 11 ARM64 virtual machine, Secure Boot on, test signing off. This module is the Python form
of the reviewed `assign_libusb0_driver.ps1` of that day, with the same checks and refusals.

TWO HALVES, ONE SET OF CHECKS. `look()` (normal user, changes nothing) says what would happen;
`run_if_asked()` is ChromIQ started again as administrator with ``--assign-signed-usb-driver
VID:PID``. The second half looks again by itself and believes nothing it was told but the USB ID.

WHY IN CHROMIQ AND NOT IN A POWERSHELL HELPER: no script policy can block it, nothing is compiled at
run time and no PowerShell is started as administrator (what virus scanners look for), nothing is
downloaded, no window is hidden, and Windows' permission window names ChromIQ. The answer is the
exit code (`pack` / `unpack`): the elevated half writes no file a normal user can reach.

EVERY libusb0 PACKAGE SHARES ONE WINDOWS SERVICE AND ONE LOADED DRIVER FILE. So another package of
that name on the computer (ChromIQ's own older one, ArgyllCMS's, Zadig's) stops everything here
before anything is changed: ours could take its place for all instruments that use it.

Standard library only, and importable everywhere: `main.py` calls `run_if_asked` before Qt.
A NEWER PACKAGE: put its folder in the place of the old one in `vendor/libusb-win32-signed/`, add
its line at the TOP of `APPROVED_PACKAGES` and KEEP THE OLD LINES: a computer that has an older one
is known by them. Their files are not needed: going back after a failure uses the package that
Windows itself has kept (`assign`), and nothing here installs an older one. `ChromIQWin.spec` and
`usb_driver_app.spec` read this table, so nothing changes there; `tests/test_signed_usb_driver.py`
checks table, folder and hashes.
"""
from __future__ import annotations

import ctypes
import hashlib
import logging
import os
import re
import sys
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import NamedTuple

SERVICE = "libusb0"
ARGUMENT = "--assign-signed-usb-driver"
#: The same for taking it away again. ChromIQ itself has no button for it, the small driver
#: program (usb_driver_app/) has.
ARGUMENT_REMOVE = "--remove-signed-usb-driver"
SIGNER = "Microsoft Windows Hardware Compatibility Publisher"
PROVIDER = "libusb-win32"
#: The one device the official .inf names: a package without it is somebody's own.
OFFICIAL_ID = "VID_0B05&PID_190E"
#: Windows' problem codes: a device without a driver, and a driver that Windows does not let run.
PROBLEM_NO_DRIVER = 28


@dataclass(frozen=True)
class ApprovedPackage:
    version: str
    #: path inside the package -> SHA-256. Exactly the files that are shipped and copied.
    files: "dict[str, str]"
    signer: str = SIGNER

    @property
    def inf_hash(self) -> str:
        return self.files["libusb0.inf"]


#: THE PACKAGES CHROMIQ ACCEPTS, NEWEST FIRST. The first one is the one it ships and installs; the
#: others were installed by earlier versions, and a computer that has one is fine as it is.
APPROVED_PACKAGES = (
    # Made for one fault of 1.5.0.0: a control write that timed out was reported as sent
    # (https://github.com/mcuee/libusb-win32/issues/85).
    # https://github.com/mcuee/libusb-win32/releases/tag/release_1.5.0.1
    # libusb-win32-bin-1.5.0.1.zip, SHA-256
    # db20ffdce927404d7d0a908ff7a4e2ef3a2b4936503c7363de8faa3199c51aab
    ApprovedPackage("1.5.0.1", {
        "libusb0.inf": "cd8e31d142c87e6c8a5d880f96daca132120f071cf18319dc787c0002a23f6af",
        "libusb0.cat": "fa5862f4c788d1bef664aed27a3ad7feae22d9aa7eb5fcd7377f05c22b99710e",
        "arm64/libusb0.sys": "c878dbe5fe716dbaf5ec58b4b17fa68896f44f6ab77b31e1e0bd5cd0c148cf7c",
        "arm64/libusb0.dll": "f033ba886d7081db7e219487e9a8167be1233d70b1d6fb24138ddec666e1ad73",
    }),
    # ChromIQ 4.3.144 to 4.3.148, and the first standalone program. Recognised, not shipped.
    # https://github.com/mcuee/libusb-win32/releases/tag/release_1.5.0.0
    # libusb-win32-bin-1.5.0.0.zip, SHA-256
    # 349b22ec7be75ccfb2db239e229d08225ce52f0f9cd9a3ffd7c098458a6cb30d
    ApprovedPackage("1.5.0.0", {
        "libusb0.inf": "f077f0ac48548b75b3a0ba4c3c6e009f5a1f5d9232b524a9dd97857d109c2459",
        "libusb0.cat": "d245e03ff358ffea2710baec29c290143fe6991294a27e2f7fb5d6d1f3375666",
        "arm64/libusb0.sys": "410f46f92b5ad4e4c4d5918185ab21194968cfb88cfe2fd633ebda67b2d2ee4e",
        "arm64/libusb0.dll": "d6411cadf62bc795cf372c08989e3d3bf148a88b2b550ee756000892914b5a8b",
    }),
)

#: Where the packages are, in the repository and in the built app alike: one folder per version.
PACKAGES_FOLDER = "vendor/libusb-win32-signed"


def package_dir(package: "ApprovedPackage | None" = None) -> Path:
    from core.resource_path import resource_path
    return Path(resource_path(PACKAGES_FOLDER)) / (package or APPROVED_PACKAGES[0]).version


def package_problem(folder: Path, package: "ApprovedPackage | None" = None) -> str:
    """"" when every file is there and is exactly the approved one."""
    try:
        _read_package(folder, package or APPROVED_PACKAGES[0])
        return ""
    except (OSError, ValueError) as exc:
        return str(exc)


def _read_package(folder: Path, package: ApprovedPackage) -> "dict[str, bytes]":
    """The files, read ONCE and checked: what is checked is what is written afterwards."""
    out = {}
    for rel, want in package.files.items():
        data = (Path(folder) / rel).read_bytes()
        if hashlib.sha256(data).hexdigest() != want:
            raise ValueError(f"{rel} is not the approved file")
        out[rel] = data
    return out


# ---- the answer -------------------------------------------------------------------------

class Ending(Enum):
    """What the signed way ended with. The number travels in the exit code: never renumber."""
    DONE = 0                     # the driver is assigned and runs
    ALREADY = 1                  # the instrument has this very driver and it runs
    READY = 2                    # only from `look`: nothing speaks against it
    OTHER_PACKAGE = 3            # another libusb0 package or file is in use on this computer
    OTHER_LIBUSB0 = 4            # the instrument itself is on another libusb0 package, and runs
    OTHER_DRIVER = 5             # the instrument has another driver
    NOT_RUNNING = 6              # it has this very driver, but Windows does not start it
    NEWER_THERE = 7              # a newer official package is in Windows
    NOT_CONNECTED = 8
    SEVERAL = 9                  # more than one with this ID
    NOT_ALLOWED = 10             # not an instrument of the lists
    NOT_THIS_WINDOWS = 11        # not ARM64, or older than Windows 11
    NOT_ADMIN = 12
    BAD_PACKAGE = 13             # files missing or changed, or the signature is not the one
    NOT_ACCEPTED = 14            # Windows refused to add the package
    FAILED_UNCHANGED = 15        # the assignment failed before it touched the instrument
    FAILED_RESTORED = 16         # it failed and the instrument is as it was before
    FAILED_NOT_RESTORED = 17     # it failed and the instrument is NOT as it was before
    RESTART = 18                 # Windows finishes this only after a restart
    UNEXPECTED = 19              # an error of our own: nothing is known
    NOTHING_TO_REMOVE = 20       # `remove`: the instrument is not on a signed package


_CODE_BASE = 0x100


def pack(ending: Ending, error: int = 0) -> int:
    """The exit code: which ending, and Windows' own error number if there was one. A setup error
    (0xE0000243) and a plain one (5) both fit; an ordinary program's exit codes never look so."""
    if ending is Ending.DONE:
        return 0
    setup = 1 if (error & 0xFFFF0000) == 0xE0000000 else 0
    return ((_CODE_BASE + ending.value) << 17) | (setup << 16) | (error & 0xFFFF)


def unpack(code: "int | None") -> "tuple[Ending | None, int]":
    """(ending, Windows' error); (None, code) when our own half did not write that code."""
    if code == 0:
        return Ending.DONE, 0
    if code is None:
        return None, 0
    try:
        ending = Ending((code >> 17) - _CODE_BASE)
    except ValueError:
        return None, code
    error = code & 0xFFFF
    return ending, (0xE0000000 | error) if code & 0x10000 else error


class WindowsError_(Exception):
    """A Windows call that failed, with its error number."""

    def __init__(self, what: str, code: int):
        super().__init__(f"{what}: 0x{code & 0xFFFFFFFF:08X}")
        self.code = code & 0xFFFFFFFF


# ---- what is on the computer ------------------------------------------------------------

class Node(NamedTuple):
    """One USB device instance. `present`: attached now; Windows remembers the others."""
    instance: str
    vid: str
    pid: str
    service: str
    inf: str
    version: str
    problem: int
    present: bool


class User(NamedTuple):
    """One device that runs through the driver file libusb0.sys, as its driver or as a filter:
    a USB device, or one interface of a composite one. *inf* is the package of the device."""
    instance: str
    inf: str


class Installed(NamedTuple):
    """One package in Windows (C:\\Windows\\INF\\oem*.inf) that installs a service libusb0."""
    inf: str
    hash: str
    provider: str
    version: str
    official: bool


@dataclass
class Look:
    """What `look` found. `node` is the instrument, `has` its official package, if any."""
    ending: Ending
    node: "Node | None" = None
    has: "Installed | None" = None
    installed: "list[Installed]" = field(default_factory=list)
    #: for the words: what else uses the name libusb0 ("ArgyllCMS", "libwdi", a file name...)
    other: str = ""
    #: What would stop an installation at this moment (OTHER_PACKAGE, NEWER_THERE), None if nothing.
    #: Then the driver of an instrument that has it is not taken away either: it could not come back.
    stop: "Ending | None" = None
    #: an installation moves another instrument to the newer driver file too
    moves: bool = False

    @property
    def removable(self) -> bool:
        return self.node is not None and self.has is not None and self.stop is None

    @property
    def other_is_argyll(self) -> bool:
        return self.other == "ArgyllCMS"


def _version(text: str) -> "tuple[int, ...]":
    try:
        return tuple(int(x) for x in text.split("."))
    except ValueError:
        return ()


def read_inf(data: bytes) -> str:
    for bom, enc in ((b"\xff\xfe", "utf-16"), (b"\xfe\xff", "utf-16"), (b"\xef\xbb\xbf", "utf-8-sig")):
        if data.startswith(bom):
            return data.decode(enc, "replace")
    return data.decode("latin-1")


def installs_libusb0(text: str) -> bool:
    return re.search(r'(?im)^\s*AddService\s*=\s*"?libusb0"?\s*(,|$)', text) is not None


def describe_inf(name: str, data: bytes, signer: "str | None") -> "Installed | None":
    """One .inf file as `Installed`; None when it installs no service libusb0. *signer* is who
    signed it, None without a valid signature."""
    text = read_inf(data).replace("\r\n", "\n")
    if not installs_libusb0(text):
        return None
    m = re.search(r'(?im)^\s*Provider\s*=\s*"?([^"\n;]+?)"?\s*(;.*)?$', text)
    provider = m.group(1).strip() if m else "unknown"
    if provider.startswith("%") and provider.endswith("%"):
        m = re.search(r'(?im)^\s*%s\s*=\s*"?([^"\n;]+?)"?\s*(;.*)?$' % re.escape(provider[1:-1]), text)
        provider = m.group(1).strip() if m else provider
    m = re.search(r"(?im)^\s*DriverVer\s*=[^,\n]*,\s*(\d+\.\d+\.\d+\.\d+)", text)
    version = m.group(1) if m else ""
    return Installed(name, hashlib.sha256(data).hexdigest(), provider, version,
                     signer == SIGNER and provider == PROVIDER and bool(version)
                     and OFFICIAL_ID in text.upper())


def allowed(vid: str, pid: str) -> bool:
    """The instruments, the i1iO table and the i1iSis, and never a serial adapter. That the table
    and the i1iSis carry the person's choice was checked by `install_winusb` before."""
    from core.usb_driver_installer import (
        ISIS_DEVICE, KNOWN_COLORIMETERS, TABLE_DEVICE, is_vendor_serial, possible_isis)
    key = (vid, pid)
    return not is_vendor_serial(vid, pid) and (
        key in KNOWN_COLORIMETERS or key in TABLE_DEVICE or key in ISIS_DEVICE
        or possible_isis(vid, pid))


def _conflict(installed: "list[Installed]", users: "list[User]", win) -> str:
    """What else uses the name libusb0, "" if nothing does."""
    others = [p for p in installed if not p.official]
    for p in others:
        if p.provider == "ArgyllCMS":
            return p.provider
    if others:
        return others[0].provider
    # Without another package, only a driver FILE can be lost, and only one that a device is on,
    # connected now or only remembered, as its driver or as a filter. Windows leaves the file behind when a package is removed,
    # and it remembers devices whose driver is long gone (met on the first real try, 2026-12-31).
    # So nothing is lost when no device is on it, when the file is gone, or when it is already
    # an approved one. A file that cannot be read counts as another one.
    ours = {p.inf.lower() for p in installed}
    if all(u.inf.lower() in ours for u in users):
        return ""
    path, digest = win.service_file()
    approved = {p.files["arm64/libusb0.sys"] for p in APPROVED_PACKAGES}
    return "" if not path or digest in approved else path


def _stop(installed: "list[Installed]", users: "list[User]", win,
          package: ApprovedPackage) -> "tuple[Ending | None, str]":
    """What speaks against adding *package* to this computer, whichever instrument it is for."""
    other = _conflict(installed, users, win)
    if other:
        return Ending.OTHER_PACKAGE, other
    if any(p.official and _version(p.version) > _version(package.version) for p in installed):
        return Ending.NEWER_THERE, ""
    return None, ""


class Found(NamedTuple):
    """One kind of connected instrument that ArgyllCMS reads through libusb0."""
    vid: str
    pid: str
    name: str
    look: Look


def instruments(win) -> "list[Found]":
    """The connected instruments that need the driver, and the state of each. Changes nothing.
    Only what ArgyllCMS itself uses: the i1iO table and the i1iSis are ChromIQ's own Betas."""
    from core.usb_driver_installer import KNOWN_COLORIMETERS
    ids = dict.fromkeys((n.vid, n.pid) for n in win.usb_nodes()
                        if n.present and (n.vid, n.pid) in KNOWN_COLORIMETERS)
    return [Found(*i, KNOWN_COLORIMETERS[i], look(*i, win)) for i in ids]


def look(vid: str, pid: str, win, package: "ApprovedPackage | None" = None) -> Look:
    """What the signed way would do for this instrument. Changes nothing."""
    package = package or APPROVED_PACKAGES[0]
    vid, pid = vid.lower(), pid.lower()
    if not allowed(vid, pid):
        return Look(Ending.NOT_ALLOWED)
    if not win.fits():
        return Look(Ending.NOT_THIS_WINDOWS)
    nodes = win.usb_nodes()
    here = [n for n in nodes if n.present and (n.vid, n.pid) == (vid, pid)]
    if not here:
        return Look(Ending.NOT_CONNECTED)
    if len(here) > 1:
        return Look(Ending.SEVERAL)
    node, installed = here[0], win.libusb0_packages()
    has = next((p for p in installed if p.official and p.inf.lower() == node.inf.lower()), None)
    out = Look(Ending.READY, node, has, installed)
    if (node.inf or node.service) and has is None:
        own = next((p for p in installed if p.inf.lower() == node.inf.lower()), None)
        out.other = own.provider if own else (node.service or node.inf)
        out.ending = (Ending.OTHER_LIBUSB0 if node.service.lower() == SERVICE and not node.problem
                      else Ending.OTHER_PACKAGE if node.service.lower() == SERVICE
                      else Ending.OTHER_DRIVER)
        return out
    users = win.libusb0_users()
    out.stop, out.other = _stop(installed, users, win, package)
    if has is not None and has.hash == package.inf_hash:
        out.ending = Ending.NOT_RUNNING if node.problem else Ending.ALREADY
        return out
    out.ending = out.stop or Ending.READY
    older = {p.inf.lower() for p in installed if p.official and p.hash != package.inf_hash}
    out.moves = any(u.inf.lower() in older and u.instance.upper() != node.instance.upper()
                    for u in users)
    return out


# ---- the elevated half ------------------------------------------------------------------

def assign(vid: str, pid: str, win, folder: Path, package: "ApprovedPackage | None" = None,
           ) -> "tuple[Ending, int]":
    """Look again, add the package, assign it, wait until the instrument runs with it; if that
    fails, put the instrument back. Returns the ending and Windows' error number."""
    package = package or APPROVED_PACKAGES[0]
    if not win.is_admin():
        return Ending.NOT_ADMIN, 0
    seen = look(vid, pid, win, package)
    if seen.ending is not Ending.READY:
        return seen.ending, 0
    oem = _oem_of(seen.installed, package)
    if not oem:
        try:
            files = _read_package(folder, package)
        except (OSError, ValueError):
            return Ending.BAD_PACKAGE, 0
        try:
            problem = win.add_package(files, package.signer)
        except WindowsError_ as exc:
            return Ending.NOT_ACCEPTED, exc.code
        if problem:
            return Ending.BAD_PACKAGE, 0
        oem = _oem_of(win.libusb0_packages(), package)
        if not oem:
            return Ending.NOT_ACCEPTED, 0
    error, changed = 0, True
    try:
        reboot = win.assign(seen.node.instance, oem)
        if reboot:
            return Ending.RESTART, 0
        if _wait(win, seen.node.instance, lambda n: _runs_on(n, oem)):
            return Ending.DONE, 0
    except WindowsError_ as exc:
        error, changed = exc.code, win.changed
    if not changed:
        return Ending.FAILED_UNCHANGED, error
    try:
        if seen.has is not None:
            back = win.assign(seen.node.instance, seen.has.inf)
            good = lambda n: _runs_on(n, seen.has.inf)      # noqa: E731
        else:
            back = win.no_driver(seen.node.instance)
            good = lambda n: not n.inf and n.problem == PROBLEM_NO_DRIVER      # noqa: E731
        if back:
            return Ending.RESTART, error
        restored = _wait(win, seen.node.instance, good)
    except WindowsError_ as exc:
        error, restored = error or exc.code, False
    return (Ending.FAILED_RESTORED if restored else Ending.FAILED_NOT_RESTORED), error


def remove(vid: str, pid: str, win) -> "tuple[Ending, int]":
    """Take the signed driver away from the instrument again, and only that one. The package stays
    in Windows: other instruments may use it, and alone it does nothing. Refused while something
    would stop the next installation: a working driver would be gone for good."""
    if not win.is_admin():
        return Ending.NOT_ADMIN, 0
    seen = look(vid, pid, win)
    if seen.node is None:
        return seen.ending, 0
    if seen.has is None:
        return Ending.NOTHING_TO_REMOVE, 0
    if seen.stop is not None:
        return seen.stop, 0
    try:
        if win.no_driver(seen.node.instance):
            return Ending.RESTART, 0
    except WindowsError_ as exc:
        return Ending.FAILED_NOT_RESTORED, exc.code
    gone = _wait(win, seen.node.instance, lambda n: n.inf.lower() != seen.has.inf.lower())
    return (Ending.DONE if gone else Ending.FAILED_NOT_RESTORED), 0


def _oem_of(installed: "list[Installed]", package: ApprovedPackage) -> str:
    return next((p.inf for p in installed if p.official and p.hash == package.inf_hash), "")


def _runs_on(node: Node, oem: str) -> bool:
    return (node.inf.lower() == oem.lower() and node.service.lower() == SERVICE
            and node.problem == 0)


def _wait(win, instance: str, good, tries: int = 24, pause: float = 0.5) -> bool:
    """Windows needs a moment to start the device with its new driver."""
    for n in range(tries):
        if n:
            win.sleep(pause)
        node = next((x for x in win.usb_nodes()
                     if x.present and x.instance.upper() == instance.upper()), None)
        if node is not None and good(node):
            return True
    return False


def program_marked_as_downloaded() -> bool:
    """Whether Windows remembers that this program file came from the internet (the mark its
    unpacked ZIP left). Then its blue SmartScreen window comes also before the permission window,
    not only at the program's start (seen 31 December 2026)."""
    return sys.platform == "win32" and os.path.exists(sys.executable + ":Zone.Identifier")


def no_log_file() -> None:
    """Nothing is written to ChromIQ's log by this process. The modules asked below fetch a logger
    when they are imported, and the first one opens (and turns over) the log file in the user's
    folder: not for a process with administrator rights, nor for the small program without ChromIQ.
    A root logger that has a handler is left as it is (`core.logger.configure_logging`)."""
    root = logging.getLogger()
    if not root.handlers:
        root.addHandler(logging.NullHandler())


def run_if_asked(argv: "list[str] | None" = None) -> None:
    """The elevated half: does nothing at all unless the program was started with `ARGUMENT` or
    `ARGUMENT_REMOVE`.
    Ends the process; writes no log (it may run as another user) and opens no window."""
    argv = sys.argv if argv is None else argv
    if len(argv) != 3 or argv[1] not in (ARGUMENT, ARGUMENT_REMOVE):
        return
    no_log_file()
    ending, error = Ending.UNEXPECTED, 0
    try:
        m = re.fullmatch(r"([0-9a-fA-F]{4}):([0-9a-fA-F]{4})", argv[2])
        if m is None:
            ending = Ending.NOT_ALLOWED
        elif sys.platform != "win32":
            ending = Ending.NOT_THIS_WINDOWS
        elif argv[1] == ARGUMENT_REMOVE:
            ending, error = remove(m.group(1).lower(), m.group(2).lower(), Windows())
        else:
            ending, error = assign(m.group(1).lower(), m.group(2).lower(), Windows(),
                                   package_dir())
    except BaseException as exc:      # noqa: BLE001 - the exit code is the only answer there is
        error = getattr(exc, "winerror", None) or getattr(exc, "code", None) or 0
        error = error if isinstance(error, int) else 0
        if sys.stderr is not None:
            import traceback
            traceback.print_exc()
    os._exit(pack(ending, error))


# ---- Windows ----------------------------------------------------------------------------

_PTR = ctypes.c_void_p
_DW = ctypes.c_uint32


class _Guid(ctypes.Structure):
    _fields_ = [("a", _DW), ("b", ctypes.c_uint16), ("c", ctypes.c_uint16), ("d", ctypes.c_ubyte * 8)]


class _DevInfo(ctypes.Structure):               # SP_DEVINFO_DATA
    _fields_ = [("cb", _DW), ("cls", _Guid), ("inst", _DW), ("r", _PTR)]


class _Params(ctypes.Structure):                # SP_DEVINSTALL_PARAMS_W
    _fields_ = [("cb", _DW), ("Flags", _DW), ("FlagsEx", _DW), ("hwnd", _PTR), ("handler", _PTR),
                ("ctx", _PTR), ("queue", _PTR), ("cir", _PTR), ("res", _DW),
                ("path", ctypes.c_wchar * 260)]


class _Drv(ctypes.Structure):                   # SP_DRVINFO_DATA_V2_W
    _fields_ = [("cb", _DW), ("type", _DW), ("res", _PTR), ("desc", ctypes.c_wchar * 256),
                ("mfg", ctypes.c_wchar * 256), ("prov", ctypes.c_wchar * 256),
                ("date", ctypes.c_uint64), ("ver", ctypes.c_uint64)]


class _Signer(ctypes.Structure):                # SP_INF_SIGNER_INFO_V1_W
    _fields_ = [("cb", _DW), ("cat", ctypes.c_wchar * 260), ("signer", ctypes.c_wchar * 260),
                ("version", ctypes.c_wchar * 260)]


_ENUM = r"SYSTEM\CurrentControlSet\Enum\USB"
_CLASS = r"SYSTEM\CurrentControlSet\Control\Class"


class Windows:
    """The calls to Windows, and nothing else. `changed`: the instrument was touched."""

    def __init__(self):
        self.changed = False
        buf = ctypes.create_unicode_buffer(260)
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.GetSystemWindowsDirectoryW(buf, 260)
        self.windir = Path(buf.value)            # never from the environment: it is the user's
        self._k = k
        self._setup = self._cm = self._new = None

    def _dll(self, name: str):
        return ctypes.WinDLL(str(self.windir / "System32" / name), use_last_error=True)

    @property
    def setup(self):
        if self._setup is None:
            s = self._setup = self._dll("setupapi.dll")
            s.SetupDiCreateDeviceInfoList.restype = _PTR
            s.SetupDiCreateDeviceInfoList.argtypes = [_PTR, _PTR]
            s.SetupDiDestroyDeviceInfoList.argtypes = [_PTR]
            s.SetupDiOpenDeviceInfoW.argtypes = [_PTR, ctypes.c_wchar_p, _PTR, _DW, _PTR]
            s.SetupDiGetINFClassW.argtypes = [ctypes.c_wchar_p, _PTR, ctypes.c_wchar_p, _DW, _PTR]
            s.SetupDiSetDeviceRegistryPropertyW.argtypes = [_PTR, _PTR, _DW, ctypes.c_wchar_p, _DW]
            s.SetupDiGetDeviceInstallParamsW.argtypes = [_PTR, _PTR, _PTR]
            s.SetupDiSetDeviceInstallParamsW.argtypes = [_PTR, _PTR, _PTR]
            s.SetupDiBuildDriverInfoList.argtypes = [_PTR, _PTR, _DW]
            s.SetupDiEnumDriverInfoW.argtypes = [_PTR, _PTR, _DW, _DW, _PTR]
            s.SetupDiSetSelectedDriverW.argtypes = [_PTR, _PTR, _PTR]
            s.SetupVerifyInfFileW.argtypes = [ctypes.c_wchar_p, _PTR, _PTR]
            s.SetupCopyOEMInfW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, _DW, _DW,
                                           ctypes.c_wchar_p, _DW, _PTR, _PTR]
        return self._setup

    @property
    def cm(self):
        if self._cm is None:
            c = self._cm = self._dll("cfgmgr32.dll")
            c.CM_Locate_DevNodeW.argtypes = [_PTR, ctypes.c_wchar_p, _DW]
            c.CM_Get_DevNode_Status.argtypes = [_PTR, _PTR, _DW, _DW]
            c.CM_Reenumerate_DevNode.argtypes = [_DW, _DW]
        return self._cm

    @property
    def new(self):
        if self._new is None:
            n = self._new = self._dll("newdev.dll")
            n.DiInstallDevice.argtypes = [_PTR, _PTR, _PTR, _PTR, _DW, _PTR]
            n.DiUninstallDevice.argtypes = [_PTR, _PTR, _PTR, _DW, _PTR]
        return self._new

    @staticmethod
    def _need(ok, what: str) -> None:
        if not ok:
            raise WindowsError_(what, ctypes.get_last_error())

    # -- questions
    def fits(self) -> bool:
        from core.usb_library import machine_is_arm64
        return machine_is_arm64() and sys.getwindowsversion().build >= 22000

    def is_admin(self) -> bool:
        return bool(self._dll("shell32.dll").IsUserAnAdmin())

    def sleep(self, seconds: float) -> None:
        time.sleep(seconds)

    def _problem(self, instance: str) -> "int | None":
        """The problem code of an attached device, 0 for none; None when it is not attached."""
        dn, status, problem = _DW(), _DW(), _DW()
        if self.cm.CM_Locate_DevNodeW(ctypes.byref(dn), instance, 0) != 0:
            return None
        if self.cm.CM_Get_DevNode_Status(ctypes.byref(status), ctypes.byref(problem), dn, 0) != 0:
            return None
        return int(problem.value) if status.value & 0x400 else 0      # DN_HAS_PROBLEM

    def usb_nodes(self) -> "list[Node]":
        import winreg

        def values(path, *names):
            out = []
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as key:
                    for name in names:
                        try:
                            out.append(str(winreg.QueryValueEx(key, name)[0] or ""))
                        except OSError:
                            out.append("")
            except OSError:
                return [""] * len(names)
            return out

        def children(path):
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as key:
                    return [winreg.EnumKey(key, i) for i in range(winreg.QueryInfoKey(key)[0])]
            except OSError:
                return []

        nodes = []
        for combo in children(_ENUM):
            m = re.match(r"VID_([0-9A-F]{4})&PID_([0-9A-F]{4})$", combo, re.I)
            if m is None:                        # an interface of a composite device, or a hub
                continue
            for inst in children(f"{_ENUM}\\{combo}"):
                service, driver = values(f"{_ENUM}\\{combo}\\{inst}", "Service", "Driver")
                inf, version = values(f"{_CLASS}\\{driver}", "InfPath", "DriverVersion") \
                    if driver else ("", "")
                instance = f"USB\\{combo}\\{inst}"
                problem = self._problem(instance)
                nodes.append(Node(instance, m.group(1).lower(), m.group(2).lower(), service, inf,
                                  version, problem or 0, problem is not None))
        return nodes

    def libusb0_users(self) -> "list[User]":
        """Everything that runs through libusb0.sys, connected or remembered: the devices and the
        interfaces of composite ones whose driver it is, those that have it as an upper or lower
        filter (alone or for their whole class). *inf* is "a filter" where the device's own
        package says nothing about the driver file. The service's own list (its key Enum) names
        devices outside USB; it is late, and still named an instrument whose driver had just
        been removed (31 December 2026), so every device in it is asked again."""
        import winreg

        def key(path):
            """(the values, the names of the keys below); a key that cannot be read has none."""
            values, below = {}, []
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as k:
                    n_keys, n_values, _ = winreg.QueryInfoKey(k)
                    for i in range(n_values):
                        name, value, _ = winreg.EnumValue(k, i)
                        values[name.lower()] = value
                    below = [winreg.EnumKey(k, i) for i in range(n_keys)]
            except OSError:
                pass
            return values, below

        def filtered(values):
            names = []
            for f in ("upperfilters", "lowerfilters"):
                v = values.get(f) or []
                names += [v] if isinstance(v, str) else v
            return SERVICE in (str(n).strip().lower() for n in names)

        enum = _ENUM.rsplit("\\", 1)[0]
        users = {}

        def ask(instance):
            values, _ = key(f"{enum}\\{instance}")
            driver = str(values.get("driver") or "")
            inf = str(key(f"{_CLASS}\\{driver}")[0].get("infpath") or "") if driver else ""
            if str(values.get("service") or "").strip().lower() == SERVICE:
                users[instance.upper()] = User(instance, inf)
            elif filtered(values):
                users[instance.upper()] = User(instance, "a filter")

        for combo in key(_ENUM)[1]:
            for inst in key(f"{_ENUM}\\{combo}")[1]:
                ask(f"USB\\{combo}\\{inst}")
        for name, value in key(rf"SYSTEM\CurrentControlSet\Services\{SERVICE}\Enum")[0].items():
            if name.isdigit():
                ask(str(value))
        for cls in key(_CLASS)[1]:
            if filtered(key(f"{_CLASS}\\{cls}")[0]):
                users[cls] = User(cls, "a filter")
        return list(users.values())

    def _signer(self, inf: Path) -> "str | None":
        info = _Signer()
        info.cb = ctypes.sizeof(_Signer)
        return info.signer if self.setup.SetupVerifyInfFileW(
            str(inf), None, ctypes.byref(info)) else None

    def libusb0_packages(self) -> "list[Installed]":
        out = []
        for f in sorted((self.windir / "INF").glob("oem*.inf")):
            try:
                data = f.read_bytes()
            except OSError:
                continue
            if installs_libusb0(read_inf(data).replace("\r\n", "\n")):
                found = describe_inf(f.name, data, self._signer(f))
                if found:
                    out.append(found)
        return out

    def service_file(self) -> "tuple[str, str]":
        """The driver file the libusb0 service loads and its SHA-256: ("", "") when there is no
        such file, and (path, "") when it is there and cannot be read."""
        from core.usb_driver_report import libusb0_driver_file_now
        path = libusb0_driver_file_now().path
        if not path:
            return "", ""
        try:
            return path, hashlib.sha256(Path(path).read_bytes()).hexdigest()
        except FileNotFoundError:
            return "", ""
        except OSError:
            return path, ""

    # -- changes
    def add_package(self, files: "dict[str, bytes]", signer: str) -> str:
        """Adds the checked package to Windows, which checks every file again. The files are
        written into a new folder that only administrators can change. "" or what is wrong."""
        buf = ctypes.create_unicode_buffer(260)
        if self._dll("shell32.dll").SHGetFolderPathW(None, 0x26, None, 0, buf) != 0:
            return "no Program Files folder"
        folder = Path(buf.value) / f"ChromIQ-driver-{uuid.uuid4().hex}"
        made = []
        try:
            folder.mkdir()
            made.append(folder)
            for rel, data in files.items():
                target = folder.joinpath(*rel.split("/"))
                if target.parent not in made:
                    target.parent.mkdir()
                    made.append(target.parent)
                target.write_bytes(data)
                made.append(target)
            if self._signer(folder / "libusb0.inf") != signer:
                return "the signature is not Microsoft's"
            name = ctypes.create_unicode_buffer(260)
            self._need(self.setup.SetupCopyOEMInfW(
                str(folder / "libusb0.inf"), str(folder), 1, 0, name, 260, None, None),
                "add the package")               # SPOST_PATH
            return ""
        except OSError as exc:
            return f"the package could not be copied ({type(exc).__name__})"
        finally:
            for p in reversed(made):
                try:
                    p.rmdir() if p == folder or p.suffix == "" else p.unlink()
                except OSError:
                    pass

    def _offered(self, lst, dev, inf: str) -> "list[_Drv]":
        """The drivers of one .inf, for the device or (dev None) for no device at all."""
        s, p = self.setup, _Params()
        p.cb = ctypes.sizeof(_Params)
        self._need(s.SetupDiGetDeviceInstallParamsW(lst, dev, ctypes.byref(p)), "get params")
        p.Flags |= 0x00010000                    # DI_ENUMSINGLEINF
        p.FlagsEx |= 0x00000800                  # DI_FLAGSEX_ALLOWEXCLUDEDDRVS
        p.path = inf
        self._need(s.SetupDiSetDeviceInstallParamsW(lst, dev, ctypes.byref(p)), "set params")
        self._need(s.SetupDiBuildDriverInfoList(lst, dev, 1), "driver list")   # SPDIT_CLASSDRIVER
        out = []
        while True:
            v = _Drv()
            v.cb = ctypes.sizeof(_Drv)
            if not s.SetupDiEnumDriverInfoW(lst, dev, 1, len(out), ctypes.byref(v)):
                return out
            out.append(v)

    def _open(self, instance: str):
        lst = self.setup.SetupDiCreateDeviceInfoList(None, None)
        if lst is None or lst == _PTR(-1).value:
            raise WindowsError_("device list", ctypes.get_last_error())
        d = _DevInfo()
        d.cb = ctypes.sizeof(_DevInfo)
        if not self.setup.SetupDiOpenDeviceInfoW(lst, instance, None, 0, ctypes.byref(d)):
            code = ctypes.get_last_error()
            self.setup.SetupDiDestroyDeviceInfoList(lst)
            raise WindowsError_("open device", code)
        return lst, d

    def assign(self, instance: str, oem: str) -> bool:
        """Assigns the one driver of the package *oem* to the device. True: restart needed."""
        self.changed = False
        s, inf = self.setup, str(self.windir / "INF" / oem)
        lst, d = self._open(instance)
        dev = ctypes.byref(d)
        try:
            if len(self._offered(lst, None, inf)) != 1:      # look first, change nothing
                raise WindowsError_("the package does not offer exactly one driver", 0)
            g, name = _Guid(), ctypes.create_unicode_buffer(64)
            self._need(s.SetupDiGetINFClassW(inf, ctypes.byref(g), name, 64, None), "class")
            if bytes(d.cls) != bytes(g):         # Windows only offers drivers of the device's class
                text = "{%s}" % str(uuid.UUID(bytes_le=bytes(g))).upper()
                self.changed = True              # from here Windows has forgotten the old driver
                self._need(s.SetupDiSetDeviceRegistryPropertyW(
                    lst, dev, 8, text, (len(text) + 1) * 2), "set class")      # SPDRP_CLASSGUID
            got = self._offered(lst, dev, inf)
            if len(got) != 1:
                raise WindowsError_("Windows does not offer exactly one driver", 0)
            self._need(s.SetupDiSetSelectedDriverW(lst, dev, ctypes.byref(got[0])), "select")
            reboot = ctypes.c_int(0)
            self.changed = True
            self._need(self.new.DiInstallDevice(None, lst, dev, ctypes.byref(got[0]), 0,
                                                ctypes.byref(reboot)), "install")
            return bool(reboot.value)
        finally:
            s.SetupDiDestroyDeviceInfoList(lst)

    def no_driver(self, instance: str) -> bool:
        """Takes the driver away and lets Windows find the device again. True: restart needed."""
        lst, d = self._open(instance)
        reboot = ctypes.c_int(0)
        try:
            self._need(self.new.DiInstallDevice(None, lst, ctypes.byref(d), None, 4,
                                                ctypes.byref(reboot)),
                       "remove the driver")      # DIIDFLAG_INSTALLNULLDRIVER
            if reboot.value:
                return True
            self._need(self.new.DiUninstallDevice(None, lst, ctypes.byref(d), 0,
                                                  ctypes.byref(reboot)), "forget the device")
            if reboot.value:
                return True
        finally:
            self.setup.SetupDiDestroyDeviceInfoList(lst)
        root = _DW()
        if self.cm.CM_Locate_DevNodeW(ctypes.byref(root), None, 0) == 0:
            self.cm.CM_Reenumerate_DevNode(root, 1)      # CM_REENUMERATE_SYNCHRONOUS
        return False
