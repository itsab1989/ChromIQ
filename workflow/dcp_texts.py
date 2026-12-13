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

#: The official download pages the ⓘ windows and the unreadable-raw messages
#: link to (Basti, 2026-12-11: "give the users a hint or a link where to
#: download new versions"). Landing pages, never a versioned file, so they stay
#: right when a new version comes out. Each was opened on 2026-12-11 and is the
#: maker's own page: LibRaw's download page (Windows binaries, sources; its
#: macOS package holds only static libraries, which ChromIQ cannot load), the
#: LibRaw repository on GitHub (development versions), and Adobe's DNG
#: Converter page (macOS, Windows x64 and Windows ARM64 installers).
#: tests/test_dcp_raw_routes.py pins them.
LIBRAW_DOWNLOAD_URL = "https://www.libraw.org/download"
LIBRAW_GITHUB_URL = "https://github.com/LibRaw/LibRaw"
#: Homebrew, where a Mac gets a LibRaw it can load (round 3): its home page.
HOMEBREW_URL = "https://brew.sh"
DNG_CONVERTER_URL = "https://helpx.adobe.com/camera-raw/using/adobe-dng-converter.html"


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
        tr("With it on, that window also takes your camera's raw photo of the "
           "chart directly (CR3, CR2, NEF, ARW, RAF, RW2, ORF, PEF, DNG and "
           "most other raw formats): pick it as the scan and ChromIQ reads it "
           "itself, linear, in the camera's own colours, and fills in the "
           "camera's name. No other program and no command line is needed. "
           "This works for the ICC profile too, with or without a DCP: the "
           "ⓘ of Profile type then says why “Matrix only” suits a raw photo."),
        tr("For cameras newer than ChromIQ, Preferences > Paths gets a group "
           "“Raw photos” while this is on: there you can choose a newer LibRaw "
           "(the raw library ChromIQ uses), and ChromIQ finds Adobe's free DNG "
           "Converter by itself when it is installed and uses it for the raw "
           "files its LibRaw cannot read yet."),
        tr("Six rows appear in that window when you build a profile for a "
           "scanner or camera: Profile format, Camera model name, Light on the "
           "target, Second light from, Third light from and DCP colour table. Each has its own ⓘ "
           "that explains what to put there."),
        tr("What it makes: the two colour matrices a DCP carries, worked out "
           "from the patches of your chart; if you ask for it, a gently smoothed "
           "colour table on top; and if you photograph the chart under two "
           "lights (for example daylight and tungsten), one DCP that holds both, "
           "so that Lightroom and Camera Raw can follow a change of light. A "
           "third light can be added for Camera Raw and Lightroom (DNG 1.6)."),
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


def lens_tip() -> str:
    """How much of the picture the chart may fill, by lens (4.4.04, Basti and
    the requester of #223): the cautious "half or less" stays the default
    advice, and a good lens may take more."""
    return tr("With a good macro or normal lens at f/5.6 to f/8 the chart may "
              "fill more of the picture, up to about 80 %. With a zoom, a "
              "wide-angle lens or a recent lens that relies on correction in "
              "the camera or in software, keep it smaller.")


