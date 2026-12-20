"""The app log names the USB driver Windows bound to each instrument (issue 226).

`core/usb_driver_report.py` reads the registry and the driver file's own version resource. Its
pure half is tested here on every OS with fakes: the PE readers, the ImagePath forms, the device
lines with "not readable" for anything missing, and when ChromIQ advises updating the driver
(`driver_update_advised`, Basti's rule of 2026-12-20: on x64 any libusb0.sys 1.3 or later).
"""
from __future__ import annotations

import struct
from pathlib import Path

import pytest

from core import usb_driver_report as R


def _pe(machine: int, version: "tuple[int, int, int, int] | None") -> bytes:
    head = bytearray(0x200)
    head[:2] = b"MZ"
    struct.pack_into("<I", head, 0x3C, 0x80)
    head[0x80:0x84] = b"PE\0\0"
    struct.pack_into("<H", head, 0x84, machine)
    body = b""
    if version is not None:
        a, b, c, d = version
        body = (b"\xbd\x04\xef\xfe" + struct.pack("<I", 0x10000)
                + struct.pack("<II", (a << 16) | b, (c << 16) | d) + b"\0" * 40)
    return bytes(head) + body


def test_the_pe_readers():
    data = _pe(0x8664, (1, 2, 7, 3))
    assert R.pe_file_version(data) == "1.2.7.3"
    assert R.pe_machine(data) == "x64"
    assert R.pe_machine(_pe(0xAA64, None)) == "arm64"
    assert R.pe_file_version(_pe(0xAA64, None)) is None
    assert R.pe_machine(b"not a pe file") is None
    assert R.pe_machine(b"MZ") is None


@pytest.mark.parametrize("image, expected", [
    (r"\SystemRoot\System32\drivers\libusb0.sys", r"C:\Windows\System32\drivers\libusb0.sys"),
    (r"System32\drivers\libusb0.sys", r"C:\Windows\System32\drivers\libusb0.sys"),
    (r"%SystemRoot%\System32\drivers\libusb0.sys", r"C:\Windows\System32\drivers\libusb0.sys"),
    (r"\??\D:\drivers\libusb0.sys", r"D:\drivers\libusb0.sys"),
    (r'"C:\Windows\System32\drivers\libusb0.sys"', r"C:\Windows\System32\drivers\libusb0.sys"),
])
def test_every_imagepath_form(image, expected):
    assert str(R.image_path_to_file(image, system_root=r"C:\Windows")) == str(Path(expected))


def test_the_driver_file_never_raises():
    ok = R.driver_file_from(r"\SystemRoot\System32\drivers\libusb0.sys",
                            read_bytes=lambda p: _pe(0x8664, (1, 4, 0, 0)),
                            system_root=r"C:\Windows")
    assert (ok.version, ok.machine) == ("1.4.0.0", "x64")
    assert "libusb0.sys=1.4.0.0" in ok.words() and "x64" in ok.words()

    def boom(_p):
        raise PermissionError("no")
    bad = R.driver_file_from(r"System32\drivers\libusb0.sys", read_bytes=boom,
                             system_root=r"C:\Windows")
    assert bad.version is None and "libusb0.sys=not readable" in bad.words()
    assert R.driver_file_from(None).words() == "libusb0.sys=not readable"


def test_one_line_per_libusb_device_with_its_driver_key():
    known = {("0971", "2000"): "GretagMacbeth i1 Pro / i1 Pro 2"}
    instances = [
        ("0971", "2000", "libusb0", r"{eb781aaf-9c70-4523-a5df-642a87eca567}\0003"),
        ("0971", "2000", "libusb0", r"{eb781aaf-9c70-4523-a5df-642a87eca567}\0003"),  # twice
        ("1234", "5678", "libusb0", ""),                  # an unknown libusb0 device
        ("046d", "c52b", "HidUsb", r"{745a17a0}\0001"),   # not ours: left out
        ("0765", "6008", "xrite", r"{88bae032}\0007"),    # known, another driver: listed
    ]
    keys = {r"{eb781aaf-9c70-4523-a5df-642a87eca567}\0003": {
        "ProviderName": "libusb-win32", "DriverVersion": "1.4.0.0",
        "DriverDate": "11-17-2026", "InfPath": "oem42.inf",
        "DriverDesc": "GretagMacbeth i1 Pro / i1 Pro 2"}}

    def class_values(key):
        if key not in keys:
            raise OSError("cannot open")
        return keys[key]
    known[("0765", "6008")] = "X-Rite i1 Studio"
    devices = R.bound_devices(instances, class_values, known)
    assert [(d.vid, d.pid) for d in devices] == [("0971", "2000"), ("1234", "5678"),
                                                 ("0765", "6008")]
    driver = R.DriverFile(r"C:\Windows\System32\drivers\libusb0.sys", "1.4.0.0", "x64")
    lines = R.report_lines("measurement start", devices, driver)
    assert lines[0] == (
        'USB driver (measurement start): 0971:2000 GretagMacbeth i1 Pro / i1 Pro 2: '
        'service=libusb0 ProviderName="libusb-win32" DriverVersion="1.4.0.0" '
        'DriverDate="11-17-2026" InfPath="oem42.inf" '
        'DriverDesc="GretagMacbeth i1 Pro / i1 Pro 2" '
        r'libusb0.sys=1.4.0.0 (C:\Windows\System32\drivers\libusb0.sys, x64)')
    assert 'ProviderName="not readable"' in lines[1] and "service=libusb0" in lines[1]
    assert "service=xrite" in lines[2] and 'InfPath="not readable"' in lines[2]


