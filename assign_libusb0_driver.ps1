# assign_libusb0_driver.ps1
#
# Copyright (C) 2026 ChromIQ contributors
#
# This program is free software: you can redistribute it and/or modify it under the terms of the
# GNU Affero General Public License as published by the Free Software Foundation, version 3 of the
# License. It is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without
# even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU
# Affero General Public License for more details: <https://www.gnu.org/licenses/>.
#
# The table of instruments is taken from usb/ArgyllCMS.inf of ArgyllCMS 3.5.0, which says:
#
#   Copyright 2012 Graeme W. Gill.
#
#   Permission is hereby granted, free of charge, to any person obtaining a copy of this file, to
#   deal in this file without restriction, including without limitation the rights to use, copy,
#   modify, merge, publish, distribute, sublicense, and/or sell copies of this file, and to permit
#   persons to whom this file is furnished to do so, subject to the following conditions:
#
#   The above copyright notice and this permission notice shall be included in all copies or
#   substantial portions of this file.
#
#   THIS FILE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT
#   NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND
#   NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM,
#   DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
#   OUT OF OR IN CONNECTION WITH THIS FILE OR THE USE OR OTHER DEALINGS IN THIS FILE.

#Requires -Version 5.1

<#
.SYNOPSIS
Gives one connected colour instrument the signed libusb0 driver of libusb-win32.

.DESCRIPTION
ArgyllCMS talks to many instruments on Windows through the driver libusb0. The official package of
libusb-win32 is signed by Microsoft, but its .inf names none of the instruments, so Windows does not
choose it by itself. This script adds the unmodified package to Windows and then assigns it to one
instrument that has no driver yet.

ONLY FOR WINDOWS 11 ON ARM. On a computer with an Intel or AMD processor the usual driver of ArgyllCMS
works; please use that one. If your instrument already works, keep its driver and do not use this.

TESTED ONLY in a virtual machine: Windows 11 ARM64 with one X-Rite i1 Studio, with Secure Boot and
Memory Integrity off. Not tested: a real computer, x64, any other instrument, several instruments
that share the driver, Secure Boot or Memory Integrity switched on. Only simulated: another package
that uses the name libusb0, and Windows asking for a restart.

What it does with -Id and -Package:
  1. checks that exactly one instrument with that ID is connected, and that it is in the list below
  2. stops if the instrument has a driver, unless it is an older official libusb-win32 package
  3. stops if another package on this computer uses the driver name "libusb0" too, for example the
     one from ArgyllCMS or Zadig. Windows keeps only one driver of that name, so this package
     could take the place of the other one for ALL instruments that use it
  4. copies the package to a folder that only administrators can change, and checks that it is one of
     the packages in the table below and signed by Microsoft
  5. adds it to Windows with pnputil (Windows checks the signature of every file again), and
     assigns it
  6. if that fails, puts the instrument back to the state before

What it needs:
  - Windows 11 on ARM
  - only this one instrument connected, no other measuring instrument
  - the package libusb-win32 1.5.0.0, unpacked. The link is in the table below
  - a PowerShell opened as administrator (not for the list)

If something goes wrong:
  - If Windows or Smart App Control blocks something, stop there. Please switch no protection off.
  - If the computer behaves strangely afterwards: unplug the instrument and restart the computer. Plug
    the instrument in again only to run this script with -Undo.

A newer version of libusb-win32: add its line to the table below and run the script again with the new
package. All instruments on the official package share one driver, so the others move along with it.

How to go back: run it with -Undo while the instrument is connected to the same USB port. The
instrument then has no driver, as before. The package stays in Windows; the script says how to
remove it.

Good to know:
  - The assignment belongs to this instrument at this USB port. An instrument without a serial number
    of its own very likely needs it again at another port.
  - Windows may choose another driver later, for example one from Windows Update or from the maker's
    software. The list shows which driver the instrument has.
  - Once this package is on the computer, installing the driver of ArgyllCMS, or another one named
    "libusb0", may replace it for all instruments.
  - The maker's own software will probably not find the instrument while it has this driver.
  - libusb-win32 1.5.0.0 reports an order to the instrument as done even if the instrument did not
    answer in time: https://github.com/mcuee/libusb-win32/issues/85

