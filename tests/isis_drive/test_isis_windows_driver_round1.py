"""Fix round 1 of the 4.3.93 review of the i1iSis in the Instrument drivers window (Windows).

* M1: the x64 ChromIQ on a Windows for ARM PC is told to use the ARM64 build at START, before
  any driver check, so it is never offered a driver install that cannot help (both the X-Rite
  driver case and the missing-libusb0.dll case);
* M2 (the coordinator's option (a), the family rule "never refuse a model"): with the drive
  sub-option on, an X-Rite device (0971 or 0765) that is not a known non-i1iSis instrument is
  listed as "possibly an i1iSis (model not known yet)", installable only after the person
  confirms it is their i1iSis, with the same choice, guard and disclosure; its ids are logged;
  START offers the window for it, and the drive itself looks at both X-Rite vendor ids;
* S2: when Windows cannot say what is connected, a remembered i1iSis never blocks START;
* S1: the CI download of wdi-simple is pinned to a tag and a sha256 and cannot fail the job.

No hardware, no driver installed: `install_winusb` is replaced wherever a device carries a
valid choice, as in `test_isis_windows_driver.py`.
"""
from __future__ import annotations

import logging
import re
import sys
from pathlib import Path

import pytest

import core.usb_driver_installer as inst

from .test_isis_windows_driver import (  # noqa: F401  (fixtures and helpers)
    ISIS, I1PRO, ModalDriver, _button, _hardware, _isis, _ok_button, _pro, dialog,
    on_windows, qapp_for_driving, subopt,
)
from ui.dialogs import settings_dialog as sd

UNKNOWN_0971 = ("0971", "20ff")
UNKNOWN_0765 = ("0765", "7001")
PRESENT = {"USB\\VID_0971&PID_20FF\\6&F&0&1", "USB\\VID_0765&PID_7001\\6&G&0&2",
           "USB\\VID_0765&PID_5020\\6&H&0&3", "USB\\VID_0765&PID_7002\\6&I&0&4"}
ENTRIES = [("VID_0971&PID_20FF", [("6&f&0&1", "xrite_isis2")]),
           ("VID_0765&PID_7001", [("6&g&0&2", "")]),
           ("VID_0765&PID_5020", [("6&h&0&3", "hidusb")]),      # i1Display Pro: Argyll knows it
           ("VID_0765&PID_7002", [("6&i&0&4", "HidUsb")]),      # an unknown HID device
           ("VID_0765&PID_7001&MI_00", [("7&j&0&0", "")])]      # an interface, never a device


def _unknown(vid_pid=UNKNOWN_0971, bound=False):
    d = inst.IsisUsbDevice(vid_pid[0], vid_pid[1], inst.possible_isis_name(*vid_pid), bound)
    d.unknown_model = True
    return d


# ---- M2: who is a possible i1iSis --------------------------------------------------------------

def test_a_possible_isis_is_an_xrite_device_no_list_knows():
    assert inst.possible_isis(*UNKNOWN_0971) and inst.possible_isis(*UNKNOWN_0765)
    for known in (ISIS, I1PRO, ("0971", "2004"), ("0765", "6009"), ("0765", "5020"),
                  ("0971", "2007"), ("0765", "d020")):
        assert not inst.possible_isis(*known), known
    assert not inst.possible_isis("1a86", "7523")       # not X-Rite
    assert not inst.possible_isis("04db", "005b")


def test_the_installer_and_the_drive_exclude_the_same_xrite_instruments():
    """One list of known non-i1iSis instruments, read the same way on both sides."""
    from workflow.isis.drive.transport import NOT_ISIS_IDS, XRITE_VIDS
    drive = {(f"{v:04x}", f"{p:04x}") for v, p in NOT_ISIS_IDS}
    assert {f"{v:04x}" for v in XRITE_VIDS} == set(inst.ISIS_VENDOR_IDS)
    assert drive <= inst._known_not_isis()
    for vid, pid in inst._known_not_isis():
        if vid in inst.ISIS_VENDOR_IDS and (vid, pid) not in inst.KNOWN_COLORIMETERS:
            assert (vid, pid) in drive, (vid, pid)