def _photo_bullets() -> str:
    """How to photograph and read the chart, as one block of bullets. With
    the frame for camera photos beta off it says, as before, that ChromIQ
    corrects neither lens distortion nor light fall-off; with it on, that
    this window can (4.3.105 review A2: the help said both at once)."""
    from workflow.camera_frame.support import camera_frame_enabled
    if not camera_frame_enabled():
        return (
            tr("• Photograph the chart in raw, evenly lit and without glare. Put "
               "it in the middle of the picture, square-on, and let it fill about "
               "half of the picture's width or less: a lens darkens the picture and "
               "bends straight lines most toward the corners. A normal or slightly "
               "long lens (about 50 to 100 mm on a full-frame camera) at about f/8 "
               "works well. Expose it so that the white patch is bright but not "
               "clipped.\n"
               "• ChromIQ does not correct lens distortion or light that falls off "
               "toward the corners. On a chart with a frame for camera photos or a "
               "centre cross, the log says how even the light was after the chart "
               "has been read.\n"
               "• A custom white balance set in the camera on a grey card is good "
               "practice, but it does not change the raw numbers the profile is made "
               "from.\n"
               "• Pick the raw file itself as the scan in this window. ChromIQ reads "
               "it the way a DCP needs: linear, in the camera's own colours and with "
               "no white balance. It keeps what it read as a TIFF in a working folder "
               "of its own while this window is open, never in your photo's folder, "
               "and shows that in the preview. "
               "In the preview it is white balanced and brightened, so that "
               "you can see the patches and the grid; that is only for the "
               "screen, and the profile is made from the unchanged values.\n"
               "• If your camera is newer than ChromIQ's raw reader, install "
               "Adobe's free DNG Converter: ChromIQ then uses it by itself for the "
               "photos it cannot read, in the background. Or choose a newer LibRaw. "
               "Both are explained in Preferences > Paths, under “Raw photos”.\n"
               "• A 16-bit TIFF from another raw program also works, as long as it "
               "is linear (no tone curve), in the camera's own colours and not white "
               "balanced."))
    return (
        tr("• Photograph the chart in raw, evenly lit and without glare. Put "
           "it in the middle of the picture, square-on, and let it fill about "
           "half of the picture's width or less: a lens darkens the picture and "
           "bends straight lines most toward the corners. A normal or slightly "
           "long lens (about 50 to 100 mm on a full-frame camera) at about f/8 "
           "works well. Expose it so that the white patch is bright but not "
           "clipped.\n"
           "• This window can correct both lens distortion and light that "
           "falls off toward the corners, under the photo: “Lens distortion” "
           "straightens the photo before you place the grid on it, and “Light "
           "fall-off correction” evens out the light before the profile is "
           "built. Each has its own ⓘ. On a chart with a frame for camera "
           "photos or a centre cross, the log says how even the light was "
           "after the chart has been read.\n"
           "• A custom white balance set in the camera on a grey card is good "
           "practice, but it does not change the raw numbers the profile is made "
           "from.\n"
           "• Pick the raw file itself as the scan in this window. ChromIQ reads "
           "it the way a DCP needs: linear, in the camera's own colours and with "
           "no white balance. It keeps what it read as a TIFF in a working folder "
           "of its own while this window is open, never in your photo's folder, "
           "and shows that in the preview. "
           "In the preview it is white balanced and brightened, so that "
           "you can see the patches and the grid; that is only for the "
           "screen, and the profile is made from the unchanged values.\n"
           "• If your camera is newer than ChromIQ's raw reader, install "
           "Adobe's free DNG Converter: ChromIQ then uses it by itself for the "
           "photos it cannot read, in the background. Or choose a newer LibRaw. "
           "Both are explained in Preferences > Paths, under “Raw photos”.\n"
           "• A 16-bit TIFF from another raw program also works, as long as it "
           "is linear (no tone curve), in the camera's own colours and not white "
           "balanced."))


def format_help() -> "tuple[str, str]":
    return tr("Profile format"), "\n\n".join((
        tr("Which profile files ChromIQ writes when you press the build button."),
        tr("ICC profile: the profile this window has always built. It fits "
           "pictures made the same way as the one it was built from: use it "
           "in your scanning software, Photoshop or any other colour-managed "
           "program that takes an ICC input profile for such pictures. For a "
           "raw program, see “Using the profiles in your raw program” below: "
           "an ICC profile built from a raw photo that ChromIQ reads itself "
           "does not fit Capture One, RawTherapee or darktable."),
        tr("ICC profile and DCP camera profile: the same ICC profile, and next to "
           "it a DCP file with the same name. DCP (DNG Camera Profile) is Adobe's "
           "profile format for raw photos. Adobe Lightroom, Adobe Camera Raw (in "
           "Photoshop and Bridge) and RawTherapee use it. Capture One does not: "
           "it uses the ICC profile."),
        tr("A DCP belongs to raw files, so it has to be made from a photo that "
           "still has the camera's own colours:"),
        _photo_bullets(),
        lens_tip(),
        tr("When the chart has grey patches from dark to light, as almost every "
           "chart has, ChromIQ checks them. If the photo is not linear, it writes "
           "no DCP and says why in the log. The ICC profile is built as always."),
        programs_help(),
        tr("The DCP carries the Profile description above as its name, or the "
           "file name when the description is empty."),
    ))


