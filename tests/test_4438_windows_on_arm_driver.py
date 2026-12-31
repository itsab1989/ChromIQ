"""Windows on ARM refuses ChromIQ's USB driver unless Windows' test mode is on.

Measured 2026-12-29 in a Windows 11 ARM64 virtual machine with the published 4.3.137: test
mode on, exit 0 and installed; test mode off, exit -12 and "Driver package signer is not
trusted by system" in Windows' own log. The window used to promise the opposite."""
from __future__ import annotations

import ctypes
import json
import logging
import re
import shutil
from pathlib import Path

import pytest

import core.usb_driver_installer as inst
import core.usb_library as ul
from core.usb_driver_installer import InstallAttempt as A
from tests.test_usb_driver_dialog import (  # noqa: F401 - fixtures
    ModalDriver, _button, _fixed_hardware, _ok_button, dialog, on_windows, qapp_for_driving,
)
from ui.dialogs import settings_dialog as sd

ROOT = Path(__file__).resolve().parent.parent
PRO = inst.UsbDevice("0971", "2000", "X-Rite i1Pro", False)
PRO_OK = inst.UsbDevice("0971", "2000", "X-Rite i1Pro", True)
MUNKI = inst.UsbDevice("0971", "2007", "X-Rite ColorMunki", False)
FALSE_CLAIM = "works on x64 and ARM64"


def _computer(monkeypatch, *, arm: bool, mode: "bool | None") -> None:
    monkeypatch.setattr(ul, "machine_is_arm64", lambda: arm)
    monkeypatch.setattr(inst, "windows_test_mode", lambda: mode)
    # the way with wdi-simple: Windows 10 on ARM, or a build without the signed package
    # (the signed way: tests/test_signed_usb_driver_window.py)
    monkeypatch.setattr(inst, "signed_way_possible", lambda: False)


# ---- the computer's answers -------------------------------------------------------------

@pytest.mark.parametrize("arm, mode, want", [
    (True, False, "off"), (True, None, "unknown"), (True, True, ""),
    (False, False, ""), (False, None, ""), (False, True, "")])
def test_what_to_expect_of_this_computer(monkeypatch, arm, mode, want):
    _computer(monkeypatch, arm=arm, mode=mode)
    assert inst.driver_refusal_expected() == want


def test_the_computer_decides_and_not_the_build(monkeypatch):
    """An x64 ChromIQ under emulation on an ARM computer meets the same refusal."""
    monkeypatch.setattr(ul, "process_is_windows_arm64", lambda: False)
    _computer(monkeypatch, arm=True, mode=False)
    assert inst.driver_refusal_expected() == "off"


@pytest.mark.parametrize("flags, want", [(0x1, False), (0x3, True), (0x2, True), (0x0, False)])
def test_test_mode_is_the_second_flag(monkeypatch, flags, want):
    monkeypatch.setattr(inst.sys, "platform", "win32")
    monkeypatch.setattr(inst, "_code_integrity_options", lambda: flags)
    assert inst.windows_test_mode() is want


def test_a_test_mode_that_cannot_be_read_is_not_a_no(monkeypatch):
    def boom():
        raise OSError("refused")
    monkeypatch.setattr(inst.sys, "platform", "win32")
    monkeypatch.setattr(inst, "_code_integrity_options", boom)
    assert inst.windows_test_mode() is None


def test_windows_is_asked_the_way_that_was_measured(monkeypatch):
    """Class 103, eight bytes with their own length in front, and the flags in the second
    four: what the measurement on the ARM computer did."""
    asked = {}

    class _Nt:
        class NtQuerySystemInformation:
            restype = None

            def __new__(cls, what, buf, size, back):
                raw = ctypes.cast(buf, ctypes.POINTER(ctypes.c_uint32))
                asked.update(what=what.value, size=size.value, length=raw[0], back=back)
                raw[1] = 0x3
                return 0
    monkeypatch.setattr(ctypes, "WinDLL", lambda name: _Nt, raising=False)
    assert inst._code_integrity_options() == 0x3
    assert asked == {"what": 103, "size": 8, "length": 8, "back": None}


# ---- naming the ending ------------------------------------------------------------------

@pytest.mark.parametrize("code", [2 ** 32 - 12, 2 ** 32 - 19, 1, 0x800B0109])
def test_a_refusal_on_arm_is_named(monkeypatch, code):
    """-12 is what was measured; a code that names no other cause is read the same way."""
    _computer(monkeypatch, arm=True, mode=False)
    assert inst._judge_the_ending(A.FAILED, code) is A.REFUSED_BY_WINDOWS


