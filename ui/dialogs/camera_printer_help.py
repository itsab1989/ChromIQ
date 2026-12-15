# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""The texts of "Printer profile measured with a camera" (a Beta, 4.3.107,
`workflow.camera_printer.support`): the two usage scenarios' part of the
"Usage scenario" (i) in the scanner and camera window, and the paragraphs the
one camera switch's (i) and its question window use (since 4.3.108 in
`ui.dialogs.camera_beta_help`).

Basti's rule: a control row is a label, the control and an (i); everything it
means is said here, never under the control. The limits are stated as
DESIGN §3c states them, and nothing here sends anybody towards the feature.
"""
from __future__ import annotations

from core.i18n import tr


# ------------------------------------------- the everyday entries (4.3.112)
# With the camera Beta on, the list tells the scanner and the camera apart
# (approved by Basti on 2026-12-15): the first entry is the scanner's, and
# the camera's everyday entry opens the camera block. With the Beta off the
# first entry keeps its old words, byte for byte.
def scanner_everyday_label() -> str:
    """The first entry's name while the camera Beta is on."""
    return tr("A profile for my scanner, for everyday scanning")


def scanner_everyday_gloss() -> str:
    return tr("The usual choice for a scanner. Scans open looking right.")


def scanner_everyday_detail() -> str:
    return tr("Scans open looking right, with your target's white as white. "
              "This is the usual choice for a scanner, and ChromIQ sets the "
              "profile type, the quality and the white point from the size "
              "of your target.")


def camera_everyday_label() -> str:
    """The camera's everyday entry, the first of the camera entries."""
    return tr("A profile for my camera, for everyday photos")


def camera_everyday_gloss() -> str:
    return tr("The usual choice for a camera. Photos open looking right.")


def camera_everyday_detail() -> str:
    return tr("Photos open looking right, with your target's white as white. "
              "This is the usual choice for a camera, and ChromIQ sets the "
              "profile type, the quality and the white point from the size "
              "of your target, just as for a scanner. The rows under “For "
              "camera photos”, such as lens distortion, light fall-off "
              "correction and a DCP profile for raw photos, are shown with "
              "this entry.")


def camera_everyday_subtitle() -> str:
    """The line under the window's title in the camera's everyday entry."""
    return tr("Turn a photo of a target into a colour profile for your "
              "camera, so your photos open looking right.")


def camera_reference_subtitle() -> str:
    """The line under the window's title in "A profile for my camera, so it
    can stand in for a measuring instrument" (it read the camera printer
    line until 4.3.112)."""
    return tr("Turn a photo of a chart you printed and measured once with "
              "your spectrophotometer into a profile of your camera that "
              "can stand in for a measuring instrument.")


def camera_group_line() -> str:
    """The "For camera photos" group's line in the camera entries, where
    the scanner entries do not show the group at all."""
    return tr("Meant for photos taken with a camera. The scanner scenarios "
              "do not use these settings.")


def camera_reference_label() -> str:
    """The first camera scenario's name in the Usage scenario list."""
    return tr("A profile for my camera, so it can stand in for a measuring "
              "instrument")


def camera_printer_label() -> str:
    """The second camera scenario's name in the Usage scenario list."""
    return tr("A profile for my printer, measured with this camera")


def what_to_expect() -> str:
    """The limits, as DESIGN §3c words them. Used in the Preferences (i),
    the consent window and the Usage scenario (i)."""
    return tr(
        "What to expect: in simulations under good conditions, a printer "
        "profile measured this way came within about 0.5 ΔE2000 on average, "
        "and about 1 to 1.5 for the worst colours, of one measured with a "
        "spectrophotometer. That is a best case. Glare, uneven light, halogen "
        "light and papers with optical brighteners make it worse, and a real "
        "setup will not reach it without care. It is not meant for proofing "
        "or contract work. A bought chart (ColorChecker, IT8) as the "
        "reference is about three times less accurate.")


def what_you_need() -> str:
    return tr(
        "You need a spectrophotometer once, for the reference. Your camera "
        "reference is valid for one camera, lens and light; ChromIQ warns "
        "when a photo differs, but it cannot check everything.")


def how_it_works() -> str:
    return tr(
        "Your camera measures a chart instead of a spectrophotometer. It "
        "takes two steps. Once, you photograph a chart printed on this "
        "printer that you also measured with a spectrophotometer, so ChromIQ "
        "learns how your camera sees your inks. After that, the camera can "
        "measure further charts with the same inks.")


