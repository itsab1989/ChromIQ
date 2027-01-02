"""Settings / Preferences dialog."""
from __future__ import annotations

import html
import os
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING

from PyQt6.QtCore import QRect, QSize, Qt, QUrl
from PyQt6.QtGui import QDesktopServices, QFontMetrics
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.argyll_detect import find_argyll_bin_path
from core.logger import get_logger
from core.macos_quit import UNTOUCHED
from core.platform_paths import (
    argyll_download_page,
    default_argyll_bin_dir,
    is_macos,
    is_windows,
    print_route_switch_supported,
)
from core.updater import UpdateChecker, WEBSITE_URL, _RELEASES_PAGE
from core.version import APP_VERSION
from ui import neutral_styles
from ui.status_colours import set_status_ink as _status_ink, status_ink
from ui.styles import SPEC_MAGENTA
from ui.theme import APPEARANCE_NEUTRAL, accent_for, colour_links, ink_for
from ui.tooltip_button import TooltipButton
from ui.widgets import (
    NoScrollComboBox,
    NoScrollDoubleSpinBox,
    NoScrollSpinBox,
    make_browse_button,
    open_dir_dialog,
    reapply_ink,
    restyle_for_mode,
    styled_for_mode,
    reserve_button_labels,
    set_ink as _ink,
)

if TYPE_CHECKING:
    from core.settings import AppSettings

log = get_logger(__name__)

import sys as _sys
from core.i18n import decimal_text, tr
from ui.file_drop import drop_hint


# ---------------------------------------------------------------------------
# Which of those devices is actually plugged in
# ---------------------------------------------------------------------------
#
# THE PRESENCE FILTER USED TO LIVE HERE, AND THAT WAS THE BUG.
# `HKLM\SYSTEM\CurrentControlSet\Enum\USB` remembers every USB device this
# machine has ever seen, so this window once said "Connected colorimeter:
# X-Rite i1 Studio" with nothing plugged in. The fix filtered the answer here,
# beside this one caller — which left `unbound_targets()`, the OTHER caller of
# `enumerate_connected()` and the one whose whole job is to not be fooled,
# still reading ghosts.
#
# It now lives in `core.usb_driver_installer`, inside `enumerate_connected()`
# itself, at instance granularity. `enumerate_connected()` means connected.
# There is nothing left for this window to filter, and deliberately no second
# copy here that could drift away from the first.


# ---------------------------------------------------------------------------
# The buttons this half of the window can show
# ---------------------------------------------------------------------------
#
# ONE FUNCTION PER BUTTON, AND THE PROSE CALLS THE SAME FUNCTION. A paragraph
# that tells the user to click something must never carry that something as an
# English literal. The button is built with `tr()`, so on a German machine it
# reads ERNEUT PRÜFEN while an English literal in the prose still says "Check
# again" — and the user hunts for a control that is not on the screen. That is
# exactly the fault this window shipped with (round 1 translated the titles,
# the second section and the buttons and left the WinUSB body in English, which
# turned a consistent gap into a broken-looking one).
#
# Interpolating the button's own label makes the two impossible to separate:
# rename the button and every sentence pointing at it follows, in all twelve
# languages, for free. `tests/test_usb_driver_dialog.py` pins the invariant in
# every language rather than in the source, so it holds however it is spelled.
#
# NOT EVERY NAME IN HERE IS OURS, and the difference decides the treatment:
#
#   ours          -> interpolate the tr() label      (these functions)
#   Windows's     -> translate inside the sentence   ("click Yes" at the UAC
#                    prompt; German Windows says "Ja", so the German string
#                    should too)
#   Zadig's       -> leave in English, always        (Zadig ships one English
#                    UI and nothing else; "Optionen -> Alle Geräte auflisten"
#                    would be the same fault, inverted)
#
# The three-way split is not academic: our button and Zadig's button are BOTH
# called "Install Driver", so a blanket substitution would translate Zadig's.

def _label_check_again() -> str:
    return tr("Check again")


def _label_install_driver() -> str:
    return tr("Install Driver")


def _label_reinstall_driver() -> str:
    return tr("Reinstall Driver")


def _label_what_helps() -> str:
    """Opens the FAQ section for Windows on ARM; it installs nothing."""
    return tr("What helps…")


def _label_open_zadig() -> str:
    return tr("Open Zadig")


def _label_try_zadig() -> str:
    return tr("Try Zadig")


def _label_stop_waiting() -> str:
    # NOT "Cancel", and the difference is the whole point. The design document
    # rules on this window's dismissing words at
    # `docs/design/unified_measurement_management.md`, and rejects Qt's `Cancel`
    # there because "there is nothing in flight to cancel … the user is
    # declining an offer, not aborting an operation". Here something IS in
    # flight — and it still cannot be cancelled: an elevated driver install
    # cannot be safely killed, and ChromIQ does not try. This stops ChromIQ
    # WATCHING, which is exactly what it says, and the window that follows says
    # the same thing again in a sentence.
    return tr("Stop waiting")


def usb_installing_text(name: str) -> str:
    """What the window says while the elevated installer is running."""
    from core.usb_driver_installer import signed_way_possible
    if signed_way_possible():             # Windows on ARM: a second or two, no restore point
        return tr("Installing the driver for {name}. This usually takes a few seconds. Please "
                  "leave the instrument connected.").format(name=name)
    return tr("Installing the driver for {name}. Windows makes a restore "
              "point before it touches a driver, and that is most of the "
              "wait.").format(name=name)


# THE BUTTON THAT DECLINES MUST NOT SAY "OK".
#
# `_driver_notice` shows two kinds of window. Without an extra button it is a
# notice, nothing is being asked, and OK is exactly the right word for it. WITH
# one it is an OFFER — "Download and install", "Check and install", "Try Zadig",
# "I already have the folder…", "Choose a different folder…" — and then the
# second button is the DECLINE: `ok.clicked.connect(dlg.reject)`, deliberately,
# because `box.accepted` fires for OK too and that is how OK once came to start
# an elevated driver install.
#
# The behaviour was fixed (f7a565ad) and is guarded. The WORD was not. On the
# consent window "Before ChromIQ starts", whose entire purpose is informed
# consent, the two buttons read `Herunterladen und installieren` and `OK` — and
# OK is the word most people read as "yes". Somebody skimming clicks it meaning
# to agree and gets the opposite of what they intended, which is the one
# mistake this window exists to prevent.
#
# So the dismissing button says what dismissing does. "Not now" is correct on
# all five offers, and nothing is lost by it: every one of these windows can be
# reached again from Preferences ▸ Instrument drivers….
def _label_not_now() -> str:
    return tr("Not now")


# The COM-port half's buttons, under the same rule. These four were spelled out
# inside four paragraphs until the German screenshot showed what that costs;
# `My instrument is not listed` was even a SECOND catalogue key, differing from
# the button's own by the trailing ellipsis, so the two could be translated
# differently by construction.
def _in_prose(label: str) -> str:
    """A button's label as it reads inside a sentence.

    A trailing "…" is the convention for "this button opens something", and it
    belongs on the control, not in the middle of a paragraph — there it meets
    the sentence's full stop and renders "…." (caught in the German screenshot,
    where the button reads MEIN INSTRUMENT STEHT NICHT IN DER LISTE… and the
    sentence ended "…in der Liste….").

    Stripping it HERE, rather than keeping a second ellipsis-less catalogue key,
    is the whole point of the exercise: one key per button. The ellipsis is
    punctuation, not part of the button's name, so removing it takes nothing
    away from "the prose gets the name from the button".
    """
    return label.rstrip("…").rstrip()


def _label_get_driver() -> str:
    return tr("Get the driver…")


def _label_have_folder() -> str:
    return tr("I already have the folder…")


def _label_not_listed() -> str:
    return tr("My instrument is not listed…")


def _label_what_this_changes() -> str:
    """The USB half's second button — the one that answers the sentence above it.

    Deliberately SHORT. It sits beside `Install Driver` in a row that
    `test_the_consent_buttons_fit_the_row_in_every_language` measures in twelve
    languages, and a label like "What this changes on your computer…" is 40
    characters in English and half as much again in German.
    """
    return tr("What this changes…")


ZADIG_SITE = "https://zadig.akeo.ie"


def _cr30_zadig_warning() -> str:
    """The warning that must accompany every steer towards Zadig.

    Three outcomes used to carry their own copy of this paragraph, word for
    word. One key, used three times: a translator writes it once, and the three
    windows cannot drift apart. `CH340` is a chip name and stays as it is in
    every language.

    IT USED TO NAME WinUSB, AND THAT IS NOW THE WRONG HALF OF THE DANGER.
    Every Zadig instruction in this file now tells the user to choose
    libusb-win32, because WinUSB is the one driver ArgyllCMS cannot read an
    instrument through. A warning that says "do not give it WinUSB" therefore
    reads, to somebody following those instructions, as permission to give it
    libusb-win32 — which destroys the CR30's COM port exactly as thoroughly.
    So the warning names no driver at all: it is the ROW that must not be
    picked, whatever is in the driver box beside it.
    """
    return tr(
        "<br><br><b>If you own a CR30:</b> do not pick the USB-serial "
        "device (CH340) in Zadig. That instrument is reached "
        "through its COM port, and replacing its driver (with any of the "
        "drivers Zadig offers) would stop ChromIQ finding it at all.")


# ---------------------------------------------------------------------------
# The certificate — said before the click, in full beside it
# ---------------------------------------------------------------------------
#
# PRESSING Install Driver PUTS A SELF-SIGNED CERTIFICATE INTO THE MACHINE'S
# TRUSTED ROOT STORE, AND THIS WINDOW USED TO SAY NOTHING ABOUT IT. Measured
# read-only on the ARM64 bench, 2026-09-06: the click at 06:43:28 produced
# `CN=USB\VID_0765&PID_6008 (libwdi autogenerated)` in BOTH
# `Cert:\LocalMachine\Root` and `…\TrustedPublisher`, NotBefore 06:43:31. The
# evidence, the attribution and why it cannot be switched off are recorded in
# `core/usb_driver_installer.py` beside `WDI_DRIVER_TYPE`.
#
# WHERE IT IS SAID IS AS MUCH OF THE DECISION AS WHAT IS SAID. Two places, and
# neither on its own would do:
#
#   1. `usb_certificate_notice_line()` is appended to the install paragraph, so
#      it is on screen BEFORE the button is pressed. A user who never opens
#      anything else has still been told that a certificate is added and that it
#      stays. That is the part that cannot be behind a button.
#   2. `usb_certificate_details_text()` is the extensive half, behind
#      `What this changes…` beside `Install Driver`. It is not hidden: it is the
#      only place a friendly, complete explanation FITS. The install paragraph is
#      already eight sentences; a further six hundred words inline would push the
#      button below the fold on a 200 % display, and a wall of text nobody reads
#      is not disclosure either. The COM-port half of this same window already
#      pairs a secondary button with a primary one, so this is the window's own
#      idiom rather than a new one.
#
# THE RULE FOR EVERY SENTENCE IN HERE: no reassurance that is not measured.
# "Nothing is sent anywhere" is measurable and was measured — `wdi_simple.exe`'s
# import table is ADVAPI32, KERNEL32, SETUPAPI, SHELL32, USER32, ntdll, ole32,
# and no networking library of any kind. "Only ever accepted for signing
# software" is the certificate's own critical Extended Key Usage (2.5.29.37 =
# 1.3.6.1.5.5.7.3.3), read off the store by OID. What is NOT measured — that
# deleting the certificate afterwards leaves the driver working — is written as
# what we expect, and the last paragraph says so in as many words.

def usb_unknown_publisher_sentence() -> str:
    """What Windows' permission prompt shows when ChromIQ's driver installer starts.

    MEASURED on Windows 11 (the i1Studio test in the VM, 2026-12-05, photo
    13_uac_install_before.png): the prompt names `wdi_simple.exe` and says
    "Publisher: Unknown" on a yellow band. A careful user stops there, and is
    right to. So the window says before the click what they will see and why,
    and claims no more than the fact: the program file carries no publisher
    signature, so Windows cannot name who made it. It is NOT about the driver,
    which is signed (the certificate paragraph says how), and the sentence keeps
    the two apart.
    """
    return tr(
        "That prompt names the program <b>wdi_simple.exe</b> and shows its "
        "publisher as <b>Unknown</b>. That is expected for this installer: "
        "wdi-simple is the small driver installer from libwdi, the same "
        "tooling ArgyllCMS's own driver installer is built on, and its "
        "program file is not signed with a publisher certificate, so Windows "
        "cannot show who made it. This is about the installer program only; "
        "the driver it installs is signed, as described below.")


def usb_unknown_publisher_line() -> str:
    """The same sentence for the paragraph that offers to run the installer again."""
    return "<br><br>" + tr(
        "A Windows security prompt will appear. Click Yes to continue.") \
        + " " + usb_unknown_publisher_sentence()


def windows_on_arm_notice_text(expected: str) -> str:
    """The notice above the install buttons on a Windows on ARM computer.

    *expected* is `core.usb_driver_installer.driver_refusal_expected`: "off" (test mode is
    off, Windows refuses the driver: measured), "unknown" (it could not be read, so the
    sentence promises less) or "" (every other computer: no notice at all).
    """
    if not expected:
        return ""
    if expected == "off":
        first = tr(
            "<b>Windows will most likely refuse the USB driver on this "
            "computer.</b> The driver is put together and signed on your own "
            "computer, for your instrument, and Windows on ARM, which runs "
            "here, normally does not accept that signature. Computers with an "
            "Intel or AMD processor do not have this problem.")
    else:
        first = tr(
            "<b>Windows may refuse the USB driver on this computer.</b> The "
            "driver is put together and signed on your own computer, for your "
            "instrument, and Windows on ARM, which runs here, accepts that "
            "signature only while its test mode is on. ChromIQ could not find "
            "out whether it is on.")
    return first + "<br><br>" + tr(
        "You can still try the installation. If Windows refuses, there is a "
        "way round it, and you can also measure on another computer. "
        "<b>{button}</b> opens the step-by-step guide on the web (in English)."
    ).format(button=_in_prose(_label_what_helps()))


def usb_installed_on_arm_text() -> str:
    """Where every driver of a section is installed and Windows on ARM would refuse it now."""
    return tr("The driver is installed. If ChromIQ can open your instrument, "
              "there is nothing to do. Installing it again would normally be refused: Windows on ARM "
              "does not accept this driver while its test mode is off.")


def usb_cancelled_on_arm_text() -> str:
    """The person said No at the Windows prompt. No Zadig: Windows would refuse it as well."""
    return tr("<b>The installation was cancelled, and nothing was changed.</b>")


def usb_cancelled_midway_on_arm_text(names: "list[str]") -> str:
    """The No came later: in a Windows security window, or at the prompt for a second
    instrument. Something may have been done by then, so "nothing was changed" is not said.
    *names*: the instruments that have no driver now. No Zadig, as above."""
    said = [tr("<b>The installation was cancelled before it was finished.</b>")]
    if names:
        said.append(tr("The driver is not installed for: {names}.").format(names=", ".join(names)))
        said.append(tr("To finish it, open <b>{opener}</b> in Preferences again and start "
                       "the installation once more.").format(
                           opener=_in_prose(tr("Instrument drivers…"))))
    return "<br><br>".join(said)


def usb_refused_by_windows_text(driver_was_missing: bool = True) -> str:
    """The second window after Windows on ARM refused the driver. No Zadig here: it installs
    drivers through the same library, so it is expected to be refused in the same way.

    After a refused REINSTALL (*driver_was_missing* False) nothing is claimed about the driver
    that was there before: what the refusal does to it was never measured."""
    head = [tr("<b>Windows refused the driver, so it was not installed.</b>")] \
        if driver_was_missing else [
        tr("<b>Windows refused the driver, so it was not installed again.</b>"),
        tr("ChromIQ cannot tell from here whether the driver that was "
           "installed before still works. Open <b>{opener}</b> in Preferences "
           "again. If your instrument is listed there with <b>{state}</b>, "
           "try to measure with it first.").format(
               opener=_in_prose(tr("Instrument drivers…")),
               state=tr("driver installed"))]
    return "<br><br>".join(head + [
        tr("You did nothing wrong, and your instrument and its cable are not "
           "the cause. This computer runs Windows on ARM. The driver is put "
           "together and signed on your own computer, for your instrument, and "
           "Windows on ARM normally does not accept that signature."),
        tr("<b>You have two ways to go on:</b><br>"
           "&nbsp;&nbsp;• <b>Install it with Windows' test mode on.</b> This "
           "takes a few restarts and a change in your computer's firmware "
           "settings, and Windows is less protected until you "
           "switch everything back. Windows may ask for your BitLocker "
           "recovery key after a restart, so have it ready before you begin. "
           "<b>{button}</b> opens the step-by-step guide on the web (in "
           "English).<br>"
           "&nbsp;&nbsp;• <b>Measure on another computer</b>: a Mac, a Linux "
           "computer, or a Windows computer with an Intel or AMD processor. "
           "Copy your project folder there and back again afterwards.").format(
               button=_in_prose(_label_what_helps())),
        tr("Zadig, the other tool for such drivers, installs them in the same "
           "way, so we expect Windows to refuse it here too."),
    ])


def open_windows_on_arm_help(_checked: bool = False) -> None:
    """The FAQ section, in the person's browser."""
    from PyQt6.QtCore import QUrl
    from PyQt6.QtGui import QDesktopServices
    from core.usb_driver_installer import WINDOWS_ON_ARM_HELP_URL
    QDesktopServices.openUrl(QUrl(WINDOWS_ON_ARM_HELP_URL))


def usb_certificate_notice_line() -> str:
    """The paragraph the user reads BEFORE the driver is installed.

    EVERY LOAD-BEARING FACT IS IN HERE, not behind the button. A first draft
    said only that "a small security certificate" is added to "your computer's
    list of trusted certificates", and a reviewer was right that this is a
    footnote rather than a disclosure: it never said the whole computer trusts
    it and never said it stays behind. Somebody who reads this paragraph and
    presses the button without opening anything else has to have been told the
    three things that matter. They are: it goes into Windows' own trusted-signer
    lists, for the whole machine, and it does not go away with the driver.

    "small" and "that is normal" are both gone with it. The first minimises by
    talking about a file size nobody asked about; the second is a value
    judgement wearing a measurement's clothes. What replaces "that is normal"
    is the measurement itself — ArgyllCMS's own installer does this, which is on
    this bench and is a fact rather than a reassurance.

    It opens by breaking the frame of the paragraph above it, which ends "no
    other device is changed". That claim is true and was deliberately narrowed
    to devices (see the comment in `usb_installer_text`), but in ordinary
    English it reads as "nothing else is touched" — so the next sentence has to
    say plainly that something else is.
    """
    return "<br><br>" + tr(
        "<b>Besides the driver itself, one other thing on this computer "
        "changes.</b> The driver is built for your instrument at the moment it "
        "is installed, so it has to be signed at that moment too, and the "
        "installer puts the certificate it signs with into two of Windows' own "
        "lists of trusted signers (one of them the trusted-root list) for "
        "the whole computer. It stays there "
        "after the driver is gone. ArgyllCMS's own driver installer does the "
        "same. Click <b>{details}</b> for exactly what it is, what it can and "
        "cannot vouch for, and how to take it out again."
    ).format(details=_in_prose(_label_what_this_changes()))


def usb_certificate_details_text() -> str:
    """The extensive half, shown by `What this changes…`.

    Five keys rather than one. A single six-hundred-word key is a key no
    translator renders well and no reviewer can diff; each of these is a whole
    thought that survives being translated on its own.

    THE CERTIFICATE'S FULL NAME IS DELIBERATELY NOT QUOTED HERE, and it is not
    squeamishness. `_driver_notice` runs its text through `_let_paths_wrap`,
    which inserts a zero-width space after every backslash so long paths wrap —
    so `USB\\VID_0765&PID_6008 …` would render correctly and copy to the
    clipboard with an invisible character in it, and pasting that into certlm's
    find box finds nothing. The tail `(libwdi autogenerated)` is what the "how
    to look at it" steps tell the user to search for, it has no backslash and no
    ampersand, and it is the part that is the same on every machine.
    """
    return (
        tr("<b>The short version.</b> Installing the driver also puts one "
           "certificate into two of Windows' own lists of trusted signers, and "
           "it stays there after the driver is gone. It is not a program and "
           "it cannot be run. Windows' copy holds only the public half: the "
           "key that would be needed to sign anything new with it is not "
           "stored alongside it, and the installer deletes that key as soon "
           "as it has finished signing.<br><br>"
           "<b>Why there is a certificate at all.</b> Windows will not install "
           "a driver package unless it can check who signed it. The driver "
           "your instrument needs is not one ready-made file: it is assembled "
           "for <i>your</i> instrument, with your instrument's own ID written "
           "inside it, at the moment it is installed. Nobody can sign a file "
           "in advance that does not exist until then. So the installer "
           "creates a certificate of its own, signs the driver package it has "
           "just built, and hands Windows the certificate so that Windows can "
           "check that signature. That is the whole of what it is for.")
        + "<br><br>"
        + tr("<b>Where it goes.</b> Two lists that belong to the whole "
             "computer (every user account and every program on it, not just "
             "ChromIQ):<br>"
             "&nbsp;&nbsp;• Trusted Root Certification Authorities "
             "(Local Computer)<br>"
             "&nbsp;&nbsp;• Trusted Publishers (Local Computer)<br>"
             "It is named after your instrument and ends with <i>(libwdi "
             "autogenerated)</i>. Installing the driver again for the same "
             "instrument replaces that certificate rather than adding a "
             "second; a different instrument gets its own.<br><br>"
             "<b>It stays behind.</b> Removing the driver later does not "
             "remove the certificate, and it stops being valid at the start of "
             "2029. If you want it gone sooner, the steps are under <b>How to "
             "remove it</b> below. We have not tested removing it from a working "
             "instrument, so we can tell you what we expect (that the "
             "instrument keeps working), but not that we have proved it.")
        + "<br><br>"
        + tr("<b>What it can and cannot do.</b> It is not a virus, and it is "
             "not a program at all. A certificate is a small file that says "
             "who signed something. This one can vouch for exactly one kind of "
             "thing: signed programs and drivers. That limit is written into "
             "the certificate itself and Windows enforces it, so it cannot "
             "vouch for a website, an email, or anything you sign in to. "
             "Within that limit it is genuinely trusted, by the whole "
             "computer, and that is worth knowing rather than glossing "
             "over.<br><br>"
             "Nothing about it leaves your computer: the certificate is made "
             "on your machine and used once, to sign that one driver package. "
             "ChromIQ's own driver installer carries no networking code at "
             "all: its program file asks Windows for no network library of "
             "any kind. Zadig is a separate program with its own update "
             "check, and that is the one thing here that can reach the "
             "internet.<br><br>"
             "This is also the ordinary way colour-measuring instruments are "
             "installed on Windows: the same tooling sits behind Zadig, and "
             "<b>ArgyllCMS's own USB driver installer does exactly this "
             "too</b>, adding a certificate called <i>ArgyllCMS (libwdi "
             "autogenerated)</i> to the same two lists. If you have ever run "
             "that installer, one is already there.")
        + "<br><br>"
        + tr("<b>How to look at it.</b><br>"
             "&nbsp;&nbsp;1. Press <b>Windows + R</b>, type <b>certlm.msc</b> "
             "and press Enter<br>"
             "&nbsp;&nbsp;2. Open <b>Trusted Root Certification Authorities → "
             "Certificates</b><br>"
             "&nbsp;&nbsp;3. Look for a name that ends in <b>(libwdi "
             "autogenerated)</b><br>"
             "The same entry is under <b>Trusted Publishers → "
             "Certificates</b>.<br><br>"
             "<b>How to remove it.</b> In that same window, right-click the "
             "certificate, choose <b>Delete</b>, and do it in both places. Do "
             "that only once your instrument is working. If Windows ever needs "
             "to attach the driver again and objects, running the driver "
             "install again installs the driver, and its certificate, from the "
             "start.")
        + "<br><br>"
        + usb_driver_way_back_text()
        + "<br><br>"
        + tr("<b>What was measured, and what was not.</b> This was measured on "
             "Windows 11 on ARM64, installing the libusb-win32 driver (the "
             "only driver ChromIQ installs) for one instrument, with Windows' "
             "test mode switched on; with test mode off, Windows on ARM "
             "refused the driver. The certificate is how the "
             "installer works rather than something peculiar to that machine, "
             "but one machine is what was checked. Deleting the certificate "
             "and restarting was not tested, which is why the paragraph above "
             "says what we expect rather than what we have proved.")
    )


def usb_driver_way_back_text() -> str:
    """The way back to the driver the instrument had before (`What this changes…`).

    MEASURED on Windows 11 (German) in the VM, 2026-12-05, with an i1Studio that
    had no driver before ChromIQ's: after the install Device Manager lists it
    under "libusb-win32 devices"; Roll Back Driver ("Vorheriger Treiber") is
    greyed out (photo 20); Uninstall device with the box ticked ("Es wird
    versucht, den Treiber für dieses Gerät zu entfernen.", English Windows 11:
    "Attempt to remove the driver for this device.", photo 21) and a scan for
    hardware changes left it under Other devices without a driver (Code 28,
    photo 22), as it was before; ChromIQ then said "driver not installed". The
    case with an earlier driver (X-Rite's) is NOT measured and is said as what
    we expect. The opening is worded as the i1iSis and table sections' way back.
    """
    return tr(
        "<b>The way back to the driver your instrument had before.</b> Open "
        "Device Manager (right-click the Start button and choose Device Manager, "
        "or Control Panel > Hardware and Sound > Device Manager) and find your "
        "instrument in the list; with this driver it is under <i>libusb-win32 "
        "devices</i>.<br>"
        "&nbsp;&nbsp;1. Right-click the instrument and choose <b>Uninstall "
        "device</b><br>"
        "&nbsp;&nbsp;2. Tick <b>Attempt to remove the driver for this "
        "device</b> (on some versions of Windows: <b>Delete the driver software "
        "for this device</b>) and click <b>Uninstall</b><br>"
        "&nbsp;&nbsp;3. Choose <b>Action > Scan for hardware changes</b>, or "
        "unplug the instrument and plug it in again<br>"
        "If your instrument had no driver before, it is then listed under "
        "<i>Other devices</i> without a driver again, as it was before; that is "
        "what we saw on Windows 11. If it had another driver before, for example "
        "X-Rite's, we expect Windows to give it that driver again, as long as "
        "that driver is still on the computer; we have not tested that case. "
        "<b>Roll Back Driver</b> on the instrument's Driver tab is greyed out "
        "when the instrument had no driver before, so it is no help here. The "
        "certificate described above stays either way.")


# ---- Windows on ARM: the driver signed by Microsoft (4.3.144, core/usb_signed_driver.py) ------
#
# Only on a Windows 11 on ARM computer, and only in a build that carries the package
# (`core.usb_driver_installer.signed_way_possible`). Every other computer keeps the texts above
# word for word. What is said here was measured with one i1Studio in a virtual machine
# (31 December 2026), and the window says so.

def usb_signed_install_text(button: str, version: str) -> str:
    """The paragraph above the install button. No certificate line: none is added."""
    from core.usb_signed_driver import APPROVED_PACKAGES, program_marked_as_downloaded
    return "<br><br>".join([
        tr("Click <b>{button}</b> and ChromIQ gives your instrument the USB driver it needs, "
           "so that ArgyllCMS can talk to it. Windows asks once for your permission and names "
           "ChromIQ as the program. It may show the publisher as <b>Unknown</b>. That is "
           "expected and is about ChromIQ's own program file, not about the driver. Click Yes "
           "to continue. It usually takes a few seconds. Please leave the instrument "
           "connected until ChromIQ says how it went.").format(button=button),
        *([tr("Before that, a blue window may come first: <b>Windows protected your PC</b>. "
              "Then click <b>More info</b> in it and after that <b>Run anyway</b>. Windows shows "
              "it because this copy of ChromIQ was downloaded and is not signed.")]
          if program_marked_as_downloaded() else []),
        tr("<b>This computer runs Windows on ARM, and you do not have to change anything for "
           "it.</b> The driver is libusb-win32 {version}, exactly as its makers publish it, "
           "and Microsoft has signed it. So Windows accepts it with its normal protection: "
           "please leave Secure Boot on, and Windows' test mode is not needed. ChromIQ adds "
           "no certificate and downloads nothing.").format(version=version),
        tr("Good to know: the driver belongs to your instrument at this USB port. At another "
           "port you may have to click the button once more. While the instrument has this "
           "driver, i1Profiler will probably not find it."),
        tr("<i>So far we have tested this with an X-Rite i1Studio, on Windows 11 on ARM in a "
           "virtual machine. We expect other instruments and real computers to behave in the "
           "same way, but we have not tried them yet. If something goes wrong, ChromIQ tries "
           "to put your instrument back as it was, and tells you if that did not work.</i>"),
        # goes away when a real instrument has been measured with the package that is shipped
        tr("<i>We tested the real i1Studio with the version of the driver before this one ({old}). "
           "Version {version} has only been tested with simulated instruments so far.</i>").format(
               old=APPROVED_PACKAGES[1].version, version=version),
    ])


def usb_signed_update_text(button: str, version: str) -> str:
    """Every instrument works; one of them is on an older version of the signed driver."""
    return tr(
        "The driver is installed, in an older version. If ChromIQ can open your instrument, "
        "you do not have to do anything. <b>{button}</b> changes to version {version}. All "
        "instruments with this driver share one driver file, so the others change with it."
    ).format(button=button, version=version)


def usb_signed_others_text(version: str) -> str:
    """Another instrument is on an older signed version: the new driver file is also its file."""
    return tr(
        "Another instrument on this computer uses an older version of this driver. It changes "
        "to version {version} too, because all instruments with this driver share one driver "
        "file.").format(version=version)


def usb_signed_done_text(version: str) -> str:
    return tr(
        "The driver is installed (libusb-win32 {version}, signed by Microsoft). If ChromIQ "
        "can open your instrument, there is nothing to do. If it cannot, unplug the "
        "instrument, wait a few seconds, plug it in again and click <b>{check_again}</b>."
    ).format(version=version, check_again=_in_prose(_label_check_again()))


def _remove_the_other_driver_text() -> str:
    return tr(
        "Only if you are sure that you can do without that driver: open Device Manager, "
        "right-click the instrument, choose <b>Uninstall device</b>, tick <b>Attempt to "
        "remove the driver for this device</b> and click <b>Uninstall</b>. Then unplug the "
        "instrument, plug it in again and click <b>{check_again}</b> here. <b>{button}</b> "
        "opens the guide on the web (in English), with more help for this."
    ).format(check_again=_in_prose(_label_check_again()),
             button=_in_prose(_label_what_helps()))


def usb_signed_blocked_text(name: str, seen) -> str:
    """Why ChromIQ changes nothing for the instrument *name*, and what the person can do. *seen*
    is `core.usb_signed_driver.Look`."""
    from core.usb_signed_driver import Ending
    end, other = seen.ending, html.escape(seen.other or "libusb0")
    if end is Ending.OTHER_LIBUSB0:
        return tr(
            "<b>{name} already has a driver that ArgyllCMS can use</b> (from: {other}). "
            "Please keep it. ChromIQ changes nothing here, because Windows on ARM may not "
            "accept that driver a second time once it is gone.").format(name=name, other=other)
    if end is Ending.OTHER_PACKAGE:
        return "<br><br>".join([
            tr("<b>ChromIQ does not install the driver for {name} now, so that nothing that "
               "works gets lost.</b> This computer already has another driver with the same "
               "name, libusb0 (from: {other}). Windows keeps only one driver file of that "
               "name for all instruments, so the new driver could take the place of the "
               "other one.").format(name=name, other=other),
            tr("If any of your instruments works with the other driver, please keep it. "
               "Windows on ARM may not accept it a second time once it is gone."),
            _remove_the_other_driver_text()])
    if end is Ending.OTHER_DRIVER:
        return "<br><br>".join([
            tr("<b>{name} has a different driver at the moment</b> ({other}), for example the "
               "one of its own software. ArgyllCMS cannot read the instrument through it. "
               "ChromIQ does not replace it by itself, because Windows on ARM may not accept "
               "it a second time once it is gone.").format(name=name, other=other),
            _remove_the_other_driver_text()])
    if end is Ending.NOT_RUNNING:
        return tr(
            "<b>{name} has the right driver, but Windows does not run it at the moment.</b> "
            "Unplug the instrument, wait a few seconds, plug it in again and click "
            "<b>{check_again}</b>. If that does not help, restart the computer.").format(
                name=name, check_again=_in_prose(_label_check_again()))
    if end is Ending.SEVERAL:
        return tr(
            "<b>More than one instrument of this kind is connected: {name}.</b> Please leave "
            "only one of them connected and click <b>{check_again}</b>.").format(
                name=name, check_again=_in_prose(_label_check_again()))
    if end is Ending.NEWER_THERE:
        return tr(
            "<b>This computer already has a newer version of this driver than this ChromIQ "
            "knows.</b> ChromIQ does not go back to an older one. Please get the newest "
            "ChromIQ, and then install the driver for {name}.").format(name=name)
    return tr(
        "<b>ChromIQ could not find out which driver {name} has, so it changes nothing.</b> "
        "Unplug the instrument, plug it in again and click <b>{check_again}</b>. If that does "
        "not help, restart the computer.").format(
            name=name, check_again=_in_prose(_label_check_again()))


def usb_signed_outcome_text(attempt) -> str:
    """The second window after the signed driver, for the endings only it has; "" for others."""
    from core.usb_driver_installer import InstallAttempt as A
    opener = _in_prose(tr("Instrument drivers…"))
    if attempt is A.SIGNED_FAILED:
        return "<br><br>".join([
            tr("<b>That did not work, and the driver was not installed.</b> Your instrument is "
               "as it was before. You did nothing wrong, and your instrument and its cable are "
               "probably fine."),
            tr("<b>What you can do:</b><br>"
               "&nbsp;&nbsp;• Restart the computer, open <b>{opener}</b> in Preferences again "
               "and try once more.<br>"
               "&nbsp;&nbsp;• If Windows or a security program blocked something, please do "
               "not switch any protection off for it. Send us the app log instead.<br>"
               "&nbsp;&nbsp;• Measure on another computer: a Mac, a Linux computer, or a "
               "Windows computer with an Intel or AMD processor.<br>"
               "&nbsp;&nbsp;• <b>{button}</b> opens the guide on the web (in English). It also "
               "describes the older, more laborious way with Windows' test mode.").format(
                   opener=opener, button=_in_prose(_label_what_helps()))])
    if attempt is A.SIGNED_NOT_RESTORED:
        return tr(
            "<b>That did not work, and ChromIQ cannot say for sure that your instrument is as "
            "it was before.</b> Unplug the instrument, restart the computer and plug the "
            "instrument in again. Then open <b>{opener}</b> in Preferences: it shows whether "
            "the driver is there, and you can install it once more if it is not. If it goes "
            "wrong again, please send us the app log.").format(opener=opener)
    if attempt is A.RESTART_NEEDED:
        return tr(
            "<b>Please restart the computer now.</b> Windows finishes the change to the driver "
            "only then. Afterwards open <b>{opener}</b> in Preferences: it shows whether your "
            "instrument has the driver.").format(opener=opener)
    if attempt is A.STOPPED_BEFORE:
        return tr(
            "<b>ChromIQ stopped before it changed anything.</b> Something was different from a "
            "moment ago: perhaps the instrument was unplugged, or it has another driver now. "
            "Check that it is connected and open <b>{opener}</b> in Preferences again. The "
            "window then shows what is there.").format(opener=opener)
    return ""


def usb_shows_certificate_details(devices, wdi_available: bool) -> bool:
    """Does this window's USB half carry the certificate disclosure?

    The button and the paragraph have to appear together or neither means
    anything: a paragraph pointing at a button that is not there is worse than
    silence. `tests/test_the_install_says_what_it_changes.py` ties the two
    together over every list shape rather than trusting them to stay equal.

    ⚠ NEITHER `wdi_available` NOR "does anything NEED a driver" IS PART OF THE
    ANSWER, AND BOTH WERE TRIED FIRST. Two holes, both found by review, both
    with the same shape — a branch that installs a certificate and says nothing:

    1. **`wdi_available`.** Without the bundled wdi-simple this window does not
       offer an install — it sends the user to **Zadig**, and Zadig is libwdi's
       own front end; libwdi's Certification Practice Statement names Zadig
       first in the list of applications that install these certificates. So a
       user routed to Zadig gets the same certificate by the same code.

    2. **`needs_install`.** Every instrument already driven means the button
       says `Reinstall Driver` — and `_show_usb_installer` runs
       `targets = needs_install or devices`, so pressing it runs
       `install_winusb` over EVERY detected device. libwdi mints a **fresh**
       certificate on every run (measured: three DriverStore packages on the
       bench, three different catalogue-signer thumbprints under one subject).
       So the repair path writes a new certificate into the root store, and it
       was the one path with no disclosure at all — for a user who has no
       driver problem to justify the risk. A guard here even asserted that it
       *should* be silent, on the reasoning that "nothing is about to be
       written". That reasoning was simply false.

    The predicate is therefore the only honest one: **does this window offer to
    run an installer at all.** With no device there is no button, so there is
    nothing to disclose.

    (`usb_install_outcome`'s Zadig steers are a second window and carry no
    button of their own. Every user reaches them THROUGH this one, so they are
    not silent — but a disclosure of their own is a fair follow-up.)
    """
    del wdi_available    # deliberately not consulted — see above
    return bool(devices)


# ---------------------------------------------------------------------------
# The driver helper's words, as pure functions
# ---------------------------------------------------------------------------
#
# `_show_usb_installer` below is a `while True:` around `dlg.exec()`, and
# CLAUDE.md warns that a test which opens a modal `.exec()` makes the whole
# suite look like it has hung. So for years the only thing standing behind
# "the WinUSB path still says what it always said" was reading the source with
# `inspect.getsource` (tests/test_winusb_never_reaches_a_serial_instrument.py)
# — which counts phrases, and cannot tell you what a user would actually read.
#
# These two functions are the message-building lifted out verbatim. They take
# plain data, return plain strings, touch no widget and no registry, and
# tests/test_usb_driver_dialog.py pins every branch of them. Extract first,
# change second: that ordering is the only reason "unchanged for Argyll users"
# means anything — and it is what made the `tr()` pass below safe, because the
# English rendering is asserted character for character and did not move.

def usb_installer_text(devices, wdi_available: bool,
                       refusal_expected: str = "",
                       signed: "tuple[str, str | None] | None" = None,
                       ) -> "tuple[str, str | None]":
    """The first window's message and its primary button.

    *devices* is any sequence of objects carrying ``.name`` and ``.has_winusb``
    (in the app, `core.usb_driver_installer.UsbDevice`). Returns
    ``(message_html, button_label)``; the label is None when there is no device
    to act on and therefore no primary button.

    *signed*: on Windows on ARM, what `_SignedWays.section` worked out for these devices, the
    paragraphs and the button; the list above them stays the same everywhere.
    """
    needs_install = [d for d in devices if not d.has_winusb]

    if not devices:
        return (
            # "Refresh" was this button's name until the window grew a second
            # section; it is called "Check again" now. Naming it through
            # `_label_check_again()` rather than in the sentence is what keeps
            # that true in German as well as in English.
            # "instrument", not "colorimeter" (the Windows driver test of 2026-12-05): this
            # half lists spectrophotometers too, and the section is "Instruments that
            # ArgyllCMS reads over USB".
            tr("<b>No instrument detected.</b><br><br>"
               "Make sure your instrument is plugged in via USB, "
               "then click <b>{check_again}</b>.").format(
                   check_again=_label_check_again()),
            None,
        )

    # THE TICK SAID "WinUSB ✓" ABOUT A DEVICE WHOSE DRIVER IS libusb0.
    #
    # `UsbDevice.has_winusb` USED TO accept either — `("winusb", "libusb0")`,
    # in `core/usb_driver_installer.py` — so the flag never meant "WinUSB is
    # bound". Measured on the ARM64 box, 2026-09-06, with an X-Rite i1Studio /
    # ColorMunki (0765:6008) attached: the device's service is `libusb0` and
    # Argyll lists it as `libusb0-0001 (X-Rite ColorMunki)` — and this line
    # said WinUSB about it.
    #
    # It accepts only `libusb0` now (see `ARGYLL_USB_SERVICE`), which makes the
    # flag mean exactly one thing: ArgyllCMS can open this instrument. So the
    # chip is a `tr()` key rather than a product name — a sentence about state,
    # not a brand — and it pairs with `driver not installed` below it so the
    # two halves of the same question are one translatable pair.
    lines = [
        "&nbsp;&nbsp;• {name} — <i>{state}</i>".format(
            name=d.name,
            state=(tr("driver installed") + " ✓" if d.has_winusb
                   else tr("driver not installed")))
        for d in devices
    ]
    if signed is not None:
        action_text, btn_label = signed
    elif not needs_install:
        # Every detected device already has a WinUSB/libusb0 driver.
        # Don't promise an installer the old code wouldn't show a
        # button for; explain that and still offer a manual repair
        # path (forum #148275: dialog mentioned Zadig but had no
        # button when the device reported the driver as installed).
        #
        # THE BUTTON IS NOT ALWAYS "Reinstall Driver" HERE — without
        # wdi-simple it is "Open Zadig", and this sentence used to say
        # "Reinstall Driver" in both cases, naming a control that was not on
        # the screen. It now names whichever button is actually built, which
        # is the same bug as the German one and was hiding in plain English.
        btn_label = (_label_reinstall_driver() if wdi_available
                     else _label_open_zadig())
        # Two complete sentences rather than a spliced fragment: CLAUDE.md
        # requires explicit singular and plural variants, and a translator
        # cannot reorder around a splice.
        action_text = (
            usb_installed_on_arm_text() + "<br><br>"
            + tr("If you still want to use <b>{button}</b>, this is what "
                 "happens:")
            if refusal_expected else
            tr("The driver is already installed for the device above. "
               "If ChromIQ or Argyll still can't open your instrument, click "
               "<b>{button}</b> to run the installer again.")
            if len(lines) == 1 else
            tr("The driver is already installed for the devices above. "
               "If ChromIQ or Argyll still can't open your instrument, click "
               "<b>{button}</b> to run the installer again.")
        ).format(button=btn_label) \
            + (usb_unknown_publisher_line() if wdi_available else "") \
            + usb_certificate_notice_line()
    elif wdi_available:
        # "click Yes" is the Windows permission prompt's button, and Windows
        # IS translated — German Windows says "Ja". It belongs inside the key,
        # for the translator to render, not interpolated from anything of ours.
        #
        # THIS SENTENCE PROMISED "the Microsoft WinUSB driver", AND THE WINDOW
        # IS IN NO POSITION TO NAME A DRIVER AT ALL.
        #
        # `install_winusb` passes `--driver WinUSB` to the bundled
        # `wdi_simple.exe`, and wdi-simple has no `--driver` option — its flag
        # is `-t/--type <n>`. Measured on the bench, 2026-09-06, against a real
        # driverless i1Studio: wdi-simple answered `unrecognized option
        # '--driver'`, printed its usage, and EXITED 0, which `install_winusb`
        # reads as success. Nothing was written to `setupapi.dev.log`. So the
        # only honest thing that can be said about which driver this button
        # installs is that nobody knows yet: the flag is being fixed on
        # `fix/wdi-simple-never-installed-anything`, and `-t 0` and `-t 1` are
        # different drivers with different names.
        #
        # THE FIX IS THEREFORE TO NAME NO DRIVER, not to name a different one.
        # This paragraph says what the click is FOR — "the USB driver your
        # instrument needs, so ArgyllCMS can talk to it" — and warns that the
        # name Windows shows will be unfamiliar. A beginner needs to know their
        # instrument will work and that a strange name is not a mistake; they
        # do not need the fork's name. (`--type` has since settled at 1,
        # libusb-win32, but the sentence is still right and the Zadig steers
        # below are where the driver has to be named, because there the user
        # picks it from a dropdown themselves.)
        #
        # AND IT NOW SAYS THAT IT MAY REPLACE SOMETHING, WHICH IT DID NOT.
        # Tightening `has_winusb` to `libusb0` alone means a user who followed
        # ChromIQ's OWN old Zadig instructions — "choose WinUSB" — is now told
        # the driver is not installed, on a machine where Device Manager shows
        # a healthy Microsoft driver. Without this sentence the window
        # contradicts what Windows tells them, blames nobody, explains nothing,
        # and asks them to press a button whose effect it has not described.
        # The COM-port half of this same window promises "ChromIQ never deletes
        # or replaces a driver" (`core/ch34x_driver.py`); this half now does,
        # so it has to say so. It also has to say whose mistake it was, because
        # it was ours.
        #
        # WHAT IT MUST NOT SAY IS "nothing else on your computer is changed",
        # AND THE FIRST DRAFT OF THIS PARAGRAPH DID. A reviewer measured
        # `Cert:\LocalMachine\Root` and `...\TrustedPublisher` on the bench and
        # found `CN=USB\VID_0765&PID_6008 (libwdi autogenerated)` in both, with
        # the libusb-win32 packages in the driver store signed by it rather than
        # by Microsoft. Nobody has yet shown that ChromIQ's own invocation is
        # what put it there — but nobody has shown that it does not, either, and
        # an absolute claim about scope is not one an honesty fix may make on an
        # unmeasured guess. So the claim is narrowed to what the command line
        # actually pins: `--vid`/`--pid` scope the install to one device, so NO
        # OTHER DEVICE is touched. That is provable from `wdi_simple_args()`.
        #
        # It also now says WHICH instruments are touched, which matters when two
        # are listed and only one lacks a driver: `targets = needs_install` at
        # the call site, so a working instrument in the same list is not a
        # target — and the first draft warned the user it would replace a driver
        # it will not go near. The state is interpolated from the chip's own
        # `tr()` key, so the sentence and the list cannot drift apart.
        action_text = tr(
            "Click <b>{button}</b> and ChromIQ will install the USB driver "
            "your instrument needs, so ArgyllCMS can talk to it. A Windows "
            "security prompt will appear. Click Yes to continue.{publisher}<br><br>"
            "<i>Only the instruments marked <b>{state}</b> above are touched. "
            "If Windows already shows one of them a driver, this replaces that "
            "driver; no other device is changed. Earlier versions of ChromIQ "
            "told people to choose WinUSB, and ArgyllCMS cannot read an "
            "instrument through WinUSB, so if that is what you have, this is "
            "the repair, and you did nothing wrong. "
            "Afterwards Windows may list your instrument under a driver "
            "name you do not recognise. That is normal: it is the driver "
            "ArgyllCMS reads instruments through. On a computer with an Intel "
            "or AMD processor Windows installs it without any special "
            "mode.</i>"
        ).format(button=_label_install_driver(),
                 state=tr("driver not installed"),
                 publisher=" " + usb_unknown_publisher_sentence()) \
            + usb_certificate_notice_line()
        btn_label = _label_install_driver()
    else:
        # STEP 3 SAID WinUSB, AND WinUSB IS THE ONE DRIVER THAT CANNOT WORK.
        # ArgyllCMS opens `\\.\libusb0-NNNN`, which only libusb-win32's
        # libusb0.sys creates; `spotread.exe` carries no `WinUsb_*` symbol at
        # all. A user who followed this sentence ended with an instrument
        # Windows called healthy and Argyll could not see — and, until the
        # predicate was tightened, with ChromIQ agreeing that the driver was
        # installed. This app walked its own users into the fault it then
        # failed to detect.
        #
        # THE WARNING IS NOT OPTIONAL ON A MACHINE THAT MAY HAVE
        # A CR30. "Find your colorimeter and give it a driver" is
        # right for every device this dialog knows about and
        # catastrophic for one it does not: the CR30 is reached
        # through a COM port, and any of Zadig's drivers removes it. Nothing in
        # the app can steer the user there — but this text can, and a
        # user with driver trouble is exactly who follows it.
        #
        # `Options → List All Devices`, `libusb-win32` and the `Install Driver`
        # in step 3 are ZADIG'S controls, not ours. Zadig has one English UI, so
        # they stay English in every language — translating them would send the
        # user hunting for a control Zadig does not have. Only `{button}` is
        # ours. That our button and Zadig's step-3 button share a name is
        # precisely why this is interpolated one at a time and not swept.
        action_text = tr(
            "Click <b>{button}</b> and ChromIQ will launch <b>Zadig</b>, a free "
            "USB driver tool. In Zadig:<br>"
            "&nbsp;&nbsp;1. Click <b>Options → List All Devices</b><br>"
            "&nbsp;&nbsp;2. Find your instrument in the dropdown<br>"
            "&nbsp;&nbsp;3. Select <b>libusb-win32</b> as the driver and click "
            "<b>Install Driver</b>"
        ).format(button=_label_open_zadig()) + _cr30_zadig_warning() \
            + usb_certificate_notice_line()
        btn_label = _label_open_zadig()

    msg_text = (
        (tr("<b>Connected instrument:</b><br>") if len(lines) == 1
         else tr("<b>Connected instruments:</b><br>"))
        + "<br>".join(lines)
        + "<br><br>"
        + action_text
    )
    return msg_text, btn_label


class _SignedWays:
    """The Instrument drivers window on Windows 11 on ARM: how each listed device gets its
    driver (`core.usb_driver_installer.arm_way`), looked up once per showing of the window."""

    def __init__(self, devices):
        from core.usb_driver_installer import arm_way
        self._ways = {(d.vid, d.pid): arm_way(d) for d in devices}

    def _way(self, device):
        return self._ways[(device.vid, device.pid)]

    def can_install(self, device) -> bool:
        from core.usb_driver_installer import ArmWay
        return self._way(device)[0] in (ArmWay.SIGNED, ArmWay.OLD)

    def old(self, device) -> bool:
        """The way with wdi-simple, because Windows' test mode is on."""
        from core.usb_driver_installer import ArmWay
        return self._way(device)[0] is ArmWay.OLD

    def needs_help(self, devices) -> bool:
        from core.usb_driver_installer import ArmWay
        from core.usb_signed_driver import Ending
        return any(self._way(d)[0] is ArmWay.BLOCKED
                   and self._way(d)[1].ending in (Ending.OTHER_PACKAGE, Ending.OTHER_DRIVER)
                   for d in devices)

    def section(self, devices, button: "str | None" = None) -> "tuple[str, str | None] | None":
        """The paragraphs under the list of *devices* and the button, None for no button.
        *button*: the section's own label. The whole answer is None when the old way is the
        way for one of them: then the window is the one every other computer has."""
        from core.usb_driver_installer import ArmWay
        from core.usb_signed_driver import APPROVED_PACKAGES
        version = APPROVED_PACKAGES[0].version
        if any(self.old(d) for d in devices):
            return None
        missing = [d for d in devices if not d.has_winusb]
        act = [d for d in (missing or devices) if self.can_install(d)]
        label, parts = None, []
        if act and missing:
            label = button or _label_install_driver()
            parts.append(usb_signed_install_text(label, version))
            if any(self._way(d)[1].moves for d in act):
                parts.append(usb_signed_others_text(version))
        elif act:
            label = button or _label_reinstall_driver()
            parts.append(usb_signed_update_text(label, version))
        elif all(self._way(d)[0] is ArmWay.DONE for d in devices):
            parts.append(usb_signed_done_text(version))
        parts += [usb_signed_blocked_text(d.name, self._way(d)[1]) for d in devices
                  if self._way(d)[0] is ArmWay.BLOCKED]
        return "<br><br>".join(parts), label


def _is_the_table(device) -> bool:
    """The i1iO 2 table among the window's devices (any object with ``vid`` / ``pid``; one
    without them is never the table)."""
    from core.usb_driver_installer import is_table
    return is_table(getattr(device, "vid", ""), getattr(device, "pid", ""))


def usb_table_button_label(tables, wdi_available: bool) -> "str | None":
    """The table's OWN button in the Instrument drivers window (review 446, W-S1): the table is a
    choice of its own, never part of the instruments' install. None when no table is listed."""
    if not tables:
        return None
    if not wdi_available:
        return _label_open_zadig()
    if all(getattr(t, "has_winusb", False) for t in tables):
        return tr("Reinstall Driver for the Table")
    return tr("Install Driver for the Table")


def usb_table_text(devices, tables_not_offered=(), button: "str | None" = None,
                   with_certificate_line: bool = False, nothing_to_install: bool = False) -> str:
    """The table's own section of the Instrument drivers window (the Beta "X-Rite i1iO support"
    on); "" when there is nothing to say.

    THE OWNER'S RULING OF 2026-11-18: the table is treated like any X-Rite instrument that
    ArgyllCMS's driver holds. REVIEW 446 (W-S1, W-S2): it is still a CHOICE OF ITS OWN, because
    the table is the one device whose driver takes i1Profiler's table away. So it has its own
    section, its own line and its own button (*button*, `usb_table_button_label`), and the
    instruments' install never includes it: someone can give the i1Pro 2 the driver and leave
    the table with X-Rite's, or the reverse. Its own words, too: ChromIQ drives the table itself;
    the table is not a colorimeter that ArgyllCMS talks to.

    *with_certificate_line*: the certificate disclosure, when no instrument section above
    carries it already (only the table is listed).

    *nothing_to_install* (Windows on ARM): the section has no button, so the paragraph about it
    is left out; the caller says why.

    *tables_not_offered* are tables an x64 ChromIQ sees on a Windows for ARM computer, where the
    driver cannot let THIS ChromIQ drive the table (`core.usb_driver_installer.
    table_driver_can_help`; the ARM64 build there lists them like x64 on x64): they are not
    listed for an install, and one sentence says why and names the ARM64 version.
    """
    tables = [d for d in devices if _is_the_table(d)]
    parts = []
    if tables:
        lines = "<br>".join(
            "&nbsp;&nbsp;\u2022 {name}: <i>{state}</i>".format(
                name=d.name,
                state=(tr("driver installed") + " \u2713" if d.has_winusb
                       else tr("driver not installed")))
            for d in tables)
        parts.append(tr("<b>Connected table:</b>") + "<br>" + lines)
        if not nothing_to_install:
            parts.append(tr(
            "The table is listed because the beta option \u201cX-Rite i1iO support\u201d is on. "
            "ChromIQ drives the table itself, through the same USB driver (libusb-win32) that "
            "ArgyllCMS reads your instruments through. Giving the table this driver is a choice "
            "of its own: <b>{button}</b> is for the table alone, and ChromIQ never includes the "
            "table when it installs the driver for your instruments. A Windows security prompt "
            "will appear when you press it. Click Yes to continue.").format(
                button=button or _label_install_driver()))
        parts.append(tr(
            "The i1Pro in the table's arm is a USB device of its own. When it is connected, it "
            "is listed under \u201c{instruments}\u201d above, and you can give it the driver "
            "whether or not the table has it.").format(
                instruments=tr("Instruments that ArgyllCMS reads over USB")))
        # THE WAY BACK, AS ArgyllCMS's OWN GUIDE DOCUMENTS IT (review 446, W-M2), and nothing
        # more: `doc/Installing_MSWindows.html` of ArgyllCMS 3.5.0, "Using Argyll drivers with
        # existing OEM drivers", Windows 8, 8.1, 10 & 11: "Control Panel -> Hardware and Sound
        # -> Device Manager", "(Locate the instrument in the device list. It may be underneath
        # one of the top level items.)", "Right click on instrument -> Update Driver
        # Software... -> let me pick from a list of device drivers on my computer", "(Choose
        # either the Argyll driver or another driver from the list)", "-> Next -> Close"; and
        # "you can try using a different physical USB port for each installation, as this
        # reportedly avoids the need to manually switch drivers". The menu names are the
        # guide's own, quoted exactly; the guide does not document re-running X-Rite's
        # installer, so that is no longer said. Not tried with a table, and said so.
        # Review WIN2, F-S2 (NOT verified on a real Windows yet): Windows 10 and 11 put a
        # "Browse my computer for drivers" page before the pick-from-a-list choice, which the
        # guide does not show; worded so that it is right whether or not Windows asks it.
        parts.append(tr(
            "While the table has this driver, i1Profiler cannot use the table, as with any "
            "X-Rite instrument that has it."))
        parts.append(tr(
            "The way back to i1Profiler, for the table or for the i1Pro 2, is the one "
            "ArgyllCMS's installation guide describes for instruments on Windows 8, 8.1, 10 and "
            "11: open Device Manager (Control Panel > Hardware and Sound > Device Manager) and "
            "find the device in the list; it may be underneath one of the top-level entries. "
            "Right-click it, choose \u201cUpdate Driver Software...\u201d, then \u201clet me "
            "pick from a list of device drivers on my computer\u201d, choose X-Rite's driver "
            "from the list, and finish with Next and Close. These "
            "names are the ones in that guide; Windows 10 and 11 may word them a little "
            "differently. If Windows asks how you want to search for drivers before it offers "
            "the choice to pick from a list, choose \u201cBrowse my computer for drivers\u201d "
            "first (on some versions \u201cBrowse my computer for driver software\u201d); that "
            "step is not in the guide. ChromIQ has not yet tried these steps with a table. The "
            "same guide "
            "adds: if you switch often, you can try a different USB port for each driver, which "
            "reportedly saves switching by hand."))
    if tables_not_offered:
        # 2026-11-18: only the x64 build on a Windows for ARM computer (the ARM64 build lists
        # the table and offers its driver like x64 on x64)
        parts.append(tr(
            "<b>The i1iO table</b> is connected, but this copy of ChromIQ is the version for "
            "Intel and AMD processors (x64), and on this Windows for ARM computer it cannot drive "
            "the table, so no driver is offered for it here. Use the ARM64 version of ChromIQ on "
            "this computer instead, the download named ChromIQ-Windows-arm64: it lists the table "
            "here and can install its driver. Measuring in i1Profiler 3.8.6 or older and IMPORT "
            "still work."))
    text = "<br><br>".join(parts)
    if text and tables and with_certificate_line:
        text += usb_certificate_notice_line()
    return text


def _is_the_isis(device) -> bool:
    """The i1iSis among the window's devices (any object with ``vid`` / ``pid``): a known
    i1iSis, or an X-Rite device listed as possibly an i1iSis model ChromIQ does not know
    (review of 4.3.93, M2; only listed with the drive sub-option on)."""
    from core.usb_driver_installer import is_isis, possible_isis
    vid, pid = getattr(device, "vid", ""), getattr(device, "pid", "")
    return is_isis(vid, pid) or (bool(getattr(device, "unknown_model", False))
                                 and possible_isis(vid, pid))


def _isis_line_name(device) -> str:
    """How the i1iSis section names a device: a known i1iSis by its name, an X-Rite device
    ChromIQ does not know by its USB ids, as possibly an i1iSis."""
    if getattr(device, "unknown_model", False):
        return tr("X-Rite device {ids}, possibly an i1iSis (model not known yet)").format(
            ids=f"{device.vid}:{device.pid}")
    return device.name


def possible_isis_question_text(ids: "list[str]", more_than_one: bool = False) -> str:
    """The question the i1iSis's install button asks first when the section lists an X-Rite
    device ChromIQ does not know (review of 4.3.93, M2): only the person can say that it is
    their i1iSis."""
    return "\n\n".join((
        tr("Is this X-Rite device your i1iSis: {ids}?").format(ids=", ".join(ids)),
        tr("ChromIQ does not know this device. It is listed because it is an X-Rite device "
           "that is not one of the X-Rite instruments ChromIQ knows, so it may be an i1iSis "
           "model ChromIQ has not met yet. ChromIQ cannot tell more than that from Windows' "
           "list."),
        # safety review T1: asked once per device; with several, how to tell them apart
        *((tr("More than one X-Rite device that ChromIQ does not know is connected. If you "
              "are not sure which numbers are your i1iSis, choose Cancel, switch off or "
              "unplug the other X-Rite devices and open this window again: then only the "
              "i1iSis is listed."),) if more_than_one else ()),
        tr("Answer \u201cIt is my i1iSis\u201d only if the device with these numbers is "
           "your i1iSis. Then the driver is installed for it alone, as for the i1iSis XL, "
           "after Windows asks for your permission, and while it has this driver, i1Profiler "
           "cannot use it until X-Rite's driver is put back. If it is another device, or you "
           "are not sure, choose Cancel: nothing is installed and nothing is sent to it."),
        tr("Its numbers are written into the app log. Please send the log, so that a later "
           "version of ChromIQ can know this model.")))


def usb_isis_button_label(isis, wdi_available: bool) -> "str | None":
    """The i1iSis's OWN button in the Instrument drivers window, as the table's
    (`usb_table_button_label`): a choice of its own. None when no i1iSis is listed."""
    if not isis:
        return None
    if not wdi_available:
        return _label_open_zadig()
    if all(getattr(d, "has_winusb", False) for d in isis):
        return tr("Reinstall Driver for the i1iSis")
    return tr("Install Driver for the i1iSis")


def usb_isis_text(devices, isis_not_offered=(), button: "str | None" = None,
                  with_certificate_line: bool = False, nothing_to_install: bool = False) -> str:
    """The i1iSis's own section of the Instrument drivers window (the sub-option "Measure with
    the i1iSis from ChromIQ (first try)" on); "" when there is nothing to say.

    2026-12-05 (Basti: "isnt it mostly the same as for the other devices? then add this"): the
    i1iSis is helped to libusb-win32 exactly as the i1iO table is (`usb_table_text`): its own
    section, line and button, never part of the instruments' install, the same certificate
    disclosure (*with_certificate_line* when no section above carries it), the same truthful
    words about i1Profiler and the same way back, from ArgyllCMS's guide. *isis_not_offered*:
    the x64 build on a Windows for ARM computer, which cannot drive the i1iSis through libusb0
    (the same reason as the table's)."""
    isis = [d for d in devices if _is_the_isis(d)]
    parts = []
    if isis:
        lines = "<br>".join(
            "&nbsp;&nbsp;\u2022 {name}: <i>{state}</i>".format(
                name=_isis_line_name(d),
                state=(tr("driver installed") + " \u2713" if d.has_winusb
                       else tr("driver not installed")))
            for d in isis)
        parts.append(tr("<b>Connected i1iSis:</b>") + "<br>" + lines)
        if any(getattr(d, "unknown_model", False) for d in isis):
            # review of 4.3.93, M2: never refuse a model, never install on a guess
            parts.append(tr(
                "A device listed as \u201cpossibly an i1iSis\u201d is an X-Rite device that "
                "is not one of the X-Rite instruments ChromIQ knows. It may be an i1iSis model "
                "ChromIQ does not know yet. Before its driver is installed, the button asks you "
                "whether it is your i1iSis, and nothing is installed for it unless you say "
                "so. After the driver is installed, Device Manager lists it under the name "
                "ChromIQ gives it, \u201cX-Rite device\u201d followed by these numbers; that "
                "is the entry the way back below means."))
        if not nothing_to_install:
            parts.append(tr(
            "The i1iSis is listed because the beta option \u201cMeasure with the i1iSis from "
            "ChromIQ (first try)\u201d is on. ChromIQ drives the i1iSis itself, through the same "
            "USB driver (libusb-win32) that ArgyllCMS reads your instruments through. Giving the "
            "i1iSis this driver is a choice of its own: <b>{button}</b> is for the i1iSis alone, "
            "and ChromIQ never includes the i1iSis when it installs the driver for your "
            "instruments. A Windows security prompt will appear when you press it. Click Yes to "
            "continue.").format(button=button or _label_install_driver()))
        # the truth about i1Profiler, as the table's text says it (review 446, W-M2)
        parts.append(tr(
            "While the i1iSis has this driver, X-Rite's own driver no longer holds it, so "
            "i1Profiler cannot use the i1iSis until X-Rite's driver is put back, as with any "
            "X-Rite instrument that has this driver."))
        # THE WAY BACK, AS ArgyllCMS's OWN GUIDE DOCUMENTS IT, quoted as in `usb_table_text`
        # (doc/Installing_MSWindows.html of ArgyllCMS 3.5.0, "Using Argyll drivers with existing
        # OEM drivers"); the Windows 10 / 11 search step worded as there (review WIN2, F-S2).
        # Not tried with an i1iSis, and said so.
        parts.append(tr(
            "The way back to i1Profiler is the one ArgyllCMS's installation guide describes for "
            "instruments on Windows 8, 8.1, 10 and 11: open Device Manager (Control Panel > "
            "Hardware and Sound > Device Manager) and find the i1iSis in the list; it may be "
            "underneath one of the top-level entries. Right-click it, choose \u201cUpdate "
            "Driver Software...\u201d, then \u201clet me pick from a list of device drivers on "
            "my computer\u201d, choose X-Rite's driver from the list, and finish with Next and "
            "Close. These names are the ones in that guide; Windows 10 and 11 may word them a "
            "little differently. If Windows asks how you want to search for drivers before it "
            "offers the choice to pick from a list, choose \u201cBrowse my computer for "
            "drivers\u201d first (on some versions \u201cBrowse my computer for driver "
            "software\u201d); that step is not in the guide. ChromIQ has not yet tried these "
            "steps with an i1iSis."))
    if isis_not_offered:
        parts.append(tr(
            "<b>The i1iSis</b> is connected, but this copy of ChromIQ is the version for Intel "
            "and AMD processors (x64), and on this Windows for ARM computer it cannot drive the "
            "i1iSis, so no driver is offered for it here. Use the ARM64 version of ChromIQ on "
            "this computer instead, the download named ChromIQ-Windows-arm64: it lists the "
            "i1iSis here and can install its driver. Measuring in i1Profiler and IMPORT still "
            "work."))
    text = "<br><br>".join(parts)
    if text and isis and with_certificate_line:
        text += usb_certificate_notice_line()
    return text


def usb_install_outcome(*, wdi_available: bool, ran_ok: bool,
                        still_unbound_names: "list[str]",
                        zadig_status: "str | None",
                        driver_was_missing: bool,
                        stopped_watching: bool,
                        target_names: "list[str] | None" = None,
                        not_attempted_names: "list[str] | None" = None,
                        refused_by_windows: bool = False,
                        cancelled_on_arm: bool = False,
                        cancelled_midway: bool = False,
                        ) -> "tuple[str, bool]":
    """What the second window says, and whether it offers a Zadig button.

    With wdi-simple present, the verdict comes from *ran_ok*,
    *still_unbound_names* (the instruments that re-enumerated without a driver)
    and *driver_was_missing* (whether any of them lacked one BEFORE the button
    was pressed). Without it, ChromIQ has already launched Zadig and
    *zadig_status* is what that returned. *target_names* are the instruments
    the install was aimed at, for the sentences that name them.

    **THIS HALF USED TO CLAIM A SUCCESS IT HAD NOT DEMONSTRATED, AND THE
    MEASUREMENT IS WORSE THAN THAT.** Every run that ended
    `ran_ok and not still_unbound` said "WinUSB driver installed successfully."
    — and `ran_ok` is `install_winusb()`'s return, which is `wdi_simple.exe`'s
    exit code. Measured on the bench, 2026-09-06, against a real driverless
    i1Studio: `install_winusb` passes `--driver WinUSB`, wdi-simple has no
    `--driver` option (its flag is `-t/--type <n>`), so it answered
    `unrecognized option '--driver'`, printed its usage, and exited 0. Nothing
    reached `setupapi.dev.log`. **The window congratulated the user on a
    command that did nothing at all.**

    That the sentence was only ever REACHED on a device already carrying a
    driver — anything genuinely unbound stayed unbound and fell to the "did not
    take" branch below — is the only reason it was not more obviously wrong.
    Which is exactly the case this fork is about: nothing was missing, nothing
    was measured to have changed, and the only honest answer is that ChromIQ
    cannot tell. The COM-port half next door had already been made to say
    precisely that about precisely this situation ("ChromIQ cannot tell you
    whether that worked, because there was nothing to change"), which is the
    whole reason `unbound_targets()` exists: `wdi-simple can exit 0 without
    binding`. It exits 0 without even trying. Two halves of one window held two
    standards of honesty; they now hold one.

    The FLAG is not fixed here — that is
    `fix/wdi-simple-never-installed-anything`, deliberately a separate branch.
    This one changes only what the user is told, and what it now tells them is
    true under the broken flag and under the fixed one alike: a verdict is
    given only when the instrument was re-enumerated and found bound.

    `driver_was_missing` is REQUIRED, deliberately and with no default. A
    default would have to be one of the two answers, and the one that reads
    "assume it worked" is the bug being fixed here; the one that reads "assume
    we cannot tell" quietly downgrades a real success. A caller that does not
    know cannot be given a sentence — it has to go and find out.

    `stopped_watching` is REQUIRED for exactly the same reason, and it was
    nearly not: the first design widened `ran_ok` to `bool | None`, which needs
    no change at any existing call site. It is the same trap wearing a friendly
    face. The parameter's NAME promises a boolean, `False` is legal, and a
    caller who one day writes `ran_ok=bool(...)` collapses "we do not know" into
    "it failed" and gets *"Automatic installation failed or was cancelled"* plus
    a Zadig button — the single worst sentence to show about an install that is
    succeeding, which is the fault this argument exists to fix.

    `refused_by_windows` is `InstallAttempt.REFUSED_BY_WINDOWS`: Windows on ARM did not
    accept the driver's signature. It defaults to the ending every other computer has.
    `cancelled_on_arm`: such a computer, and the person said No before anything ran.
    `cancelled_midway`: the same computer, and the No came after something had run.

    `not_attempted_names` are the instruments ChromIQ never got as far as, and
    they are the SECOND fault in the same expression as the timeout one. The
    call site read `all(install_winusb(d) for d in targets)` — a GENERATOR, so
    the first falsy answer ended the iteration and the remaining instruments
    were never elevated for at all, while this function was then handed them
    among `still_unbound_names` and said the install "did not take" on them. A
    device that was never tried is not a device that failed, and it has no
    verdict coming. It gets a sentence of its own, appended to whichever ending
    the instruments that WERE tried have earned.

    It takes a default, and `stopped_watching` deliberately does not, because
    they are different kinds of argument: `stopped_watching` is an ANSWER, and
    either default is one of the two answers. An empty list is not an answer —
    it is "there is nothing further to report", which is exactly true of every
    single-instrument run and of every caller that has not got a list.
    """
    unreached = ", ".join(not_attempted_names or [])
    # One sentence, no count, no pronoun — it reads for one instrument and for
    # four without a singular/plural pair, the way the "isn't bound to {names}"
    # sentence below already does.
    unreached_line = tr(
        "ChromIQ stopped before it reached {names}. Nothing was tried there, "
        "and nothing was changed.").format(names=unreached) if unreached else ""

    def _with_the_unreached(text: str) -> str:
        return f"{text}<br><br>{unreached_line}" if unreached_line else text

    if wdi_available:
        if stopped_watching:
            # ChromIQ STOPPED WATCHING. IT DID NOT STOP THE INSTALL.
            #
            # This is the ending the window had no word for. `install_winusb`
            # waited 60 s, threw away what the wait returned, read
            # `STILL_ACTIVE` (259) as an exit code, found `259 != 0` and
            # reported a FAILED INSTALL — about an install measured at 48.6 s on
            # an IDLE machine, i.e. one that was succeeding a second later. The
            # user was then sent to Zadig to repair something that was not
            # broken.
            #
            # No instrument is named and no verdict is given, because there is
            # nothing to point at: `unbound_targets()` is deliberately NOT asked
            # while an install is in flight — it samples the same device stack
            # wdi-simple is re-enumerating, and can come back with either answer
            # for the wrong reason. And no Zadig button: nudging somebody to
            # replace a driver while an elevated installer is still putting one
            # in is the one action here that could leave the machine worse than
            # it started.
            return (_with_the_unreached("<br><br>".join([
                tr("<b>ChromIQ stopped waiting, and cannot tell you whether "
                   "that worked.</b>"),
                tr("The installer had not finished when ChromIQ stopped "
                   "watching it. Nothing was cancelled and nothing was undone. "
                   "Windows is very likely still installing the driver, and "
                   "it may well finish on its own."),
                tr("Give it a moment, then open <b>{opener}</b> in Preferences "
                   "again and use <b>{button}</b>. That looks your instrument "
                   "up afresh and says whether the driver is attached now."
                   ).format(opener=_in_prose(tr("Instrument drivers…")),
                            button=_in_prose(_label_check_again())),
            ])), False)
        if ran_ok and not still_unbound_names:
            names = ", ".join(target_names or [])
            if driver_was_missing:
                # The driver was missing, the install ran, and the device
                # re-enumerated WITH one. That is a demonstrated success, and
                # the second paragraph says what the demonstration was — the
                # `bound` window next door earns its "It worked." the same way.
                #
                # TWO WHOLE SENTENCES RATHER THAN A FALLBACK WORD IN A SLOT.
                # `target_names` is always populated by the app, but a slot
                # filled with "your instrument" would render "…attached it to
                # your instrument — your instrument", and a translator cannot
                # see that from the key. Written-out variants are the same rule
                # CLAUDE.md gives for singular and plural.
                heading = (
                    tr("<b>It worked.</b> The driver is installed, and Windows "
                       "has attached it to your instrument: {names}."
                       ).format(names=names)
                    if names else
                    tr("<b>It worked.</b> The driver is installed, and Windows "
                       "has attached it to your instrument.")
                )
                return (_with_the_unreached("<br><br>".join([
                    heading,
                    tr("That last part is the check that matters. An installer "
                       "can finish without complaining and still fail to "
                       "attach the driver to the hardware, so ChromIQ does not "
                       "take its word for it: it looks the instrument up "
                       "again afterwards. The driver is there."),
                    tr("You can close this window and start measuring."),
                ])), False)
            # Nothing was missing before, so nothing can be shown to have
            # changed. Saying "installed successfully" here is the claim this
            # branch exists to stop making. No instrument is named: there is
            # nothing to point AT, which is the whole message.
            return (_with_the_unreached("<br><br>".join([
                tr("<b>ChromIQ cannot tell you whether that changed "
                   "anything.</b>"),
                tr("The driver was already there before you clicked, and it is "
                   "still there now. The installer finished without "
                   "complaining, but there was nothing missing for it to put "
                   "right, so there is no difference for ChromIQ to point at "
                   "and call a success."),
                tr("Nothing was removed or replaced. If ArgyllCMS still cannot "
                   "open your instrument, unplug it, wait a few seconds and "
                   "plug it back in. Then open <b>{opener}</b> in Preferences "
                   "again and use <b>{button}</b>.").format(
                       opener=_in_prose(tr("Instrument drivers…")),
                       button=_in_prose(_label_check_again())),
            ])), False)
        if refused_by_windows:
            # Windows on ARM with its test mode off. No Zadig: see the text's docstring.
            return _with_the_unreached(
                usb_refused_by_windows_text(driver_was_missing)), False
        if cancelled_on_arm:
            return usb_cancelled_on_arm_text(), False
        if cancelled_midway:
            return usb_cancelled_midway_on_arm_text(
                still_unbound_names + (list(not_attempted_names or [])
                                       if driver_was_missing else [])), False
        if not ran_ok:
            # THIS BRANCH OPENS ZADIG AND USED TO SAY NOTHING ABOUT IT.
            # `offer_zadig` is True here, so pressing the button in the window
            # this text is shown in launches Zadig — and the old sentence
            # neither named the driver to pick nor carried the CR30 warning.
            # Zadig's driver box defaults to WinUSB, so a user who followed the
            # window's only instruction landed on the one driver ArgyllCMS
            # cannot read, and a CR30 owner could reach the CH340 row with no
            # warning at all. Both are fixed here rather than left to the
            # user's luck.
            return (
                _with_the_unreached(
                    tr("Automatic installation failed or was cancelled.<br>"
                       "Click <b>{button}</b> to install it manually using the "
                       "guided tool: pick your instrument in Zadig, choose "
                       "<b>libusb-win32</b>, then click <b>Install Driver</b>."
                       ).format(button=_label_try_zadig())
                    + _cr30_zadig_warning()),
                True,
            )
        names = ", ".join(still_unbound_names) or tr("the instrument")
        # `Replace Driver` and the `libusb-win32` choice are Zadig's;
        # `{button}` is ours. See the note above usb_installer_text.
        #
        # TWO THINGS WERE WRONG HERE AND BOTH GOT WORSE WITH THE TIGHTENED
        # PREDICATE. The old text offered "choose WinUSB (or libusb-win32)" —
        # so the window a user reaches BECAUSE the driver did not bind sent
        # them to bind the one driver that cannot work, and ChromIQ would then
        # tell them again that the driver was not installed. A loop, out of the
        # app's own mouth. And the diagnosis named only a stale USB-port
        # instance, which was the one known cause when nobody could arrive here
        # with a driver already bound; now the commonest way to reach this
        # branch is exactly that — an existing binding Windows declined to
        # replace — so the sentence names it first.
        return (
            _with_the_unreached(
                tr("Windows reported the install finished, but the driver still "
                   "isn't bound to {names}. That happens when a driver is already "
                   "bound and Windows declines to replace it, and it also happens "
                   "when the device was previously plugged into a different USB "
                   "port.<br><br>"
                   "Click <b>{button}</b> to install it reliably: pick your "
                   "instrument in Zadig, choose <b>libusb-win32</b>, "
                   "then click <b>Replace Driver</b>. Unplugging and replugging the "
                   "instrument first can also help.").format(
                       names=names, button=_label_try_zadig())
                + _cr30_zadig_warning()),
            True,
        )

    if zadig_status == "launched":
        return (
            # "instrument", as everywhere else in this window (the Windows driver test of
            # 2026-12-05): Zadig lists spectrophotometers and tables too.
            tr("Zadig is open. Select your instrument, choose libusb-win32, "
               "then click Install Driver.") + _cr30_zadig_warning(),
            False,
        )
    if zadig_status == "download_page":
        return (
            tr("Zadig isn't bundled with this build, so its download page "
               "has been opened in your browser.<br>"
               "Download and run <b>Zadig</b>, then: Options → List All Devices → "
               "select your instrument → choose libusb-win32 → Install Driver."
               ) + _cr30_zadig_warning(),
            False,
        )
    # The address is interpolated rather than left in the key: a URL that a
    # translator retypes is a URL that can acquire a typo in one language only.
    #
    # AND IT CARRIES THE CR30 WARNING, WHICH IT DID NOT. This branch was read as
    # "an address, not an instruction" and excluded from the sweep that checks
    # every Zadig steer warns about the CH340 row. That was wrong: it hands the
    # user Zadig's download page and tells them to go there, which is exactly
    # what the `download_page` branch does — and that one has always carried the
    # warning. The only difference between them is whether ChromIQ managed to
    # open the browser itself; the user's next actions are identical, and they
    # end at the same dropdown. Rare (both the launch AND `webbrowser.open` have
    # to fail) is not the same as harmless.
    return (
        tr("Could not open Zadig or its download page. Visit "
           "<b>{url}</b> manually, or try running ChromIQ "
           "as Administrator.<br>Then, in Zadig: Options → List All Devices → "
           "select your instrument → choose libusb-win32 → Install Driver."
           ).format(url=ZADIG_SITE)
        + _cr30_zadig_warning(),
        False,
    )


# ---------------------------------------------------------------------------
# Instruments that are reached through a COM port (the CR30)
# ---------------------------------------------------------------------------
#
# A DIFFERENT KIND OF DRIVER, BEHIND THE SAME BUTTON. Everything above this
# point is about WinUSB: the driver ArgyllCMS's instruments need in order to be
# spoken to over raw USB. The CR30 needs the opposite — a serial driver that
# CREATES a COM port. Giving a CR30's bridge the WinUSB driver does not install
# anything; it destroys the port, and the instrument disappears from ChromIQ and
# from every other program on the machine. The two paths share a window and
# nothing else.
#
# WHY NOTHING HERE EVER SAYS "CR30 DETECTED". The chip is a CH340, and its USB
# identity (1a86:7523) is stamped into millions of unrelated products —
# Arduino boards, cheap adapters, laboratory equipment. Windows can tell us a
# bridge is attached and whether it has a working driver. It cannot tell us what
# is on the other end of it. So the wording is always "a USB-to-serial bridge",
# with "the CR30 uses this kind of bridge" as the reason it is being mentioned
# at all.
#
# WHY THE SECTION IS ALWAYS THERE. The state this feature exists for — a
# driverless CH340 — reports "Status: OK, no problem" to Windows, so there is no
# error anywhere to trigger on. And an instrument broken badly enough not to
# enumerate at all shows up as nothing whatsoever. A section that appeared only
# when it had something to say would be silent for exactly the person who needs
# it, which is why there is always a way in through "My instrument is not
# listed".

#: The accent this window's primary buttons are tinted with. It was written
#: inline before the window grew a second section and a second flow.
_DRIVER_ACCENT = "#56d6a5"

def _let_paths_wrap(text: str) -> str:
    """Give a Windows path somewhere to break, so it cannot clip the window.

    A word-wrapped QLabel cannot break inside an unbroken run of
    characters, and `setWidgetResizable(True)` then widens it past the
    viewport — which CHOPPED EVERY LINE IN THE WINDOW at the right edge,
    silently: measured `hbar_max = 99` with the horizontal scrollbar forced
    off. The exposed route is the folder the USER picks, where the path is
    not ChromIQ’s to keep short.

    A zero-width space after each separator is a break OPPORTUNITY, not a
    break: Qt’s line-breaking honours U+200B, so a path that fits stays on
    one line and one that does not wraps at a backslash instead of running
    off the edge. It adds nothing visible and nothing selectable-looking,
    and it is done here rather than in the text functions so that what those
    functions return — pinned character for character — is unchanged.

    The horizontal scrollbar stays enabled behind this as the safety net
    for whatever else turns out to be unbreakable.
    """
    return text.replace("\\", "\\\u200b")   # backslash + ZERO WIDTH SPACE


def _make_the_safe_button_the_default(dlg, safe) -> None:
    """Make *safe* the button `Enter` presses, and nothing else.

    A `QPushButton` on a `QDialog` is `autoDefault` by default, and Qt promotes
    the FIRST such button to the dialog's default. In these windows the first
    button is the one that acts — `Download and install`, `Open Zadig`,
    `Install Driver` — so `Return` performed an elevated, machine-changing
    install on a window built for informed consent. `OK`, `Esc` and the
    title-bar `X` were all made to decline; `Enter` was not, and it is the key
    people press to make a window go away.

    Every button loses `autoDefault` first, because Qt's promotion is by order,
    not by role — and then only the dismissing one gets it back.
    """
    for btn in dlg.findChildren(QPushButton):
        btn.setAutoDefault(False)
        btn.setDefault(False)
    if safe is not None:
        safe.setAutoDefault(True)
        safe.setDefault(True)


#: WCH's own page for the ZIP package. Deliberately the ZIP page and NOT the
#: .EXE one: the .EXE installs 3.5.2019.1, which has no ARM64 support at all,
#: and it is the installer that left this project's own machine driverless.
WCH_PACKAGE_PAGE = "https://www.wch-ic.com/downloads/CH341SER_ZIP.html"


def driver_staging_root() -> Path:
    """Where downloaded driver packages are kept.

    Named after the app so a user who goes looking can recognise it, and under
    LOCALAPPDATA rather than %TEMP% so it is not swept away between the download
    and the manual retry the failure text offers.
    """
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return Path(base) / "ChromIQ" / "drivers"


def serial_section_text(states, *, offer_anyway: bool = False
                        ) -> "tuple[str, str | None, str | None]":
    """The COM-port section: its message and its two buttons.

    *states* is any sequence of objects with a ``.port`` attribute — in the app,
    ``core.ch34x_driver.DeviceState``. A bridge with a port works; one without
    does not. Returns ``(message_html, primary_label, secondary_label)``, either
    label being None when that button is not offered.

    *offer_anyway* is the "my instrument is not listed" route: the user has told
    us the thing they are trying to fix is not in the list, so the offer is made
    without ChromIQ claiming to have found anything.
    """
    working = [s for s in states if getattr(s, "port", None)]
    broken = [s for s in states if not getattr(s, "port", None)]

    explain_bridge = tr(
        "The CR30 does not speak to Windows directly. Inside it sits a small "
        "chip — a USB-to-serial bridge — whose whole job is to turn the USB "
        "cable into a COM port, and ChromIQ reads the instrument through that "
        "port. When Windows has no driver for the bridge, no port appears, and "
        "the instrument is invisible to ChromIQ and to every other program on "
        "the computer.")

    explain_generic = tr(
        "ChromIQ cannot tell you that this is your CR30, and will never claim "
        "to. The chip is a generic one, used in millions of unrelated "
        "products, so all Windows can report is that a bridge is attached and "
        "what state it is in. Which instrument is on the other end of it is "
        "something only opening the port can answer.")

    offer = tr(
        "<b>What ChromIQ can do about it.</b> WCH, the company that makes the "
        "chip, publishes the driver for it. ChromIQ can fetch that package, "
        "check what arrived — that it is signed, that it genuinely contains "
        "support for this computer's kind of processor, and that none of the "
        "files it needs are missing — and then ask Windows to install it. "
        "Windows shows its own permission prompt before anything is "
        "installed, and saying No there stops everything with nothing changed. "
        "ChromIQ only ever adds a driver: nothing is removed, and nothing you "
        "already have is overwritten.")

    get_it = _label_get_driver()
    have_folder = _label_have_folder()
    not_listed = _label_not_listed()

    if offer_anyway:
        head = tr(
            "<b>You told ChromIQ your instrument is not in the list above.</b> "
            "That is worth taking seriously: a bridge whose driver has never "
            "been installed can still report itself to Windows as perfectly "
            "healthy, and one that is failing to start up at all may not "
            "appear anywhere.")
        return ("<br><br>".join([head, explain_bridge, offer]),
                get_it, have_folder)

    if broken:
        head = tr(
            "<b>A USB-to-serial bridge is connected, and Windows has no "
            "working driver for it.</b> No COM port has appeared for it, which "
            "means nothing on this computer can talk to it — ChromIQ included. "
            "The CR30 is reached through a bridge of exactly this kind, so if "
            "your CR30 is plugged in and you cannot measure with it, this is "
            "very likely the reason.")
        return ("<br><br>".join([head, explain_bridge, explain_generic, offer]),
                get_it, have_folder)

    if working:
        ports = ", ".join(sorted(str(s.port) for s in working))
        if len(working) == 1:
            head = tr(
                "<b>A USB-to-serial bridge is connected, and Windows already "
                "has a working driver for it.</b> It has been given {ports}, "
                "and there is nothing for ChromIQ to install."
            ).format(ports=ports)
        else:
            head = tr(
                "<b>Several USB-to-serial bridges are connected, and Windows "
                "already has a working driver for every one of them.</b> They "
                "have been given {ports}, and there is nothing for ChromIQ to "
                "install."
            ).format(ports=ports)
        tail = tr(
            "If your CR30 is one of these, everything it needs from Windows is "
            "in place; choose it in the Measure tab and it will find its port "
            "on its own. If you are here because a CR30 still will not "
            "measure, the trouble is somewhere other than the driver — and if "
            "the instrument you are trying to fix is not among the ports "
            "above at all, use <b>{button}</b>.").format(
            button=_in_prose(not_listed))
        return ("<br><br>".join([head, explain_generic, tail]),
                None, not_listed)

    head = tr(
        "<b>ChromIQ cannot see a USB-to-serial bridge on this computer at the "
        "moment.</b> If nothing of that kind is plugged in, that is exactly "
        "what you would expect and there is nothing to do here.")
    tail = tr(
        "If your CR30 <i>is</i> plugged in and switched on and you are still "
        "reading this, its bridge may not be starting up at all — a cable that "
        "only carries power rather than data will do it, and so will a socket "
        "that has stopped working. Try a different cable and a different "
        "socket first. If that changes nothing, use <b>{button}</b> and "
        "ChromIQ will offer you the driver anyway.").format(
            button=_in_prose(not_listed))
    return ("<br><br>".join([head, explain_bridge, tail]),
            None, not_listed)


def serial_unknown_arch_text() -> str:
    """ChromIQ cannot tell what processor this is, so it will not install.

    `core.ch34x_driver.machine_arch()` returns "" for 32-bit x86, for an
    architecture it does not recognise, and off Windows — and "" means refuse,
    never guess. It is a real state with a real cause, not an error, so it gets
    a real explanation and the route that still works.
    """
    return "<br><br>".join([
        tr("<b>ChromIQ cannot tell what kind of processor this computer has, "
           "so it is not going to install a driver here.</b>"),
        tr("That sounds like a small thing to stop for, and it is not. A driver "
           "package has to match the processor, and the only way to be sure it "
           "does is to read what the package says about itself and compare it "
           "with what this computer actually is. Without the second half of "
           "that comparison there is nothing to check against, and installing "
           "a driver nobody has checked is precisely the failure this window "
           "exists to prevent."),
        tr("You can still do it yourself, and it is not difficult. Open "
           "<b>{url}</b> and download the CH341SER <b>ZIP</b> package — the "
           "ZIP, not the .EXE installer. Unpack it somewhere you will find "
           "again. Then right-click the Start button and choose <b>Device "
           "Manager</b>, find the adapter — it may be under <i>Ports (COM "
           "&amp; LPT)</i>, or under <i>Other devices</i> with a warning mark "
           "beside it — right-click it, choose <b>Update driver</b>, then "
           "<b>Browse my computer for drivers</b>, and point the browse box at "
           "the folder you unpacked. Windows will choose the right part of the "
           "package for itself."
           ).format(url=WCH_PACKAGE_PAGE),
    ])


def serial_install_intro_text(folder: str, arch: str) -> str:
    """What is about to happen, said BEFORE the Windows permission prompt.

    An unexpected security prompt is the one users cancel, and cancelling it is
    indistinguishable from the install failing. So it is announced, in order,
    with the two things ChromIQ cannot promise said out loud.
    """
    return "<br><br>".join([
        tr("<b>Here is exactly what is about to happen, step by step.</b>"),
        tr("<b>1.</b> ChromIQ downloads the driver package published by WCH, "
           "the company that makes the chip, over an encrypted connection.<br>"
           "<b>2.</b> It unpacks the package into a folder of its own, which "
           "stays on your computer afterwards:<br>&nbsp;&nbsp;{folder}<br>"
           "<b>3.</b> It checks what arrived: that the files carry a valid "
           "signature, that the package really does contain support for this "
           "computer's kind of processor ({arch}), and that every file the "
           "installer refers to is actually there.<br>"
           "<b>4.</b> Only if all of that passes does it ask Windows to "
           "install the package.<br>"
           "<b>5.</b> Afterwards it checks whether a COM port has really "
           "appeared, because a driver can install perfectly and still not "
           "attach itself to your instrument."
           ).format(folder=folder, arch=arch),
        tr("<b>Windows will ask your permission at step 4.</b> A prompt with a "
           "blue border will appear, the screen will dim behind it, and it "
           "will ask whether you want to allow changes to your device. That "
           "prompt comes from Windows itself, not from ChromIQ, and it is "
           "expected. Choosing No stops the installation there with nothing "
           "changed."),
        tr("<b>Two things ChromIQ cannot promise, and would rather say so.</b> "
           "WCH publishes no checksum and no fixed link to a particular "
           "version, so there is no way to know in advance which version of "
           "the package will arrive. Every check above is a check on what did "
           "arrive, never a guarantee of what was asked for. And nothing here "
           "removes or replaces a driver — the package is added alongside "
           "whatever Windows already has, so there is nothing to undo "
           "afterwards."),
    ])


def serial_folder_install_intro_text(folder: str, arch: str) -> str:
    """The same announcement, for the package the user fetched themselves.

    **THE FOLDER ROUTE REACHED AN ELEVATED INSTALL IN TWO CLICKS AND SAID
    NOTHING.** `My instrument is not listed…` -> `I already have the folder…`
    -> a folder picker -> `pnputil`, with Windows' own UAC prompt as the first
    and only warning. The download route four screens up says why that is
    wrong, in its own comment: an unexpected security prompt is the one people
    cancel, and a cancelled prompt is indistinguishable from a failure. Picking
    a folder is not consent to elevate; it is consent to be asked.

    It is not `serial_install_intro_text` with a word changed, because that
    text promises things this route cannot: steps 1 and 2 there describe
    ChromIQ downloading and unpacking the package over an encrypted connection.
    Here the files are the user's, ChromIQ did not fetch them, and saying so is
    the whole point.
    """
    return "<br><br>".join([
        tr("<b>Here is exactly what is about to happen, step by step.</b>"),
        tr("<b>1.</b> ChromIQ looks at the folder you chose:<br>"
           "&nbsp;&nbsp;{folder}<br>"
           "<b>2.</b> It checks what is in it: that the files carry a valid "
           "signature, that the package really does contain support for this "
           "computer's kind of processor ({arch}), and that every file the "
           "installer refers to is actually there.<br>"
           "<b>3.</b> Only if all of that passes does it ask Windows to "
           "install the package.<br>"
           "<b>4.</b> Afterwards it checks whether a COM port has really "
           "appeared, because a driver can install perfectly and still not "
           "attach itself to your instrument."
           ).format(folder=folder, arch=arch),
        tr("<b>Windows will ask your permission at step 3.</b> A prompt with a "
           "blue border will appear, the screen will dim behind it, and it "
           "will ask whether you want to allow changes to your device. That "
           "prompt comes from Windows itself, not from ChromIQ, and it is "
           "expected. Choosing No stops the installation there with nothing "
           "changed."),
        tr("<b>Two things ChromIQ cannot promise, and would rather say so.</b> "
           "These files are yours, not ChromIQ's — it did not fetch them and "
           "cannot tell you where they came from, so every check above is a "
           "check on what is in that folder and never a statement about where "
           "it was obtained. And nothing here removes or replaces a driver — "
           "the package is added alongside whatever Windows already has, so "
           "there is nothing to undo afterwards."),
    ])


def serial_manual_route_text(folder: str) -> str:
    """The way to install the very same package by hand.

    Deliberately NOT "use Roll Back Driver". Roll Back is greyed out unless the
    device already had a working driver once, and the person reading this is by
    definition the person whose instrument never had one. Sending them to a
    greyed-out button is worse than saying nothing.
    """
    return tr(
        "The package ChromIQ downloaded and checked is still on your computer, "
        "so you can hand it to Windows yourself:<br>&nbsp;&nbsp;{folder}<br><br>"
        "Right-click the Start button and choose <b>Device Manager</b>. Find "
        "the adapter — it may be under <i>Ports (COM &amp; LPT)</i>, or under "
        "<i>Other devices</i> with a warning mark beside it. Right-click it, "
        "choose <b>Update driver</b>, then <b>Browse my computer for "
        "drivers</b>, and point the browse box at the folder above."
    ).format(folder=folder)


# ---------------------------------------------------------------------------
# Core says WHAT happened; this file says it in words
# ---------------------------------------------------------------------------
#
# **THE PROSE USED TO COME OUT OF `core/ch34x_driver.py` AND BE PRINTED HERE
# VERBATIM.** That one decision produced three faults, all of them visible:
#
# 1. **A window that contradicted itself.** `pnputil` exit 3010 means "accepted,
#    restart to finish". Core said so — in a `(True, "…restart…")` pair — so the
#    flow read the `True`, went on to `verify_bound`, found no COM port (there
#    cannot be one for a driver that is staged and not yet live) and printed
#    core's restart sentence UNDERNEATH the heading *"Everything ChromIQ could
#    check passed, and there is still no COM port."* Two incompatible statements
#    in one window. 3010 now has its own window and its own heading.
# 2. **English inside the German window.** Five German paragraphs and then
#    *"Windows refused the change. This normally means the account does not have
#    permission…"*. A sentence composed in core cannot be translated: it is in no
#    catalogue and there is no key to translate it under.
# 3. **A string match on another module's prose.** `_CANCELLED_PREFIX` compared
#    the first words of core's English to tell "the user pressed No at the UAC
#    prompt" from "the install failed". Rewording core changed which window a
#    user got; translating core would have broken it outright. It is gone, and
#    nothing in this file branches on English text any more.
#
# `core.ch34x_driver` now returns a `DriverResult` — an `Outcome`, a `Reason`,
# and the few values a sentence needs. The outcome picks the heading; the reason
# picks the body; every word of both is `tr()`-ed here.


#: Reasons that have a WINDOW of their own rather than a sentence inside one.
#: `Reason.PORT_APPEARED` is the whole `bound` window, `STILL_NO_PORT` is the
#: `not_bound` window's heading, `CANCELLED_AT_PROMPT` is the `cancelled`
#: window, `REBOOT_TO_FINISH` is the `reboot` window — printing their sentence
#: as well would say the same thing twice, which is how the 3010 window came to
#: contradict itself in the first place. The rest never reach a user at all:
#: they are the intermediate successes of a flow that carries on.
#:
#: `tests/test_usb_driver_dialog.py` asserts that this set plus the sentences
#: below cover `Reason` EXACTLY, so a member added to core with nothing to say
#: fails a test instead of showing the user an empty paragraph.
_REASONS_WITH_THEIR_OWN_WINDOW = frozenset({
    "DOWNLOADED", "UNPACKED", "PACKAGE_READY", "DRIVER_ACCEPTED",
    "REBOOT_TO_FINISH", "PORT_APPEARED", "STILL_NO_PORT",
    "CANCELLED_AT_PROMPT",
})


def serial_reason_text(result) -> str:
    """The one sentence that says WHICH thing happened, in the reader's language.

    *result* is a `core.ch34x_driver.DriverResult`, or anything carrying the
    same `reason` / `code` / `path` / `name` / `count` / `detail` fields. The
    return is "" for a reason that has its own window (see above) and for
    anything unrecognised — never a fallback sentence, because a fallback is how
    a wrong explanation reaches a user quietly.

    `detail` is quoted rather than paraphrased: it holds words ChromIQ did not
    compose — an `OSError`, a Windows error text, or (for `PACKAGE_REJECTED`)
    `PackageVerdict.reason`, which is the one prose surface this refactor did
    not reach. See the note in `_serial_check_and_install`.
    """
    name = getattr(result, "reason", None)
    key = getattr(name, "name", "")
    code = getattr(result, "code", None)
    path = str(getattr(result, "path", "") or "")
    label = str(getattr(result, "name", "") or "")
    count = getattr(result, "count", 0) or 0
    detail = str(getattr(result, "detail", "") or "")
    check_again = _in_prose(_label_check_again())

    if key in _REASONS_WITH_THEIR_OWN_WINDOW:
        return ""

    # --- getting the package ---------------------------------------------
    if key == "STAGING_UNWRITABLE":
        return tr("ChromIQ could not create the folder it wanted to download "
                  "into ({folder}): {error}").format(folder=path, error=detail)
    if key == "TLS_UNTRUSTED":
        return tr("ChromIQ could not confirm it was really talking to WCH's "
                  "website. That normally happens on a company or school "
                  "network that inspects secure connections.")
    if key == "UNREACHABLE":
        return tr("ChromIQ could not reach WCH's website ({error}).").format(
            error=detail)
    if key == "DOWNLOAD_TOO_SLOW":
        return tr("The download was taking too long, so ChromIQ stopped it. "
                  "Please check your internet connection and try again.")
    if key == "DOWNLOAD_TOO_BIG":
        return tr("What the website sent back is far bigger than WCH's driver "
                  "package, so ChromIQ stopped the download instead of saving "
                  "it.")
    if key == "NOT_A_ZIP":
        return tr("The website did not send a .zip file. That usually means a "
                  "sign-in page or a proxy answered instead of WCH.")
    if key == "EMPTY_RESPONSE":
        return tr("The website sent nothing that looks like a .zip file.")
    if key == "SAVE_FAILED":
        return tr("The download could not be saved: {error}").format(
            error=detail)

    # --- what was in the archive -----------------------------------------
    if key == "ARCHIVE_DAMAGED":
        return tr("The downloaded file is damaged — “{name}” inside it is "
                  "corrupt. Please try again.").format(name=label)
    if key == "ARCHIVE_UNREADABLE":
        return tr("The downloaded file is not a readable .zip.")
    if key == "ARCHIVE_TOO_MANY_ENTRIES":
        return tr("That .zip contains {count} items, far more than a driver "
                  "package. ChromIQ did not unpack it.").format(count=count)
    if key == "ARCHIVE_UNSAFE_PATH":
        return tr("That .zip contains an item with an unsafe path (“{name}”). "
                  "ChromIQ did not unpack it.").format(name=label)
    if key == "ARCHIVE_SYMLINK":
        return tr("That .zip contains a symbolic link (“{name}”), which a "
                  "driver package never needs. ChromIQ did not unpack "
                  "it.").format(name=label)
    if key == "ARCHIVE_ESCAPES":
        return tr("That .zip tries to write outside the folder ChromIQ chose "
                  "(“{name}”). It was not unpacked.").format(name=label)
    if key == "ARCHIVE_TOO_BIG":
        return tr("That .zip unpacks to far more than a driver package. "
                  "ChromIQ did not unpack it.")
    if key == "ARCHIVE_EMPTY":
        return tr("That .zip is empty.")
    if key == "UNPACK_FAILED":
        return tr("The download could not be unpacked: {error}").format(
            error=detail)

    # --- refused before anything was elevated -----------------------------
    if key == "NOT_WINDOWS":
        return tr("Drivers can only be installed on Windows.")
    if key == "PATH_HAS_QUOTE":
        return tr("That folder's name contains a quotation mark, which "
                  "Windows' driver installer cannot be given safely. Please "
                  "move the driver folder somewhere with a simpler name and "
                  "try again.")
    if key == "INF_MISSING":
        return tr("ChromIQ cannot find “{path}” any more.").format(path=path)
    if key == "PACKAGE_REJECTED":
        return tr("ChromIQ re-checked the driver package immediately before "
                  "installing it and no longer trusts it: {detail}").format(
                      detail=detail)
    if key == "INF_MISMATCH":
        return tr("ChromIQ re-checked the driver package immediately before "
                  "installing it, and the file it approved is not the one it "
                  "was asked to install.")
    if key == "NO_PNPUTIL":
        return tr("Windows' driver installer (pnputil.exe) is not on this "
                  "computer, so ChromIQ cannot install the driver.")

    # --- the elevation itself ---------------------------------------------
    if key == "ELEVATION_FAILED":
        return tr("Windows could not start its driver installer (error "
                  "{code}).").format(code=code)
    if key == "ELEVATION_REFUSED":
        return tr("Windows refused to ask for your permission at all. On a "
                  "managed computer that usually means an administrator has "
                  "switched that prompt off, so please ask whoever looks after "
                  "this computer to install the driver.")
    if key == "STILL_RUNNING":
        return tr("Windows' driver installer is still working after {seconds} "
                  "seconds. ChromIQ has stopped waiting, but it has "
                  "<b>not</b> stopped the installation — nothing was undone. "
                  "Give it a moment, then use <b>{button}</b>.").format(
                      seconds=count, button=check_again)
    if key == "LOST_TRACK":
        return tr("ChromIQ lost track of Windows' driver installer, so it "
                  "cannot say what happened. Use <b>{button}</b> to find "
                  "out.").format(button=check_again)

    # --- what pnputil answered --------------------------------------------
    if key == "NOTHING_TO_APPLY":
        return tr("Windows took the driver package but found no device to use "
                  "it on. If the instrument is plugged in, unplug it, wait a "
                  "few seconds and plug it back in.")
    if key == "NO_PERMISSION":
        return tr("Windows refused the change. That normally means this "
                  "account may not install drivers, or a company policy "
                  "forbids it.")
    if key == "PACKAGE_UNREADABLE":
        return tr("Windows could not read the driver package.")
    if key == "PACKAGE_INVALID":
        return tr("Windows rejected the driver package as invalid.")
    if key == "UNKNOWN_EXIT":
        return tr("Windows' driver installer stopped with an error (code "
                  "{code}).").format(code=code)

    # --- looking for the COM port afterwards ------------------------------
    if key == "UNPLUGGED_MID_FLOW":
        return tr("The adapter was unplugged while ChromIQ was working, so "
                  "there is nothing to look at. Plug it back in and use "
                  "<b>{button}</b>.").format(button=check_again)
    if key == "NOTHING_TO_CHECK":
        return tr("Every USB-to-serial adapter ChromIQ can see already had a "
                  "COM port before this started ({ports}), so there is no "
                  "change for ChromIQ to point at.").format(ports=label)
    if key == "NOTHING_ATTACHED":
        return tr("ChromIQ cannot see any USB-to-serial adapter at all, so "
                  "there is nothing to look at. Plug the instrument in and use "
                  "<b>{button}</b>.").format(button=check_again)

    return ""


def serial_outcome_text(*, stage: str, detail: str = "", folder: str = "",
                        ports: str = "") -> "tuple[str, bool]":
    """What the attempt came to, and whether to offer the folder route again.

    *stage* is one of ``bound``, ``reboot``, ``not_bound``, ``cannot_tell``,
    ``nothing_applied``, ``install_failed``, ``cancelled``,
    ``package_rejected``, ``download_failed`` — and it is chosen from
    ``DriverResult.outcome``, never from what a sentence happens to say.
    *detail* is `serial_reason_text(result)`: one already-translated sentence,
    or "" when the stage's own heading is that sentence.
    """
    if stage == "bound":
        return ("<br><br>".join([
            tr("<b>It worked.</b> Windows installed the driver, and a COM port "
               "has appeared for the adapter: {ports}."
               ).format(ports=ports),
            tr("That last part is the check that matters, and it is the one "
               "that was missing before. A driver can install perfectly and "
               "still fail to attach itself to the hardware, so ChromIQ does "
               "not take the installer's word for it — it looks for the port "
               "afterwards. The port is there."),
            tr("If the instrument on that port is your CR30, you can close "
               "this window and measure. Choose the CR30 in the Measure tab "
               "and it will find the port on its own."),
        ]), False)

    if stage == "reboot":
        # **3010 GETS ITS OWN WINDOW, AND THAT IS THE WHOLE POINT.** It used to
        # land in `not_bound` below — because core answered "restart required"
        # as a TRUTHY (bool, str) pair, the flow read the bool, went on to look
        # for a COM port that cannot exist yet, and printed core's sentence
        # about restarting underneath the heading "Everything ChromIQ could
        # check passed, and there is still no COM port." The user was told two
        # incompatible things in one window and given three pieces of advice,
        # none of which was the one that works.
        return ("<br><br>".join([
            tr("<b>Windows has accepted the driver and needs a restart to "
               "finish switching it on.</b>"),
            tr("That is an ordinary answer from Windows, not a fault. The "
               "driver is on the computer and the package was checked and "
               "accepted — but until the computer restarts, Windows will not "
               "finish attaching it, so no COM port appears and ChromIQ still "
               "cannot reach the instrument."),
            # NOT "come back to THIS window and use Check again": this window
            # has one button and it says OK. `Check again` lives on the driver
            # helper behind it, which is reached by opening `Instrument
            # drivers…` in Preferences — so the sentence names BOTH controls,
            # from their own keys. Naming a button that is not on the screen is
            # the fault `3c3ba01b` fixed, and it nearly shipped again here.
            tr("<b>Restart the computer, then plug the instrument back in.</b> "
               "Then open <b>{opener}</b> in Preferences again and use "
               "<b>{button}</b>: ChromIQ will look for the COM port and tell "
               "you whether it is there.").format(
                   opener=_in_prose(tr("Instrument drivers…")),
                   button=_in_prose(_label_check_again())),
            tr("Nothing was removed or replaced, so there is nothing to undo — "
               "whether you restart now or later."),
        ]), False)

    if stage == "cannot_tell":
        # Windows accepted the driver and there was nothing for ChromIQ to
        # judge: the adapter was unplugged mid-flow, or nothing was unbound to
        # begin with. Saying "everything passed and there is still no COM port"
        # about that would be a second self-contradicting window.
        return ("<br><br>".join([x for x in [
            tr("<b>ChromIQ cannot tell you whether that worked.</b>"),
            detail,
            tr("Windows accepted the driver, and nothing on your computer was "
               "removed or replaced. Plug the instrument in, then use "
               "<b>{button}</b> — ChromIQ will look for its COM port and say "
               "what it finds.").format(button=_in_prose(_label_check_again())),
        ] if x]), False)

    if stage == "nothing_applied":
        # pnputil 259: the package went into the driver store and Windows found
        # no device to apply it to. "Windows did not install the package" would
        # be wrong — it did — and "there is still no COM port" would be the
        # 3010 mistake again.
        return ("<br><br>".join([x for x in [
            tr("<b>Windows added the driver package but did not attach it to "
               "anything.</b>"),
            detail,
            tr("Nothing on your computer was changed."),
            serial_manual_route_text(folder),
        ] if x]), False)

    if stage == "not_bound":
        # `detail` is whatever ELSE ChromIQ learned. It is usually "" now: the
        # cases that had something specific to say — a restart is needed, the
        # adapter was unplugged, there was nothing to judge — are their own
        # windows above, and repeating this window's heading in its own body is
        # what the 3010 window did.
        return ("<br><br>".join([x for x in [
            tr("<b>Everything ChromIQ could check passed, and there is still "
               "no COM port.</b>"),
            detail,
            tr("This is what was done, and every step of it succeeded: the "
               "package was downloaded and unpacked; its signature was "
               "verified; it was confirmed to contain support for this "
               "computer's kind of processor; and Windows accepted it and "
               "reported the installation as finished. Then ChromIQ looked for "
               "a COM port for the adapter, and there is none. So the driver "
               "is on the machine, and Windows has simply not attached it to "
               "your instrument."),
            tr("<b>Three things are worth trying, in this order.</b>"),
            tr("<b>1. Unplug the instrument, wait a few seconds, and plug it "
               "back in.</b> Windows decides which driver to attach at the "
               "moment a device arrives, and a device that was already sitting "
               "there while the driver was being installed will often keep its "
               "old answer until it is asked again. Then use "
               "<b>{button}</b>.").format(
                   button=_in_prose(_label_check_again())),
            tr("<b>2. Point Windows at the folder by hand.</b>") + "<br>"
            + serial_manual_route_text(folder),
            tr("<b>3. If Device Manager shows no such adapter at all</b>, the "
               "trouble is before the driver: a cable that carries power but "
               "not data, a socket that has stopped working, or the instrument "
               "being switched off. Try a different cable and a different "
               "socket."),
            tr("Nothing has been removed or replaced, so there is nothing to "
               "undo. Whatever your computer had before, it still has."),
            # THE DEAD END, NAMED SO NOBODY CHASES IT. Device Manager's Roll
            # Back Driver is greyed out unless the device already had a working
            # driver once — and the person reading this is by definition the
            # person whose instrument never had one. This sentence used to live
            # in `core.ch34x_driver.verify_bound`'s prose, which is why it is
            # here now: it is a thing to SAY, and saying things is this file's
            # job. `tests/test_ch34x_driver.py` asks this window for it.
            tr("Device Manager's <b>Roll Back Driver</b> will not help here — "
               "it is greyed out for a device that never had a driver to roll "
               "back to."),
        ] if x]), False)

    if stage == "install_failed":
        return ("<br><br>".join([
            tr("<b>Windows did not install the package.</b>"),
            detail,
            tr("Nothing on your computer was changed."),
            serial_manual_route_text(folder),
        ]), False)

    if stage == "cancelled":
        return ("<br><br>".join([
            tr("<b>The installation was stopped at the Windows permission "
               "prompt.</b> Nothing was installed and nothing on your computer "
               "was changed — which is exactly what choosing No there is "
               "supposed to do."),
            tr("The package ChromIQ downloaded is still here, so starting "
               "again costs nothing but the click:<br>&nbsp;&nbsp;{folder}"
               ).format(folder=folder),
        ]), False)

    if stage == "package_rejected":
        return ("<br><br>".join([
            tr("<b>ChromIQ will not install that package.</b>"),
            detail,
            tr("Nothing has been installed and nothing on your computer has "
               "changed. This check is the entire point of the exercise: a "
               "package that does not contain support for this computer's kind "
               "of processor installs without a single complaint and then "
               "simply never works, and that silent failure is what this "
               "window exists to prevent."),
            tr("If you chose the folder yourself, two things are worth "
               "checking. Make sure you picked the folder that actually holds "
               "the driver files rather than the folder above it. And make "
               "sure it is a recent version — support for ARM-based computers "
               "only appears in the newer releases, so an old copy downloaded "
               "years ago cannot work here however healthy it looks."),
        ]), True)

    return ("<br><br>".join([
        tr("<b>ChromIQ could not get a usable driver package.</b>"),
        detail,
        tr("This happens for ordinary reasons: no internet connection at the "
           "moment, a company network that inspects encrypted traffic, or the "
           "manufacturer's website being down or rearranged. Nothing was "
           "installed and nothing on your computer was changed."),
        tr("You can also fetch it yourself and hand it over. Open "
           "<b>{url}</b>, download the CH341SER <b>ZIP</b> package — the ZIP, "
           "not the .EXE installer, which contains an older version that "
           "cannot work on ARM-based computers — unpack it anywhere you like, "
           "and then use <b>{button}</b>. ChromIQ runs "
           "exactly the same checks on your copy as it would on its own."
           ).format(url=WCH_PACKAGE_PAGE,
                    button=_in_prose(_label_have_folder())),
    ]), True)


# ---------------------------------------------------------------------------
# Not while a measurement is running
# ---------------------------------------------------------------------------
#
# Preferences itself stays open during a measurement, and that is deliberate
# policy (`ui/main_window.py:1150-1155`) which this does not overturn. Only the
# driver helper is blocked, because only the driver helper can end the
# measurement: installing a driver restarts the device stack, and the open COM
# handle goes with it.
#
# The signal is `core.instrument_lease.holder()`, NOT `ArgyllRunner.is_running`.
# That module exists precisely because process state is blind to a CR30 session
# that spawns no process (see its docstring). The other two are ORed in because
# they are cheap and they cover the ArgyllCMS instruments, which the lease
# deliberately does not claim.

def measurement_in_progress(parent=None) -> "str | None":
    """WHICH HOLDER has the instrument, or None when nothing is running.

    Returns the lease's own IDENTIFIER — `MEASURE_TAB` / `SPOT_TOOL`, the
    constants `core/instrument_lease.py` documents as identifiers — and not the
    translated label. The label is a noun phrase, and a noun phrase cannot be
    dropped into a sentence in a language that inflects; see
    `measurement_block_text` below, which is why this changed.
    """
    try:
        from core import instrument_lease
        held = instrument_lease.holder()
        if held is not None:
            return held
    except Exception:   # noqa: BLE001 — a guard must never be the thing that fails
        log.warning("could not read the instrument lease", exc_info=True)

    win = parent
    seen = 0
    while win is not None and seen < 20:
        if getattr(win, "_measuring", False):
            from core.instrument_lease import MEASURE_TAB
            return MEASURE_TAB
        win = win.parent() if hasattr(win, "parent") else None
        seen += 1
    return None


# A PREPOSITION GLUED TO A TRANSLATED NOUN IS NOT A SENTENCE IN HALF OF THESE
# LANGUAGES, AND NO TEST WE HAVE COULD SEE IT.
#
# This paragraph used to read "…from {where}." with `where_label()`'s noun
# phrase formatted into it. English and German survive that — German only
# because both labels were hand-inflected into the dative to fit — and four
# languages do not. Rendered from the shipped catalogues, before this change:
#
#     it   "da la scheda Misura"           -> must contract to "dalla scheda"
#     pt   "a partir de o separador Medir" -> must contract to "a partir do"
#     pl   "z karcie Pomiar"               -> needs the genitive "z karty"
#     ru   "из вкладке «Измерение»"        -> needs the genitive "из вкладки"
#
# `tests/test_i18n.py` cannot see any of it: the key is present, translated, and
# its placeholder matches. `scripts/i18n_extract.py` cannot either — the broken
# sentences exist NOWHERE as literals, they are assembled at runtime, so no
# translator was ever shown one. It took somebody rendering the SPOT_TOOL branch
# in Italian to find it.
#
# Hand-inflecting the label was the fix German got (8d5b8430) and it does not
# generalise: it cannot survive two sentences wanting two cases (this one and
# `M_INSTRUMENT_BUSY`'s "in {where}"), and Polish and Russian would need a
# different form of the same label in each. So the WHOLE SENTENCE is the
# translatable unit now — one per holder, complete, with nothing formatted into
# it. Every language writes its own preposition, its own article and its own
# case, and a translator reads a finished sentence instead of a fragment.
#
# It is also its own paragraph rather than glued to the next one with a space:
# ja and zh join sentences with 。and no space, so even joining two translated
# sentences is a decision the code must not make for them.

def _read_right_now_sentence(holder: "str | None") -> str:
    """One WHOLE sentence naming where the instrument is being read.

    *holder* is a `core.instrument_lease` IDENTIFIER, not a label — and the
    sentence is picked, never assembled, which is the entire point of it.
    """
    from core.instrument_lease import BUTTON_TRY, MEASURE_TAB, SPOT_TOOL
    if holder == BUTTON_TRY:
        return tr("Your instrument is being used right now by “Try it” in "
                  "Preferences ▸ Measurement, to watch its button.")
    if holder == MEASURE_TAB:
        return tr("Your instrument is being read right now, from the Measure "
                  "tab.")
    if holder == SPOT_TOOL:
        return tr("Your instrument is being read right now, from the "
                  "Tools ▸ Read single patches window.")
    # Nothing reaches this today — the lease is only ever taken with one of the
    # two constants above — but a guard must have an answer for every input it
    # can be handed, and "somewhere else in ChromIQ" is true of all of them.
    log.warning("the instrument lease is held by an unknown holder: %r", holder)
    return tr("Your instrument is being read right now, in another part of "
              "ChromIQ.")


def measurement_block_text(holder: "str | None") -> str:
    """Why the driver helper will not open right now.

    *holder* is the identifier `measurement_in_progress()` returns.
    """
    return "<br><br>".join([
        tr("<b>Not while a measurement is running.</b>"),
        _read_right_now_sentence(holder),
        tr("Installing a driver restarts the connection Windows holds to the "
           "instrument, and doing that in the middle of a reading would cut "
           "it off: the patches measured so far would be lost, and the "
           "instrument would very likely need unplugging and plugging back in "
           "before it could be used again."),
        tr("Let the measurement finish, or stop it, and this window will open "
           "normally. Everything else in Preferences stays available in the "
           "meantime — it is only the driver helper that is held back."),
    ])



#: BETA 17 (#182): the misread tests in ONE TABLE (Knut 6082015002, layout
#: approved in 6084176226, the k56 mock-up "prefs_measurement_A_table"):
#: the chart types as columns, the tests as bold rows with their switch left
#: of the name, each parameter on a row of its own with a box per chart type,
#: the same-reading tolerance in one merged box, and the help icons in the
#: last column. The names are Knut's ("Names for the tests, limits, chart
#: types are all good", 6082015002). The one-sentence descriptions are the
#: names' tooltips (6084176226; the k57 drafts, the neighbour check's and
#: the neighbour limit's adjusted to the colour-neighbour radius, 6085694445).
MISREAD_TABLE_TEST = "Test"
PATCH_ERROR_LIMIT_NAME = "Patch error limit"
STRIP_TEST_NAME = "Strip test"
NEIGHBOUR_CHECK_NAME = "Neighbour check"
NEIGHBOUR_LIMIT_NAME = "Neighbour limit"
NEIGHBOUR_RADIUS_NAME = "Colour-neighbour radius"
SAME_READING_NAME = "Same-reading tolerance"
SAME_FOR_ALL_KINDS = "the same for all chart types"
MISREAD_UNITS_NOTE = ("All values are ΔE*ab (CIE76, L*a*b* D50), the colour "
                      "difference the patch cards show.")
PATCH_ERROR_LIMIT_TIP = ("The largest ΔE*ab a patch may be from its expected "
                         "colour before it is outlined red.")
STRIP_TEST_TIP = ("A patch past the patch error limit is outlined red only if "
                  "it also stands out from the other patches of its own "
                  "strip.")
NEIGHBOUR_CHECK_TIP = ("Each patch is compared with the 2 to 4 read patches "
                       "nearest to it in expected colour within the "
                       "colour-neighbour radius, and outlined red if it is "
                       "clearly further from its expected colour than they "
                       "are.")
NEIGHBOUR_LIMIT_TIP = ("How many ΔE*ab further from its expected colour than "
                       "the median of its 2 to 4 nearest patches a patch may "
                       "be.")
NEIGHBOUR_RADIUS_TIP = ("The largest ΔE*ab between two expected colours for "
                        "the two patches to be compared.")
SAME_READING_TIP = ("The largest ΔE*ab between two readings of one patch for "
                    "a re-read to count as the same colour.")
#: Every threshold of the table is compared at two decimals, as the cards
#: show the values, and only a value ABOVE a limit is flagged (Knut, #182
#: 6094941512: "errors shall happen if ABOVE the threshold"; 6102031563:
#: "rounding to two decimals ... a 5.01 value is triggered on a 5.00
#: threshold"); ``workflow.misread_settings.above``.
TWO_DECIMALS_HELP = (
    "**How the numbers are compared:** at two decimals, as the patch cards "
    "show them. A patch is outlined only when its value is above the limit: "
    "with a limit of 5.00, a difference of 5.00 is fine and 5.01 is not. A "
    "radius or a tolerance includes its own value. The arrows change a value "
    "by 0.50; you can also type one, such as 4.35.")
#: The table's column headings (``workflow.misread_settings.KIND_NAMES``).
KIND_ESTIMATED_NAME = "Profiling charts with estimated colours"
KIND_ACCURATE_NAME = "Profiling charts made with a pre-conditioning profile"
KIND_VERIFICATION_NAME = "Verification charts"
KIND_CALIBRATION_NAME = "Calibration charts"

#: The help of the Patch error limit's row. Its paragraphs: the intro, what
#: the limit is for (LIMITS_PURPOSE_HELP), patch by patch, red and yellow,
#: green, when the outlines are worked out, and the defaults.
PATCH_ERROR_LIMIT_DEFAULT = (
    "**Default:** ΔE*ab 92 on profiling charts with estimated colours, 20 on "
    "profiling charts made with a pre-conditioning profile, 5 on "
    "verification charts and 92 on calibration charts")
RED_AND_YELLOW_HELP = (
    "**When red turns yellow.** ChromIQ decides this by itself from what you "
    "read. Any one of these shows that the difference is real, and not a "
    "misread:\n"
    "• A second reading of the patch gives the same colour (within the "
    "same-reading tolerance).\n"
    "• Similar patches are off in the same way. These are patches of its "
    "colour range, read in other strips, with expected colours within the "
    "colour-neighbour radius and errors that agree within the same-reading "
    "tolerance.\n"
    "• Three patches of its colour range are already confirmed, and this "
    "patch is off in the same way as one of them, as much or more. It must "
    "not stand out from its strip much more than that one did. A colour range "
    "is a group of similar colours: greys of similar lightness, or other "
    "colours of similar hue.\n\n"
    "Which patches were confirmed is kept with the measurement.")

#: The help of the Strip test's row. The paragraph on verification charts is
#: the one Knut approved in #182 6085694445 ("Yes", to question 3 of
#: 6085123026), without its internal reference line, which he asked to go.
STRIP_TEST_HELP = (
    "**What it does:** while you read strips, ChromIQ also compares every "
    "patch with the other patches of its own strip. A patch past the patch "
    "error limit gets a red outline only if it stands out from its strip as "
    "well. A real misread does, for example a smudge or a swipe that slipped "
    "onto the next strip. Strong colours that are simply hard to print do not.\n\n"
    "**If unsure:** leave it as it is.\n\n"
    "**Off:** every patch past the patch error limit is outlined. Switching "
    "the strip test off never removes a red outline; it can only add some.\n\n"
    "**What it does not do:** it is not the neighbour check, which compares a "
    "patch with the patches nearest to it in colour. Reading patch by patch "
    "there is no strip to compare with, so there only the patch error limit "
    "counts.")
STRIP_TEST_VERIFICATION_HELP = (
    "**Strip test on verification charts (off by default)**\n\n"
    "On some printers, above all laser printers, a whole strip can be a "
    "little off, because the toner changes across the page. The limit for "
    "verification charts is low (5), so many patches are then outlined red "
    "although nothing was misread. With the strip test on, only a patch that "
    "stands out from its own strip is outlined.\n\n"
    "**When to switch it on:** if your verification charts show many red "
    "patches that a second reading does not clear. On an inkjet printer it "
    "made no difference that we could measure, so leave it off there.\n\n"
    "**What it costs:** a small misread can hide in a strip that is off as a "
    "whole. We measured four sheets from a laser printer. The red outlines on "
    "patches that were read well fell from 70, 80, 74 and 29 to 38, 36, 34 "
    "and 10, about half. Of small real misreads (ΔE*ab 3 to 8), 40 to 80 % "
    "were still outlined, instead of 60 to 80 %. A strip read wrongly as a "
    "whole is still found, because the neighbour check catches it.\n\n"
    "**How it decides:** it looks at the middle half of the colour errors in "
    "the strip. A patch stands out when its error lies above that half by "
    "more than one and a half times the half's own width (Tukey's fence).")
STRIP_TEST_DEFAULT = ("**Default:** on, except on verification charts, where "
                      "it is off")

#: The help of the Neighbour check's row: Knut's four steps (#182
#: 6071673457, adopted in 6078174421), the neighbours from any strip within
#: the colour-neighbour radius (6078174421, 6085694445), the values by
#: chart type, and his tip for laser printers (6078174421).
NEIGHBOUR_CHECK_HELP = (
    "**What it does:** it finds misreads that the patch error limit misses. "
    "Patches of nearly the same colour should be about equally far from their "
    "expected colours. So ChromIQ compares every patch with the 2 to 4 read "
    "patches nearest to it in expected colour, from any strip. If it is "
    "clearly further off than they are, it gets a red outline, even below the "
    "patch error limit.\n\n"
    "**If unsure:** leave it on, with the values as they are.\n\n"
    "**Patch colours and states:**\n"
    "• **Red:** probably a misread. Read the patch again.\n"
    "• **Yellow:** the difference is real. Keep it.\n"
    "• **Green:** a second reading that fits has replaced the misread. If a "
    "later reading is a misread again, the patch turns red again.\n\n"
    "**Neighbour limit:** how much further from its expected colour than its "
    "neighbours a patch may be. A lower value finds smaller misreads, but "
    "also outlines more patches that were read well.\n\n"
    "**Colour-neighbour radius:** how far apart two expected colours may be "
    "for the two patches to be compared. A wider radius judges more patches "
    "on a small chart. On profiling charts with estimated colours it also "
    "outlines more patches that were read well.\n\n"
    "**By chart type** (neighbour limit / colour-neighbour radius, ΔE*ab):\n"
    "• Profiling charts with estimated colours: 10 / 15\n"
    "• Profiling charts made with a pre-conditioning profile: 5 / 30\n"
    "• Verification charts: 3 / 30\n"
    "• Calibration charts: 10 / 30\n\n"
    "**On a laser printer,** a neighbour limit of 7 to 15 on verification "
    "charts may suit better, depending on the printer.\n\n"
    "**How it is worked out:**\n"
    "1. ChromIQ takes the error of each of the 2 to 4 neighbours, the ΔE*ab "
    "between its reading and its expected colour;\n"
    "2. it finds the middle value of these errors, the median;\n"
    "3. it takes the patch's own error, the same way;\n"
    "4. when its own error minus that median is more than the neighbour "
    "limit, the patch gets a red outline.\n\n"
    "The patch card shows the number from step 4, for example “This patch is "
    "ΔE 6.2 further from its expected colour than the 4 patches nearest in "
    "colour (median).”\n\n"
    "**What it needs:** at least 2 read patches within the colour-neighbour "
    "radius. A patch with fewer is not judged. On a small chart, and early in "
    "a measurement, that can be many of them.\n\n"
    "**When:** after each strip you read (patch by patch: after each patch), "
    "and when you open a measurement. So a patch can turn red later, when "
    "patches near it in colour are read.\n\n"
    "**When red turns yellow:** either of these is enough.\n"
    "• A second reading gives the same colour (within the same-reading "
    "tolerance).\n"
    "• Similar patches of its colour range, read in other strips, are off in "
    "the same way, and the neighbour check outlines them too. Their expected "
    "colours must lie within the colour-neighbour radius, and their errors "
    "must agree within the same-reading tolerance.\n\n"
    "A learned colour range, which can turn a patch past the patch error "
    "limit yellow, does not count for this check.\n\n"
    "**Off:** every red outline of the neighbour check goes at once, also "
    "during a measurement. Switched on again, they come back. Which patches "
    "you confirmed (yellow) or corrected (green) is kept.")
#: 4.3.126 (UMM 10.6b): why the check's numbers can differ from the card's ΔE.
NEIGHBOUR_CHECK_VALUES_HELP = (
    "**On charts with estimated colours,** the estimates are made for "
    "daylight (D65), and readings for the standard light of print (D50). "
    "For the patch card, the patch error limit and the strip test ChromIQ "
    "converts the estimates first. The neighbour check keeps the chart's "
    "original values, because its limits were worked out with them. So the "
    "numbers in its sentence on the card can differ from the ΔE*ab above "
    "it.")
#: Knut, #182 6103148331: what the user sees as the outlines settle, good
#: practice, and how to use the limits, in the neighbour check's help.
NEIGHBOUR_CHECK_SETTLE_HELP = (
    "**While you measure, outlines can come and go.** A patch read early is "
    "compared with the few patches near it in colour that are read by then. "
    "As more of them are read, its red outline can appear later, or go away "
    "without a second reading.\n\n"
    "**Good practice:** measure the whole chart first, then read again the "
    "patches that are still outlined. Turn on “Show patch values on hover” "
    "and point at a patch: its card says why it is outlined.\n\n"
    "**Too many outlines?** Raise the neighbour limit or the patch error "
    "limit for that chart type. The outlines follow when you press OK.\n\n"
    "**To find patches on purpose,** lower them instead. For example, when a "
    "verification's Measurement Report fails on “Maximum ΔE00, all patches”, "
    "lower them for verification charts until the patches behind that maximum "
    "are outlined. Read these again, and set the limits back.")
NEIGHBOUR_CHECK_DEFAULT = (
    "**Default:** on, on every chart type; neighbour limit 10 / 5 / 3 / 10 "
    "and colour-neighbour radius 15 / 30 / 30 / 30 (profiling charts with "
    "estimated colours / made with a pre-conditioning profile / "
    "verification charts / calibration charts)")

#: The help of the Same-reading tolerance's row.
SAME_READING_HELP = (
    "**What it is:** how far two readings of one patch may be apart (ΔE*ab) "
    "and still count as the same colour. There is one value for every chart "
    "type.\n\n"
    "**If unsure:** leave it at 3.\n\n"
    "**What it decides** when you read a red patch again:\n"
    "• **The two readings agree within the tolerance:** the patch turns "
    "yellow. The difference is real, not a misread.\n"
    "• **They do not agree, and the new one is no longer outlined:** it turns "
    "green. The misread was corrected.\n"
    "• **They do not agree, and the new one is still past the patch error "
    "limit:** it stays red. Read it once more to see which value is right.\n\n"
    "**Lower:** the readings must match more closely before a patch turns "
    "yellow. **Higher:** readings that differ more count as the same.\n\n"
    "**Default:** ΔE*ab 3")


#: WHAT THE PATCH ERROR LIMIT IS FOR (Knut, #182 5983733592, after
#: 5983725218): the red outline catches misreads; yellow, not red, answers a
#: colour the printer cannot reach. One paragraph, the same in Preferences ▸
#: Measurement and in the Measure tab's hover help (one translation; a test
#: keeps them equal). Beta 17: the values of the four chart types, and the
#: tests named by their names.
LIMITS_PURPOSE_HELP = (
    "**What the patch error limit is for:** the red outline is there to catch "
    "misreads while you measure, so that you read the patch again at once. It "
    "is not a mark for colours your printer cannot print: when a second "
    "reading gives the same colour, or similar patches agree, the outline "
    "turns yellow.\n\n"
    "How far a good reading may be from the expected colour depends on the "
    "chart. So each chart type has its own limit (ΔE*ab):\n"
    "• Profiling charts with estimated colours, default 92: the expected "
    "colours are only a rough estimate by ArgyllCMS, and even a good patch "
    "can be 30 to 50 off. The limit is as strict as in ArgyllCMS's own "
    "chartread and catches only gross misreads; the strip test and the "
    "neighbour check find most of the others.\n"
    "• Profiling charts made with a pre-conditioning profile, default 20: the "
    "expected colours are close to what your printer really prints.\n"
    "• Verification charts, default 5: for a sheet that ChromIQ itself "
    "printed, as long as the profile has not changed since. Its expected "
    "colours come from the profile itself, and are the closest of all. Any "
    "other verification chart gets one of the two limits for profiling "
    "charts.\n"
    "• Calibration charts, default 92: their expected colours are an estimate "
    "by ArgyllCMS too.\n\n"
    "ChromIQ sees by itself which kind of chart you measure and takes the "
    "right limit.")

#: THE GREEN OUTLINE (Knut, #182 5984277558, "Ok" to 5984237879): a misread
#: a re-read corrected. One paragraph, the same in Preferences ▸ Measurement
#: and in the Measure tab's overlay and hover help (one translation; a test
#: keeps the copies equal).
GREEN_OUTLINE_HELP = (
    "A green outline marks a misread that was corrected: the patch was "
    "outlined red (by the limit or by the neighbour check), and reading it "
    "again gave a colour that fits. The new reading replaces the misread, "
    "so there is nothing more to do. Green is kept with the measurement and "
    "shown again when you open it; it ends when the patch is read once more "
    "and the new reading is outlined again.")


class ContentHeightScrollArea(QScrollArea):
    """A QScrollArea that asks for the height its content actually wants.

    **THIS EXISTS BECAUSE THE SCROLL AREA ADDED TO STOP TRUNCATION BECAME THE
    TRUNCATION.** `QScrollArea::sizeHint()` returns the inner widget's hint
    `boundedTo(QSize(36 * h, 24 * h))` with `h = fontMetrics().height()`. On
    this project's Windows machine `h = 16`, so a scroll area reports **384 px
    tall whatever it holds** — and `SettingsDialog._fit_to_screen` then pinned
    that with `resize()`. Measured 2026-08-30, German, the worst natural case:
    the driver helper opened **620 x 480 on a 1032 px screen** with 774 px of
    content, 390 px of it hidden, `Treiber holen…` — the button the window
    exists to offer — **303 px below the bottom edge**, and nothing on screen to
    say it was there. The committed evidence gallery contains a photograph of
    it.

    So `sizeHint()` reports the real content height instead. The height of
    wrapped prose depends on the width it is wrapped at, and a scroll area is
    asked for its hint long before anybody has decided how wide the window will
    be — so `_fit_to_screen` settles the width first and tells the area what it
    will get, through `assume_width()`.

    **`heightForWidth()` IS DELIBERATELY NOT OVERRIDDEN, and that is not an
    oversight.** It is the more Qt-ish mechanism and it was tried first: a
    QScrollArea whose `hasHeightForWidth()` is true makes the window IGNORE ITS
    OWN `maximumHeight()`. Measured on the real screen, `maximumHeight() = 928`,
    `minimumHeight() = 140`, and the shown window **2000 px tall on a 1032 px
    display** — the defect this class exists to kill, wearing the opposite
    sign. `sizeHint()` alone does not do that: same content, same window,
    928 px, scrollbar carrying the rest.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._assumed_width = 0

    def _bar_reserve(self) -> int:
        """The vertical scrollbar's width, unless it can never be shown."""
        bar = self.verticalScrollBar()
        if (bar is None or self.verticalScrollBarPolicy()
                == Qt.ScrollBarPolicy.ScrollBarAlwaysOff):
            return 0
        return bar.sizeHint().width()

    def assume_width(self, width: int) -> None:
        """Say how wide this area is about to be, before anything is shown."""
        self._assumed_width = max(0, int(width))
        self.updateGeometry()

    # ---- geometry --------------------------------------------------------
    def _content_height(self, width: int) -> int:
        """How tall the inner widget is when wrapped into *width*, or -1."""
        inner = self.widget()
        if inner is None:
            return -1
        # THE SCROLLBAR'S OWN WIDTH IS RESERVED EVEN WHEN IT WILL NOT APPEAR,
        # because the answer changes the question: content that comes out one
        # line taller than the viewport raises a vertical scrollbar, the bar
        # takes 14 px of width, the text re-wraps TALLER STILL, and a window
        # worked out to fit exactly ends up 14 px short with a scrollbar nobody
        # needed. Measured, on a marginal fit. Answering at the narrower width
        # costs at most one line of height — invisible, because
        # `setWidgetResizable(True)` stretches the inner widget to the viewport
        # — and it cannot ever be short.
        inner_w = max(1, width - 2 * self.frameWidth() - self._bar_reserve())
        height = inner.heightForWidth(inner_w) if inner.hasHeightForWidth() else -1
        if height <= 0:
            height = inner.sizeHint().height()
        if height <= 0:
            return -1
        extra = 2 * self.frameWidth()
        # A horizontal scrollbar eats height, and it appears exactly when the
        # content cannot be narrowed to fit — a folder path the user picked.
        bar = self.horizontalScrollBar()
        if (bar is not None
                and self.horizontalScrollBarPolicy()
                != Qt.ScrollBarPolicy.ScrollBarAlwaysOff
                and inner.minimumSizeHint().width() > inner_w):
            extra += bar.sizeHint().height()
        return height + extra

    def sizeHint(self) -> QSize:   # noqa: N802 — Qt's spelling
        base = super().sizeHint()
        width = self._assumed_width or base.width()
        height = self._content_height(width)
        return QSize(base.width(), max(base.height(), height))




#: #202 (Knut, 5943245399): the Preferences ▸ Measurement rows whose three
#: fields are shown but cannot be changed. Neither instrument reads a strip, so
#: there is no swipe to time and nothing on the row is ever used.
PACE_LOCKED_ROWS = ("spectroscan", "cr30")


def pace_locked_reason(key: str) -> str:
    """Why a locked pace row cannot be changed: the tooltip on its fields."""
    if key == "cr30":
        return tr("A CR30 is placed on one patch at a time and takes one "
                  "reading each time you press its button. It reads no strips, "
                  "so there is no reading speed to set here, and these values "
                  "cannot be changed.")
    return tr("The SpectroScan is a motorised table: it moves its head onto "
              "each patch in turn and reads it there. It reads no strips, so "
              "there is no reading speed to set here, and these values cannot "
              "be changed.")


def pace_clock_note() -> str:
    """#202, Knut's Q3: when a strip's clock starts. One sentence, under the
    Measurement tab's introduction."""
    # For every strip reader, not the i1Pro alone (Knut, #202 5952802491);
    # ArgyllCMS 3.5.0 beeps for each: i1pro_imp.c:3197 (200 ms + the lamp's
    # 0.5 s), i1pro3_imp.c:12849, munki_imp.c:2318 (100 ms + one sample).
    return tr("With every instrument that reads strips (i1Pro, i1Pro 2, "
              "i1Pro 3, i1Pro 3 Plus, ColorMunki), a strip is timed from the "
              "beep you hear after pressing the instrument's button, not from "
              "the press itself. In between, the instrument gets ready to read "
              "(an i1Pro warms up its lamp for about 0.7 seconds, a ColorMunki "
              "needs only a short moment), and that wait is not counted.")


def pace_clock_section() -> str:
    """#202, Knut's Q3: the same, as a section of the pace ⓘ."""
    return tr("WHEN THE CLOCK STARTS\n"
              "For every instrument that reads strips (i1Pro, i1Pro 2, i1Pro 3, "
              "i1Pro 3 Plus, ColorMunki), a strip is timed from the beep, not "
              "from the moment you press the instrument's button. After the "
              "press the instrument first gets ready to read: an i1Pro warms "
              "up its lamp for about 0.7 seconds, a ColorMunki needs only a "
              "short moment. Only then does it start reading and beep. That "
              "wait is not counted, so start sliding when you hear the beep.")


def open_instrument_drivers(settings, parent=None) -> None:
    """The Instrument drivers window on its own, exactly as Preferences opens it (the same
    list, the same install button, the same certificate disclosure and the same permission
    prompt). The i1iO table's START offers it when the table or its i1Pro 2 lacks the driver on
    Windows (owner's ruling, 2026-11-18); nothing is installed unless the person presses the
    install button there. Windows only: elsewhere it returns at once. Preferences itself is not
    shown, and nothing of it is saved."""
    if _sys.platform != "win32":
        return
    dlg = SettingsDialog(settings, parent)
    try:
        dlg._show_usb_installer()
    finally:
        dlg.deleteLater()


class SettingsDialog(QDialog):
    QUIT_CLOSES_IT = UNTOUCHED          # `core.macos_quit`

    def __init__(self, settings: "AppSettings", parent: QWidget | None = None,
                 *, margin_combo: "tuple[str, str, str] | None" = None,
                 layout_combo: "tuple[str, str, str] | None" = None) -> None:
        super().__init__(parent)
        self._settings = settings
        # (instrument label, paper name, orientation) to preselect on the
        # Margin Thresholds tab (#80); None → the pulldowns' first entries.
        self._initial_margin_combo = margin_combo
        # (engine instrument, paper code, mode) to preselect on the Chart
        # Layout tab so it opens on the combination the user is editing in
        # Create Chart — otherwise it always resets to i1/A4 and a preset saved
        # under any other combination looks lost (#93). None → first entries.
        self._initial_layout_combo = layout_combo
        self._update_checker: UpdateChecker | None = None
        self.setWindowTitle(tr("ChromIQ Preferences"))
        self.setWindowFlags(
            self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint
        )
        self._build_ui()
        self._load_settings()
        # Size to the content's natural width with a comfortable floor. The
        # bottom-row buttons render wider on macOS than the headless fallback
        # font suggests, so a fixed width clipped the row once #56 added the
        # "Request a Feature…" button — fit the real sizeHint instead.
        _w = max(1040, self.sizeHint().width(), self._width_for_every_tab())
        self.setMinimumWidth(_w)
        # Open (and floor) ~50% taller than the bare sizeHint: now that each tab
        # scrolls, the natural hint is short, which left a lot of the content
        # hidden behind a scrollbar. A taller floor shows more at a glance.
        _h = int(self.sizeHint().height() * 1.5)
        # ...but never larger than the screen's work area (beta 13, b13c).
        # Basti, a 13" MacBook Air (1470x956 points): the window opened with
        # its top on the menu bar and OK / Cancel just below the screen. The
        # pages already scroll and the button row sits outside them, so only
        # this floor was in the way. On a screen where it fits, nothing changes.
        _w, _h = self._fit_to_work_area(_w, _h)
        self.setMinimumSize(_w, _h)
        self.resize(_w, _h)

    #: Room kept free between the window's frame and the work area's edges.
    _SCREEN_MARGIN = 12
    #: The title bar's height before the window is mapped (it reads 0 then);
    #: macOS's is 28. Re-read from the real frame once the window is shown.
    _CAPTION_GUESS = 32

    def focusNextPrevChild(self, next: bool) -> bool:  # noqa: A002 - Qt's name
        """THE TAB KEY FOLLOWS THE SCREEN, worked out when it is pressed
        (Knut's check of 4.3.90, point 4; the review of 4.3.91, S3): the next
        visible input in layout order (`ui.tab_order`), so fields made after
        the window was built stand where they are shown. Qt's own chain
        decides only for a widget the layout order does not know."""
        from ui.tab_order import focus_next_in_layout
        try:
            if focus_next_in_layout(self, bool(next)):
                return True
        except RuntimeError:          # a widget gone while it was walked
            pass
        return super().focusNextPrevChild(next)

    def _work_area(self) -> "QRect | None":
        """The usable part of the screen this window opens on: the screen less
        the menu bar, the Dock or the taskbar (QScreen.availableGeometry)."""
        from PyQt6.QtGui import QGuiApplication
        handle = self.windowHandle() if self.isVisible() else None
        if handle is not None and handle.screen() is not None:
            # On screen: the screen it is on now, which after a drag to
            # another display is no longer the parent's.
            screen = handle.screen()
        else:
            parent = self.parentWidget()
            screen = ((parent.screen() if parent is not None else None)
                      or self.screen() or QGuiApplication.primaryScreen())
        return screen.availableGeometry() if screen is not None else None

    def _caption_height(self) -> int:
        chrome = self.frameGeometry().height() - self.height()
        return chrome if chrome > 0 else self._CAPTION_GUESS

    def _fit_to_work_area(self, w: int, h: int) -> "tuple[int, int]":
        """*w* x *h*, shrunk where the window (frame and margin included) would
        not fit the work area. Never below what the layout needs: the pages
        scroll, so that floor is small (about 780 x 270)."""
        area = self._work_area()
        if area is None:
            return w, h
        m = self._SCREEN_MARGIN
        floor = self.layout().minimumSize() if self.layout() else QSize(0, 0)
        max_w = area.width() - 2 * m
        max_h = area.height() - 2 * m - self._caption_height()
        return (max(floor.width(), min(w, max_w)),
                max(floor.height(), min(h, max_h)))

    def _keep_on_screen(self) -> None:
        """Shrink the window if its real frame does not fit, then move it so
        the whole frame sits inside the work area, a margin from each edge.
        A window that already fits stays where Qt put it."""
        area = self._work_area()
        if area is None:
            return
        w, h = self._fit_to_work_area(self.width(), self.height())
        if (w, h) != (self.width(), self.height()):
            self.setMinimumSize(min(self.minimumWidth(), w),
                                min(self.minimumHeight(), h))
            self.resize(w, h)
        m = self._SCREEN_MARGIN
        frame = self.frameGeometry()
        fw = frame.width()
        fh = max(frame.height(), self.height() + self._caption_height())
        left, top = area.x() + m, area.y() + m
        right, bottom = area.x() + area.width() - m, area.y() + area.height() - m
        x = min(frame.x(), right - fw)
        y = min(frame.y(), bottom - fh)
        x, y = max(x, left), max(y, top)
        if (x, y) != (frame.x(), frame.y()):
            self.move(x, y)

    def showEvent(self, event) -> None:  # type: ignore[override]
        # QDialog centres the window on its parent first; then it is kept
        # inside the work area, and once more after the frame is real.
        super().showEvent(event)
        self._keep_on_screen()
        from PyQt6.QtCore import QTimer
        # not on the next turn: a window opened with exec() has a wrong
        # position then on macOS (ui/window_place.py)
        from ui.window_place import SETTLE_MS
        QTimer.singleShot(SETTLE_MS, self._keep_on_screen)
        handle = self.windowHandle()
        if handle is not None and not getattr(self, "_follows_screen", False):
            self._follows_screen = True
            handle.screenChanged.connect(self._on_screen_changed)

    def _on_neighbour_check_toggled(self, on: bool) -> None:
        """The neighbour limits and radii mean nothing while the neighbour
        check is off."""
        for sp in (list(getattr(self, "_neighbour_limit_spins", {}).values())
                   + list(getattr(self, "_neighbour_radius_spins", {}).values())):
            if sp is not None:
                sp.setEnabled(bool(on))

    # ---- the misread tests' table (beta 17, #182) --------------------------
    def _build_misread_table(self) -> QWidget:
        """Preferences ▸ Measurement's table of the misread tests (Knut,
        #182 6082015002; the k56 mock-up he approved in 6084176226): the four
        chart types as columns, each test a bold row with its switch left of
        its name where it has one, each parameter a row with a box per chart
        type, the same-reading tolerance one merged box, a help icon per test
        in the last column. Every value is a setting
        (``workflow/misread_settings.py``)."""
        from PyQt6.QtWidgets import QFrame, QGridLayout
        from workflow import misread_settings as MS
        kinds = MS.KINDS
        heads = {MS.ESTIMATED: tr(KIND_ESTIMATED_NAME),
                 MS.ACCURATE: tr(KIND_ACCURATE_NAME),
                 MS.VERIFICATION: tr(KIND_VERIFICATION_NAME),
                 MS.CALIBRATION: tr(KIND_CALIBRATION_NAME)}
        frame = QFrame(self)
        frame.setObjectName("misread_table")
        # ROUNDED LIKE EVERY OTHER OUTLINED BOX, AND THE BANDS TOO (Basti,
        # 2026-10-25). The frame had 6 px corners while a group box has 4,
        # and the header band and the shaded bottom row were square, so their
        # colour poked past the frame's rounded corners. The frame now uses
        # the group boxes' radius and the two bands that touch a corner round
        # those corners by the same amount less the 1 px outline.
        # The colours are the appearance's own, not palette(mid) and
        # palette(alternate-base): on Dark both of those equal the dialog's
        # ground, so the outline and the bands could not be seen at all.
        from ui import theme as _theme, styles as _ds
        from ui import light_styles as _ls, neutral_styles as _ns
        def sheet(mode: "str | None" = None) -> str:
            mode = mode or _theme.active_mode()
            line = _theme.by_mode(_ls.LM_BORDER, _ds.BORDER_HI, _ns.NM_BORDER,
                                  mode)
            band = _theme.by_mode(_ls.LM_BG_SURFACE, _ds.BG_WIDGET,
                                  _ns.NM_BG_VIEWER, mode)
            return (
                f"QFrame#misread_table {{ border: 1px solid {line};"
                " border-radius: 4px; }"
                "QFrame#misread_head, QFrame#misread_group,"
                " QFrame#misread_group_bottom {"
                f" background: {band}; border: none; }}"
                "QFrame#misread_head { border-top-left-radius: 3px;"
                " border-top-right-radius: 3px; }"
                "QFrame#misread_group_bottom { border-bottom-left-radius: 3px;"
                " border-bottom-right-radius: 3px; }"
                f"QFrame#misread_merged {{ border: 1px dashed {line};"
                " border-radius: 4px; background: transparent; }"
                # Dark's app sheet gives EVERY QWidget its panel colour, so the
                # cells and the tick boxes on a band painted over it in squares
                # (the stray block at the header's right end). They are see-
                # through here; the number boxes keep their own fill.
                "QWidget#misread_cell, QFrame#misread_table QCheckBox,"
                " QFrame#misread_table QLabel { background: transparent; }")
        styled_for_mode(frame, sheet)
        g = QGridLayout(frame)
        g.setContentsMargins(0, 0, 0, 0)
        g.setHorizontalSpacing(0)
        g.setVerticalSpacing(0)
        g.setColumnStretch(0, 1)
        # wide enough for "200,0 ΔE*ab" and the arrows in every language's
        # font (measured on screen: 124 px clipped "95,0 ΔE*ab" to "ΔE*ak")
        col_w = max(150, self.fontMetrics().horizontalAdvance(
            "200,0 ΔE*ab") + 64)
        for c in range(1, 5):
            g.setColumnMinimumWidth(c, col_w)
        self._misread_grid = g
        row = 0

        def cell(w, r, c, span=1, pad=(10, 4, 6, 4), centre=False):
            box = QWidget(frame)
            box.setObjectName("misread_cell")
            h = QHBoxLayout(box)
            h.setContentsMargins(*pad)
            if centre:
                h.addStretch()
            h.addWidget(w)
            h.addStretch()
            g.addWidget(box, r, c, 1, span)
            return box

        def bold(text: str, tip: str) -> QLabel:
            lb = QLabel(f"<b>{text}</b>", frame)
            lb.setTextFormat(Qt.TextFormat.RichText)
            lb.setToolTip(tip)
            return lb

        def spin(rng, name: str) -> NoScrollDoubleSpinBox:
            sp = NoScrollDoubleSpinBox(frame)
            sp.setObjectName(name)
            sp.setRange(*rng)
            # Two decimals, as every threshold is compared and shown, and
            # 0.50 a click; any value may be typed, 4.35 say (Knut, #182
            # 6102031563).
            sp.setDecimals(2)
            sp.setSingleStep(0.5)
            sp.setSuffix(" ΔE*ab")
            sp.setFixedWidth(col_w - 8)
            return sp

        def help_btn(title: str, body: str) -> TooltipButton:
            return TooltipButton(title, body, frame, min_width=640)

        head = QFrame(frame)
        head.setObjectName("misread_head")
        g.addWidget(head, row, 0, 1, 6)
        cell(bold(tr(MISREAD_TABLE_TEST), ""), row, 0)
        self._misread_heads = {}
        for c, k in enumerate(kinds, start=1):
            lb = QLabel(heads[k], frame)
            lb.setWordWrap(True)
            lb.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lb.setStyleSheet("font-weight: 600;")
            lb.setFixedWidth(col_w - 8)
            self._misread_heads[k] = lb
            cell(lb, row, c, pad=(4, 6, 4, 6), centre=True)
        row += 1

        # Patch error limit
        self._patch_limit_spins = {}
        cell(bold(tr(PATCH_ERROR_LIMIT_NAME), tr(PATCH_ERROR_LIMIT_TIP)),
             row, 0, pad=(36, 4, 6, 4))
        for c, k in enumerate(kinds, start=1):
            sp = spin(MS.PATCH_ERROR_LIMIT_RANGE, f"patch_error_limit_{k}")
            sp.setToolTip(tr(PATCH_ERROR_LIMIT_TIP))
            # Which box this is, for VoiceOver: the parameter and its column
            # (review of beta 17: the strip-test boxes said so, the number
            # boxes read out a bare "95,0 ΔE*ab").
            sp.setAccessibleName(tr(PATCH_ERROR_LIMIT_NAME) + ", " + heads[k])
            self._patch_limit_spins[k] = sp
            cell(sp, row, c, pad=(4, 4, 4, 4), centre=True)
        cell(help_btn(tr(PATCH_ERROR_LIMIT_NAME), tr(
            "While you measure, ChromIQ compares every patch you read with "
            "the colour the chart expects. If the colour difference (ΔE*ab) "
            "is above this limit, the patch gets a red outline, so that you "
            "see a likely misread at once: a smudge, a skipped strip, or a "
            "strip read the wrong way.\n\n"
            "**If unsure:** leave the limits as they are.\n\n"
            "**What to do with the outlines:**\n"
            "• **Red:** read the patch or its strip again.\n"
            "• **Yellow:** the difference is real. Keep it, there is no need "
            "to read it again.\n"
            "• **Green:** it was misread, and your second reading has "
            "corrected it.\n\n"
            "**When to change a limit:** make it higher if many patches turn "
            "red and a second reading does not change that. Make it lower if "
            "you want to find smaller misreads.")
            + "\n\n" + tr(LIMITS_PURPOSE_HELP)
            + "\n\n" + tr(PATCH_ERROR_LIMIT_DEFAULT)
            + "\n\n" + tr(RED_AND_YELLOW_HELP)
            + "\n\n" + tr(GREEN_OUTLINE_HELP)
            + "\n\n" + tr(
            "**Patch by patch, more patches may be outlined.** When you read "
            "strips with the strip test on, a patch is outlined only if it is "
            "past the limit and also stands out from its strip. Reading patch "
            "by patch there is no strip to compare with, so only the limit "
            "counts. It does not mean that your print is worse.")
            + "\n\n" + tr("**When the outlines change:** after every strip or "
                          "patch you read, when a measurement ends, when you "
                          "come back to the Measure tab, and when you change "
                          "the limits here and press OK (during a "
                          "measurement, from the next strip or patch you "
                          "read). The outlines never change your "
                          "measurements.\n\n"
                          "**A patch you confirmed by a second reading stays "
                          "confirmed** when you change the limits. That ends "
                          "only when you read it once more and the new "
                          "reading is not outlined or gives a different "
                          "colour. A strip that “Warn me if a strip looks "
                          "misaligned” flagged does not count here: it was "
                          "probably read a patch or two out of place, so its "
                          "readings are never yellow and never confirm "
                          "anything.\n\n"
                          "**Check & Refine** judges on its own and ignores "
                          "these outlines. Every large error it finds counts "
                          "towards what it recommends, whatever its outline "
                          "here.")
            + "\n\n" + tr(TWO_DECIMALS_HELP)), row, 5,
            pad=(4, 4, 8, 4))
        row += 1

        # Strip test
        self._strip_test_checks = {}
        cell(bold(tr(STRIP_TEST_NAME), tr(STRIP_TEST_TIP)), row, 0,
             pad=(36, 4, 6, 4))
        for c, k in enumerate(kinds, start=1):
            cb = QCheckBox(frame)
            cb.setObjectName(f"strip_test_{k}")
            cb.setToolTip(tr(STRIP_TEST_TIP))
            cb.setAccessibleName(tr(STRIP_TEST_NAME) + ", " + heads[k])
            self._strip_test_checks[k] = cb
            cell(cb, row, c, pad=(4, 6, 4, 6), centre=True)
        cell(help_btn(tr(STRIP_TEST_NAME), tr(STRIP_TEST_HELP) + "\n\n"
                      + tr(STRIP_TEST_VERIFICATION_HELP) + "\n\n"
                      + tr(STRIP_TEST_DEFAULT) + "\n\n"
                      + tr(TWO_DECIMALS_HELP)), row, 5, pad=(4, 4, 8, 4))
        row += 1

        # Neighbour check: its switch, then its two parameters
        grp = QFrame(frame)
        grp.setObjectName("misread_group")
        g.addWidget(grp, row, 0, 1, 6)
        self._patch_neighbour_check = QCheckBox(frame)
        self._patch_neighbour_check.setObjectName("patch_neighbour_check")
        self._patch_neighbour_check.setToolTip(tr(NEIGHBOUR_CHECK_TIP))
        self._patch_neighbour_check.setAccessibleName(tr(NEIGHBOUR_CHECK_NAME))
        nb_box = QWidget(frame)
        nb_box.setObjectName("misread_cell")
        nb_h = QHBoxLayout(nb_box)
        nb_h.setContentsMargins(10, 6, 6, 6)
        nb_h.setSpacing(6)
        nb_h.addWidget(self._patch_neighbour_check)
        nb_h.addWidget(bold(tr(NEIGHBOUR_CHECK_NAME), tr(NEIGHBOUR_CHECK_TIP)))
        nb_h.addStretch()
        g.addWidget(nb_box, row, 0, 1, 5)
        cell(help_btn(tr(NEIGHBOUR_CHECK_NAME), tr(NEIGHBOUR_CHECK_HELP)
                      + "\n\n" + tr(NEIGHBOUR_CHECK_VALUES_HELP)
                      + "\n\n" + tr(NEIGHBOUR_CHECK_SETTLE_HELP)
                      + "\n\n" + tr(NEIGHBOUR_CHECK_DEFAULT)
                      + "\n\n" + tr(TWO_DECIMALS_HELP)), row, 5,
             pad=(4, 4, 8, 4))
        row += 1
        self._neighbour_limit_spins = {}
        self._neighbour_radius_spins = {}
        for name, tip, rng, store, key in (
                (tr(NEIGHBOUR_LIMIT_NAME), tr(NEIGHBOUR_LIMIT_TIP),
                 MS.NEIGHBOUR_LIMIT_RANGE, self._neighbour_limit_spins,
                 "neighbour_limit"),
                (tr(NEIGHBOUR_RADIUS_NAME), tr(NEIGHBOUR_RADIUS_TIP),
                 MS.NEIGHBOUR_RADIUS_RANGE, self._neighbour_radius_spins,
                 "neighbour_radius")):
            lb = QLabel(name, frame)
            lb.setToolTip(tip)
            cell(lb, row, 0, pad=(40, 4, 6, 4))
            for c, k in enumerate(kinds, start=1):
                sp = spin(rng, f"{key}_{k}")
                sp.setToolTip(tip)
                sp.setAccessibleName(name + ", " + heads[k])
                store[k] = sp
                cell(sp, row, c, pad=(4, 4, 4, 4), centre=True)
            row += 1

        # Same-reading tolerance: one box for every chart type
        sep = QFrame(frame)
        sep.setObjectName("misread_group_bottom")
        g.addWidget(sep, row, 0, 1, 6)
        cell(bold(tr(SAME_READING_NAME), tr(SAME_READING_TIP)), row, 0,
             pad=(36, 4, 6, 4))
        merged = QFrame(frame)
        merged.setObjectName("misread_merged")
        mh = QHBoxLayout(merged)
        mh.setContentsMargins(8, 3, 8, 3)
        mh.addStretch()
        self._same_reading_spin = spin(MS.SAME_READING_RANGE,
                                       "same_reading_tolerance")
        self._same_reading_spin.setToolTip(tr(SAME_READING_TIP))
        self._same_reading_spin.setAccessibleName(
            tr(SAME_READING_NAME) + ", " + tr(SAME_FOR_ALL_KINDS))
        mh.addWidget(self._same_reading_spin)
        note = QLabel(tr(SAME_FOR_ALL_KINDS), merged)
        note.setStyleSheet("font-style: italic;")
        mh.addSpacing(8)
        mh.addWidget(note)
        mh.addStretch()
        mbox = QWidget(frame)
        mbox.setObjectName("misread_cell")
        ml = QHBoxLayout(mbox)
        ml.setContentsMargins(10, 4, 10, 4)
        ml.addWidget(merged)
        g.addWidget(mbox, row, 1, 1, 4)
        cell(help_btn(tr(SAME_READING_NAME), tr(SAME_READING_HELP)
                      + "\n\n" + tr(TWO_DECIMALS_HELP)), row, 5,
             pad=(4, 4, 8, 4))
        row += 1

        # the names the code and the tests have known these boxes by
        self._patch_warn_est_spin = self._patch_limit_spins[MS.ESTIMATED]
        self._patch_warn_acc_spin = self._patch_limit_spins[MS.ACCURATE]
        self._patch_warn_pred_spin = self._patch_limit_spins[MS.VERIFICATION]
        self._patch_neighbour_check.toggled.connect(
            self._on_neighbour_check_toggled)

        outer = QWidget(self)
        v = QVBoxLayout(outer)
        v.setContentsMargins(0, 4, 0, 4)
        v.setSpacing(6)
        v.addWidget(frame)
        units = QLabel(tr(MISREAD_UNITS_NOTE), outer)
        units.setWordWrap(True)
        v.addWidget(units)
        self._misread_table = frame
        return outer

    def _load_misread_table(self, s) -> None:
        """Show every value of the misread tests' table (beta 17)."""
        from workflow import misread_settings as MS
        for k in MS.KINDS:
            self._patch_limit_spins[k].setValue(MS.patch_error_limit(s, k))
            self._strip_test_checks[k].setChecked(MS.strip_test_on(s, k))
            self._neighbour_limit_spins[k].setValue(MS.neighbour_limit(s, k))
            self._neighbour_radius_spins[k].setValue(
                MS.neighbour_radius(s, k))
        self._same_reading_spin.setValue(MS.same_reading_tolerance(s))
        on = MS.neighbour_check_on(s)
        self._patch_neighbour_check.setChecked(on)
        self._on_neighbour_check_toggled(on)

    def _save_misread_table(self, s) -> None:
        """Store every value of the misread tests' table (beta 17)."""
        from workflow import misread_settings as MS
        for k in MS.KINDS:
            s.set(MS.PATCH_ERROR_LIMIT_KEYS[k],
                  float(self._patch_limit_spins[k].value()))
            s.set(MS.STRIP_TEST_KEYS[k],
                  bool(self._strip_test_checks[k].isChecked()))
            s.set(MS.NEIGHBOUR_LIMIT_KEYS[k],
                  float(self._neighbour_limit_spins[k].value()))
            s.set(MS.NEIGHBOUR_RADIUS_KEYS[k],
                  float(self._neighbour_radius_spins[k].value()))
        s.set(MS.SAME_READING_KEY, float(self._same_reading_spin.value()))
        s.set(MS.NEIGHBOUR_CHECK_KEY,
              bool(self._patch_neighbour_check.isChecked()))

    def _on_screen_changed(self, _screen) -> None:
        """Dragged to another display (b13c review): the floor that fitted a
        large screen may not fit a 13" one, and the user could not make the
        window smaller than it, so OK and Cancel stayed below the edge. Lower
        the floor and shrink to the new work area if needed. It is not moved:
        the user is dragging it, and a window that jumps under the pointer is
        worse than one they can now resize."""
        w, h = self._fit_to_work_area(self.width(), self.height())
        self.setMinimumSize(min(self.minimumWidth(), w),
                            min(self.minimumHeight(), h))
        if (w, h) != (self.width(), self.height()):
            self.resize(w, h)

    def _width_for_every_tab(self) -> int:
        """The window width at which the whole tab bar shows (B8-756).

        The floor used to be `max(1040, sizeHint)`, and the tab bar's own
        hint is wider than that in every shipped language (English 1089 against
        1040), so Preferences opened with scroll arrows and the Beta tab, where
        a user opts into betas, off the edge. The tab bar's hint plus the
        window's side margins, capped at 90 % of the screen like the rest of
        this window; past the cap the arrows still reach every tab."""
        try:
            bar = self._tabs.tabBar()
            bar.ensurePolished()
            margins = self.layout().contentsMargins() if self.layout() else None
            side = (margins.left() + margins.right()) if margins else 40
            need = bar.sizeHint().width() + side + 24
            screen = self.screen()
            if screen is not None:
                need = min(need, int(screen.availableGeometry().width() * 0.9))
            return need
        except Exception:      # noqa: BLE001 - sizing must never raise
            return 0

    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setSpacing(12)
        outer.setContentsMargins(20, 16, 20, 16)

        # The preferences are split across tabs; the per-combo Margin Thresholds
        # editor lives on its own tab (Knut's request). The credits + button row
        # stay below the tabs so they're shared. All existing group boxes are
        # added to the General page via the local ``layout`` below, unchanged.
        self._tabs = QTabWidget(self)
        outer.addWidget(self._tabs)
        general_page = QWidget()
        layout = QVBoxLayout(general_page)
        layout.setSpacing(12)
        layout.setContentsMargins(12, 12, 12, 12)

        # ---- ArgyllCMS ----
        argyll_grp = QGroupBox(tr("ArgyllCMS Binaries"), self)
        ag = QVBoxLayout(argyll_grp)

        path_row = QHBoxLayout()
        path_row.addWidget(QLabel(tr("Binary path:"), self))
        self._argyll_edit = QLineEdit(self)
        path_row.addWidget(self._argyll_edit, stretch=1)
        browse_btn = make_browse_button(self, tr("Select ArgyllCMS bin folder"), icon="folder")
        browse_btn.clicked.connect(self._browse_argyll)
        path_row.addWidget(browse_btn)
        path_row.addWidget(TooltipButton(
            tr("ArgyllCMS Binary Path"),
            tr("Directory containing targen, printtarg, chartread, and colprof.\n"
               "Default: {path}\n"
               "You can download the latest version from argyllcms.com."
               ).format(path=default_argyll_bin_dir())
            + "\n\n" + drop_hint("folder"),
            self,
        ))
        self._argyll_zone = self._folder_drop(path_row, ag,
                                              self._use_argyll_dir)

        btn_row = QHBoxLayout()
        test_btn = QPushButton(tr("Test binaries"), self)
        test_btn.clicked.connect(self._test_argyll)
        detect_btn = QPushButton(tr("Auto-detect"), self)
        detect_btn.clicked.connect(self._auto_detect)
        dl_btn = QPushButton(tr("Download latest ArgyllCMS…"), self)
        dl_btn.clicked.connect(self._open_argyll_download)
        btn_row.addWidget(test_btn)
        btn_row.addWidget(detect_btn)
        btn_row.addWidget(dl_btn)

        if _sys.platform == "win32":
            # NOT "Install USB Driver…" any more. The window behind it now
            # covers two unrelated kinds of driver — one for the instruments
            # ArgyllCMS reads over raw USB, and a serial driver for the ones
            # reached through a COM port — and it can now report that nothing
            # needs installing at all. A button that says "Install" is wrong
            # twice over: about what it does, and about whether it will do it.
            #
            # THE FIRST HALF USED TO BE CALLED "the WinUSB driver" HERE TOO,
            # and what that button actually installs is an open question (see
            # `usb_installer_text` and `usb_install_outcome`: the bundled
            # wdi-simple is being passed an option it does not have). A tooltip
            # is the wrong place to name a driver in any case — the reader is
            # deciding whether to open a window, not what to install. It names
            # the two KINDS, which is what the window behind it is divided by.
            driver_btn = QPushButton(tr("Instrument drivers…"), self)
            driver_btn.setToolTip(
                tr("Check whether Windows has the driver each of your "
                   "instruments needs, and install it if it does not: the "
                   "USB driver for the instruments ArgyllCMS reads over "
                   "USB, and the serial driver for the ones reached through a "
                   "COM port, such as the CR30.")
            )
            driver_btn.clicked.connect(self._show_usb_installer)
            btn_row.addWidget(driver_btn)

        btn_row.addStretch()
        ag.addLayout(btn_row)

        self._argyll_status = QLabel("", self)
        self._argyll_status.setWordWrap(True)
        # SHOWN ONLY WITH SOMETHING TO SAY (Basti, 2026-10-25: the evenness
        # rule): empty, it left a blank line under the buttons, so this box
        # had more space at its foot than any other on the tab.
        self._argyll_status.setVisible(False)
        ag.addWidget(self._argyll_status)

        layout.addWidget(argyll_grp)

        # ---- Output folder ----
        # ---- i1Pro chart defaults ----
        from data.patch_db import I1PRO_DEFAULT_PRESETS, I1PRO_PRESET_LABELS
        # K51-E (Knut, #182 5846297769, K50-5: "approved"; B8-1336): the
        # title says which modes the group governs.
        i1pro_grp = QGroupBox(tr("i1Pro margin and patch scale (Guided, and Manual with printtarg)"), self)
        i1g = QVBoxLayout(i1pro_grp)

        # Row 1: default layout preset
        i1_preset_row = QHBoxLayout()
        i1_preset_row.addWidget(QLabel(tr("Default layout:"), self))
        self._i1pro_preset_combo = NoScrollComboBox(self)
        for key in ("m10_a0.95", "m10_a1.0", "m6_a1.0"):
            self._i1pro_preset_combo.addItem(I1PRO_PRESET_LABELS[key], key)
        self._i1pro_preset_combo.setMinimumWidth(320)
        i1_preset_row.addWidget(self._i1pro_preset_combo)
        i1_preset_row.addStretch()
        i1_preset_row.addWidget(TooltipButton(
            tr("i1Pro margin and patch scale (Guided, and Manual with printtarg)"),
            tr("The empty border around the patches (margin) and the size of "
               "the patches (patch scale) that a new i1Pro chart starts with.\n\n"
               "**If unsure:** keep the first choice, “−m 10  −a 0.95”.\n\n"
               "• **Normal (−m 10  −a 0.95):** a border of 10 mm, and "
               "slightly smaller patches, so more of them fit on a sheet. The "
               "border gives the instrument white paper at the end of every "
               "strip.\n"
               "• **Larger patches (−m 10  −a 1.0):** the same border with "
               "patches in full size. Choose it if strips are hard to read.\n"
               "• **Narrow border (−m 6  −a 1.0):** full size with a border "
               "of 6 mm. If the last patch lies too close to the edge of the "
               "paper, some strips may stop with “not enough patches read”.\n\n"
               "Used by Guided mode, and by Manual mode when the ChromIQ "
               "layout engine is off. With the layout engine on, Manual takes "
               "the margins from Instrument Limits and the patch scale from "
               "the Chart Layout presets above, which you can set for each "
               "paper.\n\n"
               "**For which instruments:** the i1Pro, i1Pro 2 and i1Pro 3. "
               "The i1Pro 3 Plus, the ColorMunki and the SpectroScan keep "
               "values of their own.\n\n"
               "If you typed a margin or a patch scale of your own in Create "
               "Chart, ChromIQ keeps it."),
            self,
            min_width=620,
        ))
        i1g.addLayout(i1_preset_row)

        # Row 2: ChromIQ-style clipping border checkbox
        i1_clip_row = QHBoxLayout()
        self._chromiq_clip_check = QCheckBox(
            tr("Use ChromIQ-style clipping border"), self
        )
        i1_clip_row.addWidget(self._chromiq_clip_check)
        i1_clip_row.addStretch()
        i1_clip_row.addWidget(TooltipButton(
            tr("ChromIQ-Style Clipping Border"),
            tr("A chart for an i1Pro has an empty border on its left side, "
               "for "
               "the clip of the ruler. With this option, ChromIQ prints "
               "something useful into it: how to print the chart, your chart "
               "notes, and a line where you can write down the date, printer, "
               "inks, paper and driver by hand. A narrow band in ChromIQ's "
               "colours stands beside them.\n\n"
               "**If unsure:** leave it off. It does not change how the chart "
               "is measured.\n\n"
               "**When it works:** only for charts that ArgyllCMS's printtarg "
               "lays out, that is in Manual with the ChromIQ layout engine "
               "switched off. The instrument must be an i1Pro of any kind, "
               "the paper A4, Letter or larger, and “Suppress left clip "
               "border (-L)” must be off. Otherwise ChromIQ makes the chart "
               "as usual. The layout engine has “Clip-border content” for the "
               "same purpose.\n\n"
               "**What it changes on the page:** all patches move to the "
               "right to make room. The small line of text that printtarg "
               "prints along the right edge is cut off by this. Your notes "
               "and settings then stand in the border on the left instead."),
            self,
            min_width=620,
        ))
        i1g.addLayout(i1_clip_row)

        # The i1Pro options of Guided (which always uses the ChromIQ engine and
        # reads them) and of Manual with printtarg. They live on the Chart
        # Layout tab; K51-E (Knut, #182 5846297769, K50-5: "Yes") keeps them
        # enabled with the engine on, since Guided uses them then too. Built
        # here (widgets referenced by load/save), re-homed in
        # _build_chart_layout_tab.
        self._i1pro_grp = i1pro_grp

        # ---- Neutral patches ----
        neutral_grp = QGroupBox(tr("Neutral Patches"), self)
        ng = QVBoxLayout(neutral_grp)
        gr_row = QHBoxLayout()
        gr_row.addWidget(QLabel(tr("Grey ramp reference:"), self))
        self._grey_ref_spin = NoScrollSpinBox(self)
        self._grey_ref_spin.setRange(200, 2000)
        self._grey_ref_spin.setSingleStep(10)
        self._grey_ref_spin.setSuffix(tr(" patches"))
        self._grey_ref_spin.setMinimumWidth(140)
        gr_row.addWidget(self._grey_ref_spin)
        gr_row.addStretch()
        gr_row.addWidget(TooltipButton(
            tr("Grey Ramp Reference"),
            tr("Controls how many neutral patches (the grey ramp plus the white and "
            "black anchors) ChromIQ adds, relative to the size of the chart.\n\n"
            "It is the patch count at which a chart gets the standard set of "
            "32 grey + 4 white + 4 black. Bigger charts get proportionally more; "
            "smaller charts get fewer.\n\n"
            "  • Lower this number for DENSER neutrals on every chart — better "
            "grey balance and shadow detail, at the cost of fewer colour patches.\n"
            "  • Raise it for SPARSER neutrals — more of the chart spent on "
            "colour, fewer on greys.\n\n"
            "Small charts always keep a sensible minimum — they never receive the "
            "full neutral set, so a tiny target won't be swamped by greys.\n\n"
            "Applies to both Guided and Manual mode (Manual only when the "
            "Auto −g / −e / −B checkboxes are on). Default: 560."),
            self,
            min_width=600,
        ))
        ng.addLayout(gr_row)
        layout.addWidget(neutral_grp)

        # ---- Behaviour ----
        # Options are laid out in two equal-width columns to keep the dialog
        # short; each option (checkbox + optional tooltip) is one grid cell.
        behaviour_grp = QGroupBox(tr("Behaviour"), self)
        bh = QGridLayout(behaviour_grp)
        bh.setHorizontalSpacing(100)
        bh.setColumnStretch(0, 1)
        bh.setColumnStretch(1, 1)

        def _bh_cell(check: QCheckBox, tooltip: TooltipButton | None = None) -> QWidget:
            cell = QWidget(self)
            row = QHBoxLayout(cell)
            row.setContentsMargins(0, 0, 0, 0)
            row.addWidget(check)
            row.addStretch()
            if tooltip is not None:
                row.addWidget(tooltip)
            return cell

        self._restore_tab_check = QCheckBox(
            tr("Restore last active tab on launch"), self
        )
        restore_tab_tip = TooltipButton(
            tr("Restore Last Active Tab on Launch"),
            tr("ChromIQ is organised as five numbered steps along the top of the "
            "window:\n\n"
            "  1. Create Chart\n"
            "  2. Print Chart\n"
            "  3. Measure\n"
            "  4. Build Profile\n"
            "  5. Check & Refine\n\n"
            "When this option is ON, ChromIQ reopens on whichever step you were "
            "looking at when you last closed the app. This is handy if you tend to "
            "work in several sittings — for example, you print a chart, quit, and "
            "later come back to measure it: the app opens straight on the Measure "
            "step instead of sending you back to the beginning.\n\n"
            "When OFF, ChromIQ always starts on step 1 (Create Chart).\n\n"
            "This only remembers which step was open — it does not reload any of "
            "your files. To have your files come back too, also turn on "
            "\"Restore last session on launch\"."),
            self,
            min_width=600,
        )

        self._restore_session_check = QCheckBox(
            tr("Restore last session on launch"), self
        )
        restore_session_tip = TooltipButton(
            tr("Restore Last Session on Launch"),
            tr("When this option is ON, ChromIQ remembers the files you were working "
            "with and reloads them automatically the next time you start the app, "
            "so you can carry on exactly where you left off.\n\n"
            "What gets restored:\n\n"
            "  • The chart / target you created (its name and the .ti1 file)\n"
            "  • The printable chart images (TIFF files) in the working folder\n"
            "  • Your measurement data (the .ti3 file)\n"
            "  • The ICC profile you built (.icc)\n"
            "  • The calibration measurements, if calibration options are enabled\n\n"
            "These files are simply re-opened from where they are saved on disk — "
            "nothing is copied, changed, or re-measured. If you have since moved or "
            "deleted a file, ChromIQ just skips that one and loads the rest.\n\n"
            "When OFF, ChromIQ starts with an empty session every time and you load "
            "the files you need by hand. This is the default — turn the option on if "
            "you usually continue the same job across several sessions."),
            self,
            min_width=560,
        )

        self._themed_colors_check = QCheckBox(
            tr("Use app theme colors for 3D gamut viewer"), self
        )
        themed_colors_tip = TooltipButton(
            tr("Use App Theme Colours for 3D Gamut Viewer"),
            tr("On the Check & Refine step, ChromIQ can show a rotatable 3D model of "
            "your printer and paper's colour range (its \"gamut\") — the full set of "
            "colours that combination can actually reproduce.\n\n"
            "When this option is ON, the colours of that 3D model are recoloured to "
            "match ChromIQ's own accent palette, and the very brightest points are "
            "toned down slightly so they don't wash out to pure white. The result "
            "blends in neatly with the app's light or dark theme.\n\n"
            "When OFF, the model keeps the viewer's natural colours, where each point "
            "is drawn roughly in the colour it represents.\n\n"
            "This setting is purely cosmetic. It changes only how the 3D preview "
            "looks — it has no effect whatsoever on your measurements or on the ICC "
            "profile ChromIQ builds."),
            self,
            min_width=560,
        )

        self._native_files_check = QCheckBox(
            tr("Use the operating system's file browser"), self
        )
        native_files_tip = TooltipButton(
            tr("Use the Operating System's File Browser"),
            tr("Whenever ChromIQ needs you to pick a file or folder — a chart "
            "image, a measurement, a profile, a place to save something — it opens "
            "a file browser. This setting chooses WHICH browser you get.\n\n"
            "When OFF (the default), ChromIQ uses its own built-in file browser. "
            "It matches the app's light/dark theme, adds handy shortcuts down the "
            "left side that jump straight to the folders for the job at hand, and — "
            "when you're choosing an image — shows a live preview of the "
            "highlighted picture on the right.\n\n"
            "When ON, ChromIQ instead opens the SAME file browser you already know "
            "from the rest of your computer — Windows File Explorer's Open window "
            "on Windows, Finder's on a Mac.\n\n"
            "Why you might want to turn this on:\n\n"
            "  • Speed. On Windows the built-in browser can be slow to fill in a "
            "folder — you may see nothing, or just one item, for several seconds "
            "before the rest appear. The operating system's own browser shows "
            "everything instantly.\n"
            "  • Familiarity. It's the exact window you use everywhere else, with "
            "your usual Quick Access / favourites and sorting (for example "
            "\"most recent first\").\n\n"
            "The trade-off:\n\n"
            "  • ChromIQ's job-specific shortcuts on the left and its built-in "
            "image preview are part of ITS browser, so they aren't shown in the "
            "operating system's one — that window has its own Quick Access list "
            "and its own preview pane instead (in Explorer, turn on the Preview "
            "pane from the View menu).\n\n"
            "**Nothing else changes:** the same files are offered either way, and you "
            "can switch back at any time. This only affects how the browser "
            "windows look — not your charts, measurements, or profiles."),
            self,
            min_width=620,
        )

        self._update_notify_check = QCheckBox(
            tr("Check for updates on startup"), self
        )
        update_notify_tip = TooltipButton(
            tr("Check for Updates on Startup"),
            tr("When this is on, ChromIQ quietly checks for a newer version each "
            "time it starts and, if one is available, shows a small popup that "
            "links to the download page.\n\n"
            "It never downloads or installs anything on its own — it only lets "
            "you know. You can also turn this off straight from that popup (the "
            "\"Don't remind me of new available versions\" box), and turn it back "
            "on again here."),
            self,
            min_width=560,
        )

        self._hide_log_check = QCheckBox(
            tr("Hide the log panel on every tab"), self)
        hide_log_tip = TooltipButton(
            tr("Hide the Log Panel"),
            tr("Removes the box at the bottom of each tab that fills with "
               "text while ChromIQ works — the one that waits with a line like "
               "“colprof output will appear here…” before anything has run.\n\n"
               "It is one switch for the whole app, not one per tab, so the "
               "layout stays consistent wherever you are. Turning it back on "
               "brings every panel back exactly as it was; nothing is lost "
               "while it is hidden, because ChromIQ keeps writing to its log "
               "file either way.\n\n"
               "WHY YOU MIGHT WANT IT ON\n"
               "On a small screen the log takes room that the chart preview, "
               "the patch list or the profile settings could use. If your "
               "measurements normally go smoothly, you may never read it — and "
               "the tab is calmer without a panel of technical output on it.\n\n"
               "WHY YOU MIGHT WANT IT OFF\n"
               "The log is where a failure explains itself. When a chart will "
               "not generate, an instrument will not answer or a profile build "
               "stops, the reason is almost always in that panel — and it is "
               "the first thing worth reading, and the first thing worth "
               "sending if you report a problem.\n\n"
               "Whichever you choose, the full log is always written to disk. "
               "Hiding the panel only changes what is on screen.\n\n"
               "One tab has no log panel to hide: Print Chart does its work "
               "through the system print dialog and has nothing of its own to "
               "report.\n\n"
               "**Default:** off (the log is shown)."),
            self,
            min_width=560,
        )

        self._show_argyll_cmds_check = QCheckBox(
            tr("Show the ArgyllCMS commands ChromIQ runs"), self)
        from core.resource_path import argyll_binary as _argyll_binary
        # Quoted as that platform's terminal needs it: the Windows default
        # folder has a space in it ("C:\\Program Files\\…", review round 1).
        from workflow.argyll_command_text import \
            program_example as _program_example
        show_argyll_cmds_tip = TooltipButton(
            tr("Show the ArgyllCMS Commands ChromIQ Runs"),
            tr("ChromIQ does its colour work with ArgyllCMS, a set of free "
               "programs that are normally typed into a terminal (targen, "
               "printtarg, colprof, printcal, applycal and others). With this "
               "option ON, ChromIQ shows the commands it will run with "
               "your current settings, in a box below the settings:\n\n"
               "  • Create Chart, in GUIDED and MANUAL: the targen and "
               "printtarg commands that make the chart. When the ChromIQ "
               "layout engine lays the chart out instead of printtarg, the "
               "box lists the engine's layout settings in its place. The same box "
               "also carries a short note about the chart, for example that a "
               "built-in preset is used as it is. Its file names are short "
               "stand-ins, such as chart, rather than full paths.\n"
               "  • Build Profile, in GUIDED and MANUAL: the colprof command "
               "that builds the profile. With ChromIQ-style refinement it also "
               "shows the average command that merges in the pre-conditioning "
               "data first.\n"
               "  • Create Calibration File and Apply Calibration (shown when "
               "calibration options are on): the printcal and applycal "
               "commands.\n\n"
               "The boxes follow every change you make, so they are also a "
               "handy way to see which command-line option a setting stands "
               "for.\n\n"
               "USING A COMMAND YOURSELF\n"
               "Select the text in the box with the mouse and copy it, for "
               "example to change one option and run it again in a terminal. "
               "Anything the terminal would misread, such as a name with a "
               "space in it, is already in quotes, written for Terminal on "
               "macOS, the usual shells on Linux and PowerShell on Windows. "
               "This holds for the Build Profile boxes; in the Create Chart "
               "box, add quotes yourself where a name needs them. In the "
               "older Windows PowerShell 5.1, remove any double quote (\") "
               "from a name before you run a command there. printcal "
               "names its measurement without a folder, so its box starts with "
               "a line that goes to that folder first. If the terminal "
               "cannot find a program, type the ArgyllCMS folder from the top "
               "of this page in front of its name, for example {example}. "
               "Names in angle brackets, such as <measurement>, stand for files "
               "you have not chosen yet.\n\n"
               "When no ArgyllCMS command builds the profile (the ChromIQ "
               "profile engine in Preferences → Beta makes it itself), the box "
               "says so instead of showing a command that is never run.\n\n"
               "The Measure tab's box stays either way: it lists the "
               "options GUIDED leaves at their standard settings, which is "
               "help for that panel rather than a command.\n\n"
               "Turning this OFF hides the boxes, and the Create Chart note "
               "with them. ChromIQ runs exactly the "
               "same commands and makes exactly the same charts, profiles and "
               "calibrations either way.\n\n"
               "**Default:** on.").format(
                   example=_program_example(
                       Path(default_argyll_bin_dir())
                       / _argyll_binary("colprof"))),
            self,
            min_width=620,
        )

        self._show_location_check = QCheckBox(
            tr("Show the location being edited"), self)
        show_location_tip = TooltipButton(
            tr("Show the Location Being Edited"),
            tr("Keeps the small line under the Profile-run bar that shows "
               "which folder ChromIQ is working in right now, for example "
               "“ChromIQ › My-Printer › runs › run2” after a folder symbol. "
               "A click on a folder name opens that folder, and the symbol "
               "opens your ChromIQ folder.\n\n"
               "It follows the “Profile run” and “Run type” boxes above it, so "
               "before you create, print or measure anything you can see "
               "exactly where those files will be read from and written to.\n\n"
               "WHY YOU MIGHT WANT IT ON\n"
               "As soon as a project has more than one run (and most do, once "
               "you make a second profile for the same printer), this line is "
               "the quickest way to check you are working where you think you "
               "are. It is also the first thing worth looking at if a file "
               "ever turns up somewhere unexpected.\n\n"
               "WHY YOU MIGHT WANT IT OFF\n"
               "If you keep one project with one run, it answers a question "
               "you never ask, and the interface is a little simpler without "
               "it. Nothing changes except that the line is hidden: ChromIQ "
               "still works in exactly the same folders."),
            self,
            min_width=600,
        )

        self._cal_mode_check = QCheckBox(tr("Enable calibration options"), self)
        cal_tip = TooltipButton(
            tr("Enable Calibration Options"),
            tr("Unlocks the full printer calibration in ChromIQ. A "
               "calibration evens out the printer itself before a profile is "
               "built: equal steps in the numbers then give equal steps on "
               "paper.\n\n"
               "**If unsure:** leave this off. Most people do not need it. "
               "Photo printers that are driven with RGB colours, which is "
               "nearly all of them at home, are already evened out by their "
               "own driver, and a plain profile usually serves them best.\n\n"
               "**When to switch it on:** if your printer's instructions ask "
               "for a “linearisation” (another word for this), if you print "
               "through a RIP (special print software) with the printer's "
               "real inks, or if you follow a guide to ArgyllCMS that calls "
               "for a calibration.\n\n"
               "**What changes:**\n"
               "• “Run type” above the tabs also offers Calibration.\n"
               "• Tab 4 is called “Calibration & Profiling” and has the "
               "extra tools.\n"
               "• Create Chart and Measure show all settings; the simpler "
               "Guided view is hidden.\n\n"
               "**Where to begin:** open tab 4 and click the (i) beside its "
               "title. It explains every step in order.\n\n"
               "You can switch this off again at any time, and no project is "
               "changed by it. A calibration you have already made stays in "
               "the project's “cal” folder, and switching this back on makes "
               "it available again exactly as you left it."),
            self,
            min_width=560,
        )

        self._chromiq_refine_check = QCheckBox(
            tr("ChromIQ-style refinement process"), self
        )
        refine_tip = TooltipButton(
            tr("ChromIQ-style refinement process"),
            tr("Builds a more accurate profile by also using the "
               "measurements you already made for an earlier profile.\n\n"
            "Normally, every profiling run starts from scratch: you print a chart, "
            "measure it, and build a profile from only those patches. If you later "
            "make a second, refined chart for the same printer and paper, the "
            "measurements from the first run are not used again.\n\n"
            "With this option on, ChromIQ can use those earlier measurements "
            "again, step by step:\n\n"
            "  1. In Create Chart, you tick \"Pre-conditioning profile (refinement)\" and pick the ICC "
            "profile from your earlier run. ChromIQ quietly keeps a copy of that "
            "profile's measurement data (a \"preconditioning.ti3\" file) inside the working folder, "
            "so it is not deleted when the new chart is generated.\n\n"
            "  2. You print and measure the new chart as usual. The Measure "
            'tab then shows one more option: "Also use measurement data from '
            'the pre-conditioning profile". Tick it if you want to use the '
            "earlier measurements too, and untick it if you do not. It is "
            "only shown when such saved data exists.\n\n"
            "  3. If you ticked it, ChromIQ combines the new measurements "
            "with the saved earlier ones when you build the profile, and "
            "builds from the larger, combined set. "
            "More measured colours generally means a more accurate profile.\n\n"
            "Your freshly measured file is never altered: the combining happens on a "
            "separate copy only at build time, so you can re-measure or refine "
            "individual strips in Check & Refine exactly as before. The guided "
            "Check & Refine analysis still looks only at the strips you physically "
            "printed, so it will never ask you to re-measure a patch that came from "
            "the earlier run.\n\n"
            "When this option is off, "
            "nothing in your normal workflow changes. Leave it off unless you "
            "specifically want to reuse measurements across refinement runs."),
            self,
            min_width=680,
        )

        self._averaging_check = QCheckBox(
            tr("Enable measurement averaging"), self
        )
        averaging_tip = TooltipButton(
            tr("Enable Measurement Averaging"),
            tr("Lets you read the SAME printed chart more than once and combine the "
            "readings, to even out the small random errors every measuring device"
            " makes. The more times you read a chart, the closer the averaged "
            "result gets to its \"true\" colour, which can make for a slightly more"
            " accurate profile, especially with budget instruments or tricky "
            "papers.\n\n"
            "You do NOT print a new chart. You measure the one already in front "
            "of you a second (or third, or fourth) time. Because the printed "
            "colours never change, only the tiny reading-to-reading wobble of the"
            " instrument does, averaging those reads cancels most of that wobble "
            "out.\n\n"
            "Here is the whole journey, step by step:\n\n"
            "  1. You measure your chart as usual in the Measure tab.\n\n"
            "  2. When the read finishes, a new completion window appears. As "
            "well as continuing to Build Profile, it offers \"Measure again\": put "
            "the very same chart back on the table and read it once more.\n\n"
            "  3. You can repeat this as many times as you like. ChromIQ keeps "
            "each read safely in the folder \"reads\" beside the measurement "
            "(read1.ti3, read2.ti3, and so on).\n\n"
            "  4. Once you have two or more reads, the window lets you either "
            "build from just the last read, or average all of the reads together "
            "and build from that combined result. The averaged measurement takes "
            "the place of the chart's own measurement file, and the single reads "
            "stay in the folder \"reads\".\n\n"
            "Mean vs. Median: averaging normally uses the plain mean (the "
            "ordinary average). The window also offers Median, which ignores the "
            "odd stray reading and only behaves differently once you have three "
            "or more reads. That is handy if one read was disturbed (a bump, a "
            "smudge) and you don't want it dragging the result.\n\n"
            "When this option is OFF (the default), ChromIQ behaves exactly as it"
            " always has: a finished measurement takes you straight on to Build "
            "Profile with no extra window and no extra files. Turn it on only if "
            "you want the option to read charts repeatedly for extra precision.\n\n"
            "**Tip:** two reads already remove most of the random noise; three or"
            " four give diminishing returns. There is no benefit to averaging "
            "reads of DIFFERENT charts: this is only for re-reading one and the "
            "same chart.\n\n"
            "With thanks to Alan Goldhammer, who suggested this feature."),
            self,
            min_width=660,
        )

        self._profile_engine_check = QCheckBox(
            tr("ChromIQ profile engine (beta)"), self
        )
        engine_tip = TooltipButton(
            tr("ChromIQ Profile Engine (beta)"),
            tr("A new way of building your printer profile, made inside "
            "ChromIQ. It is a beta, and it stays switched off unless you "
            "switch it on here.\n\n"
            "**Off (the default):** every profile is built by ArgyllCMS "
            "colprof, exactly as before. Nothing about your work changes.\n\n"
            "**On:** clicking Build Profile builds the profile with the new "
            "ChromIQ profile engine. The tab, the buttons and the options "
            "stay the same, so there is nothing new to learn.\n\n"
            "**What it is for:**\n\n"
            "  • For normal work, we recommend colprof. The engine is useful "
            "above all for printers with more than four inks. A normal photo "
            "printer that you print to as RGB does not count, however many "
            "cartridges it has. In our own "
            "tests with RGB printers it was on average about as accurate as "
            "colprof, but its gradients can show visible jumps more often. "
            "With CMYK printers it was less accurate than colprof.\n\n"
            "  • It can build profiles for printers with extra inks (for "
            "example orange, green or violet beside CMYK), which colprof "
            "cannot build at all.\n\n"
            "**What to expect:**\n\n"
            "  • A build takes longer. As a rough guide on a recent "
            "computer: two to three minutes for an RGB printer, four to six "
            "minutes for a CMYK printer, and six minutes or more for a "
            "printer with extra inks. The higher quality settings take "
            "longer still. These times include the comparison profile "
            "described next. Without it a build is clearly quicker: in our "
            "RGB test it took about half as long.\n\n"
            "  • The profile from colprof can be kept as well. With the "
            "option “Also build a colprof profile for comparison” just below "
            "this switch (it is on unless you switch it off), ArgyllCMS "
            "colprof builds its own profile from the same measurement and "
            "settings after each build, and ChromIQ saves it beside the new "
            "one in the run's folder as “colprof-comparison.icc”. Its name "
            "inside the file ends in “(colprof)”, so you can tell the two "
            "apart in any program. You can compare them, or simply use the "
            "colprof one. ChromIQ never installs it by itself. For a printer "
            "with extra inks there is no such file, because colprof cannot "
            "build one.\n\n"
            "  • If the new engine cannot be used for a build, ChromIQ "
            "builds that profile with colprof and tells you why.\n\n"
            "  • Your measurement files are never changed.\n\n"
            "Switching the option on shows a short summary once more and "
            "asks you to confirm. Because this is a beta, please check every "
            "profile with a test print before you rely on it, and tell us "
            "what you see."),
            self,
            min_width=680,
        )
        self._profile_engine_check.clicked.connect(
            self._on_profile_engine_clicked)

        # THE COMPARISON OPTION (Basti, 2026-11-11), directly under the
        # switch so it reads as part of it. Until now colprof always built
        # its own profile after an engine build; this decides whether it
        # does. Greyed out while the switch is off (every build is colprof
        # then anyway), on by default, and its stored value is kept either
        # way (`engine_builder.colprof_comparison_wanted`).
        self._colprof_comparison_check = QCheckBox(
            tr("Also build a colprof profile for comparison"), self)
        comparison_tip = TooltipButton(
            tr("colprof profile for comparison"),
            tr("After the new engine has built your profile, ChromIQ can "
            "also let ArgyllCMS colprof build its own profile from the same "
            "measurement and with the same settings. That second profile is "
            "there for comparison: you can look at both, print with both, "
            "or simply go back to the colprof one if you like it "
            "better.\n\n"
            "**On (the default while the engine is on):** after every "
            "engine build, colprof builds its profile as well. ChromIQ saves "
            "it beside the new one in the run's folder as "
            "“colprof-comparison.icc”, and its name inside the file ends in "
            "“(colprof)”, so you can tell the two apart in any program. "
            "ChromIQ never installs it by itself, and it never takes the "
            "place of your new profile.\n\n"
            "**Off:** only the new engine's profile is built, so each build "
            "finishes clearly sooner. In our RGB test a build took about "
            "half as long. A comparison file left from an earlier build of "
            "the same run is moved into the run's “old” folder, so it is "
            "never mistaken for a comparison of the new profile.\n\n"
            "**Good to know:**\n\n"
            "  • This option only matters while the ChromIQ profile engine "
            "is switched on. With the engine off, every profile is built by "
            "colprof anyway, so the option is greyed out.\n\n"
            "  • Your new profile is exactly the same with the option on or "
            "off. It only decides whether the second file is made.\n\n"
            "  • For a printer with extra inks there is never a comparison "
            "file, because colprof cannot build profiles for such "
            "printers.\n\n"
            "**Default:** on."),
            self,
            min_width=620,
        )
        self._comparison_tip = comparison_tip
        self._colprof_comparison_cell = cmp_cell = QWidget(self)
        _cmp_row = QHBoxLayout(cmp_cell)
        # indented under the switch: it belongs to it
        _cmp_row.setContentsMargins(24, 0, 0, 0)
        _cmp_row.addWidget(self._colprof_comparison_check)
        _cmp_row.addStretch()
        _cmp_row.addWidget(comparison_tip)
        self._colprof_comparison_check.setEnabled(False)
        self._profile_engine_check.toggled.connect(
            self._colprof_comparison_check.setEnabled)

        # "Darkest black" stood here until 2026-11-12. It is a Build
        # Profile option now (Manual, among the engine-only rows), saved
        # per target, as a default and in a preset (Basti, 2026-11-12;
        # `TabProfile._m_black_combo`, settings schema 33).
        # kept by name for the tests and the on-screen drivers
        self._engine_tip = engine_tip

        # Both live on their own "Beta features" tab.
        self._beta_page = QWidget(self)
        _beta = QVBoxLayout(self._beta_page)
        _beta.setContentsMargins(16, 16, 16, 16)
        _beta.setSpacing(12)
        _beta_intro = QLabel(tr(
            "Experimental features — enabled at your own risk. Verify every "
            "result before you rely on it."), self)
        _beta_intro.setWordWrap(True)
        _beta.addWidget(_beta_intro)
        _eng_row = QHBoxLayout()
        _eng_row.addWidget(self._profile_engine_check)
        _eng_row.addStretch()
        _eng_row.addWidget(engine_tip)
        _beta.addLayout(_eng_row)
        _beta.addWidget(self._colprof_comparison_cell)

        # Hexagonal charts in the scanner / camera tools (opt-in).
        self._scanner_hex_check = QCheckBox(
            tr("Allow hexagonal charts in the scanner and camera tools (beta)"),
            self)
        scanner_hex_tip = TooltipButton(
            tr("Hexagonal charts for scanner and camera (beta)"),
            tr("A chart can be printed with six-sided patches instead of "
            "squares: pick the SpectroScan in Create Chart and set the "
            "layout to Hexagonal. They pack together like a honeycomb, so more patches "
            "fit on a sheet, and each patch is ringed by six neighbours, which "
            "helps when you are placing a hand-held instrument on it.\n\n"
            "Until now the scanner and camera tools refused such a chart "
            "outright, on the grounds that the recognition file could not "
            "describe a hexagon. That reasoning was wrong: the recognition file "
            "describes the little square that gets SAMPLED inside each patch, "
            "not the shape you printed, and a hexagonal chart has been read "
            "and turned into a working profile.\n\n"
            "Two things are still rough, which is why this is a beta "
            "switch.\n\n"
            "ScanIn, the Argyll program that finds your chart in the scan, "
            "works out how the sheet is rotated by looking for long straight "
            "edges. A honeycomb has none running across it, only the slanted "
            "sides of the hexagons, so it sometimes measures the rotation "
            "badly, and occasionally gives up on the scan altogether, even "
            "when you have placed the four corners yourself.\n\n"
            "And the square that gets sampled is a comfortable fit inside a "
            "rectangle but a tight one inside a hexagon: past about 64 % it "
            "reaches beyond the slanted sides into the patches next door and "
            "the colours come back mixed. You do not have to watch for that. "
            "The scanner window works the limit out from the chart you loaded "
            "and will not let Sample area go above 55 %, which leaves paper "
            "between the sampled square and the slanted sides so a small error "
            "in where the grid sits cannot reach the next patch.\n\n"
            "With this off (the default) nothing changes: hexagonal charts "
            "are turned away with an explanation, exactly as before. With it "
            "on, they are accepted, and the alignment mesh draws each cell as "
            "the six-sided patch it really is so you can see it sitting on the "
            "chart. Check the profile before you trust it; if a scan is "
            "refused, switch this back off and print the chart with square "
            "patches instead.\n\n**Default:** off"),
            self,
            min_width=680,
        )
        _hexrow = QHBoxLayout()
        _hexrow.addWidget(self._scanner_hex_check)
        _hexrow.addStretch()
        _hexrow.addWidget(scanner_hex_tip)
        _beta.addLayout(_hexrow)

        # CAMERA PROFILES (4.3.108, Basti 2026-12-14): ONE switch for the
        # frame for camera photos (#223), DCP camera profiles (#223) and a
        # printer profile measured with a camera (4.3.107), which were three
        # until 4.3.107 (`workflow.camera_beta`). Restart to apply, like the
        # page-output Beta: the Manual panel's group and the scanner window's
        # scenario list are built once. Asks first, as the printer part did.
        from ui.dialogs import camera_beta_help as _cbh
        self._camera_beta_check = QCheckBox(_cbh.switch_label(), self)
        self._camera_beta_check.setObjectName("camera_beta_check")
        camera_beta_tip = TooltipButton(
            _cbh.switch_label(), _cbh.beta_help(), self, min_width=680)
        self._camera_beta_restart_hint = QLabel(
            tr("Takes effect after you restart ChromIQ."), self)
        _status_ink(self._camera_beta_restart_hint, "hint", " font-size: 11px;")
        self._camera_beta_restart_hint.setVisible(False)
        self._camera_beta_check.toggled.connect(self._camera_beta_toggled)
        self._camera_beta_check.clicked.connect(self._on_camera_beta_clicked)
        _cbrow = QHBoxLayout()
        _cbrow.addWidget(self._camera_beta_check)
        _cbrow.addStretch()
        _cbrow.addWidget(camera_beta_tip)
        _beta.addLayout(_cbrow)
        _beta.addWidget(self._camera_beta_restart_hint)
        # The lens database (4.3.105), under the switch, shown while it is
        # ticked: which copy is used, Update lens database, Open lens folder.
        # Unticked, it stays until the restart, as the scanner window's
        # camera rows do (4.3.108 walkthrough, finding 6).
        from ui.lens_database_box import LensDatabaseBox
        self._lens_db_box = LensDatabaseBox(self)
        self._lens_db_box.setVisible(False)
        self._camera_beta_check.toggled.connect(self._show_camera_beta_parts)
        _beta.addWidget(self._lens_db_box)

        # PICTURES IN THE PRINTER'S BLACK AND WHITE MODE (4.3.138,
        # `workflow.bw_mode`): restart to apply, like the camera Beta.
        # Nothing it does can harm a device or a file, so it does not ask.
        from ui.dialogs import bw_mode_help as _bwh
        self._bw_mode_check = QCheckBox(_bwh.switch_label(), self)
        self._bw_mode_check.setObjectName("bw_mode_check")
        self._bw_mode_restart_hint = QLabel(
            tr("Takes effect after you restart ChromIQ."), self)
        _status_ink(self._bw_mode_restart_hint, "hint", " font-size: 11px;")
        self._bw_mode_restart_hint.setVisible(False)
        self._bw_mode_check.toggled.connect(self._bw_mode_toggled)
        _bwrow = QHBoxLayout()
        _bwrow.addWidget(self._bw_mode_check)
        _bwrow.addStretch()
        _bwrow.addWidget(TooltipButton(
            _bwh.switch_label(), _bwh.beta_help(), self, min_width=620))
        _beta.addLayout(_bwrow)
        _beta.addWidget(self._bw_mode_restart_hint)

        # The "turned" i1Profiler export (workflow.i1profiler_turned): one
        # ChromIQ print that i1Profiler can read too, after a quarter turn.
        from workflow.i1profiler_turned import (I1PRO2_VERSION_NOTE,
                                                LONG_STRIPS_RULE, SPACERS_RULE,
                                                SPACERS_TRIED, TRIED_NOTE)
        self._i1p_turned_check = QCheckBox(
            tr("Also write an i1Profiler chart that matches the printed "
               "ChromIQ sheet (i1Pro 2, i1Pro 3 and i1iO, beta)"), self)
        i1p_turned_tip = TooltipButton(
            tr("An i1Profiler chart for the printed ChromIQ sheet (beta)"),
            "\n\n".join((
               tr(
                  "With this on, ChromIQ also writes files that let X-Rite's "
                  "program i1Profiler measure the very sheet ChromIQ printed. "
                  "So you print once and can measure the same paper in both "
                  "programs.\n\n"
                  "**If unsure:** leave it off. It is only of use if you have "
                  "i1Profiler and want to compare the two programs, or "
                  "measure ChromIQ's charts there."),
               tr(
                  "**How it works, in short:**\n"
                  "1. Switch this on **before** you make the chart. Then make "
                  "the chart and print it as always.\n"
                  "2. Open the note that ChromIQ writes into the chart's "
                  "“exports” folder. Its name ends in “-how-to.txt”, and it "
                  "explains every step for this very chart.\n"
                  "3. Turn the sheet a quarter turn, so that the wide margin "
                  "that the clip holds is at the top. The note says which "
                  "way. (An i1iO chart is not turned.)\n"
                  "4. In i1Profiler, load the test chart file (.txf) for your "
                  "instrument, check that it shows exactly the columns and "
                  "rows named in the note, and measure.\n"
                  "5. Save the measurement as an .mxf file and bring it back "
                  "on the Measure tab with IMPORT, Import Measurement.\n\n"
                  "The turn is needed because i1Profiler always lays out a "
                  "chart of its own and reads it row by row. ChromIQ writes "
                  "its patches in the order that makes every i1Profiler row "
                  "one of ChromIQ's strips."),
               tr(
                  "**Which instruments:** the i1Pro 2 and the i1Pro 3, read "
                  "by hand along the ruler, and the i1iO 2 table (see below). "
                  "It does not work for the first i1Pro (i1Profiler 3.8.8 no "
                  "longer supports it), the i1Pro 3 Plus (its i1Profiler rows "
                  "are about twice as long as a ChromIQ strip), the "
                  "ColorMunki, the i1iSis or any other instrument."),
               tr(I1PRO2_VERSION_NOTE),
               tr(
                  "**The i1iO 2 table** (with i1iO support on): this works "
                  "for a chart on an A4 sheet with square patches and Corner "
                  "brackets. ChromIQ then lays the patches out on the grid "
                  "that i1Profiler 3.8.6 makes for the i1iO 2, fills every "
                  "page to whole rows with paper white patches, and writes a "
                  "test chart file whose name ends in “-i1iO2.txf”. ChromIQ "
                  "itself reads such a sheet on the table as before. Other "
                  "paper sizes keep ChromIQ's own layout, because they are "
                  "too long for the table with i1Profiler's grid or have not "
                  "been compared with it. The note then says why. A chart "
                  "made this way is drawn again the same way, whatever this "
                  "switch says later.\n\n"
                  "**Tried on a real i1iO 2:** an A4 sheet of 528 patches was "
                  "measured in both programs in M0, and they agreed closely: "
                  "the colour difference (ΔE) was 0.4 on average and 1.4 at "
                  "most, and 1 is already hard to see. With ChromIQ's own "
                  "layout, M0, M1 and M2 agreed just as well. Charts of "
                  "several pages have not been compared yet."),
               tr(
                  "**Which charts:** RGB charts made by ChromIQ's layout "
                  "engine for the i1Pro, with every strip full, on any paper "
                  "size, portrait or landscape.\n"
                  "• **Patches** must be 7 to 25 mm long, measured along the "
                  "strip. That is what i1Profiler can make, for the i1Pro 2 "
                  "and the i1Pro 3 alike. On strips longer than 241.5 mm, "
                  "make them at least 7.2 mm long.\n"
                  "• **Strips** may be up to 249 mm long. ChromIQ's own "
                  "strips end at 240 mm unless you set a longer “Strip length "
                  "limit”.\n"
                  "• **Size:** one i1Profiler page holds about 150 strips of "
                  "8 mm, some 3,600 patches.\n\n"
                  "For a chart that does not qualify, ChromIQ writes only the "
                  "note, which says why."),
               tr(SPACERS_RULE) + " " + tr(SPACERS_TRIED),
               tr(LONG_STRIPS_RULE),
               tr(
                  "**Charts made with ChromIQ 4.3.17** were turned the other "
                  "way, anticlockwise. They keep working: turn such a sheet "
                  "the way its own note says. If ChromIQ writes the files of "
                  "that chart again, for the new turn, a measurement made "
                  "with the older file is still brought back onto the right "
                  "patches, unless the chart repeats its colours so that the "
                  "two files cannot be told apart. ChromIQ then says so and "
                  "changes nothing."),
               tr(
                  "**Where the files go:** into the chart's “exports” folder. "
                  "There is one test chart file (.txf) for the i1Pro 2 and "
                  "one for the i1Pro 3, the note, and a small order file "
                  "(.json). Please keep the order file: ChromIQ needs it to "
                  "bring the measurement back."),
               tr(
                  "**Bringing the measurement back:** ChromIQ checks that the "
                  "file belongs to this chart, patch for patch, and puts "
                  "every reading in its place. If it does not belong to it, "
                  "or if rows are missing, ChromIQ says so and changes "
                  "nothing. What ChromIQ cannot see is whether you read every "
                  "row in the right place: i1Profiler watches that itself "
                  "while you measure, and asks for a row again when it does "
                  "not fit.\n\n"
                  "**How to save it in i1Profiler:** the simplest way is "
                  "i1Profiler's own format, .mxf. A text file (CGATS) works "
                  "only if it holds the RGB values as well. ChromIQ refuses a "
                  "text file without them, because the readings could land on "
                  "the wrong patches. Readings made with i1Profiler's measure "
                  "tool on an i1iO have no RGB values. If you want to read a "
                  "chart that way, make the chart with this option off."),
               tr(
                  "Measurements without device values: a chart that has a "
                  "turned order file accepts only measurements that carry "
                  "device values. That is a chart made with this option on, if "
                  "it qualified, and its copies in a duplicated run or in a new "
                  "project made from its folder. A file without device values, "
                  "for example a CGATS text export saved without the RGB "
                  "values, or a reading made with an i1iO through i1Profiler's "
                  "measure tool, which ChromIQ otherwise pairs by patch name, "
                  "is refused for that chart, because on it i1Profiler's patch "
                  "names could put every reading on the wrong patch. This "
                  "belongs to the chart and its order file, not to this switch: "
                  "turning the option off later does not change it for a chart "
                  "already made. To read a chart that way, create it with this "
                  "option off."),
               tr(
                  "**How far this has been tried:** the layout was checked "
                  "patch for patch on A4, Letter, A4 landscape, 4 x 6 inch "
                  "and 5 x 7 inch paper, in i1Profiler 3.8.8 with the i1Pro 3 "
                  "file and in i1Profiler 3.8.6 with the i1Pro 2 file.") + " " + tr(TRIED_NOTE),
               tr(
                  "With this off, Create Chart writes exactly the files it "
                  "always wrote."),
               tr(
                  "**Default:** off"))),
            self,
            min_width=680,
        )
        _i1prow = QHBoxLayout()
        _i1prow.addWidget(self._i1p_turned_check)
        _i1prow.addStretch()
        _i1prow.addWidget(i1p_turned_tip)
        _beta.addLayout(_i1prow)

        # THE i1Pro 2 AND i1Pro 3 LIGHTS (Basti, 2026-11-13: "build the lights
        # option for i1pro 2 owners too", then the i1Pro 3 from jctay's
        # recording; i1pro3_imp.c). Read at every Start: the helper is given
        # --i1pro2-lights, and the driver patch (native/instlib/i1pro_imp.c,
        # PROVENANCE.md) sends only the light sequences X-Rite's i1Profiler
        # was recorded sending. Off = nothing is sent, exactly 4.3.32.
        self._i1pro2_lights_check = QCheckBox(
            tr("X-Rite i1Pro 2 and i1Pro 3: show the instrument's state with "
               "its lights (beta)"), self)
        i1pro2_lights_tip = TooltipButton(
            tr("i1Pro 2 and i1Pro 3 Lights (beta)"), i1pro2_lights_help(), self,
            min_width=680)
        self._i1pro2_lights_check.clicked.connect(
            self._on_i1pro2_lights_clicked)
        _lightsrow = QHBoxLayout()
        _lightsrow.addWidget(self._i1pro2_lights_check)
        _lightsrow.addStretch()
        _lightsrow.addWidget(i1pro2_lights_tip)
        _beta.addLayout(_lightsrow)
        # kept by name for the tests and the on-screen drivers
        self._i1pro2_lights_tip = i1pro2_lights_tip
        # ...and its two choices (Basti, 2026-11-13: "safe defaults, advanced
        # users may tweak", and "can you make the user choose this?"; the
        # i1Pro 2 first, the i1Pro 3 too since 2026-11-14): dependent options,
        # indented under the box and greyed (keeping their values) while it is
        # off. Both on their first entry = exactly 4.3.33 / 4.3.34 for both
        # instruments. The (i) of the box explains both.
        self._lights_signals_label = QLabel(
            tr("What the lights show:"), self)
        self._lights_signals_combo = QComboBox(self)
        self._lights_signals_combo.addItem(
            tr("Ready light; the instrument's own green / red (i1Pro 3)"), False)
        self._lights_signals_combo.addItem(
            tr("Ready light and result signals (green / red)"), True)
        self._lights_signals_label.setBuddy(self._lights_signals_combo)
        _lsig = QHBoxLayout()
        _lsig.setContentsMargins(28, 0, 0, 0)
        _lsig.addWidget(self._lights_signals_label)
        _lsig.addWidget(self._lights_signals_combo)
        _lsig.addStretch()
        _beta.addLayout(_lsig)
        self._lights_reading_label = QLabel(
            tr("During a reading:"), self)
        self._lights_reading_combo = QComboBox(self)
        self._lights_reading_combo.addItem(
            tr("Off during a reading (the cautious choice)"), False)
        self._lights_reading_combo.addItem(
            tr("Left on during a reading (as i1Profiler does by hand)"), True)
        self._lights_reading_label.setBuddy(self._lights_reading_combo)
        _lrd = QHBoxLayout()
        _lrd.setContentsMargins(28, 0, 0, 0)
        _lrd.addWidget(self._lights_reading_label)
        _lrd.addWidget(self._lights_reading_combo)
        _lrd.addStretch()
        _beta.addLayout(_lrd)
        # 4.3.52 (the owner, 2026-11-20: "could we allow the user to set the
        # timing himself with recommendations of what was measured inside
        # i1profiler and leave more room than that to the bottom end?"): the
        # i1Pro 2's quiet time before a reading, 0 to 10 s, default 2.1 s
        # (core/i1pro2_lights_quiet.py). Greyed with the other two choices.
        from core import i1pro2_lights_quiet as _lq
        self._lights_quiet_label = QLabel(
            tr("i1Pro 2, wait after a light change:"), self)
        self._lights_quiet_spin = NoScrollDoubleSpinBox(self)
        self._lights_quiet_spin.setObjectName("i1pro2_lights_quiet_s")
        # fix round (review S2): two decimals and steps of 0.05 s, so the
        # recorded 0.37 and 0.46 s can be typed; "0,37" and "0.37" are both
        # taken (NoScrollDoubleSpinBox), and the field shows the decimal mark
        # of ChromIQ's language, like every number beside it (decimal_text),
        # not the computer's (the pattern of ti3_info_dialog's tolerance)
        from PyQt6.QtCore import QLocale
        from core.i18n import uses_decimal_comma
        self._lights_quiet_spin.setLocale(QLocale(QLocale.Language.German)
                                          if uses_decimal_comma() else QLocale.c())
        self._lights_quiet_spin.setRange(_lq.MIN_S, _lq.MAX_S)
        self._lights_quiet_spin.setDecimals(_lq.DECIMALS)
        self._lights_quiet_spin.setSingleStep(_lq.STEP_S)
        self._lights_quiet_spin.setSuffix(" s")    # the SI symbol, as in every language
        self._lights_quiet_spin.setMinimumWidth(90)
        self._lights_quiet_label.setBuddy(self._lights_quiet_spin)
        self._lights_quiet_tip = TooltipButton(
            tr("i1Pro 2: wait after a light change (beta)"),
            i1pro2_lights_quiet_help(), self, min_width=620)
        _lqt = QHBoxLayout()
        _lqt.setContentsMargins(28, 0, 0, 0)
        _lqt.addWidget(self._lights_quiet_label)
        _lqt.addWidget(self._lights_quiet_spin)
        _lqt.addStretch()
        _lqt.addWidget(self._lights_quiet_tip)
        _beta.addLayout(_lqt)
        self._lights_quiet_note = QLabel(i1pro2_lights_quiet_note(), self)
        self._lights_quiet_note.setWordWrap(True)
        self._lights_quiet_note.setContentsMargins(28, 0, 0, 0)
        _beta.addWidget(self._lights_quiet_note)
        # fix round (S2): what was typed and not taken (an empty field, a
        # lone sign) is said, never a silent snap back to the old value
        self._lights_quiet_back = QLabel("", self)
        self._lights_quiet_back.setObjectName("i1pro2_lights_quiet_back")
        self._lights_quiet_back.setWordWrap(True)
        self._lights_quiet_back.setContentsMargins(28, 0, 0, 0)
        self._lights_quiet_back.setVisible(False)
        _beta.addWidget(self._lights_quiet_back)
        self._lights_quiet_typed = None
        self._lights_quiet_spin.lineEdit().textEdited.connect(self._lights_quiet_edited)
        self._lights_quiet_spin.editingFinished.connect(self._lights_quiet_finished)
        # 4.3.53 (the owner, 2026-11-20: "repurpose the one waiting time option
        # to all of the waiting times ... so they can be changed by the users
        # directly"): the dual scan's two waits around its blue light, the same
        # kind of field, under the quiet time (core/instrument_waits.py). Greyed
        # unless the lights with result signals AND the dual scan are on: only
        # then is there a blue light.
        from core import instrument_waits as _iw
        self._wait_fields = {}      # settings key -> (label, spin, tip, back)
        self._wait_fields[_iw.LIGHTS_QUIET.key] = (
            self._lights_quiet_label, self._lights_quiet_spin,
            self._lights_quiet_tip, self._lights_quiet_back)
        self._add_wait_row(_beta, _iw.BLUE_QUIET, 28,
                           tr("Dual scan, wait after the blue light:"),
                           tr("Dual scan: wait after the blue light (beta)"),
                           i1pro2_blue_quiet_help())
        self._add_wait_row(_beta, _iw.BLUE_AFTER, 28,
                           tr("Dual scan, blue light after the first pass:"),
                           tr("Dual scan: blue light after the first pass (beta)"),
                           i1pro2_blue_after_help())
        # 4.3.130 (the owner, 2026-12-25): the opt-in red at once after a refused
        # first pass, with the two dual scan rows it belongs to: the same indent,
        # greyed (keeping its value) by the same condition, explained in its (i)
        self._lights_red_check = QCheckBox(red_at_once_label(), self)
        self._lights_red_check.setObjectName("i1pro2_red_short_at_once")
        self._lights_red_tip = TooltipButton(
            tr("Dual scan: red light at once (beta)"), i1pro2_red_at_once_help(),
            self, min_width=620)
        _lred = QHBoxLayout()
        _lred.setContentsMargins(28, 0, 0, 0)
        _lred.addWidget(self._lights_red_check)
        _lred.addStretch()
        _lred.addWidget(self._lights_red_tip)
        _beta.addLayout(_lred)
        # the boxes start at the same place, whatever the language
        _lw = max(self._lights_signals_label.sizeHint().width(),
                  self._lights_reading_label.sizeHint().width(),
                  self._lights_quiet_label.sizeHint().width(),
                  self._wait_fields[_iw.BLUE_QUIET.key][0].sizeHint().width(),
                  self._wait_fields[_iw.BLUE_AFTER.key][0].sizeHint().width())
        self._lights_signals_label.setMinimumWidth(_lw)
        self._lights_reading_label.setMinimumWidth(_lw)
        self._lights_quiet_label.setMinimumWidth(_lw)
        self._wait_fields[_iw.BLUE_QUIET.key][0].setMinimumWidth(_lw)
        self._wait_fields[_iw.BLUE_AFTER.key][0].setMinimumWidth(_lw)
        self._i1pro2_lights_check.toggled.connect(self._lights_choices_follow)
        self._lights_signals_combo.currentIndexChanged.connect(self._lights_choices_follow)
        # ArgyllCMS's lamp wait (4.3.53): every i1Pro reading, not part of
        # the lights, so its own line at the left, never greyed. After 4.3.54
        # the i1Pro 2 has its own (the owner's decision of 2026-11-21); the
        # two rows share one label width
        self._add_wait_row(_beta, _iw.LAMP_OFF, 0,
                           tr("X-Rite i1Pro (not the i1Pro 2): lamp wait before a reading (beta):"),
                           tr("i1Pro: lamp wait (beta)"),
                           i1pro_lamp_off_help())
        self._add_wait_row(_beta, _iw.I1PRO2_LAMP_OFF, 0,
                           tr("X-Rite i1Pro 2: lamp wait before a reading (beta):"),
                           tr("i1Pro 2: lamp wait (beta)"),
                           i1pro2_lamp_off_help())
        _lw2 = max(self._wait_fields[_iw.LAMP_OFF.key][0].sizeHint().width(),
                   self._wait_fields[_iw.I1PRO2_LAMP_OFF.key][0].sizeHint().width())
        self._wait_fields[_iw.LAMP_OFF.key][0].setMinimumWidth(_lw2)
        self._wait_fields[_iw.I1PRO2_LAMP_OFF.key][0].setMinimumWidth(_lw2)

        # THE RULER CHECK (Basti, 2026-11-14: "build the first ruler Beta now
        # ... clearly labeled as a beta option anyway and off by default").
        # Read at every Start: the helper is given --ruler, and the drivers
        # (native/instlib, PROVENANCE.md) report how the instrument moved
        # along its ruler. Values never change. Off = the base command line.
        self._ruler_check_check = QCheckBox(
            tr("X-Rite i1Pro 2 and i1Pro 3: check each strip with the "
               "ruler (beta)"), self)
        ruler_tip = TooltipButton(
            tr("Ruler Check (beta)"), ruler_check_help(), self, min_width=680)
        self._ruler_check_check.clicked.connect(self._on_ruler_check_clicked)
        _rulerrow = QHBoxLayout()
        _rulerrow.addWidget(self._ruler_check_check)
        _rulerrow.addStretch()
        _rulerrow.addWidget(ruler_tip)
        _beta.addLayout(_rulerrow)
        self._ruler_check_tip = ruler_tip

        # THE MARGIN TOLERANCE (2026-11-16; native/chartread_helper/
        # chromiq_margin.c). Read at every Start: the helper is given
        # --margin-tolerance together with --ruler (it needs the ruler's
        # record), and keeps a strip ArgyllCMS refused only because of the
        # paper margin. Off = the base command line.
        self._margin_tolerance_check = QCheckBox(
            tr("X-Rite i1Pro 2: keep a strip refused only because of the "
               "paper margin (beta)"), self)
        margin_tip = TooltipButton(
            tr("Margin Tolerance (beta)"), margin_tolerance_help(), self,
            min_width=680)
        self._margin_tolerance_check.clicked.connect(
            self._on_margin_tolerance_clicked)
        _marginrow = QHBoxLayout()
        _marginrow.addWidget(self._margin_tolerance_check)
        _marginrow.addStretch()
        _marginrow.addWidget(margin_tip)
        _beta.addLayout(_marginrow)
        self._margin_tolerance_tip = margin_tip

        # M0, M1 AND M2 FROM ONE SCAN (2026-11-15, workflow.i1pro3_conditions), out of
        # Beta and "Always" for whoever has nothing stored since 4.3.138 (the
        # owner, 2026-12-29). Shown beside the dual scan
        # (`_build_conditions_group`). Read at every Start. Nothing new is sent.
        from ui.widgets import NoScrollComboBox as _NSC3
        self._i1pro3_conditions_combo = _NSC3(self)
        self._i1pro3_conditions_combo.setObjectName("compact_input")
        self._i1pro3_conditions_combo.setAccessibleName("i1pro3_conditions")
        for _text, _data in ((tr("Always"), True), (tr("Off"), False)):
            self._i1pro3_conditions_combo.addItem(_text, _data)
        self._i1pro3_conditions_combo.setSizeAdjustPolicy(
            _NSC3.SizeAdjustPolicy.AdjustToContents)
        self._i1pro3_conditions_tip = TooltipButton(
            tr("i1Pro 3: M0, M1 and M2 from one scan"),
            i1pro3_conditions_help(), self, min_width=680)
        # THE i1Pro 2 DUAL SCAN (2026-11-18, workflow/dual_scan/session.py): one
        # setting of its own (the owner, 2026-12-27: it leaves
        # Beta), shown on the Measurement page (`_build_measurement_tab`).
        # Built here because the lights' waits below follow it. Read at every
        # Start; it does not depend on the i1Pro 3's setting above.
        from PyQt6.QtWidgets import QLabel as _QL
        from ui.widgets import NoScrollComboBox as _NSC
        from workflow.dual_scan.session import mode_labels as _dual_modes
        self._dual_choice_lbl = _QL(
            tr("{option}:").format(option="X-Rite i1Pro 2"), self)
        self._dual_choice_combo = _NSC(self)
        # the themes' compact box, as the other rows of that page
        self._dual_choice_combo.setObjectName("compact_input")
        self._dual_choice_combo.setAccessibleName("i1pro2_dual_scan")
        for _data, _text in _dual_modes():
            self._dual_choice_combo.addItem(_text, _data)
        self._dual_choice_combo.setSizeAdjustPolicy(
            _NSC.SizeAdjustPolicy.AdjustToContents)
        self._dual_choice_lbl.setBuddy(self._dual_choice_combo)
        self._i1pro2_dual_tip = TooltipButton(
            tr("i1Pro 2: M1 and M2 by a dual scan"), i1pro2_dual_scan_help(),
            self, min_width=680)
        # WHICH INSTRUMENT (the owner, 2026-11-18): what ChromIQ remembers
        # about the instrument the dual scan is for, changed or forgotten
        # here ("ask again"). workflow/dual_scan/instrument_model.py.
        self._dual_model_combo = _NSC(self)
        self._dual_model_combo.setObjectName("compact_input")
        self._dual_model_combo.setAccessibleName("dual_scan_instrument")
        for _text, _data in (
                (tr("Ask before the next measurement"), ""),
                (tr("i1Pro 2"), "i1pro2"),
                (tr("Another instrument (not an i1Pro 2)"), "other")):
            self._dual_model_combo.addItem(_text, _data)
        self._dual_model_combo.setSizeAdjustPolicy(
            _NSC.SizeAdjustPolicy.AdjustToContents)
        self._dual_model_lbl = _QL(tr("Instrument for the dual scan:"), self)
        self._dual_model_lbl.setBuddy(self._dual_model_combo)
        self._dual_model_note = _QL("", self)
        self._dual_model_note.setObjectName("dual_scan_instrument_note")
        self._dual_model_note.setWordWrap(True)
        self._dual_choice_combo.currentIndexChanged.connect(self._dual_follows)
        # 4.3.53: the dual scan's two waits follow the dual scan too
        self._dual_choice_combo.currentIndexChanged.connect(
            self._lights_choices_follow)

        # Konica Minolta FD-9 support (PR #213, written and contributed by
        # lessbones). Restart-to-apply: `workflow.fd9.support` reads it once
        # per run, so the lists built at start-up and the Measure tab agree.
        self._fd9_support_check = QCheckBox(
            tr("Konica Minolta FD-9 support (beta)"), self)
        fd9_support_tip = TooltipButton(
            tr("Konica Minolta FD-9 support (beta)"),
            "\n\n".join((
                tr("FD-9 support was written and contributed by lessbones. "
                   "Thank you!"),
                tr("The Konica Minolta FD-9 is an automatic chart reader. You "
                   "feed it a printed chart, it pulls the sheet in, finds the "
                   "patches by itself and measures them row by row, with no "
                   "ruler and no strips to swipe by hand."),
                tr("ChromIQ talks to the FD-9 directly over your network "
                   "(Ethernet), with its own driver. You do not need any "
                   "Konica Minolta software, and none of it is used. The FD-9 "
                   "has to be switched on and connected to the same network as "
                   "this computer, and no other program may be talking to it "
                   "while ChromIQ measures."),
                tr("What turning this on adds, after a restart of ChromIQ:\n"
                   "  •  Create Chart: “FD-9” in the Instrument list of "
                   "Guided and of Manual. An FD-9 chart uses the ordinary "
                   "layout controls: the paper and the number of pages, and "
                   "in Manual also the patch size and the two gaps, under "
                   "“Expert Options”, in “Patches & spacers”. Guided uses the "
                   "FD-9's layout defaults from Preferences > Chart Layout "
                   "(8 × 8 mm patches with 1 mm gaps, unless you change "
                   "them there). Once you have pressed “Save as Defaults” in "
                   "Create Chart with the FD-9 chosen, Guided keeps the FD-9 "
                   "sizes saved then instead, until you press it again, "
                   "because what you save yourself comes first. Manual's "
                   "“Custom…” paper takes any sheet the FD-9 "
                   "can feed. When a chart has more patches than one sheet "
                   "holds, it is printed on several numbered sheets.\n"
                   "  •  Measure: when an FD-9 chart is loaded, a row with the "
                   "measurement condition (M0, M1 or M2), Resume and “FD-9 "
                   "setup…”, where you enter the FD-9's network address. "
                   "START MEASUREMENT then measures the sheet in the FD-9. "
                   "On a chart "
                   "with several sheets, ChromIQ tells you which sheet to "
                   "insert next, and the FD-9 takes it as soon as the "
                   "previous one is out."),
                tr("The limits of this version:\n"
                   "  •  patches from 6 to 30 mm wide and high, with gaps of "
                   "0 to 5 mm between them (1 mm has been tested most; "
                   "patches that touch, smaller patches and rectangular "
                   "patches have not been tested on paper yet);\n"
                   "  •  sheets from 137 to 330 mm wide and from 170 to 660 mm "
                   "long, measured the way the sheet goes into the FD-9;\n"
                   "  •  only an FD-9 whose measuring sensor reports the "
                   "version 1.0.0.2. This is the version of the sensor inside "
                   "the FD-9, not the FD-9's own firmware version, so it can "
                   "differ from the number the FD-9 shows. ChromIQ checks it "
                   "before every measurement and, rather than guess, stops "
                   "before the FD-9 moves anything when it finds another "
                   "version;\n"
                   "  •  it has been tested on one FD-9, on macOS only, "
                   "including a chart over two sheets."),
                tr("How to feed the sheet: arrow first, with the printed side "
                   "facing up. The FD-9 finds the chart by the four small "
                   "black squares around the patch area, but it cannot tell a "
                   "sheet that is turned round, or a different sheet with the "
                   "same grid, from the right one. So after each sheet, "
                   "ChromIQ compares the readings with the colours the chart "
                   "should have, and stops before saving them when they "
                   "clearly belong to another sheet or to the sheet turned "
                   "round. It cannot always tell, so check the page number "
                   "printed on each sheet, and after measuring look at the "
                   "measured colours next to the expected ones in the Measure "
                   "tab's preview: if many patches are far off, the wrong "
                   "sheet or the wrong way round is the likely reason."),
                tr("If you turn this off again, an FD-9 chart stays as it is, "
                   "and when you press START MEASUREMENT, ChromIQ tells you that it needs "
                   "FD-9 support to measure it."),
                tr("With this off (the default), nothing changes: the FD-9 is "
                   "not offered anywhere and ChromIQ works exactly as before."),
                tr("The change takes effect the next time you start ChromIQ."),
                tr("**Default:** off"))),
            self,
            min_width=680,
        )
        self._fd9_support_restart_hint = QLabel(
            tr("Takes effect after you restart ChromIQ."), self)
        _status_ink(self._fd9_support_restart_hint, "hint", " font-size: 11px;")
        self._fd9_support_restart_hint.setVisible(False)
        self._fd9_support_check.toggled.connect(self._fd9_support_toggled)
        _fd9row = QHBoxLayout()
        _fd9row.addWidget(self._fd9_support_check)
        _fd9row.addStretch()
        _fd9row.addWidget(fd9_support_tip)
        _beta.addLayout(_fd9row)
        _beta.addWidget(self._fd9_support_restart_hint)
        # ...and how an FD-9 chart is turned ON SCREEN (the owner,
        # 2026-11-04): a dependent option, indented under FD-9 support and
        # greyed (keeping its value) while that box is off. Display only, and
        # live: the previews follow it when Preferences closes.
        from workflow.fd9.support import ROTATIONS as _fd9_angles
        self._fd9_rotation_label = QLabel(tr("Turn FD-9 charts on screen:"), self)
        self._fd9_rotation_combo = QComboBox(self)
        for _angle in _fd9_angles:
            self._fd9_rotation_combo.addItem(
                tr("Off") if _angle == 0 else f"{_angle}°", _angle)
        self._fd9_rotation_label.setBuddy(self._fd9_rotation_combo)
        self._fd9_rotation_tip = TooltipButton(
            tr("Turn FD-9 Charts on Screen"), fd9_rotation_help(), self,
            min_width=680)
        _fd9rot = QHBoxLayout()
        _fd9rot.setContentsMargins(28, 0, 0, 0)
        _fd9rot.addWidget(self._fd9_rotation_label)
        _fd9rot.addWidget(self._fd9_rotation_combo)
        _fd9rot.addStretch()
        _fd9rot.addWidget(self._fd9_rotation_tip)
        _beta.addLayout(_fd9rot)
        self._fd9_support_check.toggled.connect(self._fd9_rotation_follow)

        # X-Rite i1iO scanning table (i1iO 2 with an i1Pro 2). Restart to
        # apply, like the FD-9 (`workflow.i1io.support`). Switching it ON asks
        # first, in the profile engine's pattern (`_on_i1io_support_clicked`).
        self._i1io_support_check = QCheckBox(
            tr("X-Rite i1iO support (beta)"), self)
        i1io_support_tip = TooltipButton(
            tr("X-Rite i1iO support (beta)"), i1io_support_help(), self,
            min_width=680)
        self._i1io_support_restart_hint = QLabel(
            tr("Takes effect after you restart ChromIQ."), self)
        _status_ink(self._i1io_support_restart_hint, "hint", " font-size: 11px;")
        self._i1io_support_restart_hint.setVisible(False)
        self._i1io_support_check.toggled.connect(self._i1io_support_toggled)
        self._i1io_support_check.clicked.connect(self._on_i1io_support_clicked)
        _i1iorow = QHBoxLayout()
        _i1iorow.addWidget(self._i1io_support_check)
        _i1iorow.addStretch()
        _i1iorow.addWidget(i1io_support_tip)
        _beta.addLayout(_i1iorow)
        _beta.addWidget(self._i1io_support_restart_hint)
        # ...and its sub-options (4.3.52, the owner, 2026-11-19: "both should be
        # suboptions of the i1io beta option, greyed when it is not active"): built
        # ALWAYS, indented under the Beta, enabled only while its box is ticked, their
        # values shown either way (_i1io_rows_follow). Nothing else greys them
        # (safe-defaults-but-options-open: only the defaults are safe).
        from PyQt6.QtWidgets import QComboBox as _QCB, QLabel as _QL
        from workflow import measurement_messages as _MM
        # 2026-12-01 (Basti): "Guided, step by step measurement" is removed
        _lh_title, _lh_body = _MM.M_I1IO_LOG_HELP.render()
        self._i1io_log_check = QCheckBox(tr("Keep the table's detailed log"), self)
        self._i1io_log_check.setObjectName("i1io_extra_log_check")
        self._i1io_log_tip = TooltipButton(tr("Keep the table's detailed log"), _lh_body,
                                           self, min_width=680)
        _i1iolog = QHBoxLayout()
        _i1iolog.setContentsMargins(28, 0, 0, 0)
        _i1iolog.addWidget(self._i1io_log_check)
        _i1iolog.addStretch()
        _i1iolog.addWidget(self._i1io_log_tip)
        _beta.addLayout(_i1iolog)
        # ...and where its i1Pro 2 is calibrated: the table's tile by default
        # (never asked since the volunteer's table of 17 Nov 2026), the own
        # tile as a choice
        self._i1io_cal_combo = _QCB(self)
        self._i1io_cal_combo.addItem(tr("On the table's white tile (as i1Profiler does)"),
                                     "table tile")
        self._i1io_cal_combo.addItem(tr("On the i1Pro 2's own white tile"), "own tile")
        self._i1io_cal_label = _QL(tr("Calibrate the i1Pro 2 of a table measurement:"), self)
        _i1iocal = QHBoxLayout()
        _i1iocal.setContentsMargins(28, 0, 0, 0)
        _i1iocal.addWidget(self._i1io_cal_label)
        _i1iocal.addWidget(self._i1io_cal_combo)
        _i1iocal.addStretch()
        # review 13, S-8: its help reachable without hovering, as every row around it
        self._i1io_cal_tip = TooltipButton(
            tr("Calibrate the i1Pro 2 of a table measurement:"),
            i1io_cal_place_help(), self)
        _i1iocal.addWidget(self._i1io_cal_tip)
        _beta.addLayout(_i1iocal)
        # ...and D-4b, an option until the owner decides (off): the white
        # scaled to the tile values stored in the table, as i1Profiler does
        self._i1io_stored_white_check = QCheckBox(
            tr("Use the table's stored white tile values (as i1Profiler does)"), self)
        _i1iosw = QHBoxLayout()
        _i1iosw.setContentsMargins(28, 0, 0, 0)
        _i1iosw.addWidget(self._i1io_stored_white_check)
        _i1iosw.addStretch()
        self._i1io_stored_white_tip = TooltipButton(
            tr("Use the table's stored white tile values (as i1Profiler does)"),
            i1io_stored_white_help(), self)
        _i1iosw.addWidget(self._i1io_stored_white_tip)
        _beta.addLayout(_i1iosw)
        # ...and how a table chart starts reading (4.3.45, the owner): the table's own
        # "-p" default, the same value Save as Defaults keeps with a table chart loaded
        self._i1io_pbp_check = QCheckBox(
            tr("Table charts start with “Patch-by-patch mode (-p)” ticked"), self)
        # ...and in the same row (4.3.54, the owner: "an option in the beta section that allows
        # to increase or decrease the speed within a certain frame by a factor"): "Row speed",
        # a factor on the speed of a row read as a strip. One compact field, no new line.
        from core.i1io_row_speed import RANGE as _RSR, STEP as _RSS
        from PyQt6.QtCore import QLocale as _QLoc
        from core.i18n import uses_decimal_comma as _udc
        self._i1io_speed_label = _QL(tr("Row speed:"), self)
        self._i1io_speed_spin = NoScrollDoubleSpinBox(self)
        self._i1io_speed_spin.setObjectName("compact_input")
        self._i1io_speed_spin.setAccessibleName("i1io_table_row_speed_factor")
        self._i1io_speed_spin.setLocale(_QLoc(_QLoc.Language.German) if _udc() else _QLoc.c())
        self._i1io_speed_spin.setRange(*_RSR)
        self._i1io_speed_spin.setDecimals(2)
        self._i1io_speed_spin.setSingleStep(_RSS)
        self._i1io_speed_spin.setPrefix("× ")
        self._i1io_speed_spin.setMinimumWidth(84)
        self._i1io_speed_label.setBuddy(self._i1io_speed_spin)
        self._i1io_speed_tip = TooltipButton(tr("Row speed"), i1io_row_speed_help(), self,
                                             min_width=640)
        _i1iopbp = QHBoxLayout()
        _i1iopbp.setContentsMargins(28, 0, 0, 0)
        _i1iopbp.addWidget(self._i1io_pbp_check)
        _i1iopbp.addSpacing(16)
        _i1iopbp.addWidget(self._i1io_speed_label)
        _i1iopbp.addWidget(self._i1io_speed_spin)
        _i1iopbp.addWidget(self._i1io_speed_tip)
        _i1iopbp.addStretch()
        self._i1io_pbp_tip = TooltipButton(
            tr("Table charts start with “Patch-by-patch mode (-p)” ticked"),
            i1io_table_pbp_help(), self)
        _i1iopbp.addWidget(self._i1io_pbp_tip)
        _beta.addLayout(_i1iopbp)
        # ...and item 80b (2026-11-29, ON by default since 2026-11-30): a strip row refused only for its
        # readings is read patch by patch by itself, once, instead of asking. Its explanation is
        # behind the (i) only (Basti, 25 Nov 2026: no text under a control)
        self._i1io_auto_patch_check = QCheckBox(
            tr("If a row cannot be read as a strip, read it patch by patch automatically"), self)
        self._i1io_auto_patch_check.setAccessibleName("i1io_table_auto_patch_fallback")
        _i1ioap = QHBoxLayout()
        _i1ioap.setContentsMargins(28, 0, 0, 0)
        _i1ioap.addWidget(self._i1io_auto_patch_check)
        _i1ioap.addStretch()
        self._i1io_auto_patch_tip = TooltipButton(
            tr("If a row cannot be read as a strip, read it patch by patch automatically"),
            i1io_auto_patch_help(), self)
        _i1ioap.addWidget(self._i1io_auto_patch_tip)
        _beta.addLayout(_i1ioap)
        self._i1io_support_check.toggled.connect(self._i1io_rows_follow)
        self._i1io_rows_follow()

        # X-Rite i1iSis family charts (ChromIQ's layout, measured in
        # i1Profiler). Restart to apply, like the i1iO (`workflow.isis.
        # support`). Switching it ON asks first (`_on_isis_charts_clicked`).
        self._isis_charts_check = QCheckBox(
            tr("X-Rite i1iSis charts (beta)"), self)
        isis_charts_tip = TooltipButton(
            tr("X-Rite i1iSis charts (beta)"), isis_charts_help(), self,
            min_width=680)
        self._isis_charts_restart_hint = QLabel(
            tr("Takes effect after you restart ChromIQ."), self)
        _status_ink(self._isis_charts_restart_hint, "hint", " font-size: 11px;")
        self._isis_charts_restart_hint.setVisible(False)
        self._isis_charts_check.toggled.connect(self._isis_charts_toggled)
        self._isis_charts_check.clicked.connect(self._on_isis_charts_clicked)
        _isisrow = QHBoxLayout()
        _isisrow.addWidget(self._isis_charts_check)
        _isisrow.addStretch()
        _isisrow.addWidget(isis_charts_tip)
        _beta.addLayout(_isisrow)
        _beta.addWidget(self._isis_charts_restart_hint)
        # ...and its sub-option (a first try, 2026-12-04): START on an i1iSis
        # chart drives the i1iSis from ChromIQ. Off (the default) changes
        # nothing; greyed, its value shown, while the i1iSis box is unticked.
        self._isis_drive_check = QCheckBox(
            tr("Measure with the i1iSis from ChromIQ (first try)"), self)
        self._isis_drive_check.setObjectName("isis_drive_check")
        self._isis_drive_tip = TooltipButton(
            tr("Measure with the i1iSis from ChromIQ (first try)"),
            isis_drive_help(), self, min_width=680)
        _isisdrive = QHBoxLayout()
        _isisdrive.setContentsMargins(28, 0, 0, 0)
        _isisdrive.addWidget(self._isis_drive_check)
        _isisdrive.addStretch()
        _isisdrive.addWidget(self._isis_drive_tip)
        _beta.addLayout(_isisdrive)
        self._isis_charts_check.toggled.connect(self._isis_drive_follows)

        # Barbieri Spectro 100xy charts (ChromIQ's layout, measured in
        # Barbieri's own program). Restart to apply, like the i1iSis
        # (`workflow.barbieri.support`). Switching it ON asks first
        # (`_on_barbieri_charts_clicked`).
        self._barbieri_charts_check = QCheckBox(
            tr("Barbieri Spectro 100xy (beta)"), self)
        barbieri_tip = TooltipButton(
            tr("Barbieri Spectro 100xy (beta)"), barbieri_charts_help(), self,
            min_width=680)
        self._barbieri_charts_restart_hint = QLabel(
            tr("Takes effect after you restart ChromIQ."), self)
        _status_ink(self._barbieri_charts_restart_hint, "hint",
             " font-size: 11px;")
        self._barbieri_charts_restart_hint.setVisible(False)
        self._barbieri_charts_check.toggled.connect(
            self._barbieri_charts_toggled)
        self._barbieri_charts_check.clicked.connect(
            self._on_barbieri_charts_clicked)
        _barbrow = QHBoxLayout()
        _barbrow.addWidget(self._barbieri_charts_check)
        _barbrow.addStretch()
        _barbrow.addWidget(barbieri_tip)
        _beta.addLayout(_barbrow)
        _beta.addWidget(self._barbieri_charts_restart_hint)

        # Custom page size in inches or pixels, and high resolution (#215).
        # Restart to apply, like the instrument Betas (`workflow.page_output.
        # support`): the panel's fields and ranges are built once.
        self._page_output_check = QCheckBox(
            tr("Custom page size in inches or pixels, and high resolution "
               "(beta)"), self)
        page_output_tip = TooltipButton(
            tr("Custom page size in inches or pixels, and high resolution "
               "(beta)"), page_output_help(), self, min_width=680)
        self._page_output_restart_hint = QLabel(
            tr("Takes effect after you restart ChromIQ."), self)
        _status_ink(self._page_output_restart_hint, "hint", " font-size: 11px;")
        self._page_output_restart_hint.setVisible(False)
        self._page_output_check.toggled.connect(self._page_output_toggled)
        _porow = QHBoxLayout()
        _porow.addWidget(self._page_output_check)
        _porow.addStretch()
        _porow.addWidget(page_output_tip)
        _beta.addLayout(_porow)
        _beta.addWidget(self._page_output_restart_hint)

        # THE SPLASH ESCAPE HATCH, WITH A ROW OF ITS OWN.
        #
        # The setting existed and the changelog told users to reach for it, but
        # there was nothing on screen to reach for (Basti). A switch nobody can
        # find is not a switch.
        self._splash_classic_check = QCheckBox(
            tr("Classic splash screen"), self)
        splash_classic_tip = TooltipButton(
            tr("Classic splash screen"),
            tr("The splash screen is the small ChromIQ picture that appears "
               "while the app is starting up. It is there so you can see that "
               "your click worked and the app is on its way — starting takes a "
               "few seconds, and without it the screen just sits there and you "
               "wonder whether anything happened.\n\n"
               "ChromIQ now draws that picture itself. It used to let the "
               "toolkit it is built on do it, and that turned out to cost a "
               "full second of every single start-up: the toolkit waits for the "
               "screen to confirm the picture is up, gives up after a second, "
               "and carries on anyway. The picture is exactly the same one — it "
               "simply appears sooner and stops holding the rest of the app up.\n\n"
               "Switching this on brings the old way back, and with it that "
               "extra second on every start.\n\n"
               "There is only one reason to do that: if the splash is "
               "misbehaving for you. If it never appears, or turns up in an odd "
               "place or on the wrong screen, or refuses to go away when the "
               "main window opens — switch this on so you can work, and please "
               "tell us what you saw. That is a fault we would rather fix than "
               "leave you living with.\n\n"
               "The change takes effect the next time you start ChromIQ."))
        _sprow = QHBoxLayout()
        _sprow.addWidget(self._splash_classic_check)
        _sprow.addStretch()
        _sprow.addWidget(splash_classic_tip)
        _beta.addLayout(_sprow)

        # Everything that used to follow here on the Beta tab moved to
        # Preferences -> Measurement (Knut + Sebastian, 2026-08-13: the
        # chart-reading engine and its companions have outgrown Beta; only
        # the profile engine is still experimental). The rows are built
        # here, in their original order, into a container the Measurement
        # tab places FIRST -- above its pace introduction.
        self._measure_engine_block = QWidget(self)
        _meas = QVBoxLayout(self._measure_engine_block)
        _meas.setContentsMargins(0, 0, 0, 0)
        # Tighter than the page's 12: seven rows moved in above the pace
        # section, and the tab should still fit a normal window height.
        _meas.setSpacing(6)

        # Chart-reading engine (#126) — Measure tab beta. A checkbox, mirroring
        # the profile-engine toggle above it (Knut): ON = ChromIQ engine.
        self._chartread_engine_check = QCheckBox(
            tr("ChromIQ chart-reading engine"), self)
        from core import instrument_waits as _iw_tip
        chartread_engine_tip = TooltipButton(
            tr("ChromIQ Chart-Reading Engine"),
            tr("Chooses which program reads your chart on the Measure tab: "
               "ChromIQ's own chart-reading engine, or chartread, the program "
               "that comes with ArgyllCMS.\n\n"
               "**If unsure:** leave it on. The measured values are worked "
               "out by the same ArgyllCMS code either way, and the "
               "measurement file has the same format.\n\n"
               "**What the ChromIQ engine adds:**\n"
               "• **Your readings are saved after every strip.** If the "
               "connection breaks or the computer goes off, you lose the "
               "strip you were reading and nothing else.\n"
               "• **You see what was measured.** The preview fills in patch "
               "by patch and shows the measured colour beside the expected "
               "one, so that a mistake is easy to see.\n"
               "• **You can jump to any strip** by clicking it in the "
               "preview, for example to read it again.\n"
               "• **It notices mistakes:** a strip that looks like another "
               "one (“Check for a wrong strip” on the Measure tab), readings "
               "that are one patch off, and a strip that you read too fast. "
               "The last one works only here, because only the engine tells "
               "ChromIQ the exact moment the instrument begins to read.\n"
               "• **It plays only the sounds you chose.** The other program "
               "also beeps by itself, and ChromIQ cannot switch those beeps "
               "off.\n\n"
               "**When to switch it off:** if your instrument does not work "
               "with it, or if you want to compare it with plain ArgyllCMS. "
               "You can change this at any time, and even continue a "
               "measurement that was started the other way.\n\n"
               "**What is different for the instrument:** almost nothing. "
               "After the lamp of an i1Pro 2 goes off, the engine waits "
               "{i1pro2} s before it takes its reading in the dark, and "
               "ArgyllCMS waits {argyll} s. You can change the wait in "
               "Preferences > Beta. Everything else comes only from options "
               "you choose yourself: for an i1Pro 2 the lights, the ruler "
               "check and the margin tolerance in Preferences > Beta, and M1 "
               "or M2 by a dual scan; for an i1Pro 3 the lights, also in "
               "Preferences > Beta. The ⓘ "
               "of each says what it changes.\n\n"
               "**If the engine cannot be used:** ChromIQ uses chartread by "
               "itself and says so in the log. That happens if the engine is "
               "missing, if it cannot start your instrument, or if the "
               "instrument reads whole sheets and the option below is off.\n\n"
               "**Default:** on").format(
                # 4.3.116 (issue 226): the waits from their one table
                i1pro2=decimal_text(_iw_tip.I1PRO2_LAMP_OFF.default_s, 1),
                argyll=decimal_text(_iw_tip.LAMP_OFF.default_s, 1)),
            self,
            min_width=680,
        )
        _cr_row = QHBoxLayout()
        _cr_row.addWidget(self._chartread_engine_check)
        _cr_row.addStretch()
        _cr_row.addWidget(chartread_engine_tip)
        _meas.addLayout(_cr_row)

        # XY / chart-reader engine support (opt-in). Sits right under the engine
        # toggle. Off by default → these niche instruments use stock chartread.
        self._engine_all_modes_check = QCheckBox(
            tr("Also read the SpectroScan with the engine (beta)"),
            self)
        engine_all_modes_tip = TooltipButton(
            tr("Read the SpectroScan with the engine (beta)"),
            tr("The GretagMacbeth SpectroScan is a table with a motor that "
               "moves the instrument from patch to patch. With this on, "
               "ChromIQ's own chart-reading engine reads it. The preview then "
               "shows the measured colours, and your readings are saved after "
               "every sheet.\n\n"
               "**If unsure:** leave it off, also if you own a SpectroScan. "
               "ArgyllCMS's own program chartread then reads it.\n\n"
               "**This has not been tried on a real SpectroScan yet.** If you "
               "own one and want to help, switch it on, measure a chart you "
               "have measured before, and compare the two. If anything looks "
               "wrong, switch it off again.\n\n"
               "It needs the chart-reading engine above. For nearly every "
               "other instrument it changes nothing. The one exception is an "
               "X-Rite DTP20 with a chart stored in its memory: the engine "
               "would read that too, and this has not been tried either.\n\n"
               "**Default:** off"),
            self,
            min_width=680,
        )
        _xy_row = QHBoxLayout()
        _xy_row.addWidget(self._engine_all_modes_check)
        _xy_row.addStretch()
        _xy_row.addWidget(engine_all_modes_tip)
        _meas.addLayout(_xy_row)

        # A Calibrate button beside Stop (Knut #182 5965478577, Basti
        # 5965500670). Off by default: K does the same at any time. The
        # tooltip claims nothing about drift that ArgyllCMS does not say
        # itself (challenge 2026-10-03, section 5): Argyll asks for a
        # calibration only when a measurement starts, and never forces one
        # mid-chart.
        self._calibrate_button_check = QCheckBox(
            tr("Show a Calibrate button while measuring"), self)
        calibrate_button_tip = TooltipButton(
            tr("Calibrate button"),
            tr("Adds a button beside Stop on the Measure tab that lets the "
               "instrument measure its white tile again while you are in the "
               "middle of a chart.\n\n"
               "ChromIQ asks for this white tile calibration when a "
               "measurement starts. During a long measurement the instrument "
               "can warm up, and its readings can change a little. Then you "
               "can calibrate it again between two strips or patches, without "
               "ending the measurement.\n\n"
               "**If unsure:** leave it off. The K key does the same at any "
               "time, with or without the button.\n\n"
               "It works with the ChromIQ chart-reading engine, but not with "
               "the CR30 or with instruments that read whole sheets by "
               "themselves.\n\n"
               "**Default:** off"),
            self,
            min_width=520,
        )
        _cal_row = QHBoxLayout()
        _cal_row.addWidget(self._calibrate_button_check)
        _cal_row.addStretch()
        _cal_row.addWidget(calibrate_button_tip)
        _meas.addLayout(_cal_row)
        # Needs the engine: stock chartread has no calibrate between strips.
        self._chartread_engine_check.toggled.connect(
            self._calibrate_button_check.setEnabled)


        # THE MISREAD TESTS, ONE TABLE (beta 17, #182: Knut 6082015002, the
        # layout approved in 6084176226). Built by _build_misread_table, here
        # so its boxes exist as early as before; placed in its own titled
        # section below the single options by _build_measurement_tab (Basti,
        # 2026-10-25).
        self._misread_section = self._build_misread_table()

        # Automatic calibration retries (#126, mavtop): how many times a failed
        # instrument calibration is retried before giving up.
        self._cal_retries_spin = NoScrollSpinBox(self)
        self._cal_retries_spin.setRange(0, 20)
        self._cal_retries_spin.setFixedWidth(110)
        _car_row = QHBoxLayout()
        _car_row.addWidget(QLabel(
            tr("Retry a failed calibration up to:"), self))
        _car_row.addWidget(self._cal_retries_spin)
        _car_row.addWidget(QLabel(tr("times"), self))
        _car_row.addStretch()
        _car_row.addWidget(TooltipButton(
            tr("Automatic calibration retries"),
            tr("How often ChromIQ tries the white tile calibration again by "
               "itself when it fails.\n\n"
               "Before every measurement, the instrument reads a white tile "
               "to calibrate itself. Sometimes that fails the first time and "
               "works the second time. It happens most with an older i1Pro: "
               "its lamp needs a strong current to light, and an aged lamp or "
               "a weak USB port may not manage it at once.\n\n"
               "**While ChromIQ tries again,** leave the instrument where it "
               "is. ChromIQ waits a moment between two tries and writes each "
               "one into the log.\n\n"
               "**If unsure:** leave it at 3. That makes four tries in all.\n\n"
               "**When to change it:** if an old lamp needs more tries, "
               "choose a higher number, for example 10. With 0, ChromIQ does "
               "not try again by itself.\n\n"
               "If every try fails, ChromIQ tells you. Where it can, it goes "
               "on with ArgyllCMS's own program chartread.\n\n"
               "This works only with the ChromIQ chart-reading engine.\n\n"
               "**Default:** 3"),
            self,
            min_width=620))
        _meas.addLayout(_car_row)

        # Faster instrument connection: skip Argyll's slow serial-port probe.
        self._fast_connect_check = QCheckBox(
            tr("Faster instrument connection"), self)
        _fc_row = QHBoxLayout()
        _fc_row.addWidget(self._fast_connect_check)
        _fc_row.addStretch()
        _fc_row.addWidget(TooltipButton(
            tr("Faster instrument connection"),
            tr("Makes the connection to your instrument faster. Without it, "
               "there can be a pause of about ten seconds between pressing "
               "START MEASUREMENT and the first question about calibration.\n\n"
               "**If unsure:** leave it on.\n\n"
               "**Switch it off if ChromIQ does not find your instrument,** "
               "although it is plugged in. On some computers, mostly older "
               "Macs, this option is the reason. You then wait a few seconds "
               "longer at the start, and nothing else changes. The window "
               "that tells you that no instrument was found has the same "
               "switch.\n\n"
               "**Where the pause comes from:** before ArgyllCMS looks at "
               "your USB instrument, it tries every serial port of the "
               "computer, because very old instruments use one. Most Macs and "
               "some Linux computers have such ports for Bluetooth, with no "
               "instrument behind them. With this on, ChromIQ skips these. An "
               "old instrument on a USB adapter is still found, and your "
               "measured values do not change.\n\n"
               "**Default:** on"),
            self))
        _meas.addLayout(_fc_row)

        # Misalignment safety net (#50, opt-in): warn when a strip fits
        # dramatically better shifted by a patch (a likely one-off misread).
        self._safenet_check = QCheckBox(
            tr("Warn me if a strip looks misaligned"), self)
        _sn_row = QHBoxLayout()
        _sn_row.addWidget(self._safenet_check)
        _sn_row.addStretch()
        _sn_row.addWidget(TooltipButton(
            tr("Misalignment safety net"),
            tr("A safety net for a reading slip that is easy to miss: sometimes "
            "a hand-held instrument locks onto a strip one patch too early "
            "or too "
            "late, for example when it starts on the blank paper before the "
            "first patch. Every patch in that strip is then filed one position "
            "out, and the last one reads the empty paper. The colours still get "
            "saved, so without a warning you might not notice until the profile "
            "looks off.\n\n"
            "With this turned on, after each strip ChromIQ quietly checks "
            "whether the reading would fit the chart much better shifted by a "
            "patch or two, in either direction of the swipe. If it clearly "
            "would, it stops and tells you, and offers to jump straight back "
            "and re-measure just that one strip. Your other strips and "
            "everything read so far are untouched. On an i1Pro 2 whose ruler "
            "ChromIQ reads, this switch also covers the check for a skipped "
            "patch.\n\n"
            "**It is deliberately cautious:** a printed colour never matches "
            "the chart's design exactly, so it only speaks up when shifting "
            "the strip by a patch or two at least halves its difference from "
            "the chart, and the shifted strip then fits the chart as well as "
            "a real print does. A normal good read, where vivid colours "
            "naturally differ from the design, does not trigger it. It only "
            "ever warns; it never changes your measurements on its own. The "
            "readings of a strip it flags never turn a patch yellow and never "
            "confirm another patch, also when you resume the measurement "
            "later.\n\n"
            "Most misreads are already caught by the ‘wrong strip’ warning; "
            "this catches the subtler one-patch slips that get past it. Turn "
            "it off only if it warns about strips you know were read "
            "correctly. It works with ChromIQ's own measuring engine; "
            "ArgyllCMS's chartread has no such check.\n\n"
            "**Default:** on"),
            self))
        _meas.addLayout(_sn_row)

        # Measurement progress bar (#153, Knut). Directly below the misalignment
        # box, with a blank line after it to separate it from the reading-speed
        # topic that follows — his layout, and it reads better for it.
        self._progress_bar_check = QCheckBox(
            tr("Show measurement progress bar"), self)
        _pb_row = QHBoxLayout()
        _pb_row.addWidget(self._progress_bar_check)
        _pb_row.addStretch()
        _pb_row.addWidget(TooltipButton(
            tr("Measurement progress bar"),
            tr("Shows how much of the chart you have measured: a percentage "
               "above the chart preview, and a green bar that fills from left "
               "to right.\n\n"
               "It counts patches, not strips, so it is right for whole "
               "strips and for single patches. If you read a patch again, the "
               "number does not change, because that patch was counted "
               "already.\n\n"
               "If you open a chart that you have measured in part, the bar "
               "starts where you stopped. Without a measurement, or if its "
               "file cannot be read, it shows 0.0%.\n\n"
               "**If unsure:** leave it on.\n\n"
               "**Default:** on"),
            self))
        _meas.addLayout(_pb_row)

        # (The measurement-report options moved to their own Reports tab, Knut.)
        _beta.addStretch()

        if is_windows():
            # #205 (4.3.8): Windows has ChromIQ's own route too, and the same
            # switch; the dialog stays the default
            native_label = tr("Use default Windows printer dialog")
            native_body = tr(
                "When this is ticked (the default), clicking Print on the Print Chart "
                "tab opens the familiar Windows print dialog. You choose the printer, "
                "paper and quality there, just as in any other program.\n\nWindows "
                "printer drivers usually adjust colours to make photos look nicer. For "
                "a profiling chart that must not happen, so switch the colour "
                "adjustment off in the printer's Properties window before printing. "
                "The Print Chart tab shows where to find this setting on Epson, Canon "
                "and HP printers. ChromIQ prints the chart at exactly 100% size, "
                "centred on the paper: choose a paper size the chart fits on. If the "
                "chart is larger, ChromIQ tells you instead of shrinking it.\n\nWhen "
                "this is unticked, ChromIQ prints the chart itself, without a dialog. "
                "You choose the printer, the paper size and, where the printer offers "
                "them, the media type and quality directly on the Print Chart tab.\n  • "
                "A PostScript printer receives the chart directly from ChromIQ. "
                "(PostScript is a printer language that many office, large-format and "
                "professional photo printers understand.) The printer driver is "
                "bypassed, so nothing can adjust the colours on the way: the printer "
                "gets the chart's own RGB, CMYK or ink values, at exactly 100% size. "
                "This also works for CMYK and multi-ink charts.\n  • Most home and "
                "photo inkjet printers do not understand PostScript. For those, an RGB "
                "chart still goes through the Windows print dialog. A CMYK or "
                "multi-ink chart cannot be printed on such a printer without its "
                "colours being changed, so ChromIQ tells you and does not print "
                "it.\n\n**Default:** on")
        else:
            native_label = tr("Use default macOS printer dialog")
            native_body = tr(
                "When enabled, clicking Print in the Print Chart tab opens the standard\n"
                "macOS print dialog instead of ChromIQ's built-in PostScript / CUPS pipeline.\n\n"
                "ChromIQ sets application colour matching for you and attaches the paper "
                "profile of the medium you choose; you do not need to change colour "
                "settings in the dialog.\n\n"
                "The dialog works with any printer: where the driver has paper profiles, "
                "its own dialog chooses one. ChromIQ's own route knows the paper profiles "
                "of the Canon and Epson models whose drivers it can read or which it has "
                "measured, and learns any other model one paper type at a time, from a "
                "print through this dialog.")
        self._native_print_check = QCheckBox(native_label, self)
        native_tip = TooltipButton(native_label, native_body, self, min_width=620)

        self._pdf_fallback_check = QCheckBox(
            tr("Exact-size PDF fallback (ChromIQ printing)"), self
        )
        pdf_fallback_tip = TooltipButton(
            tr("Exact-size PDF fallback"),
            tr("Applies only when \"Use default macOS printer dialog\" is off, so "
            "that ChromIQ sends the chart straight to the printer queue. The macOS "
            "printer dialog stays ChromIQ's default way of printing and never uses "
            "this option.\n\n"
            "ChromIQ first sends a chart as PostScript (a Canon or Epson gets the "
            "TIFF or this PDF directly). Most home and photo printers do not "
            "understand PostScript, so macOS rejects it and ChromIQ resends the "
            "chart in another format:\n\n"
            "  • ON (the default): resend as a PDF built by ChromIQ with the chart "
            "placed at exactly 100% scale. Anything that would fall into the "
            "printer's unprintable margin is simply cut off (charts keep "
            "white margins there, so nothing of value is lost). This matches "
            "how Apple's ColorSync Utility prints.\n\n"
            "  • OFF: resend as a plain TIFF. macOS then decides the size "
            "itself and SHRINKS a full-page chart so it fits inside the "
            "printer's margins (measured: by 1.5% to 8.5%, depending on the "
            "printer and the paper size). The printed patches end up "
            "slightly smaller and shifted compared to the on-screen layout.\n\n"
            "Colour is unaffected either way: both formats reach the printer "
            "without any colour conversion.\n\n"
            "Greyed out while the macOS printer dialog is enabled, because no "
            "fallback is involved on that path."),
            self,
            min_width=620,
        )

        self._confirm_print_check = QCheckBox(
            tr("Confirm print settings before printing"), self
        )
        if is_windows():
            # #205: the same window on ChromIQ's own Windows route, which has
            # no CUPS
            confirm_body = tr(
                "When this is ticked, ChromIQ shows a summary before every print, so "
                "you can check everything once more before paper and ink are used:\n\n  "
                "• Printer, paper size, media type, quality and paper tray\n  • Whether "
                "the chart is printed upright or turned (chosen automatically)\n  • "
                "That double-sided printing and colour management are switched off\n  • "
                "Any problem ChromIQ noticed, for example a chart that is larger than "
                "the paper\n\nThe summary appears when ChromIQ prints the chart itself "
                "(\"Use default Windows printer dialog\" unticked). With the Windows "
                "print dialog, the dialog itself is where you check your "
                "settings.\n\nHighly recommended: a profiling chart printed with the "
                "wrong settings wastes expensive paper and ink.")
        else:
            # SAID THE WAY THE WINDOWS ONE SAYS IT (Basti, 2026-10-25: the
            # evenness rule): when the summary appears, that the box is greyed
            # out while the macOS dialog is on and keeps its tick, no em dash.
            confirm_body = tr(
                "When this is ticked, ChromIQ shows a summary before every print, so "
                "you can check everything once more before paper and ink are used:\n\n  "
                "• Printer, paper size, media type, quality, paper tray and borderless "
                "printing\n  • Whether the chart is printed upright or turned (chosen "
                "automatically)\n  • That double-sided printing and colour management "
                "are switched off\n  • Any problem ChromIQ noticed, for example a paper "
                "size that does not match the chart\n\nThe summary appears when ChromIQ "
                "prints the chart itself (\"Use default macOS printer dialog\" "
                "unticked). While that option is ticked, this one is greyed out, "
                "because the macOS print dialog is then where you check your "
                "settings. It keeps its tick, so the summary comes back as soon as you "
                "untick the macOS dialog.\n\nHighly recommended: a profiling chart "
                "printed with the wrong settings wastes expensive paper and ink.")
        confirm_tip = TooltipButton(
            tr("Confirm Print Settings"), confirm_body, self, min_width=560)

        # The CUPS preflight summary and the PDF fallback only apply to
        # ChromIQ's own print pipeline. When the macOS print dialog is in use,
        # that dialog is the confirmation step and no lp fallback ever runs,
        # so grey both options out.
        self._native_print_check.toggled.connect(self._sync_print_path_options)

        self._declutter_check = QCheckBox(
            tr("Declutter files when loading from legacy folders"), self)
        declutter_tip = TooltipButton(
            tr("Declutter Files When Loading From Legacy Folders"),
            tr("Newer ChromIQ versions keep each project folder tidy by grouping "
               "the extra paperwork into a few sub-folders — reports (quality "
               "checks and measurement reports), exports (files for other "
               "programs) and cache (temporary tool files). Older projects, made "
               "before this tidy-up existed, keep everything loose in one folder.\n\n"
               "When this option is ON (the default), opening a file from such an "
               "old folder — a profile, a chart, a measurement, a scan target — "
               "quietly sorts those loose ChromIQ files into the right sub-folders "
               "first, creating them if needed, so the folder ends up as neat as a "
               "brand-new project. Then the file you asked for opens as usual.\n\n"
               "**It is completely safe:** only files ChromIQ itself made are moved, "
               "and only into sub-folders — nothing is renamed, nothing is "
               "deleted, your own files and the chart's core files are never "
               "touched, and a folder with nothing to tidy is left exactly as it "
               "was.\n\n"
               "Turn it OFF if you'd rather ChromIQ never rearrange anything when "
               "you open a file."),
            self,
            min_width=600,
        )
        self._declutter_tip = declutter_tip

        self._splash_check = QCheckBox(
            tr("Show the splash screen on startup"), self
        )
        splash_tip = TooltipButton(
            tr("Show the Splash Screen on Startup"),
            tr("When you launch ChromIQ, it briefly shows a small branded "
            "\"splash\" window — the ChromIQ name and version — while the main "
            "window is being built behind it. It's the app's way of saying "
            "\"I'm starting up\" so the screen isn't blank during the short "
            "moment before the window appears.\n\n"
            "When this option is ON (the default), that splash screen is shown "
            "each time you start the app.\n\n"
            "When OFF, ChromIQ skips the splash entirely and goes straight to "
            "building the main window. Nothing else changes — the app starts "
            "exactly the same way and takes the same amount of time; you simply "
            "don't see the branding screen first. Turn it off if you prefer a "
            "quieter, no-frills launch.\n\n"
            "This takes effect the next time you start ChromIQ."),
            self,
            min_width=560,
        )

        # Collect the options that apply on this platform, in order, then place
        # them two per row. Platform-specific options are simply omitted (rather
        # than hidden) so they leave no empty cell in the grid.
        bh_cells = [
            _bh_cell(self._restore_tab_check, restore_tab_tip),
            _bh_cell(self._restore_session_check, restore_session_tip),
            _bh_cell(self._update_notify_check, update_notify_tip),
            _bh_cell(self._themed_colors_check, themed_colors_tip),
            _bh_cell(self._show_location_check, show_location_tip),
            _bh_cell(self._hide_log_check, hide_log_tip),
            _bh_cell(self._show_argyll_cmds_check, show_argyll_cmds_tip),
            _bh_cell(self._native_files_check, native_files_tip),
            _bh_cell(self._cal_mode_check, cal_tip),
            _bh_cell(self._declutter_check, declutter_tip),
            _bh_cell(self._splash_check, splash_tip),
        ]
        # THE PRINT OPTIONS HAVE THEIR OWN TAB, AND REFINEMENT AND AVERAGING
        # LIVE ON MEASUREMENT (Basti, 2026-10-25). They are built here, where
        # they always were, and placed by _build_printing_tab and
        # _build_measurement_tab; the loop below still hides whichever of them
        # a platform does not place.
        self._native_print_tip = native_tip
        self._pdf_fallback_tip = pdf_fallback_tip
        self._confirm_print_tip = confirm_tip
        self._refine_tip = refine_tip
        self._averaging_tip = averaging_tip

        for i, cell in enumerate(bh_cells):
            bh.addWidget(cell, i // 2, i % 2)

        # (Whichever print option a platform does not place is hidden by
        # _build_printing_tab, once the tab has placed the others.)

        layout.addWidget(behaviour_grp)

        # ---- Appearance & Language ----
        # "&&" — QGroupBox treats a single "&" as a mnemonic marker.
        # Same two-column grid geometry as the Behaviour section above so the
        # cells line up visually.
        appearance_grp = QGroupBox(tr("Appearance && Language"), self)
        ap = QGridLayout(appearance_grp)
        ap.setHorizontalSpacing(100)
        ap.setColumnStretch(0, 1)
        ap.setColumnStretch(1, 1)

        def _ap_cell(label: str, combo: NoScrollComboBox,
                     tooltip: TooltipButton) -> QWidget:
            cell = QWidget(self)
            row = QHBoxLayout(cell)
            row.setContentsMargins(0, 0, 0, 0)
            row.addWidget(QLabel(label, self))
            row.addWidget(combo)
            row.addStretch()
            row.addWidget(tooltip)
            return cell

        self._appearance_combo = NoScrollComboBox(self)
        # data values map combo index -> setting string
        self._appearance_combo.addItem(tr("System (Auto)"), "auto")
        self._appearance_combo.addItem(tr("Light"),        "light")
        self._appearance_combo.addItem(tr("Dark"),         "dark")
        # APPENDED, not inserted. The combo stores its setting as item DATA, so
        # the order is free — but the three that shipped keep their positions,
        # because a user reaching for the second entry should still find Light.
        self._appearance_combo.addItem(tr("Neutral"),      "neutral")
        self._appearance_combo.setMinimumWidth(180)
        self._appearance_combo.currentIndexChanged.connect(self._on_appearance_preview)
        appearance_tip = TooltipButton(
            tr("Appearance"),
            tr("Switches the entire app between its visual themes.\n\n"
            "  • System (Auto) — follow your macOS Appearance setting and "
            "react if you change it while ChromIQ is running.\n"
            "  • Light — force the light theme even if your system is dark.\n"
            "  • Dark  — force the dark theme even if your system is light.\n"
            "  • Neutral — a light grey workspace with no colour in it, so "
            "nothing around a preview or a gamut view tints your judgement of "
            "it. System (Auto) never chooses this one; ask for it here.\n\n"
            "Changes preview instantly. Click OK to keep them, or Cancel to revert."),
            self,
            min_width=520,
        )

        self._language_combo = NoScrollComboBox(self)
        from core.i18n import available_languages
        for code, native_name in available_languages():
            self._language_combo.addItem(native_name, code)
        self._language_combo.setMinimumWidth(180)
        self._language_combo.currentIndexChanged.connect(self._on_language_changed)
        language_tip = TooltipButton(
            tr("Language"),
            tr("Choose the language for everything ChromIQ shows you — menus, "
            "buttons, dialogs, help texts and tooltips.\n\n"
            "The change takes effect the next time you start ChromIQ, so "
            "nothing on screen jumps around mid-session.\n\n"
            "Output from the ArgyllCMS tools in the log view stays in "
            "English — it comes from the tools themselves, not from ChromIQ."),
            self,
            min_width=520,
        )

        ap.addWidget(_ap_cell(tr("Theme:"), self._appearance_combo,
                              appearance_tip), 0, 0)
        ap.addWidget(_ap_cell(tr("Language:"), self._language_combo,
                              language_tip), 0, 1)

        # The paper's edge in the chart previews (promised on the forum,
        # 2026-12-04): off by default since 4.3.93; display only, never printed.
        self._paper_edge_cb = QCheckBox(
            tr("Show the paper edge in the preview"), self)
        from ui.tiff_preview import paper_edge_chosen
        self._paper_edge_cb.setChecked(paper_edge_chosen())
        paper_edge_tip = TooltipButton(
            tr("Show the Paper Edge"),
            tr("Draws a thin grey line where the paper ends in every chart "
               "preview (Create Chart, Print Chart and Measure), so you can "
               "see the sheet's real size when its white margin is narrow. "
               "It is only shown on screen: the chart files and the printed "
               "sheet never contain it. Off by default: tick it to show the "
               "line."),
            self, min_width=520)
        pe_cell = QWidget(self)
        pe_row = QHBoxLayout(pe_cell)
        pe_row.setContentsMargins(0, 0, 0, 0)
        pe_row.addWidget(self._paper_edge_cb)
        pe_row.addStretch()
        pe_row.addWidget(paper_edge_tip)
        ap.addWidget(pe_cell, 2, 0)

        self._language_restart_hint = QLabel(
            tr("Takes effect after you restart ChromIQ."), self)
        _status_ink(self._language_restart_hint, "hint", " font-size: 11px;")
        self._language_restart_hint.setVisible(False)
        ap.addWidget(self._language_restart_hint, 1, 0, 1, 2)

        layout.addWidget(appearance_grp)
        layout.addStretch()

        self._tabs.addTab(self._scroll_wrap(general_page), tr("General"))
        self._tabs.addTab(self._scroll_wrap(self._build_margin_thresholds_tab()),
                          tr("Instrument Limits"))
        self._chart_layout_tab_widget = self._build_chart_layout_tab()
        self._tabs.addTab(self._chart_layout_tab_widget, tr("Chart Layout"))
        self._tabs.addTab(self._scroll_wrap(self._build_scanner_tab()),
                          tr("Scanner Limits"))
        self._tabs.addTab(self._scroll_wrap(self._build_paths_tab()),
                          tr("Paths"))
        self._tabs.addTab(self._scroll_wrap(self._build_reports_tab()),
                          tr("Reports"))
        self._tabs.addTab(self._scroll_wrap(self._build_measurement_tab()),
                          tr("Measurement"))
        self._tabs.addTab(self._scroll_wrap(self._build_printing_tab()),
                          tr("Printing"))
        self._tabs.addTab(self._scroll_wrap(self._build_sounds_tab()),
                          tr("Sounds"))
        self._tabs.addTab(self._scroll_wrap(self._build_licences_tab()),
                          tr("Licences"))
        self._tabs.addTab(self._scroll_wrap(self._beta_page), tr("Beta"))
        # THE TAB KEY FOLLOWS THE PAGE, TOP TO BOTTOM (Knut's check of 4.3.90,
        # point 4), on every page of this window (`ui.tab_order`)
        from ui.tab_order import order_by_layout
        for _i in range(self._tabs.count()):
            order_by_layout(self._tabs.widget(_i))
        # Run the (deferred) Chart Layout estimate the first time that tab is
        # actually opened — it's suspended during build to keep the window quick.
        self._tabs.currentChanged.connect(self._on_settings_tab_changed)
        # Six tabs don't fit at the global 130px min-width / 20px padding, so
        # trim this tab bar's tabs enough that they all show without a scroller.
        self._tabs.tabBar().setStyleSheet(
            "QTabBar::tab { min-width: 78px; padding: 9px 12px; }")

        # ---- About / Updates (below the tabs) ----
        # The link word instead of the raw URL, in the app's magenta accent
        # (Sebastian: "something that looks nice", "use the magenta accent") —
        # SPEC_MAGENTA reads in both COLOURED appearances. In Neutral it is the
        # only hue left in this window, so it becomes dark ink; the underline
        # and the pointer already say it is a link.
        # The tag names its colour itself (ink_for(SPEC_MAGENTA), which is
        # what `link_colour` gives for magenta), so `colour_links` leaves it
        # exactly as it is; it is called so the source check sees every link
        # go through one place. Qt underlines a link by default.
        credit1 = QLabel(self._website_line(), self)
        self._website_label = credit1
        credit1.setTextFormat(Qt.TextFormat.RichText)
        credit1.setOpenExternalLinks(True)
        credit1.setToolTip(tr("Open the ChromIQ website in your browser."))
        credit1.setAlignment(Qt.AlignmentFlag.AlignCenter)
        _ink(credit1, "#606060", " font-size: 11px;", level="faint")
        outer.addWidget(credit1)

        credit2 = QLabel(
            tr("Built on ArgyllCMS by Graeme Gill · Made possible by Knut Georg Larsson · "
            "Testing & feedback: Nelson Lau (Pharmacist), Alan Goldhammer"), self
        )
        credit2.setAlignment(Qt.AlignmentFlag.AlignCenter)
        _ink(credit2, "#606060", " font-size: 11px;", level="faint")
        outer.addWidget(credit2)

        # NO TRANSLATION CREDIT IN THE APP. Basti, 2026-09-24: *"in settings i
        # don't want to have the translations contributed credits. the
        # translation was ai generated and caused more trouble than good"*.
        # The line "Translations contributed by: …" was removed here; the
        # README and CHANGELOG entries were left as they are.

        self._update_status = QLabel("", self)
        self._update_status.setStyleSheet("font-size: 11px;")
        self._update_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        # WRAPS, AND IS NOT PINNED TO ONE LINE. It held four short sentences
        # ("You're up to date.") until the rate-limit message arrived, which
        # needs 1188 px in English and 1407 px in German inside a 1000 px
        # dialog. Measured on screen: the English was cut mid-link at "…you can
        # open Gi", and the GERMAN LOST THE LINK ENTIRELY, so the one thing the
        # message asks the reader to do was unreachable. Word wrap alone would
        # not have fixed it: setFixedHeight kept the label one line tall, and it
        # was computed from the font BEFORE the stylesheet applied, so it was
        # not even one line of the right size.
        self._update_status.setWordWrap(True)
        self._update_status.setMinimumHeight(
            QFontMetrics(self._update_status.font()).height())
        outer.addWidget(self._update_status)

        # ---- Bottom row: Restore Defaults | Report a Bug | Check for Updates  ...  Cancel / OK ----
        bottom_row = QHBoxLayout()
        reset_btn = QPushButton(tr("Restore Factory Defaults"), self)
        reset_btn.setObjectName("reset_defaults")
        reset_btn.clicked.connect(self._restore_defaults)
        bottom_row.addWidget(reset_btn)

        from core.issue_report import build_bug_report_url, build_feature_request_url
        bug_btn = QPushButton(tr("Report a Bug…"), self)
        bug_btn.setToolTip(tr("Open the bug-report form on GitHub in your browser."))
        bug_btn.clicked.connect(lambda: QDesktopServices.openUrl(
            QUrl(build_bug_report_url(
                self._settings.get("argyll_bin_path", "")))))
        bottom_row.addWidget(bug_btn)

        feature_btn = QPushButton(tr("Request a Feature…"), self)
        feature_btn.setToolTip(
            tr("Open the feature-request form on GitHub in your browser."))
        feature_btn.clicked.connect(lambda: QDesktopServices.openUrl(
            QUrl(build_feature_request_url())))
        bottom_row.addWidget(feature_btn)

        self._update_btn = QPushButton(tr("Check for Updates"), self)
        self._update_btn.clicked.connect(self._check_for_updates)
        bottom_row.addWidget(self._update_btn)
        bottom_row.addStretch()

        bb = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok |
            QDialogButtonBox.StandardButton.Cancel,
            self,
        )
        bb.accepted.connect(self._save_and_close)
        bb.rejected.connect(self.reject)
        # OK, the button Return presses, wears Restore Factory Defaults'
        # colour rather than the application's fallback accent, which in the
        # Light appearance is a blue nothing else here uses (Basti,
        # 2026-09-26: "if it gets any color than restore factory settings
        # had before").
        bb.button(QDialogButtonBox.StandardButton.Ok).setObjectName("prefs_ok")
        bottom_row.addWidget(bb)

        # Match the gap between left-side buttons to QDialogButtonBox's own
        # internal spacing so Restore↔Bug↔Update reads the same as OK↔Cancel.
        bb_layout = bb.layout()
        bottom_row.setSpacing(bb_layout.spacing() if bb_layout else 6)

        outer.addLayout(bottom_row)

        from ui.theme import resolve_mode
        self._apply_indicator_theme(resolve_mode(self._settings.get("appearance", "auto")))

    # ------------------------------------------------------------------

    # ------------------------------------------------------------------
    # Margin Thresholds tab
    # ------------------------------------------------------------------
    # Instruments and paper+orientation choices the per-combo thresholds can be
    # defined for. The instrument labels match what the Create Chart inspector
    # derives from the chart (see core.settings.margin_combo_key).
    _MARGIN_INSTRUMENTS = ("i1Pro", "i1Pro 3+", "ColorMunki", "SpectroScan",
                           "CR30")
    _MARGIN_PAPERS = ("A4", "Letter", "Legal", "A3", "A3+", "A2", "Tabloid")
    _MARGIN_ORIENTS = ("Portrait", "Landscape")

    def _on_i1pro2_lights_clicked(self, checked: bool) -> None:
        """The i1Pro 2 lights (beta): say once more what switching them on
        means, and keep the box off unless the user confirms. The profile
        engine's consent window, the same way (Cancel is the default)."""
        if not checked:
            return
        from PyQt6.QtWidgets import QMessageBox, QSpacerItem, QSizePolicy
        box = QMessageBox(self)
        box.setWindowTitle(tr("i1Pro 2 and i1Pro 3 Lights (beta)"))
        box.setIcon(QMessageBox.Icon.NoIcon)   # no exclamation mark
        box.setText(i1pro2_lights_confirmation())
        box.setStandardButtons(QMessageBox.StandardButton.Ok
                               | QMessageBox.StandardButton.Cancel)
        ok_btn = box.button(QMessageBox.StandardButton.Ok)
        cancel_btn = box.button(QMessageBox.StandardButton.Cancel)
        ok_btn.setText(tr("Use the lights"))
        from ui.default_button import mark_destructive
        mark_destructive(ok_btn)
        cancel_btn.setText(tr("Leave them off"))
        from PyQt6.QtGui import QFontMetrics
        from PyQt6.QtWidgets import QDialogButtonBox
        for b in (ok_btn, cancel_btn):
            w = QFontMetrics(b.font()).horizontalAdvance(b.text()) + 44
            b.setMinimumWidth(w)
        bbox = box.findChild(QDialogButtonBox)
        if bbox is not None:
            bbox.setCenterButtons(True)
        grid = box.layout()
        if grid is not None:
            spacer = QSpacerItem(620, 1, QSizePolicy.Policy.Minimum,
                                 QSizePolicy.Policy.Minimum)
            grid.addItem(spacer, grid.rowCount(), 0, 1,
                         grid.columnCount())
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        from ui.widgets import keep_message_box_inside_the_work_area
        keep_message_box_inside_the_work_area(box, widen_when_it_fits=False)
        if box.exec() != QMessageBox.StandardButton.Ok:
            self._i1pro2_lights_check.setChecked(False)

    def _build_conditions_group(self):
        """Preferences > Measurement, "Save M0, M1 and M2" (4.3.138, the
        owner's choice of 2026-12-29): one row per instrument that can, with
        what the choice means beside it, and below them the instrument the
        dual scan is for."""
        from PyQt6.QtWidgets import (QGridLayout, QGroupBox, QHBoxLayout,
                                     QLabel, QVBoxLayout)
        grp = QGroupBox(tr("Save M0, M1 and M2"), self)
        v = QVBoxLayout(grp)
        v.setSpacing(4)
        intro = QLabel(tr(
            "Paper with optical brighteners measures differently in M0, M1 "
            "and M2. With all three saved, you choose in Build Profile which "
            "one the profile is made from."), self)
        intro.setWordWrap(True)
        v.addWidget(intro)
        v.addSpacing(4)
        name3 = QLabel(tr("{option}:").format(option="X-Rite i1Pro 3"), self)
        name3.setBuddy(self._i1pro3_conditions_combo)
        self._i1pro3_conditions_says = QLabel("", self)
        self._dual_choice_says = QLabel("", self)
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(4)
        for r, (name, combo, says, tip) in enumerate((
                (name3, self._i1pro3_conditions_combo,
                 self._i1pro3_conditions_says, self._i1pro3_conditions_tip),
                (self._dual_choice_lbl, self._dual_choice_combo,
                 self._dual_choice_says, self._i1pro2_dual_tip))):
            says.setWordWrap(True)
            grid.addWidget(name, r, 0)
            grid.addWidget(combo, r, 1)
            grid.addWidget(says, r, 2)
            grid.addWidget(tip, r, 3)
            grid.setRowMinimumHeight(r, 28)
            combo.currentIndexChanged.connect(self._conditions_say)
        grid.setColumnStretch(2, 1)
        v.addLayout(grid)
        model = QHBoxLayout()
        model.setContentsMargins(28, 0, 0, 0)
        model.addWidget(self._dual_model_lbl)
        model.addWidget(self._dual_model_combo)
        model.addStretch()
        model.addStrut(28)
        v.addLayout(model)
        note = QHBoxLayout()
        note.setContentsMargins(28, 0, 0, 0)
        note.addWidget(self._dual_model_note, 1)
        v.addLayout(note)
        self._conditions_say()
        self._conditions_group = grp
        return grp

    def _conditions_say(self, *_a) -> None:
        """The sentence beside each of the two lists."""
        from workflow.dual_scan.session import CHOICE_ALWAYS, CHOICE_M1_M2
        self._i1pro3_conditions_says.setText(
            tr("Each strip is read once, as usual. All three are saved.")
            if self._i1pro3_conditions_combo.currentData() else
            tr("Each strip is read once. Only the condition chosen on the "
               "Measure tab is saved."))
        dual = self._dual_choice_combo.currentData()
        self._dual_choice_says.setText(
            tr("Each strip is read twice, but only when you choose M1 or M2.")
            if dual == CHOICE_M1_M2 else
            tr("Each strip is read twice, except on calibration charts.")
            if dual == CHOICE_ALWAYS else
            tr("Each strip is read once. Only M0 is saved."))

    def _dual_on_here(self) -> bool:
        """The dual scan is not set to "Off" in this window."""
        from workflow.dual_scan.session import CHOICE_OFF
        combo = getattr(self, "_dual_choice_combo", None)
        return combo is not None and combo.currentData() != CHOICE_OFF

    def _dual_follows(self, *_a) -> None:
        """The instrument for the dual scan is greyed (keeping its value)
        while the dual scan is set to "Off"."""
        on = self._dual_on_here()
        for w in (getattr(self, "_dual_model_combo", None),
                  getattr(self, "_dual_model_lbl", None),
                  getattr(self, "_dual_model_note", None)):
            if w is not None:
                w.setEnabled(on)

    def _on_ruler_check_clicked(self, checked: bool) -> None:
        """The ruler check (beta): the own-risk confirmation, as the lights'
        (Cancel is the default and leaves the box off)."""
        if not checked:
            return
        from PyQt6.QtWidgets import QMessageBox, QSpacerItem, QSizePolicy
        box = QMessageBox(self)
        box.setObjectName("ruler_check_confirmation")
        box.setWindowTitle(tr("Ruler Check (beta)"))
        box.setIcon(QMessageBox.Icon.NoIcon)
        box.setText(ruler_check_confirmation())
        box.setStandardButtons(QMessageBox.StandardButton.Ok
                               | QMessageBox.StandardButton.Cancel)
        ok_btn = box.button(QMessageBox.StandardButton.Ok)
        cancel_btn = box.button(QMessageBox.StandardButton.Cancel)
        ok_btn.setText(tr("Use the ruler check"))
        from ui.default_button import mark_destructive
        mark_destructive(ok_btn)
        cancel_btn.setText(tr("Leave it off"))
        from PyQt6.QtGui import QFontMetrics
        from PyQt6.QtWidgets import QDialogButtonBox
        for b in (ok_btn, cancel_btn):
            w = QFontMetrics(b.font()).horizontalAdvance(b.text()) + 44
            b.setMinimumWidth(w)
        bbox = box.findChild(QDialogButtonBox)
        if bbox is not None:
            bbox.setCenterButtons(True)
        grid = box.layout()
        if grid is not None:
            spacer = QSpacerItem(620, 1, QSizePolicy.Policy.Minimum,
                                 QSizePolicy.Policy.Minimum)
            grid.addItem(spacer, grid.rowCount(), 0, 1, grid.columnCount())
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        from ui.widgets import keep_message_box_inside_the_work_area
        keep_message_box_inside_the_work_area(box, widen_when_it_fits=False)
        if box.exec() != QMessageBox.StandardButton.Ok:
            self._ruler_check_check.setChecked(False)

    def _on_margin_tolerance_clicked(self, checked: bool) -> None:
        """The margin tolerance (beta): the own-risk confirmation, as the
        ruler check's (Cancel is the default and leaves the box off)."""
        if not checked:
            return
        from PyQt6.QtWidgets import QMessageBox, QSpacerItem, QSizePolicy
        box = QMessageBox(self)
        box.setObjectName("margin_tolerance_confirmation")
        box.setWindowTitle(tr("Margin Tolerance (beta)"))
        box.setIcon(QMessageBox.Icon.NoIcon)
        box.setText(margin_tolerance_confirmation())
        box.setStandardButtons(QMessageBox.StandardButton.Ok
                               | QMessageBox.StandardButton.Cancel)
        ok_btn = box.button(QMessageBox.StandardButton.Ok)
        cancel_btn = box.button(QMessageBox.StandardButton.Cancel)
        ok_btn.setText(tr("Use the margin tolerance"))
        from ui.default_button import mark_destructive
        mark_destructive(ok_btn)
        cancel_btn.setText(tr("Leave it off"))
        from PyQt6.QtGui import QFontMetrics
        from PyQt6.QtWidgets import QDialogButtonBox
        for b in (ok_btn, cancel_btn):
            w = QFontMetrics(b.font()).horizontalAdvance(b.text()) + 44
            b.setMinimumWidth(w)
        bbox = box.findChild(QDialogButtonBox)
        if bbox is not None:
            bbox.setCenterButtons(True)
        grid = box.layout()
        if grid is not None:
            spacer = QSpacerItem(620, 1, QSizePolicy.Policy.Minimum,
                                 QSizePolicy.Policy.Minimum)
            grid.addItem(spacer, grid.rowCount(), 0, 1, grid.columnCount())
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        from ui.widgets import keep_message_box_inside_the_work_area
        keep_message_box_inside_the_work_area(box, widen_when_it_fits=False)
        if box.exec() != QMessageBox.StandardButton.Ok:
            self._margin_tolerance_check.setChecked(False)

    def _on_profile_engine_clicked(self, checked: bool) -> None:
        """Friendly beta consent dialog when the engine is switched on."""
        if not checked:
            return
        from PyQt6.QtWidgets import QMessageBox, QSpacerItem, QSizePolicy
        box = QMessageBox(self)
        box.setWindowTitle(tr("ChromIQ Profile Engine (beta)"))
        box.setIcon(QMessageBox.Icon.NoIcon)   # no exclamation mark
        box.setText(tr(
            "You are switching on the new ChromIQ profile engine. Here is "
            "what that means, in plain words.\n\n"
            "From now on, Build Profile builds your profile with the new "
            "engine instead of ArgyllCMS colprof. The tab, the buttons and "
            "the options stay as they are.\n\n"
            "•  For normal work, we recommend colprof. The engine is useful "
            "above all for printers with more than four inks, which colprof "
            "cannot build profiles for. A normal photo printer that you print "
            "to as RGB does not count, however many cartridges it has. With "
            "RGB printers it was on average about as accurate as colprof in "
            "our tests, but its gradients can show visible jumps more often. "
            "With CMYK printers it was less "
            "accurate than colprof in our tests.\n\n"
            "•  A build takes longer: roughly two to three minutes for an "
            "RGB printer, four to six minutes for a CMYK printer, and more "
            "for extra inks or the higher quality settings. These times "
            "include the comparison profile described next.\n\n"
            "•  After each build, ArgyllCMS colprof also builds its own "
            "profile from the same measurement, and it is saved beside the "
            "new one as “colprof-comparison.icc”, so you can compare the two "
            "or go back. If you do not need it, switch off “Also build a "
            "colprof profile for comparison” under the switch, and each "
            "build is clearly quicker.\n\n"
            "•  You can switch this off again at any time. ChromIQ then "
            "builds every profile with colprof, exactly as before.\n\n"
            "Please read this part carefully: the engine is a beta. "
            "Check every profile it makes with a test print before you "
            "rely on it, and do not use one unchecked for an important or "
            "paid job. If something looks wrong, switch the option off and "
            "tell us what you saw. Every report helps.\n\n"
            "Would you like to switch it on?"))
        box.setStandardButtons(QMessageBox.StandardButton.Ok
                               | QMessageBox.StandardButton.Cancel)
        ok_btn = box.button(QMessageBox.StandardButton.Ok)
        cancel_btn = box.button(QMessageBox.StandardButton.Cancel)
        ok_btn.setText(tr("Enable the engine"))
        # K44 (beta 43, 2026-09-25): a destructive action is never drawn
        # filled.
        from ui.default_button import mark_destructive
        mark_destructive(ok_btn)
        cancel_btn.setText(tr("Keep using colprof"))
        # Size each button to its own label so the text never clips
        # (QMessageBox default min-width is too narrow for wide labels).
        from PyQt6.QtGui import QFontMetrics
        from PyQt6.QtWidgets import QDialogButtonBox
        for b in (ok_btn, cancel_btn):
            w = QFontMetrics(b.font()).horizontalAdvance(b.text()) + 44
            b.setMinimumWidth(w)
        bbox = box.findChild(QDialogButtonBox)
        if bbox is not None:
            bbox.setCenterButtons(True)
        grid = box.layout()
        if grid is not None:
            # widen the box: a full-width spacer row under the text
            spacer = QSpacerItem(620, 1, QSizePolicy.Policy.Minimum,
                                 QSizePolicy.Policy.Minimum)
            grid.addItem(spacer, grid.rowCount(), 0, 1,
                         grid.columnCount())
        # Knut, #182 5835722977 (beta 43): "I think Cancel as the default is
        # the safest." Return keeps colprof; enabling the engine is a click.
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        from ui.widgets import keep_message_box_inside_the_work_area
        keep_message_box_inside_the_work_area(box, widen_when_it_fits=False)
        if box.exec() != QMessageBox.StandardButton.Ok:
            self._profile_engine_check.setChecked(False)

    def _build_measurement_tab(self) -> QWidget:
        """Measurement pace (#131 Phase 2): how fast a strip may be swiped
        before ChromIQ says something.

        One row per instrument, because the instruments differ enormously — a
        ColorMunki samples at 50 readings per second and a i1Pro 3 at 400, so
        the same swipe gives one of them eight times more light than the other.
        """
        from core.measure_pace import (ESTIMATE_PATCHES_RANGE,
                                       MIN_SAMPLES_RANGE, MODEL_DEFAULTS,
                                       SAMPLE_HZ_RANGE, estimate_patches_for)
        from ui.widgets import NoScrollDoubleSpinBox, NoScrollSpinBox

        page = QWidget()
        v = QVBoxLayout(page)
        v.setSpacing(12)
        v.setContentsMargins(12, 12, 12, 12)

        # The reading-engine block, moved here from Beta (2026-08-13) --
        # first on the tab, in its original order, before the pace text.
        #
        # ONE COLUMN, ONE SPACING (Basti, 2026-10-25). The single options
        # used to sit in two layouts: the engine block at 6 px, which then
        # added 10 px after "Show measurement progress bar", and this page at
        # 12 px for the page-pause and legend rows below it. Measured on
        # screen: 10 px between the engine options, 26 px after the progress
        # bar, 16 px between the rest. They are one column now, at the engine
        # block's own spacing, and the sections below keep the page's.
        opts = QVBoxLayout()
        opts.setContentsMargins(0, 0, 0, 0)
        opts.setSpacing(6)
        opts.addWidget(self._measure_engine_block)
        v.addLayout(opts)

        # The pause between pages (jctay, forum 149802; Basti 2026-10-23).
        self._page_pause_cb = QCheckBox(
            tr("Pause after each page so I can check it"), self)
        self._page_pause_cb.setChecked(
            bool(self._settings.get("measure_page_pause", False)))
        page_pause_tip = TooltipButton(
            tr("Pause After Each Page"), page_pause_help(), self)
        pp_row = QHBoxLayout()
        pp_row.setContentsMargins(0, 0, 0, 0)
        pp_row.addWidget(self._page_pause_cb)
        pp_row.addStretch()
        pp_row.addWidget(page_pause_tip)
        opts.addLayout(pp_row)
        # The expected · measured label on the chart preview (Basti,
        # 2026-10-23: "add an option ... to show the measured vs expected
        # overlay ... on by default"). The LABEL only: how each patch is drawn
        # stays with the Measure tab's own "Each patch shows".
        self._preview_legend_cb = QCheckBox(
            tr("Show the “◤ expected ◢ measured” label above the chart preview"), self)
        self._preview_legend_cb.setChecked(
            bool(self._settings.get("measure_preview_legend", True)))
        preview_legend_tip = TooltipButton(
            tr("Expected · Measured Label"), preview_legend_help(), self)
        pl_row = QHBoxLayout()
        pl_row.setContentsMargins(0, 0, 0, 0)
        pl_row.addWidget(self._preview_legend_cb)
        pl_row.addStretch()
        pl_row.addWidget(preview_legend_tip)
        opts.addLayout(pl_row)

        # Refinement and averaging, moved here from General (Basti,
        # 2026-10-25): both are about what happens to a measurement, so they
        # sit with the other measuring options, before the patch checks.
        for check, tip in ((self._chromiq_refine_check, self._refine_tip),
                           (self._averaging_check, self._averaging_tip)):
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.addWidget(check)
            row.addStretch()
            row.addWidget(tip)
            opts.addLayout(row)

        # ONE PITCH FOR EVERY SINGLE OPTION (Basti, 2026-10-25: the evenness
        # rule). A tick-box row is 22 px with 6 px between rows, a pitch of
        # 28; the calibration-retries row holds a spin box, which the app's
        # style sheet keeps at 28 px, so that row stood 3 px further from each
        # neighbour than every other option (measured on screen). Every row is
        # now at least 28 px tall with nothing between rows: the tick-box rows
        # keep their pitch exactly, and the retries row takes the same one.
        from PyQt6.QtWidgets import QBoxLayout as _QBL
        for _lay in (self._measure_engine_block.layout(), opts):
            _rows = [_lay.itemAt(_i).layout() for _i in range(_lay.count())]
            _rows = [_r for _r in _rows if isinstance(_r, _QBL)]
            # a row's own spacing is inherited from this layout: pin it first
            _gaps = [_r.spacing() for _r in _rows]
            _lay.setSpacing(0)
            for _r, _g in zip(_rows, _gaps):
                _r.setSpacing(_g)
                _r.addStrut(28)

        v.addWidget(self._build_conditions_group())

        # Instrument button shortcuts (Basti, 2026-10-25; jctay, forum
        # 149841): a titled section of its own, after the single options,
        # off by default and greyed for an instrument that cannot do it.
        from ui.button_shortcuts_section import ButtonShortcutsSection
        self._button_shortcuts = ButtonShortcutsSection(
            self._settings, self._button_shortcut_context, self)
        v.addWidget(self._button_shortcuts)

        # THE PATCH CHECKS, IN THEIR OWN TITLED SECTION, after the single
        # options (Basti, 2026-10-25): the table and its line on units.
        self._misread_group = QGroupBox(tr("Checks for misread patches"), self)
        _mg = QVBoxLayout(self._misread_group)
        _mg.addWidget(self._misread_section)
        v.addWidget(self._misread_group)

        intro = QLabel(tr(
            "Reading a strip too quickly is the most common reason a scan is "
            "rejected: the instrument simply does not gather enough light per "
            "patch. ChromIQ times each patch as you read it and, after a strip "
            "that was accepted but read almost too fast, tells you so. A "
            "strip read at a comfortable pace says nothing at all."), self)
        intro.setWordWrap(True)
        v.addWidget(intro)

        note = QLabel(tr(
            "Most instruments take a fixed number of readings per second, so "
            "how long a patch takes decides how many readings it gets. Set that "
            "rate, how many patches one of your strips holds, and the minimum "
            "readings you want per patch, and the reading speed at the end of "
            "each row follows from those three. Each instrument's ⓘ works it "
            "through. An instrument that is placed on one patch at a time takes "
            "a single reading per press instead, so it shows N/A and nothing on "
            "its row is used. The defaults suit each instrument; raise the "
            "minimum for more careful measurements, or set it to “Off” to "
            "silence the hint for that instrument.")
            # #202 (Knut, 5943245399): its own paragraph, not a sentence glued
            # on with a space, because ja and zh join sentences without one.
            + "\n\n" + pace_clock_note(), self)
        note.setWordWrap(True)
        _ink(note, "#909090", " font-size: 11px;", level="faint")
        v.addWidget(note)

        self._pace_enable = QCheckBox(tr("Warn me when I read a strip too fast"), self)
        self._pace_enable.setChecked(bool(self._settings.get("pace_hint_enabled", True)))
        pace_tip = TooltipButton(
            tr("Warn Me When I Read a Strip Too Fast"),
            tr("Tells you when you moved the instrument over a strip so fast "
               "that the reading may be poor, and offers to read that strip "
               "again.\n\n"
               "**Why it matters:** the instrument takes a fixed number of "
               "readings each second, a ColorMunki about 50. If you move "
               "fast, each patch gets only a few of them, and its colour "
               "becomes less certain. The strip is accepted all the same, so "
               "you would not notice, and your profile would be made from it.\n\n"
               "**What you see:** how fast you were and what to aim for. You "
               "can read the strip again more slowly, or keep it. ChromIQ "
               "throws nothing away unless you choose that.\n\n"
               "**How fast is too fast** depends on the instrument. The table "
               "below holds a limit for each one. Raise it if you want more "
               "careful measurements, or set it to “Off” for an instrument "
               "you do not want to be warned about.\n\n"
               "**If unsure:** leave it on. If you switch it off, ChromIQ "
               "measures exactly as before and only says nothing about your "
               "speed.\n\n"
               "**Default:** on") + "\n\n" + pace_clock_section(),
            self)
        pace_row = QHBoxLayout()
        pace_row.setContentsMargins(0, 0, 0, 0)
        pace_row.addWidget(self._pace_enable)
        pace_row.addStretch()
        pace_row.addWidget(pace_tip)
        v.addLayout(pace_row)

        grp = QGroupBox(tr("Per instrument"), self)
        form = QGridLayout(grp)
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(8)
        form.addWidget(QLabel(tr("Instrument"), self), 0, 0)
        form.addWidget(QLabel(tr("Readings per second"), self), 0, 1)
        # Knut, #130 2026-07-29: the strip length belongs to the instrument, not
        # to one box shared by all of them — an i1Pro 3 Plus needs 16 mm patches
        # and fits half as many on a strip as an i1Pro 2, so one common number
        # could only ever be right for one row.
        form.addWidget(QLabel(tr("Patches per strip"), self), 0, 2)
        form.addWidget(QLabel(tr("Minimum readings per patch"), self), 0, 3)
        # Knut, #131 2026-07-27: show what the numbers MEAN for a real strip,
        # live, so a threshold can be chosen without doing the arithmetic by
        # hand.
        form.addWidget(QLabel(tr("Min. strip reading speed"), self), 0, 5)

        labels = {
            "i1pro":      tr("i1Pro (first generation)"),
            "i1pro2":     tr("i1Pro 2"),
            "i1pro3":     tr("i1Pro 3"),
            "i1pro3plus": tr("i1Pro 3 Plus"),
            # #202: the Instrument selection offers all three under one
            # entry, and Argyll reports all three as "ColorMunki".
            "colormunki": tr("ColorMunki / i1Studio / ColorChecker Studio"),
            "spectroscan": tr("SpectroScan (motorised table)"),
            "cr30":       tr("CR30 (patch by patch)"),
        }
        self._pace_hz: dict = {}
        self._pace_patches: dict = {}
        self._pace_min: dict = {}
        self._pace_estimate: dict = {}
        for row, (key, (hz_default, min_default)) in enumerate(
                MODEL_DEFAULTS.items(), start=1):
            form.addWidget(QLabel(labels.get(key, key), self), row, 0)

            # THE CR30 GETS NO BOX HERE, AND THAT IS THE POINT (Basti,
            # 2026-09-08). A CR30 takes one reading per button press; it does
            # not sample continuously, so "readings per second" has nothing to
            # say about it and nothing in ChromIQ reads the value for a CR30
            # (the pace model runs off `strip_measured`, and a CR30 never emits
            # a strip). It shipped showing 100 Hz "from its specification",
            # which was the i1Pro's number copied a day before the CR30's was
            # measured.
            #
            # A LABEL, NOT A GREYED SPIN BOX, for two measured reasons. A
            # disabled QDoubleSpinBox still answers .value(), so the save loop
            # below would go on persisting `pace_sample_hz_cr30` exactly as
            # before. And expressing a sub-10 figure at all would mean widening
            # the shared SAMPLE_HZ_RANGE (letting somebody set the i1Pro to
            # 1 Hz, i.e. 20 s per patch) and raising `setDecimals` for all seven
            # rows, which on a de_DE machine prints "100,0 Hz" on the other six.
            #
            # `tr("N/A")` is the string the Patches cell beside it already uses,
            # so this costs no new catalogue key. Leaving the key out of
            # `_pace_hz` is what stops it being written on Save — see the
            # comment there — and needs no settings-schema bump, which would
            # re-run twelve unrelated migrations against every user's store.
            if key == "cr30":
                na = QLabel(tr("N/A"), self)
                _ink(na, "#909090", level="faint")
                na.setToolTip(tr(
                    "A CR30 takes one reading each time you press its button, "
                    "so there is no per-second rate to apply. Nothing on this "
                    "row changes how a CR30 is read."))
                form.addWidget(na, row, 1)
            else:
                hz = NoScrollDoubleSpinBox(self)
                hz.setRange(*SAMPLE_HZ_RANGE)
                hz.setDecimals(0)
                hz.setSuffix(tr(" Hz"))
                hz.setMaximumWidth(140)
                hz.setValue(float(self._settings.get(f"pace_sample_hz_{key}", hz_default)
                                  or hz_default))
                hz.setToolTip(tr(
                    "How many readings this instrument takes each second, from its "
                    "specification. ChromIQ uses it to work out how many readings a "
                    "patch received from how long it took."))
                form.addWidget(hz, row, 1)
                self._pace_hz[key] = hz

            # How long a strip is, for this instrument's figure. Changing it
            # shows straight away what the row's setting means for YOUR charts.
            pp = NoScrollSpinBox(self)
            pp.setRange(*ESTIMATE_PATCHES_RANGE)
            # 0 = "N/A": the SpectroScan places its head on each patch in turn,
            # so a strip length says nothing at all about it.
            pp.setSpecialValueText(tr("N/A"))
            pp.setMaximumWidth(140)
            pp_default = estimate_patches_for(key) or 0
            pp.setValue(int(self._settings.get(
                f"pace_estimate_patches_{key}", pp_default) or 0))
            pp.setToolTip(tr(
                "How many patches one strip of your charts has. It is used "
                "only to work out the reading speed at the end of this row. "
                "It changes nothing about how you measure."))
            form.addWidget(pp, row, 2)
            self._pace_patches[key] = pp

            mn = NoScrollSpinBox(self)
            # 0 means off, so the range starts one below the real minimum and
            # the special value shows as "Off" (the SpectroScan's default: a
            # motorised table has no swipe to be too quick).
            mn.setRange(0, MIN_SAMPLES_RANGE[1])
            mn.setSpecialValueText(tr("Off"))
            mn.setMaximumWidth(140)
            stored = self._settings.get(f"pace_min_samples_{key}", None)
            if stored is None:
                stored = 0 if min_default is None else min_default
            mn.setValue(int(stored or 0))
            mn.setToolTip(tr(
                "The fewest readings a patch should get. Below this, ChromIQ "
                "says the strip was read quickly. Set it to Off to give no "
                "warning for this instrument."))
            form.addWidget(mn, row, 3)
            self._pace_min[key] = mn

            # #202 (Knut, 5943245399): "SpectroScan and CR30 do not perform
            # strip readings, and the input fields ... should be locked/
            # disabled ... with their current values. This to indicate for the
            # user that they are not configurable." Disabled, not hidden, and
            # loaded exactly as before, so what they show is what is stored;
            # Save leaves them alone (see the save loop), so a stored value
            # their boxes could not show unchanged survives too.
            if key in PACE_LOCKED_ROWS:
                why = pace_locked_reason(key)
                for _box in (self._pace_hz.get(key), pp, mn):
                    if _box is not None:
                        _box.setEnabled(False)
                        _box.setToolTip(why)
                if key == "cr30":
                    # The rate cell is the "N/A" label (see above); greyed too,
                    # so all three cells of the row read alike.
                    na.setEnabled(False)

            # Why these two numbers, and how they were arrived at (Knut, #131
            # 2026-07-26). The text lives beside the defaults themselves, so a
            # changed default cannot leave a stale explanation behind.
            from core.measure_pace import explanation_for
            # NOT a local import of TooltipButton: it is imported at module
            # level, and re-importing it here made the name local to the whole
            # method — so the tooltip added earlier in this same method raised
            # UnboundLocalError, and 19 tests errored on a dialog that would
            # not build.
            title, body = explanation_for(key)
            form.addWidget(TooltipButton(title, body, self), row, 4)

            # The live figure: patches x minimum readings / readings per second.
            est = QLabel("", self)
            _ink(est, "#909090", level="faint")
            form.addWidget(est, row, 5)
            self._pace_estimate[key] = est
            # `self._pace_hz.get(key)`, NOT the loop's `hz`. A row without a
            # rate box (the CR30) never binds `hz`, so this line would reach
            # back to the PREVIOUS row's widget and connect it a second time --
            # measured: the SpectroScan's box ended up with three receivers
            # where every other row had two. Harmless while the CR30 is last in
            # MODEL_DEFAULTS, and an UnboundLocalError that takes the whole
            # Preferences dialog down the moment it is not. The comment eleven
            # lines above records that exact failure happening once already.
            _hz_box = self._pace_hz.get(key)
            if _hz_box is not None:
                _hz_box.valueChanged.connect(self._refresh_pace_estimates)
            pp.valueChanged.connect(self._refresh_pace_estimates)
            mn.valueChanged.connect(self._refresh_pace_estimates)

        # The slack goes into a column of its own on the right, so the boxes
        # keep a sensible width and the ⓘ next to each row is never squeezed
        # off the edge of the group.
        form.setColumnStretch(6, 1)

        v.addWidget(grp)

        # How close to the limit still counts as "close" (#149, Knut). Below
        # the Per-instrument frame because it applies to all of them at once:
        # it is a percentage of whichever limit that row defines, so one number
        # is right for every instrument however fast each has to be read.
        band = QGroupBox(tr("Almost too fast"), self)
        bl = QHBoxLayout(band)
        bl.setContentsMargins(12, 12, 12, 12)
        bl.setSpacing(8)
        bl.addWidget(QLabel(
            tr("Warn when a strip is within this much of the limit:"), band))
        self._pace_marginal_spin = NoScrollSpinBox(band)
        self._pace_marginal_spin.setRange(0, 100)
        self._pace_marginal_spin.setSuffix(" %")
        try:
            self._pace_marginal_spin.setValue(
                int(float(self._settings.get("pace_marginal_percent", 10))))
        except (TypeError, ValueError):
            self._pace_marginal_spin.setValue(10)
        bl.addWidget(self._pace_marginal_spin)
        self._pace_marginal_tip = TooltipButton(
            tr("Almost too fast"), "", self)
        bl.addWidget(self._pace_marginal_tip)
        bl.addStretch(1)
        v.addWidget(band)
        # The tooltip quotes real numbers, so it has to be rebuilt whenever any
        # of them changes. Knut, #149: *"The tool tip numbers … must be dynamic
        # and change according to actually set limit, so that the tool-tip does
        # not become wrong when user changes the setting for colormunki."*
        self._pace_marginal_spin.valueChanged.connect(
            self._refresh_pace_marginal_tip)
        for _k in self._pace_hz:
            self._pace_hz[_k].valueChanged.connect(self._refresh_pace_marginal_tip)
            self._pace_min[_k].valueChanged.connect(self._refresh_pace_marginal_tip)
        self._refresh_pace_marginal_tip()

        # The single "No. of patches per strip for estimation of speed" box that
        # used to sit here is gone: each instrument now carries its own strip
        # length in the table above, and its explanation moved into each
        # instrument's ⓘ (Knut, #130 2026-07-29).
        self._refresh_pace_estimates()
        v.addStretch(1)
        return page

    def _button_shortcut_context(self) -> dict:
        """What the app knows about the instrument, for the button shortcuts
        section: asked of the Measure tab when there is one (the instrument
        it last talked to, else the loaded chart's), else of the Create Chart
        instrument preference."""
        tab = getattr(self.parent(), "_tab_measure", None)
        fn = getattr(tab, "button_shortcut_context", None)
        if callable(fn):
            return fn()
        from workflow import button_gestures as BG
        code = str(self._settings.get("chart_instrument", "") or "")
        return {"family": BG.family_of(code), "name": code, "port": 1,
                "busy": bool(measurement_in_progress(self))}

    def _refresh_pace_marginal_tip(self) -> None:
        """Rebuild the "close to the limit" tooltip from the numbers on screen.

        Knut, #149: *"The tool tip numbers … must be dynamic and change
        according to actually set limit, so that the tool-tip does not become
        wrong when user changes the setting for colormunki."* So the example is
        computed from this dialog's own live boxes rather than written into the
        text — an explanation that can go stale is worse than none, because it
        will be believed.
        """
        tip = getattr(self, "_pace_marginal_tip", None)
        spin = getattr(self, "_pace_marginal_spin", None)
        if tip is None or spin is None:
            return
        pct = int(spin.value())
        # Quote whichever instrument the user can actually see a limit for,
        # preferring the ColorMunki because that is the one in the report.
        example = ""
        for key in ("colormunki", "i1pro2", "i1pro", "i1pro3", "i1pro3plus"):
            hz_box, mn_box = self._pace_hz.get(key), self._pace_min.get(key)
            if hz_box is None or mn_box is None:
                continue
            hz, mn = float(hz_box.value()), int(mn_box.value())
            if hz <= 0 or mn <= 0:
                continue
            limit_ms = int(round(mn / hz * 1000))
            upper_ms = int(round(limit_ms * (1 + pct / 100.0)))
            name = {"colormunki": "ColorMunki", "i1pro": "i1Pro",
                    "i1pro2": "i1Pro 2", "i1pro3": "i1Pro 3",
                    "i1pro3plus": "i1Pro 3+"}[key]
            if pct <= 0:
                example = tr(
                    "\n\nRight now the {name} limit is {limit} ms per patch, "
                    "and at 0% you will only be told when a strip is faster "
                    "than that."
                ).format(name=name, limit=limit_ms)
            else:
                example = tr(
                    "\n\nRight now the {name} limit is {limit} ms per patch, so "
                    "a strip is called almost too fast between {limit} and "
                    "{upper} ms per patch. Anything slower than {upper} ms is "
                    "simply reported as a good speed."
                ).format(name=name, limit=limit_ms, upper=upper_ms)
            break
        tip.set_content(tr("Almost too fast"), tr(
            "ChromIQ can also tell you when a strip was only just slow "
            "enough, so that you read the next one a little more slowly. The "
            "strip itself is fine and is kept. This number says how close to "
            "the limit it has to be before ChromIQ mentions it, in orange.\n\n"
            "**If unsure:** leave it at 10%. With 0%, you are told only when "
            "a strip was too fast."
        ) + example + tr("\n\n**Default:** 10%"))

    def _refresh_pace_estimates(self) -> None:
        """Update every instrument's "fastest a strip may be read" figure.

        Live, because the point is to choose a threshold BY the reading speed it
        implies (Knut, #131 2026-07-27). An instrument whose warning is switched
        off has no such speed, and says so rather than showing a nonsense zero.
        Each row uses its OWN strip length (Knut, #130 2026-07-29), so the
        number after the @ is always the one in that row's box.
        """
        for key, lbl in getattr(self, "_pace_estimate", {}).items():
            # `.get()`, because a row may have no rate box at all: the CR30's
            # cell is a plain "N/A" label. 0.0 lands on the "no limit" branch
            # below, which is what that row showed before and still shows.
            _hz_box = self._pace_hz.get(key)
            hz = float(_hz_box.value()) if _hz_box is not None else 0.0
            mn = int(self._pace_min[key].value())
            patches = int(self._pace_patches[key].value())
            if mn <= 0 or hz <= 0:
                lbl.setText(tr("no limit"))
                continue
            if patches <= 0:
                # The strip length is N/A — an honest "nothing to work out"
                # rather than a figure computed from a zero.
                lbl.setText(tr("not applicable"))
                continue
            seconds = patches * mn / hz
            if patches == 1:
                lbl.setText(tr("{secs} sec. @ 1 patch/strip").format(
                    secs=decimal_text(seconds, 1)))
            else:
                lbl.setText(tr("{secs} sec. @ {n} patches/strip").format(
                    secs=decimal_text(seconds, 1), n=patches))

    def _build_sounds_tab(self) -> QWidget:
        """Measurement sound feedback (#131): which sound plays for each event.
        The master on/off is the “Play sounds during measurement” box on the
        Measure tab; here you pick the sounds. Every dropdown is built from the
        .wav files in the sounds folder (Preferences → Paths), so it grows if you
        add your own."""
        import core.sound as snd

        page = QWidget()
        v = QVBoxLayout(page)
        v.setSpacing(12)
        v.setContentsMargins(12, 12, 12, 12)

        intro = QLabel(tr(
            "ChromIQ can play a short sound as you measure — a tick as each "
            "patch is read, a bell when a strip is done, a warning if a reading "
            "looks off, and a little fanfare when everything's finished. It's a "
            "hands-free way to know how the measurement is going without "
            "watching the screen."), self)
        intro.setWordWrap(True)
        v.addWidget(intro)

        note = QLabel(tr(
            "Turn sounds on with the “Play sounds during measurement” box on the "
            "Measure tab. Here you choose which sound plays for each event — pick "
            "“Off (no sound)” for any you'd rather keep silent, and press "
            "“Play” to hear one. To add your own sounds, set a sounds folder on "
            "the Paths tab."), self)
        note.setWordWrap(True)
        _ink(note, "#909090", " font-size: 11px;", level="faint")
        v.addWidget(note)

        # The full windows-and-sounds table. It belongs on this tab and not on
        # the Measurement one (Knut, #131 2026-07-28): everything it explains is
        # a sound, so it sits with the sounds it names.
        _wnd_row = QHBoxLayout()
        _wnd_row.addWidget(QLabel(
            tr("Which sound belongs to which window during a measurement:"), page))
        from core.measure_windows import windows_and_sounds_html
        _wnd_row.addWidget(TooltipButton(
            tr("Measurement windows and their sounds"),
            windows_and_sounds_html(), page))
        _wnd_row.addStretch(1)
        v.addLayout(_wnd_row)

        self._sound_combos: dict = {}

        def _add_rows(grp_title: str, rows: list) -> None:
            grp = QGroupBox(grp_title, page)
            grid = QGridLayout(grp)
            grid.setHorizontalSpacing(8)
            grid.setVerticalSpacing(8)
            for r, (event, label, help_body) in enumerate(rows):
                lbl = QLabel(label, grp)
                grid.addWidget(lbl, r, 0)
                combo = NoScrollComboBox(grp)
                for stem in snd.list_choices(self._settings, event):
                    combo.addItem(
                        tr("Off (no sound)") if stem == snd.OFF else stem, stem)
                cur = snd.choice_for(self._settings, event)
                combo.setCurrentIndex(max(0, combo.findData(cur)))
                self._sound_combos[event] = combo
                grid.addWidget(combo, r, 1)
                play = QPushButton(tr("Play"), grp)
                play.setStyleSheet(
                    "QPushButton { padding: 2px 12px; min-height: 0; }")
                play.clicked.connect(
                    lambda _=False, e=event, c=combo: self._preview_sound(e, c))
                grid.addWidget(play, r, 2)
                grid.addWidget(TooltipButton(label, help_body, grp), r, 3)
            grid.setColumnStretch(1, 1)
            v.addWidget(grp)

        _add_rows(tr("Sounds at measurement actions"), [
            (snd.PATCH_OK, tr("Patch read OK"),
             tr("Plays each time a single patch is read successfully. A short, "
                "quiet sound (a tick or click) works best, because it repeats "
                "for every patch.\n\n"
                "Only in patch-by-patch reading — reading one patch at a time, "
                "or a chart set to patch-by-patch mode. When you swipe whole "
                "strips the instrument reports the strip in one go, once the "
                "swipe has finished, so there are no separate patches to sound "
                "as you go.")),
            (snd.PATCH_OUT_OF_TOL, tr("Patch reading looks off"),
             tr("Plays when a patch's reading is far from its expected colour — "
                "a likely misread or a smudge. A low “thump” makes it stand out "
                "from the normal patch tick.\n\n"
                "Needs the ChromIQ reading engine (on by default), and — like "
                "the patch tick above — only in patch-by-patch reading.")),
            (snd.STRIP_OK, tr("Strip read OK"),
             tr("Plays when a whole strip (a row of patches) has been read "
                "successfully — your cue to move to the next strip.")),
            (snd.DUAL_PASS_ONE_OK, tr("First pass read (dual scan)"),
             tr("Plays in a dual scan with an i1Pro 2, when the first pass of "
                "a strip (with the lamp) has been read. The strip is not "
                "finished yet: leave the instrument on the ruler, press the "
                "button again, wait for the beep, and read the same strip once "
                "more. When the whole strip is done, you hear “Strip read "
                "OK”, or “Slow down” if it was read too quickly.")),
            (snd.STRIP_FAIL, tr("Strip read failed"),
             tr("Plays when a strip couldn't be read for a reason other than "
                "speed — the swipe wandered off the strip, started or ended in "
                "the wrong place, or the light level was wrong. Read that strip "
                "again.\n\nWhen the strip failed because it was read too "
                "quickly, the “Slow down” sound plays instead, so the cue "
                "always matches the fault.")),
            (snd.INSTRUMENT_ERROR, tr("Instrument error"),
             tr("Plays when the measuring instrument reports a problem — a "
                "disconnection, a wrong position, or a communication error.")),
            (snd.SLOW_DOWN, tr("Slow down"),
             tr("Plays when a strip was swiped too fast to read reliably and "
                "you should ease off. A calm, unmistakable cue.\n\n"
                "It is used both when the instrument rejects a strip for being "
                "hurried and when a strip was accepted but read faster than "
                "the minimum you set in Preferences → Measurement.")),
        ])

        _add_rows(tr("Sounds at action completion"), [
            (snd.MEASUREMENT_FINISHED, tr("Measurement finished"),
             tr("Plays once the whole chart has been measured — a celebratory "
                "sound like a drumroll or applause. This one may play even when "
                "you're not actively measuring.")),
            (snd.PROFILE_BUILT, tr("Profile build finished"),
             tr("Plays when a profile has finished building on the Build "
                "Profile tab. This one may play even when you're not "
                "measuring.")),
        ])

        # Waking the audio device first (#148) — off unless asked for, because
        # on one reporter's hardware it silenced everything instead of helping.
        _wu = QHBoxLayout()
        self._sound_warmup = QCheckBox(
            tr("Wake the audio device before playing a sound"), page)
        self._sound_warmup.setChecked(
            bool(self._settings.get("sound_warm_up_device", False)))
        _wu.addWidget(self._sound_warmup)
        _wu.addWidget(TooltipButton(
            tr("Wake the audio device before playing a sound"),
            tr("Try this if a sound is too quiet, seems to start halfway "
               "through, or is not heard at all: the instrument's beep that "
               "tells you to start sliding, the “Strip read OK” sound, or "
               "the first sound after a quiet spell.\n\n"
               "Some computers, and many USB speakers, docking stations and "
               "audio interfaces, stop the sound hardware whenever nothing is "
               "playing, and starting it again takes a moment. Whatever is "
               "played during that moment is lost, so you hear only the end of "
               "the sound, or nothing at all.\n\n"
               "With this on, ChromIQ does two things:\n"
               "•  When a measurement starts, and each time you press "
               "“Play” above, it first plays a silent clip to wake the "
               "hardware. After “Play”, your sound follows a fraction of a "
               "second later.\n"
               "•  On a Mac, while a measurement is running, it keeps the "
               "sound hardware awake with a silent stream, so the instrument's "
               "beep and every ChromIQ sound start straight away. This covers "
               "the device your sounds play on and the device macOS plays "
               "alert sounds on (“Play sound effects through” in System "
               "Settings > Sound). The stream stops as soon as the measurement "
               "ends. You won't hear it, and none of your sound settings are "
               "changed. Bluetooth headphones and speakers (AirPods, for "
               "example) and AirPlay devices are left alone, so a measurement "
               "never pulls your headphones away from your phone. Keeping the "
               "hardware awake uses a little computing power while you "
               "measure.\n\n"
               "Leave it off if your sounds are fine. On some setups, "
               "particularly an external or USB audio device, touching the "
               "hardware this way can stop sounds working altogether, which is "
               "why it isn't switched on for everybody. If you turn it on and "
               "your sounds stop, turn it straight back off and they will "
               "return.\n\n"
               "**Default:** off"), page))
        _wu.addStretch(1)
        v.addLayout(_wu)

        v.addStretch()
        return page

    def _preview_sound(self, event: str, combo) -> None:
        """Audition the dropdown's currently-selected sound (ignores the on/off
        switch and the during-measurement rule — it's a manual preview)."""
        import core.sound as snd
        stem = combo.currentData()
        path = snd.file_for_stem(self._settings, event, stem)
        if path is None:
            log.warning("preview %s: no file for choice %r", event, stem)
            return
        cls = snd._sound_effect_cls()
        if cls is None:                     # no audio backend in this build/env
            log.warning("preview %s: no audio backend in this build", event)
            return
        log.debug("preview %s: playing %s", event, path)
        # Build the warm-up clips before the first press needs them: setSource
        # is asynchronous, and a warm-up that only starts loading now would
        # still be loading when the real sound is due (#148).
        snd.preload_warm_up(self._settings)
        try:
            from PyQt6.QtCore import QTimer, QUrl
            eff = getattr(self, "_preview_effect", None) or cls(self)
            self._preview_effect = eff       # keep a ref so it isn't GC'd mid-play
            eff.setSource(QUrl.fromLocalFile(str(path)))
            eff.setVolume(0.85)
            # WAKE THE DEVICE, THEN PLAY INTO IT (#148).
            #
            # Every press of this button is a cold start: the audio device has
            # been idle since the last one, and whatever wakes it loses its own
            # opening. That is why auditioning the short sounds here found
            # nothing at all — the sound WAS the thing waking the device.
            #
            # So an inaudible clip is played first and the real one follows
            # 300 ms later, while the warm-up is still running and the device is
            # certainly awake. The delay belongs to a "let me hear this" button
            # where it costs nothing; the measurement cues are never delayed
            # this way — arming warms the device long before the first patch.
            #
            # OFF BY DEFAULT (#148). On the reporter's machine this warm-up did
            # not make the first sound louder, it made every sound disappear —
            # here, in the measurement, everywhere. So unless he has switched it
            # on, nothing touches the device and the clip is played straight
            # away, exactly as it was in the version he confirms worked. The
            # delay only ever existed to let the warm-up run first, so with no
            # warm-up there is nothing to wait for.
            if snd.warm_up_enabled(self._settings):
                snd.warm_up_audio(self._settings)
                QTimer.singleShot(snd.WARMUP_LEAD_MS, eff.play)
            else:
                eff.play()
        except Exception:                    # noqa: BLE001 — preview must never crash
            log.warning("preview %s failed", event, exc_info=True)

    def _build_reports_tab(self) -> QWidget:
        """Measurement-report settings (Knut): the auto-save toggle, moved here
        from Beta, and the default Pass thresholds the report opens with. A home
        for any further report settings later."""
        page = QWidget()
        v = QVBoxLayout(page)
        v.setSpacing(12)
        v.setContentsMargins(12, 12, 12, 12)

        intro = QLabel(tr(
            "Settings for the Measurement Report, the tool that checks a "
            "measured chart against its design colours and tracks how a printer "
            "changes over time."), self)
        intro.setWordWrap(True)
        _ink(intro, "#909090", " font-size: 11px;", level="faint")
        v.addWidget(intro)

        # Auto-save (moved here from the Beta tab), in its own section so it lines
        # up with the defaults frame below (Knut).
        save_grp = QGroupBox(tr("Automatic Saving"), self)
        sg = QVBoxLayout(save_grp)
        sg.setSpacing(8)
        self._save_report_check = QCheckBox(
            tr("Save a measurement report after each measurement"), self)
        _rep_row = QHBoxLayout()
        _rep_row.addWidget(self._save_report_check)
        _rep_row.addStretch()
        _rep_row.addWidget(TooltipButton(
            tr("Save a measurement report after each measurement"),
            tr("When this is on, ChromIQ automatically writes a small dated "
            "report every time you finish measuring a chart, in a “reports” "
            "folder beside the measurement: the run's own for a profiling "
            "measurement, that date's own for a verification, and the "
            "project's cal/reports for a calibration. Each report records how "
            "close the measurement came to the chart's design colours: the "
            "colour accuracy, the worst patches, the cube corners, and the "
            "paper white and black. A verification is judged Pass or Fail "
            "against its limit set; a profiling measurement is recorded "
            "without a verdict.\n\n"
            "Why keep it on? Because the reports then build up over time, and "
            "the Measurement Report tool can plot how a chart's measurements "
            "change from one to the next: a gradual rise, or a shift in white "
            "or black, is a sign of ageing inks, or of a printer or an "
            "instrument that has changed. It's especially handy for regular "
            "verification measurements: the report shows you when the results "
            "have slipped far enough that re-profiling is worth it.\n\n"
            "It costs nothing noticeable and never changes your measurement "
            "files. Turn it off if you don't want this history. The Measure "
            "tab's “Save measurement report” box starts from this setting and "
            "can be changed there for a run.\n\n"
            "**Default:** on"),
            self))
        sg.addLayout(_rep_row)
        v.addWidget(save_grp)

        # #182 (Knut K1/K-c): the limits live in their own window; this frame
        # keeps the button that opens it. The checkbox that allowed editing a
        # run's limits after its first verification ("Allow editing of
        # thresholds after the first verification measurement") went with
        # "Unlock this run's limits" and the run lock (K31, Knut 5801677743).
        defaults_grp = QGroupBox(tr("Measurement Report Defaults"), self)
        gl = QVBoxLayout(defaults_grp)
        gl.setSpacing(8)
        _lim_row = QHBoxLayout()
        self._report_limits_btn = QPushButton(tr("Report limits…"), self)
        self._report_limits_btn.clicked.connect(self._open_report_limits)
        _lim_row.addWidget(self._report_limits_btn)
        _lim_row.addStretch()
        _lim_row.addWidget(TooltipButton(
            tr("Report limits"),
            tr("Opens the table of limit sets: every column a Measurement "
               "Report can be judged against, side by side. ChromIQ's own three "
               "sets and the two Custom sets can be edited there; the two ISO "
               "columns are read-only. The table also marks which set a new "
               "report starts on, unless its profile run has a default of its "
               "own, chosen from the report window's Edit limits….\n\n"
               "Changes made in that window are kept when you press Save here "
               "and dropped with Cancel, like every other setting on this "
               "tab.\n\n"
               "Restore Factory Defaults at the bottom of this window resets "
               "the edited sets as well. A saved report keeps the limits it "
               "was generated with, whatever is changed here."),
            self))
        gl.addLayout(_lim_row)
        # #182 (Knut, 2026-09-18, B8-388): the three DEFAULTS a report is made
        # with when nothing else decides. *"Below the Report Limits button ...
        # add a pulldown selector to select 'Report type, default', where the
        # selected option is used as default when opening measurement report
        # (when no report is showing) or when an automatic measurement report
        # is written after a completed measurement. It can also be the default
        # used when 'Report shown' is set to 'New report....'"*
        #
        # NOTHING HERE IS A "JUDGED AGAINST" SELECTOR, on his own rule: *"The
        # Report Limits button contain the Judged Against default chosen, so no
        # separate selection box is needed in the Preferences -> Reports tab."*
        from workflow.measurement_report import (REPORT_TYPE_MENU,
                                                 REPORT_TYPE_MENU_HEADING,
                                                 REPORT_TYPE_MENU_SPLIT)
        _type_row = QHBoxLayout()
        _type_row.addWidget(QLabel(tr("Report type, default:"), self))
        self._report_type_default_combo = QComboBox(self)
        for tid, name, _blurb, built in REPORT_TYPE_MENU:
            # K33: the ISO types also need their values loaded
            from workflow.measurement_report import report_type_is_built as _is_built
            built = _is_built(tid)
            if tid == REPORT_TYPE_MENU_SPLIT:
                self._report_type_default_combo.addItem(
                    tr(REPORT_TYPE_MENU_HEADING), "")
                _row = self._report_type_default_combo.count() - 1
                _m = self._report_type_default_combo.model()
                _it = _m.item(_row) if hasattr(_m, "item") else None
                if _it is not None:
                    _it.setEnabled(False)
            self._report_type_default_combo.addItem(tr(name), tid)
            if tid == "t4_printing_record":
                # K13 (Knut, beta 34): this default is for VERIFICATION
                # measurements, and a verification is never a Printing record;
                # a profiling measurement's report is always one, whatever
                # this says. Shown and refused, like the unbuilt types.
                _row = self._report_type_default_combo.count() - 1
                _m = self._report_type_default_combo.model()
                _it = _m.item(_row) if hasattr(_m, "item") else None
                if _it is not None:
                    _it.setEnabled(False)
            if not built:
                # SHOWN AND REFUSED, exactly as the report window shows them:
                # the two ISO types cannot be produced, and hiding them would
                # say nothing at all about why.
                _row = self._report_type_default_combo.count() - 1
                _m = self._report_type_default_combo.model()
                _it = _m.item(_row) if hasattr(_m, "item") else None
                if _it is not None:
                    _it.setEnabled(False)
        # K36-1 (Knut, #182 5820871320): choosing an ISO type as the default
        # also makes its standard's set the default limit set. `activated`
        # and not `currentIndexChanged`: only a user's choice moves the set,
        # never the pulldown being filled from the stored settings.
        self._report_type_default_combo.activated.connect(
            self._on_default_type_chosen)
        # its heading and refused entries drawn grey, as every list's (point
        # 3a; Knut's pass of 4.3.91, N4)
        from ui.widgets import grey_disabled_items
        grey_disabled_items(self._report_type_default_combo)
        _type_row.addWidget(self._report_type_default_combo, 1)
        _type_row.addWidget(TooltipButton(
            tr("Report type, default"),
            tr("Which kind of measurement report ChromIQ makes when nothing "
               "else has decided: the Measurement Report window opening on a "
               "run that has never generated one, “New report…” chosen in "
               "“Report shown”, and the report ChromIQ writes by itself after "
               "a measurement.\n\n"
               "**The type belongs to the report:** a report keeps the type it "
               "was made with, and choosing another in the report window "
               "changes only the report shown. So this is where every new "
               "report starts, of every profile run.\n\n"
               "It applies to every measurement that is not a profiling "
               "measurement: verifications, calibrations and files outside a "
               "project. A verification is never a Printing record, so that "
               "type cannot be chosen here. A profiling measurement's report "
               "is always the Printing record, whatever this is set to.\n\n"
               "Choosing one of the two ISO types keeps the default limit "
               "set when it is one of the four ISO sets, and otherwise makes "
               "the type's own ISO set the default limit set in Report "
               "limits…; choosing another type again puts back the set it "
               "replaced. "
               "While an ISO type is the default, the default limit set is "
               "one of the four ISO sets (ISO 12647-7, ISO 12647-8, Custom "
               "ISO 12647-7, Custom ISO 12647-8), and the others cannot be "
               "chosen there. A calibration run's report is never of an ISO "
               "type: it starts as a Full colour check, and any limit set "
               "may be chosen for it.\n\n"
               "**Default:** Full colour check"),
            self))
        gl.addLayout(_type_row)
        # **"SHOW ALL MEASUREMENT RUNS, BY DEFAULT" IS GONE (B8-590).** The
        # box it set a default for was removed from the Measurement Report
        # with the feature behind it (Knut, 2026-09-20: *"Remove the feature
        # 'Show all measurement runs' totally from the design, and any feature
        # that belongs to that button"*), so a preference for its starting
        # state has nothing left to start. A report covers the measurements
        # that are ticked, and the two buttons beside the list are how they
        # get ticked.
        _det_row = QHBoxLayout()
        self._report_details_default_check = QCheckBox(
            tr("Show detailed data for each run, by default"), self)
        _det_row.addWidget(self._report_details_default_check)
        _det_row.addStretch()
        _det_row.addWidget(TooltipButton(
            tr("Show detailed data for each run, by default"),
            tr("Whether a new report starts with the full breakdown for every "
               "run in it: the colour-accuracy table (with verdict words "
               "wherever the report judges; a Printing record has none), "
               "paper white and darkest black, the eight cube corners and the "
               "worst patches.\n\n"
               "It makes the report, and its PDF, considerably longer. A "
               "report you load from “Report shown” comes back with the "
               "setting it was made with.\n\n"
               "The report ChromIQ writes by itself after a measurement never "
               "carries it.\n\n"
               "**Default:** on"),
            self))
        gl.addLayout(_det_row)
        v.addWidget(defaults_grp)

        # Report title/filename prefixes (#130, Knut). The report picks the
        # profiling or verification line by whether its measurements are
        # colour-managed verifications; the date_time and optional profile name
        # are appended automatically.
        from PyQt6.QtWidgets import QLineEdit
        title_grp = QGroupBox(
            tr("Default measurement report title and file name"), self)
        tgl = QVBoxLayout(title_grp)
        tgl.setSpacing(8)
        # ONE GRID, SO THE THREE BOXES START AT ONE LEFT EDGE. Knut, #182
        # 5815501486 (2026-09-24): *"The three input boxes' left edges should
        # be aligned to the left edge of the 'Verification measurement runs'
        # input box."* Each line was its own QHBoxLayout, so each box started
        # wherever its own label ended. The labels share column 0, which is
        # as wide as the longest of them in whatever language is shown (in
        # English that is "Verification measurement runs:", so the boxes line
        # up with the one he named); the boxes share column 1 and take the
        # rest of the width.
        _tg = QGridLayout()
        _tg.setHorizontalSpacing(8)
        _tg.setVerticalSpacing(8)
        _tg.setColumnStretch(1, 1)
        self._report_title_prof_edit = QLineEdit(self)
        self._report_title_verify_edit = QLineEdit(self)
        # #182 K30 (B2): a calibration's report has its own title.
        self._report_title_cal_edit = QLineEdit(self)
        for _i, (_txt, _edit) in enumerate((
                (tr("Profiling measurement runs:"),
                 self._report_title_prof_edit),
                (tr("Verification measurement runs:"),
                 self._report_title_verify_edit),
                (tr("Calibration measurements:"),
                 self._report_title_cal_edit))):
            _lab = QLabel(_txt, self)
            _lab.setBuddy(_edit)
            _tg.addWidget(_lab, _i, 0)
            _tg.addWidget(_edit, _i, 1)
        tgl.addLayout(_tg)
        _apn_row = QHBoxLayout()
        self._report_add_profile_check = QCheckBox(
            tr("Add profile name in title and file name"), self)
        _apn_row.addWidget(self._report_add_profile_check)
        _apn_row.addStretch()
        _apn_row.addWidget(TooltipButton(
            tr("Report title and file name"),
            tr("The measurement report's first-page title and its saved PDF "
               "file name are built from these lines. ChromIQ uses the first "
               "line for a profiling report, the second for a verification "
               "report and the third for a report of a calibration (it can "
               "tell which from the measurements).\n\n"
               "The first-page title is just your text, “<your text>”, "
               "because the report already shows its date inside. The saved "
               "PDF file name adds the date and time: “<your text> - "
               "<date_time>.pdf”.\n\n"
               "Tick “Add profile name in title and file name” to also insert "
               "the profile (chart) name, giving the title “<your text> - "
               "<profile name>” and the file name “<your text> - <profile "
               "name> - <date_time>.pdf”.\n\n"
               "**Default:** the three suggested lines, profile name on."),
            self))
        tgl.addLayout(_apn_row)
        v.addWidget(title_grp)

        v.addStretch()
        return page

    def _show_raw_paths(self, on: bool) -> None:
        """The Raw photos group follows the camera profiles Beta's tick (the
        DCP part; one switch since 4.3.108). Its placeholders
        are filled the first time it is shown, never with the Beta off."""
        self._raw_paths_group.setVisible(bool(on))
        if not on or getattr(self, "_raw_placeholders_filled", False):
            return
        self._raw_placeholders_filled = True
        from workflow import dcp_texts as T
        from workflow import dng_converter as dc
        try:
            from workflow.libraw_capi import LibRaw, builtin_library
            lib = builtin_library()
            built_in = LibRaw.load(lib).version.split("-")[0] if lib else ""
        except Exception:  # noqa: BLE001 — a placeholder must never block
            built_in = ""
        self._raw_libraw_edit.setPlaceholderText(T.libraw_placeholder(built_in))
        try:
            found = dc.find("")
        except Exception:  # noqa: BLE001
            found = None
        self._dng_converter_edit.setPlaceholderText(
            T.converter_placeholder(str(found) if found else ""))

    def _build_raw_paths_group(self, page: QWidget) -> QGroupBox:
        """DCP camera profiles Beta (#223): where the raw photo readers are.

        Shown only while the Beta is ticked (it follows the tick at once); its
        three settings are read and written only while the Beta is on, so with
        the Beta off the store stays as it was. Rows are label, control and ⓘ
        (Basti's rule), the two paths with a folder button."""
        from workflow import dcp_texts as T
        from workflow import dng_converter as dc
        grp = QGroupBox(T.raw_group_title(), page)
        g = QGridLayout(grp)
        g.setHorizontalSpacing(8)
        g.setVerticalSpacing(6)
        g.setColumnStretch(1, 1)

        # The placeholders name the LibRaw that comes with ChromIQ and the DNG
        # Converter found; finding them loads a library and looks on the disk,
        # so that waits until the Beta is ticked (`_show_raw_paths`).
        self._raw_libraw_edit = QLineEdit(grp)
        lib_browse = make_browse_button(self, T.libraw_label().rstrip(":"),
                                        icon="folder")

        def _pick_libraw() -> None:
            from ui.widgets import open_file_dialog
            f = open_file_dialog(
                self, tr("Raw library (LibRaw)"),
                tr("LibRaw library (*.dylib *.so *.so.* *.dll);;All files (*)"),
                start_dir=str(Path(self._raw_libraw_edit.text()).parent)
                if self._raw_libraw_edit.text().strip() else "")
            if f:
                self._raw_libraw_edit.setText(f)

        lib_browse.clicked.connect(_pick_libraw)

        self._dng_converter_edit = QLineEdit(grp)
        conv_browse = make_browse_button(self, T.converter_label().rstrip(":"),
                                         icon="folder")

        def _pick_converter() -> None:
            from ui.widgets import open_file_dialog
            f = open_file_dialog(
                self, tr("Adobe DNG Converter"),
                tr("Adobe DNG Converter (*.app *.exe);;All files (*)"),
                start_dir=str(dc.default_locations()[0].parent)
                if dc.default_locations() else "")
            if f:
                self._dng_converter_edit.setText(f)

        conv_browse.clicked.connect(_pick_converter)

        self._raw_route_combo = NoScrollComboBox(grp)
        for data, label in T.route_choices():
            self._raw_route_combo.addItem(label, data)
        self._raw_route_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToContents)

        for r, (label, control, button, tip) in enumerate((
                (T.libraw_label(), self._raw_libraw_edit, lib_browse, T.libraw_help()),
                (T.converter_label(), self._dng_converter_edit, conv_browse,
                 T.converter_help()),
                (T.route_label(), self._raw_route_combo, None, T.route_help()))):
            g.addWidget(QLabel(label, grp), r, 0)
            if button is None:
                g.addWidget(control, r, 1, 1, 2, Qt.AlignmentFlag.AlignLeft)
            else:
                g.addWidget(control, r, 1)
                g.addWidget(button, r, 2)
            g.addWidget(TooltipButton(*tip, grp, min_width=640), r, 3)
        grp.setVisible(False)
        self._raw_paths_group = grp
        return grp

    def _build_paths_tab(self) -> QWidget:
        """Every folder ChromIQ reads or writes, in one place (Knut, #108):
        the two the user may change, and the rest visible with a Reveal
        button instead of buried in documentation."""
        import sys
        from core.i18n import user_i18n_dir
        from core.platform_paths import icc_install_dir, log_dir, presets_dir
        from core.preset_store import reveal_in_file_manager

        page = QWidget()
        v = QVBoxLayout(page)
        v.setSpacing(10)
        v.setContentsMargins(12, 12, 12, 12)

        grp_w = QGroupBox(tr("Where ChromIQ writes"), page)
        gw = QVBoxLayout(grp_w)

        folder_lbl = QLabel(
            tr("Default output folder (leave blank to use ~/ChromIQ/):"), self)
        folder_lbl.setWordWrap(True)
        gw.addWidget(folder_lbl)
        folder_row = QHBoxLayout()
        self._folder_edit = QLineEdit(self)
        self._folder_edit.setPlaceholderText(tr("~/ChromIQ/  (default)"))
        folder_row.addWidget(self._folder_edit, stretch=1)
        folder_browse = make_browse_button(self, tr("Select output folder"), icon="folder")
        folder_browse.clicked.connect(self._browse_folder)
        folder_row.addWidget(folder_browse)
        self._folder_zone = self._folder_drop(folder_row, gw,
                                              self._use_output_dir)

        inst_lbl = QLabel(tr(
            "Profile install folder — where “Install profile” copies a "
            "finished .icc (leave blank for your system's colour-profile "
            "folder):"), self)
        inst_lbl.setWordWrap(True)
        gw.addWidget(inst_lbl)
        inst_row = QHBoxLayout()
        self._profile_dir_edit = QLineEdit(self)
        self._profile_dir_edit.setPlaceholderText(
            str(icc_install_dir(ignore_override=True)))
        self._profile_dir_edit.setText(
            str(self._settings.get("profile_install_dir", "")))
        inst_row.addWidget(self._profile_dir_edit, stretch=1)
        inst_browse = make_browse_button(
            self, tr("Select profile install folder"), icon="folder")

        def _pick_profile_dir() -> None:
            d = open_dir_dialog(self, tr("Select profile install folder"),
                                start_dir=self._profile_dir_edit.text()
                                or str(icc_install_dir()))
            if d:
                self._use_profile_dir(d)

        inst_browse.clicked.connect(_pick_profile_dir)
        inst_row.addWidget(inst_browse)
        self._profile_dir_zone = self._folder_drop(inst_row, gw,
                                                   self._use_profile_dir)

        # Measurement sounds folder (#131). Blank = the bundled default pack;
        # point it at your own folder to add or replace sounds. The Sounds tab's
        # dropdowns list whatever .wav files are found in its three sub-folders.
        snd_lbl = QLabel(tr(
            "Measurement sounds folder — your own sounds for the Sounds tab "
            "(leave blank to use the sounds that come with ChromIQ). It should "
            "contain the sub-folders “measurement-events”, “slow-down” and "
            "“task-complete”; each .wav file inside becomes a choice in the "
            "matching dropdown."), self)
        snd_lbl.setWordWrap(True)
        gw.addWidget(snd_lbl)
        snd_row = QHBoxLayout()
        self._sound_dir_edit = QLineEdit(self)
        self._sound_dir_edit.setPlaceholderText(
            tr("(the sounds that come with ChromIQ)"))
        self._sound_dir_edit.setText(str(self._settings.get("sound_folder", "")))
        snd_row.addWidget(self._sound_dir_edit, stretch=1)
        snd_browse = make_browse_button(
            self, tr("Select measurement sounds folder"), icon="folder")

        def _pick_sound_dir() -> None:
            d = open_dir_dialog(self, tr("Select measurement sounds folder"),
                                start_dir=self._sound_dir_edit.text()
                                or str(Path.home()))
            if d:
                self._use_sound_dir(d)

        snd_browse.clicked.connect(_pick_sound_dir)
        snd_row.addWidget(snd_browse)
        self._sound_dir_zone = self._folder_drop(snd_row, gw,
                                                 self._use_sound_dir)
        v.addWidget(grp_w)
        v.addWidget(self._build_raw_paths_group(page))

        grp_r = QGroupBox(tr("For reference"), page)
        gr = QGridLayout(grp_r)
        gr.setHorizontalSpacing(8)
        gr.setVerticalSpacing(6)

        def _info_row(r: int, name: str, path: Path, about: str) -> None:
            lbl = QLabel(name, grp_r)
            lbl.setToolTip(about)
            gr.addWidget(lbl, r, 0)
            fld = QLineEdit(str(path), grp_r)
            fld.setReadOnly(True)
            fld.setToolTip(about)
            gr.addWidget(fld, r, 1)
            btn = QPushButton(tr("Reveal"), grp_r)
            btn.setStyleSheet("QPushButton { padding: 2px 12px; min-height: 0; }")
            btn.clicked.connect(
                lambda _=False, p=path: reveal_in_file_manager(
                    p if p.is_dir() or not p.suffix else p.parent))
            gr.addWidget(btn, r, 2)

        # The install location a USER thinks in: the .app bundle on macOS
        # (not its Contents/MacOS innards), the executable's folder elsewhere,
        # the repository when running from source (Knut).
        app_path = Path(sys.argv[0]).resolve()
        install = next((p for p in app_path.parents if p.suffix == ".app"),
                       app_path.parent)
        _info_row(0, tr("Log file:"), log_dir() / "chromiq.log",
                  tr("ChromIQ's session log — attach it to a bug report."))
        _info_row(1, tr("Presets:"), presets_dir(),
                  tr("Your saved presets as plain .json files — copy them to "
                     "another machine or share them."))
        _info_row(2, tr("Translation overrides:"), user_i18n_dir(),
                  tr("Drop an edited language file here (Tools → Translate / "
                     "edit language) and it overrides the built-in "
                     "translation."))
        _info_row(3, tr("ArgyllCMS binaries (change on General):"),
                  Path(str(self._settings.get("argyll_bin_path", ""))),
                  tr("The ArgyllCMS command-line tools ChromIQ runs. Change "
                     "the path on the General tab."))
        _info_row(4, tr("Installation:"), install,
                  tr("Where ChromIQ itself is installed."))
        gr.setColumnStretch(1, 1)
        v.addWidget(grp_r)
        v.addStretch()
        return page

    def _build_scanner_tab(self) -> QWidget:
        """Scanner/camera profiling: the misalignment-check thresholds (Knut,
        #108). Four plain numbers with friendly names — the checks themselves
        live in the Build profile with scanner or camera tool."""
        page = QWidget()
        v = QVBoxLayout(page)
        v.setSpacing(10)
        v.setContentsMargins(12, 12, 12, 12)

        intro = QLabel(tr(
            "When the scanner tool reads a scanned chart, it checks whether "
            "the reading grid actually sat on the patches. These are the "
            "limits those checks use. The defaults include a buffer for real "
            "scans (noisier than the built-in demo images) — loosen them if "
            "you get warnings on builds you've verified are fine, tighten "
            "them to be warned earlier."), page)
        intro.setWordWrap(True)
        _ink(intro, "#909090", " font-size: 11px;", level="faint")
        v.addWidget(intro)

        grp = QGroupBox(tr("Misalignment warnings"), page)
        g = QGridLayout(grp)
        g.setHorizontalSpacing(8)
        g.setVerticalSpacing(8)

        # Rows are grouped by which check they belong to, with a blank row
        # between groups so it's visible at a glance which limits work
        # together (Knut, #119):
        #   0,1  profile self-check      3  placement agreement
        #   5,6,7  patch-edge detection
        defaults = {0: "30", 1: "12", 3: "0.85", 5: "2", 6: "0.20", 7: "8"}

        def _row(r: int, label: str, spin, tip_title: str, tip_body: str) -> None:
            g.addWidget(QLabel(label, grp), r, 0)
            g.addWidget(spin, r, 1)
            body = tip_body + "\n\n" + tr("Default: {v}.").format(v=defaults[r])
            g.addWidget(TooltipButton(tip_title, body, grp), r, 2)

        def _gap(r: int) -> None:
            sp = QLabel("", grp)
            sp.setFixedHeight(10)
            g.addWidget(sp, r, 0)

        s = self._settings
        self._scan_peak_spin = NoScrollDoubleSpinBox(grp)
        self._scan_peak_spin.setRange(5.0, 200.0)
        self._scan_peak_spin.setDecimals(0)
        self._scan_peak_spin.setSingleStep(5.0)
        self._scan_peak_spin.setValue(float(s.get("scanner_selfcheck_peak", 30.0)))
        self._scan_peak_spin.setMinimumWidth(120)
        _row(0, tr("Warn when the finished profile fits worse than (peak):"), self._scan_peak_spin,
             tr("Profile self-check (after building)"),
             tr("After every build, colprof reports how well the finished "
                "profile fits its own measurements (\"peak err\"). An aligned "
                "read fits well; a grid that sat only half a patch off reads "
                "believable BLENDS of neighbouring colours — too subtle for "
                "the checks above, but the fit error jumps (60–90 instead of "
                "under 10).\n\n"
                "When the peak error is above this limit, ChromIQ warns you "
                "to check the diagnostic images before trusting the "
                "profile."))

        _gap(2)
        self._scan_check_spin = NoScrollDoubleSpinBox(grp)
        self._scan_check_spin.setRange(0.5, 0.99)
        self._scan_check_spin.setDecimals(2)
        self._scan_check_spin.setSingleStep(0.01)
        self._scan_check_spin.setValue(float(s.get("scanner_check_agreement", 0.85)))
        self._scan_check_spin.setMinimumWidth(120)
        _row(3, tr("Check alignment: flag placements below (0.5–0.99):"),
             self._scan_check_spin,
             tr("Placement agreement (Check alignment and building)"),
             tr("**In short:** this asks \"is my reading grid really on the "
                "patches, or would it fit better a little to one side?\" If a "
                "nearby position would fit better, ChromIQ tells you, and "
                "names the patches that look most wrong.\n\n"
                "You'll see two percentages, like \"worst 56.88 %, average "
                "96.70 %\". Every patch gets its own agreement number; "
                "\"worst\" is the single worst patch on the page and is the "
                "number that decides: when it falls below this setting, you "
                "get a warning. \"Average\" is simply the average of all the "
                "patches' numbers, so it tells you what kind of problem you "
                "have: a low worst with a high average means a few patches "
                "are off (a pulled corner, a local wrinkle), while both low "
                "means the whole grid has slipped.\n\n"
                "**What to change:** if you get warnings on scans you've checked "
                "by eye and know are fine, lower this. Raise it to be warned "
                "earlier. The default is calibrated on real scanned targets: "
                "a correctly placed grid reads about 90 % or better at any "
                "sample area, a single corner dragged inwards by a fiftieth "
                "of the grid already collapses the worst patch, and any offset "
                "under about 5 % of a patch passes.\n\n"
                "**How it works, if you're curious:** ChromIQ samples the scan at "
                "your grid position and again at every rung of a ladder "
                "around it: 24 steps of 5 % of a patch, in all 8 directions. "
                "Each patch is then ranked on its own ladder: its best "
                "reading anywhere is that patch's 100 %; each direction "
                "contributes its worst reading, directions where the reading "
                "never worsens are ignored, and the mildest of the remaining "
                "direction-worsts is that patch's 0 %. Your grid position "
                "lands somewhere between, separately for every patch, so "
                "one misplaced patch shows even when the rest of the page "
                "is perfect.\n\n"
                "The same check runs for every page when you build: a "
                "flagged page is listed in the warning popup before "
                "anything is built."))
        _gap(4)
        self._scan_flank_min_combo = NoScrollComboBox(grp)
        self._scan_flank_min_combo.addItem(tr("Off — don't detect patch edges"), 0)
        for _n in range(1, 10):
            self._scan_flank_min_combo.addItem(str(_n), _n)
        _cur = int(s.get("scanner_flank_min_boxes", 2))
        self._scan_flank_min_combo.setCurrentIndex(
            max(0, self._scan_flank_min_combo.findData(_cur)))
        self._scan_flank_min_combo.setMinimumWidth(120)
        _row(5, tr("Warn when this many patches sit on an edge (Off, 1–9):"),
             self._scan_flank_min_combo,
             tr("How many patches on an edge before you're warned"),
             tr("**In short:** ChromIQ checks each reading box separately to see "
                "whether it is sitting on the border between two patches "
                "instead of squarely inside one. This setting says how many "
                "patches have to be caught doing that, at the same time, "
                "before you get a misalignment warning.\n\n"
                "It counts whole patches of the reading grid — not the small "
                "sensing cells inside a single patch. Choose Off to switch "
                "edge detection off completely; the placement-agreement check "
                "above keeps running either way.\n\n"
                "**What to change:** lower it (1 or 2) to be warned as soon as a "
                "single patch lands on a border. Raise it if a target's own "
                "printed design keeps triggering warnings on grids you know "
                "are correct.\n\n"
                "**Why the default is 2:** an edge has to look like a straight "
                "border line before a patch is counted at all (see the "
                "settings below), so grain, specks and a target's own "
                "printed features can't inflate the count — on real "
                "600 dpi scans of a LaserSoft and a Wolf Faust IT8, a "
                "correct grid leaves at most 1 counted patch. Dragging one "
                "corner of the grid inwards, until a few patches in that "
                "corner straddle their borders, leaves 3 or more; sliding "
                "the whole grid a fifth of a patch sideways leaves over a "
                "hundred. So 2 warns at the earliest reliable moment "
                "without crying wolf on a correct grid."))
        self._scan_flank_spin = NoScrollDoubleSpinBox(grp)
        self._scan_flank_spin.setRange(0.02, 0.50)
        self._scan_flank_spin.setDecimals(2)
        self._scan_flank_spin.setSingleStep(0.01)
        self._scan_flank_spin.setValue(float(s.get("scanner_flank_limit", 0.20)))
        self._scan_flank_spin.setMinimumWidth(120)
        _row(6, tr("…counting a patch as on an edge above (0.02–0.5):"),
             self._scan_flank_spin,
             tr("How strong an edge has to be to count"),
             tr("**In short:** this is how obvious a patch border has to look "
                "before ChromIQ decides a reading box is sitting on it. "
                "Lower = stricter, so fainter borders count. It works "
                "together with the setting above: this one decides which "
                "patches are \"on an edge\", that one decides how many of "
                "them it takes to warn you.\n\n"
                "**What the number means:** it is NOT a percentage difference "
                "between two patches. It measures how STEEPLY the colour "
                "changes inside the box, compared with the gentle speckle of "
                "print grain and scanner noise on the same page. 0.20 means "
                "the box contains a colour change a fifth of the page's whole "
                "brightness range steeper than that grain. A patch border is "
                "a sharp step, so it towers over grain even when the two "
                "patches themselves are similar in colour.\n\n"
                "**What to change:** below about 0.06 you start counting the "
                "grain itself and will get false warnings. Above about 0.30, "
                "genuinely misplaced boxes go unnoticed. If you scan a very "
                "noisy or textured paper, raise it a little.\n\n"
                "**How it works, if you're curious:** every patch carries a fine "
                "grid of 30×30 small sensing cells (15×15 on low-resolution "
                "scans), spread over 85 % of the patch's width and height — "
                "shaped with the same equal-margin rule as the reading box, "
                "so the two always stay parallel. Only the cells around the "
                "reading box are awake: the box itself plus one thin ring of "
                "cells just outside it, so a border is spotted the moment it "
                "comes close to what is actually being READ — equally from "
                "every side, and following your Patch sample area setting in "
                "and out. Each awake cell records the steepest colour change "
                "it can see — in brightness and in two colour-opponent "
                "channels, so a border between two patches of the same "
                "brightness is still caught. A box counts as being on an "
                "edge only when enough cells light up in a straight row "
                "(see the setting below — a border is a line, while dust "
                "specks clump and grain scatters) AND the box reads clean a "
                "little to one side — that last rule is what stops a "
                "target's own printed bars and wedges from counting. The "
                "box's edge strength is then its third-strongest cell — the "
                "scale this limit is calibrated on.\n\n"
                "**Where the default comes from:** on real 600 dpi IT8 scans the "
                "page grain sits around 0.04 and reaches 0.05 on the noisiest "
                "patches. Half of all real patch borders are above 0.08, and "
                "the borders a misplaced box actually lands on read 0.20 and "
                "up. Together with a count of 2 above, 0.20 leaves a correctly "
                "placed grid completely silent."))
        self._scan_flank_cells_combo = NoScrollComboBox(grp)
        for _n in range(2, 21):
            self._scan_flank_cells_combo.addItem(str(_n), _n)
        _cur_c = int(s.get("scanner_flank_min_cells", 8))
        self._scan_flank_cells_combo.setCurrentIndex(
            max(0, self._scan_flank_cells_combo.findData(_cur_c)))
        self._scan_flank_cells_combo.setMinimumWidth(120)
        _row(7, tr("…needing this many sensing cells in a row (2–20):"),
             self._scan_flank_cells_combo,
             tr("How many sensing cells make an edge"),
             tr("**In short:** this protects you against grain and dust specks "
                "in the scan being mistaken for patch edges. Each patch is "
                "checked with a fine grid of small sensing cells; a patch "
                "border is only believed when at least this many cells "
                "light up TOGETHER, side by side in a straight row — "
                "because a border is a line, and a line crosses one cell "
                "after the next. Grain and dust can't do that: a speck "
                "lights a small clump, scattered noise lights lonely cells, "
                "and neither forms a straight row.\n\n"
                "This counts the small cells INSIDE one patch of the "
                "reading grid — not whole patches. (The setting above, "
                "\"Warn when this many patches sit on an edge\", counts "
                "whole patches.)\n\n"
                "The number counts real sensing cells, exactly as set: 6 "
                "means a straight run of 6 cells of the 30×30 sensing "
                "grid, 8 means 8 — the value is never converted or scaled. "
                "The maximum of 20 is 20 of the 30 cells along one side of "
                "that grid: two thirds of a patch have to lie on a straight "
                "colour change in a row before it can count as an edge.\n\n"
                "**What to change:** if a grainy or textured scan keeps "
                "flagging patches you know are clean, raise this — a real "
                "border crosses the whole box, so it easily lights more "
                "cells than any speck, and there is room up to 20. Lower it "
                "if you want the earliest possible warning and your scans "
                "are very clean.\n\n"
                "**Why the default is 8:** on real 600 dpi scans, grain and "
                "even a long narrow speck of grey inside a patch light "
                "straight runs of only a few cells, while a genuine border "
                "crosses the whole reading box — dozens of cells in a row. "
                "8 sits comfortably above anything grain produces and far "
                "below what every real border delivers.\n\n"
                "More than one group can be checked at once: if a speck "
                "lights a few cells in one corner while a real border "
                "crosses elsewhere in the same box, the border still "
                "counts — the speck can't mask it.\n\n"
                "**How it works, if you're curious:** every patch carries a "
                "30×30 grid of sensing cells (15×15 on low-resolution "
                "scans), spread over 85 % of the patch's width and height "
                "and shaped with the same equal-margin rule as the reading "
                "box, so the two always stay parallel. Only the cells "
                "around the reading box are awake — the box itself plus one "
                "thin ring just outside it, following your Patch sample "
                "area setting in and out — so a border is spotted the "
                "moment it comes close to what is actually being read. "
                "Each awake cell records the steepest colour change it "
                "sees. The hot cells must contain a straight run of at "
                "least this length, roughly parallel to a box side — the "
                "reading grid is aligned with the chart, so a genuine "
                "patch border always runs parallel to the box edges."))
        self._scan_avg_spin = NoScrollDoubleSpinBox(grp)
        self._scan_avg_spin.setRange(2.0, 60.0)
        self._scan_avg_spin.setDecimals(1)
        self._scan_avg_spin.setSingleStep(1.0)
        self._scan_avg_spin.setValue(float(s.get("scanner_selfcheck_avg", 12.0)))
        self._scan_avg_spin.setMinimumWidth(120)
        _row(1, tr("…and its average error is also above:"), self._scan_avg_spin,
             tr("Why BOTH numbers must be high"),
             tr("The self-check only warns when the peak AND the average fit "
                "error are both above their limits.\n\n"
                "A small Matrix profile legitimately fits a few extreme "
                "colours poorly — a perfectly aligned build can show a peak "
                "around 30 while its average stays low (about 8). A misplaced "
                "grid is different: it degrades EVERY patch, so the average "
                "climbs too (35–45 in real misalignment tests). Requiring "
                "both numbers keeps honest builds quiet without letting a "
                "shifted grid through."))
        g.setColumnStretch(3, 1)
        v.addWidget(grp)
        v.addStretch()
        return page

    def _build_margin_thresholds_tab(self) -> QWidget:
        """Per-(instrument, paper+orientation) minimum-margin editor.

        Instrument + paper pulldowns pick the active combo; below them a
        free-text description and a small L/R/T/B table hold that combo's
        editable minimums. The two behaviour checkboxes gate the Create Chart
        inspector; "Notify…" is greyed out while the frame is hidden.
        """
        page = QWidget()
        v = QVBoxLayout(page)
        v.setSpacing(10)
        v.setContentsMargins(12, 12, 12, 12)

        from ui.margin_inspector_panel import guided_minimums_note
        intro_row = QHBoxLayout()
        intro = QLabel(tr(
            "The smallest margins and the longest strip that suit your "
            "measuring ruler, for each instrument, paper size and "
            "orientation. Create Chart warns you when a chart does not keep "
            "to them. You can change every value to suit your own ruler."), self)
        intro.setWordWrap(True)
        _ink(intro, "#909090", " font-size: 11px;", level="faint")
        intro_row.addWidget(intro, stretch=1)
        intro_row.addWidget(TooltipButton(
            tr("About instrument limits"),
            tr("How much empty paper your instrument needs around the "
               "patches. This is not about what your printer can print.\n\n"
               "**Why it matters:** instruments such as the i1Pro and the "
               "ColorMunki slide along the chart, usually in a ruler that "
               "rests on the sheet. If the patches are too close to the edge, "
               "the instrument can slip off the paper or run into the end of "
               "the ruler, and the reading fails.\n\n"
               "**If unsure:** leave the values as they are. They suit the "
               "usual rulers.\n\n"
               "**To set your own:**\n"
               "• Choose the instrument, the paper size and its orientation "
               "at the top. Each combination has its own values.\n"
               "• Type the smallest margin you want at the left, right, top "
               "and bottom.\n"
               "• If you like, type a description, for example which ruler "
               "the values are for.\n\n"
               "**What ChromIQ does with them:** it measures every new chart "
               "in the preview and warns you when a margin is smaller than "
               "the value here. You can print the chart anyway. The two tick "
               "boxes above hide the panel or switch the warning off.\n\n"
               "**If you lay the sheet sideways into the ruler:** the values "
               "always belong to the sheet as the preview shows it.")
            + "\n\n" + guided_minimums_note(),
            self,
        ))
        v.addLayout(intro_row)

        # In-memory working copy; committed to settings on Save. Read via the
        # generic get + module parser so any settings object (incl. test doubles
        # with only get/set) works.
        from core.settings import parse_margin_thresholds
        self._margin_table = parse_margin_thresholds(
            self._settings.get("margin_thresholds", ""))

        # ---- behaviour checkboxes ----
        self._margin_show_check = QCheckBox(
            tr("Show the “Measured from Preview” frame in Create Chart"), self)
        # Sibling toggle for the other Create-Chart preview panel, kept next to
        # the "Measured from Preview" one since they sit side by side under the
        # preview (Knut, #93).
        self._layout_info_show_check = QCheckBox(
            tr("Show the “Chart layout information” panel in Create Chart"), self)
        self._margin_notify_check = QCheckBox(
            tr("Notify when a measured margin is below its threshold"), self)
        self._margin_show_check.toggled.connect(self._sync_margin_notify_enabled)
        v.addWidget(self._margin_show_check)
        v.addWidget(self._layout_info_show_check)
        v.addWidget(self._margin_notify_check)

        # ---- combo selectors ----
        sel = QGridLayout()
        sel.addWidget(QLabel(tr("Instrument:"), self), 0, 0)
        self._margin_instr = NoScrollComboBox(self)
        _margin_instruments = list(self._MARGIN_INSTRUMENTS)
        # The i1iSis family (a Beta, restart to apply): its own limits, only
        # while it is offered (`workflow.isis.support`).
        from workflow.isis.support import THRESHOLD_LABEL, isis_enabled
        if isis_enabled():
            _margin_instruments.append(THRESHOLD_LABEL)
        # …and the Barbieri Spectro 100xy (a Beta), the same way.
        from workflow.barbieri.support import barbieri_enabled
        if barbieri_enabled():
            from workflow.barbieri.support import \
                THRESHOLD_LABEL as _B_THRESHOLD_LABEL
            _margin_instruments.append(_B_THRESHOLD_LABEL)
        self._margin_instr.addItems(_margin_instruments)
        # …and the i1iO table (a Beta; Basti, 2026-12-01): one row for every
        # sheet, kept under a stable key (`core.settings.I1IO_LIMITS_KEY`),
        # never under the shown name (challenge S1)
        from workflow.i1io.support import i1io_enabled
        if i1io_enabled():
            from core.settings import I1IO_HEX_LIMITS_FLAG, I1IO_LIMITS_FLAG
            self._margin_instr.addItem(tr("i1iO 2 + i1Pro 2 (Beta)"),
                                       I1IO_LIMITS_FLAG)
            # …and its row for charts read patch by patch (hexagonal patches,
            # Knut's check of 4.3.90, point 9)
            self._margin_instr.addItem(
                tr("i1iO 2 + i1Pro 2, hexagonal patches (Beta)"),
                I1IO_HEX_LIMITS_FLAG)
        sel.addWidget(self._margin_instr, 0, 1)
        sel.addWidget(QLabel(tr("Paper size:"), self), 0, 2)
        self._margin_paper = NoScrollComboBox(self)
        self._margin_paper.addItems(
            [f"{p} {o}" for p in self._MARGIN_PAPERS for o in self._MARGIN_ORIENTS])
        sel.addWidget(self._margin_paper, 0, 3)
        sel.setColumnStretch(1, 1)
        sel.setColumnStretch(3, 1)
        v.addLayout(sel)

        # ---- description ----
        desc_row = QHBoxLayout()
        desc_row.addWidget(QLabel(tr("Description:"), self))
        self._margin_desc = QLineEdit(self)
        self._margin_desc.setPlaceholderText(
            tr("e.g. which ruler / jig these margins are for"))
        desc_row.addWidget(self._margin_desc, stretch=1)
        v.addLayout(desc_row)

        # ---- L/R/T/B value table (1-decimal mm, #85) ----
        grid = QGridLayout()
        self._margin_fields: dict[str, NoScrollDoubleSpinBox] = {}
        # in Create Chart's order, Top, Right, Bottom, Left (Knut's pass of
        # 4.3.91, N3); the keys, and so what is stored, are unchanged
        for col, (key, label) in enumerate(
                (("T", tr("Top")), ("R", tr("Right")),
                 ("B", tr("Bottom")), ("L", tr("Left")))):
            grid.addWidget(QLabel(label, self), 0, col, Qt.AlignmentFlag.AlignHCenter)
            sb = NoScrollDoubleSpinBox(self)
            # No cap but the largest page ChromIQ makes (4.3.57): these are
            # the margins "Use instrument margins" puts into Create Chart,
            # whose own boxes lost their 60 mm cap for having no physical
            # reason; 100 mm here had none either.
            from workflow.page_output.support import CUSTOM_MM_MAX
            sb.setRange(0, CUSTOM_MM_MAX)
            sb.setDecimals(1)
            sb.setSingleStep(0.5)
            sb.setSuffix(" mm")
            sb.valueChanged.connect(self._on_margin_field_changed)
            self._margin_fields[key] = sb
            grid.addWidget(sb, 1, col)
        # the i1iO's own (i), shown only for its row
        self._margin_i1io_tip = TooltipButton(
            tr("i1iO table margins"), self._i1io_limits_help(), self)
        self._margin_i1io_tip.setVisible(False)
        grid.addWidget(self._margin_i1io_tip, 1, 4)
        v.addLayout(grid)

        # ---- strip-length limit (the instrument's ruler / jig max, mm) ----
        # Configurable per combo (Knut #93). The Create Chart preview warns when a
        # strip is longer than this. 0 = use the instrument's built-in ruler.
        ruler_row = QHBoxLayout()
        ruler_row.addWidget(QLabel(tr("Strip length limit:"), self))
        self._margin_ruler = NoScrollDoubleSpinBox(self)
        self._margin_ruler.setRange(0, 2000)
        self._margin_ruler.setDecimals(0)
        self._margin_ruler.setSingleStep(10)
        self._margin_ruler.setSuffix(" mm")
        self._margin_ruler.setSpecialValueText(tr("instrument default"))
        self._margin_ruler.valueChanged.connect(self._on_margin_field_changed)
        ruler_row.addWidget(self._margin_ruler)
        ruler_row.addWidget(TooltipButton(
            tr("Strip length limit"),
            tr("The longest strip your ruler can take. If a chart has longer "
               "strips, Create Chart warns you.\n\n"
               "**If unsure:** leave it as it is. Change it only if your "
               "ruler is not the usual one. To go back, type the built-in "
               "value again.\n\n"
               "**It only sets the warning:** it does not make the strips "
               "shorter or longer. With “Prioritise chart area” (in MANUAL, a "
               "new chart for an i1Pro or a ColorMunki starts with it), "
               "strips fill the sheet from the top margin to the bottom "
               "margin. Make one of these margins larger to get shorter "
               "strips. With “Prioritise patch size”, use “Max strip length” "
               "in Create Chart.\n\n"
               "**The built-in values:**\n"
               "• **i1Pro, i1Pro 2, i1Pro 3:** 240 mm\n"
               "• **i1Pro 3 Plus:** 475 mm. X-Rite gives 515 mm as the "
               "longest scan on its long ruler, and the instrument needs "
               "20 mm of it before and 20 mm after the patches\n"
               "• **ColorMunki, i1Studio:** None, because these instruments "
               "have no ruler of a fixed length\n"
               "• **SpectroScan:** None, because the table moves to each "
               "patch by itself\n"
               "• **CR30:** None, because you place it on each patch by hand\n"
               "• **i1iO 2:** not used. ChromIQ keeps every strip inside the "
               "area the arm can reach."), self))
        ruler_row.addStretch(1)
        v.addLayout(ruler_row)

        # Restore-defaults button: re-seed the whole table to the shipped
        # defaults. Needed because changing the built-in defaults between
        # versions does NOT touch thresholds you've already saved (#82).
        reset_row = QHBoxLayout()
        reset_row.addStretch()
        reset_btn = QPushButton(tr("Restore default thresholds"), self)
        reset_btn.setToolTip(tr(
            "Sets the margins of every instrument and paper size back to the "
            "values ChromIQ comes with. Your own values are lost. Use it if "
            "you want to start again, or if an update brought new values: "
            "ChromIQ keeps yours until you press this."))
        reset_btn.clicked.connect(self._restore_default_margin_thresholds)
        reset_row.addWidget(reset_btn)
        v.addLayout(reset_row)
        v.addStretch()

        # React to combo changes (load that combo's values). The i1iO's one
        # paper entry is put in place first.
        self._margin_paper_items = [self._margin_paper.itemText(i)
                                    for i in range(self._margin_paper.count())]
        self._margin_instr.currentIndexChanged.connect(
            self._sync_margin_paper_for_instr)
        self._margin_instr.currentIndexChanged.connect(self._load_margin_combo)
        self._margin_paper.currentIndexChanged.connect(self._load_margin_combo)
        self._margin_desc.textChanged.connect(self._on_margin_desc_changed)
        # Preselect the combo active in Create Chart (#80), else the first
        # pulldown entries.
        combo = self._initial_margin_combo
        if combo:
            instr_label, paper_name, orient = combo
            i = self._margin_instr.findData(instr_label)
            if i < 0:
                i = self._margin_instr.findText(instr_label)
            if i >= 0:
                self._margin_instr.setCurrentIndex(i)
            j = self._margin_paper.findText(f"{paper_name} {orient}")
            if j >= 0:
                self._margin_paper.setCurrentIndex(j)
        self._loading_margin_combo = False
        self._load_margin_combo()
        return page

    def _margin_is_i1io(self) -> bool:
        """Either i1iO row (strips or hexagonal patches)."""
        from core.settings import I1IO_HEX_LIMITS_FLAG, I1IO_LIMITS_FLAG
        return self._margin_instr.currentData() in (I1IO_LIMITS_FLAG,
                                                    I1IO_HEX_LIMITS_FLAG)

    def _margin_is_i1io_hex(self) -> bool:
        """The i1iO's row for charts of hexagonal patches."""
        from core.settings import I1IO_HEX_LIMITS_FLAG
        return self._margin_instr.currentData() == I1IO_HEX_LIMITS_FLAG

    def _i1io_row_base(self) -> "dict[str, float]":
        """The built-in values of the i1iO row shown (landscape edges)."""
        from workflow.i1io.chart import (base_margins_hex_landscape_mm,
                                         base_margins_landscape_mm)
        vals = (base_margins_hex_landscape_mm() if self._margin_is_i1io_hex()
                else base_margins_landscape_mm())
        return dict(zip(("T", "R", "B", "L"), vals))

    @staticmethod
    def _i1io_hex_limits_help() -> str:
        return tr(
            "These are the four margins of an i1iO chart of hexagonal "
            "patches, named as Create Chart's preview shows the sheet and as "
            "it lies on the table.\n\n"
            "**A chart of hexagonal patches is read patch by patch.** The arm "
            "goes to the middle of each patch and reads it standing still, so "
            "it needs no blank paper before and after the strips, and this "
            "row can be smaller than the row for square patches:\n"
            "• **Top**: the patch numbers, and the clip border when it is on.\n"
            "• **Bottom**: the corner brackets beside the last row of "
            "patches, and the Sheet text.\n"
            "• **Left**: the strip letters.\n"
            "• **Right**: the corner brackets beside the last patches.\n\n"
            "**The starting values** (Top 16, Right 6, Bottom 6, Left 12 mm) "
            "keep the corner brackets at least 5 mm from the edge of the "
            "sheet, which most printers print.\n\n"
            "**You can go lower.** The arm reaches every point of an A4 or "
            "Letter sheet. What limits you is your printer: a bracket in the "
            "edge your printer leaves white cannot be aimed at. Set that edge "
            "under “Printer's unprinted edge for i1iO charts” in the Printing tab, and Create "
            "Chart warns you when a bracket or a patch comes closer to the "
            "edge than that.")

    @staticmethod
    def _i1io_limits_help() -> str:
        return tr(
            "These are the four margins of an i1iO chart, named as Create "
            "Chart's preview shows the sheet and as it lies on the table "
            "(the same way round as the margin boxes in Create Chart):\n"
            "• **Top**: the patch numbers, and the clip border when it is on.\n"
            "• **Bottom**: the corner brackets and the line with the chart's "
            "name.\n"
            "• **Left**: the strip letters, and the blank paper the arm reads "
            "before the first patch of every strip.\n"
            "• **Right**: the blank paper the arm reads after the last patch "
            "of every strip.\n\n"
            "**The starting values are the margins ChromIQ's i1iO charts use "
            "today** (Top 16, Right 12, Bottom 15, Left 21 mm). They work well "
            "on a real table, and they are the same for every sheet size.\n\n"
            "**Charts of hexagonal patches have their own row**, “i1iO 2 + "
            "i1Pro 2, hexagonal patches”: they are read patch by patch and "
            "need no blank paper before and after the strips.\n\n"
            "**You can go higher or lower.** Higher leaves more blank paper "
            "and fits fewer patches. Lower fits more patches, and Create Chart "
            "tells you what may happen:\n"
            "• Left or Right lower: the blank paper the arm reads before and "
            "after each strip comes closer to the edge of the sheet. ChromIQ "
            "does not make a chart where it would come closer than 2 mm, "
            "because the instrument could catch the edge of the paper there. "
            "On a chart of square patches that point is reached at a right "
            "margin of 12 mm; a chart of hexagonal patches has no such blank "
            "paper and can go lower.\n"
            "• Left lower: the strip letters, which stand beyond that blank "
            "paper, move towards the edge of the sheet, and part of them may "
            "not be printed (Create Chart says so).\n"
            "• Bottom lower: the corner brackets come closer to the edge, "
            "where many printers print nothing. Create Chart warns you when a "
            "bracket comes closer than “Printer's unprinted edge for i1iO charts” in the "
            "Printing tab (5 mm unless you change it). The text at the bottom "
            "moves out of the way of the patches, or is left off.\n"
            "• Top or Bottom lower without brackets: patches very close to the "
            "edge may not print fully. Top lower: the patch numbers may be "
            "left off (they are only there for you).\n\n"
            "**Nothing here can send the arm off the sheet.** Create Chart "
            "does not make a chart with a patch, a corner bracket or a strip's "
            "blank paper off the sheet, and START never sends the arm past "
            "the area it has checked.")

    def _sync_margin_paper_for_instr(self, *_a) -> None:
        """The paper box for the instrument chosen: the i1iO has one entry,
        greyed (one row for every sheet), every other instrument the paper
        sizes, at the one chosen before."""
        box = self._margin_paper
        on = self._margin_is_i1io()
        showing = box.count() == 1 and box.itemData(0) == "all"
        if on == showing:
            return
        box.blockSignals(True)
        try:
            if on:
                self._margin_paper_prev = box.currentIndex()
                box.clear()
                box.addItem(tr("Every sheet size"), "all")
                box.setEnabled(False)
                box.setToolTip(tr(
                    "The i1iO table needs the same paper around its patches on "
                    "every sheet, so it has one set of margins. A sheet larger "
                    "than the table is cut into pieces, and these margins are "
                    "on each piece."))
            else:
                box.clear()
                box.addItems(self._margin_paper_items)
                box.setCurrentIndex(max(0, int(getattr(
                    self, "_margin_paper_prev", 0) or 0)))
                box.setEnabled(True)
                box.setToolTip("")
        finally:
            box.blockSignals(False)

    def _tint_i1io_fields(self) -> None:
        """A field of the i1iO row below its built-in value is outlined in
        amber and says so: allowed, with what it may cost behind the (i)."""
        on = self._margin_is_i1io()
        base = self._i1io_row_base() if on else {}
        for key, sb in self._margin_fields.items():
            low = on and sb.value() < base.get(key, 0.0) - 1e-6
            sb.setStyleSheet(
                "QDoubleSpinBox { border: 2px solid #d39b1e; border-radius: 3px; }"
                if low else "")
            sb.setToolTip(tr(
                "Lower than the {mm} mm ChromIQ's i1iO charts use. That is "
                "allowed: the (i) beside the margins says what may happen."
            ).format(mm=f"{base.get(key, 0.0):g}") if low else "")

    def _current_margin_key(self) -> str:
        from core.settings import (I1IO_HEX_LIMITS_KEY, I1IO_LIMITS_KEY,
                                   margin_combo_key)
        if self._margin_is_i1io_hex():
            return I1IO_HEX_LIMITS_KEY
        if self._margin_is_i1io():
            return I1IO_LIMITS_KEY

        instr = self._margin_instr.currentText()
        paper_orient = self._margin_paper.currentText()
        # paper_orient is "A4 Landscape" → split into paper + orientation
        parts = paper_orient.rsplit(" ", 1)
        paper, orient = (parts[0], parts[1]) if len(parts) == 2 else (paper_orient, "")
        return margin_combo_key(instr, paper, orient)

    def _load_margin_combo(self) -> None:
        """Populate the description + L/R/T/B fields from the selected combo."""
        self._loading_margin_combo = True
        if self._margin_is_i1io():
            self._load_i1io_margin_row()
            self._loading_margin_combo = False
            return
        if getattr(self, "_margin_i1io_tip", None) is not None:
            self._margin_i1io_tip.setVisible(False)
        self._margin_ruler.setEnabled(True)
        self._margin_ruler.setToolTip("")
        self._tint_i1io_fields()
        entry = self._margin_table.get(self._current_margin_key(), {})
        self._margin_desc.setText(str(entry.get("desc", "")))
        # AN EMPTY ROW SHOWS WHAT THE TICK USES (lessons audit 2026-12-04,
        # F3): with no row stored, Create Chart's "Use instrument margins"
        # takes the instrument's built-in values, and this row showed
        # 0 / 0 / 0 / 0. Shown only: nothing is stored until a number is
        # changed, so a later change of a built-in value still reaches you.
        builtin = None if entry else self._builtin_margin_row()
        for key, sb in self._margin_fields.items():
            try:
                if builtin is not None:
                    sb.setValue(round(float(builtin[key]), 1))
                else:
                    sb.setValue(round(float(entry.get(key, 0)), 1))
            except (TypeError, ValueError, KeyError):
                sb.setValue(0.0)
        self._margin_desc.setPlaceholderText(
            tr("Built-in values: no margins of your own are stored for this "
               "instrument and paper. Change a number to store your own.")
            if builtin is not None else
            tr("e.g. which ruler / jig these margins are for"))
        # Strip-length limit: show the EFFECTIVE value — the user's override
        # if set, otherwise the instrument's own built-in ruler (240 mm i1Pro,
        # 475 mm i1Pro 3+, None for ColorMunki / SpectroScan). No hidden
        # hardcoded "instrument default" any more (Knut).
        from workflow.layout_engine.instruments import default_ruler_mm
        instr = self._margin_instr.currentText()
        default_ruler = default_ruler_mm(instr)
        try:
            override = round(float(entry.get("ruler", 0) or 0), 0)
        except (TypeError, ValueError):
            override = 0.0
        # "None" is shown at value 0 for instruments that have no ruler.
        self._margin_ruler.setSpecialValueText(tr("None"))
        self._margin_ruler.setValue(override if override > 0 else default_ruler)
        self._loading_margin_combo = False

    def _builtin_margin_row(self) -> "dict | None":
        """``{"T","R","B","L"}`` the selected instrument and paper use when no
        row is stored (`instruments.builtin_instrument_margins`, the values
        Create Chart's "Use instrument margins" then fills in), or None when
        they cannot be worked out."""
        from core.settings import THRESHOLD_INSTR_LABEL, _CANON_PAPER_BY_DIMS
        from workflow.layout_engine import papers
        from workflow.layout_engine.instruments import \
            builtin_instrument_margins
        label = self._margin_instr.currentText()
        code = next((c for c, lbl in THRESHOLD_INSTR_LABEL.items()
                     if lbl == label), None)
        parts = self._margin_paper.currentText().rsplit(" ", 1)
        if code is None or len(parts) != 2:
            return None
        dims = next((d for d, n in _CANON_PAPER_BY_DIMS.items()
                     if n == parts[0]), None)
        if dims is None:
            return None
        short, long_ = dims
        w, h = (long_, short) if parts[1] == "Landscape" else (short, long_)
        try:
            m = builtin_instrument_margins(code, papers.code_of((w, h)))
        except Exception:      # noqa: BLE001 - shown as before
            return None
        return {"T": m["t"], "R": m["r"], "B": m["b"], "L": m["l"]}

    def _load_i1io_margin_row(self) -> None:
        """The i1iO row: the stored edges, else the built-in values
        (`core.settings.i1io_limits_row`); its strip length is not used."""
        from core.settings import i1io_limits_row
        row = i1io_limits_row(self._margin_table,
                              hexagonal=self._margin_is_i1io_hex())
        self._margin_desc.setText(str(row.get("desc", "")))
        for key, sb in self._margin_fields.items():
            sb.setValue(round(float(row[key]), 1))
        self._margin_ruler.setSpecialValueText(tr("None"))
        self._margin_ruler.setValue(0)
        self._margin_ruler.setEnabled(False)
        self._margin_ruler.setToolTip(tr(
            "Not used for the i1iO table: the arm's reach decides, and ChromIQ "
            "keeps every strip inside it."))
        self._margin_i1io_tip.setVisible(True)
        self._margin_i1io_tip.set_content(
            tr("i1iO table margins, hexagonal patches")
            if self._margin_is_i1io_hex() else tr("i1iO table margins"),
            self._i1io_hex_limits_help() if self._margin_is_i1io_hex()
            else self._i1io_limits_help())
        self._tint_i1io_fields()

    def _commit_i1io_margin_row(self) -> None:
        """Store the i1iO row: only the edges that differ from the built-in
        values, and the description; nothing when nothing differs, so a later
        change of a built-in value reaches this person too (challenge S2).
        0 is a value like any other."""
        from core.settings import I1IO_HEX_LIMITS_KEY, I1IO_LIMITS_KEY
        if self._margin_is_i1io_hex():
            I1IO_LIMITS_KEY = I1IO_HEX_LIMITS_KEY      # noqa: N806
        base = self._i1io_row_base()
        entry: dict = {}
        for key, sb in self._margin_fields.items():
            v = round(float(sb.value()), 1)
            if abs(v - base[key]) > 0.04:
                entry[key] = v
        desc = self._margin_desc.text().strip()
        if desc:
            entry["desc"] = desc
        if entry:
            self._margin_table[I1IO_LIMITS_KEY] = entry
        else:
            self._margin_table.pop(I1IO_LIMITS_KEY, None)
        self._tint_i1io_fields()

    def _restore_default_margin_thresholds(self) -> None:
        """Re-seed the whole threshold table to the shipped defaults (#82)."""
        from core.settings import default_margin_thresholds
        self._margin_table = default_margin_thresholds()
        self._load_margin_combo()   # refresh the visible combo from the new table

    def _on_margin_field_changed(self) -> None:
        if getattr(self, "_loading_margin_combo", False):
            return
        self._commit_margin_combo()

    def _on_margin_desc_changed(self) -> None:
        if getattr(self, "_loading_margin_combo", False):
            return
        self._commit_margin_combo()

    def _commit_margin_combo(self) -> None:
        """Write the visible fields back into the in-memory table.

        A combo with all-zero margins and no description is dropped (treated as
        "no thresholds defined") so the inspector skips it cleanly.
        """
        if self._margin_is_i1io():
            self._commit_i1io_margin_row()
            return
        key = self._current_margin_key()
        vals = {k: sb.value() for k, sb in self._margin_fields.items()}
        desc = self._margin_desc.text().strip()
        # The box shows the instrument's built-in ruler when unchanged; only a
        # value that DIFFERS from that default is stored as a real override, so
        # the box keeps tracking the built-in limit (and future default bumps)
        # unless the user deliberately changes it (Knut).
        from workflow.layout_engine.instruments import default_ruler_mm
        default_ruler = default_ruler_mm(self._margin_instr.currentText())
        box_ruler = self._margin_ruler.value() if getattr(self, "_margin_ruler", None) else 0
        ruler = 0 if round(box_ruler, 0) == round(default_ruler, 0) else box_ruler
        if not any(vals.values()) and not desc and not ruler:
            self._margin_table.pop(key, None)
            return
        if key not in self._margin_table and not desc and not ruler:
            # THE BUILT-IN VALUES AN EMPTY ROW SHOWS ARE NOT STORED (review M2):
            # OK, or a number typed and put back, leaves the row empty, so a
            # later change of a built-in value still reaches this person and
            # Measured from Preview judges against no row of theirs
            builtin = self._builtin_margin_row()
            if builtin is not None and all(
                    abs(round(float(vals[k]), 1)
                        - round(float(builtin[k]), 1)) < 0.05
                    for k in vals):
                return
        entry = {k: v for k, v in vals.items()}
        entry["desc"] = desc
        if ruler:
            entry["ruler"] = ruler
        self._margin_table[key] = entry

    def _sync_margin_notify_enabled(self) -> None:
        """Notify-on-violation is meaningless when the frame is hidden."""
        self._margin_notify_check.setEnabled(self._margin_show_check.isChecked())

    def _sync_print_path_options(self) -> None:
        """Grey out the options that only apply to ChromIQ's own lp pipeline
        while the macOS print dialog is selected — that dialog is its own
        confirmation step, and no PS→PDF/TIFF fallback runs on its path."""
        if print_route_switch_supported():
            lp_path_active = not self._native_print_check.isChecked()
            self._confirm_print_check.setEnabled(lp_path_active)
            self._pdf_fallback_check.setEnabled(lp_path_active)

    def _load_settings(self) -> None:
        s = self._settings
        self._argyll_edit.setText(s.get("argyll_bin_path", default_argyll_bin_dir()))
        self._folder_edit.setText(s.get("custom_output_path", ""))
        self._restore_tab_check.setChecked(s.get("restore_last_tab", True))
        self._restore_session_check.setChecked(bool(s.get("restore_last_session", False)))
        self._update_notify_check.setChecked(bool(s.get("update_notify", True)))
        self._themed_colors_check.setChecked(bool(s.get("gamut_themed_colors", True)))
        self._native_files_check.setChecked(bool(s.get("use_native_file_dialogs", False)))
        self._cal_mode_check.setChecked(bool(s.get("calibration_mode", False)))
        self._show_location_check.setChecked(
            bool(s.get("show_location_being_edited", True)))
        self._hide_log_check.setChecked(bool(s.get("hide_log_output", False)))
        self._show_argyll_cmds_check.setChecked(
            bool(s.get("show_argyll_commands", True)))
        # Scanner Limits — must follow Restore Factory Defaults too (Knut #108)
        self._scan_peak_spin.setValue(float(s.get("scanner_selfcheck_peak", 30.0)))
        self._scan_avg_spin.setValue(float(s.get("scanner_selfcheck_avg", 12.0)))
        self._scan_check_spin.setValue(float(s.get("scanner_check_agreement", 0.85)))
        self._scan_flank_spin.setValue(float(s.get("scanner_flank_limit", 0.20)))
        self._scan_flank_min_combo.setCurrentIndex(max(0, self._scan_flank_min_combo
            .findData(int(s.get("scanner_flank_min_boxes", 2)))))
        self._scan_flank_cells_combo.setCurrentIndex(max(0, self._scan_flank_cells_combo
            .findData(int(s.get("scanner_flank_min_cells", 8)))))
        self._chromiq_refine_check.setChecked(bool(s.get("chromiq_refinement", False)))
        self._averaging_check.setChecked(bool(s.get("averaging_enabled", False)))
        self._declutter_check.setChecked(bool(s.get("declutter_on_load", True)))
        self._splash_check.setChecked(bool(s.get("show_splash", True)))
        self._profile_engine_check.setChecked(bool(s.get("profile_engine_beta", False)))
        from workflow.engine_builder import colprof_comparison_setting
        self._colprof_comparison_check.setChecked(
            colprof_comparison_setting(s))
        # A no-change setChecked above may not emit toggled, so sync explicitly.
        self._colprof_comparison_check.setEnabled(
            self._profile_engine_check.isChecked())
        self._chartread_engine_check.setChecked(
            str(s.get("chartread_engine", "argyll")) == "chromiq")
        self._scanner_hex_check.setChecked(
            bool(s.get("scanner_hex_charts", False)))
        from workflow.camera_beta import stored_value as _camera_beta_stored
        self._camera_beta_check.setChecked(_camera_beta_stored(s))
        self._camera_beta_toggled()
        from workflow.bw_mode.support import stored_value as _bw_stored
        self._bw_mode_check.setChecked(_bw_stored(s))
        self._bw_mode_toggled()
        self._raw_libraw_edit.setText(str(s.get("raw_libraw_path", "") or ""))
        self._dng_converter_edit.setText(
            str(s.get("dng_converter_path", "") or ""))
        _i = self._raw_route_combo.findData(
            str(s.get("raw_reader_route", "builtin")))
        self._raw_route_combo.setCurrentIndex(max(_i, 0))
        self._show_camera_beta_parts()
        self._i1pro2_lights_check.setChecked(
            bool(s.get("i1pro2_lights_beta", False)))
        self._ruler_check_check.setChecked(
            bool(s.get("ruler_check_beta", False)))
        self._margin_tolerance_check.setChecked(
            bool(s.get("margin_tolerance_beta", False)))
        from workflow.i1pro3_conditions import stored_value as _keeps_all
        self._i1pro3_conditions_combo.setCurrentIndex(
            self._i1pro3_conditions_combo.findData(_keeps_all(s)))
        from workflow.dual_scan import session as _ds
        self._dual_choice_combo.setCurrentIndex(
            max(0, self._dual_choice_combo.findData(_ds.choice(s))))
        from workflow.dual_scan import instrument_model as _im
        _rem = _im.remembered(s)
        self._dual_model_loaded = _rem.kind
        self._dual_model_combo.setCurrentIndex(
            max(0, self._dual_model_combo.findData(_rem.kind)))
        self._dual_model_note.setText(_im.describe(s))
        self._dual_follows()
        self._lights_signals_combo.setCurrentIndex(
            1 if bool(s.get("i1pro2_lights_signals", True)) else 0)
        self._lights_reading_combo.setCurrentIndex(
            1 if bool(s.get("i1pro2_lights_during_reading", False)) else 0)
        self._lights_red_check.setChecked(bool(s.get("i1pro2_red_short_at_once", False)))
        from core import i1pro2_lights_quiet as _lq
        self._lights_quiet_spin.setValue(_lq.seconds(s.get("i1pro2_lights_quiet_s")))
        from core import instrument_waits as _iw
        for _w in (_iw.BLUE_QUIET, _iw.BLUE_AFTER, _iw.LAMP_OFF, _iw.I1PRO2_LAMP_OFF):
            self._wait_fields[_w.key][1].setValue(_iw.seconds(_w, s.get(_w.key)))
        self._lights_choices_follow()
        self._i1p_turned_check.setChecked(
            bool(s.get("i1profiler_turned_export", False)))
        self._fd9_support_check.setChecked(
            bool(s.get("fd9_support_beta", False)))
        self._fd9_support_toggled()
        self._i1io_support_check.setChecked(
            bool(s.get("i1io_support_beta", False)))
        self._i1io_support_toggled()
        if getattr(self, "_i1io_log_check", None) is not None:
            self._i1io_log_check.setChecked(bool(s.get("i1io_table_extra_logging", True)))
        if getattr(self, "_i1io_cal_combo", None) is not None:
            k = self._i1io_cal_combo.findData(
                str(s.get("i1io_table_calibration_place", "") or ""))
            self._i1io_cal_combo.setCurrentIndex(max(0, k))
        if getattr(self, "_i1io_stored_white_check", None) is not None:
            self._i1io_stored_white_check.setChecked(
                bool(s.get("i1io_table_stored_tile_white", True)))
        if getattr(self, "_i1io_auto_patch_check", None) is not None:
            self._i1io_auto_patch_check.setChecked(
                bool(s.get("i1io_table_auto_patch_fallback", True)))
        if getattr(self, "_i1io_pbp_check", None) is not None:
            self._i1io_pbp_check.setChecked(bool(s.get("i1io_table_patch_by_patch", True)))
        if getattr(self, "_i1io_speed_spin", None) is not None:
            from core.i1io_row_speed import clean as _cf
            self._i1io_speed_spin.setValue(_cf(s.get("i1io_table_row_speed_factor", 1.0)))
        self._isis_charts_check.setChecked(
            bool(s.get("isis_charts_beta", False)))
        self._isis_charts_toggled()
        if getattr(self, "_isis_drive_check", None) is not None:
            self._isis_drive_check.setChecked(bool(s.get("isis_drive_beta", False)))
            self._isis_drive_follows()
        self._barbieri_charts_check.setChecked(
            bool(s.get("barbieri_chart_beta", False)))
        self._barbieri_charts_toggled()
        self._page_output_check.setChecked(
            bool(s.get("page_output_beta", False)))
        self._page_output_toggled()
        from workflow.fd9.support import stored_rotation as _fd9_rot
        _i = self._fd9_rotation_combo.findData(_fd9_rot(s))
        self._fd9_rotation_combo.setCurrentIndex(max(0, _i))
        self._fd9_rotation_follow()
        self._splash_classic_check.setChecked(bool(s.get("splash_classic", False)))
        self._engine_all_modes_check.setChecked(
            bool(s.get("engine_all_modes", False)))
        self._calibrate_button_check.setChecked(
            bool(s.get("measure_calibrate_button", False)))
        # A no-change setChecked above may not emit toggled, so sync here.
        self._calibrate_button_check.setEnabled(
            self._chartread_engine_check.isChecked())
        self._save_report_check.setChecked(
            bool(s.get("save_measurement_report", True)))
        # #182: the limit-set edits are buffered here and written on Save
        # (CH-19), exactly like the other controls on the Reports tab.
        from core.settings import compliance_overrides_of
        self._compliance_buffer = {
            "overrides": compliance_overrides_of(s),
            "default_set": str(s.get("compliance_default_set", "chromiq_default")
                               or "chromiq_default"),
        }
        # #182 (Knut, B8-388): the three Measurement Report defaults.
        _rt = str(s.get("report_default_type", "t2_full_colour_check")
                  or "t2_full_colour_check")
        _i = self._report_type_default_combo.findData(_rt)
        if _rt == "t4_printing_record":
            _i = -1          # legal until beta 35; refused for verification now
        if _i < 0:
            # A stored id this build cannot produce (a later ChromIQ's, or an
            # ISO type) falls back to the one type that is always there rather
            # than leaving the pulldown on a heading.
            _i = max(0, self._report_type_default_combo.findData(
                "t2_full_colour_check"))
        self._report_type_default_combo.setCurrentIndex(_i)
        # B8-1073: what `_on_default_type_chosen` compares a step against,
        # and the set an ISO type moved, to put back when it leaves them.
        self._default_type_last = str(
            self._report_type_default_combo.currentData() or "")
        self._set_before_iso_type = None
        self._report_details_default_check.setChecked(
            bool(s.get("report_default_show_details", True)))
        # The shipped default is shown in the UI language; a prefix the user
        # typed is shown as typed (round B before beta 37, H5).
        from core.settings import report_title_prefix
        self._report_title_prof_edit.setText(
            report_title_prefix(s, "report_title_profiling"))
        self._report_title_verify_edit.setText(
            report_title_prefix(s, "report_title_verification"))
        self._report_title_cal_edit.setText(
            report_title_prefix(s, "report_title_calibration"))
        self._report_add_profile_check.setChecked(
            bool(s.get("report_add_profile_name", True)))
        self._load_misread_table(s)
        self._cal_retries_spin.setValue(int(s.get("cal_auto_retries", 3)))
        self._fast_connect_check.setChecked(
            bool(s.get("fast_instrument_connect", True)))
        self._safenet_check.setChecked(bool(s.get("misalign_safenet")))
        self._progress_bar_check.setChecked(
            bool(s.get("measure_progress_bar", True)))
        self._native_print_check.setChecked(bool(s.get("use_native_print_dialog", False)))
        self._pdf_fallback_check.setChecked(bool(s.get("pdf_print_fallback", True)))
        self._confirm_print_check.setChecked(bool(s.get("confirm_before_printing", True)))
        self._sync_print_path_options()
        from data.patch_db import I1PRO_DEFAULT_PRESET_KEY
        i1pro_key = str(s.get("i1pro_default_preset", I1PRO_DEFAULT_PRESET_KEY))
        idx = self._i1pro_preset_combo.findData(i1pro_key)
        self._i1pro_preset_combo.setCurrentIndex(idx if idx >= 0 else 0)
        # Clip-border vs. layout engine are mutually exclusive — the engine
        # replaces the printtarg path, so the old ChromIQ clip-border can't be on
        # with it. The engine toggle now lives in Create Chart, so this dialog
        # enforces the rule from the *stored* setting on open: with the engine on,
        # force the clip-border off + disabled and remember its stored state.
        clip_on = bool(s.get("i1pro_chromiq_clip_style", False))
        if bool(s.get("use_chromiq_layout_engine", False)):
            self._clip_saved_state = clip_on
            self._chromiq_clip_check.setChecked(False)
            self._chromiq_clip_check.setEnabled(False)
        else:
            self.__dict__.pop("_clip_saved_state", None)
            self._chromiq_clip_check.setChecked(clip_on)
            self._chromiq_clip_check.setEnabled(True)
        self._grey_ref_spin.setValue(int(s.get("grey_ramp_reference", 560)))
        # Appearance: capture current value so Cancel can revert any live preview.
        current = str(s.get("appearance", "auto"))
        self._appearance_original = current
        idx = self._appearance_combo.findData(current)
        # Block signals so loading the saved value doesn't fire a preview.
        self._appearance_combo.blockSignals(True)
        self._appearance_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self._appearance_combo.blockSignals(False)
        # Language: restart-to-apply, no preview — just select the saved code.
        lang = str(s.get("language", "en"))
        lang_idx = self._language_combo.findData(lang)
        self._language_combo.blockSignals(True)
        self._language_combo.setCurrentIndex(lang_idx if lang_idx >= 0 else 0)
        self._language_combo.blockSignals(False)
        self._language_restart_hint.setVisible(False)
        # Margin inspector behaviour checkboxes (the per-combo table is loaded
        # into the tab's own working copy in _build_margin_thresholds_tab).
        self._margin_show_check.setChecked(bool(s.get("margin_inspector_show", True)))
        self._layout_info_show_check.setChecked(bool(s.get("layout_info_show", True)))
        self._margin_notify_check.setChecked(bool(s.get("margin_violation_notify", True)))
        self._sync_margin_notify_enabled()

    @staticmethod
    def _indicator_for(mode: str) -> str:
        """This window's accent in *mode*: its checkboxes, focus rings and
        file-drop frames (4.3.33) are all drawn in it."""
        return accent_for("#1c1b18" if mode == "light" else "#d0d0d0", mode)

    def _folder_drop(self, row, layout, use):
        """*row* in a zone that takes one folder from the file manager, as
        its folder button would set it (4.3.33). Only fills the field; the
        setting is written on OK, as after the button."""
        from ui.file_drop import FileDropZone
        zone = FileDropZone.around(row, self, folders=True,
                                   spacing=layout.spacing(),
                                   accent=self._indicator_for)
        zone.file_dropped.connect(use)
        layout.addWidget(zone)
        return zone

    def _use_argyll_dir(self, d) -> None:
        self._argyll_edit.setText(str(d))

    def _use_output_dir(self, d) -> None:
        self._folder_edit.setText(str(d))

    def _use_profile_dir(self, d) -> None:
        self._profile_dir_edit.setText(str(d))

    def _use_sound_dir(self, d) -> None:
        self._sound_dir_edit.setText(str(d))

    def _apply_indicator_theme(self, mode: str) -> None:
        """Apply the neutral indicator colour to checkboxes, line-edit focus and
        tooltip ⓘ icons for the given resolved mode ('light'/'dark').

        Overrides the global APP_STYLESHEET ACCENT (SPEC_CYAN), which would read
        as the Build Profile cyan inside a dialog body where there's no tab
        accent to anchor it. Re-run on live theme preview so the colours switch
        without reopening the dialog.
          Light: masthead "Chrom" wordmark.  Dark: neutral grey (Restore border).
        """
        # NEUTRAL IS NOT DARK. `#d0d0d0` is a DARK-theme value: on a light-grey
        # dialog it made every ticked checkbox read as switched off, while the
        # disabled rule below painted a near-black block — the two states
        # exactly the wrong way round, which is how the owner saw it
        # ("in preferences activated checkboxes are light grey, disabled ones
        # have a much darker grey — should be vice versa"). Neutral's answer is
        # its single accent, ACTION, which is what NEUTRAL_STYLESHEET already
        # paints; this dialog-scoped sheet was overriding it.
        indicator = self._indicator_for(mode)
        # Shared with the Tools dialogs so every dialog highlights controls the
        # same neutral way (checkboxes, radios and the focus ring on text/number/
        # combo inputs).
        from ui.dialogs.tools_dialogs import neutral_controls_qss
        from ui.styles import combo_popup_qss
        # neutral_controls_qss restyles :checked indicators in the window's
        # colour; its own :checked:disabled rule (`_disabled_indicator_qss`)
        # greys a disabled ticked box and KEEPS ITS TICK (4.3.11, Basti: the
        # rule this window added on top drew every disabled ticked box, e.g.
        # "Exact-size PDF fallback" under the macOS printer dialog, exactly
        # like an unticked one, in all three appearances).
        disabled_qss = ""
        # OK and Restore Factory Defaults, in THIS window's own sheet (Basti,
        # 2026-09-26: "why is preferences ok button now magenta?"). Opened
        # from the Create Chart tab (Edit layout defaults), this dialog is the
        # tab's child, and a stylesheet on an ancestor beats the application
        # sheet whatever its selector: the tab's K44 rule filled OK in magenta
        # instead of Restore Factory Defaults' look. The dialog's own sheet is
        # nearer than any ancestor's, so it holds wherever the window opens.
        if mode == APPEARANCE_NEUTRAL:
            fill, label, hover, edge = (neutral_styles.NM_ACTION,
                                        neutral_styles.NM_ON_ACTION,
                                        neutral_styles.NM_BORDER_HI,
                                        neutral_styles.NM_ACTION)
        elif mode == "light":
            fill, label, hover, edge = "#121212", "#f4f4f4", "#1f1f1f", "#2a2a2a"
        else:
            fill, label, hover, edge = "#f4f4f4", "#121212", "#e0e0e0", "#d0d0d0"
        buttons_qss = (
            f"QPushButton#reset_defaults, QPushButton#prefs_ok,"
            f" QPushButton#prefs_ok:default {{ background: {fill};"
            f" color: {label}; border: 1px solid {edge}; }}"
            f"QPushButton#reset_defaults:hover, QPushButton#prefs_ok:hover,"
            f" QPushButton#prefs_ok:default:hover {{ background: {hover};"
            f" border-color: {hover}; }}"
        )
        self.setStyleSheet(
            neutral_controls_qss(indicator, mode=mode) + disabled_qss
            + buttons_qss
            # The chosen row of its dropdowns, its lists and the file windows
            # it opens: the fill of its own OK button, dark in Light and light
            # in Dark (Basti, 2026-12-27), not the application's blue or cyan
            # nor the colour of the tab it was opened from.
            + combo_popup_qss(fill, label))
        for btn in self.findChildren(TooltipButton):
            btn._color_override = indicator
            btn._set_icon()
        # The layout panel's folder button (the clip-border image; the .cal
        # browse exists only with calibration, not here) wears the SAME colour as this window's ⓘ icons (Basti,
        # 2026-09-26: "in preferences it should have the accent color that
        # the tooltip icons use there"). Untagged, so the app's theme reload
        # leaves them to this method, which re-runs on a live preview.
        from ui.widgets import load_tinted_folder_icon
        panel = getattr(self, "_layout_panel", None)
        for name in ("clip_image_browse",):
            fb = getattr(panel, name, None) if panel is not None else None
            if fb is not None:
                fb.setProperty("themed_folder_icon", None)
                fb.setIcon(load_tinted_folder_icon(indicator, size=20))
        # …AND EVERY LITERAL TEXT COLOUR IN THE WINDOW. The theme can be
        # previewed from inside this dialog, so a label coloured at build time
        # would keep the previous appearance's value until the window is
        # reopened — which is exactly how a dark-theme grey ends up on a
        # light-grey ground.
        reapply_ink(self, mode)
        # …and the two lines whose colours are written into their text
        self._update_layout_calc()
        self._website_label.setText(self._website_line(mode))

    def set_appearance(self, mode: str) -> None:
        """The appearance changed while the window is open, also through macOS
        with "System (Auto)". Its ticks, (i) icons and OK kept the old one's
        colours, near-black on black (4.3.136). Reached by
        ``MainWindow.apply_theme``'s broadcast."""
        self._apply_indicator_theme(mode)
        restyle_for_mode(self, mode)

    @staticmethod
    def _website_line(mode: "str | None" = None) -> str:
        """The version and the "Website" link, whose colour stands in the text
        itself: written again at every switch (4.3.136, near-black on black
        from Neutral to Dark)."""
        return colour_links(tr(
            "ChromIQ v{APP_VERSION} · Created by Sebastian Reiprich · "
            "<a href=\"{url}\" style=\"color:{accent}\">Website</a>").format(
                APP_VERSION=APP_VERSION, url=WEBSITE_URL,
                accent=ink_for(SPEC_MAGENTA, mode)), SPEC_MAGENTA, mode)

    def _on_appearance_preview(self, _index: int) -> None:
        """Apply the picked theme immediately without persisting it."""
        from ui.theme import apply_appearance
        app = QApplication.instance()
        if app is None:
            return
        # The dialog is parented to the main window — use that for masthead/title-bar updates.
        main_window = self.parent()
        setting = self._appearance_combo.currentData()
        mode = apply_appearance(app, main_window, str(setting))
        self._apply_indicator_theme(mode)

    def _lights_choices_follow(self, *_a) -> None:
        """The lights' two choices are greyed while the lights box is off."""
        on = self._i1pro2_lights_check.isChecked()
        for w in (self._lights_signals_label, self._lights_signals_combo,
                  self._lights_reading_label, self._lights_reading_combo,
                  self._lights_quiet_label, self._lights_quiet_spin,
                  self._lights_quiet_note):
            w.setEnabled(on)
        tip = "" if on else tr(
            "Switch on the instrument lights above to choose this.")
        self._lights_signals_combo.setToolTip(tip)
        self._lights_reading_combo.setToolTip(tip)
        self._lights_quiet_spin.setToolTip(tip)
        # 4.3.53: the blue light's two waits need the lights with result
        # signals and the dual scan (only then is a blue light sent)
        fields = getattr(self, "_wait_fields", None)
        if fields is None:
            return
        blue = (on and bool(self._lights_signals_combo.currentData())
                and self._dual_on_here())
        from core import instrument_waits as _iw
        for _w in (_iw.BLUE_QUIET, _iw.BLUE_AFTER):
            label, spin, _tip, _back = fields[_w.key]
            label.setEnabled(blue)
            spin.setEnabled(blue)
            spin.setToolTip("" if blue else tr(
                "Switch on the instrument lights with result signals and the "
                "dual scan to choose this."))
        red = getattr(self, "_lights_red_check", None)      # 4.3.130, the same
        if red is not None:
            red.setEnabled(blue)
            red.setToolTip("" if blue else tr(
                "Switch on the instrument lights with result signals and the "
                "dual scan to choose this."))

    def _add_wait_row(self, layout, wait, indent: int, label_text: str,
                      title: str, help_text: str) -> None:
        """One waiting-time field of Preferences > Beta (4.3.53), the same
        kind as 4.3.52's quiet time: two decimals, steps of 0.05 s, comma or
        point, ChromIQ's decimal mark, and a line under it for text that
        could not be taken."""
        from PyQt6.QtCore import QLocale
        from core import instrument_waits as _iw
        from core.i18n import uses_decimal_comma
        label = QLabel(label_text, self)
        spin = NoScrollDoubleSpinBox(self)
        spin.setObjectName(wait.key)
        spin.setLocale(QLocale(QLocale.Language.German)
                       if uses_decimal_comma() else QLocale.c())
        spin.setRange(_iw.MIN_S, wait.max_s)
        spin.setDecimals(_iw.DECIMALS)
        spin.setSingleStep(_iw.STEP_S)
        spin.setSuffix(" s")
        spin.setMinimumWidth(90)
        spin.setValue(wait.default_s)
        label.setBuddy(spin)
        tip = TooltipButton(title, help_text, self, min_width=620)
        row = QHBoxLayout()
        row.setContentsMargins(indent, 0, 0, 0)
        row.addWidget(label)
        row.addWidget(spin)
        row.addStretch()
        row.addWidget(tip)
        layout.addLayout(row)
        back = QLabel("", self)
        back.setObjectName(wait.key + "_back")
        back.setWordWrap(True)
        back.setContentsMargins(indent, 0, 0, 0)
        back.setVisible(False)
        layout.addWidget(back)
        spin.setProperty("cq_wait_key", wait.key)
        spin.lineEdit().setProperty("cq_wait_key", wait.key)
        spin.lineEdit().textEdited.connect(self._wait_edited)
        spin.editingFinished.connect(self._wait_finished)
        self._wait_typed = getattr(self, "_wait_typed", {})
        self._wait_fields[wait.key] = (label, spin, tip, back)

    def _wait_edited(self, text: str) -> None:
        """A waiting-time field was typed in (4.3.53, as the quiet time's)."""
        key = self.sender().property("cq_wait_key") if self.sender() else None
        if key in getattr(self, "_wait_fields", {}):
            self._wait_typed[key] = text
            self._wait_fields[key][3].setVisible(False)

    def _wait_finished(self) -> None:
        """Typing in a waiting-time field ended: text that could not be taken
        is said under the field, never a silent snap back (4.3.53)."""
        from PyQt6.QtGui import QValidator
        key = self.sender().property("cq_wait_key") if self.sender() else None
        if key not in getattr(self, "_wait_fields", {}):
            return
        typed = self._wait_typed.pop(key, None)
        if typed is None:
            return
        _label, spin, _tip, back = self._wait_fields[key]
        if spin.validate(typed, len(typed))[0] == QValidator.State.Acceptable:
            back.setVisible(False)
            return
        back.setText(tr(
            "This is not a number from {low} to {high} s, so the wait stays at "
            "{value} s.").format(low=decimal_text(spin.minimum()),
                                 high=decimal_text(spin.maximum()),
                                 value=decimal_text(spin.value())))
        back.setVisible(True)

    def _lights_quiet_edited(self, text: str) -> None:
        """The quiet-time field was typed in (fix round S2)."""
        self._lights_quiet_typed = text
        self._lights_quiet_back.setVisible(False)

    def _lights_quiet_finished(self) -> None:
        """Typing ended: if what was typed could not be taken, the field went
        back to its value, and that is said under it (fix round S2)."""
        from PyQt6.QtGui import QValidator
        typed, self._lights_quiet_typed = self._lights_quiet_typed, None
        if typed is None:
            return
        spin = self._lights_quiet_spin
        state = spin.validate(typed, len(typed))[0]
        if state == QValidator.State.Acceptable:
            self._lights_quiet_back.setVisible(False)
            return
        from core import i1pro2_lights_quiet as _lq
        self._lights_quiet_back.setText(tr(
            "This is not a number from {low} to {high} s, so the wait stays at "
            "{value} s.").format(low=decimal_text(_lq.MIN_S), high=decimal_text(_lq.MAX_S),
                                 value=decimal_text(spin.value())))
        self._lights_quiet_back.setVisible(True)

    def _fd9_rotation_follow(self, *_a) -> None:
        """The FD-9 screen rotation is greyed while FD-9 support is off."""
        on = self._fd9_support_check.isChecked()
        for w in (self._fd9_rotation_label, self._fd9_rotation_combo):
            w.setEnabled(on)
        self._fd9_rotation_combo.setToolTip("" if on else tr(
            "Turn on Konica Minolta FD-9 support above to use this."))

    def _fd9_support_toggled(self, *_a) -> None:
        """FD-9 support is restart-to-apply (`workflow.fd9.support`): say so
        while the box differs from what THIS run of ChromIQ is using."""
        from workflow.fd9.support import fd9_enabled
        self._fd9_support_restart_hint.setVisible(
            self._fd9_support_check.isChecked() != fd9_enabled())

    def i1io_sub_rows(self) -> list:
        """4.3.52: the widgets of the i1iO Beta's sub-options (each row's control, its label and
        its help button)."""
        return [w for w in (self._i1io_log_check,
                            self._i1io_log_tip, self._i1io_cal_label, self._i1io_cal_combo,
                            self._i1io_cal_tip, self._i1io_stored_white_check,
                            self._i1io_stored_white_tip, self._i1io_pbp_check,
                            self._i1io_pbp_tip,
                            getattr(self, "_i1io_speed_label", None),
                            getattr(self, "_i1io_speed_spin", None),
                            getattr(self, "_i1io_speed_tip", None),
                            getattr(self, "_i1io_auto_patch_check", None),
                            getattr(self, "_i1io_auto_patch_tip", None)) if w is not None]

    def _i1io_rows_follow(self, *_a) -> None:
        """The i1iO Beta's sub-options are greyed, their values shown, while its box is
        unticked; and ONLY then (no other condition greys them)."""
        on = self._i1io_support_check.isChecked()
        for w in self.i1io_sub_rows():
            w.setEnabled(on)

    def _i1io_support_toggled(self, *_a) -> None:
        """i1iO support is restart-to-apply (`workflow.i1io.support`): say so
        while the box differs from what THIS run of ChromIQ is using."""
        from workflow.i1io.support import i1io_enabled
        self._i1io_support_restart_hint.setVisible(
            self._i1io_support_check.isChecked() != i1io_enabled())

    def _on_i1io_support_clicked(self, checked: bool) -> None:
        """THE i1iO IS SWITCHED ON AT THE USER'S OWN RISK, AND SAYS SO FIRST
        (Basti, 2026-11-13). The profile engine's consent window
        (`_on_profile_engine_clicked`): the app's own message box, no icon,
        Cancel the default, the confirm marked as the risky choice. Nothing
        is asked on switching off; switching on again asks again."""
        if not checked:
            return
        from PyQt6.QtWidgets import (QDialogButtonBox, QMessageBox,
                                     QSizePolicy, QSpacerItem)
        from PyQt6.QtGui import QFontMetrics
        box = QMessageBox(self)
        box.setWindowTitle(tr("X-Rite i1iO support (beta)"))
        box.setIcon(QMessageBox.Icon.NoIcon)
        box.setText(i1io_consent_text())
        box.setStandardButtons(QMessageBox.StandardButton.Ok
                               | QMessageBox.StandardButton.Cancel)
        ok_btn = box.button(QMessageBox.StandardButton.Ok)
        cancel_btn = box.button(QMessageBox.StandardButton.Cancel)
        ok_btn.setText(tr("Turn it on"))
        from ui.default_button import mark_destructive
        mark_destructive(ok_btn)
        cancel_btn.setText(tr("Keep it off"))
        for b in (ok_btn, cancel_btn):
            w = QFontMetrics(b.font()).horizontalAdvance(b.text()) + 44
            b.setMinimumWidth(w)
        bbox = box.findChild(QDialogButtonBox)
        if bbox is not None:
            bbox.setCenterButtons(True)
        grid = box.layout()
        if grid is not None:
            grid.addItem(QSpacerItem(620, 1, QSizePolicy.Policy.Minimum,
                                     QSizePolicy.Policy.Minimum),
                         grid.rowCount(), 0, 1, grid.columnCount())
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        from ui.widgets import keep_message_box_inside_the_work_area
        keep_message_box_inside_the_work_area(box, widen_when_it_fits=False)
        if box.exec() != QMessageBox.StandardButton.Ok:
            self._i1io_support_check.setChecked(False)

    def _isis_drive_follows(self, *_a) -> None:
        """The i1iSis drive's row is greyed, its value shown, while the i1iSis
        box is unticked; and only then."""
        on = self._isis_charts_check.isChecked()
        for w in (self._isis_drive_check, self._isis_drive_tip):
            w.setEnabled(on)

    def _isis_charts_toggled(self, *_a) -> None:
        """i1iSis charts are restart-to-apply (`workflow.isis.support`): say
        so while the box differs from what THIS run of ChromIQ is using."""
        from workflow.isis.support import isis_enabled
        self._isis_charts_restart_hint.setVisible(
            self._isis_charts_check.isChecked() != isis_enabled())

    def _barbieri_charts_toggled(self, *_a) -> None:
        """Barbieri charts are restart-to-apply (`workflow.barbieri.
        support`): say so while the box differs from what THIS run of
        ChromIQ is using."""
        from workflow.barbieri.support import barbieri_enabled
        self._barbieri_charts_restart_hint.setVisible(
            self._barbieri_charts_check.isChecked() != barbieri_enabled())

    def _on_barbieri_charts_clicked(self, checked: bool) -> None:
        """Barbieri charts are switched on at the user's own risk, and the
        window says so first, as for the i1iSis (`_on_isis_charts_clicked`):
        no icon, "Keep it off" the default, the confirm marked as the risky
        choice. Nothing is asked on switching off; switching on again asks
        again."""
        if not checked:
            return
        from PyQt6.QtWidgets import (QDialogButtonBox, QMessageBox,
                                     QSizePolicy, QSpacerItem)
        from PyQt6.QtGui import QFontMetrics
        box = QMessageBox(self)
        box.setWindowTitle(tr("Barbieri Spectro 100xy (beta)"))
        box.setIcon(QMessageBox.Icon.NoIcon)
        box.setText(barbieri_consent_text())
        box.setStandardButtons(QMessageBox.StandardButton.Ok
                               | QMessageBox.StandardButton.Cancel)
        ok_btn = box.button(QMessageBox.StandardButton.Ok)
        cancel_btn = box.button(QMessageBox.StandardButton.Cancel)
        ok_btn.setText(tr("Turn it on"))
        from ui.default_button import mark_destructive
        mark_destructive(ok_btn)
        cancel_btn.setText(tr("Keep it off"))
        for b in (ok_btn, cancel_btn):
            w = QFontMetrics(b.font()).horizontalAdvance(b.text()) + 44
            b.setMinimumWidth(w)
        bbox = box.findChild(QDialogButtonBox)
        if bbox is not None:
            bbox.setCenterButtons(True)
        grid = box.layout()
        if grid is not None:
            grid.addItem(QSpacerItem(620, 1, QSizePolicy.Policy.Minimum,
                                     QSizePolicy.Policy.Minimum),
                         grid.rowCount(), 0, 1, grid.columnCount())
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        from ui.widgets import keep_message_box_inside_the_work_area
        keep_message_box_inside_the_work_area(box, widen_when_it_fits=False)
        if box.exec() != QMessageBox.StandardButton.Ok:
            self._barbieri_charts_check.setChecked(False)

    def _camera_beta_parts_shown(self) -> bool:
        """The lens database and the Raw photos group show while the camera
        profiles Beta is ticked, and also while this session still runs with
        it on: unticked, they go with the restart, as every other part of the
        Beta does (4.3.108 walkthrough, finding 6)."""
        from workflow.camera_beta import enabled
        return self._camera_beta_check.isChecked() or enabled()

    def _show_camera_beta_parts(self, *_a) -> None:
        on = self._camera_beta_parts_shown()
        self._lens_db_box.setVisible(on)
        if getattr(self, "_raw_paths_group", None) is not None:
            self._show_raw_paths(on)

    def _camera_beta_toggled(self, *_a) -> None:
        """Restart to apply (`workflow.camera_beta`): say so while the box
        differs from what this session runs."""
        from workflow.camera_beta import enabled
        self._camera_beta_restart_hint.setVisible(
            self._camera_beta_check.isChecked() != enabled())

    def _bw_mode_toggled(self, *_a) -> None:
        """Restart to apply (`workflow.bw_mode.support`), said while the box
        differs from what this session runs."""
        from workflow.bw_mode.support import enabled
        self._bw_mode_restart_hint.setVisible(
            self._bw_mode_check.isChecked() != enabled())

    def _on_camera_beta_clicked(self, checked: bool) -> None:
        """The camera profiles Beta is switched on at the user's own risk,
        and the window says so first, as the printer part's own switch did
        in 4.3.107 and as for the Barbieri charts
        (`_on_barbieri_charts_clicked`): no icon, "Keep it off" the default,
        the confirm marked as the risky choice. Nothing is asked on switching
        off; switching on again asks again."""
        if not checked:
            return
        from PyQt6.QtWidgets import (QDialogButtonBox, QMessageBox,
                                     QSizePolicy, QSpacerItem)
        from PyQt6.QtGui import QFontMetrics
        from ui.dialogs import camera_beta_help as _cbh
        box = QMessageBox(self)
        box.setWindowTitle(_cbh.switch_label())
        box.setIcon(QMessageBox.Icon.NoIcon)
        box.setText(_cbh.consent_text())
        box.setStandardButtons(QMessageBox.StandardButton.Ok
                               | QMessageBox.StandardButton.Cancel)
        ok_btn = box.button(QMessageBox.StandardButton.Ok)
        cancel_btn = box.button(QMessageBox.StandardButton.Cancel)
        ok_btn.setText(tr("Turn it on"))
        from ui.default_button import mark_destructive
        mark_destructive(ok_btn)
        cancel_btn.setText(tr("Keep it off"))
        for b in (ok_btn, cancel_btn):
            w = QFontMetrics(b.font()).horizontalAdvance(b.text()) + 44
            b.setMinimumWidth(w)
        bbox = box.findChild(QDialogButtonBox)
        if bbox is not None:
            bbox.setCenterButtons(True)
        grid = box.layout()
        if grid is not None:
            grid.addItem(QSpacerItem(620, 1, QSizePolicy.Policy.Minimum,
                                     QSizePolicy.Policy.Minimum),
                         grid.rowCount(), 0, 1, grid.columnCount())
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        from ui.widgets import keep_message_box_inside_the_work_area
        keep_message_box_inside_the_work_area(box, widen_when_it_fits=False)
        if box.exec() != QMessageBox.StandardButton.Ok:
            self._camera_beta_check.setChecked(False)

    def _page_output_toggled(self, *_a) -> None:
        """Restart to apply (`workflow.page_output.support`): say so while
        the box differs from what THIS run of ChromIQ is using."""
        from workflow.page_output.support import page_output_enabled
        self._page_output_restart_hint.setVisible(
            self._page_output_check.isChecked() != page_output_enabled())

    def _on_isis_charts_clicked(self, checked: bool) -> None:
        """i1iSis charts are switched on at the user's own risk, and the
        window says so first: the i1iO's consent window
        (`_on_i1io_support_clicked`), no icon, "Keep it off" the default,
        the confirm marked as the risky choice. Nothing is asked on switching
        off; switching on again asks again."""
        if not checked:
            return
        from PyQt6.QtWidgets import (QDialogButtonBox, QMessageBox,
                                     QSizePolicy, QSpacerItem)
        from PyQt6.QtGui import QFontMetrics
        box = QMessageBox(self)
        box.setWindowTitle(tr("X-Rite i1iSis charts (beta)"))
        box.setIcon(QMessageBox.Icon.NoIcon)
        box.setText(isis_consent_text())
        box.setStandardButtons(QMessageBox.StandardButton.Ok
                               | QMessageBox.StandardButton.Cancel)
        ok_btn = box.button(QMessageBox.StandardButton.Ok)
        cancel_btn = box.button(QMessageBox.StandardButton.Cancel)
        ok_btn.setText(tr("Turn it on"))
        from ui.default_button import mark_destructive
        mark_destructive(ok_btn)
        cancel_btn.setText(tr("Keep it off"))
        for b in (ok_btn, cancel_btn):
            w = QFontMetrics(b.font()).horizontalAdvance(b.text()) + 44
            b.setMinimumWidth(w)
        bbox = box.findChild(QDialogButtonBox)
        if bbox is not None:
            bbox.setCenterButtons(True)
        grid = box.layout()
        if grid is not None:
            grid.addItem(QSpacerItem(620, 1, QSizePolicy.Policy.Minimum,
                                     QSizePolicy.Policy.Minimum),
                         grid.rowCount(), 0, 1, grid.columnCount())
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        from ui.widgets import keep_message_box_inside_the_work_area
        keep_message_box_inside_the_work_area(box, widen_when_it_fits=False)
        if box.exec() != QMessageBox.StandardButton.Ok:
            self._isis_charts_check.setChecked(False)

    def _on_language_changed(self, _index: int) -> None:
        # Language is restart-to-apply (strings are translated at widget
        # construction) — just surface the hint when the pick differs from
        # what's persisted.
        picked = str(self._language_combo.currentData())
        stored = str(self._settings.get("language", "en"))
        self._language_restart_hint.setVisible(picked != stored)

    def reject(self) -> None:  # type: ignore[override]
        # Revert any live theme preview to whatever was persisted on open.
        # Only when the theme was actually previewed to something different —
        # apply_appearance re-applies the app-wide stylesheet and re-polishes
        # every widget, which is slow, so skip it when nothing changed.
        original = getattr(self, "_appearance_original", None)
        if original is not None and str(self._appearance_combo.currentData()) != original:
            from ui.theme import apply_appearance
            app = QApplication.instance()
            if app is not None:
                apply_appearance(app, self.parent(), original)
        super().reject()

    def done(self, r: int) -> None:  # type: ignore[override]
        # Preferences ▸ Measurement ▸ "Try it" lets the instrument go however
        # the dialog ends: OK, Cancel, Esc or the close box all come here.
        section = getattr(self, "_button_shortcuts", None)
        if section is not None:
            section.stop_try()
        super().done(r)

    # ------------------------------------------------------------------
    # Chart Layout tab (ChromIQ layout engine, issue #93)
    # ------------------------------------------------------------------
    # Labels mirror the printtarg -i combobox (data/parameters.yaml), so the
    # engine and printtarg show the same instrument names (Knut). Codes unchanged.
    # The four instruments ChromIQ actually supports end-to-end — matching the
    # Create Chart picker and the Instrument Limits tab. DTP41/DTP51 were listed
    # here only because the layout engine knows their geometry, but they were
    # never wired into chart creation or instrument limits (and aren't supported
    # — the extra testing isn't worth it), so they've been dropped (Basti/Knut).
    _LAYOUT_INSTRUMENTS = [
        ("i1", "i1Pro / i1Pro 2 / i1Pro 3"), ("p3", "i1Pro 3 Plus"),
        ("CM", "ColorMunki / i1Studio / ColorChecker Studio"),
        ("SS", "SpectroScan (flatbed)"),
        ("CR30", "CR30 (patch by patch)"),
    ]

    @staticmethod
    def _layout_modes(inst: str) -> list[tuple[str, str]]:
        # Share the engine panel's options so the two stay in sync (#93).
        from ui.dialogs.layout_options_panel import LayoutOptionsPanel
        return LayoutOptionsPanel.modes_for(inst)

    def _build_chart_layout_tab(self) -> QWidget:
        from core.preset_store import load_presets
        from workflow.layout_engine.presets import PresetStore

        page = QWidget()
        v = QVBoxLayout(page)
        v.setSpacing(10)
        v.setContentsMargins(12, 12, 12, 12)

        # The engine ON/OFF toggle moved to the Create Chart tab (above the
        # ChromIQ layout frame) so it's easy to switch engines per chart/preset
        # (Knut #93). It's kept here as a hidden widget purely so the existing
        # load/save plumbing keeps working; this tab now just edits the per-combo
        # DEFAULTS the engine uses.
        self._layout_engine_check = QCheckBox(self)
        self._layout_engine_check.setVisible(False)
        self._layout_engine_check.setChecked(
            bool(self._settings.get("use_chromiq_layout_engine", False)))
        moved_note = QLabel(tr(
            "You switch the ChromIQ layout engine on or off on the Create "
            "Chart tab, above the layout panel. Here you set the layout that "
            "a new chart starts with, for each instrument and paper size."), self)
        moved_note.setWordWrap(True)
        _ink(moved_note, "#909090", " font-size: 11px;", level="faint")
        v.addWidget(moved_note)

        # Everything below the master toggle lives in a body widget that is
        # greyed out (controls AND their labels) when the engine is off.
        self._layout_body = QWidget(self)
        v.addWidget(self._layout_body)
        v = QVBoxLayout(self._layout_body)
        v.setSpacing(10)
        v.setContentsMargins(0, 0, 0, 0)

        intro_row = QHBoxLayout()
        intro = QLabel(tr(
            "The layout a new chart starts with. This tab opens with the "
            "instrument, paper size and mode of your present chart. Choose "
            "others in the three boxes below to see and change their layout. "
            "In Create Chart you can still change every value for a single "
            "chart."), self)
        intro.setWordWrap(True)
        _ink(intro, "#909090", " font-size: 11px;", level="faint")
        intro_row.addWidget(intro, stretch=1)
        intro_row.addWidget(TooltipButton(
            tr("About chart layout"),
            tr("The layouts your new charts start with. Each combination of "
               "instrument, paper size and mode has its own, so a chart for your i1Pro on "
               "A4 can look different from one for your ColorMunki on A3.\n\n"
               "**If unsure:** you do not have to change anything here. "
               "ChromIQ's own layouts work well.\n\n"
               "**To set your own:**\n"
               "1. Choose the instrument, the paper size and the mode at the "
               "top.\n"
               "2. Change the values below. The green line shows about how "
               "many patches fit on one sheet.\n"
               "3. Press OK. New charts now start with these values.\n\n"
               "**What “Mode” means:**\n"
               "• **i1Pro:** with or without a clip border, the empty band "
               "for a ruler that has a clip.\n"
               "• **ColorMunki:** how small the patches are. The smaller ones "
               "need a ruler or a measuring rig.\n"
               "• **SpectroScan and CR30:** rectangular patches or hexagons.\n\n"
               "**Files:** each layout is a file of its own. “Open presets "
               "folder” shows them, and with “Export…” and “Import…” you can "
               "take them to another computer. “Restore factory defaults” "
               "brings back ChromIQ's own layout for every combination."),
            self))
        v.addLayout(intro_row)

        # working preset store (file-backed, like the manual-tab presets)
        self._layout_store = PresetStore.from_named_dict(
            load_presets("chart_layout", self._settings))
        self._loading_layout = False
        # WHAT EACH INSTRUMENT WAS LAST SET TO, {inst: (paper, mode)}.
        # Switching instrument rebuilds the Mode combo from scratch, and a
        # rebuilt combo lands on its FIRST entry — so a ColorMunki preset saved
        # under "High density (rig)" was read back under "Hand-held", missed,
        # and the shipped defaults appeared in its place (Knut, 4.1.3-beta.13:
        # *"If I now change back to Colormunki, then my previously saved
        # settings are gone"*). Nothing was ever lost from the store, which is
        # why cancelling and reopening brought them back. The paper is
        # remembered here too, because not every instrument offers every paper
        # (the SpectroScan has no 594x420): the paper the user is looking at is
        # carried across when the new instrument offers it, and this is what
        # brings it back when it does not.
        self._layout_last_sel: dict[str, tuple[str, str]] = {}
        self._layout_prev_instr: str | None = None

        # ---- selectors ----
        sel = QGridLayout()
        sel.addWidget(QLabel(tr("Instrument:"), self), 0, 0)
        self._layout_instr = NoScrollComboBox(self)
        from ui.dialogs.layout_options_panel import LayoutOptionsPanel
        for key, label in self._LAYOUT_INSTRUMENTS:
            self._layout_instr.addItem(
                LayoutOptionsPanel.instrument_label(key, label), key)
        sel.addWidget(self._layout_instr, 0, 1)
        sel.addWidget(QLabel(tr("Paper:"), self), 0, 2)
        self._layout_paper = NoScrollComboBox(self)
        sel.addWidget(self._layout_paper, 0, 3)
        self._layout_mode_lbl = QLabel(tr("Mode:"), self)
        sel.addWidget(self._layout_mode_lbl, 1, 0)
        self._layout_mode = NoScrollComboBox(self)
        sel.addWidget(self._layout_mode, 1, 1)
        from ui.dialogs.layout_options_panel import LayoutOptionsPanel
        self._layout_mode_tip = TooltipButton(
            *LayoutOptionsPanel.mode_tooltip_for("i1"), self)
        sel.addWidget(self._layout_mode_tip, 1, 2)
        # Clip-border On/Off for CM/SS — same extra selector as Create Chart, so
        # the toggle is reachable here too (Knut, #93). i1/p3 use their Mode row.
        self._layout_clip_enable_lbl = QLabel(tr("Clip border:"), self)
        sel.addWidget(self._layout_clip_enable_lbl, 2, 0)
        self._layout_clip_enable = NoScrollComboBox(self)
        self._layout_clip_enable.addItem(tr("Off — more patches"), "off")
        self._layout_clip_enable.addItem(tr("On"), "on")
        sel.addWidget(self._layout_clip_enable, 2, 1)
        sel.setColumnStretch(1, 1)
        sel.setColumnStretch(3, 1)
        v.addLayout(sel)

        # ---- layout options (the SAME shared panel as Create Chart Manual,
        # so Settings defaults and per-chart edits can't drift) ----
        from ui.dialogs.layout_options_panel import LayoutOptionsPanel
        # The clip-strip preview is the single most expensive thing in opening
        # Preferences: it runs the layout-engine geometry solver and rasterises
        # the strip, ~65 ms a go, and building this tab used to do it 28 times
        # and throw 27 away. Suspended for the whole build below and drawn once
        # at the end, in a finally.
        # Saved-or-default. A combination that has never been saved has to read
        # as "not saved yet", not as "my settings vanished" (Knut, beta.13).
        #
        # IT GOES ABOVE THE OPTIONS PANEL, NOT BELOW IT. This label also carries
        # the "Density moved to …" announcement, and the panel below is tall
        # enough that the page scrolls: measured in the running dialog at
        # 1100 x 904, the label sat at y = 948 — off the bottom. The user saw the
        # Density box holding a value they did not choose and the sentence
        # explaining it was below the fold, which is the one thing the
        # announcement exists to prevent.
        self._layout_saved_hint = QLabel("", self)
        self._layout_saved_hint.setWordWrap(True)
        v.addWidget(self._layout_saved_hint)

        # "Clip-border content" is always on screen here, where the defaults
        # are stored, with the clip border Off too (B8-1362, Knut #182
        # 5847578917).
        self._layout_panel = LayoutOptionsPanel(
            self, defer_clip_preview=True, clip_content_always_shown=True)
        self._layout_panel.changed.connect(self._on_layout_field_changed)
        v.addWidget(self._layout_panel)

        self._layout_calc = QLabel("", self)
        self._layout_calc.setWordWrap(True)
        _status_ink(self._layout_calc, "ok", " font-weight: 600;")
        v.addWidget(self._layout_calc)

        # ---- buttons ----
        btns = QHBoxLayout()
        reset_btn = QPushButton(tr("Restore factory defaults"), self)
        reset_btn.clicked.connect(self._restore_layout_defaults)
        folder_btn = QPushButton(tr("Open presets folder"), self)
        folder_btn.clicked.connect(self._open_layout_presets_folder)
        export_btn = QPushButton(tr("Export…"), self)
        export_btn.clicked.connect(self._export_layout_presets)
        import_btn = QPushButton(tr("Import…"), self)
        import_btn.clicked.connect(self._import_layout_presets)
        for b in (reset_btn, folder_btn, export_btn, import_btn):
            btns.addWidget(b)
        btns.addStretch()
        v.addLayout(btns)

        # ---- Strip indicator style (the starting point for new charts) ----
        # The per-chart styling controls moved here from Create Chart (Knut #93):
        # font / size / style / rotation / alignment / offset / underline. These
        # are app-wide defaults for new charts; a saved preset still carries (and
        # restores) its own styling.
        v.addWidget(self._build_indicator_style_group())
        v.addStretch()

        # ---- wiring ----
        self._layout_instr.currentIndexChanged.connect(self._on_layout_instr_changed)
        self._layout_paper.currentIndexChanged.connect(self._load_layout_combo)
        self._layout_mode.currentIndexChanged.connect(self._load_layout_combo)
        self._layout_clip_enable.currentIndexChanged.connect(
            self._on_layout_clip_enable_changed)
        # panel.changed (wired above) drives _on_layout_field_changed

        # The defaults editor is always available now (the engine toggle moved to
        # Create Chart). The engine ⇄ old-clip-border mutual exclusion is applied
        # from the setting in _load_settings (and enforced live at the Create Chart
        # toggle), so nothing to gate here.
        # Populating the instrument/paper/mode combos fires their change signals,
        # each of which would run the (expensive) live layout estimate — several
        # thousand font text-measurements. Suspend it while the tab is being set
        # up and run it exactly once at the end, so opening Preferences is quick
        # (Basti: the window was slow to load).
        self._suspend_layout_calc = True
        # Populating the combos fires their change signals, each of which would
        # load a recipe into the panel and re-render the clip-strip preview image
        # — several times, all but the last discarded. Skip those redundant loads
        # during the build and do a single load for the final selection.
        self._building_layout_tab = True
        try:
            self._on_layout_instr_changed()  # populate paper+mode for the default
            self._preselect_layout_combo()   # then jump to the active combo (#93)
            self._building_layout_tab = False
            self._load_layout_combo()        # load the final selection once
        finally:
            # ONE clip-preview render, for the selection we actually landed on.
            # In a finally so a failure while populating cannot leave the panel
            # suspended and showing a preview that never updates again.
            self._building_layout_tab = False
            self._layout_panel.resume_clip_preview()
        # Leave the estimate suspended: it's the expensive part (font-measured
        # layout math) and the Chart Layout tab isn't the tab Preferences opens
        # on, so there's nothing to show yet. It runs the first time the user
        # actually switches to this tab (see _on_settings_tab_changed), keeping
        # the window quick to open (Basti). The suspend flag stays False after,
        # so every later edit recomputes the estimate live as before.
        self._layout_estimate_pending = True

        # Re-home the i1Pro options here. K51-E (Knut, #182 5846297769,
        # K50-5, B8-1336): ENABLED whatever the engine setting, because Guided
        # always uses the engine and reads them; the greying of #93 ("they
        # have no effect then") was true of Manual only.
        if getattr(self, "_i1pro_grp", None) is not None:
            self._i1pro_grp.setEnabled(True)
            self._i1pro_grp.setTitle(tr("i1Pro margin and patch scale (Guided, and Manual with printtarg)"))
            page.layout().addWidget(self._i1pro_grp)
        return self._scroll_wrap(page)

    def _on_settings_tab_changed(self, _index: int) -> None:
        """Run the Chart Layout estimate the first time that tab is opened.

        The estimate (font-measured layout math) is suspended while the dialog
        is built, so opening Preferences stays quick. The moment the user
        switches to the Chart Layout tab, compute it once and re-enable live
        recomputation. Guarded so it runs at most once and only for that tab."""
        if not getattr(self, "_layout_estimate_pending", False):
            return
        w = getattr(self, "_chart_layout_tab_widget", None)
        if w is not None and self._tabs.currentWidget() is w:
            self._layout_estimate_pending = False
            self._suspend_layout_calc = False
            self._update_layout_calc()

    # Underline-mode options shared with the Create Chart panel (key → label),
    # so the two stay in sync (Knut #93).
    _UNDERLINE_MODES = (
        ("off", "Off"), ("segments", "Coloured (5 segments)"),
        ("cycle", "Coloured (per strip)"), ("black", "Black"),
    )

    def _build_indicator_style_group(self) -> QWidget:
        """Global strip-indicator styling (font/size/style/rotation/alignment/
        offset/underline) — moved out of the per-chart panel (Knut #93). Wired to
        the ``strip_indicator_*`` / ``strip_underline_*`` settings keys; saved in
        ``_save``. The styling for every engine chart (presets don't override
        it — TabChart._current_layout_recipe overlays these values)."""
        s = self._settings
        # "(all new charts)" until 2026-10-24, which was untrue since
        # 4.1.5-beta.6: a chart or preset with its own label style keeps it.
        grp = QGroupBox(tr("Strip indicator style (starting point for new "
                           "charts)"), self)
        g = QGridLayout(grp)
        g.setHorizontalSpacing(8)
        g.setVerticalSpacing(6)

        # NOT "every new chart, including charts loaded from a saved preset",
        # which is what this said until 2026-10-24 and has been untrue since
        # 4.1.5-beta.6: a chart or preset that carries its own label style
        # keeps it (`LayoutRecipe.label_style_explicit`), and these values are
        # only the starting point for one that does not.
        intro = QLabel(tr(
            "How the letters above the strips (A, B, C and so on) look on a "
            "new chart. A chart or preset that has its own style keeps it."),
            self)
        intro.setWordWrap(True)
        _ink(intro, "#909090", " font-size: 11px;", level="faint")
        g.addWidget(intro, 0, 0, 1, 3)
        g.addWidget(TooltipButton(
            tr("Strip indicator style"),
            # Rewritten 2026-10-24 when "Label offset" gained its X box. Two
            # sentences were not true and are corrected while the string is
            # open anyway: these values do NOT reach a chart or preset that
            # owns its label style (see the intro above), and "Alignment"
            # only lines up a TURNED label (90° / 270°) along its reading
            # direction; it never moves a label across its strip.
            tr("How the letters above the strips look. They show you which "
               "strip to read next. These are the values a new chart starts "
               "with. In Create Chart you can change them for a single chart, "
               "in the frame “Strip and row indicators”.\n\n"
               "**If unsure:** leave them as they are.\n\n"
               "• **Font and size:** 12 pt is about the size of the text in a "
               "letter. With “auto”, ChromIQ chooses a size that fits. Bold "
               "and Italic can be ticked only if the typeface has them.\n"
               "• **Rotation:** turns the letters, which helps if the strips "
               "are very narrow.\n"
               "• **Alignment:** only for letters turned by 90° or 270°. It "
               "says which end of a label with two letters stays in line.\n"
               "• **Label offset:** moves the letters without moving the "
               "patches, in millimetres. X moves them to the right (a "
               "negative number to the left), for example out of the path of "
               "the instrument. Y moves them down towards the patches (a "
               "negative number up).\n"
               "• **Underline:** draws a line under each letter, in black or "
               "in colour. “Line thickness” and “Line distance” set how thick "
               "it is and how far below the letter.\n\n"
               "A chart you have already made does not change.")
            + "\n\n" + tr(
            "• **Row label rotation:** turns the row labels at the left of a "
            "new chart, separately from the strip letters. A label on its "
            "side needs less width, which can leave more room for patches. "
            "The ⓘ beside “Row indicators only” in Create Chart explains each "
            "choice."),
            self), 0, 3, Qt.AlignmentFlag.AlignRight)

        # Font + size + bold/italic.
        g.addWidget(QLabel(tr("Font:"), self), 1, 0)
        self._isty_font = NoScrollComboBox(self)
        # Reuse the panel's font list so the choices match Create Chart exactly.
        self._layout_panel._populate_font_combo(self._isty_font)
        g.addWidget(self._isty_font, 1, 1)
        # Font size in points (Word/PowerPoint units), stored in mm — see
        # layout_options_panel.PT_PER_MM (Knut).
        self._isty_size = NoScrollDoubleSpinBox(self)
        self._isty_size.setRange(0.0, 72.0)
        # HALF A POINT AT A TIME, like every other size box (Knut,
        # 2026-09-13). This is Preferences → Chart Layout; the three in the
        # Create Chart panel come from `layout_options_panel.small_pt`.
        self._isty_size.setDecimals(1)
        self._isty_size.setSingleStep(0.5)
        self._isty_size.setSuffix(" pt")
        self._isty_size.setSpecialValueText(tr("auto"))
        # Clean 4-column grid (label | control | label | control) with both
        # control columns the same width, filling the frame (Knut). Every
        # control expands so the boxes line up in two even columns.
        g.addWidget(QLabel(tr("Size:"), self), 1, 2, Qt.AlignmentFlag.AlignRight)
        g.addWidget(self._isty_size, 1, 3)

        # Bold / Italic on their own row so they don't unbalance the columns.
        self._isty_bold = QCheckBox(tr("Bold"), self)
        self._isty_italic = QCheckBox(tr("Italic"), self)
        sty_row = QHBoxLayout()
        sty_row.setContentsMargins(0, 0, 0, 0)
        sty_row.addWidget(self._isty_bold)
        sty_row.addWidget(self._isty_italic)
        sty_row.addStretch()
        _styw = QWidget(self)
        _styw.setLayout(sty_row)
        g.addWidget(QLabel(tr("Style:"), self), 2, 0, Qt.AlignmentFlag.AlignRight)
        g.addWidget(_styw, 2, 1, 1, 3)

        # Rotation + alignment.
        g.addWidget(QLabel(tr("Rotation:"), self), 3, 0, Qt.AlignmentFlag.AlignRight)
        self._isty_rotation = NoScrollComboBox(self)
        for _deg in (0, 90, 180, 270):
            self._isty_rotation.addItem(f"{_deg}°", _deg)
        g.addWidget(self._isty_rotation, 3, 1)
        g.addWidget(QLabel(tr("Alignment:"), self), 3, 2, Qt.AlignmentFlag.AlignRight)
        self._isty_align = NoScrollComboBox(self)
        for _k, _lbl in (("left", tr("Left")), ("center", tr("Centred")),
                         ("right", tr("Right"))):
            self._isty_align.addItem(_lbl, _k)
        g.addWidget(self._isty_align, 3, 3)

        # Label offset.
        g.addWidget(QLabel(tr("Label offset:"), self), 4, 0, Qt.AlignmentFlag.AlignRight)
        # X (across, + right) beside Y (the box this row always had), labelled
        # as Create Chart's "Label offset" row labels them.
        self._isty_offset_x = NoScrollDoubleSpinBox(self)
        self._isty_offset = NoScrollDoubleSpinBox(self)
        for _sb in (self._isty_offset_x, self._isty_offset):
            _sb.setRange(-50.0, 50.0)
            _sb.setDecimals(1)
            _sb.setSingleStep(0.5)
            _sb.setSuffix(" mm")
        _offx = QHBoxLayout()
        _offx.setContentsMargins(0, 0, 0, 0)
        _offx.addWidget(QLabel("\u2194 " + tr("X"), self))
        _offx.addWidget(self._isty_offset_x, 1)
        _offx_w = QWidget(self)
        _offx_w.setLayout(_offx)
        g.addWidget(_offx_w, 4, 1)
        g.addWidget(QLabel("\u2195 " + tr("Y"), self), 4, 2,
                    Qt.AlignmentFlag.AlignRight)
        g.addWidget(self._isty_offset, 4, 3)

        # Underline mode + thickness + distance.
        g.addWidget(QLabel(tr("Underline:"), self), 5, 0, Qt.AlignmentFlag.AlignRight)
        self._isty_underline = NoScrollComboBox(self)
        for _k, _lbl in self._UNDERLINE_MODES:
            self._isty_underline.addItem(tr(_lbl), _k)
        g.addWidget(self._isty_underline, 5, 1)
        g.addWidget(QLabel(tr("Line thickness:"), self), 5, 2, Qt.AlignmentFlag.AlignRight)
        self._isty_ul_thick = NoScrollDoubleSpinBox(self)
        self._isty_ul_thick.setRange(0.1, 5.0)
        self._isty_ul_thick.setDecimals(1)
        self._isty_ul_thick.setSingleStep(0.1)
        self._isty_ul_thick.setSuffix(" mm")
        g.addWidget(self._isty_ul_thick, 5, 3)
        g.addWidget(QLabel(tr("Line distance:"), self), 6, 2, Qt.AlignmentFlag.AlignRight)
        self._isty_ul_gap = NoScrollDoubleSpinBox(self)
        self._isty_ul_gap.setRange(0.0, 20.0)
        self._isty_ul_gap.setDecimals(1)
        self._isty_ul_gap.setSingleStep(0.5)
        self._isty_ul_gap.setSuffix(" mm")
        g.addWidget(self._isty_ul_gap, 6, 3)
        # The row labels' own rotation (Basti, 2026-10-25), in the free
        # half of the last row.
        g.addWidget(QLabel(tr("Row label rotation:"), self), 6, 0,
                    Qt.AlignmentFlag.AlignRight)
        self._isty_row_rotation = NoScrollComboBox(self)
        for _deg in (0, 90, 180, 270):
            self._isty_row_rotation.addItem(f"{_deg}°", _deg)
        g.addWidget(self._isty_row_rotation, 6, 1)
        # Both control columns equal width, filling the frame (Knut).
        g.setColumnStretch(1, 1)
        g.setColumnStretch(3, 1)
        for _w in (self._isty_font, self._isty_size, self._isty_rotation,
                   self._isty_row_rotation,
                   self._isty_align, self._isty_offset, self._isty_offset_x,
                   self._isty_underline,
                   self._isty_ul_thick, self._isty_ul_gap):
            _w.setSizePolicy(QSizePolicy.Policy.Expanding,
                             _w.sizePolicy().verticalPolicy())

        # ---- load current values ----
        _fi = self._isty_font.findData(s.get("strip_indicator_font"))
        self._isty_font.setCurrentIndex(_fi if _fi >= 0 else 0)
        from ui.dialogs.layout_options_panel import mm_to_pt
        self._isty_size.setValue(mm_to_pt(float(s.get("strip_indicator_size_mm"))))
        self._isty_bold.setChecked(bool(s.get("strip_indicator_bold")))
        self._isty_italic.setChecked(bool(s.get("strip_indicator_italic")))
        _ri = self._isty_rotation.findData(int(s.get("strip_indicator_rotation")))
        self._isty_rotation.setCurrentIndex(_ri if _ri >= 0 else 0)
        _ai = self._isty_align.findData(s.get("strip_indicator_align"))
        self._isty_align.setCurrentIndex(_ai if _ai >= 0 else 0)
        self._isty_offset.setValue(float(s.get("strip_label_offset_mm")))
        self._isty_offset_x.setValue(float(s.get("strip_label_offset_x_mm")))
        _rri = self._isty_row_rotation.findData(
            int(s.get("row_indicator_rotation") or 0) % 360)
        self._isty_row_rotation.setCurrentIndex(_rri if _rri >= 0 else 0)
        _ui = self._isty_underline.findData(s.get("strip_underline_mode"))
        self._isty_underline.setCurrentIndex(_ui if _ui >= 0 else 0)
        self._isty_ul_thick.setValue(float(s.get("strip_underline_thickness_mm")))
        self._isty_ul_gap.setValue(float(s.get("strip_underline_gap_mm")))
        return grp

    def _save_indicator_style(self) -> None:
        """Persist the global strip-indicator styling controls."""
        if getattr(self, "_isty_font", None) is None:
            return
        s = self._settings
        s.set("strip_indicator_font", self._isty_font.currentData() or "JetBrains Mono")
        from ui.dialogs.layout_options_panel import pt_to_mm
        s.set("strip_indicator_size_mm", pt_to_mm(self._isty_size.value()))
        s.set("strip_indicator_bold", self._isty_bold.isChecked())
        s.set("strip_indicator_italic", self._isty_italic.isChecked())
        s.set("strip_indicator_rotation", int(self._isty_rotation.currentData() or 0))
        s.set("strip_indicator_align", self._isty_align.currentData() or "left")
        s.set("strip_label_offset_mm", float(self._isty_offset.value()))
        s.set("strip_label_offset_x_mm", float(self._isty_offset_x.value()))
        s.set("row_indicator_rotation",
              int(self._isty_row_rotation.currentData() or 0))
        s.set("strip_underline_mode", self._isty_underline.currentData() or "off")
        s.set("strip_underline_thickness_mm", float(self._isty_ul_thick.value()))
        s.set("strip_underline_gap_mm", float(self._isty_ul_gap.value()))

    def _preselect_layout_combo(self) -> None:
        """Select the instrument/paper/mode the user is editing in Create Chart,
        so a preset saved under that combination is visible on open (#93)."""
        combo = self._initial_layout_combo
        if not combo:
            return
        inst, paper, mode = combo
        i = self._layout_instr.findData(inst)
        if i >= 0 and i != self._layout_instr.currentIndex():
            self._layout_instr.setCurrentIndex(i)   # repopulates paper+mode, loads
        elif i >= 0:
            self._on_layout_instr_changed()         # same instrument: refresh lists
        j = self._layout_paper.findData(paper)
        if j >= 0:
            self._layout_paper.setCurrentIndex(j)   # fires _load_layout_combo
        k = self._layout_mode.findData(mode)
        if k >= 0:
            self._layout_mode.setCurrentIndex(k)    # fires _load_layout_combo

    def _build_licences_tab(self) -> QWidget:
        """Everything ChromIQ ships that somebody else wrote (#182 F3).

        IT EXISTS BECAUSE A CREDIT NOBODY CAN READ IS NOT A CREDIT. Eleven
        Fogra characterisation files ship inside the application, and Fogra's
        grant is conditional on the data travelling unmodified AND on Fogra
        being identified as the source. Both statements of that lived in files
        inside the bundle that no user could reach from the app: `grep -rn
        "Fogra" ui/` returned nothing at all.

        Nothing on this page is retyped. The reference-data credits come from
        `workflow.reference_sets`, whose own `SOURCE.json` gate refuses a data
        file with no source and no terms; everything else is
        `THIRD-PARTY-NOTICES.md` as it ships. So the page cannot drift from the
        bundle, which is the only way a licence page stays true.

        The licence TEXTS are not translated. A translated quotation of a grant
        is not that grant.
        """
        from PyQt6.QtWidgets import QTextBrowser

        from ui import licences

        page = QWidget()
        v = QVBoxLayout(page)
        v.setSpacing(10)
        v.setContentsMargins(12, 12, 12, 12)

        intro = QLabel(tr(
            "ChromIQ is free software. This page names everything it ships "
            "that somebody else wrote, and the terms it is here on. The "
            "licence texts are shown in the language their owners wrote them "
            "in."), self)
        intro.setWordWrap(True)
        _ink(intro, "#909090", " font-size: 11px;", level="faint")
        v.addWidget(intro)

        # -- the one credit with a live condition attached to it
        credits = licences.reference_data_credits()
        if credits:
            grp = QGroupBox(tr("Reference data bundled with ChromIQ"), self)
            g = QVBoxLayout(grp)
            g.setSpacing(6)
            for holder, terms in licences.reference_data_terms():
                who = QLabel(tr(
                    "Source: {holder}").format(holder=holder), self)
                who.setWordWrap(True)
                who.setStyleSheet("font-weight: bold;")
                g.addWidget(who)
                # VERBATIM, AND NOT TRANSLATED. These are the rights holder's
                # own words, and the grant is the thing they wrote, not a
                # rendering of it.
                quote = QLabel(terms, self)
                quote.setWordWrap(True)
                quote.setTextFormat(Qt.TextFormat.PlainText)
                _ink(quote, "#606060", " font-size: 11px;", level="faint")
                g.addWidget(quote)
            note = QLabel(tr(
                "Naming one of these sets in a report says what your "
                "measurement was compared against. It is not a certification, "
                "approval or endorsement by anybody."), self)
            note.setWordWrap(True)
            _ink(note, "#606060", " font-size: 11px;", level="faint")
            g.addWidget(note)
            sets = QLabel("\n".join(credits), self)
            sets.setWordWrap(True)
            sets.setTextFormat(Qt.TextFormat.PlainText)
            sets.setVisible(False)              # the detail, on request
            g.addWidget(sets)
            show = QPushButton(tr("Show each set's credit"), self)
            show.setCheckable(True)
            show.toggled.connect(sets.setVisible)
            # THE WORD HAS TO FOLLOW THE STATE. A checkable button that always
            # says "Show" leaves the only way to close the list a button that
            # says it will open it.
            #
            # A BOUND METHOD, not a lambda. A self-capturing lambda on a signal
            # a widget's own child emits is the shape that segfaulted this app
            # (CLAUDE.md), and "this one captures nothing" is a judgement the
            # next editor should not have to make.
            self._credits_btn = show
            show.toggled.connect(self._on_credits_toggled)
            # Room for both words (beta 18): the Swedish "Hide" label was
            # wider than the "Show" one the button was fitted to.
            reserve_button_labels(show, (tr("Show each set's credit"),
                                         tr("Hide each set's credit")))
            row = QHBoxLayout()
            row.addWidget(show)
            row.addStretch(1)
            g.addLayout(row)
            v.addWidget(grp)

        # -- and everything else, as the bundle states it
        body = QTextBrowser(self)
        body.setOpenExternalLinks(True)
        body.setMinimumHeight(320)
        notices = licences.notices_markdown()
        if notices:
            body.setMarkdown(notices)
            # Qt's markdown import paints links in the palette's link blue;
            # they take this window's magenta, as every link does (Neutral:
            # ink, underlined).
            from ui.theme import colour_document_links
            colour_document_links(body.document(), SPEC_MAGENTA)
        else:
            # A page that cannot find the file says so rather than showing an
            # empty box: an empty licence page reads as "nothing to declare".
            body.setPlainText(tr(
                "The third-party notices file did not travel with this build. "
                "It is in the ChromIQ source tree as THIRD-PARTY-NOTICES.md."))
        v.addWidget(body, 1)

        own = QPushButton(tr("Show ChromIQ's own licence"), self)
        own.clicked.connect(self._on_show_own_licence)
        files_row = QHBoxLayout()
        files_row.addWidget(own)
        files_row.addStretch(1)
        v.addLayout(files_row)

        # -- the licence files themselves, where they are in this build
        # (review r2 M4: the FD-9 driver's licence travels in a built app at
        # licenses/fd9-independent/LICENSE and nothing pointed at it).
        files = licences.bundled_licence_files()
        if files:
            grp = QGroupBox(tr("Licence files that come with ChromIQ"), self)
            grp.setObjectName("licence_files")
            g = QGridLayout(grp)
            g.setHorizontalSpacing(10)
            g.setVerticalSpacing(4)
            hint = QLabel(tr(
                "Each licence is also kept as a file of its own inside "
                "ChromIQ, so you can read it, print it or pass it on. Click "
                "Reveal to see the file in your file browser."), self)
            hint.setWordWrap(True)
            _ink(hint, "#606060", " font-size: 11px;", level="faint")
            g.addWidget(hint, 0, 0, 1, 2)
            from functools import partial
            for row, path in enumerate(files, start=1):
                name = QLabel(licences.licence_file_label(path), self)
                name.setTextInteractionFlags(
                    Qt.TextInteractionFlag.TextSelectableByMouse)
                g.addWidget(name, row, 0)
                reveal = QPushButton(tr("Reveal"), self)
                reveal.setObjectName("licence_reveal")
                reveal.setToolTip(str(path))
                # partial, not a lambda: it holds the path and not `self`
                # (CLAUDE.md, the self-capturing slot that crashed the app).
                reveal.clicked.connect(partial(licences.reveal_file, path))
                g.addWidget(reveal, row, 1)
            g.setColumnStretch(0, 1)
            v.addWidget(grp)
        return page

    def _on_credits_toggled(self, shown: bool) -> None:
        btn = getattr(self, "_credits_btn", None)
        if btn is not None:
            btn.setText(tr("Hide each set's credit") if shown
                        else tr("Show each set's credit"))

    def _on_show_own_licence(self) -> None:
        """ChromIQ's own licence, in a window of its own. Not a link out: a
        user offline, or one who installed the .dmg and has no source tree, has
        to be able to read it here."""
        from PyQt6.QtWidgets import QTextBrowser

        from ui import licences
        text = licences.own_licence_text()
        dlg = QDialog(self)
        dlg.setWindowTitle(tr("ChromIQ's licence"))
        lay = QVBoxLayout(dlg)
        view = QTextBrowser(dlg)
        view.setPlainText(text or tr(
            "The licence file did not travel with this build. It is in the "
            "ChromIQ source tree as LICENSE."))
        lay.addWidget(view)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, dlg)
        buttons.rejected.connect(dlg.reject)
        buttons.accepted.connect(dlg.accept)
        lay.addWidget(buttons)
        dlg.resize(760, 560)
        dlg.exec()

    def _scroll_wrap(self, page: QWidget) -> QWidget:
        """Wrap a settings tab in a fading scroll area so every tab scrolls and
        shares the same backdrop (the tab pane is white, but a scroll area's
        viewport follows the window tint — so wrapping all tabs keeps them
        consistent) and gets the top/bottom fade the rest of the app uses."""
        from ui.fade_scroll import FadeScrollArea
        from ui.theme import resolve_mode
        scroll = FadeScrollArea(self, surface="dialog")
        scroll.set_appearance(resolve_mode(self._settings.get("appearance", "auto")))
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(FadeScrollArea.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(page)
        return scroll

    def _on_layout_instr_changed(self) -> None:
        from workflow.layout_engine import papers
        was_loading = self._loading_layout
        self._loading_layout = True
        inst = self._layout_instr.currentData() or "i1"
        # File what the instrument we are LEAVING was set to, then take back
        # whatever this one was last set to (see _layout_last_sel).
        prev_inst = self._layout_prev_instr
        if (prev_inst and prev_inst != inst and self._layout_mode.count()
                and not getattr(self, "_building_layout_tab", False)):
            # …but not while the tab is still being built: the combos are then
            # showing i1/A4/clip only because that is index 0, and filing that
            # as "what i1 was set to" would overwrite a real choice later.
            self._layout_last_sel[prev_inst] = (
                self._layout_paper.currentData() or "A4",
                self._layout_mode.currentData() or "default")
        self._layout_prev_instr = inst
        was_paper, was_mode = self._layout_last_sel.get(inst, (None, None))
        if was_mode is None and self._initial_layout_combo and \
                self._initial_layout_combo[0] == inst:
            _, was_paper, was_mode = self._initial_layout_combo
        carried = self._layout_paper.currentData()
        self._layout_paper.clear()
        for code, label, _ in papers.list_papers(inst, for_engine=True):
            self._layout_paper.addItem(label, code)
        # Paper: this instrument's own last choice wins (it may be a size the
        # instrument we came from cannot even offer — the SpectroScan has no
        # 594x420, so carrying its fallback A4 back would lose it); otherwise
        # carry the paper on screen across, so an A3 user stays on A3.
        i = self._layout_paper.findData(was_paper) if was_paper else -1
        if i < 0:
            i = self._layout_paper.findData(carried)
        if i < 0:
            i = self._layout_paper.findData("A4")   # sane default, not A2 (index 0)
        self._layout_paper.setCurrentIndex(i if i >= 0 else 0)
        self._layout_mode.clear()
        for key, label in self._layout_modes(inst):
            self._layout_mode.addItem(label, key)
        # Mode: the mode sets are disjoint between instruments, so there is
        # nothing to carry — only this instrument's own last choice. Without
        # this line the combo silently lands on index 0. THIS IS THE F1 FIX.
        k = self._layout_mode.findData(was_mode) if was_mode else -1
        # NOTHING IS REMEMBERED FOR THIS INSTRUMENT, so we are about to land on
        # index 0 — Hand-held for a ColorMunki — and fill the screen with our
        # own defaults while the user's saved layout sits one box away. That is
        # Knut's report, and it is why the density combo now lands on a
        # combination this instrument+paper actually HAS. Density stays part of
        # the storage key (measured: 126/252/361 patches per A4 sheet), so this
        # moves the selection, never the key.
        #
        # Order is the density combo's OWN order — the order on screen. There
        # is deliberately no "most recently used": PresetStore.keys() is
        # `sorted()` with no timestamp, and the per-key file mtimes are
        # "last written", which a folder copy, a restore or a sync silently
        # rewrites. A guess the user cannot explain is worse than the first one
        # they can see.
        self._layout_jumped_to = ""
        if k < 0 and not getattr(self, "_building_layout_tab", False):
            paper_now = self._layout_paper.currentData() or "A4"
            saved = [self._layout_mode.itemData(n)
                     for n in range(self._layout_mode.count())
                     if self._layout_store.has(
                         inst, paper_now, self._layout_mode.itemData(n) or "")]
            if saved:
                j = self._layout_mode.findData(saved[0])
                if j >= 0:
                    k = j
                    self._layout_jumped_to = self._layout_mode.itemText(j)
        self._layout_mode.setCurrentIndex(k if k >= 0 else 0)
        from ui.dialogs.layout_options_panel import LayoutOptionsPanel
        self._layout_mode_lbl.setText(LayoutOptionsPanel.mode_label_for(inst))
        self._layout_mode_tip.set_content(*LayoutOptionsPanel.mode_tooltip_for(inst))
        # The extra clip-border On/Off selector is for the instruments with no
        # native clip border but an optional notes band: CM, SS and CR30 (#159).
        is_band = inst in ("CM", "SS", "CR30")
        self._layout_clip_enable.setVisible(is_band)
        self._layout_clip_enable_lbl.setVisible(is_band)
        # RESTORE, don't clear: the combo rebuilds above fire _load_layout_combo,
        # which used to end by setting this flag False while this handler still
        # had work to do — so the guard it exists for was off for the rest of
        # the rebuild.
        self._loading_layout = was_loading
        self._load_layout_combo()
        # Announce the jump ONCE. The flag has to survive until here: the
        # setCurrentIndex above already fired _load_layout_combo through the
        # signal, and the final call is the one whose hint the user reads.
        self._layout_jumped_to = ""

    def _layout_selection(self) -> tuple[str, str, str]:
        return (self._layout_instr.currentData() or "i1",
                self._layout_paper.currentData() or "A4",
                self._layout_mode.currentData() or "default")

    def _load_layout_combo(self) -> None:
        if getattr(self, "_building_layout_tab", False):
            return                           # one load at the end of the build
        inst, paper, mode = self._layout_selection()
        was_loading = self._loading_layout
        if not was_loading:
            # A settled selection — remember it, so leaving this instrument and
            # coming back lands on the same combination (F1).
            self._layout_prev_instr = inst
            self._layout_last_sel[inst] = (paper, mode)
        recipe = self._layout_store.get(inst, paper, mode)
        self._update_layout_saved_hint(inst, paper, mode)
        self._loading_layout = True
        self._layout_panel.set_recipe(recipe)
        # Mirror the loaded clip state into the CM/SS On/Off selector.
        i = self._layout_clip_enable.findData(
            "on" if self._layout_panel.clip_enabled() else "off")
        self._layout_clip_enable.setCurrentIndex(i if i >= 0 else 0)
        self._loading_layout = was_loading
        self._update_layout_calc()

    def _update_layout_saved_hint(self, inst: str, paper: str, mode: str) -> None:
        """Say whether the values on screen are the user's own or ChromIQ's."""
        w = getattr(self, "_layout_saved_hint", None)
        if w is None:
            return
        # Every OTHER combination this instrument has a layout saved for, named
        # in the words the two combo boxes use. Listing them (rather than
        # counting them) keeps one sentence true whether there is one or five —
        # no "(s)", no singular/plural variants to keep in step across
        # thirteen translations.
        others, more_papers = self._other_saved_layouts(inst, paper, mode)
        also = ""
        if others:
            also = (tr("You also have a layout saved for: {combinations}.")
                    .format(combinations=", ".join(others)))
        if more_papers:
            # Deliberately NOT enumerated. Listing every combination was
            # measured at 2,021 characters and 168 px of label for a user who
            # has saved one layout per paper and density (13 papers x 3) — it
            # pushed the patches-per-sheet line and the buttons off the page.
            # The question the user has is about the paper in the box, so the
            # sentence answers that and mentions the rest without reciting it.
            also = " ".join(x for x in (also, tr(
                "Other paper sizes have layouts saved too.")) if x)
        if self._layout_store.has(inst, paper, mode):
            jumped = getattr(self, "_layout_jumped_to", "")
            head = (tr("Density changed to “{mode}”, because that is the "
                       "layout you saved for this instrument and paper.")
                    .format(mode=jumped) if jumped
                    else tr("Showing the layout you saved for this combination."))
            w.setText(" ".join(x for x in (head, also) if x))
            _status_ink(w, "ok", " font-size: 11px;")
        else:
            w.setText(" ".join(x for x in (
                tr("You have not saved a layout for this combination yet, so "
                   "you see ChromIQ's own. Change any value below to save "
                   "one."), also) if x))
            _status_ink(w, "hint", " font-size: 11px;")

    def _other_saved_layouts(self, inst: str, paper: str,
                             mode: str) -> tuple[list[str], bool]:
        """``(labels for THIS paper, are there any on other papers?)``.

        Only the current paper is enumerated — at most two entries — because
        that is the question the user actually has ("where is my layout for
        this instrument and this paper?"), and because the full cross-product
        is 13 papers x 3 densities. In the combo boxes' own order and own
        words, so the sentence names something the user can go and click
        rather than a storage key.
        """
        out: list[str] = []
        for mi in range(self._layout_mode.count()):
            mcode = self._layout_mode.itemData(mi)
            if not mcode or mcode == mode:
                continue
            if self._layout_store.has(inst, paper, mcode):
                out.append(self._layout_mode.itemText(mi))
        more = any(
            self._layout_store.has(inst, pcode, mcode)
            for pi in range(self._layout_paper.count())
            for mi in range(self._layout_mode.count())
            if (pcode := self._layout_paper.itemData(pi)) and pcode != paper
            and (mcode := self._layout_mode.itemData(mi))
        )
        return out, more

    def _on_layout_clip_enable_changed(self) -> None:
        if self._loading_layout:
            return
        self._layout_panel.set_clip_enabled(
            self._layout_clip_enable.currentData() == "on")
        # set_clip_enabled flips the panel's content mode → panel.changed →
        # _on_layout_field_changed persists it; nothing more to do here.

    def _recipe_from_fields(self):
        from workflow.layout_engine.presets import default_recipe
        inst, paper, mode = self._layout_selection()
        r = default_recipe(inst, paper, mode=mode)   # sets mode flags from selectors
        return self._layout_panel.apply_to_recipe(r)

    def _on_layout_field_changed(self, *_a) -> None:
        if self._loading_layout:
            return
        self._layout_store.set(self._recipe_from_fields())
        # K57: the "Clip border" selector says what the panel holds; a
        # Content chosen while it is Off no longer switches it, and "Off"
        # chosen as the Content does.
        _i = self._layout_clip_enable.findData(
            "on" if self._layout_panel.clip_enabled() else "off")
        if _i >= 0 and _i != self._layout_clip_enable.currentIndex():
            _b = self._layout_clip_enable.blockSignals(True)
            try:
                self._layout_clip_enable.setCurrentIndex(_i)
            finally:
                self._layout_clip_enable.blockSignals(_b)
        # The combination has a saved layout from this moment on — say so.
        self._update_layout_saved_hint(*self._layout_selection())
        self._update_layout_calc()

    def _update_layout_calc(self) -> None:
        if getattr(self, "_suspend_layout_calc", False):
            return
        from workflow.layout_engine import geometry, instruments, papers, preflight
        try:
            r = self._recipe_from_fields()
            geom = instruments.geom_from_build_kwargs(r.build_kwargs())
            w_mm, h_mm = papers.piece_mm_of(r)
            cap = geometry.patches_per_sheet(geom, w_mm, h_mm)
            layout = geometry.compute(geom, w_mm, h_mm, cap)
            rep = preflight.check(geom, layout, recipe=r)
            msgs = [(e, True) for e in rep.errors] + [(w, False) for w in rep.warnings]
            usable = h_mm - geom.margin_t - geom.margin_b
            if r.max_strip_mm and r.max_strip_mm > usable:
                msgs.append((tr("max strip length exceeds the usable page "
                                "length (~{u:.0f} mm)").format(u=usable), False))
            iw = preflight.indicator_width_warning(
                geom, r.dpi, font=r.indicator_font, size_mm=r.indicator_size_mm,
                show=r.show_strip_indicators)
            if iw:
                msgs.append((iw, False))
            html = (f"<span style='color:{status_ink('ok')};font-weight:600'>"
                    + tr("≈ {n} patches per sheet").format(
                        n=papers.patches_on_a_sheet(cap, r)) + "</span>")
            for txt, is_err in msgs:
                colour = ink_for("#e05252") if is_err else status_ink("hint")
                html += f"<br><span style='color:{colour}'>⚠ {txt}</span>"
            self._layout_calc.setText(html)
        except geometry.LayoutError as exc:
            self._layout_calc.setText(
                f"<span style='color:{ink_for('#e05252')}'>⚠ {exc}</span>")
        except Exception:
            self._layout_calc.setText("—")

    def _restore_layout_defaults(self) -> None:
        from workflow.layout_engine.presets import PresetStore
        self._layout_store = PresetStore()   # empty → get() returns shipped defaults
        self._load_layout_combo()
        self._reset_indicator_style_widgets()

    def _reset_indicator_style_widgets(self) -> None:
        """Reset the strip-indicator style group to the shipped defaults.

        Part of this page's "Restore factory defaults" — a user who picked an
        unfortunate label font/size had no way back, because the reset only
        covered the layout combos (#108 follow-up). Saved on OK like any edit."""
        if getattr(self, "_isty_font", None) is None:
            return
        from core.settings import DEFAULTS
        from ui.dialogs.layout_options_panel import mm_to_pt
        _fi = self._isty_font.findData(DEFAULTS["strip_indicator_font"])
        self._isty_font.setCurrentIndex(_fi if _fi >= 0 else 0)
        self._isty_size.setValue(mm_to_pt(float(DEFAULTS["strip_indicator_size_mm"])))
        self._isty_bold.setChecked(bool(DEFAULTS["strip_indicator_bold"]))
        self._isty_italic.setChecked(bool(DEFAULTS["strip_indicator_italic"]))
        _ri = self._isty_rotation.findData(int(DEFAULTS["strip_indicator_rotation"]))
        self._isty_rotation.setCurrentIndex(_ri if _ri >= 0 else 0)
        _ai = self._isty_align.findData(DEFAULTS["strip_indicator_align"])
        self._isty_align.setCurrentIndex(_ai if _ai >= 0 else 0)
        self._isty_offset.setValue(float(DEFAULTS["strip_label_offset_mm"]))
        self._isty_offset_x.setValue(float(DEFAULTS["strip_label_offset_x_mm"]))
        _rri = self._isty_row_rotation.findData(
            int(DEFAULTS["row_indicator_rotation"]))
        self._isty_row_rotation.setCurrentIndex(_rri if _rri >= 0 else 0)
        _ui = self._isty_underline.findData(DEFAULTS["strip_underline_mode"])
        self._isty_underline.setCurrentIndex(_ui if _ui >= 0 else 0)
        self._isty_ul_thick.setValue(float(DEFAULTS["strip_underline_thickness_mm"]))
        self._isty_ul_gap.setValue(float(DEFAULTS["strip_underline_gap_mm"]))

    def _open_layout_presets_folder(self) -> None:
        from core.preset_store import reveal_in_file_manager, tab_dir
        reveal_in_file_manager(tab_dir("chart_layout"))

    def _export_layout_presets(self) -> None:
        import json
        from ui.widgets import save_file_dialog
        path = save_file_dialog(
            self, tr("Export layout presets"), tr("JSON files (*.json)"),
            start_path=str(Path.home() / "chromiq-layout-presets.json"))
        if not path:
            return
        Path(path).write_text(
            json.dumps(self._layout_store.as_named_dict(), indent=2),
            encoding="utf-8")

    def _import_layout_presets(self) -> None:
        import dataclasses
        import json
        from ui.widgets import open_file_dialog
        path = open_file_dialog(
            self, tr("Import layout presets"),
            name_filter=tr("JSON files (*.json)"),
            start_dir=str(Path.home()))
        if not path:
            return
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except Exception as exc:
            log.warning("layout preset import failed: %s", exc)
            return
        if isinstance(data, dict):
            from workflow.layout_engine.presets import LayoutRecipe
            # A LAYOUT RECIPE, NOT JUST ANY OBJECT. LayoutRecipe.from_dict drops
            # every key it does not know, so importing an unrelated JSON file
            # produced a pile of DEFAULT recipes and silently overwrote the
            # user's real presets under their default keys. Require at least one
            # recognised field before believing an entry.
            known = {f.name for f in dataclasses.fields(LayoutRecipe)}
            for k, vdict in data.items():
                if isinstance(vdict, dict) and (set(vdict) & known):
                    self._layout_store.set(LayoutRecipe.from_dict(vdict))
            self._load_layout_combo()

    # ---- the Printing tab (Basti, 2026-10-25) -------------------------------
    def _build_printing_tab(self) -> QWidget:
        """Every option that changes how a chart is printed, moved here from
        General: which way the chart goes to the printer, what ChromIQ checks
        when it prints the chart itself, and the edge each printer does not
        print. A platform shows the options it had on General, and only those:
        the dialog switch where there is a choice of route (macOS, Windows),
        the exact-size PDF fallback on macOS, the confirmation everywhere.
        Nothing about any setting changes, only where it is shown."""
        page = QWidget()
        v = QVBoxLayout(page)
        v.setSpacing(12)
        v.setContentsMargins(12, 12, 12, 12)

        intro = QLabel(tr(
            "How ChromIQ sends a chart to your printer, and what it checks "
            "before paper and ink are used. These settings apply to every "
            "chart you print."), page)
        intro.setWordWrap(True)
        v.addWidget(intro)

        def option_row(check, tip):
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.addWidget(check)
            row.addStretch()
            row.addWidget(tip)
            return row

        if print_route_switch_supported():
            route_grp = QGroupBox(tr("How the chart is printed"), self)
            rl = QVBoxLayout(route_grp)
            rl.setSpacing(6)
            rl.addLayout(option_row(self._native_print_check,
                                    self._native_print_tip))
            v.addWidget(route_grp)

        own_grp = QGroupBox(tr("When ChromIQ prints the chart itself"), self)
        ol = QVBoxLayout(own_grp)
        ol.setSpacing(6)
        # The exact-size PDF fallback answers a macOS CUPS filter
        # (cgimagetopdf); it is not offered elsewhere.
        if is_macos():
            ol.addLayout(option_row(self._pdf_fallback_check,
                                    self._pdf_fallback_tip))
        # The confirmation belongs to ChromIQ's own route, which every
        # platform has (Windows since #205, 4.3.8).
        ol.addLayout(option_row(self._confirm_print_check,
                                self._confirm_print_tip))
        v.addWidget(own_grp)

        v.addWidget(self._build_printer_edge_group())
        v.addStretch()

        # The platform-gated options are built on every platform (the
        # settings code reads them all), but only placed where they apply.
        # One left with no layout keeps parent=self and Qt floats it at the
        # dialog's top-left corner, over the first group box, so whatever
        # this tab did not place is hidden.
        for widget in (
            self._native_print_check, self._native_print_tip,
            self._pdf_fallback_check, self._pdf_fallback_tip,
            self._confirm_print_check, self._confirm_print_tip,
        ):
            if widget.parent() is self:
                widget.hide()
        return page

    # ---- the edge each printer does not print (workflow.printer_edges) -----
    #: The spin box value that means "as the printer reports it".
    _EDGE_FROM_PRINTER = -0.5

    def _build_printer_edge_group(self) -> QWidget:
        """One row: a printer, and the edge of the paper it does not print, in
        mm on every side, or "As the printer reports it". Saved per printer
        (`printer_edges.OVERRIDE_KEY`) when OK is pressed."""
        from PyQt6.QtWidgets import QGroupBox, QHBoxLayout
        from workflow import printer_edges as PE
        grp = QGroupBox(tr("Edge this printer does not print"), self)
        row = QHBoxLayout(grp)
        self._edge_printer_combo = NoScrollComboBox(grp)
        try:
            from workflow.print_manager import PrintModule
            names = PrintModule().detect_printers()
        except Exception:      # noqa: BLE001 - no printing system: no list
            names = []
        self._edge_values = dict(PE.overrides(self._settings))
        for n in sorted(set(names) | set(self._edge_values)):
            self._edge_printer_combo.addItem(n, n)
        if self._edge_printer_combo.count() == 0:
            self._edge_printer_combo.addItem(tr("No printers found"), "")
        self._edge_spin = NoScrollDoubleSpinBox(grp)
        self._edge_spin.setRange(self._EDGE_FROM_PRINTER, 20.0)
        self._edge_spin.setDecimals(1)
        self._edge_spin.setSingleStep(0.5)
        self._edge_spin.setSuffix(" mm")
        self._edge_spin.setSpecialValueText(tr("As the printer reports it"))
        self._edge_spin.setMinimumWidth(200)

        def show_for(_i=0):
            name = self._edge_printer_combo.currentData() or ""
            v = self._edge_values.get(name)
            self._edge_spin.blockSignals(True)
            self._edge_spin.setValue(self._EDGE_FROM_PRINTER if v is None
                                     else float(v))
            self._edge_spin.blockSignals(False)
            self._edge_spin.setEnabled(bool(name))

        def keep(v):
            name = self._edge_printer_combo.currentData() or ""
            if not name:
                return
            if v <= self._EDGE_FROM_PRINTER + 1e-9:
                self._edge_values.pop(name, None)
            else:
                self._edge_values[name] = float(v)
        self._edge_printer_combo.currentIndexChanged.connect(show_for)
        self._edge_spin.valueChanged.connect(keep)
        show_for()
        from PyQt6.QtWidgets import QVBoxLayout
        outer = QVBoxLayout()
        outer.setContentsMargins(0, 0, 0, 0)
        row.addLayout(outer, stretch=1)
        first = QHBoxLayout()
        outer.addLayout(first)
        first.addWidget(QLabel(tr("Printer:"), grp))
        first.addWidget(self._edge_printer_combo, stretch=1)
        first.addWidget(self._edge_spin)
        # THE EDGE AN i1iO CHART ASSUMES (Basti's ruling Q4, 2026-12-04, on
        # Knut's check of 4.3.90, point 9): Create Chart does not know which
        # printer will print, so the table's corner brackets and patches are
        # checked against this one value; 5 mm, ChromIQ's edge so far, unless
        # set. Shown only while the i1iO table Beta is on.
        self._i1io_edge_spin = None
        from workflow.i1io.support import i1io_enabled
        if i1io_enabled():
            from workflow.i1io.chart import PRINTER_EDGE_SETTING, printer_edge_mm
            second = QHBoxLayout()
            outer.addLayout(second)
            second.addWidget(QLabel(tr("Printer's unprinted edge for i1iO charts:"), grp))
            # (the (i) beside its label and the box under the one above, the
            # same width: Knut's pass of 4.3.91, S6)
            _i1io_tip_slot = second.count()
            second.addStretch(1)
            self._i1io_edge_spin = NoScrollDoubleSpinBox(grp)
            self._i1io_edge_spin.setRange(0.0, 20.0)
            self._i1io_edge_spin.setDecimals(1)
            self._i1io_edge_spin.setSingleStep(0.5)
            self._i1io_edge_spin.setSuffix(" mm")
            self._i1io_edge_spin.setMinimumWidth(200)
            self._i1io_edge_spin.setValue(printer_edge_mm())
            self._i1io_edge_setting = PRINTER_EDGE_SETTING
            second.addWidget(self._i1io_edge_spin)
            second.insertWidget(_i1io_tip_slot, TooltipButton(
                tr("Printer's unprinted edge for i1iO charts"),
                tr("How wide the edge is that your printer leaves white. "
                   "Create Chart uses this value for charts for the i1iO "
                   "table, because it does not know yet which printer you "
                   "will use.\n\n"
                   "If a corner bracket you aim at, or a patch, is closer to "
                   "the edge of the paper than this, Create Chart warns you "
                   "and says which margin to make larger. The chart is made "
                   "all the same.\n\n"
                   "**If unsure:** leave it at 5 mm. If your printer prints "
                   "closer to the edge, type a smaller value.\n\n"
                   "This is not the value you can set for a single printer "
                   "above. That one is used when you print.\n\n"
                   "**Default:** 5.0 mm."), grp))
        row.addWidget(TooltipButton(
            tr("Edge this printer does not print"),
            tr("Many printers cannot print right up to the edge of the paper. "
               "What a chart has there is missing on your print. A printer "
               "set to print without borders often enlarges the picture a "
               "little, and then its edges are cut off.\n\n"
               "ChromIQ asks the printer how wide that edge is. Create Chart "
               "and Print Chart then warn you if ruler marks or text would be "
               "lost, and tell you how to move them. You can print anyway.\n\n"
               "**If unsure:** leave it at “As the printer reports it”.\n\n"
               "**When to change it:** if something was missing at the edge "
               "of a print although ChromIQ did not warn you. That can happen "
               "when you print without borders, because the printer then "
               "usually reports no edge at all. Choose the printer here and "
               "type the width in millimetres. It counts for all four sides "
               "and only for this printer."), grp))
        return grp

    def _save_and_close(self) -> None:
        s = self._settings
        try:
            import json as _json
            from workflow import printer_edges as _PE
            s.set(_PE.OVERRIDE_KEY, _json.dumps(
                {k: round(float(v), 2) for k, v in
                 getattr(self, "_edge_values", {}).items()}, sort_keys=True))
        except Exception:      # noqa: BLE001 - never block OK
            log.debug("printer edge values not saved", exc_info=True)
        if getattr(self, "_i1io_edge_spin", None) is not None:
            s.set(self._i1io_edge_setting,
                  round(float(self._i1io_edge_spin.value()), 1))
        s.set("argyll_bin_path",       self._argyll_edit.text().strip())
        s.set("custom_output_path",    self._folder_edit.text().strip())
        s.set("restore_last_tab",          self._restore_tab_check.isChecked())
        s.set("restore_last_session",      self._restore_session_check.isChecked())
        s.set("update_notify",             self._update_notify_check.isChecked())
        s.set("gamut_themed_colors",       self._themed_colors_check.isChecked())
        s.set("use_native_file_dialogs",   self._native_files_check.isChecked())
        s.set("calibration_mode",          self._cal_mode_check.isChecked())
        s.set("show_location_being_edited",
              self._show_location_check.isChecked())
        s.set("hide_log_output",           self._hide_log_check.isChecked())
        s.set("show_argyll_commands",      self._show_argyll_cmds_check.isChecked())
        s.set("chromiq_refinement",        self._chromiq_refine_check.isChecked())
        s.set("averaging_enabled",         self._averaging_check.isChecked())
        s.set("declutter_on_load",         self._declutter_check.isChecked())
        s.set("show_splash",               self._splash_check.isChecked())
        s.set("profile_engine_beta",       self._profile_engine_check.isChecked())
        s.set("profile_engine_colprof_comparison",
              self._colprof_comparison_check.isChecked())
        s.set("chartread_engine",
              "chromiq" if self._chartread_engine_check.isChecked() else "argyll")
        s.set("engine_all_modes", self._engine_all_modes_check.isChecked())
        s.set("measure_calibrate_button",
              self._calibrate_button_check.isChecked())
        s.set("scanner_hex_charts", self._scanner_hex_check.isChecked())
        # The camera profiles Beta (one switch since 4.3.108): written only
        # when it differs from the store, so Preferences closed with OK
        # leaves no new key behind for anyone who never ticks it.
        from workflow.camera_beta import stored_value as _camera_beta_stored
        if self._camera_beta_check.isChecked() != _camera_beta_stored(s):
            s.set("camera_profiles_beta", self._camera_beta_check.isChecked())
        # …and the black and white mode Beta, the same way
        from workflow.bw_mode.support import SETTING as _bw_key
        from workflow.bw_mode.support import stored_value as _bw_stored
        if self._bw_mode_check.isChecked() != _bw_stored(s):
            s.set(_bw_key, self._bw_mode_check.isChecked())
        # Its Raw photos paths (Preferences > Paths): while they are shown,
        # which after unticking is until the restart (4.3.108 review)
        if self._camera_beta_parts_shown():
            s.set("raw_libraw_path", self._raw_libraw_edit.text().strip())
            s.set("dng_converter_path", self._dng_converter_edit.text().strip())
            s.set("raw_reader_route", self._raw_route_combo.currentData())
        s.set("i1pro2_lights_beta", self._i1pro2_lights_check.isChecked())
        s.set("ruler_check_beta", self._ruler_check_check.isChecked())
        s.set("margin_tolerance_beta",
              self._margin_tolerance_check.isChecked())
        s.set("i1pro3_conditions_beta",
              bool(self._i1pro3_conditions_combo.currentData()))
        s.set("i1pro2_dual_scan", str(self._dual_choice_combo.currentData()))
        # the instrument for the dual scan: written only when it was changed
        # here, so a model the instrument reported stays as it reported it
        _kind = str(self._dual_model_combo.currentData() or "")
        if _kind != getattr(self, "_dual_model_loaded", _kind):
            from workflow.dual_scan import instrument_model as _im
            if _kind:
                _im.remember_choice(s, _kind)
            else:
                _im.forget(s)
        s.set("i1pro2_lights_signals",
              bool(self._lights_signals_combo.currentData()))
        s.set("i1pro2_lights_during_reading",
              bool(self._lights_reading_combo.currentData()))
        s.set("i1pro2_red_short_at_once", self._lights_red_check.isChecked())
        from core import i1pro2_lights_quiet as _lq
        s.set("i1pro2_lights_quiet_s", _lq.seconds(self._lights_quiet_spin.value()))
        # 4.3.53: the other waits, the same values as their settings-file keys
        from core import instrument_waits as _iw
        for _w in (_iw.BLUE_QUIET, _iw.BLUE_AFTER, _iw.LAMP_OFF, _iw.I1PRO2_LAMP_OFF):
            s.set(_w.key, _iw.seconds(_w, self._wait_fields[_w.key][1].value()))
        s.set("i1profiler_turned_export", self._i1p_turned_check.isChecked())
        s.set("fd9_support_beta", self._fd9_support_check.isChecked())
        s.set("i1io_support_beta", self._i1io_support_check.isChecked())
        # written only when it differs, so no new key appears unasked
        if getattr(self, "_i1io_log_check", None) is not None and \
                self._i1io_log_check.isChecked() != bool(
                    s.get("i1io_table_extra_logging", True)):
            s.set("i1io_table_extra_logging", self._i1io_log_check.isChecked())
        if getattr(self, "_i1io_cal_combo", None) is not None and \
                self._i1io_cal_combo.currentData() != (str(
                    s.get("i1io_table_calibration_place", "") or "") or "table tile"):
            s.set("i1io_table_calibration_place",
                  self._i1io_cal_combo.currentData())
        if getattr(self, "_i1io_stored_white_check", None) is not None and \
                self._i1io_stored_white_check.isChecked() != bool(
                    s.get("i1io_table_stored_tile_white", True)):
            s.set("i1io_table_stored_tile_white",
                  self._i1io_stored_white_check.isChecked())
        if getattr(self, "_i1io_auto_patch_check", None) is not None and \
                self._i1io_auto_patch_check.isChecked() != bool(
                    s.get("i1io_table_auto_patch_fallback", True)):
            s.set("i1io_table_auto_patch_fallback", self._i1io_auto_patch_check.isChecked())
        if getattr(self, "_i1io_pbp_check", None) is not None and \
                self._i1io_pbp_check.isChecked() != bool(
                    s.get("i1io_table_patch_by_patch", True)):
            s.set("i1io_table_patch_by_patch", self._i1io_pbp_check.isChecked())
        if getattr(self, "_i1io_speed_spin", None) is not None:
            from core.i1io_row_speed import clean as _cf
            _f = _cf(self._i1io_speed_spin.value())
            if abs(_f - _cf(s.get("i1io_table_row_speed_factor", 1.0))) > 1e-9:
                s.set("i1io_table_row_speed_factor", _f)
        s.set("isis_charts_beta", self._isis_charts_check.isChecked())
        # written only when it differs, so no new key appears unasked
        if getattr(self, "_isis_drive_check", None) is not None and \
                self._isis_drive_check.isChecked() != bool(
                    s.get("isis_drive_beta", False)):
            s.set("isis_drive_beta", self._isis_drive_check.isChecked())
        # Written only when it differs from the store, so Preferences closed
        # with OK leaves no new key behind for anyone who never ticks it.
        if self._barbieri_charts_check.isChecked() != bool(
                s.get("barbieri_chart_beta", False)):
            s.set("barbieri_chart_beta",
                  self._barbieri_charts_check.isChecked())
        # Written only when it differs from the store, so Preferences closed
        # with OK leaves no new key behind for anyone who never ticks it.
        if self._page_output_check.isChecked() != bool(
                s.get("page_output_beta", False)):
            s.set("page_output_beta", self._page_output_check.isChecked())
        s.set("fd9_display_rotation",
              int(self._fd9_rotation_combo.currentData() or 0))
        s.set("splash_classic", self._splash_classic_check.isChecked())
        s.set("save_measurement_report", self._save_report_check.isChecked())
        from core.settings import store_compliance_overrides
        buf = getattr(self, "_compliance_buffer", None) or {}
        store_compliance_overrides(s, buf.get("overrides") or {})
        # #182 (Knut, B8-388). An empty currentData is the pulldown's heading
        # row, which is disabled and cannot be the current one; guarded anyway,
        # because a stored empty id would read back as "no type at all".
        # THE TYPE FIRST, THEN THE SET (B8-1072): `AppSettings.set` holds the
        # set to the type already stored, so a set written before its type
        # would be held to the OLD type.
        _tid = str(self._report_type_default_combo.currentData() or "")
        if _tid:
            s.set("report_default_type", _tid)
        # K36-1: an ISO default type keeps an ISO default set
        from workflow.measurement_report import set_held_to_type
        s.set("compliance_default_set", set_held_to_type(
            str(self._report_type_default_combo.currentData() or ""),
            str(buf.get("default_set") or "chromiq_default")))
        if "columns" in buf:
            s.set("compliance_columns_shown", str(buf.get("columns") or ""))
        s.set("report_default_show_details",
              bool(self._report_details_default_check.isChecked()))
        from core.settings import report_title_to_store
        s.set("report_title_profiling", report_title_to_store(
            "report_title_profiling", self._report_title_prof_edit.text()))
        s.set("report_title_verification", report_title_to_store(
            "report_title_verification",
            self._report_title_verify_edit.text()))
        s.set("report_title_calibration", report_title_to_store(
            "report_title_calibration", self._report_title_cal_edit.text()))
        s.set("report_add_profile_name", self._report_add_profile_check.isChecked())
        self._save_misread_table(s)
        s.set("cal_auto_retries", int(self._cal_retries_spin.value()))
        s.set("fast_instrument_connect", self._fast_connect_check.isChecked())
        s.set("misalign_safenet", self._safenet_check.isChecked())
        s.set("measure_progress_bar", self._progress_bar_check.isChecked())
        s.set("use_native_print_dialog",   self._native_print_check.isChecked())
        s.set("pdf_print_fallback",        self._pdf_fallback_check.isChecked())
        s.set("confirm_before_printing",   self._confirm_print_check.isChecked())
        s.set("appearance",                str(self._appearance_combo.currentData()))
        if hasattr(self, "_paper_edge_cb"):
            from ui.tiff_preview import paper_edge_chosen, set_paper_edge_chosen
            if self._paper_edge_cb.isChecked() != paper_edge_chosen():
                set_paper_edge_chosen(self._paper_edge_cb.isChecked())
        s.set("language",                  str(self._language_combo.currentData()))
        s.set("i1pro_default_preset",      str(self._i1pro_preset_combo.currentData()))
        s.set("i1pro_chromiq_clip_style",  self._chromiq_clip_check.isChecked())
        s.set("grey_ramp_reference",       int(self._grey_ref_spin.value()))
        # Scanner-profiling misalignment thresholds (Settings → Scanner, #108).
        s.set("scanner_selfcheck_peak",    float(self._scan_peak_spin.value()))
        s.set("scanner_selfcheck_avg",     float(self._scan_avg_spin.value()))
        s.set("scanner_check_agreement",   float(self._scan_check_spin.value()))
        s.set("scanner_flank_limit",       float(self._scan_flank_spin.value()))
        s.set("scanner_flank_min_boxes",   int(self._scan_flank_min_combo.currentData()))
        s.set("scanner_flank_min_cells",   int(self._scan_flank_cells_combo.currentData()))
        s.set("profile_install_dir",       self._profile_dir_edit.text().strip())
        # Measurement sounds (#131): the user sounds folder + per-event choices.
        if hasattr(self, "_sound_dir_edit"):
            s.set("sound_folder", self._sound_dir_edit.text().strip())
        for _event, _combo in getattr(self, "_sound_combos", {}).items():
            s.set(f"sound_choice_{_event}", _combo.currentData())
        if hasattr(self, "_sound_warmup"):
            s.set("sound_warm_up_device", self._sound_warmup.isChecked())
        # Measurement pace (#131 Phase 2)
        if hasattr(self, "_page_pause_cb"):
            s.set("measure_page_pause", self._page_pause_cb.isChecked())
        if hasattr(self, "_preview_legend_cb"):
            s.set("measure_preview_legend", self._preview_legend_cb.isChecked())
        if hasattr(self, "_button_shortcuts"):
            # stored whether greyed or not: greyed keeps the values
            self._button_shortcuts.save(s)
        if hasattr(self, "_pace_enable"):
            s.set("pace_hint_enabled", self._pace_enable.isChecked())
            # Only the rows that HAVE a rate box. The CR30 is deliberately
            # absent from `_pace_hz`, so its key stops being written here — the
            # one place a stale `pace_sample_hz_cr30` could otherwise be
            # refreshed on every Save. A value already stored by an older build
            # is left where it is rather than migrated away: it is inert (a
            # CR30's min_samples is Off, and `_pace_config` throws the rate away
            # on that branch), and dropping it would mean bumping the settings
            # schema, which re-runs every other migration against stores that
            # have already been through them.
            # A locked row (SpectroScan, CR30) is never written: its boxes can
            # only show a stored value inside their range, so writing them back
            # would clamp a value an older build stored outside it, and turn a
            # stored 0 Hz into the default (review P_review2_beta1).
            for _key, _hz in self._pace_hz.items():
                if _key not in PACE_LOCKED_ROWS:
                    s.set(f"pace_sample_hz_{_key}", float(_hz.value()))
            for _key, _mn in self._pace_min.items():
                if _key not in PACE_LOCKED_ROWS:
                    s.set(f"pace_min_samples_{_key}", int(_mn.value()))
            for _key, _pp in self._pace_patches.items():
                if _key not in PACE_LOCKED_ROWS:
                    s.set(f"pace_estimate_patches_{_key}", int(_pp.value()))
        if hasattr(self, "_pace_marginal_spin"):
            s.set("pace_marginal_percent", int(self._pace_marginal_spin.value()))
        from core.platform_paths import set_icc_install_override
        set_icc_install_override(self._profile_dir_edit.text())
        # Margin inspector: behaviour flags + the per-combo threshold table.
        self._commit_margin_combo()   # flush the currently-shown combo's edits
        s.set("margin_inspector_show",     self._margin_show_check.isChecked())
        s.set("layout_info_show",          self._layout_info_show_check.isChecked())
        s.set("margin_violation_notify",   self._margin_notify_check.isChecked())
        from core.settings import serialize_margin_thresholds
        s.set("margin_thresholds", serialize_margin_thresholds(self._margin_table))
        # Global strip-indicator styling (Knut #93): defaults for new charts.
        self._save_indicator_style()
        # ChromIQ layout engine (issue #93): toggle + file-backed presets.
        s.set("use_chromiq_layout_engine", self._layout_engine_check.isChecked())
        from core.preset_store import save_presets
        save_presets("chart_layout", self._layout_store.as_named_dict())
        log.info("Settings saved")
        self.accept()

    def _browse_argyll(self) -> None:
        d = open_dir_dialog(
            self, tr("Select ArgyllCMS bin directory"),
            start_dir=self._argyll_edit.text() or "/Applications",
        )
        if d:
            self._use_argyll_dir(d)

    def _browse_folder(self) -> None:
        d = open_dir_dialog(
            self, tr("Select output folder"),
            start_dir=self._folder_edit.text() or str(Path.home()),
        )
        if d:
            self._use_output_dir(d)

    def _auto_detect(self) -> None:
        detected = find_argyll_bin_path()
        if detected:
            self._argyll_edit.setText(str(detected))
            _status_ink(self._argyll_status, "ok")
            self._argyll_status.setText(tr("Auto-detected at {detected}").format(detected=detected))
            self._argyll_status.setVisible(True)
        else:
            _status_ink(self._argyll_status, "problem")
            self._argyll_status.setText(
                tr("ArgyllCMS not found in any known location. "
                "Install it or set the path manually.")
            )
            self._argyll_status.setVisible(True)
        log.info("ArgyllCMS auto-detect: %s", detected)

    def _test_argyll(self) -> None:
        from core.resource_path import argyll_binary
        bin_dir = Path(self._argyll_edit.text().strip())
        results = []
        for tool in ("targen", "printtarg", "chartread", "colprof",
                     "profcheck", "printcal", "applycal", "iccgamut", "viewgam"):
            p = bin_dir / argyll_binary(tool)
            if tool == "chartread":
                # chartread probes USB hardware even with -?, causing a hang.
                # Existence + executable check is sufficient here.
                executable = p.exists() and (_sys.platform == "win32" or os.access(str(p), os.X_OK))
                if executable:
                    results.append(f"✓ {tool}")
                else:
                    results.append(tr("✗ {tool} (not found)").format(tool=tool))
                continue
            if p.exists():
                try:
                    subprocess.run(
                        [str(p), "-?"], capture_output=True, timeout=5,
                        stdin=subprocess.DEVNULL,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    )
                    results.append(f"✓ {tool}")
                except Exception:
                    results.append(tr("✗ {tool} (found, but it would not "
                                      "start)").format(tool=tool))
            else:
                results.append(tr("✗ {tool} (not found)").format(tool=tool))
        msg = "  ".join(results)
        all_ok = all(r.startswith("✓") for r in results)
        _status_ink(self._argyll_status, "ok" if all_ok else "hint")
        self._argyll_status.setText(msg)
        self._argyll_status.setVisible(bool(msg))
        log.info("ArgyllCMS test: %s", msg)

    def _open_argyll_download(self) -> None:
        self._argyll_status.setStyleSheet("")
        if _sys.platform == "win32":
            hint = tr("win64 for x64 (Intel or AMD), or arm64 for ARM-based "
                      "devices (Snapdragon)")
        elif _sys.platform == "darwin":
            hint = tr("arm64 for Apple Silicon, osx64 for Intel")
        else:
            hint = tr("the binary tar.bz2 that matches your distribution's "
                      "architecture (x86_64 or aarch64), or install it with your "
                      "package manager (for example sudo apt install argyll)")
        self._argyll_status.setText(
            tr("Opening argyllcms.com — download the latest version ({hint}), then unpack and set the bin path above.").format(hint=hint)
        )
        self._argyll_status.setVisible(True)
        QDesktopServices.openUrl(QUrl(argyll_download_page()))

    def _scrollable(self, inner, parent):
        """Wrap *inner* so long prose scrolls instead of being cut off.

        These windows carry several paragraphs and the longest of them wants
        934 px, while a QDialog is clamped to the available screen. Below that
        height a word-wrapped QLabel is simply TRUNCATED — no scrollbar, no
        ellipsis, no sign that anything is missing. It was measured cutting the
        second paragraph mid-sentence, taking the paragraph that justifies the
        install button with it, on a 1080p laptop at 150%.

        The scroll area is frameless and transparent, so when the content fits
        (the common case) nothing about the window looks different.

        TWO THINGS HERE ARE SCARS. `ContentHeightScrollArea` exists because a
        plain `QScrollArea` reports a height of `24 * fontMetrics().height()`
        whatever it holds, which shrank this window to 480 px on a 1032 px
        screen and put its own primary button below the fold. And the
        horizontal scrollbar is `ScrollBarAsNeeded`, not `AlwaysOff`, because
        `setWidgetResizable(True)` widens the inner label to its minimum size
        hint: one unbroken 80-character run — a folder path the user picked, and
        every real one looks like
        `C:\\Users\\…\\AppData\\Local\\ChromIQ\\drivers\\2026-09-05_00-14-02\\CH341SER`
        —
        widened it past the viewport and CHOPPED EVERY LINE IN THE WINDOW at the
        right edge, with no scrollbar and no ellipsis. Measured `hbar_max = 99`,
        `hbar_visible = False`. That is the very defect this wrapper was added to
        prevent, reintroduced at right angles to it. Wrapped prose never reaches
        the threshold, so the bar stays away in every ordinary case.
        """
        area = ContentHeightScrollArea(parent)
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        area.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        area.viewport().setAutoFillBackground(False)
        inner.setParent(area)
        area.setWidget(inner)
        return area

    def _fit_to_screen(self, dlg) -> None:
        """Open the dialog at the size its content wants, capped by the screen.

        The height has to be asked for at the width the window will actually
        have, or the answer is wrong in both directions: a word-wrapped
        paragraph is taller when narrower, and `dlg.sizeHint()` is computed at
        the layout's own preferred width, not at `minimumWidth()`. So the width
        is settled first, and `heightForWidth()` — which
        `ContentHeightScrollArea` forwards to the real content — answers for
        that width.

        The 90 %-of-screen cap is the ONLY thing that shortens the window. When
        it bites, the scroll area takes over and everything stays reachable;
        when it does not, nothing is hidden at all.
        """
        screen = dlg.screen() or self.screen()
        if screen is None:
            return
        avail = screen.availableGeometry()
        dlg.setMaximumHeight(max(320, int(avail.height() * 0.9)))
        dlg.setMaximumWidth(max(480, int(avail.width() * 0.9)))

        width = max(dlg.sizeHint().width(), dlg.minimumWidth())
        width = min(width, dlg.maximumWidth())

        # Now that the width is known, tell every scroll area what it will get,
        # so its sizeHint can answer for THAT width rather than for the
        # placeholder Qt would otherwise use.
        margins = dlg.layout().contentsMargins() if dlg.layout() else None
        side = (margins.left() + margins.right()) if margins is not None else 0
        for area in dlg.findChildren(ContentHeightScrollArea):
            area.assume_width(width - side)

        wanted = max(dlg.sizeHint().height(), dlg.minimumSizeHint().height())
        dlg.resize(width, min(wanted, dlg.maximumHeight()))

    def _driver_notice(self, title: str, text: str,
                       extra_label: "str | None" = None, *,
                       extra_only_informs: bool = False) -> bool:
        """Show a read-only window, and report whether the extra action was taken.

        ALWAYS shows the window. Returns True only when *extra_label*'s button
        was the one pressed; OK, Esc and the title-bar X all return False.

        BOTH HALVES OF THAT SENTENCE ARE FIXES, and both were shipped broken:

        1. This used to end `return bool(extra_label) and dlg.exec() == ...`.
           Python short-circuits `and`, so with no extra button `dlg.exec()` was
           NEVER CALLED: the dialog was built, laid out, tinted and dropped on
           the floor. Every notice without an extra button was invisible — the
           measurement guard, "it worked", "the install failed", "you cancelled
           at the permission prompt", "the package was rejected", the unknown
           processor, and the WinUSB outcome. A driver install could elevate,
           change the machine and say nothing at all. Whether a window has a
           second button must never decide whether the user sees anything.

        2. `box.accepted` fires for ANY AcceptRole button, and
           `StandardButton.Ok` is AcceptRole — so OK and the extra button did
           the same thing. On the before-UAC consent window that meant the only
           visible dismissing button STARTED AN ELEVATED DRIVER INSTALL, and the
           only way to decline was Esc. On the WinUSB outcome it launched Zadig,
           which OK never did on master. The affirmative button now carries its
           own handler and OK is wired to `reject`, so consent has to be given
           deliberately or not at all.
        """
        from PyQt6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QVBoxLayout
        from ui.widgets import tint_dialog_primary

        dlg = QDialog(self)
        dlg.setWindowTitle(title)
        dlg.setMinimumWidth(560)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(14)
        lbl = QLabel(_let_paths_wrap(text))
        lbl.setWordWrap(True)
        lbl.setTextFormat(Qt.TextFormat.RichText)
        lay.addWidget(self._scrollable(lbl, dlg))

        took_the_action: list = []

        box = QDialogButtonBox()
        if extra_label:
            extra = box.addButton(extra_label,
                                  QDialogButtonBox.ButtonRole.AcceptRole)
            extra.setObjectName("primary")

            def _accept_the_action() -> None:
                took_the_action.append(True)
                dlg.accept()

            extra.clicked.connect(_accept_the_action)
        ok = box.addButton(QDialogButtonBox.StandardButton.Ok)
        if extra_label and not extra_only_informs:
            # AND WHEN THERE IS SOMETHING TO DECLINE, IT SAYS SO. Only the
            # text changes: the button stays `StandardButton.Ok` so it keeps
            # its role, its place in the row and its identity to everything
            # that looks it up. On a window with no offer it keeps saying OK,
            # which is what a notice's button should say. See
            # `_label_not_now()` for why this matters on the consent window.
            ok.setText(_label_not_now())
        # OK DISMISSES. `box.accepted` is deliberately not connected: it fires
        # for Ok too, which is how OK came to mean "yes, install".
        ok.clicked.connect(dlg.reject)
        box.rejected.connect(dlg.reject)
        # AND SO DOES ENTER. The affirmative button is added first, so Qt made
        # it the dialog's default and `Return` — the key most people press to
        # get rid of a window — DOWNLOADED AND INSTALLED AN ELEVATED DRIVER.
        # Measured true in all six theme/language runs of the window whose only
        # purpose is informed consent. The safe button is the default here; the
        # one that changes the machine has to be aimed at. AFTER the box is in
        # the layout: `QPushButton::setDefault` only registers with the dialog
        # once the button's `window()` IS that dialog, and a `QDialogButtonBox`
        # promotes its first AcceptRole button on show unless another already
        # holds default. Called a line earlier this silently did nothing.
        lay.addWidget(box)
        _make_the_safe_button_the_default(dlg, ok)
        tint_dialog_primary(dlg, _DRIVER_ACCENT)
        self._fit_to_screen(dlg)
        dlg.exec()
        return bool(took_the_action)

    # ---- the COM-port half ------------------------------------------------

    def _serial_states(self) -> list:
        """Every CH34x bridge attached right now, or an empty list.

        Imported lazily and defensively: `core.ch34x_driver` is Windows-only in
        what it does, and a machine where the enumeration cannot be performed
        must still get the window, the explanation, and the way in through
        "My instrument is not listed".
        """
        try:
            from core import ch34x_driver
            return list(ch34x_driver.devices())
        except Exception:   # noqa: BLE001 — never let the window fail to open
            log.warning("could not enumerate USB-to-serial bridges", exc_info=True)
            return []

    def _serial_machine_arch(self) -> str:
        """This machine's processor family, or "" when it cannot be told.

        `core.ch34x_driver.machine_arch()` returns "" on 32-bit x86, on an
        architecture it does not know, and off Windows — and "" means REFUSE,
        never guess. On 32-bit the correct INF section really is the bare `NT`
        one that the package gate rejects everywhere else, so there is no honest
        answer to give and no safe install to offer.
        """
        try:
            from core import ch34x_driver
            return ch34x_driver.machine_arch() or ""
        except Exception:   # noqa: BLE001
            return ""

    def _serial_get_driver(self) -> None:
        """Download WCH's package, check it, install it, and prove it bound."""
        from datetime import datetime, timezone
        from ui.raw_read_box import RawReadBox
        from ui.styles import SPEC_GREEN

        arch = self._serial_machine_arch()
        if not arch:
            self._driver_notice(tr("Instrument drivers"),
                                serial_unknown_arch_text())
            return

        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d_%H-%M-%S")
        dest = driver_staging_root() / stamp

        # THE PROMPT IS ANNOUNCED BEFORE IT APPEARS. An unexpected security
        # prompt is the one people cancel, and a cancelled prompt is
        # indistinguishable from a failure — so say what is coming, and say
        # what ChromIQ cannot promise, while there is still nothing to undo.
        if not self._driver_notice(
                tr("Before ChromIQ starts"),
                serial_install_intro_text(str(dest), arch),
                tr("Download and install")):
            return

        try:
            from core import ch34x_driver
        except Exception as exc:   # noqa: BLE001
            log.error("core.ch34x_driver unavailable: %s", exc)
            text, _ = serial_outcome_text(
                stage="download_failed",
                detail=tr("This build of ChromIQ cannot install serial drivers."))
            self._driver_notice(tr("Instrument drivers"), text)
            return

        before = self._serial_states()

        progress = RawReadBox(self, tr("Downloading the driver package…"), SPEC_GREEN,
                              title=tr("Instrument drivers"), stop=tr("Cancel"))
        progress.canceled.connect(progress.hide)      # as before: the window goes, no more
        progress.show()
        QApplication.processEvents()

        def _tick(received: int) -> None:
            progress.setLabelText(
                tr("Downloading the driver package… {kb} kB so far."
                   ).format(kb=received // 1024))
            QApplication.processEvents()

        try:
            got = ch34x_driver.download_package(dest, progress=_tick)
        finally:
            progress.close()

        if not got.ok or got.path is None:
            text, offer_folder = serial_outcome_text(
                stage="download_failed", detail=serial_reason_text(got))
            if self._driver_notice(tr("Instrument drivers"), text,
                                   tr("I already have the folder…")
                                   if offer_folder else None):
                self._serial_from_folder()
            return

        self._serial_check_and_install(Path(got.path), before)

    def _serial_from_folder(self) -> None:
        """The route for a package the user fetched themselves.

        THIS ROUTE ALSO ANNOUNCES THE PROMPT BEFORE IT APPEARS, and did not
        used to: picking a folder ran straight into `pnputil` and Windows'
        permission prompt was the first the user heard of it. Two clicks from
        the helper window, against the rule the download route states in its
        own comment.
        """
        from ui.widgets import open_dir_dialog

        arch = self._serial_machine_arch()
        if not arch:
            self._driver_notice(tr("Instrument drivers"),
                                serial_unknown_arch_text())
            return

        chosen = open_dir_dialog(
            self, tr("Choose the folder that holds the driver files"))
        if not chosen:
            return
        if not self._driver_notice(
                tr("Before ChromIQ starts"),
                serial_folder_install_intro_text(str(chosen), arch),
                tr("Check and install")):
            return
        self._serial_check_and_install(Path(chosen), self._serial_states())

    def _serial_check_and_install(self, folder: Path, before: list) -> None:
        """Inspect a package, install it if it passes, then prove it bound.

        The order matters and is the whole safety story: a package that does not
        declare this machine's processor installs without a complaint and then
        never works, so it is refused BEFORE anything is elevated. And the only
        success test is a COM port that was not there before.

        **THE WINDOW IS CHOSEN FROM `DriverResult.outcome`, NEVER FROM WHAT A
        SENTENCE SAYS.** This used to read
        `"cancelled" if _install_was_cancelled(reason) else "install_failed"`,
        where `_install_was_cancelled` compared the first words of core's
        English prose — so "you pressed No at the Windows prompt" and "the
        install failed" were told apart by a string match that any rewording,
        and any translation, would have broken silently. And 3010 ("accepted,
        restart to finish") arrived as a TRUTHY pair, so it fell through to
        `verify_bound` — which cannot find a port for a driver that is staged
        rather than live — and landed on "everything passed and there is still
        no COM port", with core's restart sentence printed underneath it.
        """
        from core.ch34x_driver import Outcome, Reason
        from core import ch34x_driver

        verdict = ch34x_driver.inspect_package(folder)
        if not verdict.ok or verdict.inf_path is None:
            # ⚠ `PackageVerdict.reason` is the one prose surface still composed
            # in core, and it is therefore still English in a German window.
            # It is a separate ~25-sentence catalogue of its own (every INF
            # gate, plus WinVerifyTrust's seven trust errors) and was left out
            # of this change deliberately rather than half-done. Nothing
            # BRANCHES on it — it is carried as `detail` and quoted — so the
            # fragility this commit removed is gone either way.
            text, offer_folder = serial_outcome_text(
                stage="package_rejected", detail=verdict.reason,
                folder=str(folder))
            if self._driver_notice(tr("Instrument drivers"), text,
                                   tr("Choose a different folder…")
                                   if offer_folder else None):
                self._serial_from_folder()
            return

        done = ch34x_driver.install(verdict.inf_path)

        if done.outcome is Outcome.USER_CANCELLED:
            stage, detail = "cancelled", ""
        elif done.outcome is Outcome.NO_OP:
            stage, detail = "nothing_applied", serial_reason_text(done)
        elif done.outcome in (Outcome.FAILED, Outcome.ACCESS_DENIED):
            stage, detail = "install_failed", serial_reason_text(done)
        else:
            # OK or REBOOT_REQUIRED: something was installed, so the question
            # is now the only one that matters — is there a COM port?
            check = ch34x_driver.verify_bound(before)
            if check.ok:
                text, _ = serial_outcome_text(
                    stage="bound", ports=check.name, folder=str(folder))
                self._driver_notice(tr("Instrument drivers"), text)
                return
            if done.outcome is Outcome.REBOOT_REQUIRED:
                # A restart is the thing that will fix it; no other advice
                # comes first.
                stage, detail = "reboot", ""
            elif check.reason is Reason.STILL_NO_PORT:
                # The hard case this whole feature exists for: installed,
                # checked, accepted — and Windows still has not attached it.
                stage, detail = "not_bound", ""
            else:
                stage, detail = "cannot_tell", serial_reason_text(check)

        text, _ = serial_outcome_text(stage=stage, detail=detail,
                                      folder=str(folder))
        self._driver_notice(tr("Instrument drivers"), text)

    def _install_the_drivers(self, targets: list, install) -> list:
        """Install a driver for each of *targets*, with something on the screen.

        Returns the `InstallAttempt` for each device it got to, in order — which
        is shorter than *targets* when one of them did not land.

        **THE WAIT USED TO HAPPEN ON THIS THREAD WITH NOTHING ON SCREEN.**
        Measured on the bench 2026-09-06 with a real i1Studio,
        `Get-Process ChromIQ` reported `Responding = False` for ~50 s — no
        spinner, no message, no cursor change. The owner's words while it was
        working correctly were *"after confirming the uac nothing seems to
        happen"*, then *"it seems to be hanging"*. Nobody had seen it before
        because every earlier attempt failed in 2-5 s: a WORKING install is the
        slow case, so this only became reachable when the installer started
        working.

        **The window is built on the FIRST TICK, not up front,** and that is
        two decisions in one. An install that ends at the permission prompt
        never waits, so it never gets a progress window flashed at it. And an
        install that does not wait puts no modal on screen at all — which
        matters to the seventeen driving tests next door, because
        `tests/test_usb_driver_dialog.py::ModalDriver` acts on
        `QApplication.activeModalWidget()` and would have run their next step,
        `_ok_button(w).click()`, against a window that has no OK button:
        `AttributeError` inside a QTimer slot, which PyQt6 answers with
        `qFatal()`. That is a dead worker, not a red test.

        **It is application-modal, and that is the answer to "can they start a
        second install?".** Pumping events keeps this window painting, and it
        equally keeps every other window reachable in principle; modality is
        what stops a second `Install Driver`, a closed Preferences, a quit, or a
        measurement being started while an elevated installer runs.

        **The button says `Stop waiting`, not `Cancel`.** Nothing here can abort
        an elevated driver install and nothing here tries. It stops ChromIQ
        watching, and the window that follows says exactly that.
        """
        from core.usb_driver_installer import HALTS_A_MULTI_DEVICE_RUN
        from ui.raw_read_box import RawReadBox
        from ui.styles import SPEC_GREEN

        progress: "RawReadBox | None" = None
        attempts: list = []

        try:
            for device in targets:
                def _still_watching(_secs: float,
                                    _text: str = usb_installing_text(device.name)) -> bool:
                    nonlocal progress
                    try:
                        if progress is None:
                            # the app's own waiting window: the text whole, the bar green
                            progress = RawReadBox(
                                self, _text, SPEC_GREEN,
                                title=tr("Instrument drivers"),
                                stop=_label_stop_waiting())
                            progress.show()
                        elif progress.labelText() != _text:
                            progress.setLabelText(_text)
                        QApplication.processEvents()
                        return not progress.wasCanceled()
                    except RuntimeError:
                        # The window this was parented to has been deleted under
                        # us. Stop watching — and, because the ending that
                        # follows is "ChromIQ cannot tell you", stop claiming to
                        # know anything, rather than dying with a traceback
                        # after an elevated install.
                        return False

                attempts.append(install(device, progress=_still_watching))
                if attempts[-1] in HALTS_A_MULTI_DEVICE_RUN:
                    # AND CARRYING ON IS THE DEFAULT. `all(install_winusb(d) for
                    # d in targets)` was a GENERATOR, so the first falsy answer
                    # ended the iteration and the rest were never attempted —
                    # while the outcome window named them among the instruments
                    # the install "did not take" on. The seven endings that do
                    # stop the run, and why each of them does, are next to the
                    # enum in `core/usb_driver_installer.py`.
                    break
        finally:
            if progress is not None:
                try:
                    progress.close()
                except RuntimeError:
                    # THE SAME DELETED OBJECT THE GUARD ABOVE EXISTS FOR. When
                    # the parent window goes, this window goes with it,
                    # and `close()` on the dead C++ object raises — out of a Qt
                    # slot, which PyQt6 answers with `qFatal()`. So the guard
                    # that stops us dying with a traceback after an elevated
                    # install was undone by its own cleanup: the process died in
                    # the `finally` instead of the `try`. Nothing needs closing
                    # if the window is already gone.
                    pass
        return attempts

    def _what_helps_row(self, parent) -> QHBoxLayout:
        """A row with the one button that opens the guide for Windows on ARM."""
        row = QHBoxLayout()
        row.addStretch()
        help_btn = QPushButton(_label_what_helps(), parent)
        help_btn.clicked.connect(open_windows_on_arm_help)
        row.addWidget(help_btn)
        return row

    def _confirm_possible_isis(self, ids: "list[str]", more_than_one: bool = False) -> bool:
        """The question before an X-Rite device ChromIQ does not know gets the i1iSis's driver
        (`possible_isis_question_text`): True only for "It is my i1iSis"; Cancel (the default)
        and Escape install nothing."""
        from PyQt6.QtWidgets import QMessageBox
        box = QMessageBox(self)
        box.setWindowTitle(tr("Is this your i1iSis?"))
        box.setIcon(QMessageBox.Icon.NoIcon)
        box.setText(possible_isis_question_text(ids, more_than_one))
        box.setStandardButtons(QMessageBox.StandardButton.Ok
                               | QMessageBox.StandardButton.Cancel)
        ok_btn = box.button(QMessageBox.StandardButton.Ok)
        ok_btn.setText(tr("It is my i1iSis"))
        from ui.default_button import mark_destructive
        mark_destructive(ok_btn)
        box.button(QMessageBox.StandardButton.Cancel).setText(tr("Cancel"))
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        box.setEscapeButton(QMessageBox.StandardButton.Cancel)
        from ui.widgets import keep_message_box_inside_the_work_area
        keep_message_box_inside_the_work_area(box, widen_when_it_fits=False)
        return box.exec() == QMessageBox.StandardButton.Ok

    def _show_usb_installer(self) -> None:
        if _sys.platform != "win32":
            return
        # THE ONLY THING BLOCKED IS THE DRIVER HELPER. Preferences itself stays
        # open during a measurement, and that is deliberate policy
        # (ui/main_window.py:1150-1155) which this does not overturn. But
        # installing a driver restarts the connection Windows holds to the
        # instrument, and the open COM handle goes with it — so this one window
        # can end a measurement, and it is the only one here that can.
        holder = measurement_in_progress(self)
        if holder is not None:
            # The lease's IDENTIFIER, which is what belongs in a log: it is
            # English, it is stable, and it is not whatever the user's language
            # happens to render it as.
            log.info("driver helper refused: the instrument is in use by %s",
                     holder)
            self._driver_notice(tr("Instrument drivers"),
                                measurement_block_text(holder))
            return
        from PyQt6.QtWidgets import (
            QDialog, QDialogButtonBox, QGroupBox, QHBoxLayout, QLabel, QVBoxLayout,
            QWidget,
        )
        from core.usb_driver_installer import (
            ISIS_CHOICE_WORDS, TABLE_CHOICE_WORDS, ExplicitIsisChoice, ExplicitTableChoice,
            InstallAttempt, enumerate_connected, install_winusb, isis_device_for, launch_zadig,
            driver_refusal_expected, table_device_for, table_driver_can_help, unbound_targets,
            signed_way_possible,
        )
        # THE i1iO TABLE, LISTED LIKE AN INSTRUMENT (owner's ruling, 2026-11-18), only with
        # the Beta "X-Rite i1iO support" on: Beta off, this window is exactly as before.
        from workflow.i1io.support import i1io_enabled as _i1io_on
        _with_table = bool(_i1io_on())
        _table_can_help = table_driver_can_help() if _with_table else False
        # THE i1iSis THE SAME WAY (2026-12-05), only with the sub-option "Measure with the i1iSis
        # from ChromIQ (first try)" on: off, this window is exactly as before. It is opened
        # through libusb0 as the table is, so the table's x64-on-ARM rule holds for it too.
        try:
            from workflow.isis.drive.support import drive_enabled as _isis_drive_on
            _with_isis = bool(_isis_drive_on(self._settings))
        except Exception:      # noqa: BLE001 - cannot tell: off, the window as before
            _with_isis = False
        _isis_can_help = (_table_can_help if _with_table else table_driver_can_help()) \
            if _with_isis else False
        from core.resource_path import resource_path as _rp
        from ui.widgets import tint_dialog_primary

        _wdi_available = _rp("assets/wdi_simple.exe").exists()

        _REFRESH = 2       # custom dlg.done() codes, distinct from
        _WINUSB = 3        # Accepted(1) / Rejected(0)
        _SERIAL_GET = 4
        _SERIAL_FOLDER = 5
        _SERIAL_NOT_LISTED = 6
        _WINUSB_CERT = 7
        _TABLE = 8         # the i1iO table's own install button (review 446, W-S1)
        _ISIS = 9          # the i1iSis's own install button (2026-12-05)

        offer_anyway = False

        while True:
            # enumerate_connected() returns what is ATTACHED, not what the
            # registry remembers — it filters against cfgmgr32's PRESENT list
            # itself, so this window names no hardware the user does not own.
            # Beta off: the very call this window always made
            # Beta off: the very call this window always made (no keyword at all)
            _kw = {}
            if _with_table:
                _kw["include_table"] = True
            if _with_isis:
                _kw["include_isis"] = True
            devices = enumerate_connected(**_kw)
            # Issue 226: the bound driver and its libusb0.sys version, into the app log.
            try:
                from core.usb_driver_report import log_usb_drivers
                log_usb_drivers("Instrument drivers window")
            except Exception:      # noqa: BLE001 - a log line never blocks the window
                pass
            # a Windows for ARM computer: the table cannot be driven there, so it is not
            # offered an install that cannot help (said in one sentence instead)
            tables_not_offered = [] if _table_can_help or not _with_table else \
                [d for d in devices if _is_the_table(d)]
            # THE TABLE IS A CHOICE OF ITS OWN (review 446, W-S1): it gets its own section and
            # its own button, and `devices` (the instruments' half, its text, its button and its
            # install) never holds it. Beta off, nothing here is ever the table, so `devices` is
            # exactly what the window always had.
            table_devices = [] if tables_not_offered or not _with_table else \
                [d for d in devices if _is_the_table(d)]
            if _with_table:
                devices = [d for d in devices if not _is_the_table(d)]
            # the i1iSis: its own section and button, as the table (never in `devices`)
            # only a KNOWN i1iSis is named "The i1iSis" there (safety review S3); a possible
            # one gets no offer on x64-on-ARM either, and is simply left out
            from core.usb_driver_installer import is_isis as _known_isis
            isis_not_offered = [] if _isis_can_help or not _with_isis else \
                [d for d in devices if _known_isis(d.vid, d.pid)]
            isis_devices = [] if isis_not_offered or not _with_isis else \
                [d for d in devices if _is_the_isis(d)]
            if _with_isis:
                devices = [d for d in devices if not _is_the_isis(d)]
            needs_install = [d for d in devices if not d.has_winusb]
            states = self._serial_states()

            dlg = QDialog(self)
            dlg.setWindowTitle(tr("Instrument drivers"))
            dlg.setMinimumWidth(620)
            layout = QVBoxLayout(dlg)
            layout.setSpacing(14)
            layout.setContentsMargins(24, 20, 24, 20)

            # The two sections go inside a scroll area and the buttons stay
            # outside it, so a window taller than the screen scrolls rather
            # than hiding its own text — and `Check again` / `Close` are always
            # reachable. Both sections populated wants 934 px; a 1080p laptop
            # at 150% has about 672 px to give.
            body = QWidget()
            body_lay = QVBoxLayout(body)
            body_lay.setSpacing(14)
            body_lay.setContentsMargins(0, 0, 0, 0)

            # --- Windows on ARM: said before any install button (4.3.138) ----
            # "" on every other computer and with test mode on, and nothing is built then.
            # Only while a driver is MISSING: somebody whose driver works must not read
            # that Windows will refuse it (each section says it is installed instead).
            # 4.3.144: on Windows 11 on ARM the driver signed by Microsoft goes first, and then
            # there is nothing to warn about. `ways` is None on every other computer.
            ways = _SignedWays((*devices, *table_devices, *isis_devices)) \
                if signed_way_possible() else None
            refusal = "" if ways else driver_refusal_expected()
            arm_notice = windows_on_arm_notice_text(refusal) \
                if any(not d.has_winusb
                       for d in (*devices, *table_devices, *isis_devices)) else ""
            if arm_notice:
                arm_grp = QGroupBox(tr("Windows on ARM"), dlg)
                arm_lay = QVBoxLayout(arm_grp)
                arm_lay.setSpacing(12)
                arm_msg = QLabel(arm_notice, arm_grp)
                arm_msg.setWordWrap(True)
                arm_msg.setTextFormat(Qt.TextFormat.RichText)
                arm_lay.addWidget(arm_msg)
                arm_lay.addLayout(self._what_helps_row(arm_grp))
                body_lay.addWidget(arm_grp)

            # --- the WinUSB half, word for word as it always was ------------
            usb_grp = QGroupBox(
                tr("Instruments that ArgyllCMS reads over USB"), dlg)
            usb_lay = QVBoxLayout(usb_grp)
            usb_lay.setSpacing(12)
            signed_part = ways.section(devices) if ways and devices else None
            msg_text, btn_label = usb_installer_text(devices, _wdi_available, refusal,
                                                     signed_part)
            msg = QLabel(msg_text, usb_grp)
            msg.setWordWrap(True)
            msg.setTextFormat(Qt.TextFormat.RichText)
            usb_lay.addWidget(msg)
            if btn_label is not None:
                row = QHBoxLayout()
                row.addStretch()
                # The certificate disclosure's second half, beside the button
                # whose paragraph promises it. Secondary first, primary last —
                # the same order the COM-port half below uses, so the two rows
                # do not read as two conventions.
                if signed_part is None \
                        and usb_shows_certificate_details(devices, _wdi_available):
                    cert_btn = QPushButton(_label_what_this_changes(), usb_grp)
                    cert_btn.clicked.connect(
                        lambda _c=False, d=dlg: d.done(_WINUSB_CERT))
                    row.addWidget(cert_btn)
                install_btn = QPushButton(btn_label, usb_grp)
                install_btn.setObjectName("primary")
                install_btn.clicked.connect(
                    lambda _c=False, d=dlg: d.done(_WINUSB))
                row.addWidget(install_btn)
                usb_lay.addLayout(row)
            if ways and ways.needs_help(devices):
                usb_lay.addLayout(self._what_helps_row(usb_grp))
            body_lay.addWidget(usb_grp)

            # --- the i1iO table, its own section (the Beta on, review 446) ----
            if table_devices or tables_not_offered:
                table_grp = QGroupBox(tr("The i1iO table (beta)"), dlg)
                table_lay = QVBoxLayout(table_grp)
                table_lay.setSpacing(12)
                table_btn_label = usb_table_button_label(table_devices, _wdi_available)
                # Windows on ARM: its own paragraphs; no button where nothing can be installed
                table_signed = ways.section(table_devices, table_btn_label) \
                    if ways and table_devices else None
                if table_signed is not None:
                    table_btn_label = table_signed[1]
                table_msg = QLabel(usb_table_text(
                    table_devices, tables_not_offered, button=table_btn_label,
                    with_certificate_line=not devices and table_signed is None,
                    nothing_to_install=table_signed is not None and table_btn_label is None,
                    ), table_grp)
                if table_signed is not None:
                    table_msg.setText(table_msg.text() + "<br><br>" + table_signed[0])
                if refusal and table_devices and all(d.has_winusb for d in table_devices):
                    table_msg.setText(table_msg.text() + "<br><br>" + usb_installed_on_arm_text())
                table_msg.setWordWrap(True)
                table_msg.setTextFormat(Qt.TextFormat.RichText)
                table_lay.addWidget(table_msg)
                if table_btn_label is not None:
                    row = QHBoxLayout()
                    row.addStretch()
                    if not devices and table_signed is None \
                            and usb_shows_certificate_details(table_devices, _wdi_available):
                        # no instrument section carries the disclosure's button: this one does
                        cert_btn = QPushButton(_label_what_this_changes(), table_grp)
                        cert_btn.clicked.connect(
                            lambda _c=False, d=dlg: d.done(_WINUSB_CERT))
                        row.addWidget(cert_btn)
                    table_btn = QPushButton(table_btn_label, table_grp)
                    table_btn.setObjectName("primary")
                    table_btn.clicked.connect(
                        lambda _c=False, d=dlg: d.done(_TABLE))
                    row.addWidget(table_btn)
                    table_lay.addLayout(row)
                if ways and ways.needs_help(table_devices):
                    table_lay.addLayout(self._what_helps_row(table_grp))
                body_lay.addWidget(table_grp)

            # --- the i1iSis, its own section (the drive sub-option on, 2026-12-05) ----
            if isis_devices or isis_not_offered:
                isis_grp = QGroupBox(tr("The i1iSis (beta)"), dlg)
                isis_lay = QVBoxLayout(isis_grp)
                isis_lay.setSpacing(12)
                isis_btn_label = usb_isis_button_label(isis_devices, _wdi_available)
                # Windows on ARM: its own paragraphs; no button where nothing can be installed
                isis_signed = ways.section(isis_devices, isis_btn_label) \
                    if ways and isis_devices else None
                if isis_signed is not None:
                    isis_btn_label = isis_signed[1]
                # the certificate disclosure only when no section above carries it
                _first_install_section = not devices and not table_devices
                isis_msg = QLabel(usb_isis_text(
                    isis_devices, isis_not_offered, button=isis_btn_label,
                    with_certificate_line=_first_install_section and isis_signed is None,
                    nothing_to_install=isis_signed is not None and isis_btn_label is None,
                    ), isis_grp)
                if isis_signed is not None:
                    isis_msg.setText(isis_msg.text() + "<br><br>" + isis_signed[0])
                if refusal and isis_devices and all(d.has_winusb for d in isis_devices):
                    isis_msg.setText(isis_msg.text() + "<br><br>" + usb_installed_on_arm_text())
                isis_msg.setWordWrap(True)
                isis_msg.setTextFormat(Qt.TextFormat.RichText)
                isis_lay.addWidget(isis_msg)
                if isis_btn_label is not None:
                    row = QHBoxLayout()
                    row.addStretch()
                    if _first_install_section and isis_signed is None \
                            and usb_shows_certificate_details(isis_devices, _wdi_available):
                        cert_btn = QPushButton(_label_what_this_changes(), isis_grp)
                        cert_btn.clicked.connect(
                            lambda _c=False, d=dlg: d.done(_WINUSB_CERT))
                        row.addWidget(cert_btn)
                    isis_btn = QPushButton(isis_btn_label, isis_grp)
                    isis_btn.setObjectName("primary")
                    isis_btn.clicked.connect(
                        lambda _c=False, d=dlg: d.done(_ISIS))
                    row.addWidget(isis_btn)
                    isis_lay.addLayout(row)
                if ways and ways.needs_help(isis_devices):
                    isis_lay.addLayout(self._what_helps_row(isis_grp))
                body_lay.addWidget(isis_grp)

            # --- the COM-port half ------------------------------------------
            serial_grp = QGroupBox(
                tr("Instruments that are read through a COM port"), dlg)
            serial_lay = QVBoxLayout(serial_grp)
            serial_lay.setSpacing(12)
            serial_text, primary_label, secondary_label = serial_section_text(
                states, offer_anyway=offer_anyway)
            serial_msg = QLabel(serial_text, serial_grp)
            serial_msg.setWordWrap(True)
            serial_msg.setTextFormat(Qt.TextFormat.RichText)
            serial_lay.addWidget(serial_msg)
            if primary_label or secondary_label:
                row = QHBoxLayout()
                row.addStretch()
                if secondary_label:
                    sec = QPushButton(secondary_label, serial_grp)
                    code = (_SERIAL_FOLDER if primary_label
                            else _SERIAL_NOT_LISTED)
                    sec.clicked.connect(
                        lambda _c=False, d=dlg, k=code: d.done(k))
                    row.addWidget(sec)
                if primary_label:
                    pri = QPushButton(primary_label, serial_grp)
                    pri.setObjectName("primary")
                    pri.clicked.connect(
                        lambda _c=False, d=dlg: d.done(_SERIAL_GET))
                    row.addWidget(pri)
                serial_lay.addLayout(row)
            body_lay.addWidget(serial_grp)
            body_lay.addStretch()
            layout.addWidget(self._scrollable(body, dlg))

            btn_box = QDialogButtonBox()
            refresh_btn = btn_box.addButton(tr("Check again"),
                                            QDialogButtonBox.ButtonRole.ResetRole)
            refresh_btn.clicked.connect(lambda checked=False, d=dlg: d.done(_REFRESH))
            close_btn = btn_box.addButton(QDialogButtonBox.StandardButton.Close)
            btn_box.rejected.connect(dlg.reject)
            layout.addWidget(btn_box)
            # Enter closes. It used to press `Open Zadig` / `Install Driver` /
            # `Get the driver…`, whichever happened to be built first.
            _make_the_safe_button_the_default(dlg, close_btn)
            tint_dialog_primary(dlg, _DRIVER_ACCENT)
            self._fit_to_screen(dlg)

            result = dlg.exec()

            if result == _REFRESH:
                continue   # rebuild with fresh device state

            if result == _WINUSB_CERT:
                # Read-only, and it comes straight back to the window it was
                # opened from — reading what the install changes must not cost
                # the user their place in the repair.
                self._driver_notice(
                    tr("What installing the driver changes"),
                    usb_certificate_details_text())
                continue

            if result == _SERIAL_NOT_LISTED:
                offer_anyway = True
                continue

            if result == _SERIAL_GET:
                self._serial_get_driver()
                continue

            if result == _SERIAL_FOLDER:
                self._serial_from_folder()
                continue

            if result == _TABLE and table_devices:
                # THE PERSON'S CHOICE FOR THE TABLE, ATTACHED HERE AND NOWHERE ELSE: the table's
                # own button was pressed. Only the table is a target, and it is built from the
                # listed table's own id. Without the choice `install_winusb` refuses the table.
                targets = [table_device_for(ExplicitTableChoice(TABLE_CHOICE_WORDS), d)
                           for d in table_devices]
                driver_was_missing = any(not d.has_winusb for d in table_devices)
            elif result == _ISIS and isis_devices:
                # THE PERSON'S CHOICE FOR THE i1iSis, attached here and nowhere else (its own
                # button was pressed); only the listed i1iSis is a target. Without the choice
                # `install_winusb` refuses it.
                chosen = [d for d in isis_devices if not getattr(d, "unknown_model", False)]
                unknown = [d for d in isis_devices if getattr(d, "unknown_model", False)]
                confirmed_unknown = []
                if unknown:
                    # REVIEW OF 4.3.93, M2: an X-Rite device ChromIQ does not know is a target
                    # only after the person confirmed it is their i1iSis; its ids are logged.
                    # SAFETY REVIEW B1: asked ONCE PER DEVICE, so one answer never covers another
                    log.info("Instrument drivers: listed as possibly an i1iSis (X-Rite, not "
                             "known): %s", ", ".join(f"{d.vid}:{d.pid}" for d in unknown))
                    for d in unknown:
                        one = f"{d.vid}:{d.pid}"
                        ok = self._confirm_possible_isis([one],
                                                         more_than_one=len(unknown) > 1)
                        log.info("Instrument drivers: the person %s that %s is their i1iSis",
                                 "confirmed" if ok else "did not confirm", one)
                        if ok:
                            confirmed_unknown.append(d)
                chosen += confirmed_unknown
                if not chosen:
                    continue    # nothing confirmed: back to the window, nothing installed
                targets = [isis_device_for(
                    ExplicitIsisChoice(ISIS_CHOICE_WORDS,
                                       model_confirmed=any(d is c for c in confirmed_unknown)),
                    d) for d in chosen]
                driver_was_missing = any(not d.has_winusb for d in chosen)
            elif result != _WINUSB or not devices:
                break   # Close button, or nothing to act on
            else:
                # ---- run installation ----
                # "Reinstall Driver" (no device needs install) repairs every detected
                # device; otherwise only the ones missing a driver are targeted.
                targets = needs_install or devices
                driver_was_missing = bool(needs_install)
            if ways:
                # never one for which the window has just said that nothing is changed
                targets = [d for d in targets if ways.can_install(d)]
                if not targets:
                    continue
            if _wdi_available or ways:
                attempts = self._install_the_drivers(targets, install_winusb)
                # WHAT WAS NEVER TRIED IS NOT WHAT FAILED. The loop stops after
                # seven of the ten endings (see `HALTS_A_MULTI_DEVICE_RUN`), so
                # on a two-instrument machine the tail of `targets` can be
                # untouched — and the old `all(...)` GENERATOR did this silently
                # for every falsy answer, then let the window name those
                # instruments among the ones the install "did not take" on.
                attempted = targets[:len(attempts)]
                not_attempted = targets[len(attempts):]
                stopped_watching = any(a is InstallAttempt.STILL_RUNNING
                                       for a in attempts)
                refused = any(a is InstallAttempt.REFUSED_BY_WINDOWS
                              for a in attempts)
                # the endings only the signed driver has; the last one says the most
                signed_said = next((s for a in reversed(attempts)
                                    if (s := usb_signed_outcome_text(a))), "")
                # the first prompt was declined, so nothing ran at all
                cancelled = bool((refusal or ways) and attempts and
                                 attempts[0] is InstallAttempt.CANCELLED_AT_PROMPT)
                # a No that came later, with no other fault before it
                midway = bool(
                    (refusal or ways) and attempts and not cancelled
                    and attempts[-1] in (InstallAttempt.CANCELLED_AT_PROMPT,
                                         InstallAttempt.CANCELLED_IN_WINDOWS)
                    and all(a is InstallAttempt.INSTALLED for a in attempts[:-1]))
                # `len(attempts) == len(targets)` is not redundant with the
                # `all(...)`: an empty list makes `all` True and would claim a
                # success nobody attempted.
                ran_ok = (not stopped_watching
                          and len(attempts) == len(targets)
                          and all(a is InstallAttempt.INSTALLED
                                  for a in attempts))
                # wdi-simple can report success (exit 0) without actually binding
                # the driver to the live device — a stale ghost instance from a
                # previous USB port can misdirect it. Verify by re-enumerating
                # before claiming success, and fall back to Zadig if it didn't bind.
                #
                # unbound_targets() re-enumerates through enumerate_connected(),
                # which is now presence-filtered at instance level, so a ghost
                # can neither be reported as "the install did not bind" nor lend
                # its stale driver to a device that did not bind at all.
                #
                # BUT IT IS NOT ASKED WHILE AN INSTALL IS STILL RUNNING. It
                # samples the registry AND cfgmgr32's PRESENT list — exactly the
                # device stack wdi-simple is re-enumerating — and mid-install it
                # can be wrong in either direction: an instance that is
                # transiently absent is dropped by the presence guard and the
                # device reads as bound, while an instance whose id has just
                # changed sends that same guard to its "fall back to every
                # remembered instance" branch, which re-admits the ghosts this
                # function exists to see past.
                #
                # AND IT IS ASKED ONLY ABOUT THE INSTRUMENTS THAT WERE
                # ATTEMPTED. It answers "is this device driven?", which for one
                # ChromIQ never elevated for is a fact about the machine and not
                # a verdict on an install — and the sentence it feeds reads
                # "Windows reported the install finished, but the driver still
                # isn't bound to {names}", which would then be false twice over.
                still_unbound = [] if stopped_watching \
                    else unbound_targets(attempted)
                outcome_text, offer_zadig = usb_install_outcome(
                    wdi_available=True,
                    ran_ok=ran_ok,
                    stopped_watching=stopped_watching,
                    still_unbound_names=[d.name for d in still_unbound],
                    not_attempted_names=[d.name for d in not_attempted],
                    refused_by_windows=refused,
                    cancelled_on_arm=cancelled,
                    cancelled_midway=midway,
                    zadig_status=None,
                    # `needs_install` is the list read BEFORE the button was
                    # pressed, so it is the only thing that can tell a repair
                    # apart from an install. Empty means the user pressed
                    # `Reinstall Driver` on hardware that already worked, and
                    # the outcome window must not call that a success.
                    driver_was_missing=driver_was_missing,
                    target_names=[d.name for d in targets],
                )
                if signed_said and not stopped_watching:
                    # no Zadig: Windows on ARM would refuse what it installs
                    if self._driver_notice(tr("Driver Installation"), signed_said,
                                           _label_what_helps(), extra_only_informs=True):
                        open_windows_on_arm_help()
                    break
                if ways and not any(ways.old(d) for d in targets):
                    offer_zadig = False
                    if still_unbound and ran_ok:
                        outcome_text = usb_signed_outcome_text(
                            InstallAttempt.SIGNED_NOT_RESTORED)
            else:
                outcome_text, offer_zadig = usb_install_outcome(
                    wdi_available=False, ran_ok=False, still_unbound_names=[],
                    stopped_watching=False,
                    zadig_status=launch_zadig(),
                    driver_was_missing=driver_was_missing,
                    target_names=[d.name for d in targets],
                )

            if _wdi_available and refused and not stopped_watching:
                if self._driver_notice(tr("Driver Installation"), outcome_text,
                                       _label_what_helps(), extra_only_informs=True):
                    open_windows_on_arm_help()
                break

            if self._driver_notice(tr("Driver Installation"), outcome_text,
                                   tr("Try Zadig") if offer_zadig else None):
                launch_zadig()
            break

    def _open_report_limits(self) -> None:
        """#182: the limits table, editing this dialog's buffer (written on
        Save, dropped on Cancel)."""
        from ui.dialogs.thresholds_dialog import ThresholdsDialog
        buf = getattr(self, "_compliance_buffer", None)
        if buf is None:
            from core.settings import compliance_overrides_of
            buf = self._compliance_buffer = {
                "overrides": compliance_overrides_of(self._settings),
                "default_set": str(self._settings.get("compliance_default_set",
                                                      "chromiq_default")),
            }
        dlg = ThresholdsDialog(
            self._settings, self, buffer=buf,
            # K36-1: "Default for new reports" pairs with the default type
            default_type=str(self._report_type_default_combo.currentData()
                             or ""))
        dlg.exec()
        dlg.deleteLater()

    def _on_default_type_chosen(self, index: int) -> None:
        """K36-1: an ISO report type chosen as the default makes its
        standard's set the default limit set (buffered, written on Save),
        unless the default set is already one of the four ISO sets."""
        from workflow.measurement_report import REPORT_TYPE_ISO_SET
        tid = str(self._report_type_default_combo.itemData(index) or "")
        was = str(getattr(self, "_default_type_last", "") or "")
        self._default_type_last = tid
        buf = getattr(self, "_compliance_buffer", None)
        if buf is None:
            from core.settings import compliance_overrides_of
            buf = self._compliance_buffer = {
                "overrides": compliance_overrides_of(self._settings),
                "default_set": str(self._settings.get(
                    "compliance_default_set", "chromiq_default")),
            }
        sid = REPORT_TYPE_ISO_SET.get(tid)
        # **A STEP IS NOT A CHOICE (challenge 4 of beta 42, B8-1073).**
        # `activated` fires for every wheel notch and arrow key, so walking
        # the pulldown past an ISO type replaced the default set and left it
        # replaced on a non-ISO type. The set an ISO type moves is remembered
        # (Basti's option a) and put back when the type leaves the ISO types.
        # While an ISO type is chosen only ISO sets can be chosen, so the
        # remembered set is the last one chosen beside a non-ISO type.
        # AN ALLOWED SET IS KEPT (Knut, #182 5822758830, answer 4): one of
        # the four ISO sets stays, the other standard's included; any other
        # set moves to the type's own ISO 12647 set, and only that is
        # remembered.
        # K7 (Knut, #182 6154440320, 4.3.5 beta 4): the type's own
        # standard's set, unless the default set already is that standard's
        # (read-only or Custom); the other standard's no longer stays.
        if sid:
            from workflow.measurement_report import set_on_choosing_type
            _now = str(buf.get("default_set") or "")
            if set_on_choosing_type(tid, _now) != _now:
                if was not in REPORT_TYPE_ISO_SET \
                        and getattr(self, "_set_before_iso_type",
                                    None) is None:
                    self._set_before_iso_type = _now
                buf["default_set"] = sid
            return
        back = getattr(self, "_set_before_iso_type", None)
        if was in REPORT_TYPE_ISO_SET and back:
            buf["default_set"] = back
        self._set_before_iso_type = None

    def _restore_defaults(self) -> None:
        self._settings.reset_to_defaults()
        self._load_settings()
        # The log panels are sized from a setting that has just been reset, and
        # they are showing whatever the user dragged them to — so they have to
        # be told, or the reset would change the value and leave the screen as
        # it was (Basti: "resetting to factory defaults should restore it").
        from ui.widgets import refresh_log_panes_from_settings
        refresh_log_panes_from_settings()
        log.info("Factory defaults restored")

    def _check_for_updates(self) -> None:
        self._update_btn.setEnabled(False)
        self._update_btn.setText(tr("Checking…"))
        self._update_status.setText("")

        self._update_checker = UpdateChecker(self)
        self._update_checker.update_available.connect(self._on_update_available)
        self._update_checker.up_to_date.connect(self._on_up_to_date)
        self._update_checker.check_failed.connect(self._on_update_failed)
        self._update_checker.rate_limited.connect(self._on_update_rate_limited)
        self._update_checker.check_async()

    def _on_update_available(self, latest: str) -> None:
        self._update_btn.setEnabled(True)
        self._update_btn.setText(tr("Check for Updates"))
        _status_ink(self._update_status, "hint", " font-size: 11px;")
        self._update_status.setText(
            colour_links(tr("{latest} available — <a href=\"{_RELEASES_PAGE}\">open GitHub Releases</a>").format(latest=latest, _RELEASES_PAGE=_RELEASES_PAGE),
                         SPEC_MAGENTA)
        )
        self._update_status.setOpenExternalLinks(True)

    def _on_up_to_date(self) -> None:
        self._update_btn.setEnabled(True)
        self._update_btn.setText(tr("Check for Updates"))
        _status_ink(self._update_status, "ok", " font-size: 11px;")
        self._update_status.setText(tr("You're up to date."))

    def _on_update_rate_limited(self, reset: int) -> None:
        """Nothing is broken: this address has used its hour of free checks.

        GitHub answers 60 checks an hour to a caller with no account, counted
        against the INTERNET CONNECTION rather than the person, so an office or
        a shared mobile network can spend it between them. The old text was
        "Check failed: GitHub answered 403.", which names a number a user
        cannot act on and calls a wait a failure.
        """
        self._update_btn.setEnabled(True)
        self._update_btn.setText(tr("Check for Updates"))
        _status_ink(self._update_status, "hint", " font-size: 11px;")
        when = ""
        if reset:
            from PyQt6.QtCore import QDateTime, QLocale
            moment = QDateTime.fromSecsSinceEpoch(int(reset)).toLocalTime()
            when = QLocale().toString(moment.time(), QLocale.FormatType.ShortFormat)
        if when:
            text = tr(
                "GitHub answers only so many update checks an hour from one "
                "internet connection, and this connection has used them up. "
                "It can be asked again from about {time}. Until then you can "
                "<a href=\"{url}\">open GitHub Releases</a> to see what is there."
            ).format(time=when, url=_RELEASES_PAGE)
        else:
            text = tr(
                "GitHub answers only so many update checks an hour from one "
                "internet connection, and this connection has used them up. "
                "Please try again later, or "
                "<a href=\"{url}\">open GitHub Releases</a> to see what is there."
            ).format(url=_RELEASES_PAGE)
        self._update_status.setText(colour_links(text, SPEC_MAGENTA))
        self._update_status.setOpenExternalLinks(True)

    def _on_update_failed(self, reason: str) -> None:
        self._update_btn.setEnabled(True)
        self._update_btn.setText(tr("Check for Updates"))
        # grey, no status colour: mostly there is just no internet
        _ink(self._update_status, "#888888", " font-size: 11px;")
        self._update_status.setText(tr("Check failed: {reason}").format(reason=reason))


def page_pause_help() -> str:
    """The ⓘ of Preferences ▸ Measurement ▸ "Pause after each page so I can
    check it" (jctay, forum 149802; Basti 2026-10-23). Says exactly when it
    pauses, and when it does not."""
    return tr(
        "Stops the measurement after the last strip of each page, so you can "
        "look over that page before you put the next one under the "
        "instrument. It also stops after the very last strip of the chart, "
        "so a chart of one page gets this pause too.\n\n"
        "WHEN IT STOPS\n"
        "After a strip has been read, whenever the next strip to read is on "
        "another page, and after the last strip of the chart (or the strip "
        "that completes it). A question ChromIQ asks about the strip you have "
        "just read always comes first. While ChromIQ waits, nothing is read: "
        "the instrument is not ready for the next strip, and the chart "
        "preview still shows the page you have just read, with a red outline "
        "on any patch whose reading looks wrong.\n\n"
        "WHAT YOU CAN DO THERE\n"
        "Read any strip of that page again: click it in the preview. ChromIQ "
        "then stops again after it. When the page looks right, put the next "
        "page under the instrument and press Return or the space bar. With an "
        "i1Pro, i1Pro 2, i1Pro 3 or ColorMunki you can instead press the "
        "button on the instrument once. That press only continues, it never "
        "starts reading a strip, so the next strip is read with the next "
        "press, as always. Stop works as it always does.\n\n"
        "WHERE IT SAYS SO\n"
        "The box on the left of the Measure tab says which page is done, "
        "what to do now, and which strips are worth a second look. It has "
        "its own Continue and Re-read buttons, and it stays until you go "
        "on.\n\n"
        "WHEN IT DOES NOT STOP\n"
        "Patch-by-patch reading, guided re-measurement, instruments that "
        "read a whole sheet at once, and measuring with ArgyllCMS chartread "
        "instead of the ChromIQ chart-reading engine.\n\n"
        "**Default:** off.")


def preview_legend_help() -> str:
    """The ⓘ of Preferences ▸ Measurement ▸ "Show the “expected · measured”
    label above the chart preview" (Basti, 2026-10-23)."""
    return tr(
        "While you measure, and when you look at a measurement afterwards, "
        "the chart preview on the Measure tab draws each patch you have read "
        "split in two: the top-left half (◤) in the colour "
        "the patch should have, the bottom-right half (◢) in the colour the "
        "instrument measured. A small label above the preview, on the right, "
        "explains this: “◤ expected ◢ measured”. If you choose to see only the expected or only the "
        "measured colours, the label says that instead.\n\n"
        "WHAT THIS OPTION CHANGES\n"
        "Only whether that label is shown. The change is visible at "
        "once, also in the middle of a measurement.\n\n"
        "WHAT IT DOES NOT CHANGE\n"
        "How the patches are drawn: they are still split into expected and "
        "measured colours, or shown whole, exactly as “Each patch shows” on "
        "the Measure tab says. The red outlines on readings that look wrong, "
        "the patch values when you hover over a patch, and the measurement "
        "itself stay as they are.\n\n"
        "**Default:** on.")


def i1pro2_lights_quiet_note() -> str:
    """The short line under Preferences > Beta > the i1Pro 2's wait after a
    light change (4.3.52). The numbers are the study's of 2026-11-20
    (core/i1pro2_lights_quiet.py)."""
    from core import i1pro2_lights_quiet as _lq
    return tr(
        "Default {default} s. X-Rite's i1Profiler was recorded waiting only "
        "{low} s (usually about {typical} s) before a reading by hand. If the "
        "wait is too short, a reading can be lost, and a measurement can even "
        "end. ChromIQ writes the wait into the app log.").format(
            default=decimal_text(_lq.DEFAULT_S),
            low=decimal_text(_lq.RECORDED_HAND_MIN_S),
            typical=decimal_text(_lq.RECORDED_HAND_TYPICAL_S))


def _wait_range_text(wait) -> str:
    """The last paragraph of each 4.3.53 waiting-time help."""
    return tr("**Range:** 0 to {max} s. **Default:** {default} s. ChromIQ writes "
              "the wait into the app log at the start of every "
              "measurement.").format(max=decimal_text(wait.max_s),
                                     default=decimal_text(wait.default_s))


def i1pro2_blue_quiet_help() -> str:
    """The (i) of Preferences > Beta > the dual scan's wait after the blue
    light (4.3.53). Numbers: the study of 2026-11-20 (quiet_study.txt, 0.372 to
    1.389 s from the start of the light command, 15 of 15 readings came) and
    the re-review's decode of the same recordings (0.308 s from its end);
    the driver: native/instlib/i1pro_imp.c ``cq_lights_quiet_now``."""
    from core import instrument_waits as _iw
    return "\n\n".join((
        tr("In a dual scan with the lights and result signals on, the "
           "instrument shows a blue light when the second pass is due. After "
           "this light, ChromIQ waits for the time in this field before the "
           "instrument measures the second pass. The wait after a light "
           "change above "
           "does not apply here.\n\n"
           "**If unsure:** leave it as it is. These waits are for testing: "
           "change one only if we ask you to. A shorter wait here gains "
           "nothing on its own: the second pass begins with a reading in the "
           "dark, and ArgyllCMS's lamp wait below holds that until the lamp "
           "has been off {lamp} s since the first pass.\n\n"
           "The commands sent to the instrument stay the same.").format(
               lamp=decimal_text(_iw.I1PRO2_LAMP_OFF.default_s)),
        tr("**What X-Rite's i1Profiler does** (recordings of a tester's "
           "i1Pro 2): it measured the second pass {low} to {high} s after it "
           "began to send the blue light, and every reading came. Counted as "
           "ChromIQ counts, from the end of that command, its shortest wait "
           "was {end} s.").format(
               low=decimal_text(_iw.RECORDED_BLUE_QUIET_LOW_S),
               high=decimal_text(_iw.RECORDED_BLUE_QUIET_HIGH_S),
               end=decimal_text(_iw.RECORDED_BLUE_QUIET_END_S)),
        tr("**What ChromIQ used before:** ChromIQ 4.3.52 waited {default} s "
           "here, without a field. The default is the same.").format(
               default=decimal_text(_iw.BLUE_QUIET.default_s)),
        tr("**If the wait is too short:** the instrument may not send the "
           "first part of the second pass. ChromIQ then shows “The instrument "
           "lost communication with the computer”. M1 and M2 end for the rest "
           "of that measurement. M0 goes on. Readings you already took do not "
           "change."),
        _wait_range_text(_iw.BLUE_QUIET),
    ))


def i1pro2_blue_after_help() -> str:
    """The (i) of Preferences > Beta > the dual scan's delay from the first
    pass to the blue light (4.3.53). Numbers: the 4.3.52 review's decode of
    i1Profiler 3.8.6's blue writes (0.531 to 0.679 s after pass 1's last data
    at normal speed); the helper: chromiq_chartread.c
    ``cq_lights_second_pass_due``."""
    from core import instrument_waits as _iw
    return "\n\n".join((
        tr("In a dual scan with the lights and result signals on, ChromIQ "
           "sends the blue light when the time in this field has passed "
           "since the end of the first pass. The light tells you that the "
           "second pass is due.\n\n"
           "**If unsure:** leave it as it is. If you press the button before "
           "the blue light comes, ChromIQ leaves it out for that strip. This "
           "wait changes only when the light is sent, never a reading."),
        tr("**What X-Rite's i1Profiler does** (recordings of a tester's "
           "i1Pro 2): it sent the blue light {low} to {high} s after the last "
           "data of the first pass.").format(
               low=decimal_text(_iw.RECORDED_BLUE_AFTER_LOW_S),
               high=decimal_text(_iw.RECORDED_BLUE_AFTER_HIGH_S)),
        tr("**What ChromIQ used before:** ChromIQ 4.3.52 sent it after "
           "{default} s, without a field. That is the early end of i1Profiler's "
           "range, so you have the most time to press the button. The default "
           "is the same.").format(default=decimal_text(_iw.BLUE_AFTER.default_s)),
        tr("**If the wait is too short or too long:** no reading is lost. "
           "With a short wait the blue light comes at once. With a long wait "
           "you may press the button first, and the blue light is left out "
           "for that strip."),
        _wait_range_text(_iw.BLUE_AFTER),
    ))


def i1pro_lamp_off_help() -> str:
    """The (i) of Preferences > Beta > ArgyllCMS's lamp wait for the ORIGINAL
    i1Pro (4.3.53; after 4.3.54 the i1Pro 2 has its own, i1pro2_lamp_off_help).
    Checked against native/instlib/i1pro_imp.c (LAMP_OFF_TIME, "msec to make
    sure lamp is dark for dark measurement"; i1pro_dark_measure_2 refuses a
    dark only when it is inconsistent or above twice the dark threshold)."""
    from core import instrument_waits as _iw
    return "\n\n".join((
        tr("An instrument also takes a reading with its lamp off, a dark "
           "reading, to know how much of a measurement is not light from the "
           "paper. The lamp goes on glowing for a moment after it is switched "
           "off. The time in this field is how long ChromIQ waits after the "
           "lamp has gone off, as ArgyllCMS does.\n\n"
           "**If unsure:** leave it as it is. These waits are for testing: "
           "change one only if we ask you to.\n\n"
           "This field is for an original i1Pro (the instruments before the "
           "i1Pro 2, also when sold under another name, such as the EFI "
           "ES-1000). It applies to measurements by hand (strips, spot "
           "readings and calibration), and to the patch by patch readings on "
           "the i1iO table when an original i1Pro sits in its arm. The i1Pro "
           "2 has its own field below. The commands sent to the instrument "
           "stay the same."),
        tr("**What ChromIQ uses:** {default} s, ArgyllCMS's own value, as "
           "before. No recording of X-Rite's software with this instrument has "
           "been evaluated for this wait, so the default stays ArgyllCMS's.").format(
               default=decimal_text(_iw.LAMP_OFF.default_s)),
        tr("**If the wait is too short, readings may be slightly wrong, and "
           "you cannot see it.** The dark reading is taken away from every "
           "patch reading. If the lamp still glows a little, the dark reading "
           "is too high, and patches may read a little too dark, most of all "
           "dark colours. ArgyllCMS refuses a dark reading only when it is "
           "clearly too bright or uneven, so such a reading is usually kept "
           "without a warning. Nobody has measured yet how much a shorter wait "
           "changes the values. Change it only to test it, and compare the "
           "result with a measurement made at the default."),
        _wait_range_text(_iw.LAMP_OFF),
    ))


def i1pro2_lamp_off_help() -> str:
    """The (i) of Preferences > Beta > the i1Pro 2's lamp wait (after 4.3.54,
    the owner's decision of 2026-11-21). Numbers: the table-speed audit of
    2026-11-20 (i1Profiler on the i1iO table, an i1Pro 2: lamp off -> next dark
    trigger 1.059 s, recording R12; dark 0.11 to 0.18 s after the lamp in its
    dual readings), the tester's dual scans of 21 Nov (real gaps 1.03 to 2.24 s,
    no effect: work folder 2026-11-21_nelson_bluelight_confirm, sections 7 to 9),
    and the blue light's waits (BLUE_AFTER + BLUE_QUIET, 0.92 s)."""
    from core import instrument_waits as _iw
    return "\n\n".join((
        tr("An instrument also takes a reading with its lamp off, a dark "
           "reading, to know how much of a measurement is not light from the "
           "paper. The lamp goes on glowing for a moment after it is switched "
           "off. The time in this field is how long ChromIQ waits after the "
           "lamp has gone off.\n\n"
           "**If unsure:** leave it as it is. These waits are for testing: "
           "change one only if we ask you to.\n\n"
           "This field is for an i1Pro 2, also when sold under another name, "
           "such as the EFI ES-2000 or the i1Basic Pro 2. It applies whether "
           "or not any Beta option is on: to measurements by hand (strips, "
           "spot readings, calibration and the second pass of a dual scan) "
           "and to the patch by patch readings on the i1iO table. It does not "
           "reach the table's rows: there ChromIQ keeps the table's own waits "
           "({scan} s before a row's dark reading, {dual} s in a dual row). "
           "The commands sent to the instrument stay the same.").format(
               scan=decimal_text(_iw.TABLE_SCAN_LAMP_OFF_S),
               dual=decimal_text(_iw.TABLE_DUAL_DARK_AFTER_LAMP_S)),
        tr("**What X-Rite's i1Profiler does** (recordings of a tester's "
           "i1Pro 2 on an i1iO table): between the patches of a spot row, the "
           "next dark reading came about {vendor} s after the lamp went off. In "
           "its dual readings it took a dark reading only {low} to {high} s after "
           "the lamp. It is not known whether it uses that dark reading as "
           "ArgyllCMS does.").format(
               vendor=decimal_text(_iw.RECORDED_LAMP_OFF_S),
               low=decimal_text(_iw.RECORDED_LAMP_DUAL_LOW_S),
               high=decimal_text(_iw.RECORDED_LAMP_DUAL_HIGH_S)),
        tr("**What ChromIQ used before, and why the default changed:** up to "
           "ChromIQ 4.3.54 the i1Pro 2 waited {old} s, ArgyllCMS's own value. "
           "The default is now {default} s: i1Profiler's {vendor} s, rounded up "
           "to the field's steps. On a tester's i1Pro 2, dual scans whose real "
           "gaps from lamp off to the dark reading ran from 1.03 s to 2.24 s "
           "showed no effect: the UV effect stayed flat within 1 %, and the "
           "darkest patches did not change.").format(
               old=decimal_text(_iw.LAMP_OFF.default_s),
               default=decimal_text(_iw.I1PRO2_LAMP_OFF.default_s),
               vendor=decimal_text(_iw.RECORDED_LAMP_OFF_S)),
        tr("**In a dual scan by hand,** the second pass starts with a dark "
           "reading, so it waits until the lamp has been off this long since the "
           "first pass. On a tester's real i1Pro 2 the second pass never started "
           "sooner than about 1 s after the lamp went off (turning round, the "
           "button, and with the lights option the blue light and its own wait), "
           "so a wait below about 1 s does not make a dual scan faster."),
        tr("**If the wait is too short, readings may be slightly wrong, and "
           "you cannot see it.** The dark reading is taken away from every "
           "patch reading. If the lamp still glows a little, the dark reading "
           "is too high, and patches may read a little too dark, most of all "
           "dark colours. ArgyllCMS refuses a dark reading only when it is "
           "clearly too bright or uneven, so such a reading is usually kept "
           "without a warning. Nobody has measured yet how much a shorter wait "
           "changes the values. Change it only to test it, and compare the "
           "result with a measurement made at the default."),
        _wait_range_text(_iw.I1PRO2_LAMP_OFF),
    ))


def i1pro2_lights_quiet_help() -> str:
    """The (i) of Preferences > Beta > the i1Pro 2's wait after a light
    change (4.3.52). Every sentence is checked against the study of
    2026-11-20 (ChromIQ-work 2026-11-20_pulse452b/quiet_study.txt) and the
    driver (native/instlib/i1pro_imp.c ``cq_lights_quiet``)."""
    from core import i1pro2_lights_quiet as _lq
    return "\n\n".join((
        tr("With the lights option on, ChromIQ does not let an i1Pro 2 "
           "measure right after its light has changed. It waits for the time "
           "in this field first.\n\n"
           "**If unsure:** leave it as it is. These waits are for testing: "
           "change one only if we ask you to. A shorter wait lets you start a "
           "little sooner after a light change, but it can cost you readings.\n\n"
           "The wait applies to every reading and every calibration, with one "
           "exception: after the blue light of a dual scan, ChromIQ waits the "
           "time set below in “Dual scan, wait after the blue light”. The "
           "i1Pro 3 does not wait. The commands sent to the instrument stay "
           "the same."),
        tr("**Why it waits.** A tester's i1Pro 2 lost about two readings in "
           "three when ChromIQ changed its light a few milliseconds before a "
           "reading. Without a light change just before, none was lost. Since "
           "then ChromIQ waits {default} s. Nobody has measured yet whether a "
           "shorter wait is safe with ChromIQ.").format(
               default=decimal_text(_lq.DEFAULT_S)),
        tr("**What X-Rite's i1Profiler does** (recordings of the same tester's "
           "i1Pro 2):\n"
           "  •  before a reading by hand: it waited {low} s at the least, "
           "about {typical} s as a rule, and every reading came;\n"
           "  •  before a calibration: about {cal} s, and every reading came.\n"
           "i1Profiler talks to the instrument in a slightly different order "
           "than ChromIQ, so these numbers are a guide, not a promise.").format(
               low=decimal_text(_lq.RECORDED_HAND_MIN_S),
               typical=decimal_text(_lq.RECORDED_HAND_TYPICAL_S),
               cal=decimal_text(_lq.RECORDED_CALIBRATION_S)),
        tr("**If the wait is too short:** the instrument may not send the "
           "first part of a reading. After about two seconds ChromIQ shows "
           "“The instrument lost communication with the computer”. "
           "That reading is lost, and you must read the strip again. A "
           "calibration is tried again by itself. If it keeps failing, the "
           "measurement ends, and you must start it again (Continue "
           "Measurement keeps the strips you already read). In a dual scan, a "
           "lost second pass ends M1 and M2 for the rest of that measurement. "
           "M0 goes on. Nothing is written into the instrument, and readings "
           "you already took do not change."),
        tr("**Range:** 0 to {max} s. 0 means no wait at all, below anything "
           "that was recorded. If you try a shorter wait, please tell us how "
           "many readings were lost. ChromIQ writes the wait you chose into "
           "the app log at the start of every measurement.").format(
               max=decimal_text(_lq.MAX_S)),
    ))


def red_at_once_label() -> str:
    """The box of the opt-in red (4.3.130), named in the lights' help too."""
    return tr("Dual scan, red light at once when the first pass was not read "
              "(new version)")


def i1pro2_red_at_once_help() -> str:
    """The (i) of the opt-in red after a refused first pass (4.3.130; the short
    red since 4.3.131). Every
    sentence is checked against chromiq_chartread.c ``cq_red_send`` and
    ``cq_red_over`` and cq_i1pro2_red.h."""
    return "\n\n".join((
        tr("In an i1Pro 2 dual scan, the light stays as it is when the first "
           "pass of a strip was not read: red comes only after you have pressed "
           "the button once. With this on, the instrument flashes red twice "
           "right away, about half a second after the pass. Its light then stays "
           "dark until you press the button. After that it pulses softly in "
           "white: the instrument is ready for the first pass again."),
        tr("**What you do then:** wait until the instrument "
           "has flashed red twice, then press the button once, without sliding. If no "
           "red light comes within about three seconds, press once anyway. If "
           "you press too early, your press is not lost: ChromIQ uses it about "
           "two seconds after the red light. No second red light follows. Then "
           "read the first pass again."),
        tr("**If unsure:** leave it off. It is still new, and you lose nothing "
           "without it."),
        tr("**The red light has worked on one real instrument so far.** On an "
           "i1Pro 2 with firmware 634 it came both times it was needed, and the "
           "measurement went on. The white light after it has only been tried "
           "with a simulated instrument. An earlier version, in ChromIQ 4.3.130, "
           "failed on a real i1Pro 2, so ChromIQ now sends a shorter light "
           "pattern and gives the instrument more time."),
        tr("**This is off after the update, even if you had switched it on "
           "before.** That is on purpose: please switch it on again only if you "
           "want to try the new version."),
        tr("**The worst we expect:** the instrument stops answering until you "
           "unplug it and plug it in again. ChromIQ then ends the measurement "
           "and tells you what to do. The strips you have already read are kept, and you can continue after "
           "them. ChromIQ writes nothing into the instrument's memory."),
        tr("This works only in an i1Pro 2 dual scan read by hand in strips, with "
           "the instrument lights and their result signals switched on. If you "
           "try it, please send us the app log, whether it worked or not."),
        tr("**Default:** off"),
    ))


def i1pro2_lights_help() -> str:
    """The ⓘ of Preferences ▸ Beta ▸ the i1Pro 2 and i1Pro 3 lights (Basti,
    2026-11-13; the i1Pro 3 from jctay's recording, the same day).

    Every sentence is checked against the code: the helper flag and its gates
    (chromiq_chartread.c ``cq_lights_for_session``: JSON engine, reflective
    strip or spot reading, an i1Pro 2), the driver patch (i1pro_imp.c: three
    recorded sequences, white after a measurement or calibration, off before
    every trigger, at the close and before an EEPROM read; a failed request
    gives the lights up) and the recording it comes from (issue #129)."""
    from core import i1pro2_lights_quiet as _lq
    return "\n\n".join((
        tr("Lets the small lights of an i1Pro 2 or i1Pro 3 show what is "
           "happening, as X-Rite's own program i1Profiler does. You can then "
           "keep your eyes on the instrument instead of the screen.\n\n"
           "**If unsure:** leave it off. You measure just as well without the "
           "lights, because the screen tells you the same."),
        tr("**What an i1Pro 2 shows,** with “Ready light and result signals "
           "(green / red)”, the choice you get when you switch this on:\n"
           "• **White:** it is connected.\n"
           "• **No light:** it is doing its white tile calibration, or the "
           "measurement has ended.\n"
           "• **Softly pulsing white:** it is ready for you.\n"
           "• **Green twice:** ChromIQ accepted the strip or patch.\n"
           "• **Red twice:** please look at the screen. The strip could not "
           "be read, was read too fast, or looks like the wrong one. ChromIQ "
           "says what happened and what to do."),
        tr("**What an i1Pro 3 shows** (an i1Pro 3 Plus too): no light during "
           "its white tile calibration, then a slowly blinking white light "
           "while it waits for you. Green twice and red twice mean the same "
           "as on the i1Pro 2."),
        tr("**Wait for the beep.** Press the button, keep the instrument "
           "still on the white paper before the strip, and start sliding when "
           "it beeps. ChromIQ leaves about two seconds after every change of "
           "the light, because an i1Pro 2 can lose a reading right after one. "
           "So the beep can come up to about two seconds later than you are "
           "used to."),
        tr("**In an i1Pro 2 dual scan,** a pulsing blue light after "
           "the first pass means that the second pass of this strip is due. "
           "The blue light blinks on the side the second pass should move "
           "towards: on the left after a first pass from left to right, on "
           "the right after a first pass from right to left. You can read the "
           "second pass in either direction. After the blue light, ChromIQ "
           "waits the time set below in “Dual scan, wait after the blue "
           "light” (default {blue} s) before the second pass can start. Press "
           "the button, keep the instrument still until it beeps, then slide. "
           "If you press before the blue light comes, ChromIQ leaves it out "
           "for that strip.").format(
            blue=decimal_text(_lq.BLUE_QUIET_MS / 1000.0)),
        tr("If the first pass does not read, the light does not change yet: the "
           "screen says so, and the instrument is waiting for one press of its "
           "button. Press it once, without sliding. Then the light shows red "
           "twice, and you read the first pass again.")
        + " " + tr(
           "With “{option}” below switched on, the order is different: the red "
           "light comes right away. Wait until it has flashed twice, then press "
           "once.").format(option=red_at_once_label()),
        tr("**“Ready light; the instrument's own green / red (i1Pro 3)”** is "
           "the other choice. An i1Pro 2 then shows only its ready light. On "
           "an i1Pro 3, green and red then say only whether the instrument "
           "could take a reading, not whether ChromIQ accepted it: that is on "
           "the screen only."),
        tr("**“During a reading”** matters only for the i1Pro 3. Keep “Off "
           "during a reading (the cautious choice)”, the default: ChromIQ "
           "then makes sure that the lights are dark "
           "while it measures. With “Left on during a reading (as i1Profiler "
           "does by hand)”, ChromIQ does not switch them off before a strip "
           "or patch. Nobody has compared "
           "readings taken both ways yet."),
        tr("**If something looks wrong,** for example “The instrument lost "
           "communication with the computer” appears, the instrument does not "
           "start, or readings look different: switch this off, unplug the "
           "instrument and plug it in again. Please tell us what you saw with "
           "“Report a Bug…” at the bottom of Preferences. If a light command "
           "fails, ChromIQ stops using the lights, says so in the measurement "
           "log and goes on measuring. In rare cases the lights then stay on "
           "until you unplug the instrument."),
        tr("**How far this has been tried:** several hundred strips have been "
           "read with the lights on, with two real i1Pro 2 (both on Windows). "
           "With a real i1Pro 3, ChromIQ's lights have not been tried yet. If "
           "you have one, we would be glad to hear how they behave."),
        tr("**What is sent to the instrument:** this option changes how "
           "ChromIQ talks to the instrument. It sends the light patterns that "
           "i1Profiler was recorded sending, sometimes also at moments when "
           "i1Profiler was not seen to send them. Three things were not "
           "recorded: the blue light on the right-hand side; on an i1Pro 3, "
           "the command that switches the lights off, which comes from "
           "ArgyllCMS; and the shorter red light of the separate option "
           "below, if you switch that on. Nothing is ever written into the "
           "instrument's memory."),
        tr("**Where it works:** when you measure a chart by hand, in strips "
           "or patch by patch, with the ChromIQ chart-reading engine "
           "(Preferences > Measurement; it is on unless you switched it off). "
           "Everything else, for example “Read single patches”, is left as it "
           "is."),
        tr("**Default:** off. A change applies from the next measurement you "
           "start.")))


def i1pro2_lights_confirmation() -> str:
    """The window shown when the i1Pro 2 and i1Pro 3 lights are switched on.
    4.3.37: the i1Pro 2 follows i1Profiler's order (not paused any more)."""
    return tr("You are switching on the instrument lights for the i1Pro 2 and "
              "the i1Pro 3. Here is what that means.\n\n"
              "• While ChromIQ measures a chart with one of them, its lights "
              "show what is happening: a white light when it is ready for you, "
              "no light while it calibrates, green twice after a reading ChromIQ "
              "accepted, and red twice when you should look at the screen.\n\n"
              "• On an i1Pro 2, wait for the beep before you slide. It can come "
              "up to about two seconds later than you are used to, because "
              "ChromIQ leaves a pause after every light change. Without that "
              "pause an i1Pro 2 could lose its connection.\n\n"
              "• This has been tried with two real i1Pro 2, on Windows. It has "
              "not been tried with ChromIQ on a real i1Pro 3 yet. ChromIQ "
              "sends light patterns that were recorded while X-Rite's "
              "i1Profiler was working, and ArgyllCMS's own “off”, and never "
              "writes anything into the instrument's "
              "memory.\n\n"
              "• You use it at your own risk. If “The instrument lost "
              "communication with the computer” appears, the instrument does not "
              "start, readings look different or the lights behave oddly, switch "
              "this off, unplug the instrument and plug it back in, and tell us "
              "what you saw with “Report a Bug…”.\n\n"
              "• You can switch it off again at any time.\n\n"
              "Would you like to use the lights?")


def ruler_check_help() -> str:
    """The ⓘ of Preferences ▸ Beta ▸ the ruler check (2026-11-14). Every
    sentence is checked against the code: the helper's --ruler and its gates
    (chromiq_chartread.c ``cq_ruler_for_session``), the drivers' patches
    (native/instlib/PROVENANCE.md), workflow/ruler_check.py and
    workflow/ruler_session.py."""
    return "\n\n".join((
        tr("The ruler of an X-Rite i1Pro 2 or i1Pro 3 has a striped track. "
           "The instrument counts the stripes as it passes them, so it knows "
           "how far it moved, in which direction and how fast. With this on, "
           "ChromIQ uses that as a second check of every strip you read by "
           "hand.\n\n"
           "**If unsure:** leave it off. ArgyllCMS already refuses most "
           "strips that were not read well. Switch it on if you would like "
           "this extra check and you read your strips on the ruler."),
        tr("**What you notice:**\n"
           "• After every strip, the Measure log says how far, which way and "
           "how fast the instrument moved.\n"
           "• ChromIQ asks whether you want to read a strip again when the "
           "ruler says that the instrument did not pass over all of its "
           "patches.\n"
           "• ChromIQ also asks when a strip may have been saved back to "
           "front. That is when the instrument moved the same way as on your "
           "other strips, but the strip was saved the other way round.\n\n"
           "ChromIQ never changes your readings because of the ruler. Whether "
           "an i1Pro 2 measures exactly the same while it sends its position "
           "on the ruler has not been tested."),
        tr("**You may turn the sheet or the ruler by half a turn.** ChromIQ "
           "sees "
           "from the colours of the next strip that it was saved the right "
           "way round, and compares the strips after it with the new way "
           "round straight away. On a chart whose strips look alike in both "
           "directions, the colours cannot tell, so ChromIQ asks: answer "
           "“Continue Anyway” if you turned the sheet or the ruler. Then, for "
           "a few strips, it may not compare the direction."),
        tr("**In a dual scan** of an i1Pro 2, ChromIQ uses the ruler to line "
           "up the two passes of a strip. The two questions above are not "
           "asked there."),
        tr("**If the ruler does not work as expected,** ChromIQ stops using "
           "it for the rest of the measurement and says so in the log. Your "
           "readings go on."),
        tr("**How far this has been tried:** two real i1Pro 2 (both on "
           "Windows) have sent their position on the ruler over several "
           "hundred strips, "
           "and that worked well. Nearly all of those were dual scans, so the "
           "two questions themselves have hardly been tried with this "
           "instrument. One owner of an i1Pro 3 has used the check as well."),
        tr("**A small file for us:** every measurement with this on writes a "
           "diagnostics file into the run's “reports” folder. Its name starts "
           "with “ruler_diagnostics_”, and the Measure log names it. It holds "
           "how the instrument moved, where the patches were found, the "
           "layout of the chart, and a coarse trace of the brightness, from "
           "which the rough colours of your chart can be seen. It holds no "
           "serial number, no calibration data, no file paths and no names. "
           "If you send it to us in the ChromIQ forum thread or on GitHub, it "
           "helps us to improve the check."),
        tr("**What is sent to the instrument:** nothing new is sent to an "
           "i1Pro 3, because it already sends its position on every strip. "
           "An i1Pro 2 is asked to send its position on the ruler, in "
           "exactly the way i1Profiler asks for it. Nothing is ever written "
           "into its memory."),
        tr("**Where it works:** for strips read by hand with the ChromIQ "
           "chart-reading engine. You can use it together with the instrument "
           "lights."),
        tr("**Default:** off")))


def margin_tolerance_help() -> str:
    """The ⓘ of Preferences ▸ Beta ▸ the margin tolerance (2026-11-16).
    Every sentence is checked against the code: the rule
    (native/chartread_helper/chromiq_margin.c), the helper's
    --margin-tolerance and its gates (cq_ruler_for_session, cq_margin_try),
    the driver patch (native/instlib/PROVENANCE.md) and
    workflow/ruler_session.py."""
    return "\n\n".join((
        tr("Sometimes ArgyllCMS refuses a strip that was read perfectly well, "
           "only because of the white paper at one end. With this on, ChromIQ "
           "takes a second look at such a strip and keeps it when it is "
           "clearly in place, so that you do not have to read it again.\n\n"
           "**It works only with an i1Pro 2,** and only while the beta option "
           "“X-Rite i1Pro 2 and i1Pro 3: check each strip with the ruler” is "
           "switched on as well. Otherwise it does nothing.\n\n"
           "**If unsure:** leave it off, and read a refused strip again. That "
           "is always safe."),
        tr("**When it helps.** There are two usual reasons for such a "
           "refusal:\n"
           "• The white margin was so long that it was counted as a patch. "
           "You then see “Too many patches”.\n"
           "• The recording began when the instrument was already on the "
           "first patch, so there was no white before it. You then often see "
           "“Not enough patches”.\n\n"
           "**What helps most, with or without this option:** rest the "
           "instrument on the white paper before the first patch, press the "
           "button, wait for the beep, and only then move."),
        tr("**When ChromIQ keeps a strip:** only when everything fits. The "
           "ends are white paper, the colours match this strip clearly better "
           "than any other, and the ruler shows a steady movement in one "
           "direction. In every other case you read the strip again, as "
           "before. The Measure log says for each kept strip what was left "
           "out and why that was safe.\n\n"
           "A strip that is accepted without this option never changes."),
        tr("**The risk:** a strip that is kept wrongly puts wrong colours "
           "into your profile. Please do not lift the instrument during a "
           "swipe. If it is lifted off the ruler and set down again further "
           "along, the ruler cannot see the gap. In rare cases such a strip "
           "could be kept, and its values can then be wrong. If a swipe goes "
           "wrong, simply read the strip again.\n\n"
           "If a kept strip ever looks wrong to you, switch this off and send "
           "us the ruler diagnostics file, where every decision is recorded."),
        tr("**In a dual scan it does nothing.** It works only when each strip "
           "is read once."),
        tr("**How far this has been tried:** we have not yet seen it keep a "
           "strip with a real instrument. It was tested only on the computer. "
           "Of the strips we damaged on purpose, it kept none. In the "
           "recorded sessions of one tester, ArgyllCMS had refused 31 "
           "strips, and this option kept 10 of them, each correctly."),
        tr("**Default:** off")))


def margin_tolerance_confirmation() -> str:
    """The window shown when the margin tolerance is switched on."""
    return tr(
        "You are switching on the margin tolerance for the i1Pro 2. Here is "
        "what that means.\n\n"
        "•  When ArgyllCMS refuses a strip only because the white paper "
        "margin at one end was counted as a patch, or because the reading "
        "began without white paper before the first patch, ChromIQ checks "
        "the strip's expected colours and the ruler, and keeps the reading "
        "when they clearly show the whole strip in place. A strip that is "
        "accepted today never changes.\n\n"
        "•  It needs the ruler check: with the ruler check off, this option "
        "does nothing.\n\n"
        "•  It was tested on the recordings of one tester's i1Pro 2, not "
        "yet with a real instrument. Please look at each strip the Measure "
        "log says was kept this way.\n\n"
        "•  Please do not lift the instrument off the ruler during a swipe. "
        "If it is lifted and set down further along, a strip kept this way "
        "can be wrong, because the ruler cannot see the part it was carried "
        "over. Every decision is recorded in the ruler diagnostics file, and "
        "we would like to have that file.\n\n"
        "•  You use it at your own risk. If a kept strip looks wrong, switch "
        "this off and tell us with “Report a Bug…”, with the ruler "
        "diagnostics file.\n\n"
        "•  You can switch it off again at any time.\n\n"
        "Would you like to use the margin tolerance?")


def spot_conditions_words() -> str:
    """What the i1Pro 3's setting does in Read single patches; the window's own
    ⓘ says the same."""
    return tr("With “{always}”, every reading of a patch with an i1Pro 3 "
              "keeps M0, M1 and M2. We have not tried this part with a real "
              "i1Pro 3 yet. If something looks wrong there, please choose "
              "“{off}” and tell us: ChromIQ then reads single patches as it did "
              "before. “{off}” also applies to your charts: only one condition "
              "is saved then. So set it back to “{always}” before you measure "
              "your next chart.").format(always=tr("Always"), off=tr("Off"))


def i1pro3_conditions_help() -> str:
    """The ⓘ of Preferences ▸ Measurement ▸ Save M0, M1 and M2, the i1Pro 3
    (2026-11-15). Checked against native/instlib/i1pro3_imp.c
    (i1pro3_comp_refl_value, i1pro3_cq_cond_*), the helper's --condition-dir
    and workflow/i1pro3_conditions.py."""
    names = dict(always=tr("Always"), off=tr("Off"))
    return "\n\n".join((
        tr("Many papers contain optical brighteners: dyes that glow bluish "
           "when ultraviolet light (UV) falls on them, so that the paper "
           "looks whiter. How such a paper measures therefore depends on how "
           "much UV the light contains. There are three standard ways to "
           "measure, called M0, M1 and M2. An X-Rite i1Pro 3 can work out all "
           "three from one pass over a strip. With “{always}”, ChromIQ saves "
           "all three. With “{off}”, it saves only the one you choose.\n\n"
           "**If unsure:** choose “{always}”. It costs no extra time, "
           "because each strip is read once, as usual. After you have "
           "measured, you choose in Build Profile which one the profile is "
           "made from. If you change nothing there, it is made from the "
           "condition you measured in, as before.").format(**names),
        tr("**M0** is the light of the instrument's own lamp, the way most "
           "instruments have always measured. How much UV it contains is not "
           "defined, so papers with brighteners can measure a little "
           "differently from one instrument to another. M0 keeps your "
           "profiles comparable with the ones you made before.\n\n"
           "**M1** is light like daylight (D50), including its UV. It suits "
           "prints that are seen in daylight, or in a D50 viewing booth with "
           "UV.\n\n"
           "**M2** is light without UV (“UV cut”), so the brighteners do not "
           "glow. It suits prints that are seen under light with very little "
           "UV, for example behind UV-filtering glass or under many LED "
           "lamps.\n\n"
           "On a paper without brighteners all three are nearly the same."),
        tr("**What you see.** The measurement of your run stays exactly as "
           "it is today, in the condition chosen in the Measure tab. ChromIQ "
           "saves the other two beside it, in the run's “conditions” folder. "
           "In Build Profile, “Build from” lets you choose the condition the "
           "profile is made from, and a profile made from M1 or M2 gets "
           "“-M1” or “-M2” at the end of its description. Check & Refine then "
           "checks the profile against the readings it was built from. "
           "“Build from” can be saved in a preset and with Save as "
           "Defaults."),
        tr("**Verifications and averaging.** A verification keeps all three "
           "as well, and is judged in the condition the profile was built "
           "from, automatically; its report says which one. When reads are "
           "averaged, the same reads are averaged in all three conditions; a "
           "condition one of the reads does not have is not offered for the "
           "average, and Build Profile says which read lacks it."),
        tr("**This is not the same as brightener compensation (FWA)** in "
           "Build Profile. FWA takes M0 readings and estimates how the paper "
           "looks under another light. Here ArgyllCMS computes the three "
           "conditions from a scan with and without UV, using the calibration "
           "data stored in your instrument. That is why FWA is greyed out for "
           "M1 and M2: it works only on M0 readings."),
        tr("**Not covered yet:** calibration measurements and refinement "
           "builds use only the condition chosen in the Measure tab. A "
           "measurement that was started with this off and is continued with "
           "it on also keeps only that one. Saving all three needs the "
           "ChromIQ chart-reading engine, which is the normal choice. With "
           "ArgyllCMS chartread instead, or with the polariser or the D65 "
           "filter chosen, only one condition is saved.\n\n"
           "**This option is only for the i1Pro 3.** An i1Pro 2 measures M1 "
           "and M2 with a dual scan, which has its own setting in Preferences "
           "> Measurement: “Save M0, M1 and M2: X-Rite i1Pro 2”. With "
           "every other instrument ChromIQ keeps one condition."),
        tr("**How far this has been tried:** the M0, M1 and M2 values of an "
           "i1Pro 3 have been compared with X-Rite's i1Profiler on one "
           "instrument and one paper. They agreed within 0.15 to 0.19 ΔE00 on "
           "average, far less than the eye can see. Other instruments and "
           "other papers have not been compared yet. If you have i1Profiler, "
           "measuring one chart in both programs and sending us the files "
           "would help a lot.\n\n"
           "**An i1Pro 3 Plus** works the same way as an i1Pro 3 here, "
           "because ArgyllCMS uses the same driver for both. Nobody has told "
           "us yet that they tried it with one. If you do, we would be glad "
           "to hear how it went."),
        tr("**Read single patches** follows this setting too.") + " "
        + spot_conditions_words(),
        tr("Nothing extra is sent to the instrument: it measures exactly as "
           "it does today. The option is read each time you start a "
           "measurement."),
        tr("**Default:** “{always}”. If you used an earlier version of "
           "ChromIQ, “{off}” may be chosen here, because ChromIQ keeps a "
           "setting it finds. You can simply set it to "
           "“{always}”.").format(**names)))


def i1pro2_dual_scan_help() -> str:
    """The ⓘ of Preferences ▸ Measurement ▸ the i1Pro 2 dual scan (2026-11-18;
    2026-12-28). Checked against docs/design/i1pro2_dual_scan.md (the confirmed
    factor and its cost, sections 0, 2a, 6 and 7; section 31) and
    workflow/dual_scan/."""
    names = dict(m1m2=tr("Only when M1 or M2 is chosen"), always=tr("Always"),
                 off=tr("Off"), row=tr("Spectral filter type (-F)"))
    return "\n\n".join((
        tr("An X-Rite i1Pro 2 measures only M0 in one pass over a strip. When "
           "you read every strip twice, first with the lamp and then with the "
           "instrument's ultraviolet (UV) light, ChromIQ can work out M1 and "
           "M2 as well. This is the dual scan.\n\n"
           "**If unsure:** leave it at “{m1m2}”. Nothing changes for you until "
           "you choose M1 or M2 yourself. Choosing M1 or M2 is worth the "
           "second pass when your paper has optical brighteners, the dyes "
           "that make it look whiter. On a paper without them, M0 is enough.").format(**names),
        tr("**M0** is the light of the instrument's own lamp, the way most "
           "instruments have always measured. **M1** is light like daylight, "
           "with its UV: it suits prints that are seen in daylight. **M2** is "
           "light without UV: it suits prints behind UV-filtering glass or "
           "under many LED lamps."),
        tr("**When the dual scan runs:**\n"
           "• **“{m1m2}”** (the default): you choose it for each measurement, "
           "as described below. With M0 chosen, or with “{row}” not ticked, "
           "each strip is read once. GUIDED has no such row, so there each "
           "strip is read once.\n"
           "• **“{always}”:** every strip is read twice, in MANUAL and in "
           "GUIDED.\n"
           "• **“{off}”:** no new measurement is a dual scan, and an i1Pro 2 "
           "measures M0 only. M1 and M2 you have already measured stay "
           "usable, and a measurement started as a dual scan can still be "
           "continued as one.\n\n"
           "A calibration chart is always read once, with the lamp.").format(
               **names),
        tr("**How to use it:**\n"
           "1. On the Measure tab, choose MANUAL.\n"
           "2. Tick “{row}” and choose M1 or M2 there.\n"
           "3. Press START MEASUREMENT. ChromIQ tells you before each pass "
           "what to do.\n\n"
           "Read both passes on the ruler, and do not lift the instrument "
           "between them. ChromIQ uses the ruler to match the two passes "
           "patch by patch, and without it only M0 is measured. If you read "
           "patch by patch, one press takes both readings, and you need no "
           "ruler.").format(**names),
        tr("**Verifications:** when a profile was made from M1 or M2, the "
           "Measure tab starts its verification in the same condition. With "
           "an i1Pro 2 each strip is then read twice too, and a line on the "
           "tab says so before you start."),
        tr("**Decide before you start.** A chart you measure with M0 chosen "
           "has no M1 or M2, and you cannot add them later without measuring "
           "the chart again."),
        tr("**In Build Profile,** the condition you chose is already set once "
           "every strip has both passes, and you can change it there. M0, M1 "
           "and M2 are all saved."),
        tr("**White tile calibration:** it takes a few seconds longer, "
           "because the tile is read with the UV light too. Keep the "
           "instrument on its tile until ChromIQ says you can lift it."),
        tr("**If a pass fails:** when the first pass does not read, press the "
           "button once and read the first pass again. When the second pass "
           "fails, both passes of that strip are read again. If the two "
           "passes of the same strip cannot be lined up a second time, you "
           "can also keep only M0 for that strip, and add its M1 and M2 "
           "afterwards patch by patch. ChromIQ tells you each time what "
           "to do."),
        tr("**How close it comes to i1Profiler:** very close. The same sheets "
           "were measured in both programs with two real i1Pro 2, and the "
           "typical colour difference (ΔE) was 0.1 to 0.3. A difference of 1 "
           "is already hard to see. M1 and M2 are calculated, with a factor "
           "found on these two instruments. On strongly brightened papers, M2 "
           "can differ from i1Profiler's by about 0.1 to 0.25 on average and "
           "up to about 0.5, M1 by less."),
        tr("**If your instrument has no UV light:** a few were built without "
           "it. ArgyllCMS names the part number EO2-XR-UF for them. An i1Pro 2 "
           "sold under another name, such as the EFI ES-2000, may or may not "
           "have the UV light. "
           "ChromIQ notices that by itself, measures as always, without the "
           "dual scan, and says why in the Measure log."),
        tr("**What else to know:** below this setting you see which instrument "
           "ChromIQ expects, and you can change it. The dual scan needs "
           "ChromIQ's chart-reading engine, and it does not work together "
           "with “High resolution spectral mode (-H)”. Nothing is ever "
           "written into the instrument."),
        tr("**Default:** “{m1m2}”.").format(**names)))


def ruler_check_confirmation() -> str:
    """The window shown when the ruler check is switched on."""
    return tr("You are switching on the ruler check for the i1Pro 2 and the "
              "i1Pro 3. Here is what that means.\n\n"
              "• After every strip you read by hand, the Measure log says how "
              "far, which way and how fast the instrument moved along its "
              "ruler. ChromIQ asks about a strip that the ruler says was not "
              "read all the way, or that may have been saved back to front. "
              "ChromIQ never changes your readings because of the ruler. "
              "Whether an i1Pro 2 measures exactly the same while it sends "
              "its position on the ruler has not been tested.\n\n"
              "• An i1Pro 2 is asked to send its position on the ruler while "
              "a strip is read, as X-Rite's i1Profiler does. Two real i1Pro "
              "2 have done "
              "so over several hundred strips. An i1Pro 3 gets nothing new, "
              "because it already sends its position on every strip. Nobody "
              "on "
              "the ChromIQ team owns either instrument.\n\n"
              "• Each measurement writes a small diagnostics file into the "
              "run's “reports” folder (“ruler_diagnostics_” with the date and "
              "time), without a serial number or personal data. We would be "
              "glad to receive it.\n\n"
              "• You use it at your own risk. If the instrument does not "
              "start, readings look different or strips fail more often, "
              "switch this off, unplug the instrument and plug it back in, "
              "and tell us what you saw with “Report a Bug…”.\n\n"
              "• You can switch it off again at any time.\n\n"
              "Would you like to use the ruler check?")


def fd9_rotation_help() -> str:
    """The ⓘ of Preferences ▸ Beta ▸ "Turn FD-9 charts on screen" (the
    owner, 2026-11-04). Display only."""
    return tr(
        "An FD-9 chart is printed with its arrow at the top, at the end that "
        "goes into the FD-9 first. Everything written on it, the page number "
        "and the clip border, reads the right way up with the arrow pointing "
        "up, which is how you see the sheet when you stand in front of the "
        "FD-9 and feed it in, and how ChromIQ shows it on screen. This option "
        "turns FD-9 charts on screen, so you can look at them in whichever "
        "direction suits you best, for example sideways, so that a tall sheet "
        "fills a wide preview.\n\n"
        "WHAT IT CHANGES\n"
        "Only the picture on your screen: the chart preview in Create Chart "
        "and on the Measure tab. Everything drawn over the chart turns with "
        "it and stays on its own patch: the margin guide lines, the live "
        "colours while the FD-9 measures, the outlines of the rows on the "
        "FD-9's scan, and the patch values when you point at a patch.\n\n"
        "WHAT IT DOES NOT CHANGE\n"
        "The chart itself. The chart files (the TIFF pages, the PDF, the "
        ".ti2 and the .fd9.json), what is printed and what the FD-9 measures "
        "stay exactly as they are, so you can try every choice and change it "
        "at any time. The numbers keep describing the paper as it is "
        "printed: “Left”, “Right”, “Top” and “Bottom” in “Measured from "
        "Preview”, and the X and Y next to the pointer, are measured from the "
        "printed top-left corner, the arrow's end, however the chart is "
        "shown. The expected and measured halves of each patch stay where "
        "the label says, expected at the top left (◤) and measured at the "
        "bottom right (◢) on your screen, and the label stays the right way "
        "up.\n\n"
        "THE CHOICES\n"
        "  •  Off: the chart as it is printed, with the arrow at the top. "
        "This is how ChromIQ has always shown it.\n"
        "  •  90°: a quarter turn clockwise. The arrow points to the right. "
        "A tall sheet then uses a wide preview better.\n"
        "  •  180°: half a turn. The arrow points down, and the page number "
        "and the clip border text are upside down on screen, as the sheet "
        "looks from the far side of the FD-9.\n"
        "  •  270°: a quarter turn anticlockwise. The arrow points to the "
        "left. A tall sheet then uses a wide preview better.\n\n"
        "Only FD-9 charts are turned: every other chart is shown exactly as "
        "before. While FD-9 support is off, this option is greyed and does "
        "nothing. A change shows as soon as you press OK, without a restart. "
        "If you have only just turned FD-9 support on, it shows after the "
        "restart that FD-9 support needs.\n\n"
        "**Default:** off.")


# ---- X-Rite i1iO support (Beta) --------------------------------------------
#
# 4.3.45, the release that drives the table (STEP4_PROPOSAL section 4): the
# second paragraph of both texts was "This version ... sends nothing at all to
# a table", and "only commands whose meaning is known" stood in the risks; both
# are replaced by the one sentence on the drive. The spec
# `docs/design/i1io_table_support.md` ("The option") says the same.

def i1io_support_help() -> str:
    """The (i) of Preferences > Beta > "X-Rite i1iO support (beta)"."""
    return "\n\n".join((
        tr("The X-Rite i1iO is a motorised scanning table. Your i1Pro clicks "
           "into a holder on its arm, the printed chart lies on the table, "
           "and the arm moves the i1Pro over the chart by itself, so you do "
           "not swipe the strips by hand.\n\n"
           "**If you own an i1iO 2,** switch this on to use it with ChromIQ. "
           "**If you do not,** leave it off."),
        tr("With this beta, ChromIQ can also drive an i1iO 2 table with an "
           "i1Pro 2 when you press START MEASUREMENT: it asks you once before "
           "the first time, and explains what it does."),
        tr("The i1iO 2 is supported with an i1Pro 2 and, for M0, with an i1Pro "
           "of the first generation (Rev A to D). Other i1iO tables "
           "(the first i1iO and the i1iO 3) and other instruments on the arm "
           "are not supported yet. If you own one and would like to help, "
           "please tell us in the project's GitHub issues, so that support "
           "can be added later."),
        tr("**What you get,** after a restart of ChromIQ:\n"
           "• **Create Chart:** “i1iO 2 + i1Pro 2” in the Instrument list, in "
           "Guided and in Manual. ChromIQ then lays the chart out for the "
           "table: patches of 10 × 8 mm, or 8 × 8 mm with the chart layout "
           "“Compact”, three small corner brackets that you aim the arm at "
           "(with “No aiming marks” you aim at three corner patches instead), "
           "and blank paper at both ends of every strip. You print it upright "
           "and lay it across the table. In Manual you can change nearly "
           "everything. A sheet larger than the table, for example A3 or 13 × "
           "19 inches, is printed whole and then cut into numbered pieces, "
           "which the table measures one after the other.\n"
           "• **Measure:** START MEASUREMENT drives the table. With IMPORT "
           "you can still bring back a measurement of the chart made in "
           "i1Profiler."),
        tr("**What has been tried on a real table:** one owner has read many "
           "whole charts with an i1iO 2 and an i1Pro 2, on a Mac: patch by "
           "patch and as strips, square and hexagonal patches, the chart "
           "layout “Compact”, charts of two pages, and the dual scan both "
           "ways. An i1Pro of the first generation has read one whole chart "
           "there. **Not yet tried on a real table:** sheets cut into pieces, "
           "and other owners' tables."),
        tr("**Please read this part carefully.** X-Rite has not published how "
           "the table is controlled. What we know was worked out from "
           "recordings that one i1iO owner made of their own table while they "
           "used X-Rite's software, not from X-Rite's documentation. Nobody "
           "on the ChromIQ team owns a table, so everything that involves the "
           "table is tested by users who own one. Using this beta is at your "
           "own risk. Stay beside the table while it measures. Its power "
           "switch stops the arm at once."),
        tr("**Why it may be worth it:** i1Profiler 3.8.6 is the last version "
           "that supports the i1Pro 2 and the i1iO 2. X-Rite removed both in "
           "3.8.7 (July 2026). ChromIQ may become a way to keep using your "
           "table."),
        tr("**If you turn this off again,** an i1iO chart stays as it is, and "
           "when you press START MEASUREMENT, ChromIQ tells you that i1iO "
           "support is needed to measure it. Everything else works as it "
           "does without this option."),
        tr("The change takes effect the next time you start ChromIQ."),
        tr("**Default:** off")))


def i1io_cal_place_help() -> str:
    """The tooltip of Preferences > Beta > "Calibrate the i1Pro 2 of a table measurement".
    2026-11-29 (option A of the wavelength study): its second paragraph, M-I1IO-WAVELENGTH-HELP,
    says why ChromIQ's table readings can differ a little from i1Profiler's."""
    from workflow.measurement_messages import M_I1IO_WAVELENGTH_HELP
    return tr(
        "Before it reads a chart, the table's i1Pro 2 measures a white tile "
        "(the white tile calibration). Here you choose which tile.\n\n"
        "**If unsure:** leave it as it is.\n\n"
        "• **On the table's white tile** (the default): the instrument stays "
        "in the arm, as with i1Profiler.\n"
        "• **On the i1Pro 2's own white tile:** you lift it out of the arm, "
        "and put it back afterwards. ChromIQ then reads the table's tile once "
        "to check that the white is right.\n\n"
        "On a real i1iO 2, both gave the same white: the colour difference "
        "(ΔE) was 0.13 on average and 0.22 at most, and 1 is already hard to "
        "see.") + "\n\n" + \
        M_I1IO_WAVELENGTH_HELP.render()[1]


def i1io_row_speed_help() -> str:
    """The (i) of Preferences > Beta > the i1iO's "Row speed" (4.3.54, the owner: "that way the
    user could figure out best speed himself"; strengthened after the review, S4). Every number
    is the work folder's speed/worst_case.json or the row placement check's reviews (4.3.54
    release: made true with the row placement check in place, and shorter)."""
    return "\n\n".join((
        tr("How fast the arm of the i1iO table moves when it reads a row as a "
           "strip. 1.00 is ChromIQ's own choice, 1.20 is a fifth faster.\n\n"
           "**If unsure:** leave it at 1.00.\n\n"
           "**What you gain:** a little time on charts with small patches. "
           "ChromIQ reads rows of 10 mm patches at 88 mm/s. X-Rite's "
           "i1Profiler was recorded reading such rows at 137 to 168 mm/s. The "
           "arm always stays between 40 and 168 mm/s. Rows of patches of 14 "
           "mm and more already run at the highest speed. Rows of a dual scan "
           "always run at 132 mm/s."),
        tr("**The risk above 1.00:** the arm may read partly on the next "
           "patch, and the colour is then wrong. ChromIQ checks every row, "
           "and offers to read a doubtful one again at 1.00. In our tests, no "
           "row it kept was off by more than a colour difference (ΔE) of "
           "about 0.5, which you cannot see. At the highest speed, up to one "
           "good row in five was refused too.\n\n"
           "**What the check cannot see:** a sheet that lies a whole patch "
           "off. In a dual scan, it cannot check the second pass, the one "
           "with the UV light. Our tests were made on the computer or with "
           "recordings of one table.\n\n"
           "**If you go faster,** compare one chart with a measurement at "
           "1.00 first."),
        tr("**It stays set** for every later table measurement until you set it back to 1.00, "
           "the default. ChromIQ writes it into the measurement file and the app log, and says "
           "it at the end of the measurement. Rows read patch by patch are not affected."),
    ))


def i1io_table_pbp_help() -> str:
    """The (i) of Preferences > Beta > "Table charts start with Patch-by-patch mode ticked"."""
    return tr("How the table reads a new i1iO chart: one patch at a time, or "
              "a whole row in one movement.\n\n"
              "**If unsure:** leave it ticked for your first chart. When that "
              "has worked well, untick it to save time.\n\n"
              "**Ticked (the default):** “Patch-by-patch mode (-p)” on the "
              "Measure tab starts ticked for charts made for the table. The "
              "arm stops on every patch. This is the careful way, and it "
              "takes a few seconds for each patch.\n\n"
              "**Not ticked:** the arm moves along each row without stopping, "
              "which is much faster. One owner has read many charts this way "
              "on a real i1iO 2, with good results. Now and then a row had to "
              "be read again. ChromIQ checks every row, and a row that it "
              "cannot use is read again patch by patch.\n\n"
              "This is only what a table chart starts with. You can change "
              "“Patch-by-patch mode (-p)” on the Measure tab at any time, and "
              "Save as Defaults there changes this option too while a table "
              "chart is loaded. Charts for other instruments keep their own "
              "setting, and a project that has a setting of its own opens "
              "with that.")


def i1io_auto_patch_help() -> str:
    """The (i) of Preferences > Beta > "If a row cannot be read as a strip, read it patch by patch
    by itself" (item 80b, 2026-11-29)."""
    return "\n\n".join((
        tr("When the i1iO table reads rows as strips, it can happen that the "
           "arm drives along a row to its end, but the readings of that row "
           "cannot be used. This option decides what happens then.\n\n"
           "**If unsure:** leave it on."),
        tr("**On (the default):** ChromIQ reads that row again patch by "
           "patch, without asking, and then goes on with the next row as a "
           "strip. It does not ask whether to read the rest of a page patch "
           "by patch. Reading a row again takes a few seconds for each patch. "
           "ChromIQ tries this once for each row: if it does not help, "
           "ChromIQ asks you. The panel and the log say which row was read "
           "this way, and why.\n\n"
           "**Off:** ChromIQ stops at such a row and asks you what to do. "
           "When it happens a second time on the same page, it also asks "
           "whether to read the rest of the page patch by patch."),
        tr("**ChromIQ always asks you** when something may be wrong with the "
           "table, the instrument or the sheet: when the colours say that the "
           "sheet may have moved, when anything went wrong before or during "
           "the movement, and after you pressed Stop or reported a problem."),
        tr("**Default:** on")))


def i1io_stored_white_help() -> str:
    """The (i) of Preferences > Beta > "Use the table's stored white tile values"."""
    return "\n\n".join((
        tr("Before it measures, the i1Pro 2 looks at a white tile to know "
           "what white is. The i1iO table keeps exact values for its own tile "
           "in its memory, and i1Profiler uses them. ChromIQ can do the same, "
           "or use the i1Pro 2's own white reference, as when you measure by "
           "hand.\n\n"
           "**If unsure:** leave it on."),
        tr("**On (the default):** your table measurements agree with those "
           "that i1Profiler makes on the table. In two recorded comparisons "
           "on one real table, they were about 0.1 ΔE00 apart on average, and "
           "about 0.65 ΔE00 with this off.\n\n"
           "**Off:** your table measurements agree with those you make by "
           "hand with the same instrument. Choose this if you measure part of "
           "your charts by hand and want to compare or combine them.\n\n"
           "Both differences are small, and it is not known which of the two "
           "is closer to the true colour. What matters more is to stay with "
           "one choice."),
        tr("With this on, ChromIQ reads the table's white tile once after "
           "each calibration (the arm does not move) and reads only these "
           "values from the table's memory, nothing else. If the values do "
           "not look like a white tile, or the measurement keeps no spectral "
           "values (-n), ChromIQ says so and measures as with this off."),
        tr("**Default:** on")))


def i1io_consent_text() -> str:
    """What the window asks when "X-Rite i1iO support (beta)" is ticked."""
    return "\n\n".join((
        tr("You are switching on support for the X-Rite i1iO scanning table. "
           "Here is what that means, in plain words."),
        tr("With this beta, ChromIQ can also drive an i1iO 2 table with an "
           "i1Pro 2 when you press START MEASUREMENT: it asks you once before "
           "the first time, and explains what it does."),
        tr("•  X-Rite has not published how the table is controlled. What we "
           "know was worked out from recordings that one i1iO owner made of "
           "their own table while they used X-Rite's software, not from "
           "X-Rite's documentation.\n\n"
           "•  Nobody on the ChromIQ team owns a table, so everything that "
           "involves the table is tested by users who own one, not by us.\n\n"
           "•  The i1iO 2 is supported with an i1Pro 2 and, for M0, with an "
           "i1Pro of the first generation (Rev A to D). Other i1iO tables and "
           "other instruments on the arm are not supported yet.\n\n"
           "•  You can switch this off again at any time, and ChromIQ then "
           "works exactly as before."),
        tr("Please read this part carefully: this is a beta, and using it is "
           "at your own risk. X-Rite no longer services these tables, so if "
           "anything ever behaves in a way you do not expect, stop and tell "
           "us what you saw in the project's GitHub issues. Every report "
           "helps."),
        tr("Would you like to switch it on?")))


# ---- X-Rite i1iSis charts (Beta) ---------------------------------------------
#
# ChromIQ MAKES the charts; i1Profiler measures them. The one sentence to
# change when importing several pages arrives is the "Today" paragraph.

def isis_charts_help() -> str:
    """The (i) of Preferences > Beta > "X-Rite i1iSis charts (beta)"."""
    return "\n\n".join((
        tr("The X-Rite i1iSis family (the i1iSis, the i1iSis 2 and their XL "
           "models) are automatic chart readers. You feed the printed sheet "
           "into a slot, and the instrument reads the whole sheet by itself. "
           "For that it needs a chart of a special kind, with a black bar and "
           "a small black diamond at both ends of every row.\n\n"
           "**If you own one,** switch this on to make such charts in "
           "ChromIQ. **If you do not,** leave it off."),
        tr("**How it works:** ChromIQ makes and prints the chart, X-Rite's "
           "own program i1Profiler measures it, and ChromIQ builds the "
           "profile. This option on its own sends nothing to the instrument.\n"
           "1. Make the chart on the Create Chart tab and print it.\n"
           "2. Press START MEASUREMENT on the Measure tab. ChromIQ explains step by step "
           "how to measure the sheet in i1Profiler, with the test chart file "
           "(.txf) it has written for it.\n"
           "3. Bring the measurement back with Import Measurement, also for a "
           "chart of several pages. Then measure all pages in one go in "
           "i1Profiler and save them as one measurement."),
        tr("**Without i1Profiler:** with its sub-option “Measure with the "
           "i1iSis from ChromIQ (first try)” ticked as well, ChromIQ talks to "
           "the i1iSis itself and measures the chart. That has never run on a "
           "real i1iSis yet. Its own ⓘ explains it."),
        tr("**What you get** in Create Chart, after a restart of ChromIQ: "
           "“i1iSis family” in the Instrument list, in Guided and in Manual, "
           "with a choice for the wider sheets of the XL models. The defaults "
           "give the same chart that i1Profiler makes, with patches of 6 × 6 "
           "mm. In Manual you can change nearly everything. Only what would "
           "make the chart unreadable is greyed: gaps and spacers between "
           "patches, offset strips and hexagons."),
        tr("**How far this has been tried:** a tester has measured ChromIQ "
           "charts on a real i1iSis XL with i1Profiler. Other models, other "
           "paper sizes and charts of several pages have not been tried yet. "
           "The layout follows X-Rite's published design rules, and it was "
           "compared with charts from i1Profiler 3.8.8. Nobody on the ChromIQ "
           "team owns an i1iSis, so using this beta is at your own risk. If "
           "you try it, please tell us in the project's GitHub issues how it "
           "went, with a photo of the sheet and a screenshot of any message."),
        tr("**If you turn this off again,** an i1iSis chart stays as it is, "
           "and when you press START MEASUREMENT, ChromIQ tells you that "
           "this option is needed to measure it. With this off, nothing else "
           "changes."),
        tr("The change takes effect the next time you start ChromIQ."),
        tr("**Default:** off")))


# ---- Custom page size in inches or pixels, and high resolution (Beta) --------
#
# Asked for in issue #215 for film recorders, which take a frame of an exact
# pixel count at an exact resolution and read the resolution from the file.

def page_output_help() -> str:
    """The (i) of Preferences > Beta > "Custom page size in inches or pixels,
    and high resolution (beta)"."""
    return "\n\n".join((
        tr("**If unsure:** leave it off. You need it only for charts that are "
           "not printed on ordinary paper, or that need an exact size.\n\n"
           "An example is a chart that a film recorder draws on film. A film "
           "recorder takes a picture of an exact number of pixels at an exact "
           "resolution, such as 4096 × 2730 pixels at 2731 pixels per inch. "
           "It reads the resolution from the file, and makes the picture "
           "larger or smaller if the number is a different one."),
        # the first two bullets name the Units choice (after 4.3.43); the
        # others are as they were, in a key of their own
        tr("What turning this on adds, after a restart of ChromIQ, in Create "
           "Chart, Manual:\n"
           "  •  Units, just under the paper size: millimetres, inches, or "
           "pixels for the page size. Millimetres and inches are used for "
           "every length in the panel (margins, patch size, gaps and the "
           "others), and only change what you see: ChromIQ keeps every "
           "length in millimetres, as before.\n"
           "  •  Custom page size: the width and height can be typed in "
           "millimetres (now with fractions, such as 234.95), in inches, or "
           "as an exact number of pixels, in the unit chosen. A page typed "
           "in pixels comes out with exactly that many pixels, on every page "
           "of the chart. Each side can be from 1 mm to 2000 mm.")
        + "\n" +
        tr("  •  A line under the paper size that says how many pixels the "
           "page will have, for every paper size.\n"
           "  •  Resolution: up to 6000 instead of 1200. A very large page at "
           "a high resolution needs a lot of memory to draw, so ChromIQ "
           "checks before it draws anything, and if the chart would need "
           "more than about 8 GB, it says how many pixels the page has and "
           "what to reduce, instead of drawing it. This check is made only "
           "for a chart that uses what only this option allows (a size in "
           "inches or pixels, fractions of a millimetre, or more than 1200 "
           "dpi): a chart ChromIQ could already make without this option is "
           "made exactly as before. The limit is the same whatever memory "
           "the computer has.\n"
           "  •  Output, Resolution unit: the resolution can be written into "
           "the chart image in pixels per inch, as a whole number (2731 "
           "pixels per inch reads back as exactly 2731), instead of pixels "
           "per centimetre. Not for the FD-9, whose charts are always "
           "written in pixels per centimetre."),
        tr("Text, labels and lines on the chart keep their size in "
           "millimetres at every resolution. An 8 bit RGB chart without "
           "compression, as most film recorders take it, is made with Bit "
           "depth 8-bit and Compression None under Output."),
        tr("ChromIQ measures charts through ArgyllCMS, so a chart made for "
           "an instrument that ArgyllCMS cannot drive has to be measured in "
           "that instrument's own software."),
        tr("If you turn this off again, charts made with it stay exactly as "
           "they are and still open, and Create Chart says what their page "
           "and resolution are. A chart with a size typed in inches or "
           "pixels, a resolution above 1200 or the resolution in pixels per "
           "inch is not generated again until you turn the option back on, "
           "so that no chart is made at another size by mistake. A size with "
           "fractions of a millimetre is still generated at its own size."),
        tr("With this off (the default), nothing changes: the custom size is "
           "whole millimetres, the resolution stops at 1200, and charts are "
           "written as before."),
        tr("The change takes effect the next time you start ChromIQ."),
        tr("**Default:** off")))


# ---- Barbieri Spectro 100xy charts (Beta) ------------------------------------
#
# ChromIQ MAKES the charts; Barbieri's own program measures them. The one
# paragraph to change when the import arrives is the "Today" paragraph.

def barbieri_charts_help() -> str:
    """The (i) of Preferences > Beta > "Barbieri Spectro 100xy (beta)"."""
    return "\n\n".join((
        tr("The Barbieri Spectro 100xy is a measuring table: it carries a "
           "measuring head from patch to patch over a chart that lies on it. "
           "It does not look for the patches itself, so it has to be told "
           "where they are, and the chart has to fit that.\n\n"
           "**If you own one,** switch this on to make such charts in "
           "ChromIQ. **If you do not,** leave it off."),
        tr("**How it works:** ChromIQ makes and prints the chart, Barbieri's "
           "own program Spectro32 measures it, and ChromIQ builds the "
           "profile. ChromIQ sends nothing to the instrument.\n"
           "1. Make the chart on the Create Chart tab and print it. Beside "
           "the chart, ChromIQ shows the numbers that Spectro32 (or "
           "Barbieri's later program Gateway) asks for.\n"
           "2. Press START MEASUREMENT on the Measure tab. ChromIQ explains step by step "
           "how to measure the sheet in Spectro32.\n"
           "3. Bring the files that Spectro32 saves back with the IMPORT "
           "module on the Measure tab. Their names end in "
           "“_measurements.txt”, one for each page. Files saved by Gateway "
           "cannot be brought back yet, and neither can a calibration chart."),
        tr("**What you get** in Create Chart, after a restart of ChromIQ: "
           "“Barbieri Spectro 100xy” in the Instrument list, in Guided and in "
           "Manual. You choose the measuring opening of your instrument, and "
           "new charts start with patches that suit it: 6.5 mm for the 3 mm "
           "opening, 1 mm for the 0.5 mm opening. Manual also has ready-made "
           "sizes and nearly every other layout option."),
        tr("**On the chart** you will see marks at the four corners of the "
           "patches (the upper-right one is bold: that is where the head is "
           "aimed in Spectro32), two thin lines that cross at the centre of "
           "the upper-right patch, a small square beside the first patch, and "
           "a few check patches. With these, ChromIQ can notice when it "
           "brings the measurement back that a sheet lay mirrored, upside "
           "down or one patch off."),
        tr("**How far this has been tried:** no ChromIQ chart has been read "
           "by a real Spectro 100xy yet, and nobody on the ChromIQ team owns "
           "one. The numbers come from Barbieri's datasheets, from Barbieri's "
           "own programs and from an owner's real measurement files. Using "
           "this beta is at your own risk. If you try it, please tell us in "
           "the project's GitHub issues how it went, with a photo of the "
           "sheet on the table."),
        tr("**If you turn this off again,** a Barbieri chart stays as it is, "
           "and when you press START MEASUREMENT, ChromIQ tells you that "
           "this option is needed to measure it. With this off, nothing else "
           "changes."),
        tr("The change takes effect the next time you start ChromIQ."),
        tr("**Default:** off")))


def barbieri_consent_text() -> str:
    """What the window asks when "Barbieri Spectro 100xy (beta)" is
    ticked."""
    return "\n\n".join((
        tr("You are switching on charts for the Barbieri Spectro 100xy. Here "
           "is what that means, in plain words."),
        tr("ChromIQ makes the charts, and Barbieri's own program measures "
           "them. ChromIQ sends nothing to the instrument."),
        tr("•  The layout follows Barbieri's datasheets, the way Barbieri's "
           "own programs describe a chart, and an owner's real measurement "
           "files. All of it was checked carefully, but without an "
           "instrument.\n\n"
           "•  Nobody on the ChromIQ team owns a Spectro 100xy, so no ChromIQ "
           "chart has been read by one yet. Owners who try it are the first "
           "to test it.\n\n"
           "•  You can switch this off again at any time, and ChromIQ then "
           "works as before."),
        tr("Please read this part carefully: this is a beta, and using it is "
           "at your own risk. If Spectro32 or the instrument refuses a chart, "
           "or anything behaves in a way you do not expect, please tell us "
           "what you saw in the project's GitHub issues. Every report "
           "helps."),
        tr("Would you like to switch it on?")))


def isis_drive_help() -> str:
    """The help of "Measure with the i1iSis from ChromIQ (first try)"."""
    return "\n\n".join((
        tr("With this on, START MEASUREMENT on an i1iSis chart lets ChromIQ "
           "measure with the i1iSis over USB by itself, without "
           "i1Profiler.\n\n"
           "**This is a first try.** It was built from recordings of one "
           "i1iSis XL and has not yet measured on a real i1iSis. **If "
           "unsure:** leave it off and measure in i1Profiler."),
        tr("**What happens:** when you press START MEASUREMENT, the i1iSis "
           "starts up first. For some seconds its head moves and its rollers "
           "turn backward to clear any sheet left inside. Lay the sheet in "
           "only when ChromIQ asks. After that, a window opens only when you "
           "need to do something. The Measure tab's log shows what the i1iSis "
           "does."),
        tr("**To stop:** Stop ends as soon as the step under way is finished, "
           "and feeds the sheet out. To stop at once, switch the i1iSis off "
           "at its power switch."),
        tr("**What is sent to the instrument:** only the kinds of command "
           "seen in those recordings, with ChromIQ's own numbers for where to "
           "move and how far to read. It never writes anything into the "
           "i1iSis, and it keeps the reading head over the width of the "
           "widest sheet the model takes. Another model or firmware is tried "
           "with the closest settings, and the app log says so. ChromIQ works "
           "out the colours from the raw readings itself. You use it at your "
           "own risk."),
        tr("**If you try it,** please begin with an A4 or Letter chart, stay "
           "beside the instrument, and send us the app log. It keeps every "
           "command and answer, but never the serial number."),
        tr("**Default:** off. START MEASUREMENT then shows the steps for "
           "measuring the chart in i1Profiler.")))


def isis_consent_text() -> str:
    """What the window asks when "X-Rite i1iSis charts (beta)" is ticked."""
    return "\n\n".join((
        tr("You are switching on charts for the X-Rite i1iSis family. Here "
           "is what that means, in plain words."),
        tr("ChromIQ makes the charts, and i1Profiler measures them. This "
           "option on its own sends nothing to the instrument."),
        # Truthful since the drive sub-option exists (4.3.93 review): the
        # charts alone send nothing; the sub-option, ticked as well, does.
        tr("Its sub-option “Measure with the i1iSis from ChromIQ (first "
           "try)”, off by default, is different: only when you tick that as "
           "well does ChromIQ talk to the i1iSis over USB and measure the "
           "chart itself, without i1Profiler. Its own help says how."),
        tr("•  The layout follows X-Rite's published chart design rules and "
           "the layout i1Profiler 3.8.8 computes for the same settings. Both "
           "were checked carefully, but without an instrument.\n\n"
           "•  Nobody on the ChromIQ team owns an i1iSis. A tester has "
           "measured ChromIQ charts on a real i1iSis XL with i1Profiler; other "
           "models and paper sizes have not been tried yet, and owners who try "
           "them are the first to test them.\n\n"
           "•  You can switch this off again at any time, and ChromIQ then "
           "works as before."),
        tr("Please read this part carefully: this is a beta, and using it is "
           "at your own risk. If i1Profiler or the instrument refuses a "
           "chart, or anything behaves in a way you do not expect, please "
           "tell us what you saw in the project's GitHub issues. Every report "
           "helps."),
        tr("Would you like to switch it on?")))
