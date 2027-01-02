"""The Instrument drivers window on Windows 11 on ARM, with the signed driver (4.3.144)."""
from __future__ import annotations

import pytest

import core.usb_driver_installer as inst
import core.usb_library as ul
import core.usb_signed_driver as signed
from core.usb_driver_installer import InstallAttempt as A
from tests.test_4438_windows_on_arm_driver import MUNKI, PRO, PRO_OK, _groups, _open
from tests.test_signed_usb_driver import ARGYLL, NEW, OLD, OURS_OLD, PACK, FakeWindows, node
from tests.test_usb_driver_dialog import (  # noqa: F401 - fixtures
    _button, _ok_button, dialog, on_windows, qapp_for_driving,
)

I1PRO = ("0971", "2000")
COLORMUNKI = ("0971", "2007")


def _arm(monkeypatch, *nodes, installed=(), test_mode=False):
    win = FakeWindows(*nodes, installed=installed)
    monkeypatch.setattr(ul, "machine_is_arm64", lambda: True)
    monkeypatch.setattr(inst, "windows_test_mode", lambda: test_mode)
    monkeypatch.setattr(inst, "signed_way_possible", lambda: True)
    monkeypatch.setattr(signed, "Windows", lambda: win)


def _first(seen):
    from PyQt6.QtWidgets import QPushButton

    def look(w):
        seen["groups"] = _groups(w)
        seen["buttons"] = [b.text() for b in w.findChildren(QPushButton) if b.isEnabled()]
        _button(w, "Close").click()
    return look


def test_a_new_instrument_is_offered_the_signed_driver(monkeypatch, dialog, on_windows):
    _arm(monkeypatch, node(ids=I1PRO))
    seen = {}
    text = _open(monkeypatch, dialog, _first(seen)).text_of(0)
    assert "Install Driver" in seen["buttons"]
    assert "Windows on ARM" not in seen["groups"]          # the old warning is not true any more
    for say in ("you do not have to change anything for it", "please leave Secure Boot on",
                "test mode is not needed", PACK.version, "X-Rite i1Studio", "virtual machine",
                "we have not tried them yet", signed.APPROVED_PACKAGES[1].version,
                "only been tested with simulated instruments"):
        assert say in text, say
    for old in ("refuse", "Zadig", "restore point"):
        assert old not in text, old


def test_wdi_simple_is_not_needed_for_it(monkeypatch, dialog, on_windows):
    _arm(monkeypatch, node(ids=I1PRO))
    seen = {}
    _open(monkeypatch, dialog, _first(seen), wdi=False)
    assert "Install Driver" in seen["buttons"]


def test_installed_and_newest_offers_nothing(monkeypatch, dialog, on_windows):
    _arm(monkeypatch, node("libusb0", "oem12.inf", 0, ids=I1PRO), installed=[NEW])
    seen = {}
    text = _open(monkeypatch, dialog, _first(seen), devices=[PRO_OK]).text_of(0)
    assert "signed by Microsoft). If ChromIQ can open your instrument" in text
    assert not {"Install Driver", "Reinstall Driver"} & set(seen["buttons"])


@pytest.mark.parametrize("installed", [[OLD], [OLD, NEW]])
def test_an_older_signed_one_can_be_brought_up_to_date(monkeypatch, dialog, on_windows, installed):
    """Offered and not urged: who has the package of 4.3.144 reads first that it is enough."""
    _arm(monkeypatch, node("libusb0", OLD.inf, 0, ids=I1PRO), installed=installed)
    seen = {}
    text = _open(monkeypatch, dialog, _first(seen), devices=[PRO_OK]).text_of(0)
    assert "in an older version" in text and "Reinstall Driver" in seen["buttons"]
    assert text.index("you do not have to do anything") < text.index(f"version {PACK.version}")


@pytest.mark.parametrize("nodes, installed, device, say, helps", [
    ([node(ids=I1PRO)], [ARGYLL], PRO, "does not install the driver for X-Rite i1Pro now", True),
    ([node("WinUSB", "oem9.inf", 0, ids=I1PRO)], [], PRO, "a different driver at the moment", True),
    ([node("libusb0", "oem7.inf", 0, ids=I1PRO)], [OURS_OLD], PRO_OK,
     "already has a driver that ArgyllCMS can use", False),
    ([node(ids=I1PRO), node(ids=I1PRO, tail="2")], [], PRO, "More than one instrument", False),
    ([node("libusb0", "oem12.inf", 10, ids=I1PRO)], [NEW], PRO, "Windows does not run it", False),
])
def test_in_doubt_it_explains_and_offers_nothing(monkeypatch, dialog, on_windows, nodes, installed,
                                                 device, say, helps):
    _arm(monkeypatch, *nodes, installed=installed)
    seen = {}
    text = _open(monkeypatch, dialog, _first(seen), devices=[device]).text_of(0)
    assert say in text
    assert not {"Install Driver", "Reinstall Driver"} & set(seen["buttons"])
    assert ("What helps…" in seen["buttons"]) is helps


