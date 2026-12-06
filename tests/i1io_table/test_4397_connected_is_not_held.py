"""4.3.97 (crismi2, issue #129, 4.3.96; owner's ruling 2026-12-06): only a program that has
OPENED the i1iO table refuses START before the opening.

macOS lists two kinds of entries at the table's USB node (``ioreg``):
``UsbExclusiveOwner`` (a program opened the device) and ``IOUserClientCreator`` (a user-client
connection, which any program gets by merely LISTING the USB devices through libusb / IOKit,
measured 2026-12-06). A tester's Mac listed a program "4D" only as "connected" and START was
refused although nothing held the table. Now:

* exclusive owner -> "held", refused before anything is opened or sent (as before);
* connected only -> "connected_only", logged as not blocking, START goes on;
* both -> "held";
* ChromIQ's own pid -> never counted.

If a "connected" program really held the table, ChromIQ's own USB opening still fails as busy
at the claim, before the first byte, and the job ends with the in-use message (its {holder}
filled) and nothing sent. The commands sent to the table are the same bytes whatever the
holder list says. No hardware, no real device."""
from __future__ import annotations

import plistlib

import pytest

import core.usb_library as ul
from tests.i1io_table import job_harness as H
from tests.i1io_table.test_job_usb_open import FakeDev, _patch_usb, _usb_error
from workflow import measurement_messages as M
from workflow.i1io.table import job as J
from workflow.i1io.table import session_table as tbl
from workflow.i1io.table import usb_system as us

OWN_PID = 999


def _ioreg(*, owner=None, connected=(), device_owner=None) -> bytes:
    """ioreg -a -r -c IOUSBHostDevice -l, shaped like the real output: the device node, an
    interface child (where a program that opened the table is the UsbExclusiveOwner, with its
    AppleUSBHostInterfaceUserClient below), and one IOUSBDeviceUserClientV2 child per program
    that only enumerated the device. Another USB device beside it carries its own entries,
    which must never be read for the table."""
    table_children = []
    for value in connected:
        table_children.append({"IOObjectClass": "IOUSBDeviceUserClientV2",
                               "IOUserClientCreator": value})
    intf = {"IOObjectClass": "IOUSBHostInterface", "bInterfaceNumber": 0,
            "IORegistryEntryChildren": []}
    if owner:
        intf["UsbExclusiveOwner"] = owner
        intf["IORegistryEntryChildren"].append(
            {"IOObjectClass": "AppleUSBHostInterfaceUserClient", "IOUserClientCreator": owner})
    table_children.append(intf)
    table = {"IOObjectClass": "IOUSBHostDevice", "idVendor": 0x0971, "idProduct": 0x2004,
             "USB Product Name": "i1iO", "USB Serial Number": "SERIAL-NEVER-KEPT",
             "IORegistryEntryChildren": table_children}
    if device_owner:
        table["UsbExclusiveOwner"] = device_owner
    phone = {"IOObjectClass": "IOUSBHostDevice", "idVendor": 0x05AC, "idProduct": 0x12A8,
             "UsbExclusiveOwner": "pid 151, usbmuxd",
             "IORegistryEntryChildren": [{"IOUserClientCreator": "pid 151, usbmuxd"}]}
    return plistlib.dumps([phone, table])


def _check(data: bytes) -> us.Check:
    return us.holders_macos(tbl.holders_from_plist(data, own_pid=OWN_PID))


# ---- the classifier, on real-shaped ioreg data ------------------------------------------------

def test_an_exclusive_owner_is_held_and_refused():
    c = _check(_ioreg(owner="pid 555, i1Profiler"))
    assert c.state == "held"
    assert c.detail["programs"] == [{"how": "exclusive owner", "program": "i1Profiler"}]


def test_a_program_only_connected_is_not_held_and_is_kept_for_the_log():
    c = _check(_ioreg(connected=["pid 4321, 4D"]))
    assert c.state == "connected_only"
    assert c.detail["programs"] == []
    assert c.detail["connected_not_blocking"] == [{"how": "connected", "program": "4D"}]


def test_an_owner_and_a_connected_program_is_held():
    c = _check(_ioreg(owner="pid 555, i1Profiler", connected=["pid 4321, 4D"]))
    assert c.state == "held"
    assert c.detail["programs"] == [{"how": "exclusive owner", "program": "i1Profiler"}]
    # the owner's own user client is listed as connected too; 4D is kept for the log
    assert {"how": "connected", "program": "4D"} in c.detail["connected_not_blocking"]


def test_chromiqs_own_pid_is_never_counted():
    c = _check(_ioreg(owner=f"pid {OWN_PID}, ChromIQ", connected=[f"pid {OWN_PID}, ChromIQ"]))
    assert c.state == "nobody_listed"
    assert c.detail == {"programs": [], "connected_not_blocking": []}
    c = _check(_ioreg(connected=[f"pid {OWN_PID}, Python", "pid 4321, 4D"]))
    assert c.state == "connected_only"
    assert c.detail["connected_not_blocking"] == [{"how": "connected", "program": "4D"}]