def programs_help() -> str:
    """How each raw program takes the profiles (4.3.105; rewritten after the
    review, A2). WHAT EACH PROGRAM FEEDS ITS PROFILE, from its own
    documentation (checked 2026-12-13):

    * ChromIQ's own raw read (`workflow.libraw_capi`): linear, camera colours
      (no matrix), every channel multiplier 1 (no white balance). A DCP is
      defined on exactly that data, so the DCP fits Lightroom, Camera Raw and
      RawTherapee. The ICC made from it maps UNBALANCED camera colours.
    * Capture One applies an ICC input profile after its white balance and
      part of its curve (DCamProf manual, "White balance and camera
      profiles", "Capture One and curves"); a profile for it is built from a
      TIFF exported by Capture One with ICC Profile "No Color Correction",
      Curve "Linear Response" and "Embed camera profile" (DCamProf manual;
      Calibrite's Capture One ICC guide). The curve stays at "Linear
      Response" while the profile is used: Capture One applies its curve
      before the ICC, so another curve feeds the profile other values than it
      was measured on (DCamProf manual; Calibrite's guide sets it back to
      Auto, which contradicts that). The TIFF is white balanced, so it makes
      an ICC profile only: a DCP is defined on unbalanced camera colours.
    * RawTherapee: "For ICC profiles you should export with white balance
      applied" (RawPedia, Color Management, Save Reference Image).
    * darktable white balances in its white balance module before the input
      color profile (darktable manual, white balance); its manual gives no
      way to make an input ICC and steers to the color calibration module's
      colour checker instead. So: no ICC advice for darktable. (With its
      white balance set to neutral, coefficients 1, the ICC would fit; that
      is not how darktable is normally used, so the text says "usual".)
    """
    return "\n".join((
        tr("Using the profiles in your raw program:\n"
        "• Lightroom Classic, Lightroom and Camera Raw (in Photoshop and "
        "Bridge) use the DCP. After the build, press “Install DCP (Lightroom "
        "/ Camera Raw)”, or copy the .dcp file yourself into the "
        "CameraProfiles folder (on a Mac: "
        "~/Library/Application Support/Adobe/CameraRaw/CameraProfiles, on "
        "Windows: C:\\Users\\<you>\\AppData\\Roaming\\Adobe\\CameraRaw\\CameraProfiles). "
        "Then restart them: the profile appears in the Profile browser, for "
        "raw photos from that camera, under its name. These programs do not "
        "run on Linux, so there is no button there.\n"
        "• RawTherapee: on the Color tab, under Input Profile, choose Custom "
        "and pick the .dcp file. Use the DCP there, not the ICC profile: "
        "RawTherapee's own manual asks for an ICC input profile made from its "
        "“Save Reference Image” with white balance applied, and the ICC "
        "profile built here from the raw file has none."),
        *capture_one_help(),
        tr("• darktable white balances a photo before its input color profile, "
        "so an ICC profile built here from the raw file does not fit it "
        "either with its usual white balance, and darktable's manual describes no way to make one. "
        "darktable's own color calibration module can be matched to a "
        "colour chart instead: see “extracting settings using a color "
        "checker” in darktable's manual."),
    ))


#: ChromIQ's guides page, where the Capture One style and export recipe are
#: (docs/guides/presets/capture-one, from 4.3.106).
GUIDES_URL = "https://github.com/itsab1989/ChromIQ/tree/master/docs/guides"


