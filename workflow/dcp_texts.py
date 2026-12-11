# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the ChromIQ authors. Part of ChromIQ (https://github.com/itsab1989/ChromIQ).
"""The words of the DCP camera profile Beta (workflow/dcp_profile.py), in one place.

Every row of the scanner window's DCP block is a label, a control and an ⓘ
(Basti's rule: no hints or notes in the panel). What a user needs to know lives
in the ⓘ windows here, and each sentence was checked against what
``dcp_profile`` and the scanner window really do.
"""
from __future__ import annotations

from core.i18n import tr


def beta_switch_label() -> str:
    return tr("DCP camera profiles in the scanner and camera tool (beta)")


def beta_switch_help() -> "tuple[str, str]":
    return tr("DCP camera profiles (beta)"), "\n\n".join((
        tr("With this on, Tools > Build profile with scanner or camera can also "
           "write a DCP camera profile next to the ICC profile it builds. DCP "
           "(DNG Camera Profile) is the profile format of Adobe Lightroom, Adobe "
           "Camera Raw (in Photoshop and Bridge) and RawTherapee, and it is made "
           "for raw photos. Capture One does not use DCP files: it uses ICC "
           "profiles, which the window keeps building exactly as before."),
        tr("Three rows appear in that window when you build a profile for a "
           "scanner or camera: Profile format, Camera model name and Light on "
           "the target. Each has its own ⓘ that explains what to put there and "
           "which photo a DCP needs."),
        tr("What this version makes: a matrix profile for one light. ChromIQ "
           "works out the two colour matrices a DCP carries from the patches of "
           "your chart. It does not make the finer colour table some programs "
           "add to a DCP, and it does not yet make a profile for two lights (two "
           "photos, for example daylight and tungsten), which is what lets a DCP "
           "follow a change of light most closely."),
        tr("How it was checked: the files were read back by ExifTool and by "
           "DCamProf, a free camera profiling program, a test image made from a "
           "known camera's colours gave that camera's colours back, and Adobe "
           "Camera Raw listed the profile and used it on a raw photo from the "
           "camera it names. It has not yet been tried on a chart photographed "
           "by a user, so check your first profile on a photo you know before "
           "you rely on it, and tell us on GitHub how it went."),
        tr("With this off (the default) the window looks and works exactly as "
           "before and no DCP file is written. The change takes effect the next "
           "time the scanner and camera window is opened."),
        tr("**Default:** off"),
    ))


def format_label() -> str:
    return tr("Profile format:")


def format_choices() -> "list[tuple[str, str]]":
    from workflow.dcp_profile import FORMAT_ICC, FORMAT_ICC_DCP
    return [(FORMAT_ICC, tr("ICC profile")),
            (FORMAT_ICC_DCP, tr("ICC profile and DCP camera profile"))]


def format_help() -> "tuple[str, str]":
    return tr("Profile format"), "\n\n".join((
        tr("Which profile files ChromIQ writes when you press the build button."),
        tr("ICC profile: the profile this window has always built. Use it in "
           "Capture One, Photoshop, your scanning software and any other "
           "colour-managed program that takes an ICC input profile."),
        tr("ICC profile and DCP camera profile: the same ICC profile, and next to "
           "it a DCP file with the same name. DCP (DNG Camera Profile) is Adobe's "
           "profile format for raw photos. Adobe Lightroom, Adobe Camera Raw (in "
           "Photoshop and Bridge) and RawTherapee use it. Capture One does not: "
           "it uses the ICC profile."),
        tr("A DCP belongs to raw files, so it has to be made from a photo that "
           "still has the camera's own colours:"),
        tr("• Photograph the chart in raw, evenly lit and without glare, so that "
           "it fills most of the picture. Expose it so that the white patch is "
           "bright but not clipped.\n"
           "• A custom white balance set in the camera on a grey card is good "
           "practice, but it does not change the raw numbers the profile is made "
           "from.\n"
           "• Turn the raw file into a 16-bit TIFF that is linear (no tone curve, "
           "gamma 1.0), stays in the camera's own colours (no conversion to a "
           "colour space) and has NO white balance applied. With dcraw that is: "
           "dcraw -v -r 1 1 1 1 -o 0 -H 0 -T -6 -W -g 1 1 yourphoto. Such a TIFF "
           "looks dark and green, and that is right.\n"
           "• Load that TIFF in this window as the scan."),
        tr("When the chart has grey patches from dark to light, as almost every "
           "chart has, ChromIQ checks them. If the photo is not linear, it writes "
           "no DCP and says why in the log. The ICC profile is built as always."),
        tr("Installing the DCP:\n"
           "• Lightroom and Camera Raw: quit them, copy the .dcp file into the "
           "CameraProfiles folder (on a Mac: "
           "~/Library/Application Support/Adobe/CameraRaw/CameraProfiles, on "
           "Windows: C:\\Users\\<you>\\AppData\\Roaming\\Adobe\\CameraRaw\\CameraProfiles) "
           "and start them again. The "
           "profile then appears in the Profile browser for raw photos from that "
           "camera.\n"
           "• RawTherapee: on the Color tab, under Input Profile, choose Custom "
           "and pick the .dcp file."),
        tr("The DCP carries the Profile description above as its name, or the "
           "file name when the description is empty."),
    ))