@pytest.mark.parametrize("code", [-1, -5, -7, -9, -15])
def test_another_cause_on_arm_keeps_its_ending(monkeypatch, code):
    _computer(monkeypatch, arm=True, mode=False)
    assert inst._judge_the_ending(A.FAILED, code + 2 ** 32) is A.FAILED


def test_a_no_in_a_windows_security_window_is_a_no(monkeypatch):
    """-14: never a refusal by Windows, and elsewhere a failure as before."""
    _computer(monkeypatch, arm=True, mode=False)
    assert inst._judge_the_ending(A.FAILED, 2 ** 32 - 14) is A.CANCELLED_IN_WINDOWS
    assert A.CANCELLED_IN_WINDOWS in inst.HALTS_A_MULTI_DEVICE_RUN
    _computer(monkeypatch, arm=False, mode=False)
    assert inst._judge_the_ending(A.FAILED, 2 ** 32 - 14) is A.FAILED


@pytest.mark.parametrize("attempt", [a for a in A if a is not A.FAILED])
def test_no_other_ending_becomes_a_refusal(monkeypatch, attempt):
    _computer(monkeypatch, arm=True, mode=False)
    assert inst._judge_the_ending(attempt, None) is attempt


@pytest.mark.parametrize("arm, mode", [(True, True), (False, False), (False, None)])
def test_a_failure_anywhere_else_stays_a_failure(monkeypatch, arm, mode):
    _computer(monkeypatch, arm=arm, mode=mode)
    assert inst._judge_the_ending(A.FAILED, 4294967284) is A.FAILED


def test_the_next_instrument_is_not_tried_after_a_refusal():
    assert A.REFUSED_BY_WINDOWS in inst.HALTS_A_MULTI_DEVICE_RUN


def test_the_log_has_computer_test_mode_and_exit_code_in_one_line(monkeypatch, caplog):
    import core.ch34x_driver as ch
    monkeypatch.setattr(ch, "machine_arch", lambda: "ARM64")
    _computer(monkeypatch, arm=True, mode=False)
    monkeypatch.setattr(inst.log, "propagate", True)
    with caplog.at_level(logging.INFO, logger=inst.log.name):
        inst._judge_the_ending(A.FAILED, 4294967284)
        inst._judge_the_ending(A.CANCELLED_AT_PROMPT, None)
    lines = [r.getMessage() for r in caplog.records]
    assert lines == [
        "USB driver install: refused_by_windows (computer: ARM64, Windows test mode: off, "
        "installer exit code: -12)",
        "USB driver install: cancelled_at_prompt (computer: ARM64, Windows test mode: off, "
        "installer exit code: none)"]


# ---- the window -------------------------------------------------------------------------

def _open(monkeypatch, dialog, *steps, attempt=A.INSTALLED, devices=(PRO,), wdi=True,
          unbound=None):
    _fixed_hardware(monkeypatch, list(devices), wdi=wdi)
    monkeypatch.setattr(inst, "enumerate_connected", lambda **kw: list(devices))
    monkeypatch.setattr(inst, "install_winusb", lambda d, **kw: (
        attempt.pop(0) if isinstance(attempt, list) else attempt))
    if unbound is not None:
        monkeypatch.setattr(inst, "unbound_targets", unbound)
    with ModalDriver(*steps) as drv:
        dialog._show_usb_installer()
    return drv


def _groups(w):
    from PyQt6.QtWidgets import QGroupBox
    return [g.title() for g in w.findChildren(QGroupBox)]


def _record(seen):
    def look(w):
        seen["groups"] = _groups(w)
        seen["install"] = _button(w, "Install Driver") is not None \
            and _button(w, "Install Driver").isEnabled()
        seen["helps"] = _button(w, "What helps…") is not None
        _button(w, "Close").click()
    return look


@pytest.mark.parametrize("mode, start", [
    (False, "Windows will most likely refuse the USB driver on this computer."),
    (None, "Windows may refuse the USB driver on this computer.")])
def test_the_notice_comes_before_the_install_button(monkeypatch, dialog, on_windows, mode, start):
    _computer(monkeypatch, arm=True, mode=mode)
    seen = {}
    drv = _open(monkeypatch, dialog, _record(seen))
    assert seen["groups"][0] == "Windows on ARM"
    assert seen["install"] and seen["helps"]
    assert start in drv.text_of(0)


