# assign_libusb0_driver.ps1

**Only for Windows 11 on ARM.** ArgyllCMS talks to many colour instruments on Windows through a driver called libusb0. Windows on ARM refuses drivers that Microsoft has not signed. The project libusb-win32 offers a signed one, but Windows does not know that it fits your instrument. This script tells it so, for one connected instrument.

**For whom:** people with Windows 11 on ARM whose instrument has no driver yet. If your instrument already works, keep its driver. On a computer with an Intel or AMD processor, please use the usual driver of ArgyllCMS; the script stops there.

**What it needs:**
- [libusb-win32-bin-1.5.0.0.zip](https://github.com/mcuee/libusb-win32/releases/tag/release_1.5.0.0), unpacked beside the script
- only this one instrument connected, no other measuring instrument
- a PowerShell opened as administrator, in the folder of the script

```
powershell -ExecutionPolicy Bypass -File .\assign_libusb0_driver.ps1
powershell -ExecutionPolicy Bypass -File .\assign_libusb0_driver.ps1 -Id 0765:6008 -Package .\libusb-win32-bin-1.5.0.0\bin
powershell -ExecutionPolicy Bypass -File .\assign_libusb0_driver.ps1 -Id 0765:6008 -Undo
```

The first lists your instruments and changes nothing. The second assigns the driver; use the ID from your list. The third takes it away again.

**If something goes wrong:**
- If Windows or Smart App Control blocks something, stop there. Please switch no protection off.
- If the computer behaves strangely, unplug the instrument and restart. Plug it in again only to run the third command.

**Tested** in one virtual machine only: Windows 11 on ARM with an X-Rite i1 Studio. **Not tested:** a real computer, other instruments, several instruments sharing the driver, Secure Boot or Memory Integrity switched on. A clash with another libusb0 driver and a restart request were only simulated.

**Licence:** GNU AGPL version 3, ChromIQ contributors. The list of instruments comes from [ArgyllCMS](https://www.argyllcms.com/) by Graeme W. Gill; its notice is in the script. The driver is the work of the [libusb-win32](https://github.com/mcuee/libusb-win32) project.