def capture_one_help() -> "list[str]":
    """The Capture One part of :func:`programs_help`, one line per step.

    CHECKED IN CAPTURE ONE PRO 16.9.2 (4.3.106, on screen, German interface;
    ~/Desktop/ChromIQ-work/2026-12-13_c1_test/RESULTS.md). The names are
    Capture One's own: English from its language files, and every
    translation uses the name Capture One shows in that language (its
    ``*.lproj`` files; German also seen on screen). "No color correction"
    is the name of a profile and is not translated by Capture One. It is
    listed under Effects only after Show All; "Embed camera profile" in the
    export recipe likewise. A newly installed profile appears only after a
    restart, under Show All > Other, by its file name. The button is
    "Install profile" here (`ScannerProfileDialog._offer_install`): it reads
    "Install ICC profile" only when a DCP was built too, and these steps
    choose the Profile format "ICC profile"."""
    return [
        tr("• Capture One uses ICC profiles, but it applies them after its own "
           "white balance and part of its own tone curve, so an ICC profile "
           "built here from the raw file does not fit it. Make the profile "
           "from Capture One's own picture of the chart instead, in five "
           "steps:"),
        tr("1. Open the chart photo in Capture One. In Base Characteristics, "
           "open the ICC Profile list, choose “Show All” and then “No color "
           "correction”, which is listed under “Effects”. Set Curve to "
           "“Linear Response”."),
        tr("2. A chart with several pages: set this on the photo of one page, "
           "choose Adjustments > Copy Adjustments, select the photos of the "
           "other pages and choose Adjustments > Apply Adjustments."),
        tr("3. Export the photos with one export recipe: TIFF, 16 bit, "
           "uncompressed, and in the recipe's ICC Profile list “Embed camera "
           "profile”, which is also listed only after “Show All”."),
        tr("4. Pick the TIFF of each page here as the scan, choose “ICC "
           "profile” as the Profile format (this TIFF is white balanced, and "
           "a DCP needs a picture that is not) and build."),
        tr("5. Press “Install profile”. Then quit Capture One and start it "
           "again: it lists a new profile only after a restart. Choose the "
           "profile in Base Characteristics > ICC Profile > Show All > "
           "Other, where it is listed under its file name."),
        tr("Keep the Curve at “Linear Response” while you use the profile: "
           "Capture One applies its curve before the profile, so another "
           "curve gives the profile other values than the ones it was "
           "measured on. This profile fits Capture One only."),
        tr("If you like, two ready-made Capture One files do steps 1 and 3 for "
           "you: the style “ChromIQ profiling” and the export recipe “ChromIQ "
           "profiling TIFF”, on ChromIQ's guides page ({url}, in the folder "
           "presets/capture-one). To install the style, click “…” in the "
           "Styles and Presets tool and choose “Import Styles and Style "
           "Brushes…”. To install the recipe on a Mac, quit Capture One and "
           "copy its .xml file into ~/Library/Application Support/Capture "
           "One/Recipes165 (the folder of Capture One 16.9).").format(
               url=GUIDES_URL),
    ]


def install_dcp_button() -> str:
    return tr("Install DCP (Lightroom / Camera Raw)")


def install_dcp_tip(folder: str) -> str:
    return tr("Copy the DCP camera profile just built into the camera "
              "profiles folder of Lightroom and Camera Raw ({dir}). Restart "
              "Lightroom or Photoshop to see it.").format(dir=folder)


def install_dcp_done(path: str, name: str) -> str:
    return tr("[OK] DCP camera profile installed: {p}\nRestart Lightroom or "
              "Photoshop: it appears in the Profile browser under "
              "“{name}”, for raw photos from this camera.").format(
                  p=path, name=name)


def install_dcp_failed(error: str) -> str:
    return tr("Installing the DCP camera profile failed: {e}").format(e=error)


def camera_label() -> str:
    return tr("Camera model name:")


def camera_help() -> "tuple[str, str]":
    return tr("Camera model name"), "\n\n".join((
        tr("The name of the camera the DCP is for, exactly as Lightroom and "
           "Camera Raw know it. They offer a DCP only for raw photos from the "
           "camera it names, so one wrong letter or space hides the profile."),
        tr("When you pick a raw photo as the scan, ChromIQ fills this in from the "
           "file. A DNG names its camera itself. For other raw files, ChromIQ "
           "takes the name from Adobe's own camera profiles when Lightroom or "
           "Camera Raw is installed on this computer, and otherwise from the "
           "make and model the raw reader finds, which is almost always the "
           "name Adobe uses."),
        tr("To check it: after installing the DCP, open a raw photo from this "
           "camera in Camera Raw or Lightroom. If the DCP's name is listed in "
           "the Profile browser, the camera name is right. If it is not, the "
           "name differs from Adobe's: convert one photo with Adobe DNG "
           "Converter and pick the DNG here, and ChromIQ fills in Adobe's exact "
           "name (the one Adobe also uses for its “Adobe Standard” profile of "
           "that camera). You can always change what ChromIQ filled in."),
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
        tr("For a DCP that holds two or three lights, see the ⓘ of “Second "
           "light from” and “Third light from”."),
    ))