def test_unknown_xrite_devices_are_listed_only_with_the_sub_option_and_never_a_hid_one():
    assert inst.attached_devices(ENTRIES, PRESENT) == []          # sub-option off: as before
    on = inst.attached_devices(ENTRIES, PRESENT, include_isis=True)
    assert [(d.vid, d.pid) for d in on] == [UNKNOWN_0971, UNKNOWN_0765]
    for d in on:
        assert isinstance(d, inst.IsisUsbDevice) and d.unknown_model is True
        assert getattr(d, "choice", None) is None and not d.has_winusb
        assert d.name == inst.possible_isis_name(d.vid, d.pid)
    # remembered but not connected: not listed
    assert inst.attached_devices(ENTRIES, set(), include_isis=True) == []
    # safety review S2: when Windows cannot say what is connected, no unknown device is listed
    assert inst.attached_devices(ENTRIES, None, include_isis=True) == []


def test_without_the_persons_confirmation_an_unknown_device_is_refused():
    d = _unknown()
    assert inst.install_winusb(d) is inst.InstallAttempt.REFUSED          # no choice at all
    with pytest.raises(ValueError):
        inst.isis_device_for(inst.ExplicitIsisChoice(inst.ISIS_CHOICE_WORDS), d)
    # a choice built for the XL and moved onto the unknown device: refused
    xl = inst.isis_device_for(inst.ExplicitIsisChoice(inst.ISIS_CHOICE_WORDS), _isis())
    d.choice = xl.choice
    assert inst.install_winusb(d) is inst.InstallAttempt.REFUSED
    # a confirmation does not make a known instrument a target
    with pytest.raises(ValueError):
        inst.isis_device_for(inst.ExplicitIsisChoice(inst.ISIS_CHOICE_WORDS,
                                                     model_confirmed=True), _pro())
    with pytest.raises(ValueError):
        inst.ExplicitIsisChoice("yes", model_confirmed=True)


@pytest.mark.skipif(sys.platform == "win32",
                    reason="with the choice the guard lets it through; on Windows that would run")
def test_with_the_confirmation_the_guard_lets_it_through_to_the_platform_check(caplog):
    with caplog.at_level(logging.INFO, logger="core.usb_driver_installer"):
        d = inst.isis_device_for(
            inst.ExplicitIsisChoice(inst.ISIS_CHOICE_WORDS, model_confirmed=True), _unknown())
    assert d.unknown_model and inst._isis_choice_holds(d)
    assert "0971:20ff is their i1iSis" in caplog.text
    assert inst.install_winusb(d) is inst.InstallAttempt.NOT_WINDOWS


def test_unbound_targets_re_reads_an_unknown_device_as_an_isis(monkeypatch):
    calls = []
    monkeypatch.setattr(inst, "enumerate_connected",
                        lambda **kw: calls.append(kw) or [])
    d = inst.isis_device_for(
        inst.ExplicitIsisChoice(inst.ISIS_CHOICE_WORDS, model_confirmed=True), _unknown())
    inst.unbound_targets([d])
    assert calls == [{"include_isis": True}]


def test_the_unknown_devices_without_the_driver_for_start():
    assert inst.possible_isis_without_driver(ENTRIES, PRESENT) == ["0971:20ff", "0765:7001"]
    bound = [("VID_0971&PID_20FF", [("6&f&0&1", "libusb0")])]
    assert inst.possible_isis_without_driver(bound, PRESENT) == []
    assert inst.possible_isis_without_driver(ENTRIES, None) == []     # cannot tell: nothing
    assert inst.possible_isis_without_driver(None, PRESENT) == []


# ---- S2 ---------------------------------------------------------------------------------------

def test_a_remembered_isis_never_blocks_start_when_presence_cannot_be_asked():
    from workflow.isis.drive.transport import driver_missing
    entries = [("VID_0971&PID_2006", [("6&c&0&3", "xrite_isis"), ("6&d&0&4", "libusb0")])]
    state = inst.isis_driver_state(entries, None)
    assert state[0] == "cannot_tell" and not driver_missing(*state)
    # measured presence still speaks as before
    assert inst.isis_driver_state(entries, {"USB\\VID_0971&PID_2006\\6&C&0&3"})[0] == \
        "vendor_driver"


# ---- M1 and M2 at START -----------------------------------------------------------------------

def _backend(monkeypatch, problem="no-libusb0-dll"):
    import core.usb_library as ul
    asked = []

    def tb(system=None, dll_path=None):
        asked.append(system)
        return ul.TableBackend(None, "libusb0", problem)
    monkeypatch.setattr(ul, "table_backend", tb)
    return asked