.PARAMETER Id
USB ID of the instrument as the list shows it, for example 0765:6008.
.PARAMETER Package
The folder that contains libusb0.inf and libusb0.cat (the folder "bin" of the unpacked package).
.PARAMETER Undo
Takes the libusb-win32 driver away from the instrument again.
.PARAMETER AllowX64
For developers: also assigns the driver on a computer with an Intel or AMD processor. Never tested.

.EXAMPLE
powershell -ExecutionPolicy Bypass -File .\assign_libusb0_driver.ps1
Lists the connected instruments and their drivers. Changes nothing. ("-ExecutionPolicy Bypass" lets
this one run start a script file. It changes no setting.)
.EXAMPLE
powershell -ExecutionPolicy Bypass -File .\assign_libusb0_driver.ps1 -Id 0765:6008 -Package .\libusb-win32-bin-1.5.0.0\bin
.EXAMPLE
powershell -ExecutionPolicy Bypass -File .\assign_libusb0_driver.ps1 -Id 0765:6008 -Undo
#>
[CmdletBinding(PositionalBinding = $false)]        # refuses every option that it does not know
param([string]$Id, [string]$Package, [switch]$Undo, [switch]$AllowX64)
$ErrorActionPreference = 'Stop'

# THE PACKAGES THIS SCRIPT ACCEPTS, one line for each version: SHA-256 of libusb0.inf and of libusb0.cat.
# To get them, once you trust the new package: Get-FileHash libusb0.inf, libusb0.cat
$Packages = @(
  # https://github.com/mcuee/libusb-win32/releases/tag/release_1.5.0.0  libusb-win32-bin-1.5.0.0.zip
  # SHA-256 of the zip: 349b22ec7be75ccfb2db239e229d08225ce52f0f9cd9a3ffd7c098458a6cb30d
  @{ Version = '1.5.0.0'; Inf = 'f077f0ac48548b75b3a0ba4c3c6e009f5a1f5d9232b524a9dd97857d109c2459'; Cat = 'd245e03ff358ffea2710baec29c290143fe6991294a27e2f7fb5d6d1f3375666' }
)