def second_label() -> str:
    return tr("Second light from:")


def second_help() -> "tuple[str, str]":
    return tr("Second light from"), "\n\n".join((
        tr("Optional. Leave it empty for a DCP with one light, which is all most "
           "people need."),
        tr("A DCP can hold two lights, usually a warm one (tungsten) and a "
           "daylight one. Lightroom and Camera Raw then blend between the two "
           "for each photo's white balance, so the colours stay right from "
           "lamplight to daylight."),
        tr("**Step by step:**\n"
           "1. Photograph the chart in the first light, for example tungsten "
           "lamps, and in the second light, for example daylight. Same camera, "
           "same chart; the time and place do not matter.\n"
           "2. Load the first photo here, set “Light on the target” to its "
           "light, leave this field empty and build. ChromIQ writes a DCP for "
           "that one light into the photo's folder, with the same name as the "
           "profile and the ending .dcp, and keeps the reading of the chart "
           "next to it. That DCP already works on its own.\n"
           "3. Load the second photo, set “Light on the target” to the second "
           "light, and with the folder button here pick the DCP from step 2.\n"
           "4. Build again. ChromIQ takes the readings of both photos and "
           "writes one DCP that holds both lights. Install that one."),
        tr("**Why one photo at a time:** each photo needs its grid placed on "
           "the chart and its reading checked, as any scan does, and you see "
           "how well the first light worked before you add the next. A photo "
           "added as an extra shot would be averaged with the first one, which "
           "is right for two photos in the same light and wrong for two "
           "different lights."),
        tr("ChromIQ checks that the DCP from step 2 is a one-light DCP made by "
           "ChromIQ with its reading next to it, for the same camera model name, "
           "with a different light and the same chart. If anything does not "
           "match, it writes no DCP and says why in the log. The ICC profile is "
           "built as usual either way."),
        tr("This is not saved with “Save as defaults”, because it belongs to one "
           "build, like the scan."),
    ))


def third_label() -> str:
    return tr("Third light from:")


def third_help() -> "tuple[str, str]":
    return tr("Third light from"), "\n\n".join((
        tr("Optional, and only possible when “Second light from” is set. Leave "
           "it empty unless you know you want it: two lights are enough for "
           "almost every camera."),
        tr("A third light gives Lightroom and Camera Raw one more point to blend "
           "from, for example daylight D50 between tungsten and daylight D65. "
           "Each photo's white balance is then matched to the closest of the "
           "three lights, or blended between them."),
        tr("**Step by step:**\n"
           "1. Build a one-light DCP from the photo of the first light and "
           "another from the photo of the second light, each with “Second "
           "light from” empty, as in steps 1 and 2 of the ⓘ of “Second light "
           "from”.\n"
           "2. Load the photo taken in the third light and set “Light on the "
           "target” to that light.\n"
           "3. Pick the first DCP under “Second light from” and the second DCP "
           "here.\n"
           "4. Build. ChromIQ writes one DCP that holds all three lights.\n"
           "All three photos must show the same chart, taken with the same "
           "camera, each in a different light."),
        tr("**Which programs use the third light:** current versions of Adobe "
           "Camera Raw and Lightroom (the third light came with DNG 1.6, in "
           "2021). ChromIQ checked it in Camera Raw in Photoshop. RawTherapee and DCamProf read "
           "such a DCP without trouble but use only its first two lights, and "
           "so do older versions of Camera Raw and Lightroom. ChromIQ therefore "
           "puts the warmest and the coolest light first, so that these "
           "programs still get the widest span, and writes the third light's "
           "data only when you give one: a DCP with one or two lights is "
           "exactly what it was before."),
        tr("Only the four lights in “Light on the target” can be used. A light "
           "of your own (a particular LED lamp, for example) would have to be "
           "measured with an instrument, and the chart's colours under it "
           "worked out from the chart's spectral data; ChromIQ does not do "
           "that yet."),
        tr("If two of the lights are close together (daylight D50 and D55), the "
           "DCP is still written, and the log says that one of the photos adds "
           "little."),
        tr("Not saved with “Save as defaults”, like the second light."),
    ))