@pytest.mark.parametrize("state", [("vendor_driver", {"services": ["xrite"]}),
                                   ("libusb0", {"service": "libusb0"}),
                                   ("none", {"seen": True})])
def test_the_x64_build_on_arm_is_told_to_use_arm64_before_any_driver_offer(monkeypatch, state):
    """Review M1: X-Rite's driver, or libusb-win32 listed with libusb0.dll missing (which
    `table_backend` reports as "no-libusb0-dll" before its arm64 check): neither is offered a
    driver install; the ARM64 build is named, and nothing else is asked."""
    import core.usb_library as ul
    from workflow.isis.drive import transport as T
    asked = _backend(monkeypatch)
    monkeypatch.setattr(ul, "table_drive_impossible_here", lambda: True)
    monkeypatch.setattr(T, "windows_driver_state",
                        lambda: pytest.fail("the driver was asked on x64-on-ARM"))
    with pytest.raises(T.NotFound) as e:
        T.open_isis(system="win32")
    assert (e.value.problem, e.value.detail) == ("no-usb", "libusb0-does-not-load-arm64")
    assert asked == []
    from ui.isis_drive_window import not_found_detail
    said = not_found_detail(e.value.problem, "win32", e.value.detail)
    assert "ChromIQ-Windows-arm64" in said and "Instrument drivers" not in said


def test_start_in_the_app_on_x64_on_arm_shows_no_driver_offer(qapp, monkeypatch):
    """The same at the window: the not-found window with the ARM64 words, never the offer."""
    import ui.isis_drive_window as D
    shown = []
    monkeypatch.setattr(D, "driver_offer", lambda *a, **k: shown.append("offer"))
    monkeypatch.setattr(D.IsisPopup, "exec", lambda self: shown.append(self.windowTitle()))
    got = D.ending_window(None, D.DriveEnding("not_found", "no-usb",
                                              extra={"ids": "libusb0-does-not-load-arm64"}),
                          "#56d6a5")
    assert got is None and "offer" not in shown and shown


def test_start_offers_the_window_for_an_unknown_xrite_device(monkeypatch, caplog):
    import core.usb_library as ul
    from workflow.isis.drive import transport as T
    asked = _backend(monkeypatch)
    monkeypatch.setattr(ul, "table_drive_impossible_here", lambda: False)
    monkeypatch.setattr(T, "windows_driver_state", lambda: ("none", {"seen": False}))
    monkeypatch.setattr(T, "windows_unknown_without_driver", lambda: ["0765:7001"])
    with caplog.at_level(logging.INFO, logger=T.__name__):
        with pytest.raises(T.NotFound) as e:
            T.open_isis(system="win32")
    assert (e.value.problem, e.value.detail) == ("driver-missing-unknown", "0765:7001")
    # nothing could be searched (no libusb0.dll), so nothing usable was found (review S1)
    assert asked == ["win32"] and "0765:7001" in caplog.text


def test_a_known_isis_with_its_driver_is_not_held_up_by_another_xrite_device(monkeypatch):
    import core.usb_library as ul
    from workflow.isis.drive import transport as T
    asked = _backend(monkeypatch, "probe")
    monkeypatch.setattr(ul, "table_drive_impossible_here", lambda: False)
    monkeypatch.setattr(T, "windows_driver_state", lambda: ("libusb0", {}))
    monkeypatch.setattr(T, "windows_unknown_without_driver",
                        lambda: pytest.fail("asked although the i1iSis has its driver"))
    with pytest.raises(T.NotFound) as e:
        T.open_isis(system="win32")
    assert e.value.problem == "no-usb" and asked == ["win32"]


def test_the_drive_looks_at_both_xrite_vendor_ids():
    from workflow.isis.drive.transport import candidates, seen_line

    class _Ep:
        def __init__(self, a):
            self.bEndpointAddress, self.bmAttributes, self.wMaxPacketSize = a, 2, 64

    class _Intf:
        bInterfaceClass = bInterfaceSubClass = bInterfaceProtocol = 0xFF

        def endpoints(self):
            return [_Ep(0x02), _Ep(0x81)]

    class _Dev:
        def __init__(self, vid, pid):
            self.idVendor, self.idProduct = vid, pid

        def __getitem__(self, i):
            return [_Intf()]
    new, i1d3, xl, other = (_Dev(0x0765, 0x7001), _Dev(0x0765, 0x5020), _Dev(0x0971, 0x2006),
                            _Dev(0x1A86, 0x7523))
    known, maybe, rest = candidates([new, i1d3, xl, other])
    assert known == [xl] and maybe == [new] and rest == []
    assert seen_line(new).startswith("0765:7001, shaped like")
    assert seen_line(i1d3).startswith("0765:5020 (")