@pytest.mark.parametrize("arm, mode", [(True, True), (False, False), (False, None), (False, True)])
def test_no_notice_with_test_mode_on_nor_on_intel_and_amd(monkeypatch, dialog, on_windows,
                                                          arm, mode):
    _computer(monkeypatch, arm=arm, mode=mode)
    seen = {}
    drv = _open(monkeypatch, dialog, _record(seen))
    assert "Windows on ARM" not in seen["groups"] and not seen["helps"]
    assert "refuse" not in drv.text_of(0)


def test_no_notice_where_nothing_can_be_installed(monkeypatch, dialog, on_windows):
    _computer(monkeypatch, arm=True, mode=False)
    seen = {}
    _open(monkeypatch, dialog, _record(seen), devices=())
    assert "Windows on ARM" not in seen["groups"]


def test_what_helps_opens_the_guide_and_the_window_stays(monkeypatch, dialog, on_windows):
    from PyQt6.QtGui import QDesktopServices
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda u: opened.append(u.toString()))
    _computer(monkeypatch, arm=True, mode=False)

    def press(w):
        _button(w, "What helps…").click()
        assert w.isVisible()
        _button(w, "Close").click()
    _open(monkeypatch, dialog, press)
    assert opened == [inst.WINDOWS_ON_ARM_HELP_URL]


def test_after_a_refusal_the_window_says_so_and_offers_no_zadig(monkeypatch, dialog, on_windows):
    from PyQt6.QtGui import QDesktopServices
    opened, zadig, buttons = [], [], []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda u: opened.append(u.toString()))
    monkeypatch.setattr(inst, "launch_zadig", lambda: zadig.append(1))
    _computer(monkeypatch, arm=True, mode=False)

    def second(w):
        from PyQt6.QtWidgets import QPushButton
        buttons.extend(b.text() for b in w.findChildren(QPushButton))
        _button(w, "What helps…").click()
    drv = _open(monkeypatch, dialog, lambda w: _button(w, "Install Driver").click(), second,
                attempt=A.REFUSED_BY_WINDOWS)
    said = drv.text_of(1)
    assert "Windows refused the driver, so it was not installed." in said
    assert "failed or was cancelled" not in said
    assert sorted(buttons) == ["OK", "What helps…"]
    assert opened == [inst.WINDOWS_ON_ARM_HELP_URL] and zadig == []


def test_enter_and_ok_only_close_the_refusal_window(monkeypatch, dialog, on_windows):
    from PyQt6.QtGui import QDesktopServices
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda u: opened.append(1))
    _computer(monkeypatch, arm=True, mode=False)
    _open(monkeypatch, dialog, lambda w: _button(w, "Install Driver").click(),
          lambda w: _ok_button(w).click(), attempt=A.REFUSED_BY_WINDOWS)
    assert opened == []


@pytest.mark.parametrize("attempt", [A.ELEVATION_REFUSED, A.FAILED])
def test_another_failure_on_arm_keeps_its_window(monkeypatch, dialog, on_windows,
                                                            attempt):
    _computer(monkeypatch, arm=True, mode=False)
    drv = _open(monkeypatch, dialog, lambda w: _button(w, "Install Driver").click(),
                lambda w: _ok_button(w).click(), attempt=attempt)
    said = drv.text_of(1)
    assert "Automatic installation failed or was cancelled." in said
    assert "Windows refused" not in said


@pytest.mark.parametrize("mode", [False, None])
def test_after_a_no_the_window_only_says_cancelled(monkeypatch, dialog, on_windows, mode):
    from PyQt6.QtWidgets import QPushButton
    buttons = []
    _computer(monkeypatch, arm=True, mode=mode)

    def second(w):
        buttons.extend(b.text() for b in w.findChildren(QPushButton))
        _ok_button(w).click()
    drv = _open(monkeypatch, dialog, lambda w: _button(w, "Install Driver").click(), second,
                attempt=A.CANCELLED_AT_PROMPT)
    assert "The installation was cancelled, and nothing was changed." in drv.text_of(1)
    assert "Zadig" not in drv.text_of(1) and buttons == ["OK"]


@pytest.mark.parametrize("endings, bound, missing", [
    ([A.CANCELLED_IN_WINDOWS], [], "both"),
    ([A.INSTALLED, A.CANCELLED_AT_PROMPT], [0], "second"),
    ([A.INSTALLED, A.CANCELLED_IN_WINDOWS], [0], "second")])
