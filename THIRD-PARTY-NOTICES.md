# Third-party notices — every bundled asset, and on what terms it is here

ChromIQ itself is AGPLv3 (`LICENSE`; it was GPLv3 before 4.3.85). The parts of
ChromIQ that contain or are derived from ArgyllCMS by Graeme W. Gill are listed
in `NOTICE`. This file covers everything ChromIQ
*ships* that somebody else wrote: the files under `assets/`, `data/` and
`native/` that end up inside `dist/ChromIQ.app` or the Windows build.

**It exists because one of them was here on terms nobody had read.** From v2.3.0
to 4.1.5-beta, `assets/USWebCoatedSWOP.icc` (now removed) — 557,168 bytes, whose
own copyright tag reads *"Copyright 2000 Adobe Systems, Inc."* — shipped with
no licence, no attribution, and nothing anywhere recording that anyone had asked
whether we were permitted to redistribute it. It was added in one line of an
eight-file commit (`a4c7c53f`, *"assets: bundle USWebCoatedSWOP.icc so ICC
conversion works on all Macs"*). That was our error, made by an earlier session
of this assistant, not the owner's.

The terms have since been read. Adobe's end-user agreement for these profiles
says *"No other distribution of the Software is allowed; including, without
limitation, distribution of the Software when incorporated into or bundled with
any application software."* We were not compliant. The file has been removed —
see [The Adobe profile](#the-adobe-profile-removed) below for the full quotes,
both agreements, and what replaced it.

`tests/test_every_bundled_asset_says_on_what_terms_it_is_here.py` enforces this
file, so it cannot quietly go out of date the way the note it replaces never
existed to.

---

## The rule

**A file that ChromIQ did not write, and that ChromIQ ships, must have its terms
stated here — before it is committed, not after somebody asks.** "Someone said
it would be fine" is not a term. If the terms cannot be established from a
primary source, the file does not ship.

Two things are *not* redistribution and need no entry: reading a profile the
user already has installed on their own machine, and shelling out to an
ArgyllCMS binary the user installed themselves.

---

## Independent FD-9 source — `vendor/fd9-independent/`

The FD-9 contribution includes newly authored Python source under
**GPL-3.0-or-later**. Development provenance and the distinction between
observed protocol facts and excluded manufacturer material are recorded in
`PROVENANCE.md`. All three platform packaging specifications copy both files
into the installed ChromIQ, where they are
`licenses/fd9-independent/LICENSE` and
`licenses/fd9-independent/PROVENANCE.md`; Preferences > Licences lists the
licence file and can reveal it. In the source tree they are
`vendor/fd9-independent/LICENSE` and
`vendor/fd9-independent/docs/PROVENANCE.md`. The driver keeps its own licence
and is combined with ChromIQ's AGPLv3 as section 13 of both licences allows.

No Konica Minolta source, SDK, shared library, captured display artwork,
extracted numerical table or external conversion profile is supplied here.
The original instrument artwork is rendered by `display.py`. References to
public technical papers identify mathematical background, not bundled assets.
ChromIQ's normal FD-9 workflow obtains native M0/M1/M2 from the firmware using
its factory characterization. No external profile, manufacturer host library or
reference chart is required. Factory records are read and checked on the current
device, not bundled or reapplied by the host. ChromIQ's existing D50/2-degree
standards data are used for XYZ/Lab integration. One-unit offline comparisons
are development checks, not a user setup step or certification claim.

---

## Colour profiles — `assets/profiles/`

Five ICC profiles, each **copied byte for byte** from ArgyllCMS 3.5.0's `ref/`
folder. Each one carries its own public-domain dedication in its ICC `cprt`
tag, written by the copyright holder and readable from the file itself:

> `Created by Graeme W. Gill. Released into the public domain. No Warranty, Use at your own risk.`

(`ClayRGB1998.icm` words it as *"Public Domain. No Warranty, Use at own risk."*)

| file | bytes | md5 | ICC `desc` |
|---|---|---|---|
| `ClayRGB1998.icm` | 576 | `ebcf7a256031f62815bf7b3bdca02b1e` | Interchangeable with Adobe RGB (1998) |
| `cmyk.icm` | 961,644 | `6de8c139e9c1a54afd513d03efb7501f` | Chemical proof |
| `DisplayP3.icm` | 2,740 | `8033598b9b9fff5de8c1cc7ebbdc56eb` | DisplayP3 color profile |
| `ProPhoto.icm` | 2,748 | `4a11993a32909bb6a532e25ee223080b` | ProPhoto RGB |
| `sRGB.icm` | 3,004 | `7c93b91188d4b5c1c91712bcbd3da013` | sRGB IEC61966-2.1 |

**Terms: public domain.** No notice obligation, no attribution requirement, no
restriction on modification or sale, and so nothing that could conflict with the
rights the AGPLv3 grants everyone who receives ChromIQ. The dedication is credited
here anyway, because crediting people who give their work away is worth doing.

Author: Graeme W. Gill, <https://www.argyllcms.com/>. The ArgyllCMS *programs*
are AGPLv3; these data files are not, by their own notice.

`cmyk.icm` is the one the CMYK TIFF preview uses
(`ui/tiff_preview.py::_get_cmyk_transform`). The other four are ChromIQ's
mirror of Argyll's `ref/` for users whose Argyll install hides it
(`core/argyll_detect.find_ref_profile`, `workflow/softproof_runner`).

---

## Fonts — `assets/fonts/`

| family | files | copyright (from each font's own `name` table) |
|---|---|---|
| Inter | `Inter-VariableFont_opsz,wght.ttf`, `Inter-Italic-VariableFont_opsz,wght.ttf` | Copyright 2016 The Inter Project Authors (https://github.com/rsms/inter) |
| JetBrains Mono | `JetBrainsMono-VariableFont_wght.ttf`, `JetBrainsMono-Italic-VariableFont_wght.ttf` | Copyright 2020 The JetBrains Mono Project Authors (https://github.com/JetBrains/JetBrainsMono) |
| Instrument Serif | `InstrumentSerif-Regular.ttf`, `InstrumentSerif-Italic.ttf` | Copyright 2022 The Instrument Serif Project Authors (https://github.com/Instrument/instrument-serif) |

**Terms: SIL Open Font License 1.1.** Full text: **`assets/fonts/OFL.txt`**.

That file was added in the same change as this one. OFL 1.1 §2 makes the licence
travel with the fonts —

> *"The above copyright notice and this license notice shall be included in all copies of one or more of the Font Software typefaces."*

— and until now ChromIQ shipped six OFL fonts with no copy of the licence
anywhere in the tree. The notice inside each font's `name` table names the
licence but is not the licence.

No GPL tension: the OFL preamble says the fonts *"can be bundled, embedded,
redistributed and/or sold with any software"*; only selling the fonts **by
themselves** is forbidden, which ChromIQ does not do.

---

## Vendored JavaScript — `assets/plotly-gl3d.min.js`

plotly.js 2.35.2, gl3d bundle, 1,695,217 bytes, md5
`f7471208ce4d82e9b4cca724d8aadbfe`. Used by the 3D gamut viewer. Its own header
reads *"Copyright 2012-2024, Plotly, Inc. … Licensed under the MIT license"* and
refers to a sidecar `plotly-gl3d.min.js.LICENSE.txt` that has never been present
in this repo. **Terms: MIT.** The permission notice MIT requires is reproduced
here in full, from <https://github.com/plotly/plotly.js/blob/v2.35.2/LICENSE>:

```
The MIT License (MIT)

Copyright (c) 2021 Plotly, Inc

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in
all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
THE SOFTWARE.
```

The minified bundle also embeds several MIT/BSD-licensed dependencies whose
individual notices normally live in that missing sidecar. Regenerating the
bundle should bring `plotly-gl3d.min.js.LICENSE.txt` with it; see
"Still open" at the end of this file in the ChromIQ source tree.

---

## Sounds — `assets/sounds/`

Documented in **`assets/sounds/CREDITS.md`**, which predates this file and is
the model for it. Everything is either synthesised by
`scripts/make_default_sounds.py` from seeded sources (so its provenance is the
source code) or CC0. One recorded file, `task-complete/applause.wav`, from
Wikimedia Commons / Freesound #277021 by *sandermotions*, CC0 1.0. **Terms: CC0
and ChromIQ's own — no attribution required, credited anyway.**

## Test image — `assets/test_images/`

Documented in **`assets/test_images/ATTRIBUTION.md`**, with the licence itself
shipped beside it as `PhotoDisc-Freeware-License.pdf`.
`photodisc-pdi-target.jpg` is the PhotoDisc / PDI colour target under the
**PhotoDisc Freeware License**: free to use, copy, modify and distribute
provided it is not sold, the embedded company logos are not altered, and the
licence travels with it.

**Note the "not sold" condition.** The AGPLv3 gives everyone who receives ChromIQ the
right to sell copies of *ChromIQ*; this file's own terms say it may not be sold.
Those coexist only on the reading that a bundled data file is a §5 aggregate
rather than part of the covered work — see
"A word on the GPL, the AGPL and aggregation" at the end of this file in the ChromIQ
source tree. It is the only such condition
ChromIQ carries, and it was a deliberate choice, not an oversight.

## Scanner target recognition files — `data/scanner_targets/`

**Eight** `.cht` files, documented in **`data/scanner_targets/README.md`**, with
`LICENSE` beside it. Corrected geometry by Knut Georg Larsson (rectarg), derived
from the recognition files distributed with ArgyllCMS.

That derivation is no longer a description taken on trust: it was measured per
file on 2026-09-06 and the method and numbers are in that README under
**Provenance — measured, not assumed**. All eight carry ArgyllCMS's patch
geometry — `BOX_SHRINK` and the declared patch size are Argyll's in 8 of 8, and
three of the files sit at Argyll's absolute coordinates over 864, 288 and 528
patches.

**Licence: AGPLv3.** ArgyllCMS's `ref/ReadMe.txt`
names all eight of these files as covered by `ref/License.txt`, which is the GNU
Affero GPL v3; unlike Argyll's `.icm` profiles they carry no public-domain
dedication. A work derived from an AGPLv3 work cannot be redistributed under the
plain GPLv3, so the folder's `LICENSE` carries the same AGPLv3 text Argyll
ships. This is not an aggregation argument: the folder simply adopts its
upstream's licence rather than asserting a different one.

**ChromIQ's own licence is the AGPLv3 as well** since 4.3.85 (issue #218); it
was GPLv3 when this folder became AGPLv3. The files are data, read at run time and never linked. No code reads the
`LICENSE`, and no `.cht` coordinate changed, so the application behaves exactly
as before — the one visible effect is that `ensure_user_targets_dir` refreshes an
unmodified copy of the file in the user's `scanner-test-targets` folder.

## Certificate bundle — `certifi`

`certifi`'s `cacert.pem`, Mozilla's root CA list, is bundled by `ChromIQ.spec`
so the update check can verify TLS in a frozen app that has no system Python.

**Terms: Mozilla Public License 2.0** for the `certifi` package (its own
metadata states `License: MPL-2.0`); the certificate data itself is Mozilla's
CA list, distributed by `certifi` under the same terms. MPL 2.0 is
file-level copyleft on the files it covers and places no condition on the rest
of an aggregate, so nothing here conflicts with the rights ChromIQ's own
licence grants.

## FreeType — `freetype-py` and the native library it binds to

`ChromIQ.spec` calls `collect_all('freetype')`, which bundles `freetype-py`
together with the native library its wheel carries: on macOS that is
`freetype/libfreetype.dylib`. Both are covered below.

**`freetype-py`** is the Python binding, used by the engine's vector-PDF
export. **Terms: the new (3-clause) BSD licence**, copyright © 2011-2014
Nicolas P. Rougier, from its own `LICENSE.txt`. Its second clause requires the
copyright notice and the disclaimer to be reproduced with a binary
redistribution, which this entry and the Licences page do.

**The native FreeType library** it loads is the one that wheel ships, except on
**Windows on ARM64**, where `freetype-py` publishes no wheel with a native
library at all. There ChromIQ bundles `vendor/freetype/win-arm64/freetype.dll`,
a self-contained FreeType 2.14.3 build; its source, exact file and sha256 are
recorded in `vendor/freetype/win-arm64/README.md`, which is in the repository
and is not part of the bundle.

**Terms: the FreeType License (FTL)**, a BSD-style licence with a credit
clause, dual-licensed with GPLv2. ChromIQ uses it under the FTL, whose credit
clause is met here and on the Licences page. The vendored DLL's own
`LegalCopyright` reads © 2000-2026, and the project's standard attribution is:

> Portions of this software are copyright © 2000-2026 The FreeType Project
> (www.freetype.org). All rights reserved.

## USB access for the i1iO table — `pyusb`, `libusb-package`, libusb

ChromIQ's i1iO table drive (part of the i1iO Beta) opens the table over USB. The three
build specs bundle what it needs from the packages pinned in `requirements.txt`, and copy the
licence texts below into the app under `licenses/usb/` (`vendor/usb/README.md` lists them):

**`pyusb` 1.2.1**, the Python side. **Terms: the 3-clause BSD licence**, copyright © 2009-2017
Wander Lairson Costa and © 2009-2021 PyUSB contributors, from its own `LICENSE`, which travels
with the app as its second clause requires for a binary redistribution.

**`libusb-package` 1.0.30.1**, which carries a prebuilt libusb library for each system.
**Terms: the Apache License 2.0** for its Python code, from its own `LICENSE`, which travels with
the app. It needs **`importlib_resources` 7.1.0**, also **Apache License 2.0**, whose licence
travels as well.

**libusb 1.0.30**, the native library inside that package (`libusb-1.0.dylib`, `.dll` or `.so`).
**Terms: the GNU Lesser General Public License, version 2.1 or later**; its copyright holders are
listed in libusb's own `AUTHORS`. Both files travel with the app. ChromIQ does not modify libusb
and loads it at run time as a separate file, so it can be replaced by another build. Its source is
libusb 1.0.30 as published by the libusb project (https://github.com/libusb/libusb/releases/tag/v1.0.30)
and, as packaged, the `libusb-package` project's tag v1.0.30.1 (https://github.com/pyocd/libusb-package/tree/v1.0.30.1), which builds it from libusb's unmodified v1.0.30 source (included there as a submodule). Windows on ARM64 is built without it (no package exists for that system) and needs none: on Windows the i1iO table is listed through Windows' own device list and opened through libusb-win32's `libusb0.dll`, which the driver package below installs (that library's terms are given there). Nothing more is bundled for it.

## USB driver installer on Windows — `wdi-simple` (libwdi), libusb-win32, libusbK, Zadig

The Windows build ships ChromIQ's USB driver installer, `wdi_simple.exe`, built from **libwdi**
(commit 30df0c0e051b0132c4b9ebed8c054bc8eb3aaaec, https://github.com/pbatard/libwdi), and
**Zadig 2.9** as its fallback. Their licence texts travel with the app under
`licenses/usb-driver-installer/` (`vendor/usb-driver-installer/README.md` lists them).

**wdi-simple and libwdi**, copyright © 2010-2023 Pete Batard and the contributors in libwdi's
`AUTHORS`. **Terms: the GNU Lesser General Public License, version 3 or later**, from the headers
of libwdi's own source files; its `COPYING-LGPL` and the GNU GPL v3 text it builds on travel with
the app. ChromIQ builds it from libwdi's unmodified source.

**Zadig 2.9**, copyright © 2010-2025 Pete Batard. **Terms: the GNU General Public License,
version 3 or later**, from its own source; the text travels with the app. Its source is libwdi's
release v1.5.1. Zadig 2.9 carries its own copy of libusb-win32 1.4.0.0 (Zadig's
ChangeLog), under the libusb-win32 terms below; ChromIQ starts Zadig only when wdi-simple cannot
be used.

**libusb-win32 1.2.7.3 and 1.4.0.2**, embedded in wdi-simple, the driver it installs
(`libusb0.sys`) and its library (`libusb0.dll`): version 1.2.7.3 for 32-bit and 64-bit Intel and
AMD Windows (the same files ArgyllCMS 3.5.0 ships), version 1.4.0.2 for Windows on ARM; copyright ©
Stephan Meyer, Johannes Erdfelt, Thomas Sailer, Travis Robinson and its other authors. **Terms,
from the packages' own licence file (the same text in both): the driver under the GNU General
Public License, the library, test files and installer under the GNU Lesser General Public
License, both version 3.** Source: https://github.com/mcuee/libusb-win32/releases/tag/snapshot_1.2.7.3
and https://github.com/mcuee/libusb-win32/releases/tag/release_1.4.0.2.

**libusb-win32 1.5.0.1**, for Windows 11 on ARM only: its driver package as its makers publish it
(`libusb0.inf`, `libusb0.cat`, and `libusb0.sys` and `libusb0.dll` for ARM64), unchanged and signed
by Microsoft. ChromIQ installs it itself (`core/usb_signed_driver.py`); it is in the app under
`vendor/libusb-win32-signed/`. The same authors and the same terms as above, whose texts travel
with the app. Source: https://github.com/mcuee/libusb-win32/releases/tag/release_1.5.0.1.

**libusbK 3.1.0.0**, embedded in wdi-simple; copyright © 2011-2012 Travis Lee Robinson. **Terms:
the New BSD licence**, one option of its dual licence, whose text travels with the app. Source:
https://github.com/mcuee/libusbk/releases/tag/V3.1.0.0.

wdi-simple also carries Microsoft's WDF co-installer from the Windows Driver Kit 8.0
redistributable package, which libwdi needs for WinUSB, under Microsoft's own terms for that
package; those terms were not re-checked for this entry.

## Argyll-derived helpers — `native/`

ArgyllCMS source code by Graeme W. Gill ships in `native/argyll/` and
`native/instlib/`, and the helper programs in `native/chartread_helper/` and
`native/gammap_helper/` are built from it. `NOTICE` lists these and the Python
code derived from ArgyllCMS (the profile engine among it).


`native/argyll/LICENSE` (AGPLv3), `native/instlib/License.txt` (AGPLv3) and
`native/instlib/License2.txt` (GPLv2) cover those binaries, and `ChromIQ.spec`
bundles all three beside them. AGPLv3 requires the licence to be conveyed with
the work, so a build that cannot find one says so loudly rather than shipping
without it.

---

## CIE colorimetric tables — `workflow/cie_data.py`, `workflow/profile_engine/spectral_data.py`

The CIE 1931 2° and CIE 1964 10° standard observers and the CIE illuminants A,
C, D50, D65, F5, F8 and F10, used wherever ChromIQ turns a spectrum into XYZ
(`workflow/argyll_colorimetry.py`, `workflow/ti3_analysis.py`, the profile
engine, the CR30's `workflow/cr30/colour.py`).

**What they are: CIE standard data** (CIE 15, ISO/CIE 11664), published by the
CIE as its standard colorimetric data. The numbers were taken, by the generator
`scripts/gen_cie_data.py`, from the tabulation in ArgyllCMS's `xicc/xspect.c`
(Graeme W. Gill, <https://www.argyllcms.com/>), so that ChromIQ integrates with
exactly the values ArgyllCMS uses. They are data, copied from ArgyllCMS's
tabulation; `NOTICE` lists them with the other parts taken from ArgyllCMS.

**Terms.** The values are measured standard data, not a creative work of
ArgyllCMS, and ChromIQ uses them as the CIE publishes them. The file they
were read from, `xspect.c`, states *"licenced under the GNU GENERAL PUBLIC
LICENSE Version 2 or later"*; even read as covered by that licence, "version 2
or later" allows their use under ChromIQ's AGPLv3 (GPLv3 section 13). Either way
nothing conflicts with the rights the AGPLv3 grants everyone who receives
ChromIQ. Credited here so a
reader who sees ArgyllCMS's name beside these tables knows where they come from
and on what terms.

`workflow/argyll_colorimetry.py` is derived from ArgyllCMS (see `NOTICE`): a
standard numeric procedure (linear or 4-point Lagrange interpolation to 1 nm steps, a sum over
the observer's range, normalisation to Y = 100), written in numpy so that its
results equal those of ArgyllCMS's `spec2cie`, which the tests check against
the installed ArgyllCMS.

---

## DNG technology — `workflow/dcp_profile.py`

This product includes DNG technology under license by Adobe.

The DCP camera profiles Beta writes DCP files, whose tags are defined in
Adobe's Digital Negative (DNG) Specification, and reads raw photos, DNG files
among them (through LibRaw, see "Raw photo reader"). Adobe licenses its patents on
the specification royalty-free to any product that reads or writes files
compliant with it, on the condition that the notice above is shown. ChromIQ
contains no code from Adobe's DNG SDK.

---

## Raw photo reader — LibRaw, from the `rawpy` wheel

The DCP camera profiles Beta reads raw photos with **LibRaw** (copyright LibRaw
LLC; contains code from dcraw by Dave Coffin, and DCB and FBDD by Jacek Gozdz
under a BSD-like licence). LibRaw is licensed under the **GNU LGPL 2.1** or the
**CDDL 1.0**, at the user's choice. The library file ships as it is in the
`rawpy` wheel (MIT, copyright Maik Riechert), built from LibRaw's unmodified
source without its GPL demosaic packs, together with the libraries it loads:
**JasPer** (JasPer licence), **libjpeg-turbo** (IJG licence, modified BSD, zlib)
and **Little CMS 2** (MIT); on Linux the GCC OpenMP runtime (GPL 3 with the GCC
Runtime Library Exception), on Windows Microsoft's OpenMP runtime
(`vcomp140.dll`, redistributable). rawpy's own Python module is not bundled.

ChromIQ does not change LibRaw and loads it at run time through its C interface
(`workflow/libraw_capi.py`) from a separate file. **You can replace it**: in
Preferences > Paths > "RAW library (LibRaw)" with any other LibRaw build, which
ChromIQ checks in a separate process before using; or by replacing the library
file in the app. LibRaw's complete source: https://www.libraw.org/download and
https://github.com/LibRaw/LibRaw. The licence texts travel with the app under
`licenses/rawpy/` (from `vendor/rawpy/`, whose README lists every file).

Adobe DNG Converter, which the same Beta can start when the user has installed
it, is not part of ChromIQ and is not shipped with it.

---

## Lens database — `data/lensfun/`

The lens distortion correction in the "Frame for camera photos" Beta reads
the **Lensfun lens database** (copyright the Lensfun project and its
contributors, https://lensfun.github.io, https://github.com/lensfun/lensfun).
The database is licensed under the **Creative Commons Attribution-ShareAlike
3.0** licence (CC BY-SA 3.0, https://creativecommons.org/licenses/by-sa/3.0/),
as Lensfun's README states. `data/lensfun/version_2.tar.bz2` is Lensfun's own
database archive, unchanged, as published at
https://lensfun.github.io/db/version_2.tar.bz2 (database timestamp 1796650163;
SHA-256 in `data/lensfun/README.md`). Any change to the data would be shared
under the same licence; ChromIQ makes none.

Only the data is used. ChromIQ reads the XML itself
(`workflow/lensfun_db.py`); the Lensfun library (LGPL 3) and its tools are not
part of ChromIQ. "Update lens database" downloads the same archive, newer, from
the same address into the user's own folder.

---

## ChromIQ's own

Listed so the sweep is exhaustive:

- **Icons and images** — `assets/*.svg`, `assets/folder/`, `assets/refresh/`,
  `assets/app_icon.*`, `assets/settings_v2.png`, `assets/clipborder.psd`,
  drawn for ChromIQ (hand-written SVG, or Photoshop/Inkscape
  documents whose XMP names only the tool used). AGPLv3 with the rest of the
  project.

  One qualification, from the sweep: **`assets/clipborder.psd` has the standard
  sRGB IEC61966-2.1 ICC profile embedded in it by Photoshop** (3,144 bytes, at
  offset 18,460), carrying the text tag *"Copyright (c) 1998 Hewlett-Packard
  Company"*. That is an embedded working-space profile in a design document —
  ordinary practice, and the HP sRGB profile is about the most widely
  redistributed ICC file in existence — so it is recorded rather than acted on.
  Worth knowing separately: the `.psd` is **referenced nowhere in the code**, and
  `ChromIQ.spec` ships the whole `assets` tree, so 588 KB of unused source
  document is in every build. Dropping it from the bundle (not from the repo —
  it is the source for the clip-border artwork) would remove both the weight and
  the stray copyright string. See "Still open" at the end of this file in the ChromIQ source tree.
- **Help artwork** — `assets/help/workflow/*.svg` and
  `assets/help/example-workflow.pdf`: made for ChromIQ.
- **Charts** — `assets/charts/` (380 files) and
  `assets/verification/chromiq-verification-set-PROVISIONAL-r1.ti1`: patch sets
  generated by ArgyllCMS `targen` from recipes in this repo. The
  `assets/charts/knut/` recipes were contributed to this project by Knut Georg
  Larsson, and **all of those** carry the recipe that made them (`recipe.json`,
  or the `CHROMIQ_SET_RECIPE` keyword), so they are reproducible outputs of the
  workflow rather than copied data.

  **The fourteen `assets/charts/pharmacist/` charts are the exception, and it
  is worth stating rather than leaving under the sentence above.** Their patch
  sets and layouts were designed by **Nelson Lau** ("Pharmacist") and sent to
  this project as finished files, the last batch on 2026-09-28 through Knut
  Georg Larsson on issue #182, so they carry no targen recipe and cannot be
  regenerated from anything here. Each is a `chart.ti1` with the ChromIQ layout
  it was sent with (`layout.json`, and for thirteen the patch-set design in
  `recipe.json`), laid out
  by ChromIQ's layout engine, and each preset is named "by Pharmacist".
  Permission to ship them is his own, given in writing with the contributions.
  Until 4.3.0 four of them shipped as his rendered page images, which printed
  "Patch sampling and layout design by Nelson Lau © for ChromIQ" on the sheet;
  those were withdrawn in 4.3.1 at his and Knut's request, and the charts that
  ship now do not print that line. The preset names credit him instead; Basti
  confirmed on 2026-09-28 that the presets are right as they are.

- **Limit sets for the Measurement Report** are in `data/compliance_sets/`.
  ChromIQ's own files, under the project's own licence, and **empty of any third
  party's numbers**. `iso12647.json` is the file that would carry the tolerance
  values of ISO 12647-7:2016 and ISO 12647-8:2021, and it ships with none of
  them, because ISO's answer was that reproducing a standard's content inside
  software needs explicit permission, which has been asked for and not granted.
  That folder's own `README.md` and `LICENSE` record the four permissions
  ChromIQ HAS been given, from Fogra, CGATS, the ICC and Idealliance, in the
  words their owners used, together with the condition attached to each, so that
  no data file can arrive there without its credit already beside it.
- **Reference data** — `data/reference_sets/fogra/`, eleven Fogra MediaWedge
  V3 subsets.

  They are **Fogra's own bytes, unmodified**, from
  `MK3_Subsets_FOGRA39_until_FOGRA60.zip` (V1.0, published 2022-01-27), with
  the sha256 of each file recorded in `fogra/SOURCE.json` so that
  "distributed unmodified" is checkable rather than asserted. The grant, from
  Fogra Forschungsinstitut für Medientechnologien e.V. and quoted in
  `data/reference_sets/LICENSE`, permits redistribution inside commercial and
  non-commercial software **provided the data is unchanged and Fogra is
  identified as the source**, and says that naming a FOGRAxx set implies no
  certification, approval or endorsement.

  **Fogra is named in the application itself**: Preferences → Licences names
  them and quotes the grant in their own words.

  **No ISO tolerance value is among them**, and none is anywhere in the tree.
  Characterisation data and tolerance values have different owners and
  different answers; only the Fogra half is cleared. `data/compliance_sets/`
  ships empty of any third party's numbers for that reason.

---

## A word on the GPL, the AGPL and aggregation

(Written while ChromIQ was GPLv3. The AGPLv3 that ChromIQ carries since 4.3.85
has the same sections 5 and 10, so the argument holds unchanged.)

Two questions get run together, and only the first one can sink you.

**1. Do we have permission to copy the file at all?** That is plain copyright,
and no choice of licence for our own work can cure a missing permission. This is
where the Adobe profile failed: nobody established one.

**2. If we do, do the conditions attached conflict with GPLv3?** GPLv3 §10 says
*"You may not impose any further restrictions on the exercise of the rights
granted or affirmed under this License."* §5 says a *"compilation of a covered
work with other separate and independent works, which are not by their nature
extensions of the covered work, and which are not combined with it such as to
form a larger program, in or on a volume of a storage or distribution medium, is
called an 'aggregate'"*, and that *"inclusion of a covered work in an aggregate
does not cause this License to apply to the other parts of the aggregate."*

An ICC profile has a decent claim to be an aggregate: it is data, not code; it
is not linked; it is read at run time by a third-party CMM; ChromIQ runs without
it; any other CMYK profile would do. But the clause was drafted for compilations
*on a distribution medium*, and a file that lives inside the application bundle
and is opened by the program as part of its job is not the paradigm case. **This
is a defensible reading, not a settled one**, and it is worth saying plainly that
distributors who take the question seriously do not resolve it by arguing
aggregation — Debian and Fedora move non-free data into a separate non-free
archive, which a single signed `.app` cannot do.

The practical consequence: **prefer assets whose terms raise the question at
all.** Public domain raises none of it. That is why `assets/profiles/` is the
shape the rest of this file should grow towards.

---

## The Adobe profile (removed)

`assets/USWebCoatedSWOP.icc`, removed — ICC v2.1, `prtr`/CMYK/Lab, CMM `ADBE`, creator
`ADBE`, created 2000-07-26, 557,168 bytes, md5
`79d7e984ea3ac74eed7cc92bf6b22a0d`, ICC `desc` *"U.S. Web Coated (SWOP) v2"*,
ICC `cprt` *"Copyright 2000 Adobe Systems, Inc."*.

It was used for one thing: converting a CMYK or multi-channel TIFF to sRGB for
the on-screen chart preview — a path the app itself badges **"Approximate
colours — the ink values in the file are exact."**

### Adobe's terms, established from Adobe

Adobe publishes these profiles under **two different agreements**, distributed
with two different download packages that contain **byte-identical profiles**.
Which one governs depends on which package you took the file from.

**The end-user agreement**, §2, verbatim, from
<https://www.adobe.com/support/downloads/iccprofiles/icc_eula_win_end.html>
(live, and unchanged in Wayback captures from 2008 and 2012):

> Subject to the terms of this Agreement, Adobe hereby grants you the worldwide, non-exclusive, nontransferable, royalty-free license to use, reproduce, and publicly display the Software. Adobe also grants you the rights to distribute the Software only (a) as embedded within digital image files and (b) on a standalone basis. **No other distribution of the Software is allowed; including, without limitation, distribution of the Software when incorporated into or bundled with any application software.** You may not modify the Software.

That sentence describes exactly what ChromIQ was doing. Note also that the grant
separates the verbs: *use* and *reproduce* are granted broadly, *distribution* is
enumerated. ChromIQ's reading of the profile at run time was never in question;
shipping it in a release was.

**The bundling agreement**, §2, verbatim, from
<https://www.adobe.com/support/downloads/iccprofiles/icc_eula_win_dist.html>:

> Adobe also grants you the rights to distribute the Software: (a) on a standalone basis (b) as embedded within digital image files. (c) as embedded within hardware products that author digital images, where there is no End User access to the Software, and **(d) as bundled with your own application software, provided that you comply with all the distribution requirements in Section 3 below.** No other distribution of the Software is allowed. All individual profiles must be referenced by their ICC Profile description string. YOU MAY NOT MODIFY THE SOFTWARE.

Its Exhibit A names **"U.S. Web Coated (SWOP) v2"** among the fourteen CMYK
profiles it covers. Adobe still serves the bundler package today
(`https://download.adobe.com/pub/adobe/iccprofiles/win/AdobeICCProfilesCS4Win_bundler.zip`,
HTTP 200, 6,692,991 bytes), and the profile inside it is byte-identical to the
one in the end-user package and to the one this repo shipped.

**So: were we compliant? No.** Nothing in this repo or its history records the
file being taken under the bundling agreement, or the agreement being accepted.
Absent that, the terms that reach a copy of this file are the end-user ones, and
they prohibit bundling in application software in those words.

### Why we did not simply take the bundler licence instead

That route exists, and would have needed no change to a single byte. It was
rejected because its conditions do not sit inside a GPLv3 release:

- **§3 requires binding the recipient first** — *"If you distribute the Software
  on a standalone or bundled basis, you will do so by first obtaining the
  agreement of the end user under the terms of either the Adobe End User License
  Agreement ("Adobe EULA"), attached as Exhibit B, or your own license
  agreement…"*. ChromIQ is a download with no click-through. Worse, GPLv3 gives
  **every recipient** the right to redistribute; each of them would inherit that
  obligation without being told, which is the shape of a "further restriction"
  GPLv3 §10 forbids us from imposing.
- **§7 makes the grant terminable** — *"Upon any such termination, you must
  return to Adobe all full and partial copies of the Software in your possession
  or control."* GPLv3's grant to downstream is irrevocable. We cannot hand
  someone a permanent right to redistribute a file we might be required to
  recall.
- **"YOU MAY NOT MODIFY THE SOFTWARE"**, non-transferability, an indemnity
  running to Adobe, and exclusive California jurisdiction.

Under the aggregation reading above, those conditions attach to the file and not
to ChromIQ's own code — but the first two land on our distribution and on every
downstream redistributor regardless of how the aggregation question comes out.
Debian's practice is the corroborating datapoint: its `icc-profiles` package is
in `non-free` and ships **no Adobe profiles at all**, not even there, where the
only bar is whether Debian may redistribute. It ships Idealliance's
`SWOP2006_Coated3v2.icc` instead.

### What replaced it, and what that cost

`assets/profiles/cmyk.icm`, ArgyllCMS's public-domain CMYK reference profile —
because public domain removes the question instead of answering it. Measured over
a 6⁴ CMYK grid converted to sRGB and compared in CIELab, the replacement sits a
mean **5.2 ΔE76** (median 4.9, p95 11.0) from the Adobe profile, inside a preview
the app already calls approximate. Deleting the profile outright and falling back
to the naive subtractive conversion would have cost **16.9 ΔE76** mean, p95 47.0,
and painted 100 % cyan as `#00FFFF`.

Idealliance's `SWOP2006_Coated3v2.icc` (ICC registry, *"may be used, embedded,
exchanged, and shared without restriction. It may not be altered, or sold without
written permission of IDEAlliance"*) was the other serious candidate and would
have been a closer colorimetric match to the file being replaced. It was not
chosen because *"may not be sold"* re-opened the aggregation argument for no gain
in a preview, where 5 ΔE is invisible, and because the public-domain route was
already the house pattern, used four times over in the same folder.

> **THE READING THAT REJECTED IT WAS WRONG, AND ITS AUTHOR HAS SAID SO.**
> 2026-09-09, in writing, from PRINTING United Alliance (formerly Idealliance):
> the clause means only that the profiles may not be sold as a product in their
> own right. They may be included in and distributed with software under any
> licence, including where a recipient charges for the copy, provided the
> profile is unaltered. Running a device value through a profile to obtain an
> aim colour is use, not alteration, and X-Rite's approval is not needed.
>
> So the reason recorded above no longer holds. The public-domain profile stays,
> because it works and because swapping a shipped asset for a cosmetic gain is
> not worth a release; but the note is kept honest, and any future proposal to
> bundle an Idealliance profile is a decision about colour, not about licensing.
> The condition that does apply is the credit line: *"GRACoL is a registered
> trademark of PRINTING United Alliance."*

---

## Still open

Three items that are **not** for this assistant to decide.
(A third — the scanner targets' licence — was decided on 2026-09-06 and is
recorded above under **Scanner target recognition files**.)

0. **A third party's logo and registered wordmark ship in `assets/`, with no
   terms recorded.** `assets/charts/redriver/rgb/standard_patch_set_v25/clip_logo.png`
   is a 2550x320 banner carrying Red River Paper's logo and wordmark beside
   "made with ChromIQ". It is loaded by three built-in presets
   (`ui/tabs/tab_chart.py`) and printed onto the user's clip border, so it
   ships in every build and reaches paper. `grep -i "red river"` over this file
   returned nothing until this entry.

   The Charts bullet above declares `assets/charts/` to be patch sets generated
   by `targen` from recipes in this repo, with two stated exceptions. A
   company's logo is neither a patch set nor one of those exceptions, and this
   folder carries no `recipe.json`.

   **Permission may well exist off-tree**, the way Nelson Lau's does for the
   photo-card charts; what is missing is the record. This file's own rule is
   that a file ChromIQ did not write and does ship must have its terms stated
   here before it is committed, and that "someone said it would be fine" is not
   a term. Found by an adversarial round on 2026-09-11, which opened the file
   and looked at it.

1. **`assets/plotly-gl3d.min.js.LICENSE.txt` is missing.** The bundle's own
   header points at it. The MIT notice above covers plotly.js itself; the
   individual notices for the dependencies webpack folded in do not travel with
   the file today. Cheapest fix: regenerate the bundle and commit the sidecar
   webpack emits beside it.
2. **`assets/clipborder.psd` ships in every build and nothing uses it.** 588 KB
   of Photoshop source, referenced by no code, carried in because `ChromIQ.spec`
   bundles `assets` wholesale — and it brings an embedded HP sRGB profile's
   copyright string with it. Excluding it (and anything else under `assets/` that
   is source rather than runtime data) from the spec is a packaging decision, not
   a licensing one, so it is left here rather than made.