# THE LIST TO EXTEND for a new instrument: one line with its USB ID (vendor:product) and name.
# These are the active lines of usb/ArgyllCMS.inf in ArgyllCMS 3.5.0, without
#   - Huey (0765:5001, 0765:5010, 0971:2005) and ColorHug (273F:1001, 273F:1004, 04D8:F8DA):
#     by ArgyllCMS's manual they work through Windows' own HID driver and need no other
#   - Colorimetre HCFR V4.0 (04D8:FE17): ArgyllCMS 3.5.0 has no such ID in its source
# Please also leave out instruments that appear as a serial (COM) port: libusb0 would take that away.
$Instruments = [ordered]@{
  '04DB:005B' = 'Colorimetre HCFR V3.1'
  '0670:0001' = 'Eye-One Display 1'
  '0765:6003' = 'ColorMunki Smile'
  '0765:6008' = 'i1 Studio'
  '0765:6009' = 'i1 Pro3'
  '0765:D020' = 'DTP20'
  '0765:D092' = 'DTP92Q'
  '0765:D094' = 'DTP94'
  '085C:0100' = 'Spyder1'
  '085C:0200' = 'Spyder2'
  '085C:0300' = 'Spyder3'
  '085C:0400' = 'Spyder4'
  '085C:0500' = 'Spyder5'
  '085C:0A00' = 'SpyderX'
  '085C:0A0A' = 'SpyderX2'
  '085C:0A0B' = 'Spyder2024'
  '0971:2000' = 'Eye-One Pro'
  '0971:2001' = 'Eye-One Monitor'
  '0971:2003' = 'Eye-One Display 2'
  '0971:2007' = 'ColorMunki'
  '2457:4000' = 'EX1'
}
$Signer = 'Microsoft Windows Hardware Compatibility Publisher'
# The processor of the computer itself, also if this PowerShell runs in x64 or x86 emulation
$Cpu = (Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Environment').PROCESSOR_ARCHITECTURE
$ServiceKey = 'HKLM:\SYSTEM\CurrentControlSet\Services\libusb0'
$InfFolder = "$env:windir\INF"
$PnpUtil = "$env:windir\System32\pnputil.exe"

Add-Type -TypeDefinition @'
using System; using System.Collections.Generic; using System.ComponentModel; using System.Runtime.InteropServices; using System.Text;
public static class AssignDriver {
  [StructLayout(LayoutKind.Sequential)] public struct DevInfo { public int cb; public Guid cls; public uint inst; public IntPtr r; }
  [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)] public struct Params {
    public int cb; public uint Flags; public uint FlagsEx; public IntPtr hwnd; public IntPtr handler; public IntPtr ctx;
    public IntPtr queue; public IntPtr cir; public uint res;
    [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 260)] public string path; }
  [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)] public struct Drv {
    public int cb; public uint type; public IntPtr res;
    [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 256)] public string desc;
    [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 256)] public string mfg;
    [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 256)] public string prov;
    public long date; public ulong ver; }
  const string S = "setupapi.dll";
  [DllImport(S, SetLastError = true)] static extern IntPtr SetupDiCreateDeviceInfoList(IntPtr g, IntPtr h);
  [DllImport(S, SetLastError = true)] static extern bool SetupDiDestroyDeviceInfoList(IntPtr l);
  [DllImport(S, SetLastError = true, CharSet = CharSet.Unicode)] static extern bool SetupDiOpenDeviceInfoW(IntPtr l, string id, IntPtr h, uint f, IntPtr d);
  [DllImport(S, SetLastError = true, CharSet = CharSet.Unicode)] static extern bool SetupDiGetINFClassW(string inf, out Guid g, StringBuilder n, int c, IntPtr r);
  [DllImport(S, SetLastError = true, CharSet = CharSet.Unicode)] static extern bool SetupDiSetDeviceRegistryPropertyW(IntPtr l, IntPtr d, uint p, string b, int n);
  [DllImport(S, SetLastError = true, CharSet = CharSet.Unicode)] static extern bool SetupDiGetDeviceInstallParamsW(IntPtr l, IntPtr d, ref Params p);
  [DllImport(S, SetLastError = true, CharSet = CharSet.Unicode)] static extern bool SetupDiSetDeviceInstallParamsW(IntPtr l, IntPtr d, ref Params p);
  [DllImport(S, SetLastError = true)] static extern bool SetupDiBuildDriverInfoList(IntPtr l, IntPtr d, uint t);
  [DllImport(S, SetLastError = true, CharSet = CharSet.Unicode)] static extern bool SetupDiEnumDriverInfoW(IntPtr l, IntPtr d, uint t, uint i, ref Drv v);
  [DllImport(S, SetLastError = true, CharSet = CharSet.Unicode)] static extern bool SetupDiSetSelectedDriverW(IntPtr l, IntPtr d, ref Drv v);
  [DllImport("newdev.dll", SetLastError = true)] static extern bool DiInstallDevice(IntPtr h, IntPtr l, IntPtr d, ref Drv v, uint f, out bool reboot);
  [DllImport("newdev.dll", SetLastError = true)] static extern bool DiInstallDevice(IntPtr h, IntPtr l, IntPtr d, IntPtr v, uint f, out bool reboot);
  static void Need(bool ok, string what) { if (!ok) { int e = Marshal.GetLastWin32Error(); throw new Exception(what + ": 0x" + e.ToString("X8") + " " + new Win32Exception(e).Message); } }
  public static bool Changed, Reboot;               // the device was touched; Windows wants a restart

  // The drivers of one .inf: for the whole list if d is zero (every class, touches no device).
  static List<Drv> Offered(IntPtr l, IntPtr d, string inf) {
    var p = new Params(); p.cb = Marshal.SizeOf(typeof(Params));
    Need(SetupDiGetDeviceInstallParamsW(l, d, ref p), "get params");
    p.Flags |= 0x00010000; p.FlagsEx |= 0x00000800; p.path = inf;      // DI_ENUMSINGLEINF, DI_FLAGSEX_ALLOWEXCLUDEDDRVS
    Need(SetupDiSetDeviceInstallParamsW(l, d, ref p), "set params");
    Need(SetupDiBuildDriverInfoList(l, d, 1), "driver list");          // SPDIT_CLASSDRIVER
    var found = new List<Drv>();
    for (uint i = 0; ; i++) {
      var v = new Drv(); v.cb = Marshal.SizeOf(typeof(Drv));
      if (!SetupDiEnumDriverInfoW(l, d, 1, i, ref v)) break;
      found.Add(v);
    }
    return found;
  }

  // Assigns the one fitting driver of an .inf to one device, also if the .inf does not name the device
  public static void Assign(string dev, string inf) {
    Changed = false; Reboot = false;
    IntPtr l = SetupDiCreateDeviceInfoList(IntPtr.Zero, IntPtr.Zero);
    Need(l != new IntPtr(-1), "list");
    IntPtr d = Marshal.AllocHGlobal(Marshal.SizeOf(typeof(DevInfo)));
    try {
      var got = Offered(l, IntPtr.Zero, inf);     // look first, change nothing
      if (got.Count != 1) throw new Exception(inf + " offers " + got.Count + " fitting drivers, not one");
      var di = new DevInfo(); di.cb = Marshal.SizeOf(typeof(DevInfo));
      Marshal.StructureToPtr(di, d, false);
      Need(SetupDiOpenDeviceInfoW(l, dev, IntPtr.Zero, 0, d), "open device");
      Guid g; var n = new StringBuilder(64);
      Need(SetupDiGetINFClassW(inf, out g, n, 64, IntPtr.Zero), "class of the package");
      di = (DevInfo)Marshal.PtrToStructure(d, typeof(DevInfo));
      if (di.cls != g) {                            // Windows only offers drivers of the device's own class
        string gs = g.ToString("B").ToUpperInvariant();
        Changed = true;                             // from here Windows has forgotten the old driver
        Need(SetupDiSetDeviceRegistryPropertyW(l, d, 8, gs, (gs.Length + 1) * 2), "set class");      // SPDRP_CLASSGUID
      }
      got = Offered(l, d, inf);
      if (got.Count != 1) throw new Exception("Windows offers " + got.Count + " fitting drivers for the device, not one");
      Drv pick = got[0];
      Need(SetupDiSetSelectedDriverW(l, d, ref pick), "select");
      bool reboot;
      Changed = true;
      Need(DiInstallDevice(IntPtr.Zero, l, d, ref pick, 0, out reboot), "install");
      Reboot = reboot;
    } finally { SetupDiDestroyDeviceInfoList(l); Marshal.FreeHGlobal(d); }
  }

  // DIIDFLAG_INSTALLNULLDRIVER: takes the driver away from the device
  public static void NoDriver(string dev) {
    Reboot = false;
    IntPtr l = SetupDiCreateDeviceInfoList(IntPtr.Zero, IntPtr.Zero);
    IntPtr d = Marshal.AllocHGlobal(Marshal.SizeOf(typeof(DevInfo)));
    try {
      var di = new DevInfo(); di.cb = Marshal.SizeOf(typeof(DevInfo));
      Marshal.StructureToPtr(di, d, false);
      Need(SetupDiOpenDeviceInfoW(l, dev, IntPtr.Zero, 0, d), "open device");
      bool reboot;
      Need(DiInstallDevice(IntPtr.Zero, l, d, IntPtr.Zero, 4, out reboot), "remove the driver");
      Reboot = reboot;
    } finally { SetupDiDestroyDeviceInfoList(l); Marshal.FreeHGlobal(d); }
  }
}
'@

