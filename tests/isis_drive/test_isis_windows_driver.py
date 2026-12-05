"""The i1iSis in the Instrument drivers window on Windows, as the i1iO table (4.3.93).

Basti, 2026-12-05: *"isnt it mostly the same as for the other devices? then add this"*. 4.3.92's
"Measure with the i1iSis from ChromIQ (first try)" opens the i1iSis through libusb-win32 on
Windows (`workflow/isis/drive/transport.py::open_isis`, `core.usb_library.table_backend`), and
nothing installed that driver for it. Now the installer lists it exactly as it lists the table
(`core/usb_driver_installer.py`: ISIS_DEVICE, ExplicitIsisChoice, isis_device_for,
isis_driver_state, the guard in install_winusb), behind the sub-option.

Pinned here, with no hardware and no driver ever installed (every Windows path runs with the
platform patched and `install_winusb` replaced; a device carrying a valid choice is NEVER handed
to the real `install_winusb`, because on a Windows runner that would start wdi-simple):

1. the listing on and off, every id the drive's profiles know, nothing else changed;
2. the guard: no install without the person's choice, made only by the i1iSis's own button;
3. the driver states;
4. the window: its own section and button, the truthful i1Profiler text and the way back,
   sub-option off = exactly as before, the x64 build on an ARM PC not offered an install;
5. START: a known i1iSis without the driver is offered the Instrument drivers window, before
   anything is opened; the not-found texts no longer say ChromIQ cannot install the driver;
6. the texts: catalogued, proposed, no em dash.
"""
from __future__ import annotations

import sys
from types import SimpleNamespace

import pytest

import core.usb_driver_installer as inst

ISIS = ("0971", "2006")
TABLE = ("0971", "2004")
I1PRO = ("0971", "2000")

ENTRIES = [("VID_0971&PID_2006", [("6&c&0&3", "")]),
           ("VID_0971&PID_2004", [("6&a&0&1", "")]),
           ("VID_0971&PID_2000", [("6&b&0&2", "libusb0")])]


# ---- 1. the listing ------------------------------------------------------------------------

def test_every_id_the_drives_profiles_know_is_listed_and_nothing_more():
    """The family rule: never refuse a model. Every i1iSis id a profile knows is listed; a new
    profile with a new id turns this red until ISIS_DEVICE carries it."""
    from workflow.isis.drive import facts as F
    from workflow.isis.drive.profiles import profiles
    known = {(f"{F.VID.value:04x}", f"{pid:04x}") for p in profiles() for pid in p.usb_pids}
    assert set(inst.ISIS_DEVICE) == known == {ISIS}
    assert inst.ISIS_DEVICE[ISIS] == "X-Rite i1iSis XL"


def test_the_isis_is_no_instrument_no_table_and_no_serial_device():
    assert ISIS not in inst.KNOWN_COLORIMETERS
    assert not inst.is_table(*ISIS) and inst.is_isis(*ISIS)
    assert not inst.is_isis(*TABLE) and not inst.is_isis(*I1PRO)
    assert not inst.is_vendor_serial(*ISIS)


def test_the_isis_is_listed_only_when_asked_and_carries_no_choice():
    off = inst.attached_devices(ENTRIES, None)
    assert [(d.vid, d.pid) for d in off] == [I1PRO]
    on = inst.attached_devices(ENTRIES, None, include_isis=True)
    assert [(d.vid, d.pid) for d in on] == [ISIS, I1PRO]
    isis = on[0]
    assert isinstance(isis, inst.IsisUsbDevice) and isis.name == "X-Rite i1iSis XL"
    assert not isis.has_winusb and getattr(isis, "choice", None) is None
    assert inst.install_winusb(isis) is inst.InstallAttempt.REFUSED
    both = inst.attached_devices(ENTRIES, None, include_table=True, include_isis=True)
    assert [type(d).__name__ for d in both] == ["IsisUsbDevice", "TableUsbDevice", "UsbDevice"]


def test_listing_the_isis_changes_nothing_for_any_other_device():
    entries = ENTRIES + [("VID_0765&PID_6008", [("7&d&0&1", "")]),
                         ("VID_1A86&PID_7523", [("7&e&0&1", "usbser")])]
    for table in (False, True):
        without = inst.attached_devices(entries, None, include_table=table)
        with_isis = inst.attached_devices(entries, None, include_table=table, include_isis=True)
        assert [d for d in with_isis if not inst.is_isis(d.vid, d.pid)] == without
        assert [type(d) for d in with_isis if not inst.is_isis(d.vid, d.pid)] == \
            [type(d) for d in without]