def test_after_a_later_no_there_is_no_zadig_and_no_false_word(
        monkeypatch, dialog, on_windows, endings, bound, missing):
    from PyQt6.QtWidgets import QPushButton
    _computer(monkeypatch, arm=True, mode=False)
    devices = (inst.UsbDevice(PRO_OK.vid, PRO_OK.pid, "First", False),
               inst.UsbDevice(MUNKI.vid, MUNKI.pid, "Second", False))
    buttons = []

    def second(w):
        buttons.extend(b.text() for b in w.findChildren(QPushButton))
        _ok_button(w).click()
    drv = _open(monkeypatch, dialog, lambda w: _button(w, "Install Driver").click(), second,
                devices=devices, attempt=list(endings),
                unbound=lambda t: [d for i, d in enumerate(t) if i not in bound])
    said = drv.text_of(1)
    assert "The installation was cancelled before it was finished." in said
    assert ("start the installation once more" in said) is ("not installed for" in said)
    assert "nothing was changed" not in said and "Zadig" not in said and buttons == ["OK"]
    names = {"both": "First, Second", "second": "Second"}[missing]
    assert f"The driver is not installed for: {names}." in said


@pytest.mark.parametrize("arm, mode", [(True, True), (False, False)])
def test_after_a_no_elsewhere_the_window_is_as_before(monkeypatch, dialog, on_windows, arm, mode):
    _computer(monkeypatch, arm=arm, mode=mode)
    drv = _open(monkeypatch, dialog, lambda w: _button(w, "Install Driver").click(),
                lambda w: _ok_button(w).click(), attempt=A.CANCELLED_AT_PROMPT)
    assert "Automatic installation failed or was cancelled." in drv.text_of(1)


# ---- a driver that is already there -----------------------------------------------------

NOTHING_TO_DO = ("The driver is installed. If ChromIQ can open your instrument, there is nothing "
                 "to do.")


@pytest.mark.parametrize("mode", [False, None])
def test_with_every_driver_installed_there_is_no_warning(monkeypatch, dialog, on_windows, mode):
    _computer(monkeypatch, arm=True, mode=mode)
    seen = {}
    drv = _open(monkeypatch, dialog, _record(seen), devices=(PRO_OK,))
    said = drv.text_of(0)
    assert "Windows on ARM" not in seen["groups"] and not seen["helps"]
    assert NOTHING_TO_DO in said and "refuse the USB driver" not in said
    assert "run the installer again" not in said
    assert "If you still want to use Reinstall Driver, this is what happens:" in said


@pytest.mark.parametrize("arm, mode", [(True, True), (False, False)])
def test_installed_elsewhere_the_window_is_as_before(monkeypatch, dialog, on_windows, arm, mode):
    _computer(monkeypatch, arm=arm, mode=mode)
    drv = _open(monkeypatch, dialog, _record({}), devices=(PRO_OK,))
    assert NOTHING_TO_DO not in drv.text_of(0)
    assert "run the installer again" in drv.text_of(0)


def test_one_of_two_missing_keeps_the_notice(monkeypatch, dialog, on_windows):
    _computer(monkeypatch, arm=True, mode=False)
    seen = {}
    drv = _open(monkeypatch, dialog, _record(seen), devices=(PRO_OK, MUNKI))
    assert seen["groups"][0] == "Windows on ARM" and seen["install"]
    assert NOTHING_TO_DO not in drv.text_of(0)


def test_a_refused_reinstall_claims_nothing_about_the_old_driver(monkeypatch, dialog, on_windows):
    _computer(monkeypatch, arm=True, mode=False)
    drv = _open(monkeypatch, dialog, lambda w: _button(w, "Reinstall Driver").click(),
                lambda w: _ok_button(w).click(), attempt=A.REFUSED_BY_WINDOWS,
                devices=(PRO_OK,))
    said = drv.text_of(1)
    assert "so it was not installed again." in said
    assert "ChromIQ cannot tell from here whether the driver" in said


@pytest.mark.parametrize("which", ["table", "isis"])
@pytest.mark.parametrize("bound", [True, False])
def test_the_table_and_the_isis_follow_the_same_rule(monkeypatch, dialog, on_windows, which,
                                                     bound):
    import workflow.i1io.support as i1io
    import workflow.isis.drive.support as isis
    monkeypatch.setattr(i1io, "i1io_enabled", lambda *a: which == "table")
    monkeypatch.setattr(isis, "drive_enabled", lambda *a: which == "isis")
    monkeypatch.setattr(inst, "table_driver_can_help", lambda: True)
    vid, pid = sorted({"table": inst.TABLE_DEVICE, "isis": inst.ISIS_DEVICE}[which])[0]
    _computer(monkeypatch, arm=True, mode=False)
    seen = {}
    drv = _open(monkeypatch, dialog, _record(seen),
                devices=(inst.UsbDevice(vid, pid, which, bound),))
    assert any("(beta)" in g for g in seen["groups"]), seen
    assert ("Windows on ARM" in seen["groups"]) is not bound
    assert (NOTHING_TO_DO in drv.text_of(0)) is bound