function Stop-Here($text) { Write-Host "STOPPED: $text"; exit 1 }
function Stop-ForRestart {
  Write-Host 'RESTART NEEDED: Windows finishes this only after a restart. Then run this script without options to see the driver.'
  exit 3010
}
function Get-Reason($e) { $x = $e.Exception; while ($x.InnerException) { $x = $x.InnerException }; $x.Message }
function Get-Hash($file) { if (Test-Path -LiteralPath $file) { (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash } }

function Get-Instrument($device) {
  $null = $device.InstanceId -match '^USB\\VID_([0-9A-F]{4})&PID_([0-9A-F]{4})\\'
  $key = "$($Matches[1]):$($Matches[2])".ToUpperInvariant()
  $p = @{}
  foreach ($n in 'Service', 'DriverInfPath', 'DriverVersion', 'ProblemCode') {
    $p[$n] = (Get-PnpDeviceProperty -InstanceId $device.InstanceId -KeyName "DEVPKEY_Device_$n" -ErrorAction SilentlyContinue).Data
  }
  [pscustomobject]@{ Id = $key; Name = $Instruments[$key]; Instance = $device.InstanceId; Service = $p.Service
    Inf = $p.DriverInfPath; Version = $p.DriverVersion; Problem = $p.ProblemCode }
}
function Get-Instruments {
  Get-PnpDevice -PresentOnly |
    Where-Object { $_.InstanceId -match '^USB\\VID_([0-9A-F]{4})&PID_([0-9A-F]{4})\\' -and
                   $Instruments.Contains("$($Matches[1]):$($Matches[2])".ToUpperInvariant()) } |
    ForEach-Object { Get-Instrument $_ }
}
function Show($i) {
  Write-Host "  $($i.Id)  $($i.Name)  ($($i.Instance))"
  if ($i.Inf) { Write-Host "      driver: '$($i.Service)' $($i.Version) from $($i.Inf), Windows problem code $($i.Problem)" }
  else { Write-Host "      no driver (Windows problem code $($i.Problem))" }
}
# Windows needs a moment to start the device with its new driver
function Wait-For($instance, [scriptblock]$good) {
  $i = $null
  for ($n = 0; $n -lt 20; $n++) {
    $d = Get-PnpDevice -InstanceId $instance -ErrorAction SilentlyContinue
    if ($d) { $i = Get-Instrument $d; if (& $good $i) { break } }
    Start-Sleep -Milliseconds 500
  }
  $i
}
# Every driver package in Windows that installs a service named libusb0. Official: signed by Microsoft's
# hardware publisher, and by its own .inf the package of libusb-win32
function Get-Libusb0Packages {
  foreach ($f in Get-ChildItem $InfFolder -Filter 'oem*.inf') {
    $t = Get-Content -LiteralPath $f.FullName -Raw
    if ($t -notmatch '(?im)^\s*AddService\s*=\s*"?libusb0"?\s*(,|$)') { continue }
    $s = Get-AuthenticodeSignature -LiteralPath $f.FullName
    $who = if ($s.SignerCertificate) { $s.SignerCertificate.GetNameInfo('SimpleName', $false) }
    $provider = if ($t -match '(?im)^\s*Provider\s*=\s*"?([^"\r\n;]+?)"?\s*(;.*)?$') { $Matches[1] } else { 'unknown' }
    $version = if ($t -match '(?im)^\s*DriverVer\s*=[^,\r\n]*,\s*(\d+\.\d+\.\d+\.\d+)') { [version]$Matches[1] }
    [pscustomobject]@{ Inf = $f.Name; Hash = Get-Hash $f.FullName; Provider = $provider; Version = $version
      Official = $s.Status -eq 'Valid' -and $who -eq $Signer -and $provider -eq 'libusb-win32' -and
                 $version -and $t -match 'VID_0B05&PID_190E' }
  }
}
# What on this computer uses the name libusb0 and isn't the official package; nothing if all is well
function Get-Conflict($all) {
  $other = @($all | Where-Object { -not $_.Official })
  $argyll = $other | Where-Object { $_.Provider -eq 'ArgyllCMS' } | Select-Object -First 1
  if ($argyll) { return "the driver package $($argyll.Inf) from 'ArgyllCMS'" }
  if ($other.Count) { return "the driver package $($other[0].Inf) from '$($other[0].Provider)'" }
  $path = (Get-ItemProperty -LiteralPath $ServiceKey -Name ImagePath -ErrorAction SilentlyContinue).ImagePath
  if (-not $path) { return }
  $file = $path -replace '^\\\?\?\\', '' -replace '^\\?SystemRoot\\', "$env:windir\" -replace '^\\?system32\\', "$env:windir\System32\"
  if (-not (Test-Path -LiteralPath $file)) { return }            # left over from a package that is gone
  $hashes = @($all | ForEach-Object { $_.Hash })
  $own = Get-ChildItem "$env:windir\System32\DriverStore\FileRepository" -Directory -Filter 'libusb0.inf_*' |
    Where-Object { $hashes -contains (Get-Hash "$($_.FullName)\libusb0.inf") } |
    ForEach-Object { Get-ChildItem $_.FullName -Recurse -Filter 'libusb0.sys' } | ForEach-Object { Get-Hash $_.FullName }
  if (@($own) -notcontains (Get-Hash $file)) { "the driver file $file" }
}

# ---- the list

if (-not ($Id -or $Package -or $Undo)) {
  $all = @(Get-Instruments)
  if (-not $all.Count) { Write-Host 'No instrument from the list is connected.'; exit 0 }
  Write-Host 'Connected instruments:'
  $all | ForEach-Object { Show $_ }
  Write-Host 'Nothing was changed. This shows how to assign the driver:'
  Write-Host '  powershell -ExecutionPolicy Bypass -Command "Get-Help .\assign_libusb0_driver.ps1 -Full"'
  exit 0
}

# ---- checks that change nothing

if (-not $Id -or ([bool]$Package -eq [bool]$Undo)) { Stop-Here 'please use -Id together with either -Package or -Undo. Nothing was changed.' }
if ($Cpu -ne 'ARM64' -and -not $AllowX64 -and -not $Undo) {
  Stop-Here ("this script is only for Windows 11 on ARM, and this computer has another processor ($Cpu). The usual driver of ArgyllCMS " +
    'works here, please use that one. This script has never been tested on such a computer. Nothing was changed.')
}
$me = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $me.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
  Stop-Here 'please run this in a PowerShell opened as administrator. Nothing was changed.'
}
if (-not [Environment]::Is64BitProcess) { Stop-Here 'please use the 64-bit PowerShell of a 64-bit Windows. Nothing was changed.' }
if ([Environment]::OSVersion.Version.Build -lt 22000) { Stop-Here 'this needs Windows 11. Nothing was changed.' }
if ($Id -notmatch '^(?:USB\\)?(?:VID_)?([0-9A-Fa-f]{4})(?::|&PID_)([0-9A-Fa-f]{4})$') { Stop-Here "'$Id' is not a USB ID like 0765:6008. Nothing was changed." }
$key = "$($Matches[1]):$($Matches[2])".ToUpperInvariant()
if (-not $Instruments.Contains($key)) { Stop-Here "$key is not in this script's list of instruments. Nothing was changed." }
$found = @(Get-Instruments | Where-Object { $_.Id -eq $key })
if ($found.Count -eq 0) { Stop-Here "no $($Instruments[$key]) ($key) is connected. Nothing was changed." }
if ($found.Count -gt 1) { Stop-Here "$($found.Count) instruments with the ID $key are connected. Please connect only one. Nothing was changed." }
$now = $found[0]
Write-Host 'Before:'; Show $now
$installed = @(Get-Libusb0Packages)
$has = $installed | Where-Object { $_.Official -and $_.Inf -eq $now.Inf }      # the instrument's package, if it is the official one
if (($now.Inf -or $now.Service) -and -not $has) {
  Stop-Here "the instrument already has another driver ('$($now.Service)' from $($now.Inf)). This script does not touch it. If the instrument works, please keep that driver. Nothing was changed."
}