def test_an_isis_with_the_driver_reads_as_installed_and_a_ghost_is_not_listed():
    entries = [("VID_0971&PID_2006", [("6&c&0&3", "libusb0")])]
    got = inst.attached_devices(entries, {"USB\\VID_0971&PID_2006\\6&C&0&3"}, include_isis=True)
    assert [(d.vid, d.pid, d.has_winusb) for d in got] == [("0971", "2006", True)]
    assert inst.attached_devices(entries, set(), include_isis=True) == []


def test_unbound_targets_re_reads_the_isis_only_when_it_was_a_target(monkeypatch):
    calls = []

    def fake(**kw):
        calls.append(kw)
        return [inst.IsisUsbDevice("0971", "2006", "X-Rite i1iSis XL", False),
                inst.UsbDevice("0971", "2000", "GretagMacbeth i1 Pro / i1 Pro 2", False)]
    monkeypatch.setattr(inst, "enumerate_connected", fake)
    pro = inst.UsbDevice("0971", "2000", "GretagMacbeth i1 Pro / i1 Pro 2", False)
    inst.unbound_targets([pro])
    assert calls == [{}]                                 # the old call, no keyword at all
    isis = inst.isis_device_for(inst.ExplicitIsisChoice(inst.ISIS_CHOICE_WORDS), _isis())
    got = inst.unbound_targets([isis, pro])
    assert calls[-1] == {"include_isis": True}
    assert {(d.vid, d.pid) for d in got} == {ISIS, I1PRO}
    table = inst.table_device_for(inst.ExplicitTableChoice(inst.TABLE_CHOICE_WORDS))
    inst.unbound_targets([table, isis])
    assert calls[-1] == {"include_table": True, "include_isis": True}


# ---- 2. the guard ---------------------------------------------------------------------------

def _isis(bound=False):
    return inst.IsisUsbDevice("0971", "2006", "X-Rite i1iSis XL", bound)


def _table(bound=False):
    return inst.TableUsbDevice("0971", "2004", "X-Rite i1iO 2 table", bound)


def _pro(bound=False):
    return inst.UsbDevice("0971", "2000", "GretagMacbeth i1 Pro / i1 Pro 2", bound)


def test_the_guard_refuses_an_isis_without_the_persons_choice():
    plain = inst.UsbDevice("0971", "2006", "X-Rite i1iSis XL", False)
    assert inst.install_winusb(plain) is inst.InstallAttempt.REFUSED
    assert inst.install_winusb(_isis()) is inst.InstallAttempt.REFUSED
    # the table's choice is not the i1iSis's
    forged = _isis()
    forged.choice = inst.ExplicitTableChoice(inst.TABLE_CHOICE_WORDS)
    forged.choice.for_device = ISIS
    assert inst.install_winusb(forged) is inst.InstallAttempt.REFUSED
    # a choice made for another device
    other = _isis()
    other.choice = inst.ExplicitIsisChoice(inst.ISIS_CHOICE_WORDS)
    other.choice.for_device = TABLE
    assert inst.install_winusb(other) is inst.InstallAttempt.REFUSED
    # and the table still refuses the i1iSis's choice
    t = _table()
    t.choice = inst.ExplicitIsisChoice(inst.ISIS_CHOICE_WORDS)
    t.choice.for_device = TABLE
    assert inst.install_winusb(t) is inst.InstallAttempt.REFUSED


def test_the_choice_needs_its_exact_words_and_is_only_for_the_isis():
    with pytest.raises(ValueError):
        inst.ExplicitIsisChoice("yes")
    with pytest.raises(ValueError):
        inst.ExplicitIsisChoice(inst.TABLE_CHOICE_WORDS)
    with pytest.raises(ValueError):
        inst.isis_device_for(inst.ISIS_CHOICE_WORDS, _isis())
    with pytest.raises(ValueError):
        inst.isis_device_for(inst.ExplicitIsisChoice(inst.ISIS_CHOICE_WORDS), _pro())
    with pytest.raises(ValueError):
        inst.isis_device_for(inst.ExplicitIsisChoice(inst.ISIS_CHOICE_WORDS), _table())
    dev = inst.isis_device_for(inst.ExplicitIsisChoice(inst.ISIS_CHOICE_WORDS), _isis())
    assert (dev.vid, dev.pid) == ISIS and isinstance(dev, inst.IsisUsbDevice)
    assert inst._isis_choice_holds(dev) and not inst._choice_holds(dev)