# ---- the texts --------------------------------------------------------------------------

def test_no_raw_error_code_in_the_window():
    text = "".join([sd.windows_on_arm_notice_text("off"), sd.windows_on_arm_notice_text("unknown"),
                    sd.usb_refused_by_windows_text()])
    assert not re.search(r"0x|-12|setupapi|bcdedit", text)
    assert sd.windows_on_arm_notice_text("") == ""


def test_the_false_promise_is_gone_everywhere():
    for folder, pattern in (("ui", "*.py"), ("core", "*.py"), ("data", "*.json"),
                            ("docs", "*.md"), ("docs", "*.html")):
        for f in (ROOT / folder).rglob(pattern):
            if "staging" in f.parts:      # old unfinished catalogues, never shown
                continue
            t = " ".join(f.read_text(encoding="utf-8").replace('"', " ").split())
            assert FALSE_CLAIM not in t, f


def _new_keys():
    import ast
    src = (ROOT / "ui/dialogs/settings_dialog.py").read_text(encoding="utf-8")
    out = set()
    for fn in ast.walk(ast.parse(src)):
        if isinstance(fn, ast.FunctionDef) and fn.name in (
                "windows_on_arm_notice_text", "usb_refused_by_windows_text", "_label_what_helps",
                "usb_installed_on_arm_text", "usb_cancelled_on_arm_text",
                "usb_cancelled_midway_on_arm_text"):
            out |= {n.args[0].value for n in ast.walk(fn) if isinstance(n, ast.Call)
                    and getattr(n.func, "id", "") == "tr"}
    return out


@pytest.mark.parametrize("path", sorted((ROOT / "data/i18n").glob("??*.json")),
                         ids=lambda p: p.stem)
def test_every_language_has_the_texts_with_their_button(path):
    cat = json.loads(path.read_text(encoding="utf-8"))
    keys = _new_keys()
    assert len(keys) == 17
    for k in keys - {"Instrument drivers…", "driver installed"}:      # older keys, checked elsewhere
        assert cat.get(k) and cat[k] != k, k[:60]
        for slot in ("{button}", "{opener}", "{state}"):
            assert cat[k].count(slot) == k.count(slot)
        for tag in ("<b>", "</b>", "<br>", "&nbsp;"):
            assert cat[k].count(tag) == k.count(tag), (k[:40], tag)


# ---- the guide --------------------------------------------------------------------------

def test_the_address_leads_to_a_heading_of_the_faq():
    page, anchor = inst.WINDOWS_ON_ARM_HELP_URL.split("#")
    assert page.endswith("/docs/FAQ.md")
    heads = re.findall(r"^#+ (.+)$", (ROOT / "docs/FAQ.md").read_text(encoding="utf-8"), re.M)
    slugs = [re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-") for h in heads]
    assert slugs.count(anchor) == 1


def test_a_project_folder_can_be_carried_to_another_computer(tmp_path, demo_project):
    """What the texts recommend: the whole folder copied under another path opens, and
    nothing in it points back to where it was."""
    from core.file_manager import Project
    src = demo_project("Demo-Full-RGB")
    away = tmp_path / "another computer" / src.name
    shutil.copytree(src, away)
    p = Project.load(away)
    run = p.current_run()
    assert Path(run.dir).is_relative_to(away)
    assert list(Path(run.dir).glob("*.ti2"))
    for f in away.rglob("*.json"):
        assert str(src) not in f.read_text(encoding="utf-8", errors="replace"), f.name


def test_the_guide_brings_the_computer_back_whatever_happens():
    """The beginner reader, 29 Dec 2026: nobody may be left with Secure Boot off."""
    faq = " ".join((Path(__file__).parents[1] / "docs/FAQ.md").read_text(encoding="utf-8").split())
    faq = faq[faq.index("### Windows on ARM: the USB driver is not installed"):]
    order = ["Open this page on your phone", "If you cannot find your key, do not go on",
             "1. **Switch Secure Boot off.**", "protected by Secure Boot policy",
             "Whether it worked or not, and also if you stop half way, do steps 5 to 7.",
             "bcdedit /set testsigning off", "Switch Secure Boot on again"]
    at = [faq.index(x) for x in order]
    assert at == sorted(at)
