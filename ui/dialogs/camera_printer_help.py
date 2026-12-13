# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""The texts of "Printer profile measured with a camera" (a Beta, 4.3.107,
`workflow.camera_printer.support`): the switch's (i) in Preferences > Beta,
the window that asks before it is switched on, and the two usage scenarios'
part of the "Usage scenario" (i) in the scanner and camera window.

Basti's rule: a control row is a label, the control and an (i); everything it
means is said here, never under the control. The limits are stated as
DESIGN §3c states them, and nothing here sends anybody towards the feature.
"""
from __future__ import annotations

from core.i18n import tr


def switch_label() -> str:
    """The row's text in Preferences > Beta."""
    return tr("Printer profile measured with a camera (beta)")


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
    """(label, full text) of the two camera scenarios, for the Usage scenario
    (i). Appended to its existing text as new keys, never edited into it (the
    WHICH_CHART_HELP rule)."""
    return [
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
            "way as for the reference, and gives the measurement to the run. "
            "You then build the printer profile in the Build Profile tab, as "
            "for any run.")),
    ]


def camera_printer_beta_help() -> str:
    """The (i) of the switch in Preferences > Beta."""
    return "\n\n".join((
        tr("With this on, the Usage scenario list in Tools > Build profile "
           "with scanner or camera gets two more entries, below the three it "
           "always has: “A profile for my camera, so it can stand in for a "
           "measuring instrument” and “A profile for my printer, measured "
           "with this camera”. Nothing else changes, and the three entries "
           "above them work exactly as before."),
        how_it_works(),
        tr("Inside these two entries the window reads raw photos and offers "
           "the light fall-off and lens rows, even while the “DCP camera "
           "profiles” and “Frame for camera photos” Betas are off. Everywhere "
           "else those stay under their own switches."),
        what_to_expect(),
        what_you_need(),
        tr("The guide “A printer profile measured with a camera” in ChromIQ's "
           "documentation walks through every step with pictures."),
        tr("Takes effect after you restart ChromIQ."),
    ))


def camera_printer_consent_text() -> str:
    """What the window asks when the switch is ticked."""
    return "\n\n".join((
        tr("You are switching on printer profiles measured with a camera. "
           "Here is what that means, in plain words."),
        how_it_works(),
        "•  " + what_to_expect() + "\n\n•  " + what_you_need() + "\n\n•  "
        + tr("You can switch this off again at any time, and ChromIQ then "
             "works as before. Measurements made with it stay in their runs "
             "and still build."),
        tr("Please read this part carefully: this is a beta, and using it is "
           "at your own risk. The accuracy figures come from simulations, not "
           "yet from real photos. If anything behaves in a way you do not "
           "expect, please tell us what you saw in the project's GitHub "
           "issues. Every report helps."),
        tr("Would you like to switch it on?"),
    ))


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


def camera_printer_checkbox() -> str:
    """The printer tick's words while the camera printer scenario is on."""
    return tr("Profile my printer from this photo (camera as the instrument)")


def reference_button() -> str:
    """The build button in the camera reference scenario."""
    return tr("Build camera reference")


def measure_button() -> str:
    """The build button in the camera printer scenario."""
    return tr("Measure with the camera")


def go_to_build_profile() -> str:
    return tr("Go to Build Profile")


def measure_eyebrow() -> str:
    return tr("MEASURE · PRINTER CHART WITH A CAMERA")