def table_label() -> str:
    return tr("DCP colour table:")


def table_choices() -> "list[tuple[str, str]]":
    from workflow.dcp_profile import TABLE_HSM, TABLE_NONE
    return [(TABLE_NONE, tr("Matrix only")),
            (TABLE_HSM, tr("Matrix and colour table"))]


def table_help() -> "tuple[str, str]":
    return tr("DCP colour table"), "\n\n".join((
        tr("A matrix alone cannot follow every camera exactly: a few colours "
           "usually come out a little off. A colour table corrects them by "
           "nudging hue, saturation and brightness in small steps around the "
           "colour wheel. Adobe's own profiles carry one."),
        tr("• Matrix only: just the two colour matrices. Smooth and predictable, "
           "and the safe choice for a chart with few patches.\n"
           "• Matrix and colour table: the matrices plus a table fitted to your "
           "chart's patches. ChromIQ smooths it strongly, limits how far any "
           "colour can move, and leaves colours far from your patches alone, so "
           "that a 24-patch chart cannot bend the colours wildly. A table that "
           "would make the chart's worst patch worse is weakened, or left out "
           "altogether. The message after the build says how close the profile "
           "comes to the chart, table included, and ChromIQ's log says how much "
           "of the table was used."),
        tr("With two or three lights, each light gets its own table."),
        tr("**Default:** Matrix only"),
    ))


def raw_ptype_note() -> str:
    """The live note in front of the Profile type ⓘ while a raw photo is
    loaded (DCP Beta, #223)."""
    return tr("You loaded a raw photo, which ChromIQ reads linear: in the "
              "camera's own colours, with no white balance and no tone curve. "
              "“Matrix only” suits such data well: it builds a matrix profile "
              "whose tone curves are straight lines (linear), so nothing bends "
              "the photo's brightness steps. “Shaper + matrix” works too; it "
              "fits its own tone curves to the chart's patches instead. The "
              "ICC profile is built from the raw photo like from any scan, "
              "with or without a DCP.")


def light_three(first: str, second: str, third: str) -> str:
    """The three lights of a three-light DCP, for the saved message."""
    return tr("{first}, {second} and {third}").format(
        first=light_name(first), second=light_name(second),
        third=light_name(third))


def light_pair(first: str, second: str) -> str:
    """Both lights of a two-light DCP, for the saved message."""
    return tr("{first} and {second}").format(first=light_name(first),
                                             second=light_name(second))


def failure_reason(code: str) -> str:
    """The reason M-SCAN-DCP-FAILED names, in words (never the internal code)."""
    if code == "no-camera-data":
        return tr("this read holds no camera values with measured colours")
    if code == "camera-not-ascii":
        return tr("the camera model name may only use the letters A to Z, "
                  "digits, spaces and punctuation, as camera names do")
    if code == "second-unreadable":
        return tr("the DCP picked under “Second light from” could not be read")
    if code == "second-not-one-light":
        return tr("the DCP picked under “Second light from” is not a one-light DCP "
                  "made by ChromIQ")
    if code == "second-no-reading":
        return tr("the reading of the chart is missing next to the DCP picked "
                  "under “Second light from” (ChromIQ keeps it there with the same "
                  "name and the ending .ti3)")
    if code == "second-other-camera":
        return tr("the DCP picked under “Second light from” is for another camera "
                  "model name")
    if code == "second-same-light":
        return tr("the DCP picked under “Second light from” was made for the same "
                  "light as this photo")
    if code == "second-other-chart":
        return tr("the DCP picked under “Second light from” was made from another "
                  "chart")
    if code == "third-without-second":
        return tr("a third light needs a second light first")
    if code == "third-unreadable":
        return tr("the DCP picked under “Third light from” could not be read")
    if code == "third-not-one-light":
        return tr("the DCP picked under “Third light from” is not a one-light DCP "
                  "made by ChromIQ")
    if code == "third-no-reading":
        return tr("the reading of the chart is missing next to the DCP picked "
                  "under “Third light from” (ChromIQ keeps it there with the same "
                  "name and the ending .ti3)")
    if code == "third-other-camera":
        return tr("the DCP picked under “Third light from” is for another camera "
                  "model name")
    if code == "third-same-light":
        return tr("the DCP picked under “Third light from” was made for the same "
                  "light as this photo or as the second light")
    if code == "third-other-chart":
        return tr("the DCP picked under “Third light from” was made from another "
                  "chart")
    return tr("the colours of the patches gave no usable colour matrix")