@pytest.mark.skipif(sys.platform == "win32",
                    reason="on Windows a device WITH the choice would really start wdi-simple")
def test_with_the_choice_the_guard_lets_it_through_to_the_platform_check():
    dev = inst.isis_device_for(inst.ExplicitIsisChoice(inst.ISIS_CHOICE_WORDS), _isis())
    assert inst.install_winusb(dev) is inst.InstallAttempt.NOT_WINDOWS


def test_only_the_instrument_drivers_window_builds_the_choice():
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    makers = sorted(f.relative_to(root).as_posix()
                    for d in ("core", "ui", "workflow") for f in (root / d).rglob("*.py")
                    if "ExplicitIsisChoice(" in f.read_text(encoding="utf-8")
                    and f.name != "usb_driver_installer.py")     # where it is defined
    assert makers == ["ui/dialogs/settings_dialog.py"]
    src = (root / "ui/dialogs/settings_dialog.py").read_text(encoding="utf-8")
    assert src.count("ExplicitIsisChoice(") == 1
    at = src.index("ExplicitIsisChoice(")
    branch = src[src.index("result == _ISIS and isis_devices"):at]
    assert len(branch) < 2500                         # inside that branch
    # an unknown model's confirmation comes only from the person's answer (review M2)
    assert "ok = self._confirm_possible_isis([one]," in branch     # once per device (B1)


# ---- 3. the driver states -------------------------------------------------------------------

ISIS_ID = "USB\\VID_0971&PID_2006\\6&C&0&3"


@pytest.mark.parametrize("entries,present,state", [
    (None, None, "cannot_tell"),
    ([], set(), "none"),
    ([("VID_0971&PID_2006", [("6&c&0&3", "")])], {ISIS_ID}, "none"),
    ([("VID_0971&PID_2006", [("6&c&0&3", "libusb0")])], {ISIS_ID}, "libusb0"),
    ([("VID_0971&PID_2006", [("6&c&0&3", "xrite_isis")])], {ISIS_ID}, "vendor_driver"),
    # the table's or an instrument's driver says nothing about the i1iSis
    ([("VID_0971&PID_2004", [("6&a&0&1", "libusb0")])], set(), "none"),
])
def test_the_isis_driver_states(entries, present, state):
    assert inst.isis_driver_state(entries, present)[0] == state


def test_the_isis_and_the_table_are_read_apart():
    entries = [("VID_0971&PID_2006", [("6&c&0&3", "libusb0")]),
               ("VID_0971&PID_2004", [("6&a&0&1", "xrite")])]
    present = {"USB\\VID_0971&PID_2006\\6&C&0&3", "USB\\VID_0971&PID_2004\\6&A&0&1"}
    assert inst.isis_driver_state(entries, present)[0] == "libusb0"
    assert inst.table_driver_state(entries, present)[0] == "vendor_driver"
    # review of 4.3.93, S2: without presence the i1iSis is "cannot tell" (the table as before)
    assert inst.isis_driver_state(entries, None)[0] == "cannot_tell"
    assert inst.table_driver_state(entries, None)[0] == "vendor_driver"


def test_the_state_off_windows_cannot_be_told():
    if sys.platform == "win32":
        pytest.skip("this is the not-Windows answer")
    assert inst.isis_driver_state_now() == ("cannot_tell", {"why": "not Windows"})


# ---- 4. the Instrument drivers window -------------------------------------------------------

from tests.test_usb_driver_dialog import (  # noqa: E402  (its fixtures and helpers)
    ModalDriver, _button, _ok_button, dialog, qapp_for_driving,  # noqa: F401
)
from ui.dialogs import settings_dialog as sd  # noqa: E402


@pytest.fixture
def on_windows(monkeypatch):
    monkeypatch.setattr(sd, "_sys", SimpleNamespace(platform="win32"))