# Takes the driver away, then lets Windows forget the instrument and find it again, as if newly connected.
# True if the instrument has no driver then
function Set-NoDriver {
  [AssignDriver]::NoDriver($now.Instance)
  if ([AssignDriver]::Reboot) { Stop-ForRestart }
  $null = & $PnpUtil /remove-device $now.Instance
  if ($LASTEXITCODE -eq 3010) { Stop-ForRestart }
  $null = & $PnpUtil /scan-devices
  $i = Wait-For $now.Instance { param($x) -not $x.Inf -and $x.Problem -eq 28 }
  Write-Host 'Now:'
  if ($i) { Show $i } else { Write-Host '  Windows does not show the instrument. Please unplug it and plug it in again.' }
  $i -and -not $i.Inf
}
# Assigns a package that is in Windows. True if the instrument works with it then
function Set-Package($oem) {
  [AssignDriver]::Assign($now.Instance, "$env:windir\INF\$oem")
  if ([AssignDriver]::Reboot) { Stop-ForRestart }
  $i = Wait-For $now.Instance { param($x) $x.Inf -eq $oem -and $x.Service -eq 'libusb0' -and $x.Problem -eq 0 }
  Write-Host 'Now:'; Show $i
  $i.Inf -eq $oem -and $i.Service -eq 'libusb0' -and $i.Problem -eq 0
}