def test_the_unknown_device_offer_window(qapp, monkeypatch):
    import ui.isis_drive_window as D
    from workflow import measurement_messages as M
    shown = []

    def exec_(self):
        from PyQt6.QtWidgets import QLabel, QPushButton
        buttons = self.findChildren(QPushButton)
        shown.append((self.windowTitle(), [b.text() for b in buttons],
                      " ".join(lb.text() for lb in self.findChildren(QLabel))))
        next(b for b in buttons if b.text() == "Open the Instrument drivers window").click()
        return 1
    monkeypatch.setattr(D.IsisPopup, "exec", exec_)
    got = D.ending_window(None, D.DriveEnding("not_found", "driver-missing-unknown",
                                              extra={"ids": "0765:7001"}), "#56d6a5")
    assert got == D.INSTALL_DRIVER
    title, buttons, text = shown[0]
    assert title == M.M_ISIS_DRIVE_DRIVER_UNKNOWN.title
    assert buttons == ["Not now", "Open the Instrument drivers window"]
    assert "0765:7001" in text


def test_the_unknown_device_message():
    from workflow import measurement_messages as M
    msg = M.M_ISIS_DRIVE_DRIVER_UNKNOWN
    assert not msg.approved and msg.id == "M-ISIS-DRIVE-DRIVER-UNKNOWN"
    title, body = msg.render(ids="0765:7001", install="I", window="W", button="B")
    assert "{" not in title + body and "—" not in title + body
    for words in ("0765:7001", "libusb-win32", "asks you whether the device is your i1iSis",
                  "i1Profiler cannot use it until X-Rite's driver is put back",
                  "Nothing was sent to it", "app log"):
        assert words in body, words


def test_the_not_found_text_is_true_for_a_model_chromiq_does_not_know():
    from ui.isis_drive_window import not_found_detail
    said = not_found_detail("none", "win32")
    assert "possibly an i1iSis" in said and "you confirm it is yours first" in said


# ---- M2 in the Instrument drivers window ------------------------------------------------------

def _hardware_with_unknown(monkeypatch, devices):
    asked, installed = _hardware(monkeypatch, [])

    def enumerate_connected(**kw):
        asked.append(kw)
        return [d for d in devices
                if kw.get("include_isis")
                or not (inst.is_isis(d.vid, d.pid) or getattr(d, "unknown_model", False))]
    monkeypatch.setattr(inst, "enumerate_connected", enumerate_connected)
    return asked, installed


def test_the_window_lists_an_unknown_device_as_possibly_an_isis(
        dialog, on_windows, subopt, monkeypatch):
    asked, installed = _hardware_with_unknown(monkeypatch, [_unknown(UNKNOWN_0765), _pro(True)])
    with ModalDriver(lambda w: _button(w, "Close").click()) as drv:
        dialog._show_usb_installer()
    said = drv.text_of(0)
    assert "X-Rite device 0765:7001, possibly an i1iSis (model not known yet)" in said
    assert "the button asks you whether it is your i1iSis" in said
    assert "i1Profiler cannot use the i1iSis until X-Rite's driver is put back" in said
    assert installed == []


def test_sub_option_off_an_unknown_device_is_never_listed(dialog, on_windows, subopt, monkeypatch):
    subopt["isis"] = False
    asked, installed = _hardware_with_unknown(monkeypatch, [_unknown(), _pro(True)])
    with ModalDriver(lambda w: _button(w, "Close").click()) as drv:
        dialog._show_usb_installer()
    assert asked == [{}] and "possibly an i1iSis" not in drv.text_of(0)


