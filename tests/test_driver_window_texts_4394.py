"""The Instrument drivers window's texts after the real Windows driver test (2026-12-05).

An X-Rite i1Studio on Windows 11 ARM: the window said "colorimeter" about every instrument,
gave no way back to the driver the instrument had before, did not prepare the user for
Windows' "Publisher: Unknown" prompt, and the masthead's icon buttons had no accessible
names (UI Automation listed them as nameless).
"""
from __future__ import annotations

from types import SimpleNamespace

from ui.dialogs import settings_dialog as sd


def _dev(bound):
    return SimpleNamespace(name="X-Rite i1 Studio", has_winusb=bound)


def test_the_window_names_an_instrument_not_a_colorimeter():
    for devices in ([], [_dev(False)], [_dev(True)], [_dev(True), _dev(False)]):
        for wdi in (True, False):
            msg, _ = sd.usb_installer_text(devices, wdi_available=wdi)
            assert "colorimeter" not in msg.lower(), (devices, wdi)


def test_the_installer_paragraphs_say_what_the_permission_prompt_shows():
    publisher = sd.usb_unknown_publisher_sentence()
    assert "wdi_simple.exe" in publisher and "<b>Unknown</b>" in publisher
    assert "not signed with a publisher certificate" in publisher
    # the driver itself is signed; the sentence keeps the two apart
    assert "the driver it installs is signed" in publisher
    install, _ = sd.usb_installer_text([_dev(False)], wdi_available=True)
    repair, _ = sd.usb_installer_text([_dev(True)], wdi_available=True)
    for msg in (install, repair):
        assert publisher in msg
        assert msg.index("Click Yes to continue.") < msg.index(publisher)
    # Zadig is not wdi-simple: its prompt is not described as unknown
    zadig, _ = sd.usb_installer_text([_dev(False)], wdi_available=False)
    zadig_repair, _ = sd.usb_installer_text([_dev(True)], wdi_available=False)
    assert publisher not in zadig and publisher not in zadig_repair


def test_what_this_changes_gives_the_way_back_to_the_earlier_driver():
    text = sd.usb_certificate_details_text()
    way = sd.usb_driver_way_back_text()
    assert way in text
    for words in ("Device Manager", "<b>Uninstall device</b>",
                  "<b>Attempt to remove the driver for this device</b>",
                  "<b>Action > Scan for hardware changes</b>",
                  "unplug the instrument and plug it in again",
                  "<b>Roll Back Driver</b>", "greyed out", "libusb-win32 devices",
                  "we have not tested that case"):
        assert words in way, words
    # it comes before what was and was not measured, after the certificate's own steps
    assert text.index("How to remove it.") < text.index(way) \
        < text.index("What was measured, and what was not.")


def test_the_masthead_icon_buttons_have_accessible_names(qapp):
    from ui.masthead_header import MastheadHeader
    m = MastheadHeader(version="0")
    names = [b.accessibleName() for b in (
        m._btn, m._tools_btn, m._help_btn, m._load_project_btn, m._load_ti2_btn,
        m._close_project_btn)]
    assert all(names), names
    assert names[0] == sd.tr("Preferences") and names[1] == sd.tr("Tools")
    # the shortcut is part of the tooltip, never of the name
    assert not any(n.endswith(")") and "(" in n and not n.endswith("(.ti2)") for n in names)
    m.deleteLater()