# ---- going back

if ($Undo) {
  if (-not $has -and $now.Problem -eq 28) { Stop-Here 'the instrument has no driver, so there is nothing to undo. Nothing was changed.' }
  try { $ok = Set-NoDriver } catch { Stop-Here "Windows refused: $(Get-Reason $_). You can run this again, or look at the instrument in Device Manager." }
  if (-not $ok) { Stop-Here 'the instrument is not without a driver. Perhaps Windows chose another one. Please look at it in Device Manager.' }
  Write-Host 'DONE: the instrument has no driver, as before.'
  if ($has -and $installed.Count -gt 1) {
    Write-Host "Please keep the package $($has.Inf) in Windows: there is another libusb0 package too, and its instruments may use the driver file of this one."
  } elseif ($has) {
    Write-Host "The package is still in Windows. If no other instrument needs it, you can remove it with: pnputil /delete-driver $($has.Inf)"
    Write-Host 'Windows refuses that while it remembers another device with this driver, also one that is not connected now.'
  }
  exit 0
}

# ---- the package

if (-not (Test-Path -LiteralPath $Package -PathType Container)) { Stop-Here "there is no folder '$Package'. Nothing was changed." }
$from = (Resolve-Path -LiteralPath $Package).ProviderPath
foreach ($f in 'libusb0.inf', 'libusb0.cat') { if (-not (Test-Path -LiteralPath "$from\$f")) { Stop-Here "$from\$f is missing. Nothing was changed." } }
$pack = $Packages | Where-Object { $_.Inf -eq (Get-Hash "$from\libusb0.inf") -and $_.Cat -eq (Get-Hash "$from\libusb0.cat") }
if (-not $pack) {
  Stop-Here "libusb0.inf and libusb0.cat are not from a package that this script accepts ($(($Packages | ForEach-Object { $_.Version }) -join ', ')). Nothing was changed."
}
Write-Host "Package: libusb-win32 $($pack.Version)"
if ($has -and $has.Hash -eq $pack.Inf) {
  if ($now.Problem -ne 0) { Stop-Here "the instrument already has this driver, but it does not start (Windows problem code $($now.Problem)). Nothing was changed." }
  Write-Host 'DONE: the instrument already has this driver. Nothing was changed.'; exit 0
}
$conflict = Get-Conflict $installed
if ($conflict) {
  $way = 'If an instrument works with that driver, please keep it and do not use this script. If nothing needs it any more, remove it first.'
  if ($conflict -like "*'ArgyllCMS'") {
    $way = "If an instrument works with ArgyllCMS's driver, please keep it and do not use this script: once removed, Windows on ARM " +
      "does not accept that driver again with its normal protection. Only if no instrument works with it: ArgyllCMS_uninstall_USB.exe in " +
      "ArgyllCMS's folder 'usb' removes it, for all its instruments. Then run this script again."
  }
  Stop-Here ("$conflict already uses the driver name 'libusb0' on this computer. Windows keeps only one driver of that name. " +
    'The new package could replace it for all instruments that use it, and -Undo could not bring it back. ' + $way + ' Nothing was changed.')
}
$newer = $installed | Where-Object { $_.Version -gt [version]$pack.Version } | Select-Object -First 1
if ($newer) { Stop-Here "Windows already has the newer libusb-win32 $($newer.Version) ($($newer.Inf)), which all instruments share. Please use that version. Nothing was changed." }
if ($installed | Where-Object { $_.Version -lt [version]$pack.Version }) {
  Write-Host 'Windows has an older libusb-win32 too. All instruments on it share one driver, so the others move to the new version as well.'
}

