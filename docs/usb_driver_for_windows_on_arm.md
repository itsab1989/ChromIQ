# The USB driver for Windows 11 on ARM

Some computers with Windows 11 have an ARM processor, for example many laptops with
a Snapdragon. On them, the USB driver that ArgyllCMS needs for many measuring
instruments could not be installed in the normal way. This small program installs a
driver that Microsoft has signed. You don't need Windows' test mode, and Secure Boot
stays on.

**Is it for me?** Yes, if all of this is true:

- Your computer runs Windows 11 and has an ARM processor. To check, open Windows'
  **Settings > System > About** (the last entry of the list). Next to "System type" it
  says "ARM-based processor". (On a computer with an Intel or AMD processor the program
  stops and changes nothing. There you use the driver that comes with ArgyllCMS.)
- You use ArgyllCMS, or a program that works with ArgyllCMS.
- Your instrument is one of these: the i1Pro family, the ColorMunki Photo or Design,
  the i1Studio, or an older one that needs the libusb0 driver. The i1Display Pro, the
  ColorMunki Display, the Huey and the ColorHug need no driver from here. The CR30 uses
  [another driver](cr30_platform_support.md#windows). The X-Rite i1iO table and the
  i1iSis are not listed here: they work from ChromIQ, which installs their driver itself.

**What we have tested, honestly.** An X-Rite i1Studio, on Windows 11 on ARM in a
virtual machine: installing, measuring, removing and restarting. That was version 1.5.0.0 of
the driver. We have tested the present version, 1.5.0.1, only with simulated instruments there:
installing, updating and removing it, and the way back to the older one. We expect other
instruments and real computers to behave in the same way, but we have not tried them.

## Step by step

Our pictures come from a German Windows, so the texts of Windows' own windows are
German in them. Yours are in your language. The English words are in the text below.

### 1. Download and unpack

1. Open our [download page](https://github.com/itsab1989/ChromIQ/releases/latest) and
   scroll down to **Assets** at the bottom of the release text. Click the file whose name
   starts with `USB-driver-for-instruments-arm64`. If you don't see it, click
   **Show all assets**. Please download it only from there.
2. **A tip that saves you two warnings:** open your Downloads folder, right-click the
   ZIP file and choose **Properties**. At the bottom of the window, tick **Unblock**
   (German: "Zulassen") and click **OK**. You tell Windows with it that you trust this
   file. If there is no such box, simply go on.

   ![The box Unblock in the Properties of the ZIP file](guides/images/usb_driver_arm/unblock.png)

3. Right-click the ZIP file, choose **Extract All…** and click **Extract**. Please don't
   start the program from inside the ZIP file: it needs the files beside it. For the same
   reason leave the program in its folder.

### 2. Connect the instrument and start the program

1. Connect your instrument with its USB cable. Close every program that measures.
2. Open the unpacked folder. In it is one more folder, **USB-driver-for-instruments**: open
   that too. Then double-click the program, which is also called
   **USB-driver-for-instruments**. It is the entry with our black "Q" picture. On some
   computers its name ends in `.exe`.

   ![The unpacked folder with the program](guides/images/usb_driver_arm/folder.png)

3. If you did not tick **Unblock**, Windows now shows a blue window, "Windows protected
   your PC". It appears because our program is not signed: a certificate costs money
   every year. If you downloaded the program from our page, click **More info** (German:
   "Weitere Informationen") and then **Run anyway** (German: "Trotzdem ausführen").

   ![Windows' blue window, after a click on More info](guides/images/usb_driver_arm/blue_window.png)

4. The program shows your instrument, here with "no driver yet".

   ![The program lists the instrument and offers Install driver](guides/images/usb_driver_arm/found.png)

### 3. Install the driver

1. Click **Install driver**.
2. If you did not tick **Unblock**, the blue window comes **a second time**. That is no
   fault. Click **More info** and **Run anyway** again.
3. Windows asks whether this app may make changes to your device. It calls the publisher
   "Unknown" (German: "Unbekannt"). That is about our small program, not about the
   driver. Click **Yes** (German: "Ja"). Please note: "No" is the button that is already
   selected, so pressing Enter means No.

   ![Windows' permission window](guides/images/usb_driver_arm/permission.png)

   Is there no **Run anyway** in the blue window, or does Windows block the program in
   another way? Then this computer does not allow programs that are not signed, often
   because a company or a school looks after it. Please don't switch that protection off.
   Stop here and [tell us](https://github.com/itsab1989/ChromIQ/issues).

4. After a few seconds the program says **It worked**.

   ![The program says It worked](guides/images/usb_driver_arm/worked.png)

### 4. See that it works

Click **Back to the overview**. Behind the name of your instrument it says "driver
installed". Now start your measuring program: it should find the instrument.

The driver belongs to your instrument at this USB port. If your measuring program does
not find the instrument at another port, start this program again and click **Install
driver** once more.

## The maker's own software does not find the instrument any more

That is normal. Windows gives every USB device one driver at a time, and a program can
only talk to the instrument through the driver it was made for. ArgyllCMS needs the
driver from here. The software of the instrument's maker, for example i1Profiler, needs
the driver that came with it. So as long as the instrument has the driver from here,
i1Profiler will probably behave as if nothing was connected. Nothing is broken, and
nothing in the instrument was changed.

**To switch back:**

1. Connect the instrument, start this program and click **Remove driver**. Windows asks
   for your permission again. If you did not tick **Unblock**, the blue window comes first
   here too.
2. The program says that the driver was removed. Unplug the instrument and plug it in
   again.
3. Windows now looks for the maker's driver. If the maker's software still does not find
   the instrument, install that software again. Its driver normally comes with it. (We have not
   tested i1Profiler on Windows on ARM.)

To use ArgyllCMS again later, click **Install driver** once more. You can switch as often
as you like.

## The program does not offer to install

Then it has a reason, and it has changed nothing. The window tells you which one.

![The instrument has another driver](guides/images/usb_driver_arm/another_driver.png)

- **"No instrument found".** Check the cable, try another USB port and click **Check
  again**. Is your instrument one that needs no driver from here?
- **"works with another driver".** Your instrument has a driver that ArgyllCMS can use
  already. Please keep it: there is nothing better to gain.
- **"has another driver"**, for example the one of its maker's software. This program does not
  replace it, because Windows on ARM may not accept the old driver a second time. If you
  are sure that you can do without it on this computer: open Device Manager (right-click
  the Start button to find it), look for the instrument, right-click it and choose
  **Uninstall device**. Tick **Attempt to remove the driver for this device** and click
  **Uninstall**. Unplug the instrument, plug it in again and click **Check again**.
- **"another driver is in the way".** Windows keeps only one driver file with the name
  "libusb0" for all instruments, whoever installed it. If one of your instruments works
  with it, please keep it. If not, the steps to remove it are in
  [our FAQ](FAQ.md#chromiq-says-that-there-is-another-driver-already). They are the same
  with and without ChromIQ.

**There is no "Remove driver" button?** The program leaves it out when it could not install
the driver again afterwards, because another driver with the name "libusb0", or a newer
version, is on the computer too. A driver that works would then be gone.

## The program says "driver installed, an older version"

The first version of this program, and ChromIQ 4.3.144 to 4.3.148, installed the driver
libusb-win32 1.5.0.0. It is signed by Microsoft too. **If your instrument works, you don't
have to do anything.**

The newer version, 1.5.0.1, corrects a fault: when an instrument stops answering while a
program sends it something, Windows now reports that, instead of treating it as sent. If
you would like to have it, click **Install driver**. You don't have to remove the older one
first.

**Do you have several instruments with this driver?** Then the others use the newer version
too, at once, because they all share one driver file. In our test there was no need to unplug
them. The program still says "an older version" behind their names. That is only the label
Windows keeps for each instrument, and you can leave it like that. If you would like to have
it tidy, click **Install driver** for each of them.

### Back to the older version

Does your instrument work worse with version 1.5.0.1? Then you can go back to 1.5.0.0. This
takes a few more steps, because Windows first has to forget the newer one.

1. Do you use ChromIQ? Then first download this small program (see
   [step 1](#1-download-and-unpack)). Connect your instrument, start the program and click
   **Remove driver**. If you have several instruments with this driver, do this for each of
   them.
2. Right-click the Start button and choose **Terminal (Admin)** (German: "Terminal
   (Administrator)"). Windows asks for your permission. Type this line and press Enter:

   ```
   pnputil /enum-drivers /class "libusb-win32 devices"
   ```

3. Windows lists one or two drivers. Look for the one with the version **1.5.0.1**. The first
   line of its block gives its name in Windows, for example `oem12.inf`. The number is
   different on every computer.
4. Type this line, but with your own number instead of XX. Please check the number twice,
   because the other ones belong to other devices. Then press Enter:

   ```
   pnputil /delete-driver oemXX.inf
   ```

   Windows says that the driver package was deleted. If it refuses, please add nothing to the
   command. Stop here and [tell us](https://github.com/itsab1989/ChromIQ/issues).
5. Download the older version of this program, `USB-driver-for-instruments-arm64_v4.3.147.zip`,
   from [the release 4.3.147](https://github.com/itsab1989/ChromIQ/releases/tag/v4.3.147) (under
   **Assets**) and unpack it. Close the newer program and start the older one: it names
   libusb-win32 1.5.0.0 in its window. Click **Install driver**. If you have several
   instruments, do this for each of them.

This also works if you use ChromIQ: it goes on with the older driver. In ChromIQ, please
don't click **Reinstall Driver** afterwards, because that would install the newer version again.

And please [tell us](https://github.com/itsab1989/ChromIQ/issues) what went worse, so that we
can look into it.

## It did not work

1. Restart the computer and try once more.
2. If Windows or a security program blocked something, please don't switch any protection
   off for it.
3. [Tell us](https://github.com/itsab1989/ChromIQ/issues) (you need a free GitHub account
   to write there). Please write which instrument and which computer you have. If the
   window shows a line that begins with "For a report", write it down or take a picture of
   it.

We are also glad to hear when it worked, especially with another instrument or on a real
computer.

## If you use ChromIQ

Then you don't need this program. The same installation is built into ChromIQ: open
**Preferences > Instrument drivers…** and click **Install Driver**
([more about it](FAQ.md#windows-on-arm-the-usb-driver-is-not-installed)).

## What the program does, exactly

- It contains the driver package of
  [libusb-win32 1.5.0.1](https://github.com/mcuee/libusb-win32/releases/tag/release_1.5.0.1)
  for ARM64, unchanged, with Microsoft's signature. It checks every file before it uses it.
- It asks for administrator rights only for the one step that you click, installing or
  removing.
- It adds no certificate, downloads nothing, sends nothing and writes no settings. To get
  rid of it, delete its folder. The driver stays until you click **Remove driver**. The
  driver package itself stays in Windows also then: alone it does nothing.
- It comes from the makers of [ChromIQ](https://itsab1989.github.io/ChromIQ/). The authors
  of ArgyllCMS and libusb-win32 and the maker of your instrument did not make it or check
  it. The licences are in the folder `_internal\licenses`, and the source is in
  [our repository](https://github.com/itsab1989/ChromIQ/tree/master/usb_driver_app).