# ---------------------------------------------------------------- Preferences > Paths

def raw_group_title() -> str:
    return tr("Raw photos (DCP camera profiles beta)")


def libraw_label() -> str:
    return tr("Raw library (LibRaw):")


def libraw_placeholder(version: str) -> str:
    if version:
        return tr("the LibRaw that comes with ChromIQ ({version})").format(
            version=version)
    return tr("the LibRaw that comes with ChromIQ")


def libraw_help() -> "tuple[str, str]":
    return tr("Raw library (LibRaw)"), "\n\n".join((
        tr("ChromIQ reads raw photos with LibRaw, a free library for raw "
           "files, and a copy of it comes with ChromIQ. New cameras are added to "
           "LibRaw from time to time. With this field you can use a newer LibRaw "
           "as soon as it is out, without waiting for a new ChromIQ."),
        tr("Leave the field empty to use the LibRaw that comes with ChromIQ: "
           "that is the usual choice. To use another one, pick its library file "
           "with the folder button, or the folder that holds it."),
        tr("**Where to get it:**\n"
           "• Windows: on LibRaw's download page, "
           "<https://www.libraw.org/download>, take the “Windows binaries” zip "
           "file. Unpack it into a folder of your own (for example in your "
           "Documents) and pick the file libraw.dll in its bin folder. LibRaw "
           "makes it for 64-bit Intel and AMD processors.\n"
           "• macOS: the macOS zip file on LibRaw's download page holds only "
           "static libraries, which a program cannot load, so it does not help "
           "here. The library ChromIQ can use comes from Homebrew "
           "(<https://brew.sh>): after brew install libraw, pick the file "
           "libraw_r.dylib in /opt/homebrew/opt/libraw/lib (on an Intel Mac: "
           "/usr/local/opt/libraw/lib). That folder always holds Homebrew's "
           "current LibRaw, so brew upgrade libraw brings ChromIQ the newest "
           "cameras without a new ChromIQ. With MacPorts the file is in "
           "/opt/local/lib. Installing Homebrew means typing a command in the "
           "Terminal; if you would rather not, Adobe DNG Converter (below) is "
           "the easier way to newer cameras: install it and ChromIQ uses it by "
           "itself.\n"
           "• Linux: install LibRaw with your distribution's package manager "
           "(the package is usually called libraw followed by a number) and pick "
           "the file libraw_r.so in /usr/lib or in the folder your distribution "
           "uses for libraries."),
        tr("**Development versions:** LibRaw's newest work, often with the "
           "newest cameras, is on GitHub before it is released: "
           "<https://github.com/LibRaw/LibRaw>. You build it from its source "
           "code yourself, as the page explains. A development version is not "
           "finished and may read some photos wrongly, so you use it at your own "
           "risk. ChromIQ checks it as described below, but it cannot check "
           "every camera."),
        tr("**How ChromIQ checks it:** ChromIQ never loads a LibRaw into its own "
           "window. Every raw photo is read by a separate small ChromIQ process, "
           "and before that process uses a LibRaw you chose, it loads the "
           "library, asks for its version and reads a small test photo that "
           "comes with ChromIQ. If anything goes wrong, even if the library "
           "crashes or never finishes on your photo, only that small process "
           "ends: ChromIQ says so in the scanner and camera window and reads "
           "your photo with its own LibRaw instead. ChromIQ's log names the "
           "LibRaw version that read each photo."),
        tr("**Default:** empty (the LibRaw that comes with ChromIQ)"),
    ))


def converter_label() -> str:
    return tr("Adobe DNG Converter:")


def converter_placeholder(found: str) -> str:
    if found:
        return tr("found: {path}").format(path=found)
    return tr("not installed")


