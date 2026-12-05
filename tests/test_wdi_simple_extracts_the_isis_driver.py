r"""The real wdi-simple, on Windows: it starts, and it writes the i1iSis's driver files (4.3.93).

Basti, 2026-12-05, asked for Windows tests on GitHub because no Windows computer with an i1iSis
exists here. These run only on Windows, with the bundled `wdi_simple.exe` (found as
`tests/test_the_driver_installer_speaks_wdi_simples_language.py::wdi_simple_binary` finds it:
`$CHROMIQ_WDI_SIMPLE`, `assets/`, or a built app). `.github/workflows/tests.yml` fetches the
shipped one from the newest release and sets `CHROMIQ_WDI_SIMPLE` and
`CHROMIQ_CI_WDI_REQUIRED=1`: there, a missing binary FAILS instead of skipping.

NO DEVICE AND NO INSTALL. The extraction runs only when wdi-simple's OWN `--help`, read on the
runner, offers an extract-only option (the flag is taken from that text, never assumed); without
one the extraction test skips and says so. The command line is the one ChromIQ really builds
(`core.usb_driver_installer.wdi_simple_args`) for the listed i1iSis, with its `--dest` pointed
at a temporary folder, plus that option.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

import core.usb_driver_installer as udi

windows_only = pytest.mark.skipif(sys.platform != "win32",
                                  reason="wdi_simple.exe is a Windows program")


def _binary() -> Path:
    from tests.test_the_driver_installer_speaks_wdi_simples_language import (
        searched_for_the_binary, wdi_simple_binary)
    found = wdi_simple_binary()
    if found is None:
        where = searched_for_the_binary()
        if os.environ.get("CHROMIQ_CI_WDI_REQUIRED") == "1":
            pytest.fail(f"wdi_simple.exe was not found ({where}), but this run asked for it "
                        "(CHROMIQ_CI_WDI_REQUIRED=1)")
        pytest.skip(f"wdi_simple.exe is not on this host (looked in {where})")
    return found


def _help(binary: Path) -> str:
    # budgeted for a loaded runner, not an idle one
    r = subprocess.run([str(binary), "--help"], capture_output=True, timeout=120,
                       stdin=subprocess.DEVNULL)
    return (r.stdout + r.stderr).decode("utf-8", "replace").replace("\r\n", "\n")


def extract_only_option(usage: str) -> "str | None":
    """The long option wdi-simple's own usage text describes as extracting without installing,
    or None. Read from the text, so a renamed or dropped option is noticed, never guessed."""
    for line in usage.splitlines():
        m = re.match(r"^\s{0,4}(?:-\w,\s*)?(--[\w-]+)\b(.*)$", line)
        if m and re.search(r"extract", m.group(2), re.I) \
                and re.search(r"only|don't install|do not install", m.group(2), re.I):
            return m.group(1)
    return None


@windows_only
def test_the_bundled_wdi_simple_starts_and_answers_its_help():
    binary = _binary()
    usage = _help(binary)
    for option in ("--vid", "--pid", "--name", "--type", "--dest"):
        assert option in usage, f"{binary} --help does not offer {option}:\n{usage}"


@windows_only
def test_it_extracts_the_libusb_win32_driver_for_the_isis_without_installing(
        tmp_path, monkeypatch):
    binary = _binary()
    flag = extract_only_option(_help(binary))
    if flag is None:
        pytest.skip(f"{binary} --help offers no extract-only option; nothing was run")
    dest = tmp_path / "isis-driver"
    monkeypatch.setattr(udi, "driver_extraction_dir", lambda: dest)
    listed = udi.IsisUsbDevice("0971", "2006", udi.ISIS_DEVICE[("0971", "2006")], False)
    target = udi.isis_device_for(udi.ExplicitIsisChoice(udi.ISIS_CHOICE_WORDS), listed)
    cmdline = f'"{binary}" {udi.wdi_simple_args(target)} {flag}'
    try:
        r = subprocess.run(cmdline, capture_output=True, timeout=300,
                           stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        pytest.fail(f"wdi-simple did not finish extracting in 300 s: {cmdline}")
    out = (r.stdout + r.stderr).decode("utf-8", "replace")
    # wdi-simple names the .inf "usb_device.inf" unless --inf is given (its INF_NAME), for an
    # install exactly as for an extraction: the file name says nothing about the device
    infs = sorted(dest.rglob("*.inf"))
    assert infs, f"no .inf written to {dest} (exit {r.returncode}):\n{cmdline}\n{out}"
    texts = {p: inf_text(p) for p in infs}
    # what Windows binds the driver to is the hardware id line, which libwdi fills from
    # --vid / --pid ("VID_%04X&PID_%04X") in wdi_prepare_driver, the step an install runs too
    named = [p for p, t in texts.items()
             if re.search(r'^\s*DeviceID\s*=\s*"VID_0971&PID_2006"\s*$', t, re.I | re.M)]
    assert named, (f"no .inf in {dest} has DeviceID = \"VID_0971&PID_2006\": "
                   f"{[p.name for p in infs]}\n{out}\n"
                   + "\n".join(t[:600] for t in texts.values()))
    text = texts[named[0]]
    # the name Device Manager shows is the one ChromIQ passed with --name
    assert re.search(r'^\s*DeviceName\s*=\s*"' + re.escape(target.name) + '"', text, re.M), \
        text[:2000]
    # libusb-win32's own service: the driver ArgyllCMS and the i1iSis drive open
    assert re.search(r"^\s*AddService\s*=\s*libusb0\b", text, re.I | re.M), text[:2000]


def inf_text(path: Path) -> str:
    """An .inf as Windows reads it. libwdi writes it in UTF-16 with a byte order mark
    ("Converting to UTF-16 is the only way to get devices using a non-English locale to display
    properly in device manager", libwdi.c), so reading it as UTF-8 finds nothing."""
    raw = path.read_bytes()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    return raw.decode("utf-8-sig", "replace")


def test_an_inf_is_read_as_windows_reads_it(tmp_path):
    """Runs everywhere: the helper above reads libwdi's UTF-16 file and a plain one alike."""
    line = 'DeviceID   = "VID_0971&PID_2006"\r\n'
    (tmp_path / "w.inf").write_bytes(b"\xff\xfe" + line.encode("utf-16-le"))
    (tmp_path / "a.inf").write_bytes(line.encode("ascii"))
    assert inf_text(tmp_path / "w.inf") == inf_text(tmp_path / "a.inf") == line