def test_an_exclusive_owner_not_in_the_pid_form_still_refuses():
    """A kernel driver as the owner ("AppleUSBFTDI", no pid) refused before 4.3.97 and still
    does; a user client not in the pid form is only "connected"."""
    assert _check(_ioreg(device_owner="AppleUSBFTDI")).state == "held"
    assert _check(_ioreg(connected=["something odd"])).state == "connected_only"


def test_no_entry_and_an_unreadable_list_are_unchanged():
    assert _check(_ioreg()).state == "nobody_listed"
    assert us.holders_macos(["(macOS's list could not be read)"]).state == "cannot_tell"
    assert _check(b"not a plist").state == "cannot_tell"


def test_other_usb_devices_are_never_read_for_the_table():
    assert _check(_ioreg()).detail == {"programs": [], "connected_not_blocking": []}


# ---- the job: START goes on with a connected-only program ------------------------------------

def _pf(holders: us.Check) -> us.Preflight:
    ok = H.OK_PREFLIGHT
    return us.Preflight(ok.system, ok.usb, ok.instrument, holders, ok.i1profiler)


CONNECTED_4D = us.Check("connected_only", {"programs": [], "connected_not_blocking": [
    {"how": "connected", "program": "4D"}]})


def test_start_goes_on_with_a_connected_only_program_and_logs_it():
    job, sim, _t = H.make_job(preflight=_pf(CONNECTED_4D))
    r = H.Person(job, sim).drive(job.open())
    assert r.ok
    log = "\n".join(job.diag.lines)
    assert "NOT blocking" in log and "4D (connected)" in log
    assert '"connected_not_blocking": [{"how": "connected", "program": "4D"}]' in log


def test_the_commands_are_byte_identical_with_or_without_a_connected_program():
    job_a, sim_a, t_a = H.make_job(preflight=H.OK_PREFLIGHT)
    assert H.Person(job_a, sim_a).drive(job_a.open()).ok
    job_b, sim_b, t_b = H.make_job(preflight=_pf(CONNECTED_4D))
    assert H.Person(job_b, sim_b).drive(job_b.open()).ok
    assert sim_a.received and sim_a.received == sim_b.received


def test_an_exclusive_owner_is_still_refused_before_anything_is_opened():
    held = us.Check("held", {"programs": [{"how": "exclusive owner", "program": "i1Profiler"}],
                             "connected_not_blocking": [{"how": "connected", "program": "4D"}]})
    opened = []
    job, sim, _t = H.make_job(preflight=_pf(held))
    job._open_transport = lambda: opened.append(1)
    r = H.Person(job, sim).drive(job.open())
    assert (r.kind, r.reason) == (J.Kind.REFUSED, "table_held_by_another_program")
    assert r.detail["programs"] == [{"how": "exclusive owner", "program": "i1Profiler"}]
    assert opened == [] and sim.received == []


# ---- a connected program that really holds the table: the opening fails as busy -------------

@pytest.mark.parametrize("code", [-3, -6])          # libusb ACCESS, BUSY
def test_a_busy_opening_ends_with_the_in_use_message_and_nothing_sent(monkeypatch, code):
    monkeypatch.setattr(ul, "table_backend", lambda s=None, dll_path=None: ul.TableBackend(
        object(), "libusb1"))
    monkeypatch.setattr(tbl, "check_usb_available", lambda: None)
    dev = FakeDev(fail_at="claim_interface", exc=_usb_error(code))
    _patch_usb(monkeypatch, [dev])
    job, sim, _t = H.make_job(preflight=_pf(CONNECTED_4D))
    job._open_transport = lambda: tbl.open_table("darwin")
    r = H.Person(job, sim).drive(job.open())
    assert (r.kind, r.reason) == (J.Kind.REFUSED, "table_held_by_another_program")
    assert r.detail["message_id"] == "M-I1IO-DRIVE-BUSY"
    assert r.detail["opening_refused_as_busy"] is True
    assert r.detail["programs"] == [{"how": "connected", "program": "4D"}]
    # nothing sent: not the FTDI set-up, not a table line; the device closed again
    assert dev.writes == [] and "ctrl_transfer" not in dev.calls and "dispose" in dev.calls
    assert sim.received == [] and job._table is None
    # the in-use message renders with its {holder} filled by the window's own helper (the
    # whole window path, from this ending to the label on screen, is
    # test_4397_busy_names_the_program.py::test_the_window_names_the_program_when_the_opening_*)
    from ui.i1io_table_window import busy_holder_text
    title, body = M.M_I1IO_DRIVE_BUSY.render(holder=busy_holder_text(r.detail))
    assert title == "Another program is using the table" and "(4D)" in body


def test_a_busy_opening_with_nobody_listed_still_ends_with_the_in_use_message():
    job, sim, _t = H.make_job(preflight=H.OK_PREFLIGHT)

    def refuse():
        raise tbl.NotAvailable("M-I1IO-DRIVE-BUSY", problem="claim")
    job._open_transport = refuse
    r = H.Person(job, sim).drive(job.open())
    assert (r.kind, r.reason) == (J.Kind.REFUSED, "table_held_by_another_program")
    assert r.detail["programs"] == [] and r.detail["message_id"] == "M-I1IO-DRIVE-BUSY"
    assert job._table is None and sim.received == []
