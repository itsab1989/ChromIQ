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

- **X-Rite i1Pro 3:** gives all three from one pass over each strip, so it takes no extra time. ChromIQ saves all three (with the ChromIQ chart-reading engine, which is the normal choice), also in **Tools > Read single patches**; that last part has not been tried with a real i1Pro 3 yet. If you had closed Preferences with OK in a version before 4.3.138, the setting may still be off: open **Preferences > Measurement** and set "X-Rite i1Pro 3:" in the group "Save M0, M1 and M2" to "Always".
- **X-Rite i1Pro 2:** needs a second pass over each strip with its UV light, the dual scan. On the Measure tab, choose MANUAL, tick "Spectral filter type (-F)" and choose M1 or M2 there. ChromIQ guides you through it. [The guide](i1pro2_dual_scan.md) shows every step.
- **Other instruments**, such as the first i1Pro and the ColorMunki, give only one of the three in a ChromIQ measurement.

When a measurement has all three, "Build from" in Build Profile lets you choose which one the profile is made from. If you change nothing there, it is made from the condition you measured in.

Calibration charts are always measured in one condition.

### Windows: i1Profiler and other programs find my instrument, but ChromIQ says "No measuring instrument was found".

On Windows, ArgyllCMS (which ChromIQ uses for every measurement) cannot read
most spectrophotometers through the manufacturer's driver. The i1Pro, i1Pro 2,
i1Pro 3, ColorMunki Photo / Design and i1Studio need ArgyllCMS's own USB
driver (libusb0). Programs such as i1Profiler use X-Rite's driver, which is
why they see the instrument and ChromIQ does not. Colorimeters such as the
i1Display Pro need no extra driver.