def camera_label() -> str:
    return tr("Camera model name:")


def camera_help() -> "tuple[str, str]":
    return tr("Camera model name"), "\n\n".join((
        tr("The name of the camera the DCP is for, exactly as Lightroom and "
           "Camera Raw know it. They offer a DCP only for raw photos from the "
           "camera it names, so one wrong letter or space hides the profile."),
        tr("Where to find it: convert one raw photo from this camera with Adobe "
           "DNG Converter and read the Unique Camera Model of the DNG file, for "
           "example with ExifTool: exiftool -UniqueCameraModel photo.dng. Type "
           "it here exactly as shown, with the same capitals and spaces."),
        tr("RawTherapee lets you choose a DCP by hand, so there the name matters "
           "less, but it is still stored in the file."),
        tr("The name is needed only for the DCP. When it is empty, ChromIQ writes "
           "no DCP and says so in the log."),
    ))


def light_label() -> str:
    return tr("Light on the target:")


def light_choices() -> "list[tuple[str, str]]":
    return [("D50", tr("Daylight D50 (5000 K)")),
            ("D55", tr("Daylight D55 (5500 K)")),
            ("D65", tr("Daylight D65 (6500 K)")),
            ("A", tr("Tungsten, standard light A (2856 K)"))]


def light_name(key: str) -> str:
    return dict(light_choices()).get(key, key)


def light_help() -> "tuple[str, str]":
    return tr("Light on the target"), "\n\n".join((
        tr("The light the chart was photographed in. The DCP records it as its "
           "calibration light, and Lightroom and Camera Raw use it together with "
           "the profile's colour matrix to work out white balance temperatures."),
        tr("• Daylight D50, D55, D65: daylight, flash and daylight-balanced "
           "studio lamps. D55 (5500 K) suits most flash and direct sunlight, "
           "D65 (6500 K) an overcast sky or shade, D50 (5000 K) a 5000 K "
           "viewing booth.\n"
           "• Tungsten, standard light A: ordinary incandescent and halogen "
           "lamps, about 2856 K."),
        tr("Pick the one closest to your light. With the photo's own (As Shot) "
           "white balance, the colours the profile gives do not depend on this "
           "choice. The white balance temperature shown, and the colours you get "
           "when you set a temperature by hand, do."),
        tr("This version makes a profile for one light. Profiles for two lights "
           "(two photos, for example daylight and tungsten), which follow a "
           "change of light more closely, are not made yet."),
    ))


def failure_reason(code: str) -> str:
    """The reason M-SCAN-DCP-FAILED names, in words (never the internal code)."""
    if code == "no-camera-data":
        return tr("this read holds no camera values with measured colours")
    if code == "camera-not-ascii":
        return tr("the camera model name may only use the letters A to Z, "
                  "digits, spaces and punctuation, as camera names do")
    return tr("the colours of the patches gave no usable colour matrix")