@pytest.mark.parametrize("answer", [False, True])
def test_the_install_asks_first_and_installs_only_on_the_persons_word(
        dialog, on_windows, subopt, monkeypatch, answer):
    asked, installed = _hardware_with_unknown(monkeypatch, [_unknown(UNKNOWN_0765)])
    questions = []
    monkeypatch.setattr(sd.SettingsDialog, "_confirm_possible_isis",
                        lambda self, ids, **kw: questions.append(ids) or answer)
    steps = [lambda w: _button(w, "Install Driver for the i1iSis").click()]
    steps.append((lambda w: _ok_button(w).click()) if answer
                 else (lambda w: _button(w, "Close").click()))
    with ModalDriver(*steps):
        dialog._show_usb_installer()
    assert questions == [["0765:7001"]]
    if answer:
        assert [(d.vid, d.pid) for d in installed] == [UNKNOWN_0765]
        assert installed[0].choice.model_confirmed is True
        assert inst._isis_choice_holds(installed[0])
    else:
        assert installed == []


def test_a_known_isis_beside_an_unknown_one_is_installed_without_the_unknown_on_cancel(
        dialog, on_windows, subopt, monkeypatch):
    asked, installed = _hardware_with_unknown(monkeypatch, [_isis(), _unknown()])
    monkeypatch.setattr(sd.SettingsDialog, "_confirm_possible_isis",
                        lambda self, ids, **kw: False)
    with ModalDriver(lambda w: _button(w, "Install Driver for the i1iSis").click(),
                     lambda w: _ok_button(w).click()):
        dialog._show_usb_installer()
    assert [(d.vid, d.pid) for d in installed] == [ISIS]
    assert installed[0].choice.model_confirmed is False


@pytest.mark.parametrize("press,want", [("Cancel", False), ("It is my i1iSis", True)])
def test_the_question_itself(dialog, press, want):
    said = []

    def answer(w):
        said.append(w.text())
        _button(w, press).click()
    with ModalDriver(answer):
        got = dialog._confirm_possible_isis(["0765:7001"])
    assert got is want
    assert "0765:7001" in said[0] and "nothing is installed and nothing is sent to it" in said[0]
    assert "—" not in sd.possible_isis_question_text(["0765:7001"])


# ---- S1: the CI download --------------------------------------------------------------------

def test_the_ci_wdi_simple_is_pinned_checked_and_cannot_fail_the_job():
    yml = (Path(__file__).resolve().parents[2] / ".github/workflows/tests.yml").read_text(
        encoding="utf-8")
    step = yml[yml.index("- name: Fetch the shipped wdi-simple"):]
    step = step[:step.index("\n      - name:", 10)]
    assert re.search(r"WDI_TAG: v\d+\.\d+\.\d+\n", step)
    assert re.search(r"WDI_SHA256: [0-9a-f]{64}\n", step)
    assert "sha256sum -c" in step
    assert "set -e" not in step.replace("set -uo", "")           # a failure warns, never fails
    assert step.count("::warning::") >= 4 and "::error::" not in step
    # REQUIRED is set only after the checked binary is in place
    assert step.index("sha256sum -c") < step.index("CHROMIQ_CI_WDI_REQUIRED=1")
    assert "gh release download \"$WDI_TAG\"" in step


# ---- fix round 2: the safety review ----------------------------------------------------------

def test_two_unknown_devices_are_asked_about_one_by_one(dialog, on_windows, subopt, monkeypatch):
    """Safety review B1: one answer never covers another device. Yes to the first, Cancel to
    the second: only the first is installed, and each question says there are several."""
    a, b = _unknown(UNKNOWN_0971), _unknown(UNKNOWN_0765)
    asked, installed = _hardware_with_unknown(monkeypatch, [a, b])
    questions = []

    def confirm(self, ids, more_than_one=False):
        questions.append((ids, more_than_one))
        return ids == ["0971:20ff"]
    monkeypatch.setattr(sd.SettingsDialog, "_confirm_possible_isis", confirm)
    with ModalDriver(lambda w: _button(w, "Install Driver for the i1iSis").click(),
                     lambda w: _ok_button(w).click()):
        dialog._show_usb_installer()
    assert questions == [(["0971:20ff"], True), (["0765:7001"], True)]
    assert [(d.vid, d.pid) for d in installed] == [UNKNOWN_0971]
    assert installed[0].choice.model_confirmed is True


def test_the_question_names_one_device_and_says_when_there_are_several():
    one = sd.possible_isis_question_text(["0765:7001"])
    several = sd.possible_isis_question_text(["0765:7001"], more_than_one=True)
    assert "More than one X-Rite device" not in one
    assert "More than one X-Rite device that ChromIQ does not know is connected" in several
    assert "unplug the other X-Rite devices" in several and "\u2014" not in several