@pytest.fixture
def subopt(monkeypatch):
    """The i1iSis drive sub-option (on) and the i1iO Beta (off), as the window reads them."""
    from workflow.i1io import support as i1io
    from workflow.isis.drive import support
    state = {"isis": True, "table": False}
    monkeypatch.setattr(support, "drive_enabled", lambda s: state["isis"])
    monkeypatch.setattr(i1io, "i1io_enabled", lambda: state["table"])
    return state


def _hardware(monkeypatch, devices, *, arm64=False, arm64_build=False):
    import core.resource_path as rp
    import core.usb_library as ul
    asked, installed = [], []

    def enumerate_connected(**kw):
        asked.append(kw)
        return [d for d in devices
                if (kw.get("include_table") or not inst.is_table(d.vid, d.pid))
                and (kw.get("include_isis") or not inst.is_isis(d.vid, d.pid))]
    monkeypatch.setattr(inst, "enumerate_connected", enumerate_connected)
    monkeypatch.setattr(inst, "unbound_targets", lambda t: [])

    def install(d, **kw):
        installed.append(d)
        return inst.InstallAttempt.INSTALLED
    monkeypatch.setattr(inst, "install_winusb", install)
    monkeypatch.setattr(ul, "machine_is_arm64", lambda: arm64)
    monkeypatch.setattr(ul, "process_is_windows_arm64", lambda: arm64_build)
    monkeypatch.setattr(sd.SettingsDialog, "_serial_states", lambda self: [])

    class _P:
        def exists(self):
            return True
    monkeypatch.setattr(rp, "resource_path", lambda p: _P())
    return asked, installed


GUIDE_STEPS = ("Device Manager", "Update Driver Software...",
               "let me pick from a list of device drivers on my computer",
               "Browse my computer for drivers")


def test_sub_option_off_the_window_is_exactly_as_before(dialog, on_windows, subopt, monkeypatch):
    subopt["isis"] = False
    asked, installed = _hardware(monkeypatch, [_isis(), _pro(False)])
    with ModalDriver(lambda w: _button(w, "Install Driver").click(),
                     lambda w: _ok_button(w).click()) as drv:
        dialog._show_usb_installer()
    assert asked == [{}]                                 # the old call, word for word
    assert "i1iSis" not in drv.text_of(0)
    assert [(d.vid, d.pid) for d in installed] == [I1PRO]


def test_sub_option_on_lists_the_isis_and_says_what_it_means(
        dialog, on_windows, subopt, monkeypatch):
    asked, installed = _hardware(monkeypatch, [_isis(), _pro(True)])
    seen = []

    def look_then_close(w):
        from PyQt6.QtWidgets import QGroupBox
        seen.append([g.title() for g in w.findChildren(QGroupBox)])
        _button(w, "Close").click()
    with ModalDriver(look_then_close) as drv:
        dialog._show_usb_installer()
    said = drv.text_of(0)
    assert asked == [{"include_isis": True}]
    assert "The i1iSis (beta)" in seen[0]
    assert "Connected i1iSis:" in said and "X-Rite i1iSis XL: driver not installed" in said
    assert "X-Rite's own driver no longer holds it" in said
    assert "i1Profiler cannot use the i1iSis until X-Rite's driver is put back" in said
    for step in GUIDE_STEPS:
        assert step in said
    assert "<b>Install Driver for the i1iSis</b> is for the i1iSis alone" in \
        sd.usb_isis_text([_isis()], button="Install Driver for the i1iSis")
    assert installed == []                               # Close installs nothing


def test_the_instruments_button_never_takes_the_isis_along(
        dialog, on_windows, subopt, monkeypatch):
    asked, installed = _hardware(monkeypatch, [_isis(), _pro(False)])
    with ModalDriver(lambda w: _button(w, "Install Driver").click(),
                     lambda w: _ok_button(w).click()):
        dialog._show_usb_installer()
    assert [(d.vid, d.pid) for d in installed] == [I1PRO]
    assert type(installed[0]) is inst.UsbDevice


def test_the_isis_button_installs_for_the_isis_alone_with_the_choice(
        dialog, on_windows, subopt, monkeypatch):
    asked, installed = _hardware(monkeypatch, [_pro(False), _isis()])
    with ModalDriver(lambda w: _button(w, "Install Driver for the i1iSis").click(),
                     lambda w: _ok_button(w).click()):
        dialog._show_usb_installer()
    assert [(d.vid, d.pid) for d in installed] == [ISIS]
    assert inst._isis_choice_holds(installed[0])