def test_no_device_is_one_line_too():
    lines = R.report_lines("Instrument drivers window", [], R.DriverFile("", None, None))
    assert lines == ["USB driver (Instrument drivers window): no libusb-win32 device or "
                     "known instrument attached; libusb0.sys=not readable"]


@pytest.mark.parametrize("version, machine, advised", [
    ("1.4.0.0", "x64", True),       # what ChromIQ installed before: the issue 226 driver
    ("1.4.0.2", "x64", True),       # not what ChromIQ installs on x64 (Basti: "any 1.4.x")
    ("1.3.0.2", "x64", True),
    ("1.2.7.3", "x64", False),      # ArgyllCMS's own and ChromIQ's now
    ("1.2.6.0", "x64", False),
    ("1.4.0.0", "x86", True),
    ("1.4.0.0", "arm64", True),     # before the ZLP fix (libusb-win32 issue 77)
    ("1.4.0.1", "arm64", False),
    ("1.4.0.2", "arm64", False),    # what ChromIQ installs on ARM64 now
    (None, "x64", False),           # not readable: never advise
    ("1.4.0.0", None, False),
    ("garbage", "x64", False),
])
def test_when_the_update_is_advised(version, machine, advised):
    assert R.driver_update_advised(version, machine) is advised


def test_off_windows_nothing_is_read_or_logged(monkeypatch):
    monkeypatch.setattr(R.sys, "platform", "darwin")
    assert R.report_lines_now("measurement start") == []
    R.log_usb_drivers("measurement start")          # never raises
    assert R.driver_update_advised_now()[0] is False


def test_the_measurement_start_and_the_driver_window_write_the_lines():
    root = Path(__file__).resolve().parent.parent
    mm = (root / "workflow" / "measure_manager.py").read_text(encoding="utf-8")
    start = mm.index("    def start(")
    assert 'log_usb_drivers("measurement start")' in mm[start:start + 4000]
    sd = (root / "ui" / "dialogs" / "settings_dialog.py").read_text(encoding="utf-8")
    show = sd.index("    def _show_usb_installer(")
    assert 'log_usb_drivers("Instrument drivers window")' in sd[show:show + 6000]


# --------------------------------------------------------------------------- the window's paragraph

def test_the_paragraph_on_windows_with_an_old_driver(qapp):
    from ui.windows_driver_hint import old_usb_driver_paragraph
    from workflow import measurement_messages as M
    drv = R.DriverFile(r"C:\Windows\System32\drivers\libusb0.sys", "1.4.0.0", "x64")
    text = old_usb_driver_paragraph(platform="win32", advised=lambda: (True, drv))
    assert "libusb-win32 1.4.0.0" in text
    assert "Instrument drivers" in text and "Reinstall Driver" in text
    assert "Preferences ▸ General ▸ ArgyllCMS Binaries" in text
    assert "{" not in text and "\u2014" not in text
    assert M.M_STRIP_FAILED_OLD_USB_DRIVER.id in M.PROPOSED
    assert M.M_STRIP_FAILED_OLD_USB_DRIVER.id in M.WINDOW_PART_IDS


def test_no_paragraph_otherwise(qapp):
    from ui.windows_driver_hint import old_usb_driver_paragraph
    drv = R.DriverFile("x", "1.2.7.3", "x64")
    assert old_usb_driver_paragraph(platform="win32", advised=lambda: (False, drv)) == ""
    assert old_usb_driver_paragraph(platform="darwin", advised=lambda: (True, drv)) == ""

    def boom():
        raise RuntimeError("registry gone")
    assert old_usb_driver_paragraph(platform="win32", advised=boom) == ""


def test_the_timeout_window_takes_the_paragraph():
    root = Path(__file__).resolve().parent.parent
    tm = (root / "ui" / "tabs" / "tab_measure.py").read_text(encoding="utf-8")
    i = tm.index("if coms_timeout:")
    block = tm[i:i + 1200]
    assert "old_usb_driver_paragraph()" in block
    assert "M_STRIP_FAILED_COMS_TIMEOUT" in block