def _usb(monkeypatch, devices):
    """A libusb0 backend whose search finds *devices* (pyusb stand-ins)."""
    import sys as _sys
    import types
    import core.usb_library as ul
    monkeypatch.setattr(ul, "table_backend",
                        lambda system=None, dll_path=None: ul.TableBackend(object(), "libusb0", ""))
    core = types.SimpleNamespace(
        find=lambda find_all, idVendor, backend: [d for d in devices if d.idVendor == idVendor])
    usb = types.ModuleType("usb")
    usb.core, usb.util = core, types.SimpleNamespace()
    monkeypatch.setitem(_sys.modules, "usb", usb)
    monkeypatch.setitem(_sys.modules, "usb.core", core)
    monkeypatch.setitem(_sys.modules, "usb.util", usb.util)


class _Ep:
    def __init__(self, a):
        self.bEndpointAddress, self.bmAttributes, self.wMaxPacketSize = a, 2, 64


class _Intf:
    bInterfaceClass = bInterfaceSubClass = bInterfaceProtocol = 0xFF

    def endpoints(self):
        return [_Ep(0x02), _Ep(0x81)]


class _Dev:
    def __init__(self, vid, pid):
        self.idVendor, self.idProduct = vid, pid

    def __getitem__(self, i):
        return [_Intf()]


def test_a_working_unknown_model_is_tried_before_another_device_is_offered(monkeypatch):
    """Safety review S1: an unknown i1iSis model that already has libusb-win32 is found and
    asked about; another unknown X-Rite device without the driver does not block it."""
    import core.usb_library as ul
    from workflow.isis.drive import transport as T
    monkeypatch.setattr(ul, "table_drive_impossible_here", lambda: False)
    monkeypatch.setattr(T, "windows_driver_state", lambda: ("none", {"seen": False}))
    monkeypatch.setattr(T, "windows_unknown_without_driver", lambda: ["0765:7777"])
    _usb(monkeypatch, [_Dev(0x0765, 0x8888)])
    with pytest.raises(T.NotFound) as e:
        T.open_isis(system="win32")
    assert (e.value.problem, e.value.detail) == ("maybe-other-model", "0765:8888")


def test_with_nothing_usable_found_the_unknown_device_is_offered(monkeypatch):
    import core.usb_library as ul
    from workflow.isis.drive import transport as T
    monkeypatch.setattr(ul, "table_drive_impossible_here", lambda: False)
    monkeypatch.setattr(T, "windows_driver_state", lambda: ("none", {"seen": False}))
    monkeypatch.setattr(T, "windows_unknown_without_driver", lambda: ["0765:7777"])
    _usb(monkeypatch, [])
    with pytest.raises(T.NotFound) as e:
        T.open_isis(system="win32")
    assert (e.value.problem, e.value.detail) == ("driver-missing-unknown", "0765:7777")


def test_x64_on_arm_names_only_a_known_isis_as_the_isis(dialog, on_windows, subopt, monkeypatch):
    """Safety review S3: a possible i1iSis is not called "The i1iSis" in the x64-on-ARM text."""
    asked, installed = _hardware_with_unknown(monkeypatch, [_unknown(UNKNOWN_0765)])
    import core.usb_library as ul
    monkeypatch.setattr(ul, "machine_is_arm64", lambda: True)
    monkeypatch.setattr(ul, "process_is_windows_arm64", lambda: False)
    with ModalDriver(lambda w: _button(w, "Close").click()) as drv:
        dialog._show_usb_installer()
    said = drv.text_of(0)
    assert "<b>The i1iSis</b> is connected" not in said and "The i1iSis is connected" not in said
    assert installed == []


def test_the_way_back_names_the_device_manager_entry_of_an_unknown_model():
    """Safety review T2: wdi-simple's --name is `possible_isis_name`, and the text says so."""
    said = sd.usb_isis_text([_unknown(UNKNOWN_0765)])
    assert "Device Manager lists it under the name ChromIQ gives it" in said
    assert "\u201cX-Rite device\u201d followed by these numbers" in said
    assert inst.possible_isis_name(*UNKNOWN_0765).startswith("X-Rite device ")