function Find-Package { (Get-Libusb0Packages | Where-Object { $_.Official -and $_.Hash -eq $pack.Inf } | Select-Object -First 1).Inf }
$oem = Find-Package
if ($oem) { Write-Host "Windows already has the package, as $oem" }
else {
  # A copy that only administrators can change, so that nobody swaps a file between check and installation
  $safe = "$env:ProgramFiles\assign_libusb0_driver_$([guid]::NewGuid().ToString('N'))"
  $why = ''
  try {
    $null = New-Item -ItemType Directory -Path $safe
    foreach ($f in 'libusb0.inf', 'libusb0.cat') { Copy-Item -LiteralPath "$from\$f" -Destination $safe }
    foreach ($a in 'amd64', 'arm64', 'x86') {
      if (-not (Test-Path -LiteralPath "$from\$a")) { continue }
      $null = New-Item -ItemType Directory -Path "$safe\$a"
      foreach ($f in 'libusb0.sys', 'libusb0.dll', 'libusb0_x86.dll') {
        if (Test-Path -LiteralPath "$from\$a\$f") { Copy-Item -LiteralPath "$from\$a\$f" -Destination "$safe\$a" }
      }
    }
    $s = Get-AuthenticodeSignature -LiteralPath "$safe\libusb0.cat"
    $who = if ($s.SignerCertificate) { $s.SignerCertificate.GetNameInfo('SimpleName', $false) } else { 'nobody' }
    Write-Host "Catalog: signature '$($s.Status)', signed by '$who'"
    if ((Get-Hash "$safe\libusb0.inf") -ne $pack.Inf -or (Get-Hash "$safe\libusb0.cat") -ne $pack.Cat) { $why = 'the package changed while it was copied' }
    elseif ($s.Status -ne 'Valid' -or $who -ne $Signer) { $why = "libusb0.cat needs a valid signature by '$Signer'" }
    else {
      & $PnpUtil /add-driver "$safe\libusb0.inf" | Out-Host
      $rc = $LASTEXITCODE
      $oem = Find-Package
      if (-not $oem) { $why = "Windows did not accept the package (pnputil: $('0x{0:X8}' -f $rc))" }
    }
  } catch { $why = Get-Reason $_ }
  finally { if (Test-Path -LiteralPath $safe) { Remove-Item -LiteralPath $safe -Recurse -Force } }
  if ($why) { Stop-Here "$why. The instrument was not changed." }
  Write-Host "Windows accepted the package, as $oem"
}

# ---- the assignment

try {
  if (Set-Package $oem) { Write-Host 'DONE: the driver is assigned.'; exit 0 }
  Write-Host 'FAILED: the driver does not work with the instrument'
} catch { Write-Host "FAILED: $(Get-Reason $_)" }
if (-not [AssignDriver]::Changed) { Stop-Here 'the instrument was not changed.' }
try { $ok = if ($has) { Set-Package $has.Inf } else { Set-NoDriver } }
catch { Write-Host "Going back failed too: $(Get-Reason $_)"; $ok = $false }
if ($installed | Where-Object { $_.Hash -ne $pack.Inf }) {
  Write-Host "Other instruments on a libusb-win32 package share the driver and may already use version $($pack.Version). Please plug them in again and check them, and keep $oem in Windows."
}
if ($ok) { Stop-Here "this instrument is back in the state from before. The package stays in Windows, as $oem." }
Stop-Here 'the instrument is NOT back in the state from before. Please run this with -Undo, or look at it in Device Manager.'