def test_with_the_table_too_each_has_its_own_section_and_button(
        dialog, on_windows, subopt, monkeypatch):
    subopt["table"] = True
    listed = [_pro(), _table(), _isis()]
    asked, installed = _hardware(monkeypatch, listed)
    for label, want in (("Install Driver for the Table", TABLE),
                        ("Install Driver for the i1iSis", ISIS),
                        ("Install Driver", I1PRO)):
        installed.clear()
        with ModalDriver(lambda w, lb=label: _button(w, lb).click(),
                         lambda w: _ok_button(w).click()):
            dialog._show_usb_installer()
        assert [(d.vid, d.pid) for d in installed] == [want], label
    assert asked[0] == {"include_table": True, "include_isis": True}


def test_a_bound_isis_offers_a_reinstall(dialog, on_windows, subopt, monkeypatch):
    asked, installed = _hardware(monkeypatch, [_isis(True)])
    with ModalDriver(lambda w: _button(w, "Reinstall Driver for the i1iSis").click(),
                     lambda w: _ok_button(w).click()):
        dialog._show_usb_installer()
    assert [(d.vid, d.pid) for d in installed] == [ISIS]


def test_only_the_isis_carries_the_certificate_disclosure_itself(
        dialog, on_windows, subopt, monkeypatch):
    asked, installed = _hardware(monkeypatch, [_isis()])
    seen = []

    def look_then_close(w):
        seen.append(_button(w, sd._label_what_this_changes()) is not None)
        _button(w, "Close").click()
    with ModalDriver(look_then_close) as drv:
        dialog._show_usb_installer()
    assert seen == [True]
    import re
    notice = re.sub(r"<[^>]+>", "", sd.usb_certificate_notice_line()).strip()
    assert notice[:40] in drv.text_of(0)


def test_the_x64_build_on_an_arm64_pc_is_not_offered_an_install_for_the_isis(
        dialog, on_windows, subopt, monkeypatch):
    asked, installed = _hardware(monkeypatch, [_isis()], arm64=True)
    buttons = []

    def look_then_close(w):
        buttons.append(_button(w, "Install Driver for the i1iSis"))
        _button(w, "Close").click()
    with ModalDriver(look_then_close) as drv:
        dialog._show_usb_installer()
    said = drv.text_of(0)
    assert "on this Windows for ARM computer it cannot drive the i1iSis" in said
    assert "ChromIQ-Windows-arm64" in said
    assert buttons == [None] and installed == []


def test_the_isis_text_alone():
    assert sd.usb_isis_text([_pro()]) == ""
    assert sd.usb_isis_text([_table()]) == ""
    assert sd.usb_isis_button_label([], True) is None
    assert sd.usb_isis_button_label([_isis()], True) == "Install Driver for the i1iSis"
    assert sd.usb_isis_button_label([_isis(True)], True) == "Reinstall Driver for the i1iSis"
    assert sd.usb_isis_button_label([_isis()], False) == sd._label_open_zadig()
    assert "Windows for ARM" in sd.usb_isis_text([], [_isis()])


# ---- 5. START ---------------------------------------------------------------------------------

def test_a_missing_driver_is_said_only_for_a_connected_isis():
    from workflow.isis.drive.transport import driver_missing
    assert driver_missing("vendor_driver", {"services": ["x"]})
    assert driver_missing("none", {"seen": True})                  # here, no driver at all
    assert not driver_missing("none", {"seen": True, "present": False})   # remembered only
    assert not driver_missing("none", {"seen": False, "present": False})
    assert not driver_missing("libusb0", {})
    assert not driver_missing("cannot_tell", {})


def _no_backend(monkeypatch, problem="no-libusb0-dll"):
    import core.usb_library as ul
    asked = []

    def tb(system=None, dll_path=None):
        asked.append(system)
        return ul.TableBackend(None, "libusb0", problem)
    monkeypatch.setattr(ul, "table_backend", tb)
    return asked


def test_start_on_windows_offers_the_driver_before_anything_is_opened(monkeypatch):
    from workflow.isis.drive import transport as T
    asked = _no_backend(monkeypatch)
    monkeypatch.setattr(T, "windows_driver_state", lambda: ("vendor_driver", {}))
    with pytest.raises(T.NotFound) as e:
        T.open_isis(system="win32")
    assert e.value.problem == "driver-missing" and asked == []   # no USB library touched