def scenario_detail() -> "list[tuple[str, str]]":
    """(label, full text) of the three camera entries, for the Usage
    scenario (i). Appended to its existing text as new keys, never edited
    into it (the WHICH_CHART_HELP rule)."""
    return [
        (camera_everyday_label(), camera_everyday_detail()),
        (camera_reference_label(),
         tr("Step 1 of a printer profile measured with a camera. Pick a run "
            "whose chart you printed and measured once with your "
            "spectrophotometer, and a photo of that chart. ChromIQ builds a "
            "camera reference from it: a profile of your camera that reports "
            "the colour that is really there (the XYZ look-up table, Quality "
            "“High” and “Force Absolute Colorimetric (-ua)”). It is saved in "
            "the run's “camera” folder, and the log says how close the camera "
            "came to your spectrophotometer on patches it was not fitted to.")
         + "\n\n" + how_it_works() + "\n\n" + what_to_expect() + "\n\n"
         + what_you_need()),
        (camera_printer_label(),
         tr("Step 2. Print a new run's chart on the same printer, paper and "
            "inks, photograph it the way you photographed the reference, and "
            "pick that run. “Camera profile (.icc)” is filled in with this "
            "project's camera reference; you can pick another one. ChromIQ "
            "measures the chart with the camera, evens out the light the same "
            "way as for the reference, and builds the printer profile, as for "
            "a scanner. The measurement also goes to the run, so you can build "
            "the profile again in the Build Profile tab. The run the camera "
            "reference was made from never receives a camera measurement.")),
    ]


# ------------------------------------------------------------ the window
def light_label() -> str:
    """The "Light on the chart" row's label (both camera scenarios)."""
    return tr("Light on the chart:")


def light_choices() -> "list[tuple[str, str]]":
    """(stored key, text) of the light row; nothing is chosen at first."""
    from workflow.camera_printer import reference as R
    return [
        (R.LIGHT_DAYLIGHT, tr("Daylight or flash")),
        (R.LIGHT_LED_HIGH_CRI,
         tr("LED with high colour rendering (CRI 90 or more)")),
        (R.LIGHT_LED_OTHER, tr("Other LED")),
        (R.LIGHT_HALOGEN, tr("Halogen or tungsten")),
    ]


def light_name(key: str) -> str:
    return dict(light_choices()).get(key, key)


def light_placeholder() -> str:
    return tr("Choose the light the chart was photographed under")


def light_help() -> "tuple[str, str]":
    return (tr("Light on the chart"), tr(
        "The light the chart was photographed under. ChromIQ keeps it with "
        "your camera reference, and when you measure a chart with the camera "
        "it warns you if that photo was taken under other light, because a "
        "camera reference is only right for the light it was made under.\n\n"
        "Daylight-like light is best: daylight, a flash, or LED lamps with a "
        "high colour rendering (CRI 90 or more). Other LEDs work when you use "
        "the same lamps for the reference and for every chart. Halogen or "
        "tungsten light makes a camera tell colours apart less well; in "
        "tests the error was up to twice as large.\n\n"
        "Light the chart from two sides at about 45 degrees, so there is no "
        "glare on the patches, and keep the lamps where they are between the "
        "reference photo and the later ones."))


def camera_profile_label() -> str:
    """The printer box's profile row, in the camera printer scenario."""
    return tr("Camera profile (.icc):")


def camera_profile_placeholder() -> str:
    return tr("Pick your camera reference (.icc)…")


def camera_profile_help() -> "tuple[str, str]":
    return (tr("Camera profile"), tr(
        "The camera reference this chart is measured through: the profile "
        "of your camera that you built with “A profile for my camera, so it "
        "can stand in for a measuring instrument”, from a chart printed on "
        "this printer and measured once with your spectrophotometer.\n\n"
        "ChromIQ fills this in with the newest camera reference of this "
        "project. You can pick another one with the folder button, also one "
        "from another project; ChromIQ then warns you if it was made on "
        "another paper or with another camera, lens or light.\n\n"
        "A camera reference is saved in the “camera” folder of the run it "
        "was made from, as “<chart name> camera reference.icc”."))


def go_to_build_profile() -> str:
    return tr("Go to Build Profile")


def measure_eyebrow() -> str:
    return tr("MEASURE · PRINTER PROFILE FROM A PHOTO")
