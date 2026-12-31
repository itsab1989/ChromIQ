> [!IMPORTANT]
> **There is an easier way now.** ChromIQ installs this driver by itself since version 4.3.144. For people who use ArgyllCMS without ChromIQ there is a small program with a window. This page shows every step with pictures: [The USB driver for Windows 11 on ARM](https://github.com/itsab1989/ChromIQ/blob/master/docs/usb_driver_for_windows_on_arm.md). Please use that instead of this script. The script only stays here for people who want to read how it works.

# assign_libusb0_driver.ps1

> [!WARNING]
> **This is an early test for people who know their way around Windows drivers. It is not a finished installer.**
>
> - It is only for **Windows 11 on ARM**. PCs with an Intel or AMD processor don't need it, and the script stops on them.
> - **If your instrument already works in any program, for example i1Profiler, please don't use this script and don't remove its driver.** Windows on ARM may not let you install that driver again.
> - It changes a driver in Windows and needs administrator rights. So far it has run in one virtual machine with one instrument, never on a real computer. We can't promise that it works on yours.
> - Please don't try it on a computer you need for urgent work, or on one that belongs to a company or school.
>
> Not sure? Then please wait, and measure on another computer until then.

**Only for Windows 11 on ARM.** ArgyllCMS talks to many colour instruments on Windows through a driver called libusb0. Windows on ARM refuses drivers that Microsoft has not signed. The project libusb-win32 offers a signed one, but Windows does not know that it fits your instrument. This script tells it so, for one connected instrument.

**What it needs:**
- the script: click its name above, then **Download raw file**
- [libusb-win32-bin-1.5.0.0.zip](https://github.com/mcuee/libusb-win32/releases/tag/release_1.5.0.0), unpacked. Windows often puts the folder inside another one of the same name: move the inner folder `libusb-win32-bin-1.5.0.0`, the one with `bin` directly in it, beside the script
- only this one instrument connected, no other measuring instrument
- a PowerShell opened as administrator, in the folder of the script

```
powershell -ExecutionPolicy Bypass -File .\assign_libusb0_driver.ps1
powershell -ExecutionPolicy Bypass -File .\assign_libusb0_driver.ps1 -Id 0765:6008 -Package .\libusb-win32-bin-1.5.0.0\bin
powershell -ExecutionPolicy Bypass -File .\assign_libusb0_driver.ps1 -Id 0765:6008 -Undo
```

The first lists your instruments and changes nothing. The second assigns the driver; use the ID from your list. The third removes the driver that the script assigned.

**If something goes wrong:**
- If Windows or Smart App Control blocks something, stop there. Please switch no protection off.
- If the computer behaves strangely, unplug the instrument and restart. Plug it in again only to run the third command.

**Tested** in one virtual machine only: Windows 11 on ARM with an X-Rite i1 Studio. Strips and single patches were read. Installing the driver, removing it and reading single patches also worked with Secure Boot switched on. **Not tested:** a real computer, other instruments, several instruments sharing the driver, Memory Integrity switched on. (The help text inside the script is older and still names Secure Boot as not tested.) A clash with another libusb0 driver and a restart request were only simulated.

**Licence:** GNU AGPL version 3, ChromIQ contributors. The list of instruments comes from [ArgyllCMS](https://www.argyllcms.com/) by Graeme W. Gill; its notice is in the script. The driver is the work of the [libusb-win32](https://github.com/mcuee/libusb-win32) project.