def test_a_listed_driver_without_its_file_is_said_as_such(monkeypatch):
    from workflow.isis.drive import transport as T
    _no_backend(monkeypatch)
    monkeypatch.setattr(T, "windows_driver_state", lambda: ("libusb0", {}))
    with pytest.raises(T.NotFound) as e:
        T.open_isis(system="win32")
    assert e.value.problem == "driver-file"


def test_an_isis_not_seen_goes_on_to_the_opening_as_before(monkeypatch):
    from workflow.isis.drive import transport as T
    asked = _no_backend(monkeypatch, "probe")
    monkeypatch.setattr(T, "windows_driver_state", lambda: ("none", {"seen": False}))
    with pytest.raises(T.NotFound) as e:
        T.open_isis(system="win32")
    assert e.value.problem == "no-usb" and asked == ["win32"]


def test_off_windows_the_driver_is_never_asked(monkeypatch):
    from workflow.isis.drive import transport as T
    _no_backend(monkeypatch, "no-libusb")
    monkeypatch.setattr(T, "windows_driver_state",
                        lambda: pytest.fail("asked off Windows"))
    for system in ("darwin", "linux"):
        with pytest.raises(T.NotFound) as e:
            T.open_isis(system=system)
        assert e.value.problem == "no-usb"


def test_the_not_found_texts_tell_the_truth_on_windows():
    from ui.isis_drive_window import not_found_detail
    for problem in ("none", "claim", "find", "no-usb"):
        said = not_found_detail(problem, "win32", "no-libusb0-dll")
        assert "cannot install" not in said
        assert "libusb-win32" in said and "Instrument drivers" in said
    arm = not_found_detail("no-usb", "win32", "libusb0-does-not-load-arm64")
    assert "ChromIQ-Windows-arm64" in arm
    # macOS and Linux unchanged
    assert not_found_detail("none", "darwin") == "no i1iSis was found"


@pytest.mark.parametrize("problem,msg_id,install", [
    ("driver-missing", "M-ISIS-DRIVE-DRIVER", "Install the driver for the i1iSis now"),
    ("driver-file", "M-ISIS-DRIVE-DRIVER-FILE", "Install the driver for the i1iSis again"),
])
def test_the_driver_offer_window(qapp, monkeypatch, problem, msg_id, install):
    import ui.isis_drive_window as D
    from workflow import measurement_messages as M
    shown = []

    def exec_(self):
        from PyQt6.QtWidgets import QPushButton
        buttons = self.findChildren(QPushButton)
        shown.append((self.windowTitle(), [b.text() for b in buttons]))
        next(b for b in buttons if b.text() == install).click()   # the install answer
        return 1
    monkeypatch.setattr(D.IsisPopup, "exec", exec_)
    got = D.ending_window(None, D.DriveEnding("not_found", problem), "#56d6a5")
    msg = getattr(M, "M_" + msg_id[2:].replace("-", "_"))
    assert msg.id == msg_id
    assert got == D.INSTALL_DRIVER
    assert shown == [(msg.title, ["Not now", install])]


def test_not_now_installs_nothing(qapp, monkeypatch):
    import ui.isis_drive_window as D
    monkeypatch.setattr(D.IsisPopup, "exec", lambda self: 0)     # Escape: esc_value None
    assert D.ending_window(None, D.DriveEnding("not_found", "driver-missing"),
                           "#56d6a5") is None


# ---- 6. the texts -----------------------------------------------------------------------------

def test_the_messages_are_catalogued_proposed_and_filled():
    from workflow import measurement_messages as M
    for msg in (M.M_ISIS_DRIVE_DRIVER, M.M_ISIS_DRIVE_DRIVER_FILE):
        assert not msg.approved
        title, body = msg.render(install="I", window="W", button="B")
        assert "{" not in title + body and "—" not in title + body
        assert "libusb-win32" in body and "START MEASUREMENT" in body
    _t, body = M.M_ISIS_DRIVE_DRIVER.render(install="I", window="W", button="B")
    assert "X-Rite's own driver no longer holds the i1iSis" in body
    assert "i1Profiler cannot use it until X-Rite's driver is put back" in body
    assert "Update Driver Software..." in body