def test_only_the_instruments_it_is_safe_for(monkeypatch, dialog, on_windows):
    import tests.test_4438_windows_on_arm_driver as t
    _arm(monkeypatch, node(ids=I1PRO), node("WinUSB", "oem9.inf", 0, ids=COLORMUNKI))
    asked = []
    t._fixed_hardware(monkeypatch, [PRO, MUNKI], wdi=True)
    monkeypatch.setattr(inst, "enumerate_connected", lambda **kw: [PRO, MUNKI])
    monkeypatch.setattr(inst, "install_winusb",
                        lambda d, **kw: asked.append(d) or A.STOPPED_BEFORE)
    with t.ModalDriver(lambda w: _button(w, "Install Driver").click(),
                       lambda w: _ok_button(w).click()):
        dialog._show_usb_installer()
    assert asked == [PRO]


@pytest.mark.parametrize("attempt, say", [
    (A.SIGNED_FAILED, "the driver was not installed"),
    (A.SIGNED_NOT_RESTORED, "cannot say for sure"),
    (A.RESTART_NEEDED, "Please restart the computer now"),
    (A.STOPPED_BEFORE, "stopped before it changed anything")])
def test_every_ending_has_its_own_words(monkeypatch, dialog, on_windows, attempt, say):
    from PyQt6.QtWidgets import QPushButton
    _arm(monkeypatch, node(ids=I1PRO))
    buttons = []

    def second(w):
        buttons.extend(b.text() for b in w.findChildren(QPushButton))
        _ok_button(w).click()
    text = _open(monkeypatch, dialog, lambda w: _button(w, "Install Driver").click(), second,
                 attempt=attempt).text_of(1)
    assert say in text and "Zadig" not in text and "0x" not in text
    assert sorted(buttons) == ["OK", "What helps…"]


def test_with_test_mode_on_and_an_old_package_the_window_is_the_old_one(monkeypatch, dialog,
                                                                        on_windows):
    _arm(monkeypatch, node(ids=I1PRO), installed=[OURS_OLD], test_mode=True)
    seen = {}
    text = _open(monkeypatch, dialog, _first(seen)).text_of(0)
    assert "Install Driver" in seen["buttons"] and "leave Secure Boot on" not in text


def test_the_blue_window_is_announced_only_for_a_downloaded_copy(monkeypatch):
    """Windows' SmartScreen window comes a second time before the permission window, when the
    program file bears the mark of a download (seen in the virtual machine)."""
    import ui.dialogs.settings_dialog as sd
    assert "blue window" not in sd.usb_signed_install_text("Install Driver", PACK.version)
    monkeypatch.setattr(signed, "program_marked_as_downloaded", lambda: True)
    text = sd.usb_signed_install_text("Install Driver", PACK.version)
    assert text.index("once for your permission") < text.index("Run anyway")


@pytest.mark.parametrize("look", ["light", "dark", "neutral"])
def test_the_waiting_box_shows_its_whole_text_in_every_language(monkeypatch, qapp_for_driving,
                                                                look):
    """It was a bare QProgressDialog: its text was cut off and its bar was not in our colours
    (the owner saw it on screen, 31 December 2026)."""
    import core.i18n as i18n
    import ui.dialogs.settings_dialog as sd
    from core.i18n import tr
    from PyQt6.QtCore import QRect
    from PyQt6.QtWidgets import QLabel, QProgressBar, QPushButton
    from ui import theme
    from ui.raw_read_box import RawReadBox
    from ui.styles import SPEC_GREEN
    monkeypatch.setattr(theme, "active_mode", lambda *a: look)
    codes = ["en"] + [c for c, _ in i18n.available_languages() if c != "en"]
    assert len(codes) == 14
    try:
        for code in codes:
            i18n.set_language(code)
            for arm in (True, False):
                monkeypatch.setattr(inst, "signed_way_possible", lambda arm=arm: arm)
                text = sd.usb_installing_text("ColorMunki Photo / Design")
                box = RawReadBox(None, text, SPEC_GREEN, title=tr("Instrument drivers"),
                                 stop=sd._label_stop_waiting())
                box.show()
                qapp_for_driving.processEvents()
                label, bar = box.findChild(QLabel), box.findChild(QProgressBar)
                stop = box.findChild(QPushButton)
                assert label.text() == text
                assert label.height() >= label.heightForWidth(label.width()), code
                for w in (label, bar, stop):
                    place = QRect(w.mapTo(box, w.rect().topLeft()), w.size())
                    assert box.rect().contains(place), (code, type(w).__name__)
                need = stop.fontMetrics().horizontalAdvance(stop.text())
                assert stop.width() >= need, code
                assert not stop.isDefault() and not stop.autoDefault()
                assert theme.accent_for(SPEC_GREEN) in bar.styleSheet()
                box.close()
                box.deleteLater()
    finally:
        i18n.set_language("en")


def test_the_waiting_box_fits_the_font_it_is_shown_in(qapp_for_driving):
    """The look's stylesheet gives the label its font only when the box is shown; the height worked
    out before that cut the third line (photographed in English and Neutral)."""
    from PyQt6.QtWidgets import QLabel
    from ui.raw_read_box import RawReadBox
    box = RawReadBox(None, "Windows makes a restore point before it touches a driver. " * 3, "#56d6a5")
    label = box.findChild(QLabel)
    before = label.height()
    box.setStyleSheet("QLabel { font-size: 24px; }")
    box.show()
    qapp_for_driving.processEvents()
    assert label.height() > before
    assert label.height() >= label.heightForWidth(label.width())
    assert box.rect().contains(label.geometry())
    box.close()
    box.deleteLater()