def converter_help() -> "tuple[str, str]":
    import sys
    if sys.platform == "win32":
        where = r"C:\Program Files\Adobe\Adobe DNG Converter"
    else:
        where = tr("the Applications folder")
    return tr("Adobe DNG Converter"), "\n\n".join((
        tr("Adobe DNG Converter is Adobe's free program that turns raw photos "
           "into DNG files. Adobe adds new cameras to it several times a year, "
           "often before LibRaw has them."),
        tr("When ChromIQ's LibRaw cannot read a raw photo, ChromIQ starts DNG "
           "Converter in the background (no window opens), lets it turn the "
           "photo into a DNG in a temporary folder of its own (never in your "
           "photo's folder, which may be a camera card), reads that DNG and "
           "deletes it again. Your photo itself is never changed."),
        tr("**Where to get it:** free from Adobe, for macOS and Windows: "
           "<https://helpx.adobe.com/camera-raw/using/adobe-dng-converter.html>. "
           "Download the installer for your computer (on Windows: x64 for Intel "
           "and AMD processors, ARM64 for ARM processors), run it and keep the "
           "place it suggests. ChromIQ does not include DNG Converter and never "
           "downloads it: you install it yourself, under Adobe's terms."),
        tr("**Where ChromIQ looks:** leave the field empty, and ChromIQ looks "
           "for it in {place} by itself. If you installed it somewhere else, "
           "pick the program with the folder button.").format(place=where),
        tr("**Linux:** Adobe makes no DNG Converter for Linux, so on Linux this "
           "way is not there. Use a newer LibRaw instead (see the ⓘ of “Raw "
           "library (LibRaw)”)."),
        tr("**Default:** empty (found by itself)"),
    ))


def route_label() -> str:
    return tr("Read raw photos with:")


def route_choices() -> "list[tuple[str, str]]":
    from workflow.raw_photo import ROUTE_BUILTIN_FIRST, ROUTE_CONVERTER_FIRST
    return [(ROUTE_BUILTIN_FIRST, tr("LibRaw first, then DNG Converter")),
            (ROUTE_CONVERTER_FIRST, tr("DNG Converter first, then LibRaw"))]


def route_help() -> "tuple[str, str]":
    return tr("Read raw photos with"), "\n\n".join((
        tr("Which way ChromIQ tries first when you pick a raw photo in the "
           "scanner and camera window."),
        tr("LibRaw first, then DNG Converter: ChromIQ reads the photo with "
           "LibRaw (the one you chose above, or its own) and starts Adobe DNG "
           "Converter only when LibRaw cannot read it. This is the quickest, and "
           "the right choice for almost every camera."),
        tr("DNG Converter first, then LibRaw: ChromIQ lets Adobe DNG Converter "
           "turn every raw photo into a DNG first and reads that. Choose it if "
           "LibRaw reads your camera's photos but you want them read as Adobe "
           "reads them. If DNG Converter is not installed or cannot read the "
           "photo, LibRaw reads it directly."),
        tr("**Default:** LibRaw first, then DNG Converter"),
    ))


# ---------------------------------------------------------------- the raw reader's words

def reader_name(via: str, version: str) -> str:
    """Which reader read a raw photo, for M-SCAN-RAW-READ."""
    version = (version or "").split("-")[0]
    if not version:                  # M-SCAN-RAW-READER-CRASHED: no version known
        return {"user-libraw": tr("the LibRaw you chose in Preferences"),
                "dng-converter": tr("Adobe DNG Converter"),
                }.get(via, tr("the LibRaw that comes with ChromIQ"))
    if via == "user-libraw":
        return tr("the LibRaw {version} you chose in Preferences").format(
            version=version)
    if via == "dng-converter":
        return tr("Adobe DNG Converter and LibRaw {version}").format(
            version=version)
    return tr("LibRaw {version}, which comes with ChromIQ").format(version=version)


def camera_found(name: str) -> str:
    if name:
        return tr("The camera model name was filled in as “{camera}”: check it "
                  "against the ⓘ of “Camera model name”.").format(camera=name)
    return tr("The raw file does not name its camera, so type the camera model "
              "name yourself.")