**You do not need X-Rite's driver for ChromIQ.** Testers report that a current
Windows 11 refuses X-Rite's own driver for the i1Pro 2. For ChromIQ that does
not matter: please do not spend time on installing it. ArgyllCMS's driver is the
only one ChromIQ needs, and these steps install it. (On a PC with an ARM
processor, please read
[Windows on ARM: the USB driver is not installed](#windows-on-arm-the-usb-driver-is-not-installed)
first.)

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
ships. On Windows 11 on ARM it installs version 1.5.0.1, which Microsoft has
signed:
see [Windows on ARM: the USB driver is not installed](#windows-on-arm-the-usb-driver-is-not-installed).

ChromIQ 4.3.144 to 4.3.148 installed version 1.5.0.0 on Windows on ARM, which is
signed by Microsoft too. **If your instrument works with it, you don't have to do
anything.** The newer version corrects a fault: when an instrument stops answering
while ChromIQ sends it something, Windows now reports that, instead of treating it
as sent. If you would like to have it, update the driver as described below. And if an
instrument should work worse with it,
[this page](usb_driver_for_windows_on_arm.md#back-to-the-older-version) shows the way back.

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
ChromIQ works with either. (On Windows on ARM that package is normally refused,
see the next question.) The app log names the driver in use: look for the
lines that start with `USB driver (`.

### Windows on ARM: the USB driver is not installed

**Since ChromIQ 4.3.144 this is normally simple.** On a computer with Windows 11
on ARM (for example a laptop with a Snapdragon processor), ChromIQ installs a USB
driver that Microsoft has signed. You don't need Windows' test mode, and Secure
Boot stays on.

1. Connect your instrument with its USB cable. Close i1Profiler and any other
   measuring program.
2. In ChromIQ, open **Preferences > General > ArgyllCMS Binaries > Instrument
   drivers…**.
3. Your instrument is listed with "driver not installed". Click **Install Driver**
   and choose Yes when Windows asks for your permission. Windows names ChromIQ
   there, and may show its publisher as "Unknown". That is about ChromIQ's own
   program file, not about the driver. If the blue window "Windows protected your
   PC" comes first, as it did when you started ChromIQ for the first time, click
   **More info** and then **Run anyway** once more.
4. After a few seconds ChromIQ says that it worked. You can start measuring.

**What we have tested, honestly.** An X-Rite i1Studio, on Windows 11 on ARM in a
virtual machine, with Secure Boot on. That was version 1.5.0.0 of the driver. We have
tested the present version, 1.5.0.1, only with simulated instruments there: installing,
updating and removing it. We expect other instruments and real
computers to behave in the same way, but we have not tried them. If you do, please
[tell us how it went](https://github.com/itsab1989/ChromIQ/issues), also when it
worked. If something goes wrong, ChromIQ tries to put your instrument back as it
was, and tells you if it could not.

**Good to know**

- The driver belongs to your instrument at this USB port. At another port you may
  have to click **Install Driver** once more.
- While the instrument has this driver, i1Profiler will probably not find it. To
  take the driver away again, open Device Manager, find the instrument under
  "libusb-win32 devices", right-click it, choose **Uninstall device**, tick
  **Attempt to remove the driver for this device** and click **Uninstall**.
- If you use the i1iO table or the i1iSis from ChromIQ, please take the download
  named `ChromIQ-Windows-arm64` on such a computer.

**Which instruments need it.** The i1Pro family, the ColorMunki Photo and Design,
the i1Studio and some older ones, and the i1iO table and i1iSis if you use them
from ChromIQ. These need no driver from ChromIQ:

- **The CR30** measures print charts, connected by USB. It uses a driver of its own
  from the company WCH, which you install yourself. Take version 4.0.2026.02 or
  newer: older ones install on ARM but do nothing. See
  [the CR30 page](cr30_platform_support.md#windows).
- **The i1Display Pro, the ColorMunki Display, the Huey and the ColorHug** work
  with what Windows brings along. They measure screens, and some of them also the
  light in the room, but not print charts.

#### ChromIQ says that there is another driver already

Then ChromIQ changes nothing, on purpose. Windows keeps only one driver file with
the name "libusb0" for all instruments, whoever installed it: an earlier ChromIQ,
ArgyllCMS or Zadig. A new one could take its place, and Windows on ARM may not
accept the old one a second time.

- **Does any of your instruments work with that driver? Then please keep it.**
  There is nothing better to gain.
- **Does none of them work with it?** You can remove it, and then use
  **Install Driver** as above (in the
  [small driver program](usb_driver_for_windows_on_arm.md) the button is called
  **Install driver**):
  1. Connect the instrument that has the old driver, if you still have it. Open
     Device Manager, find the instrument, right-click it, choose **Uninstall
     device**, tick **Attempt to remove the driver for this device** and click
     **Uninstall**.
  2. Unplug the instrument, plug it in again and click **Check again**, in
     ChromIQ or in the small driver program.
  3. If the window still says the same, the old package is in Windows without an
     instrument. Right-click the Start button, choose **Terminal (Admin)**, type
     `pnputil /enum-drivers` and press Enter. Look for an entry with the class
     "libusb-win32 devices", or with the name that the window showed. Its
     "Published Name" looks like `oem7.inf`. Then type
     `pnputil /delete-driver oem7.inf`, with your own number. Please look twice at
     the number, because the other entries belong to other devices. If you are not
     sure, leave it and [ask us](https://github.com/itsab1989/ChromIQ/issues).
- **Is it the driver of the maker's own software, for example i1Profiler?** Remove it
  only if you can do without that software on this computer.

#### It did not work

1. Restart the computer and try once more.
2. If Windows or a security program blocked something, please don't switch any
   protection off for it.
3. [Open an issue](https://github.com/itsab1989/ChromIQ/issues) with the app log. It
   has a line that starts with `USB driver install:`, with ChromIQ's answer and the
   error number of Windows. That is all we need at first. (Windows' own log can
   contain serial numbers and other details of your computer, so please don't post
   it publicly.)
4. In the meantime you have the two ways below. Way 1 is the easier one.

#### Way 1: measure on another computer

This is the easier way if you have one. A Mac, a Linux computer, or a Windows
computer with an Intel or AMD processor will do.

1. Install ChromIQ and ArgyllCMS there.
2. Close the project in ChromIQ on the first computer. Copy its whole folder
   (it has the name of the project and is in your ChromIQ output folder) into
   the ChromIQ output folder of the other computer. Normally the output folder is
   the folder "ChromIQ" in your user folder. If you chose another one, it is named
   in Preferences under "Default output folder".
3. Click **Open Project** there and measure as usual.
4. Close the project and copy the folder back in the same way. Your
   measurements are in it. Change the project on one computer at a time only,
   so that no copy replaces newer work.

#### Way 2: the older way, with Windows' test mode on

**You normally don't need this any more.** It is only for the case that the signed
driver does not work on your computer, or that you use an older ChromIQ or
Windows 10 on ARM. This driver is put together and signed on your own computer,
and Windows on ARM accepts that signature only while its test mode is on. With test
mode on, ChromIQ tries the signed driver first and then this one, so Windows may
ask for your permission twice. The menu names below are those of an English
Windows. Read this first:

- **Open this page on your phone, or print it, before you start.** Your computer
  restarts several times, and while you are in its firmware settings you cannot
  look anything up on it.
- **Have your BitLocker recovery key ready before you begin.** Many laptops
  are encrypted without saying so, and Windows may then ask for this key after
  each of the changes below. You usually find it at
  <https://aka.ms/myrecoverykey>, in your Microsoft account. If several keys are
  listed there, the screen that asks for the key shows a key ID: take the key
  with the same ID. Write the key down or open it on your phone.
- **If you cannot find your key, do not go on**, unless you are sure that your
  computer is not encrypted. Measure on another computer instead. Microsoft
  cannot give you a lost key: without it, the computer may have to be reset, and
  that removes all your files. To see whether yours is encrypted, open
  **Settings > Privacy & security > Device encryption**. If there is no such
  entry, that does not prove it is not encrypted.
- **Your computer is less protected in the meantime.** Secure Boot makes sure
  that only trusted software runs when the computer starts, and test mode lets
  Windows accept drivers it would otherwise refuse. Do only this one
  installation, then switch both back.
- On a computer that belongs to a company or a school, ask the people who look
  after it first.

Then, step by step:

1. **Switch Secure Boot off.** It is in the firmware settings of your computer.
   In Windows, open **Settings > System > Recovery**, click **Restart now**
   next to "Advanced startup", then choose **Troubleshoot > Advanced options >
   UEFI Firmware Settings > Restart**. The settings look different on every
   computer; "Secure Boot" is often under "Security" or "Boot". Change only this
   one switch, and do not delete, clear or reset any keys there. Save, and let
   Windows start. If you cannot find the switch, leave the settings without
   saving: nothing has changed then, and you can measure on another computer.
   (If Secure Boot was already off, leave it off, now and in step 6.)
2. **Switch test mode on.** Right-click the Start button, choose **Terminal
   (Admin)**, type this line and press Enter:

   ```
   bcdedit /set testsigning on
   ```

   Windows says that the operation completed successfully. If it says "The value
   is protected by Secure Boot policy and cannot be modified or deleted" instead,
   Secure Boot is still on and test mode was not changed: go back to step 1.

3. **Restart Windows.** The words "Test Mode" at the bottom right of the
   desktop tell you that it is on.
4. **Install the driver.** Connect your instrument, open **Preferences >
   General > ArgyllCMS Binaries > Instrument drivers…** in ChromIQ, click
   **Install Driver** and accept the Windows prompt. Wait until ChromIQ says
   that it worked.

   **Whether it worked or not, and also if you stop half way, do steps 5 to 7.**
   They put your computer back.
5. **Switch test mode off again**, in the same kind of terminal window:

   ```
   bcdedit /set testsigning off
   ```

   Windows says again that the operation completed successfully.

6. **Switch Secure Boot on again** in the firmware settings, as in step 1, and
   let Windows start.
7. **Check that everything is back.** The words "Test Mode" are gone from the
   desktop. Press **Windows + R**, type `msinfo32` and press Enter: "Secure
   Boot State" says "On". If "Test Mode" is still there, do step 5 again and
   restart. If "Secure Boot State" says "Off", do step 6 again.
8. Open the Instrument drivers window once more. Your instrument should be
   listed with "driver installed". If it is, you are done.

**What we know, and what we do not.** We tested the installation on Windows 11
on ARM in a virtual machine, without an instrument and with Secure Boot and
Memory Integrity switched off: with test mode on, the driver was installed; with
it off, Windows refused it. We have not tried a computer with Memory Integrity
on. That the instrument goes
on working after test mode is off and Secure Boot is on again was reported by
one developer, for an i1Pro 2 on one laptop. We have not tested that ourselves.
If it does not work for you, or if it does, please
[tell us](https://github.com/itsab1989/ChromIQ/issues).

<a name="windows-on-arm-an-early-test-of-an-easier-way"></a>

#### Without ChromIQ: a small program

If you use ArgyllCMS without ChromIQ, for example with DisplayCAL, take our small
program that installs the same signed driver and nothing else:
[the USB driver for Windows 11 on ARM](usb_driver_for_windows_on_arm.md). That page
goes through it step by step. If you have ChromIQ, you don't need it.

#### What does not help with the older way

"Disable driver signature enforcement" in the startup settings of Windows made no
difference for the developer with the i1Pro 2, mentioned at the end of Way 2, and
ArgyllCMS's own driver package was refused too. Zadig installs drivers in the same
way, so we expect the same there. When Windows refuses such a driver, the exit code
in the app log is `-12`, and Windows' own log says "Driver package signer is not
trusted by system, and Code Integrity is enforced", with the code `0xE0000243`.
