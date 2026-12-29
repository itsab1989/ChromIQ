# ChromIQ FAQ

Short answers to questions people asked us, with a link to the guide that
has the details and the pictures. The guides are in
[docs/guides](guides/README.md). **Valid from ChromIQ 4.3.106.**

## Camera and scanner profiles

### Why does the ICC profile from my raw file not fit Capture One?

Capture One applies an ICC camera profile after its own white balance and part
of its own tone curve, while the ICC profile ChromIQ builds from the raw file
is made from the raw numbers, with no white balance. Build the profile from a
TIFF that Capture One exported with ICC Profile "No color correction" and Curve
"Linear Response" instead. See [Capture One](guides/capture-one.md).

### Where do I find my profile in Capture One?

Capture One lists a newly installed profile only after a restart. Then it is
under Base Characteristics > ICC Profile > Show All > Other, by its file name,
not under your camera. Keep the Curve at "Linear Response" while you use it.
See [Capture One, part C](guides/capture-one.md#c-install-the-profile-and-use-it-in-capture-one).

### Which profile do Lightroom and Camera Raw use, and where does it appear?

They use the DCP. Press "Install DCP (Lightroom / Camera Raw)", restart
Lightroom or Photoshop, and the profile is in the Profile list and the Profile
browser, for raw photos from that camera model only. See
[Lightroom and Camera Raw](guides/lightroom-camera-raw.md).

### What about RawTherapee and darktable?

RawTherapee: use the DCP (Color tab, Input Profile, Custom). darktable white
balances before its input profile, so neither file fits it; use darktable's own
color calibration module with a colour chart. See
[Camera profiles, part H](guides/camera-profiles.md#h-which-profile-for-which-raw-program).

### Should I build an ICC profile or a DCP?

It depends on the program that will use it: a DCP for Lightroom, Camera Raw and
RawTherapee, an ICC profile for Capture One (from its own TIFF) and for other
programs that take an ICC input profile. A DCP needs the raw file itself; an
ICC profile can be made from a raw file or a TIFF. See
[Camera profiles](guides/camera-profiles.md).

### Do I need a grey card, and does the white balance matter?

If you pick the raw file itself in ChromIQ (this needs the DCP option, see
the camera guide, part A), the white balance does not matter for the profile: ChromIQ reads raw files without white balance. If you give
ChromIQ a TIFF, its white balance goes into the profile, so set a custom white
balance from a grey or white card first. Either way, a photo of the card in the
same light is useful later. See
[Camera profiles, part C](guides/camera-profiles.md#c-print-measure-photograph).

### What do the light check numbers mean?

They are on a scale of 0 to 255: the white patches should average 180 to 242
(ideally about 235), lie within 3 of their average (even light), and have red,
green and blue within 3 of each other (neutral). For a raw file read by
ChromIQ, only the evenness is judged, within 3 % of the average. A middle grey should read
about 128, or about a fifth of the whites in a photo converted linear. See
[Camera profiles, part D](guides/camera-profiles.md#d-build-the-icc-profile-and-read-the-light-check).

### The light check says my Capture One TIFF is too bright. Is that right?

Since 4.3.106 ChromIQ judges a TIFF with its own colour profile on the sRGB
scale, and says so in the log. If the brightest whites are close to 255, lower
the exposure in Capture One by about a third of a stop and export again; if
they are clearly below, the warning is a cautious one and the profile is fine. See
[Capture One, part B](guides/capture-one.md#b-in-chromiq-build-the-profile-from-the-tiff).

### Can I use a chart with several pages?

Yes. In the scanner and camera window a Page list appears, and you pick the
photo or scan of each page for its page; one profile is built from all pages.
In Capture One, copy the settings from one page to the others with Adjustments
> Copy Adjustments and Apply Adjustments. See
[Capture One, step 3](guides/capture-one.md#step-3-a-chart-with-several-pages).

### Why is there no "Frame for camera photos" in Create Chart?

The frame and the centre cross need the ChromIQ layout engine: tick "Use the
ChromIQ layout engine instead of printtarg" in Create Chart > MANUAL, and the
group "Camera and scanner targets" appears (for the i1iO 2, i1iSis, FD-9, CR30
and Barbieri charts ChromIQ always uses its layout engine; for strip readers
of the DTP family the group is not offered). In a ChromIQ where the frame is
still a Beta, also switch on "Camera profiles (beta)" in Preferences > Beta
and restart. See
[Camera profiles, part B](guides/camera-profiles.md#b-make-the-chart-with-the-frame-and-the-centre-cross).

### Do I need a measuring instrument for a camera or scanner profile?

For a chart you make in ChromIQ, yes: the profile compares the photo or scan
with your instrument's measurement of the printed chart. Without an
instrument, use a bought target with its reference file ("A standard target I
own (IT8, ColorChecker…)" in the same window).

### My camera is too new: ChromIQ cannot read its raw files.

Install Adobe's free DNG Converter: ChromIQ then uses it by itself for the
photos it cannot read. Or choose a newer LibRaw in Preferences > Paths, under
"Raw photos". See [Camera profiles, part G](guides/camera-profiles.md#g-a-dcp-from-the-raw-file).

### What is the colour fringes (TCA) hint?

For a raw photo whose lens the lens database knows with colour fringe (TCA)
data, ChromIQ checks whether the
lens's red and blue fringes can reach into the part of a patch it reads. It is
only a hint: the profile is built as usual. Photograph the chart larger, away
from the corners, or use fewer, bigger patches. See
[Camera profiles, part F](guides/camera-profiles.md#f-the-colour-fringes-hint-tca).

## Charts and the app

### Why are GUIDED and MANUAL missing in Create Chart and Measure?

"Enable calibration options" is ticked in Preferences > General > Behaviour
(tab 4 then reads "4. Calibration & Profiling"). While it is on, ChromIQ shows
its expert layout and opens Create Chart and Measure on MANUAL. Untick it to
get GUIDED and MANUAL back; your projects are not changed.

### A guide tells me to switch on a Beta option, but my ChromIQ has no such switch.

Then the feature is already part of your ChromIQ: skip that step. Every guide
names the feature by what it does, so you can find it either way.

## Measuring instruments

### What are M0, M1 and M2, and which instruments give me all three?

They are three standard ways to measure the same print. They differ only in how much ultraviolet (UV) light falls on the paper: M0 is the instrument's own lamp, M1 is like daylight with its UV, and M2 has no UV. On paper with optical brighteners, the dyes that make it look whiter, the three give different values. On paper without them, they are nearly the same. **If you are unsure, use M0**, as most instruments always have.

- **X-Rite i1Pro 3:** gives all three from one pass over each strip, so it takes no extra time. ChromIQ saves all three, also in **Tools > Read single patches**. If you had closed Preferences with OK in a version before 4.3.138, the setting may still be off: open **Preferences > Measurement** and set "X-Rite i1Pro 3:" in the group "Save M0, M1 and M2" to "Always".
- **X-Rite i1Pro 2:** needs a second pass over each strip with its UV light, the dual scan. Choose M1 or M2 on the Measure tab, and ChromIQ guides you through it. [The guide](i1pro2_dual_scan.md) shows every step.
- **Other instruments**, such as the first i1Pro and the ColorMunki, measure in one way only.

When a measurement has all three, "Build from" in Build Profile lets you choose which one the profile is made from. If you change nothing there, it is made from the condition you measured in.

Calibration charts are always measured in one condition.

### Windows: i1Profiler and other programs find my instrument, but ChromIQ says "No measuring instrument was found".

On Windows, ArgyllCMS (which ChromIQ uses for every measurement) cannot read
most spectrophotometers through the manufacturer's driver. The i1Pro, i1Pro 2,
i1Pro 3, ColorMunki Photo / Design and i1Studio need ArgyllCMS's own USB
driver (libusb0). Programs such as i1Profiler use X-Rite's driver, which is
why they see the instrument and ChromIQ does not. Colorimeters such as the
i1Display Pro need no extra driver.

1. Plug the instrument in and close i1Profiler and any other measuring
   program.
2. In ChromIQ open **Preferences > General > ArgyllCMS Binaries >
   Instrument drivers…** (the button is only there on Windows).
3. Your instrument is listed with "driver not installed". Click
   **Install Driver** and accept the Windows prompt.
4. Unplug and replug the instrument, click **Check again**, and start the
   measurement again.

If your instrument is not in the list at all, click **My instrument is not
listed…** in the same window and ChromIQ offers the driver anyway.

From ChromIQ 4.3.114 the no-instrument window says this too, on Windows only:

![The no-instrument window on Windows, with the paragraph about the USB driver](forum_4414/4414-1-no-instrument-windows-en.png)

![The Instrument drivers window](forum_4414/4414-3-instrument-drivers-en.png)

Once ArgyllCMS's driver is installed, the instrument is bound to it, and
i1Profiler may no longer see it. To switch back, open Device Manager,
right-click the instrument, choose Update driver > Browse my computer >
Let me pick from a list, and pick X-Rite's driver (or ArgyllCMS's to come
back to ChromIQ). The ArgyllCMS documentation says that plugging the
instrument into a different USB port for each driver often saves the
switching.

If ChromIQ still finds nothing, open an issue with a picture of the
Instrument drivers window and the log file
`%LOCALAPPDATA%\ChromIQ\Logs\chromiq.log`.

### Windows: which USB driver does ChromIQ install, and how do I update it?

ChromIQ's **Instrument drivers…** button installs libusb-win32, the driver
ArgyllCMS reads these instruments through. On ordinary Intel and AMD PCs it
installs version 1.2.7.3, the very same driver file that ArgyllCMS itself
ships. On Windows on ARM it installs version 1.4.0.2.

Earlier versions of ChromIQ installed version 1.4.0.0. With that driver an
i1Pro 2 sometimes sent the readings of a strip too late, so the strip read
timed out and had to be read again (issue 226). If your instrument still
uses that driver, the Strip Read Failed window says so after such a timeout.

To update the driver:

1. Open **Preferences > General > ArgyllCMS Binaries > Instrument drivers…**.
2. Click **Reinstall Driver** and accept the Windows prompt.

Your measurements and settings are not touched. If you prefer ArgyllCMS's own
package, run `ArgyllCMS_install_USB.exe` from the `usb` folder of your
ArgyllCMS installation; Device Manager then also offers "Eye-One Pro
(Argyll)" under Update driver > Browse my computer > Let me pick from a list.
ChromIQ works with either. The app log names the driver in use: look for the
lines that start with `USB driver (`.
